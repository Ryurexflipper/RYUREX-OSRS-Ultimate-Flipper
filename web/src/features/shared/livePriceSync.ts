import type { CanonicalLivePricePayload } from "@/lib/api/dashboard";

type DashboardLivePriceSyncState = Partial<{
  preset: string;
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
  lpSearchInput: string;
  query: string;
  membersOnly: string;
  filterTrendTone: string;
  trendTone: string;
}>;

const FILTER_KEY_MAP = {
  minInstabuy: "minInstabuy",
  maxInstabuy: "maxInstabuy",
  minInstasell: "minInstasell",
  maxInstasell: "maxInstasell",
  minMargin: "minMargin",
  maxMargin: "maxMargin",
  minPotentialProfit: "minProfit",
  maxPotentialProfit: "maxProfit",
  minMarginVolume: "minMarginVolume",
  maxMarginVolume: "maxMarginVolume",
  minVolume: "minVolume",
  maxVolume: "maxVolume",
  minLimit: "minLimit",
  maxLimit: "maxLimit",
  minBuyAge: "minHighTime",
  maxBuyAge: "maxHighTime",
  minSellAge: "minLowTime",
  maxSellAge: "maxLowTime",
  lpSearchInput: "lpSearchInput",
} as const satisfies Record<string, keyof NonNullable<CanonicalLivePricePayload["filters"]>>;

const REVERSE_FILTER_KEY_MAP = {
  minInstabuy: "minInstabuy",
  maxInstabuy: "maxInstabuy",
  minInstasell: "minInstasell",
  maxInstasell: "maxInstasell",
  minMargin: "minMargin",
  maxMargin: "maxMargin",
  minProfit: "minPotentialProfit",
  maxProfit: "maxPotentialProfit",
  minMarginVolume: "minMarginVolume",
  maxMarginVolume: "maxMarginVolume",
  minVolume: "minVolume",
  maxVolume: "maxVolume",
  minLimit: "minLimit",
  maxLimit: "maxLimit",
  minHighTime: "minBuyAge",
  maxHighTime: "maxBuyAge",
  minLowTime: "minSellAge",
  maxLowTime: "maxSellAge",
  lpSearchInput: "query",
} as const satisfies Record<keyof NonNullable<CanonicalLivePricePayload["filters"]>, keyof DashboardLivePriceSyncInput>;

export type DashboardLivePriceSyncInput = DashboardLivePriceSyncState;

export function buildCanonicalLivePricePayload(input: DashboardLivePriceSyncInput): CanonicalLivePricePayload {
  const preset = normalizeSyncValue(input.preset);
  const filters = Object.entries(FILTER_KEY_MAP).reduce<NonNullable<CanonicalLivePricePayload["filters"]>>((acc, [sourceKey, targetKey]) => {
    const rawValue = input[sourceKey as keyof DashboardLivePriceSyncInput];
    const normalized = normalizeSyncValue(rawValue);
    if (normalized) {
      acc[targetKey] = normalized;
    }
    return acc;
  }, {});

  const payload: CanonicalLivePricePayload = {};
  if (preset) {
    payload.preset = preset;
  }
  if (Object.keys(filters).length > 0) {
    payload.filters = filters;
  }

  return payload;
}

export function hydrateDashboardLivePricePayload(payload: CanonicalLivePricePayload | null | undefined): DashboardLivePriceSyncInput {
  const hydrated: DashboardLivePriceSyncInput = {};
  const preset = normalizeSyncValue(payload?.preset);
  if (preset) {
    hydrated.preset = preset;
  }

  const filters = payload?.filters;
  if (!filters || typeof filters !== "object") {
    return hydrated;
  }

  for (const [sourceKey, targetKey] of Object.entries(REVERSE_FILTER_KEY_MAP)) {
    const normalized = normalizeSyncValue(filters[sourceKey as keyof typeof filters]);
    if (normalized) {
      hydrated[targetKey] = normalized;
    }
  }

  return hydrated;
}

function normalizeSyncValue(value: unknown): string | undefined {
  const normalized = String(value ?? "").trim().slice(0, 64);
  return normalized || undefined;
}
