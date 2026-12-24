import type { ItemChartPoint } from "@/lib/schemas/items";
import type { ChartColors } from "./chartColors";
import type { DisplayPrefs } from "./displayPrefs";
import { OVERLAY_BY_KEY, type ActiveOverlay } from "./indicatorConfig";
import { adaptiveSupertrend, donchian } from "./indicators";
import { bollinger, ema, netMarginSeries, rsi, sma, spreadPct, vwap } from "./overlays";
import { buyLine, candles, heikinAshi, midLine, sellLine, volumeHistogram, type TimeValue } from "./toSeriesData";

export type ItemChartKind = "line" | "candles" | "heikin";
export type PlanKind = "line" | "area" | "candles" | "histogram";
export type PlanFormat = "price" | "volume" | "percent" | "gp";

/**
 * Everything the chart draws, as plain data. The chart component only instantiates these; the legend
 * reads the same plan, so what is listed under the chart is exactly what is drawn.
 */
export interface PlanItem {
  id: string;
  kind: PlanKind;
  /** 0 = price pane; every extra pane (volume, RSI, spread, net margin) gets its own, so nothing overlaps. */
  pane: number;
  data: unknown[];
  color: string;
  lineWidth: 1 | 2;
  dash: "solid" | "dashed" | "dotted";
  /** Dot that follows the crosshair on this line. */
  marker: boolean;
  title?: string;
  format: PlanFormat;
  primary?: boolean;
  /** Listed in the legend with its value at the crosshair. */
  legend?: string;
}

export interface Plan {
  items: PlanItem[];
  paneCount: number;
}

export interface PlanArgs {
  data: ItemChartPoint[];
  kind: ItemChartKind;
  display: DisplayPrefs;
  overlays: ActiveOverlay[];
  colors: ChartColors;
  /** Time the regression trend lines are extended to (empty space to the right of the newest candle). */
  futureEnd: number | null;
}

type Partial_ = Partial<Omit<PlanItem, "id" | "kind" | "pane" | "data">>;

function item(id: string, kind: PlanKind, pane: number, data: unknown[], color: string, extra: Partial_ = {}): PlanItem {
  return { id, kind, pane, data, color, lineWidth: 2, dash: "solid", marker: kind === "line", format: "price", ...extra };
}

/**
 * Least-squares line through one price series (buy or sell), as a value on EVERY candle so the legend can
 * show it under the crosshair, then continued past the newest candle to `futureEnd` along the same slope.
 * Returns [] when there are too few priced candles or the continuation would go negative.
 */
export function trendSeries(data: ItemChartPoint[], pick: (p: ItemChartPoint) => number, futureEnd: number | null): TimeValue[] {
  const xs: number[] = [];
  const ys: number[] = [];
  data.forEach((p, i) => {
    const v = pick(p);
    if (v > 0) {
      xs.push(i);
      ys.push(v);
    }
  });
  if (xs.length < 2) return [];
  const n = xs.length;
  const mx = xs.reduce((a, b) => a + b, 0) / n;
  const my = ys.reduce((a, b) => a + b, 0) / n;
  let num = 0;
  let den = 0;
  for (let i = 0; i < n; i += 1) {
    num += (xs[i] - mx) * (ys[i] - my);
    den += (xs[i] - mx) ** 2;
  }
  const slope = den === 0 ? 0 : num / den;
  const at = (i: number) => my + slope * (i - mx);
  const out: TimeValue[] = [];
  for (let i = 0; i < data.length; i += 1) {
    const v = at(i);
    if (v > 0) out.push({ time: data[i].timestamp, value: v });
  }
  if (futureEnd && data.length >= 2) {
    const lastT = data[data.length - 1].timestamp;
    const step = (lastT - data[0].timestamp) / (data.length - 1);
    if (futureEnd > lastT && step > 0) {
      const v = at(data.length - 1 + (futureEnd - lastT) / step);
      if (v > 0) out.push({ time: futureEnd, value: v });
    }
  }
  return out;
}

export function buildPlan({ data, kind, display, overlays, colors, futureEnd }: PlanArgs): Plan {
  const items: PlanItem[] = [];

  if (kind === "candles" || kind === "heikin") {
    // The candle already spans buy (low) .. sell (high), so no separate buy / sell lines.
    items.push(item(kind, "candles", 0, kind === "heikin" ? heikinAshi(data) : candles(data), colors.buy, { primary: true, marker: false }));
  } else {
    if (display.buyLine) items.push(item("buy", "line", 0, buyLine(data), colors.buy, { primary: !items.length, legend: "Buy" }));
    if (display.sellLine) items.push(item("sell", "line", 0, sellLine(data), colors.sell, { primary: !items.some((i) => i.primary), legend: "Sell" }));
    if (display.midLine || !items.length) {
      // The mid line rides along by default; line mode is never empty, so with buy and sell both off it is the primary line.
      items.push(item("mid", "line", 0, midLine(data), colors.live, { primary: !items.length, legend: "Mid", lineWidth: items.length ? 1 : 2 }));
    }
  }

  if (display.donchian) {
    const d = donchian(data, 20);
    items.push(item("donchian-up", "line", 0, d.upper, colors.donchianUpper, { lineWidth: 1, dash: "dashed", legend: "Donchian high" }));
    items.push(item("donchian-lo", "line", 0, d.lower, colors.donchianLower, { lineWidth: 1, dash: "dashed", legend: "Donchian low" }));
  }

  if (display.trendLines) {
    const buy = trendSeries(data, (p) => Number(p.avg_low || 0), futureEnd);
    const sell = trendSeries(data, (p) => Number(p.avg_high || 0), futureEnd);
    if (buy.length) items.push(item("trend-buy", "line", 0, buy, colors.buy, { lineWidth: 1, dash: "dotted", legend: "Buy trend" }));
    if (sell.length) items.push(item("trend-sell", "line", 0, sell, colors.sell, { lineWidth: 1, dash: "dotted", legend: "Sell trend" }));
  }

  if (display.adaptiveST) {
    const st = adaptiveSupertrend(data);
    // Every run shares one legend label; legendValues() merges them so the legend has a value wherever a run exists.
    st.up.forEach((run, i) => items.push(item(`st-up-${i}`, "line", 0, run, colors.supertrendUp, { legend: "Supertrend" })));
    st.down.forEach((run, i) => items.push(item(`st-down-${i}`, "line", 0, run, colors.supertrendDown, { legend: "Supertrend" })));
  }

  // Volume is always on, in its own pane. Bars are stacked from zero: the full bar is total traded (sell colour),
  // the buy part is drawn over it, so the sell part shows as the remainder. Works for any candle size.
  const pane = 1;
  items.push(item("vol-total", "histogram", pane, volumeHistogram(data, (p) => Number(p.low_vol || 0) + Number(p.high_vol || 0), colors.sell), colors.sell, { format: "volume", legend: "Volume" }));
  items.push(item("vol-buy", "histogram", pane, volumeHistogram(data, (p) => Number(p.low_vol || 0), colors.buy), colors.buy, { format: "volume", legend: "Buy vol" }));
  let nextPane = pane + 1;

  const overlayColor: Record<string, string> = { SMA: colors.sma, EMA: colors.ema, BOLLINGER: colors.bollinger, VWAP: colors.vwap, RSI: colors.rsi, SPREAD: colors.spread, NET_MARGIN: colors.netUp };
  for (const o of overlays) {
    const def = OVERLAY_BY_KEY.get(o.key);
    if (!def) continue;
    const period = o.period ?? def.defaultPeriod ?? 20;
    const color = overlayColor[o.key] ?? def.color;
    if (o.key === "SMA") items.push(item("sma", "line", 0, sma(data, period), color, { legend: `SMA ${period}` }));
    else if (o.key === "EMA") items.push(item("ema", "line", 0, ema(data, period), color, { legend: `EMA ${period}` }));
    else if (o.key === "BOLLINGER") {
      const b = bollinger(data, period, 2);
      items.push(item("bb-up", "line", 0, b.upper, color, { lineWidth: 1, dash: "dashed", legend: "BB upper" }));
      items.push(item("bb-mid", "line", 0, b.middle, color, { lineWidth: 1, legend: "BB mid" }));
      items.push(item("bb-lo", "line", 0, b.lower, color, { lineWidth: 1, dash: "dashed", legend: "BB lower" }));
    } else if (o.key === "VWAP") items.push(item("vwap", "line", 0, vwap(data, period), color, { legend: `VWAP ${period}` }));
    else if (o.key === "RSI") {
      items.push(item("rsi", "line", nextPane, rsi(data, period), color, { title: `RSI ${period}`, format: "percent", legend: `RSI ${period}` }));
      nextPane += 1;
    } else if (o.key === "SPREAD") {
      items.push(item("spread", "line", nextPane, spreadPct(data), color, { title: "Spread %", format: "percent", legend: "Spread %" }));
      nextPane += 1;
    } else if (o.key === "NET_MARGIN") {
      items.push(
        item("net", "histogram", nextPane, netMarginSeries(data).map((p) => ({ ...p, color: `${p.value >= 0 ? colors.netUp : colors.netDown}aa` })), color, { title: "Net margin", format: "gp", legend: "Net margin" }),
      );
      nextPane += 1;
    }
    // SR (support / resistance) is drawn as price lines on the primary series, not as a series.
  }

  return { items, paneCount: nextPane };
}

/** time -> value for every legend entry (series sharing a label are merged), so the crosshair can show each line's price at that candle. */
export function legendValues(plan: Plan): Array<{ id: string; label: string; color: string; format: PlanFormat; values: Map<number, number> }> {
  const out: Array<{ id: string; label: string; color: string; format: PlanFormat; values: Map<number, number> }> = [];
  for (const it of plan.items) {
    if (!it.legend) continue;
    let entry = out.find((e) => e.label === it.legend);
    if (!entry) {
      entry = { id: it.id, label: it.legend, color: it.color, format: it.format, values: new Map() };
      out.push(entry);
    }
    for (const p of it.data as Array<{ time: number; value?: number }>) {
      if (typeof p.value === "number") entry.values.set(p.time, p.value);
    }
  }
  return out;
}
