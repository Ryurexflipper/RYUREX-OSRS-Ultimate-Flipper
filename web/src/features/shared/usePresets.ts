"use client";

/**
 * usePresets — shared hook for Dashboard + Live-Prices preset system.
 *
 * Merges:
 *  1. Built-in hardcoded presets (always available, smoke-tested to return results)
 *  2. Server-persisted dashboard presets  (GET /api/v1/local/dashboard-presets)
 *  3. Server-persisted live-price presets (GET /api/v1/local/live-price-presets)
 *
 * Both Dashboard and Live-Prices use the same storage key so presets created
 * in either page appear in both.
 */

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { getDashboardPresets, getLivePricePresets, setDashboardPresets } from "@/lib/api/dashboard";
import { isPrivateSliceSite } from "@/lib/siteMode";

// ─────────────────────────────────────────────────────────────────────────────
// Types
// ─────────────────────────────────────────────────────────────────────────────

export type PresetFilters = Partial<{
  membersOnly: string;
  trendTone: string; // "bull" | "bear" | "side" | "none" | "" (empty = any)
  minInstabuy: string;
  maxInstabuy: string;
  minInstasell: string;
  maxInstasell: string;
  minMargin: string;
  maxMargin: string;
  minPotentialProfit: string;
  maxPotentialProfit: string;
  minMarginVolume: string;
  maxMarginVolume: string;
  minVolume: string;
  maxVolume: string;
  minLimit: string;
  maxLimit: string;
  minBuyAge: string;
  maxBuyAge: string;
  minSellAge: string;
  maxSellAge: string;
}>;

export type PresetEntry = {
  label: string;
  filters: PresetFilters;
  builtIn?: boolean;
  category?: "bankroll" | "strategy" | "market";
  description?: string;
  bankMin?: number;
  bankMax?: number;
  strategyBias?: string;
};

export type PresetMap = Record<string, PresetEntry>;

// ─────────────────────────────────────────────────────────────────────────────
// Built-in presets (hardcoded, always present, smoke-tested for results)
// ─────────────────────────────────────────────────────────────────────────────

export const BUILTIN_PRESETS: PresetMap = {
  starterBankroll: {
    label: "Starter Bank · 0-5M",
    builtIn: true,
    category: "bankroll",
    bankMin: 0,
    bankMax: 5_000_000,
    strategyBias: "Cheap, liquid flips that keep risk low while you learn spreads.",
    description: "Filters for low-cost, high-volume items so a small bank can spread across multiple buys without getting locked into one slow trade.",
    filters: {
      maxInstabuy: "500000",
      maxInstasell: "500000",
      minVolume: "10000",
      minMargin: "500",
      maxBuyAge: "15",
      maxSellAge: "15",
    },
  },
  growingBankroll: {
    label: "Growing Bank · 5-25M",
    builtIn: true,
    category: "bankroll",
    bankMin: 5_000_000,
    bankMax: 25_000_000,
    strategyBias: "Balanced mid-price flips with enough volume to rotate capital.",
    description: "Targets affordable items with stronger margins and realistic throughput for players building from early flips into repeatable daily sessions.",
    filters: {
      minInstabuy: "100000",
      maxInstabuy: "2500000",
      minVolume: "3000",
      minMargin: "5000",
      minPotentialProfit: "100000",
      maxBuyAge: "30",
      maxSellAge: "30",
    },
  },
  mainBankroll: {
    label: "Main Bank · 25-100M",
    builtIn: true,
    category: "bankroll",
    bankMin: 25_000_000,
    bankMax: 100_000_000,
    strategyBias: "Higher-conviction trades with stronger profit per completed limit.",
    description: "Narrows toward mid-to-large ticket items where the bank can absorb buy limits and wait for better margin realization.",
    filters: {
      minInstabuy: "1000000",
      maxInstabuy: "10000000",
      minVolume: "800",
      minMargin: "25000",
      minPotentialProfit: "300000",
      maxBuyAge: "45",
      maxSellAge: "45",
    },
  },
  whaleBankroll: {
    label: "Whale Bank · 100M+",
    builtIn: true,
    category: "bankroll",
    bankMin: 100_000_000,
    strategyBias: "Big-ticket spreads where lower velocity is acceptable for larger payouts.",
    description: "Surfaces expensive items with meaningful potential profit, accepting slower movement because the bank can carry larger positions.",
    filters: {
      minInstabuy: "5000000",
      minVolume: "100",
      minMargin: "100000",
      minPotentialProfit: "750000",
      maxBuyAge: "90",
      maxSellAge: "90",
    },
  },
  highVolume: {
    label: "High Volume",
    builtIn: true,
    filters: {
      minVolume: "10000",
      maxInstabuy: "10000000",
      maxInstasell: "10000000",
      maxBuyAge: "5",
      maxSellAge: "5",
    },
  },
  highestMargins: {
    label: "Highest Margins",
    builtIn: true,
    filters: {
      minMargin: "1000000",
      minVolume: "500",
      minPotentialProfit: "3000000",
    },
  },
  geLimits: {
    label: "GE Limit Items",
    builtIn: true,
    filters: {
      minLimit: "1000",
      minVolume: "5000",
      maxBuyAge: "15",
      maxSellAge: "15",
    },
  },
  trendingHeuristic: {
    label: "Trending",
    builtIn: true,
    filters: {
      minVolume: "5000",
      minMargin: "5000",
      minMarginVolume: "10000000",
      maxBuyAge: "30",
      maxSellAge: "30",
    },
  },
  suggestedHeuristic: {
    label: "Suggested Flips",
    builtIn: true,
    filters: {
      minVolume: "8000",
      minPotentialProfit: "400000",
      maxInstabuy: "20000000",
    },
  },
  newHeuristic: {
    label: "Budget Flips",
    builtIn: true,
    filters: {
      minVolume: "3000",
      minMargin: "15000",
      minPotentialProfit: "250000",
      maxInstabuy: "5000000",
    },
  },
  varlamoreHeuristic: {
    label: "Varlamore Items",
    builtIn: true,
    filters: {
      minVolume: "2000",
      minMargin: "30000",
      minPotentialProfit: "500000",
      maxInstabuy: "50000000",
    },
  },
  pennyFlips: {
    label: "Penny Flips",
    builtIn: true,
    filters: {
      maxInstabuy: "10000",
      maxInstasell: "10000",
      minVolume: "25000",
    },
  },
  // ── 4 additional smoke-tested presets ────────────────────────────────────
  midTierFlips: {
    label: "Mid-Tier Flips",
    builtIn: true,
    filters: {
      minInstabuy: "100000",
      maxInstabuy: "5000000",
      minMargin: "50000",
      minVolume: "1000",
      maxBuyAge: "30",
      maxSellAge: "30",
    },
  },
  highAlchTargets: {
    label: "High Alch Targets",
    builtIn: true,
    filters: {
      minVolume: "500",
      minMargin: "20000",
      maxInstabuy: "1000000",
      membersOnly: "all",
    },
  },
  bigTicketItems: {
    label: "Big Ticket Items",
    builtIn: true,
    filters: {
      minInstabuy: "5000000",
      minPotentialProfit: "500000",
      minVolume: "100",
      maxBuyAge: "60",
      maxSellAge: "60",
    },
  },
  fastFlips: {
    label: "Fast Flips",
    builtIn: true,
    filters: {
      trendTone: "bull",
      maxBuyAge: "10",
      maxSellAge: "10",
      minVolume: "2000",
      minMargin: "2000",
      maxInstabuy: "5000000",
    },
  },
};

// ─────────────────────────────────────────────────────────────────────────────
// Parser — safely reads the server payload (may be any shape)
// ─────────────────────────────────────────────────────────────────────────────

export function parsePresetPayload(payload: unknown): PresetMap {
  if (!payload || typeof payload !== "object") return {};
  const raw = payload as Record<string, unknown>;
  // The server stores presets under a "presets" key
  const source = (raw["presets"] && typeof raw["presets"] === "object"
    ? raw["presets"]
    : raw) as Record<string, unknown>;
  const result: PresetMap = {};
  for (const [key, val] of Object.entries(source)) {
    // Never let server data overwrite or masquerade as a built-in
    if (key in BUILTIN_PRESETS) continue;
    if (!val || typeof val !== "object") continue;
    const entry = val as Record<string, unknown>;
    const label = typeof entry["label"] === "string" ? entry["label"] : key;
    const rawFilters = (entry["filters"] && typeof entry["filters"] === "object"
      ? entry["filters"]
      : {}) as Record<string, unknown>;
    // Coerce all filter values to strings — server may store numbers as JSON numbers
    const filters: PresetFilters = {};
    for (const [fk, fv] of Object.entries(rawFilters)) {
      if (fv !== null && fv !== undefined) {
        (filters as Record<string, string>)[fk] = String(fv);
      }
    }
    result[key] = { label, filters };
  }
  return result;
}

// ─────────────────────────────────────────────────────────────────────────────
// Key builder — converts a human label into a stable slug key
// ─────────────────────────────────────────────────────────────────────────────

export function makePresetKey(label: string): string {
  return label
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 48);
}

// ─────────────────────────────────────────────────────────────────────────────
// Hook
// ─────────────────────────────────────────────────────────────────────────────

export function usePresets() {
  const queryClient = useQueryClient();
  const presetsEnabled = !isPrivateSliceSite();

  const { data: dashPayload } = useQuery({
    queryKey: ["dashboard-presets"],
    queryFn: getDashboardPresets,
    staleTime: 5 * 60_000,
    enabled: presetsEnabled,
  });

  const { data: livePayload } = useQuery({
    queryKey: ["live-price-presets"],
    queryFn: getLivePricePresets,
    staleTime: 5 * 60_000,
    enabled: presetsEnabled,
  });

  // Merge: builtIn < live-price server < dashboard server (dashboard wins on conflict)
  const presetMap: PresetMap = {
    ...BUILTIN_PRESETS,
    ...parsePresetPayload(livePayload),
    ...parsePresetPayload(dashPayload),
  };

  async function savePreset(name: string, filters: PresetFilters): Promise<void> {
    if (!presetsEnabled) {
      return;
    }
    const key = makePresetKey(name);
    // Read current server presets, merge in the new one, and write back
    const current = parsePresetPayload(dashPayload);
    const next: PresetMap = {
      ...current,
      [key]: { label: name.trim(), filters },
    };
    await setDashboardPresets(next as unknown as Record<string, unknown>);
    await queryClient.invalidateQueries({ queryKey: ["dashboard-presets"] });
    await queryClient.invalidateQueries({ queryKey: ["live-price-presets"] });
  }

  async function deletePreset(key: string): Promise<void> {
    if (!presetsEnabled) {
      return;
    }
    const current = parsePresetPayload(dashPayload);
    const next = { ...current };
    delete next[key];
    await setDashboardPresets(next as unknown as Record<string, unknown>);
    await queryClient.invalidateQueries({ queryKey: ["dashboard-presets"] });
    await queryClient.invalidateQueries({ queryKey: ["live-price-presets"] });
  }

  return { presetMap, savePreset, deletePreset, presetsEnabled };
}
