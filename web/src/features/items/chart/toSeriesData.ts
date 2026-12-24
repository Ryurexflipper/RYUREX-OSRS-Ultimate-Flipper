import type { ItemChartPoint } from "@/lib/schemas/items";

export type TimeValue = { time: number; value: number };
export type WhitespacePoint = { time: number };
export type LinePoint = TimeValue | WhitespacePoint;
export type CandlePoint = { time: number; open: number; high: number; low: number; close: number };

/** Sorted ascending, de-duplicated by timestamp (lightweight-charts throws otherwise). */
export function cleanPoints(points: ItemChartPoint[]): ItemChartPoint[] {
  const byTime = new Map<number, ItemChartPoint>();
  for (const point of points) {
    const ts = Math.floor(Number(point.timestamp || 0));
    if (ts > 0) byTime.set(ts, { ...point, timestamp: ts });
  }
  return [...byTime.values()].sort((a, b) => a.timestamp - b.timestamp);
}

function line(points: ItemChartPoint[], pick: (p: ItemChartPoint) => number): LinePoint[] {
  return points.map((p) => {
    const value = pick(p);
    return value > 0 ? { time: p.timestamp, value } : { time: p.timestamp };
  });
}

export const buyLine = (pts: ItemChartPoint[]) => line(pts, (p) => Number(p.avg_low || 0));
export const sellLine = (pts: ItemChartPoint[]) => line(pts, (p) => Number(p.avg_high || 0));
export const midLine = (pts: ItemChartPoint[]) =>
  line(pts, (p) => {
    const lo = Number(p.avg_low || 0);
    const hi = Number(p.avg_high || 0);
    return lo > 0 && hi > 0 ? (lo + hi) / 2 : 0;
  });

export function volumeHistogram(
  points: ItemChartPoint[],
  pick: (p: ItemChartPoint) => number,
  color: string,
): Array<TimeValue & { color: string }> {
  return points.map((p) => ({ time: p.timestamp, value: Number(pick(p) || 0), color }));
}

/** No true OHLC in the API: open = previous mid, close = mid, high/low = sell/buy averages. */
export function candles(points: ItemChartPoint[]): Array<CandlePoint | WhitespacePoint> {
  const out: Array<CandlePoint | WhitespacePoint> = [];
  let prevMid = 0;
  for (const p of points) {
    const lo = Number(p.avg_low || 0);
    const hi = Number(p.avg_high || 0);
    if (!(lo > 0) || !(hi > 0)) {
      out.push({ time: p.timestamp });
      continue;
    }
    const close = (lo + hi) / 2;
    const open = prevMid > 0 ? prevMid : close;
    out.push({
      time: p.timestamp,
      open,
      close,
      high: Math.max(hi, open, close),
      low: Math.min(lo, open, close),
    });
    prevMid = close;
  }
  return out;
}

/** Heikin Ashi candles (smoothed trend view) computed from the same candles; gaps stay gaps. */
export function heikinAshi(points: ItemChartPoint[]): Array<CandlePoint | WhitespacePoint> {
  const out: Array<CandlePoint | WhitespacePoint> = [];
  let prevOpen = 0;
  let prevClose = 0;
  for (const c of candles(points)) {
    if (!("open" in c)) {
      out.push(c);
      continue;
    }
    const close = (c.open + c.high + c.low + c.close) / 4;
    const open = prevOpen > 0 ? (prevOpen + prevClose) / 2 : (c.open + c.close) / 2;
    out.push({ time: c.time, open, close, high: Math.max(c.high, open, close), low: Math.min(c.low, open, close) });
    prevOpen = open;
    prevClose = close;
  }
  return out;
}

export function isValue(point: LinePoint): point is TimeValue {
  return "value" in point;
}
