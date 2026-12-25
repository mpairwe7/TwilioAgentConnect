import { NextRequest, NextResponse } from "next/server";
import {
  getOperatorKey,
  isAuthMisconfigured,
  isCallerAuthorized,
  isSameOriginPost,
} from "@/lib/ops-auth";

function getBackendBase(): string {
  return (
    process.env.BACKEND_INTERNAL_URL?.trim() ||
    process.env.NEXT_PUBLIC_API_URL?.trim() ||
    "http://127.0.0.1:8000"
  ).replace(/\/$/, "");
}

const ALLOWED_GET_ROUTES = [
  /^system\/status$/,
  /^system\/twiml-preview$/,
  /^calls$/,
  /^calls\/[A-Za-z0-9_-]+$/,
  /^handoffs$/,
  /^evals\/scenarios$/,
  /^evals\/runs$/,
];

const ALLOWED_POST_ROUTES = [
  /^calls\/[A-Za-z0-9_-]+\/force-handoff$/,
  /^handoffs\/[A-Za-z0-9_-]+\/(?:claim|resolve)$/,
  /^evals\/run$/,
  /^admin\/drain$/,
  /^ops\/ws-ticket$/,
];

function isAllowedRoute(method: string, joinedPath: string): boolean {
  const patterns = method === "GET" ? ALLOWED_GET_ROUTES : ALLOWED_POST_ROUTES;
  return patterns.some((re) => re.test(joinedPath));
}

async function proxyRequest(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  if (isAuthMisconfigured()) {
    return NextResponse.json(
      { detail: "Operator authentication is not configured." },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
  if (!isCallerAuthorized(request)) {
    return NextResponse.json(
      { detail: "Operator authentication required." },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  }

  const { path } = await context.params;
  if (
    !path.length ||
    path.some((segment) => !/^[A-Za-z0-9._-]+$/.test(segment) || segment === "." || segment === "..")
  ) {
    return NextResponse.json({ detail: "Invalid API path." }, { status: 400 });
  }

  const joinedPath = path.join("/");
  if (!isAllowedRoute(request.method, joinedPath)) {
    return NextResponse.json({ detail: "Route not allowed." }, { status: 403 });
  }

  if (request.method === "POST" && !isSameOriginPost(request)) {
    return NextResponse.json({ detail: "Cross-origin POST rejected." }, { status: 403 });
  }

  const encodedPath = path.map((segment) => encodeURIComponent(segment)).join("/");
  const targetUrl = `${getBackendBase()}/api/${encodedPath}${request.nextUrl.search}`;

  const headers = new Headers();
  const contentType = request.headers.get("content-type");
  if (contentType) {
    headers.set("Content-Type", contentType);
  }
  const operatorKey = getOperatorKey();
  if (operatorKey) {
    headers.set("X-API-Key", operatorKey);
  }

  const body =
    request.method === "GET" || request.method === "HEAD" ? undefined : await request.text();

  try {
    const upstream = await fetch(targetUrl, {
      method: request.method,
      headers,
      body,
      cache: "no-store",
      redirect: "manual",
    });
    if (upstream.status === 204 || upstream.status === 205 || upstream.status === 304) {
      return new NextResponse(null, {
        status: upstream.status,
        headers: { "Cache-Control": "no-store" },
      });
    }
    const text = await upstream.text();
    const responseHeaders = new Headers({
      "Cache-Control": "no-store",
      "Content-Type": upstream.headers.get("content-type") || "application/json",
    });
    return new NextResponse(text, {
      status: upstream.status,
      headers: responseHeaders,
    });
  } catch {
    return NextResponse.json(
      { detail: "Backend proxy request failed." },
      { status: 502, headers: { "Cache-Control": "no-store" } },
    );
  }
}

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  return proxyRequest(request, context);
}

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  return proxyRequest(request, context);
}
