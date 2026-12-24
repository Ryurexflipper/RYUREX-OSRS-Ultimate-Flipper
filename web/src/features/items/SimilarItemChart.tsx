"use client";

import { useMemo } from "react";
import { IndexChart } from "@/features/items/IndexChart";
import { resamplePoints } from "@/features/items/chart/timeframes";
import { useItemChart } from "@/features/items/useItemChart";
import type { SeriesPoint } from "@/lib/market-watch";

const WINDOW_SEC = 24 * 3600;
const BUCKET_SEC = 15 * 60;
const CHART_HEIGHT = 96;

/**
 * Small last-24-hours low (buy side) and high (sell side) chart with a readable price scale.
 * Reuses the 5-minute item series (same query key as the main item chart, so the cache is shared) and the lazy
 * lightweight-charts wrapper used for the Market Watch indexes.
 */
export function SimilarItemChart({ itemId, itemName }: { itemId: number; itemName: string }) {
  const query = useItemChart({ itemId, itemName, timeframe: "5m-max" });
  const raw = query.data?.item_series;

  const series = useMemo<SeriesPoint[]>(() => {
    const points = raw ?? [];
    if (points.length === 0) return [];
    const newest = points.reduce((max, p) => Math.max(max, Number(p.timestamp || 0)), 0);
    const cutoff = newest - WINDOW_SEC;
    const recent = points.filter((p) => Number(p.timestamp || 0) >= cutoff);
    return resamplePoints(recent, BUCKET_SEC)
      .filter((p) => Number(p.avg_low) > 0 && Number(p.avg_high) > 0)
      .map((p) => ({ t: Number(p.timestamp), low: Number(p.avg_low), high: Number(p.avg_high) }));
  }, [raw]);

  if (query.isLoading) {
    return <div className="flex items-center justify-center text-[11px] text-muted" style={{ height: CHART_HEIGHT }}>Loading 24h chart…</div>;
  }
  if (series.length < 2) {
    return <div className="flex items-center justify-center text-[11px] text-muted" style={{ height: CHART_HEIGHT }}>No 24h chart data yet.</div>;
  }
  return <IndexChart series={series} height={CHART_HEIGHT} compact caption="last 24h" label={`${itemName} last 24 hours low and high`} />;
}
