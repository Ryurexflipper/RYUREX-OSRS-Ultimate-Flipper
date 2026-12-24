import { z } from "zod";

export const PaperTraderRunSchema = z.object({
  id: z.number(),
  // Synced (VPS) rows carry a client_id; the local engine's own DB does not, so it is optional.
  client_id: z.string().nullable().optional(),
  label: z.string().nullable().optional(),
  budget_start: z.number(),
  budget_current: z.number(),
  budget_reserved: z.number(),
  start_ts: z.number().nullable().optional(),
  last_cycle_ts: z.number().nullable().optional(),
  total_trades: z.number(),
  winning_trades: z.number(),
  total_profit: z.number(),
  avg_roi: z.number().nullable().optional(),
  win_rate: z.number().nullable().optional(),
  sharpe_approx: z.number().nullable().optional(),
  roi_stddev: z.number().nullable().optional(),
  cycle_count: z.number(),
  status: z.string(),
}).passthrough();

export const PaperTraderTradeSchema = z.object({
  id: z.number(),
  // Synced (VPS) rows carry a client_id; the local engine's own DB does not, so it is optional.
  client_id: z.string().nullable().optional(),
  run_client_id: z.string().nullable().optional(),
  item_id: z.number(),
  item_name: z.string(),
  slot: z.number().nullable().optional(),
  buy_price: z.number().nullable().optional(),
  sell_price: z.number().nullable().optional(),
  qty: z.number(),
  buy_limit: z.number().nullable().optional(),
  budget_used: z.number().nullable().optional(),
  tax: z.number().nullable().optional(),
  pred_profit_unit: z.number().nullable().optional(),
  pred_roi_pct: z.number().nullable().optional(),
  pred_score: z.number().nullable().optional(),
  confidence: z.number().nullable().optional(),
  stability: z.number().nullable().optional(),
  vol_daily: z.number().nullable().optional(),
  open_ts: z.number().nullable().optional(),
  buy_filled_ts: z.number().nullable().optional(),
  sell_queued_ts: z.number().nullable().optional(),
  closed_ts: z.number().nullable().optional(),
  est_buy_fill_secs: z.number().nullable().optional(),
  est_sell_fill_secs: z.number().nullable().optional(),
  actual_fill_secs: z.number().nullable().optional(),
  price_at_close: z.number().nullable().optional(),
  actual_profit: z.number().nullable().optional(),
  actual_roi_pct: z.number().nullable().optional(),
  // Held stock only: profit if sold now at the insta-sell low, after tax. Null when there is no live price.
  unrealised_profit: z.number().nullable().optional(),
  outcome: z.string().nullable().optional(),
  exit_reason: z.string().nullable().optional(),
  status: z.string(),
}).passthrough();

export const PaperTraderPayloadSchema = z.object({
  status: z.string(),
  runs: z.array(PaperTraderRunSchema),
  trades: z.array(PaperTraderTradeSchema),
  runs_columns: z.array(z.string()),
  trades_columns: z.array(z.string()),
  max_run_id: z.number(),
  max_trade_id: z.number(),
  generated_at: z.number(),
});

export type PaperTraderRun = z.infer<typeof PaperTraderRunSchema>;
export type PaperTraderTrade = z.infer<typeof PaperTraderTradeSchema>;
export type PaperTraderPayload = z.infer<typeof PaperTraderPayloadSchema>;
