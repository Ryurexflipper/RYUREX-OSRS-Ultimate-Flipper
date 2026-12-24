import { ApiError, apiFetch } from "@/lib/api/client";
import { isLiveSite } from "@/lib/siteMode";
import {
  DrawingSchema,
  GetLayoutResponseSchema,
  IndicatorSchema,
  LAYOUT_CHART_ID,
  LayoutCapabilitiesSchema,
  UpsertResponseSchema,
  type ChartLayoutRow,
  type Drawing,
  type IndicatorConfig,
  type LayoutCapabilities,
  type LayoutDraft,
  type LayoutKey,
  type LayoutViewport,
} from "@/lib/schemas/chartLayouts";

const BASE = "/api/v1/local/chart-layouts";

export class LayoutConflictError extends Error {
  constructor(public serverLayout: LoadedLayout | null) {
    super("chart layout changed elsewhere");
  }
}

export interface LoadedLayout {
  drawings: Drawing[];
  indicators: IndicatorConfig[];
  viewport: LayoutViewport;
  autosaveRev: number;
  updatedAt: number;
}

function keyParams({ symbol, timeframe, layoutName }: LayoutKey) {
  return new URLSearchParams({
    chart: LAYOUT_CHART_ID,
    symbol,
    timeframe,
    layout_name: layoutName || "default",
  });
}

/** Keep valid rows, silently dropping any the current client does not understand. */
function parseRow(row: ChartLayoutRow | null): LoadedLayout | null {
  if (!row) return null;
  const drawings: Drawing[] = [];
  for (const raw of row.drawings) {
    const parsed = DrawingSchema.safeParse(raw);
    if (parsed.success) drawings.push(parsed.data);
  }
  const indicators: IndicatorConfig[] = [];
  for (const raw of row.indicators) {
    const parsed = IndicatorSchema.safeParse(raw);
    if (parsed.success) indicators.push(parsed.data);
  }
  return {
    drawings,
    indicators,
    viewport: row.viewport as LayoutViewport,
    autosaveRev: row.autosave_rev,
    updatedAt: row.updated_at,
  };
}

export async function getLayoutCapabilities(): Promise<LayoutCapabilities> {
  // The public edge blocks the engine's /api/v1/local/* routes, so on the live site layouts can only live in the
  // browser. Say so up front instead of making a request that always comes back 403.
  if (typeof window !== "undefined" && isLiveSite()) {
    return LayoutCapabilitiesSchema.parse({
      can_read: false,
      can_write: false,
      storage_scope: "local",
      requires_api_key: false,
      message: "Chart layouts are saved in this browser on the public site.",
    });
  }
  const raw = await apiFetch<unknown>(`${BASE}/capabilities`);
  const parsed = LayoutCapabilitiesSchema.safeParse(raw);
  if (!parsed.success) throw new Error("chart layout capabilities response invalid");
  return parsed.data;
}

export async function getLayout(key: LayoutKey): Promise<LoadedLayout | null> {
  const raw = await apiFetch<unknown>(`${BASE}/get?${keyParams(key).toString()}`);
  const parsed = GetLayoutResponseSchema.safeParse(raw);
  if (!parsed.success) throw new Error("chart layout response invalid");
  return parseRow(parsed.data.layout);
}

/**
 * Saves a layout. The backend rejects a save whose autosaveRev is lower than the
 * stored one (409), which we surface as LayoutConflictError carrying the server
 * copy. To overwrite, resave with autosaveRev = server.autosaveRev + 1 (no force
 * path needed).
 */
export async function saveLayout(
  key: LayoutKey,
  draft: LayoutDraft,
): Promise<{ autosaveRev: number; updatedAt: number }> {
  const body = {
    chart: LAYOUT_CHART_ID,
    symbol: key.symbol,
    timeframe: key.timeframe,
    layout_name: key.layoutName || "default",
    // Backend requires every drawing to repeat the layout's symbol + timeframe.
    drawings: draft.drawings.map((d) => ({ ...d, symbol: key.symbol, timeframe: key.timeframe })),
    indicators: draft.indicators,
    viewport: draft.viewport,
    autosave_rev: draft.autosaveRev,
  };
  try {
    const raw = await apiFetch<unknown>(`${BASE}/upsert`, {
      method: "POST",
      body: JSON.stringify(body),
    });
    const parsed = UpsertResponseSchema.safeParse(raw);
    if (!parsed.success) throw new Error("chart layout save response invalid");
    return { autosaveRev: parsed.data.autosave_rev, updatedAt: parsed.data.updated_at };
  } catch (error) {
    if (error instanceof ApiError && error.status === 409) {
      let server: LoadedLayout | null = null;
      try {
        server = await getLayout(key);
      } catch {
        /* conflict banner can still be shown without the server copy */
      }
      throw new LayoutConflictError(server);
    }
    throw error;
  }
}

export async function deleteLayout(key: LayoutKey): Promise<void> {
  await apiFetch<unknown>(`${BASE}/delete`, {
    method: "DELETE",
    body: JSON.stringify({
      chart: LAYOUT_CHART_ID,
      symbol: key.symbol,
      timeframe: key.timeframe,
      layout_name: key.layoutName || "default",
    }),
  });
}
