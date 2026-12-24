import { z } from "zod";

// Intelligence response is a flexible record — the backend returns category keys
// (potions = 3>4 only, decants = every other dose route, saplings, sets_godswords, crafting, high_alch, herblore) with array rows,
// plus optional defaults and legend. We use passthrough to preserve all fields.
export const IntelligenceResponseSchema = z
  .object({
    status: z.string().optional(),
    generated_at: z.number().optional(),
    defaults: z.record(z.string(), z.unknown()).optional(),
    legend: z.record(z.string(), z.string()).optional(),
    potions: z.array(z.record(z.string(), z.unknown())).optional(),
    decants: z.array(z.record(z.string(), z.unknown())).optional(),
    saplings: z.array(z.record(z.string(), z.unknown())).optional(),
    sets_godswords: z.array(z.record(z.string(), z.unknown())).optional(),
    crafting: z.array(z.record(z.string(), z.unknown())).optional(),
    high_alch: z.array(z.record(z.string(), z.unknown())).optional(),
    herblore: z.array(z.record(z.string(), z.unknown())).optional(),
  })
  .passthrough();

export type IntelligenceResponse = z.infer<typeof IntelligenceResponseSchema>;
