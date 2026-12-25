import { readFileSync } from "node:fs";
import path from "node:path";
import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { resolveApiBase, toWsUrl } from "@/lib/api";
import { DELETE as authDELETE, GET as authGET, POST as authPOST } from "../../../ops-auth/route";
import { GET, POST } from "../route";

describe("Next.js /api/ops/[...path] auth proxy", () => {
  const originalEnv = { ...process.env };

  beforeEach(() => {
    process.env.OPERATOR_API_KEY = "server-op-secret";
    process.env.CONSOLE_AUTH_TOKEN = "console-bearer-token";
    process.env.OPS_PROXY_TRUST_UPSTREAM_AUTH = "false";
    process.env.BACKEND_INTERNAL_URL = "http://backend:8000";
  });

  afterEach(() => {
    process.env = { ...originalEnv };
    vi.restoreAllMocks();
  });

  it("rejects unauthenticated GET, POST, and ws-ticket requests with 401", async () => {
    const getRes = await GET(
      new NextRequest("http://localhost:3000/api/ops/calls"),
      { params: Promise.resolve({ path: ["calls"] }) },
    );
    expect(getRes.status).toBe(401);

    const postRes = await POST(
      new NextRequest("http://localhost:3000/api/ops/admin/drain", {
        method: "POST",
        headers: { Origin: "http://localhost:3000", Host: "localhost:3000" },
        body: JSON.stringify({ draining: true }),
      }),
      { params: Promise.resolve({ path: ["admin", "drain"] }) },
    );
    expect(postRes.status).toBe(401);

    const ticketRes = await POST(
      new NextRequest("http://localhost:3000/api/ops/ops/ws-ticket", {
        method: "POST",
        headers: { Origin: "http://localhost:3000", Host: "localhost:3000" },
      }),
      { params: Promise.resolve({ path: ["ops", "ws-ticket"] }) },
    );
    expect(ticketRes.status).toBe(401);
  });

  it("rejects POST with missing or mismatched Origin header with 403", async () => {
    const missingOrigin = await POST(
      new NextRequest("http://localhost:3000/api/ops/admin/drain", {
        method: "POST",
        headers: {
          Authorization: "Bearer console-bearer-token",
          Host: "localhost:3000",
        },
      }),
      { params: Promise.resolve({ path: ["admin", "drain"] }) },
    );
    expect(missingOrigin.status).toBe(403);

    const badOrigin = await POST(
      new NextRequest("http://localhost:3000/api/ops/admin/drain", {
        method: "POST",
        headers: {
          Authorization: "Bearer console-bearer-token",
          Origin: "https://evil.example",
          Host: "localhost:3000",
        },
      }),
      { params: Promise.resolve({ path: ["admin", "drain"] }) },
    );
    expect(badOrigin.status).toBe(403);
  });

  it("forwards authorized same-origin requests with X-API-Key and redirect manual", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ ticket: "abc" }), { status: 200 }),
    );
    const res = await POST(
      new NextRequest("http://localhost:3000/api/ops/ops/ws-ticket", {
        method: "POST",
        headers: {
          Authorization: "Bearer console-bearer-token",
          Origin: "http://localhost:3000",
          Host: "localhost:3000",
        },
      }),
      { params: Promise.resolve({ path: ["ops", "ws-ticket"] }) },
    );
    expect(res.status).toBe(200);
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    const [url, init] = fetchSpy.mock.calls[0];
    expect(url).toBe("http://backend:8000/api/ops/ws-ticket");
    expect(init?.redirect).toBe("manual");
    const forwardedHeaders = new Headers(init?.headers);
    expect(forwardedHeaders.get("X-API-Key")).toBe("server-op-secret");
  });

  it("issues an HttpOnly HMAC session cookie via /api/ops-auth and accepts it on proxy calls", async () => {
    const statusBefore = await authGET(new NextRequest("http://localhost:3000/api/ops-auth"));
    expect(await statusBefore.json()).toEqual({ authenticated: false, auth_required: true });

    const crossOriginLogin = await authPOST(
      new NextRequest("http://localhost:3000/api/ops-auth", {
        method: "POST",
        headers: { Origin: "https://evil.example", Host: "localhost:3000" },
        body: JSON.stringify({ token: "console-bearer-token" }),
      }),
    );
    expect(crossOriginLogin.status).toBe(403);

    const badLogin = await authPOST(
      new NextRequest("http://localhost:3000/api/ops-auth", {
        method: "POST",
        headers: { Origin: "http://localhost:3000", Host: "localhost:3000" },
        body: JSON.stringify({ token: "wrong-token" }),
      }),
    );
    expect(badLogin.status).toBe(401);

    const loginRes = await authPOST(
      new NextRequest("http://localhost:3000/api/ops-auth", {
        method: "POST",
        headers: { Origin: "http://localhost:3000", Host: "localhost:3000" },
        body: JSON.stringify({ token: "console-bearer-token" }),
      }),
    );
    expect(loginRes.status).toBe(200);
    const setCookie = loginRes.headers.get("set-cookie") ?? "";
    expect(setCookie).toContain("aegis_ops_session=");
    expect(setCookie.toLowerCase()).toContain("httponly");
    expect(setCookie).not.toContain("console-bearer-token");
    expect(setCookie).not.toContain("server-op-secret");

    const cookiePair = setCookie.split(";")[0];
    const statusAfter = await authGET(
      new NextRequest("http://localhost:3000/api/ops-auth", {
        headers: { Cookie: cookiePair },
      }),
    );
    expect(await statusAfter.json()).toEqual({ authenticated: true, auth_required: true });

    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async () => new Response(JSON.stringify({ ok: true }), { status: 200 }));
    const callsRes = await GET(
      new NextRequest("http://localhost:3000/api/ops/calls", {
        headers: { Cookie: cookiePair },
      }),
      { params: Promise.resolve({ path: ["calls"] }) },
    );
    expect(callsRes.status).toBe(200);
    const forwardedHeaders = new Headers(fetchSpy.mock.calls[0][1]?.headers);
    expect(forwardedHeaders.get("X-API-Key")).toBe("server-op-secret");

    const ticketRes = await POST(
      new NextRequest("http://localhost:3000/api/ops/ops/ws-ticket", {
        method: "POST",
        headers: {
          Cookie: cookiePair,
          Origin: "http://localhost:3000",
          Host: "localhost:3000",
        },
      }),
      { params: Promise.resolve({ path: ["ops", "ws-ticket"] }) },
    );
    expect(ticketRes.status).toBe(200);

    const logoutRes = await authDELETE(
      new NextRequest("http://localhost:3000/api/ops-auth", {
        method: "DELETE",
        headers: { Origin: "http://localhost:3000", Host: "localhost:3000" },
      }),
    );
    expect(logoutRes.status).toBe(200);
    expect(logoutRes.headers.get("set-cookie")).toContain("Max-Age=0");
  });

  it("allows unauthenticated access in local mode when OPERATOR_API_KEY is unset", async () => {
    delete process.env.OPERATOR_API_KEY;
    const res = await authGET(new NextRequest("http://localhost:3000/api/ops-auth"));
    expect(await res.json()).toEqual({ authenticated: true, auth_required: false });
  });

  it("enforces scheme, mixed-case Host, and rejects file:/// origins in CSRF checks", async () => {
    const crossScheme = await POST(
      new NextRequest("http://localhost:3000/api/ops/admin/drain", {
        method: "POST",
        headers: {
          Authorization: "Bearer console-bearer-token",
          Origin: "https://localhost:3000",
          Host: "localhost:3000",
        },
      }),
      { params: Promise.resolve({ path: ["admin", "drain"] }) },
    );
    expect(crossScheme.status).toBe(403);

    const fileOrigin = await POST(
      new NextRequest("http://localhost:3000/api/ops/admin/drain", {
        method: "POST",
        headers: {
          Authorization: "Bearer console-bearer-token",
          Origin: "file:///",
          Host: "",
        },
      }),
      { params: Promise.resolve({ path: ["admin", "drain"] }) },
    );
    expect(fileOrigin.status).toBe(403);

    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ draining: true }), { status: 200 }),
    );
    const mixedCaseHost = await POST(
      new NextRequest("http://localhost:3000/api/ops/admin/drain", {
        method: "POST",
        headers: {
          Authorization: "Bearer console-bearer-token",
          Origin: "http://LOCALHOST:3000",
          Host: "LocalHost:3000",
        },
      }),
      { params: Promise.resolve({ path: ["admin", "drain"] }) },
    );
    expect(mixedCaseHost.status).toBe(200);
  });

  it("revokes timed HMAC session cookies immediately on DELETE /api/ops-auth", async () => {
    const loginRes = await authPOST(
      new NextRequest("http://localhost:3000/api/ops-auth", {
        method: "POST",
        headers: { Origin: "http://localhost:3000", Host: "localhost:3000" },
        body: JSON.stringify({ token: "console-bearer-token" }),
      }),
    );
    const cookiePair = (loginRes.headers.get("set-cookie") ?? "").split(";")[0];
    expect(cookiePair).toContain("=v2.");

    await authDELETE(
      new NextRequest("http://localhost:3000/api/ops-auth", {
        method: "DELETE",
        headers: {
          Cookie: cookiePair,
          Origin: "http://localhost:3000",
          Host: "localhost:3000",
        },
      }),
    );

    const reused = await GET(
      new NextRequest("http://localhost:3000/api/ops/calls", {
        headers: { Cookie: cookiePair },
      }),
      { params: Promise.resolve({ path: ["calls"] }) },
    );
    expect(reused.status).toBe(401);
  });

  it("fails closed with 503 in production when OPERATOR_API_KEY is unset", async () => {
    vi.stubEnv("NODE_ENV", "production");
    delete process.env.APP_ENV;
    delete process.env.OPERATOR_API_KEY;
    process.env.OPS_PROXY_TRUST_UPSTREAM_AUTH = "false";
    try {
      const authRes = await authGET(new NextRequest("http://localhost:3000/api/ops-auth"));
      expect(authRes.status).toBe(503);
      const proxyRes = await GET(
        new NextRequest("http://localhost:3000/api/ops/calls"),
        { params: Promise.resolve({ path: ["calls"] }) },
      );
      expect(proxyRes.status).toBe(503);
    } finally {
      vi.unstubAllEnvs();
    }
  });

  it("allowlists GET /api/ops/system/twiml-preview and requires auth", async () => {
    const denied = await GET(
      new NextRequest("http://localhost:3000/api/ops/system/twiml-preview"),
      { params: Promise.resolve({ path: ["system", "twiml-preview"] }) },
    );
    expect(denied.status).toBe(401);

    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ twiml: "<Response/>" }), { status: 200 }),
    );
    const allowed = await GET(
      new NextRequest("http://localhost:3000/api/ops/system/twiml-preview", {
        headers: { Authorization: "Bearer console-bearer-token" },
      }),
      { params: Promise.resolve({ path: ["system", "twiml-preview"] }) },
    );
    expect(allowed.status).toBe(200);
    expect(fetchSpy.mock.calls[0][0]).toBe("http://backend:8000/api/system/twiml-preview");
  });

  it("handles empty NEXT_PUBLIC_API_URL fallback and keeps frontend/.env.example parity", () => {
    expect(resolveApiBase("")).toBe("http://127.0.0.1:8000");
    expect(resolveApiBase("   ")).toBe("http://127.0.0.1:8000");
    expect(resolveApiBase("https://api.example.com///")).toBe("https://api.example.com");
    expect(toWsUrl("/ws/ops", "")).toBe("ws://127.0.0.1:8000/ws/ops");
    expect(toWsUrl("ws/ops", "HTTP://api.example.com/")).toBe("ws://api.example.com/ws/ops");
    expect(toWsUrl("/ws/ops", "https://api.example.com/")).toBe("wss://api.example.com/ws/ops");

    const examplePath = path.resolve(process.cwd(), ".env.example");
    const declaredKeys = new Set(
      readFileSync(examplePath, "utf8")
        .split(/\r?\n/)
        .map((line) => line.trim())
        .filter((line) => line && !line.startsWith("#") && line.includes("="))
        .map((line) => line.split("=", 1)[0].trim()),
    );
    for (const key of [
      "APP_ENV",
      "NEXT_PUBLIC_API_URL",
      "BACKEND_INTERNAL_URL",
      "OPERATOR_API_KEY",
      "CONSOLE_AUTH_TOKEN",
      "OPS_PROXY_TRUST_UPSTREAM_AUTH",
      "OPS_UPSTREAM_AUTH_HEADER",
      "OPS_TRUST_PROXY_HEADERS",
      "PUBLIC_APP_ORIGIN",
    ]) {
      expect(declaredKeys.has(key), `frontend/.env.example missing ${key}`).toBe(true);
    }
  });
});
