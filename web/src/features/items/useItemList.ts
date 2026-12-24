"use client";

import { useQuery } from "@tanstack/react-query";
import { getItemList } from "@/lib/api/items";

export function useItemList() {
  return useQuery({
    queryKey: ["item-list"],
    queryFn: getItemList,
    // The directory comes straight from the Wiki item mapping, so new items from a game update show up
    // here as soon as the Wiki lists them. Re-read it on a timer and when the tab is focused again so a
    // page that stays open picks them up without a manual reload.
    staleTime: 2 * 60_000,
    refetchInterval: 10 * 60_000,
    refetchOnWindowFocus: true,
  });
}