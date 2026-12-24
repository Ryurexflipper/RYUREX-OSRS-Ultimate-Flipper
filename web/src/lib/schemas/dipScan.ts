import { z } from "zod";

export const DipRowSchema = z.object({
  id: z.number(),
  name: z.string(),
  latest_low: z.number(),
  hourly_low: z.number(),
  pred_sell: z.number(),
  profit_unit: z.number(),
  pot_profit_k: z.number(),
  est_profit_gp: z.number(),
  buy_amount: z.number(),
  dip_score: z.number(),
  roi_pct: z.number(),
  limit: z.number(),
  daily_volume: z.number(),
  last_trade_ts: z.number().optional(),
  good: z.boolean(),
}).passthrough();

export const DipScanResponseSchema = z.object({
  status: z.string(),
  rows: z.array(DipRowSchema),
  count: z.number(),
  scanned: z.number().optional(),
});

export type DipRow = z.infer<typeof DipRowSchema>;
export type DipScanResponse = z.infer<typeof DipScanResponseSchema>;
