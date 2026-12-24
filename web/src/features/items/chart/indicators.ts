import type { ItemChartPoint } from "@/lib/schemas/items";
import type { TimeValue } from "./toSeriesData";

export function regressionLine(values: number[]) {
  if (!values.length) return null;
  const n = values.length;
  const xMean = (n - 1) / 2;
  const yMean = values.reduce((s, v) => s + v, 0) / n;
  let num = 0;
  let den = 0;
  for (let i = 0; i < n; i += 1) {
    const dx = i - xMean;
    num += dx * (values[i] - yMean);
    den += dx * dx;
  }
  const slope = den === 0 ? 0 : num / den;
  const intercept = yMean - slope * xMean;
  return { start: intercept, end: intercept + slope * (n - 1) };
}

/** Regression trend over the full dataset for buy (avg_low) and sell (avg_high). */
export function trendLines(points: ItemChartPoint[]) {
  if (points.length < 2) return { buy: null, sell: null };
  const first = points[0].timestamp;
  const last = points[points.length - 1].timestamp;
  const make = (pick: (p: ItemChartPoint) => number): TimeValue[] | null => {
    const reg = regressionLine(points.map(pick));
    if (!reg || !(reg.start > 0) || !(reg.end > 0)) return null;
    return [
      { time: first, value: reg.start },
      { time: last, value: reg.end },
    ];
  };
  return {
    buy: make((p) => Number(p.avg_low || 0)),
    sell: make((p) => Number(p.avg_high || 0)),
  };
}

export function donchian(points: ItemChartPoint[], period = 20) {
  const upper: TimeValue[] = [];
  const lower: TimeValue[] = [];
  for (let i = 0; i < points.length; i += 1) {
    const window = points.slice(Math.max(0, i - period + 1), i + 1);
    const highs = window.map((p) => Number(p.avg_high || 0)).filter((v) => v > 0);
    const lows = window.map((p) => Number(p.avg_low || 0)).filter((v) => v > 0);
    if (!highs.length || !lows.length) continue;
    upper.push({ time: points[i].timestamp, value: Math.max(...highs) });
    lower.push({ time: points[i].timestamp, value: Math.min(...lows) });
  }
  return { upper, lower };
}

export function rmaSeries(values: number[], length: number) {
  if (!values.length || length <= 0) return [] as number[];
  const out: number[] = new Array(values.length).fill(0);
  let acc = 0;
  for (let i = 0; i < values.length; i += 1) {
    const value = Number(values[i] || 0);
    if (i < length) {
      acc += value;
      out[i] = i === length - 1 ? acc / length : 0;
      continue;
    }
    out[i] = (out[i - 1] * (length - 1) + value) / length;
  }
  return out;
}

export function kmeansCentroids(values: number[], maxIterations: number) {
  const sorted = [...values].sort((a, b) => a - b);
  const p25 = sorted[Math.floor((sorted.length - 1) * 0.25)] || sorted[0] || 0;
  const p50 = sorted[Math.floor((sorted.length - 1) * 0.5)] || p25;
  const p75 = sorted[Math.floor((sorted.length - 1) * 0.75)] || p50;
  let means = [p75, p50, p25];
  for (let step = 0; step < maxIterations; step += 1) {
    const buckets: number[][] = [[], [], []];
    values.forEach((value) => {
      let bestIdx = 0;
      let bestDist = Math.abs(value - means[0]);
      for (let idx = 1; idx < means.length; idx += 1) {
        const dist = Math.abs(value - means[idx]);
        if (dist < bestDist) {
          bestDist = dist;
          bestIdx = idx;
        }
      }
      buckets[bestIdx].push(value);
    });
    const next = means.map((value, idx) =>
      buckets[idx].length ? buckets[idx].reduce((s, v) => s + v, 0) / buckets[idx].length : value,
    );
    const stable = next.every((value, idx) => Math.abs(value - means[idx]) < 1e-7);
    means = next;
    if (stable) break;
  }
  return means.sort((a, b) => b - a);
}

export type SupertrendResult = {
  /** Bullish stretches (price above band); each entry is a contiguous run. */
  up: TimeValue[][];
  down: TimeValue[][];
  bullishShift: TimeValue[];
  bearishShift: TimeValue[];
};

/** Value-space port of the SVG chart's Adaptive Supertrend (ATR 10, factor 3, k-means volatility clusters). */
export function adaptiveSupertrend(points: ItemChartPoint[]): SupertrendResult {
  const empty: SupertrendResult = { up: [], down: [], bullishShift: [], bearishShift: [] };
  if (points.length < 5) return empty;
  const atrLength = 10;
  const factor = 3;
  const trainingLength = 100;
  const maxIterations = 24;

  const high = points.map((p) => Number(p.avg_high || 0));
  const low = points.map((p) => Number(p.avg_low || 0));
  const close = points.map((p) => {
    const lo = Number(p.avg_low || 0);
    const hi = Number(p.avg_high || 0);
    return lo > 0 && hi > 0 ? (lo + hi) / 2 : 0;
  });
  const tr = high.map((h, i) => {
    const l = low[i];
    const prevClose = i > 0 ? close[i - 1] : close[i];
    if (h <= 0 || l <= 0) return 0;
    return Math.max(h - l, Math.abs(h - prevClose), Math.abs(l - prevClose));
  });
  const atr = rmaSeries(tr, atrLength);
  const assignedAtr: Array<number | null> = atr.map((v) => (v > 0 ? v : null));
  for (let i = 0; i < atr.length; i += 1) {
    const currentAtr = Number(atr[i] || 0);
    if (i < trainingLength - 1 || !(currentAtr > 0)) continue;
    const window = atr.slice(i - trainingLength + 1, i + 1).filter((v) => v > 0);
    if (window.length < Math.max(8, Math.floor(trainingLength * 0.6))) continue;
    const centroids = kmeansCentroids(window, maxIterations);
    let best = centroids[0];
    let bestDelta = Math.abs(currentAtr - centroids[0]);
    for (let c = 1; c < centroids.length; c += 1) {
      const delta = Math.abs(currentAtr - centroids[c]);
      if (delta < bestDelta) {
        bestDelta = delta;
        best = centroids[c];
      }
    }
    assignedAtr[i] = best;
  }

  const up: TimeValue[][] = [];
  const down: TimeValue[][] = [];
  let upRun: TimeValue[] = [];
  let downRun: TimeValue[] = [];
  const flush = () => {
    if (upRun.length > 1) up.push(upRun);
    if (downRun.length > 1) down.push(downRun);
    upRun = [];
    downRun = [];
  };
  const bullishShift: TimeValue[] = [];
  const bearishShift: TimeValue[] = [];
  let prevLower: number | null = null;
  let prevUpper: number | null = null;
  let prevST: number | null = null;
  let prevDir: number | null = null;

  for (let i = 0; i < points.length; i += 1) {
    const h = high[i];
    const l = low[i];
    const c = close[i];
    const a = Number(assignedAtr[i] || 0);
    if (!(h > 0) || !(l > 0) || !(c > 0) || !(a > 0)) {
      flush();
      continue;
    }
    const src = (h + l) / 2;
    let upper = src + factor * a;
    let lower = src - factor * a;
    const prevClose = i > 0 ? Number(close[i - 1] || c) : c;
    if (prevLower !== null && !(lower > prevLower || prevClose < prevLower)) lower = prevLower;
    if (prevUpper !== null && !(upper < prevUpper || prevClose > prevUpper)) upper = prevUpper;

    let dir = 1;
    const prevAtr = i > 0 ? Number(assignedAtr[i - 1] || atr[i - 1] || 0) : 0;
    if (!(prevAtr > 0) || prevST === null) dir = 1;
    else if (prevUpper !== null && prevST === prevUpper) dir = c > upper ? -1 : 1;
    else dir = c < lower ? 1 : -1;

    const st = dir === -1 ? lower : upper;
    const time = points[i].timestamp;
    if (c > st) {
      if (downRun.length) flush();
      upRun.push({ time, value: st });
    } else if (c < st) {
      if (upRun.length) flush();
      downRun.push({ time, value: st });
    } else {
      flush();
    }
    if (prevDir !== null) {
      if (prevDir > 0 && dir < 0) bullishShift.push({ time, value: st });
      else if (prevDir < 0 && dir > 0) bearishShift.push({ time, value: st });
    }
    prevLower = lower;
    prevUpper = upper;
    prevST = st;
    prevDir = dir;
  }
  flush();
  return { up, down, bullishShift, bearishShift };
}
