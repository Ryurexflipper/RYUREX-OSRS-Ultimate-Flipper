import { type NextRequest, NextResponse } from "next/server";
import { blockLiveWithoutAuth, engineAuthHeaders } from "@/lib/publicBoundary";
import { fetchWithTimeout, isTimeoutError, timeoutResponse } from "@/lib/server/fetchWithTimeout";

const ENGINE_API_BASE = process.env.ENGINE_INTERNAL_URL || "http://127.0.0.1:3420";

/** The watchlist and price alerts the RuneLite plugin keeps on the signed-in account (read-only). */
export async function GET(request: NextRequest) {
  const blocked = blockLiveWithoutAuth(request, "plugin lists require authentication on live");
  if (blocked) {
    return blocked;
  }
  try {
    const response = await fetchWithTimeout(`${ENGINE_API_BASE}/api/v1/sync/plugin-lists/my`, {
      headers: engineAuthHeaders(request),
      cache: "no-store",
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      return NextResponse.json(
        payload && typeof payload === "object" ? payload : { status: "error", detail: "plugin lists request failed" },
        { status: response.status },
      );
    }
    return NextResponse.json(payload);
  } catch (error) {
    if (isTimeoutError(error)) return timeoutResponse("plugin lists");
    return NextResponse.json(
      { status: "error", detail: error instanceof Error ? error.message : "plugin lists request failed" },
      { status: 500 },
    );
  }
}
