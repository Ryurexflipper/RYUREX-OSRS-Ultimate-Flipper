"use client";

import { SnowCap } from "@/components/christmas/ChristmasDecor";
import { ItemIconImg } from "@/components/shared/ItemIconImg";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Search, Shuffle, SlidersHorizontal, Star, Trash2 } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import { useItemList } from "@/features/items/useItemList";
import { useLivePrices } from "@/features/live-prices/useLivePrices";
import { hydrateDashboardLivePricePayload } from "@/features/shared/livePriceSync";
import { loadRemoteFavoritesState, saveRemoteFavoritesState } from "@/features/shared/userSync";
import { BankrollPresetStrip } from "@/features/shared/BankrollPresetStrip";
import { itemHref } from "@/components/shared/ItemLink";
import { TrendChartModal } from "@/components/shared/TrendChartModal";
import { TradeQualityBadge } from "@/features/shared/TradeQualityBadge";
import { usePresets, makePresetKey } from "@/features/shared/usePresets";
import { getBlocklist, getSyncedWebConfigFromVps } from "@/lib/api/dashboard";
import { isPrivateSliceSite } from "@/lib/siteMode";
import { MARKET_INDEXES, getItemTags, itemBelongsToIndex } from "@/lib/market-indexes";
import type { LivePriceRow } from "@/lib/schemas/live-prices";
import { cn } from "@/lib/utils/cn";
import { formatAge, formatGP, formatVolume } from "@/lib/utils/format";
import { useWorld } from "@/lib/world";

type SortKey =
  | "itemName"
  | "instabuyPrice"
  | "instasellPrice"
  | "buyTime"
  | "sellTime"
  | "margin"
  | "potentialProfit"
  | "marginVolume"
  | "volume24h"
  | "buyLimit"
  | "highAlch"
  | "trendLabel"
  | "updatedAt"
  | "tradeScore";
type SortDirection = "asc" | "desc";

/** Rows per page the user can pick; the choice is remembered in this browser. */
const PAGE_SIZES = [18, 25, 50, 100] as const;
const PAGE_SIZE_KEY = "ryurex_lp_page_size";
const MORE_FILTERS_KEY = "ryurex_lp_more_filters";
// Preset, filters and sort survive navigating to another page and back (this browser only).
const VIEW_STATE_KEY = "ryurex_lp_view_state:v1";

/**
 * Items that trade less than this per day are left out of the plain list: their prices are often hours or days old,
 * so their margins look large but rarely exist. The same floor as the "Whale Bank" and "Big Ticket Items" presets.
 */
export const THIN_VOLUME_24H = 100;

const DEFAULT_SORT: { key: SortKey; direction: SortDirection } = {
  key: "margin",
  direction: "desc",
};

/** The live prices table with its filters. Used by the dashboard; has no page chrome of its own. */
export function LivePricesPanel() {
  const queryClient = useQueryClient();
  const searchParams = useSearchParams();
  const { data, isLoading: isFetchingFirst, isError, error } = useLivePrices();
  // The server always renders the loading skeleton; if the query cache already holds data on the client (fast refresh,
  // client navigation) the first client render would differ and React reports a hydration mismatch. Show the skeleton
  // for the first client render too, then switch.
  const [mounted, setMounted] = useState(false);
  useEffect(() => {
    // Hydration guard: the server render has no prices; flip once after mount.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setMounted(true);
  }, []);
  const isLoading = isFetchingFirst || !mounted;
  const { data: itemList } = useItemList();
  const { presetMap, savePreset, deletePreset } = usePresets();
  const [savePresetOpen, setSavePresetOpen] = useState(false);
  const [savePresetName, setSavePresetName] = useState("");
  const { data: blocklistPayload } = useQuery({
    queryKey: ["blocklist"],
    queryFn: getBlocklist,
    staleTime: 30_000,
    refetchInterval: 60_000,
  });
  const { data: remoteFavorites = [], isFetched: favoritesHydrated } = useQuery<string[]>({
    queryKey: ["remote-favorites"],
    queryFn: loadRemoteFavoritesState,
    enabled: typeof window !== "undefined",
    // Favorites change on other pages, the plugin and the desktop app: refetch on mount, focus and every minute.
    staleTime: 15_000,
    refetchOnMount: "always",
    refetchOnWindowFocus: true,
    refetchInterval: 60_000,
    // placeholderData, not initialData: initialData + a never-stale query is "fresh" from the start and never loads.
    placeholderData: [],
  });

  const visibleItemList = useMemo(() => {
    const rows = Array.isArray(blocklistPayload?.rows) ? blocklistPayload.rows : [];
    const blockedIds = new Set<number>();
    const blockedNames = new Set<string>();
    rows.forEach((row) => {
      const data = row as Record<string, unknown>;
      const id = Number(data.id || 0);
      const name = String(data.name || "").trim().toLowerCase();
      if (id > 0) {
        blockedIds.add(id);
      }
      if (name) {
        blockedNames.add(name);
      }
    });
    return (itemList ?? []).filter((entry) => {
      const id = Number(entry.item_id || 0);
      const name = String(entry.name || "").trim().toLowerCase();
      return !blockedIds.has(id) && !blockedNames.has(name);
    });
  }, [blocklistPayload, itemList]);

  const itemUpstreamTags = useMemo(() => {
    const byName = new Map<string, string[]>();
    for (const entry of visibleItemList) {
      const key = String(entry.name || "").trim().toLowerCase();
      if (!key) {
        continue;
      }
      const tags = Array.isArray(entry.tags)
        ? entry.tags.map((tag) => String(tag || "").trim()).filter(Boolean)
        : [];
      byName.set(key, tags);
    }
    return byName;
  }, [visibleItemList]);

  const [query, setQuery] = useState("");
  const [showSearchResults, setShowSearchResults] = useState(false);
  const [showFilters, setShowFilters] = useState(false);
  // Rarely used filters live behind "More filters"; collapsed by default, remembered in this browser.
  const [showMoreFilters, setShowMoreFilters] = useState(false);
  useEffect(() => {
    try {
      // localStorage only exists in the browser, so the saved state is applied after hydration.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      if (window.localStorage.getItem(MORE_FILTERS_KEY) === "1") setShowMoreFilters(true);
    } catch {
      // storage unavailable: keep collapsed
    }
  }, []);
  function toggleMoreFilters() {
    setShowMoreFilters((current) => {
      const next = !current;
      try {
        window.localStorage.setItem(MORE_FILTERS_KEY, next ? "1" : "0");
      } catch {
        // storage unavailable: the choice just won't be remembered
      }
      return next;
    });
  }
  const [showThin, setShowThin] = useState(false);
  const world = useWorld();
  const [preset, setPreset] = useState("");
  const [membersOnly, setMembersOnly] = useState<"all" | "members" | "f2p">("all");
  const [minInstabuy, setMinInstabuy] = useState("");
  const [maxInstabuy, setMaxInstabuy] = useState("");
  const [minInstasell, setMinInstasell] = useState("");
  const [maxInstasell, setMaxInstasell] = useState("");
  const [minMargin, setMinMargin] = useState("");
  const [maxMargin, setMaxMargin] = useState("");
  const [minPotentialProfit, setMinPotentialProfit] = useState("");
  const [maxPotentialProfit, setMaxPotentialProfit] = useState("");
  const [minMarginVolume, setMinMarginVolume] = useState("");
  const [maxMarginVolume, setMaxMarginVolume] = useState("");
  const [minVolume, setMinVolume] = useState("");
  const [maxVolume, setMaxVolume] = useState("");
  const [minLimit, setMinLimit] = useState("");
  const [maxLimit, setMaxLimit] = useState("");
  const [minBuyAge, setMinBuyAge] = useState("");
  const [maxBuyAge, setMaxBuyAge] = useState("");
  const [minSellAge, setMinSellAge] = useState("");
  const [maxSellAge, setMaxSellAge] = useState("");
  const [filterTrendTone, setFilterTrendTone] = useState(""); // "bull"|"bear"|"side"|"" (empty=any)
  const [nowTs, setNowTs] = useState(() => Math.floor(Date.now() / 1000));
  const [sortKey, setSortKey] = useState<SortKey>(DEFAULT_SORT.key);
  const [sortDirection, setSortDirection] = useState<SortDirection>(DEFAULT_SORT.direction);
  const [trendModal, setTrendModal] = useState<{ itemId: number; itemName: string; label: string; action: string; tone: string; instabuyPrice: number; instasellPrice: number; avgHigh24h: number; avgLow24h: number } | null>(null);
  // Restore the last view (preset, filters, sort) after hydration; it wins over the synced VPS defaults.
  const restoredViewRef = useRef(false);
  const viewStateReadyRef = useRef(false);
  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(VIEW_STATE_KEY);
      if (raw) {
        const saved = JSON.parse(raw) as Record<string, unknown>;
        restoredViewRef.current = true;
        /* eslint-disable react-hooks/set-state-in-effect */
        if (typeof saved.preset === "string") setPreset(saved.preset);
        if (typeof saved.query === "string") setQuery(saved.query);
        if (typeof saved.membersOnly === "string") setMembersOnly(saved.membersOnly as typeof membersOnly);
        if (typeof saved.filterTrendTone === "string") setFilterTrendTone(saved.filterTrendTone);
        if (typeof saved.minInstabuy === "string") setMinInstabuy(saved.minInstabuy);
        if (typeof saved.maxInstabuy === "string") setMaxInstabuy(saved.maxInstabuy);
        if (typeof saved.minInstasell === "string") setMinInstasell(saved.minInstasell);
        if (typeof saved.maxInstasell === "string") setMaxInstasell(saved.maxInstasell);
        if (typeof saved.minMargin === "string") setMinMargin(saved.minMargin);
        if (typeof saved.maxMargin === "string") setMaxMargin(saved.maxMargin);
        if (typeof saved.minPotentialProfit === "string") setMinPotentialProfit(saved.minPotentialProfit);
        if (typeof saved.maxPotentialProfit === "string") setMaxPotentialProfit(saved.maxPotentialProfit);
        if (typeof saved.minMarginVolume === "string") setMinMarginVolume(saved.minMarginVolume);
        if (typeof saved.maxMarginVolume === "string") setMaxMarginVolume(saved.maxMarginVolume);
        if (typeof saved.minVolume === "string") setMinVolume(saved.minVolume);
        if (typeof saved.maxVolume === "string") setMaxVolume(saved.maxVolume);
        if (typeof saved.minLimit === "string") setMinLimit(saved.minLimit);
        if (typeof saved.maxLimit === "string") setMaxLimit(saved.maxLimit);
        if (typeof saved.minBuyAge === "string") setMinBuyAge(saved.minBuyAge);
        if (typeof saved.maxBuyAge === "string") setMaxBuyAge(saved.maxBuyAge);
        if (typeof saved.minSellAge === "string") setMinSellAge(saved.minSellAge);
        if (typeof saved.maxSellAge === "string") setMaxSellAge(saved.maxSellAge);
        if (typeof saved.showThin === "boolean") setShowThin(saved.showThin);
        if (typeof saved.showFilters === "boolean") setShowFilters(saved.showFilters);
        if (typeof saved.sortKey === "string") setSortKey(saved.sortKey as typeof sortKey);
        if (typeof saved.sortDirection === "string") setSortDirection(saved.sortDirection as typeof sortDirection);
        /* eslint-enable react-hooks/set-state-in-effect */
      }
    } catch {
      // storage unavailable or corrupt: start from defaults
    }
    viewStateReadyRef.current = true;
  }, []);
  useEffect(() => {
    if (!viewStateReadyRef.current) return;
    try {
      window.localStorage.setItem(VIEW_STATE_KEY, JSON.stringify({ preset, query, membersOnly, filterTrendTone, minInstabuy, maxInstabuy, minInstasell, maxInstasell, minMargin, maxMargin, minPotentialProfit, maxPotentialProfit, minMarginVolume, maxMarginVolume, minVolume, maxVolume, minLimit, maxLimit, minBuyAge, maxBuyAge, minSellAge, maxSellAge, showFilters, showThin, sortKey, sortDirection }));
    } catch {
      // storage unavailable: the view just won't be remembered
    }
  }, [preset, query, membersOnly, filterTrendTone, minInstabuy, maxInstabuy, minInstasell, maxInstasell, minMargin, maxMargin, minPotentialProfit, maxPotentialProfit, minMarginVolume, maxMarginVolume, minVolume, maxVolume, minLimit, maxLimit, minBuyAge, maxBuyAge, minSellAge, maxSellAge, showFilters, showThin, sortKey, sortDirection]);
  const selectedPreset = preset ? presetMap[preset] : undefined;
  const favorites = remoteFavorites;

  useEffect(() => {
    const intervalId = window.setInterval(() => {
      setNowTs(Math.floor(Date.now() / 1000));
    }, 60_000);

    return () => window.clearInterval(intervalId);
  }, []);

  function persistFavorites(next: string[]) {
    queryClient.setQueryData<string[]>(["remote-favorites"], next);
    void saveRemoteFavoritesState(next).catch(() => {
      // Ignore remote persistence failures; browser state stays usable.
    });
  }

  function toggleFavorite(itemName: string) {
    if (!favoritesHydrated) {
      return;
    }
    const next = favorites.includes(itemName)
      ? favorites.filter((name) => name !== itemName)
      : [...favorites, itemName];
    persistFavorites(next);
  }

  function resetFilters() {
    setPreset("");
    setQuery("");
    setMembersOnly("all");
    setFilterTrendTone("");
    setMinInstabuy("");
    setMaxInstabuy("");
    setMinInstasell("");
    setMaxInstasell("");
    setMinMargin("");
    setMaxMargin("");
    setMinPotentialProfit("");
    setMaxPotentialProfit("");
    setMinMarginVolume("");
    setMaxMarginVolume("");
    setMinVolume("");
    setMaxVolume("");
    setMinLimit("");
    setMaxLimit("");
    setMinBuyAge("");
    setMaxBuyAge("");
    setMinSellAge("");
    setMaxSellAge("");
    setShowThin(false);
    setSortKey(DEFAULT_SORT.key);
    setSortDirection(DEFAULT_SORT.direction);
  }

  // Restore the filters / preset / search saved in the user's synced profile, unless live rows already loaded
  // (the user has started working) or this is the private slice.
  const hasLoadedLiveRowsRef = useRef(false);
  useEffect(() => {
    if ((data?.length ?? 0) > 0) hasLoadedLiveRowsRef.current = true;
  }, [data]);
  useEffect(() => {
    if (isPrivateSliceSite()) return;
    void getSyncedWebConfigFromVps()
      .then((payload) => {
        if (hasLoadedLiveRowsRef.current || restoredViewRef.current) return;
        const livePrice = hydrateDashboardLivePricePayload(payload.live_price as Parameters<typeof hydrateDashboardLivePricePayload>[0]);
        if (livePrice.preset !== undefined) setPreset(livePrice.preset);
        if (livePrice.query !== undefined) setQuery(livePrice.query);
        if (livePrice.minInstabuy !== undefined) setMinInstabuy(livePrice.minInstabuy);
        if (livePrice.maxInstabuy !== undefined) setMaxInstabuy(livePrice.maxInstabuy);
        if (livePrice.minInstasell !== undefined) setMinInstasell(livePrice.minInstasell);
        if (livePrice.maxInstasell !== undefined) setMaxInstasell(livePrice.maxInstasell);
        if (livePrice.minMargin !== undefined) setMinMargin(livePrice.minMargin);
        if (livePrice.maxMargin !== undefined) setMaxMargin(livePrice.maxMargin);
        if (livePrice.minPotentialProfit !== undefined) setMinPotentialProfit(livePrice.minPotentialProfit);
        if (livePrice.maxPotentialProfit !== undefined) setMaxPotentialProfit(livePrice.maxPotentialProfit);
        if (livePrice.minMarginVolume !== undefined) setMinMarginVolume(livePrice.minMarginVolume);
        if (livePrice.maxMarginVolume !== undefined) setMaxMarginVolume(livePrice.maxMarginVolume);
        if (livePrice.minVolume !== undefined) setMinVolume(livePrice.minVolume);
        if (livePrice.maxVolume !== undefined) setMaxVolume(livePrice.maxVolume);
        if (livePrice.minLimit !== undefined) setMinLimit(livePrice.minLimit);
        if (livePrice.maxLimit !== undefined) setMaxLimit(livePrice.maxLimit);
        if (livePrice.minBuyAge !== undefined) setMinBuyAge(livePrice.minBuyAge);
        if (livePrice.maxBuyAge !== undefined) setMaxBuyAge(livePrice.maxBuyAge);
        if (livePrice.minSellAge !== undefined) setMinSellAge(livePrice.minSellAge);
        if (livePrice.maxSellAge !== undefined) setMaxSellAge(livePrice.maxSellAge);
      })
      .catch(() => {
        // Stay interactive even if profile sync is offline.
      });
  }, []);

  function applyPresetFilters(filters: import("@/features/shared/usePresets").PresetFilters) {
    if (filters.membersOnly && ["all", "members", "f2p"].includes(filters.membersOnly)) {
      setMembersOnly(filters.membersOnly as "all" | "members" | "f2p");
    }
    setMinInstabuy(filters.minInstabuy || "");
    setMaxInstabuy(filters.maxInstabuy || "");
    setMinInstasell(filters.minInstasell || "");
    setMaxInstasell(filters.maxInstasell || "");
    setMinMargin(filters.minMargin || "");
    setMaxMargin(filters.maxMargin || "");
    setMinPotentialProfit(filters.minPotentialProfit || "");
    setMaxPotentialProfit(filters.maxPotentialProfit || "");
    setMinMarginVolume(filters.minMarginVolume || "");
    setMaxMarginVolume(filters.maxMarginVolume || "");
    setMinVolume(filters.minVolume || "");
    setMaxVolume(filters.maxVolume || "");
    setMinLimit(filters.minLimit || "");
    setMaxLimit(filters.maxLimit || "");
    setMinBuyAge(filters.minBuyAge || "");
    setMaxBuyAge(filters.maxBuyAge || "");
    setMinSellAge(filters.minSellAge || "");
    setMaxSellAge(filters.maxSellAge || "");
    setFilterTrendTone(filters.trendTone || "");
  }

  function applyPreset(nextPreset: string) {
    resetFilters();
    setPreset(nextPreset);
    if (!nextPreset || nextPreset === "favorites") return;
    const config = presetMap[nextPreset];
    if (config) {
      applyPresetFilters(config.filters);
    }
  }

  async function commitSavePreset(name: string) {
    setSavePresetOpen(false);
    if (!name.trim()) return;
    const key = makePresetKey(name.trim());
    await savePreset(name.trim(), {
      membersOnly,
      trendTone: filterTrendTone || undefined,
      minInstabuy,
      maxInstabuy,
      minInstasell,
      maxInstasell,
      minMargin,
      maxMargin,
      minPotentialProfit,
      maxPotentialProfit,
      minMarginVolume,
      maxMarginVolume,
      minVolume,
      maxVolume,
      minLimit,
      maxLimit,
      minBuyAge,
      maxBuyAge,
      minSellAge,
      maxSellAge,
    });
    setPreset(key);
  }

  const normalizedQuery = query.trim().toLowerCase();
  const indexFilter = (searchParams.get("index") || "").trim();
  const tagFilter = (searchParams.get("tag") || "").trim().toLowerCase();
  const activeIndex = useMemo(
    () => MARKET_INDEXES.find((index) => index.id === indexFilter),
    [indexFilter],
  );

  // Only the plain list hides thin items. Anything the user picked (a search, preset, index, tag or own volume range)
  // shows every match, and Hardcore Worlds trade so little that the floor would hide most of the market.
  const thinFloorApplies =
    world === "main" && !preset && !normalizedQuery && !indexFilter && !tagFilter && !minVolume && !maxVolume;
  const matchingRows = [...(data ?? [])]
    .filter((row) => {
      if (indexFilter && !itemBelongsToIndex(row.itemName, indexFilter)) {
        return false;
      }

      if (tagFilter) {
        const upstreamTags = itemUpstreamTags.get(String(row.itemName || "").trim().toLowerCase()) || [];
        const tags = getItemTags(row.itemName, upstreamTags);
        if (!tags.some((tag) => tag.toLowerCase() === tagFilter)) {
          return false;
        }
      }

      if (normalizedQuery && !row.itemName.toLowerCase().includes(normalizedQuery)) {
        return false;
      }

      if (membersOnly === "members" && !row.members) {
        return false;
      }

      if (membersOnly === "f2p" && row.members) {
        return false;
      }

      if (filterTrendTone && row.trendTone !== filterTrendTone) {
        return false;
      }

      const buyAgeMinutes = row.buyTime > 0 ? Math.max(0, (nowTs - row.buyTime) / 60) : Number.POSITIVE_INFINITY;
      const sellAgeMinutes = row.sellTime > 0 ? Math.max(0, (nowTs - row.sellTime) / 60) : Number.POSITIVE_INFINITY;

      if (!inRange(row.instabuyPrice, minInstabuy, maxInstabuy)) {
        return false;
      }

      if (!inRange(row.instasellPrice, minInstasell, maxInstasell)) {
        return false;
      }

      if (!inRange(row.margin, minMargin, maxMargin)) {
        return false;
      }

      if (!inRange(row.potentialProfit, minPotentialProfit, maxPotentialProfit)) {
        return false;
      }

      if (!inRange(row.marginVolume, minMarginVolume, maxMarginVolume)) {
        return false;
      }

      if (!inRange(row.volume24h, minVolume, maxVolume)) {
        return false;
      }

      if (!inRange(row.buyLimit, minLimit, maxLimit)) {
        return false;
      }

      if (!inRange(buyAgeMinutes, minBuyAge, maxBuyAge)) {
        return false;
      }

      if (!inRange(sellAgeMinutes, minSellAge, maxSellAge)) {
        return false;
      }

      if (preset === "favorites" && !favorites.includes(row.itemName)) {
        return false;
      }

      return true;
    })
    .sort((left, right) => compareRows(left, right, sortKey, sortDirection));
  const thinCount = thinFloorApplies ? matchingRows.filter((row) => row.volume24h < THIN_VOLUME_24H).length : 0;
  const filteredRows =
    thinCount > 0 && !showThin ? matchingRows.filter((row) => row.volume24h >= THIN_VOLUME_24H) : matchingRows;

  // Paging: the full market is thousands of rows, so show one page at a time.
  const [pageSize, setPageSize] = useState<number>(PAGE_SIZES[0]);
  const [page, setPage] = useState(1);
  useEffect(() => {
    try {
      const saved = Number(window.localStorage.getItem(PAGE_SIZE_KEY));
      // localStorage only exists in the browser, so the saved size is applied after hydration.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      if ((PAGE_SIZES as readonly number[]).includes(saved)) setPageSize(saved);
    } catch {
      // storage unavailable: keep the default
    }
  }, []);
  const pageCount = Math.max(1, Math.ceil(filteredRows.length / pageSize));
  const safePage = Math.min(page, pageCount);
  const pageRows = filteredRows.slice((safePage - 1) * pageSize, safePage * pageSize);
  // A new filter, search, preset or sort starts again from page 1.
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setPage(1);
  }, [
    query, preset, showThin, membersOnly, filterTrendTone, indexFilter, tagFilter, sortKey, sortDirection, pageSize,
    minInstabuy, maxInstabuy, minInstasell, maxInstasell, minMargin, maxMargin, minPotentialProfit, maxPotentialProfit,
    minMarginVolume, maxMarginVolume, minVolume, maxVolume, minLimit, maxLimit, minBuyAge, maxBuyAge, minSellAge, maxSellAge,
  ]);

  const searchMatches = [...(data ?? [])]
    .filter((row) => !normalizedQuery || row.itemName.toLowerCase().includes(normalizedQuery))
    .sort((a, b) => b.margin - a.margin)
    .slice(0, 12);

  function handleSort(nextKey: SortKey) {
    if (sortKey === nextKey) {
      setSortDirection((current) => (current === "desc" ? "asc" : "desc"));
      return;
    }

    setSortKey(nextKey);
    setSortDirection(nextKey === "itemName" ? "asc" : "desc");
  }

  function openRandomItem() {
    if (!visibleItemList.length) {
      return;
    }
    const index = Math.floor(Math.random() * visibleItemList.length);
    const pick = visibleItemList[index];
    if (pick?.name) {
      window.open(itemHref(pick.name), "_blank", "noopener,noreferrer");
    }
  }

  function selectSearchItem(row: LivePriceRow) {
    setQuery(row.itemName);
    setShowSearchResults(false);
    window.open(itemHref(row.itemName), "_blank", "noopener,noreferrer");
  }

  return (
    <>
      <section className="mb-2">
        <div className="relative mx-auto max-w-[1100px] rounded-lg border border-border bg-panel px-2.5 py-1">
          <div className="flex items-center gap-2">
            <Search size={14} className="text-muted" />
            <input
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setShowSearchResults(true);
              }}
              onFocus={() => setShowSearchResults(true)}
              placeholder="Search item and open details"
              className="w-full border-0 bg-transparent text-sm text-rytext outline-none placeholder:text-muted"
            />
          </div>
          {showSearchResults && query.trim() ? (
            <div className="absolute left-0 right-0 top-[calc(100%+0.35rem)] z-30 max-h-64 overflow-y-auto rounded-xl border border-border bg-panel p-1.5 shadow-2xl">
              {searchMatches.map((row) => (
                <div key={`${row.itemId}-${row.updatedAt}`} className="theme-hover-bg flex items-center gap-2 rounded-lg px-2 py-1.5 transition">
                  <button
                    type="button"
                    onClick={() => selectSearchItem(row)}
                    className="flex min-w-0 flex-1 items-center gap-2 text-left"
                  >
                    <ItemIconImg
                      itemId={row.itemId}
                      alt={row.itemName}
                      size={20}
                      className="image-render-pixel rounded-[4px] border border-border object-contain"
                    />
                    <span className="truncate text-sm text-rytext">{row.itemName}</span>
                    <span className="mono ml-auto text-xs text-muted">{formatGP(row.margin)}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => toggleFavorite(row.itemName)}
                    className={cn(
                      "rounded-full p-1 transition",
                      favorites.includes(row.itemName) ? "text-[#d7b900]" : "text-muted hover:text-rytext",
                    )}
                    aria-label={`Toggle favorite ${row.itemName}`}
                  >
                    <Star size={14} fill={favorites.includes(row.itemName) ? "currentColor" : "none"} />
                  </button>
                </div>
              ))}
            </div>
          ) : null}
        </div>
      </section>

      <section className="christmas-snowy relative mb-3 rounded-xl border border-border bg-panel p-3 shadow-[0_14px_40px_rgba(0,0,0,0.24)]">
        <SnowCap />
        <div className="flex flex-col gap-2 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <h1 className="text-xl font-extrabold tracking-tight text-rytext">Live Prices</h1>
            <p className="mt-0.5 text-xs text-muted">
              Sort and filter the real OSRS latest feed merged with 24h averages and buy limits. Click any row to jump into the item page.{" "}
              <Link href="/methodology" className="text-accent underline-offset-2 hover:underline">
                How we calculate things ↗
              </Link>
            </p>
            {(activeIndex || tagFilter) ? (
              <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                {activeIndex ? (
                  <span className="rounded-full border border-accent bg-[rgba(77,163,255,0.12)] px-2 py-1 font-semibold text-accent">
                    Index: {activeIndex.title}
                  </span>
                ) : null}
                {tagFilter ? (
                  <span className="rounded-full border border-accent bg-[rgba(77,163,255,0.12)] px-2 py-1 font-semibold text-accent">
                    Tag: {tagFilter}
                  </span>
                ) : null}
                <Link href="/live-prices" className="rounded-full border border-border bg-panel2 px-2 py-1 font-semibold text-muted transition hover:text-rytext">
                  Clear route filter
                </Link>
              </div>
            ) : null}
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={openRandomItem}
              className="inline-flex h-7 items-center gap-1.5 rounded-md border border-border bg-panel2 px-2.5 text-xs font-medium text-muted transition hover:border-accent hover:text-rytext"
            >
              <Shuffle size={14} />
              Randomizer
            </button>
            <button
              type="button"
              onClick={() => setShowFilters((current) => !current)}
              className="inline-flex h-7 items-center gap-1.5 rounded-md border border-border bg-panel2 px-2.5 text-xs font-medium text-muted transition hover:border-accent hover:text-rytext"
            >
              <SlidersHorizontal size={14} />
              <span>{showFilters ? "Hide filters" : "Show filters"}</span>
            </button>
          </div>
        </div>

        <BankrollPresetStrip presetMap={presetMap} activePreset={preset} onSelect={applyPreset} />

        <div className="mt-2 grid items-stretch gap-1.5 lg:grid-cols-[minmax(0,1fr)_repeat(3,auto)]">
          <FilterField label="Strategy preset">
            <select
              value={Object.entries(presetMap).find(([k, e]) => k === preset && e.category !== "bankroll") ? preset : ""}
              onChange={(event) => applyPreset(event.target.value)}
              className="h-6 w-full border-0 bg-panel2 text-xs text-rytext outline-none"
              style={{ colorScheme: "dark" }}
            >
              <option value="">Strategy preset…</option>
              {Object.entries(presetMap)
                .filter(([, entry]) => entry.category !== "bankroll")
                .map(([key, entry]) => (
                  <option key={key} value={key}>{entry.label}</option>
                ))}
              <option value="favorites">Favorites</option>
            </select>
          </FilterField>

          <button
            type="button"
            onClick={() => {
              setSavePresetName(selectedPreset ? selectedPreset.label : "My Live Prices Preset");
              setSavePresetOpen(true);
            }}
            className="h-7 rounded-md border border-border bg-panel2 px-2.5 text-xs font-medium text-muted transition hover:border-accent hover:text-rytext"
          >
            Save Preset
          </button>

          {selectedPreset && !selectedPreset.builtIn ? (
            <button
              type="button"
              onClick={() => {
                void deletePreset(preset).then(() => setPreset(""));
              }}
              className="inline-flex h-7 items-center gap-1.5 rounded-md border border-bad/40 bg-panel2 px-2.5 text-xs font-medium text-bad transition hover:border-bad hover:text-bad"
              aria-label="Delete preset"
            >
              <Trash2 size={12} />
              Delete
            </button>
          ) : null}

          <button
            type="button"
            onClick={() => {
              resetFilters();
            }}
            className="h-7 rounded-md border border-border bg-panel2 px-2.5 text-xs font-medium text-muted transition hover:border-accent hover:text-rytext"
          >
            Reset
          </button>
        </div>

        {selectedPreset?.description ? (
          <div className="mt-2 rounded-lg border border-accent/25 bg-[rgba(77,163,255,0.08)] px-2.5 py-1.5 text-xs text-muted">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold uppercase tracking-[0.18em] text-accent">
                {selectedPreset.category === "bankroll" ? "Bankroll preset" : "Preset guide"}
              </span>
              {selectedPreset.bankMin !== undefined ? (
                <span className="rounded-full border border-border bg-panel2 px-2 py-0.5 font-semibold text-rytext">
                  {formatGP(selectedPreset.bankMin)}{selectedPreset.bankMax !== undefined ? `-${formatGP(selectedPreset.bankMax)}` : "+"} bank
                </span>
              ) : null}
            </div>
            <p className="mt-1 leading-snug text-rytext">{selectedPreset.description}</p>
            {selectedPreset.strategyBias ? (
              <p className="mt-1 leading-relaxed">
                <span className="font-semibold text-accent">Bias:</span> {selectedPreset.strategyBias}
              </p>
            ) : null}
          </div>
        ) : null}

        {showFilters ? (
          <div className="mt-2 grid grid-cols-2 gap-1.5 sm:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-6">
            <FilterField label="Audience">
              <select
                value={membersOnly}
                onChange={(event) => setMembersOnly(event.target.value as "all" | "members" | "f2p")}
                className="h-6 w-full border-0 bg-panel2 text-xs text-rytext outline-none"
                style={{ colorScheme: "dark" }}
              >
                <option value="all">All items</option>
                <option value="members">Members</option>
                <option value="f2p">F2P</option>
              </select>
            </FilterField>
            <RangeField label="Instabuy" min={minInstabuy} max={maxInstabuy} setMin={setMinInstabuy} setMax={setMaxInstabuy} integer />
            <RangeField label="Instasell" min={minInstasell} max={maxInstasell} setMin={setMinInstasell} setMax={setMaxInstasell} integer />
            <RangeField label="Margin" min={minMargin} max={maxMargin} setMin={setMinMargin} setMax={setMaxMargin} integer />
            <RangeField label="Volume" min={minVolume} max={maxVolume} setMin={setMinVolume} setMax={setMaxVolume} integer />
            <RangeField label="Limit" min={minLimit} max={maxLimit} setMin={setMinLimit} setMax={setMaxLimit} integer />
            {showMoreFilters ? (
              <>
                <RangeField
                  label="Profit"
                  min={minPotentialProfit}
                  max={maxPotentialProfit}
                  setMin={setMinPotentialProfit}
                  setMax={setMaxPotentialProfit}
                  integer
                />
                <RangeField
                  label="Marg x Vol"
                  min={minMarginVolume}
                  max={maxMarginVolume}
                  setMin={setMinMarginVolume}
                  setMax={setMaxMarginVolume}
                  integer
                />
                <RangeField label="High Time" min={minBuyAge} max={maxBuyAge} setMin={setMinBuyAge} setMax={setMaxBuyAge} integer />
                <RangeField
                  label="Low Time"
                  min={minSellAge}
                  max={maxSellAge}
                  setMin={setMinSellAge}
                  setMax={setMaxSellAge}
                  integer
                />
              </>
            ) : null}
            <div className="flex items-center gap-1.5 sm:col-span-3 lg:col-span-4 2xl:col-span-6">
              <button
                type="button"
                onClick={toggleMoreFilters}
                aria-expanded={showMoreFilters}
                className="h-7 rounded-md border border-border bg-panel2 px-2.5 text-xs font-medium text-muted transition hover:border-accent hover:text-rytext"
              >
                {showMoreFilters ? "Fewer filters" : "More filters"}
              </button>
              <button
                type="button"
                onClick={() => setShowFilters(false)}
                className="h-7 rounded-md border border-accent bg-panel2 px-3 text-xs font-semibold text-rytext transition hover:brightness-110"
              >
                Apply Filters
              </button>
            </div>
          </div>
        ) : null}
      </section>

      {isLoading ? (
        <div className="space-y-3">
          <Skeleton className="h-14 rounded-2xl bg-panel" />
          <Skeleton className="h-[520px] rounded-2xl bg-panel" />
        </div>
      ) : isError ? (
        <div className="rounded-2xl border border-bad/40 bg-[rgba(255,92,122,0.08)] p-5 text-sm text-rytext">
          Failed to load the live prices feed.
          <div className="mt-2 text-xs text-muted">{error instanceof Error ? error.message : "Unknown error"}</div>
        </div>
      ) : (
        <div className="overflow-hidden rounded-2xl border border-border bg-panel shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
        {thinCount > 0 ? (
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1 border-b border-border px-3 py-2 text-xs text-muted">
            <span>
              {showThin
                ? `Including ${thinCount.toLocaleString("en-US")} rarely traded items (24h volume under ${THIN_VOLUME_24H}). Their prices can be days old.`
                : `${thinCount.toLocaleString("en-US")} rarely traded items hidden (24h volume under ${THIN_VOLUME_24H}).`}
            </span>
            <button
              type="button"
              onClick={() => setShowThin((current) => !current)}
              className="font-semibold text-accent underline-offset-2 hover:underline"
            >
              {showThin ? "Hide them" : "Show them"}
            </button>
          </div>
        ) : null}
        {/* Phones (below 640px): one card per item instead of the wide table, so nothing needs a sideways swipe. */}
        <div className="space-y-2 p-2 sm:hidden" data-testid="live-prices-cards">
          <div className="flex items-center gap-2 rounded-xl border border-border bg-panel px-3 py-2 text-xs text-muted">
            <label htmlFor="lp-mobile-sort">Sort by</label>
            <select
              id="lp-mobile-sort"
              value={sortKey}
              onChange={(event) => handleSort(event.target.value as SortKey)}
              className="min-w-0 flex-1 rounded-lg border border-border bg-panel2 px-2 py-1 text-xs text-rytext"
            >
              <option value="margin">Margin after tax</option>
              <option value="potentialProfit">Potential profit</option>
              <option value="marginVolume">Margin x volume</option>
              <option value="volume24h">24h volume</option>
              <option value="instabuyPrice">Instabuy price</option>
              <option value="instasellPrice">Instasell price</option>
              <option value="itemName">Name</option>
              <option value="updatedAt">Updated</option>
            </select>
            <button
              type="button"
              onClick={() => setSortDirection((d) => (d === "desc" ? "asc" : "desc"))}
              className="rounded-lg border border-border bg-panel2 px-2 py-1 text-xs text-rytext"
              aria-label="Flip sort direction"
            >
              {sortDirection === "desc" ? "High to low" : "Low to high"}
            </button>
          </div>
          {pageRows.map((row) => {
            const isPositive = row.margin > 0;
            return (
              <div
                key={row.itemId}
                role="link"
                tabIndex={0}
                onClick={() => window.open(itemHref(row.itemName), "_blank", "noopener,noreferrer")}
                onKeyDown={(event) => {
                  if (event.key === "Enter") window.open(itemHref(row.itemName), "_blank", "noopener,noreferrer");
                }}
                className="theme-hover-bg cursor-pointer rounded-xl border border-border bg-panel px-3 py-2.5"
              >
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={(event) => {
                      event.stopPropagation();
                      toggleFavorite(row.itemName);
                    }}
                    className={cn("text-base leading-none", favorites.includes(row.itemName) ? "text-[#d7b900]" : "text-muted")}
                    aria-label={`Toggle favorite ${row.itemName}`}
                  >
                    ★
                  </button>
                  <ItemIcon itemId={row.itemId} itemName={row.itemName} />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm font-medium text-rytext">{row.itemName}</div>
                    <div className="text-[11px] text-muted">{row.members ? "Members" : "F2P"} · updated {formatAge(row.updatedAt)}</div>
                  </div>
                  <div className={cn("mono text-right text-sm font-semibold", isPositive ? "text-ok" : "text-rytext")}>
                    {formatGP(row.margin)}
                    <div className="text-[10px] font-normal text-muted">margin after tax</div>
                  </div>
                </div>
                <div className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
                  <div className="flex justify-between gap-2"><span className="text-muted">Instabuy</span><span className="mono text-rytext">{formatGP(row.instabuyPrice)}</span></div>
                  <div className="flex justify-between gap-2"><span className="text-muted">Instasell</span><span className="mono text-rytext">{formatGP(row.instasellPrice)}</span></div>
                  <div className="flex justify-between gap-2"><span className="text-muted">Potential</span><span className="mono text-muted">{formatGP(row.potentialProfit)}</span></div>
                  <div className="flex justify-between gap-2"><span className="text-muted">24h vol</span><span className="mono text-muted">{formatVolume(row.volume24h)}</span></div>
                  <div className="flex justify-between gap-2"><span className="text-muted">Limit</span><span className="mono text-muted">{row.buyLimit > 0 ? formatVolume(row.buyLimit) : "-"}</span></div>
                  <div className="flex justify-between gap-2"><span className="text-muted">High alch</span><span className="mono text-muted">{row.highAlch > 0 ? formatGP(row.highAlch) : "-"}</span></div>
                </div>
              </div>
            );
          })}
          {filteredRows.length === 0 ? (
            <p className="rounded-xl border border-border bg-panel px-3 py-6 text-center text-sm text-muted">No items matched the current filters.</p>
          ) : null}
        </div>
          <div className="hidden overflow-x-auto sm:block">
            <table className="w-full min-w-[1660px] border-collapse text-sm">
              <thead>
                <tr className="bg-panel2 text-xs font-semibold uppercase tracking-wide text-muted">
                  <th className="w-[56px] px-3 py-2 text-left" />
                  <SortableHeader label="Item" active={sortKey === "itemName"} direction={sortDirection} onClick={() => handleSort("itemName")} />
                  <SortableHeader
                    label="Instabuy"
                    align="right"
                    active={sortKey === "instabuyPrice"}
                    direction={sortDirection}
                    onClick={() => handleSort("instabuyPrice")}
                  />
                  <SortableHeader
                    label="Instasell"
                    align="right"
                    active={sortKey === "instasellPrice"}
                    direction={sortDirection}
                    onClick={() => handleSort("instasellPrice")}
                  />
                  <SortableHeader
                    label="Buy Time"
                    align="right"
                    active={sortKey === "buyTime"}
                    direction={sortDirection}
                    onClick={() => handleSort("buyTime")}
                  />
                  <SortableHeader
                    label="Sell Time"
                    align="right"
                    active={sortKey === "sellTime"}
                    direction={sortDirection}
                    onClick={() => handleSort("sellTime")}
                  />
                  <SortableHeader
                    label="Margin (after tax)"
                    align="right"
                    active={sortKey === "margin"}
                    direction={sortDirection}
                    onClick={() => handleSort("margin")}
                  />
                  <SortableHeader
                    label="Pot. Profit"
                    align="right"
                    active={sortKey === "potentialProfit"}
                    direction={sortDirection}
                    onClick={() => handleSort("potentialProfit")}
                  />
                  <SortableHeader
                    label="Marg x Vol"
                    align="right"
                    active={sortKey === "marginVolume"}
                    direction={sortDirection}
                    onClick={() => handleSort("marginVolume")}
                  />
                  <SortableHeader
                    label="Volume"
                    align="right"
                    active={sortKey === "volume24h"}
                    direction={sortDirection}
                    onClick={() => handleSort("volume24h")}
                  />
                  <SortableHeader
                    label="Limit"
                    align="right"
                    active={sortKey === "buyLimit"}
                    direction={sortDirection}
                    onClick={() => handleSort("buyLimit")}
                  />
                  <SortableHeader
                    label="HA Value"
                    align="right"
                    active={sortKey === "highAlch"}
                    direction={sortDirection}
                    onClick={() => handleSort("highAlch")}
                  />
                  <SortableHeader
                    label="Quality"
                    align="center"
                    active={sortKey === "tradeScore"}
                    direction={sortDirection}
                    onClick={() => handleSort("tradeScore")}
                  />
                  <SortableHeader
                    label="Trend"
                    align="center"
                    active={sortKey === "trendLabel"}
                    direction={sortDirection}
                    onClick={() => handleSort("trendLabel")}
                  />
                  <SortableHeader label="Updated" align="right" active={sortKey === "updatedAt"} direction={sortDirection} onClick={() => handleSort("updatedAt")} />
                </tr>
              </thead>
              <tbody>
                {pageRows.map((row) => {
                  const isPositive = row.margin > 0;
                  return (
                    <tr
                      key={row.itemId}
                      className="theme-hover-bg cursor-pointer border-t border-border transition-colors"
                      onClick={() => window.open(itemHref(row.itemName), "_blank", "noopener,noreferrer")}
                    >
                      <td className="pl-3 pr-5 py-2.5">
                        <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={(event) => {
                            event.stopPropagation();
                            toggleFavorite(row.itemName);
                          }}
                          className={cn("mr-2 text-lg leading-none", favorites.includes(row.itemName) ? "text-[#d7b900]" : "text-muted")}
                          aria-label={`Toggle favorite ${row.itemName}`}
                        >
                          ★
                        </button>
                        <ItemIcon itemId={row.itemId} itemName={row.itemName} />
                        </div>
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="font-medium text-rytext">{row.itemName}</div>
                        <div className="text-xs text-muted">{row.members ? "Members" : "F2P"}</div>
                      </td>
                      <td className="mono px-3 py-2.5 text-right">{formatGP(row.instabuyPrice)}</td>
                      <td className="mono px-3 py-2.5 text-right">{formatGP(row.instasellPrice)}</td>
                      <td className="px-3 py-2.5 text-right text-xs text-muted">{formatAge(row.buyTime)}</td>
                      <td className="px-3 py-2.5 text-right text-xs text-muted">{formatAge(row.sellTime)}</td>
                      <td className={cn("mono px-3 py-2.5 text-right font-semibold", isPositive ? "text-ok" : "text-rytext")}>
                        {formatGP(row.margin)}
                      </td>
                      <td className="mono px-3 py-2.5 text-right text-muted">{formatGP(row.potentialProfit)}</td>
                      <td className="mono px-3 py-2.5 text-right text-muted">{formatGP(row.marginVolume)}</td>
                      <td className="mono px-3 py-2.5 text-right text-muted">{formatVolume(row.volume24h)}</td>
                      <td className="mono px-3 py-2.5 text-right text-muted">{row.buyLimit > 0 ? formatVolume(row.buyLimit) : "-"}</td>
                      <td className="mono px-3 py-2.5 text-right text-muted">{row.highAlch > 0 ? formatGP(row.highAlch) : "-"}</td>
                      <td className="px-3 py-2.5 text-center">
                        <TradeQualityBadge
                          grade={row.tradeGrade as "S" | "A" | "B" | "C" | "D"}
                          score={row.tradeScore}
                          rationale={row.rationale}
                        />
                      </td>
                      <td className="px-3 py-2.5 text-center">
                        <TrendTag
                          label={row.trendLabel}
                          action={row.trendAction}
                          tone={row.trendTone}
                          onClick={(event) => {
                            event.stopPropagation();
                            setTrendModal({
                              itemId: row.itemId,
                              itemName: row.itemName,
                              label: row.trendLabel,
                              action: row.trendAction,
                              tone: row.trendTone,
                              instabuyPrice: row.instabuyPrice,
                              instasellPrice: row.instasellPrice,
                              avgHigh24h: row.avgHigh24h,
                              avgLow24h: row.avgLow24h,
                            });
                          }}
                        />
                      </td>
                      <td className="min-w-[80px] whitespace-nowrap px-3 py-2.5 text-right text-xs text-muted">{formatAge(row.updatedAt)}</td>
                    </tr>
                  );
                })}

                {filteredRows.length === 0 ? (
                  <tr>
                    <td colSpan={15} className="px-3 py-8 text-center text-sm text-muted">
                      No items matched the current filters.
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border px-3 py-2.5 text-sm text-muted" data-testid="lp-pager">
            <span>{filteredRows.length.toLocaleString()} filtered rows</span>
            <div className="flex flex-wrap items-center gap-4">
              <label className="flex items-center gap-1.5 text-xs">
                Show
                <select
                  aria-label="Rows per page"
                  value={pageSize}
                  onChange={(event) => {
                    const next = Number(event.target.value);
                    setPageSize(next);
                    try {
                      window.localStorage.setItem(PAGE_SIZE_KEY, String(next));
                    } catch {
                      // storage unavailable: the choice just won't be remembered
                    }
                  }}
                  className="rounded-md border border-border bg-panel2 px-2 py-1 text-rytext"
                >
                  {PAGE_SIZES.map((size) => (
                    <option key={size} value={size}>{size}</option>
                  ))}
                </select>
                per page
              </label>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setPage(Math.max(1, safePage - 1))}
                  disabled={safePage <= 1}
                  className="rounded-lg border border-border bg-panel px-3 py-1.5 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  Prev
                </button>
                <span>Page {safePage} / {pageCount}</span>
                <button
                  type="button"
                  onClick={() => setPage(Math.min(pageCount, safePage + 1))}
                  disabled={safePage >= pageCount}
                  className="rounded-lg border border-border bg-panel px-3 py-1.5 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
      {trendModal !== null ? (
        <TrendChartModal
          itemId={trendModal.itemId}
          itemName={trendModal.itemName}
          onClose={() => setTrendModal(null)}
          header={<TrendHeader itemName={trendModal.itemName} label={trendModal.label} tone={trendModal.tone} />}
          stats={
            <TrendStatsGrid
              tone={trendModal.tone}
              instabuyPrice={trendModal.instabuyPrice}
              instasellPrice={trendModal.instasellPrice}
              avgHigh24h={trendModal.avgHigh24h}
              avgLow24h={trendModal.avgLow24h}
            />
          }
        />
      ) : null}
      {savePresetOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Save preset"
          tabIndex={-1}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60"
          onClick={() => setSavePresetOpen(false)}
          onKeyDown={(e) => { if (e.key === "Escape") setSavePresetOpen(false); }}
        >
          <div
            role="presentation"
            className="w-80 rounded-xl border border-border bg-panel p-5 shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <p className="mb-3 text-sm font-semibold text-rytext">Save preset</p>
            <input
              autoFocus
              className="mb-4 w-full rounded-md border border-border bg-panel2 px-3 py-2 text-sm text-rytext outline-none focus:border-accent"
              value={savePresetName}
              onChange={(e) => setSavePresetName(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") void commitSavePreset(savePresetName);
                if (e.key === "Escape") setSavePresetOpen(false);
              }}
              placeholder="Preset name"
            />
            <div className="flex justify-end gap-2">
              <button
                className="rounded-md px-3 py-1.5 text-xs text-muted hover:text-rytext"
                onClick={() => setSavePresetOpen(false)}
              >
                Cancel
              </button>
              <button
                className="rounded-md bg-accent px-3 py-1.5 text-xs font-semibold text-white hover:opacity-90"
                onClick={() => void commitSavePreset(savePresetName)}
              >
                Save
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

const TREND_EXPLANATIONS: Record<string, string> = {
  Bull: "The current mid price is MORE THAN 1% above the 24-hour average. This suggests upward price momentum — buyers are currently more aggressive than sellers. On the buy side, this means demand is increasing and fill rates may be faster, but you may pay a premium. On the sell side, this is a good signal to sell now while prices are elevated.",
  Bear: "The current mid price is MORE THAN 1% below the 24-hour average. This signals downward price pressure — more sellers than buyers or decreasing demand. On the buy side, you may get a better deal by waiting for stabilisation. On the sell side, exercise caution — selling now may yield less than usual. Consider holding if the trend is short-lived.",
  Side: "The current mid price is within ±1% of the 24-hour average. The market is balanced with no strong directional momentum. This is the neutral / steady-state zone — typical for liquid items. A safe time to both buy and sell without concern about getting an unusually good or bad deal.",
  "No Trend": "Insufficient price data to calculate a trend direction. This usually means the item had no recent trades in the data window, or is very low volume. Proceed with extra caution.",
};

function trendToneClass(tone: string) {
  return tone === "bull"
    ? "border-[rgba(0,204,102,0.35)] bg-[rgba(0,204,102,0.10)] text-[#8ff0b8]"
    : tone === "bear"
      ? "border-[rgba(255,77,77,0.35)] bg-[rgba(255,77,77,0.10)] text-[#ff9a9a]"
      : tone === "side"
        ? "border-[rgba(255,204,0,0.35)] bg-[rgba(255,204,0,0.10)] text-[#ffe485]"
        : "border-border bg-panel2 text-muted";
}

function TrendHeader({ itemName, label, tone }: { itemName: string; label: string; tone: string }) {
  return (
    <div className="mb-4 flex flex-col items-center text-center">
      <div className={cn("mb-3 inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-sm font-semibold", trendToneClass(tone))}>
        {label || "No Trend"}
      </div>
      <h3 className="mb-1 text-base font-bold text-rytext">{itemName}</h3>
      <p className="text-sm text-muted leading-relaxed">{TREND_EXPLANATIONS[label] ?? TREND_EXPLANATIONS["No Trend"]}</p>
    </div>
  );
}

function TrendStatsGrid({
  tone,
  instabuyPrice,
  instasellPrice,
  avgHigh24h,
  avgLow24h,
}: {
  tone: string;
  instabuyPrice: number;
  instasellPrice: number;
  avgHigh24h: number;
  avgLow24h: number;
}) {
  const currentMid = instabuyPrice > 0 && instasellPrice > 0 ? (instabuyPrice + instasellPrice) / 2 : 0;
  const avgMid = avgHigh24h > 0 && avgLow24h > 0 ? (avgHigh24h + avgLow24h) / 2 : 0;
  const changePct = currentMid > 0 && avgMid > 0 ? ((currentMid - avgMid) / avgMid) * 100 : 0;
  const changeColor = tone === "bull" ? "text-[#8ff0b8]" : tone === "bear" ? "text-[#ff9a9a]" : "text-rytext";

  return (
    <div className="grid grid-cols-2 gap-2 text-xs">
      <div className="rounded-lg border border-border bg-panel2 px-3 py-2 text-center">
        <div className="text-muted">Price change vs 24h avg</div>
        <div className={cn("mt-0.5 text-base font-bold tabular-nums", changeColor)}>{changePct >= 0 ? "+" : ""}{changePct.toFixed(2)}%</div>
      </div>
      <div className="rounded-lg border border-border bg-panel2 px-3 py-2 text-center">
        <div className="text-muted">Current mid price</div>
        <div className="mt-0.5 font-semibold tabular-nums text-rytext">{currentMid > 0 ? Math.round(currentMid).toLocaleString() : "—"} gp</div>
      </div>
      <div className="rounded-lg border border-border bg-panel2 px-3 py-2 text-center">
        <div className="text-muted">Current bid / ask</div>
        <div className="mt-0.5 tabular-nums text-rytext">{instasellPrice > 0 ? instasellPrice.toLocaleString() : "—"} / {instabuyPrice > 0 ? instabuyPrice.toLocaleString() : "—"}</div>
      </div>
      <div className="rounded-lg border border-border bg-panel2 px-3 py-2 text-center">
        <div className="text-muted">24h avg bid / ask</div>
        <div className="mt-0.5 tabular-nums text-rytext">{avgLow24h > 0 ? avgLow24h.toLocaleString() : "—"} / {avgHigh24h > 0 ? avgHigh24h.toLocaleString() : "—"}</div>
      </div>
      <div className="rounded-lg border border-border bg-panel2 px-3 py-2 col-span-2 text-center">
        <div className="text-muted">24h avg mid price</div>
        <div className="mt-0.5 font-semibold tabular-nums text-rytext">{avgMid > 0 ? Math.round(avgMid).toLocaleString() : "—"} gp</div>
      </div>
    </div>
  );
}

function FilterField({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <label className="block rounded-md border border-border bg-panel2 px-2 py-1">
      <span className="mb-0.5 block text-xs font-semibold uppercase tracking-wide text-muted">{label}</span>
      {children}
    </label>
  );
}

function SortableHeader({
  label,
  active,
  direction,
  onClick,
  align = "left",
}: {
  label: string;
  active: boolean;
  direction: SortDirection;
  onClick: () => void;
  align?: "left" | "right" | "center";
}) {
  return (
    <th className={cn("px-3 py-2", align === "right" ? "text-right" : align === "center" ? "text-center" : "text-left")}>
      <button
        type="button"
        onClick={onClick}
        className={cn(
          "inline-flex items-center gap-1 transition-colors hover:text-rytext",
          align === "right" ? "justify-end" : align === "center" ? "justify-center" : "justify-start",
          active ? "text-rytext" : "text-muted",
        )}
      >
        <span>{label}</span>
        <span className="mono text-[10px]">{active ? (direction === "desc" ? "▼" : "▲") : "·"}</span>
      </button>
    </th>
  );
}

function compareRows(left: LivePriceRow, right: LivePriceRow, key: SortKey, direction: SortDirection) {
  const multiplier = direction === "desc" ? -1 : 1;

  if (key === "itemName") {
    return left.itemName.localeCompare(right.itemName) * multiplier;
  }

  if (key === "trendLabel") {
    return (trendRank(left.trendTone) - trendRank(right.trendTone)) * multiplier;
  }

  return ((left[key] as number) - (right[key] as number)) * multiplier;
}

function trendRank(tone: string) {
  if (tone === "bull") {
    return 3;
  }
  if (tone === "side") {
    return 2;
  }
  if (tone === "bear") {
    return 1;
  }
  return 0;
}

function parseFilter(value: string) {
  const s = String(value ?? "").trim();
  if (!s) {
    return undefined;
  }
  const parsed = Number(s);
  return Number.isFinite(parsed) ? parsed : undefined;
}

function inRange(value: number, minRaw: string, maxRaw: string) {
  const min = parseFilter(minRaw);
  const max = parseFilter(maxRaw);

  if (min !== undefined && value < min) {
    return false;
  }

  if (max !== undefined && value > max) {
    return false;
  }

  return true;
}

function sanitizeNumericInput(value: string, integer: boolean) {
  const cleaned = value.replace(integer ? /[^\d]/g : /[^\d.]/g, "");
  if (!integer) {
    const [head, ...rest] = cleaned.split(".");
    if (rest.length === 0) {
      return cleaned;
    }
    return `${head}.${rest.join("")}`;
  }
  return cleaned;
}

function RangeField({
  label,
  min,
  max,
  setMin,
  setMax,
  integer,
}: {
  label: string;
  min: string;
  max: string;
  setMin: (value: string) => void;
  setMax: (value: string) => void;
  integer: boolean;
}) {
  return (
    <div className="rounded-md border border-border bg-panel2 px-2 py-1">
      <span className="mb-0.5 block text-xs font-semibold uppercase tracking-wide text-muted">{label}</span>
      <div className="grid grid-cols-2 gap-1.5">
        <input
          value={min}
          onChange={(event) => setMin(sanitizeNumericInput(event.target.value, integer))}
          placeholder="Min"
          className="mono w-full h-6 rounded border border-border bg-transparent px-1.5 text-xs text-rytext outline-none"
          inputMode={integer ? "numeric" : "decimal"}
        />
        <input
          value={max}
          onChange={(event) => setMax(sanitizeNumericInput(event.target.value, integer))}
          placeholder="Max"
          className="mono w-full h-6 rounded border border-border bg-transparent px-1.5 text-xs text-rytext outline-none"
          inputMode={integer ? "numeric" : "decimal"}
        />
      </div>
    </div>
  );
}

function ItemIcon({ itemId, itemName }: { itemId: number; itemName: string }) {
  return <ItemIconImg itemId={itemId} alt={itemName} size={40} />;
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
  onClick?: (event: React.MouseEvent<HTMLButtonElement>) => void;
}) {
  const toneClass = tone === "bull"
    ? "border-[rgba(0,204,102,0.35)] bg-[rgba(0,204,102,0.10)] text-[#8ff0b8]"
    : tone === "bear"
      ? "border-[rgba(255,77,77,0.35)] bg-[rgba(255,77,77,0.10)] text-[#ff9a9a]"
      : tone === "side"
        ? "border-[rgba(255,204,0,0.35)] bg-[rgba(255,204,0,0.10)] text-[#ffe485]"
        : "border-border bg-panel2 text-muted";
  const classes = cn("inline-flex w-30 flex-col items-center rounded-lg border px-2 py-1 text-center text-[11px] leading-tight", toneClass, onClick ? "cursor-pointer transition hover:border-accent" : "");
  if (onClick) {
    return (
      <button type="button" onClick={onClick} className={classes}>
        <span>{label || "No Trend"}</span>
        <span className="opacity-75">{action || "No signal"}</span>
      </button>
    );
  }
  return <span className={classes}><span>{label || "No Trend"}</span><span className="opacity-75">{action || "No signal"}</span></span>;
}
