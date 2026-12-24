import { type NextRequest, NextResponse } from "next/server";
import { serverEngineHeaders } from "@/lib/publicBoundary";
import { fetchWithTimeout, isTimeoutError, timeoutResponse } from "@/lib/server/fetchWithTimeout";

const ENGINE_API_BASE = process.env.ENGINE_INTERNAL_URL || "http://127.0.0.1:3420";

// Read-only OSRS item directory — public-safe (see VPS/PUBLIC_API_BOUNDARY.md
// carve-out). Server engine-key fallback so anonymous public visitors can read it.
export async function GET(request: NextRequest) {
  const search = request.nextUrl.search || "";
  let response: Response;
  try {
    response = await fetchWithTimeout(`${ENGINE_API_BASE}/api/v1/local/item-list${search}`, {
      headers: serverEngineHeaders(request),
      cache: "no-store",
    });
  } catch (error) {
    if (isTimeoutError(error)) return timeoutResponse("item-list");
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
        detail: "item-list API request failed",
      },
      { status: response.status },
    );
  }

  return NextResponse.json(payload);
}
