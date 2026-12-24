import type { IndicatorConfig } from "@/lib/schemas/chartLayouts";

/** Indicators the item chart can show. SPREAD / NET_MARGIN have no backend key and persist as CUSTOM formulas. */
export type OverlayKey = "SMA" | "EMA" | "BOLLINGER" | "VWAP" | "RSI" | "SPREAD" | "NET_MARGIN" | "SR";

export interface OverlayDef {
  key: OverlayKey;
  label: string;
  hint: string;
  defaultPeriod: number | null;
  color: string;
  pane: "main" | "sub";
}

export const OVERLAYS: OverlayDef[] = [
  { key: "SMA", label: "SMA", hint: "Simple moving average of the mid price", defaultPeriod: 20, color: "#c084fc", pane: "main" },
  { key: "EMA", label: "EMA", hint: "Exponential moving average", defaultPeriod: 20, color: "#22d3ee", pane: "main" },
  { key: "BOLLINGER", label: "Bollinger", hint: "Mean-reversion bands (period, 2 sd)", defaultPeriod: 20, color: "#f472b6", pane: "main" },
  { key: "VWAP", label: "VWAP", hint: "Volume-weighted average price (bars)", defaultPeriod: 48, color: "#a3e635", pane: "main" },
  { key: "SR", label: "Support / resistance", hint: "Zones where price repeatedly turned (pivot window in bars)", defaultPeriod: 6, color: "#94a3b8", pane: "main" },
  { key: "RSI", label: "RSI", hint: "Relative strength (own pane)", defaultPeriod: 14, color: "#facc15", pane: "sub" },
  { key: "SPREAD", label: "Spread %", hint: "(sell - buy) / buy, before tax (own pane)", defaultPeriod: null, color: "#38bdf8", pane: "sub" },
  { key: "NET_MARGIN", label: "Net margin", hint: "Profit per item after 2% GE tax (own pane)", defaultPeriod: null, color: "#4ade80", pane: "sub" },
];

export const OVERLAY_BY_KEY = new Map(OVERLAYS.map((o) => [o.key, o]));

type CustomKey = "SPREAD" | "NET_MARGIN" | "SR";
const CUSTOM_FORMULAS: Record<CustomKey, string> = {
  SPREAD: "spread_pct",
  NET_MARGIN: "net_margin",
  SR: "sr_zones",
};
const CUSTOM_BY_FORMULA = new Map<string, CustomKey>(Object.entries(CUSTOM_FORMULAS).map(([k, v]) => [v, k as CustomKey]));

export interface ActiveOverlay {
  key: OverlayKey;
  period: number | null;
}

export function toConfig(active: ActiveOverlay): IndicatorConfig {
  const def = OVERLAY_BY_KEY.get(active.key)!;
  const custom = active.key in CUSTOM_FORMULAS;
  return {
    id: `ind-${active.key.toLowerCase()}`,
    key: (custom ? "CUSTOM" : active.key) as IndicatorConfig["key"],
    enabled: true,
    source: "close",
    params: active.period ? { period: active.period } : {},
    style: { color: def.color, width: 2 },
    pane: def.pane === "main" ? "main" : "sub1",
    custom_formula: custom ? CUSTOM_FORMULAS[active.key as CustomKey] : "",
  };
}

export function fromConfig(config: IndicatorConfig): ActiveOverlay | null {
  if (!config.enabled) return null;
  let key: OverlayKey | null = null;
  if (config.key === "CUSTOM") {
    key = CUSTOM_BY_FORMULA.get(config.custom_formula) ?? null;
  } else if (OVERLAY_BY_KEY.has(config.key as OverlayKey)) {
    key = config.key as OverlayKey;
  }
  if (!key) return null;
  const def = OVERLAY_BY_KEY.get(key)!;
  const raw = Number((config.params as { period?: unknown }).period);
  const period = def.defaultPeriod === null ? null : Number.isFinite(raw) && raw >= 2 && raw <= 500 ? Math.round(raw) : def.defaultPeriod;
  return { key, period };
}

/**
 * Configs we don't understand (e.g. legacy-GUI indicators like ILLIQ_168) are kept
 * untouched so saving from the website never deletes them.
 */
export function mergeConfigs(existing: IndicatorConfig[], active: ActiveOverlay[]): IndicatorConfig[] {
  const foreign = existing.filter((c) => fromConfig(c) === null && !isManagedDisabled(c));
  return [...foreign, ...active.map(toConfig)];
}

function isManagedDisabled(config: IndicatorConfig): boolean {
  // A disabled config of a key we manage is dropped (it was toggled off in the menu).
  if (config.enabled) return false;
  if (config.key === "CUSTOM") return CUSTOM_BY_FORMULA.has(config.custom_formula);
  return OVERLAY_BY_KEY.has(config.key as OverlayKey);
}
