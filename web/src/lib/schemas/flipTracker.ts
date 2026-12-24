import { z } from "zod";

export const FlipTrackerRowSchema = z.object({
  id: z.number(),
  source_id: z.number().optional().nullable(),
  item_id: z.number().optional().nullable(),
  name: z.string(),
  buy: z.number().optional().nullable(),
  sell: z.number().optional().nullable(),
  qty: z.number().optional().nullable(),
  profit_unit: z.number().optional().nullable(),
  est_profit: z.number().optional().nullable(),
  roi_pct: z.number().optional().nullable(),
  vol_buy: z.number().optional().nullable(),
  vol_sell: z.number().optional().nullable(),
  timeframe: z.string().optional().nullable(),
  ts: z.number().optional().nullable(),
  status: z.string().optional().nullable(),
  notes: z.string().optional().nullable(),
}).passthrough();

export const FlipTrackerSummarySchema = z.object({
  total_profit: z.number().optional().nullable(),
  avg_roi: z.number().optional().nullable(),
  open_count: z.number().optional().nullable(),
}).passthrough();

export const FlipTrackerResponseSchema = z.object({
  status: z.string(),
  rows: z.array(FlipTrackerRowSchema),
  summary: FlipTrackerSummarySchema.optional(),
  source: z.string().optional(),
  can_manage: z.boolean().optional(),
});

export type FlipTrackerRow = z.infer<typeof FlipTrackerRowSchema>;
export type FlipTrackerSummary = z.infer<typeof FlipTrackerSummarySchema>;
export type FlipTrackerResponse = z.infer<typeof FlipTrackerResponseSchema>;
