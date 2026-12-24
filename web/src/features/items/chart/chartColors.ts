"use client";

import { useCallback, useSyncExternalStore } from "react";

/** Every colour the item chart uses for a line, band or histogram. Global, kept in localStorage. */
export interface ChartColors {
  buy: string;
  sell: string;
  live: string;
  sma: string;
  ema: string;
  bollinger: string;
  vwap: string;
  rsi: string;
  spread: string;
  netUp: string;
  netDown: string;
  support: string;
  resistance: string;
  donchianUpper: string;
  donchianLower: string;
  supertrendUp: string;
  supertrendDown: string;
}

export const DEFAULT_COLORS: ChartColors = {
  buy: "#62b0ff",
  sell: "#f7c948",
  live: "#9ad67a",
  sma: "#c084fc",
  ema: "#22d3ee",
  bollinger: "#f472b6",
  vwap: "#a3e635",
  rsi: "#facc15",
  spread: "#38bdf8",
  netUp: "#4ade80",
  netDown: "#ff4d5f",
  support: "#00d68f",
  resistance: "#ff4d5f",
  donchianUpper: "#8e9bff",
  donchianLower: "#ff9f6e",
  supertrendUp: "#00ffbb",
  supertrendDown: "#ff4d5f",
};

export const COLOR_GROUPS: Array<{ title: string; items: Array<{ key: keyof ChartColors; label: string }> }> = [
  {
    title: "Prices",
    items: [
      { key: "buy", label: "Buy line / buy volume" },
      { key: "sell", label: "Sell line / sell volume" },
      { key: "live", label: "Live price line" },
    ],
  },
  {
    title: "Indicators",
    items: [
      { key: "sma", label: "SMA" },
      { key: "ema", label: "EMA" },
      { key: "bollinger", label: "Bollinger Bands" },
      { key: "vwap", label: "VWAP" },
      { key: "rsi", label: "RSI" },
      { key: "spread", label: "Spread %" },
      { key: "netUp", label: "Net margin (profit)" },
      { key: "netDown", label: "Net margin (loss)" },
      { key: "support", label: "Support lines" },
      { key: "resistance", label: "Resistance lines" },
    ],
  },
  {
    title: "Chart elements",
    items: [
      { key: "donchianUpper", label: "Donchian upper" },
      { key: "donchianLower", label: "Donchian lower" },
      { key: "supertrendUp", label: "Adaptive supertrend (up)" },
      { key: "supertrendDown", label: "Adaptive supertrend (down)" },
    ],
  },
];

const KEY = "ryurex.itemChart.colors";
const HEX = /^#[0-9a-fA-F]{6}$/;
const listeners = new Set<() => void>();
let cachedRaw: string | null | undefined;
let cachedValue: ChartColors = DEFAULT_COLORS;

export function parseColors(raw: string | null): ChartColors {
  if (!raw) return DEFAULT_COLORS;
  try {
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    const out = { ...DEFAULT_COLORS };
    for (const k of Object.keys(DEFAULT_COLORS) as Array<keyof ChartColors>) {
      const v = parsed[k];
      if (typeof v === "string" && HEX.test(v)) out[k] = v.toLowerCase();
    }
    return out;
  } catch {
    return DEFAULT_COLORS;
  }
}

function read(): ChartColors {
  let raw: string | null = null;
  try {
    raw = window.localStorage.getItem(KEY);
  } catch {
    raw = null;
  }
  if (raw !== cachedRaw) {
    cachedRaw = raw;
    cachedValue = parseColors(raw);
  }
  return cachedValue;
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  const onStorage = (e: StorageEvent) => {
    if (e.key === KEY || e.key === null) listener();
  };
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", onStorage);
  };
}

export function writeColors(next: ChartColors): void {
  const raw = JSON.stringify(next);
  try {
    window.localStorage.setItem(KEY, raw);
  } catch {
    /* storage unavailable: keep for this session */
  }
  cachedRaw = raw;
  cachedValue = next;
  listeners.forEach((l) => l());
}

/** Reactive chart colours; server render and first client render use the defaults. */
export function useChartColors(): [ChartColors, (patch: Partial<ChartColors>) => void, () => void] {
  const colors = useSyncExternalStore(subscribe, read, () => DEFAULT_COLORS);
  const update = useCallback((patch: Partial<ChartColors>) => writeColors({ ...read(), ...patch }), []);
  const reset = useCallback(() => writeColors(DEFAULT_COLORS), []);
  return [colors, update, reset];
}
