import type { Bar, KindWeights, PatternHit, Signal } from "./engine";

/**
 * Self-tracking: every buy idea / bullish pattern the scan shows is logged, later checked against the
 * candles that actually printed, and the realised win rate per kind nudges that kind's score. Weights
 * stay neutral (1) until there is enough resolved history; an outcome that can't be seen is never guessed.
 * Pure functions: the caller owns storage and the clock.
 */
export type HistStatus = "pending" | "win" | "loss" | "unverified";

export interface HistEntry {
  id: string;
  /** `${symbol}|${timeframe id}` - an entry can only be checked against the series it was logged on. */
  ctxKey: string;
  kind: string;
  mode: string;
  entry: number;
  stop: number;
  target: number;
  /** Price when it was logged: decides whether the entry is a pullback (limit below) or a breakout (above). */
  ref: number;
  rr: number;
  reasons: number;
  score: number;
  ts: number;
  status: HistStatus;
}

export const HISTORY_CAP = 300;
export const HISTORY_STALE_SEC = 30 * 24 * 3600;
export const HISTORY_DEDUPE_SEC = 24 * 3600;
export const WEIGHT_MIN_SAMPLES = 8;
export const WEIGHT_MIN = 0.6;
export const WEIGHT_MAX = 1.6;

export interface Loggable {
  kind: string;
  mode?: string;
  entry: number;
  stop: number;
  target: number;
  rr: number;
  reasons?: number;
  score?: number;
}

export const fromSignal = (s: Signal): Loggable => ({ kind: s.kind, mode: s.mode, entry: s.entry, stop: s.stop, target: s.target, rr: s.rr, reasons: s.reasons, score: s.score });
/** Bearish patterns are warnings, not trades, so they are never tracked. */
export const fromPattern = (p: PatternHit): Loggable | null => (p.dir === "bull" ? { kind: p.kind, mode: p.kind, entry: p.entry, stop: p.stop, target: p.target, rr: p.rr } : null);

let counter = 0;
const newId = (now: number) => `h${now}${(counter += 1).toString(36)}`;

/** Appends ideas not already logged for this context+kind near the same entry within 24h. */
export function logEntries(history: HistEntry[], ctxKey: string, ideas: Loggable[], ref: number, nowSec: number): { history: HistEntry[]; added: number } {
  const next = [...history];
  let added = 0;
  for (const idea of ideas) {
    if (!(idea.entry > 0) || !(idea.stop > 0) || !(idea.target > idea.entry) || !(idea.stop < idea.entry)) continue;
    const dupe = next.some((h) => h.ctxKey === ctxKey && h.kind === idea.kind && nowSec - h.ts < HISTORY_DEDUPE_SEC && (Math.abs(h.entry - idea.entry) / idea.entry) * 100 < 0.3);
    if (dupe) continue;
    next.push({
      id: newId(nowSec), ctxKey, kind: idea.kind, mode: idea.mode ?? idea.kind,
      entry: idea.entry, stop: idea.stop, target: idea.target, ref,
      rr: idea.rr, reasons: idea.reasons ?? 0, score: idea.score ?? 0, ts: nowSec, status: "pending",
    });
    added += 1;
  }
  return { history: added ? next.slice(-HISTORY_CAP) : history, added };
}

/**
 * Walks pending entries for this context against the bars printed after they were logged:
 * the entry has to fill first (pullback: price trades down to it; breakout: up to it), then whichever of
 * stop / target trades first decides it. A bar touching both counts as a loss (a resting stop is the
 * side that is guaranteed to trigger). Old entries that never resolve become "unverified".
 */
export function resolveEntries(history: HistEntry[], ctxKey: string, bars: Bar[], nowSec: number): { history: HistEntry[]; changed: boolean } {
  let changed = false;
  const next = history.map((h) => {
    if (h.status !== "pending") return h;
    if (nowSec - h.ts > HISTORY_STALE_SEC) {
      changed = true;
      return { ...h, status: "unverified" as const };
    }
    if (h.ctxKey !== ctxKey) return h; // that series is not loaded: leave it pending
    const pullback = h.entry <= h.ref;
    let filled = false;
    for (const b of bars) {
      if (b.t <= h.ts) continue;
      if (!filled) {
        filled = pullback ? b.l <= h.entry : b.h >= h.entry;
        if (!filled) continue;
      }
      const hitStop = b.l <= h.stop;
      const hitTarget = b.h >= h.target;
      if (hitStop) {
        changed = true;
        return { ...h, status: "loss" as const };
      }
      if (hitTarget) {
        changed = true;
        return { ...h, status: "win" as const };
      }
    }
    return h;
  });
  return { history: changed ? next : history, changed };
}

export interface KindStats {
  wins: number;
  losses: number;
}

export function aggregate(history: HistEntry[]): Record<string, KindStats> {
  const out: Record<string, KindStats> = {};
  for (const h of history) {
    if (h.status !== "win" && h.status !== "loss") continue;
    const k = (out[h.kind] ??= { wins: 0, losses: 0 });
    if (h.status === "win") k.wins += 1;
    else k.losses += 1;
  }
  return out;
}

/** Neutral until enough resolved samples, then realised win rate against a 50% baseline, clamped to 0.6..1.6. */
export function weightFor(stats: KindStats | undefined): number {
  if (!stats) return 1;
  const n = stats.wins + stats.losses;
  if (n < WEIGHT_MIN_SAMPLES) return 1;
  return Math.max(WEIGHT_MIN, Math.min(WEIGHT_MAX, stats.wins / n / 0.5));
}

export function weightsFrom(history: HistEntry[]): KindWeights {
  const out: KindWeights = {};
  for (const [kind, stats] of Object.entries(aggregate(history))) {
    const w = weightFor(stats);
    if (w !== 1) out[kind] = w;
  }
  return out;
}
