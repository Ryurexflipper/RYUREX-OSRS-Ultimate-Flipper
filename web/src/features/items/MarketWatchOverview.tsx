"use client";

import { useEffect, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import { apiFetch } from "@/lib/api/client";
import { ItemLink } from "@/components/shared/ItemLink";
import { ISSUE_LABEL, type WatchIndex, type WatchResult, type WatchTotals } from "@/lib/market-watch";
import { formatGpPlain } from "@/features/items/chart/format";
import { IndexChart } from "@/features/items/IndexChart";
import { cn } from "@/lib/utils/cn";

const SNAPSHOT_KEY = "ryurex_market_watch_last";
/** A new "last check" snapshot is only taken when the stored one is at least this old. */
const SNAPSHOT_MIN_AGE_MS = 30 * 60_000;

interface Snapshot { at: number; overall: number; indexes: Record<string, number> }

export function useMarketWatch() {
  return useQuery({
    queryKey: ["market-watch"],
    queryFn: () => apiFetch<WatchResult>("/api/market-watch"),
    staleTime: 60_000,
    refetchInterval: 5 * 60_000,
    retry: 1,
  });
}

function readSnapshot(): Snapshot | null {
  try {
    const raw = window.localStorage.getItem(SNAPSHOT_KEY);
    return raw ? (JSON.parse(raw) as Snapshot) : null;
  } catch {
    return null;
  }
}

function writeSnapshot(snapshot: Snapshot) {
  try {
    window.localStorage.setItem(SNAPSHOT_KEY, JSON.stringify(snapshot));
  } catch {
    // Private mode / blocked storage: the panel still works, it just has no "since last check".
  }
}

/** Baseline shared by every component on the page, so the one that writes the new snapshot cannot zero out the others. */
const baseline: { key: number; snapshot: Snapshot | null } = { key: 0, snapshot: null };

function baselineFor(key: number): Snapshot | null {
  if (baseline.key !== key) {
    baseline.key = key;
    baseline.snapshot = readSnapshot();
  }
  return baseline.snapshot;
}

/** The previous check's totals, read once per data load; a fresh snapshot replaces it once it is old enough. */
export function useLastCheck(data: WatchResult | undefined) {
  const key = data?.generatedAt;
  // Data only ever arrives in the browser (it comes from a query), so reading localStorage here cannot mismatch the server render.
  const last = useMemo(() => {
    if (!data) return null;
    return baselineFor(data.generatedAt);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  useEffect(() => {
    if (!data) return;
    if (!last || Date.now() - last.at >= SNAPSHOT_MIN_AGE_MS) {
      writeSnapshot({
        at: Date.now(),
        overall: data.overall.value,
        indexes: Object.fromEntries(data.indexes.map((i) => [i.id, i.value])),
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return last;
}

function Pct({ value, className }: { value: number | null; className?: string }) {
  if (value == null) return <span className={cn("text-muted", className)}>n/a</span>;
  const tone = Math.abs(value) < 0.005 ? "text-muted" : value > 0 ? "text-ok" : "text-bad";
  const Icon = Math.abs(value) < 0.005 ? Minus : value > 0 ? ArrowUpRight : ArrowDownRight;
  return (
    <span className={cn("inline-flex items-center gap-0.5 font-semibold tabular-nums", tone, className)}>
      <Icon size={14} />
      {value > 0 ? "+" : ""}{value.toFixed(2)}%
    </span>
  );
}

function sinceLast(now: number, then: number | undefined): number | null {
  return then && then > 0 ? ((now - then) / then) * 100 : null;
}

function Stat({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return (
    <div title={hint}>
      <div className="text-[10px] font-semibold uppercase tracking-wide text-muted">{label}</div>
      <div className="mt-0.5 text-base text-rytext">{children}</div>
    </div>
  );
}

function TotalsRow({ totals, lastValue }: { totals: WatchTotals; lastValue: number | undefined }) {
  return (
    <div className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
      <Stat label="Index value" hint="Sum of the mid price ((buy + sell) / 2) of every counted item">
        <span className="font-bold tabular-nums">{formatGpPlain(totals.value)} gp</span>
      </Stat>
      <Stat label="Since last check" hint="Change of the index value since your previous visit (kept in this browser)">
        <Pct value={sinceLast(totals.value, lastValue)} />
      </Stat>
      <Stat label="30 days" hint="Items with a price 30 days ago, summed then vs now (like for like)">
        <Pct value={totals.monthPct} />
      </Stat>
      <Stat label="30d equal-weight" hint="Average of each item's own 30 day change, so a Twisted bow counts the same as a rune">
        <Pct value={totals.equalWeightPct} />
      </Stat>
    </div>
  );
}

export function MarketWatchOverview() {
  const { data, isLoading, isError } = useMarketWatch();
  const last = useLastCheck(data);

  const flagged = useMemo(() => {
    if (!data) return [];
    return data.indexes.flatMap((index) =>
      index.items.filter((i) => i.issues.length > 0 || i.resolvedName).map((item) => ({ index: index.title, item })),
    );
  }, [data]);

  if (isLoading) return <div className="mb-6 rounded-[1.5rem] border border-border bg-panel p-5 text-sm text-muted">Calculating market indexes…</div>;
  if (isError || !data) return <div className="mb-6 rounded-[1.5rem] border border-border bg-panel p-5 text-sm text-muted">Market index prices are unavailable right now.</div>;

  return (
    <section className="mb-6 rounded-[1.5rem] border border-border bg-panel p-5 shadow-[0_8px_24px_rgba(0,0,0,0.18)]">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-bold">Overall market index</h2>
        <span className="text-xs text-muted">
          {data.overall.counted} of {data.overall.total} items counted · mid price = (buy + sell) / 2 · updated {new Date(data.generatedAt * 1000).toLocaleTimeString()}
        </span>
      </div>
      <TotalsRow totals={data.overall} lastValue={last?.overall} />
      <div className="mt-4">
        <IndexChart series={data.overallSeries ?? []} height={130} compact label="Overall market index low and high" />
      </div>
      {!last ? <p className="mt-2 text-xs text-muted">First check in this browser: the &quot;since last check&quot; change appears on your next visit.</p> : null}

      <details className="mt-4 text-sm">
        <summary className="cursor-pointer text-xs font-semibold text-muted">
          Price validation: {data.overall.flagged === 0 ? "all items pass" : `${data.overall.flagged} item${data.overall.flagged === 1 ? "" : "s"} flagged`}
        </summary>
        {flagged.length ? (
          <div className="mt-2 flex flex-wrap gap-1.5">
            {flagged.map(({ index, item }) => (
              <ItemLink
                key={`${index}-${item.name}`}
                name={item.resolvedName ?? item.name}
                className="rounded-lg border border-border bg-panel2 px-2.5 py-1 text-xs font-medium text-rytext transition hover:border-accent hover:bg-[rgba(77,163,255,0.08)] hover:text-accent hover:no-underline"
              >
                {item.resolvedName ?? item.name}
                <span className="ml-1.5 text-muted">({index})</span>
                {item.resolvedName ? <span className="ml-1.5 text-warn">name differs from &quot;{item.name}&quot;</span> : null}
                {item.issues.map((issue) => (
                  <span key={issue} className={`ml-1.5 ${issue === "unresolved" || issue === "no-price" ? "text-bad" : "text-warn"}`}>{ISSUE_LABEL[issue]}</span>
                ))}
                {item.mid != null ? <span className="ml-1.5 tabular-nums text-muted">{formatGpPlain(item.mid)}</span> : null}
              </ItemLink>
            ))}
          </div>
        ) : null}
      </details>
    </section>
  );
}

export function IndexStat({ indexId }: { indexId: string }) {
  const { data } = useMarketWatch();
  const last = useLastCheck(data);
  const index: WatchIndex | undefined = data?.indexes.find((i) => i.id === indexId);
  if (!index) return null;
  return (
    <div className="mb-3 rounded-xl border border-border bg-panel2 p-3">
      <TotalsRow totals={index} lastValue={last?.indexes[indexId]} />
      <div className="mt-3">
        <IndexChart series={index.series ?? []} height={96} compact label={`${index.title} low and high`} />
      </div>
      {index.flagged ? <p className="mt-2 text-[11px] text-warn">{index.flagged} item{index.flagged === 1 ? "" : "s"} flagged, see price validation in the overall panel above</p> : null}
    </div>
  );
}

/** Exact mid price next to an item chip; renders nothing until prices have loaded. */
export function ItemMid({ indexId, name }: { indexId: string; name: string }) {
  const { data } = useMarketWatch();
  const mid = data?.indexes.find((i) => i.id === indexId)?.items.find((i) => i.name === name)?.mid;
  if (mid == null) return null;
  return <span className="ml-1.5 tabular-nums text-muted">{formatGpPlain(mid)}</span>;
}
