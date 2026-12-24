import { createHash, createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import { NextRequest } from "next/server";

export const OPS_SESSION_COOKIE = "aegis_ops_session";

const MAX_REVOKED_NONCES = 2048;
const revokedNonces = new Map<string, number>();

export function getOperatorKey(): string {
  return process.env.OPERATOR_API_KEY?.trim() || "";
}

export function getExpectedConsoleToken(): string {
  return process.env.CONSOLE_AUTH_TOKEN?.trim() || getOperatorKey();
}

export function isAuthMisconfigured(): boolean {
  return (
    process.env.NODE_ENV === "production" &&
    process.env.APP_ENV !== "local" &&
    !getOperatorKey() &&
    process.env.OPS_PROXY_TRUST_UPSTREAM_AUTH !== "true"
  );
}

export function isAuthRequired(): boolean {
  return Boolean(getOperatorKey()) && process.env.OPS_PROXY_TRUST_UPSTREAM_AUTH !== "true";
}

function sha256(value: string): Buffer {
  return createHash("sha256").update(value).digest();
}

export function safeEquals(a: string, b: string): boolean {
  return timingSafeEqual(sha256(a), sha256(b));
}

function pruneRevokedNonces(nowSec: number): void {
  for (const [nonce, exp] of revokedNonces.entries()) {
    if (exp <= nowSec) {
      revokedNonces.delete(nonce);
    }
  }
  while (revokedNonces.size > MAX_REVOKED_NONCES) {
    const oldestKey = revokedNonces.keys().next().value;
    if (oldestKey === undefined) break;
    revokedNonces.delete(oldestKey);
  }
}

function signSessionPayload(payload: string, secret: string): string {
  return createHmac("sha256", secret).update(payload).digest("hex");
}

export function createSessionCookieValue(secret: string, ttlSeconds = 60 * 60 * 12): string {
  const exp = Math.floor(Date.now() / 1000) + ttlSeconds;
  const nonce = randomBytes(16).toString("hex");
  const payload = `v2.${exp}.${nonce}`;
  const sig = signSessionPayload(payload, secret);
  return `${payload}.${sig}`;
}

function parseSessionCookie(
  cookieValue: string,
): { exp: number; nonce: string; sig: string; payload: string } | null {
  const parts = cookieValue.split(".");
  if (parts.length !== 4 || parts[0] !== "v2") return null;
  const exp = Number(parts[1]);
  const nonce = parts[2];
  const sig = parts[3];
  if (!Number.isInteger(exp) || exp <= 0) return null;
  if (!/^[a-f0-9]{32}$/.test(nonce) || !/^[a-f0-9]{64}$/.test(sig)) return null;
  return { exp, nonce, sig, payload: `${parts[0]}.${parts[1]}.${parts[2]}` };
}

export function verifySessionCookieValue(cookieValue: string, secret: string): boolean {
  const parsed = parseSessionCookie(cookieValue);
  if (!parsed) return false;
  const nowSec = Math.floor(Date.now() / 1000);
  pruneRevokedNonces(nowSec);
  if (parsed.exp <= nowSec) return false;
  if (revokedNonces.has(parsed.nonce)) return false;
  const expectedSig = signSessionPayload(parsed.payload, secret);
  return safeEquals(parsed.sig, expectedSig);
}

export function revokeSessionCookieValue(cookieValue: string): void {
  const parsed = parseSessionCookie(cookieValue);
  if (!parsed) return;
  const nowSec = Math.floor(Date.now() / 1000);
  if (parsed.exp > nowSec) {
    revokedNonces.set(parsed.nonce, parsed.exp);
  }
  pruneRevokedNonces(nowSec);
}

export function isCallerAuthorized(request: NextRequest): boolean {
  if (isAuthMisconfigured()) return false;
  if (process.env.OPS_PROXY_TRUST_UPSTREAM_AUTH === "true") {
    const requiredHeader = process.env.OPS_UPSTREAM_AUTH_HEADER?.trim();
    if (!requiredHeader) return true;
    return Boolean(request.headers.get(requiredHeader)?.trim());
  }
  if (!isAuthRequired()) return true;
  const expected = getExpectedConsoleToken();
  const authHeader = request.headers.get("authorization") || "";
  if (authHeader.startsWith("Bearer ")) {
    const token = authHeader.slice("Bearer ".length).trim();
    if (token && safeEquals(token, expected)) return true;
  }
  const cookieToken = request.cookies.get(OPS_SESSION_COOKIE)?.value || "";
  if (cookieToken && verifySessionCookieValue(cookieToken, expected)) return true;
  return false;
}

export function isSecureRequest(request: NextRequest): boolean {
  if (process.env.OPS_TRUST_PROXY_HEADERS === "true") {
    const forwarded = request.headers.get("x-forwarded-proto");
    if (forwarded) {
      const hops = forwarded
        .split(",")
        .map((part) => part.trim().toLowerCase())
        .filter(Boolean);
      if (hops.length > 0) {
        return hops[hops.length - 1] === "https";
      }
    }
  }
  return request.nextUrl.protocol === "https:";
}

export function isSameOriginPost(request: NextRequest): boolean {
  const origin = request.headers.get("origin");
  if (!origin) return false;
  try {
    const parsedOrigin = new URL(origin);
    if (
      (parsedOrigin.protocol !== "http:" && parsedOrigin.protocol !== "https:") ||
      !parsedOrigin.host
    ) {
      return false;
    }
    const publicOrigin = process.env.PUBLIC_APP_ORIGIN?.trim();
    if (publicOrigin) {
      return parsedOrigin.origin.toLowerCase() === new URL(publicOrigin).origin.toLowerCase();
    }
    const expectedHost = (request.headers.get("host") || request.nextUrl.host)
      .trim()
      .toLowerCase();
    if (!expectedHost) return false;
    const expectedProto = isSecureRequest(request) ? "https:" : "http:";
    return (
      parsedOrigin.protocol === expectedProto && parsedOrigin.host.toLowerCase() === expectedHost
    );
  } catch {
    return false;
  }
}
