"use client";

import { useCallback, useEffect, useSyncExternalStore } from "react";

import { getStoredApiKey } from "@/lib/api/client";
import { getStoredSessionToken, getSyncedWebConfigFromVps, pushSyncedWebConfig } from "@/lib/api/dashboard";
import { LOGIN_CHANGED_EVENT } from "@/lib/loginChanged";

/**
 * Every colour the item chart uses for a line, band or histogram. Global: the colours you pick are kept in
 * localStorage and shared with your other Ryurex apps through your account.
 */
export interface ChartColors {
  buy: string;
  sell: string;
  live: string;
  sma: string;
  ema: string;
  bollinger: string;
  vwap: string;
  rsi: string;
  spread: string;
  netUp: string;
  netDown: string;
  support: string;
  resistance: string;
  donchianUpper: string;
  donchianLower: string;
  supertrendUp: string;
  supertrendDown: string;
}

export const DEFAULT_COLORS: ChartColors = {
  buy: "#50fa7b",
  sell: "#ff5555",
  live: "#62b0ff",
  sma: "#c084fc",
  ema: "#22d3ee",
  bollinger: "#f472b6",
  vwap: "#a3e635",
  rsi: "#facc15",
  spread: "#38bdf8",
  netUp: "#4ade80",
  netDown: "#ff4d5f",
  support: "#00d68f",
  resistance: "#ff4d5f",
  donchianUpper: "#8e9bff",
  donchianLower: "#ff9f6e",
  supertrendUp: "#00ffbb",
  supertrendDown: "#ff4d5f",
};

export const COLOR_GROUPS: Array<{ title: string; items: Array<{ key: keyof ChartColors; label: string }> }> = [
  {
    title: "Prices",
    items: [
      { key: "buy", label: "Buy line / buy volume" },
      { key: "sell", label: "Sell line / sell volume" },
      { key: "live", label: "Live price line" },
    ],
  },
  {
    title: "Indicators",
    items: [
      { key: "sma", label: "SMA" },
      { key: "ema", label: "EMA" },
      { key: "bollinger", label: "Bollinger Bands" },
      { key: "vwap", label: "VWAP" },
      { key: "rsi", label: "RSI" },
      { key: "spread", label: "Spread %" },
      { key: "netUp", label: "Net margin (profit)" },
      { key: "netDown", label: "Net margin (loss)" },
      { key: "support", label: "Support lines" },
      { key: "resistance", label: "Resistance lines" },
    ],
  },
  {
    title: "Chart elements",
    items: [
      { key: "donchianUpper", label: "Donchian upper" },
      { key: "donchianLower", label: "Donchian lower" },
      { key: "supertrendUp", label: "Adaptive supertrend (up)" },
      { key: "supertrendDown", label: "Adaptive supertrend (down)" },
    ],
  },
];

const KEY = "ryurex.itemChart.colors";
const HEX = /^#[0-9a-fA-F]{6}$/;
const KEYS = Object.keys(DEFAULT_COLORS) as Array<keyof ChartColors>;
/** The defaults before the shared colours. The old storage held every colour, so these were never picked. */
const OLD_DEFAULTS: ChartColors = { ...DEFAULT_COLORS, buy: "#62b0ff", sell: "#f7c948", live: "#9ad67a" };
/** A colour picker fires many events; write once it settles. */
export const COLOR_SYNC_DELAY_MS = 600;

type ColorKey = keyof ChartColors;

interface Stored {
  /** Picked colours only; a missing key means the default. */
  colors: Partial<ChartColors>;
  /** Changed here and not yet accepted by the server, resets included. */
  pending: ColorKey[];
  /** Picked before account sync existed: sent only when the account has no colour for the key. */
  legacy: ColorKey[];
  /** The account (`user_scope`) these belong to; "" until the first sync. */
  owner: string;
}

const EMPTY: Stored = { colors: {}, pending: [], legacy: [], owner: "" };

function pickColors(raw: unknown): Partial<ChartColors> {
  const out: Partial<ChartColors> = {};
  if (!raw || typeof raw !== "object") return out;
  for (const k of KEYS) {
    const v = (raw as Record<string, unknown>)[k];
    if (typeof v === "string" && HEX.test(v)) out[k] = v.toLowerCase();
  }
  return out;
}

function parseStored(raw: string | null): Stored {
  if (!raw) return EMPTY;
  try {
    const parsed = JSON.parse(raw) as Record<string, unknown> | null;
    if (!parsed || typeof parsed !== "object") return EMPTY;
    if (parsed.v === 2) {
      const keyList = (v: unknown) => (Array.isArray(v) ? KEYS.filter((k) => v.includes(k)) : []);
      return {
        colors: pickColors(parsed.colors),
        pending: keyList(parsed.pending),
        legacy: keyList(parsed.legacy),
        owner: typeof parsed.owner === "string" ? parsed.owner : "",
      };
    }
    const colors = pickColors(parsed);
    for (const k of KEYS) if (colors[k] === OLD_DEFAULTS[k]) delete colors[k];
    return { colors, pending: [], legacy: KEYS.filter((k) => colors[k]), owner: "" };
  } catch {
    return EMPTY;
  }
}

const merged = (picked: Partial<ChartColors>): ChartColors => (Object.keys(picked).length ? { ...DEFAULT_COLORS, ...picked } : DEFAULT_COLORS);

/** The colours to draw for a stored value: the picks on top of the defaults. */
export const parseColors = (raw: string | null): ChartColors => merged(parseStored(raw).colors);

const listeners = new Set<() => void>();
let cachedRaw: string | null | undefined;
let cachedStored: Stored = EMPTY;
let cachedValue: ChartColors = DEFAULT_COLORS;

function readStored(): Stored {
  let raw: string | null = null;
  try {
    raw = window.localStorage.getItem(KEY);
  } catch {
    return cachedStored;
  }
  if (raw !== cachedRaw) {
    cachedRaw = raw;
    cachedStored = parseStored(raw);
    cachedValue = merged(cachedStored.colors);
  }
  return cachedStored;
}

function read(): ChartColors {
  readStored();
  return cachedValue;
}

function writeStored(next: Stored): void {
  const raw = JSON.stringify({ v: 2, ...next });
  if (raw === cachedRaw) return;
  try {
    window.localStorage.setItem(KEY, raw);
    cachedRaw = raw;
  } catch {
    /* storage unavailable: keep for this session */
  }
  cachedStored = next;
  cachedValue = merged(next.colors);
  listeners.forEach((l) => l());
}

// ------------------------------------------------------------------ account sync

/** Who is signed in, to notice a login or account change. Kept in memory only, never logged. */
const credentials = () => `${getStoredSessionToken()}|${getStoredApiKey()}`;

/** Credentials of the last successful read and of the sync that is running now. */
let loadedFor: string | null = null;
let busyFor: string | null = null;
let again = false;
let run = 0;
let timer: ReturnType<typeof setTimeout> | undefined;

/** An answer without `chart_colors` comes from a server that does not know them yet. */
function serverColors(answer: Record<string, unknown> | undefined): { scope: string; colors: Partial<ChartColors> } | null {
  const scope = answer?.user_scope;
  const colors = answer?.chart_colors;
  if (typeof scope !== "string" || !scope || !colors || typeof colors !== "object") return null;
  return { scope, colors: pickColors(colors) };
}

/** Combine the account's colours with what is waiting here to be sent. */
function reconcile(scope: string, server: Partial<ChartColors>): Stored {
  const local = readStored();
  // Another account signed in: nothing from the previous one may reach it.
  if (local.owner && local.owner !== scope) return { colors: server, pending: [], legacy: [], owner: scope };
  const pending = KEYS.filter((k) => local.pending.includes(k) || (local.legacy.includes(k) && !server[k]));
  const colors: Partial<ChartColors> = { ...server };
  for (const k of pending) {
    if (local.colors[k]) colors[k] = local.colors[k];
    else delete colors[k];
  }
  return { colors, pending, legacy: [], owner: scope };
}

async function syncOnce(id: number, who: string): Promise<void> {
  const answer = await getSyncedWebConfigFromVps();
  if (id !== run) return;
  // Signing in during the read (or a switch of account) starts over, so nothing is sent with other credentials.
  if (credentials() !== who) {
    again = true;
    return;
  }
  loadedFor = who;
  const account = serverColors(answer);
  if (!account) return;
  writeStored(reconcile(account.scope, account.colors));

  const sending = readStored();
  if (!sending.pending.length) return;
  const patch: Record<string, string | null> = {};
  for (const k of sending.pending) patch[k] = sending.colors[k] ?? null;
  const written = serverColors(await pushSyncedWebConfig({ chart_colors: patch }));
  if (id !== run || !written || written.scope !== account.scope) return;
  const current = readStored();
  // A key changed again while the request was under way stays pending.
  const accepted = sending.pending.filter((k) => (current.colors[k] ?? null) === patch[k]);
  writeStored({ ...current, pending: current.pending.filter((k) => !accepted.includes(k)) });
  writeStored(reconcile(written.scope, written.colors));
}

/** Read the account's colours and send pending changes. A failure changes nothing; the next normal sync retries. */
export async function syncChartColors(): Promise<void> {
  const who = credentials();
  if (busyFor === who) {
    again = true;
    return;
  }
  const id = ++run;
  busyFor = who;
  again = false;
  let failed = false;
  try {
    await syncOnce(id, who);
  } catch {
    failed = true;
    if (id === run) loadedFor = null;
  }
  if (id !== run) return;
  busyFor = null;
  if (again && !failed) void syncChartColors();
}

function scheduleSync(delay = COLOR_SYNC_DELAY_MS): void {
  clearTimeout(timer);
  timer = setTimeout(() => void syncChartColors(), delay);
}

/** Load when a chart or its settings first needs the colours, or after the login or a failed write. */
function ensureSynced(): void {
  if (busyFor === null && loadedFor !== credentials()) void syncChartColors();
}

const onLoginChanged = () => scheduleSync(0);

const onStorage = (e: StorageEvent) => {
  if (e.key === KEY || e.key === null) listeners.forEach((l) => l());
  // Signed in from another tab.
  if (e.key === "ryurex_session_token" && e.newValue) onLoginChanged();
};

function subscribe(listener: () => void) {
  if (!listeners.size) {
    window.addEventListener("storage", onStorage);
    window.addEventListener(LOGIN_CHANGED_EVENT, onLoginChanged);
  }
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
    if (!listeners.size) {
      window.removeEventListener("storage", onStorage);
      window.removeEventListener(LOGIN_CHANGED_EVENT, onLoginChanged);
    }
  };
}

function change(colors: Partial<ChartColors>, keys: ColorKey[]): void {
  const current = readStored();
  writeStored({
    colors,
    pending: KEYS.filter((k) => current.pending.includes(k) || keys.includes(k)),
    legacy: current.legacy.filter((k) => !keys.includes(k)),
    owner: current.owner,
  });
  scheduleSync();
}

export function writeColors(patch: Partial<ChartColors>): void {
  const picked = pickColors(patch);
  change({ ...readStored().colors, ...picked }, KEYS.filter((k) => picked[k]));
}

/** Back to the defaults, on the account too. */
export function resetColors(): void {
  change({}, KEYS);
}

/** Forget what was loaded; for tests, which share this module between cases. */
export function forgetColorSync(): void {
  clearTimeout(timer);
  run += 1;
  loadedFor = busyFor = null;
  again = false;
  cachedRaw = undefined;
  cachedStored = EMPTY;
  cachedValue = DEFAULT_COLORS;
}

/** Reactive chart colours; server render and first client render use the defaults. */
export function useChartColors(): [ChartColors, (patch: Partial<ChartColors>) => void, () => void] {
  const colors = useSyncExternalStore(subscribe, read, () => DEFAULT_COLORS);
  useEffect(() => ensureSynced(), []);
  const update = useCallback((patch: Partial<ChartColors>) => writeColors(patch), []);
  return [colors, update, resetColors];
}
