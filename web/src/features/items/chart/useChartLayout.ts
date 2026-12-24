"use client";

import { useCallback, useEffect, useRef, useState, type Dispatch } from "react";

import {
  LayoutConflictError,
  getLayout,
  getLayoutCapabilities,
  saveLayout,
  type LoadedLayout,
} from "@/lib/api/chartLayouts";
import { DrawingSchema, type Drawing, type IndicatorConfig, type LayoutViewport } from "@/lib/schemas/chartLayouts";
import type { DrawingAction } from "./drawings/model";

export type LayoutStatus = "idle" | "saving" | "saved" | "local" | "conflict";

export const AUTOSAVE_DELAY_MS = 900;

/** Order-independent content comparison, so rebuilding an equal list never looks like an edit. */
export function sameIndicators(a: IndicatorConfig[] | null, b: IndicatorConfig[] | null): boolean {
  if (a === b) return true;
  if (!a || !b || a.length !== b.length) return false;
  const norm = (list: IndicatorConfig[]) => JSON.stringify([...list].sort((x, y) => `${x.id}${x.key}${x.custom_formula}`.localeCompare(`${y.id}${y.key}${y.custom_formula}`)));
  return norm(a) === norm(b);
}
const localKey = (symbol: string, timeframe: string, layoutName = "default") =>
  layoutName === "default" ? `ryurex.itemChart.layout.${symbol}.${timeframe}` : `ryurex.itemChart.layout.${symbol}.${timeframe}.${layoutName}`;

function readLocal(symbol: string, timeframe: string, layoutName?: string): Drawing[] | null {
  try {
    const raw = window.localStorage.getItem(localKey(symbol, timeframe, layoutName));
    if (!raw) return null;
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return null;
    const out: Drawing[] = [];
    for (const item of parsed) {
      const result = DrawingSchema.safeParse(item);
      if (result.success) out.push(result.data);
    }
    return out;
  } catch {
    return null;
  }
}

function writeLocal(symbol: string, timeframe: string, drawings: Drawing[], layoutName?: string): void {
  try {
    window.localStorage.setItem(localKey(symbol, timeframe, layoutName), JSON.stringify(drawings));
  } catch {
    /* storage unavailable or full */
  }
}

/**
 * Loads the saved drawing layout for (item, timeframe), autosaves edits after a
 * short pause, falls back to localStorage when the backend can't store layouts,
 * and surfaces edit conflicts (another tab/device saved a newer revision).
 * Inert when `scope` is undefined.
 */
export function useChartLayout({
  scope,
  items,
  dispatch,
  indicators,
  onIndicators,
}: {
  scope?: { symbol: string; timeframe: string; layoutName?: string };
  items: Drawing[];
  dispatch: Dispatch<DrawingAction>;
  /** Persisted indicator configs (saved alongside the drawings). */
  indicators: IndicatorConfig[];
  /** Called with the indicator configs stored on the server when a layout is loaded/adopted. */
  onIndicators: (next: IndicatorConfig[]) => void;
}) {
  const symbol = scope?.symbol;
  const timeframe = scope?.timeframe;
  const layoutName = scope?.layoutName ?? "default";
  const key = symbol && timeframe ? `${symbol}|${timeframe}|${layoutName}` : null;

  const [status, setStatus] = useState<LayoutStatus>("idle");
  const [serverCopy, setServerCopy] = useState<LoadedLayout | null>(null);

  const revRef = useRef(0);
  const readyKeyRef = useRef<string | null>(null);
  const savedItemsRef = useRef<Drawing[] | null>(null);
  const canWriteRef = useRef(true);
  const conflictRef = useRef(false);
  const savedIndicatorsRef = useRef<IndicatorConfig[] | null>(null);
  const indicatorsRef = useRef<IndicatorConfig[]>(indicators);
  const onIndicatorsRef = useRef(onIndicators);
  const viewportRef = useRef<LayoutViewport>({});
  const itemsRef = useRef(items);
  useEffect(() => {
    itemsRef.current = items;
    indicatorsRef.current = indicators;
    onIndicatorsRef.current = onIndicators;
  });

  // Load on item / timeframe change.
  useEffect(() => {
    if (!symbol || !timeframe) return undefined;
    let cancelled = false;
    readyKeyRef.current = null;
    conflictRef.current = false;
    (async () => {
      let loaded: Drawing[] | null = null;
      let canWrite = false;
      let loadedIndicators: IndicatorConfig[] = [];
      revRef.current = 0;
      viewportRef.current = {};
      try {
        const caps = await getLayoutCapabilities();
        canWrite = caps.can_write;
        if (caps.can_read) {
          const layout = await getLayout({ symbol, timeframe, layoutName });
          if (layout) {
            loaded = layout.drawings;
            revRef.current = layout.autosaveRev;
            loadedIndicators = layout.indicators;
            viewportRef.current = layout.viewport;
          }
        }
      } catch {
        canWrite = false;
      }
      if (cancelled) return;
      if (!loaded) loaded = readLocal(symbol, timeframe, layoutName) ?? [];
      canWriteRef.current = canWrite;
      savedItemsRef.current = loaded;
      savedIndicatorsRef.current = loadedIndicators;
      readyKeyRef.current = `${symbol}|${timeframe}|${layoutName}`;
      setServerCopy(null);
      dispatch({ type: "load", items: loaded });
      onIndicatorsRef.current(loadedIndicators);
      setStatus(canWrite ? "saved" : "local");
    })();
    return () => {
      cancelled = true;
    };
  }, [symbol, timeframe, layoutName, dispatch]);

  const persist = useCallback(
    async (toSave: Drawing[], toSaveIndicators: IndicatorConfig[], sym: string, tf: string, name: string) => {
      setStatus("saving");
      if (!canWriteRef.current) {
        writeLocal(sym, tf, toSave, name);
        savedItemsRef.current = toSave;
        savedIndicatorsRef.current = toSaveIndicators;
        setStatus("local");
        return;
      }
      try {
        revRef.current += 1;
        await saveLayout(
          { symbol: sym, timeframe: tf, layoutName: name },
          { drawings: toSave, indicators: toSaveIndicators, viewport: viewportRef.current, autosaveRev: revRef.current },
        );
        savedItemsRef.current = toSave;
        savedIndicatorsRef.current = toSaveIndicators;
        setStatus("saved");
      } catch (error) {
        if (error instanceof LayoutConflictError) {
          conflictRef.current = true;
          setServerCopy(error.serverLayout);
          setStatus("conflict");
        } else {
          writeLocal(sym, tf, toSave, name);
          savedItemsRef.current = toSave;
          savedIndicatorsRef.current = toSaveIndicators;
          setStatus("local");
        }
      }
    },
    [],
  );

  // Debounced autosave.
  useEffect(() => {
    if (!key || !symbol || !timeframe) return undefined;
    if (readyKeyRef.current !== key || conflictRef.current) return undefined;
    if (items === savedItemsRef.current && sameIndicators(indicators, savedIndicatorsRef.current)) return undefined;
    const timer = setTimeout(() => {
      void persist(items, indicators, symbol, timeframe, layoutName);
    }, AUTOSAVE_DELAY_MS);
    return () => clearTimeout(timer);
  }, [items, indicators, key, symbol, timeframe, layoutName, persist]);

  /** Drop local edits and adopt the copy someone else saved. */
  const reload = useCallback(() => {
    if (!serverCopy) return;
    conflictRef.current = false;
    revRef.current = serverCopy.autosaveRev;
    viewportRef.current = serverCopy.viewport;
    savedItemsRef.current = serverCopy.drawings;
    savedIndicatorsRef.current = serverCopy.indicators;
    dispatch({ type: "load", items: serverCopy.drawings });
    onIndicatorsRef.current(serverCopy.indicators);
    setServerCopy(null);
    setStatus("saved");
  }, [serverCopy, dispatch]);

  /** Keep local edits and overwrite the server copy (resave one revision ahead of it). */
  const overwrite = useCallback(() => {
    if (!symbol || !timeframe) return;
    conflictRef.current = false;
    revRef.current = (serverCopy?.autosaveRev ?? revRef.current) ;
    setServerCopy(null);
    void persist(itemsRef.current, indicatorsRef.current, symbol, timeframe, layoutName);
  }, [serverCopy, symbol, timeframe, layoutName, persist]);

  return { status, conflict: status === "conflict", reload, overwrite };
}
