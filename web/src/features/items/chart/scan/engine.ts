/**
 * Pattern / level / trade-idea engine ported from the Tampermonkey "TradingView Pattern
 * Assistant" (tradingview-pattern-assistant.user.js) and adapted for OSRS Grand Exchange data:
 *  - bars are built from the buy (avg_low) and sell (avg_high) averages, not real OHLC
 *  - sensitivity has a floor derived from the item's own spread (spread is noise, not a swing)
 *  - the GE has no shorting, so only buy ideas exist (bearish patterns are warnings for holders); profit is quoted after the 2% tax
 * All functions are pure and work in absolute unix time + gp.
 */
import type { ItemChartPoint } from "@/lib/schemas/items";
import { geTax } from "../drawings/model";

export interface Bar { t: number; o: number; h: number; l: number; c: number; v: number }
export interface Pivot { i: number; t: number; price: number; type: "H" | "L" }

export type LevelKind = "sr" | "ema" | "fib" | "round" | "pivot" | "vwap";
export interface Level {
  kind: LevelKind;
  price: number;
  label: string;
  period?: number;
  ratio?: number;
  major?: boolean;
  pivots?: number;
  taps?: number;
  lastIdx?: number;
  conf?: { count: number; kinds: string[] };
}

export interface TrendLine {
  kind: "trend";
  type: "H" | "L";
  touches: number;
  slope: number;
  from: { i: number; t: number; price: number };
  to: { i: number; t: number; price: number };
  label: string;
}

export type StructDir = "bull" | "bear" | "neutral" | "cont";
export interface Structure {
  kind: "struct";
  label: string;
  base: string;
  ratio: number;
  touches: number;
  span: number;
  height: number;
  dir: StructDir;
  res: { from: { i: number; t: number; price: number }; to: { i: number; t: number; price: number } };
  sup: { from: { i: number; t: number; price: number }; to: { i: number; t: number; price: number } };
  upTarget: number;
  downTarget: number;
  fit: number;
  from: number;
}

export interface PatternHit {
  kind: "Double top" | "Double bottom" | "Head & shoulders" | "Inverse head & shoulders";
  dir: "bull" | "bear";
  entry: number;
  stop: number;
  target: number;
  rr: number;
  note: string;
  t0: number;
  t1: number;
}

export interface Signal {
  price: number;
  label: string;
  kind: string;
  conf: { count: number; kinds: string[] } | null;
  entry: number;
  stop: number;
  target: number;
  rr: number;
  reasons: number;
  score: number;
  mode: string;
  targetNote: string;
  /** Profit per item after the 2% GE tax if the buy fills at `entry` and the sell fills at `target`. */
  net: number;
  /** `net` as a percentage of `entry`. */
  roiPct: number;
  /** Highest sell price the item recently reached, when that is above `target`: where to sell if you can wait for the best price. */
  stretch: number | null;
  bias: "up";
  safety: { mult: number; label: string } | null;
}

const STRUCT_DIR: Record<string, StructDir> = {
  "Rising wedge": "bear",
  "Falling wedge": "bull",
  "Ascending triangle": "bull",
  "Descending triangle": "bear",
  "Converging triangle": "neutral",
  "Diverging triangle": "neutral",
  "Ascending channel": "bull",
  "Descending channel": "bear",
  "Ranging channel": "cont",
  "Converging channel": "neutral",
  "Expanding channel": "neutral",
};

// --------------------------------------------------------------------------- bars

/** GE bars: h = sell average, l = buy average, c = mid, o = previous mid. Bars with no price are skipped. */
export function barsFromPoints(points: ItemChartPoint[]): Bar[] {
  const bars: Bar[] = [];
  let prev = 0;
  for (const p of points) {
    const lo = Number(p.avg_low || 0);
    const hi = Number(p.avg_high || 0);
    if (!(lo > 0) || !(hi > 0)) continue;
    const c = (lo + hi) / 2;
    bars.push({ t: p.timestamp, o: prev > 0 ? prev : c, h: Math.max(hi, lo), l: Math.min(hi, lo), c, v: Number(p.low_vol || 0) + Number(p.high_vol || 0) });
    prev = c;
  }
  return bars;
}

/** Median (sell-buy)/mid in percent: how much of a "move" is just spread. */
export function medianSpreadPct(bars: Bar[]): number {
  const s = bars.map((b) => ((b.h - b.l) / b.c) * 100).filter((v) => v > 0).sort((a, b) => a - b);
  return s.length ? s[Math.floor(s.length / 2)] : 0;
}

/** Sensitivity can't go below ~1.25x the typical spread, otherwise every bar is a "swing". */
export function effectivePct(pct: number, bars: Bar[]): { pct: number; raised: boolean; spreadPct: number } {
  const spreadPct = medianSpreadPct(bars);
  const floor = spreadPct * 1.25;
  return { pct: Math.max(pct, floor), raised: floor > pct, spreadPct };
}

// ------------------------------------------------------------------ pivots/patterns

export function zigzagPivots(series: Bar[], pct: number): Pivot[] {
  if (series.length < 3) return [];
  const piv: Pivot[] = [];
  let dir = 0;
  let extreme = series[0];
  let extremeIdx = 0;
  for (let i = 1; i < series.length; i += 1) {
    const bar = series[i];
    if (dir >= 0 && bar.h > extreme.h) { extreme = bar; extremeIdx = i; dir = 1; }
    else if (dir <= 0 && bar.l < extreme.l) { extreme = bar; extremeIdx = i; dir = -1; }
    const moveUp = ((bar.h - extreme.l) / extreme.l) * 100;
    const moveDown = ((extreme.h - bar.l) / extreme.h) * 100;
    if (dir === 1 && moveDown >= pct) {
      piv.push({ i: extremeIdx, t: extreme.t, price: extreme.h, type: "H" });
      extreme = bar; extremeIdx = i; dir = -1;
    } else if (dir === -1 && moveUp >= pct) {
      piv.push({ i: extremeIdx, t: extreme.t, price: extreme.l, type: "L" });
      extreme = bar; extremeIdx = i; dir = 1;
    }
  }
  return piv;
}

export const nearPct = (a: number, b: number, tolPct: number) => (Math.abs(a - b) / ((a + b) / 2)) * 100 <= tolPct;

const fmtGp = (n: number) => Math.round(n).toLocaleString("en-US");

/** Reward for R:R purposes: buys must clear the 2% GE sell tax, so a bullish target that nets nothing has rr 0. */
function rewardFor(buy: boolean, entry: number, target: number): number {
  return buy ? target - geTax(target) - entry : Math.abs(target - entry);
}

/**
 * Flippers earn on what is left after tax, so between two ideas with the same risk/reward the one that nets more
 * of its entry price ranks first. Capped so a thin-item "margin" can't swamp the structure behind an idea.
 */
function profitBoost(entry: number, target: number): number {
  const roi = entry > 0 ? (netProfitAfterTax(entry, target) / entry) * 100 : 0;
  return 1 + Math.min(Math.max(roi, 0), 15) / 30;
}

/** The best sell price seen recently (highest of the last swing highs), if it beats `target`. */
function stretchSell(L: LevelSet, target: number): number | null {
  const highs = L.piv.filter((p) => p.type === "H").slice(-6).map((p) => p.price);
  const top = highs.length ? Math.max(...highs) : 0;
  return top > target * 1.005 ? top : null;
}

function withRr(hit: Omit<PatternHit, "rr">): PatternHit {
  const risk = Math.abs(hit.entry - hit.stop);
  const reward = rewardFor(hit.dir === "bull", hit.entry, hit.target);
  return { ...hit, rr: risk > 0 && reward > 0 ? reward / risk : 0 };
}

/** Newest first; drops repeats of the same pattern at (nearly) the same price and keeps only the best few. */
export function dedupePatterns(hits: PatternHit[], max = 6): PatternHit[] {
  const keep: PatternHit[] = [];
  for (const h of [...hits].sort((a, b) => b.t1 - a.t1)) {
    if (keep.some((k) => k.kind === h.kind && nearPct(k.entry, h.entry, 2))) continue;
    keep.push(h);
    if (keep.length >= max) break;
  }
  return keep;
}

export function scanPatterns(piv: Pivot[]): PatternHit[] {
  const out: PatternHit[] = [];
  for (let i = 0; i + 2 < piv.length; i += 1) {
    const [a, b, c] = [piv[i], piv[i + 1], piv[i + 2]];
    if (a.type === b.type) continue;
    if (a.type === "H" && b.type === "L" && c.type === "H" && nearPct(a.price, c.price, 1.5)) {
      out.push(withRr({ kind: "Double top", dir: "bear", entry: b.price, stop: Math.max(a.price, c.price), target: b.price - (a.price - b.price), note: `peaks ${fmtGp(a.price)} / ${fmtGp(c.price)}`, t0: a.t, t1: c.t }));
    }
    if (a.type === "L" && b.type === "H" && c.type === "L" && nearPct(a.price, c.price, 1.5)) {
      out.push(withRr({ kind: "Double bottom", dir: "bull", entry: b.price, stop: Math.min(a.price, c.price), target: b.price + (b.price - a.price), note: `troughs ${fmtGp(a.price)} / ${fmtGp(c.price)}`, t0: a.t, t1: c.t }));
    }
  }
  for (let i = 0; i + 4 < piv.length; i += 1) {
    const [p1, p2, p3, p4, p5] = piv.slice(i, i + 5);
    const shape = [p1, p2, p3, p4, p5].map((p) => p.type).join("");
    if (shape === "HLHLH" && p3.price > p1.price && p3.price > p5.price && nearPct(p1.price, p5.price, 3)) {
      const neckline = (p2.price + p4.price) / 2;
      out.push(withRr({ kind: "Head & shoulders", dir: "bear", entry: neckline, stop: Math.max(p1.price, p5.price), target: neckline - (p3.price - neckline), note: `neckline ≈ ${fmtGp(neckline)}`, t0: p1.t, t1: p5.t }));
    }
    if (shape === "LHLHL" && p3.price < p1.price && p3.price < p5.price && nearPct(p1.price, p5.price, 3)) {
      const neckline = (p2.price + p4.price) / 2;
      out.push(withRr({ kind: "Inverse head & shoulders", dir: "bull", entry: neckline, stop: Math.min(p1.price, p5.price), target: neckline + (neckline - p3.price), note: `neckline ≈ ${fmtGp(neckline)}`, t0: p1.t, t1: p5.t }));
    }
  }
  return out;
}

const SR_ZONE_PIVOT_CAP = 400;
export function srZonesFromPivots(piv: Pivot[], tolPct: number) {
  const src = piv.length > SR_ZONE_PIVOT_CAP ? piv.slice(piv.length - SR_ZONE_PIVOT_CAP) : piv;
  const prices = src.map((p) => p.price).sort((a, b) => a - b);
  const zones: Array<{ center: number; touches: number[] }> = [];
  for (const p of prices) {
    const z = zones.find((zz) => nearPct(zz.center, p, tolPct));
    if (z) { z.touches.push(p); z.center = z.touches.reduce((a, b) => a + b, 0) / z.touches.length; }
    else zones.push({ center: p, touches: [p] });
  }
  return zones.filter((z) => z.touches.length >= 2).sort((a, b) => b.touches.length - a.touches.length);
}

// ----------------------------------------------------------------------- indicators

export function emaSeries(vals: number[], period: number): Array<number | null> {
  if (vals.length < period) return [];
  const k = 2 / (period + 1);
  const out: Array<number | null> = new Array(vals.length).fill(null);
  let acc = 0;
  for (let i = 0; i < period; i += 1) acc += vals[i];
  out[period - 1] = acc / period;
  for (let i = period; i < vals.length; i += 1) out[i] = vals[i] * k + (out[i - 1] as number) * (1 - k);
  return out;
}

export function atrSeries(series: Bar[], period = 14): Array<number | null> {
  if (series.length < period + 1) return [];
  const tr: number[] = new Array(series.length).fill(0);
  for (let i = 1; i < series.length; i += 1) {
    const b = series[i];
    const prevC = series[i - 1].c;
    tr[i] = Math.max(b.h - b.l, Math.abs(b.h - prevC), Math.abs(b.l - prevC));
  }
  const out: Array<number | null> = new Array(series.length).fill(null);
  let acc = 0;
  for (let i = 1; i <= period; i += 1) acc += tr[i];
  out[period] = acc / period;
  for (let i = period + 1; i < series.length; i += 1) out[i] = (((out[i - 1] as number) * (period - 1)) + tr[i]) / period;
  return out;
}

export function efficiencyRatio(series: Bar[], n = 10): number | null {
  if (series.length < n + 1) return null;
  const closes = series.map((b) => b.c);
  const last = closes.length - 1;
  const net = Math.abs(closes[last] - closes[last - n]);
  let path = 0;
  for (let i = last - n + 1; i <= last; i += 1) path += Math.abs(closes[i] - closes[i - 1]);
  return path > 0 ? net / path : null;
}

export type Regime = { er: number | null; label: "trending" | "choppy" | "mixed" | null };
export function regimeFromEr(er: number | null): Regime {
  if (er == null) return { er, label: null };
  return { er, label: er >= 0.35 ? "trending" : er <= 0.15 ? "choppy" : "mixed" };
}

export function safetyLabel(stopDistance: number | null, atr: number | null) {
  if (!atr || atr <= 0 || stopDistance == null) return null;
  const mult = stopDistance / atr;
  const label = mult < 0.5 ? "tight — normal noise could stop this out" : mult > 3 ? "wide — consider sizing down" : "reasonable";
  return { mult, label };
}

// --------------------------------------------------------------------------- levels

function emaLevels(series: Bar[]): Level[] {
  const closes = series.map((b) => b.c);
  const out: Level[] = [];
  for (const p of [20, 50, 200]) {
    const e = emaSeries(closes, p);
    const v = e.length ? e[e.length - 1] : null;
    if (v != null) out.push({ kind: "ema", period: p, price: v, label: `EMA ${p}` });
  }
  return out;
}

export interface Swing { a: Pivot; b: Pivot; size: number; up: boolean }
export function lastMajorSwing(piv: Pivot[]): Swing | null {
  if (piv.length < 2) return null;
  let best: Swing | null = null;
  const tail = piv.slice(-8);
  for (let i = 0; i + 1 < tail.length; i += 1) {
    const a = tail[i];
    const b = tail[i + 1];
    const size = Math.abs(b.price - a.price);
    if (!best || size > best.size) best = { a, b, size, up: b.price > a.price };
  }
  return best;
}

function fibLevels(swing: Swing | null): Level[] {
  if (!swing) return [];
  const lo = Math.min(swing.a.price, swing.b.price);
  const hi = Math.max(swing.a.price, swing.b.price);
  const span = hi - lo;
  return [0.236, 0.382, 0.5, 0.618, 0.786].map((r) => ({
    kind: "fib" as const,
    ratio: r,
    price: swing.up ? hi - span * r : lo + span * r,
    label: `Fib ${(r * 100).toFixed(1).replace(".0", "")}%`,
  }));
}

/** GE price psychology: offers cluster on round figures of the price's own magnitude (e.g. 700K / 750K for a 717K item). */
export function roundNumbers(price: number): Level[] {
  const magnitude = 10 ** Math.floor(Math.log10(Math.max(price, 1)));
  const step = Math.max(1, magnitude / 2);
  const base = Math.floor(price / step) * step;
  const out: Level[] = [];
  for (let i = -2; i <= 2; i += 1) {
    const v = base + i * step;
    if (v <= 0) continue;
    const major = Math.abs(v / magnitude - Math.round(v / magnitude)) < 1e-9;
    out.push({ kind: "round", price: v, label: `Round ${major ? "(major) " : ""}${fmtGp(v)}`, major });
  }
  return out;
}

const dayOf = (t: number) => Math.floor(t / 86400);

function classicPivots(series: Bar[]): Level[] {
  if (!series.length) return [];
  const lastDay = dayOf(series[series.length - 1].t);
  const prev = series.filter((b) => dayOf(b.t) === lastDay - 1);
  if (prev.length < 3) return [];
  const H = Math.max(...prev.map((b) => b.h));
  const L = Math.min(...prev.map((b) => b.l));
  const C = prev[prev.length - 1].c;
  const P = (H + L + C) / 3;
  const R = H - L;
  const levels: Level[] = [
    { kind: "pivot", price: P, label: "Pivot P" },
    { kind: "pivot", price: 2 * P - L, label: "Pivot R1" },
    { kind: "pivot", price: 2 * P - H, label: "Pivot S1" },
    { kind: "pivot", price: P + R, label: "Pivot R2" },
    { kind: "pivot", price: P - R, label: "Pivot S2" },
  ];
  return levels.filter((l) => l.price > 0);
}

/** Volume-weighted average price for the current UTC day (GE volume is real traded volume). */
function vwapLevel(series: Bar[]): Level | null {
  if (!series.length) return null;
  const today = dayOf(series[series.length - 1].t);
  let pv = 0;
  let vSum = 0;
  for (const b of series) {
    if (dayOf(b.t) !== today || !(b.v > 0)) continue;
    pv += ((b.h + b.l + b.c) / 3) * b.v;
    vSum += b.v;
  }
  return vSum > 0 ? { kind: "vwap", price: pv / vSum, label: "VWAP (today)" } : null;
}

/** A tap is an approach: price must leave the band and come back to count again. */
export function countTaps(series: Bar[], level: number, tolPct: number) {
  const tol = (level * tolPct) / 100;
  let taps = 0;
  let inside = false;
  let lastIdx = -1;
  series.forEach((b, i) => {
    const hit = b.h >= level - tol && b.l <= level + tol;
    if (hit && !inside) { taps += 1; inside = true; lastIdx = i; }
    else if (!hit) inside = false;
  });
  return { taps, lastIdx };
}

const TREND_LINE_PIVOT_CAP = 60;
export function trendLines(piv: Pivot[], series: Bar[], tolPct: number): TrendLine[] {
  if (piv.length < 3 || !series.length) return [];
  const lines: TrendLine[] = [];
  for (const type of ["H", "L"] as const) {
    let pts = piv.filter((p) => p.type === type);
    if (pts.length > TREND_LINE_PIVOT_CAP) pts = pts.slice(pts.length - TREND_LINE_PIVOT_CAP);
    for (let i = 0; i < pts.length; i += 1) {
      for (let j = i + 1; j < pts.length; j += 1) {
        const a = pts[i];
        const b = pts[j];
        if (b.i - a.i < 3) continue;
        const slope = (b.price - a.price) / (b.i - a.i);
        let touches = 0;
        for (const p of pts) {
          const expect = a.price + slope * (p.i - a.i);
          if (expect <= 0) continue;
          if ((Math.abs(p.price - expect) / expect) * 100 <= tolPct) touches += 1;
        }
        if (touches >= 3) {
          const lastI = series.length - 1;
          const toPrice = a.price + slope * (lastI - a.i);
          if (!(toPrice > 0)) continue;
          lines.push({
            kind: "trend", type, touches, slope,
            from: { i: a.i, t: a.t, price: a.price },
            to: { i: lastI, t: series[lastI].t, price: toPrice },
            label: `${slope > 0 ? "Rising" : "Falling"} trend line off ${type === "H" ? "highs" : "lows"}, ${touches} touches`,
          });
        }
      }
    }
  }
  lines.sort((a, b) => b.touches - a.touches);
  const keep: TrendLine[] = [];
  for (const l of lines) {
    const dupSlope = (k: TrendLine) => k.type === l.type && Math.abs(k.slope - l.slope) < Math.abs(l.slope || 1e-9) * 0.25;
    const dupHere = (k: TrendLine) => k.type === l.type && l.to.price > 0 && (Math.abs(k.to.price - l.to.price) / l.to.price) * 100 <= tolPct;
    if (keep.some((k) => dupSlope(k) || dupHere(k))) continue;
    keep.push(l);
    if (keep.length >= 4) break;
  }
  return keep;
}

function fitLine(pts: Pivot[]) {
  const n = pts.length;
  if (n < 2) return null;
  let si = 0, sp = 0, sii = 0, sip = 0;
  for (const p of pts) { si += p.i; sp += p.price; sii += p.i * p.i; sip += p.i * p.price; }
  const d = n * sii - si * si;
  if (Math.abs(d) < 1e-12) return null;
  const slope = (n * sip - si * sp) / d;
  const b = (sp - slope * si) / n;
  return { slope, b, at: (i: number) => b + slope * i };
}

function maxDevPct(line: { at: (i: number) => number }, pts: Pivot[]) {
  let m = 0;
  for (const p of pts) {
    const e = line.at(p.i);
    if (!(Math.abs(e) > 0)) return Infinity;
    m = Math.max(m, (Math.abs(p.price - e) / Math.abs(e)) * 100);
  }
  return m;
}

export function classifyStructures(piv: Pivot[], series: Bar[], tolPct: number): Structure[] {
  const n = piv.length;
  const found: Structure[] = [];
  if (n < 4 || series.length < 20) return [];
  const lastI = series.length - 1;
  for (const w of [9, 8, 7, 6, 5, 4]) {
    for (const endOff of [0, 1]) {
      const end = n - 1 - endOff;
      const start = end - w + 1;
      if (start < 0 || end <= start) continue;
      const win = piv.slice(start, end + 1);
      const hs = win.filter((p) => p.type === "H");
      const ls = win.filter((p) => p.type === "L");
      if (hs.length < 2 || ls.length < 2) continue;
      const up = fitLine(hs);
      const lo = fitLine(ls);
      if (!up || !lo) continue;
      const devU = maxDevPct(up, hs);
      const devL = maxDevPct(lo, ls);
      const fitTol = Math.max(tolPct * 1.5, 0.25);
      if (devU > fitTol || devL > fitTol) continue;
      const i0 = win[0].i;
      const w0 = up.at(i0) - lo.at(i0);
      const w1 = up.at(lastI) - lo.at(lastI);
      if (!(w0 > 0) || !(w1 > 0)) continue;
      const span = lastI - i0;
      if (span < 10) continue;
      const mid = (up.at(lastI) + lo.at(lastI)) / 2;
      if (!(mid > 0)) continue;
      const su = ((up.slope * span) / mid) * 100;
      const sl = ((lo.slope * span) / mid) * 100;
      const flat = Math.max(tolPct * 1.2, 0.2);
      const dU = su > flat ? 1 : su < -flat ? -1 : 0;
      const dL = sl > flat ? 1 : sl < -flat ? -1 : 0;
      const ratio = w1 / w0;
      let label: string;
      if (dU === dL && dU !== 0) {
        if (ratio <= 0.55) label = `${dU > 0 ? "Rising wedge" : "Falling wedge"} (contracting)`;
        else if (ratio < 0.85) label = "Converging channel";
        else if (ratio > 1.25) label = "Expanding channel";
        else label = dU > 0 ? "Ascending channel" : "Descending channel";
      } else if (dU === 0 && dL === 0) {
        label = ratio <= 0.7 ? "Converging triangle" : ratio >= 1.4 ? "Diverging triangle" : "Ranging channel";
      } else if (dU === 0) {
        label = `Ascending triangle (${dL > 0 ? "contracting" : "expanding"})`;
      } else if (dL === 0) {
        label = `Descending triangle (${dU < 0 ? "contracting" : "expanding"})`;
      } else if (dU < 0 && dL > 0) {
        label = "Converging triangle";
      } else {
        label = "Diverging triangle";
      }
      const base = label.replace(/ \(.*$/, "");
      const height = Math.max(w0, w1);
      found.push({
        kind: "struct", label, base, ratio, touches: hs.length + ls.length, span, height,
        dir: STRUCT_DIR[base] ?? "neutral",
        res: { from: { i: i0, t: series[i0].t, price: up.at(i0) }, to: { i: lastI, t: series[lastI].t, price: up.at(lastI) } },
        sup: { from: { i: i0, t: series[i0].t, price: lo.at(i0) }, to: { i: lastI, t: series[lastI].t, price: lo.at(lastI) } },
        upTarget: up.at(lastI) + height,
        downTarget: lo.at(lastI) - height,
        fit: Math.max(devU, devL),
        from: series[i0].t,
      });
    }
  }
  found.sort((a, b) => (b.touches - a.touches) || (a.fit - b.fit));
  const keep: Structure[] = [];
  for (const f of found) {
    if (keep.some((k) => k.base === f.base || Math.abs(k.span - f.span) < 5)) continue;
    keep.push(f);
    if (keep.length >= 3) break;
  }
  return keep;
}

/** Confluence: each category counts once (EMA20 + EMA50 landing together is one reason, not two). */
function confluenceAt(price: number, all: Level[], tolPct: number, self: Level) {
  const tol = (price * tolPct) / 100;
  const kinds = new Set<string>();
  for (const l of all) {
    if (l === self || Math.abs(l.price - price) <= tol) kinds.add(l.kind);
  }
  return { count: kinds.size, kinds: [...kinds] };
}

export interface LevelSet {
  piv: Pivot[];
  sr: Level[];
  swing: Swing | null;
  all: Level[];
  lines: TrendLine[];
  structs: Structure[];
  last: Bar;
  atr: number | null;
  regime: Regime;
  overext: number | null;
}

/** Realised-accuracy multipliers by idea kind (level kind or pattern name). */
export type KindWeights = Record<string, number>;

export const ALL_LEVEL_KINDS: LevelKind[] = ["sr", "ema", "fib", "round", "pivot", "vwap"];

export function buildLevels(series: Bar[], pct: number, kinds: readonly LevelKind[] = ALL_LEVEL_KINDS): LevelSet | null {
  if (series.length < 3) return null;
  const piv = zigzagPivots(series, pct);
  const last = series[series.length - 1];
  const sr: Level[] = srZonesFromPivots(piv, pct).map((z) => {
    const t = countTaps(series, z.center, pct / 2);
    return { kind: "sr" as const, price: z.center, pivots: z.touches.length, taps: t.taps, lastIdx: t.lastIdx, label: `S/R zone ${fmtGp(z.center)}` };
  });
  const swing = lastMajorSwing(piv);
  const on = new Set(kinds);
  const candidates: Level[] = [...sr, ...emaLevels(series), ...fibLevels(swing), ...roundNumbers(last.c), ...classicPivots(series)];
  const vwap = vwapLevel(series);
  if (vwap) candidates.push(vwap);
  // Confluence is counted among the enabled kinds only, so turning a kind off also stops it adding reasons.
  // EMA 20/50 always stay in the set: the trend bias depends on them (they're hidden from the level list by kind below).
  const all: Level[] = candidates.filter((l) => on.has(l.kind) || (l.kind === "ema" && (l.period === 20 || l.period === 50)));
  for (const l of all) l.conf = confluenceAt(l.price, all, pct / 2, l);
  const lines = trendLines(piv, series, pct);
  const structs = classifyStructures(piv, series, pct);
  const atrArr = atrSeries(series, 14);
  const atr = atrArr.length ? (atrArr[atrArr.length - 1] as number | null) : null;
  const regime = regimeFromEr(efficiencyRatio(series, 10));
  const ema20 = all.find((l) => l.kind === "ema" && l.period === 20);
  const overext = atr && ema20 ? (last.c - ema20.price) / atr : null;
  return { piv, sr, swing, all, lines, structs, last, atr, regime, overext };
}

// ----------------------------------------------------------- multi-timeframe read

/** Coarser candles to compare the current trend against (the feed only holds the active series, so they are resampled). */
export const MTF_LADDER = [
  { label: "4H", min: 240 },
  { label: "Daily", min: 1440 },
  { label: "Weekly", min: 10080 },
] as const;

/** Median seconds between bars, in minutes. */
export function stepMinutes(bars: Bar[]): number {
  const diffs: number[] = [];
  for (let i = 1; i < bars.length; i += 1) {
    const d = bars[i].t - bars[i - 1].t;
    if (d > 0) diffs.push(d);
  }
  diffs.sort((a, b) => a - b);
  return diffs.length ? diffs[Math.floor(diffs.length / 2)] / 60 : 5;
}

/** Merge bars into coarser ones. The newest bucket is still forming, so it is dropped rather than understating its range. */
export function resampleBars(series: Bar[], bucketMinutes: number): Bar[] {
  const bucketSec = bucketMinutes * 60;
  const out: Bar[] = [];
  let cur: Bar | null = null;
  let curBucket: number | null = null;
  let v = 0;
  for (const b of series) {
    const bucket = Math.floor(b.t / bucketSec);
    if (bucket !== curBucket) {
      if (cur) out.push({ ...cur, v });
      cur = { t: bucket * bucketSec, o: b.o, h: b.h, l: b.l, c: b.c, v: 0 };
      curBucket = bucket;
      v = b.v;
    } else if (cur) {
      cur.h = Math.max(cur.h, b.h);
      cur.l = Math.min(cur.l, b.l);
      cur.c = b.c;
      v += b.v;
    }
  }
  return out;
}

export interface MtfRead {
  reads: Array<{ label: string; bias: "up" | "down" | null }>;
  bias: "up" | "down" | null;
  /** How many coarser timeframes agree with the current trend. */
  agree: number;
}

export function computeMtfRead(L: LevelSet, bars: Bar[], pct: number, kinds: readonly LevelKind[] = ALL_LEVEL_KINDS): MtfRead {
  const bias = tradeBias(L);
  const reads: MtfRead["reads"] = [{ label: "Current", bias }];
  const curMin = stepMinutes(bars);
  for (const tf of MTF_LADDER) {
    if (tf.min <= curMin * 3) continue; // not meaningfully coarser than the current chart
    const buckets = resampleBars(bars, tf.min);
    if (buckets.length < 8) continue; // too few candles to trust a bias
    const tfL = buildLevels(buckets, pct, kinds);
    reads.push({ label: tf.label, bias: tfL ? tradeBias(tfL) : null });
  }
  const agree = bias ? reads.filter((r) => r.label !== "Current" && r.bias === bias).length : 0;
  return { reads, bias, agree };
}

// ---------------------------------------------------------------------- trade ideas

export function tradeBias(L: LevelSet): "up" | "down" | null {
  const e20 = L.all.find((l) => l.kind === "ema" && l.period === 20);
  const e50 = L.all.find((l) => l.kind === "ema" && l.period === 50);
  if (e20 && e50 && (Math.abs(e20.price - e50.price) / e50.price) * 100 >= 0.02) return e20.price > e50.price ? "up" : "down";
  if (L.swing) return L.swing.up ? "up" : "down";
  return null;
}

function nextPriceInDir(pool: number[], price: number, dir: "above" | "below"): number | null {
  let best: number | null = null;
  for (const p of pool) {
    if (dir === "above" ? p > price : p < price) {
      if (best == null || Math.abs(p - price) < Math.abs(best - price)) best = p;
    }
  }
  return best;
}

export function buildSignals(L: LevelSet, pct: number, mtfAgree = 0, maxIdeas = 5, weights: KindWeights = {}): { bias: "up" | "down" | null; signals: Signal[]; watch: { price: number; label: string } | null } {
  const last = L.last;
  const bias = tradeBias(L);
  if (!bias) return { bias: null, signals: [], watch: null };

  // The GE has no shorting, so a downtrend simply means "no buy idea right now": point at the support to watch instead.
  if (bias === "down") {
    const support = L.all
      .filter((l) => l.price < last.c && (l.conf?.count ?? 0) >= 2)
      .sort((a, b) => b.price - a.price)[0];
    return { bias, signals: [], watch: support ? { price: support.price, label: support.label } : null };
  }

  const mtfBonus = mtfAgree >= 2 ? 1 : 0;
  const bufPct = Math.max(pct / 4, 0.03);
  const buf = (last.c * bufPct) / 100;
  const dist = (price: number) => (Math.abs(price - last.c) / last.c) * 100;
  const regimeWeight = L.regime.label === "choppy" ? 0.7 : L.regime.label === "trending" ? 1.15 : 1;

  type Cand = { price: number; label: string; kind: string; conf: { count: number; kinds: string[] } | null };
  const cands: Cand[] = [];
  for (const l of L.all) cands.push({ price: l.price, label: l.label, kind: l.kind, conf: l.conf ?? null });
  for (const ln of L.lines) cands.push({ price: ln.to.price, label: ln.label, kind: "trend", conf: null });
  for (const st of L.structs) cands.push({ price: st.res.to.price, label: `${st.label} upper rail`, kind: "struct", conf: null });

  // Only ideas close to price are actionable; capped so a raised (spread-driven) sensitivity can't make "near" mean 7%+.
  const tolNear = Math.min(Math.max(pct * 2.5, 0.35), 4);
  const pool = cands.map((c) => c.price);
  const actionable: Signal[] = [];
  for (const c of cands) {
    if (dist(c.price) > tolNear) continue;
    const below = c.price <= last.c;
    // Pullback buy at a level under price, or breakout buy just above one.
    const entry = below ? c.price : c.price + buf;
    const stop = c.price - buf;
    const mode = below ? "pullback buy" : "breakout buy";
    let target = nextPriceInDir(pool.filter((p) => p !== c.price), entry, "above");
    let targetNote: string;
    if (target != null) targetNote = "Target is the next level with its own reasons behind it.";
    else if (L.swing) {
      target = entry + L.swing.size;
      targetNote = `No further level beyond this one, so the target is the size of the last major swing (${fmtGp(L.swing.size)} gp) projected from entry.`;
    } else {
      target = entry + Math.abs(entry - stop) * 2;
      targetNote = "No further level or swing to measure from: this target is just 2x the stop distance as a placeholder. Size down, or wait for more structure.";
    }
    const risk = Math.abs(entry - stop);
    const reward = rewardFor(true, entry, target);
    // A buy whose target does not clear the 2% sell tax is not a trade on the GE.
    if (!(reward > 0) || !(stop > 0)) continue;
    const rr = risk > 0 ? reward / risk : 0;
    const reasons = (c.conf ? c.conf.count : 0) + mtfBonus;
    const net = netProfitAfterTax(entry, target);
    actionable.push({ ...c, entry, stop, target, rr, reasons, score: rr * (1 + reasons * 0.3) * regimeWeight * (weights[c.kind] ?? 1) * profitBoost(entry, target), mode, targetNote, net, roiPct: entry > 0 ? (net / entry) * 100 : 0, stretch: stretchSell(L, target), bias, safety: safetyLabel(risk, L.atr) });
  }
  actionable.sort((a, b) => b.score - a.score);
  const keep: Signal[] = [];
  for (const s of actionable) {
    if (keep.some((k) => (Math.abs(k.price - s.price) / s.price) * 100 < pct / 2)) continue;
    keep.push(s);
    if (keep.length >= maxIdeas) break;
  }

  let watch: { price: number; label: string } | null = null;
  if (!keep.length) {
    for (const c of cands) {
      if (dist(c.price) <= tolNear) continue;
      if (!watch || dist(c.price) < dist(watch.price)) watch = { price: c.price, label: c.label };
    }
  }

  let market: Signal | null = null;
  if (!keep.length) {
    // A market buy fills at the current BUY price (the low side of the spread), not the mid.
    const entry = last.l;
    const stopDist = L.atr ? L.atr * 1.5 : ((last.c * bufPct) / 100) * 4;
    const stop = entry - stopDist;
    let target = nextPriceInDir(pool, entry, "above");
    let targetNote: string;
    if (target != null) targetNote = "No level close enough to enter on yet, so this is a market entry at the current buy price. Stop is 1.5x ATR, not a level: a weaker idea than a level-backed one.";
    else if (L.swing) {
      target = entry + L.swing.size;
      targetNote = `No level in range, so the target is the last major swing size (${fmtGp(L.swing.size)} gp) projected from entry. Stop is 1.5x ATR.`;
    } else {
      target = entry + stopDist * 2;
      targetNote = "No level or swing to measure from: target is 2x the ATR stop as a placeholder. Weakest idea this panel will give; size down.";
    }
    const reward = rewardFor(true, entry, target);
    if (target > 0 && stop > 0 && reward > 0) {
      const risk = Math.abs(entry - stop);
      const rr = risk > 0 ? reward / risk : 0;
      const net = netProfitAfterTax(entry, target);
      market = { price: entry, label: "Market price, no level behind it", kind: "market", conf: null, entry, stop, target, rr, reasons: 0, score: rr * regimeWeight * profitBoost(entry, target), mode: "market buy", targetNote, net, roiPct: entry > 0 ? (net / entry) * 100 : 0, stretch: stretchSell(L, target), bias, safety: safetyLabel(risk, L.atr) };
    }
  }
  return { bias, signals: keep.length ? keep : market ? [market] : [], watch };
}

// ----------------------------------------------------------------------- full scan

export interface ScanResult {
  bars: Bar[];
  pct: number;
  requestedPct: number;
  pctRaised: boolean;
  spreadPct: number;
  L: LevelSet;
  patterns: PatternHit[];
  bias: "up" | "down" | null;
  signals: Signal[];
  watch: { price: number; label: string } | null;
  best: { kind: "signal"; signal: Signal } | { kind: "pattern"; pattern: PatternHit; score: number } | null;
  nearestAbove: Level | null;
  nearestBelow: Level | null;
  mtf: MtfRead;
}

/** Net gp per item after the 2% GE tax if you buy at `entry` and sell at `target` (long ideas only). */
export function netProfitAfterTax(entry: number, target: number): number {
  return target - geTax(target) - entry;
}

export interface ScanOptions {
  kinds?: readonly LevelKind[];
  maxIdeas?: number;
  /** Score multiplier per idea kind learned from past outcomes (1 = neutral). */
  weights?: KindWeights;
}

export function scan(points: ItemChartPoint[], requestedPct: number, opts: ScanOptions = {}): ScanResult | null {
  const bars = barsFromPoints(points);
  if (bars.length < 12) return null;
  const eff = effectivePct(requestedPct, bars);
  const L = buildLevels(bars, eff.pct, opts.kinds);
  if (!L) return null;
  // Bullish patterns whose target doesn't clear the sell tax are dropped; bearish ones stay only as warnings for holders.
  const patterns = dedupePatterns(scanPatterns(L.piv).filter((p) => p.dir === "bear" || p.rr > 0));
  const mtf = computeMtfRead(L, bars, eff.pct, opts.kinds);
  const weights = opts.weights ?? {};
  const { bias, signals, watch } = buildSignals(L, eff.pct, mtf.agree, opts.maxIdeas ?? 5, weights);

  // Best pick = highest score across trend-following signals and (recent) reversal patterns.
  // Pattern score mirrors the userscript: R:R scaled by one independent reason.
  let best: ScanResult["best"] = signals.length ? { kind: "signal", signal: signals[0] } : null;
  const lastT = bars[bars.length - 1].t;
  const window = (bars[bars.length - 1].t - bars[0].t) * 0.6;
  for (const p of patterns) {
    if (p.dir === "bear" || lastT - p.t1 > window) continue; // no shorting: a bearish pattern is never a "best pick"
    const score = p.rr * 1.3 * (weights[p.kind] ?? 1) * profitBoost(p.entry, p.target);
    const current = best ? (best.kind === "signal" ? best.signal.score : best.score) : -1;
    if (score > current) best = { kind: "pattern", pattern: p, score };
  }

  const price = L.last.c;
  const above = L.all.filter((l) => l.price > price && (l.conf?.count ?? 0) >= 2).sort((a, b) => a.price - b.price)[0] ?? null;
  const below = L.all.filter((l) => l.price < price && (l.conf?.count ?? 0) >= 2).sort((a, b) => b.price - a.price)[0] ?? null;
  return { bars, pct: eff.pct, requestedPct, pctRaised: eff.raised, spreadPct: eff.spreadPct, L, patterns, bias, signals, watch, best, nearestAbove: above, nearestBelow: below, mtf };
}
