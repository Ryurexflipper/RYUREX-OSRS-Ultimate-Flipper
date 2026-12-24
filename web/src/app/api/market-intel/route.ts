import { type NextRequest, NextResponse } from "next/server";
import { blockLiveWithoutAuth, engineAuthHeaders } from "@/lib/publicBoundary";
import { fetchWithTimeout, isTimeoutError, timeoutResponse } from "@/lib/server/fetchWithTimeout";

const ENGINE_API_BASE = process.env.ENGINE_INTERNAL_URL || "http://127.0.0.1:3420";

async function proxyMarketIntel(request: NextRequest, path: string, init?: RequestInit) {
  let response: Response;
  try {
    response = await fetchWithTimeout(`${ENGINE_API_BASE}${path}`, {
      cache: "no-store",
      ...init,
      headers: { ...engineAuthHeaders(request), ...(init?.headers as Record<string, string> | undefined) },
    });
  } catch (error) {
    if (isTimeoutError(error)) return timeoutResponse("market-intel");
    throw error;
  }

  // Some VPS engine deployments do not ship market-intel yet, or still keep it local-only.
  // Keep live UI functional with an empty dataset instead of hard 403/404. An anonymous visitor (401) also gets an empty list.
  if ((response.status === 404 || response.status === 403 || response.status === 401) && (!init?.method || init.method === "GET")) {
    return NextResponse.json({ signals: [] });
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
        detail: "market-intel API request failed",
      },
      { status: response.status },
    );
  }

  return NextResponse.json(payload);
}

export async function GET(request: NextRequest) {
  const search = request.nextUrl.search || "";
  return proxyMarketIntel(request, `/api/v1/local/market-intel${search}`);
}

export async function POST(request: NextRequest) {
  const blocked = blockLiveWithoutAuth(request, "market-intel writes require an API key");
  if (blocked) return blocked;
  const body = await request.text();
  return proxyMarketIntel(request, "/api/v1/local/market-intel", {
    method: "POST",
    headers: {
      "Content-Type": request.headers.get("content-type") || "application/json",
    },
    body,
  });
}
