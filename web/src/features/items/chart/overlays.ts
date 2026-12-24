import type { ItemChartPoint } from "@/lib/schemas/items";
import { netMargin } from "./drawings/model";
import type { TimeValue } from "./toSeriesData";

/**
 * Indicators tuned for the OSRS Grand Exchange: thin, gappy 5m data where the
 * buy/sell spread and 2% sell tax matter more than trend-following signals.
 * All functions take cleanPoints() output and return only the bars they can compute.
 */

const mid = (p: ItemChartPoint) => {
  const lo = Number(p.avg_low || 0);
  const hi = Number(p.avg_high || 0);
  return lo > 0 && hi > 0 ? (lo + hi) / 2 : 0;
};

/** Windows may contain gaps; accept a window once at least 60% of it has data. */
const minValid = (period: number) => Math.max(2, Math.ceil(period * 0.6));

function rolling(points: ItemChartPoint[], period: number, fn: (values: number[]) => number | null): TimeValue[] {
  const out: TimeValue[] = [];
  const need = minValid(period);
  for (let i = 0; i < points.length; i += 1) {
    const values: number[] = [];
    for (let j = Math.max(0, i - period + 1); j <= i; j += 1) {
      const m = mid(points[j]);
      if (m > 0) values.push(m);
    }
    if (values.length < need || !(mid(points[i]) > 0)) continue;
    const value = fn(values);
    if (value !== null && Number.isFinite(value)) out.push({ time: points[i].timestamp, value });
  }
  return out;
}

export function sma(points: ItemChartPoint[], period: number): TimeValue[] {
  return rolling(points, period, (v) => v.reduce((s, x) => s + x, 0) / v.length);
}

export function ema(points: ItemChartPoint[], period: number): TimeValue[] {
  const alpha = 2 / (period + 1);
  const out: TimeValue[] = [];
  let prev: number | null = null;
  for (const p of points) {
    const m = mid(p);
    if (!(m > 0)) continue;
    prev = prev === null ? m : alpha * m + (1 - alpha) * prev;
    out.push({ time: p.timestamp, value: prev });
  }
  return out;
}

export function bollinger(points: ItemChartPoint[], period = 20, k = 2) {
  const stats = (v: number[]) => {
    const mean = v.reduce((s, x) => s + x, 0) / v.length;
    const sd = Math.sqrt(v.reduce((s, x) => s + (x - mean) ** 2, 0) / v.length);
    return { mean, sd };
  };
  const middle = rolling(points, period, (v) => stats(v).mean);
  const upper = rolling(points, period, (v) => { const s = stats(v); return s.mean + k * s.sd; });
  const lower = rolling(points, period, (v) => { const s = stats(v); return Math.max(0.01, s.mean - k * s.sd); });
  return { middle, upper, lower };
}

/** Volume-weighted average price over the last `window` bars (buy-side and sell-side volume at their own prices). */
export function vwap(points: ItemChartPoint[], window = 48): TimeValue[] {
  const out: TimeValue[] = [];
  for (let i = 0; i < points.length; i += 1) {
    let value = 0;
    let volume = 0;
    for (let j = Math.max(0, i - window + 1); j <= i; j += 1) {
      const p = points[j];
      const lo = Number(p.avg_low || 0);
      const hi = Number(p.avg_high || 0);
      const lv = Number(p.low_vol || 0);
      const hv = Number(p.high_vol || 0);
      if (lo > 0 && lv > 0) { value += lo * lv; volume += lv; }
      if (hi > 0 && hv > 0) { value += hi * hv; volume += hv; }
    }
    if (volume > 0) out.push({ time: points[i].timestamp, value: value / volume });
  }
  return out;
}

/** Wilder RSI on the mid price, skipping bars with no price. */
export function rsi(points: ItemChartPoint[], period = 14): TimeValue[] {
  const bars = points.map((p) => ({ time: p.timestamp, m: mid(p) })).filter((b) => b.m > 0);
  const out: TimeValue[] = [];
  if (bars.length <= period) return out;
  let gain = 0;
  let loss = 0;
  for (let i = 1; i <= period; i += 1) {
    const d = bars[i].m - bars[i - 1].m;
    if (d >= 0) gain += d; else loss -= d;
  }
  gain /= period;
  loss /= period;
  const toRsi = () => (loss === 0 ? (gain === 0 ? 50 : 100) : 100 - 100 / (1 + gain / loss));
  out.push({ time: bars[period].time, value: toRsi() });
  for (let i = period + 1; i < bars.length; i += 1) {
    const d = bars[i].m - bars[i - 1].m;
    gain = (gain * (period - 1) + Math.max(d, 0)) / period;
    loss = (loss * (period - 1) + Math.max(-d, 0)) / period;
    out.push({ time: bars[i].time, value: toRsi() });
  }
  return out;
}

/** (sell - buy) / buy * 100 per bar: how fat the flipping margin is before tax. */
export function spreadPct(points: ItemChartPoint[]): TimeValue[] {
  const out: TimeValue[] = [];
  for (const p of points) {
    const lo = Number(p.avg_low || 0);
    const hi = Number(p.avg_high || 0);
    if (lo > 0 && hi > 0) out.push({ time: p.timestamp, value: ((hi - lo) / lo) * 100 });
  }
  return out;
}

/** Profit per item after the 2% GE tax if you bought at the buy price and sold at the sell price. */
export function netMarginSeries(points: ItemChartPoint[]): TimeValue[] {
  const out: TimeValue[] = [];
  for (const p of points) {
    const lo = Number(p.avg_low || 0);
    const hi = Number(p.avg_high || 0);
    if (lo > 0 && hi > 0) out.push({ time: p.timestamp, value: netMargin(lo, hi) });
  }
  return out;
}

export interface SrZone {
  price: number;
  touches: number;
  kind: "support" | "resistance";
}

function isPivot(values: number[], i: number, k: number, better: (a: number, b: number) => boolean): boolean {
  if (!(values[i] > 0)) return false;
  for (let j = Math.max(0, i - k); j <= Math.min(values.length - 1, i + k); j += 1) {
    if (j !== i && values[j] > 0 && better(values[j], values[i])) return false;
  }
  return true;
}

/**
 * Horizontal zones where price repeatedly turned around: pivot highs on the sell
 * series and pivot lows on the buy series (k bars either side), clustered within
 * `tolerancePct`. Ranked by touches, then recency; GE prices tend to respect
 * these because flippers anchor their offers to round recent extremes.
 */
export function supportResistance(points: ItemChartPoint[], k = 6, tolerancePct = 0.5, maxZones = 4): SrZone[] {
  const n = points.length;
  if (n < k * 2 + 1) return [];
  const highs = points.map((p) => Number(p.avg_high || 0));
  const lows = points.map((p) => Number(p.avg_low || 0));
  const found: Array<{ price: number; idx: number }> = [];
  for (let i = k; i < n - k; i += 1) {
    if (isPivot(highs, i, k, (other, self) => other > self)) found.push({ price: highs[i], idx: i });
    if (isPivot(lows, i, k, (other, self) => other < self)) found.push({ price: lows[i], idx: i });
  }
  found.sort((a, b) => a.price - b.price);

  const clusters: Array<{ sum: number; count: number; lastIdx: number }> = [];
  for (const level of found) {
    const current = clusters[clusters.length - 1];
    if (current && level.price <= (current.sum / current.count) * (1 + tolerancePct / 100)) {
      current.sum += level.price;
      current.count += 1;
      current.lastIdx = Math.max(current.lastIdx, level.idx);
    } else {
      clusters.push({ sum: level.price, count: 1, lastIdx: level.idx });
    }
  }

  let lastMid = 0;
  for (let i = n - 1; i >= 0 && !(lastMid > 0); i -= 1) lastMid = mid(points[i]);
  return clusters
    .map((c) => ({ price: c.sum / c.count, touches: c.count, score: c.count * 2 + c.lastIdx / n }))
    .sort((a, b) => b.score - a.score)
    .slice(0, maxZones)
    .sort((a, b) => a.price - b.price)
    .map((z) => ({ price: z.price, touches: z.touches, kind: z.price >= lastMid ? ("resistance" as const) : ("support" as const) }));
}
