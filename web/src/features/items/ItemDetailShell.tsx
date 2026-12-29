"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ItemIconImg } from "@/components/shared/ItemIconImg";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { Activity, ArrowRight, BarChart3, Bell, Calculator, Clock3, ExternalLink, Search, Settings2, Shuffle, Star, XCircle } from "lucide-react";
import { Shell } from "@/components/layout/Shell";
import { itemHref } from "@/components/shared/ItemLink";
import { Skeleton } from "@/components/ui/skeleton";
import { COLOR_GROUPS, DEFAULT_COLORS, useChartColors } from "@/features/items/chart/chartColors";
import { pickWeightedItem } from "@/features/items/randomizer";
import { useDisplayPrefs } from "@/features/items/chart/displayPrefs";
import { clearLayoutColors, patchLayoutColors, useLayoutColors } from "@/features/items/chart/layoutColors";
import { ItemLwChart } from "@/features/items/chart/ItemLwChart";
import { DEFAULT_TF, TIMEFRAMES, applyTimeframe, tfDef, type TfId } from "@/features/items/chart/timeframes";
import { SimilarItemChart } from "@/features/items/SimilarItemChart";
import { priceSnapshot } from "@/features/items/priceSnapshot";
import { useTimeframeChart } from "@/features/items/useTimeframeChart";
import { useItemList } from "@/features/items/useItemList";
import { useLivePrices } from "@/features/live-prices/useLivePrices";
import { getBlocklist, getGameUpdates, getPnlSummary, manageBlocklist } from "@/lib/api/dashboard";
import {
  loadBrowserUserSyncState,
  loadRemoteAlertsState,
  loadRemoteFavoritesState,
  normalizeAlerts,
  saveBrowserUserSyncState,
  saveRemoteAlertsState,
  saveRemoteFavoritesState,
} from "@/features/shared/userSync";
import { isBond, resaleCost } from "@/lib/geTax";
import { cn } from "@/lib/utils/cn";
import { formatGP } from "@/lib/utils/format";
import { TradeQualityBlock } from "@/features/shared/TradeQualityBlock";

type GameUpdateEntry = {
  title: string;
  date: string;
};

function pickUniformName(names: string[]): string | null {
  const usable = names.filter((name) => name?.trim());
  return usable.length ? usable[Math.floor(Math.random() * usable.length)] : null;
}

function loadTaxInputs() {
  if (typeof window === "undefined") {
    return { buy: "", sell: "", qty: "1" };
  }

  const params = new URLSearchParams(window.location.search);
  const buy = String(params.get("buy") || "").replace(/[^\d]/g, "");
  const sell = String(params.get("sell") || "").replace(/[^\d]/g, "");
  const qty = String(params.get("qty") || "").replace(/[^\d]/g, "");

  return {
    buy,
    sell,
    qty: qty || "1",
  };
}

/** `?tf=` (RuneLite plugin deep link, /item/<name>?tf=1h|6h|24h|7d|30d) values (chart range) to the closest candle timeframe. Native timeframe ids also work. */
const TF_QUERY_MAP: Record<string, TfId> = {
  "1h": "1m",
  "6h": "5m",
  "24h": "15m",
  "7d": "1h",
  "30d": "4h",
  "1d": "1d",
  "1w": "1w",
  "1mo": "1mo",
};

export function ItemDetailShell({ initialName, initialTf }: { initialName: string; initialTf?: string }) {
  const [query, setQuery] = useState(initialName);
  const [showSearchResults, setShowSearchResults] = useState(false);
  const [timeframe, setTimeframe] = useState<TfId>(() => (initialTf ? TF_QUERY_MAP[initialTf.trim().toLowerCase()] : undefined) ?? DEFAULT_TF);
  const [display, setDisplay] = useDisplayPrefs();
  const [chartColors, setChartColors, resetChartColors] = useChartColors();
  const layoutColors = useLayoutColors();
  const [colorScope, setColorScope] = useState<"chart" | "all">("chart");
  const showUpdateMarkers = display.gameUpdates;
  const [timeMode, setTimeMode] = useState<"utc" | "local">("local");
  const [alertProfit, setAlertProfit] = useState("250000");
  const [alertMargin, setAlertMargin] = useState("1000");
  const [notifState, setNotifState] = useState("");
  const [showAlertPanel, setShowAlertPanel] = useState(false);
  const [showTaxPanel, setShowTaxPanel] = useState(false);
  const [showChartSettings, setShowChartSettings] = useState(false);
  const [taxBuyPrice, setTaxBuyPrice] = useState(() => loadTaxInputs().buy);
  const [taxSellPrice, setTaxSellPrice] = useState(() => loadTaxInputs().sell);
  const [taxQty, setTaxQty] = useState(() => loadTaxInputs().qty);
  const [trendModalOpen, setTrendModalOpen] = useState(false);
  const queryClient = useQueryClient();
  const lastItemAlertSatisfiedRef = useRef(false);

  const { data: itemList, isLoading: isItemListLoading } = useItemList();
  const { data: livePrices, isLoading: isLivePricesLoading } = useLivePrices();
  const { data: blocklistPayload } = useQuery({
    queryKey: ["blocklist"],
    queryFn: getBlocklist,
    staleTime: 30_000,
    refetchInterval: 60_000,
  });
  const { data: pnlSummary } = useQuery({
    queryKey: ["pnl-summary"],
    queryFn: getPnlSummary,
    staleTime: 30_000,
    refetchInterval: 60_000,
  });
  const { data: gameUpdatesPayload } = useQuery({
    queryKey: ["game-updates"],
    queryFn: getGameUpdates,
    staleTime: 5 * 60_000,
  });
  const { data: favorites = [], isFetched: favoritesHydrated } = useQuery<string[]>({
    queryKey: ["remote-favorites"],
    queryFn: loadRemoteFavoritesState,
    enabled: typeof window !== "undefined",
    staleTime: Number.POSITIVE_INFINITY,
    gcTime: Number.POSITIVE_INFINITY,
    // placeholderData, not initialData: initialData + a never-stale query is "fresh" from the start and never loads.
    placeholderData: [],
  });

  const normalizedName = initialName.trim().toLowerCase();
  const normalizedItemKey = normalizeItemKey(initialName);
  const blockedItems = (() => {
    const rows = Array.isArray(blocklistPayload?.rows) ? blocklistPayload.rows : [];
    const ids = new Set<number>();
    const names = new Set<string>();
    rows.forEach((row) => {
      const data = row as Record<string, unknown>;
      const id = Number(data.id || 0);
      const name = String(data.name || "").trim().toLowerCase();
      if (id > 0) {
        ids.add(id);
      }
      if (name) {
        names.add(name);
      }
    });
    return { ids, names };
  })();

  const visibleItemList = (itemList ?? []).filter((entry) => {
    const id = Number(entry.item_id || 0);
    const name = String(entry.name || "").trim().toLowerCase();
    return !blockedItems.ids.has(id) && !blockedItems.names.has(name);
  });

  const directoryItem = visibleItemList.find((entry) => {
    const entryName = String(entry.name || "").trim().toLowerCase();
    return entryName === normalizedName || normalizeItemKey(entry.name) === normalizedItemKey;
  });
  const marketRow = (livePrices ?? []).find((row) => {
    const rowName = String(row.itemName || "").trim().toLowerCase();
    return rowName === normalizedName || normalizeItemKey(row.itemName) === normalizedItemKey;
  });
  const resolvedItemId = directoryItem?.item_id ?? marketRow?.itemId ?? 0;
  const resolvedItemName = marketRow?.itemName ?? directoryItem?.name ?? initialName;
  const isBlockedItem = blockedItems.names.has(normalizedName) || (resolvedItemId > 0 && blockedItems.ids.has(resolvedItemId));

  const { query: chartQuery, tf: activeTf } = useTimeframeChart({
    itemId: resolvedItemId,
    itemName: resolvedItemName,
    tf: tfDef(timeframe),
  });

  // Same key the chart saves its layout under, so Chart Settings can edit THIS chart's colours.
  const chartLayoutKey = `${resolvedItemName}|${activeTf.layoutTimeframe}|${activeTf.layoutName}`;
  const chartColorsReady = layoutColors.key === chartLayoutKey;
  const rawSeries = chartQuery.data?.item_series;
  const chartPoints = useMemo(() => applyTimeframe(rawSeries ?? [], tfDef(timeframe)), [rawSeries, timeframe]);
  const chartSummary = chartQuery.data?.item_summary;
  const timeframeLabel = `${activeTf.candle} candles · ${activeTf.window}`;
  const suggestions = visibleItemList
    .filter((entry) => !query.trim() || entry.name.toLowerCase().includes(query.trim().toLowerCase()))
    .slice(0, 12);
  const normalizedSearchQuery = normalizeItemKey(query);
  const searchMatches = suggestions.filter((entry) => normalizeItemKey(entry.name).includes(normalizedSearchQuery));

  const currentPrice = marketRow?.instabuyPrice ?? chartSummary?.sell ?? 0;
  const {
    offer: approxOffer,
    sell: approxSell,
    tax: taxUnit,
    spread: rawSpread,
    netProfit: netProfitUnit,
    netProfitPct,
    hasBothPrices,
  } = priceSnapshot(resolvedItemName, marketRow, chartSummary);
  const costName = isBond(resolvedItemName) ? "Bond fee" : "Tax";
  const buyLimit = marketRow?.buyLimit ?? 0;
  const highAlch = marketRow?.highAlch ?? 0;
  // The trend is read over the candles you can see (e.g. the latest 120 daily candles), not over every candle fetched:
  // a 1D chart loads a full year, and a year-long drop says nothing about the move on screen.
  const trendPoints = chartPoints.slice(-Math.max(2, activeTf.visibleBars));
  const chartTrend = (() => {
    const mids = trendPoints
      .map((point) => {
        const low = Number(point.avg_low || 0);
        const high = Number(point.avg_high || 0);
        if (low <= 0 || high <= 0) {
          return 0;
        }
        return (low + high) / 2;
      })
      .filter((value) => value > 0);

    if (mids.length < 2 || mids[0] <= 0) {
      return {
        label: marketRow?.trendLabel || "No Trend",
        action: marketRow?.trendAction || "No signal",
        tone: marketRow?.trendTone || "none",
        changePct: null as number | null,
        bars: 0,
      };
    }

    const changePct = ((mids[mids.length - 1] - mids[0]) / mids[0]) * 100;
    const bars = mids.length;
    if (changePct >= 2) {
      return { label: "Bull", action: "BUY side", tone: "bull", changePct, bars };
    }
    if (changePct <= -2) {
      return { label: "Bear", action: "SELL side / caution", tone: "bear", changePct, bars };
    }
    return { label: "Side", action: "HOLD / neutral", tone: "side", changePct, bars };
  })();
  /** The numbers behind the trend label, for the Trend Details dialog. */
  const trendStats = (() => {
    const priced = trendPoints.filter((point) => Number(point.avg_low || 0) > 0 && Number(point.avg_high || 0) > 0);
    if (priced.length < 2) {
      return null;
    }
    const mid = (point: (typeof priced)[number]) => (Number(point.avg_low) + Number(point.avg_high)) / 2;
    const startMid = mid(priced[0]);
    const endMid = mid(priced[priced.length - 1]);
    const buyVolume = priced.reduce((sum, point) => sum + Number(point.low_vol || 0), 0);
    const sellVolume = priced.reduce((sum, point) => sum + Number(point.high_vol || 0), 0);
    const half = Math.floor(priced.length / 2);
    const firstHalf = priced.slice(0, half).reduce((sum, point) => sum + mid(point), 0) / Math.max(1, half);
    const secondHalf = priced.slice(half).reduce((sum, point) => sum + mid(point), 0) / Math.max(1, priced.length - half);
    return {
      startMid,
      endMid,
      changeGp: endMid - startMid,
      changePct: startMid > 0 ? ((endMid - startMid) / startMid) * 100 : 0,
      high: Math.max(...priced.map((point) => Number(point.avg_high))),
      low: Math.min(...priced.map((point) => Number(point.avg_low))),
      buyVolume,
      sellVolume,
      pricedBars: priced.length,
      totalBars: trendPoints.length,
      momentumPct: firstHalf > 0 ? ((secondHalf - firstHalf) / firstHalf) * 100 : 0,
      from: Number(priced[0].timestamp || 0),
      to: Number(priced[priced.length - 1].timestamp || 0),
    };
  })();
  const highAlchProfit = highAlch - approxOffer;
  const liveMidPrice = (approxOffer > 0 && approxSell > 0) ? ((approxOffer + approxSell) / 2) : 0;
  const taxCalcBuy = Number(taxBuyPrice || approxOffer || 0);
  const taxCalcSell = Number(taxSellPrice || approxSell || 0);
  const taxCalcQty = Math.max(1, Number(taxQty || 1));
  const taxPerUnit = resaleCost(taxCalcSell, resolvedItemName);
  const totalTax = taxPerUnit * taxCalcQty;
  const totalAfterTax = (taxCalcSell - taxPerUnit) * taxCalcQty;
  const taxNetUnit = taxCalcSell - taxPerUnit - taxCalcBuy;
  const taxNetTotal = taxNetUnit * taxCalcQty;
  const taxRoiPct = taxCalcBuy > 0 ? (taxNetUnit / taxCalcBuy) * 100 : 0;

  const chartTimestamps = chartPoints.map((point) => Number(point.timestamp || 0)).filter((value) => value > 0);
  const chartMinTs = chartTimestamps.length ? Math.min(...chartTimestamps) : 0;
  const chartMaxTs = chartTimestamps.length ? Math.max(...chartTimestamps) : 0;
  const allUpdates = (() => {
    const raw = Array.isArray(gameUpdatesPayload?.updates) ? gameUpdatesPayload.updates as GameUpdateEntry[] : [];
    return raw
      .map((entry) => {
        const unix = Math.floor(new Date(String(entry.date || "")).getTime() / 1000);
        return {
          ...entry,
          unix,
        };
      })
      .filter((entry) => Number.isFinite(entry.unix) && entry.unix > 0)
      .sort((a, b) => a.unix - b.unix);
  })();
  const visibleUpdates = allUpdates.filter((entry) => entry.unix >= chartMinTs && entry.unix <= chartMaxTs);
  const pnlGroups = pnlSummary?.summary as Record<string, unknown> | undefined;
  const openPnl = Number(((pnlGroups?.open as Record<string, unknown> | undefined)?.profit_gp) || 0);
  const closedPnl = Number(((pnlGroups?.closed as Record<string, unknown> | undefined)?.profit_gp) || 0);
  const totalPnl = Number(((pnlGroups?.all as Record<string, unknown> | undefined)?.profit_gp) || 0);

  const oneHourVolume = (() => {
    if (!chartPoints.length) {
      return { buy: 0, sell: 0, ratio: 0 };
    }
    const maxTs = Math.max(...chartPoints.map((point) => Number(point.timestamp || 0)));
    const cutoff = maxTs - 3600;
    const relevant = chartPoints.filter((point) => Number(point.timestamp || 0) >= cutoff);
    const buy = relevant.reduce((sum, point) => sum + Number(point.low_vol || 0), 0);
    const sell = relevant.reduce((sum, point) => sum + Number(point.high_vol || 0), 0);
    return {
      buy,
      sell,
      ratio: sell > 0 ? buy / sell : 0,
    };
  })();

  const similarItems = (() => {
    const baseMidPrice = liveMidPrice > 0
      ? liveMidPrice
      : currentPrice > 0
        ? currentPrice
        : approxSell > 0
          ? approxSell
          : approxOffer;
    const preferredTone = marketRow?.trendTone || chartTrend.tone || "none";

    return (livePrices ?? [])
      .filter((row) => row.itemId !== resolvedItemId && row.itemName && (row.buy > 0 || row.sell > 0))
      .map((row) => {
        const rowMid = row.instabuyPrice > 0 && row.instasellPrice > 0
          ? (row.instabuyPrice + row.instasellPrice) / 2
          : Math.max(row.instabuyPrice, row.instasellPrice, row.buy, row.sell, 0);
        const priceGapScore = baseMidPrice > 0 && rowMid > 0 ? Math.abs(rowMid - baseMidPrice) / baseMidPrice : 1;
        const toneScore = preferredTone !== "none" && row.trendTone === preferredTone ? -0.2 : 0;
        const membershipScore = typeof marketRow?.members === "boolean" && row.members === marketRow.members ? -0.08 : 0;
        const liquidityScore = row.volume24h > 0 ? -Math.min(0.2, Math.log10(row.volume24h + 1) / 10) : 0;
        const marginScore = row.margin > 0 ? -Math.min(0.12, row.margin / Math.max(rowMid, 1)) : 0;

        return {
          row,
          rowMid,
          score: priceGapScore + toneScore + membershipScore + liquidityScore + marginScore,
        };
      })
      .sort((a, b) => a.score - b.score || b.row.margin - a.row.margin)
      .slice(0, 6);
  })();

  function isFavorited(itemName: string) {
    return favoritesHydrated && favorites.includes(itemName);
  }

  function handleSearchSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const nextName = query.trim();
    if (!nextName) {
      return;
    }
    setShowSearchResults(false);
    window.open(itemHref(nextName), "_blank", "noopener,noreferrer");
  }

  function selectSearchItem(itemName: string) {
    setQuery(itemName);
    setShowSearchResults(false);
    window.open(itemHref(itemName), "_blank", "noopener,noreferrer");
  }

  function persistFavorites(next: string[]) {
    queryClient.setQueryData(["remote-favorites"], next);
    saveBrowserUserSyncState({ favorites: next });
    void saveRemoteFavoritesState(next).catch(() => {
      // Keep browser state even when remote favorites sync is unavailable.
    });
  }

  function toggleFavorite(itemName: string) {
    if (!favoritesHydrated) {
      setNotifState("Favorites sync is still loading.");
      return;
    }
    const next = favorites.includes(itemName)
      ? favorites.filter((name) => name !== itemName)
      : [...favorites, itemName];
    persistFavorites(next);
  }

  async function blockCurrentItem() {
    if (resolvedItemId <= 0 || !resolvedItemName.trim()) {
      setNotifState("Cannot block this item right now.");
      return;
    }
    try {
      await manageBlocklist({ action: "add", id: resolvedItemId, name: resolvedItemName });
      setNotifState(`${resolvedItemName} added to blocklist.`);
    } catch {
      setNotifState("Failed to add item to blocklist.");
    }
  }

  function openRandomItem() {
    // Prefer busy items (weighted by 24h volume) so the Randomizer doesn't land on dead listings.
    // Falls back to a uniform pick from the directory while live prices are still loading.
    const weighted = pickWeightedItem(livePrices ?? [], {
      blockedIds: blockedItems.ids,
      blockedNames: blockedItems.names,
      excludeName: resolvedItemName,
    });
    const pickName = weighted ?? pickUniformName(visibleItemList.map((entry) => entry.name));
    if (pickName) {
      window.open(itemHref(pickName), "_blank", "noopener,noreferrer");
    }
  }

  async function saveAlert() {
    if (resolvedItemId <= 0) {
      return;
    }
    const browserState = loadBrowserUserSyncState();
    const remoteAlerts = await loadRemoteAlertsState();
    const current = normalizeAlerts([...browserState.alerts, ...remoteAlerts]);
    const filtered = current.filter((entry) => Number(entry.item_id || 0) !== resolvedItemId);
    const nextAlerts = [
      ...filtered,
      {
      id: `item-${resolvedItemId}`,
      item_id: resolvedItemId,
      item_name: resolvedItemName,
      min_profit_gp: Math.max(0, Number(alertProfit || 0)),
      min_margin_gp: Math.max(0, Number(alertMargin || 0)),
      enabled: true,
      },
    ];
    await saveRemoteAlertsState(nextAlerts);
    setNotifState("Alert saved.");
  }

  async function enableBrowserNotifications() {
    if (typeof window === "undefined" || !("Notification" in window)) {
      setNotifState("Browser notifications are not supported here.");
      return;
    }
    const permission = await Notification.requestPermission();
    setNotifState(permission === "granted" ? "Browser notifications enabled." : "Notification permission denied.");
  }

  useEffect(() => {
    if (typeof window === "undefined" || !("Notification" in window)) {
      return;
    }
    if (Notification.permission !== "granted" || resolvedItemId <= 0) {
      lastItemAlertSatisfiedRef.current = false;
      return;
    }

    let cancelled = false;

    async function evaluateItemAlert() {
      try {
        const browserState = loadBrowserUserSyncState();
        const remoteAlerts = await loadRemoteAlertsState();
        if (cancelled) {
          return;
        }

        const current = normalizeAlerts([...browserState.alerts, ...remoteAlerts]);
        const itemAlert = current.find((entry) => Number(entry.item_id || 0) === resolvedItemId);
        if (!itemAlert || itemAlert.enabled === false) {
          lastItemAlertSatisfiedRef.current = false;
          return;
        }

        const alertRecord = itemAlert as Record<string, unknown>;
        const minProfitGp = Math.max(0, Number(alertRecord.min_profit_gp || 0));
        const minMarginGp = Math.max(0, Number(alertRecord.min_margin_gp || 0));
        const meetsThreshold = hasBothPrices && netProfitUnit >= minProfitGp && rawSpread >= minMarginGp;

        if (!meetsThreshold) {
          lastItemAlertSatisfiedRef.current = false;
          return;
        }

        if (lastItemAlertSatisfiedRef.current) {
          return;
        }

        lastItemAlertSatisfiedRef.current = true;
        const title = `Alert: ${resolvedItemName}`;
        const body = `Profit ${Math.max(0, netProfitUnit).toLocaleString()} gp | Spread before tax ${Math.max(0, rawSpread).toLocaleString()} gp`;
        new Notification(title, { body });
      } catch {
        // Silent fallback while polling.
      }
    }

    void evaluateItemAlert();
    const handle = window.setInterval(() => {
      void evaluateItemAlert();
    }, 60_000);

    return () => {
      cancelled = true;
      window.clearInterval(handle);
    };
  }, [hasBothPrices, netProfitUnit, rawSpread, resolvedItemId, resolvedItemName]);

  const isResolving = isItemListLoading || isLivePricesLoading;
  const isMissing = !isResolving && resolvedItemId <= 0;
  const wikiUrl = `https://oldschool.runescape.wiki/w/${encodeURIComponent(resolvedItemName.replace(/\s+/g, "_"))}`;

  /** Cheapest buy and best sell in the shown window, and the flip between them after GE tax. */
  const bestFlip = (() => {
    const buys = chartPoints.map((point) => Number(point.avg_low || 0)).filter((value) => value > 0);
    const sells = chartPoints.map((point) => Number(point.avg_high || 0)).filter((value) => value > 0);
    if (!buys.length || !sells.length) {
      return null;
    }
    const lowestBuy = Math.min(...buys);
    const highestSell = Math.max(...sells);
    const tax = resaleCost(highestSell, resolvedItemName);
    const net = highestSell - lowestBuy - tax;
    return { lowestBuy, highestSell, net, roiPct: lowestBuy > 0 ? (net / lowestBuy) * 100 : 0 };
  })();

  const chartRendered = !isMissing && !chartQuery.isLoading && !chartQuery.isError && chartPoints.length > 1;
  /* One tidy strip under the chart: data size, time zone, trend and game updates, then Settings and timeframes.
     The chart renders it above its Scan panel so pressing Scan never pushes these controls out of view. */
  const chartFooter = (
    <>
      {bestFlip ? (
        <div className="mt-3 flex flex-wrap items-center justify-center gap-x-5 gap-y-1 rounded-lg border border-border bg-panel2/60 px-3 py-2 text-[11px] text-muted" data-testid="best-flip">
          <span>
            Lowest buy <b className="mono text-rytext">{formatFullGP(bestFlip.lowestBuy)}</b>
          </span>
          <span>
            Highest sell <b className="mono text-rytext">{formatFullGP(bestFlip.highestSell)}</b>
          </span>
          <span title="Selling at the window's highest price after buying at its lowest, after GE tax (for a bond: the 10% conversion fee). A best case, not a promise.">
            Best-case flip{" "}
            <b className={`mono ${bestFlip.net > 0 ? "text-ok" : "text-bad"}`}>
              {bestFlip.net >= 0 ? "+" : "−"}
              {formatFullGP(Math.abs(bestFlip.net))} gp
            </b>{" "}
            <span className="text-muted">({bestFlip.roiPct.toFixed(1)}% after {costName.toLowerCase()})</span>
          </span>
          <span>Window {timeframeLabel}</span>
        </div>
      ) : null}
      <div className="mt-3 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 rounded-lg border border-border bg-panel2/60 px-3 py-2 text-[11px] text-muted" data-testid="chart-meta">
        <span>
          <b className="mono text-rytext">{chartPoints.length.toLocaleString()}</b> points · {activeTf.label} · {activeTf.candle}
        </span>

        <span className="flex items-center gap-1.5">
          Time
          <span className="inline-flex items-center rounded-full border border-border bg-panel p-0.5">
            <button
              type="button"
              onClick={() => setTimeMode("utc")}
              aria-pressed={timeMode === "utc"}
              className={cn(
                "rounded-full px-2.5 py-0.5 text-[11px] font-semibold transition",
                timeMode === "utc" ? "bg-[rgba(77,163,255,0.2)] text-rytext" : "text-muted hover:text-rytext",
              )}
            >
              UTC
            </button>
            <button
              type="button"
              onClick={() => setTimeMode("local")}
              aria-pressed={timeMode === "local"}
              className={cn(
                "rounded-full px-2.5 py-0.5 text-[11px] font-semibold transition",
                timeMode === "local" ? "bg-[rgba(77,163,255,0.2)] text-rytext" : "text-muted hover:text-rytext",
              )}
            >
              Local
            </button>
          </span>
        </span>

        <span className="flex items-center gap-1.5">
          Trend
          <TrendTag label={chartTrend.label} action={chartTrend.action} tone={chartTrend.tone} onClick={() => setTrendModalOpen(true)} />
        </span>

        <span className="flex min-w-0 flex-wrap items-center gap-1.5">
          Game updates
          {visibleUpdates.length ? (
            showUpdateMarkers ? (
              <>
                {visibleUpdates.slice(-3).map((entry, idx) => (
                  <span
                    key={`${entry.unix}-${entry.title}-${idx}`}
                    title={`${entry.date} - ${entry.title}`}
                    className="max-w-[10rem] truncate rounded-full border border-border bg-panel px-2 py-0.5"
                  >
                    {entry.date.slice(5)} {entry.title}
                  </span>
                ))}
                {visibleUpdates.length > 3 ? (
                  <span className="rounded-full border border-border bg-panel px-2 py-0.5">+{visibleUpdates.length - 3} more</span>
                ) : null}
              </>
            ) : (
              <span className="rounded-full border border-border bg-panel px-2 py-0.5">{visibleUpdates.length} available — enable in Chart Settings</span>
            )
          ) : (
            <span className="text-muted">none in range</span>
          )}
        </span>
      </div>
      <div className="mt-3 flex flex-wrap items-center justify-center gap-2" data-testid="chart-controls">
        <button
          type="button"
          onClick={() => setShowChartSettings(true)}
          className="inline-flex items-center gap-1.5 rounded-full border border-border bg-panel2 px-3 py-1.5 text-xs font-semibold text-muted transition hover:text-rytext"
        >
          <Settings2 size={13} /> Settings
        </button>
        {/* Timeframes sit next to each other like TradingView's interval bar. */}
        <div role="group" aria-label="Timeframe" className="inline-flex max-w-full flex-wrap items-center gap-0.5 rounded-full border border-border bg-panel2 p-0.5">
          {TIMEFRAMES.map((option) => (
            <button
              key={option.id}
              type="button"
              aria-pressed={timeframe === option.id}
              title={`${option.candle} candles over ${option.window}`}
              onClick={() => setTimeframe(option.id)}
              className={cn(
                "min-w-9 rounded-full px-2.5 py-1 text-xs font-semibold transition",
                timeframe === option.id
                  ? "bg-[rgba(77,163,255,0.22)] text-rytext"
                  : "text-muted hover:bg-panel hover:text-rytext",
              )}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>
    </>
  );

  return (
    <Shell>
      <section className="mb-4">
        <form onSubmit={handleSearchSubmit} className="relative mx-auto max-w-[1100px] rounded-xl border border-border bg-panel px-3 py-2">
          <div className="flex items-center gap-2">
            <Search size={14} className="text-muted" />
            <input
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setShowSearchResults(true);
              }}
              onFocus={() => setShowSearchResults(true)}
              placeholder="Search item and jump"
              className="w-full border-0 bg-transparent text-sm text-rytext outline-none placeholder:text-muted"
            />
            <button
              type="button"
              onClick={openRandomItem}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-border bg-panel2 px-3 py-1.5 text-xs font-medium text-rytext transition hover:border-accent"
            >
              <Shuffle size={12} /> Randomizer
            </button>
          </div>
          {showSearchResults && query.trim() ? (
            <div className="absolute left-0 right-0 top-[calc(100%+0.35rem)] z-30 max-h-72 overflow-y-auto rounded-xl border border-border bg-panel p-1.5 shadow-2xl">
              {searchMatches.map((entry) => (
                <div key={entry.item_id} className="theme-hover-bg flex items-center gap-2 rounded-lg px-2 py-1.5">
                  <button
                    type="button"
                    onClick={() => selectSearchItem(entry.name)}
                    className="flex min-w-0 flex-1 items-center gap-2 text-left text-sm text-rytext"
                  >
                    <ItemIcon itemId={entry.item_id} itemName={entry.name} size={20} />
                    <span className="truncate">{entry.name}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => toggleFavorite(entry.name)}
                    className={cn(
                      "rounded-full p-1 transition",
                      isFavorited(entry.name) ? "text-[#d7b900]" : "text-muted hover:text-rytext",
                    )}
                    aria-label={`Toggle favorite ${entry.name}`}
                  >
                    <Star size={14} fill={isFavorited(entry.name) ? "currentColor" : "none"} />
                  </button>
                </div>
              ))}
            </div>
          ) : null}
        </form>
      </section>

      <section className="mb-5 rounded-[1.5rem] border border-border bg-panel px-5 py-4 shadow-[0_14px_40px_rgba(0,0,0,0.24)]">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-2">
            <ItemIcon itemId={resolvedItemId} itemName={resolvedItemName} size={72} fixed />
            <h1 className="text-3xl font-extrabold tracking-tight">{resolvedItemName}</h1>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => toggleFavorite(resolvedItemName)}
                aria-pressed={isFavorited(resolvedItemName)}
                aria-label={isFavorited(resolvedItemName) ? "Remove from favorites" : "Add to favorites"}
                title={isFavorited(resolvedItemName) ? "Favorited - click to remove" : "Add to favorites"}
                className={cn(
                  "inline-flex h-8 w-8 items-center justify-center rounded-full border border-border bg-panel2 transition hover:border-accent",
                  isFavorited(resolvedItemName) ? "text-[#d7b900]" : "text-muted hover:text-rytext",
                )}
              >
                <Star size={15} fill={isFavorited(resolvedItemName) ? "currentColor" : "none"} />
              </button>
              <button
                type="button"
                onClick={() => void blockCurrentItem()}
                aria-label="Block this item"
                title="Block this item (hide it from website views)"
                className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-border bg-panel2 text-muted transition hover:border-bad hover:text-bad"
              >
                <XCircle size={15} />
              </button>
            </div>
            <div className="flex items-center gap-1.5 text-[11px]">
              <a href={wikiUrl} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 rounded-full border border-border bg-panel2 px-2.5 py-1 text-muted transition hover:border-accent hover:text-rytext">
                2007 Wiki <ExternalLink size={11} />
              </a>
            </div>
          </div>
          {marketRow ? (
            <CurrentTrendCard
              className="ml-auto w-full sm:w-56"
              label={marketRow.trendLabel}
              action={marketRow.trendAction}
              tone={marketRow.trendTone}
              currentMid={marketRow.instabuyPrice > 0 && marketRow.instasellPrice > 0 ? (marketRow.instabuyPrice + marketRow.instasellPrice) / 2 : 0}
              avgMid24h={marketRow.avgHigh24h > 0 && marketRow.avgLow24h > 0 ? (marketRow.avgHigh24h + marketRow.avgLow24h) / 2 : 0}
              timeframeLabel={activeTf.label}
              timeframeTrend={chartTrend}
              onOpen={() => setTrendModalOpen(true)}
            />
          ) : null}
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setShowAlertPanel(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-panel2 px-3 py-1.5 text-xs text-rytext transition hover:border-accent"
          >
            <Bell size={13} /> Alerts + P/L
          </button>
          <button
            type="button"
            onClick={() => setShowTaxPanel(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-panel2 px-3 py-1.5 text-xs text-rytext transition hover:border-accent"
          >
            <Calculator size={13} /> Tax Calculator
          </button>
        </div>
      </section>

      {isResolving ? (
        <div className="space-y-4">
          <Skeleton className="h-[160px] rounded-2xl bg-panel" />
          <Skeleton className="h-[420px] rounded-2xl bg-panel" />
        </div>
      ) : isBlockedItem ? (
        <div className="rounded-2xl border border-border bg-panel p-6 text-sm text-muted">
          This item is blocklisted and hidden from website views.
        </div>
      ) : isMissing ? (
        <div className="rounded-2xl border border-border bg-panel p-6 text-sm text-muted">
          This item was not found in the local item directory yet. Try a different name or refresh the local backend mapping feed.
        </div>
      ) : (
        <>
          <section className="mb-5 grid gap-3 lg:grid-cols-2">
            <div className="rounded-[1.25rem] border border-border bg-panel p-4 shadow-[0_14px_40px_rgba(0,0,0,0.18)]">
              <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-rytext">
                <Activity size={16} /> Price Snapshot
              </div>
              <dl className="grid gap-1.5 text-xs sm:grid-cols-2">
                <FactRow label="Current Price" value={formatFullGP(currentPrice)} />
                <FactRow label="Spread" value={formatFullGP(Math.round(rawSpread))} />
                <FactRow label="Approx. Offer Price" value={formatFullGP(approxOffer)} />
                <FactRow label="Approx. Sell Price" value={formatFullGP(approxSell)} />
                <FactRow label={isBond(resolvedItemName) ? "Bond fee (10%)" : "Tax (2%)"} value={formatFullGP(-taxUnit)} />
                <FactRow label="Net Profit / Unit" value={hasBothPrices ? `${formatFullGP(netProfitUnit)} (${netProfitPct.toFixed(2)}%)` : "-"} />
              </dl>
            </div>

            <div className="rounded-[1.25rem] border border-border bg-panel p-4 shadow-[0_14px_40px_rgba(0,0,0,0.18)]">
              <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-rytext">
                <Clock3 size={16} /> Flow + Constraints
              </div>
              <dl className="grid gap-1.5 text-xs sm:grid-cols-2">
                <FactRow label="GE Limit" value={buyLimit > 0 ? `${buyLimit.toLocaleString()}` : "-"} />
                <FactRow label="Buy/Sell Ratio" value={oneHourVolume.ratio > 0 ? oneHourVolume.ratio.toFixed(2) : "-"} />
                <FactRow label="Buying Quantity (1h)" value={oneHourVolume.buy.toLocaleString()} />
                <FactRow label="Selling Quantity (1h)" value={oneHourVolume.sell.toLocaleString()} />
                <FactRow label="High Alch Value" value={formatFullGP(highAlch)} />
                <FactRow label="High Alch Profit" value={formatFullGP(highAlchProfit)} />
              </dl>
            </div>

          </section>

          {marketRow ? (
            <TradeQualityBlock
              grade={marketRow.tradeGrade as "S" | "A" | "B" | "C" | "D"}
              score={marketRow.tradeScore}
              rationale={marketRow.rationale}
              className="mb-5"
            />
          ) : null}

          <section className="grid grid-cols-[minmax(0,1fr)] gap-5">
            <div className="overflow-hidden rounded-[1.75rem] border border-border bg-panel shadow-[0_18px_48px_rgba(0,0,0,0.28)]">
              <div className="border-b border-border/70 bg-panel2 p-5">
                <div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 text-sm font-semibold text-rytext">
                      <BarChart3 size={16} /> Market chart
                    </div>
                    <p className="mt-1 max-w-2xl text-xs leading-5 text-muted">
                      TradingView-style chart: scroll to zoom, drag to pan, crosshair legend, line/area/candle views, log scale, and a live mid marker.
                    </p>
                    <div className="mt-3 flex flex-wrap gap-2 text-xs">
                      <div className="rounded-full border border-border bg-panel2/80 px-3 py-1.5 text-muted">
                        Live Mid <span className="mono ml-1 text-rytext">{formatFullGP(Math.round(liveMidPrice || currentPrice))}</span>
                      </div>
                      <div className="rounded-full border border-border bg-panel2/80 px-3 py-1.5 text-muted">
                        Spread <span className="mono ml-1 text-rytext">{formatFullGP(rawSpread)}</span>
                      </div>
                      <div className="rounded-full border border-border bg-panel2/80 px-3 py-1.5 text-muted">
                        24h Volume <span className="mono ml-1 text-rytext">{(marketRow?.volume24h ?? 0).toLocaleString()}</span>
                      </div>
                      <div className="rounded-full border border-border bg-panel2/80 px-3 py-1.5 text-muted">
                        Window <span className="ml-1 text-rytext">{timeframeLabel}</span>
                      </div>
                    </div>
                  </div>

                </div>
              </div>

              <div className="p-5">
                {isMissing ? (
                  <div className="rounded-2xl border border-border bg-panel2 p-5 text-sm text-muted">
                    Could not resolve this item from the local item feeds yet, so the chart request did not start.
                  </div>
                ) : chartQuery.isLoading ? (
                  <Skeleton className="h-[min(78vh,720px)] min-h-[420px] rounded-2xl bg-panel2" />
                ) : chartQuery.isError ? (
                  <div className="rounded-2xl border border-bad/40 bg-[rgba(255,92,122,0.08)] p-5 text-sm text-rytext">
                    Failed to load the chart for this item.
                  </div>
                ) : chartPoints.length > 1 ? (
                  <ItemLwChart
                    tf={activeTf}
                    scope={{ symbol: resolvedItemName }}
                    fitKey={`${resolvedItemId}:${activeTf.id}`}
                    points={chartPoints}
                    liveMidPrice={liveMidPrice}
                    timeMode={timeMode}
                    updates={visibleUpdates}
                    footer={chartFooter}
                  />
                ) : (
                  <div className="rounded-2xl border border-border bg-panel2 p-5 text-sm text-muted">
                    No chart samples were returned for this timeframe yet.
                  </div>
                )}

                {chartRendered ? null : chartFooter}
              </div>
            </div>
            <div className="grid grid-cols-[minmax(0,1fr)] gap-5">
              <div className="rounded-[1.5rem] border border-border bg-panel p-5 shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
                <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-rytext">
                  <Shuffle size={16} /> Similar items
                </div>
                <p className="mb-4 text-xs leading-5 text-muted">
                  Nearby items chosen from your live feed by price band, trend tone, liquidity, and membership profile.
                </p>

                <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                  {similarItems.length ? similarItems.map(({ row, rowMid }) => (
                    <button
                      key={row.itemId}
                      type="button"
                      onClick={() => window.open(itemHref(row.itemName), "_blank", "noopener,noreferrer")}
                      className="rounded-[1.15rem] border border-border bg-panel2 p-3 text-left transition hover:border-accent hover:bg-[rgba(77,163,255,0.07)]"
                    >
                      <div className="flex items-center gap-3">
                        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-border bg-panel">
                          <ItemIcon itemId={row.itemId} itemName={row.itemName} size={26} />
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="truncate text-sm font-semibold text-rytext">{row.itemName}</div>
                          <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-muted">
                            <span>{row.members ? "Members" : "F2P"}</span>
                            <span>•</span>
                            <span className="mono">Mid {formatGP(rowMid)}</span>
                          </div>
                        </div>
                        <ArrowRight size={15} className="shrink-0 text-muted" />
                      </div>

                      <div className="mt-3 rounded-lg border border-border bg-panel p-1.5">
                        <SimilarItemChart itemId={row.itemId} itemName={row.itemName} />
                      </div>

                      <div className="mt-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
                        <div className="rounded-lg border border-border bg-panel px-2.5 py-2">
                          <div className="text-[10px] uppercase tracking-wide text-muted">Margin after tax</div>
                          <div className="mono mt-1 text-rytext">{formatGP(row.margin)}</div>
                        </div>
                        <div className="rounded-lg border border-border bg-panel px-2.5 py-2" title={`24h volume: ${row.volume24h.toLocaleString()} total`}>
                          <div className="text-[10px] uppercase tracking-wide text-muted">24h Buy vol</div>
                          <div className="mono mt-1 text-rytext">{(row.buyVolume24h ?? 0).toLocaleString()}</div>
                        </div>
                        <div className="rounded-lg border border-border bg-panel px-2.5 py-2" title={`24h volume: ${row.volume24h.toLocaleString()} total`}>
                          <div className="text-[10px] uppercase tracking-wide text-muted">24h Sell vol</div>
                          <div className="mono mt-1 text-rytext">{(row.sellVolume24h ?? 0).toLocaleString()}</div>
                        </div>
                        <div className="rounded-lg border border-border bg-panel px-2.5 py-2">
                          <div className="text-[10px] uppercase tracking-wide text-muted">ROI</div>
                          <div className="mono mt-1 text-rytext">{row.roiPct.toFixed(2)}%</div>
                        </div>
                      </div>

                      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                        <TrendTag label={row.trendLabel} action={row.trendAction} tone={row.trendTone} />
                        <span className="text-xs font-medium text-accent">Open item</span>
                      </div>
                    </button>
                  )) : (
                    <div className="rounded-2xl border border-border bg-panel2 p-4 text-sm text-muted">
                      No similar items could be ranked from the current live feed yet.
                    </div>
                  )}
                </div>
              </div>
            </div>
          </section>

          {showTaxPanel ? (
            <div
              role="dialog"
              aria-modal="true"
              aria-label="Tax calculator"
              tabIndex={-1}
              className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 px-3"
              onClick={(event) => {
                if (event.target === event.currentTarget) {
                  setShowTaxPanel(false);
                }
              }}
              onKeyDown={(event) => {
                if (event.key === "Escape") {
                  setShowTaxPanel(false);
                }
              }}
            >
              <div
                role="presentation"
                className="w-full max-w-[560px] rounded-[1.25rem] border border-border bg-panel p-4 shadow-[0_14px_40px_rgba(0,0,0,0.3)]"
                onClick={(event) => event.stopPropagation()}
              >
                <div className="mb-3 flex items-center justify-between">
                  <div className="flex items-center gap-2 text-sm font-semibold text-rytext">
                    <Calculator size={16} /> Tax Calculator
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowTaxPanel(false)}
                    className="text-muted transition hover:text-rytext"
                    aria-label="Close tax calculator"
                  >
                    <XCircle size={16} />
                  </button>
                </div>
                <div className="grid gap-2 sm:grid-cols-3">
                  <label className="rounded-lg border border-border bg-panel2 px-3 py-2 text-xs text-muted">
                    Buy price per unit
                    <input
                      value={taxBuyPrice}
                      onChange={(event) => setTaxBuyPrice(event.target.value.replace(/[^\d]/g, ""))}
                      placeholder={String(Math.max(0, approxOffer))}
                      className="mono mt-1 w-full border-0 bg-transparent text-sm text-rytext outline-none"
                    />
                  </label>
                  <label className="rounded-lg border border-border bg-panel2 px-3 py-2 text-xs text-muted">
                    Sell price per unit
                    <input
                      value={taxSellPrice}
                      onChange={(event) => setTaxSellPrice(event.target.value.replace(/[^\d]/g, ""))}
                      placeholder={String(Math.max(0, approxSell))}
                      className="mono mt-1 w-full border-0 bg-transparent text-sm text-rytext outline-none"
                    />
                  </label>
                  <label className="rounded-lg border border-border bg-panel2 px-3 py-2 text-xs text-muted">
                    Quantity
                    <input
                      value={taxQty}
                      onChange={(event) => setTaxQty(event.target.value.replace(/[^\d]/g, ""))}
                      className="mono mt-1 w-full border-0 bg-transparent text-sm text-rytext outline-none"
                    />
                  </label>
                </div>
                <div className="mt-2 space-y-1 rounded-lg border border-border bg-panel2 p-3 text-xs text-muted">
                  <p>{costName} / unit: <span className="mono text-rytext">{formatFullGP(taxPerUnit)} gp</span></p>
                  <p>Total {costName.toLowerCase()}: <span className="mono text-rytext">{formatFullGP(totalTax)} gp</span></p>
                  <p>Proceeds after {costName.toLowerCase()}: <span className="mono text-rytext">{formatFullGP(totalAfterTax)} gp</span></p>
                  <p>Net / unit (after {costName.toLowerCase()}): <span className="mono text-rytext">{formatFullGP(taxNetUnit)} gp</span></p>
                  <p>Total P/L: <span className="mono text-rytext">{formatFullGP(taxNetTotal)} gp</span></p>
                  <p>ROI / unit: <span className="mono text-rytext">{taxRoiPct.toFixed(2)}%</span></p>
                </div>
                <div className="mt-2 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      const share = new URL(window.location.href);
                      share.searchParams.set("buy", String(taxCalcBuy));
                      share.searchParams.set("sell", String(taxCalcSell));
                      share.searchParams.set("qty", String(taxCalcQty));
                      navigator.clipboard?.writeText(share.toString());
                      setNotifState("Tax calculation link copied.");
                    }}
                    className="rounded-lg border border-border bg-panel2 px-3 py-2 text-xs font-medium text-rytext transition hover:border-accent"
                  >
                    Share this calculation
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowTaxPanel(false)}
                    className="rounded-lg border border-border bg-panel2 px-3 py-2 text-xs font-medium text-rytext transition hover:border-accent"
                  >
                    Close tax calculator
                  </button>
                </div>
              </div>
            </div>
          ) : null}

          {trendModalOpen ? (
            <TrendDetailModal
              itemName={resolvedItemName}
              label={chartTrend.label}
              action={chartTrend.action}
              tone={chartTrend.tone}
              windowLabel={`${activeTf.label} · ${timeframeLabel}`}
              stats={trendStats}
              marketTrend={marketRow ? { label: marketRow.trendLabel || "No Trend", action: marketRow.trendAction || "No signal" } : null}
              timeMode={timeMode}
              onClose={() => setTrendModalOpen(false)}
            />
          ) : null}

          {showChartSettings ? (
            <div
              role="dialog"
              aria-modal="true"
              aria-label="Chart settings"
              tabIndex={-1}
              className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 px-3"
              onClick={(event) => {
                if (event.target === event.currentTarget) {
                  setShowChartSettings(false);
                }
              }}
              onKeyDown={(event) => {
                if (event.key === "Escape") {
                  setShowChartSettings(false);
                }
              }}
            >
              <div
                role="presentation"
                className="w-full max-w-[720px] rounded-[1.25rem] border border-border bg-panel p-4 shadow-[0_14px_40px_rgba(0,0,0,0.3)]"
                onClick={(event) => event.stopPropagation()}
              >
                <div className="mb-3 flex items-center justify-between">
                  <div className="flex items-center gap-2 text-sm font-semibold text-rytext">
                    <Settings2 size={16} /> Chart Settings
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowChartSettings(false)}
                    className="text-muted transition hover:text-rytext"
                    aria-label="Close chart settings"
                  >
                    <XCircle size={16} />
                  </button>
                </div>

                <p className="mb-3 text-xs text-muted">Lines, volume bars and indicators are switched in the <b className="text-rytext">Indicators</b> menu above the chart. Colours are saved with this chart (this item and timeframe) unless you pick <b className="text-rytext">All charts</b>, which sets the defaults every chart falls back to. When you are signed in, the <b className="text-rytext">All charts</b> colours are shared with your other Ryurex apps.</p>

                <label className="mb-3 flex items-center gap-2 rounded-lg border border-border bg-panel2 px-3 py-2 text-xs text-rytext">
                  <input type="checkbox" checked={display.gameUpdates} onChange={(event) => setDisplay({ gameUpdates: event.target.checked })} aria-label="Game updates" />
                  Game updates
                  <span className="text-muted">mark OSRS game updates on the chart</span>
                </label>

                {/* Colours are saved with this chart's layout (item + timeframe); "All charts" edits the defaults every chart falls back to. */}
                <div role="group" aria-label="Colour scope" className="mb-2 inline-flex items-center gap-0.5 rounded-full border border-border bg-panel2 p-0.5 text-xs">
                  {([
                    ["chart", `This chart · ${resolvedItemName} · ${activeTf.label}`],
                    ["all", "All charts (defaults)"],
                  ] as const).map(([id, label]) => (
                    <button
                      key={id}
                      type="button"
                      aria-pressed={colorScope === id}
                      onClick={() => setColorScope(id)}
                      className={cn("rounded-full px-3 py-1 font-semibold transition", colorScope === id ? "bg-[rgba(77,163,255,0.22)] text-rytext" : "text-muted hover:text-rytext")}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                {colorScope === "chart" && !chartColorsReady ? (
                  <p className="mb-2 text-[11px] text-muted">This chart&apos;s saved layout is still loading; its colours can be edited in a moment.</p>
                ) : null}

                <div className="max-h-[50vh] space-y-3 overflow-y-auto pr-1">
                  {COLOR_GROUPS.map((group) => (
                    <div key={group.title}>
                      <div className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-muted">{group.title}</div>
                      <div className="grid gap-2 sm:grid-cols-3">
                        {group.items.map((item) => {
                          const own = colorScope === "chart" && chartColorsReady && item.key in layoutColors.overrides;
                          const value = colorScope === "chart" && chartColorsReady ? (layoutColors.overrides[item.key] ?? chartColors[item.key]) : chartColors[item.key];
                          return (
                            <label key={item.key} className="rounded-lg border border-border bg-panel2 px-3 py-2 text-xs text-muted">
                              <span className="flex items-center justify-between gap-1">
                                {item.label}
                                {own ? <span className="text-[10px] text-accent" title="This chart has its own colour for this">own</span> : null}
                              </span>
                              <input
                                type="color"
                                aria-label={`${item.label} colour`}
                                value={value}
                                disabled={colorScope === "chart" && !chartColorsReady}
                                onChange={(event) =>
                                  colorScope === "chart" ? patchLayoutColors(chartLayoutKey, { [item.key]: event.target.value }) : setChartColors({ [item.key]: event.target.value })
                                }
                                className="mt-1 h-7 w-full rounded-md border border-border bg-transparent disabled:opacity-40"
                              />
                            </label>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
                {colorScope === "chart" ? (
                  <button
                    type="button"
                    onClick={() => clearLayoutColors(chartLayoutKey)}
                    disabled={!chartColorsReady || Object.keys(layoutColors.overrides).length === 0}
                    className="mt-3 rounded-lg border border-border bg-panel2 px-3 py-2 text-xs font-medium text-rytext transition hover:border-accent disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    Reset this chart&apos;s colours
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={resetChartColors}
                    disabled={JSON.stringify(chartColors) === JSON.stringify(DEFAULT_COLORS)}
                    className="mt-3 rounded-lg border border-border bg-panel2 px-3 py-2 text-xs font-medium text-rytext transition hover:border-accent disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    Reset colours
                  </button>
                )}
              </div>
            </div>
          ) : null}

          {showAlertPanel ? (
            <div
              role="dialog"
              aria-modal="true"
              aria-label="Item alert panel"
              tabIndex={-1}
              className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 px-3"
              onClick={(event) => {
                if (event.target === event.currentTarget) {
                  setShowAlertPanel(false);
                }
              }}
              onKeyDown={(event) => {
                if (event.key === "Escape") {
                  setShowAlertPanel(false);
                }
              }}
            >
              <div
                role="presentation"
                className="w-full max-w-[560px] rounded-[1.25rem] border border-border bg-panel p-4 shadow-[0_14px_40px_rgba(0,0,0,0.3)]"
                onClick={(event) => event.stopPropagation()}
              >
                <div className="mb-3 flex items-center justify-between">
                  <div className="flex items-center gap-2 text-sm font-semibold text-rytext">
                    <Bell size={16} /> Item alert + P/L tracker
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowAlertPanel(false)}
                    className="text-muted transition hover:text-rytext"
                    aria-label="Close panel"
                  >
                    <XCircle size={16} />
                  </button>
                </div>

                <div className="grid gap-2 sm:grid-cols-2">
                  <label className="rounded-lg border border-border bg-panel2 px-3 py-2 text-xs text-muted">
                    Min Profit (gp)
                    <input value={alertProfit} onChange={(event) => setAlertProfit(event.target.value.replace(/[^\d]/g, ""))} className="mono mt-1 w-full border-0 bg-transparent text-sm text-rytext outline-none" />
                  </label>
                  <label className="rounded-lg border border-border bg-panel2 px-3 py-2 text-xs text-muted">
                    Min Margin (gp)
                    <input value={alertMargin} onChange={(event) => setAlertMargin(event.target.value.replace(/[^\d]/g, ""))} className="mono mt-1 w-full border-0 bg-transparent text-sm text-rytext outline-none" />
                  </label>
                </div>
                <div className="mt-2 flex flex-wrap gap-2">
                  <button type="button" onClick={() => void saveAlert()} className="rounded-lg border border-border bg-panel2 px-3 py-2 text-xs font-medium text-rytext transition hover:border-accent">Set Alert</button>
                  <button type="button" onClick={() => void enableBrowserNotifications()} className="rounded-lg border border-border bg-panel2 px-3 py-2 text-xs font-medium text-rytext transition hover:border-accent">Enable Browser Notifications</button>
                </div>
                {notifState ? <p className="mt-2 text-xs text-muted">{notifState}</p> : null}

                <div className="mt-3 rounded-lg border border-border bg-panel2 p-3 text-xs text-muted">
                  <p>Open P/L: {formatFullGP(openPnl)}</p>
                  <p>Closed P/L: {formatFullGP(closedPnl)}</p>
                  <p>Total P/L: {formatFullGP(totalPnl)}</p>
                </div>
                <div className="mt-2">
                  <button
                    type="button"
                    onClick={() => setShowAlertPanel(false)}
                    className="rounded-lg border border-border bg-panel2 px-3 py-2 text-xs font-medium text-rytext transition hover:border-accent"
                  >
                    Close alert panel
                  </button>
                </div>
              </div>
            </div>
          ) : null}
        </>
      )}
      <p className="mt-6 text-center text-xs text-muted">
        Profit figures include GE tax (2%, capped at 5M). Buy limits applied to position sizing.{" "}
        <Link href="/methodology" className="text-accent underline-offset-2 hover:underline">
          How we calculate things ↗
        </Link>
      </p>
    </Shell>
  );
}

function FactRow({ label, value }: { label: string; value: string }) {
  const negative = String(value).trim().startsWith("-");
  return (
    <div className="flex items-center justify-between gap-2 rounded-lg border border-border bg-panel2 px-2.5 py-1.5">
      <dt className="text-[11px] text-muted">{label}</dt>
      <dd className={cn("mono text-right text-xs", negative ? "text-bad" : "text-rytext")}>{value}</dd>
    </div>
  );
}

const TREND_TONE_CLASS: Record<string, string> = {
  bull: "border-[rgba(0,204,102,0.35)] bg-[rgba(0,204,102,0.10)] text-[#8ff0b8]",
  bear: "border-[rgba(255,77,77,0.35)] bg-[rgba(255,77,77,0.10)] text-[#ff9a9a]",
  side: "border-[rgba(255,204,0,0.35)] bg-[rgba(255,204,0,0.10)] text-[#ffe485]",
};

/** The same market trend the dashboard and live prices show, next to the trade quality, plus how it compares on this chart's timeframe. */
function CurrentTrendCard({
  className,
  label,
  action,
  tone,
  currentMid,
  avgMid24h,
  timeframeLabel,
  timeframeTrend,
  onOpen,
}: {
  className?: string;
  label: string;
  action: string;
  tone: string;
  currentMid: number;
  avgMid24h: number;
  timeframeLabel: string;
  timeframeTrend: { label: string; action: string; tone: string; changePct?: number | null; bars?: number };
  onOpen: () => void;
}) {
  const changePct = currentMid > 0 && avgMid24h > 0 ? ((currentMid - avgMid24h) / avgMid24h) * 100 : null;
  const toneClass = TREND_TONE_CLASS[tone] ?? "border-border bg-panel2 text-muted";
  return (
    <button
      type="button"
      onClick={onOpen}
      data-testid="current-trend"
      className={cn("flex flex-col justify-between rounded-lg border px-2.5 py-2 text-left transition hover:border-accent", toneClass, className)}
    >
      <div>
        <p className="text-[10px] font-semibold uppercase tracking-wide text-muted">Current trend</p>
        <div className="flex flex-wrap items-baseline gap-x-1.5">
          <span className="text-base font-extrabold leading-tight">{label || "No Trend"}</span>
          <span className="text-[11px] opacity-80">{action || "No signal"}</span>
        </div>
        {changePct !== null ? (
          <p className="mt-1 text-[10px] text-muted">
            <b className="mono text-rytext">{changePct >= 0 ? "+" : ""}{changePct.toFixed(2)}%</b> vs the 24h average
          </p>
        ) : null}
      </div>
      <p className="mt-1 text-[10px] leading-tight text-muted">
        Over the {timeframeTrend.bars ? `${timeframeTrend.bars} candles on this chart` : "chart"} ({timeframeLabel}): <span className="text-rytext">{timeframeTrend.label || "No Trend"}</span>
        {timeframeTrend.changePct != null ? <> <b className="mono text-rytext">{timeframeTrend.changePct >= 0 ? "+" : ""}{timeframeTrend.changePct.toFixed(1)}%</b></> : null} · {timeframeTrend.action || "No signal"}
      </p>
    </button>
  );
}

function TrendTag({
  label,
  action,
  tone,
  onClick,
}: {
  label: string;
  action: string;
  tone: string;
  onClick?: () => void;
}) {
  const toneClass = tone === "bull"
    ? "border-[rgba(0,204,102,0.35)] bg-[rgba(0,204,102,0.10)] text-[#8ff0b8]"
    : tone === "bear"
      ? "border-[rgba(255,77,77,0.35)] bg-[rgba(255,77,77,0.10)] text-[#ff9a9a]"
      : tone === "side"
        ? "border-[rgba(255,204,0,0.35)] bg-[rgba(255,204,0,0.10)] text-[#ffe485]"
        : "border-border bg-panel2 text-muted";

  const classes = cn(
    "inline-flex flex-col rounded-lg border px-2 py-1 text-[11px] leading-tight",
    toneClass,
    onClick ? "cursor-pointer transition hover:border-accent" : "",
  );

  if (onClick) {
    return (
      <button type="button" onClick={onClick} className={classes}>
        <span>{label || "No Trend"}</span>
        <span className="opacity-75">{action || "No signal"}</span>
      </button>
    );
  }

  return (
    <span className={classes}>
      <span>{label || "No Trend"}</span>
      <span className="opacity-75">{action || "No signal"}</span>
    </span>
  );
}

type TrendStats = {
  startMid: number;
  endMid: number;
  changeGp: number;
  changePct: number;
  high: number;
  low: number;
  buyVolume: number;
  sellVolume: number;
  pricedBars: number;
  totalBars: number;
  momentumPct: number;
  from: number;
  to: number;
};

export function TrendDetailModal({
  itemName,
  label,
  action,
  tone,
  windowLabel,
  stats,
  marketTrend,
  timeMode,
  onClose,
}: {
  itemName: string;
  label: string;
  action: string;
  tone: string;
  windowLabel: string;
  stats: TrendStats | null;
  marketTrend: { label: string; action: string } | null;
  timeMode: "utc" | "local";
  onClose: () => void;
}) {
  const signed = (value: number, digits = 2) => `${value >= 0 ? "+" : "−"}${Math.abs(value).toFixed(digits)}%`;
  const signedGp = (value: number) => `${value >= 0 ? "+" : "−"}${formatFullGP(Math.round(Math.abs(value)))} gp`;
  const stamp = (unix: number) =>
    new Date(unix * 1000).toLocaleString("en-GB", { timeZone: timeMode === "utc" ? "UTC" : undefined, dateStyle: "medium", timeStyle: "short" }) +
    (timeMode === "utc" ? " UTC" : "");
  const tint = tone === "bull" ? "text-good" : tone === "bear" ? "text-bad" : "text-rytext";
  const rows: Array<[string, string]> = stats
    ? [
        ["Change over window", `${signed(stats.changePct)} (${signedGp(stats.changeGp)})`],
        ["Start → latest mid", `${formatFullGP(Math.round(stats.startMid))} → ${formatFullGP(Math.round(stats.endMid))} gp`],
        ["Highest sell / lowest buy", `${formatFullGP(Math.round(stats.high))} / ${formatFullGP(Math.round(stats.low))} gp`],
        ["Momentum (2nd half vs 1st half)", signed(stats.momentumPct)],
        ["Buy volume (bought)", formatFullGP(stats.buyVolume)],
        ["Sell volume (sold)", formatFullGP(stats.sellVolume)],
        ["Candles with trades", `${stats.pricedBars.toLocaleString()} of ${stats.totalBars.toLocaleString()}`],
        ["From", stamp(stats.from)],
        ["To", stamp(stats.to)],
      ]
    : [];
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Trend details"
      tabIndex={-1}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 px-3"
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          onClose();
        }
      }}
    >
      <div
        role="presentation"
        className="max-h-[90vh] w-full max-w-md overflow-y-auto rounded-xl border border-border bg-panel p-4 shadow-[0_14px_40px_rgba(0,0,0,0.3)]"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="mb-3 flex items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-rytext">Trend Details</h3>
          <button
            type="button"
            onClick={onClose}
            className="rounded border border-border px-2 py-1 text-xs text-muted transition hover:text-rytext"
          >
            Close
          </button>
        </div>
        <div className="mb-3 rounded-lg border border-border bg-panel2 px-3 py-2">
          <div className="text-[11px] uppercase tracking-wide text-muted">{itemName} · {windowLabel}</div>
          <div className={`text-base font-semibold ${tint}`}>{label || "No Trend"}</div>
          <div className="text-sm text-rytext">{action || "No signal"}</div>
        </div>
        {rows.length ? (
          <dl className="mb-3 divide-y divide-border rounded-lg border border-border bg-panel2 text-xs" data-testid="trend-stats">
            {rows.map(([name, value]) => (
              <div key={name} className="flex items-baseline justify-between gap-3 px-3 py-1.5">
                <dt className="text-muted">{name}</dt>
                <dd className="mono text-right text-rytext">{value}</dd>
              </div>
            ))}
          </dl>
        ) : (
          <p className="mb-3 rounded-lg border border-border bg-panel2 px-3 py-2 text-xs text-muted">Not enough priced candles in this window to compute a trend.</p>
        )}
        {marketTrend ? (
          <p className="mb-2 text-xs text-muted">
            Market-wide trend (all timeframes, from the live feed): <span className="text-rytext">{marketTrend.label}</span> · {marketTrend.action}
          </p>
        ) : null}
        <p className="text-[11px] leading-5 text-muted">
          How the label is set: the chart trend compares the first and latest mid price in this window. Up 2% or more is <b className="text-rytext">Bull</b>, down 2% or more
          is <b className="text-rytext">Bear</b>, anything in between is <b className="text-rytext">Side</b>. Change the timeframe under the chart to see the trend
          on a shorter or longer window.
        </p>
      </div>
    </div>
  );
}

function normalizeItemKey(value: string) {
  return String(value || "").toLowerCase().replace(/[^a-z0-9]/g, "");
}

function ItemIcon({ itemId, itemName, size = 24, fixed = false }: { itemId: number; itemName: string; size?: number; fixed?: boolean }) {
  // fixed: draw the sprite scaled into a size x size box (the 36x32 sprite shows at 2x for size 72) instead of at its own size
  return <ItemIconImg itemId={itemId} alt={itemName} size={size} style={fixed ? { width: size, height: size } : undefined} />;
}

function formatFullGP(value: number | null | undefined) {
  const safe = Number(value || 0);
  if (!Number.isFinite(safe)) {
    return "0";
  }
  return safe.toLocaleString();
}
