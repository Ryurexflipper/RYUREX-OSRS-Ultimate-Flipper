import { z } from "zod";

export const SnipeRowSchema = z.object({
  iid: z.number(),
  name: z.string(),
  last_trade_ts: z.number().nullable().optional(),
  hours_ago: z.number().nullable().optional(),
  mid: z.number(),
  high: z.number(),
  low: z.number(),
  vol_hr: z.number(),
  spread_pct: z.number(),
  limit: z.number().nullable().optional(),
}).passthrough();

export const SnipePayloadSchema = z.object({
  status: z.string(),
  items: z.array(SnipeRowSchema),
  count: z.number(),
  generated_at: z.number(),
});

export type SnipeRow = z.infer<typeof SnipeRowSchema>;
export type SnipePayload = z.infer<typeof SnipePayloadSchema>;
