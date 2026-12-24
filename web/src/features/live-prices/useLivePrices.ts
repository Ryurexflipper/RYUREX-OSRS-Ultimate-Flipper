"use client";

import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { getBlocklist } from "@/lib/api/dashboard";
import { getOsrsMapping, getLivePriceData, buildLivePriceRows } from "@/lib/api/live-prices";
import { useWorld } from "@/lib/world";

export function useLivePrices() {
  const world = useWorld();
  // Mapping rarely changes — cache for 10 minutes to avoid refetching every 60s
  const mappingQuery = useQuery({
    queryKey: world === "main" ? ["osrs-mapping"] : ["osrs-mapping", world],
    queryFn: () => getOsrsMapping(world),
    staleTime: 10 * 60 * 1000, // 10 minutes
    refetchInterval: 10 * 60 * 1000,
    placeholderData: (previous) => previous,
    refetchOnWindowFocus: false,
  });

  // Live price data refreshes every 60s
  const priceQuery = useQuery({
    queryKey: world === "main" ? ["live-price-data"] : ["live-price-data", world],
    queryFn: () => getLivePriceData(world),
    refetchInterval: 60_000,
    staleTime: 30_000,
    placeholderData: (previous) => previous,
    refetchOnWindowFocus: false,
  });

  const blocklistQuery = useQuery({
    queryKey: ["blocklist"],
    queryFn: getBlocklist,
    staleTime: 30_000,
    refetchInterval: 60_000,
  });

  const blocked = useMemo(() => {
    const rows = Array.isArray(blocklistQuery.data?.rows) ? blocklistQuery.data.rows : [];
    const ids = new Set<number>();
    const names = new Set<string>();
    rows.forEach((row) => {
      const data = row as Record<string, unknown>;
      const id = Number(data.id || 0);
      const name = String(data.name || "").trim().toLowerCase();
      if (id > 0) {
        ids.add(id);
      }
      if (name) {
        names.add(name);
      }
    });
    return { ids, names };
  }, [blocklistQuery.data]);

  const allRows = useMemo(() => {
    const mapping = mappingQuery.data;
    const priceData = priceQuery.data;
    if (!mapping || !priceData) return [];
    return buildLivePriceRows(
      mapping,
      priceData.latest as Record<string, unknown>,
      priceData.daily as Record<string, unknown>,
    );
  }, [mappingQuery.data, priceQuery.data]);

  const filteredData = useMemo(() => {
    return allRows.filter((row) => !blocked.ids.has(row.itemId) && !blocked.names.has(row.itemName.trim().toLowerCase()));
  }, [allRows, blocked]);

  return {
    data: filteredData,
    isLoading: mappingQuery.isLoading || priceQuery.isLoading,
    isError: mappingQuery.isError || priceQuery.isError,
    error: mappingQuery.error ?? priceQuery.error,
    isFetching: priceQuery.isFetching,
  };
}
