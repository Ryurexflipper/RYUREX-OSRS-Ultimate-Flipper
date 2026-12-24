/**
 * Three-way list merge used by the blocklist and favorites sync.
 *
 * `base` is the last list this browser saw agree with the VPS. Comparing both sides against it tells a
 * removal apart from an addition, so an item cleared on one side (website, plugin, desktop) is not
 * resurrected by the other side on the next sync.
 */

export type MergeResult<T> = {
  merged: T[];
  /** Items taken from the VPS that were missing here. */
  added: T[];
  /** Items dropped here because they were removed on the VPS. */
  droppedLocal: T[];
  /** Items left out of the VPS list because they were removed here. */
  droppedRemote: T[];
  /** True when merged differs from the VPS list. */
  needsPush: boolean;
  /** True when merged differs from the local list. */
  needsLocalSave: boolean;
};

/**
 * `base` null/undefined = never synced: plain union. Local order is kept, new remote items are appended.
 */
export function mergeThreeWay<T>(
  local: readonly T[],
  remote: readonly T[],
  base: ReadonlySet<string> | readonly string[] | null | undefined,
  keyOf: (item: T) => string,
): MergeResult<T> {
  const baseSet = base == null ? null : base instanceof Set ? (base as ReadonlySet<string>) : new Set(base as readonly string[]);
  const localKeys = new Set(local.map(keyOf));
  const remoteKeys = new Set(remote.map(keyOf));

  const merged: T[] = [];
  const seen = new Set<string>();
  const droppedLocal: T[] = [];
  const droppedRemote: T[] = [];
  const added: T[] = [];

  for (const item of local) {
    const key = keyOf(item);
    if (seen.has(key)) continue;
    if (!remoteKeys.has(key) && baseSet?.has(key)) {
      droppedLocal.push(item); // removed on the VPS since the last sync
      continue;
    }
    seen.add(key);
    merged.push(item);
  }
  for (const item of remote) {
    const key = keyOf(item);
    if (seen.has(key) || localKeys.has(key)) continue;
    if (baseSet?.has(key)) {
      droppedRemote.push(item); // removed here since the last sync
      continue;
    }
    seen.add(key);
    merged.push(item);
    added.push(item);
  }

  const mergedKeys = new Set(merged.map(keyOf));
  const sameAs = (keys: Set<string>) => keys.size === mergedKeys.size && [...mergedKeys].every((key) => keys.has(key));
  return {
    merged,
    added,
    droppedLocal,
    droppedRemote,
    needsPush: !sameAs(remoteKeys),
    needsLocalSave: !sameAs(localKeys),
  };
}

export const blocklistKey = (row: { id: number }): string => String(row.id);
export const favoriteKey = (name: string): string => name.trim().toLowerCase();

const BASE_PREFIX = "ryurex_list_base:v1";

function baseStorageKey(list: "blocklist" | "favorites", scope?: string | null): string {
  return `${BASE_PREFIX}:${list}:${scope || "default"}`;
}

/** Last synced snapshot (as keys) for a list, or null when this browser never synced it. */
export function readSyncBase(list: "blocklist" | "favorites", scope?: string | null): string[] | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(baseStorageKey(list, scope));
    if (raw === null) return null;
    const parsed: unknown = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter((value): value is string => typeof value === "string") : null;
  } catch {
    return null;
  }
}

export function writeSyncBase(list: "blocklist" | "favorites", keys: readonly string[], scope?: string | null): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(baseStorageKey(list, scope), JSON.stringify(Array.from(new Set(keys))));
  } catch {
    // Ignore localStorage restrictions.
  }
}
