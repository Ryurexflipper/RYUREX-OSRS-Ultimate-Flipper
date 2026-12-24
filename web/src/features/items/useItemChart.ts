"use client";

import { useQuery } from "@tanstack/react-query";
import { getItemChart } from "@/lib/api/items";
import { useWorld } from "@/lib/world";

export function useItemChart({
  itemId,
  itemName,
  timeframe,
}: {
  itemId: number;
  itemName: string;
  timeframe: string;
}) {
  const world = useWorld();
  return useQuery({
    queryKey: world === "main" ? ["item-chart", itemId, timeframe] : ["item-chart", itemId, timeframe, world],
    queryFn: () => getItemChart({ itemId, itemName, timeframe, world }),
    enabled: itemId > 0,
    staleTime: 30_000,
    refetchInterval: 60_000,
    refetchIntervalInBackground: true,
    refetchOnWindowFocus: true,
  });
}