import type { ItemChartPoint } from "@/lib/schemas/items";

/**
 * TradingView-style timeframes. The price feed only has 5m / 1h / daily sources (and no 1-minute data at
 * all), so each interval is a source series plus an optional client-side resample into bigger candles. The engine
 * now records its own 1-minute series (archived forever) and rebuilds every timeframe from it where it exists.
 */
export type TfId = "1m" | "5m" | "15m" | "1h" | "4h" | "1d" | "1w" | "1mo" | "4mo" | "1y";

export interface TfDef {
  id: TfId;
  /** Button text. */
  label: string;
  /** `timestep` sent to /api/charts. */
  apiKey: string;
  /** Resample source candles into buckets of this many seconds (null = use as delivered). */
  bucketSec: number | null;
  /** Keep only the most recent N candles after resampling (null = all). */
  keepBars: number | null;
  /** How many of the most recent candles are in view initially / after "Reset zoom". */
  visibleBars: number;
  candle: string;
  window: string;
  /** Layout storage key: the backend only accepts its own timeframe names, so intervals share the nearest one... */
  layoutTimeframe: string;
  /** ...and are told apart by layout name ("default" keeps layouts saved before this existed). */
  layoutName: string;
  /** Default swing size (%) the pattern scan starts from for this timeframe, before the spread floor. */
  scanPct: number;
  note?: string;
  /** If the primary source returns nothing (e.g. no 1-minute data exists), use this source instead... */
  fallbackApiKey?: string;
  /** ...and these overrides describe what the fallback shows. */
  fallback?: Partial<Pick<TfDef, "candle" | "window" | "visibleBars" | "scanPct" | "note">>;
}

/**
 * Windows (owner rule): every short timeframe shows a 30 day window, each candle built from every 1-minute point
 * inside it; the 4M chart shows exactly 4 months and the 1Y chart all history. The engine builds the candles
 * (Python); until it has collected minute data the price feed's own, shorter history fills in.
 */
const DAY = 86_400;

export const TIMEFRAMES: TfDef[] = [
  { id: "1m", label: "1m", apiKey: "1m", bucketSec: null, keepBars: null, visibleBars: 240, candle: "1m", window: "30d", layoutTimeframe: "1m", layoutName: "default", scanPct: 0.8, fallbackApiKey: "5m-max", fallback: { candle: "5m", window: "30d", visibleBars: 288, scanPct: 1, note: "No 1-minute points recorded for this item yet (the engine's 1-minute collector stores them from when it started), so this shows the finest candles the price feed has: 5 minutes." } },
  { id: "5m", label: "5m", apiKey: "5m-max", bucketSec: null, keepBars: null, visibleBars: 288, candle: "5m", window: "30d", layoutTimeframe: "24h", layoutName: "default", scanPct: 1 },
  { id: "15m", label: "15m", apiKey: "5m-max", bucketSec: 900, keepBars: null, visibleBars: 96, candle: "15m", window: "30d", layoutTimeframe: "5m", layoutName: "tf-15m", scanPct: 1.5 },
  { id: "1h", label: "1h", apiKey: "1h", bucketSec: null, keepBars: null, visibleBars: 168, candle: "1h", window: "30d", layoutTimeframe: "1h", layoutName: "default", scanPct: 2.5 },
  { id: "4h", label: "4h", apiKey: "1h", bucketSec: 4 * 3600, keepBars: null, visibleBars: 90, candle: "4h", window: "30d", layoutTimeframe: "6h", layoutName: "tf-4h", scanPct: 3.5 },
  { id: "1d", label: "1D", apiKey: "1y", bucketSec: null, keepBars: null, visibleBars: 120, candle: "1d", window: "1y", layoutTimeframe: "1d", layoutName: "default", scanPct: 5 },
  { id: "1w", label: "1W", apiKey: "1y", bucketSec: 7 * DAY, keepBars: null, visibleBars: 53, candle: "1w", window: "1y", layoutTimeframe: "1wk", layoutName: "default", scanPct: 8 },
  { id: "1mo", label: "1M", apiKey: "1y", bucketSec: null, keepBars: 30, visibleBars: 30, candle: "1d", window: "30d", layoutTimeframe: "1mo", layoutName: "default", scanPct: 3 },
  { id: "4mo", label: "4M", apiKey: "1y", bucketSec: null, keepBars: 120, visibleBars: 120, candle: "1d", window: "4mo", layoutTimeframe: "5mo", layoutName: "default", scanPct: 6 },
  { id: "1y", label: "1Y", apiKey: "1y", bucketSec: null, keepBars: null, visibleBars: 365, candle: "1d", window: "all", layoutTimeframe: "1y", layoutName: "default", scanPct: 8 },
];

/** The definition to render with: when a timeframe fell back to another source, its overrides apply. */
export function effectiveTf(def: TfDef, usedFallback: boolean): TfDef {
  return usedFallback && def.fallback ? { ...def, ...def.fallback } : def;
}

export const DEFAULT_TF: TfId = "5m";
export const TF_BY_ID = new Map(TIMEFRAMES.map((t) => [t.id, t]));

export function tfDef(id: string): TfDef {
  return TF_BY_ID.get(id as TfId) ?? (TF_BY_ID.get(DEFAULT_TF) as TfDef);
}

/** Epoch is a Thursday; weekly buckets start on Monday 00:00 UTC. */
const WEEK_OFFSET = 4 * DAY;

/** Merge candles into larger ones: price = volume-weighted average of the buy / sell averages, volumes summed. */
export function resamplePoints(points: ItemChartPoint[], bucketSec: number): ItemChartPoint[] {
  const offset = bucketSec === 7 * DAY ? WEEK_OFFSET : 0;
  const buckets = new Map<number, { t: number; lowW: number; lowV: number; lowSum: number; lowN: number; highW: number; highV: number; highSum: number; highN: number }>();
  for (const p of points) {
    const lo = Number(p.avg_low || 0);
    const hi = Number(p.avg_high || 0);
    const ts = Number(p.timestamp || 0);
    if (!(ts > 0) || (!(lo > 0) && !(hi > 0))) continue;
    const start = Math.floor((ts - offset) / bucketSec) * bucketSec + offset;
    let b = buckets.get(start);
    if (!b) {
      b = { t: start, lowW: 0, lowV: 0, lowSum: 0, lowN: 0, highW: 0, highV: 0, highSum: 0, highN: 0 };
      buckets.set(start, b);
    }
    const lv = Number(p.low_vol || 0);
    const hv = Number(p.high_vol || 0);
    if (lo > 0) { b.lowW += lo * lv; b.lowV += lv; b.lowSum += lo; b.lowN += 1; }
    if (hi > 0) { b.highW += hi * hv; b.highV += hv; b.highSum += hi; b.highN += 1; }
  }
  return [...buckets.values()]
    .sort((a, b) => a.t - b.t)
    .map((b) => {
      const low = b.lowV > 0 ? b.lowW / b.lowV : b.lowN ? b.lowSum / b.lowN : 0;
      const high = b.highV > 0 ? b.highW / b.highV : b.highN ? b.highSum / b.highN : 0;
      return {
        timestamp: b.t,
        avg_low: Math.round(low || high),
        avg_high: Math.round(high || low),
        low_vol: b.lowV,
        high_vol: b.highV,
      };
    });
}

/** Source series -> what the chosen timeframe shows. */
export function applyTimeframe(points: ItemChartPoint[], def: TfDef): ItemChartPoint[] {
  let out = def.bucketSec ? resamplePoints(points, def.bucketSec) : points;
  if (def.keepBars && out.length > def.keepBars) out = out.slice(out.length - def.keepBars);
  return out;
}

const CANDLE_SECONDS: Record<string, number> = { "1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14_400, "1d": 86_400 };

/** Length of one candle in seconds, or null for candles too long to count down to (1w and up). */
export function candleSeconds(candle: string): number | null {
  return CANDLE_SECONDS[candle] ?? null;
}

/** Seconds until the current candle closes (candles are aligned to the unix epoch, like the price feed's buckets). */
export function secondsToCandleClose(candle: string, nowSec: number): number | null {
  const len = candleSeconds(candle);
  return len ? len - (Math.floor(nowSec) % len) : null;
}

export function formatCountdown(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  const pad = (n: number) => String(n).padStart(2, "0");
  return h > 0 ? `${h}:${pad(m)}:${pad(sec)}` : `${pad(m)}:${pad(sec)}`;
}
