"use client";

import { cn } from "@/lib/utils/cn";
import { formatGP } from "@/lib/utils/format";
import type { PresetMap } from "@/features/shared/usePresets";

const BANKROLL_PRESET_KEYS = ["starterBankroll", "growingBankroll", "mainBankroll", "whaleBankroll"] as const;

export function BankrollPresetStrip({
  presetMap,
  activePreset,
  onSelect,
}: {
  presetMap: PresetMap;
  activePreset: string;
  onSelect: (key: string) => void;
}) {
  const tiers = BANKROLL_PRESET_KEYS.map((key) => ({ key, entry: presetMap[key] })).filter((t) => !!t.entry);
  if (!tiers.length) return null;

  return (
    <div className="mt-2">
      <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted">Bank size</p>
      <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4">
        {tiers.map(({ key, entry }) => {
          const isActive = activePreset === key;
          const rangeLabel =
            entry.bankMin !== undefined
              ? `${formatGP(entry.bankMin)}${entry.bankMax !== undefined ? `–${formatGP(entry.bankMax)}` : "+"}`
              : "";
          return (
            <button
              key={key}
              type="button"
              onClick={() => onSelect(isActive ? "" : key)}
              className={cn(
                "relative flex flex-col items-start gap-0.5 rounded-lg border px-2.5 py-1.5 text-left transition",
                isActive
                  ? "border-accent bg-[rgba(77,163,255,0.12)] text-accent"
                  : "border-border bg-panel2 text-muted hover:border-accent/60 hover:text-rytext",
              )}
            >
              <span className={cn("text-xs font-bold leading-tight", isActive ? "text-accent" : "text-rytext")}>
                {entry.label.split("·")[0].trim()}
              </span>
              {rangeLabel ? <span className="mono text-xs opacity-80">{rangeLabel}</span> : null}
              {entry.strategyBias ? (
                <span className="line-clamp-1 text-xs leading-snug opacity-70">
                  {entry.strategyBias}
                </span>
              ) : null}
              {isActive && (
                <span className="absolute right-1.5 top-1.5 text-[10px] font-bold uppercase tracking-widest text-accent opacity-80">
                  active
                </span>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}
