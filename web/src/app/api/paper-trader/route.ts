import { type NextRequest, NextResponse } from "next/server";
import { blockLivePublicAccess, engineAuthHeaders } from "@/lib/publicBoundary";
import { fetchWithTimeout, isTimeoutError, timeoutResponse } from "@/lib/server/fetchWithTimeout";

const ENGINE_API_BASE = process.env.ENGINE_INTERNAL_URL || "http://127.0.0.1:3420";

// Paper trading is not offered on the public site. Local web and the desktop GUI read the local engine's
// paper trader data.
export async function GET(request: NextRequest) {
  const blocked = blockLivePublicAccess(request, "paper trader is not available on the public site");
  if (blocked) {
    return blocked;
  }
  try {
    const response = await fetchWithTimeout(`${ENGINE_API_BASE}/api/v1/local/gui/paper-trader${request.nextUrl.search || ""}`, {
      headers: engineAuthHeaders(request),
      cache: "no-store",
    });
    const payload = await response.json().catch(() => ({}));
    return NextResponse.json(payload, { status: response.status });
  } catch (error) {
    if (isTimeoutError(error)) return timeoutResponse("paper-trader");
    return NextResponse.json(
      { status: "error", detail: error instanceof Error ? error.message : "paper-trader request failed" },
      { status: 502 },
    );
  }
}
