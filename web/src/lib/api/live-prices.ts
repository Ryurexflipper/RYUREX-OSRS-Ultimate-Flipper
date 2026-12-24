import { apiFetch } from "@/lib/api/client";
import {
  Proxy24hResponseSchema,
  ProxyLatestResponseSchema,
  ProxyMappingItemSchema,
  type LivePriceRow,
} from "@/lib/schemas/live-prices";
import type { z } from "zod";
import { withWorld, type World } from "@/lib/world";
import { resaleCost } from "@/lib/geTax";

type MappingItem = z.infer<typeof ProxyMappingItemSchema>;
type LatestData = z.infer<typeof ProxyLatestResponseSchema>["data"];
type DailyData = z.infer<typeof Proxy24hResponseSchema>["data"];

type TrendMeta = {
  label: string;
  action: string;
  tone: "bull" | "bear" | "side" | "none";
};

/** Fetch only the OSRS item mapping (rarely changes; cache with long staleTime). */
export async function getOsrsMapping(world: World = "main") {
  const raw = await apiFetch<unknown>(withWorld("/api/v1/proxy/osrs/mapping", world));
  const mappingCandidate = Array.isArray(raw) ? raw : [];
  const result = ProxyMappingItemSchema.array().safeParse(mappingCandidate);
  if (!result.success) {
    console.warn("[getOsrsMapping] Schema validation failed:", result.error.issues);
    return [];
  }
  return result.data;
}

/** Fetch live (latest + 24h) price data for all items. */
export async function getLivePriceData(world: World = "main") {
  const [latestRaw, dailyRaw] = await Promise.all([
    apiFetch<unknown>(withWorld("/api/v1/proxy/osrs/latest", world)),
    apiFetch<unknown>(withWorld("/api/v1/proxy/osrs/24h", world)),
  ]);
  const latestResult = ProxyLatestResponseSchema.safeParse(latestRaw);
  const dailyResult = Proxy24hResponseSchema.safeParse(dailyRaw);
  const latest = latestResult.success ? latestResult.data.data : {};
  const daily = dailyResult.success ? dailyResult.data.data : {};
  if (!latestResult.success) console.warn("[getLivePriceData] latest schema failed:", latestResult.error.issues);
  if (!dailyResult.success) console.warn("[getLivePriceData] 24h schema failed:", dailyResult.error.issues);
  return { latest, daily };
}

/** Combine mapping + live price data into LivePriceRow[]. */
export function buildLivePriceRows(
  mapping: MappingItem[],
  latest: LatestData | Record<string, unknown>,
  daily: DailyData | Record<string, unknown>,
): LivePriceRow[] {
  return (mapping as MappingItem[])
    .map((item: MappingItem) => {
      const latestRow = (latest[String(item.id)] ?? {}) as Record<string, unknown>;
      const dailyRow = (daily[String(item.id)] ?? {}) as Record<string, unknown>;
      const buy = Math.max(0, Number(latestRow.low ?? 0));
      const sell = Math.max(0, Number(latestRow.high ?? 0));
      const spread = Math.max(0, sell - buy);
      const sellVolume24h = Math.max(0, Number(dailyRow.highPriceVolume ?? 0));
      const buyVolume24h = Math.max(0, Number(dailyRow.lowPriceVolume ?? 0));
      const volume24h = sellVolume24h + buyVolume24h;
      // Per item after GE tax (for a bond: its conversion fee), as the methodology page says; negative when the spread does not cover the tax.
      // Without both prices there is no margin.
      const margin = buy > 0 && sell > 0 ? sell - buy - resaleCost(sell, item.name) : 0;
      const roiPct = buy > 0 ? (margin / buy) * 100 : 0;
      const buyLimit = Math.max(0, Number(item.limit ?? 0));
      const highAlch = Math.max(0, Number(item.highalch ?? 0));
      const instabuyPrice = sell;
      const instasellPrice = buy;
      const buyTime = Math.max(0, Number(latestRow.highTime ?? 0));
      const sellTime = Math.max(0, Number(latestRow.lowTime ?? 0));
      const potentialProfit = Math.max(0, margin * buyLimit);
      const marginVolume = Math.max(0, margin * volume24h);
      const updatedAt = Math.max(0, buyTime, sellTime);
      const trend = computeTrendMeta({
        instabuyPrice,
        instasellPrice,
        avgHigh24h: Math.max(0, Number(dailyRow.avgHighPrice ?? 0)),
        avgLow24h: Math.max(0, Number(dailyRow.avgLowPrice ?? 0)),
      });
      const quality = computeTradeQuality({ volume24h, roiPct, potentialProfit, updatedAt });

      return {
        itemId: item.id,
        itemName: item.name,
        instabuyPrice,
        instasellPrice,
        buyTime,
        sellTime,
        margin,
        potentialProfit,
        marginVolume,
        buy,
        sell,
        spread,
        roiPct,
        avgHigh24h: Math.max(0, Number(dailyRow.avgHighPrice ?? 0)),
        avgLow24h: Math.max(0, Number(dailyRow.avgLowPrice ?? 0)),
        volume24h,
        buyVolume24h,
        sellVolume24h,
        buyLimit,
        highAlch,
        lowAlch: Math.max(0, Number(item.lowalch ?? 0)),
        members: Boolean(item.members),
        highTime: buyTime,
        lowTime: sellTime,
        updatedAt,
        trendLabel: trend.label,
        trendAction: trend.action,
        trendTone: trend.tone,
        tradeScore: quality.score,
        tradeGrade: quality.grade,
        rationale: quality.rationale,
      } as LivePriceRow;
    })
    .filter((row: LivePriceRow) => row.buy > 0 || row.sell > 0 || row.volume24h > 0);
}

/** Legacy combined fetcher — kept for compatibility with useLivePrices hook. */
export async function getLivePrices(world: World = "main"): Promise<LivePriceRow[]> {
  const [mapping, { latest, daily }] = await Promise.all([
    getOsrsMapping(world),
    getLivePriceData(world),
  ]);
  return buildLivePriceRows(mapping, latest as Record<string, unknown>, daily as Record<string, unknown>);
}

export type TradeGrade = "S" | "A" | "B" | "C" | "D";

export interface TradeQuality {
  score: number;
  grade: TradeGrade;
  rationale: string[];
}

export function computeTradeQuality(input: {
  volume24h: number;
  roiPct: number;
  potentialProfit: number;
  updatedAt: number;
}): TradeQuality {
  const { volume24h, roiPct, potentialProfit, updatedAt } = input;
  const now = Math.floor(Date.now() / 1000);
  const ageMinutes = updatedAt > 0 ? Math.max(0, (now - updatedAt) / 60) : Infinity;

  const rationale: string[] = [];
  let score = 0;

  // Volume (0–30 pts)
  let volPts = 0;
  if (volume24h >= 200_000) {
    volPts = 30;
    rationale.push("Very high volume");
  } else if (volume24h >= 50_000) {
    volPts = 25;
    rationale.push("High volume");
  } else if (volume24h >= 5_000) {
    volPts = 18;
    rationale.push("Moderate volume");
  } else if (volume24h >= 500) {
    volPts = 8;
    rationale.push("Low volume");
  } else {
    volPts = 0;
    rationale.push("Thin market");
  }
  score += volPts;

  // ROI (0–25 pts)
  let roiPts = 0;
  if (roiPct >= 10) {
    roiPts = 25;
    rationale.push(`Strong ROI (${roiPct.toFixed(1)}%)`);
  } else if (roiPct >= 5) {
    roiPts = 20;
    rationale.push(`Good ROI (${roiPct.toFixed(1)}%)`);
  } else if (roiPct >= 2) {
    roiPts = 14;
    rationale.push(`Decent ROI (${roiPct.toFixed(1)}%)`);
  } else if (roiPct >= 0.5) {
    roiPts = 8;
    rationale.push(`Low ROI (${roiPct.toFixed(1)}%)`);
  } else {
    roiPts = 0;
    rationale.push("Negligible margin");
  }
  score += roiPts;

  // Potential profit (0–25 pts)
  let potPts = 0;
  const potK = potentialProfit / 1000;
  if (potK >= 1000) {
    potPts = 25;
    rationale.push(`High potential (${(potK / 1000).toFixed(1)}M)`);
  } else if (potK >= 200) {
    potPts = 18;
    rationale.push(`Good potential (${Math.round(potK)}K)`);
  } else if (potK >= 50) {
    potPts = 12;
    rationale.push(`Moderate potential (${Math.round(potK)}K)`);
  } else if (potK >= 5) {
    potPts = 6;
    rationale.push(`Small potential (${Math.round(potK)}K)`);
  } else {
    potPts = 0;
    rationale.push("Low potential");
  }
  score += potPts;

  // Freshness (0–20 pts)
  let freshPts = 0;
  if (!isFinite(ageMinutes) || ageMinutes > 360) {
    freshPts = 0;
    rationale.push("Very stale data");
  } else if (ageMinutes > 180) {
    freshPts = 4;
    rationale.push(`Stale data (${Math.round(ageMinutes / 60)}h)`);
  } else if (ageMinutes > 60) {
    freshPts = 10;
    rationale.push(`Aging data (${Math.round(ageMinutes)}m)`);
  } else if (ageMinutes > 30) {
    freshPts = 16;
    rationale.push("Fresh data");
  } else {
    freshPts = 20;
    rationale.push("Very fresh data");
  }
  score += freshPts;

  const grade: TradeGrade =
    score >= 80 ? "S"
    : score >= 65 ? "A"
    : score >= 45 ? "B"
    : score >= 25 ? "C"
    : "D";

  return { score, grade, rationale };
}

function computeTrendMeta(input: {
  instabuyPrice: number;
  instasellPrice: number;
  avgHigh24h: number;
  avgLow24h: number;
}): TrendMeta {
  const { instabuyPrice, instasellPrice, avgHigh24h, avgLow24h } = input;
  if (avgHigh24h <= 0 || avgLow24h <= 0) {
    return { label: "No Trend", action: "No signal", tone: "none" };
  }

  const strongBull = instabuyPrice >= avgHigh24h * 1.01 && instasellPrice >= avgLow24h * 1.01;
  if (strongBull) {
    return { label: "Bull", action: "BUY side", tone: "bull" };
  }

  const strongBear = instabuyPrice <= avgHigh24h * 0.99 && instasellPrice <= avgLow24h * 0.99;
  if (strongBear) {
    return { label: "Bear", action: "SELL side / caution", tone: "bear" };
  }

  return { label: "Side", action: "HOLD / neutral", tone: "side" };
}