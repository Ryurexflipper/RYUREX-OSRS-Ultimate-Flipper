import { resaleCost } from "@/lib/geTax";

type LatestPrices = { instabuyPrice: number; instasellPrice: number } | null | undefined;
type ChartPrices = { buy?: number | null; sell?: number | null } | null | undefined;

const price = (value: number | null | undefined) => Math.max(0, Number(value) || 0);

/**
 * The prices behind the item page's profit figures. They come from the latest trades, like the dashboard and the trade
 * grade, so the page cannot show a loss next to a grade for a profit. The chart's prices are only used, as a pair, when
 * the latest trades lack one side: mixing the two sources would invent a spread nobody can trade.
 */
export function priceSnapshot(itemName: string, latest: LatestPrices, chart: ChartPrices) {
  const fromLatest = { offer: price(latest?.instasellPrice), sell: price(latest?.instabuyPrice) };
  const fromChart = { offer: price(chart?.buy), sell: price(chart?.sell) };
  const complete = (pair: typeof fromLatest) => pair.offer > 0 && pair.sell > 0;
  const hasLatest = fromLatest.offer > 0 || fromLatest.sell > 0;
  const { offer, sell } = complete(fromLatest) || (hasLatest && !complete(fromChart)) ? fromLatest : fromChart;

  const hasBothPrices = offer > 0 && sell > 0;
  const tax = resaleCost(sell, itemName);
  const spread = hasBothPrices ? sell - offer : 0;
  const netProfit = hasBothPrices ? spread - tax : 0;
  return { offer, sell, tax, spread, netProfit, netProfitPct: hasBothPrices ? (netProfit / offer) * 100 : 0, hasBothPrices };
}
