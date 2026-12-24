/**
 * Per-browser "hide for 4 hours" state for the Intelligence page. It used to live in the engine's shared config, which meant one
 * person hiding a row hid it for everybody. Now it is kept in this browser only; the server stores nothing.
 */

export const HIDDEN_STORAGE_KEY = "ryurex_intelligence_hidden_v1";
export const HIDE_SECONDS = 4 * 60 * 60;

export type HiddenMap = Record<string, number>;

export function hiddenId(category: string, key: string): string {
  return `${category}:${key}`;
}

/** Drops entries that have run out and anything that is not a positive number. */
export function pruneHidden(map: HiddenMap, nowSec: number): HiddenMap {
  const out: HiddenMap = {};
  for (const [id, until] of Object.entries(map)) {
    if (typeof until === "number" && Number.isFinite(until) && until > nowSec) out[id] = until;
  }
  return out;
}

export function loadHidden(nowSec: number): HiddenMap {
  if (typeof window === "undefined") return {};
  try {
    const raw = window.localStorage.getItem(HIDDEN_STORAGE_KEY);
    const parsed = raw ? (JSON.parse(raw) as unknown) : {};
    return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? pruneHidden(parsed as HiddenMap, nowSec) : {};
  } catch {
    return {};
  }
}

export function saveHidden(map: HiddenMap): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(HIDDEN_STORAGE_KEY, JSON.stringify(map));
  } catch {
    // storage full or blocked: hiding then lasts until the page is closed
  }
}

/** Hide for the default 4 hours, or show again when already hidden. Returns a new map. */
export function toggleHidden(map: HiddenMap, category: string, key: string, nowSec: number): HiddenMap {
  const id = hiddenId(category, key);
  const next = pruneHidden(map, nowSec);
  if (next[id]) delete next[id];
  else next[id] = nowSec + HIDE_SECONDS;
  return next;
}

/** "3h 59m", "12m", "under 1m". */
export function formatRemaining(seconds: number): string {
  if (seconds < 60) return "under 1m";
  const minutes = Math.floor(seconds / 60);
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return h > 0 ? `${h}h ${m}m` : `${m}m`;
}

type Row = Record<string, unknown>;

/**
 * Applies this browser's hidden state to rows from the server: sets hidden, hiddenUntil and the button label, ignores whatever the
 * server said, and moves hidden rows to the bottom while keeping the server's order inside each group.
 */
export function applyHidden(rows: Row[], category: string, map: HiddenMap, nowSec: number): Row[] {
  const visible: Row[] = [];
  const hidden: Row[] = [];
  for (const row of rows) {
    const key = String(row.key ?? "");
    const until = key ? map[hiddenId(category, key)] ?? 0 : 0;
    if (until > nowSec) {
      hidden.push({ ...row, hidden: true, hiddenUntil: until, actionText: `Show · ${formatRemaining(until - nowSec)}` });
    } else {
      visible.push({ ...row, hidden: false, hiddenUntil: 0, actionText: "X" });
    }
  }
  return [...visible, ...hidden];
}
