import { z } from "zod";

/** Mirrors the backend allow-lists in gui/app/backend/srv/headless_api_backend.py (_ALLOWED_LAYOUT_*). */
export const LAYOUT_CHART_ID = "item-main";

export const DRAWING_TYPES = [
  "trendline",
  "hline",
  "vline",
  "ray",
  "rect",
  "text",
  "fib-lite",
  "hband",
  "vwap-anchor",
  "pin",
] as const;
export type DrawingType = (typeof DRAWING_TYPES)[number];

export const LAYOUT_TIMEFRAMES = [
  "1m", "1min", "5m", "5min", "1h", "1hr", "6h", "24h", "1d", "1wk", "1mo", "3mo", "5mo", "1y",
] as const;

export const INDICATOR_KEYS = [
  "SMA", "EMA", "RSI", "MACD", "VWAP", "BOLLINGER", "ADAPTIVE_SUPERTREND", "ADAPTIVE_HMA_72S",
  "ILLIQ_168", "ROLL_EDGE_72", "CV_REGIME_168", "CUSTOM",
] as const;
export type IndicatorKey = (typeof INDICATOR_KEYS)[number];

export const INDICATOR_PANES = ["main", "sub1", "sub2", "sub3"] as const;

export const DrawingPointSchema = z.object({
  time: z.number().int().positive(),
  price: z.number().positive(),
});

export const DrawingStyleSchema = z.object({
  color: z.string().default("#4da3ff"),
  width: z.number().int().min(1).max(12).default(2),
  dash: z.enum(["solid", "dash", "dot"]).default("solid"),
  fill: z.string().default("transparent"),
  label: z.string().default(""),
});

export const DrawingSchema = z.object({
  id: z.string().regex(/^[A-Za-z0-9._:-]{1,64}$/),
  type: z.enum(DRAWING_TYPES),
  points: z.array(DrawingPointSchema),
  style: DrawingStyleSchema,
  locked: z.boolean().default(false),
  visible: z.boolean().default(true),
  symbol: z.string(),
  timeframe: z.string(),
});
export type Drawing = z.infer<typeof DrawingSchema>;

export const IndicatorSchema = z.object({
  id: z.string().default(""),
  key: z.enum(INDICATOR_KEYS),
  enabled: z.boolean().default(true),
  source: z.string().default("close"),
  params: z.record(z.string(), z.unknown()).default({}),
  style: z.object({ color: z.string().default("#f7c948"), width: z.number().int().min(1).max(12).default(2) }).default({ color: "#f7c948", width: 2 }),
  pane: z.enum(INDICATOR_PANES).default("main"),
  custom_formula: z.string().default(""),
});
export type IndicatorConfig = z.infer<typeof IndicatorSchema>;

export const ViewportSchema = z
  .object({
    time_range: z.object({ from: z.number(), to: z.number() }).partial().default({}),
    price_range: z.object({ min: z.number(), max: z.number() }).partial().default({}),
    crosshair: z.boolean().default(true),
    active_tool: z.string().default("select"),
    show_volume: z.boolean().default(true),
  })
  .partial();
export type LayoutViewport = z.infer<typeof ViewportSchema>;

export const ChartLayoutSchema = z
  .object({
    chart: z.string().optional(),
    symbol: z.string().optional(),
    timeframe: z.string().optional(),
    layout_name: z.string().optional(),
    drawings: z.array(z.unknown()).default([]),
    indicators: z.array(z.unknown()).default([]),
    viewport: z.record(z.string(), z.unknown()).default({}),
    autosave_rev: z.number().default(0),
    updated_at: z.number().default(0),
  })
  .passthrough();
export type ChartLayoutRow = z.infer<typeof ChartLayoutSchema>;

export const LayoutCapabilitiesSchema = z
  .object({
    can_read: z.boolean().default(false),
    can_write: z.boolean().default(false),
    storage_scope: z.string().default("none"),
    requires_api_key: z.boolean().default(false),
    message: z.string().default(""),
  })
  .passthrough();
export type LayoutCapabilities = z.infer<typeof LayoutCapabilitiesSchema>;

export const GetLayoutResponseSchema = z.object({ layout: ChartLayoutSchema.nullable().default(null) }).passthrough();
export const UpsertResponseSchema = z
  .object({
    success: z.boolean().default(true),
    autosave_rev: z.number().default(0),
    updated_at: z.number().default(0),
  })
  .passthrough();

export interface LayoutKey {
  symbol: string;
  timeframe: string;
  layoutName?: string;
}

export interface LayoutDraft {
  drawings: Drawing[];
  indicators: IndicatorConfig[];
  viewport: LayoutViewport;
  autosaveRev: number;
}
