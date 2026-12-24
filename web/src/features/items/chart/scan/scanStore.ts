"use client";

import { useSyncExternalStore } from "react";

import type { FiredAlert, PriceAlert } from "./alerts";
import type { HistEntry } from "./history";
import { HISTORY_CAP } from "./history";

/**
 * Tiny localStorage-backed stores (scan history, armed alerts) that components can subscribe to.
 * Snapshots are cached per raw string so useSyncExternalStore sees a stable reference until something changes.
 */
function makeStore<T>(key: string, empty: T, validate: (raw: unknown) => T) {
  const listeners = new Set<() => void>();
  let cachedRaw: string | null | undefined;
  let cached: T = empty;

  const read = (): T => {
    let raw: string | null = null;
    try {
      raw = window.localStorage.getItem(key);
    } catch {
      raw = null;
    }
    if (raw !== cachedRaw) {
      cachedRaw = raw;
      try {
        cached = raw ? validate(JSON.parse(raw)) : empty;
      } catch {
        cached = empty;
      }
    }
    return cached;
  };

  const write = (value: T) => {
    const raw = JSON.stringify(value);
    try {
      window.localStorage.setItem(key, raw);
    } catch {
      /* storage unavailable: keep it for this session only */
    }
    cachedRaw = raw;
    cached = value;
    listeners.forEach((l) => l());
  };

  const subscribe = (listener: () => void) => {
    listeners.add(listener);
    const onStorage = (e: StorageEvent) => {
      if (e.key === key || e.key === null) listener();
    };
    window.addEventListener("storage", onStorage);
    return () => {
      listeners.delete(listener);
      window.removeEventListener("storage", onStorage);
    };
  };

  return { read, write, subscribe, empty };
}

const isObj = (v: unknown): v is Record<string, unknown> => Boolean(v) && typeof v === "object";

const historyStore = makeStore<HistEntry[]>("ryurex.itemChart.scanHistory", [], (raw) =>
  Array.isArray(raw)
    ? raw.filter((h): h is HistEntry => isObj(h) && typeof h.kind === "string" && typeof h.ctxKey === "string" && Number.isFinite(Number(h.entry)) && typeof h.status === "string").slice(-HISTORY_CAP)
    : [],
);
export const readHistory = historyStore.read;
export const writeHistory = historyStore.write;
export const useHistory = () => useSyncExternalStore(historyStore.subscribe, historyStore.read, () => historyStore.empty);

const alertStore = makeStore<PriceAlert[]>("ryurex.itemChart.priceAlerts", [], (raw) =>
  Array.isArray(raw) ? raw.filter((a): a is PriceAlert => isObj(a) && typeof a.symbol === "string" && Number(a.price) > 0 && (a.side === "above" || a.side === "below")) : [],
);
export const readAlerts = alertStore.read;
export const writeAlerts = alertStore.write;
export const useAlerts = () => useSyncExternalStore(alertStore.subscribe, alertStore.read, () => alertStore.empty);

/** Alerts that fired and have not been dismissed (session only). */
const firedListeners = new Set<() => void>();
let firedAlerts: FiredAlert[] = [];
const noFired: FiredAlert[] = [];
export const readFired = () => firedAlerts;
export const pushFired = (items: FiredAlert[]) => {
  if (!items.length) return;
  firedAlerts = [...items, ...firedAlerts].slice(0, 20);
  firedListeners.forEach((l) => l());
};
export const dismissFired = (id?: string) => {
  firedAlerts = id ? firedAlerts.filter((f) => f.id !== id) : [];
  firedListeners.forEach((l) => l());
};
export const useFired = () =>
  useSyncExternalStore(
    (l) => {
      firedListeners.add(l);
      return () => {
        firedListeners.delete(l);
      };
    },
    readFired,
    () => noFired,
  );
