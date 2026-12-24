import { z } from "zod";

export const SlotAdvisorRowSchema = z.object({
  slot: z.number(),
  item_id: z.number(),
  item_name: z.string(),
  is_buy: z.boolean(),
  status: z.string(),
  offer_price: z.number(),
  qty_filled: z.number(),
  qty_total: z.number(),
  market_hi: z.number(),
  market_lo: z.number(),
  action: z.string(),
  detail: z.string(),
  suggested_price: z.number().nullable().optional(),
  gp_impact: z.number().nullable().optional(),
}).passthrough();

export const SlotAdvisorPayloadSchema = z.object({
  status: z.string(),
  character: z.string(),
  offers: z.array(SlotAdvisorRowSchema),
  count: z.number(),
  free_slots: z.number(),
  generated_at: z.number(),
});

export type SlotAdvisorRow = z.infer<typeof SlotAdvisorRowSchema>;
export type SlotAdvisorPayload = z.infer<typeof SlotAdvisorPayloadSchema>;
