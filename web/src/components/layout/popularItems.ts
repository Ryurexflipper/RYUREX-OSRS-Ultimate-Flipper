import type { LivePriceRow } from "@/lib/schemas/live-prices";

/**
 * Items to suggest when the search box is empty: the busiest markets right now, ranked by 24h turnover
 * (units traded x mid price) so cheap high-count items like feathers don't crowd out real flips.
 */
export function popularItems(rows: readonly LivePriceRow[], limit = 6): LivePriceRow[] {
  return rows
    .filter((row) => row.itemName.trim() && row.instabuyPrice > 0 && row.instasellPrice > 0 && row.volume24h > 0)
    .map((row) => ({ row, turnover: row.volume24h * ((row.instabuyPrice + row.instasellPrice) / 2) }))
    .sort((a, b) => b.turnover - a.turnover)
    .slice(0, limit)
    .map((entry) => entry.row);
}
