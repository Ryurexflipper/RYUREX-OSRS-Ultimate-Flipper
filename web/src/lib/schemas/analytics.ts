import { z } from "zod";

export const AnalyticsRowSchema = z.object({
  item_id: z.number(),
  item_name: z.string(),
  buy_limit: z.number(),
  n_trades: z.number(),
  win_rate: z.number(),
  avg_pnl_pct: z.number(),
  avg_hold_hours: z.number(),
  trades_per_24h: z.number(),
  expected_gp_24h: z.number(),
  sharpe: z.number(),
  current_price: z.number(),
  sell_target: z.number(),
  current_z: z.number(),
  strategy: z.string(),
  regime: z.string(),
  adf_pvalue: z.number().nullable().optional(),
  trend_r2: z.number().nullable().optional(),
  trend_slope_pct: z.number().nullable().optional(),
  event_mode: z.boolean().nullable().optional(),
  event_mult: z.number().nullable().optional(),
}).passthrough();

export const AnalyticsPayloadSchema = z.object({
  status: z.string(),
  items: z.array(AnalyticsRowSchema),
  count: z.number(),
  generated_at: z.number(),
});

export type AnalyticsRow = z.infer<typeof AnalyticsRowSchema>;
export type AnalyticsPayload = z.infer<typeof AnalyticsPayloadSchema>;
