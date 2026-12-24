export interface RandomCandidate {
  itemId: number;
  itemName: string;
  volume24h: number;
  buy: number;
  sell: number;
}

export interface RandomizerFilters {
  blockedIds: ReadonlySet<number>;
  blockedNames: ReadonlySet<string>;
  /** Item to avoid returning again (the one currently on screen). */
  excludeName?: string;
}

/** "Moderate volume" tier of the trade-quality score: below this an item is effectively untradeable. */
export const MIN_RANDOM_VOLUME = 5_000;
/** ...and it has to move real money: 24h units x price below this is a dead market however many units trade. */
export const MIN_RANDOM_TURNOVER_GP = 5_000_000;
const FALLBACK_POOL = 100;

/**
 * Picks a random item weighted towards high 24h trade volume, so the Randomizer
 * lands on items people actually flip instead of dead listings.
 *
 * - candidates need a live buy and sell price, at least MIN_RANDOM_VOLUME units/day and
 *   MIN_RANDOM_TURNOVER_GP of daily turnover (volume x mid price), so 3gp feathers don't win on units alone
 * - weight = sqrt(turnover): busy, valuable markets are strongly favoured but a few monsters can't dominate
 * - if fewer than 20 items qualify, the top FALLBACK_POOL by turnover are used instead
 * - returns null when there is nothing with any volume at all
 */
export function pickWeightedItem(
  rows: readonly RandomCandidate[],
  filters: RandomizerFilters,
  rng: () => number = Math.random,
): string | null {
  const exclude = (filters.excludeName ?? "").trim().toLowerCase();
  const usable = rows.filter((row) => {
    const name = row.itemName.trim();
    if (!name || row.volume24h <= 0 || !(row.buy > 0) || !(row.sell > 0)) return false;
    if (filters.blockedIds.has(row.itemId) || filters.blockedNames.has(name.toLowerCase())) return false;
    return name.toLowerCase() !== exclude;
  });
  if (!usable.length) return null;

  const turnover = (row: RandomCandidate) => row.volume24h * ((row.buy + row.sell) / 2);
  let pool = usable.filter((row) => row.volume24h >= MIN_RANDOM_VOLUME && turnover(row) >= MIN_RANDOM_TURNOVER_GP);
  if (pool.length < 20) {
    pool = [...usable].sort((a, b) => turnover(b) - turnover(a)).slice(0, FALLBACK_POOL);
  }

  const weights = pool.map((row) => Math.sqrt(turnover(row)));
  const total = weights.reduce((sum, w) => sum + w, 0);
  let roll = rng() * total;
  for (let i = 0; i < pool.length; i += 1) {
    roll -= weights[i];
    if (roll <= 0) return pool[i].itemName;
  }
  return pool[pool.length - 1].itemName;
}
