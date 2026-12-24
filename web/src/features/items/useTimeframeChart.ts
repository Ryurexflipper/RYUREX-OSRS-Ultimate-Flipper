"use client";

import { useItemChart } from "@/features/items/useItemChart";
import { effectiveTf, type TfDef } from "@/features/items/chart/timeframes";

/**
 * Chart data for a timeframe. Tries the timeframe's own source and, when that returns no
 * usable series and the timeframe has a fallback (1m -> 5m), switches to the fallback source.
 */
export function useTimeframeChart({ itemId, itemName, tf }: { itemId: number; itemName: string; tf: TfDef }) {
  const primary = useItemChart({ itemId, itemName, timeframe: tf.apiKey });
  const primaryEmpty = primary.isSuccess && (primary.data?.item_series?.length ?? 0) < 2;
  const usedFallback = Boolean(tf.fallbackApiKey) && primaryEmpty;
  // itemId 0 keeps the fallback query disabled until it is needed.
  const fallback = useItemChart({ itemId: usedFallback ? itemId : 0, itemName, timeframe: tf.fallbackApiKey ?? tf.apiKey });
  return { query: usedFallback ? fallback : primary, tf: effectiveTf(tf, usedFallback), usedFallback };
}
