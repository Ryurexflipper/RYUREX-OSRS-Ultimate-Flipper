"use client";

import { useStackTableLabels } from "@/lib/hooks/useStackTableLabels";
import Image from "next/image";
import Link from "next/link";
import { itemHref } from "@/components/shared/ItemLink";
import { useState } from "react";
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  flexRender,
  type SortingState,
  type ColumnDef,
} from "@tanstack/react-table";
import { Shell } from "@/components/layout/Shell";
import { Skeleton } from "@/components/ui/skeleton";
import { useAnalytics } from "@/hooks/useAnalytics";
import { type AnalyticsRow } from "@/lib/schemas/analytics";
import { formatGP, formatAge } from "@/lib/utils/format";
import { cn } from "@/lib/utils/cn";

const STRATEGY_CLS: Record<string, string> = {
  flip: "text-accent",
  mean_revert: "text-ok",
  momentum: "text-gold",
};

function itemIconSrc(name: string) {
  return `/api/proxy/icon?name=${encodeURIComponent(name)}`;
}

const COLUMNS: ColumnDef<AnalyticsRow>[] = [
  {
    accessorKey: "item_name",
    header: "Item",
    cell: ({ row }) => (
      <Link href={itemHref(row.original.item_name)} className="flex items-center gap-2 hover:text-accent hover:underline">
        <Image src={itemIconSrc(row.original.item_name)} alt="" width={18} height={18} unoptimized className="image-render-pixel object-contain" style={{ width: "auto", height: "auto" }} />
        <span>{row.original.item_name}</span>
      </Link>
    ),
  },
  { accessorKey: "current_price", header: "Buy Avg", cell: ({ getValue }) => getValue<number>().toLocaleString() },
  { accessorKey: "sell_target", header: "Sell Target", cell: ({ getValue }) => getValue<number>().toLocaleString() },
  { accessorKey: "avg_pnl_pct", header: "Margin %", cell: ({ getValue }) => `${getValue<number>().toFixed(2)}%` },
  { accessorKey: "buy_limit", header: "GE Limit", cell: ({ getValue }) => getValue<number>().toLocaleString() },
  { accessorKey: "expected_gp_24h", header: "Pot. Profit/day", cell: ({ getValue }) => formatGP(getValue<number>()) },
  { accessorKey: "win_rate", header: "% Profitable", cell: ({ getValue }) => `${(getValue<number>() * 100).toFixed(1)}%` },
  { accessorKey: "trades_per_24h", header: "Trades/day", cell: ({ getValue }) => getValue<number>().toFixed(1) },
  { accessorKey: "sharpe", header: "Sharpe", cell: ({ getValue }) => getValue<number>().toFixed(2) },
  {
    accessorKey: "strategy",
    header: "Strategy",
    cell: ({ getValue }) => {
      const s = getValue<string>();
      return <span className={STRATEGY_CLS[s] ?? "text-muted"}>{s}</span>;
    },
  },
  { accessorKey: "regime", header: "Regime" },
];

export function AnalyticsClient() {
  const tableRef = useStackTableLabels();
  const { data, isFetching, isLoading, isError, error } = useAnalytics();
  const [sorting, setSorting] = useState<SortingState>([{ id: "expected_gp_24h", desc: true }]);

  // eslint-disable-next-line react-hooks/incompatible-library -- TanStack Table is intentionally used here for interactive client-side tables.
  const table = useReactTable({
    data: data?.items ?? [],
    columns: COLUMNS,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  const generatedAt = data?.generated_at ?? 0;

  return (
    <Shell>
      <section className="mb-5 rounded-[1.5rem] border border-border bg-panel p-6 shadow-[0_14px_40px_rgba(0,0,0,0.24)]">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight">Analytics</h1>
          <p className="mt-1 text-sm text-muted">
            Items: <span className="font-semibold text-text">{data?.count ?? 0}</span>
            {" · "}Updated: <span className="font-semibold text-text">{generatedAt > 0 ? formatAge(generatedAt) : "Waiting"}</span>
            {isFetching && <span className="ml-2 text-muted">↻</span>}
          </p>
        </div>
      </section>

      {isLoading && !data ? (
        <Skeleton className="h-64 rounded-2xl bg-panel" />
      ) : isError ? (
        <section className="rounded-[1.5rem] border border-border bg-panel p-6 text-sm text-muted shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
          Failed to load analytics. Check the local API runtime and refresh.
          <div className="mt-2 text-xs text-muted">{error instanceof Error ? error.message : "Unknown error"}</div>
        </section>
      ) : (
        <section className="rounded-[1.5rem] border border-border bg-panel p-5 shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
          <div className="overflow-x-auto rounded-2xl border border-border bg-panel-2">
            <table ref={tableRef} className="stack-table w-full min-w-[1100px] border-collapse text-sm">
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
                    <td colSpan={COLUMNS.length} className="px-3 py-8 text-center text-muted">No analytics data available.</td>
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
    </Shell>
  );
}

export { cn };
