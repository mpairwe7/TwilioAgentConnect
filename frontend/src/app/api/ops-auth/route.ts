import { NextRequest, NextResponse } from "next/server";
import {
  OPS_SESSION_COOKIE,
  createSessionCookieValue,
  getExpectedConsoleToken,
  isAuthMisconfigured,
  isAuthRequired,
  isCallerAuthorized,
  isSameOriginPost,
  isSecureRequest,
  revokeSessionCookieValue,
  safeEquals,
} from "@/lib/ops-auth";

const SESSION_MAX_AGE_SECONDS = 60 * 60 * 12;

function misconfiguredResponse(): NextResponse {
  return NextResponse.json(
    { detail: "Operator authentication is not configured." },
    { status: 503, headers: { "Cache-Control": "no-store" } },
  );
}

export async function GET(request: NextRequest): Promise<NextResponse> {
  if (isAuthMisconfigured()) {
    return misconfiguredResponse();
  }
  return NextResponse.json(
    {
      authenticated: isCallerAuthorized(request),
      auth_required: isAuthRequired(),
    },
    { headers: { "Cache-Control": "no-store" } },
  );
}

export async function POST(request: NextRequest): Promise<NextResponse> {
  if (isAuthMisconfigured()) {
    return misconfiguredResponse();
  }
  if (!isSameOriginPost(request)) {
    return NextResponse.json(
      { detail: "Cross-origin POST rejected." },
      { status: 403, headers: { "Cache-Control": "no-store" } },
    );
  }
  if (!isAuthRequired()) {
    return NextResponse.json(
      { authenticated: true, auth_required: false },
      { headers: { "Cache-Control": "no-store" } },
    );
  }

  let body: { token?: unknown };
  try {
    body = (await request.json()) as { token?: unknown };
  } catch {
    return NextResponse.json(
      { detail: "Invalid JSON payload." },
      { status: 400, headers: { "Cache-Control": "no-store" } },
    );
  }

  const expected = getExpectedConsoleToken();
  const provided = typeof body.token === "string" ? body.token.trim() : "";
  if (!provided || !safeEquals(provided, expected)) {
    return NextResponse.json(
      { detail: "Invalid operator token." },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  }

  const response = NextResponse.json(
    { authenticated: true, auth_required: true },
    { headers: { "Cache-Control": "no-store" } },
  );
  response.cookies.set(OPS_SESSION_COOKIE, createSessionCookieValue(expected, SESSION_MAX_AGE_SECONDS), {
    httpOnly: true,
    sameSite: "lax",
    secure: isSecureRequest(request),
    path: "/",
    maxAge: SESSION_MAX_AGE_SECONDS,
  });
  return response;
}

export async function DELETE(request: NextRequest): Promise<NextResponse> {
  if (isAuthMisconfigured()) {
    return misconfiguredResponse();
  }
  if (!isSameOriginPost(request)) {
    return NextResponse.json(
      { detail: "Cross-origin DELETE rejected." },
      { status: 403, headers: { "Cache-Control": "no-store" } },
    );
  }
  revokeSessionCookieValue(request.cookies.get(OPS_SESSION_COOKIE)?.value || "");
  const response = NextResponse.json(
    { authenticated: false, auth_required: isAuthRequired() },
    { headers: { "Cache-Control": "no-store" } },
  );
  response.cookies.set(OPS_SESSION_COOKIE, "", {
    httpOnly: true,
    sameSite: "lax",
    secure: isSecureRequest(request),
    path: "/",
    maxAge: 0,
  });
  return response;
}
