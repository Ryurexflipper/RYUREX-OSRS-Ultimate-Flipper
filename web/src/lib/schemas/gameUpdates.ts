import { z } from "zod";

export const GameUpdateEntrySchema = z.object({
  title: z.string(),
  date: z.string(),
  description: z.string().optional().default(""),
  category: z.string().optional().default("OSRS Update"),
  link: z.string().optional().default(""),
  image_url: z.string().optional().default(""),
  guid: z.string().optional().default(""),
  source: z.string().optional().default("Old School RuneScape"),
});

export const GameUpdatesResponseSchema = z.object({
  status: z.string().optional(),
  updates: z.array(GameUpdateEntrySchema).optional().default([]),
  updated_at: z.number().optional().default(0),
  fetched_live: z.boolean().optional().default(false),
  source: z.string().optional().default("Ryurexflipper Local Feed"),
}).passthrough();

export type GameUpdateEntry = z.infer<typeof GameUpdateEntrySchema>;
export type GameUpdatesResponse = z.infer<typeof GameUpdatesResponseSchema>;
