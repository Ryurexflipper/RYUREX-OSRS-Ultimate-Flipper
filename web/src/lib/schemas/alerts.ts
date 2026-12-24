import { z } from "zod";

export const AlertConditionSchema = z.object({
  field: z.string(),
  op: z.string(),
  value: z.number(),
}).passthrough();

export const AlertRowSchema = z.object({
  item_id: z.number().optional().nullable(),
  item_name: z.string().optional().nullable(),
  name: z.string().optional().nullable(),
  conditions: z.array(AlertConditionSchema).optional().nullable(),
  hits: z.number().optional().nullable(),
  enabled: z.boolean().optional().nullable(),
  last_hit: z.number().optional().nullable(),
}).passthrough();

export const AlertsResponseSchema = z.object({
  status: z.string(),
  alerts: z.array(AlertRowSchema),
});

export type AlertRow = z.infer<typeof AlertRowSchema>;
export type AlertsResponse = z.infer<typeof AlertsResponseSchema>;
