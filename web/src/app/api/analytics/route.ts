import { type NextRequest, NextResponse } from "next/server";
import { blockLiveWithoutAuth, serverEngineHeaders } from "@/lib/publicBoundary";
import { fetchSyncedSnapshot, withSyncedMeta } from "@/lib/syncedSnapshot";
import { fetchWithTimeout, isTimeoutError, timeoutResponse } from "@/lib/server/fetchWithTimeout";

const ENGINE_API_BASE = process.env.ENGINE_INTERNAL_URL || "http://127.0.0.1:3420";

// Read-only OSRS market signal — public-safe (see VPS/PUBLIC_API_BOUNDARY.md
// carve-out, matches /api/dumps). Server engine-key fallback so anonymous
// public visitors can read it.
export async function GET(request: NextRequest) {
  const blocked = blockLiveWithoutAuth(request, "Log in with your API key (get one with !apikey in the Ryurexflipper Discord).");
  if (blocked) return blocked;
  const search = request.nextUrl.search || "";
  // A signed-in user who has a desktop client syncing sees their own analytics; custom scan parameters still run
  // live on the shared instance.
  if (!search) {
    const synced = await fetchSyncedSnapshot(request, "analytics");
    if (synced) {
      return NextResponse.json(withSyncedMeta(synced));
    }
  }
  let response: Response;
  try {
    response = await fetchWithTimeout(`${ENGINE_API_BASE}/api/v1/local/gui/analytics${search}`, {
      headers: serverEngineHeaders(request),
      cache: "no-store",
      timeoutMs: 20000, // analytics computes on the engine; about 5 s live on 2026-12-22
    });
  } catch (error) {
    if (isTimeoutError(error)) return timeoutResponse("analytics");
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
        detail: "analytics API request failed",
      },
      { status: response.status },
    );
  }

  return NextResponse.json(payload);
}
