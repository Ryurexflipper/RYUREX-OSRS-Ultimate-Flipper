"use client";

import {
  AreaSeries,
  CandlestickSeries,
  ColorType,
  CrosshairMode,
  HistogramSeries,
  LineSeries,
  LineStyle,
  createChart,
  type IChartApi,
  type IPriceLine,
  type ISeriesApi,
  type SeriesType,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useMemo, useReducer, useRef, useState, type CSSProperties, type KeyboardEvent as ReactKeyboardEvent, type PointerEvent as ReactPointerEvent, type ReactNode } from "react";

import type { ItemChartPoint } from "@/lib/schemas/items";
import type { Drawing, IndicatorConfig } from "@/lib/schemas/chartLayouts";
import { useChartColors } from "./chartColors";
import { CHART_HEIGHT_STEP, MAX_CHART_HEIGHT, MIN_CHART_HEIGHT, useChartSize } from "./chartSize";
import { clearLayoutColors, effectiveColors, mergeColorOverrides, setActiveLayoutColors, splitColorOverrides, useLayoutColors } from "./layoutColors";
import { DrawingController } from "./drawings/DrawingController";
import { DrawingToolbar } from "./drawings/DrawingToolbar";
import { DrawingsPrimitive } from "./drawings/DrawingsPrimitive";
import { drawingReducer, initialDrawingState, type ToolId } from "./drawings/model";
import { createTimeAxis } from "./drawings/timeAxis";
import { DEFAULT_DISPLAY, useDisplayPrefs } from "./displayPrefs";
import { formatGpFull, formatGpPlain } from "./format";
import { IndicatorMenu } from "./IndicatorMenu";
import { checkAlerts } from "./scan/alerts";
import { barsFromPoints } from "./scan/engine";
import { ScanPanel } from "./scan/ScanPanel";
import { dismissFired, pushFired, useAlerts, useFired, writeAlerts } from "./scan/scanStore";
import { fromConfig, mergeConfigs, type ActiveOverlay } from "./indicatorConfig";
import { supportResistance } from "./overlays";
import { buildPlan, legendValues, type ItemChartKind, type PlanFormat, type PlanItem } from "./seriesPlan";
import { formatCountdown, secondsToCandleClose, type TfDef } from "./timeframes";
import { useChartLayout } from "./useChartLayout";
import { cleanPoints } from "./toSeriesData";

export type { ItemChartKind };

export interface ItemLwChartProps {
  points: ItemChartPoint[];
  tf: TfDef;
  /** Changes when the item/timeframe changes; the view is only reset then, not on every data refresh. */
  fitKey: string;
  liveMidPrice: number;
  timeMode: "utc" | "local";
  updates: Array<{ title: string; date: string; unix: number }>;
  /** Item whose drawings/indicators are saved. Omit to keep them in memory only. */
  scope?: { symbol: string };
  /** Rendered between the chart and the Scan panel, so the controls stay next to the chart when Scan opens. */
  footer?: ReactNode;
}

const KIND_STORAGE_KEY = "ryurex.itemChart.kind";
const KINDS: Array<{ id: ItemChartKind; label: string; hint: string }> = [
  { id: "line", label: "Line", hint: "Buy, sell and mid lines" },
  { id: "candles", label: "Candles", hint: "Candles built from the buy (low) and sell (high) averages" },
  { id: "heikin", label: "Heikin Ashi", hint: "Smoothed candles that make the trend easier to read" },
];

function readStoredKind(): ItemChartKind {
  try {
    const raw = window.localStorage.getItem(KIND_STORAGE_KEY);
    if (raw === "line" || raw === "candles" || raw === "heikin") return raw;
  } catch {
    /* storage unavailable */
  }
  return "line";
}

/** Title of the live price line: "live", plus the time left until the current candle closes when that can be counted. */
function liveTitle(candle: string): string {
  const left = secondsToCandleClose(candle, Date.now() / 1000);
  return left === null ? "live" : `live ${formatCountdown(left)}`;
}

function cssVar(name: string, fallback: string): string {
  try {
    const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return value || fallback;
  } catch {
    return fallback;
  }
}

const MONTH = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function parts(unix: number, local: boolean) {
  const d = new Date(unix * 1000);
  return local
    ? { y: d.getFullYear(), m: d.getMonth(), d: d.getDate(), hh: d.getHours(), mm: d.getMinutes() }
    : { y: d.getUTCFullYear(), m: d.getUTCMonth(), d: d.getUTCDate(), hh: d.getUTCHours(), mm: d.getUTCMinutes() };
}
const two = (n: number) => String(n).padStart(2, "0");

/** Axis ticks. lightweight-charts tick types: 0 year, 1 month, 2 day of month, 3 time, 4 time with seconds. */
export function formatTick(unix: number, tickType: number, local: boolean): string {
  const p = parts(unix, local);
  if (tickType === 0) return String(p.y);
  if (tickType === 1) return MONTH[p.m];
  if (tickType === 2) return `${p.d} ${MONTH[p.m]}`;
  return `${two(p.hh)}:${two(p.mm)}`;
}

/** Crosshair / legend time: date only for daily-or-bigger candles, date + time otherwise. */
export function formatStamp(unix: number, local: boolean, dateOnly: boolean): string {
  const p = parts(unix, local);
  const date = `${p.d} ${MONTH[p.m]} ${p.y}`;
  return dateOnly ? date : `${date} ${two(p.hh)}:${two(p.mm)}${local ? "" : " UTC"}`;
}

/** Extra height per additional pane (volume, RSI, ...), so adding panes never squeezes the price pane. */
const PANE_EXTRA_PX = 120;

function priceFormat(format: PlanFormat) {
  if (format === "volume") return { type: "custom" as const, formatter: (v: number) => Math.abs(Math.round(v)).toLocaleString("en-US"), minMove: 1 };
  if (format === "gp") return { type: "custom" as const, formatter: (v: number) => formatGpPlain(v), minMove: 1 };
  if (format === "percent") return { type: "custom" as const, formatter: (v: number) => `${v.toFixed(1)}%`, minMove: 0.1 };
  return undefined;
}

function lineStyleOf(dash: PlanItem["dash"]) {
  return dash === "dashed" ? LineStyle.Dashed : dash === "dotted" ? LineStyle.Dotted : LineStyle.Solid;
}

function formatLegendValue(format: PlanFormat, v: number): string {
  if (format === "percent") return `${v.toFixed(1)}%`;
  return formatGpPlain(v);
}

type SavedView = { mode: "end"; from: number; to: number } | { mode: "time"; from: number; to: number } | null;

export function ItemLwChart(props: ItemLwChartProps) {
  const { points, tf, fitKey, liveMidPrice, timeMode, updates, scope: itemScope } = props;

  const hostRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<Array<ISeriesApi<SeriesType>>>([]);
  const fittedKeyRef = useRef<string | null>(null);
  const prevCountRef = useRef(0);
  const [display, setDisplay] = useDisplayPrefs();
  const chartSize = useChartSize();
  const [globalColors] = useChartColors();
  const layoutColors = useLayoutColors();
  const [kind, setKind] = useState<ItemChartKind>(() => (typeof window === "undefined" ? "line" : readStoredKind()));
  const [hoverTime, setHoverTime] = useState<number | null>(null);
  const [volumeTip, setVolumeTip] = useState<{ x: number; y: number; time: number } | null>(null);
  /** Pane that holds the buy / sell volume bars (always present). */
  const volumePaneRef = useRef<number | null>(null);
  const [painted, setPainted] = useState(false);
  const [scanOpen, setScanOpen] = useState(false);
  const [drawState, dispatch] = useReducer(drawingReducer, initialDrawingState);
  const [indicators, setIndicators] = useState<IndicatorConfig[]>([]);
  const scope = useMemo(
    () => (itemScope ? { symbol: itemScope.symbol, timeframe: tf.layoutTimeframe, layoutName: tf.layoutName } : undefined),
    [itemScope, tf.layoutTimeframe, tf.layoutName],
  );
  const layoutKey = scope ? `${scope.symbol}|${scope.timeframe}|${scope.layoutName}` : null;
  // This chart's own colours come back with its saved layout; they ride along as extra `indicators` entries.
  const colors = useMemo(() => effectiveColors(globalColors, layoutColors, layoutKey), [globalColors, layoutColors, layoutKey]);
  const overridesForThisChart = layoutKey && layoutColors.key === layoutKey ? layoutColors.overrides : null;
  const persistedIndicators = useMemo(() => mergeColorOverrides(indicators, overridesForThisChart ?? {}), [indicators, overridesForThisChart]);
  const layout = useChartLayout({
    scope,
    items: drawState.items,
    dispatch,
    indicators: persistedIndicators,
    onIndicators: (loaded) => {
      const split = splitColorOverrides(loaded);
      setIndicators(split.rest);
      setActiveLayoutColors(layoutKey, split.overrides);
    },
  });
  const activeOverlays = useMemo(
    () => indicators.map(fromConfig).filter((a): a is ActiveOverlay => a !== null),
    [indicators],
  );
  const allAlerts = useAlerts();
  const fired = useFired();
  const symbolForAlerts = itemScope?.symbol;
  const alerts = useMemo(() => allAlerts.filter((a) => a.symbol === symbolForAlerts), [allAlerts, symbolForAlerts]);
  const [tool, setTool] = useState<ToolId>("select");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [magnet, setMagnet] = useState(true);
  const [hideDrawings, setHideDrawings] = useState(false);
  // The drawing tools live in a floating popover over the chart, so opening it never resizes the plot.
  const [drawOpen, setDrawOpen] = useState(false);
  useEffect(() => {
    if (!drawOpen) return undefined;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setDrawOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawOpen]);
  const primitiveRef = useRef<DrawingsPrimitive | null>(null);
  const controllerRef = useRef<DrawingController | null>(null);
  const primaryRef = useRef<ISeriesApi<SeriesType> | null>(null);
  const liveLineRef = useRef<IPriceLine | null>(null);

  const data = useMemo(() => cleanPoints(points), [points]);
  const grid = useMemo(() => data.map((p) => p.timestamp), [data]);
  const axis = useMemo(() => createTimeAxis(grid), [grid]);
  const live = useRef({ drawings: [] as Drawing[], tool, selectedId, magnet, axis, data, bars: grid.length, scope, ready: true });
  useEffect(() => {
    // Until the saved layout has loaded, drawing would be overwritten by the load.
    live.current = { drawings: drawState.items, tool, selectedId, magnet, axis, data, bars: grid.length, scope, ready: !scope || layout.status !== "idle" };
  });
  const byTime = useMemo(() => new Map(data.map((p) => [p.timestamp, p])), [data]);
  const last = data.length ? data[data.length - 1] : null;
  const dateOnly = (tf.bucketSec ?? 0) >= 86_400 || tf.candle === "1d" || tf.candle === "1w" || tf.candle === "30d";
  /** Empty bars to the right of the newest candle: room for projections (scan drawings, targets, trend lines). */
  const rightOffset = Math.max(8, Math.ceil(tf.visibleBars * 0.25));
  const futureEnd = last ? last.timestamp + Math.max(2, rightOffset - 3) * Math.max(60, axis.step) : null;

  // Everything that is drawn, as data. The legend is built from the same plan.
  const plan = useMemo(() => buildPlan({ data, kind, display, overlays: activeOverlays, colors, futureEnd }), [data, kind, display, activeOverlays, colors, futureEnd]);
  const legend = useMemo(() => legendValues(plan), [plan]);
  // Read by chart event handlers only (outside render); writing it here keeps it in step with the plan.
  // eslint-disable-next-line react-hooks/refs
  volumePaneRef.current = plan.items.find((it) => it.id === "vol-total")?.pane ?? null;
  const extraPanes = plan.paneCount - 1;

  // Fire armed price alerts against the candles that printed since they were armed.
  useEffect(() => {
    if (!symbolForAlerts || !data.length) return;
    const now = Math.floor(Date.now() / 1000);
    const result = checkAlerts(allAlerts, symbolForAlerts, barsFromPoints(data), now);
    if (!result.fired.length) return;
    writeAlerts(result.remaining);
    pushFired(result.fired);
    try {
      if (typeof Notification !== "undefined" && Notification.permission === "granted" && document.hidden) {
        for (const f of result.fired) new Notification(`${f.symbol}: ${f.label}`, { body: `Price reached ${Math.round(f.price).toLocaleString("en-US")} gp` });
      }
    } catch {
      /* notifications unavailable */
    }
  }, [data, allAlerts, symbolForAlerts]);

  const timeModeRef = useRef(timeMode);
  const dateOnlyRef = useRef(dateOnly);
  useEffect(() => {
    timeModeRef.current = timeMode;
    dateOnlyRef.current = dateOnly;
    chartRef.current?.applyOptions({ timeScale: { timeVisible: true } });
  }, [timeMode, dateOnly]);

  // Create the chart once.
  useEffect(() => {
    const host = hostRef.current;
    if (!host) return undefined;
    const panel = cssVar("--panel-2", "#111a2b");
    const grid = cssVar("--border", "#2a3244");
    const muted = cssVar("--muted", "#9fb1d6");

    // Phones: smaller scale text and less reserved space so the plot is not squeezed by the exact-gp price scale.
    const narrow = host.clientWidth > 0 && host.clientWidth < 480;
    const chart = createChart(host, {
      // Sized explicitly (not autoSize): autoSize paints one frame at the 300px default and then jumps to full width.
      width: Math.max(1, host.clientWidth),
      height: Math.max(1, host.clientHeight),
      layout: { background: { type: ColorType.Solid, color: panel }, textColor: muted, fontSize: narrow ? 10 : 12, panes: { separatorColor: grid } },
      grid: { vertLines: { color: `${grid}66` }, horzLines: { color: `${grid}66` } },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor: grid, minimumWidth: narrow ? 0 : 78 },
      // Vertical swipes scroll the page on touch screens; horizontal swipes pan the chart.
      handleScroll: { mouseWheel: true, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
      timeScale: {
        borderColor: grid,
        timeVisible: true,
        secondsVisible: false,
        rightOffset: narrow ? 3 : 12,
        tickMarkFormatter: (time: Time, tickType: number) => formatTick(Number(time), tickType, timeModeRef.current === "local"),
      },
      localization: {
        // Exact prices everywhere: buying and selling happens at the exact gp, so nothing is abbreviated.
        priceFormatter: (price: number) => formatGpPlain(price),
        timeFormatter: (time: Time) => formatStamp(Number(time), timeModeRef.current === "local", dateOnlyRef.current),
      },
    });
    chartRef.current = chart;

    // Reveal the chart only once its canvas bitmap matches the container, so a refresh never shows
    // the one-frame 300px bitmap stretched to full width.
    let frame = 0;
    let attempts = 0;
    const reveal = () => {
      const canvas = host.querySelector("canvas");
      const target = host.clientWidth * (window.devicePixelRatio || 1);
      attempts += 1;
      if (!canvas || canvas.width >= target * 0.9 || attempts > 30) {
        setPainted(true);
        return;
      }
      frame = requestAnimationFrame(reveal);
    };
    frame = requestAnimationFrame(reveal);

    let resizeObserver: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined") {
      resizeObserver = new ResizeObserver((entries) => {
        const box = entries[0]?.contentRect;
        if (box && box.width > 0 && box.height > 0) chart.resize(Math.floor(box.width), Math.floor(box.height));
      });
      resizeObserver.observe(host);
    }

    const primitive = new DrawingsPrimitive({ getAxis: () => live.current.axis });
    primitiveRef.current = primitive;
    const controller = new DrawingController({
      chart,
      getSeries: () => primaryRef.current,
      primitive,
      getAxis: () => live.current.axis,
      getBars: () => live.current.data,
      getDrawings: () => live.current.drawings,
      getTool: () => (live.current.ready ? live.current.tool : "select"),
      getScope: () => live.current.scope ?? { symbol: "item", timeframe: "24h" },
      getMagnet: () => live.current.magnet,
      getSize: () => ({ width: host.clientWidth, height: host.clientHeight }),
      dispatch,
      setTool,
      setSelected: setSelectedId,
      getSelected: () => live.current.selectedId,
      askLabel: (fallback) => (typeof window.prompt === "function" ? window.prompt("Label", fallback) : fallback),
    });
    controllerRef.current = controller;

    const local = (event: PointerEvent) => {
      const rect = host.getBoundingClientRect();
      return { x: event.clientX - rect.left, y: event.clientY - rect.top };
    };
    const onDown = (event: PointerEvent) => {
      if (event.button !== 0) return;
      host.focus({ preventScroll: true });
      const { x, y } = local(event);
      const handled = controller.onPointerDown(x, y);
      if (handled) {
        try {
          host.setPointerCapture(event.pointerId);
        } catch {
          /* capture unavailable (e.g. synthetic events) */
        }
      }
    };
    const onMove = (event: PointerEvent) => {
      const { x, y } = local(event);
      controller.onPointerMove(x, y);
    };
    const onUp = (event: PointerEvent) => {
      const { x, y } = local(event);
      controller.onPointerUp(x, y);
    };
    const onKey = (event: KeyboardEvent) => {
      if (controller.onKeyDown(event)) event.preventDefault();
    };
    host.addEventListener("pointerdown", onDown, true);
    host.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    host.addEventListener("keydown", onKey);

    return () => {
      cancelAnimationFrame(frame);
      resizeObserver?.disconnect();
      host.removeEventListener("pointerdown", onDown, true);
      host.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      host.removeEventListener("keydown", onKey);
      primitiveRef.current = null;
      controllerRef.current = null;
      primaryRef.current = null;
      chart.remove();
      chartRef.current = null;
      seriesRef.current = [];
      fittedKeyRef.current = null;
    };
  }, []);

  /** Show the most recent `tf.visibleBars` candles plus the empty projection space on the right. */
  const resetView = () => {
    const chart = chartRef.current;
    if (!chart) return;
    const n = live.current.bars;
    if (n < 2) {
      chart.timeScale().fitContent();
      return;
    }
    chart.timeScale().applyOptions({ rightOffset });
    chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, n - tf.visibleBars) - 0.5, to: n - 1 + rightOffset });
  };

  // Rebuild the series from the plan whenever it changes; keep the user's view unless the item/timeframe changed.
  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return undefined;

    let saved: SavedView = null;
    if (fittedKeyRef.current === fitKey) {
      const logical = chart.timeScale().getVisibleLogicalRange();
      const prevN = prevCountRef.current;
      if (logical && prevN > 0) {
        if (logical.to >= prevN - 1) saved = { mode: "end", from: logical.from - (prevN - 1), to: logical.to - (prevN - 1) };
        else {
          const range = chart.timeScale().getVisibleRange();
          if (range) saved = { mode: "time", from: Number(range.from), to: Number(range.to) };
        }
      }
    }

    for (const series of seriesRef.current) {
      try {
        chart.removeSeries(series);
      } catch {
        /* already removed */
      }
    }
    seriesRef.current = [];

    let primary: ISeriesApi<SeriesType> | null = null;
    let unsubscribeBest: (() => void) | null = null;
    for (const it of plan.items) {
      const common = { priceLineVisible: false, lastValueVisible: false };
      let series: ISeriesApi<SeriesType>;
      if (it.kind === "candles") {
        series = chart.addSeries(CandlestickSeries, {
          upColor: "#00d68f",
          downColor: "#ff4d5f",
          wickUpColor: "#00d68f",
          wickDownColor: "#ff4d5f",
          borderVisible: false,
          ...common,
        }, it.pane) as unknown as ISeriesApi<SeriesType>;
      } else if (it.kind === "area") {
        series = chart.addSeries(AreaSeries, {
          lineColor: it.color,
          topColor: `${it.color}55`,
          bottomColor: `${it.color}05`,
          lineWidth: 2,
          crosshairMarkerVisible: it.marker,
          crosshairMarkerRadius: 4,
          ...common,
        }, it.pane) as unknown as ISeriesApi<SeriesType>;
      } else if (it.kind === "histogram") {
        series = chart.addSeries(HistogramSeries, { priceFormat: priceFormat(it.format), title: it.title, ...common }, it.pane) as unknown as ISeriesApi<SeriesType>;
      } else {
        series = chart.addSeries(LineSeries, {
          color: it.color,
          lineWidth: it.lineWidth,
          lineStyle: lineStyleOf(it.dash),
          // A dot follows the crosshair on every line, so hovering shows the exact price on that line.
          crosshairMarkerVisible: it.marker,
          crosshairMarkerRadius: 4,
          crosshairMarkerBorderColor: "#ffffff",
          crosshairMarkerBackgroundColor: it.color,
          title: it.title,
          priceFormat: priceFormat(it.format),
          ...common,
        }, it.pane) as unknown as ISeriesApi<SeriesType>;
      }
      series.setData(it.data as never);
      seriesRef.current.push(series);
      if (it.primary && !primary) primary = series;
      if (it.id === "rsi") {
        series.createPriceLine({ price: 70, color: `${colors.resistance}88`, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: "" });
        series.createPriceLine({ price: 30, color: `${colors.support}88`, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: "" });
      }
    }

    primaryRef.current = primary;
    if (primary) {
      if (primitiveRef.current) primary.attachPrimitive(primitiveRef.current);

      if (liveMidPrice > 0) {
        liveLineRef.current = primary.createPriceLine({ price: liveMidPrice, color: colors.live, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: liveTitle(tf.candle) });
      }
      if (display.bestPrices) {
        // A flipper buys at the lowest price and sells at the highest: mark both extremes of the candles on screen.
        // A 1D chart loads a year, so the extremes follow the visible range (and move when you pan or zoom), not the loaded data.
        const extremes = (from: number, to: number) => {
          const slice = data.slice(Math.max(0, from), Math.min(data.length, to + 1));
          const buys = slice.map((p) => Number(p.avg_low || 0)).filter((v) => v > 0);
          const sells = slice.map((p) => Number(p.avg_high || 0)).filter((v) => v > 0);
          return buys.length && sells.length ? { low: Math.min(...buys), high: Math.max(...sells) } : null;
        };
        const initial = extremes(data.length - tf.visibleBars, data.length - 1);
        if (initial) {
          const lowLine = primary.createPriceLine({ price: initial.low, color: colors.buy, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "lowest buy" });
          const highLine = primary.createPriceLine({ price: initial.high, color: colors.sell, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "highest sell" });
          const follow = (range: { from: number; to: number } | null) => {
            if (!range) return;
            const next = extremes(Math.ceil(range.from), Math.floor(range.to));
            if (!next) return;
            lowLine?.applyOptions({ price: next.low });
            highLine?.applyOptions({ price: next.high });
          };
          chart.timeScale().subscribeVisibleLogicalRangeChange?.(follow);
          unsubscribeBest = () => chart.timeScale().unsubscribeVisibleLogicalRangeChange?.(follow);
        }
      }
      for (const alert of alerts) {
        primary.createPriceLine({ price: alert.price, color: "#ffd166", lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: true, title: `alert ${alert.label.slice(0, 18)}` });
      }
      const sr = activeOverlays.find((a) => a.key === "SR");
      if (sr) {
        for (const zone of supportResistance(data, sr.period ?? 6)) {
          primary.createPriceLine({
            price: zone.price,
            color: `${zone.kind === "support" ? colors.support : colors.resistance}99`,
            lineWidth: 1,
            lineStyle: LineStyle.Dashed,
            axisLabelVisible: true,
            title: `${zone.kind === "support" ? "S" : "R"}${zone.touches}`,
          });
        }
      }
    }

    const panes = chart.panes();
    if (panes.length > 1) panes.forEach((pane, index) => pane.setStretchFactor(index === 0 ? 3.5 : 1));
    chart.timeScale().applyOptions({ rightOffset });

    const n = grid.length;
    if (fittedKeyRef.current !== fitKey) {
      if (n >= 2) chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, n - tf.visibleBars) - 0.5, to: n - 1 + rightOffset });
      else chart.timeScale().fitContent();
      fittedKeyRef.current = fitKey;
    } else if (saved) {
      try {
        if (saved.mode === "end") chart.timeScale().setVisibleLogicalRange({ from: n - 1 + saved.from, to: n - 1 + saved.to });
        else chart.timeScale().setVisibleRange({ from: saved.from as UTCTimestamp, to: saved.to as UTCTimestamp });
      } catch {
        /* range no longer valid for this data */
      }
    }
    prevCountRef.current = n;
    return () => unsubscribeBest?.();
  }, [plan, data, grid, fitKey, colors, liveMidPrice, updates, activeOverlays, alerts, display.gameUpdates, display.bestPrices, rightOffset, tf.visibleBars, tf.candle]);

  useEffect(() => {
    primitiveRef.current?.setDrawings(hideDrawings ? [] : drawState.items);
  }, [drawState.items, hideDrawings]);

  useEffect(() => {
    primitiveRef.current?.setSelected(selectedId);
  }, [selectedId]);

  useEffect(() => {
    controllerRef.current?.syncChartInteraction();
  }, [tool]);

  // Tick the countdown on the live line once a second (the line itself is rebuilt whenever the plan changes).
  useEffect(() => {
    const id = window.setInterval(() => {
      liveLineRef.current?.applyOptions({ title: liveTitle(tf.candle) });
    }, 1000);
    return () => window.clearInterval(id);
  }, [tf.candle]);

  // Crosshair legend: which candle is under the pointer.
  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return undefined;
    const handler = (param: { time?: Time; point?: { x: number; y: number }; paneIndex?: number }) => {
      if (param.time === undefined) {
        setHoverTime(null);
        setVolumeTip(null);
        return;
      }
      const t = Number(param.time);
      const known = byTime.has(t);
      setHoverTime(known ? t : null);
      // Exact buy / sell volume while the pointer is over the volume bars.
      const volPane = volumePaneRef.current;
      setVolumeTip(known && volPane !== null && param.point && param.paneIndex === volPane ? { x: param.point.x, y: param.point.y, time: t } : null);
    };
    chart.subscribeCrosshairMove(handler);
    return () => chart.unsubscribeCrosshairMove(handler);
  }, [byTime]);

  // Game updates: a thin bar along the top of the chart, one tick per update, name on hover.
  const [updateTicks, setUpdateTicks] = useState<Array<{ x: number; title: string; date: string }>>([]);
  useEffect(() => {
    const chart = chartRef.current;
    if (!chart || !display.gameUpdates || !updates.length || !data.length) {
      setUpdateTicks([]);
      return undefined;
    }
    const times = data.map((p) => p.timestamp);
    const inRange = updates
      .filter((u) => u.unix >= times[0] && u.unix <= times[times.length - 1])
      .map((u) => ({
        time: times.reduce((best, t) => (Math.abs(t - u.unix) < Math.abs(best - u.unix) ? t : best), times[0]),
        title: u.title,
        date: u.date,
      }));
    const compute = () => {
      const width = hostRef.current?.clientWidth ?? 0;
      const next: Array<{ x: number; title: string; date: string }> = [];
      for (const u of inRange) {
        const x = chart.timeScale().timeToCoordinate(u.time as UTCTimestamp);
        if (x !== null && x >= 0 && x <= width - 60) next.push({ x, title: u.title, date: u.date });
      }
      setUpdateTicks(next);
    };
    compute();
    chart.timeScale().subscribeVisibleLogicalRangeChange(compute);
    chart.timeScale().subscribeSizeChange(compute);
    return () => {
      chart.timeScale().unsubscribeVisibleLogicalRangeChange(compute);
      chart.timeScale().unsubscribeSizeChange(compute);
    };
  }, [plan, data, updates, display.gameUpdates, rightOffset, painted]);
  const [hoverUpdate, setHoverUpdate] = useState<number | null>(null);

  const shownPoint = (hoverTime !== null ? byTime.get(hoverTime) : undefined) ?? last;
  const shownTime = shownPoint ? shownPoint.timestamp : null;

  const chooseKind = (next: ItemChartKind) => {
    setKind(next);
    try {
      window.localStorage.setItem(KIND_STORAGE_KEY, next);
    } catch {
      /* storage unavailable */
    }
  };

  /** Back to a clean chart: default view, line mode, no indicators, default display options, no drawings. */
  const resetChart = () => {
    const ok =
      typeof window.confirm === "function"
        ? window.confirm("Reset the chart completely? This removes all drawings, indicators and this chart's own colours for this timeframe, restores the default display options and resets the view.")
        : true;
    if (!ok) return;
    controllerRef.current?.cancel();
    dispatch({ type: "clear" });
    setSelectedId(null);
    setTool("select");
    setHideDrawings(false);
    setMagnet(true);
    setIndicators([]);
    if (layoutKey) clearLayoutColors(layoutKey);
    setDisplay(DEFAULT_DISPLAY);
    chooseKind("line");
    resetView();
  };

  // Drag the bar under the chart (or use the arrow keys / buttons) to make the whole chart taller or shorter.
  const dragRef = useRef<{ startY: number; startHeight: number } | null>(null);
  const onResizeDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    dragRef.current = { startY: event.clientY, startHeight: chartSize.height };
    event.currentTarget.setPointerCapture?.(event.pointerId);
    event.preventDefault();
  };
  const onResizeMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    const drag = dragRef.current;
    if (drag) chartSize.setHeight(drag.startHeight + (event.clientY - drag.startY));
  };
  const onResizeUp = (event: ReactPointerEvent<HTMLDivElement>) => {
    dragRef.current = null;
    event.currentTarget.releasePointerCapture?.(event.pointerId);
  };
  const onResizeKey = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    const step = event.shiftKey ? CHART_HEIGHT_STEP * 3 : CHART_HEIGHT_STEP / 2;
    if (event.key === "ArrowDown") chartSize.setHeight(chartSize.height + step);
    else if (event.key === "ArrowUp") chartSize.setHeight(chartSize.height - step);
    else if (event.key === "Home") chartSize.setHeight(MIN_CHART_HEIGHT);
    else if (event.key === "End") chartSize.fit();
    else if (event.key === "Escape") chartSize.reset();
    else return;
    event.preventDefault();
  };

  const btn = (active: boolean) =>
    `rounded-md border px-3 py-2 text-xs transition sm:px-2 sm:py-1 ${active ? "border-accent bg-accent/15 text-rytext" : "border-border text-muted hover:text-rytext"}`;

  const buy = shownPoint ? Number(shownPoint.avg_low || 0) : 0;
  const sell = shownPoint ? Number(shownPoint.avg_high || 0) : 0;
  const volume = shownPoint ? Number(shownPoint.low_vol || 0) + Number(shownPoint.high_vol || 0) : 0;

  return (
    <div className="space-y-2" data-testid="item-lw-chart">
      <div className="flex flex-wrap items-center gap-2">
        {KINDS.map((k) => (
          <button key={k.id} type="button" title={k.hint} className={btn(kind === k.id)} aria-pressed={kind === k.id} onClick={() => chooseKind(k.id)}>
            {k.label}
          </button>
        ))}
        <button type="button" aria-pressed={scanOpen} onClick={() => setScanOpen((v) => !v)} className={btn(scanOpen)} title="Detect patterns, levels and trade ideas and draw them on the chart">
          Scan
        </button>
        <button type="button" aria-pressed={drawOpen} aria-expanded={drawOpen} onClick={() => setDrawOpen((v) => !v)} className={btn(drawOpen)} title="Open the drawing tools (lines, rectangles, text, measure...)">
          Draw
        </button>
        <IndicatorMenu
          active={activeOverlays}
          onChange={(next) => setIndicators((current) => mergeConfigs(current, next))}
          display={display}
          onDisplay={setDisplay}
          colors={colors}
        />
        <button type="button" className={btn(false)} onClick={resetChart} title="Remove all drawings and indicators for this timeframe and restore the default chart">
          Reset chart
        </button>
        {scope ? (
          <span className="text-[11px] text-muted" role="status" data-testid="layout-status">
            {layout.status === "saving" ? "Saving…" : layout.status === "saved" ? "Layout saved" : layout.status === "local" ? "Saved in this browser" : layout.status === "conflict" ? "Layout conflict" : ""}
          </span>
        ) : null}
      </div>

      {/* Always-visible price legend: buy, sell and live price, then the value of every line on the chart at the crosshair. */}
      <div className="mono flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-border bg-panel2/60 px-3 py-1.5 text-[11px] text-muted" data-testid="chart-legend" aria-live="off">
        {shownTime !== null ? <span>{formatStamp(shownTime, timeMode === "local", dateOnly)}</span> : null}
        <span style={{ color: colors.buy }} title="Buy price: the lowest price sellers accepted. Place your buy offers here.">Buy (low) <b className="text-rytext" data-testid="legend-buy">{formatGpFull(buy)}</b></span>
        <span style={{ color: colors.sell }} title="Sell price: the highest price buyers paid. Place your sell offers here.">Sell (high) <b className="text-rytext" data-testid="legend-sell">{formatGpFull(sell)}</b></span>
        <span style={{ color: colors.live }}>Live <b className="text-rytext" data-testid="legend-live">{liveMidPrice > 0 ? formatGpFull(liveMidPrice) : "-"}</b></span>
        <span>Vol <b className="text-rytext">{volume.toLocaleString("en-US")}</b></span>
        {legend
          .filter((e) => e.label !== "Buy" && e.label !== "Sell")
          .map((e) => {
            const v = shownTime !== null ? e.values.get(shownTime) : undefined;
            return (
              <span key={e.id} data-testid="legend-entry" style={{ color: e.color }}>
                {e.label} <b className="text-rytext">{v === undefined ? "–" : formatLegendValue(e.format, v)}</b>
              </span>
            );
          })}
      </div>

      {fired.filter((f) => f.symbol === symbolForAlerts).map((f) => (
        <div key={f.id} role="alert" className="flex flex-wrap items-center gap-2 rounded-lg border border-yellow-500/40 bg-panel2 px-3 py-2 text-xs text-rytext" data-testid="alert-banner">
          Alert: {f.label} reached <b className="mono">{formatGpPlain(f.price)}</b> gp
          <button type="button" className={btn(false)} onClick={() => dismissFired(f.id)}>Dismiss</button>
        </div>
      ))}
      {layout.conflict ? (
        <div role="alert" className="flex flex-wrap items-center gap-2 rounded-lg border border-yellow-500/40 bg-panel2 px-3 py-2 text-xs text-rytext">
          This layout was changed elsewhere.
          <button type="button" className={btn(false)} onClick={layout.reload}>Load their version</button>
          <button type="button" className={btn(false)} onClick={layout.overwrite}>Keep mine</button>
        </div>
      ) : null}
      <div className="relative">
        {drawOpen ? (
          <div className="absolute left-2 top-2 z-30 rounded-lg border border-border bg-panel2/95 p-2 shadow-lg backdrop-blur" data-testid="draw-popover">
            <div className="mb-1 flex items-center justify-between gap-2 text-[11px] text-muted">
              <span>Drawing tools</span>
              <button type="button" aria-label="Close drawing tools" title="Close (Esc)" className="rounded px-1.5 text-sm leading-none hover:text-rytext" onClick={() => setDrawOpen(false)}>
                ×
              </button>
            </div>
            <DrawingToolbar
              tool={tool}
              onTool={(next) => {
                controllerRef.current?.cancel();
                setTool(next);
              }}
              magnet={magnet}
              onMagnet={() => setMagnet((v) => !v)}
              hidden={hideDrawings}
              onHidden={() => setHideDrawings((v) => !v)}
              canUndo={drawState.past.length > 0}
              canRedo={drawState.future.length > 0}
              onUndo={() => dispatch({ type: "undo" })}
              onRedo={() => dispatch({ type: "redo" })}
              hasSelection={selectedId !== null}
              onDeleteSelected={() => {
                if (selectedId) dispatch({ type: "remove", id: selectedId });
                setSelectedId(null);
              }}
              hasDrawings={drawState.items.length > 0}
              onClear={() => {
                dispatch({ type: "clear" });
                setSelectedId(null);
              }}
            />
          </div>
        ) : null}
        <div className="min-w-0 flex-1 space-y-1">
          <div className="relative">
          {updateTicks.length ? (
            <div className="pointer-events-none absolute inset-x-0 top-0 z-10 h-2 bg-[#ffd166]/15" data-testid="game-update-bar">
              {updateTicks.map((t, i) => (
                <div
                  key={`${t.x}-${i}`}
                  className="pointer-events-auto absolute top-0 h-2 w-2 -translate-x-1/2 cursor-help bg-[#ffd166]"
                  style={{ left: t.x }}
                  onMouseEnter={() => setHoverUpdate(i)}
                  onMouseLeave={() => setHoverUpdate((c) => (c === i ? null : c))}
                />
              ))}
              {hoverUpdate !== null && updateTicks[hoverUpdate] ? (
                <div
                  className="absolute top-3 z-20 max-w-[260px] -translate-x-1/2 rounded-md border border-border bg-panel2 px-2 py-1 text-[11px] text-rytext shadow"
                  style={{ left: Math.max(130, updateTicks[hoverUpdate].x) }}
                  data-testid="game-update-tip"
                >
                  <b>{updateTicks[hoverUpdate].title}</b>
                  <div className="text-muted">{updateTicks[hoverUpdate].date}</div>
                </div>
              ) : null}
            </div>
          ) : null}
          {volumeTip && byTime.get(volumeTip.time) ? (
            // The tooltip only shows after a hover, when the host is mounted; its width is read for placement.
            // eslint-disable-next-line react-hooks/refs
            <VolumeTip tip={volumeTip} point={byTime.get(volumeTip.time)!} timeMode={timeMode} dateOnly={dateOnly} width={hostRef.current?.clientWidth ?? 0} />
          ) : null}
          <div
            ref={hostRef}
            tabIndex={0}
            role="application"
            aria-label="Item price chart"
            data-panes={plan.paneCount}
            style={{
              touchAction: tool !== "select" || selectedId ? "none" : "pan-y",
              "--chart-base": `${chartSize.height}px`,
              height: `calc(var(--chart-base) + ${extraPanes * PANE_EXTRA_PX}px)`,
            } as CSSProperties}
            className={`w-full overflow-hidden rounded-lg outline-none focus-visible:ring-1 focus-visible:ring-accent ${painted ? "opacity-100" : "opacity-0"}`}
          />
          <div
            role="separator"
            aria-orientation="horizontal"
            aria-label="Resize chart height"
            aria-valuemin={MIN_CHART_HEIGHT}
            aria-valuemax={MAX_CHART_HEIGHT}
            aria-valuenow={chartSize.height}
            tabIndex={0}
            title="Drag to make the chart taller or shorter. Double-click to reset. Arrow keys also work."
            data-testid="chart-resize-handle"
            onPointerDown={onResizeDown}
            onPointerMove={onResizeMove}
            onPointerUp={onResizeUp}
            onPointerCancel={onResizeUp}
            onDoubleClick={chartSize.reset}
            onKeyDown={onResizeKey}
            className="group flex h-4 cursor-ns-resize touch-none items-center justify-center rounded outline-none focus-visible:ring-1 focus-visible:ring-accent"
          >
            <span className="h-1 w-20 rounded-full bg-border transition-colors group-hover:bg-accent group-focus-visible:bg-accent" />
          </div>
          </div>
          <div className="flex items-center justify-between gap-2 text-[11px] text-muted">
            <span>
              {tf.label}: {tf.candle} candles · {data.length.toLocaleString("en-US")} loaded{data.length ? ` since ${formatStamp(data[0].timestamp, timeMode === "local", dateOnly)}` : ""} · scroll to zoom, drag to pan
            </span>
            <span className="flex items-center gap-1">
              <button type="button" className={btn(false)} aria-label="Make chart shorter" title="Shorter chart" onClick={() => chartSize.setHeight(chartSize.height - CHART_HEIGHT_STEP)}>
                −
              </button>
              <button type="button" className={btn(false)} aria-label="Make chart taller" title="Taller chart" onClick={() => chartSize.setHeight(chartSize.height + CHART_HEIGHT_STEP)}>
                +
              </button>
              <button type="button" className={btn(false)} aria-label="Fit chart to screen" title="Make the chart fill the window" onClick={chartSize.fit}>
                Fit screen
              </button>
              {chartSize.custom ? (
                <button type="button" className={btn(false)} aria-label="Reset chart size" title="Go back to the automatic size" onClick={chartSize.reset}>
                  Auto size
                </button>
              ) : null}
              <button type="button" className={btn(false)} onClick={resetView} title={`Show the latest ${tf.visibleBars} candles plus room to the right`}>
                Reset zoom
              </button>
            </span>
          </div>
        </div>
      </div>
      {props.footer}
      {scanOpen ? (
        <ScanPanel
          key={tf.id}
          points={data}
          tf={tf}
          scope={scope ?? { symbol: "item", timeframe: tf.layoutTimeframe }}
          drawings={drawState.items}
          dispatch={dispatch}
          ready={!scope || layout.status !== "idle"}
        />
      ) : null}
    </div>
  );
}

/** Exact numbers for the candle under the pointer in the volume pane: who bought, who sold, and what it was worth. */
function VolumeTip({
  tip,
  point,
  timeMode,
  dateOnly,
  width,
}: {
  tip: { x: number; y: number; time: number };
  point: ItemChartPoint;
  timeMode: "utc" | "local";
  dateOnly: boolean;
  width: number;
}) {
  const buyVol = Number(point.low_vol || 0);
  const sellVol = Number(point.high_vol || 0);
  const buyPrice = Number(point.avg_low || 0);
  const sellPrice = Number(point.avg_high || 0);
  const fmt = (n: number) => Math.round(n).toLocaleString("en-US");
  const flip = width > 0 && tip.x > width - 230;
  return (
    <div
      className="pointer-events-none absolute z-30 w-[210px] rounded-md border border-border bg-panel2 px-2.5 py-2 text-[11px] text-muted shadow-lg"
      style={{ left: flip ? tip.x - 222 : tip.x + 14, top: Math.max(4, tip.y - 20) }}
      data-testid="volume-tip"
    >
      <div className="mb-1 font-semibold text-rytext">{formatStamp(tip.time, timeMode === "local", dateOnly)}</div>
      <div className="flex justify-between gap-3"><span>Buy volume (bought)</span><b className="mono text-rytext">{fmt(buyVol)}</b></div>
      <div className="flex justify-between gap-3"><span>Sell volume (sold)</span><b className="mono text-rytext">{fmt(sellVol)}</b></div>
      <div className="flex justify-between gap-3"><span>Total traded</span><b className="mono text-rytext">{fmt(buyVol + sellVol)}</b></div>
      <div className="mt-1 flex justify-between gap-3 border-t border-border pt-1"><span>Avg buy price</span><b className="mono text-rytext">{buyPrice > 0 ? `${fmt(buyPrice)} gp` : "-"}</b></div>
      <div className="flex justify-between gap-3"><span>Avg sell price</span><b className="mono text-rytext">{sellPrice > 0 ? `${fmt(sellPrice)} gp` : "-"}</b></div>
      <div className="flex justify-between gap-3"><span>Bought worth</span><b className="mono text-rytext">{fmt(buyVol * buyPrice)} gp</b></div>
      <div className="flex justify-between gap-3"><span>Sold worth</span><b className="mono text-rytext">{fmt(sellVol * sellPrice)} gp</b></div>
    </div>
  );
}
