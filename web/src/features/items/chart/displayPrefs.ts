"use client";

import { useCallback, useSyncExternalStore } from "react";

/** What the item chart draws besides candles/lines. Global (all items, all timeframes), kept in localStorage. */
export interface DisplayPrefs {
  buyLine: boolean;
  sellLine: boolean;
  midLine: boolean;
  adaptiveST: boolean;
  trendLines: boolean;
  donchian: boolean;
  gameUpdates: boolean;
  bestPrices: boolean;
}

export const DEFAULT_DISPLAY: DisplayPrefs = {
  buyLine: true,
  sellLine: true,
  midLine: true,
  adaptiveST: false,
  trendLines: false,
  donchian: false,
  gameUpdates: true,
  bestPrices: true,
};

/** Game updates are switched in Chart Settings, not in the Indicators menu (see the item page). */
export const DISPLAY_LABELS: Array<{ key: keyof DisplayPrefs; label: string; hint: string }> = [
  { key: "buyLine", label: "Buy line", hint: "Average buy (instant-sell) price per candle" },
  { key: "sellLine", label: "Sell line", hint: "Average sell (instant-buy) price per candle" },
  { key: "midLine", label: "Mid line", hint: "Midpoint of the buy and sell averages" },
  { key: "adaptiveST", label: "Adaptive supertrend", hint: "ATR-band trend follower with volatility clustering" },
  { key: "trendLines", label: "Trend lines", hint: "Linear regression of buy and sell over the whole window" },
  { key: "donchian", label: "Donchian channels", hint: "Highest sell / lowest buy of the last 20 candles" },
  { key: "bestPrices", label: "Lowest buy / highest sell lines", hint: "Dashed lines at the cheapest buy and the best sell price in the loaded window" },
];

const KEY = "ryurex.itemChart.display";
const listeners = new Set<() => void>();

let cachedRaw: string | null | undefined;
let cachedValue: DisplayPrefs = DEFAULT_DISPLAY;

export function parseDisplay(raw: string | null): DisplayPrefs {
  if (!raw) return DEFAULT_DISPLAY;
  try {
    const parsed = JSON.parse(raw) as Partial<Record<keyof DisplayPrefs, unknown>>;
    const out = { ...DEFAULT_DISPLAY };
    for (const k of Object.keys(DEFAULT_DISPLAY) as Array<keyof DisplayPrefs>) {
      if (typeof parsed[k] === "boolean") out[k] = parsed[k] as boolean;
    }
    return out;
  } catch {
    return DEFAULT_DISPLAY;
  }
}

function read(): DisplayPrefs {
  let raw: string | null = null;
  try {
    raw = window.localStorage.getItem(KEY);
  } catch {
    raw = null;
  }
  // useSyncExternalStore needs a referentially stable snapshot while nothing changed.
  if (raw !== cachedRaw) {
    cachedRaw = raw;
    cachedValue = parseDisplay(raw);
  }
  return cachedValue;
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  const onStorage = (event: StorageEvent) => {
    if (event.key === KEY || event.key === null) listener();
  };
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", onStorage);
  };
}

export function writeDisplay(next: DisplayPrefs): void {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    /* storage unavailable: keep the in-memory value for this session */
    cachedRaw = JSON.stringify(next);
    cachedValue = next;
  }
  listeners.forEach((l) => l());
}

/** Reactive display preferences; the server render (and first client render) always uses the defaults. */
export function useDisplayPrefs(): [DisplayPrefs, (patch: Partial<DisplayPrefs>) => void] {
  const prefs = useSyncExternalStore(subscribe, read, () => DEFAULT_DISPLAY);
  const update = useCallback((patch: Partial<DisplayPrefs>) => writeDisplay({ ...read(), ...patch }), []);
  return [prefs, update];
}
