import { type NextRequest, NextResponse } from "next/server";
import { engineAuthHeaders } from "@/lib/publicBoundary";
import { fetchSyncedSnapshot, withSyncedMeta } from "@/lib/syncedSnapshot";
import { fetchWithTimeout, isTimeoutError, timeoutResponse } from "@/lib/server/fetchWithTimeout";

const ENGINE_API_BASE = process.env.ENGINE_INTERNAL_URL || "http://127.0.0.1:3420";

async function proxyJson(request: NextRequest, path: string, init?: RequestInit) {
  const initHeaders = new Headers(init?.headers || undefined);
  const forwardHeaders = engineAuthHeaders(request);
  if (forwardHeaders.Authorization && !initHeaders.has("Authorization")) {
    initHeaders.set("Authorization", forwardHeaders.Authorization);
  }
  if (forwardHeaders["X-API-Key"] && !initHeaders.has("X-API-Key")) {
    initHeaders.set("X-API-Key", forwardHeaders["X-API-Key"]);
  }
  let response: Response;
  try {
    response = await fetchWithTimeout(`${ENGINE_API_BASE}${path}`, {
      cache: "no-store",
      ...init,
      headers: initHeaders,
    });
  } catch (error) {
    if (isTimeoutError(error)) return timeoutResponse("slot-advisor");
    throw error;
  }

  // Some deployments may not have a staged slot-advisor source yet.
  // Keep the live UI usable with an empty payload instead of hard 404.
  if (response.status === 404 && (!init?.method || init.method === "GET")) {
    return NextResponse.json({ status: "ok", character: "", offers: [], count: 0, free_slots: 0, generated_at: 0 });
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
        detail: "slot-advisor API request failed",
      },
      { status: response.status },
    );
  }

  return NextResponse.json(payload);
}

export async function GET(request: NextRequest) {
  const search = request.nextUrl.search || "";
  if (!search) {
    // Your RuneLite plugin's live slots come first: they are sent every few seconds. The desktop client's pushed
    // snapshot only updates when that app runs, so it used to hide the plugin's newer picture.
    const live = await proxyJson(request, "/api/v1/local/gui/slot-advisor");
    try {
      const body = (await live.clone().json()) as { source?: string; offers?: unknown[] };
      // An empty plugin feed is the truth too (nothing in the Grand Exchange): never swap it for an old desktop snapshot.
      if (live.ok && body.source === "ryurex-plugin" && Array.isArray(body.offers)) {
        return live;
      }
    } catch {
      // fall through to the synced snapshot
    }
    const synced = await fetchSyncedSnapshot(request, "slot_advisor");
    if (synced) {
      return NextResponse.json(withSyncedMeta(synced));
    }
    return live;
  }
  return proxyJson(request, `/api/v1/local/gui/slot-advisor${search}`);
}
