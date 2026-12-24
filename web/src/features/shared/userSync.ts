import {
  getRemoteFavorites,
  getRemoteItemAlerts,
  getItemAlerts,
  getLocalFavorites,
  saveRemoteFavorites,
  saveRemoteItemAlerts,
  setItemAlerts,
  setLocalFavorites,
  type SyncedWebConfigPayload,
} from "@/lib/api/dashboard";
import { favoriteKey, mergeThreeWay, readSyncBase, writeSyncBase } from "@/lib/listMerge";
import type { AlertRow } from "@/lib/schemas/alerts";

export const USER_SYNC_STORAGE_KEY = "ryurex_user_sync:v1";
export const FAVORITES_STORAGE_KEY = "ryurex_lp_favorites:v1";
export const LEGACY_FAVORITES_STORAGE_KEY = "ryurex_lp_favorites";

export type UserSyncState = {
  favorites: string[];
  alerts: AlertRow[];
};

export function normalizeFavorites(input: unknown): string[] {
  if (!Array.isArray(input)) {
    return [];
  }
  return Array.from(new Set(input.filter((value): value is string => typeof value === "string").map((value) => value.trim()).filter(Boolean)));
}

export function normalizeAlerts(input: unknown): AlertRow[] {
  if (!Array.isArray(input)) {
    return [];
  }
  const seen = new Set<string>();
  const rows: AlertRow[] = [];
  for (const value of input) {
    if (!value || typeof value !== "object") {
      continue;
    }
    const row = value as AlertRow;
    const itemId = Number(row.item_id || 0);
    const itemName = String(row.item_name || row.name || "").trim();
    const dedupeKey = itemId > 0 ? `id:${itemId}` : `name:${itemName.toLowerCase()}`;
    if (!itemName && itemId <= 0) {
      continue;
    }
    if (seen.has(dedupeKey)) {
      continue;
    }
    seen.add(dedupeKey);
    rows.push({
      ...row,
      item_id: itemId > 0 ? itemId : row.item_id ?? null,
      item_name: itemName || row.item_name || row.name || null,
      name: itemName || row.name || row.item_name || null,
      conditions: Array.isArray(row.conditions) ? row.conditions : [],
      enabled: row.enabled ?? true,
      hits: row.hits ?? 0,
      last_hit: row.last_hit ?? null,
    });
  }
  return rows;
}

export function loadBrowserUserSyncState(): UserSyncState {
  if (typeof window === "undefined") {
    return { favorites: [], alerts: [] };
  }

  try {
    const parsed = JSON.parse(window.localStorage.getItem(USER_SYNC_STORAGE_KEY) || "null") as Partial<UserSyncState> | null;
    const favorites = normalizeFavorites(parsed?.favorites);
    const alerts = normalizeAlerts(parsed?.alerts);
    if (favorites.length > 0 || alerts.length > 0) {
      syncLegacyFavoriteKeys(favorites);
      return { favorites, alerts };
    }
  } catch {
    // fall through to legacy keys
  }

  const favorites = loadBrowserFavorites();
  return { favorites, alerts: [] };
}

export function loadBrowserFavorites(): string[] {
  if (typeof window === "undefined") {
    return [];
  }
  try {
    const current = normalizeFavorites(JSON.parse(window.localStorage.getItem(FAVORITES_STORAGE_KEY) || "[]"));
    if (current.length > 0) {
      return current;
    }
    const legacy = normalizeFavorites(JSON.parse(window.localStorage.getItem(LEGACY_FAVORITES_STORAGE_KEY) || "[]"));
    if (legacy.length > 0) {
      syncLegacyFavoriteKeys(legacy);
      return legacy;
    }
  } catch {
    return [];
  }
  return [];
}

export function saveBrowserUserSyncState(partial: Partial<UserSyncState>): UserSyncState {
  const current = loadBrowserUserSyncState();
  const next: UserSyncState = {
    favorites: normalizeFavorites(partial.favorites ?? current.favorites),
    alerts: normalizeAlerts(partial.alerts ?? current.alerts),
  };

  if (typeof window !== "undefined") {
    try {
      window.localStorage.setItem(USER_SYNC_STORAGE_KEY, JSON.stringify(next));
      syncLegacyFavoriteKeys(next.favorites);
    } catch {
      // Ignore localStorage restrictions.
    }
  }

  return next;
}

export async function loadLocalUserSyncState(): Promise<UserSyncState> {
  const [favoritesPayload, alertsPayload] = await Promise.allSettled([getLocalFavorites(), getItemAlerts()]);
  const favorites = favoritesPayload.status === "fulfilled"
    ? normalizeFavorites(favoritesPayload.value.favorites)
    : [];
  const alerts = alertsPayload.status === "fulfilled"
    ? normalizeAlerts((alertsPayload.value as Record<string, unknown>).alerts)
    : [];
  return { favorites, alerts };
}

export async function saveLocalUserSyncState(state: Partial<UserSyncState>) {
  const ops: Promise<unknown>[] = [];
  if (state.favorites) {
    ops.push(setLocalFavorites(normalizeFavorites(state.favorites)));
  }
  if (state.alerts) {
    ops.push(setItemAlerts(normalizeAlerts(state.alerts) as Array<Record<string, unknown>>));
  }
  await Promise.all(ops);
}

export async function loadRemoteUserSyncState(): Promise<UserSyncState> {
  // Compose the head-owned per-user resource routes (favorites + item-alerts).
  // The old aggregate web-config path mapped to /api/v1/sync/preferences on the
  // per-user token path, which does NOT carry favorites/alerts.
  const [favorites, alerts] = await Promise.all([
    loadRemoteFavoritesState(),
    loadRemoteAlertsState(),
  ]);
  return { favorites, alerts };
}

export async function saveRemoteUserSyncState(state: UserSyncState): Promise<UserSyncState> {
  const [favorites, alerts] = await Promise.all([
    saveRemoteFavoritesState(state.favorites),
    saveRemoteAlertsState(state.alerts),
  ]);
  return { favorites, alerts };
}

export function buildRemoteUserSyncPayload(state: Partial<UserSyncState>): SyncedWebConfigPayload {
  const payload: SyncedWebConfigPayload = {};
  if (state.favorites) {
    payload.favorites = normalizeFavorites(state.favorites);
  }
  if (state.alerts) {
    payload.alerts = normalizeAlerts(state.alerts);
  }
  return payload;
}

export async function loadRemoteFavoritesState(): Promise<string[]> {
  try {
    const payload = await getRemoteFavorites();
    const remote = normalizeFavorites(payload.favorites);
    const scope = payload.user_scope;
    // Three-way merge against the last synced snapshot: a favorite removed on either side stays removed.
    const result = mergeThreeWay(loadBrowserFavorites(), remote, readSyncBase("favorites", scope), favoriteKey);
    let favorites = result.merged;
    if (result.needsPush) {
      try {
        const saved = await saveRemoteFavorites(favorites);
        writeSyncBase("favorites", normalizeFavorites(saved.favorites).map(favoriteKey), scope);
      } catch {
        // Offline or signed out: the merged copy stands locally, the snapshot stays as it was.
      }
    } else {
      writeSyncBase("favorites", remote.map(favoriteKey), scope);
    }
    favorites = normalizeFavorites(favorites);
    saveBrowserUserSyncState({ favorites });
    return favorites;
  } catch {
    return loadBrowserFavorites();
  }
}

export async function saveRemoteFavoritesState(favorites: string[]): Promise<string[]> {
  const normalized = normalizeFavorites(favorites);
  saveBrowserUserSyncState({ favorites: normalized });
  const saved = await saveRemoteFavorites(normalized);
  writeSyncBase("favorites", normalizeFavorites(saved.favorites).map(favoriteKey), saved.user_scope);
  return normalized;
}

// Head-owned per-user item alerts (canonical). Browser cache stays optimistic.
export async function loadRemoteAlertsState(): Promise<AlertRow[]> {
  try {
    const payload = await getRemoteItemAlerts();
    const alerts = normalizeAlerts(payload.alerts);
    if (typeof window !== "undefined") {
      try {
        window.localStorage.setItem(USER_SYNC_STORAGE_KEY, JSON.stringify({
          ...loadBrowserUserSyncState(),
          alerts,
        }));
      } catch {
        // Ignore localStorage restrictions.
      }
    }
    return alerts;
  } catch {
    return loadBrowserUserSyncState().alerts;
  }
}

export async function saveRemoteAlertsState(alerts: AlertRow[]): Promise<AlertRow[]> {
  const normalized = normalizeAlerts(alerts);
  saveBrowserUserSyncState({ alerts: normalized });
  await saveRemoteItemAlerts(normalized);
  return normalized;
}

function syncLegacyFavoriteKeys(favorites: string[]) {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.setItem(FAVORITES_STORAGE_KEY, JSON.stringify(favorites));
  window.localStorage.removeItem(LEGACY_FAVORITES_STORAGE_KEY);
}
