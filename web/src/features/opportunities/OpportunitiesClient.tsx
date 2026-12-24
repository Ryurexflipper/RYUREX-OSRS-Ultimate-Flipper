"use client";

import Image from "next/image";
import Link from "next/link";
import { RefreshCw } from "lucide-react";
import { Shell } from "@/components/layout/Shell";
import { Skeleton } from "@/components/ui/skeleton";
import { useOpportunities } from "@/hooks/useOpportunities";
import { type OpportunityRow } from "@/lib/schemas/opportunities";
import { isLiveSite } from "@/lib/siteMode";

export const OPPORTUNITIES_DISCLAIMER =
  "Persistent alert signals. Not proven unless marked Proven. Simulated results, not financial advice.";

/** A t-stat from fewer closed flips than this is noise; show "small sample" instead. */
export const MIN_FLIPS_FOR_TSTAT = 20;

function itemIconSrc(name: string) {
  return `/api/proxy/icon?name=${encodeURIComponent(name)}`;
}

const gp = (n: number) => n.toLocaleString();

function verdictChip(row: OpportunityRow) {
  const bt = row.backtest;
  if (!bt) return { label: "No backtest", cls: "text-muted", detail: "" };
  const flips = bt.closedFlips ?? 0;
  const t = bt.holdOutTStat;
  const stat = t != null && flips >= MIN_FLIPS_FOR_TSTAT ? `t ${t.toFixed(1)}, ${flips} flips` : `small sample, ${flips} flips`;
  const cls = bt.verdict === "worth tracking" ? "text-accent" : bt.verdict === "noise" ? "text-warn" : "text-muted";
  return { label: bt.verdict, cls, detail: stat };
}

function trackerChip(row: OpportunityRow) {
  const { state, reason } = row.tracker;
  if (state === "pinned") return { label: "Pinned", cls: "text-accent", reason: null };
  if (state === "tracking") return { label: "Tracking", cls: "text-accent", reason: null };
  if (state === "rejected") return { label: "Rejected", cls: "text-warn", reason: reason ?? null };
  return { label: "Not tracked", cls: "text-muted", reason: null };
}

export function OpportunitiesClient() {
  const live = isLiveSite();
  const { data, isFetching, isLoading, isError, refetch } = useOpportunities(live);
  const items = data?.items ?? [];

  return (
    <Shell>
      <section className="mb-5 rounded-[1.5rem] border border-border bg-panel p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-3xl font-extrabold tracking-tight">Opportunities</h1>
            <p className="mt-1 text-sm text-muted">{OPPORTUNITIES_DISCLAIMER}</p>
          </div>
          {live && (
            <button
              type="button"
              onClick={() => void refetch()}
              className="inline-flex items-center gap-2 rounded-xl border border-border bg-panel-2 px-3 py-2 text-sm font-medium text-text transition hover:border-accent"
            >
              <RefreshCw className={isFetching ? "h-4 w-4 animate-spin" : "h-4 w-4"} />
              Refresh
            </button>
          )}
        </div>
      </section>

      {!live ? (
        <section className="rounded-[1.5rem] border border-border bg-panel p-6 text-sm text-muted">Available on the live site.</section>
      ) : isLoading && !data ? (
        <Skeleton className="h-64 rounded-2xl bg-panel" />
      ) : isError ? (
        <section className="rounded-[1.5rem] border border-border bg-panel p-6 text-sm text-muted">Failed to load opportunities. Try again shortly.</section>
      ) : (
        <section className="rounded-[1.5rem] border border-border bg-panel p-5">
          <div className="overflow-x-auto rounded-2xl border border-border bg-panel-2">
            <table className="w-full min-w-[900px] border-collapse text-sm">
              <thead>
                <tr className="bg-panel text-xs font-semibold uppercase tracking-wide text-muted">
                  {["Item", "Source", "Alerts", "Margin ea (after tax)", "GE limit", "Backtest", "Tracker", "Proven"].map((h) => (
                    <th key={h} className="px-3 py-2 text-center">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {items.length === 0 ? (
                  <tr><td colSpan={8} className="px-3 py-8 text-center text-muted">No opportunities right now.</td></tr>
                ) : (
                  items.map((row) => {
                    const v = verdictChip(row);
                    const t = trackerChip(row);
                    return (
                      <tr key={row.itemId} className="border-t border-border/60 transition-colors hover:bg-hover-bg">
                        <td className="px-3 py-2">
                          <Link href={`/item/${encodeURIComponent(row.name)}`} className="inline-flex items-center gap-2 text-accent transition hover:text-accent-2">
                            <Image src={itemIconSrc(row.name)} alt="" width={18} height={18} unoptimized className="image-render-pixel object-contain" style={{ width: "auto", height: "auto" }} />
                            <span>{row.name}</span>
                          </Link>
                        </td>
                        <td className="px-3 py-2 text-center text-muted">{row.source}</td>
                        <td className="px-3 py-2 text-center">{row.alertCount ?? "—"}</td>
                        <td className={`px-3 py-2 text-center ${row.marginNow > 0 ? "text-accent" : "text-warn"}`}>
                          {row.buyNow > 0 ? `${row.marginNow > 0 ? "+" : ""}${gp(row.marginNow)} gp` : "—"}
                        </td>
                        <td className="px-3 py-2 text-center">{row.geLimit != null ? gp(row.geLimit) : "—"}</td>
                        <td className="px-3 py-2 text-center">
                          <span className={`font-semibold ${v.cls}`}>{v.label}</span>
                          {v.detail && <div className="text-xs text-muted">{v.detail}</div>}
                        </td>
                        <td className="px-3 py-2 text-center">
                          <span className={`font-semibold ${t.cls}`}>{t.label}</span>
                          {t.reason && <div className="text-xs text-muted">{t.reason}</div>}
                        </td>
                        <td className="px-3 py-2 text-center">{row.proven ? <span className="rounded-full border border-accent px-2 py-0.5 text-xs font-semibold text-accent">Proven</span> : "—"}</td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </Shell>
  );
}
