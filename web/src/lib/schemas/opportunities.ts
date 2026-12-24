import { z } from "zod";

export const OpportunityRowSchema = z.object({
  itemId: z.number(),
  name: z.string(),
  source: z.string(),
  alertCount: z.number().nullable().optional(),
  lastSeenTs: z.number().nullable().optional(),
  buyNow: z.number(),
  sellNow: z.number(),
  marginNow: z.number(),
  geLimit: z.number().nullable().optional(),
  backtest: z.object({
    verdict: z.string(),
    validAlerts: z.number().optional(),
    closedFlips: z.number().optional(),
    winRate: z.number().nullable().optional(),
    expectancyGp: z.number().nullable().optional(),
    holdOutTStat: z.number().nullable().optional(),
  }).passthrough().nullable().optional(),
  tracker: z.object({ state: z.string(), reason: z.string().nullable().optional() }),
  proven: z.boolean(),
}).passthrough();

export const OpportunitiesPayloadSchema = z.object({
  status: z.string(),
  count: z.number(),
  items: z.array(OpportunityRowSchema),
  generatedAt: z.number(),
  disclaimer: z.string().optional(),
});

export type OpportunityRow = z.infer<typeof OpportunityRowSchema>;
export type OpportunitiesPayload = z.infer<typeof OpportunitiesPayloadSchema>;
