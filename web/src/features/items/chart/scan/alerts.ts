import type { Bar } from "./engine";

/** A price watch armed from a scan level. Fires once when price trades through (or onto) the level. */
export interface PriceAlert {
  id: string;
  symbol: string;
  price: number;
  label: string;
  /** Which way price has to travel to reach it, decided when armed. */
  side: "above" | "below";
  armedAt: number;
}

export interface FiredAlert {
  id: string;
  symbol: string;
  price: number;
  label: string;
  at: number;
}

let counter = 0;

export function armAlert(alerts: PriceAlert[], symbol: string, price: number, label: string, currentPrice: number, nowSec: number): PriceAlert[] {
  if (!(price > 0) || !(currentPrice > 0)) return alerts;
  // One alert per symbol + (nearly) the same price.
  if (alerts.some((a) => a.symbol === symbol && Math.abs(a.price - price) / price < 0.0005)) return alerts;
  counter += 1;
  return [...alerts, { id: `a${nowSec}${counter.toString(36)}`, symbol, price, label, side: price >= currentPrice ? "above" : "below", armedAt: nowSec }];
}

/**
 * Checks armed alerts for a symbol against the candles printed since they were armed. "Above" fires when
 * a candle's sell high reaches the level; "below" when its buy low reaches it - so a level that price
 * gapped through between refreshes still fires.
 */
export function checkAlerts(alerts: PriceAlert[], symbol: string, bars: Bar[], nowSec: number): { remaining: PriceAlert[]; fired: FiredAlert[] } {
  const fired: FiredAlert[] = [];
  const remaining: PriceAlert[] = [];
  for (const a of alerts) {
    if (a.symbol !== symbol) {
      remaining.push(a);
      continue;
    }
    const hit = bars.some((b) => b.t >= a.armedAt && (a.side === "above" ? b.h >= a.price : b.l <= a.price));
    if (hit) fired.push({ id: a.id, symbol: a.symbol, price: a.price, label: a.label, at: nowSec });
    else remaining.push(a);
  }
  return { remaining: fired.length ? remaining : alerts, fired };
}
