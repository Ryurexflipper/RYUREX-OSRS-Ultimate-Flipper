import stats from "./backtestStats.json";

/**
 * How the Scan's buy ideas actually did when replayed over past prices (scripts/scan-accuracy.ts writes
 * backtestStats.json): every idea scored against the candles that followed, with the 2% sell tax on every exit.
 * The panel shows these numbers next to the ideas so nobody mistakes chart levels for a profit signal.
 */
export interface BacktestStat {
  ideas: number;
  filledPct: number;
  winPct: number;
  breakevenWinPct: number;
  avgRr: number;
  avgReturnPct: number;
}

export interface BacktestSummary {
  stat: BacktestStat;
  /** The timeframe the numbers belong to (differs from the chart's when that timeframe was not replayed). */
  basis: string;
  approx: boolean;
}

const BY_TF = stats.byTf as Record<string, BacktestStat>;
const BY_KIND = stats.byKind as Record<string, BacktestStat>;

/** Timeframes that were not replayed borrow the closest one that was. */
const NEAREST_TF: Record<string, string> = { "1m": "5m", "1w": "1d", "1mo": "1d", "6mo": "1d", "1y": "1d" };

export function backtestForTf(tfId: string): BacktestSummary | null {
  const own = BY_TF[tfId];
  if (own) return { stat: own, basis: tfId, approx: false };
  const near = NEAREST_TF[tfId];
  return near && BY_TF[near] ? { stat: BY_TF[near], basis: near, approx: true } : null;
}

export function backtestForKind(kind: string): BacktestStat | null {
  return BY_KIND[kind] ?? null;
}

export const BACKTEST_META = { generated: stats.generated, items: stats.items, ideas: stats.all.ideas, allReturnPct: stats.all.avgReturnPct };

export const signedPct = (n: number) => `${n >= 0 ? "+" : "-"}${Math.abs(n).toFixed(1)}%`;
