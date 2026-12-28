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
import { useSlotAdvisor } from "@/hooks/useSlotAdvisor";
import { type SlotAdvisorRow } from "@/lib/schemas/slotAdvisor";
import { formatAge } from "@/lib/utils/format";

const ACTION_CLS: Record<string, string> = {
  SELL_NOW: "text-ok font-bold",
  COMPLETE: "text-ok",
  RAISE_BID: "text-warn",
  LOWER_ASK: "text-warn",
  LOWER_BID: "text-warn",
  RAISE_ASK: "text-warn",
  COLLECT_CANCELLED: "text-warn",
  HOLD_LOSS: "text-bad",
  ABORT: "text-bad",
  OK: "text-text",
  NO_DATA: "text-muted",
  NO_PRICE: "text-muted",
};

function itemIconSrc(name: string) {
  return `/api/proxy/icon?name=${encodeURIComponent(name)}`;
}

export function SlotAdvisorClient() {
  const tableRef = useStackTableLabels();
  const router = useRouter();
  const { data, isFetching, isLoading, isError, error, refetch } = useSlotAdvisor();
  const cutoverBlocked = data?.status === "forbidden";
  const [sorting, setSorting] = useState<SortingState>([{ id: "slot", desc: false }]);

  const columns = useMemo<ColumnDef<SlotAdvisorRow>[]>(() => [
    { accessorKey: "slot", header: "Slot", size: 60 },
    {
      accessorKey: "item_name",
      header: "Item",
      cell: ({ row }) => (
        <button
          type="button"
          onClick={() => router.push(`/item/${encodeURIComponent(row.original.item_name)}`)}
          className="inline-flex items-center gap-2 text-left text-accent transition hover:text-accent-2"
        >
          <Image src={itemIconSrc(row.original.item_name)} alt={row.original.item_name} width={18} height={18} unoptimized className="image-render-pixel object-contain" style={{ width: "auto", height: "auto" }} />
          <span>{row.original.item_name}</span>
        </button>
      ),
    },
    {
      accessorKey: "is_buy",
      header: "Type",
      cell: ({ getValue }) => (
        <span className={getValue<boolean>() ? "text-ok font-semibold" : "text-warn font-semibold"}>
          {getValue<boolean>() ? "BUY" : "SELL"}
        </span>
      ),
    },
    { accessorKey: "status", header: "Status" },
    {
      accessorKey: "offer_price",
      header: "Your Price",
      cell: ({ getValue }) => getValue<number>().toLocaleString(),
    },
    {
      accessorKey: "market_hi",
      header: "Market Hi",
      cell: ({ getValue }) => getValue<number>().toLocaleString(),
    },
    {
      accessorKey: "market_lo",
      header: "Market Lo",
      cell: ({ getValue }) => getValue<number>().toLocaleString(),
    },
    {
      accessorKey: "action",
      header: "Action",
      cell: ({ getValue }) => {
        const a = getValue<string>();
        return <span className={ACTION_CLS[a] ?? "text-muted"}>{a}</span>;
      },
    },
    {
      accessorKey: "detail",
      header: "Signal",
      cell: ({ getValue }) => <span className="text-xs text-muted">{getValue<string>() || "—"}</span>,
    },
    {
      accessorKey: "suggested_price",
      header: "Predicted",
      cell: ({ getValue }) => {
        const v = getValue<number | null>();
        return v != null ? v.toLocaleString() : "—";
      },
    },
    {
      accessorKey: "gp_impact",
      header: "GP Impact",
      cell: ({ getValue }) => {
        const v = getValue<number | null>();
        if (v == null) return "—";
        return <span className={v >= 0 ? "text-ok" : "text-bad"}>{v >= 0 ? "+" : ""}{v.toLocaleString()}</span>;
      },
    },
    {
      id: "fill_pct",
      header: "Fill %",
      accessorFn: (row) => row.qty_total > 0 ? (row.qty_filled / row.qty_total) * 100 : 0,
      cell: ({ getValue }) => `${getValue<number>().toFixed(0)}%`,
    },
  ], [router]);

  // eslint-disable-next-line react-hooks/incompatible-library -- TanStack Table is intentionally used here for interactive client-side tables.
  const table = useReactTable({
    data: data?.offers ?? [],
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
            <h1 className="text-3xl font-extrabold tracking-tight">GE Slot Advisor</h1>
            <p className="mt-1 text-sm text-muted">
              Character: <span className="font-semibold text-text">{data?.character || "—"}</span>
              {" · "}Free slots: <span className="font-semibold text-ok">{data?.free_slots ?? "—"}</span>
              {" · "}Offers: <span className="font-semibold text-text">{data?.count ?? 0}</span>
              {" · "}Updated: <span className="font-semibold text-text">{generatedAt > 0 ? formatAge(generatedAt) : "Waiting"}</span>
              {isFetching && <span className="ml-2 text-muted">↻</span>}
            </p>
          </div>
          <button
            type="button"
            onClick={() => void refetch()}
            disabled={cutoverBlocked}
            className="inline-flex items-center gap-2 rounded-xl border border-border bg-panel-2 px-3 py-2 text-sm font-medium text-text transition hover:border-accent"
          >
            <RefreshCw className={isFetching ? "h-4 w-4 animate-spin" : "h-4 w-4"} />
            {cutoverBlocked ? "Public cutover disabled" : "Refresh"}
          </button>
        </div>
        <p className="mt-3 text-xs text-muted">
          Your slots come from the Ryurexflipper RuneLite plugin: turn on &quot;Send my GE offers&quot;, log in and open the Grand Exchange once.
        </p>
      </section>

      {cutoverBlocked ? (
        <section className="mb-5 rounded-[1.5rem] border border-border bg-panel p-4 text-sm text-muted shadow-[0_14px_40px_rgba(0,0,0,0.18)]">
          Slot advisor is disabled for public cutover until it no longer depends on local GUI/operator state.
        </section>
      ) : null}

      {isLoading && !data ? (
        <Skeleton className="h-64 rounded-2xl bg-panel" />
      ) : isError ? (
        <section className="rounded-[1.5rem] border border-border bg-panel p-6 text-sm text-muted shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
          Failed to load GE slot advisor data. Check the local API runtime and refresh.
          <div className="mt-2 text-xs text-muted">{error instanceof Error ? error.message : "Unknown error"}</div>
        </section>
      ) : (
        <section className="rounded-[1.5rem] border border-border bg-panel p-5 shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
          <div className="overflow-x-auto rounded-2xl border border-border bg-panel-2">
            <table ref={tableRef} className="stack-table w-full min-w-[900px] border-collapse text-sm">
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
                    <td colSpan={columns.length} className="px-3 py-8 text-center text-muted">
                      No active GE offers found. Open the game to sync slot data.
                    </td>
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
