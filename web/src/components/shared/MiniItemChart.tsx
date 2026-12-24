"use client";

import { useItemChart } from "@/features/items/useItemChart";

const DEFAULT_TIMEFRAME = "24h";
const WIDTH = 360;
const HEIGHT = 96;
const PAD_X = 6;
const PAD_Y = 8;

export function MiniItemChart({ itemId, itemName }: { itemId: number; itemName: string }) {
  const chartQuery = useItemChart({ itemId, itemName, timeframe: DEFAULT_TIMEFRAME });
  const points = chartQuery.data?.item_series ?? [];

  const midPoints = points
    .map((point) => {
      const low = Number(point.avg_low || 0);
      const high = Number(point.avg_high || 0);
      if (low <= 0 || high <= 0) {
        return null;
      }
      return (low + high) / 2;
    })
    .filter((value): value is number => value !== null);

  if (chartQuery.isLoading) {
    return <div className="flex h-24 w-full items-center justify-center text-xs text-muted">Loading chart…</div>;
  }

  if (midPoints.length < 2) {
    return <div className="flex h-24 w-full items-center justify-center text-xs text-muted">No chart data yet.</div>;
  }

  const minimum = Math.min(...midPoints);
  const maximum = Math.max(...midPoints);
  const range = Math.max(1, maximum - minimum);
  const plotWidth = WIDTH - PAD_X * 2;
  const plotHeight = HEIGHT - PAD_Y * 2;

  function x(index: number) {
    return PAD_X + (index / (midPoints.length - 1)) * plotWidth;
  }

  function y(value: number) {
    return PAD_Y + plotHeight - ((value - minimum) / range) * plotHeight;
  }

  const polyline = midPoints.map((value, index) => `${x(index).toFixed(1)},${y(value).toFixed(1)}`).join(" ");
  const isUp = midPoints[midPoints.length - 1] >= midPoints[0];
  const lineColor = isUp ? "#8ff0b8" : "#ff9a9a";

  return (
    <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="h-24 w-full" preserveAspectRatio="none">
      <polyline points={polyline} fill="none" stroke={lineColor} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}
