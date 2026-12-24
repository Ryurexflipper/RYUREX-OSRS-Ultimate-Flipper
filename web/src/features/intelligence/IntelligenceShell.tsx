"use client";

import { useStackTableLabels } from "@/lib/hooks/useStackTableLabels";
import Image from "next/image";
import { ItemIconImg } from "@/components/shared/ItemIconImg";
import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { EyeOff, ChevronDown, ChevronRight, RefreshCw } from "lucide-react";
import { Shell } from "@/components/layout/Shell";
import { ClientUnixTime } from "@/components/ui/ClientUnixTime";
import { Skeleton } from "@/components/ui/skeleton";
import { ItemLink } from "@/components/shared/ItemLink";
import { TrendChartModal } from "@/components/shared/TrendChartModal";
import { DEFAULT_POTION_SHARE, POTION_SHARE_OPTIONS, useIntelligence } from "@/hooks/useIntelligence";
import { useItemList } from "@/features/items/useItemList";
import { applyHidden, loadHidden, saveHidden, toggleHidden, type HiddenMap } from "./hiddenRows";
import { getIntelligenceState, setIntelligenceState, type IntelligenceStatePayload } from "@/lib/api/dashboard";
import { cn } from "@/lib/utils/cn";

type IntelligenceTab = "potions-saplings" | "potion-decant" | "sets-godswords" | "crafting" | "high-alch" | "herblore";
type IntelligenceRow = Record<string, unknown>;
type ThresholdState = Record<string, { minProfit: number; minRoi: number }>;

const EMPTY_THRESHOLD = { minProfit: 0, minRoi: 0 };

const TAB_LABELS: Array<{ id: IntelligenceTab; label: string }> = [
  { id: "potions-saplings", label: "Potions & Saplings" },
  { id: "potion-decant", label: "Potion Decant" },
  { id: "sets-godswords", label: "Sets & Godswords" },
  { id: "crafting", label: "Crafting" },
  { id: "high-alch", label: "High Alch" },
  { id: "herblore", label: "Herblore" },
];

function currentEpochSeconds(): number {
  return Math.floor(Date.now() / 1000);
}

export function IntelligenceShell() {
  const { data: itemList = [] } = useItemList();
  const [activeTab, setActiveTab] = useState<IntelligenceTab>("potions-saplings");
  const [search, setSearch] = useState("");
  const [thresholdOverrides, setThresholdOverrides] = useState<ThresholdState>({});
  const [trendModal, setTrendModal] = useState<{ itemId: number; itemName: string; trend: Record<string, unknown> } | null>(null);
  const hasHydratedStateRef = useRef(false);

  useEffect(() => {
    let cancelled = false;
    void getIntelligenceState()
      .then((state) => {
        if (cancelled) return;
        const payload = state as IntelligenceStatePayload;
        if (payload.activeTab && TAB_LABELS.some((tab) => tab.id === payload.activeTab)) {
          setActiveTab(payload.activeTab as IntelligenceTab);
        }
        if (typeof payload.search === "string") {
          setSearch(payload.search);
        }
        if (payload.thresholdOverrides && typeof payload.thresholdOverrides === "object") {
          setThresholdOverrides(payload.thresholdOverrides as ThresholdState);
        }
      })
      .catch(() => {
        // Keep the page interactive even if state sync is offline.
      })
      .finally(() => {
        if (!cancelled) hasHydratedStateRef.current = true;
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!hasHydratedStateRef.current) return;
    const timeoutId = setTimeout(() => {
      void setIntelligenceState({ activeTab, search, thresholdOverrides }).catch(() => {
        // Best-effort sync; local state remains the source of truth.
      });
    }, 800);
    return () => clearTimeout(timeoutId);
  }, [activeTab, search, thresholdOverrides]);

  const [potionShare, setPotionShare] = useState<number>(() => {
    if (typeof window === "undefined") return DEFAULT_POTION_SHARE;
    const saved = Number(window.localStorage.getItem("ryurex_potion_share"));
    return (POTION_SHARE_OPTIONS as readonly number[]).includes(saved) ? saved : DEFAULT_POTION_SHARE;
  });
  const intelligenceQuery = useIntelligence(potionShare);

  // "Hide for 4 hours" is kept in this browser only (nothing is stored on the server), so it is per user.
  const [nowSec, setNowSec] = useState(() => Math.floor(Date.now() / 1000));
  const [hiddenMap, setHiddenMap] = useState<HiddenMap>(() => loadHidden(Math.floor(Date.now() / 1000)));
  useEffect(() => {
    const timer = window.setInterval(() => setNowSec(Math.floor(Date.now() / 1000)), 30_000);
    return () => window.clearInterval(timer);
  }, []);

  const defaultThresholds = useMemo<ThresholdState>(() => {
    const defaults = asRecord(intelligenceQuery.data?.defaults);
    return {
      potions: Object.keys(defaults).length ? thresholdFrom(defaults.potions) : EMPTY_THRESHOLD,
      saplings: Object.keys(defaults).length ? thresholdFrom(defaults.saplings) : EMPTY_THRESHOLD,
      decants: Object.keys(defaults).length ? thresholdFrom(defaults.decants) : EMPTY_THRESHOLD,
      "sets-godswords": Object.keys(defaults).length ? thresholdFrom(defaults["sets-godswords"]) : EMPTY_THRESHOLD,
      crafting: Object.keys(defaults).length ? thresholdFrom(defaults.crafting) : EMPTY_THRESHOLD,
      "high-alch": Object.keys(defaults).length ? thresholdFrom(defaults["high-alch"]) : EMPTY_THRESHOLD,
      herblore: Object.keys(defaults).length ? thresholdFrom(defaults.herblore) : EMPTY_THRESHOLD,
    };
  }, [intelligenceQuery.data]);

  const thresholds = useMemo<ThresholdState>(() => ({
    ...defaultThresholds,
    ...thresholdOverrides,
  }), [defaultThresholds, thresholdOverrides]);

  const legend = asRecord(intelligenceQuery.data?.legend);
  const potions = useMemo(() => applyHidden(filterRows(asRows(intelligenceQuery.data?.potions), search, thresholds.potions), "potions", hiddenMap, nowSec), [intelligenceQuery.data, search, thresholds, hiddenMap, nowSec]);
  const decants = useMemo(() => applyHidden(filterRows(asRows(intelligenceQuery.data?.decants), search, thresholds.decants), "decants", hiddenMap, nowSec), [intelligenceQuery.data, search, thresholds, hiddenMap, nowSec]);
  const saplings = useMemo(() => applyHidden(filterRows(asRows(intelligenceQuery.data?.saplings), search, thresholds.saplings), "saplings", hiddenMap, nowSec), [intelligenceQuery.data, search, thresholds, hiddenMap, nowSec]);
  const conversions = useMemo(() => applyHidden(filterRows(asRows(intelligenceQuery.data?.sets_godswords), search, thresholds["sets-godswords"]), "sets-godswords", hiddenMap, nowSec), [intelligenceQuery.data, search, thresholds, hiddenMap, nowSec]);
  const splitSets = useMemo(() => {
    return conversions.filter((row) => {
      const type = getString(row, "type").toLowerCase();
      return type.includes("set") || !type.includes("godsword");
    });
  }, [conversions]);
  const godswords = useMemo(() => {
    return conversions.filter((row) => {
      const type = getString(row, "type").toLowerCase();
      return type.includes("godsword");
    });
  }, [conversions]);
  const crafting = useMemo(() => applyHidden(filterRows(asRows(intelligenceQuery.data?.crafting), search, thresholds.crafting), "crafting", hiddenMap, nowSec), [intelligenceQuery.data, search, thresholds, hiddenMap, nowSec]);
  const highAlch = useMemo(() => applyHidden(filterRows(asRows(intelligenceQuery.data?.high_alch), search, thresholds["high-alch"]), "high-alch", hiddenMap, nowSec), [intelligenceQuery.data, search, thresholds, hiddenMap, nowSec]);
  const herblore = useMemo(() => applyHidden(filterRows(asRows(intelligenceQuery.data?.herblore), search, thresholds.herblore), "herblore", hiddenMap, nowSec), [intelligenceQuery.data, search, thresholds, hiddenMap, nowSec]);

  const generatedAt = Number(intelligenceQuery.data?.generated_at || 0);
  const itemIdByName = useMemo(() => {
    const map = new Map<string, number>();
    for (const item of itemList) {
      const key = normalizeItemKey(String(item?.name || ""));
      const id = Number(item?.item_id || 0);
      if (key && id > 0) {
        map.set(key, id);
      }
    }
    return map;
  }, [itemList]);
  const itemNameById = useMemo(() => {
    const map = new Map<number, string>();
    for (const item of itemList) {
      const id = Number(item?.item_id || 0);
      const name = String(item?.name || "").trim();
      if (id > 0 && name) {
        map.set(id, name);
      }
    }
    return map;
  }, [itemList]);

  function updateThreshold(key: string, field: "minProfit" | "minRoi", value: number) {
    setThresholdOverrides((current) => ({
      ...current,
      [key]: {
        minProfit: current[key]?.minProfit ?? thresholds[key]?.minProfit ?? 0,
        minRoi: current[key]?.minRoi ?? thresholds[key]?.minRoi ?? 0,
        [field]: Number.isFinite(value) ? value : 0,
      },
    }));
  }

  function handleRowAction(category: string, row: IntelligenceRow) {
    const key = getString(row, "key");
    if (!key) {
      return;
    }
    const now = currentEpochSeconds();
    setHiddenMap((current) => {
      const next = toggleHidden(current, category, key, now);
      saveHidden(next);
      return next;
    });
    setNowSec(now);
  }

  return (
    <Shell>
      <section className="mb-5 rounded-[1.5rem] border border-border bg-panel p-6 shadow-[0_14px_40px_rgba(0,0,0,0.24)]">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-3xl font-extrabold tracking-tight">Market Intelligence</h1>
            <p className="mt-2 max-w-3xl text-sm text-muted">
              Conversion intelligence with trend-aware actions, a 4-hour hide you can undo, kept in your own browser, and category-level filters that mirror the desktop semantics.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void intelligenceQuery.refetch()}
            className="inline-flex items-center gap-2 rounded-lg border border-border bg-panel2 px-3 py-2 text-xs font-medium text-rytext transition hover:border-accent"
          >
            <RefreshCw size={14} className={intelligenceQuery.isFetching ? "animate-spin" : ""} />
            Refresh
          </button>
        </div>

        <div className="mt-4 grid gap-3 md:grid-cols-4">
          <LegendCard tone="bull" text={getString(legend, "bull") || "Bull = BUY side"} />
          <LegendCard tone="bear" text={getString(legend, "bear") || "Bear = SELL side / caution"} />
          <LegendCard tone="side" text={getString(legend, "side") || "Side = HOLD / neutral"} />
          <LegendCard tone="none" text={getString(legend, "none") || "No Trend = no momentum signal"} />
        </div>

        <div className="mt-4 grid gap-3 lg:grid-cols-[1.4fr_1fr_auto]">
          <label className="rounded-xl border border-border bg-panel2 px-3 py-2 text-xs text-muted">
            Search
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Filter by item, recipe, component, or type"
              className="mt-1 block w-full bg-transparent text-sm text-rytext outline-none placeholder:text-muted"
            />
          </label>
          <ThresholdControls
            threshold={thresholds[thresholdKeyForTab(activeTab)]}
            onProfitChange={(value) => updateThreshold(thresholdKeyForTab(activeTab), "minProfit", value)}
            onRoiChange={(value) => updateThreshold(thresholdKeyForTab(activeTab), "minRoi", value)}
          />
          <div className="rounded-xl border border-border bg-panel2 px-3 py-2 text-xs text-muted">
            Updated
            <div className="mt-1 text-sm font-semibold text-rytext"><ClientUnixTime unixTs={generatedAt} kind="time" empty="Waiting" /></div>
          </div>
        </div>
      </section>

      <div className="mb-4 flex flex-wrap gap-2">
        {TAB_LABELS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setActiveTab(tab.id)}
            className={cn(
              "rounded-full border px-3 py-2 text-xs font-semibold transition",
              activeTab === tab.id ? "border-accent bg-[rgba(77,163,255,0.16)] text-rytext" : "border-border bg-panel2 text-muted hover:text-rytext",
            )}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {intelligenceQuery.isLoading ? (
        <div className="space-y-3">
          <Skeleton className="h-24 rounded-2xl bg-panel" />
          <Skeleton className="h-[520px] rounded-2xl bg-panel" />
        </div>
      ) : intelligenceQuery.isError ? (
        <div className="rounded-2xl border border-border bg-panel p-6 text-sm text-muted">Failed to load intelligence. Check the local API runtime and refresh.</div>
      ) : activeTab === "potions-saplings" ? (
        <div className="space-y-5">
          <IntelligenceTableCard
            title="Potions"
            subtitle={`${potions.length.toLocaleString()} profitable potions, buy (3) and sell (4). Margin per flip is one potion sold, after tax. Profit 4h and day plan to take ${potionShare}% of the traded volume (capped by the buy limit).`}
            headerExtra={
              <label className="flex items-center gap-2 text-xs text-muted">
                Volume share
                <select
                  value={potionShare}
                  onChange={(e) => {
                    const next = Number(e.target.value);
                    setPotionShare(next);
                    try { window.localStorage.setItem("ryurex_potion_share", String(next)); } catch { /* storage blocked: the choice lasts this visit */ }
                  }}
                  className="rounded-md border border-border bg-panel px-2 py-1 text-rytext"
                >
                  {POTION_SHARE_OPTIONS.map((o) => <option key={o} value={o}>{o}%</option>)}
                </select>
              </label>
            }
            columns={["Potion", "Route", "Buy", "Sell", "Margin / flip", "Profit 4h", "Profit day", "Tax/item", "ROI", "Vol buy 4h / day", "Vol sell 4h / day", "Trend buy", "Trend sell", "Doses", "Action"]}
            rows={potions}
            renderRow={(row, toggleKey, expandedKey) => {
              const key = getString(row, "key");
              const isExpanded = expandedKey === key;
              const buyDose = getNumber(row, "buyDose");
              const sellDose = getNumber(row, "sellDose");
              const buyName = itemNameById.get(getNumber(row, "buyItemId")) || `${getString(row, "name")}(${buyDose})`;
              const sellName = itemNameById.get(getNumber(row, "sellItemId")) || `${getString(row, "name")}(${sellDose})`;
              return (
                <Fragment key={key}>
                  <tr className={rowTone(row)}>
                    <ItemLabelCell name={getString(row, "name")} itemId={getNumber(row, "sellItemId") || resolveRowItemId(row, itemIdByName)} />
                    <td className="px-3 py-2 text-center">({buyDose}) → ({sellDose})</td>
                    <ItemPriceCell name={buyName} price={getNumber(row, "buyPrice")} buyLimit={getNumber(row, "buyLimit") || 2000} />
                    <ItemPriceCell name={sellName} price={getNumber(row, "sellPrice")} />
                    <td className={valueClass(getNumber(row, "profitPerUnit"))}>{formatSignedGp(getNumber(row, "profitPerUnit"))}</td>
                    <td className={valueClass(getNumber(row, "profitGp"))} title={getString(row, "limitedBy") ? `4h limited by: ${getString(row, "limitedBy")}` : undefined}>{formatSignedGp(getNumber(row, "profitGp"))}</td>
                    <td className={valueClass(getNumber(row, "profitDayGp"))}>{formatSignedGp(getNumber(row, "profitDayGp"))}</td>
                    <td className="px-3 py-2 text-center">{formatInt(getNumber(row, "taxPerItem"))}</td>
                    <td className="px-3 py-2 text-center">{formatPct(getNumber(row, "roiPct"))}</td>
                    <td className="px-3 py-2 text-center">{formatInt(getNumber(row, "buyVolume4h"))} / {formatInt(getNumber(row, "buyVolumeDay"))}</td>
                    <td className="px-3 py-2 text-center">{formatInt(getNumber(row, "sellVolume4h"))} / {formatInt(getNumber(row, "sellVolumeDay"))}</td>
                    <td className="px-3 py-2"><TrendPill trend={asRecord(row.trendBuy)} onClick={() => setTrendModal({ itemId: getNumber(row, "buyItemId"), itemName: buyName, trend: asRecord(row.trendBuy) })} /></td>
                    <td className="px-3 py-2"><TrendPill trend={asRecord(row.trendSell)} onClick={() => setTrendModal({ itemId: getNumber(row, "sellItemId"), itemName: sellName, trend: asRecord(row.trendSell) })} /></td>
                    <td className="px-3 py-2 text-center">
                      <button type="button" onClick={() => toggleKey(key)} className="inline-flex items-center gap-1 text-xs text-accent hover:underline">
                        {isExpanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                        All doses
                      </button>
                    </td>
                    <td className="px-3 py-2 text-center"><ActionButton busy={false} label={getString(row, "actionText") || "X"} onClick={() => handleRowAction("potions", row)} /></td>
                  </tr>
                  {isExpanded && <PotionDoseDetail row={row} colCount={15} />}
                </Fragment>
              );
            }}
          />

          <IntelligenceTableCard
            title="Seed to Saplings"
            subtitle={`${saplings.length.toLocaleString()} rows`}
            columns={["Tree", "Buy Seed", "Sell Sap", "Profit", "ROI", "Vol Seed", "Vol Sap", "Trend Seed", "Trend Sap", "Farming lvl", "Action"]}
            rows={saplings}
            renderRow={(row) => (
              <tr key={getString(row, "key")} className={rowTone(row)}>
                <ItemLabelCell name={getString(row, "name")} itemId={resolveRowItemId(row, itemIdByName)} />
                <ItemPriceCell name={itemNameById.get(getNumber(row, "buyItemId")) || getString(row, "name")} price={getNumber(row, "buyPrice")} buyLimit={getNumber(row, "buyLimit") || 200} />
                <ItemPriceCell name={itemNameById.get(getNumber(row, "sellItemId")) || getString(row, "name")} price={getNumber(row, "sellPrice")} />
                <td className={valueClass(getNumber(row, "profitGp"))}>{formatSignedGp(getNumber(row, "profitGp"))}</td>
                <td className="px-3 py-2 text-center">{formatPct(getNumber(row, "roiPct"))}</td>
                <td className="px-3 py-2 text-center">{formatInt(getNumber(row, "buyVolume4h"))}</td>
                <td className="px-3 py-2 text-center">{formatInt(getNumber(row, "sellVolume4h"))}</td>
                <td className="px-3 py-2"><TrendPill trend={asRecord(row.trendBuy)} onClick={() => setTrendModal({ itemId: getNumber(row, "buyItemId"), itemName: `${getString(row, "name")} (seed buy)`, trend: asRecord(row.trendBuy) })} /></td>
                <td className="px-3 py-2"><TrendPill trend={asRecord(row.trendSell)} onClick={() => setTrendModal({ itemId: getNumber(row, "sellItemId"), itemName: `${getString(row, "name")} (sapling sell)`, trend: asRecord(row.trendSell) })} /></td>
                <td className="px-3 py-2 text-center">
                  {getNumber(row, "farmingLevel") > 0 ? (
                    <span className="inline-flex items-center justify-center rounded-md bg-[rgba(77,163,255,0.12)] px-2 py-1 text-xs font-bold text-accent">{getNumber(row, "farmingLevel")}</span>
                  ) : <span className="text-muted">—</span>}
                </td>
                <td className="px-3 py-2 text-center"><ActionButton busy={false} label={getString(row, "actionText") || "X"} onClick={() => handleRowAction("saplings", row)} /></td>
              </tr>
            )}
          />
        </div>
      ) : activeTab === "potion-decant" ? (
        <IntelligenceTableCard
          title="Potion Decant"
          subtitle={`${decants.length.toLocaleString()} routes. Buy one dose, decant for free, sell another (for example 3 to 1, 2 to 4, 1 to 4). Margin is per potion after tax. Profit 4h and day plan to take ${potionShare}% of the traded volume.`}
          columns={["Potion", "Route", "Buy", "Sell", "Margin / potion", "Profit 4h", "Profit day", "Vol buy 4h / day", "Vol sell 4h / day", "Action"]}
          rows={decants}
          renderRow={(row) => {
            const key = getString(row, "key");
            const from = getNumber(row, "from");
            const to = getNumber(row, "to");
            return (
              <tr key={key} className={rowTone(row)} title={getString(row, "limitedBy") ? `4h limited by: ${getString(row, "limitedBy")}` : undefined}>
                <ItemLabelCell name={getString(row, "name")} itemId={getNumber(row, "sellItemId") || resolveRowItemId(row, itemIdByName)} />
                <td className="px-3 py-2 text-center">({from}) → ({to})</td>
                <td className="px-3 py-2 text-center tabular-nums">{formatInt(getNumber(row, "buy"))}</td>
                <td className="px-3 py-2 text-center tabular-nums">{formatInt(getNumber(row, "sell"))}</td>
                <td className={valueClass(getNumber(row, "marginPerPotion"))}>{formatSignedGp(getNumber(row, "marginPerPotion"))}</td>
                <td className={valueClass(getNumber(row, "profit4h"))}>{formatSignedGp(getNumber(row, "profit4h"))}</td>
                <td className={valueClass(getNumber(row, "profitDay"))}>{formatSignedGp(getNumber(row, "profitDay"))}</td>
                <td className="px-3 py-2 text-center">{formatInt(getNumber(row, "buyVolume4h"))} / {formatInt(getNumber(row, "buyVolumeDay"))}</td>
                <td className="px-3 py-2 text-center">{formatInt(getNumber(row, "sellVolume4h"))} / {formatInt(getNumber(row, "sellVolumeDay"))}</td>
                <td className="px-3 py-2 text-center"><ActionButton busy={false} label={getString(row, "actionText") || "X"} onClick={() => handleRowAction("decants", row)} /></td>
              </tr>
            );
          }}
        />
      ) : activeTab === "sets-godswords" ? (
        <div className="space-y-5">
          <IntelligenceTableCard
            title="Split Sets"
            subtitle={`${splitSets.length.toLocaleString()} rows`}
            columns={["Type", "Name", "Direction", "Buy", "Sell", "After Tax", "Vol/Hr", "Profit", "Profit/Hr", "Trend", "ROI", "Breakdown Cost", "Action"]}
            rows={splitSets}
            renderRow={(row, toggleKey, expandedKey) => (
              <SetGodswordRows
                key={getString(row, "key")}
                row={row}
                toggleKey={toggleKey}
                expandedKey={expandedKey}
                itemIdByName={itemIdByName}
                busy={false}
                onAction={(r) => handleRowAction("sets-godswords", r)}
                onTrendClick={(itemId, itemName, trend) => setTrendModal({ itemId, itemName, trend })}
                colCount={13}
              />
            )}
          />

          <IntelligenceTableCard
            title="Godswords"
            subtitle={`${godswords.length.toLocaleString()} rows`}
            columns={["Type", "Name", "Direction", "Buy", "Sell", "After Tax", "Vol/Hr", "Profit", "Profit/Hr", "Trend", "ROI", "Breakdown Cost", "Action"]}
            rows={godswords}
            renderRow={(row, toggleKey, expandedKey) => (
              <SetGodswordRows
                key={getString(row, "key")}
                row={row}
                toggleKey={toggleKey}
                expandedKey={expandedKey}
                itemIdByName={itemIdByName}
                busy={false}
                onAction={(r) => handleRowAction("sets-godswords", r)}
                onTrendClick={(itemId, itemName, trend) => setTrendModal({ itemId, itemName, trend })}
                colCount={13}
              />
            )}
          />
        </div>
      ) : activeTab === "crafting" ? (
        <IntelligenceTableCard
          title="Crafting"
          subtitle={`${crafting.length.toLocaleString()} rows`}
          columns={["Recipe", "Output", "Cost", "Revenue", "Profit", "Profit/Hr", "Trend", "ROI", "Input 1", "Input 2", "Action"]}
          rows={crafting}
          renderRow={(row) => (
            <tr key={getString(row, "key")} className={rowTone(row)}>
              <ItemLabelCell name={getString(row, "name")} itemId={resolveRowItemId(row, itemIdByName)} />
              <td className="px-3 py-2">
                {getString(row, "output") ? (
                  <ItemLink name={getString(row, "output")}>{getString(row, "output")}</ItemLink>
                ) : "—"}
              </td>
              <td className="px-3 py-2 text-center">{formatGp(getNumber(row, "costGp"))}</td>
              <td className="px-3 py-2 text-center">{formatGp(getNumber(row, "revenueGp"))}</td>
              <td className={valueClass(getNumber(row, "profitGp"))}>{formatSignedGp(getNumber(row, "profitGp"))}</td>
              <td className="px-3 py-2 text-center">{formatK(getNumber(row, "profitHrK"))}</td>
              <td className="px-3 py-2"><TrendPill trend={asRecord(row.trend)} onClick={() => setTrendModal({ itemId: resolveRowItemId(row, itemIdByName), itemName: getString(row, "name"), trend: asRecord(row.trend) })} /></td>
              <td className="px-3 py-2 text-center">{formatPct(getNumber(row, "roiPct"))}</td>
              <ItemPriceCell name={craftInputName(row, 0)} price={craftInputPrice(row, 0)} qty={craftInputQty(row, 0)} />
              <ItemPriceCell name={craftInputName(row, 1)} price={craftInputPrice(row, 1)} qty={craftInputQty(row, 1)} />
              <td className="px-3 py-2 text-center"><ActionButton busy={false} label={getString(row, "actionText") || "X"} onClick={() => handleRowAction("crafting", row)} /></td>
            </tr>
          )}
        />
      ) : activeTab === "high-alch" ? (
        <IntelligenceTableCard
          title="High Alch"
          subtitle={`${highAlch.length.toLocaleString()} rows`}
          columns={["Item", "Market Buy", "High Alch", "Nature Rune", "Profit/Alch", "Profit/Hr", "Potential", "Trend", "ROI", "Limit", "Action"]}
          rows={highAlch}
          renderRow={(row) => (
            <tr key={getString(row, "key")} className={rowTone(row)}>
              <ItemLabelCell name={getString(row, "name")} itemId={resolveRowItemId(row, itemIdByName)} />
              <td className="px-3 py-2 text-center">{formatGp(getNumber(row, "marketBuy"))}</td>
              <td className="px-3 py-2 text-center">{formatGp(getNumber(row, "highAlch"))}</td>
              <td className="px-3 py-2 text-center">{formatGp(getNumber(row, "natureRune"))}</td>
              <td className={valueClass(getNumber(row, "profitPerAlch"))}>{formatSignedGp(getNumber(row, "profitPerAlch"))}</td>
              <td className="px-3 py-2 text-center">{formatK(getNumber(row, "profitHrK"))}</td>
              <td className="px-3 py-2 text-center">{formatK(getNumber(row, "potentialProfitK"))}</td>
              <td className="px-3 py-2"><TrendPill trend={asRecord(row.trend)} onClick={() => setTrendModal({ itemId: resolveRowItemId(row, itemIdByName), itemName: getString(row, "name"), trend: asRecord(row.trend) })} /></td>
              <td className="px-3 py-2 text-center">{formatPct(getNumber(row, "roiPct"))}</td>
              <td className="px-3 py-2 text-center">{formatInt(getNumber(row, "geLimit"))}</td>
              <td className="px-3 py-2 text-center"><ActionButton busy={false} label={getString(row, "actionText") || "X"} onClick={() => handleRowAction("high-alch", row)} /></td>
            </tr>
          )}
        />
      ) : (
        <IntelligenceTableCard
          title="Herblore"
          subtitle={`${herblore.length.toLocaleString()} rows`}
          columns={["Potion", "Grimy Herb", "Secondary", "Finished Sell", "Profit/Dose", "Profit/Hr", "Trend", "ROI", "Action"]}
          rows={herblore}
          renderRow={(row) => (
            <tr key={getString(row, "key")} className={rowTone(row)}>
              <ItemLabelCell name={getString(row, "name")} itemId={resolveRowItemId(row, itemIdByName)} />
              <ItemPriceCell name={getString(row, "grimy")} price={getNumber(row, "grimyBuy")} />
              <ItemPriceCell name={getString(row, "secondary")} price={getNumber(row, "secondaryBuy")} />
              <td className="px-3 py-2 text-center">{formatGp(getNumber(row, "finishedSell"))}</td>
              <td className={valueClass(getNumber(row, "profitPerDose"))}>{formatSignedGp(getNumber(row, "profitPerDose"))}</td>
              <td className="px-3 py-2 text-center">{formatK(getNumber(row, "profitHrK"))}</td>
              <td className="px-3 py-2"><TrendPill trend={asRecord(row.trend)} onClick={() => setTrendModal({ itemId: resolveRowItemId(row, itemIdByName), itemName: getString(row, "name"), trend: asRecord(row.trend) })} /></td>
              <td className="px-3 py-2 text-center">{formatPct(getNumber(row, "roiPct"))}</td>
              <td className="px-3 py-2 text-center"><ActionButton busy={false} label={getString(row, "actionText") || "X"} onClick={() => handleRowAction("herblore", row)} /></td>
            </tr>
          )}
        />
      )}
      {trendModal !== null && (
        <TrendChartModal
          itemId={trendModal.itemId}
          itemName={trendModal.itemName}
          onClose={() => setTrendModal(null)}
          header={<TrendHeader itemName={trendModal.itemName} trend={trendModal.trend} />}
          stats={<TrendStatsGrid trend={trendModal.trend} />}
        />
      )}
    </Shell>
  );
}

function PotionDoseDetail({ row, colCount }: { row: IntelligenceRow; colCount: number }) {
  const doses = Array.isArray(row.doses) ? (row.doses as Array<Record<string, unknown>>) : [];
  const routes = Array.isArray(row.routes) ? (row.routes as Array<Record<string, unknown>>) : [];
  const num = (r: Record<string, unknown>, k: string) => (typeof r[k] === "number" ? (r[k] as number) : 0);
  const plan = (r: Record<string, unknown>, k: string) => (r[k] && typeof r[k] === "object" ? (r[k] as Record<string, unknown>) : {});
  // Only routes that make money after tax; the 4h plan limiter moves into a tooltip.
  const profitable = routes.filter((r) => num(r, "profitPerDose") > 0);
  return (
    <tr className="border-t border-accent/20 bg-[rgba(77,163,255,0.05)]">
      <td colSpan={colCount} className="px-6 py-4">
        <div className="max-w-4xl rounded-xl border border-border bg-panel p-4">
          <div className="mb-3 flex flex-wrap gap-2">
            {doses.map((d) => (
              <div
                key={num(d, "dose")}
                className="rounded-lg border border-border bg-panel2 px-3 py-1.5 text-xs"
                title={`Volume 4h / day: buy ${formatInt(num(d, "buyVolume4h"))} / ${formatInt(num(d, "buyVolumeDay"))}, sell ${formatInt(num(d, "sellVolume4h"))} / ${formatInt(num(d, "sellVolumeDay"))}`}
              >
                <span className="font-semibold text-rytext">({num(d, "dose")})</span>
                <span className="ml-2 text-muted">buy</span> <span className="tabular-nums text-rytext">{formatInt(num(d, "buyPrice"))}</span>
                <span className="ml-2 text-muted">sell</span> <span className="tabular-nums text-rytext">{formatInt(num(d, "sellPrice"))}</span>
              </div>
            ))}
          </div>
          {profitable.length ? (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-xs text-muted">
                  <th className="py-1 text-left">Route</th><th className="py-1 text-right">Margin / potion</th>
                  <th className="py-1 text-right">4h</th><th className="py-1 text-right">Day</th>
                </tr>
              </thead>
              <tbody>
                {profitable.map((r) => (
                  <tr key={`${num(r, "from")}-${num(r, "to")}`} className="border-t border-border/40" title={plan(r, "plan4h").limitedBy ? `4h limited by: ${String(plan(r, "plan4h").limitedBy)}` : undefined}>
                    <td className="py-1 text-left text-rytext">({num(r, "from")}) → ({num(r, "to")})</td>
                    <td className="py-1 text-right tabular-nums text-ok">{formatSignedGp(num(r, "profitPerDose"))}</td>
                    <td className={cn("py-1 text-right tabular-nums", num(plan(r, "plan4h"), "profitGp") >= 0 ? "text-ok" : "text-bad")}>{formatSignedGp(num(plan(r, "plan4h"), "profitGp"))}</td>
                    <td className={cn("py-1 text-right tabular-nums", num(plan(r, "planDay"), "profitGp") >= 0 ? "text-ok" : "text-bad")}>{formatSignedGp(num(plan(r, "planDay"), "profitGp"))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="text-xs text-muted">No profitable route for this potion right now.</p>
          )}
        </div>
      </td>
    </tr>
  );
}

function IntelligenceTableCard({
  title,
  subtitle,
  columns,
  rows,
  renderRow,
  headerExtra,
}: {
  title: string;
  subtitle: string;
  headerExtra?: React.ReactNode;
  columns: string[];
  rows: IntelligenceRow[];
  renderRow: (row: IntelligenceRow, toggleKey: (key: string) => void, expandedKey: string | null) => React.ReactNode;
}) {
  const [expandedKey, setExpandedKey] = useState<string | null>(null);
  function toggleKey(key: string) {
    setExpandedKey((current) => (current === key ? null : key));
  }
  // Phones show each row as a card (see .stack-table in globals.css); cells are labelled with their column name.
  const tableRef = useStackTableLabels(columns);
  return (
    <section className="rounded-[1.5rem] border border-border bg-panel p-3 sm:p-5 shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
      <div className="mb-3 flex items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-rytext">{title}</h2>
          <p className="text-xs text-muted">{subtitle}</p>
        </div>
        {headerExtra}
      </div>
      <div className="overflow-x-auto rounded-2xl border border-border bg-panel2">
        <table ref={tableRef} className="stack-table w-full min-w-[980px] border-collapse text-sm [&_th]:text-center [&_td]:text-center">
          <thead>
            <tr className="bg-panel text-xs font-semibold uppercase tracking-wide text-muted">
              {columns.map((column) => (
                <th key={column} className="px-3 py-2">{column}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.length ? rows.map((row) => renderRow(row, toggleKey, expandedKey)) : (
              <tr>
                <td colSpan={columns.length} className="px-3 py-8 text-center text-sm text-muted">No rows match the current filters.</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function ThresholdControls({
  threshold,
  onProfitChange,
  onRoiChange,
}: {
  threshold?: { minProfit: number; minRoi: number };
  onProfitChange: (value: number) => void;
  onRoiChange: (value: number) => void;
}) {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <label className="rounded-xl border border-border bg-panel2 px-3 py-2 text-xs text-muted">
        Min Profit (gp)
        <input
          type="number"
          value={threshold?.minProfit ?? 0}
          onChange={(event) => onProfitChange(Number(event.target.value || 0))}
          className="mt-1 block w-full bg-transparent text-sm text-rytext outline-none"
        />
      </label>
      <label className="rounded-xl border border-border bg-panel2 px-3 py-2 text-xs text-muted">
        Min ROI %
        <input
          type="number"
          step="0.1"
          value={threshold?.minRoi ?? 0}
          onChange={(event) => onRoiChange(Number(event.target.value || 0))}
          className="mt-1 block w-full bg-transparent text-sm text-rytext outline-none"
        />
      </label>
    </div>
  );
}

function LegendCard({ tone, text }: { tone: "bull" | "bear" | "side" | "none"; text: string }) {
  return <div className={cn("rounded-xl border px-3 py-3 text-sm", toneCardClass(tone))}>{text}</div>;
}

function TrendPill({ trend, onClick }: { trend: Record<string, unknown>; onClick?: () => void }) {
  const label = getString(trend, "label") || "No Trend";
  const action = getString(trend, "action") || "No signal";
  const tone = (getString(trend, "tone") || "none") as "bull" | "bear" | "side" | "none";
  if (onClick) {
    return (
      <button
        type="button"
        className={cn("inline-flex w-30 flex-col items-center rounded-lg border px-2 py-1 text-center text-[11px] leading-tight transition hover:brightness-125", toneCardClass(tone))}
        onClick={onClick}
        title="Click for trend details"
      >
        <span>{label}</span><span className="opacity-75">{action}</span>
      </button>
    );
  }

  return (
    <span className={cn("inline-flex w-30 flex-col items-center rounded-lg border px-2 py-1 text-center text-[11px] leading-tight", toneCardClass(tone))}>
      <span>{label}</span><span className="opacity-75">{action}</span>
    </span>
  );
}

const TREND_EXPLANATIONS: Record<string, string> = {
  Bull: "The current mid price is MORE THAN 1% above the 1-hour average. This suggests upward price momentum — buyers are currently more aggressive than sellers. On the buy side, this means demand is increasing and fill rates may be faster, but you may pay a premium. On the sell side, this is a good signal to sell now while prices are elevated.",
  Bear: "The current mid price is MORE THAN 1% below the 1-hour average. This signals downward price pressure — more sellers than buyers or decreasing demand. On the buy side, you may get a better deal by waiting for stabilisation. On the sell side, exercise caution — selling now may yield less than usual. Consider holding if the trend is short-lived.",
  Side: "The current mid price is within ±1% of the 1-hour average. The market is balanced with no strong directional momentum. This is the neutral / steady-state zone — typical for liquid items. A safe time to both buy and sell without concern about getting an unusually good or bad deal.",
  "No Trend": "Insufficient price data to calculate a trend direction. This usually means the item had no recent trades in the data window, or is very low volume. Proceed with extra caution.",
};

function TrendHeader({ itemName, trend }: { itemName: string; trend: Record<string, unknown> }) {
  const label = getString(trend, "label") || "No Trend";
  const tone = (getString(trend, "tone") || "none") as "bull" | "bear" | "side" | "none";
  return (
    <div className="mb-4 flex flex-col items-center text-center">
      <div className={cn("mb-3 inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-sm font-semibold", toneCardClass(tone))}>
        {label}
      </div>
      <h3 className="mb-1 text-base font-bold text-rytext">{itemName}</h3>
      <p className="text-sm text-muted leading-relaxed">{TREND_EXPLANATIONS[label] || TREND_EXPLANATIONS["No Trend"]}</p>
    </div>
  );
}

function TrendStatsGrid({ trend }: { trend: Record<string, unknown> }) {
  const tone = (getString(trend, "tone") || "none") as "bull" | "bear" | "side" | "none";
  const changePct = getString(trend, "changePct") || "0.00";
  const latestMid = getNumber(trend, "latestMid");
  const hourlyMid = getNumber(trend, "hourlyMid");
  const latestLow = getNumber(trend, "latestLow");
  const latestHigh = getNumber(trend, "latestHigh");
  const avgLow = getNumber(trend, "avgLow");
  const avgHigh = getNumber(trend, "avgHigh");

  return (
    <div className="grid grid-cols-2 gap-2 text-xs">
      <div className="rounded-lg border border-border bg-panel2 px-3 py-2">
        <div className="text-muted">Price change vs 1h avg</div>
        <div className={cn("mt-0.5 text-base font-bold tabular-nums", tone === "bull" ? "text-[#8ff0b8]" : tone === "bear" ? "text-[#ff9a9a]" : "text-rytext")}>{changePct}%</div>
      </div>
      <div className="rounded-lg border border-border bg-panel2 px-3 py-2">
        <div className="text-muted">Current mid price</div>
        <div className="mt-0.5 font-semibold tabular-nums text-rytext">{latestMid > 0 ? latestMid.toLocaleString() : "—"} gp</div>
      </div>
      <div className="rounded-lg border border-border bg-panel2 px-3 py-2">
        <div className="text-muted">Current bid / ask</div>
        <div className="mt-0.5 tabular-nums text-rytext">{latestLow > 0 ? latestLow.toLocaleString() : "—"} / {latestHigh > 0 ? latestHigh.toLocaleString() : "—"}</div>
      </div>
      <div className="rounded-lg border border-border bg-panel2 px-3 py-2">
        <div className="text-muted">1h avg bid / ask</div>
        <div className="mt-0.5 tabular-nums text-rytext">{avgLow > 0 ? avgLow.toLocaleString() : "—"} / {avgHigh > 0 ? avgHigh.toLocaleString() : "—"}</div>
      </div>
      <div className="rounded-lg border border-border bg-panel2 px-3 py-2 col-span-2">
        <div className="text-muted">1h avg mid price</div>
        <div className="mt-0.5 font-semibold tabular-nums text-rytext">{hourlyMid > 0 ? hourlyMid.toLocaleString() : "—"} gp</div>
      </div>
    </div>
  );
}

function ActionButton({ busy, label, onClick }: { busy: boolean; label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={busy}
      title={label.startsWith("Show") ? "Hidden in this browser. Click to show it again." : "Hide for 4 hours (only in this browser)"}
      className="inline-flex items-center gap-1 rounded-lg border border-border bg-panel px-2.5 py-1.5 text-xs font-semibold text-rytext transition hover:border-accent disabled:opacity-60"
    >
      <EyeOff size={12} />
      {label}
    </button>
  );
}

function thresholdKeyForTab(tab: IntelligenceTab) {
  switch (tab) {
    case "potions-saplings":
      return "potions";
    case "potion-decant":
      return "decants";
    case "sets-godswords":
      return "sets-godswords";
    case "crafting":
      return "crafting";
    case "high-alch":
      return "high-alch";
    case "herblore":
      return "herblore";
  }
}

function filterRows(rows: IntelligenceRow[], search: string, threshold?: { minProfit: number; minRoi: number }) {
  const query = search.trim().toLowerCase();
  return rows.filter((row) => {
    const haystack = JSON.stringify(row).toLowerCase();
    if (query && !haystack.includes(query)) {
      return false;
    }
    if ((threshold?.minProfit ?? 0) > 0) {
      const profitCandidate = getNumber(row, "profitGp") || getNumber(row, "profitPerAlch") || getNumber(row, "profitPerDose");
      if (profitCandidate < (threshold?.minProfit ?? 0)) {
        return false;
      }
    }
    if ((threshold?.minRoi ?? 0) > 0 && getNumber(row, "roiPct") < (threshold?.minRoi ?? 0)) {
      return false;
    }
    return true;
  });
}

function thresholdFrom(value: unknown) {
  const row = asRecord(value);
  return {
    minProfit: Number(row.min_profit_gp || 0),
    minRoi: Number(row.min_roi || 0),
  };
}

function asRows(value: unknown): IntelligenceRow[] {
  return Array.isArray(value) ? value.filter((row) => typeof row === "object" && row !== null) as IntelligenceRow[] : [];
}

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" ? value as Record<string, unknown> : {};
}

function getString(row: unknown, key: string) {
  const record = asRecord(row);
  return String(record[key] || "").trim();
}

function getNumber(row: unknown, key: string) {
  const record = asRecord(row);
  return Number(record[key] || 0);
}

function getBoolean(row: unknown, key: string) {
  return Boolean(asRecord(row)[key]);
}

function normalizeItemKey(value: string) {
  return String(value || "").toLowerCase().replace(/[^a-z0-9]/g, "");
}

function resolveRowItemId(row: IntelligenceRow, itemIdByName: Map<string, number>) {
  const numericKeys = ["item_id", "itemId", "id", "product_id", "seed_id", "sapling_id"];
  for (const key of numericKeys) {
    const id = getNumber(row, key);
    if (id > 0) {
      return id;
    }
  }

  const nameKeys = ["name", "output", "grimy", "secondary"];
  for (const key of nameKeys) {
    const name = normalizeItemKey(getString(row, key));
    if (!name) {
      continue;
    }
    const mapped = itemIdByName.get(name);
    if (mapped && mapped > 0) {
      return mapped;
    }
  }

  return 0;
}

function formatGp(value: number) {
  return value.toLocaleString();
}

function formatSignedGp(value: number) {
  const rounded = Math.round(value);
  return `${rounded >= 0 ? "+" : ""}${rounded.toLocaleString()}`;
}

function formatPct(value: number) {
  return `${value.toFixed(2)}%`;
}

function formatInt(value: number) {
  return Math.round(value).toLocaleString();
}

function formatK(value: number) {
  // The feed sends thousands of gp (profitHrK); show the exact gp amount.
  return Math.round(Number(value || 0) * 1000).toLocaleString("en-US");
}

function toneCardClass(tone: "bull" | "bear" | "side" | "none") {
  switch (tone) {
    case "bull":
      return "border-[rgba(0,204,102,0.35)] bg-[rgba(0,204,102,0.10)] text-[#8ff0b8]";
    case "bear":
      return "border-[rgba(255,77,77,0.35)] bg-[rgba(255,77,77,0.10)] text-[#ff9a9a]";
    case "side":
      return "border-[rgba(255,204,0,0.35)] bg-[rgba(255,204,0,0.10)] text-[#ffe485]";
    default:
      return "border-border bg-panel2 text-muted";
  }
}

function ItemLabelCell({ name, itemId }: { name: string; itemId: number }) {
  return (
    <td className="px-3 py-2 font-semibold text-rytext">
      <div className="flex items-center justify-center gap-2">
        <ItemIcon itemId={itemId} itemName={name} size={18} />
        {name ? <ItemLink name={name}>{name}</ItemLink> : <span>{name}</span>}
      </div>
    </td>
  );
}

function ItemPriceCell({ name, price, qty, buyLimit }: { name: string; price?: number; qty?: number; buyLimit?: number }) {
  if (!name) {
    return (
      <td className="px-3 py-2 text-center text-muted">—</td>
    );
  }
  const invest = buyLimit && buyLimit > 0 && price && price > 0 ? buyLimit * price : 0;
  return (
    <td
      className="px-3 py-2"
      title={invest > 0 ? `Initial investment: ${buyLimit!.toLocaleString()} x ${formatGp(price!)} = ${formatGp(invest)} gp (full buy limit)` : undefined}
    >
      <div className="flex flex-col">
        <ItemLink name={name}>{qty && qty > 1 ? `${qty}x ${name}` : name}</ItemLink>
        {price != null && price > 0 && <span className="text-[11px] text-muted">{formatGp(price)} gp</span>}
      </div>
    </td>
  );
}

function ItemIcon({ itemId, itemName, size = 18 }: { itemId: number; itemName: string; size?: number }) {
  const safeId = Math.max(0, Number(itemId || 0));
  if (safeId <= 0) {
    return (
      <Image
        src="/assets/ryurex_mascot.png"
        alt={itemName || "item"}
        width={size}
        height={size}
        unoptimized
        className="image-render-pixel object-contain"
        style={{ width: "auto", height: "auto" }}
      />
    );
  }
  return <ItemIconImg itemId={safeId} alt={itemName || "item"} size={size} />;
}

function valueClass(value: number) {
  return cn("px-3 py-2 text-center font-semibold", value < 0 ? "text-bad" : "text-rytext");
}

function rowTone(row: IntelligenceRow) {
  return cn("border-t border-border/60 align-top", getBoolean(row, "hidden") ? "opacity-60" : "");
}

function SetGodswordRows({
  row,
  toggleKey,
  expandedKey,
  itemIdByName,
  busy,
  onAction,
  onTrendClick,
  colCount,
}: {
  row: IntelligenceRow;

  toggleKey: (key: string) => void;
  expandedKey: string | null;
  itemIdByName: Map<string, number>;
  busy: boolean;
  onAction: (row: IntelligenceRow) => void;
  onTrendClick: (itemId: number, itemName: string, trend: Record<string, unknown>) => void;
  colCount: number;
}) {
  const key = getString(row, "key");
  const isExpanded = expandedKey === key;
  const rowItemId = resolveRowItemId(row, itemIdByName);
  const buyLines = parseBuyLines(asStringArray(row.buyLines));
  const sellLines = parseSellLines(asStringArray(row.sellLines));
  const costToBuy = buyLines.reduce((sum, line) => sum + line.price, 0);
  const hasBreakdown = buyLines.length > 0 || sellLines.length > 0;

  return (
    <>
      <tr className={rowTone(row)}>
        <td className="px-3 py-2">{getString(row, "type")}</td>
        <ItemLabelCell name={getString(row, "name")} itemId={resolveRowItemId(row, itemIdByName)} />
        <td className="px-3 py-2">{getString(row, "direction")}</td>
        <td className="px-3 py-2 text-center">{formatGp(getNumber(row, "buyPrice"))}</td>
        <td className="px-3 py-2 text-center">{formatGp(getNumber(row, "sellPrice"))}</td>
        <td className="px-3 py-2 text-center text-muted">{formatGp(getNumber(row, "sellPriceNet"))}</td>
        <td className="px-3 py-2 text-center">{formatInt(getNumber(row, "volumePerHour"))}</td>
        <td className={valueClass(getNumber(row, "profitGp"))}>{formatSignedGp(getNumber(row, "profitGp"))}</td>
        <td className="px-3 py-2 text-center">{formatK(getNumber(row, "profitHrK"))}</td>
        <td className="px-3 py-2"><TrendPill trend={asRecord(row.trend)} onClick={() => onTrendClick(rowItemId, getString(row, "name"), asRecord(row.trend))} /></td>
        <td className="px-3 py-2 text-center">{formatPct(getNumber(row, "roiPct"))}</td>
        <td className="px-3 py-2 text-center">
          {hasBreakdown ? (
            <button
              type="button"
              onClick={() => toggleKey(key)}
              className="inline-flex items-center gap-1 rounded-lg border border-border bg-panel px-2.5 py-1.5 text-xs font-semibold text-rytext transition hover:border-accent"
            >
              {isExpanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
              Breakdown
            </button>
          ) : (
            <span className="text-xs text-muted">—</span>
          )}
        </td>
        <td className="px-3 py-2 text-center">
          <ActionButton busy={busy} label={getString(row, "actionText") || "X"} onClick={() => onAction(row)} />
        </td>
      </tr>
      {isExpanded && (
        <tr className="border-t border-accent/20 bg-[rgba(77,163,255,0.05)]">
          <td colSpan={colCount} className="px-6 py-3">
            <div className="flex flex-col gap-3">
              {buyLines.length > 0 && (
                <div>
                  <div className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted">Breakdown Cost</div>
                  <table className="w-full max-w-lg text-sm">
                    <tbody>
                      {buyLines.map((line) => (
                        <tr key={`buy-${line.name}-${line.price}`} className="border-t border-border/40">
                          <td className="py-1.5 pr-4 text-left text-rytext"><ItemLink name={line.name}>{line.name}</ItemLink></td>
                          <td className="py-1.5 text-right font-semibold tabular-nums text-rytext">{line.price.toLocaleString()} gp</td>
                        </tr>
                      ))}
                      {buyLines.length > 1 && (
                        <tr className="border-t-2 border-accent/40">
                          <td className="py-1.5 pr-4 text-left text-xs font-semibold uppercase text-muted">Cost to buy</td>
                          <td className="py-1.5 text-right font-bold tabular-nums text-rytext">{costToBuy.toLocaleString()} gp</td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              )}
              {sellLines.length > 0 && (
                <div>
                  <div className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted">Sell Breakdown</div>
                  <table className="w-full max-w-lg text-sm">
                    <thead>
                      <tr className="text-xs text-muted">
                        <th className="pb-1 text-left font-normal">Item</th>
                        <th className="pb-1 text-right font-normal">Sell</th>
                        <th className="pb-1 text-right font-normal">After Tax</th>
                      </tr>
                    </thead>
                    <tbody>
                      {sellLines.map((line) => (
                        <tr key={`sell-${line.name}-${line.gross}-${line.net}`} className="border-t border-border/40">
                          <td className="py-1.5 pr-4 text-left text-rytext"><ItemLink name={line.name}>{line.name}</ItemLink></td>
                          <td className="py-1.5 pr-3 text-right tabular-nums text-rytext">{line.gross.toLocaleString()} gp</td>
                          <td className="py-1.5 text-right tabular-nums text-muted">{line.net.toLocaleString()} gp</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

function parseBuyLines(lines: string[]): Array<{ name: string; price: number }> {
  return lines.map((line) => {
    const atIdx = line.lastIndexOf(" @ ");
    if (atIdx === -1) return { name: line, price: 0 };
    const name = line.slice(0, atIdx).trim();
    const price = parseInt(line.slice(atIdx + 3).replace(/[^0-9]/g, ""), 10) || 0;
    return { name, price };
  }).filter((item) => item.name);
}

function parseSellLines(lines: string[]): Array<{ name: string; gross: number; net: number }> {
  return lines.map((line) => {
    const atIdx = line.lastIndexOf(" @ ");
    if (atIdx === -1) return { name: line, gross: 0, net: 0 };
    const name = line.slice(0, atIdx).trim();
    const rest = line.slice(atIdx + 3);
    const arrowIdx = rest.indexOf(" -> ");
    if (arrowIdx === -1) {
      const gross = parseInt(rest.replace(/[^0-9]/g, ""), 10) || 0;
      return { name, gross, net: gross };
    }
    const gross = parseInt(rest.slice(0, arrowIdx).replace(/[^0-9]/g, ""), 10) || 0;
    const net = parseInt(rest.slice(arrowIdx + 4).replace(/[^0-9]/g, ""), 10) || 0;
    return { name, gross, net };
  }).filter((item) => item.name);
}

function craftInputName(row: IntelligenceRow, index: number) {
  const inputs = Array.isArray(row.inputs) ? row.inputs : [];
  return String(inputs[index] || "").trim();
}

function craftInputQty(row: IntelligenceRow, index: number) {
  const qtys = Array.isArray(row.qtysIn) ? row.qtysIn : [];
  return Number(qtys[index] || 0);
}

function craftInputPrice(row: IntelligenceRow, index: number) {
  const prices = Array.isArray(row.inputPrices) ? row.inputPrices : [];
  return Number(prices[index] || 0);
}

function asStringArray(value: unknown) {
  return Array.isArray(value) ? value.map((entry) => String(entry || "").trim()).filter(Boolean) : [];
}
