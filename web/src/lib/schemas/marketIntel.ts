import { z } from "zod";

export const SignalSchema = z.object({
  id: z.number(),
  item_id: z.number(),
  item_name: z.string(),
  signal_type: z.string(),
  direction: z.string(),
  confidence: z.string(),
  entry_price: z.number().nullable().default(0),
  current_price: z.number().nullable().default(0),
  target_price: z.number().nullable().default(0),
  notes: z.string().nullable().default(""),
  created_at: z.number().nullable(),
  updated_at: z.number().nullable(),
});

export const MarketIntelResponseSchema = z.object({
  signals: z.array(SignalSchema),
});

export type Signal = z.infer<typeof SignalSchema>;
export type MarketIntelResponse = z.infer<typeof MarketIntelResponseSchema>;
