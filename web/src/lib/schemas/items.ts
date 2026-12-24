import { z } from "zod";

export const ItemDirectoryEntrySchema = z.object({
  item_id: z.number(),
  name: z.string(),
  tags: z.array(z.string()).optional().default([]),
});

export const ItemListResponseSchema = z.object({
  count: z.number(),
  items: z.array(ItemDirectoryEntrySchema),
});

export const ItemChartPointSchema = z.object({
  timestamp: z.number(),
  avg_high: z.number().optional().default(0),
  avg_low: z.number().optional().default(0),
  high_vol: z.number().optional().default(0),
  low_vol: z.number().optional().default(0),
});

export const ItemChartSummarySchema = z.object({
  buy: z.number().optional().default(0),
  sell: z.number().optional().default(0),
  spread: z.number().optional().default(0),
  volume: z.number().optional().default(0),
});

export const ItemChartTimeframeSpecSchema = z.object({
  requested: z.string().optional(),
  canonical: z.string().optional(),
  source_timestep: z.string().optional(),
  window_label: z.string().optional(),
  target_points: z.number().optional(),
  resolved_points: z.number().optional(),
}).passthrough();

export const ItemChartResponseSchema = z.object({
  item_id: z.number().optional(),
  item_name: z.string().optional(),
  timestep: z.string().optional(),
  item_series: z.array(ItemChartPointSchema).optional().default([]),
  item_summary: ItemChartSummarySchema.optional(),
  timeframe_spec: ItemChartTimeframeSpecSchema.optional(),
}).passthrough();

export type ItemDirectoryEntry = z.infer<typeof ItemDirectoryEntrySchema>;
export type ItemChartPoint = z.infer<typeof ItemChartPointSchema>;
export type ItemChartResponse = z.infer<typeof ItemChartResponseSchema>;