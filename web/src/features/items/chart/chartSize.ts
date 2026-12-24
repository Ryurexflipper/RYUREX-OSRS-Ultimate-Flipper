"use client";

import { useCallback, useSyncExternalStore } from "react";

/**
 * How tall the price chart is. The page used to fix it at 340-460 px; now it opens large (about 78% of the window)
 * and the user can drag it taller or shorter, like the indicator panes. A chosen size is kept in localStorage.
 */
export const MIN_CHART_HEIGHT = 320;
export const MAX_CHART_HEIGHT = 1600;
/** Size of the keyboard and button steps. */
export const CHART_HEIGHT_STEP = 80;

const KEY = "ryurex.itemChart.height";
const SERVER_VIEWPORT = 900;
const listeners = new Set<() => void>();
let cachedRaw: string | null | undefined;
let cachedValue: number | null = null;

export function clampChartHeight(value: number): number {
  if (!Number.isFinite(value)) return MIN_CHART_HEIGHT;
  return Math.min(MAX_CHART_HEIGHT, Math.max(MIN_CHART_HEIGHT, Math.round(value)));
}

/** Where the chart starts when the user has not chosen a size: most of the window, never tiny, never absurd. */
export function defaultChartHeight(viewportHeight: number): number {
  return Math.min(1000, Math.max(560, Math.round(viewportHeight * 0.78)));
}

/** A size that fills the window below the page header, for the "Fit screen" button. */
export function fitChartHeight(viewportHeight: number): number {
  return clampChartHeight(viewportHeight - 200);
}

export function parseChartHeight(raw: string | null): number | null {
  if (raw == null || raw === "") return null;
  const n = Number(raw);
  return Number.isFinite(n) && n > 0 ? clampChartHeight(n) : null;
}

function readStored(): number | null {
  if (typeof window === "undefined") return null;
  let raw: string | null = null;
  try {
    raw = window.localStorage.getItem(KEY);
  } catch {
    // Storage blocked (private mode): the chart still resizes, it just does not remember.
  }
  if (raw !== cachedRaw) {
    cachedRaw = raw;
    cachedValue = parseChartHeight(raw);
  }
  return cachedValue;
}

function writeStored(value: number | null) {
  const raw = value == null ? null : String(clampChartHeight(value));
  try {
    if (raw == null) window.localStorage.removeItem(KEY);
    else window.localStorage.setItem(KEY, raw);
  } catch {
    // see readStored
  }
  cachedRaw = raw;
  cachedValue = raw == null ? null : Number(raw);
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  const onStorage = (event: StorageEvent) => {
    if (event.key === KEY) listener();
  };
  window.addEventListener("storage", onStorage);
  window.addEventListener("resize", listener);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", onStorage);
    window.removeEventListener("resize", listener);
  };
}

const getViewport = () => (typeof window === "undefined" ? SERVER_VIEWPORT : window.innerHeight || SERVER_VIEWPORT);

export interface ChartSize {
  /** Current base height in px (the price pane; indicator panes add their own on top). */
  height: number;
  /** True when the user picked a size; false while it follows the window. */
  custom: boolean;
  setHeight: (px: number) => void;
  /** Back to following the window size. */
  reset: () => void;
  /** Make it fill the window. */
  fit: () => void;
  viewportHeight: number;
}

export function useChartSize(): ChartSize {
  const stored = useSyncExternalStore(subscribe, readStored, () => null);
  const viewportHeight = useSyncExternalStore(subscribe, getViewport, () => SERVER_VIEWPORT);
  const setHeight = useCallback((px: number) => writeStored(clampChartHeight(px)), []);
  const reset = useCallback(() => writeStored(null), []);
  const fit = useCallback(() => writeStored(fitChartHeight(getViewport())), []);
  return {
    height: stored ?? defaultChartHeight(viewportHeight),
    custom: stored != null,
    setHeight,
    reset,
    fit,
    viewportHeight,
  };
}
