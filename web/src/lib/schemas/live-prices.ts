import { z } from "zod";

export const ProxyMappingItemSchema = z.object({
  id: z.number(),
  name: z.string(),
  limit: z.number().nullable().optional(),
  highalch: z.number().nullable().optional(),
  lowalch: z.number().nullable().optional(),
  members: z.boolean().optional().default(false),
});

export const ProxyLatestRowSchema = z.object({
  high: z.number().nullable().optional(),
  highTime: z.number().nullable().optional(),
  low: z.number().nullable().optional(),
  lowTime: z.number().nullable().optional(),
});

export const ProxyLatestResponseSchema = z.object({
  data: z.record(z.string(), ProxyLatestRowSchema).default({}),
}).passthrough();

export const Proxy24hRowSchema = z.object({
  avgHighPrice: z.number().nullable().optional(),
  avgLowPrice: z.number().nullable().optional(),
  highPriceVolume: z.number().nullable().optional(),
  lowPriceVolume: z.number().nullable().optional(),
});

export const Proxy24hResponseSchema = z.object({
  data: z.record(z.string(), Proxy24hRowSchema).default({}),
}).passthrough();

export const LivePriceRowSchema = z.object({
  itemId: z.number(),
  itemName: z.string(),
  instabuyPrice: z.number(),
  instasellPrice: z.number(),
  buyTime: z.number(),
  sellTime: z.number(),
  margin: z.number(),
  potentialProfit: z.number(),
  marginVolume: z.number(),
  buy: z.number(),
  sell: z.number(),
  spread: z.number(),
  roiPct: z.number(),
  avgHigh24h: z.number(),
  avgLow24h: z.number(),
  volume24h: z.number(),
  /** 24h volume traded on the buy side (lows) and the sell side (highs); optional so older fixtures still parse. */
  buyVolume24h: z.number().optional(),
  sellVolume24h: z.number().optional(),
  buyLimit: z.number(),
  highAlch: z.number(),
  lowAlch: z.number(),
  members: z.boolean(),
  highTime: z.number(),
  lowTime: z.number(),
  updatedAt: z.number(),
  trendLabel: z.string().default("No Trend"),
  trendAction: z.string().default("No signal"),
  trendTone: z.string().default("none"),
  tradeScore: z.number().default(0),
  tradeGrade: z.enum(["S", "A", "B", "C", "D"]).default("D"),
  rationale: z.array(z.string()).default([]),
});

export type ProxyMappingItem = z.infer<typeof ProxyMappingItemSchema>;
export type LivePriceRow = z.infer<typeof LivePriceRowSchema>;