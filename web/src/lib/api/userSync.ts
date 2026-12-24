import { sessionAuthHeader } from "./userAuth";

async function syncFetch(path: string, init?: RequestInit): Promise<Response> {
  return fetch(path, {
    ...init,
    headers: {
      ...sessionAuthHeader(),
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
}

export interface SyncBootstrap {
  user_scope: string;
  display_name: string;
  server_time: number;
  favorites_count: number;
  blocklist_count: number;
  alerts_count: number;
  synced_at: number;
}

export async function getSyncBootstrap(): Promise<SyncBootstrap | null> {
  const res = await syncFetch("/api/v1/sync/bootstrap");
  if (!res.ok) return null;
  return res.json() as Promise<SyncBootstrap>;
}

export async function getRemoteFavorites(): Promise<string[]> {
  const res = await syncFetch("/api/v1/sync/favorites");
  if (!res.ok) return [];
  const data = (await res.json()) as { favorites?: string[] };
  return data.favorites ?? [];
}

export async function saveRemoteFavorites(favorites: string[]): Promise<void> {
  await syncFetch("/api/v1/sync/favorites", {
    method: "PUT",
    body: JSON.stringify({ favorites }),
  });
}

export interface BlocklistRow {
  id: number;
  name: string;
}

export async function getRemoteBlocklist(): Promise<BlocklistRow[]> {
  const res = await syncFetch("/api/v1/sync/blocklist");
  if (!res.ok) return [];
  const data = (await res.json()) as { rows?: BlocklistRow[] };
  return data.rows ?? [];
}

export async function saveRemoteBlocklist(rows: BlocklistRow[]): Promise<void> {
  await syncFetch("/api/v1/sync/blocklist", {
    method: "PUT",
    body: JSON.stringify({ rows }),
  });
}

export interface SyncPreferences {
  account_settings: Record<string, unknown>;
  theme_settings: Record<string, unknown>;
  live_price: Record<string, unknown>;
}

export async function getSyncPreferences(): Promise<SyncPreferences | null> {
  const res = await syncFetch("/api/v1/sync/preferences");
  if (!res.ok) return null;
  return res.json() as Promise<SyncPreferences>;
}

export async function saveSyncPreferences(
  prefs: Partial<SyncPreferences>
): Promise<void> {
  await syncFetch("/api/v1/sync/preferences", {
    method: "PUT",
    body: JSON.stringify(prefs),
  });
}
