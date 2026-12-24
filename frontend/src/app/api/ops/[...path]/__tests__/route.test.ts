import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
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
});
