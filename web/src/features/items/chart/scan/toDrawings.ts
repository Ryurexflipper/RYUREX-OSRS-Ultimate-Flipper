import type { Drawing } from "@/lib/schemas/chartLayouts";
import { createDrawing, type DrawingPoint } from "../drawings/model";
import { formatGpPlain } from "../format";
import type { Level, PatternHit, ScanResult, Signal, Structure, TrendLine } from "./engine";

/** Every drawing this module creates has an id starting with this, so a re-scan can replace them cleanly. */
export const SCAN_PREFIX = "scan-";
export const isScanDrawing = (d: Drawing) => d.id.startsWith(SCAN_PREFIX);

export interface DrawScope { symbol: string; timeframe: string }

/**
 * Where scan drawings start and how far they reach. Everything is drawn from the LAST bar forward
 * into the empty space on the right ("continue onwards from there") instead of across the history.
 */
export interface DrawCtx {
  scope: DrawScope;
  /** Time of the newest bar. */
  lastT: number;
  /** Seconds per bar. */
  stepSec: number;
  /** How many bars to project forward. */
  horizonBars: number;
  styleName: string;
}

export const endTime = (ctx: DrawCtx) => ctx.lastT + Math.max(1, ctx.horizonBars) * Math.max(60, ctx.stepSec);

const GREEN = "#00d68f";
const RED = "#ff4d5f";
const BLUE = "#4da3ff";
const GREY = "#94a3b8";
const AMBER = "#ffd166";

/** Deterministic where it matters (same kind+price => same id => redraw replaces, never duplicates). */
function make(
  type: Drawing["type"],
  points: DrawingPoint[],
  scope: DrawScope,
  key: string,
  style: Partial<Drawing["style"]>,
): Drawing {
  const base = createDrawing(type, points, scope, style);
  const safe = key.replace(/[^A-Za-z0-9._:-]/g, "_").slice(0, 48);
  return { ...base, id: `${SCAN_PREFIX}${safe || base.id}` };
}

const pt = (time: number, price: number): DrawingPoint => ({ time, price });
const priceKey = (p: number) => Math.round(p);
const pct = (from: number, to: number) => `${to >= from ? "+" : ""}${(((to - from) / from) * 100).toFixed(1)}%`;

/** A horizontal line that starts at the newest bar and runs forward. */
function forwardLine(price: number, ctx: DrawCtx, key: string, style: Partial<Drawing["style"]>): Drawing {
  return make("trendline", [pt(ctx.lastT, price), pt(endTime(ctx), price)], ctx.scope, key, style);
}

/** TradingView-style long position: green box entry -> target, red box entry -> stop, entry line on top. */
function longPosition(entry: number, stop: number, target: number, ctx: DrawCtx, keyBase: string, tag: string): Drawing[] {
  const end = endTime(ctx);
  return [
    make("rect", [pt(ctx.lastT, entry), pt(end, target)], ctx.scope, `${keyBase}-target-${priceKey(target)}`, {
      color: GREEN, width: 1, dash: "solid", label: `Target ${formatGpPlain(target)} ${pct(entry, target)}`,
    }),
    make("rect", [pt(ctx.lastT, entry), pt(end, stop)], ctx.scope, `${keyBase}-stop-${priceKey(stop)}`, {
      color: RED, width: 1, dash: "solid", label: `Stop ${formatGpPlain(stop)} ${pct(entry, stop)}`,
    }),
    forwardLine(entry, ctx, `${keyBase}-entry-${priceKey(entry)}`, { color: GREEN, width: 2, dash: "solid", label: `${tag} ${formatGpPlain(entry)}` }),
  ];
}

export function signalDrawings(sig: Signal, ctx: DrawCtx): Drawing[] {
  return longPosition(sig.entry, sig.stop, sig.target, ctx, "sig", "Buy");
}

export function patternDrawings(p: PatternHit, ctx: DrawCtx): Drawing[] {
  if (p.dir === "bear") {
    // Bearish patterns are warnings for holders: only the trigger and the downside it points at.
    return [
      forwardLine(p.entry, ctx, `pat-warn-${priceKey(p.entry)}`, { color: RED, width: 2, dash: "dash", label: `${p.kind}: bearish below ${formatGpPlain(p.entry)}` }),
      forwardLine(p.target, ctx, `pat-down-${priceKey(p.target)}`, { color: RED, width: 1, dash: "dot", label: `downside ${formatGpPlain(p.target)}` }),
    ];
  }
  return longPosition(p.entry, p.stop, p.target, ctx, "pat", "Buy");
}

export function levelDrawings(levels: Level[], ctx: DrawCtx): Drawing[] {
  return levels.map((l) =>
    forwardLine(l.price, ctx, `lvl-${l.kind}-${priceKey(l.price)}`, {
      color: l.kind === "sr" ? BLUE : l.kind === "fib" ? AMBER : GREY,
      width: l.kind === "sr" ? 2 : 1,
      dash: l.kind === "sr" ? "solid" : "dot",
      // Labels like "S/R zone 697,173" or "Round 700,000" already carry their price; don't print it twice.
      label: l.label.includes(formatGpPlain(l.price)) ? l.label : `${l.label} ${formatGpPlain(l.price)}`,
    }),
  );
}

/** Extend a segment forward to the end of the projection, keeping its slope. */
function extend(from: { t: number; price: number }, to: { t: number; price: number }, endT: number): DrawingPoint {
  const dt = to.t - from.t;
  const slope = dt > 0 ? (to.price - from.price) / dt : 0;
  return pt(endT, Math.max(0.01, to.price + slope * (endT - to.t)));
}

export function structureDrawings(st: Structure, ctx: DrawCtx): Drawing[] {
  const end = endTime(ctx);
  const color = st.dir === "bull" ? GREEN : st.dir === "bear" ? RED : BLUE;
  const key = `${st.base}-${st.from}`;
  const upEnd = extend(st.res.from, st.res.to, end);
  const loEnd = extend(st.sup.from, st.sup.to, end);
  return [
    make("trendline", [pt(st.res.from.t, st.res.from.price), upEnd], ctx.scope, `struct-up-${key}`, { color, width: 2, dash: "solid", label: st.label }),
    make("trendline", [pt(st.sup.from.t, st.sup.from.price), loEnd], ctx.scope, `struct-lo-${key}`, { color, width: 2, dash: "solid", label: "" }),
    make("trendline", [pt(st.res.from.t, (st.res.from.price + st.sup.from.price) / 2), pt(end, (upEnd.price + loEnd.price) / 2)], ctx.scope, `struct-mid-${key}`, { color: GREY, width: 1, dash: "dot", label: "" }),
  ];
}

export function trendLineDrawing(tl: TrendLine, ctx: DrawCtx): Drawing {
  const end = extend(tl.from, tl.to, endTime(ctx));
  return make("trendline", [pt(tl.from.t, tl.from.price), end], ctx.scope, `trend-${tl.type}-${tl.from.t}`, {
    color: tl.slope > 0 ? GREEN : RED,
    width: 2,
    dash: "solid",
    label: `${tl.type === "H" ? "highs" : "lows"} line · ${tl.touches} touches`,
  });
}

/**
 * Direction line: a least-squares line through the closes of the recent half of the window, carried on past the newest
 * bar. It needs no pivots, so it exists on every timeframe, including those where no 3-touch trend line has formed.
 */
export function regressionDrawing(result: ScanResult, ctx: DrawCtx): Drawing | null {
  const bars = result.bars;
  const n = Math.min(bars.length, Math.max(12, Math.round(bars.length * 0.5)));
  if (n < 12) return null;
  const win = bars.slice(bars.length - n);
  let si = 0, sp = 0, sii = 0, sip = 0;
  win.forEach((b, i) => { si += i; sp += b.c; sii += i * i; sip += i * b.c; });
  const den = n * sii - si * si;
  if (Math.abs(den) < 1e-12) return null;
  const slope = (n * sip - si * sp) / den;
  const icpt = (sp - slope * si) / n;
  const ahead = (endTime(ctx) - win[n - 1].t) / Math.max(60, ctx.stepSec);
  const startPrice = icpt;
  const endPrice = icpt + slope * (n - 1 + ahead);
  if (!(startPrice > 0) || !(endPrice > 0)) return null;
  const up = slope >= 0;
  return make("trendline", [pt(win[0].t, startPrice), pt(endTime(ctx), endPrice)], ctx.scope, `reg-${up ? "up" : "down"}`, {
    color: up ? GREEN : RED,
    width: 1,
    dash: "dot",
    label: `Direction ${up ? "up" : "down"} ${pct(result.L.last.c, endPrice)} by the end`,
  });
}

export function zoneDrawing(level: Level, tolPct: number, ctx: DrawCtx): Drawing {
  const half = (level.price * tolPct) / 100;
  return make("rect", [pt(ctx.lastT, level.price + half), pt(endTime(ctx), Math.max(0.01, level.price - half))], ctx.scope, `zone-${priceKey(level.price)}`, {
    color: BLUE,
    width: 1,
    dash: "solid",
    label: `S/R ${formatGpPlain(level.price)}`,
  });
}

/** What the current scan drawings are, in words ("setup, 2 levels, structure ..."), so the count on the Clear button can be matched to the chart. */
export function describeScanDrawings(drawings: Drawing[]): string {
  const own = drawings.filter(isScanDrawing);
  const has = (prefix: string) => own.filter((d) => d.id.startsWith(`${SCAN_PREFIX}${prefix}`)).length;
  const parts: string[] = [];
  const setups = has("sig-target") + has("pat-target");
  if (setups) parts.push(`${setups} setup${setups === 1 ? "" : "s"} (target, stop, entry)`);
  if (has("pat-warn")) parts.push("warning level");
  if (has("lvl-")) parts.push(`${has("lvl-")} level${has("lvl-") === 1 ? "" : "s"}`);
  if (has("struct-up")) parts.push("structure rails");
  if (has("trend-")) parts.push("trend line");
  if (has("reg-")) parts.push("direction line");
  if (has("zone-")) parts.push("S/R zone");
  return parts.join(" · ");
}

/** Median seconds between bars. */
export function barStepSec(result: ScanResult): number {
  const bars = result.bars;
  const diffs: number[] = [];
  for (let i = 1; i < bars.length; i += 1) {
    const d = bars[i].t - bars[i - 1].t;
    if (d > 0) diffs.push(d);
  }
  diffs.sort((a, b) => a - b);
  return diffs.length ? diffs[Math.floor(diffs.length / 2)] : 300;
}

export function makeCtx(result: ScanResult, scope: DrawScope, styleName: string, horizonBars: number): DrawCtx {
  return { scope, lastT: result.L.last.t, stepSec: barStepSec(result), horizonBars, styleName };
}

export interface BundleOptions {
  /** Levels drawn next to the best pick (nearest above and below price first). */
  maxLevels?: number;
  structures?: boolean;
  trendLine?: boolean;
  zone?: boolean;
}

/** The nearest confluence levels around price, alternating above / below so both sides are covered. */
export function nearestLevels(result: ScanResult, count: number): Level[] {
  const price = result.L.last.c;
  const strong = result.L.all.filter((l) => (l.conf?.count ?? 0) >= 2 && l.kind !== "round");
  const above = strong.filter((l) => l.price > price).sort((a, b) => a.price - b.price);
  const below = strong.filter((l) => l.price <= price).sort((a, b) => b.price - a.price);
  const out: Level[] = [];
  for (let i = 0; out.length < count && (i < above.length || i < below.length); i += 1) {
    if (above[i] && out.length < count) out.push(above[i]);
    if (below[i] && out.length < count) out.push(below[i]);
  }
  return out;
}

/**
 * "Draw best setups": by default only the best pick as a long-position box and the two nearest
 * strong levels, all projected forward from the newest bar. Structures, the best trend line and the
 * S/R zone are opt-in (scan settings) because stacking them makes the chart unreadable.
 */
export function bestSetupDrawings(result: ScanResult, ctx: DrawCtx, opts: BundleOptions = {}): Drawing[] {
  const out: Drawing[] = [];
  if (result.best?.kind === "signal") out.push(...signalDrawings(result.best.signal, ctx));
  else if (result.best?.kind === "pattern") out.push(...patternDrawings(result.best.pattern, ctx));

  out.push(...levelDrawings(nearestLevels(result, opts.maxLevels ?? 2), ctx));

  if (opts.structures && result.L.structs[0]) out.push(...structureDrawings(result.L.structs[0], ctx));
  if (opts.trendLine && result.L.lines[0]) out.push(trendLineDrawing(result.L.lines[0], ctx));
  if (opts.trendLine) {
    const direction = regressionDrawing(result, ctx);
    if (direction) out.push(direction);
  }
  if (opts.zone && result.L.sr[0]) out.push(zoneDrawing(result.L.sr[0], result.pct / 2, ctx));
  return out;
}
