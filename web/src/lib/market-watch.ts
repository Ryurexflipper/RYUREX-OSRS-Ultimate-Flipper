import type { MarketIndex } from "@/lib/market-indexes";

/** Mid price needs both sides; crossed quotes (low > high happens briefly in the live feed) still have a valid mid but are flagged. */
export type WatchIssue = "unresolved" | "no-price" | "inverted" | "stale" | "off-avg" | "wide-spread";

export const STALE_AFTER_SEC = 24 * 3600;
export const OFF_AVG_RATIO = 0.15;
export const WIDE_SPREAD_RATIO = 0.25;
/** Issues that remove an item from the index totals (the mid price cannot be trusted at all). */
const EXCLUDING: ReadonlySet<WatchIssue> = new Set(["unresolved", "no-price"]);

export interface MappingEntry { id: number; name: string }
export interface LatestRow { high?: number | null; low?: number | null; highTime?: number | null; lowTime?: number | null }
export interface DailyRow { avgHighPrice?: number | null; avgLowPrice?: number | null }

export interface WatchItem {
  name: string;
  /** Wiki name when the configured name only matched after ignoring punctuation / case. */
  resolvedName: string | null;
  id: number | null;
  low: number | null;
  high: number | null;
  mid: number | null;
  mid24h: number | null;
  midMonthAgo: number | null;
  /** % change of the mid price versus ~30 days ago (null without both values). */
  monthPct: number | null;
  ageSec: number | null;
  issues: WatchIssue[];
  counted: boolean;
}

export interface WatchTotals {
  /** Sum of mid prices of the counted items. */
  value: number;
  /** Sum of the month-ago mids of the items that have one (like for like with `valueLike`). */
  valueThen: number;
  /** Sum of the current mids of exactly the items that have a month-ago value. */
  valueLike: number;
  /** Price-weighted % change over the month (valueLike vs valueThen). */
  monthPct: number | null;
  /** Mean of the per-item % changes: every item counts the same regardless of its price. */
  equalWeightPct: number | null;
  counted: number;
  total: number;
  flagged: number;
}

/** One day of an index: summed buy side (avg low) and sell side (avg high) of its items. */
export interface SeriesPoint { t: number; low: number; high: number }
/** One day of a single item's Wiki timeseries. */
export interface HistoryPoint { t: number; low: number; high: number }

export const SERIES_DAYS = 60;

export interface WatchIndex extends WatchTotals {
  id: string;
  title: string;
  items: WatchItem[];
  series: SeriesPoint[];
}

export interface WatchResult {
  generatedAt: number;
  indexes: WatchIndex[];
  overall: WatchTotals;
  overallSeries: SeriesPoint[];
}

export function normalizeName(value: string): string {
  return value.toLowerCase().replace(/[’`]/g, "'").replace(/[^a-z0-9()+ ]/g, "").replace(/\s+/g, " ").trim();
}

export function midPrice(high: number | null | undefined, low: number | null | undefined): number | null {
  const h = Number(high ?? 0);
  const l = Number(low ?? 0);
  if (!(h > 0) || !(l > 0)) return null;
  return (h + l) / 2;
}

export function pctChange(now: number | null, then: number | null): number | null {
  if (now == null || then == null || !(then > 0)) return null;
  return ((now - then) / then) * 100;
}

export function buildNameLookup(mapping: MappingEntry[]) {
  const exact = new Map<string, MappingEntry>();
  const loose = new Map<string, MappingEntry>();
  for (const m of mapping) {
    exact.set(m.name.toLowerCase(), m);
    const key = normalizeName(m.name);
    if (!loose.has(key)) loose.set(key, m);
  }
  return (name: string): { entry: MappingEntry; loose: boolean } | null => {
    const hit = exact.get(name.toLowerCase());
    if (hit) return { entry: hit, loose: false };
    const near = loose.get(normalizeName(name));
    return near ? { entry: near, loose: true } : null;
  };
}

export function evaluateItem(
  name: string,
  match: { entry: MappingEntry; loose: boolean } | null,
  latest: LatestRow | undefined,
  daily: DailyRow | undefined,
  midMonthAgo: number | null,
  nowSec: number,
): WatchItem {
  const issues: WatchIssue[] = [];
  if (!match) {
    return { name, resolvedName: null, id: null, low: null, high: null, mid: null, mid24h: null, midMonthAgo: null, monthPct: null, ageSec: null, issues: ["unresolved"], counted: false };
  }
  const low = Number(latest?.low ?? 0) || null;
  const high = Number(latest?.high ?? 0) || null;
  const mid = midPrice(high, low);
  const mid24h = midPrice(daily?.avgHighPrice, daily?.avgLowPrice);
  const newest = Math.max(Number(latest?.highTime ?? 0), Number(latest?.lowTime ?? 0));
  const ageSec = newest > 0 ? Math.max(0, nowSec - newest) : null;

  if (!low || !high) issues.push("no-price");
  else {
    if (low > high) issues.push("inverted");
    if (ageSec != null && ageSec > STALE_AFTER_SEC) issues.push("stale");
    if (mid != null && mid24h != null && Math.abs(mid / mid24h - 1) > OFF_AVG_RATIO) issues.push("off-avg");
    if (mid != null && Math.abs(high - low) / mid > WIDE_SPREAD_RATIO) issues.push("wide-spread");
  }
  const counted = !issues.some((i) => EXCLUDING.has(i)) && mid != null;
  return {
    name,
    resolvedName: match.loose ? match.entry.name : null,
    id: match.entry.id,
    low,
    high,
    mid,
    mid24h,
    midMonthAgo,
    monthPct: counted ? pctChange(mid, midMonthAgo) : null,
    ageSec,
    issues,
    counted,
  };
}

export function totalsOf(items: WatchItem[]): WatchTotals {
  const counted = items.filter((i) => i.counted && i.mid != null);
  const like = counted.filter((i) => i.midMonthAgo != null && i.midMonthAgo > 0);
  const value = counted.reduce((s, i) => s + (i.mid as number), 0);
  const valueLike = like.reduce((s, i) => s + (i.mid as number), 0);
  const valueThen = like.reduce((s, i) => s + (i.midMonthAgo as number), 0);
  const pcts = like.map((i) => i.monthPct).filter((p): p is number => p != null);
  return {
    value,
    valueThen,
    valueLike,
    monthPct: pctChange(valueLike, valueThen),
    equalWeightPct: pcts.length ? pcts.reduce((s, p) => s + p, 0) / pcts.length : null,
    counted: counted.length,
    total: items.length,
    flagged: items.filter((i) => i.issues.length > 0).length,
  };
}

/**
 * Daily low / high of an index over the last `days` days, like for like: only items that have both sides on the
 * first day count, and a day an item did not trade carries its previous value, so a thin item never makes the
 * line jump. The final point is today's live low / high of the same items.
 */
export function buildIndexSeries(
  items: WatchItem[],
  history: ReadonlyMap<number, HistoryPoint[]>,
  nowSec: number,
  days = SERIES_DAYS,
): SeriesPoint[] {
  const DAY = 86_400;
  const startDay = Math.floor(nowSec / DAY) * DAY - (days - 1) * DAY;
  const usable: Array<{ item: WatchItem; points: HistoryPoint[] }> = [];
  for (const item of items) {
    if (!item.counted || item.id == null || item.low == null || item.high == null) continue;
    const points = (history.get(item.id) ?? []).filter((p) => p.t > 0).sort((a, b) => a.t - b.t);
    if (points.length) usable.push({ item, points });
  }
  const dayTimes: number[] = [];
  for (let t = startDay; t < Math.floor(nowSec / DAY) * DAY; t += DAY) dayTimes.push(t);

  const carried = usable.map(({ points }) => {
    let cursor = 0;
    let low = 0;
    let high = 0;
    const perDay = dayTimes.map((t) => {
      while (cursor < points.length && points[cursor].t < t + DAY) {
        if (points[cursor].low > 0) low = points[cursor].low;
        if (points[cursor].high > 0) high = points[cursor].high;
        cursor += 1;
      }
      return { low, high };
    });
    return perDay;
  });
  // Like for like: keep only items that already have both sides on the first day of the window.
  const keep = carried.map((perDay) => perDay.length > 0 && perDay[0].low > 0 && perDay[0].high > 0);
  if (!keep.some(Boolean)) return [];
  const out: SeriesPoint[] = dayTimes.map((t, d) => {
    let low = 0;
    let high = 0;
    carried.forEach((perDay, i) => {
      if (!keep[i]) return;
      low += perDay[d].low;
      high += perDay[d].high;
    });
    return { t, low, high };
  });
  let liveLow = 0;
  let liveHigh = 0;
  usable.forEach(({ item }, i) => {
    if (!keep[i]) return;
    liveLow += Math.min(item.low as number, item.high as number);
    liveHigh += Math.max(item.low as number, item.high as number);
  });
  out.push({ t: nowSec, low: liveLow, high: liveHigh });
  return out;
}

export function buildWatch(
  indexes: MarketIndex[],
  mapping: MappingEntry[],
  latest: Record<string, LatestRow>,
  daily: Record<string, DailyRow>,
  monthAgoMid: ReadonlyMap<number, number>,
  nowSec: number,
  history: ReadonlyMap<number, HistoryPoint[]> = new Map(),
): WatchResult {
  const lookup = buildNameLookup(mapping);
  const built: WatchIndex[] = indexes.map((index) => {
    const items = index.items.map((name) => {
      const match = lookup(name);
      const id = match?.entry.id;
      return evaluateItem(name, match, id != null ? latest[String(id)] : undefined, id != null ? daily[String(id)] : undefined, id != null ? (monthAgoMid.get(id) ?? null) : null, nowSec);
    });
    return { id: index.id, title: index.title, items, series: buildIndexSeries(items, history, nowSec), ...totalsOf(items) };
  });
  // The same item can sit in several indexes; the overall total counts it once.
  const seen = new Set<string>();
  const unique: WatchItem[] = [];
  for (const index of built) {
    for (const item of index.items) {
      const key = item.id != null ? `id:${item.id}` : `name:${item.name}`;
      if (seen.has(key)) continue;
      seen.add(key);
      unique.push(item);
    }
  }
  return { generatedAt: nowSec, indexes: built, overall: totalsOf(unique), overallSeries: buildIndexSeries(unique, history, nowSec) };
}

/** Convert a Wiki 24h timeseries row list to history points (timestamps in seconds). */
export function toHistory(rows: Array<{ timestamp: number; avgHighPrice?: number | null; avgLowPrice?: number | null }>): HistoryPoint[] {
  return rows.map((p) => ({
    t: p.timestamp > 1e12 ? Math.floor(p.timestamp / 1000) : p.timestamp,
    low: Number(p.avgLowPrice ?? 0) || 0,
    high: Number(p.avgHighPrice ?? 0) || 0,
  }));
}

/** Pick the daily mid closest to `targetSec` (within `toleranceSec`) from a chart series. */
export function midNear(
  series: Array<{ timestamp: number; avg_high?: number; avg_low?: number }>,
  targetSec: number,
  toleranceSec = 3 * 86_400,
): number | null {
  let best: { d: number; mid: number } | null = null;
  for (const p of series) {
    const ts = p.timestamp > 1e12 ? p.timestamp / 1000 : p.timestamp;
    const hi = Number(p.avg_high ?? 0);
    const lo = Number(p.avg_low ?? 0);
    const mid = hi > 0 && lo > 0 ? (hi + lo) / 2 : hi > 0 ? hi : lo > 0 ? lo : 0;
    if (!(mid > 0)) continue;
    const d = Math.abs(ts - targetSec);
    if (d <= toleranceSec && (!best || d < best.d)) best = { d, mid };
  }
  return best ? best.mid : null;
}

export const ISSUE_LABEL: Record<WatchIssue, string> = {
  unresolved: "Name not found in the item list",
  "no-price": "Missing buy or sell price",
  inverted: "Crossed quote (buy above sell), mid still valid",
  stale: "No trade in over 24h",
  "off-avg": "Mid price is >15% off the 24h average",
  "wide-spread": "Spread is >25% of the price",
};
