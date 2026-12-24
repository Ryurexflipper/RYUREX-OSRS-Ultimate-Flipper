"use client";

import { useMemo, useState } from "react";
import { ItemIconImg } from "@/components/shared/ItemIconImg";
import { cn } from "@/lib/utils/cn";
import { formatGP } from "@/lib/utils/format";
import { buildTrackingStats, profitSince, type TrackerRow } from "./trackingStats";

const DAY = 86_400;

function signed(value: number): string {
  return `${value > 0 ? "+" : ""}${formatGP(value)}`;
}

function tone(value: number): string {
  return value > 0 ? "text-ok" : value < 0 ? "text-bad" : "text-rytext";
}

function Stat({ label, value, sub, valueClass }: { label: string; value: string; sub?: string; valueClass?: string }) {
  return (
    <div className="rounded-xl border border-border bg-panel2 px-4 py-3">
      <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted">{label}</p>
      <p className={cn("mono mt-1 text-lg font-bold", valueClass ?? "text-rytext")}>{value}</p>
      {sub ? <p className="mt-0.5 text-xs text-muted">{sub}</p> : null}
    </div>
  );
}

const pad = { l: 8, r: 8, t: 12, b: 20 };

function ProfitChart({ daily }: { daily: Array<{ day: number; profit: number; cumulative: number }> }) {
  const width = 720;
  const height = 220;
  const plotW = width - pad.l - pad.r;
  const plotH = height - pad.t - pad.b;

  const geometry = useMemo(() => {
    const values = daily.map((d) => d.cumulative);
    const min = Math.min(0, ...values);
    const max = Math.max(0, ...values);
    const range = Math.max(1, max - min);
    const x = (i: number) => pad.l + (daily.length > 1 ? (i / (daily.length - 1)) * plotW : plotW / 2);
    const y = (v: number) => pad.t + plotH - ((v - min) / range) * plotH;
    const line = daily.map((d, i) => `${x(i).toFixed(1)},${y(d.cumulative).toFixed(1)}`).join(" ");
    const zero = y(0);
    const area = `${x(0).toFixed(1)},${zero.toFixed(1)} ${line} ${x(daily.length - 1).toFixed(1)},${zero.toFixed(1)}`;
    const maxDay = Math.max(1, ...daily.map((d) => Math.abs(d.profit)));
    const barW = Math.max(1, Math.min(14, plotW / Math.max(1, daily.length) - 1));
    const bars = daily.map((d, i) => {
      const h = (Math.abs(d.profit) / maxDay) * 28;
      return { x: x(i) - barW / 2, h, up: d.profit >= 0, key: d.day };
    });
    return { line, area, zero, bars, barW, min, max };
  }, [daily, plotH, plotW]);

  const first = daily[0];
  const last = daily[daily.length - 1];
  const dateLabel = (ts: number) => new Date(ts * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
  const up = (last?.cumulative ?? 0) >= 0;

  return (
    <div>
      <svg viewBox={`0 0 ${width} ${height}`} className="h-56 w-full" role="img" aria-label="Cumulative profit by day">
        <line x1={pad.l} x2={width - pad.r} y1={geometry.zero} y2={geometry.zero} stroke="currentColor" className="text-border" strokeDasharray="4 4" />
        <polygon points={geometry.area} fill={up ? "var(--ok, #34d399)" : "var(--bad, #f87171)"} opacity="0.14" />
        <polyline points={geometry.line} fill="none" stroke={up ? "var(--ok, #34d399)" : "var(--bad, #f87171)"} strokeWidth="2.5" strokeLinejoin="round" />
        {geometry.bars.map((bar) => (
          <rect
            key={bar.key}
            x={bar.x}
            y={height - pad.b - bar.h}
            width={geometry.barW}
            height={Math.max(bar.h, bar.h > 0 ? 1 : 0)}
            fill={bar.up ? "var(--ok, #34d399)" : "var(--bad, #f87171)"}
            opacity="0.55"
          />
        ))}
        <text x={pad.l} y={height - 4} className="fill-current text-muted" fontSize="11">
          {first ? dateLabel(first.day) : ""}
        </text>
        <text x={width - pad.r} y={height - 4} textAnchor="end" className="fill-current text-muted" fontSize="11">
          {last ? dateLabel(last.day) : ""}
        </text>
      </svg>
      <p className="mt-1 text-xs text-muted">
        Line: running profit after tax. Bars: profit per day. Lowest {formatGP(geometry.min)} gp, highest {formatGP(geometry.max)} gp.
      </p>
    </div>
  );
}

export function TrackingDashboard({
  rangeRows,
  allRows,
  rangeLabel,
  loading,
}: {
  rangeRows: TrackerRow[];
  allRows: TrackerRow[];
  rangeLabel: string;
  loading: boolean;
}) {
  const [now] = useState(() => Math.floor(Date.now() / 1000));
  const stats = useMemo(() => buildTrackingStats(rangeRows, now), [rangeRows, now]);
  const periods = useMemo(
    () => [
      { label: "Today", value: profitSince(allRows, now, DAY) },
      { label: "7 days", value: profitSince(allRows, now, 7 * DAY) },
      { label: "30 days", value: profitSince(allRows, now, 30 * DAY) },
    ],
    [allRows, now],
  );

  if (!loading && stats.flips === 0) {
    return (
      <section className="mb-4 rounded-[1.5rem] border border-border bg-panel p-6 shadow-[0_14px_40px_rgba(0,0,0,0.24)]">
        <h2 className="text-lg font-bold text-rytext">Your profit will show up here</h2>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
          Nothing tracked for {rangeLabel.toLowerCase()} yet. Finished flips appear after you sell. With the RuneLite plugin, turn on
          “Send my GE offers” and your buys and sells are matched into flips automatically. You see the profit after tax, a running
          total, your best items and how often you win.
        </p>
      </section>
    );
  }

  return (
    <section className="mb-4 rounded-[1.5rem] border border-border bg-panel p-6 shadow-[0_14px_40px_rgba(0,0,0,0.24)]" aria-label="Profit overview">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-muted">Profit after tax · {rangeLabel}</p>
          <p className={cn("mono mt-1 text-4xl font-extrabold tracking-tight", tone(stats.profit))} data-testid="dashboard-profit">
            {loading ? "…" : `${signed(stats.profit)} gp`}
          </p>
          <p className="mt-1 text-sm text-muted">
            {stats.flips.toLocaleString("en-US")} finished flip{stats.flips === 1 ? "" : "s"}
            {stats.best ? ` · best ${signed(stats.best.profit)} gp on ${stats.best.name}` : ""}
          </p>
        </div>
        <div className="flex flex-wrap gap-2" aria-label="Profit by period">
          {periods.map((period) => (
            <div key={period.label} className="rounded-xl border border-border bg-panel2 px-4 py-2 text-right">
              <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted">{period.label}</p>
              <p className={cn("mono text-base font-bold", tone(period.value))}>{signed(period.value)}</p>
            </div>
          ))}
        </div>
      </div>

      <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <Stat label="Win rate" value={`${stats.winRate.toFixed(0)}%`} sub={`${stats.wins} of ${stats.flips} flips made profit`} />
        <Stat label="Average per flip" value={`${signed(stats.avgProfit)} gp`} valueClass={tone(stats.avgProfit)} />
        <Stat label="Return on spend" value={`${stats.roi.toFixed(2)}%`} sub={`${formatGP(stats.spent)} gp bought`} valueClass={tone(stats.roi)} />
        <Stat label="GE tax paid" value={`${formatGP(stats.taxPaid)} gp`} />
        <Stat
          label="Worst flip"
          value={stats.worst ? `${signed(stats.worst.profit)} gp` : "-"}
          sub={stats.worst ? `on ${stats.worst.name}` : undefined}
          valueClass={tone(stats.worst?.profit ?? 0)}
        />
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <div className="rounded-xl border border-border bg-panel2 p-4">
          <h2 className="mb-2 text-sm font-semibold text-rytext">Profit over time</h2>
          {stats.daily.length > 1 ? (
            <ProfitChart daily={stats.daily} />
          ) : (
            <p className="py-10 text-center text-sm text-muted">The chart needs flips on at least two different days.</p>
          )}
        </div>

        <div className="rounded-xl border border-border bg-panel2 p-4">
          <h2 className="mb-2 text-sm font-semibold text-rytext">Best items</h2>
          <ol className="space-y-1.5">
            {stats.items.slice(0, 8).map((item, index) => (
              <li key={`${item.itemId}-${item.name}`} className="flex items-center gap-2.5 text-sm">
                <span className="w-4 text-right text-xs text-muted">{index + 1}</span>
                {item.itemId > 0 ? <ItemIconImg itemId={item.itemId} alt="" size={22} className="object-contain" /> : <span className="w-[22px]" />}
                <span className="min-w-0 flex-1 truncate text-rytext" title={item.name}>
                  {`${item.name} · ${item.flips}×`}
                </span>
                <span className={cn("mono text-xs font-semibold", tone(item.profit))}>{signed(item.profit)}</span>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </section>
  );
}
