"use client";

import { useStackTableLabels } from "@/lib/hooks/useStackTableLabels";
import Image from "next/image";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  flexRender,
  type SortingState,
  type ColumnDef,
} from "@tanstack/react-table";
import { RefreshCw } from "lucide-react";
import { Shell } from "@/components/layout/Shell";
import { Skeleton } from "@/components/ui/skeleton";
import { useDumps } from "@/hooks/useDumps";
import { type DumpRow } from "@/lib/schemas/dumps";
import { formatGP } from "@/lib/utils/format";
import { BacktestNote } from "@/components/shared/BacktestNote";

function itemIconSrc(name: string) {
  return `/api/proxy/icon?name=${encodeURIComponent(name)}`;
}

export function DumpsClient() {
  const tableRef = useStackTableLabels();
  const router = useRouter();
  const [alpha, setAlpha] = useState(1.03);
  const [minRoi, setMinRoi] = useState(1.0);
  const [minVol, setMinVol] = useState(20000);
  const [maxAgeHours, setMaxAgeHours] = useState(6);
  const params = { alpha, min_roi: minRoi, min_daily_vol: minVol, max_age_hours: maxAgeHours, limit: 50 };
  const { data, isFetching, isLoading, isError, error, refetch } = useDumps(params);
  const rows = data?.rows ?? [];
  const summary = data?.summary;
  const updatedLabel = summary?.max_age_hours != null ? `≤ ${summary.max_age_hours}h old` : "Waiting";

  const columns = useMemo<ColumnDef<DumpRow>[]>(() => [
    {
      accessorKey: "name",
      header: "Item",
      cell: ({ row }) => (
        <button
          type="button"
          onClick={() => router.push(`/item/${encodeURIComponent(row.original.name)}`)}
          className="inline-flex items-center gap-2 text-left text-accent transition hover:text-accent-2"
        >
          <Image src={itemIconSrc(row.original.name)} alt={row.original.name} width={18} height={18} unoptimized className="image-render-pixel object-contain" style={{ width: "auto", height: "auto" }} />
          <span>{row.original.name}</span>
        </button>
      ),
    },
    { accessorKey: "buy_now", header: "Buy Now", cell: ({ getValue }) => getValue<number>().toLocaleString() },
    { accessorKey: "hourly_high", header: "1h Avg High", cell: ({ getValue }) => getValue<number | null>() != null ? getValue<number>().toLocaleString() : "—" },
    { accessorKey: "pred_sell", header: "Pred Sell", cell: ({ getValue }) => getValue<number | null>() != null ? getValue<number>().toLocaleString() : "—" },
    { accessorKey: "discount_pct", header: "Discount %", cell: ({ getValue }) => `${getValue<number>().toFixed(2)}%` },
    { accessorKey: "profit_unit", header: "Profit/Unit", cell: ({ getValue }) => formatGP(getValue<number>()) },
    { accessorKey: "pot_profit_k", header: "Pot. Profit", cell: ({ getValue }) => Math.round(getValue<number>() * 1000).toLocaleString("en-US") },
    { accessorKey: "roi_pct", header: "ROI %", cell: ({ getValue }) => `${getValue<number>().toFixed(2)}%` },
    { accessorKey: "daily_vol", header: "Daily Vol", cell: ({ getValue }) => getValue<number | null>() != null ? getValue<number>().toLocaleString() : "—" },
    { accessorKey: "ge_limit", header: "GE Limit", cell: ({ getValue }) => getValue<number | null>() != null ? getValue<number>().toLocaleString() : "—" },
    { accessorKey: "hours_ago", header: "Last Trade", cell: ({ getValue }) => getValue<number | null>() != null ? `${getValue<number>().toFixed(1)}h ago` : "—" },
    { accessorKey: "dump_score", header: "Score", cell: ({ getValue }) => getValue<number>().toFixed(2) },
  ], [router]);

  const [sorting, setSorting] = useState<SortingState>([{ id: "dump_score", desc: true }]);
  // eslint-disable-next-line react-hooks/incompatible-library -- TanStack Table is intentionally used here for interactive client-side tables.
  const table = useReactTable({
    data: rows,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  return (
    <Shell>
      <section className="mb-5 rounded-[1.5rem] border border-border bg-panel p-6 shadow-[0_14px_40px_rgba(0,0,0,0.24)]">
        <div className="flex flex-wrap items-end gap-4">
          <div>
            <h1 className="text-3xl font-extrabold tracking-tight">Dumps</h1>
            <p className="mt-1 text-sm text-muted">
              Rows: <span className="font-semibold text-text">{rows.length}</span>
              {summary?.count != null ? <><span>{" · "}</span><span>Universe: <span className="font-semibold text-text">{summary.count}</span></span></> : null}
              {" · "}Max Age: <span className="font-semibold text-text">{updatedLabel}</span>
              {summary?.source ? <><span>{" · "}</span><span className="font-semibold text-text">{summary.source}</span></> : null}
              {isFetching && <span className="ml-2">↻</span>}
            </p>
          </div>
          <div className="flex flex-wrap gap-3 ml-auto">
            <button
              type="button"
              onClick={() => void refetch()}
              className="inline-flex items-center gap-2 rounded-xl border border-border bg-panel-2 px-3 py-2 text-sm font-medium text-text transition hover:border-accent"
            >
              <RefreshCw className={isFetching ? "h-4 w-4 animate-spin" : "h-4 w-4"} />
              Refresh
            </button>
            <label className="rounded-xl border border-border bg-panel-2 px-3 py-2 text-xs text-muted">
              Alpha
              <input type="number" step="0.01" value={alpha} onChange={(e) => setAlpha(Number(e.target.value))} className="mt-1 block w-20 bg-transparent text-sm text-text outline-none" />
            </label>
            <label className="rounded-xl border border-border bg-panel-2 px-3 py-2 text-xs text-muted">
              Min ROI %
              <input type="number" step="0.1" value={minRoi} onChange={(e) => setMinRoi(Number(e.target.value))} className="mt-1 block w-20 bg-transparent text-sm text-text outline-none" />
            </label>
            <label className="rounded-xl border border-border bg-panel-2 px-3 py-2 text-xs text-muted">
              Min Daily Vol
              <input type="number" step="1000" value={minVol} onChange={(e) => setMinVol(Number(e.target.value))} className="mt-1 block w-28 bg-transparent text-sm text-text outline-none" />
            </label>
            <label className="rounded-xl border border-border bg-panel-2 px-3 py-2 text-xs text-muted">
              Max Age (h)
              <input type="number" step="1" min="1" value={maxAgeHours} onChange={(e) => setMaxAgeHours(Number(e.target.value))} className="mt-1 block w-24 bg-transparent text-sm text-text outline-none" />
            </label>
          </div>
        </div>
        <BacktestNote tool="dump" />
      </section>

      {isLoading && !data ? (
        <Skeleton className="h-64 rounded-2xl bg-panel" />
      ) : isError ? (
        <section className="rounded-[1.5rem] border border-border bg-panel p-6 text-sm text-muted shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
          Failed to load dumps. Check the local API runtime and refresh.
          <div className="mt-2 text-xs text-muted">{error instanceof Error ? error.message : "Unknown error"}</div>
        </section>
      ) : (
        <section className="rounded-[1.5rem] border border-border bg-panel p-5 shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
          <div className="overflow-x-auto rounded-2xl border border-border bg-panel-2">
            <table ref={tableRef} className="stack-table w-full min-w-[1000px] border-collapse text-sm">
              <thead>
                {table.getHeaderGroups().map((hg) => (
                  <tr key={hg.id} className="bg-panel text-xs font-semibold uppercase tracking-wide text-muted">
                    {hg.headers.map((h) => (
                      <th key={h.id} className="cursor-pointer px-3 py-2 text-center select-none" onClick={h.column.getToggleSortingHandler()}>
                        {flexRender(h.column.columnDef.header, h.getContext())}
                        {h.column.getIsSorted() === "asc" ? " ↑" : h.column.getIsSorted() === "desc" ? " ↓" : ""}
                      </th>
                    ))}
                  </tr>
                ))}
              </thead>
              <tbody>
                {table.getRowModel().rows.length === 0 ? (
                  <tr><td colSpan={columns.length} className="px-3 py-8 text-center text-muted">No dumps match the current filters.</td></tr>
                ) : (
                  table.getRowModel().rows.map((row) => (
                    <tr key={row.id} className="border-t border-border/60 hover:bg-hover-bg transition-colors">
                      {row.getVisibleCells().map((cell) => (
                        <td key={cell.id} className="px-3 py-2 text-center">{flexRender(cell.column.columnDef.cell, cell.getContext())}</td>
                      ))}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </Shell>
  );
}
