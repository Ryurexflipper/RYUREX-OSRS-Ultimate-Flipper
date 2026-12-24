import { type NextRequest, NextResponse } from "next/server";
import { blockLivePublicAccess, engineAuthHeaders } from "@/lib/publicBoundary";
import { fetchWithTimeout, isTimeoutError, timeoutResponse } from "@/lib/server/fetchWithTimeout";

const ENGINE_API_BASE = process.env.ENGINE_INTERNAL_URL || "http://127.0.0.1:3420";

async function proxyIntelligence(request: NextRequest, path: string, init?: RequestInit) {
  // Merge headers: spreading `init` after `headers` used to replace the auth headers with init's own
  // (Content-Type only), so POST /hide reached the engine without a key and got 401.
  let response: Response;
  try {
    response = await fetchWithTimeout(`${ENGINE_API_BASE}${path}`, {
      cache: "no-store",
      ...init,
      headers: {
        ...engineAuthHeaders(request),
        ...((init?.headers as Record<string, string> | undefined) ?? {}),
      },
    });
  } catch (error) {
    if (isTimeoutError(error)) return timeoutResponse("intelligence");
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
        detail: "intelligence API request failed",
      },
      { status: response.status },
    );
  }

  return NextResponse.json(payload);
}

export async function GET(request: NextRequest) {
  const search = request.nextUrl.search || "";
  return proxyIntelligence(request, `/api/v1/local/intelligence${search}`);
}

export async function POST(request: NextRequest) {
  const sharedBlock = blockLivePublicAccess(request, "shared intelligence hide state is operator-only on live; hidden rows are stored per user");
  if (sharedBlock) return sharedBlock;
  const body = await request.text();
  return proxyIntelligence(request, "/api/v1/local/intelligence/hide", {
    method: "POST",
    headers: {
      "Content-Type": request.headers.get("content-type") || "application/json",
    },
    body,
  });
}
