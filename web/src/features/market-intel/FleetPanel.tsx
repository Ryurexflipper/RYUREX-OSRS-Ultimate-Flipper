"use client";

import { useStackTableLabels } from "@/lib/hooks/useStackTableLabels";
import Image from "next/image";
import { useMemo, useState } from "react";
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  flexRender,
  type SortingState,
  type ColumnDef,
} from "@tanstack/react-table";
import { Skeleton } from "@/components/ui/skeleton";
import { usePaperTrader } from "@/hooks/usePaperTrader";
import { type PaperTraderPayload, type PaperTraderTrade } from "@/lib/schemas/paperTrader";
import { computePaperTraderMetrics, HOLDOUT_FRACTION, type PaperTraderMetrics } from "@/lib/paperTraderMetrics";
import { formatGP, formatAge } from "@/lib/utils/format";
import { cn } from "@/lib/utils/cn";

const STATUS_CLS: Record<string, string> = {
  open: "text-accent",
  buy_queued: "text-accent",
  buy_filled: "text-gold",
  sell_queued: "text-warn",
  closed: "text-ok",
  cancelled: "text-muted",
  aborted: "text-bad",
};

function itemIconSrc(name: string) {
  return `/api/proxy/icon?name=${encodeURIComponent(name)}`;
}

const COLUMNS: ColumnDef<PaperTraderTrade>[] = [
  { accessorKey: "client_id", header: "AI Preset", cell: ({ getValue }) => <span className="text-xs text-muted">{getValue<string>()}</span> },
  { accessorKey: "id", header: "Trade ID" },
  {
    accessorKey: "item_name",
    header: "Item",
    cell: ({ row }) => (
      <div className="flex items-center gap-2">
        <Image src={itemIconSrc(row.original.item_name)} alt={row.original.item_name} width={18} height={18} unoptimized className="image-render-pixel object-contain" style={{ width: "auto", height: "auto" }} />
        <span>{row.original.item_name}</span>
      </div>
    ),
  },
  {
    accessorKey: "status",
    header: "Status",
    cell: ({ getValue }) => {
      const s = getValue<string>();
      return <span className={cn("font-semibold", STATUS_CLS[s] ?? "text-muted")}>{s}</span>;
    },
  },
  { accessorKey: "slot", header: "Slot", cell: ({ getValue }) => getValue<number | null>() ?? "—" },
  { accessorKey: "qty", header: "Qty", cell: ({ getValue }) => getValue<number>().toLocaleString() },
  { accessorKey: "buy_price", header: "Buy", cell: ({ getValue }) => getValue<number | null>() != null ? getValue<number>().toLocaleString() : "—" },
  { accessorKey: "sell_price", header: "Sell", cell: ({ getValue }) => getValue<number | null>() != null ? getValue<number>().toLocaleString() : "—" },
  { accessorKey: "pred_profit_unit", header: "Pred Profit", cell: ({ getValue }) => getValue<number | null>() != null ? formatGP(getValue<number>()) : "—" },
  {
    accessorKey: "actual_profit",
    header: "Actual Profit",
    cell: ({ getValue }) => {
      const v = getValue<number | null>();
      if (v == null) return "—";
      return <span className={v >= 0 ? "text-ok" : "text-bad"}>{v >= 0 ? "+" : ""}{formatGP(v)}</span>;
    },
  },
  { accessorKey: "pred_roi_pct", header: "Pred ROI", cell: ({ getValue }) => getValue<number | null>() != null ? `${getValue<number>().toFixed(2)}%` : "—" },
  { accessorKey: "actual_roi_pct", header: "Act ROI", cell: ({ getValue }) => getValue<number | null>() != null ? `${getValue<number>().toFixed(2)}%` : "—" },
  { accessorKey: "vol_daily", header: "Vol (1h)", cell: ({ getValue }) => getValue<number | null>() != null ? getValue<number>().toLocaleString() : "—" },
  { accessorKey: "confidence", header: "Conf", cell: ({ getValue }) => getValue<number | null>() != null ? getValue<number>().toFixed(2) : "—" },
  { accessorKey: "open_ts", header: "Opened", cell: ({ getValue }) => formatAge(getValue<number | null>()) },
  { accessorKey: "closed_ts", header: "Closed", cell: ({ getValue }) => formatAge(getValue<number | null>()) },
  { accessorKey: "exit_reason", header: "Exit", cell: ({ getValue }) => <span className="text-xs text-muted">{getValue<string | null>() ?? "—"}</span> },
];

const EXIT_LABELS: Record<string, string> = {
  target_reached: "Target",
  stop_loss: "Stop",
  timeout: "Timeout",
  buy_unfilled: "Unfilled buy",
};

function fmtNum(v: number | null, digits = 2): string {
  return v == null || !Number.isFinite(v) ? "—" : v.toFixed(digits);
}

function signedGP(v: number | null): string {
  if (v == null || !Number.isFinite(v)) return "—";
  return `${v > 0 ? "+" : ""}${formatGP(v)}`;
}

function tStatNote(t: number | null): string {
  if (t == null) return "needs 2+ trades";
  if (Math.abs(t) < 2) return "could be luck (under 2)";
  if (Math.abs(t) < 3) return "promising (2 to 3)";
  return "strong (3+)";
}

function Kpi({ label, value, note, tone }: { label: string; value: string; note?: string; tone?: "ok" | "bad" }) {
  return (
    <div className="rounded-2xl border border-border bg-panel-2 px-4 py-3">
      <div className="text-xs font-semibold uppercase tracking-wide text-muted">{label}</div>
      <div className={cn("mt-1 text-xl font-extrabold tabular-nums", tone === "ok" ? "text-ok" : tone === "bad" ? "text-bad" : "text-text")}>
        {value}
      </div>
      {note && <div className="mt-0.5 text-xs text-muted">{note}</div>}
    </div>
  );
}

function toneOf(v: number | null): "ok" | "bad" | undefined {
  if (v == null || v === 0) return undefined;
  return v > 0 ? "ok" : "bad";
}

function MetricsPanel({ m }: { m: PaperTraderMetrics }) {
  const exitEntries = Object.entries(m.exitMix).sort((a, b) => b[1] - a[1]);
  const exitTotal = exitEntries.reduce((s, [, n]) => s + n, 0);
  return (
    <section aria-label="Simulation statistics" className="mb-5 rounded-[1.5rem] border border-border bg-panel p-5 shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <Kpi label="Net profit" value={signedGP(m.netProfit)} note={`gross ${signedGP(m.grossProfit)} · tax ${formatGP(m.taxPaid)}`} tone={toneOf(m.netProfit)} />
        <Kpi label="t-stat" value={fmtNum(m.tStat)} note={tStatNote(m.tStat)} />
        <Kpi label="Avg per flip" value={signedGP(m.expectancy)} note={`${m.trades.toLocaleString()} filled flips`} tone={toneOf(m.expectancy)} />
        <Kpi label="Profit factor" value={fmtNum(m.profitFactor)} note="GP won / GP lost" />
        <Kpi label="Max drawdown" value={m.maxDrawdown > 0 ? `-${formatGP(m.maxDrawdown)}` : "0"} note="worst peak-to-trough" />
        <Kpi label="GP / slot-hour" value={signedGP(m.gpPerSlotHour)} note={`${fmtNum(m.slotHours, 0)} slot-hours used`} tone={toneOf(m.gpPerSlotHour)} />
      </div>
      <div className="mt-4 grid gap-3 text-sm text-muted md:grid-cols-3">
        <p>
          <span className="font-semibold text-text">Recent {Math.round(HOLDOUT_FRACTION * 100)}% of flips:</span>{" "}
          {m.holdout.trades > 0
            ? `${m.holdout.trades} flips, ${signedGP(m.holdout.netProfit)}, avg ${signedGP(m.holdout.expectancy)}, t-stat ${fmtNum(m.holdout.tStat)}`
            : "not enough flips yet"}
        </p>
        <p>
          <span className="font-semibold text-text">How trades ended:</span>{" "}
          {exitTotal > 0
            ? exitEntries.map(([k, n]) => `${EXIT_LABELS[k] ?? k} ${Math.round((n / exitTotal) * 100)}%`).join(" · ")
            : "none closed yet"}
        </p>
        <p>
          <span className="font-semibold text-text">Fill time vs estimate:</span>{" "}
          {m.fillTimeRatio != null ? `${fmtNum(m.fillTimeRatio, 1)}x the estimate (median)` : "no completed flips yet"}
        </p>
        <p className="md:col-span-3">
          <span className="font-semibold text-text">Open positions:</span>{" "}
          {m.heldCount === 0
            ? "none held"
            : m.openUnrealised == null
              ? `${m.heldCount} held, no live price`
              : `${m.heldCount} held, ${signedGP(m.openUnrealised)} if sold now after tax${m.openUnpriced > 0 ? ` (${m.openUnpriced} without a live price)` : ""} · closed plus open ${signedGP(m.netProfit + m.openUnrealised)}`}
        </p>
      </div>
      <p className="mt-3 text-xs text-muted">
        Simulated results, not real trades and not a promise of profit. Orders fill only after the market trades at or through the
        limit price, every sale pays GE tax, and forced exits sell at the insta-sell price.
      </p>
    </section>
  );
}

export function FleetPanel({
  initialData,
  itemFilter,
  onClearFilter,
  onSelectItem,
  signalItems,
  onShowSignal,
}: {
  initialData: PaperTraderPayload;
  itemFilter: string | null;
  onClearFilter: () => void;
  onSelectItem: (item: string) => void;
  signalItems: Set<string>;
  onShowSignal: (item: string) => void;
}) {
  const tableRef = useStackTableLabels();
  const { data, isFetching } = usePaperTrader(initialData);
  const [sorting, setSorting] = useState<SortingState>([{ id: "id", desc: true }]);

  const trades = useMemo(() => {
    const all = data?.trades ?? [];
    return itemFilter ? all.filter((t) => t.item_name.toLowerCase() === itemFilter.toLowerCase()) : all;
  }, [data?.trades, itemFilter]);
  const metrics = useMemo(() => computePaperTraderMetrics(trades), [trades]);
  const totalProfit = metrics.netProfit;

  const columns = useMemo<ColumnDef<PaperTraderTrade>[]>(
    () =>
      COLUMNS.map((col) =>
        "accessorKey" in col && col.accessorKey === "item_name"
          ? {
              ...col,
              cell: ({ row }) => {
                const name = row.original.item_name;
                return (
                  <div className="flex items-center gap-2">
                    <Image src={itemIconSrc(name)} alt={name} width={18} height={18} unoptimized className="image-render-pixel object-contain" style={{ width: "auto", height: "auto" }} />
                    <button type="button" onClick={() => onSelectItem(name)} className="hover:text-accent hover:underline" title="Show only this item">
                      {name}
                    </button>
                    {signalItems.has(name.toLowerCase()) && (
                      <button type="button" onClick={() => onShowSignal(name)} className="rounded-md border border-border px-1.5 text-[10px] font-semibold uppercase text-accent hover:bg-hover-bg" title="Show this item's signals">
                        signal
                      </button>
                    )}
                  </div>
                );
              },
            }
          : col,
      ),
    [onSelectItem, onShowSignal, signalItems],
  );

  // eslint-disable-next-line react-hooks/incompatible-library -- TanStack Table is intentionally used here for interactive client-side tables.
  const table = useReactTable({
    data: trades,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  return (
    <>
      <p className="mb-4 text-sm text-muted">
        Local fleet runs only. Runs: <span className="font-semibold text-text">{data?.runs.length ?? 0}</span>
        {" · "}Total Profit: <span className={cn("font-semibold", totalProfit >= 0 ? "text-ok" : "text-bad")}>{formatGP(totalProfit)}</span>
        {" · "}Trades: <span className="font-semibold text-text">{trades.length}</span>
        {isFetching && <span className="ml-2 text-muted">↻</span>}
        {itemFilter && (
          <>
            {" · "}Item: <span className="font-semibold text-text">{itemFilter}</span>{" "}
            <button type="button" onClick={onClearFilter} className="ml-1 rounded-md border border-border px-2 text-xs hover:bg-hover-bg">Clear</button>
          </>
        )}
      </p>

      {data && trades.length > 0 && <MetricsPanel m={metrics} />}
      {!data ? (
        <Skeleton className="h-64 rounded-2xl bg-panel" />
      ) : (
        <section className="rounded-[1.5rem] border border-border bg-panel p-5 shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
          <div className="overflow-x-auto rounded-2xl border border-border bg-panel-2">
            <table ref={tableRef} className="stack-table w-full min-w-[1400px] border-collapse text-sm">
              <thead>
                {table.getHeaderGroups().map((hg) => (
                  <tr key={hg.id} className="bg-panel text-xs font-semibold uppercase tracking-wide text-muted">
                    {hg.headers.map((header) => (
                      <th
                        key={header.id}
                        className="cursor-pointer px-3 py-2 text-center select-none"
                        onClick={header.column.getToggleSortingHandler()}
                      >
                        {flexRender(header.column.columnDef.header, header.getContext())}
                        {header.column.getIsSorted() === "asc" ? " ↑" : header.column.getIsSorted() === "desc" ? " ↓" : ""}
                      </th>
                    ))}
                  </tr>
                ))}
              </thead>
              <tbody>
                {table.getRowModel().rows.length === 0 ? (
                  <tr>
                    <td colSpan={columns.length} className="px-3 py-8 text-center text-muted">No paper trades yet.</td>
                  </tr>
                ) : (
                  table.getRowModel().rows.map((row) => (
                    <tr key={row.id} className="border-t border-border/60 hover:bg-hover-bg transition-colors">
                      {row.getVisibleCells().map((cell) => (
                        <td key={cell.id} className="px-3 py-2 text-center">
                          {flexRender(cell.column.columnDef.cell, cell.getContext())}
                        </td>
                      ))}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  );
}
