"use client";

import { useSyncExternalStore } from "react";

/** Header ticker scroll speed in pixels per second. Both strips use the same value so they always move together. */
export const TICKER_SPEED_STORAGE_KEY = "ryurex_ticker_speed";
export const TICKER_SPEED_MIN = 15;
export const TICKER_SPEED_MAX = 150;
export const TICKER_SPEED_DEFAULT = 45;

const CHANGE_EVENT = "ryurex-ticker-speed";

export function clampTickerSpeed(value: number): number {
  if (!Number.isFinite(value)) return TICKER_SPEED_DEFAULT;
  return Math.min(TICKER_SPEED_MAX, Math.max(TICKER_SPEED_MIN, Math.round(value)));
}

export function readTickerSpeed(): number {
  try {
    const stored = Number.parseInt(window.localStorage.getItem(TICKER_SPEED_STORAGE_KEY) ?? "", 10);
    return Number.isFinite(stored) ? clampTickerSpeed(stored) : TICKER_SPEED_DEFAULT;
  } catch {
    return TICKER_SPEED_DEFAULT;
  }
}

/** Saves the speed (when storage is available) and tells every mounted ticker to pick it up. */
export function writeTickerSpeed(value: number): number {
  const clamped = clampTickerSpeed(value);
  try {
    window.localStorage.setItem(TICKER_SPEED_STORAGE_KEY, String(clamped));
  } catch {
    // Non-fatal: the preference just will not persist.
  }
  window.dispatchEvent(new Event(CHANGE_EVENT));
  return clamped;
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener(CHANGE_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(CHANGE_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

/** Current ticker speed (px/s). Renders the default on the server, then the saved value after hydration. */
export function useTickerSpeed(): number {
  return useSyncExternalStore(subscribe, readTickerSpeed, () => TICKER_SPEED_DEFAULT);
}
