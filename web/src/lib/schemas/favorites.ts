import { z } from "zod";

export const FavoritesResponseSchema = z.object({
  status: z.string(),
  favorites: z.array(z.string()),
});

export type FavoritesResponse = z.infer<typeof FavoritesResponseSchema>;
