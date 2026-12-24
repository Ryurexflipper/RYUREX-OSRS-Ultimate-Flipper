import type { LivePriceRow } from "@/lib/schemas/live-prices";
import { geTax, resaleCost } from "@/lib/geTax";

/** How long one rotation of the ticker's picks lasts. */
export const TICKER_ROTATION_SEC = 10 * 60;
/** How many items the ticker shows at once. */
export const TICKER_SIZE = 14;
/** Candidates the rotation draws from: the best N by score, so a reshuffle never surfaces junk. */
const POOL_SIZE = 40;
const MAX_STALE_SEC = 30 * 60;
const MIN_VOLUME_24H = 1_000;
const MIN_NET_POTENTIAL_GP = 100_000;
const GOOD_GRADES = new Set(["S", "A", "B"]);

export interface TickerItem {
  itemId: number;
  name: string;
  /** What you would pay (the instant-sell price). */
  buy: number;
  /** What you would get (the instant-buy price). */
  sell: number;
  /** Profit per item after the 2% Grand Exchange tax. */
  netProfit: number;
  roiPct: number;
  grade: string;
  score: number;
}

export { geTax };

/** Small stable hash so a rotation bucket reshuffles the pool the same way for every visitor. */
function mix(itemId: number, bucket: number): number {
  let h = (itemId ^ Math.imul(bucket, 0x9e3779b1)) >>> 0;
  h = Math.imul(h ^ (h >>> 16), 0x85ebca6b) >>> 0;
  h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35) >>> 0;
  return (h ^ (h >>> 16)) >>> 0;
}

/**
 * Items worth a glance: decent quality, liquid, fresh quotes, a believable margin and good profit.
 * The best POOL_SIZE are shuffled per rotation bucket and TICKER_SIZE of them shown, so the bar changes
 * every so often while always following the real market.
 */
export function pickTickerItems(rows: LivePriceRow[], nowSec: number, size = TICKER_SIZE): TickerItem[] {
  const bucket = Math.floor(nowSec / TICKER_ROTATION_SEC);
  const pool: Array<TickerItem & { rank: number }> = [];
  for (const row of rows) {
    const buy = row.instasellPrice;
    const sell = row.instabuyPrice;
    if (!(buy > 0) || !(sell > buy)) continue;
    if (!GOOD_GRADES.has(row.tradeGrade)) continue;
    if (row.volume24h < MIN_VOLUME_24H) continue;
    if (row.updatedAt <= 0 || nowSec - row.updatedAt > MAX_STALE_SEC) continue;
    const netProfit = sell - buy - resaleCost(sell, row.itemName);
    const roiPct = (netProfit / buy) * 100;
    // A huge "margin" on a thin item is a stale quote, not an opportunity.
    if (netProfit <= 0 || roiPct < 0.5 || roiPct > 25) continue;
    const limit = row.buyLimit > 0 ? row.buyLimit : 1;
    const potential = netProfit * limit;
    if (potential < MIN_NET_POTENTIAL_GP) continue;
    pool.push({
      itemId: row.itemId,
      name: row.itemName,
      buy,
      sell,
      netProfit,
      roiPct,
      grade: row.tradeGrade,
      score: row.tradeScore,
      // Profit first, quality as a tie-breaker weight.
      rank: potential * (0.6 + row.tradeScore / 100),
    });
  }
  pool.sort((a, b) => b.rank - a.rank);
  const top = pool.slice(0, POOL_SIZE);
  top.sort((a, b) => mix(a.itemId, bucket) - mix(b.itemId, bucket));
  return top.slice(0, size).map(({ rank, ...item }) => {
    void rank;
    return item;
  });
}

/** How far below its 24h average an item must trade to count as dropping, and the cut-off above which a drop is a glitch. */
export const DIP_MIN_DROP_PCT = 3;
export const DIP_MAX_DROP_PCT = 30;
const DIP_MIN_VOLUME_24H = 2_000;
/** A drop only matters if buying a full limit at today's price would be worth this much gp back at the 24h average. */
const DIP_MIN_RECOVERY_GP = 150_000;
const DIP_MIN_AVG_PRICE = 200;

export interface DipItem {
  itemId: number;
  name: string;
  /** What you would pay now (the instant-sell price). */
  buy: number;
  /** Where it can be sold again now (the instant-buy price). */
  sell: number;
  /** Mid price over the last 24h. */
  avgMid: number;
  /** Current mid price vs the 24h mid, as a positive number: 4.2 means 4.2% below. */
  dropPct: number;
  /** Profit per item after tax if it sells at the current instant-buy price. */
  netProfit: number;
  grade: string;
}

/**
 * Items that are cheaper than usual and still tradeable: the current mid is 3-30% under the 24h average,
 * the quote is fresh, the item is liquid and the spread is believable, so a low buy has a realistic way out,
 * and a full buy limit at the dip price would be worth at least 150k gp more at the 24h average (so a 5 gp
 * item that "drops 20%" never shows). Biggest, best-supported drops first.
 */
export function pickDipItems(rows: LivePriceRow[], nowSec: number, size = TICKER_SIZE): DipItem[] {
  const out: Array<DipItem & { rank: number }> = [];
  for (const row of rows) {
    const buy = row.instasellPrice;
    const sell = row.instabuyPrice;
    if (!(buy > 0) || !(sell > 0)) continue;
    if (!(row.avgHigh24h > 0) || !(row.avgLow24h > 0)) continue;
    if (row.volume24h < DIP_MIN_VOLUME_24H) continue;
    if (row.updatedAt <= 0 || nowSec - row.updatedAt > MAX_STALE_SEC) continue;
    const mid = (buy + sell) / 2;
    const avgMid = (row.avgHigh24h + row.avgLow24h) / 2;
    const dropPct = ((avgMid - mid) / avgMid) * 100;
    if (dropPct < DIP_MIN_DROP_PCT || dropPct > DIP_MAX_DROP_PCT) continue;
    // A crossed or very wide quote means the "mid" is not a real price.
    if (sell < buy || (sell - buy) / mid > 0.25) continue;
    if (avgMid < DIP_MIN_AVG_PRICE) continue;
    const recovery = (avgMid - buy) * (row.buyLimit > 0 ? row.buyLimit : 1);
    if (recovery < DIP_MIN_RECOVERY_GP) continue;
    const netProfit = sell - buy - resaleCost(sell, row.itemName);
    // Not even break-even at today's quotes after tax: no way out at this price.
    if (netProfit <= 0) continue;
    const support = 0.5 + Math.min(1, row.volume24h / 50_000) / 2;
    out.push({
      itemId: row.itemId,
      name: row.itemName,
      buy,
      sell,
      avgMid,
      dropPct,
      netProfit,
      grade: row.tradeGrade,
      rank: dropPct * support * (0.6 + row.tradeScore / 100) * Math.log10(recovery),
    });
  }
  out.sort((a, b) => b.rank - a.rank);
  return out.slice(0, size).map(({ rank, ...item }) => {
    void rank;
    return item;
  });
}
