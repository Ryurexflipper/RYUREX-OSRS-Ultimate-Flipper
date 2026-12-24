import { z } from "zod";

export const DashboardItemSchema = z.object({
  item_id: z.number(),
  item_name: z.string(),
  samples: z.number().optional(),
  last_ts: z.union([z.string(), z.number()]).optional(),
  buy: z.number().optional(),
  sell: z.number().optional(),
  spread: z.number().optional(),
  roi_pct: z.number().optional(),
  total_volume: z.number().optional(),
});

export const DashboardOfferSchema = z.object({
  slot: z.number(),
  item_id: z.number(),
  price: z.number(),
  total_qty: z.number(),
  qty_sold: z.number(),
  fill_pct: z.number(),
  state: z.string(),
  timestamp: z.string(),
});

export const DashboardAccountSchema = z.object({
  inventory_cash: z.number(),
  ge_cash_committed: z.number(),
  ge_cash_uncollected: z.number(),
  bank_value: z.number(),
  active_offers: z.number(),
  updated_at: z.string(),
});

const ProfitBucketSchema = z.object({
  source: z.string().optional(),
  count: z.number().optional().default(0),
  profit_gp: z.number().optional().default(0),
  hidden: z.boolean().optional(),
});

const ProfitSplitSchema = z.object({
  main: ProfitBucketSchema.optional(),
  leaderboard: ProfitBucketSchema.optional(),
});

export const DashboardDataSchema = z.object({
  status: z.string().optional(),
  authenticated: z.boolean().optional(),
  mode: z.string().optional(),
  db_path: z.string().optional(),
  generated_at: z.number().optional(),
  account: DashboardAccountSchema,
  offers: z.array(DashboardOfferSchema),
  items: z.array(DashboardItemSchema),
  profit_split: ProfitSplitSchema.optional(),
}).passthrough();

export type DashboardData = z.infer<typeof DashboardDataSchema>;
export type DashboardItem = z.infer<typeof DashboardItemSchema>;