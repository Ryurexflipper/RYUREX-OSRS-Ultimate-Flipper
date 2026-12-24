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
import { useSnipe } from "@/hooks/useSnipe";
import { type SnipeRow } from "@/lib/schemas/snipe";
import { formatAge } from "@/lib/utils/format";

function itemIconSrc(name: string) {
  return `/api/proxy/icon?name=${encodeURIComponent(name)}`;
}

function hoursAgoClass(h: number | null | undefined) {
  if (h == null) return "text-muted";
  if (h > 24) return "text-warn";
  if (h > 12) return "text-gold";
  if (h > 6) return "text-accent";
  return "text-muted";
}

export function SnipeClient() {
  const tableRef = useStackTableLabels();
  const router = useRouter();
  const { data, isFetching, isLoading, isError, error, refetch } = useSnipe();
  const [sorting, setSorting] = useState<SortingState>([{ id: "hours_ago", desc: true }]);

  const columns = useMemo<ColumnDef<SnipeRow>[]>(() => [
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
    {
      accessorKey: "hours_ago",
      header: "Hours Ago",
      cell: ({ getValue }) => {
        const h = getValue<number | null>();
        return <span className={hoursAgoClass(h)}>{h != null ? `${h.toFixed(1)}h` : "—"}</span>;
      },
    },
    { accessorKey: "mid", header: "Mid Price", cell: ({ getValue }) => getValue<number>().toLocaleString() },
    { accessorKey: "high", header: "High", cell: ({ getValue }) => getValue<number>().toLocaleString() },
    { accessorKey: "low", header: "Low", cell: ({ getValue }) => getValue<number>().toLocaleString() },
    { accessorKey: "vol_hr", header: "Vol/Hr", cell: ({ getValue }) => getValue<number>().toLocaleString() },
    { accessorKey: "spread_pct", header: "Spread %", cell: ({ getValue }) => `${getValue<number>().toFixed(2)}%` },
    { accessorKey: "limit", header: "GE Limit", cell: ({ getValue }) => getValue<number | null>() != null ? getValue<number>().toLocaleString() : "—" },
  ], [router]);

  // eslint-disable-next-line react-hooks/incompatible-library -- TanStack Table is intentionally used here for interactive client-side tables.
  const table = useReactTable({
    data: data?.items ?? [],
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  const generatedAt = data?.generated_at ?? 0;

  return (
    <Shell>
      <section className="mb-5 rounded-[1.5rem] border border-border bg-panel p-6 shadow-[0_14px_40px_rgba(0,0,0,0.24)]">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
          <h1 className="text-3xl font-extrabold tracking-tight">Snipe Candidates</h1>
          <p className="mt-1 text-sm text-muted">
            Items: <span className="font-semibold text-text">{data?.count ?? 0}</span>
            {" · "}Updated: <span className="font-semibold text-text">{generatedAt > 0 ? formatAge(generatedAt) : "Waiting"}</span>
            {isFetching && <span className="ml-2">↻</span>}
          </p>
          </div>
          <button
            type="button"
            onClick={() => void refetch()}
            className="inline-flex items-center gap-2 rounded-xl border border-border bg-panel-2 px-3 py-2 text-sm font-medium text-text transition hover:border-accent"
          >
            <RefreshCw className={isFetching ? "h-4 w-4 animate-spin" : "h-4 w-4"} />
            Refresh
          </button>
        </div>
      </section>

      {isLoading && !data ? (
        <Skeleton className="h-64 rounded-2xl bg-panel" />
      ) : isError ? (
        <section className="rounded-[1.5rem] border border-border bg-panel p-6 text-sm text-muted shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
          Failed to load snipe candidates. Check the local API runtime and refresh.
          <div className="mt-2 text-xs text-muted">{error instanceof Error ? error.message : "Unknown error"}</div>
        </section>
      ) : (
        <section className="rounded-[1.5rem] border border-border bg-panel p-5 shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
          <div className="overflow-x-auto rounded-2xl border border-border bg-panel-2">
            <table ref={tableRef} className="stack-table w-full min-w-[800px] border-collapse text-sm">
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
                  <tr><td colSpan={columns.length} className="px-3 py-8 text-center text-muted">No snipe candidates.</td></tr>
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
