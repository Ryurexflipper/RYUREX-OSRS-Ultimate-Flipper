import { NextResponse } from "next/server";
import { isLiveHostname } from "@/lib/siteMode";

function normalizedHeaderHost(headers: Headers): string {
  // Only the Host header: nginx overwrites it, whereas X-Forwarded-Host could be chosen by the caller to pretend
  // the request is local and skip the live-site auth gate.
  return String(headers.get("host") || "")
    .split(",", 1)[0]
    .trim()
    .split(":", 1)[0]
    .trim()
    .toLowerCase();
}

export function requestHostnameFromRequest(request: Request): string {
  return normalizedHeaderHost(request.headers);
}

export function isLivePublicRequest(request: Request): boolean {
  return isLiveHostname(requestHostnameFromRequest(request));
}

export function blockLivePublicAccess(request: Request, detail: string) {
  if (!isLivePublicRequest(request)) {
    return null;
  }

  return NextResponse.json(
    {
      status: "forbidden",
      detail,
    },
    { status: 403 },
  );
}

/** On live, require a Bearer token; on local, always pass through. */
export function blockLiveWithoutAuth(request: Request, detail: string) {
  if (!isLivePublicRequest(request)) {
    return null;
  }
  const auth = request.headers.get("authorization") || "";
  if (auth.toLowerCase().startsWith("bearer ") && auth.length > 7) {
    return null;
  }
  return NextResponse.json({ status: "forbidden", detail }, { status: 403 });
}

/** Server-side engine auth: forwards client auth if present, falls back to ENGINE_INTERNAL_API_KEY. */
export function serverEngineHeaders(request?: Request): Record<string, string> {
  const clientAuth = request?.headers.get("authorization") || "";
  const clientApiKey = request?.headers.get("x-api-key") || "";
  if ((clientAuth || clientApiKey) && request) {
    return engineAuthHeaders(request);
  }
  const serverKey = process.env.ENGINE_INTERNAL_API_KEY || "";
  if (serverKey) {
    return { Authorization: `Bearer ${serverKey}`, "X-API-Key": serverKey };
  }
  return {};
}

/** Extract Authorization header from incoming request for engine forwarding. */
export function engineAuthHeaders(request: Request): Record<string, string> {
  const auth = request.headers.get("authorization") || "";
  const apiKey = request.headers.get("x-api-key") || "";

  if (auth && apiKey) {
    return { Authorization: auth, "X-API-Key": apiKey };
  }
  if (auth) {
    const trimmed = auth.trim();
    if (trimmed.toLowerCase().startsWith("bearer ")) {
      const token = trimmed.slice(7).trim();
      if (token) {
        return { Authorization: trimmed, "X-API-Key": token };
      }
    }
    return { Authorization: trimmed };
  }
  if (apiKey) {
    return { "X-API-Key": apiKey };
  }
  return {};
}
