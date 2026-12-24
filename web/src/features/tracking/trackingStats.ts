/**
 * Profit statistics for the Tracking page, computed from the tracker rows the page already loads.
 * Same definitions as the plugin dashboard (engine build_dashboard): profit is est_profit, win means profit above zero,
 * ROI is profit over gold spent, tax is what the sale price lost beyond the per-unit profit.
 */

export type TrackerRow = Record<string, unknown>;

const DAY = 86_400;

export interface DailyPoint {
  day: number; // unix seconds at the start of the UTC day
  profit: number;
  cumulative: number;
}

export interface ItemStat {
  itemId: number;
  name: string;
  flips: number;
  profit: number;
  spent: number;
  roi: number;
}

export interface TrackingStats {
  flips: number;
  profit: number;
  wins: number;
  winRate: number;
  avgProfit: number;
  spent: number;
  roi: number;
  taxPaid: number;
  best: { name: string; profit: number } | null;
  worst: { name: string; profit: number } | null;
  daily: DailyPoint[];
  items: ItemStat[];
}

function num(row: TrackerRow, keys: string[]): number {
  for (const key of keys) {
    const value = Number(row[key] ?? 0);
    if (Number.isFinite(value) && value !== 0) return value;
  }
  return 0;
}

function text(row: TrackerRow, keys: string[]): string {
  for (const key of keys) {
    const value = String(row[key] ?? "").trim();
    if (value) return value;
  }
  return "";
}

export function rowTime(row: TrackerRow): number {
  return num(row, ["ts", "timestamp", "created_at"]);
}

/** Profit of the rows that happened in the last `seconds` before `now`. */
export function profitSince(rows: TrackerRow[], now: number, seconds: number): number {
  const since = now - seconds;
  return rows.reduce((sum, row) => (rowTime(row) >= since ? sum + num(row, ["est_profit"]) : sum), 0);
}

export function buildTrackingStats(rows: TrackerRow[], now: number, maxDays = 120): TrackingStats {
  let profit = 0;
  let wins = 0;
  let spent = 0;
  let taxPaid = 0;
  let best: TrackingStats["best"] = null;
  let worst: TrackingStats["worst"] = null;
  const byDay = new Map<number, number>();
  const items = new Map<number, ItemStat>();

  for (const row of rows) {
    const p = num(row, ["est_profit"]);
    const buy = num(row, ["buy", "buy_price"]);
    const sell = num(row, ["sell", "sell_price"]);
    const qty = num(row, ["qty"]);
    const unit = num(row, ["profit_unit", "margin_gp"]);
    const itemId = num(row, ["item_id"]);
    const name = text(row, ["name", "item_name"]) || (itemId ? `Item ${itemId}` : "Unknown item");
    const ts = rowTime(row);

    profit += p;
    if (p > 0) wins += 1;
    spent += buy * qty;
    taxPaid += Math.max(0, (sell - buy - unit) * qty);
    if (!best || p > best.profit) best = { name, profit: p };
    if (!worst || p < worst.profit) worst = { name, profit: p };
    if (ts > 0) {
      const day = Math.floor(ts / DAY);
      byDay.set(day, (byDay.get(day) ?? 0) + p);
    }
    const key = itemId || -1 - items.size;
    const stat = items.get(key) ?? { itemId, name, flips: 0, profit: 0, spent: 0, roi: 0 };
    stat.flips += 1;
    stat.profit += p;
    stat.spent += buy * qty;
    items.set(key, stat);
  }

  const itemRows = Array.from(items.values())
    .map((s) => ({ ...s, roi: s.spent ? (s.profit * 100) / s.spent : 0 }))
    .sort((a, b) => b.profit - a.profit);

  const daily: DailyPoint[] = [];
  if (byDay.size) {
    const days = Array.from(byDay.keys());
    const last = Math.max(Math.floor(now / DAY), ...days);
    const first = Math.max(Math.min(...days), last - (maxDays - 1));
    let running = 0;
    // days before the window still count toward the running total
    for (const [day, value] of byDay) if (day < first) running += value;
    for (let day = first; day <= last; day += 1) {
      const value = byDay.get(day) ?? 0;
      running += value;
      daily.push({ day: day * DAY, profit: value, cumulative: running });
    }
  }

  const flips = rows.length;
  return {
    flips,
    profit,
    wins,
    winRate: flips ? (wins * 100) / flips : 0,
    avgProfit: flips ? Math.round(profit / flips) : 0,
    spent,
    roi: spent ? (profit * 100) / spent : 0,
    taxPaid,
    best,
    worst,
    daily,
    items: itemRows,
  };
}
