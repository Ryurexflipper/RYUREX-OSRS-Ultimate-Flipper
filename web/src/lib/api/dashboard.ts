import type { World } from "@/lib/world";
import { apiFetch, getStoredApiKey } from "@/lib/api/client";
import { LOGIN_CHANGED_EVENT } from "@/lib/loginChanged";
import { isLiveSite } from "@/lib/siteMode";
import { DashboardDataSchema, type DashboardData } from "@/lib/schemas/dashboard";
import { ConfigResponseSchema, type AppConfig } from "@/lib/schemas/config";
import { SlotAdvisorPayloadSchema, type SlotAdvisorPayload } from "@/lib/schemas/slotAdvisor";
import { AnalyticsPayloadSchema, type AnalyticsPayload } from "@/lib/schemas/analytics";
import { DipScanResponseSchema, type DipScanResponse } from "@/lib/schemas/dipScan";
import { DumpsResponseSchema, type DumpsResponse } from "@/lib/schemas/dumps";
import { AlertsResponseSchema, type AlertRow, type AlertsResponse } from "@/lib/schemas/alerts";
import { FavoritesResponseSchema, type FavoritesResponse } from "@/lib/schemas/favorites";
import { SnipePayloadSchema, type SnipePayload } from "@/lib/schemas/snipe";
import { PaperTraderPayloadSchema, type PaperTraderPayload } from "@/lib/schemas/paperTrader";
import { GameUpdatesResponseSchema, type GameUpdatesResponse } from "@/lib/schemas/gameUpdates";

const HEAD_PROFILE_PROXY_PREFIX = "/_head";
const HEAD_PROFILE_BASE = process.env.NEXT_PUBLIC_HEAD_AUTH_BASE_URL || "http://127.0.0.1:3069";

export type CanonicalLivePriceFilters = Partial<Record<
  | "minInstabuy"
  | "maxInstabuy"
  | "minInstasell"
  | "maxInstasell"
  | "minMargin"
  | "maxMargin"
  | "minProfit"
  | "maxProfit"
  | "minMarginVolume"
  | "maxMarginVolume"
  | "minVolume"
  | "maxVolume"
  | "minLimit"
  | "maxLimit"
  | "minHighTime"
  | "maxHighTime"
  | "minLowTime"
  | "maxLowTime"
  | "lpSearchInput",
  string
>>;

export type CanonicalLivePricePayload = {
  preset?: string;
  filters?: CanonicalLivePriceFilters;
};

export type IntelligenceStatePayload = {
  activeTab?: string;
  search?: string;
  thresholdOverrides?: Record<string, { minProfit?: number; minRoi?: number }>;
};

export type SyncedWebConfigPayload = {
  favorites?: string[];
  alerts?: AlertRow[];
  live_price?: CanonicalLivePricePayload;
  presets?: Record<string, unknown>;
  blocklist?: Array<{ id: number; name: string }>;
  account_settings?: Record<string, unknown>;
  theme_settings?: Record<string, unknown>;
  intelligence_state?: IntelligenceStatePayload;
  /** Merged per key on the server: a colour sets it, null removes it. */
  chart_colors?: Record<string, string | null>;
};

export type RemoteFavoritesPayload = {
  status: string;
  authenticated: boolean;
  user_scope?: string;
  favorites: string[];
  source?: string;
  last_write_origin?: string;
  synced_at?: number;
};

export type BlocklistRow = {
  id: number;
  name: string;
};

export type RemoteBlocklistPayload = {
  status: string;
  authenticated: boolean;
  user_scope?: string;
  rows: BlocklistRow[];
  source?: string;
  last_write_origin?: string;
  synced_at?: number;
};

function normalizeFavoriteStrings(input: unknown): string[] {
  if (!Array.isArray(input)) {
    return [];
  }
  return Array.from(new Set(input.filter((value): value is string => typeof value === "string").map((value) => value.trim()).filter(Boolean)));
}

function normalizeBlocklistRows(input: unknown): BlocklistRow[] {
  if (!Array.isArray(input)) {
    return [];
  }
  const rows: BlocklistRow[] = [];
  const seen = new Set<number>();
  for (const value of input) {
    if (!value || typeof value !== "object") {
      continue;
    }
    const record = value as Record<string, unknown>;
    const id = Number(record.id || 0);
    const name = String(record.name || "").trim();
    if (id <= 0 || !name || seen.has(id)) {
      continue;
    }
    seen.add(id);
    rows.push({ id, name });
  }
  return rows;
}

function getHeadProfileUrl(path: string) {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  if (typeof window !== "undefined") {
    return `${HEAD_PROFILE_PROXY_PREFIX}${normalizedPath}`;
  }
  return `${HEAD_PROFILE_BASE}${normalizedPath}`;
}

function _isAnonOnLive(): boolean {
  if (typeof window === "undefined") return false;
  if (!isLiveSite()) return false;
  return !getStoredApiKey();
}

async function headProfileFetch<T>(path: string, init?: RequestInit): Promise<T> {
  if (_isAnonOnLive()) {
    // Reads: empty payload; writes/mutations: never resolve to avoid error UI.
    const method = String(init?.method || "GET").toUpperCase();
    if (method === "GET") return {} as T;
    return new Promise<T>(() => {});
  }
  const headers = new Headers(init?.headers || undefined);
  if (!headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(getHeadProfileUrl(path), {
    ...init,
    headers,
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(`${response.status} ${response.statusText} - ${path}`);
  }

  return response.json() as Promise<T>;
}

// ── Per-user session token (live site only) ──────────────────────────────────

const SESSION_TOKEN_KEY = "ryurex_session_token";
/** Fired on `window` when the head rejects the stored session token (expired / revoked). */
export const SESSION_EXPIRED_EVENT = "ryurex:session-expired";

export function getStoredSessionToken(): string {
  if (typeof window === "undefined") return "";
  try {
    return window.localStorage?.getItem(SESSION_TOKEN_KEY) || "";
  } catch {
    return "";
  }
}

export function setStoredSessionToken(token: string): void {
  if (typeof window === "undefined") return;
  try {
    if (token) {
      window.localStorage?.setItem(SESSION_TOKEN_KEY, token);
      window.dispatchEvent(new Event(LOGIN_CHANGED_EVENT));
    } else {
      window.localStorage?.removeItem(SESSION_TOKEN_KEY);
    }
  } catch {
    // localStorage unavailable (private mode / SSR-ish env) — no-op.
  }
}

async function headSessionFetch<T>(path: string, init?: RequestInit): Promise<T> {
  if (_isAnonOnLive()) {
    const method = String(init?.method || "GET").toUpperCase();
    if (method === "GET") return {} as T;
    return new Promise<T>(() => {});
  }
  const token = getStoredSessionToken();
  const headers = new Headers(init?.headers || undefined);
  if (!headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const response = await fetch(getHeadProfileUrl(path), {
    ...init,
    headers,
    cache: "no-store",
  });
  if (response.status === 401 && token) {
    // The stored session is expired or revoked (they last 30 days). Drop it so we stop re-sending a dead token
    // on every request, and tell the UI the user needs to sign in again.
    setStoredSessionToken("");
    if (typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent(SESSION_EXPIRED_EVENT));
    }
  }
  if (!response.ok) {
    // A role limit rejection carries a readable message ({"detail": {"error": "alert_limit", "message": ...}}).
    // Keep it so the UI can show it instead of a bare status line.
    if (response.status === 403) {
      const body = (await response.json().catch(() => null)) as { detail?: { message?: unknown; error?: unknown } } | null;
      const message = body?.detail && typeof body.detail === "object" ? body.detail.message : undefined;
      if (typeof message === "string" && message) {
        const err = new Error(message) as Error & { code?: string };
        if (typeof body?.detail?.error === "string") err.code = body.detail.error;
        throw err;
      }
    }
    throw new Error(`${response.status} ${response.statusText} - ${path}`);
  }
  return response.json() as Promise<T>;
}

export type MyLimits = {
  tier: string;
  role_name: string;
  label: string;
  max_alerts: number | null;
  alerts_used: number;
  /** null means every field is allowed. */
  allowed_condition_fields: string[] | null;
};

/** What the user's Discord role allows (alert cap, usable alert conditions). Null when the server cannot say. */
export async function getMyLimits(): Promise<MyLimits | null> {
  const raw = await headSessionFetch<Record<string, unknown>>("/api/v1/sync/me/limits").catch(() => null);
  if (!raw || typeof raw.tier !== "string") return null;
  const fields = Array.isArray(raw.allowed_condition_fields)
    ? raw.allowed_condition_fields.filter((f): f is string => typeof f === "string")
    : null;
  return {
    tier: raw.tier,
    role_name: typeof raw.role_name === "string" ? raw.role_name : "",
    label: typeof raw.label === "string" ? raw.label : "",
    max_alerts: typeof raw.max_alerts === "number" ? raw.max_alerts : null,
    alerts_used: typeof raw.alerts_used === "number" ? raw.alerts_used : 0,
    allowed_condition_fields: fields,
  };
}

export async function loginWithApiKey(apiKey: string): Promise<string> {
  const payload = await headProfileFetch<Record<string, unknown>>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ api_key: apiKey }),
  });
  const token = typeof payload.session_token === "string" ? payload.session_token : "";
  if (token) {
    setStoredSessionToken(token);
  }
  return token;
}

/**
 * Revoke the session on the head, then forget it locally. Call this BEFORE clearing the stored API key: with no key
 * on the live site every head request is treated as anonymous and a POST never resolves, which left "Disconnect"
 * stuck on "connecting...". The request is also capped so a slow head can never block the disconnect.
 */
export async function logoutHeadSession(): Promise<void> {
  const token = getStoredSessionToken();
  if (!token) return;
  try {
    await Promise.race([
      headSessionFetch("/api/v1/auth/logout", { method: "POST" }),
      new Promise((resolve) => setTimeout(resolve, 4000)),
    ]);
  } catch {
    // Best-effort — clear token regardless
  }
  setStoredSessionToken("");
}

export type HeadSessionIdentity = { user_scope: string; display_name: string; is_operator: boolean };

/** Who the current head session belongs to (live site: proves the stored API key still works). Null when not signed in. */
export async function getHeadSessionIdentity(): Promise<HeadSessionIdentity | null> {
  const token = await ensureLiveSessionToken();
  if (!token) return null;
  const raw = await headSessionFetch<Record<string, unknown>>("/api/v1/auth/me");
  if (typeof raw.user_scope !== "string" || !raw.user_scope) return null;
  return {
    user_scope: raw.user_scope,
    display_name: typeof raw.display_name === "string" ? raw.display_name : "",
    is_operator: Boolean(raw.is_operator),
  };
}

export async function getDashboardData(): Promise<DashboardData> {
  const raw = await apiFetch<unknown>("/api/v1/local/dashboard-data?limit=200");
  return DashboardDataSchema.parse(raw);
}

export async function getBranding() {
  return apiFetch<Record<string, unknown>>("/api/v1/local/branding");
}

export async function getLivePricePresets() {
  const payload = await getSyncedWebConfigFromVps();
  return { presets: (payload.presets && typeof payload.presets === "object") ? payload.presets : {} };
}

export async function getDashboardPresets() {
  const payload = await getSyncedWebConfigFromVps();
  return { presets: (payload.presets && typeof payload.presets === "object") ? payload.presets : {} };
}

export async function setDashboardPresets(presets: Record<string, unknown>) {
  const payload = await pushSyncedWebConfig({ presets });
  return { presets: (payload.presets && typeof payload.presets === "object") ? payload.presets : {} };
}

export async function getIntelligenceState() {
  const payload = await getSyncedWebConfigFromVps();
  return (payload.intelligence_state && typeof payload.intelligence_state === "object")
    ? payload.intelligence_state
    : {};
}

export async function setIntelligenceState(intelligenceState: IntelligenceStatePayload) {
  const payload = await pushSyncedWebConfig({ intelligence_state: intelligenceState });
  return (payload.intelligence_state && typeof payload.intelligence_state === "object")
    ? payload.intelligence_state
    : {};
}

export async function getFavorites() {
  const payload = await getRemoteFavorites();
  return { favorites: payload.favorites };
}

export async function setFavorites(favorites: string[]) {
  return saveRemoteFavorites(favorites);
}

export async function getRemoteFavorites(): Promise<RemoteFavoritesPayload> {
  // Session-aware (matches blocklist): prefer the per-user Bearer route, which is
  // the only one allowed on the public host. The control-plane /sync/favorites is
  // local/operator-only and is blocked at public ingress.
  const token = await ensureLiveSessionToken();
  if (!token && liveWithoutSession()) {
    signInAgain();
  }
  const payload = token
    ? await headSessionFetch<Record<string, unknown>>("/api/v1/sync/favorites")
    : await headProfileFetch<Record<string, unknown>>("/sync/favorites");
  return {
    status: typeof payload.status === "string" ? payload.status : "ok",
    authenticated: token ? true : Boolean(payload.authenticated),
    user_scope: typeof payload.user_scope === "string" ? payload.user_scope : undefined,
    favorites: normalizeFavoriteStrings(payload.favorites),
    source: typeof payload.source === "string" ? payload.source : undefined,
    last_write_origin: typeof payload.last_write_origin === "string" ? payload.last_write_origin : undefined,
    synced_at: typeof payload.synced_at === "number" ? payload.synced_at : undefined,
  };
}

export async function saveRemoteFavorites(favorites: string[]): Promise<RemoteFavoritesPayload> {
  const token = await ensureLiveSessionToken();
  if (!token && liveWithoutSession()) {
    signInAgain();
  }
  const body = JSON.stringify({ favorites: normalizeFavoriteStrings(favorites) });
  const payload = token
    ? await headSessionFetch<Record<string, unknown>>("/api/v1/sync/favorites", { method: "PUT", body })
    : await headProfileFetch<Record<string, unknown>>("/sync/favorites", { method: "PUT", body });
  return {
    status: typeof payload.status === "string" ? payload.status : "ok",
    authenticated: token ? true : Boolean(payload.authenticated),
    user_scope: typeof payload.user_scope === "string" ? payload.user_scope : undefined,
    favorites: normalizeFavoriteStrings(payload.favorites),
    source: typeof payload.source === "string" ? payload.source : undefined,
    last_write_origin: typeof payload.last_write_origin === "string" ? payload.last_write_origin : undefined,
    synced_at: typeof payload.synced_at === "number" ? payload.synced_at : undefined,
  };
}

// ── LOCAL/OPERATOR-ONLY engine helpers (do NOT use in public-v3 browser flows) ──
// These hit the engine's shared local state (`/api/v1/local/*`) and fail closed on
// the live host. Public/per-user flows must use the head-owned helpers above
// (getRemoteFavorites / getRemoteBlocklist / getRemoteItemAlerts / *preferences).
export async function getLocalFavorites(): Promise<FavoritesResponse> {
  const raw = await apiFetch<unknown>("/api/v1/local/favorites");
  return FavoritesResponseSchema.parse(raw);
}

export async function setLocalFavorites(favorites: string[]) {
  return apiFetch<Record<string, unknown>>("/api/v1/local/favorites", {
    method: "POST",
    body: JSON.stringify({ favorites }),
  });
}

export async function triggerTrackerSync() {
  return apiFetch<Record<string, unknown>>("/api/v1/local/flip-tracker/sync", {
    method: "POST",
  });
}

/**
 * Desktop client -> VPS: start pushing this install's analytics and slot-advisor results to the user's own space.
 * The scan takes longer than a proxied request may stay open, so this only starts the job (see the status call).
 */
export async function syncGuiSnapshots() {
  return apiFetch<Record<string, unknown>>("/api/v1/local/gui-snapshot/sync", {
    method: "POST",
  });
}

export async function getGuiSnapshotSyncStatus() {
  return apiFetch<Record<string, unknown>>("/api/v1/local/gui-snapshot/sync-status");
}

export async function getFlipTracker({ status = "all", limit = 500, world = "main" }: { status?: "all" | "open" | "closed"; limit?: number; world?: World } = {}) {
  const params = new URLSearchParams({
    status,
    limit: String(Math.max(1, Math.min(limit, 5000))),
  });
  if (world !== "main") params.set("world", world); // HCW: flips are kept per economy
  // /api/v1/local/* is default-denied at the public ingress. On the live site the user's synced flips come through
  // the website's own /api/tracker route, which forwards the API key.
  const path = typeof window !== "undefined" && isLiveSite() ? "/api/tracker" : "/api/v1/local/flip-tracker";
  return apiFetch<Record<string, unknown>>(`${path}?${params.toString()}`);
}

export async function manageFlipTracker(action: "delete" | "delete_closed" | "clear_all" | "toggle_status" | "set_status", ids: number[] = [], status = "") {
  return apiFetch<Record<string, unknown>>("/api/v1/local/flip-tracker/manage", {
    method: "POST",
    body: JSON.stringify({ action, ids, status }),
  });
}

export async function getFlipTrackerSyncStatus() {
  return apiFetch<Record<string, unknown>>("/api/v1/local/flip-tracker/sync-status");
}

export async function syncWebConfigToVps(payload: SyncedWebConfigPayload) {
  return pushSyncedWebConfig(payload);
}

export async function pushSyncedWebConfig(payload: SyncedWebConfigPayload) {
  // The head session is the canonical per-user store (preferences, presets, intelligence state, ...).
  const token = await ensureLiveSessionToken();
  if (token) {
    return headSessionFetch<Record<string, unknown>>("/api/v1/sync/preferences", {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  }
  if (typeof window !== "undefined" && isLiveSite() && getStoredApiKey()) {
    return apiFetch<Record<string, unknown>>("/api/web-config", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }
  return headProfileFetch<Record<string, unknown>>("/profile/web-config", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getSyncedWebConfigFromVps() {
  const token = await ensureLiveSessionToken();
  if (token) {
    return headSessionFetch<Record<string, unknown>>("/api/v1/sync/preferences");
  }
  if (typeof window !== "undefined" && isLiveSite() && getStoredApiKey()) {
    return apiFetch<Record<string, unknown>>("/api/web-config");
  }
  return headProfileFetch<Record<string, unknown>>("/profile/web-config");
}

/** Live site with no usable session (no key, or the key could not be exchanged): the legacy routes are blocked. */
function liveWithoutSession(): boolean {
  return typeof window !== "undefined" && isLiveSite();
}

/** Ask the user to sign in again instead of calling a route nginx blocks. Throws, so nothing empty gets saved. */
function signInAgain(): never {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent(SESSION_EXPIRED_EVENT));
  }
  throw new Error("Sign in again: log in with your API key in the menu at the top right.");
}

let sessionLoginInFlight: Promise<string> | null = null;

/**
 * Live nginx only proxies `/_head/api/v1/*`; the legacy `/_head/sync/*` routes return 403. On the live
 * site the blocklist therefore must go through a per-user session. When a Discord-bot API key is stored
 * but no session token exists (never logged in, or expired and cleared), exchange the key for a session
 * first instead of falling through to the blocked route.
 */
async function ensureLiveSessionToken(): Promise<string> {
  const existing = getStoredSessionToken();
  if (existing || typeof window === "undefined" || !isLiveSite()) return existing;
  const apiKey = getStoredApiKey();
  if (!apiKey) return "";
  if (!sessionLoginInFlight) {
    sessionLoginInFlight = loginWithApiKey(apiKey)
      .catch(() => "")
      .finally(() => {
        sessionLoginInFlight = null;
      });
  }
  return sessionLoginInFlight;
}

function emptyBlocklistPayload(): RemoteBlocklistPayload {
  return { status: "unauthenticated", authenticated: false, rows: [] };
}

export async function getRemoteBlocklist(): Promise<RemoteBlocklistPayload> {
  const token = await ensureLiveSessionToken();
  if (!token && typeof window !== "undefined" && isLiveSite()) {
    return emptyBlocklistPayload();
  }
  const raw = token
    ? await headSessionFetch<Record<string, unknown>>("/api/v1/sync/blocklist")
    : await headProfileFetch<Record<string, unknown>>("/sync/blocklist");
  return {
    status: typeof raw.status === "string" ? raw.status : "ok",
    authenticated: Boolean(raw.authenticated),
    user_scope: typeof raw.user_scope === "string" ? raw.user_scope : undefined,
    rows: normalizeBlocklistRows(raw.rows),
    source: typeof raw.source === "string" ? raw.source : undefined,
    last_write_origin: typeof raw.last_write_origin === "string" ? raw.last_write_origin : undefined,
    synced_at: typeof raw.synced_at === "number" ? raw.synced_at : undefined,
  };
}

export async function saveRemoteBlocklist(rows: BlocklistRow[]): Promise<RemoteBlocklistPayload> {
  const token = await ensureLiveSessionToken();
  if (!token && typeof window !== "undefined" && isLiveSite()) {
    throw new Error("Blocklist sync needs a connected API key. Connect via the Discord bot key first.");
  }
  const raw = token
    ? await headSessionFetch<Record<string, unknown>>("/api/v1/sync/blocklist", {
        method: "PUT",
        body: JSON.stringify({ rows: normalizeBlocklistRows(rows) }),
      })
    : await headProfileFetch<Record<string, unknown>>("/sync/blocklist", {
        method: "PUT",
        body: JSON.stringify({ rows: normalizeBlocklistRows(rows) }),
      });
  return {
    status: typeof raw.status === "string" ? raw.status : "ok",
    authenticated: Boolean(raw.authenticated),
    user_scope: typeof raw.user_scope === "string" ? raw.user_scope : undefined,
    rows: normalizeBlocklistRows(raw.rows),
    source: typeof raw.source === "string" ? raw.source : undefined,
    last_write_origin: typeof raw.last_write_origin === "string" ? raw.last_write_origin : undefined,
    synced_at: typeof raw.synced_at === "number" ? raw.synced_at : undefined,
  };
}

export async function getBlocklist() {
  const payload = await getRemoteBlocklist();
  return { rows: payload.rows };
}

export async function getLocalBlocklist() {
  return apiFetch<Record<string, unknown>>("/api/v1/local/blocklist");
}

export async function manageBlocklist(payload: {
  action: "sync_from_gui" | "add" | "delete" | "replace" | "clear_all";
  id?: number;
  name?: string;
  rows?: Array<{ id: number; name: string }>;
}) {
  const current = await getRemoteBlocklist();
  const currentRows = normalizeBlocklistRows(current.rows);

  let nextRows = currentRows;
  if (payload.action === "replace" || payload.action === "sync_from_gui") {
    nextRows = normalizeBlocklistRows(payload.rows);
  } else if (payload.action === "clear_all") {
    nextRows = [];
  } else if (payload.action === "add") {
    const id = Number(payload.id || 0);
    const name = String(payload.name || "").trim();
    nextRows = normalizeBlocklistRows([...currentRows, { id, name }]);
  } else if (payload.action === "delete") {
    const id = Number(payload.id || 0);
    nextRows = currentRows.filter((row) => row.id !== id);
  }

  const saved = await saveRemoteBlocklist(nextRows);
  return { rows: saved.rows };
}

export async function manageLocalBlocklist(payload: {
  action: "sync_from_gui" | "add" | "delete" | "replace" | "clear_all";
  id?: number;
  name?: string;
  rows?: Array<{ id: number; name: string }>;
}) {
  return apiFetch<Record<string, unknown>>("/api/v1/local/blocklist/manage", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getLocalIntelligence() {
  return apiFetch<Record<string, unknown>>("/api/v1/local/intelligence");
}

export async function setLocalIntelligenceHidden(payload: {
  category: string;
  key: string;
  action: "hide" | "show";
  duration_sec?: number;
}) {
  return apiFetch<Record<string, unknown>>("/api/v1/local/intelligence/hide", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getItemAlerts(): Promise<AlertsResponse> {
  // Per-user head store. A 401/403 (no session) shows as the "sign in" state.
  try {
    const payload = await getRemoteItemAlerts();
    return AlertsResponseSchema.parse({ status: "ok", alerts: payload.alerts });
  } catch (error) {
    if (error instanceof Error && /^(401|403)\b/.test(error.message)) {
      return { status: "forbidden", alerts: [] };
    }
    throw error;
  }
}

export async function setItemAlerts(alerts: Array<Record<string, unknown>>): Promise<AlertsResponse> {
  const payload = await saveRemoteItemAlerts(alerts as unknown as AlertRow[]);
  return AlertsResponseSchema.parse({ status: "ok", alerts: payload.alerts });
}

// ── Per-user market intel signals (stored inside the user's head account_settings) ──

const MARKET_INTEL_KEY = "market_intel_signals";

async function readUserSignals(): Promise<{ settings: Record<string, unknown>; signals: Record<string, unknown>[] }> {
  const payload = await getSyncedWebConfigFromVps();
  const settings = (payload.account_settings && typeof payload.account_settings === "object")
    ? { ...(payload.account_settings as Record<string, unknown>) }
    : {};
  const raw = settings[MARKET_INTEL_KEY];
  const signals = Array.isArray(raw) ? raw.filter((v): v is Record<string, unknown> => Boolean(v) && typeof v === "object") : [];
  return { settings, signals };
}

async function writeUserSignals(settings: Record<string, unknown>, signals: Record<string, unknown>[]) {
  await pushSyncedWebConfig({ account_settings: { ...settings, [MARKET_INTEL_KEY]: signals } });
  return signals;
}

export async function getMarketIntelSignals(): Promise<Record<string, unknown>[]> {
  return (await readUserSignals()).signals;
}

export async function createMarketIntelSignal(body: Record<string, unknown>): Promise<Record<string, unknown>[]> {
  const { settings, signals } = await readUserSignals();
  const now = Math.floor(Date.now() / 1000);
  const nextId = signals.reduce((max, s) => Math.max(max, Number(s.id) || 0), 0) + 1;
  const signal = {
    id: nextId,
    item_id: Number(body.item_id) || 0,
    item_name: String(body.item_name ?? "").trim().slice(0, 120),
    signal_type: String(body.signal_type ?? "").trim().slice(0, 80),
    direction: String(body.direction ?? "long").trim().slice(0, 20),
    confidence: String(body.confidence ?? "medium").trim().slice(0, 20),
    entry_price: Number(body.entry_price) || 0,
    current_price: 0,
    target_price: Number(body.target_price) || 0,
    notes: String(body.notes ?? "").trim().slice(0, 500),
    created_at: now,
    updated_at: now,
  };
  return writeUserSignals(settings, [...signals, signal].slice(-200));
}

export async function deleteMarketIntelSignal(id: number): Promise<Record<string, unknown>[]> {
  const { settings, signals } = await readUserSignals();
  return writeUserSignals(settings, signals.filter((s) => Number(s.id) !== id));
}

export async function checkItemAlerts() {
  return apiFetch<Record<string, unknown>>("/api/v1/local/item-alerts/check");
}

// ── Head-owned per-user item alerts (canonical sync path) ────────────────────
// Prefer these over the engine-backed getItemAlerts/setItemAlerts (which proxy
// /api/alerts → engine and block on the live host). Session-aware: per-user
// Bearer route when logged in, control-plane profile bridge for local operator.

export type RemoteItemAlertsPayload = {
  status: string;
  user_scope?: string;
  alerts: AlertRow[];
  synced_at?: number;
};

function normalizeAlertRows(input: unknown): AlertRow[] {
  if (!Array.isArray(input)) return [];
  return input.filter((value): value is AlertRow => Boolean(value) && typeof value === "object");
}

export async function getRemoteItemAlerts(): Promise<RemoteItemAlertsPayload> {
  const token = await ensureLiveSessionToken();
  if (!token && liveWithoutSession()) {
    // The legacy /_head routes are blocked on the live site; say "sign in" instead of failing on a 403.
    return { status: "forbidden", alerts: [] };
  }
  const raw = token
    ? await headSessionFetch<Record<string, unknown>>("/api/v1/sync/item-alerts")
    : await headProfileFetch<Record<string, unknown>>("/profile/web-config");
  return {
    status: typeof raw.status === "string" ? raw.status : "ok",
    user_scope: typeof raw.user_scope === "string" ? raw.user_scope : undefined,
    alerts: normalizeAlertRows(raw.alerts),
    synced_at: typeof raw.synced_at === "number" ? raw.synced_at : undefined,
  };
}

export async function saveRemoteItemAlerts(alerts: AlertRow[]): Promise<RemoteItemAlertsPayload> {
  const token = await ensureLiveSessionToken();
  if (!token && liveWithoutSession()) {
    signInAgain();
  }
  const body = JSON.stringify({ alerts });
  const raw = token
    ? await headSessionFetch<Record<string, unknown>>("/api/v1/sync/item-alerts", { method: "PUT", body })
    : await headProfileFetch<Record<string, unknown>>("/profile/web-config", { method: "POST", body });
  return {
    status: typeof raw.status === "string" ? raw.status : "ok",
    user_scope: typeof raw.user_scope === "string" ? raw.user_scope : undefined,
    alerts: normalizeAlertRows(raw.alerts),
    synced_at: typeof raw.synced_at === "number" ? raw.synced_at : undefined,
  };
}

/** Delete a plugin price alert (id "plugin-<item>") for good: the server tombstones it so the plugin and desktop app drop it too. */
export async function deletePluginAlert(itemId: number): Promise<AlertsResponse> {
  const token = await ensureLiveSessionToken();
  if (!token && liveWithoutSession()) {
    signInAgain();
  }
  const raw = await headSessionFetch<Record<string, unknown>>(
    `/api/v1/sync/item-alerts/plugin/${encodeURIComponent(String(itemId))}`,
    { method: "DELETE" },
  );
  return AlertsResponseSchema.parse({ status: "ok", alerts: normalizeAlertRows(raw.alerts) });
}

export async function getPnlSummary() {
  // /api/v1/local/pnl-summary is operator-only and default-denied (403) at the public
  // ingress (PUBLIC_API_BOUNDARY.md). Callers fall back to flip-tracker rows.
  if (typeof window !== "undefined" && isLiveSite()) {
    return { summary: {} } as Record<string, unknown>;
  }
  return apiFetch<Record<string, unknown>>("/api/v1/local/pnl-summary");
}

export async function getGameUpdates(): Promise<GameUpdatesResponse> {
  // Public-safe /api/game-updates handler (server engine-key fallback) so the news
  // feed renders for anonymous public visitors.
  const raw = await apiFetch<unknown>("/api/game-updates?limit=400");
  return GameUpdatesResponseSchema.parse(raw);
}

export async function getActiveMembers() {
  return apiFetch<{
    status: string;
    members: { displayName: string; role?: { name: string; colour: string; position: number } | null }[];
    count: number;
  }>("/api/v1/public/active-members");
}

// ── Config (Trading & Alerts settings) ──────────────────────────────────────

export async function getConfig(): Promise<AppConfig> {
  const raw = await apiFetch<unknown>("/api/config");
  return ConfigResponseSchema.parse(raw).config;
}

export async function saveConfig(config: AppConfig): Promise<void> {
  await apiFetch<unknown>("/api/config", {
    method: "POST",
    body: JSON.stringify({ config }),
  });
}

// ── GUI feature helpers ──────────────────────────────────────────────────────

export async function getSlotAdvisor(): Promise<SlotAdvisorPayload> {
  const raw = await apiFetch<unknown>("/api/v1/local/gui/slot-advisor");
  return SlotAdvisorPayloadSchema.parse(raw);
}

export async function getAnalytics(): Promise<AnalyticsPayload> {
  const raw = await apiFetch<unknown>("/api/v1/local/gui/analytics");
  return AnalyticsPayloadSchema.parse(raw);
}

export async function getDipScan(): Promise<DipScanResponse> {
  // Use the public-safe /api/dip-scan handler (server engine-key fallback), not the
  // raw engine route, so it renders for anonymous public visitors.
  const raw = await apiFetch<unknown>("/api/dip-scan");
  return DipScanResponseSchema.parse(raw);
}

export async function getDumps(): Promise<DumpsResponse> {
  const raw = await apiFetch<unknown>("/api/dumps");
  return DumpsResponseSchema.parse(raw);
}

export async function getAlerts(): Promise<AlertsResponse> {
  const raw = await apiFetch<unknown>("/api/v1/local/item-alerts");
  return AlertsResponseSchema.parse(raw);
}

export async function getSnipe(): Promise<SnipePayload> {
  const raw = await apiFetch<unknown>("/api/v1/local/gui/snipe");
  return SnipePayloadSchema.parse(raw);
}

export async function getPaperTrader(): Promise<PaperTraderPayload> {
  const raw = await apiFetch<unknown>("/api/v1/local/gui/paper-trader");
  return PaperTraderPayloadSchema.parse(raw);
}
