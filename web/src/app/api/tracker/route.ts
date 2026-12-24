import { type NextRequest, NextResponse } from "next/server";
import { blockLiveWithoutAuth, engineAuthHeaders } from "@/lib/publicBoundary";
import { fetchWithTimeout, isTimeoutError, timeoutResponse } from "@/lib/server/fetchWithTimeout";

const ENGINE_API_BASE = process.env.ENGINE_INTERNAL_URL || "http://127.0.0.1:3420";

// The signed-in user's own synced flip tracker (rows pushed by their desktop client). The engine's
// /api/v1/local/* routes are default-denied at the public ingress, so the browser reaches this one through the
// website. Only the caller's own key is forwarded: there is deliberately no server-key fallback, so an anonymous
// visitor can never read anyone's flips.
export async function GET(request: NextRequest) {
  const blocked = blockLiveWithoutAuth(request, "flip tracker requires authentication on live");
  if (blocked) {
    return blocked;
  }
  const search = request.nextUrl.search || "";
  let response: Response;
  try {
    response = await fetchWithTimeout(`${ENGINE_API_BASE}/api/v1/local/flip-tracker${search}`, {
      headers: engineAuthHeaders(request),
      cache: "no-store",
    });
  } catch (error) {
    if (isTimeoutError(error)) return timeoutResponse("flip tracker");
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
      (payload && typeof payload === "object") ? payload : { status: "error", detail: "flip tracker request failed" },
      { status: response.status },
    );
  }
  return NextResponse.json(payload);
}
