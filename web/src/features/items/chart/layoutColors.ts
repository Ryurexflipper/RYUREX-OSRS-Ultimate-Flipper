"use client";

import { useSyncExternalStore } from "react";

import type { IndicatorConfig } from "@/lib/schemas/chartLayouts";
import { DEFAULT_COLORS, type ChartColors } from "./chartColors";

/**
 * Per-chart colour overrides. They live in the saved layout of one item + timeframe, riding on the
 * layout's existing `indicators` list as CUSTOM entries named `color_<key>` (the backend already stores
 * and validates those, so no backend change was needed). Anything not overridden falls back to the
 * global colours.
 */
export type ColorOverrides = Partial<ChartColors>;

const PREFIX = "color_";
const HEX = /^#[0-9a-fA-F]{6}$/;
const KEYS = Object.keys(DEFAULT_COLORS) as Array<keyof ChartColors>;

export const colorConfigId = (key: keyof ChartColors) => `col-${key}`;

/** Separate colour entries from the real indicators of a loaded layout. */
export function splitColorOverrides(list: IndicatorConfig[]): { rest: IndicatorConfig[]; overrides: ColorOverrides } {
  const rest: IndicatorConfig[] = [];
  const overrides: ColorOverrides = {};
  for (const c of list) {
    const formula = c.custom_formula ?? "";
    if (c.key === "CUSTOM" && formula.startsWith(PREFIX)) {
      const k = formula.slice(PREFIX.length) as keyof ChartColors;
      if (KEYS.includes(k) && HEX.test(c.style.color)) overrides[k] = c.style.color.toLowerCase();
      continue; // never kept as an indicator, even when it is malformed
    }
    rest.push(c);
  }
  return { rest, overrides };
}

/** Real indicators first, then the colour entries in a fixed order so equal overrides always serialise equally. */
export function mergeColorOverrides(rest: IndicatorConfig[], overrides: ColorOverrides): IndicatorConfig[] {
  const colorConfigs: IndicatorConfig[] = KEYS.filter((k) => typeof overrides[k] === "string" && HEX.test(overrides[k] as string)).map((k) => ({
    id: colorConfigId(k),
    key: "CUSTOM",
    enabled: true,
    source: "close",
    params: {},
    style: { color: (overrides[k] as string).toLowerCase(), width: 1 },
    pane: "main",
    custom_formula: `${PREFIX}${k}`,
  }));
  return colorConfigs.length ? [...rest, ...colorConfigs] : rest;
}

// ------------------------------------------------------------------ store

interface State {
  /** `${symbol}|${layout timeframe}|${layout name}` the overrides belong to. */
  key: string | null;
  overrides: ColorOverrides;
}

const EMPTY: State = { key: null, overrides: {} };
let state: State = EMPTY;
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());

const sameOverrides = (a: ColorOverrides, b: ColorOverrides) => KEYS.every((k) => a[k] === b[k]);

/** Called by the chart when a layout loads (or changes): makes its overrides the active ones. */
export function setActiveLayoutColors(key: string | null, overrides: ColorOverrides): void {
  if (state.key === key && sameOverrides(state.overrides, overrides)) return;
  state = { key, overrides };
  emit();
}

/** Called by Chart Settings. Ignored if the chart for `key` is not the one currently loaded. */
export function patchLayoutColors(key: string, patch: ColorOverrides): void {
  if (state.key !== key) return;
  const next: ColorOverrides = { ...state.overrides };
  for (const k of KEYS) {
    if (!(k in patch)) continue;
    const v = patch[k];
    if (typeof v === "string" && HEX.test(v)) next[k] = v.toLowerCase();
    else delete next[k];
  }
  state = { key, overrides: next };
  emit();
}

export function clearLayoutColors(key: string): void {
  if (state.key !== key || !Object.keys(state.overrides).length) return;
  state = { key, overrides: {} };
  emit();
}

export const readLayoutColors = () => state;

const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => {
    listeners.delete(l);
  };
};

export const useLayoutColors = () => useSyncExternalStore(subscribe, readLayoutColors, () => EMPTY);

/** Global colours with this chart's overrides on top (only when the overrides belong to this chart). */
export function effectiveColors(global: ChartColors, active: State, key: string | null): ChartColors {
  if (!key || active.key !== key || !Object.keys(active.overrides).length) return global;
  return { ...global, ...active.overrides };
}
