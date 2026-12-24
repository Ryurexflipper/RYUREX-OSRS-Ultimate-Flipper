"use client";

import { useCallback, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { Shell } from "@/components/layout/Shell";
import { Skeleton } from "@/components/ui/skeleton";
import { usePaperTrader } from "@/hooks/usePaperTrader";
import { type PaperTraderPayload } from "@/lib/schemas/paperTrader";
import { FleetPanel } from "./FleetPanel";
import { createMarketIntelSignal, deleteMarketIntelSignal, getMarketIntelSignals } from "@/lib/api/dashboard";
import { MarketIntelResponseSchema, type Signal } from "@/lib/schemas/marketIntel";
import { formatAge } from "@/lib/utils/format";
import { cn } from "@/lib/utils/cn";

async function fetchSignals(): Promise<Signal[]> {
  // Per-user: stored with the signed-in user's profile, never shared between users.
  try {
    return MarketIntelResponseSchema.parse({ signals: await getMarketIntelSignals() }).signals;
  } catch (error) {
    if (error instanceof Error && /^(401|403)\b/.test(error.message)) {
      return [];
    }
    throw error;
  }
}

async function createSignal(body: Partial<Signal>): Promise<unknown> {
  return createMarketIntelSignal(body as Record<string, unknown>);
}

async function deleteSignal(id: number): Promise<unknown> {
  return deleteMarketIntelSignal(id);
}

const DIR_CLS: Record<string, string> = {
  long: "text-ok",
  short: "text-bad",
  neutral: "text-muted",
};

const CONF_CLS: Record<string, string> = {
  high: "text-ok",
  medium: "text-warn",
  low: "text-muted",
};

export type MarketIntelTab = "signals" | "fleet";

const FLEET_SEED: PaperTraderPayload = {
  status: "ok",
  runs: [],
  trades: [],
  runs_columns: [],
  trades_columns: [],
  max_run_id: 0,
  max_trade_id: 0,
  generated_at: 0,
};

const TAB_CLS = "rounded-lg border px-4 py-2 text-sm font-semibold transition";

export function MarketIntelClient({ initialTab = "signals" }: { initialTab?: MarketIntelTab }) {
  const [tab, setTab] = useState<MarketIntelTab>(initialTab);
  const [fleetItem, setFleetItem] = useState<string | null>(null);
  const { data: fleet } = usePaperTrader(FLEET_SEED);
  const fleetCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const t of fleet?.trades ?? []) {
      const key = t.item_name.toLowerCase();
      counts.set(key, (counts.get(key) ?? 0) + 1);
    }
    return counts;
  }, [fleet?.trades]);
  const showFleetFor = useCallback((item: string) => {
    setFleetItem(item);
    setTab("fleet");
  }, []);
  const clearFleetItem = useCallback(() => setFleetItem(null), []);
  const showSignalFor = useCallback(() => setTab("signals"), []);
  const qc = useQueryClient();
  const { data: signals = [], isLoading, isError, error } = useQuery<Signal[]>({
    queryKey: ["market-intel"],
    queryFn: fetchSignals,
    refetchInterval: 60_000,
    retry: false,
  });
  const signalItems = useMemo(() => new Set(signals.map((x) => x.item_name.toLowerCase())), [signals]);
  const cutoverBlocked = isError && error instanceof Error && /^(401|403)\b/.test(error.message);

  const addMut = useMutation({
    mutationFn: createSignal,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["market-intel"] }),
  });
  const delMut = useMutation({
    mutationFn: deleteSignal,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["market-intel"] }),
  });

  const [form, setForm] = useState<Partial<Signal>>({
    item_name: "",
    signal_type: "",
    direction: "long",
    confidence: "medium",
    entry_price: 0,
    target_price: 0,
    notes: "",
  });

  function setField<K extends keyof Signal>(key: K, value: Signal[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    if (cutoverBlocked) return;
    if (!form.item_name) return;
    addMut.mutate(form);
    setForm({ item_name: "", signal_type: "", direction: "long", confidence: "medium", entry_price: 0, target_price: 0, notes: "" });
  }

  return (
    <Shell>
      <section className="mb-5 rounded-[1.5rem] border border-border bg-panel p-6 shadow-[0_14px_40px_rgba(0,0,0,0.24)]">
        <h1 className="text-3xl font-extrabold tracking-tight">Fleet Simulator &amp; Market Intel</h1>
        <p className="mt-1 text-sm text-muted">
          {signals.length} signals · {fleet?.trades.length ?? 0} local fleet trades
        </p>
        <div role="tablist" aria-label="Market Intel sections" className="mt-4 flex gap-2">
          {([["signals", "Signals"], ["fleet", "Fleet Simulator"]] as const).map(([key, label]) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={tab === key}
              onClick={() => setTab(key)}
              className={cn(TAB_CLS, tab === key ? "border-accent bg-[rgba(77,163,255,0.12)] text-accent" : "border-border bg-panel-2 text-muted hover:text-text")}
            >
              {label}
            </button>
          ))}
        </div>
      </section>

      {tab === "fleet" ? (
        <FleetPanel
          initialData={FLEET_SEED}
          itemFilter={fleetItem}
          onClearFilter={clearFleetItem}
          onSelectItem={setFleetItem}
          signalItems={signalItems}
          onShowSignal={showSignalFor}
        />
      ) : (
      <>

      {cutoverBlocked ? (
        <section className="mb-5 rounded-[1.5rem] border border-border bg-panel p-4 text-sm text-muted shadow-[0_14px_40px_rgba(0,0,0,0.18)]">
          Sign in with your API key to use market intel. Signals are stored per user.
        </section>
      ) : null}

      {/* Add signal form */}
      <section className="mb-5 rounded-[1.5rem] border border-border bg-panel p-5 shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
        <h2 className="mb-3 text-base font-bold text-text">Add Signal</h2>
        <form onSubmit={handleAdd} className="flex flex-wrap gap-3 items-end">
          {(["item_name", "signal_type", "notes"] as const).map((key) => (
            <label key={key} className="rounded-xl border border-border bg-panel-2 px-3 py-2 text-xs text-muted">
              {key.replace(/_/g, " ")}
              <input
                value={String(form[key] ?? "")}
                onChange={(e) => setField(key, e.target.value as Signal[typeof key])}
                disabled={cutoverBlocked}
                className="mt-1 block w-32 bg-transparent text-sm text-text outline-none"
              />
            </label>
          ))}
          {(["entry_price", "target_price"] as const).map((key) => (
            <label key={key} className="rounded-xl border border-border bg-panel-2 px-3 py-2 text-xs text-muted">
              {key.replace(/_/g, " ")}
              <input
                type="number"
                value={Number(form[key] ?? 0)}
                onChange={(e) => setField(key, Number(e.target.value) as Signal[typeof key])}
                disabled={cutoverBlocked}
                className="mt-1 block w-28 bg-transparent text-sm text-text outline-none"
              />
            </label>
          ))}
          <label className="rounded-xl border border-border bg-panel-2 px-3 py-2 text-xs text-muted">
            Direction
            <select
              value={String(form.direction ?? "long")}
              onChange={(e) => setField("direction", e.target.value as Signal["direction"])}
              disabled={cutoverBlocked}
              className="mt-1 block w-24 bg-transparent text-sm text-text outline-none"
            >
              <option value="long">long</option>
              <option value="short">short</option>
              <option value="neutral">neutral</option>
            </select>
          </label>
          <label className="rounded-xl border border-border bg-panel-2 px-3 py-2 text-xs text-muted">
            Confidence
            <select
              value={String(form.confidence ?? "medium")}
              onChange={(e) => setField("confidence", e.target.value as Signal["confidence"])}
              disabled={cutoverBlocked}
              className="mt-1 block w-24 bg-transparent text-sm text-text outline-none"
            >
              <option value="high">high</option>
              <option value="medium">medium</option>
              <option value="low">low</option>
            </select>
          </label>
          <button
            type="submit"
            disabled={addMut.isPending || cutoverBlocked}
            className="rounded-lg border border-accent bg-[rgba(77,163,255,0.12)] px-4 py-2.5 text-sm font-semibold text-accent transition hover:bg-[rgba(77,163,255,0.22)] disabled:opacity-60"
          >
            Add
          </button>
        </form>
      </section>

      {isLoading ? (
        <Skeleton className="h-64 rounded-2xl bg-panel" />
      ) : (
        <section className="rounded-[1.5rem] border border-border bg-panel p-5 shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
          <div className="overflow-x-auto rounded-2xl border border-border bg-panel-2">
            <table className="w-full min-w-[1000px] border-collapse text-sm">
              <thead>
                <tr className="bg-panel text-xs font-semibold uppercase tracking-wide text-muted">
                  {["Item", "Signal", "Dir", "Conf", "Entry", "Current", "Δ%", "Target", "Days Old", "Notes", "Del"].map((h) => (
                    <th key={h} className="px-3 py-2 text-center">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {signals.length === 0 ? (
                  <tr><td colSpan={11} className="px-3 py-8 text-center text-muted">No signals yet. Add one above.</td></tr>
                ) : (
                  signals.map((sig) => {
                    const deltaRaw = sig.entry_price && sig.current_price ? ((sig.current_price - sig.entry_price) / sig.entry_price) * 100 : null;
                    const daysOld = sig.created_at ? formatAge(sig.created_at) : "—";
                    return (
                      <tr key={sig.id} className="border-t border-border/60 hover:bg-hover-bg transition-colors">
                        <td className="px-3 py-2 font-medium text-text">
                          {sig.item_name}
                          {fleetCounts.has(sig.item_name.toLowerCase()) && (
                            <button type="button" onClick={() => showFleetFor(sig.item_name)} className="ml-2 rounded-md border border-border px-1.5 text-[10px] font-semibold uppercase text-accent hover:bg-hover-bg" title="Show local fleet trades for this item">
                              fleet {fleetCounts.get(sig.item_name.toLowerCase())}
                            </button>
                          )}
                        </td>
                        <td className="px-3 py-2 text-center text-muted">{sig.signal_type || "—"}</td>
                        <td className="px-3 py-2 text-center"><span className={cn("font-semibold", DIR_CLS[sig.direction] ?? "text-muted")}>{sig.direction}</span></td>
                        <td className="px-3 py-2 text-center"><span className={CONF_CLS[sig.confidence] ?? "text-muted"}>{sig.confidence}</span></td>
                        <td className="px-3 py-2 text-center">{sig.entry_price ? sig.entry_price.toLocaleString() : "—"}</td>
                        <td className="px-3 py-2 text-center">{sig.current_price ? sig.current_price.toLocaleString() : "—"}</td>
                        <td className="px-3 py-2 text-center">
                          {deltaRaw != null ? <span className={deltaRaw >= 0 ? "text-ok" : "text-bad"}>{deltaRaw >= 0 ? "+" : ""}{deltaRaw.toFixed(2)}%</span> : "—"}
                        </td>
                        <td className="px-3 py-2 text-center">{sig.target_price ? sig.target_price.toLocaleString() : "—"}</td>
                        <td className="px-3 py-2 text-center text-muted">{daysOld}</td>
                        <td className="px-3 py-2 text-center text-muted max-w-[140px] truncate">{sig.notes || "—"}</td>
                        <td className="px-3 py-2 text-center">
                          <button
                            type="button"
                            onClick={() => delMut.mutate(sig.id)}
                            disabled={delMut.isPending || cutoverBlocked}
                            className="inline-flex items-center justify-center rounded-lg border border-border bg-panel p-1.5 text-muted transition hover:border-bad hover:text-bad disabled:opacity-60"
                          >
                            <Trash2 size={14} />
                          </button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}
      </>
      )}
    </Shell>
  );
}
