"use client";

import { cn } from "@/lib/utils/cn";
import { HCW_ENABLED, setWorld, useWorld, type World } from "@/lib/world";

const OPTIONS: { value: World; label: string; title: string }[] = [
  { value: "main", label: "OSRS", title: "Main game Grand Exchange prices" },
  { value: "hc", label: "HCW", title: "Hardcore Worlds: a separate economy with its own prices" },
];

/**
 * OSRS | HCW switch for the top bar (global, always visible, next to Status and Settings). The active side is filled:
 * blue for the main game, red for Hardcore, so the mode is clear at a glance.
 */
export function WorldSwitch() {
  const world = useWorld();
  if (!HCW_ENABLED) return null;
  return (
    <div
      role="group"
      aria-label="Game economy"
      className="world-switch inline-flex h-6 shrink-0 overflow-hidden rounded-full border border-border bg-panel text-[11px]"
    >
      {OPTIONS.map((o) => {
        const active = world === o.value;
        return (
          <button
            key={o.value}
            type="button"
            title={o.title}
            aria-pressed={active}
            onClick={() => setWorld(o.value)}
            className={cn(
              "px-2.5 font-semibold transition-colors",
              active && o.value === "main" && "bg-accent text-black",
              active && o.value === "hc" && "bg-[#dc2626] text-white",
              !active && "text-muted hover:text-rytext",
            )}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

/** Full-width strip under the top bar on every page, only while Hardcore is active, so it cannot be overlooked. */
export function WorldBanner() {
  const world = useWorld();
  if (!HCW_ENABLED || world !== "hc") return null;
  return (
    <div
      role="status"
      data-testid="hcw-banner"
      className="w-full bg-[#dc2626] px-3 py-1 text-center text-xs font-semibold text-white"
    >
      HARDCORE WORLDS MODE: prices, trades and stats shown here are the separate Hardcore economy (thin market, few buyers and sellers)
    </div>
  );
}
