import { z } from "zod";

export const DumpRowSchema = z.object({
  iid: z.number(),
  name: z.string(),
  buy_now: z.number(),
  sell_now: z.number().optional().nullable(),
  hourly_high: z.number().optional().nullable(),
  pred_sell: z.number().optional().nullable(),
  profit_unit: z.number(),
  pot_profit_k: z.number(),
  est_profit_gp: z.number().optional().nullable(),
  buy_amount: z.number().optional().nullable(),
  roi_pct: z.number(),
  discount_pct: z.number(),
  dump_score: z.number(),
  hours_ago: z.number().optional().nullable(),
  daily_vol: z.number().optional().nullable(),
  ge_limit: z.number().optional().nullable(),
}).passthrough();

export const DumpsSummarySchema = z.object({
  count: z.number(),
  alpha: z.number(),
  min_roi: z.number(),
  min_daily_vol: z.number(),
  max_age_hours: z.number(),
  source: z.string().optional(),
});

export const DumpsResponseSchema = z.object({
  status: z.string(),
  summary: DumpsSummarySchema,
  rows: z.array(DumpRowSchema),
});

export type DumpRow = z.infer<typeof DumpRowSchema>;
export type DumpsResponse = z.infer<typeof DumpsResponseSchema>;
