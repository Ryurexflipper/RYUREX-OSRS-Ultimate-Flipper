import { type NextRequest, NextResponse } from "next/server";
import { blockLiveWithoutAuth, engineAuthHeaders } from "@/lib/publicBoundary";
import { fetchWithTimeout, isTimeoutError, timeoutResponse } from "@/lib/server/fetchWithTimeout";

const ENGINE_API_BASE = process.env.ENGINE_INTERNAL_URL || "http://127.0.0.1:3420";

export async function GET(request: NextRequest) {
  const blocked = blockLiveWithoutAuth(request, "config API requires authentication on live");
  if (blocked) {
    return blocked;
  }
  let response: Response;
  try {
    response = await fetchWithTimeout(`${ENGINE_API_BASE}/api/v1/local/config`, {
      headers: engineAuthHeaders(request),
      cache: "no-store",
    });
  } catch (error) {
    if (isTimeoutError(error)) return timeoutResponse("config");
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
        detail: "config API request failed",
      },
      { status: response.status },
    );
  }

  return NextResponse.json(payload);
}

export async function POST(request: NextRequest) {
  const blocked = blockLiveWithoutAuth(request, "config API writes require authentication on live");
  if (blocked) {
    return blocked;
  }
  const body = await request.text();
  let response: Response;
  try {
    response = await fetchWithTimeout(`${ENGINE_API_BASE}/api/v1/local/config`, {
      method: "POST",
      headers: {
        ...engineAuthHeaders(request),
        "Content-Type": request.headers.get("content-type") || "application/json",
      },
      body,
      cache: "no-store",
    });
  } catch (error) {
    if (isTimeoutError(error)) return timeoutResponse("config");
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
        detail: "config API request failed",
      },
      { status: response.status },
    );
  }

  return NextResponse.json(payload);
}
