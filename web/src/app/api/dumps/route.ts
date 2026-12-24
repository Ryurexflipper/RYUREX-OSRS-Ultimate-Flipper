import { type NextRequest, NextResponse } from "next/server";
import { blockLiveWithoutAuth, serverEngineHeaders } from "@/lib/publicBoundary";
import { fetchWithTimeout, isTimeoutError, timeoutResponse } from "@/lib/server/fetchWithTimeout";

const ENGINE_API_BASE = process.env.ENGINE_INTERNAL_URL || "http://127.0.0.1:3420";

export async function GET(request: NextRequest) {
  const blocked = blockLiveWithoutAuth(request, "Log in with your API key (get one with !apikey in the Ryurexflipper Discord).");
  if (blocked) return blocked;
  const search = request.nextUrl.search || "";
  let response: Response;
  try {
    response = await fetchWithTimeout(`${ENGINE_API_BASE}/api/v1/local/dumps${search}`, {
      headers: serverEngineHeaders(request),
      cache: "no-store",
    });
  } catch (error) {
    if (isTimeoutError(error)) return timeoutResponse("dumps");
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
        detail: "dumps API request failed",
      },
      { status: response.status },
    );
  }

  return NextResponse.json(payload);
}
