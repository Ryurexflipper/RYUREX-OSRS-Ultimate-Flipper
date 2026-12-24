import { type NextRequest, NextResponse } from "next/server";
import { blockLiveWithoutAuth, engineAuthHeaders } from "@/lib/publicBoundary";
import { fetchWithTimeout, isTimeoutError, timeoutResponse } from "@/lib/server/fetchWithTimeout";

const ENGINE_API_BASE = process.env.ENGINE_INTERNAL_URL || "http://127.0.0.1:3420";

async function proxyWebConfig(request: NextRequest, path: string, init?: RequestInit) {
  const initHeaders = new Headers(init?.headers || undefined);
  const authHeaders = engineAuthHeaders(request);
  if (authHeaders.Authorization && !initHeaders.has("Authorization")) {
    initHeaders.set("Authorization", authHeaders.Authorization);
  }
  if (!initHeaders.has("Content-Type")) {
    initHeaders.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetchWithTimeout(`${ENGINE_API_BASE}${path}`, {
      ...init,
      headers: initHeaders,
      cache: "no-store",
    });
  } catch (error) {
    if (isTimeoutError(error)) return timeoutResponse("web-config");
    throw error;
  }

  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    return NextResponse.json(
      (payload && typeof payload === "object") ? payload : {
        status: "error",
        detail: "web-config API request failed",
      },
      { status: response.status },
    );
  }

  return NextResponse.json((payload && typeof payload === "object") ? payload : {});
}

export async function GET(request: NextRequest) {
  const blocked = blockLiveWithoutAuth(request, "web-config API requires authentication on live");
  if (blocked) {
    return blocked;
  }
  return proxyWebConfig(request, "/api/v1/sync/web-config/my");
}

export async function POST(request: NextRequest) {
  const blocked = blockLiveWithoutAuth(request, "web-config writes require authentication on live");
  if (blocked) {
    return blocked;
  }
  const body = await request.text();
  return proxyWebConfig(request, "/api/v1/sync/web-config/push", {
    method: "POST",
    body,
    headers: {
      "Content-Type": request.headers.get("content-type") || "application/json",
    },
  });
}
