import { withWorld, type World } from "@/lib/world";
import { apiFetch } from "@/lib/api/client";
import {
  ItemChartResponseSchema,
  ItemListResponseSchema,
  type ItemChartResponse,
  type ItemDirectoryEntry,
} from "@/lib/schemas/items";

export async function getItemList(): Promise<ItemDirectoryEntry[]> {
  // Public-safe /api/items handler (server engine-key fallback) so item search
  // works for anonymous public visitors.
  const raw = await apiFetch<unknown>("/api/items");
  const result = ItemListResponseSchema.safeParse(raw);
  if (!result.success) {
    console.warn("[getItemList] Schema validation failed:", result.error.issues);
    return [];
  }
  return result.data.items;
}

export async function getItemChart({
  itemId,
  itemName,
  timeframe,
  world = "main",
}: {
  itemId: number;
  itemName: string;
  timeframe: string;
  world?: World;
}): Promise<ItemChartResponse> {
  const params = new URLSearchParams({
    item_id: String(itemId),
    item_name: itemName,
    timestep: timeframe,
  });
  const raw = await apiFetch<unknown>(withWorld(`/api/charts?${params.toString()}`, world));
  const result = ItemChartResponseSchema.safeParse(raw);
  if (!result.success) {
    console.warn("[getItemChart] Schema validation failed:", result.error.issues);
    throw new Error(`Item chart response validation failed for item_id=${itemId}`);
  }
  return result.data;
}