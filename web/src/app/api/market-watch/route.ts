import { type NextRequest, NextResponse } from "next/server";
import { MARKET_INDEXES } from "@/lib/market-indexes";
import { buildWatch, buildNameLookup, midNear, toHistory, SERIES_DAYS, type DailyRow, type HistoryPoint, type LatestRow, type MappingEntry, type WatchResult } from "@/lib/market-watch";
import { serverEngineHeaders } from "@/lib/publicBoundary";
import { fetchWithTimeout, isTimeoutError } from "@/lib/server/fetchWithTimeout";

const ENGINE_API_BASE = process.env.ENGINE_INTERNAL_URL || "http://127.0.0.1:3420";

const RESULT_TTL_MS = 60_000;
// Daily bars only gain one new point per day, so a sweep (about 480 Wiki requests) every 6 hours is plenty.
const HISTORY_TTL_MS = 6 * 60 * 60_000;
const HISTORY_CONCURRENCY = 2;
// Requests START at most this far apart across both workers (about 4 per second), however many visitors ask.
const WIKI_MIN_GAP_MS = 250;
const COLD_HISTORY_WAIT_MS = 5_000;
const WIKI_TIMESERIES = "https://prices.runescape.wiki/api/v1/osrs/timeseries";
const WIKI_USER_AGENT = "ryurex-market-watch (https://ryurexflipper.bond)";
const MONTH_SEC = 30 * 86_400;

// Read-only OSRS prices, public-safe like /api/charts. One server-side cache so a page full of visitors costs
// one history sweep per six hours instead of one per visitor. The month-ago prices come straight from the Wiki
// price API: sweeping ~100 charts through the engine made its /health time out and the watchdog restarted it.
let resultCache: { at: number; value: WatchResult } | null = null;
let historyCache: { at: number; ids: string; value: Map<number, HistoryPoint[]> } | null = null;
let historyInflight: Promise<Map<number, HistoryPoint[]>> | null = null;
let inflight: Promise<WatchResult> | null = null;

async function engineJson<T>(path: string, request: NextRequest): Promise<T> {
  const response = await fetchWithTimeout(`${ENGINE_API_BASE}${path}`, { headers: serverEngineHeaders(request), cache: "no-store" });
  if (!response.ok) throw new Error(`${path} -> ${response.status}`);
  return (await response.json()) as T;
}

async function sweepHistory(entries: MappingEntry[], idKey: string, nowSec: number): Promise<Map<number, HistoryPoint[]>> {
  const out = new Map<number, HistoryPoint[]>();
  // Keep the month-ago comparison window plus the chart window; older points are never read.
  const keepFrom = nowSec - Math.max(MONTH_SEC + 5 * 86_400, (SERIES_DAYS + 5) * 86_400);
  let cursor = 0;
  let nextSlot = Date.now();
  let tooManyRequests = false;
  const worker = async () => {
    while (cursor < entries.length && !tooManyRequests) {
      const entry = entries[cursor++];
      const start = Math.max(Date.now(), nextSlot);
      nextSlot = start + WIKI_MIN_GAP_MS;
      if (start > Date.now()) await new Promise((resolve) => setTimeout(resolve, start - Date.now()));
      try {
        const response = await fetchWithTimeout(`${WIKI_TIMESERIES}?timestep=24h&id=${entry.id}`, {
          headers: { "User-Agent": WIKI_USER_AGENT },
          cache: "no-store",
          timeoutMs: 15_000,
        });
        if (response.status === 429) {
          // The Wiki asked us to slow down: stop the whole sweep and keep what the last one found.
          tooManyRequests = true;
          break;
        }
        if (!response.ok) continue;
        const payload = (await response.json()) as { data?: Array<{ timestamp: number; avgHighPrice?: number | null; avgLowPrice?: number | null }> };
        const points = toHistory(payload.data ?? []).filter((p) => p.t >= keepFrom);
        if (points.length) out.set(entry.id, points);
      } catch {
        // One missing history only drops that item from the month comparison and the chart.
      }
    }
  };
  await Promise.all(Array.from({ length: HISTORY_CONCURRENCY }, worker));
  // Do not cache a sweep that found nothing: the Wiki was probably unreachable.
  if (tooManyRequests && historyCache?.ids === idKey) {
    historyCache = { ...historyCache, at: Date.now() }; // keep the old histories and wait a full period before asking again
    return historyCache.value;
  }
  if (out.size > 0) historyCache = { at: Date.now(), ids: idKey, value: out };
  return out;
}

/**
 * Item histories for the month comparison and the index charts. A stale cache is served straight away while a
 * fresh sweep runs in the background, so only the very first request after a restart waits for the Wiki.
 */
async function loadHistory(entries: MappingEntry[], nowSec: number): Promise<Map<number, HistoryPoint[]>> {
  const idKey = entries.map((e) => e.id).sort((a, b) => a - b).join(",");
  const fresh = historyCache && historyCache.ids === idKey && Date.now() - historyCache.at < HISTORY_TTL_MS;
  if (fresh && historyCache) return historyCache.value;
  historyInflight ??= sweepHistory(entries, idKey, nowSec).finally(() => { historyInflight = null; });
  if (historyCache && historyCache.ids === idKey) return historyCache.value;
  // Nothing cached yet (first request after a restart): the polite sweep takes about two minutes, so answer without
  // month-ago changes after a few seconds and let the sweep fill the cache in the background.
  const sweep = historyInflight;
  return Promise.race([sweep, new Promise<Map<number, HistoryPoint[]>>((resolve) => setTimeout(() => resolve(new Map()), COLD_HISTORY_WAIT_MS))]);
}

function monthAgoMids(history: Map<number, HistoryPoint[]>, nowSec: number): Map<number, number> {
  const out = new Map<number, number>();
  for (const [id, points] of history) {
    const mid = midNear(points.map((p) => ({ timestamp: p.t, avg_high: p.high, avg_low: p.low })), nowSec - MONTH_SEC);
    if (mid != null) out.set(id, mid);
  }
  return out;
}

async function compute(request: NextRequest): Promise<WatchResult> {
  const nowSec = Math.floor(Date.now() / 1000);
  const [mapping, latestPayload, dailyPayload] = await Promise.all([
    engineJson<MappingEntry[]>("/api/v1/proxy/osrs/mapping", request),
    engineJson<{ data?: Record<string, LatestRow> }>("/api/v1/proxy/osrs/latest", request),
    engineJson<{ data?: Record<string, DailyRow> }>("/api/v1/proxy/osrs/24h", request),
  ]);
  const lookup = buildNameLookup(mapping);
  const wanted = new Map<number, MappingEntry>();
  for (const index of MARKET_INDEXES) {
    for (const name of index.items) {
      const hit = lookup(name);
      if (hit) wanted.set(hit.entry.id, hit.entry);
    }
  }
  const history = await loadHistory([...wanted.values()], nowSec);
  return buildWatch(MARKET_INDEXES, mapping, latestPayload.data ?? {}, dailyPayload.data ?? {}, monthAgoMids(history, nowSec), nowSec, history);
}

export async function GET(request: NextRequest) {
  if (resultCache && Date.now() - resultCache.at < RESULT_TTL_MS) {
    return NextResponse.json(resultCache.value);
  }
  try {
    inflight ??= compute(request).finally(() => { inflight = null; });
    const value = await inflight;
    resultCache = { at: Date.now(), value };
    return NextResponse.json(value);
  } catch (error) {
    if (resultCache) return NextResponse.json(resultCache.value);
    if (isTimeoutError(error)) return NextResponse.json({ status: "error", detail: "market watch request timed out" }, { status: 504 });
    return NextResponse.json({ status: "error", detail: error instanceof Error ? error.message : "market watch unavailable" }, { status: 502 });
  }
}
