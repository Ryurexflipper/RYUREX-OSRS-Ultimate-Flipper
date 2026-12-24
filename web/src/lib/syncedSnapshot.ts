import { engineAuthHeaders } from "@/lib/publicBoundary";

const ENGINE_API_BASE = process.env.ENGINE_INTERNAL_URL || "http://127.0.0.1:3420";

export type SnapshotKind = "analytics" | "slot_advisor";

export interface SyncedSnapshot {
  payload: Record<string, unknown>;
  generatedAt: number;
  syncedAt: number;
}

/**
 * The signed-in user's own analytics / slot-advisor result, as pushed by their desktop client. Server-side only.
 * Returns null when the request carries no key, the user has not synced yet, or the engine cannot be reached, so
 * callers fall back to the shared instance's live result.
 */
export async function fetchSyncedSnapshot(request: Request, kind: SnapshotKind): Promise<SyncedSnapshot | null> {
  const headers = engineAuthHeaders(request);
  if (!headers.Authorization && !headers["X-API-Key"]) return null;
  try {
    const response = await fetch(`${ENGINE_API_BASE}/api/v1/sync/gui-snapshot/my?kind=${kind}`, {
      headers,
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    if (!response.ok) return null;
    const body = (await response.json()) as Record<string, unknown>;
    if (!body.available || !body.payload || typeof body.payload !== "object") return null;
    return {
      payload: body.payload as Record<string, unknown>,
      generatedAt: Number(body.generated_at || 0),
      syncedAt: Number(body.synced_at || 0),
    };
  } catch {
    return null;
  }
}

export function withSyncedMeta(snapshot: SyncedSnapshot): Record<string, unknown> {
  return { ...snapshot.payload, source: "synced-client", synced_at: snapshot.syncedAt, generated_at: snapshot.generatedAt };
}
