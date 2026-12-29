"use client";

import { useEffect, useRef, useState } from "react";
import { ColorType, createChart, LineSeries, type IChartApi, type Time, type UTCTimestamp } from "lightweight-charts";
import type { SeriesPoint } from "@/lib/market-watch";
import { formatGpPlain } from "@/features/items/chart/format";
import { useChartColors } from "@/features/items/chart/chartColors";

function cssVar(name: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
}

/**
 * Low (buy side) and high (sell side) of an index over time: the sum of every item's daily average low and high.
 * The chart is created only once it scrolls near the viewport, because the Market Watch page holds one per index.
 */
export function IndexChart({
  series,
  height = 180,
  label,
  compact = false,
  caption,
}: {
  series: SeriesPoint[];
  height?: number;
  label: string;
  /** Small variant: no legend row, light grid, narrow price scale (prices stay readable). */
  compact?: boolean;
  /** Replaces the default "last N days" caption (e.g. "last 24h"). */
  caption?: string;
}) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const [{ buy: lowColor, sell: highColor }] = useChartColors();
  const [visible, setVisible] = useState(() => typeof IntersectionObserver === "undefined");
  const hasData = series.length >= 2;
  // The host has a 1px border; size the canvas to the inside so the plot fills the frame without clipping.
  const innerHeight = Math.max(1, height - 2);

  useEffect(() => {
    const host = hostRef.current;
    if (!host || visible) return undefined;
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) {
        setVisible(true);
        observer.disconnect();
      }
    }, { rootMargin: "300px" });
    observer.observe(host);
    return () => observer.disconnect();
  }, [visible]);

  useEffect(() => {
    const host = hostRef.current;
    if (!host || !visible || !hasData) return undefined;
    const panel = cssVar("--panel-2", "#111a2b");
    const grid = cssVar("--border", "#2a3244");
    const muted = cssVar("--muted", "#9fb1d6");
    const chart = createChart(host, {
      width: Math.max(1, host.clientWidth),
      height: innerHeight,
      layout: { background: { type: ColorType.Solid, color: panel }, textColor: muted, fontSize: compact ? 10 : 12, attributionLogo: false },
      grid: compact
        ? { vertLines: { visible: false }, horzLines: { color: `${grid}44` } }
        : { vertLines: { color: `${grid}55` }, horzLines: { color: `${grid}55` } },
      rightPriceScale: { borderColor: grid, minimumWidth: compact ? 62 : 78, scaleMargins: compact ? { top: 0.2, bottom: 0.2 } : { top: 0.12, bottom: 0.12 } },
      timeScale: { borderColor: grid, visible: !compact, timeVisible: false, secondsVisible: false, rightOffset: 2 },
      handleScroll: { mouseWheel: false, pressedMouseMove: false, horzTouchDrag: false, vertTouchDrag: false },
      handleScale: { mouseWheel: false, pinch: false, axisPressedMouseMove: false },
      localization: { priceFormatter: (price: number) => formatGpPlain(price) },
    });
    chartRef.current = chart;
    const toData = (pick: (p: SeriesPoint) => number) => series.map((p) => ({ time: p.t as UTCTimestamp as Time, value: pick(p) }));
    const high = chart.addSeries(LineSeries, { color: highColor, lineWidth: 2, title: compact ? "" : "High", priceLineVisible: false });
    const low = chart.addSeries(LineSeries, { color: lowColor, lineWidth: 2, title: compact ? "" : "Low", priceLineVisible: false });
    high.setData(toData((p) => p.high));
    low.setData(toData((p) => p.low));
    chart.timeScale().fitContent();

    let observer: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined") {
      observer = new ResizeObserver((entries) => {
        const width = entries[0]?.contentRect.width;
        if (width && width > 0) chart.resize(Math.floor(width), innerHeight);
      });
      observer.observe(host);
    }
    return () => {
      observer?.disconnect();
      chart.remove();
      chartRef.current = null;
    };
  }, [visible, hasData, series, innerHeight, compact, lowColor, highColor]);

  if (!hasData) return null;
  return (
    <figure className={compact ? "mb-1" : "mb-3"} aria-label={label}>
      <div className={compact ? "mb-0.5 flex items-center gap-2 text-[10px] text-muted" : "mb-1 flex items-center gap-3 text-[11px] text-muted"}>
        <span className="inline-flex items-center gap-1"><span className="inline-block h-0.5 w-3 rounded" style={{ background: lowColor }} />{compact ? "Low" : "Low (buy side)"}</span>
        <span className="inline-flex items-center gap-1"><span className="inline-block h-0.5 w-3 rounded" style={{ background: highColor }} />{compact ? "High" : "High (sell side)"}</span>
        <span className="ml-auto">{caption ?? `last ${Math.max(1, series.length - 1)} days`}</span>
      </div>
      <div ref={hostRef} data-testid="index-chart" className="w-full overflow-hidden rounded-lg border border-border" style={{ height }} />
    </figure>
  );
}
