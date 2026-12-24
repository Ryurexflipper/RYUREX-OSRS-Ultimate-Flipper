"use client";

import { Activity } from "lucide-react";
import { useState } from "react";

import type { ChartColors } from "./chartColors";
import { DISPLAY_LABELS, type DisplayPrefs } from "./displayPrefs";
import { OVERLAYS, type ActiveOverlay, type OverlayKey } from "./indicatorConfig";

export interface IndicatorMenuProps {
  active: ActiveOverlay[];
  onChange: (next: ActiveOverlay[]) => void;
  display: DisplayPrefs;
  onDisplay: (patch: Partial<DisplayPrefs>) => void;
  /** Colours in effect for this chart (global + this chart's overrides). */
  colors: ChartColors;
}

export function IndicatorMenu({ active, onChange, display, onDisplay, colors }: IndicatorMenuProps) {
  const [open, setOpen] = useState(false);
  const dotColor: Record<OverlayKey, keyof ChartColors> = { SMA: "sma", EMA: "ema", BOLLINGER: "bollinger", VWAP: "vwap", RSI: "rsi", SPREAD: "spread", NET_MARGIN: "netUp", SR: "support" };
  const byKey = new Map(active.map((a) => [a.key, a]));

  const toggle = (key: OverlayKey, defaultPeriod: number | null) => {
    if (byKey.has(key)) onChange(active.filter((a) => a.key !== key));
    else onChange([...active, { key, period: defaultPeriod }]);
  };

  const setPeriod = (key: OverlayKey, raw: string) => {
    const value = Math.round(Number(raw));
    if (!Number.isFinite(value) || value < 2 || value > 500) return;
    onChange(active.map((a) => (a.key === key ? { ...a, period: value } : a)));
  };

  return (
    <div className="relative">
      <button
        type="button"
        aria-haspopup="true"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className={`flex items-center gap-1 rounded-md border px-2 py-1 text-xs transition ${open || active.length ? "border-accent bg-accent/15 text-rytext" : "border-border text-muted hover:text-rytext"}`}
      >
        <Activity size={14} /> Indicators{active.length ? ` (${active.length})` : ""}
      </button>
      {open ? (
        <div role="group" aria-label="Indicators" className="absolute left-0 top-full z-20 mt-1 max-h-[70vh] w-72 overflow-y-auto rounded-lg border border-border bg-panel p-2 shadow-xl">
          <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-muted">On the chart</p>
          <ul className="mb-2 space-y-1">
            {DISPLAY_LABELS.map((d) => (
              <li key={d.key} className="text-xs text-rytext">
                <label className="flex items-center gap-2" title={d.hint}>
                  <input type="checkbox" checked={display[d.key]} onChange={(e) => onDisplay({ [d.key]: e.target.checked })} aria-label={d.label} />
                  {d.label}
                </label>
              </li>
            ))}
          </ul>
          <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-muted">Indicators</p>
          <ul className="space-y-1">
            {OVERLAYS.map((def) => {
              const current = byKey.get(def.key);
              return (
                <li key={def.key} className="flex items-center gap-2 text-xs text-rytext">
                  <label className="flex flex-1 items-center gap-2" title={def.hint}>
                    <input type="checkbox" checked={Boolean(current)} onChange={() => toggle(def.key, def.defaultPeriod)} aria-label={def.label} />
                    <span className="inline-block h-2 w-2 rounded-full" style={{ background: colors[dotColor[def.key]] }} aria-hidden />
                    {def.label}
                  </label>
                  {current && def.defaultPeriod !== null ? (
                    <input
                      type="number"
                      min={2}
                      max={500}
                      value={current.period ?? def.defaultPeriod}
                      onChange={(event) => setPeriod(def.key, event.target.value)}
                      aria-label={`${def.label} period`}
                      className="mono w-16 rounded border border-border bg-panel2 px-1 py-0.5 text-right"
                    />
                  ) : null}
                </li>
              );
            })}
          </ul>
          <p className="mt-2 text-[11px] leading-4 text-muted">GE data is thin and gappy, so windows tolerate missing bars. Spread and net margin account for the 2% tax cap.</p>
        </div>
      ) : null}
    </div>
  );
}
