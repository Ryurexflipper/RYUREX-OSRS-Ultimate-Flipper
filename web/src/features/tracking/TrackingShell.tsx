"use client";

import { useStackTableLabels } from "@/lib/hooks/useStackTableLabels";
import { useWorld } from "@/lib/world";
import { isLiveSite } from "@/lib/siteMode";
import { ItemIconImg } from "@/components/shared/ItemIconImg";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, Trash2, Upload } from "lucide-react";
import { Shell } from "@/components/layout/Shell";
import { ClientUnixTime } from "@/components/ui/ClientUnixTime";
import { Skeleton } from "@/components/ui/skeleton";
import { getHeadAuthPresence, HEAD_AUTH_PRESENCE_QUERY_KEY } from "@/lib/api/headAuth";
import {
  getFlipTracker,
  getFlipTrackerSyncStatus,
  manageFlipTracker,
  pushSyncedWebConfig,
  type SyncedWebConfigPayload,
  triggerTrackerSync,
} from "@/lib/api/dashboard";
import { buildRemoteUserSyncPayload, loadBrowserUserSyncState } from "@/features/shared/userSync";
import { cn } from "@/lib/utils/cn";
import { TrackingDashboard } from "./TrackingDashboard";
import { formatGP } from "@/lib/utils/format";
import { isPrivateSliceSite } from "@/lib/siteMode";

type TrackerRow = Record<string, unknown>;
type TrackingRange = "all" | "day" | "week" | "month";
const RANGE_OPTIONS: ReadonlyArray<{ key: TrackingRange; label: string; seconds: number }> = [
  { key: "day", label: "Today", seconds: 86_400 },
  { key: "week", label: "7 days", seconds: 7 * 86_400 },
  { key: "month", label: "30 days", seconds: 30 * 86_400 },
  { key: "all", label: "All", seconds: 0 },
];
type TrackingSortKey = "item" | "buy" | "sell" | "margin" | "qty" | "profitTotal" | "roi" | "timestamp";

export function TrackingShell() {
  const tableRef = useStackTableLabels();
  const privateSlice = isPrivateSliceSite();
  const router = useRouter();
  const queryClient = useQueryClient();
  const world = useWorld();
  const [itemFilter, setItemFilter] = useState("");
  const [range, setRange] = useState<TrackingRange>("all");
  const [actionMessage, setActionMessage] = useState("Ready. Register and sync your tracked flips.");
  const [sortKey, setSortKey] = useState<TrackingSortKey>("timestamp");
  const [sortDirection, setSortDirection] = useState<"asc" | "desc">("desc");

  const { data: trackerPayload, dataUpdatedAt: trackerUpdatedAt, isLoading: trackerLoading, isError: trackerError } = useQuery({
    queryKey: world === "main" ? ["tracking-page-rows"] : ["tracking-page-rows", world],
    queryFn: () => getFlipTracker({ status: "all", limit: 1000, world }),
    refetchInterval: 120_000,
    enabled: !privateSlice,
  });
  // Delete, Clear all and Sync call the desktop engine's /api/v1/local/* routes, which the live site blocks.
  // On live this page only renders after GuiToolGate has checked the login in the browser, so no server-render mismatch.
  const localOnlyLive = isLiveSite();
  const { data: trackerSyncStatus } = useQuery({
    queryKey: ["tracking-page-sync-status"],
    queryFn: getFlipTrackerSyncStatus,
    refetchInterval: 30_000,
    // /api/v1/local/* is the desktop engine's local-only API; the public edge blocks it, so skip it on the live site
    enabled: !privateSlice && !isLiveSite(),
  });
  const { data: authPresence } = useQuery({
    queryKey: HEAD_AUTH_PRESENCE_QUERY_KEY,
    queryFn: getHeadAuthPresence,
    retry: 1,
  });

  const sourceRows = useMemo(() => {
    const source = (trackerPayload as Record<string, unknown> | undefined)?.rows;
    return Array.isArray(source) ? (source as TrackerRow[]) : [];
  }, [trackerPayload]);

  const rows = useMemo(() => {
    const source = Array.isArray((trackerPayload as Record<string, unknown> | undefined)?.rows)
      ? (trackerPayload as Record<string, unknown>).rows as TrackerRow[]
      : [];
    const normalizedFilter = itemFilter.trim().toLowerCase();
    const span = RANGE_OPTIONS.find((option) => option.key === range)?.seconds ?? 0;
    // measured from when the rows were fetched, so the cutoff does not depend on the clock during render
    const since = span > 0 ? Math.floor(trackerUpdatedAt / 1000) - span : 0;
    const byRange = since > 0 ? source.filter((row) => getNumberField(row, ["ts", "timestamp", "created_at"]) >= since) : source;
    const filtered = normalizedFilter
      ? byRange.filter((row) => String(getStringField(row, ["name", "item_name"])).toLowerCase().includes(normalizedFilter))
      : byRange;
    const sorted = [...filtered].sort((a, b) => {
      const direction = sortDirection === "asc" ? 1 : -1;
      if (sortKey === "item") {
        const left = getStringField(a, ["name", "item_name"]).toLowerCase();
        const right = getStringField(b, ["name", "item_name"]).toLowerCase();
        return left.localeCompare(right) * direction;
      }

      const leftNum = getTrackingNumeric(a, sortKey);
      const rightNum = getTrackingNumeric(b, sortKey);
      return (leftNum - rightNum) * direction;
    });
    return sorted;
  }, [itemFilter, range, trackerPayload, trackerUpdatedAt, sortDirection, sortKey]);

  function handleSort(next: TrackingSortKey) {
    if (next === sortKey) {
      setSortDirection((current) => (current === "asc" ? "desc" : "asc"));
      return;
    }
    setSortKey(next);
    setSortDirection(next === "item" ? "asc" : "desc");
  }

  const totals = useMemo(() => {
    const totalProfit = rows.reduce((sum, row) => sum + getNumberField(row, ["est_profit"]), 0);
    const totalQty = rows.reduce((sum, row) => sum + getNumberField(row, ["qty"]), 0);
    const averageRoi = rows.length
      ? rows.reduce((sum, row) => sum + getNumberField(row, ["roi_pct"]), 0) / rows.length
      : 0;
    return { totalProfit, totalQty, averageRoi };
  }, [rows]);

  const deleteMutation = useMutation({
    mutationFn: async (id: number) => manageFlipTracker("delete", [id]),
    onSuccess: async () => {
      setActionMessage("Entry deleted.");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["tracking-page-rows"] }),
        queryClient.invalidateQueries({ queryKey: ["flip-tracker-summary-card"] }),
      ]);
    },
    onError: () => setActionMessage("Delete failed. Check local API connection."),
  });

  const clearMutation = useMutation({
    mutationFn: async () => manageFlipTracker("clear_all"),
    onSuccess: async () => {
      setActionMessage("All tracker entries cleared.");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["tracking-page-rows"] }),
        queryClient.invalidateQueries({ queryKey: ["flip-tracker-summary-card"] }),
      ]);
    },
    onError: () => setActionMessage("Clear all failed. Check local API connection."),
  });

  const trackerSyncMutation = useMutation({
    mutationFn: triggerTrackerSync,
    onSuccess: async () => {
      setActionMessage("Tracker sync completed: App > VPS.");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["tracking-page-sync-status"] }),
        queryClient.invalidateQueries({ queryKey: ["tracking-page-rows"] }),
      ]);
    },
    onError: () => setActionMessage("Tracker sync failed. Confirm API connection settings."),
  });

  const appSyncMutation = useMutation({
    mutationFn: async () => {
      const payload = collectAppSyncPayload();
      return pushSyncedWebConfig(payload);
    },
    onSuccess: async () => {
      setActionMessage("App settings synced to VPS profile.");
      await queryClient.invalidateQueries({ queryKey: ["tracking-page-sync-status"] });
    },
    onError: () => setActionMessage("App settings sync failed. Confirm API key/base URL in Settings."),
  });

  const syncSummary = (trackerSyncStatus as Record<string, unknown> | undefined) || {};
  const lastSyncTs = Number(syncSummary.last_sync_ts || 0);
  const syncStatusText = privateSlice ? "private-slice" : String(syncSummary.last_sync_status || "idle");
  const syncMessage = privateSlice
    ? "Tracking sync stays hidden on the private slice because it relies on local-only endpoints."
    : String(syncSummary.message || "No import status yet.");
  const syncRowsChanged = Number(syncSummary.rows_changed || 0);

  return (
    <Shell>
      <TrackingDashboard
        rangeRows={rows}
        allRows={sourceRows}
        rangeLabel={RANGE_OPTIONS.find((option) => option.key === range)?.label ?? "All"}
        loading={trackerLoading}
      />
      <section className="mb-4 rounded-[1.5rem] border border-border bg-panel p-6 shadow-[0_14px_40px_rgba(0,0,0,0.24)]">
        <h1 className="text-2xl font-extrabold tracking-tight text-rytext">Tracking</h1>
        <p className="mt-2 text-sm text-muted">
          Every finished flip, with the profit after tax. Filter by item or time, and sync with your account.
        </p>

        <div className="mt-5 grid gap-3 lg:grid-cols-[minmax(0,1.2fr)_repeat(3,minmax(0,0.8fr))]">
          <label className="rounded-xl border border-border bg-panel2 px-4 py-3">
            <span className="mb-2 block text-xs font-semibold uppercase tracking-[0.2em] text-muted">Filter tracker by item</span>
            <input
              value={itemFilter}
              onChange={(event) => setItemFilter(event.target.value)}
              placeholder="Type an item name"
              className="w-full border-0 bg-transparent text-sm text-rytext outline-none placeholder:text-muted"
            />
          </label>

          <div className="rounded-xl border border-border bg-panel2 px-4 py-3" role="group" aria-label="Time range">
            <span className="mb-2 block text-xs font-semibold uppercase tracking-[0.2em] text-muted">Time range</span>
            <div className="flex flex-wrap gap-1.5">
              {RANGE_OPTIONS.map((option) => (
                <button
                  key={option.key}
                  type="button"
                  onClick={() => setRange(option.key)}
                  aria-pressed={range === option.key}
                  className={`rounded-lg border px-2.5 py-1 text-xs font-semibold transition ${
                    range === option.key ? "border-accent bg-accent/15 text-rytext" : "border-border text-muted hover:border-accent"
                  }`}
                >
                  {option.label}
                </button>
              ))}
            </div>
            <p className="mt-2 text-xs text-muted" data-testid="range-summary">
              {rows.length} flip{rows.length === 1 ? "" : "s"} · {rows.reduce((sum, row) => sum + getTrackingNumeric(row, "profitTotal"), 0).toLocaleString("en-US")} gp profit
            </p>
          </div>

          <button
            type="button"
            onClick={() => clearMutation.mutate()}
            disabled={privateSlice || localOnlyLive || clearMutation.isPending} title={localOnlyLive ? "Only in the desktop app on this PC" : undefined}
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-border bg-panel2 px-4 py-3 text-sm font-medium text-rytext transition hover:border-accent disabled:opacity-60"
          >
            <Trash2 size={14} />
            Clear all
          </button>

          <button
            type="button"
            onClick={() => trackerSyncMutation.mutate()}
            disabled={privateSlice || localOnlyLive || trackerSyncMutation.isPending} title={localOnlyLive ? "Only in the desktop app on this PC" : undefined}
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-border bg-panel2 px-4 py-3 text-sm font-medium text-rytext transition hover:border-accent disabled:opacity-60"
          >
            <RefreshCw size={14} className={cn(trackerSyncMutation.isPending ? "animate-spin" : "")} />
            Sync App &gt; VPS
          </button>

          <button
            type="button"
            onClick={() => appSyncMutation.mutate()}
            disabled={privateSlice || appSyncMutation.isPending}
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-border bg-panel2 px-4 py-3 text-sm font-medium text-rytext transition hover:border-accent disabled:opacity-60"
          >
            <Upload size={14} className={cn(appSyncMutation.isPending ? "animate-pulse" : "")} />
            Sync Settings &gt; VPS
          </button>
        </div>

        <div className="mt-4 grid gap-2 text-xs text-muted lg:grid-cols-2">
          <p>
            Tracker import status: <span className="font-semibold text-rytext">{syncStatusText}</span> • changed rows {syncRowsChanged.toLocaleString()}
          </p>
          <p>
            Last sync: <span className="font-semibold text-rytext"><ClientUnixTime unixTs={lastSyncTs} empty="Never" /></span>
          </p>
          <p className="lg:col-span-2">
            Summary: <span className="font-semibold text-rytext">{syncMessage}</span>
          </p>
          <p className="lg:col-span-2">
            Register profile: <span className="font-semibold text-rytext">{authPresence?.remote.has_api_key ? "Remote sync configured" : "Local-only"}</span>
          </p>
          <p className="lg:col-span-2">{actionMessage}</p>
        </div>

        {privateSlice ? (
          <div className="mt-4 rounded-xl border border-border bg-panel2 px-4 py-3 text-xs text-muted">
            Tracking register actions are intentionally disabled on the private slice. Use the local workflow or the approved live environment for tracker sync and management.
          </div>
        ) : null}
      </section>

      <section className="rounded-[1.5rem] border border-border bg-panel p-4 shadow-[0_14px_40px_rgba(0,0,0,0.24)]">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
          <span>Rows: {rows.length.toLocaleString()}</span>
          <span>Qty/Amount: {totals.totalQty.toLocaleString()}</span>
          <span>Profit total: {formatGP(totals.totalProfit)}</span>
          <span>Average ROI: {totals.averageRoi.toFixed(2)}%</span>
        </div>

        <div className="overflow-hidden rounded-xl border border-border">
          <div className="overflow-x-auto">
            <table ref={tableRef} className="stack-table w-full min-w-[1320px] border-collapse text-sm">
              <thead>
                <tr className="bg-panel2 text-left text-xs font-semibold uppercase tracking-[0.08em] text-muted">
                  <th className="px-3 py-2">Icon</th>
                  <th className="px-3 py-2">
                    <SortHeader label="Item" active={sortKey === "item"} direction={sortDirection} onClick={() => handleSort("item")} />
                  </th>
                  <th className="px-3 py-2 text-right">
                    <SortHeader label="Buy" align="right" active={sortKey === "buy"} direction={sortDirection} onClick={() => handleSort("buy")} />
                  </th>
                  <th className="px-3 py-2 text-right">
                    <SortHeader label="Sell" align="right" active={sortKey === "sell"} direction={sortDirection} onClick={() => handleSort("sell")} />
                  </th>
                  <th className="px-3 py-2 text-right">
                    <SortHeader label="Margin" align="right" active={sortKey === "margin"} direction={sortDirection} onClick={() => handleSort("margin")} />
                  </th>
                  <th className="px-3 py-2 text-right">Profit ea</th>
                  <th className="px-3 py-2 text-right">
                    <SortHeader label="Qty/Amount" align="right" active={sortKey === "qty"} direction={sortDirection} onClick={() => handleSort("qty")} />
                  </th>
                  <th className="px-3 py-2 text-right">
                    <SortHeader label="Profit total" align="right" active={sortKey === "profitTotal"} direction={sortDirection} onClick={() => handleSort("profitTotal")} />
                  </th>
                  <th className="px-3 py-2 text-right">
                    <SortHeader label="ROI %" align="right" active={sortKey === "roi"} direction={sortDirection} onClick={() => handleSort("roi")} />
                  </th>
                  <th className="px-3 py-2 text-right">
                    <SortHeader label="Date time" align="right" active={sortKey === "timestamp"} direction={sortDirection} onClick={() => handleSort("timestamp")} />
                  </th>
                  <th className="px-3 py-2 text-right">Delete</th>
                </tr>
              </thead>
              <tbody>
                {trackerLoading ? (
                  Array.from({ length: 8 }).map((_, index) => (
                    <tr key={`tracking-skeleton-${index}`} className="border-t border-border">
                      <td className="px-3 py-2" colSpan={11}>
                        <Skeleton className="h-8 w-full" />
                      </td>
                    </tr>
                  ))
                ) : rows.length ? (
                  rows.map((row, index) => {
                    const id = getNumberField(row, ["id"]);
                    const itemId = getNumberField(row, ["item_id"]);
                    const itemName = getStringField(row, ["name", "item_name"]) || `Item ${itemId || index + 1}`;
                    const buy = getNumberField(row, ["buy", "buy_price"]);
                    const sell = getNumberField(row, ["sell", "sell_price"]);
                    const margin = getNumberField(row, ["profit_unit", "margin_gp"]);
                    const qty = getNumberField(row, ["qty"]);
                    const profitTotal = getNumberField(row, ["est_profit"]);
                    const roiPct = getNumberField(row, ["roi_pct"]);
                    const ts = getNumberField(row, ["ts", "timestamp", "created_at"]);

                    return (
                      <tr key={`${id || itemId || itemName}-${ts}-${qty}-${buy}-${sell}`} className="theme-hover-bg border-t border-border transition-colors">
                        <td className="px-3 py-2">
                          {itemId > 0 ? (
                            <ItemIconImg itemId={itemId} alt={itemName} size={26} className="object-contain" />
                          ) : (
                            <span className="text-xs text-muted">-</span>
                          )}
                        </td>
                        <td className="px-3 py-2 text-rytext">
                          <button
                            type="button"
                            onClick={() => router.push(`/item/${encodeURIComponent(itemName)}`)}
                            className="text-left text-accent transition hover:text-accent-2"
                          >
                            {itemName}
                          </button>
                        </td>
                        <td className="px-3 py-2 text-right mono">{formatGP(buy)}</td>
                        <td className="px-3 py-2 text-right mono">{formatGP(sell)}</td>
                        <td className={cn("px-3 py-2 text-right mono font-semibold", margin > 0 ? "text-ok" : "text-rytext")}>{formatGP(margin)}</td>
                        <td className="px-3 py-2 text-right mono">{formatGP(margin)}</td>
                        <td className="px-3 py-2 text-right mono">{qty.toLocaleString()}</td>
                        <td className="px-3 py-2 text-right mono">{formatGP(profitTotal)}</td>
                        <td className="px-3 py-2 text-right mono">{roiPct.toFixed(2)}%</td>
                        <td className="px-3 py-2 text-right text-xs text-muted"><ClientUnixTime unixTs={ts} /></td>
                        <td className="px-3 py-2 text-right">
                          <button
                            type="button"
                            disabled={id <= 0 || localOnlyLive || deleteMutation.isPending} title={localOnlyLive ? "Only in the desktop app on this PC" : undefined}
                            onClick={() => deleteMutation.mutate(id)}
                            className="rounded-lg border border-border bg-panel2 px-2 py-1 text-xs text-rytext transition hover:border-accent disabled:opacity-60"
                          >
                            Delete
                          </button>
                        </td>
                      </tr>
                    );
                  })
                ) : (
                  <tr>
                    <td colSpan={11} className="px-3 py-8 text-center text-sm text-muted">
                      {trackerError ? "Tracker data unavailable." : "No tracking rows found for this filter."}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </Shell>
  );
}

function getNumberField(row: TrackerRow, keys: string[]) {
  for (const key of keys) {
    const value = Number(row[key] ?? 0);
    if (Number.isFinite(value)) {
      return value;
    }
  }
  return 0;
}

function getStringField(row: TrackerRow, keys: string[]) {
  for (const key of keys) {
    const value = String(row[key] ?? "").trim();
    if (value) {
      return value;
    }
  }
  return "";
}

function collectAppSyncPayload(): SyncedWebConfigPayload {
  return buildRemoteUserSyncPayload(loadBrowserUserSyncState());
}

function getTrackingNumeric(row: TrackerRow, key: TrackingSortKey) {
  switch (key) {
    case "buy":
      return getNumberField(row, ["buy", "buy_price"]);
    case "sell":
      return getNumberField(row, ["sell", "sell_price"]);
    case "margin":
      return getNumberField(row, ["profit_unit", "margin_gp"]);
    case "qty":
      return getNumberField(row, ["qty"]);
    case "profitTotal":
      return getNumberField(row, ["est_profit"]);
    case "roi":
      return getNumberField(row, ["roi_pct"]);
    case "timestamp":
      return getNumberField(row, ["ts", "timestamp", "created_at", "id"]);
    default:
      return 0;
  }
}

function SortHeader({
  label,
  active,
  direction,
  onClick,
  align = "left",
}: {
  label: string;
  active: boolean;
  direction: "asc" | "desc";
  onClick: () => void;
  align?: "left" | "right";
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "inline-flex items-center gap-1 transition-colors hover:text-rytext",
        align === "right" ? "justify-end" : "justify-start",
        active ? "text-rytext" : "text-muted",
      )}
    >
      <span>{label}</span>
      <span className="mono text-[10px]">{active ? (direction === "desc" ? "▼" : "▲") : "·"}</span>
    </button>
  );
}
