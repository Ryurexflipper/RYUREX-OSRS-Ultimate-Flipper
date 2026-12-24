import { geTax } from "@/lib/geTax";
import type { PaperTraderTrade } from "@/lib/schemas/paperTrader";

/**
 * Honest summary statistics for simulated GE flips.
 *
 * - Trades closed as `buy_unfilled` never held a position: they count toward
 *   slot-hours and the exit mix, but not toward profit statistics.
 * - t-stat = mean ROI / sample std ROI * sqrt(n). Under 2 the result could be luck.
 * - Hold-out = the latest 30% of closed trades, so drift between the full run
 *   and recent trades is visible.
 */

export const HOLDOUT_FRACTION = 0.3;

export type ExitMix = Record<string, number>;

export interface SampleStats {
  trades: number;
  netProfit: number;
  expectancy: number | null;
  tStat: number | null;
  winRate: number | null;
}

export interface PaperTraderMetrics extends SampleStats {
  grossProfit: number;
  taxPaid: number;
  profitFactor: number | null;
  maxDrawdown: number;
  slotHours: number;
  gpPerSlotHour: number | null;
  unfilledBuys: number;
  exitMix: ExitMix;
  fillTimeRatio: number | null;
  holdout: SampleStats;
  /** Positions still holding stock. */
  heldCount: number;
  /** Their profit if sold now after tax; null when none has a live price. */
  openUnrealised: number | null;
  /** Held positions without a live price (not in openUnrealised). */
  openUnpriced: number;
}

type Trade = PaperTraderTrade;

const num = (v: unknown): number => (typeof v === "number" && Number.isFinite(v) ? v : 0);

function isClosed(t: Trade): boolean {
  return t.status === "closed";
}

function isPosition(t: Trade): boolean {
  return isClosed(t) && t.exit_reason !== "buy_unfilled";
}

function sampleStats(trades: Trade[]): SampleStats {
  const n = trades.length;
  if (n === 0) return { trades: 0, netProfit: 0, expectancy: null, tStat: null, winRate: null };
  const net = trades.reduce((s, t) => s + num(t.actual_profit), 0);
  const rois = trades.map((t) => num(t.actual_roi_pct));
  const mean = rois.reduce((s, r) => s + r, 0) / n;
  let tStat: number | null = null;
  if (n >= 2) {
    const variance = rois.reduce((s, r) => s + (r - mean) ** 2, 0) / (n - 1);
    const sd = Math.sqrt(variance);
    tStat = sd > 0 ? (mean / sd) * Math.sqrt(n) : null;
  }
  const wins = trades.filter((t) => num(t.actual_profit) > 0).length;
  return { trades: n, netProfit: net, expectancy: net / n, tStat, winRate: wins / n };
}

function median(values: number[]): number | null {
  if (values.length === 0) return null;
  const s = [...values].sort((a, b) => a - b);
  const mid = Math.floor(s.length / 2);
  return s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) / 2;
}

/** Tax actually paid on the exit of one closed position. */
function exitTax(t: Trade): number {
  const qty = num(t.qty);
  if (t.exit_reason === "target_reached") return num(t.tax) * qty;
  const price = num(t.price_at_close);
  return price > 0 ? geTax(price, t.item_name) * qty : 0;
}

export function computePaperTraderMetrics(allTrades: Trade[]): PaperTraderMetrics {
  const closed = allTrades.filter(isClosed);
  const positions = closed
    .filter(isPosition)
    .sort((a, b) => num(a.closed_ts) - num(b.closed_ts));

  const base = sampleStats(positions);
  const taxPaid = positions.reduce((s, t) => s + exitTax(t), 0);

  let winsGp = 0;
  let lossesGp = 0;
  let equity = 0;
  let peak = 0;
  let maxDrawdown = 0;
  for (const t of positions) {
    const p = num(t.actual_profit);
    if (p > 0) winsGp += p;
    else lossesGp += -p;
    equity += p;
    peak = Math.max(peak, equity);
    maxDrawdown = Math.max(maxDrawdown, peak - equity);
  }

  const slotHours = closed.reduce((s, t) => {
    const open = num(t.open_ts);
    const end = num(t.closed_ts);
    return open > 0 && end > open ? s + (end - open) / 3600 : s;
  }, 0);

  const exitMix: ExitMix = {};
  for (const t of closed) {
    const key = t.exit_reason || "unknown";
    exitMix[key] = (exitMix[key] ?? 0) + 1;
  }

  const ratios = positions
    .filter((t) => t.exit_reason === "target_reached")
    .map((t) => {
      const est = num(t.est_buy_fill_secs) + num(t.est_sell_fill_secs);
      const actual = num(t.actual_fill_secs) || num(t.closed_ts) - num(t.open_ts);
      return est > 0 && actual > 0 ? actual / est : 0;
    })
    .filter((r) => r > 0);

  const held = allTrades.filter((t) => !["closed", "cancelled", "buy_queued", "aborted"].includes(t.status));
  const openValues = held.flatMap((t) => (typeof t.unrealised_profit === "number" ? [t.unrealised_profit] : []));

  const holdoutStart = Math.floor(positions.length * (1 - HOLDOUT_FRACTION));

  return {
    ...base,
    grossProfit: base.netProfit + taxPaid,
    taxPaid,
    profitFactor: lossesGp > 0 ? winsGp / lossesGp : null,
    maxDrawdown,
    slotHours,
    gpPerSlotHour: slotHours > 0 ? base.netProfit / slotHours : null,
    unfilledBuys: exitMix["buy_unfilled"] ?? 0,
    exitMix,
    fillTimeRatio: median(ratios),
    holdout: sampleStats(positions.slice(holdoutStart)),
    heldCount: held.length,
    openUnrealised: openValues.length > 0 ? openValues.reduce((s, v) => s + v, 0) : null,
    openUnpriced: held.length - openValues.length,
  };
}
