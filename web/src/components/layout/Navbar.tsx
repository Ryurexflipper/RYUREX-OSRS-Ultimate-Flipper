"use client";

import { SantaHat, SnowToggle } from "@/components/christmas/ChristmasDecor";
import { CHRISTMAS_PALETTE, defaultThemeMode } from "@/lib/christmasTheme";
import { describeTimezone } from "@/lib/utils/timezones";
import { WorldSwitch } from "@/components/layout/WorldSwitch";
import { PriceRefreshPill } from "@/components/layout/PriceRefreshPill";
import { useEffect, useMemo, useRef, useState } from "react";
import { TICKER_SPEED_DEFAULT, TICKER_SPEED_MAX, TICKER_SPEED_MIN, useTickerSpeed, writeTickerSpeed } from "@/lib/tickerSpeed";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { BarChart2, Bell, ChevronDown, Download, KeyRound, Layers, List, LoaderCircle, Menu, Newspaper, RefreshCw, Search, Settings, Star, Target, TrendingUp, Upload, User, Wifi, WifiOff, XCircle, Zap } from "lucide-react";
import { HEAD_AUTH_PRESENCE_QUERY_KEY, HEAD_AUTH_STATE_QUERY_KEY, connectHeadAuthRemote, clearHeadAuth, disconnectHeadAuthRemote, getHeadAuthPresence, getHeadAuthState, unlockHeadAuth, validateHeadAuthRemote, getHeadAuthRemoteKeyHint, setHeadAuthBaseUrlChoice, type HeadBaseUrlChoice } from "@/lib/api/headAuth";
import { useUserAuth } from "@/lib/hooks/useUserAuth";
import { getStoredApiKey, setStoredApiKey } from "@/lib/api/client";
import { getFlipTracker, getHeadSessionIdentity, getPnlSummary, getSyncedWebConfigFromVps, loginWithApiKey, logoutHeadSession, getStoredSessionToken, pushSyncedWebConfig } from "@/lib/api/dashboard";
import { runMasterSync, syncTargetLabel, type MasterSyncInput } from "@/lib/sync/masterSync";
import { ClientUnixTime } from "@/components/ui/ClientUnixTime";
import { DataRightsPanel } from "@/components/account/DataRightsPanel";
import { cn } from "@/lib/utils/cn";
import { isLiveSite } from "@/lib/siteMode";

const NAV_ITEMS_BASE = [
  { href: "/dashboard", label: "Dashboard", icon: BarChart2 },
  { href: "/items", label: "Market Watch", icon: List },
  { href: "/intelligence", label: "Intelligence", icon: Zap },
  { href: "/news", label: "News", icon: Newspaper },
] as const;

// Members link only visible on the live site
const NAV_ITEMS = [...NAV_ITEMS_BASE];

export const GUI_GROUPS = [
  {
    id: "character",
    label: "Character",
    links: [
      { href: "/slot-advisor", label: "GE Slots", Icon: KeyRound },
      { href: "/tracking", label: "Tracking", Icon: Layers },
    ],
  },
  {
    id: "watchlists",
    label: "Watchlists",
    links: [
      { href: "/blocklist", label: "Favorites & Blocklist", Icon: Star },
      { href: "/alerts", label: "Alerts", Icon: Bell },
    ],
  },
  {
    id: "insights",
    label: "Insights",
    links: [
      { href: "/opportunities", label: "Opportunities", Icon: Target },
      { href: "/analytics", label: "Analytics", Icon: BarChart2 },
      { href: "/market-intel", label: "Fleet Simulator & Market Intel", Icon: Zap },
    ],
  },
  {
    id: "scanners",
    label: "Market scanners",
    links: [
      { href: "/dip", label: "Dip Scanner", Icon: TrendingUp },
      { href: "/dumps", label: "Dumps", Icon: Download },
      { href: "/snipe", label: "Snipe", Icon: Search },
    ],
  },
] as const;

const BASE_PATH = (process.env.NEXT_PUBLIC_BASE_PATH || "").replace(/\/$/, "");
const withBasePath = (path: string) => `${BASE_PATH}${path}`;

// ── Profile picture CDN allowlist ──────────────────────────────────────────
const ALLOWED_PIC_HOSTS = new Set([
  "i.imgur.com", "imgur.com",
  "cdn.discordapp.com", "media.discordapp.net",
  "i.redd.it", "pbs.twimg.com",
  "avatars.githubusercontent.com", "raw.githubusercontent.com",
  "cdn.cloudflare.com", "images.unsplash.com",
]);

function validateProfilePictureUrl(url: string): string | null {
  if (!url) return null;
  if (!url.startsWith("https://")) return "URL must start with https://";
  if (url.length > 512) return "URL must be 512 characters or fewer";
  if (!/\.(jpg|jpeg|png|gif|webp)(\?.*)?$/i.test(url)) return "URL must end in .jpg, .jpeg, .png, .gif or .webp";
  try {
    const { hostname } = new URL(url);
    if (!ALLOWED_PIC_HOSTS.has(hostname)) return `Host "${hostname}" is not allowed. Use imgur, Discord CDN, GitHub, Reddit, Twitter or Unsplash.`;
  } catch {
    return "Invalid URL";
  }
  return null;
}

// ── Timezone list ───────────────────────────────────────────────────────────
function getAllTimezones(): string[] {
  try {
    // Modern browsers support Intl.supportedValuesOf
    return (Intl as unknown as { supportedValuesOf: (key: string) => string[] }).supportedValuesOf("timeZone");
  } catch {
    // Fallback: common zones if API not available
    return [
      "UTC","Europe/London","Europe/Paris","Europe/Berlin","Europe/Amsterdam",
      "America/New_York","America/Chicago","America/Denver","America/Los_Angeles",
      "America/Toronto","America/Vancouver","America/Sao_Paulo",
      "Asia/Tokyo","Asia/Seoul","Asia/Shanghai","Asia/Singapore","Asia/Kolkata",
      "Australia/Sydney","Australia/Melbourne","Pacific/Auckland",
      "Africa/Johannesburg","America/Mexico_City",
    ];
  }
}

type AccountSettings = {
  displayName: string;
  osrsUsername: string;
  timezone: string;
  profilePictureUrl: string;
  twoFactorEnabled: boolean;
  liveProfileOnly: boolean;
  liveTwoFactorOnly: boolean;
  discordVerified: boolean;
  discordVerifiedAt: number;
  memberSinceTs: number;
  /** Opt-in: list the display name on the public Members page and footer. Off unless the user switches it on. */
  showInMembers: boolean;
};

const ACCOUNT_SETTINGS_STORAGE_KEY = "ryurex_account_settings_v1";

type ThemePalette = {
  bg: string;
  panel: string;
  panel2: string;
  hoverBg: string;
  dashboardBg: string;
  navBg: string;
  chartBg: string;
  chartGrid: string;
  chartAxis: string;
  input: string;
  text: string;
  accent: string;
  border: string;
  brand: string;
  muted: string;
  ok: string;
  warn: string;
  bad: string;
  gold: string;
  radius: string;
  /** Optional: page footer background / footer cards. Unset = derived from the chart surface. */
  footerBg?: string;
  footerCard?: string;
};

type ThemePalettes = {
  day: ThemePalette;
  night: ThemePalette;
  custom: ThemePalette;
  dracula: ThemePalette;
  solarized: ThemePalette;
  osrsGold: ThemePalette;
  midnightBlue: ThemePalette;
  fourTwenty: ThemePalette;
  christmas: ThemePalette;
};

const DEFAULT_THEME_PALETTES: ThemePalettes = {
  day: {
    bg: "#f4f7ff",
    panel: "#ffffff",
    panel2: "#e7eefc",
    hoverBg: "#e7eefc",
    dashboardBg: "#eef4ff",
    navBg: "#f5f9ff",
    chartBg: "#f5f8ff",
    chartGrid: "#c5d2eb",
    chartAxis: "#4f6488",
    input: "#f5f8ff",
    text: "#1a2438",
    accent: "#2f78ff",
    border: "#c8d4ef",
    brand: "#2f78ff",
    muted: "#5e6f8f",
    ok: "#2aa06f",
    warn: "#b87900",
    bad: "#d35163",
    gold: "#d39f00",
    radius: "0.75rem",
  },
  night: {
    bg: "#0f1115",
    panel: "#171a21",
    panel2: "#1d2230",
    hoverBg: "#1d2230",
    dashboardBg: "#131721",
    navBg: "#0f1115",
    chartBg: "#0f1523",
    chartGrid: "#26324a",
    chartAxis: "#9fb1d6",
    input: "#111726",
    text: "#e6ecff",
    accent: "#4da3ff",
    border: "#2a3244",
    brand: "#4da3ff",
    muted: "#9aa7c2",
    ok: "#26c281",
    warn: "#ffb020",
    bad: "#f26d7d",
    gold: "#f7c948",
    radius: "0.75rem",
  },
  custom: {
    bg: "#0f1115",
    panel: "#171a21",
    panel2: "#1d2230",
    hoverBg: "#1d2230",
    dashboardBg: "#131721",
    navBg: "#0f1115",
    chartBg: "#0f1523",
    chartGrid: "#26324a",
    chartAxis: "#9fb1d6",
    input: "#111726",
    text: "#e6ecff",
    accent: "#4da3ff",
    border: "#2a3244",
    brand: "#4da3ff",
    muted: "#9aa7c2",
    ok: "#26c281",
    warn: "#ffb020",
    bad: "#f26d7d",
    gold: "#f7c948",
    radius: "0.75rem",
  },
  dracula: {
    bg: "#282a36",
    panel: "#323443",
    panel2: "#3a3d52",
    hoverBg: "#3a3d52",
    dashboardBg: "#21222c",
    navBg: "#21222c",
    chartBg: "#1e1f2b",
    chartGrid: "#44475a",
    chartAxis: "#bd93f9",
    input: "#21222c",
    text: "#f8f8f2",
    accent: "#ff79c6",
    border: "#44475a",
    brand: "#bd93f9",
    muted: "#6272a4",
    ok: "#50fa7b",
    warn: "#f1fa8c",
    bad: "#ff5555",
    gold: "#ffb86c",
    radius: "0.75rem",
  },
  solarized: {
    bg: "#002b36",
    panel: "#073642",
    panel2: "#0d4451",
    hoverBg: "#0d4451",
    dashboardBg: "#001f27",
    navBg: "#002b36",
    chartBg: "#001f27",
    chartGrid: "#13505c",
    chartAxis: "#93a1a1",
    input: "#073642",
    text: "#fdf6e3",
    accent: "#268bd2",
    border: "#13505c",
    brand: "#2aa198",
    muted: "#657b83",
    ok: "#859900",
    warn: "#b58900",
    bad: "#dc322f",
    gold: "#cb4b16",
    radius: "0.75rem",
  },
  osrsGold: {
    bg: "#0e0a04",
    panel: "#1a1408",
    panel2: "#241c0c",
    hoverBg: "#241c0c",
    dashboardBg: "#0b0803",
    navBg: "#0e0a04",
    chartBg: "#0b0803",
    chartGrid: "#3a2e10",
    chartAxis: "#c8a84b",
    input: "#1a1408",
    text: "#f0d080",
    accent: "#c8a84b",
    border: "#3a2e10",
    brand: "#c8a84b",
    muted: "#7a6530",
    ok: "#5a9e3a",
    warn: "#d4a017",
    bad: "#b03030",
    gold: "#c8a84b",
    radius: "0.5rem",
  },
  midnightBlue: {
    bg: "#0d1b2a",
    panel: "#132234",
    panel2: "#1b2e44",
    hoverBg: "#1b2e44",
    dashboardBg: "#091420",
    navBg: "#0d1b2a",
    chartBg: "#091420",
    chartGrid: "#1e3550",
    chartAxis: "#90caf9",
    input: "#132234",
    text: "#e8f4ff",
    accent: "#00b4d8",
    border: "#1e3550",
    brand: "#00b4d8",
    muted: "#5b7fa6",
    ok: "#00e5a0",
    warn: "#ffd166",
    bad: "#ef476f",
    gold: "#ffd166",
    radius: "0.75rem",
  },
  fourTwenty: {
    bg: "#0a1f0a",
    panel: "#0f2a0f",
    panel2: "#153515",
    hoverBg: "#153515",
    dashboardBg: "#061406",
    navBg: "#0a1f0a",
    chartBg: "#061406",
    chartGrid: "#1a3d1a",
    chartAxis: "#39ff14",
    input: "#0f2a0f",
    text: "#ccffcc",
    accent: "#39ff14",
    border: "#1a3d1a",
    brand: "#39ff14",
    muted: "#3d7a3d",
    ok: "#7fff00",
    warn: "#aaff00",
    bad: "#ff4500",
    gold: "#adff2f",
    radius: "0.75rem",
  },
  christmas: CHRISTMAS_PALETTE,
};

const ALL_THEME_KEYS: ReadonlyArray<keyof ThemePalettes> = ["day", "night", "custom", "dracula", "solarized", "osrsGold", "midnightBlue", "fourTwenty", "christmas"];

function isThemeKey(value: unknown): value is keyof ThemePalettes {
  return typeof value === "string" && ALL_THEME_KEYS.includes(value as keyof ThemePalettes);
}

function mergeThemePalettes(parsed?: Partial<ThemePalettes> | null): ThemePalettes {
  return {
    day: { ...DEFAULT_THEME_PALETTES.day, ...(parsed?.day || {}) },
    night: { ...DEFAULT_THEME_PALETTES.night, ...(parsed?.night || {}) },
    custom: { ...DEFAULT_THEME_PALETTES.custom, ...(parsed?.custom || {}) },
    dracula: { ...DEFAULT_THEME_PALETTES.dracula, ...(parsed?.dracula || {}) },
    solarized: { ...DEFAULT_THEME_PALETTES.solarized, ...(parsed?.solarized || {}) },
    osrsGold: { ...DEFAULT_THEME_PALETTES.osrsGold, ...(parsed?.osrsGold || {}) },
    midnightBlue: { ...DEFAULT_THEME_PALETTES.midnightBlue, ...(parsed?.midnightBlue || {}) },
    fourTwenty: { ...DEFAULT_THEME_PALETTES.fourTwenty, ...(parsed?.fourTwenty || {}) },
    christmas: { ...DEFAULT_THEME_PALETTES.christmas, ...(parsed?.christmas || {}) },
  };
}

function getDefaultAccountSettings(): AccountSettings {
  return {
    displayName: "",
    osrsUsername: "",
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
    profilePictureUrl: "",
    twoFactorEnabled: false,
    liveProfileOnly: true,
    liveTwoFactorOnly: true,
    discordVerified: false,
    discordVerifiedAt: 0,
    memberSinceTs: 0,
    showInMembers: false,
  };
}

function loadStoredAccountSettings(): AccountSettings {
  if (typeof window === "undefined") {
    return getDefaultAccountSettings();
  }
  try {
    const raw = window.localStorage.getItem(ACCOUNT_SETTINGS_STORAGE_KEY);
    if (!raw) return getDefaultAccountSettings();
    const parsed = JSON.parse(raw) as Partial<AccountSettings>;
    return {
      ...getDefaultAccountSettings(),
      ...parsed,
    };
  } catch {
    return getDefaultAccountSettings();
  }
}

function loadStoredThemeSettings(): { mode: keyof ThemePalettes; palettes: ThemePalettes } {
  if (typeof window === "undefined") {
    return { mode: "night", palettes: mergeThemePalettes() };
  }
  let palettes = mergeThemePalettes();
  try {
    const savedPalettes = window.localStorage.getItem("ryurex-theme-palettes");
    if (savedPalettes) {
      palettes = mergeThemePalettes(JSON.parse(savedPalettes) as Partial<ThemePalettes>);
    }
  } catch {
    palettes = mergeThemePalettes();
  }
  const savedMode = window.localStorage.getItem("ryurex-theme-mode");
  return {
    mode: isThemeKey(savedMode) ? savedMode : defaultThemeMode(),
    palettes,
  };
}

/**
 * The theme to store in the synced profile. The seasonal default is not a choice: syncing it would leave the profile on
 * Christmas after the holidays, so it counts as Night, the usual default.
 */
function themeModeForSync(mode: keyof ThemePalettes): keyof ThemePalettes {
  return mode === "christmas" && window.localStorage.getItem("ryurex-theme-mode") === null ? "night" : mode;
}

function applyThemeToDocument(next: keyof ThemePalettes, allPalettes: ThemePalettes) {
  if (typeof document === "undefined") {
    return;
  }
  const root = document.documentElement;
  const palette = allPalettes[next];
  root.style.removeProperty("--bg");
  root.style.removeProperty("--panel");
  root.style.removeProperty("--text");
  root.style.removeProperty("--accent");
  root.style.removeProperty("--border");

  root.dataset.theme = next;
  root.style.setProperty("--bg", palette.bg);
  root.style.setProperty("--panel", palette.panel);
  root.style.setProperty("--panel-2", palette.panel2);
  root.style.setProperty("--hover-bg", palette.hoverBg);
  root.style.setProperty("--dashboard-bg", palette.dashboardBg);
  root.style.setProperty("--nav-bg", palette.navBg);
  root.style.setProperty("--chart-bg", palette.chartBg);
  root.style.setProperty("--chart-grid", palette.chartGrid);
  root.style.setProperty("--chart-axis", palette.chartAxis);
  root.style.setProperty("--input", palette.input);
  root.style.setProperty("--text", palette.text);
  root.style.setProperty("--accent", palette.accent);
  root.style.setProperty("--border", palette.border);
  root.style.setProperty("--brand", palette.brand);
  root.style.setProperty("--muted", palette.muted);
  root.style.setProperty("--ok", palette.ok);
  root.style.setProperty("--warn", palette.warn);
  root.style.setProperty("--bad", palette.bad);
  root.style.setProperty("--gold", palette.gold);
  root.style.setProperty("--radius", palette.radius);
  if (palette.footerBg) root.style.setProperty("--footer-bg", palette.footerBg);
  else root.style.removeProperty("--footer-bg");
  if (palette.footerCard) {
    root.style.setProperty("--footer-card-bg", palette.footerCard);
    root.style.setProperty("--footer-strip-bg", palette.footerCard);
  } else {
    root.style.removeProperty("--footer-card-bg");
    root.style.removeProperty("--footer-strip-bg");
  }
  root.style.setProperty("--background", palette.bg);
  root.style.setProperty("--foreground", palette.text);
  root.style.setProperty("--bg-grad", `radial-gradient(circle at 20% -10%, ${palette.panel}, ${palette.bg} 45%)`);

}

const THEME_COLOR_FIELDS_FLAT: Array<{ key: Exclude<keyof ThemePalette, "radius">; label: string }> = [
  { key: "footerBg", label: "Footer BG" },
  { key: "footerCard", label: "Footer Cards" },
  { key: "bg", label: "Background" },
  { key: "panel", label: "Panel" },
  { key: "panel2", label: "Panel 2" },
  { key: "hoverBg", label: "Hover BG" },
  { key: "dashboardBg", label: "Dashboard BG" },
  { key: "navBg", label: "Navbar BG" },
  { key: "chartBg", label: "Chart BG" },
  { key: "chartGrid", label: "Chart Grid" },
  { key: "chartAxis", label: "Chart Axis" },
  { key: "input", label: "Input BG" },
  { key: "text", label: "Text" },
  { key: "accent", label: "Accent" },
  { key: "border", label: "Border" },
  { key: "brand", label: "Brand" },
  { key: "muted", label: "Muted" },
  { key: "ok", label: "Success" },
  { key: "warn", label: "Warning" },
  { key: "bad", label: "Danger" },
  { key: "gold", label: "Gold" },
];

type ThemeColorKey = Exclude<keyof ThemePalette, "radius">;
const _byKey = (keys: ThemeColorKey[]) => keys.map((k) => THEME_COLOR_FIELDS_FLAT.find((f) => f.key === k)!);
const THEME_COLOR_GROUPS: Array<{ title: string; fields: Array<{ key: ThemeColorKey; label: string }> }> = [
  { title: "Backgrounds", fields: _byKey(["bg", "panel", "panel2", "hoverBg", "dashboardBg", "navBg", "input"]) },
  { title: "Text and accents", fields: _byKey(["text", "muted", "accent", "brand", "border", "gold"]) },
  { title: "Status", fields: _byKey(["ok", "warn", "bad"]) },
  { title: "Charts", fields: _byKey(["chartBg", "chartGrid", "chartAxis"]) },
  { title: "Footer", fields: _byKey(["footerBg", "footerCard"]) },
];
const THEME_PRESET_OPTIONS: Array<{ key: keyof ThemePalettes; label: string }> = [
  { key: "day", label: "Day" },
  { key: "night", label: "Night" },
  { key: "dracula", label: "Dracula" },
  { key: "solarized", label: "Solarized" },
  { key: "osrsGold", label: "OSRS Gold" },
  { key: "midnightBlue", label: "Midnight" },
  { key: "fourTwenty", label: "420 Mode" },
  { key: "christmas", label: "Christmas" },
  { key: "custom", label: "Custom" },
];
const THEME_COLOURS_OPEN_KEY = "ryurex-theme-colours-open";

function parseRadiusRem(value: string): number {
  const numeric = Number.parseFloat(value);
  return Number.isFinite(numeric) ? numeric : 0.75;
}

const PAGE_WIDTH_DEFAULT = 1800;
const PAGE_WIDTH_MIN = 1100;
const PAGE_WIDTH_MAX = 2600;
const PAGE_WIDTH_STORAGE_KEY = "ryurex_page_maxw";
// Table column width (html[data-col-width], see globals.css). "auto" scales with the device.
const COL_WIDTH_STORAGE_KEY = "ryurex_col_width";
const COL_WIDTH_OPTIONS = [
  { value: "auto", label: "Auto" },
  { value: "compact", label: "Compact" },
  { value: "normal", label: "Normal" },
  { value: "wide", label: "Wide" },
] as const;
type ColWidth = (typeof COL_WIDTH_OPTIONS)[number]["value"];
function applyColWidthToDocument(value: ColWidth) {
  if (typeof document === "undefined") return;
  document.documentElement.setAttribute("data-col-width", value);
}
const AUTO_SYNC_STORAGE_KEY = "ryurex_auto_sync";
const LAST_SYNC_STORAGE_KEY = "ryurex_last_sync_at";
/** Set when the user presses Disconnect, so the key from the desktop app is not silently re-attached. */
const MANUAL_DISCONNECT_KEY = "ryurex_vps_manual_disconnect";
const AUTO_SYNC_MINUTES = [5, 10, 15, 30, 60] as const;

function maskApiKey(key: string): string {
  const clean = key.trim();
  if (!clean) return "";
  return clean.length > 8 ? `****${clean.slice(-4)}` : "****";
}

/** The GUI stores a bare Discord id as the display name (`discord_4195...`); show a readable label instead. */
function friendlyAuthName(name: string): string {
  const clean = name.trim();
  return /^discord_\d{6,}$/.test(clean) ? "Discord account" : clean;
}

function readStorage(key: string): string {
  try {
    return window.localStorage.getItem(key) ?? "";
  } catch {
    return "";
  }
}

function writeStorage(key: string, value: string | null) {
  try {
    if (value === null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, value);
  } catch {
    // Storage unavailable (private mode): the preference just does not persist.
  }
}

function clampPageWidth(value: number): number {
  if (!Number.isFinite(value)) return PAGE_WIDTH_DEFAULT;
  return Math.min(PAGE_WIDTH_MAX, Math.max(PAGE_WIDTH_MIN, Math.round(value)));
}

function applyPageWidthToDocument(px: number) {
  document.documentElement.style.setProperty("--page-maxw", `${clampPageWidth(px)}px`);
}

function StatusPill({ label, ok, muted }: { label: string; ok: boolean; muted?: boolean }) {
  return (
    <button
      type="button"
      className={cn(
        "inline-flex h-6 w-full items-center justify-center gap-1 rounded-full border px-2 text-[11px] whitespace-nowrap",
        ok ? "border-ok/40 bg-ok/10 text-ok" : muted ? "border-border bg-panel text-muted" : "border-bad/40 bg-bad/10 text-bad",
      )}
    >
      {ok ? <Wifi size={12} /> : <WifiOff size={12} />}
      <span>{label}</span>
    </button>
  );
}

export function Navbar() {
  const isLiveRuntimeSite = isLiveSite();
  // Paper trading and Market Intel are not offered on the public site; it runs locally (dashboard, GUI).
  const guiGroups = GUI_GROUPS.map((group) => ({
    ...group,
    links: group.links.filter((link) => !(isLiveRuntimeSite && link.href === "/market-intel")),
  })).filter((group) => group.links.length > 0);
  const [collapsedGuiGroups, setCollapsedGuiGroups] = useState<Record<string, boolean>>({});
  const pathname = usePathname();
  const { push } = useRouter();
  const queryClient = useQueryClient();
  const initialThemeSettings = useMemo(() => loadStoredThemeSettings(), []);
  // Single open-panel state — opening any panel auto-closes all others
  const [openPanel, setOpenPanel] = useState<"theme" | "account" | "vps" | null>(null);
  // Page width preference (px). Drives the --page-maxw CSS var consumed by
  // Shell's <main>; persisted per browser in localStorage.
  const [pageWidth, setPageWidth] = useState(PAGE_WIDTH_DEFAULT);
  const [colWidth, setColWidth] = useState<ColWidth>("auto");
  const [statusMenuOpen, setStatusMenuOpen] = useState(false);
  const [settingsMenuOpen, setSettingsMenuOpen] = useState(false);
  const [guiMenuOpen, setGuiMenuOpen] = useState(false);
  const guiMenuRef = useRef<HTMLDivElement | null>(null);
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [authError, setAuthError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  // Tracks whether a valid API key is stored in localStorage on the live site.
  // headAuthPresence is never fetched on live (enabled: !isLiveRuntimeSite), so
  // we need local state to drive remoteConfigured/remoteConnected there.
  // localStorage-derived; must start at the SSR-equivalent default (false / "")
  // and be populated after mount, or the first client render diverges from the
  // server HTML (React #418). Loaded in the mount effect below.
  const [liveApiKeyStored, setLiveApiKeyStored] = useState(false);
  const [, setLiveSessionToken] = useState("");
  const [isSyncing, setIsSyncing] = useState(false);
  const [syncResults, setSyncResults] = useState<Record<string, "ok" | "fail" | "skip"> | null>(null);
  const [syncDetails, setSyncDetails] = useState<Record<string, string>>({});
  const [autoSync, setAutoSync] = useState<{ enabled: boolean; minutes: number }>({ enabled: true, minutes: 10 });
  const [lastSyncAt, setLastSyncAt] = useState(0);
  // Only the last characters of the stored key, for display; the key itself never goes into render output.
  const [liveApiKeyMask, setLiveApiKeyMask] = useState("");
  const [themeMode, setThemeModeState] = useState<keyof ThemePalettes>(initialThemeSettings.mode);
  const [themePalettes, setThemePalettes] = useState<ThemePalettes>(initialThemeSettings.palettes);
  const themePalettesRef = useRef(themePalettes);
  useEffect(() => {
    themePalettesRef.current = themePalettes;
  }, [themePalettes]);
  const [themeMessage, setThemeMessage] = useState("");
  const [coloursOpen, setColoursOpen] = useState(false);
  useEffect(() => {
    try {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- hydrate from localStorage after mount so the first client render matches the SSR HTML
      if (window.localStorage.getItem(THEME_COLOURS_OPEN_KEY) === "1") setColoursOpen(true);
    } catch {
      // ignore storage errors
    }
  }, []);
  function toggleColoursOpen() {
    const next = !coloursOpen;
    setColoursOpen(next);
    try {
      window.localStorage.setItem(THEME_COLOURS_OPEN_KEY, next ? "1" : "0");
    } catch {
      // ignore storage errors
    }
  }
  const [accountMessage, setAccountMessage] = useState("");
  const [merchantStats, setMerchantStats] = useState({
    totalProfit: 0,
    totalTransactions: 0,
    avgProfit: 0,
  });
  const [profilePicError, setProfilePicError] = useState<string | null>(null);
  // Starts at defaults (matching SSR, which has no localStorage) and is hydrated
  // from localStorage in the mount effect below — see liveApiKeyStored note.
  const [accountSettings, setAccountSettings] = useState<AccountSettings>(getDefaultAccountSettings);
  const [customUrlInput, setCustomUrlInput] = useState("");
  const [customUrlPending, setCustomUrlPending] = useState(false);
  const importThemeRef = useRef<HTMLInputElement | null>(null);
  const { session: userSession, logout: logoutUserSession } = useUserAuth();


  // Convenience aliases for backward-compat with existing logic
  const panelOpen = openPanel === "vps";
  const settingsOpen = openPanel === "theme";
  const accountOpen = openPanel === "account";
  const changeOpenPanel = (next: "theme" | "account" | "vps" | null) => setOpenPanel(next);
  const setPanelOpen = (v: boolean) => changeOpenPanel(v ? "vps" : null);
  const setSettingsOpen = (v: boolean) => changeOpenPanel(v ? "theme" : null);
  const setAccountOpen = (v: boolean) => changeOpenPanel(v ? "account" : null);

  const { data: headAuthState } = useQuery({
    queryKey: HEAD_AUTH_STATE_QUERY_KEY,
    queryFn: getHeadAuthState,
    enabled: !isLiveRuntimeSite,
    retry: 1,
    refetchInterval: 60_000,
  });
  const { data: headAuthPresence, isError: headAuthError } = useQuery({
    queryKey: HEAD_AUTH_PRESENCE_QUERY_KEY,
    queryFn: getHeadAuthPresence,
    enabled: !isLiveRuntimeSite,
    retry: 1,
    refetchInterval: 30_000,
  });
  // "A VPS API key is stored": the local head knows it on the desktop dashboard; on the live site it sits in this
  // browser. The synced-profile effects below key off this, not off the head's presence (never fetched on live).
  const hasRemoteKey = isLiveRuntimeSite ? liveApiKeyStored : Boolean(headAuthPresence?.remote.has_api_key);

  useEffect(() => {
    if (!guiMenuOpen) return;
    function handleOutside(e: MouseEvent) {
      if (guiMenuRef.current && !guiMenuRef.current.contains(e.target as Node)) {
        setGuiMenuOpen(false);
      }
    }
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, [guiMenuOpen]);

  useEffect(() => {
    applyThemeToDocument(themeMode, themePalettes);
  }, [themeMode, themePalettes]);

  // Restore the user's page-width preference on mount.
  useEffect(() => {
    try {
      const stored = Number.parseInt(window.localStorage.getItem(PAGE_WIDTH_STORAGE_KEY) ?? "", 10);
      if (Number.isFinite(stored)) {
        const clamped = clampPageWidth(stored);
        // eslint-disable-next-line react-hooks/set-state-in-effect -- hydrate from localStorage after mount so the first client render matches the SSR HTML
        setPageWidth(clamped);
        applyPageWidthToDocument(clamped);
      }
    } catch {
      // localStorage unavailable (private mode etc.) — keep the CSS default.
    }
    try {
      const storedCol = window.localStorage.getItem(COL_WIDTH_STORAGE_KEY) as ColWidth | null;
      if (storedCol && COL_WIDTH_OPTIONS.some((o) => o.value === storedCol)) {
        setColWidth(storedCol);
        applyColWidthToDocument(storedCol);
      }
    } catch {
      // keep Auto
    }
  }, []);

  function handleColWidthChange(next: ColWidth) {
    setColWidth(next);
    applyColWidthToDocument(next);
    try {
      window.localStorage.setItem(COL_WIDTH_STORAGE_KEY, next);
    } catch {
      // Non-fatal: preference just won't persist.
    }
  }

  // Hydrate localStorage-derived state after mount so the first client render
  // matches the SSR HTML (prevents React #418). The useState initializers above
  // deliberately start at the same defaults the server renders.
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- hydrate from localStorage after mount (see comment above)
    setAccountSettings(loadStoredAccountSettings());
    if (isLiveRuntimeSite) {
      const storedKey = getStoredApiKey();
      setLiveApiKeyStored(Boolean(storedKey));
      setLiveApiKeyMask(maskApiKey(storedKey ?? ""));
      setLiveSessionToken(getStoredSessionToken() ?? "");
    }
    try {
      const raw = readStorage(AUTO_SYNC_STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as { enabled?: unknown; minutes?: unknown };
        const minutes = Number(parsed.minutes);
        setAutoSync({
          enabled: parsed.enabled !== false,
          minutes: (AUTO_SYNC_MINUTES as readonly number[]).includes(minutes) ? minutes : 10,
        });
      }
      setLastSyncAt(Number(readStorage(LAST_SYNC_STORAGE_KEY)) || 0);
    } catch {
      // Corrupt preference: keep the defaults.
    }
  }, [isLiveRuntimeSite]);

  const tickerSpeed = useTickerSpeed();

  function handlePageWidthChange(next: number) {
    const clamped = clampPageWidth(next);
    setPageWidth(clamped);
    applyPageWidthToDocument(clamped);
    try {
      window.localStorage.setItem(PAGE_WIDTH_STORAGE_KEY, String(clamped));
    } catch {
      // Non-fatal: preference just won't persist.
    }
  }

  useEffect(() => {
    let cancelled = false;

    async function loadSyncedAccountSettings() {
      if (!hasRemoteKey) {
        return;
      }
      try {
        const payload = await getSyncedWebConfigFromVps();
        if (cancelled) {
          return;
        }
        const synced = (payload.account_settings || {}) as Partial<AccountSettings>;
        if (!synced || typeof synced !== "object") {
          return;
        }
        setAccountSettings((current) => {
          const next = {
            ...current,
            ...synced,
          };
          if (typeof window !== "undefined") {
            window.localStorage.setItem(ACCOUNT_SETTINGS_STORAGE_KEY, JSON.stringify(next));
          }
          return next;
        });
        // Restore the theme from the synced profile only on a device that has no theme of its own yet. Otherwise the
        // profile overwrote the theme picked on this device on every load (and on every colour edit).
        const syncedTheme = payload.theme_settings as Record<string, unknown> | undefined;
        const hasLocalTheme = typeof window !== "undefined" && window.localStorage.getItem("ryurex-theme-mode") !== null;
        if (syncedTheme && typeof syncedTheme === "object" && !hasLocalTheme) {
          const syncedMode = isThemeKey(syncedTheme.mode) ? syncedTheme.mode : undefined;
          const syncedPalettesRaw = syncedTheme.palettes;
          const nextPalettes = syncedPalettesRaw && typeof syncedPalettesRaw === "object"
            ? mergeThemePalettes(syncedPalettesRaw as Partial<ThemePalettes>)
            : themePalettesRef.current;
          if (syncedMode) {
            applyTheme(syncedMode, nextPalettes);
          } else if (syncedPalettesRaw && typeof syncedPalettesRaw === "object") {
            setThemePalettes(nextPalettes);
            if (typeof window !== "undefined") {
              window.localStorage.setItem("ryurex-theme-palettes", JSON.stringify(nextPalettes));
            }
          }
        }
      } catch {
        // Keep local fallback state if synced profile is unavailable.
      }
    }

    void loadSyncedAccountSettings();
    return () => {
      cancelled = true;
    };
  }, [hasRemoteKey]);

  useEffect(() => {
    if (!accountOpen) {
      return;
    }
    let cancelled = false;
    async function loadAccountData() {
      try {
        const none = {} as Record<string, unknown>;
        const [tracker, pnl, syncedProfile] = await Promise.all([
          getFlipTracker({ status: "all", limit: 5000 }).catch(() => none),
          getPnlSummary().catch(() => none),
          hasRemoteKey ? getSyncedWebConfigFromVps().catch(() => none) : Promise.resolve(none),
        ]);
        if (cancelled) {
          return;
        }
        const rows = Array.isArray(tracker.rows)
          ? tracker.rows.filter((row): row is Record<string, unknown> => Boolean(row && typeof row === "object"))
          : [];
        const pnlSummary = (pnl.summary || {}) as Record<string, unknown>;
        const allSummary = (pnlSummary.all || {}) as Record<string, unknown>;
        const totalProfit = Number(allSummary.profit_gp || rows.reduce((sum, row) => sum + Number(row.est_profit || 0), 0));
        const totalTransactions = Number(allSummary.count || rows.length || 0);
        const avgProfit = totalTransactions > 0 ? Math.round(totalProfit / totalTransactions) : 0;
        setMerchantStats({ totalProfit, totalTransactions, avgProfit });

        const earliestTs = rows
          .map((row) => Number(row.ts || 0))
          .filter((value) => value > 0)
          .sort((a, b) => a - b)[0] || 0;
        setAccountSettings((current) => {
          const synced = (syncedProfile.account_settings || {}) as Partial<AccountSettings>;
          const next = {
            ...current,
            ...synced,
            memberSinceTs: Number(synced.memberSinceTs || current.memberSinceTs || earliestTs || 0),
          };
          if (typeof window !== "undefined") {
            window.localStorage.setItem(ACCOUNT_SETTINGS_STORAGE_KEY, JSON.stringify(next));
          }
          return next;
        });
      } catch {
        if (!cancelled) {
          setAccountMessage("Failed loading tracking statistics. Try again.");
        }
      }
    }
    void loadAccountData();
    return () => {
      cancelled = true;
    };
  }, [accountOpen, hasRemoteKey]);

  async function saveAccountSettings() {
    if (typeof window !== "undefined") {
      window.localStorage.setItem(ACCOUNT_SETTINGS_STORAGE_KEY, JSON.stringify(accountSettings));
    }
    if (!hasRemoteKey) {
      setAccountMessage("Account settings saved locally. VPS connection is required for profile sync.");
      return;
    }
    try {
      await pushSyncedWebConfig({
        account_settings: accountSettings as unknown as Record<string, unknown>,
      });
      setAccountMessage("Account settings saved to your synced web profile.");
    } catch {
      setAccountMessage("Account settings saved locally, but synced profile save failed.");
    }
  }

  async function verifyLiveSession() {
    setIsSubmitting(true);
    try {
      const identity = await getHeadSessionIdentity();
      if (!identity) {
        setAccountMessage("Not signed in. Connect your API key first.");
        return;
      }
      const nowTs = Math.floor(Date.now() / 1000);
      setAccountSettings((current) => {
        const next = { ...current, discordVerified: true, discordVerifiedAt: nowTs };
        if (typeof window !== "undefined") {
          window.localStorage.setItem(ACCOUNT_SETTINGS_STORAGE_KEY, JSON.stringify(next));
        }
        return next;
      });
      const who = identity.display_name || (identity.is_operator ? "operator" : "your account");
      setAccountMessage(`API key verified as ${who}.`);
    } catch {
      setAccountMessage("Could not verify the API key against the VPS. Reconnect it and try again.");
    } finally {
      setIsSubmitting(false);
    }
  }

  async function verifySession() {
    if (isLiveRuntimeSite) {
      await verifyLiveSession();
      return;
    }
    setIsSubmitting(true);
    try {
      const nextState = await unlockHeadAuth({});
      await refreshHeadAuthQueries();
      if (!nextState?.local?.unlocked) {
        setAccountMessage("No valid local session found. Log in with your API key (desktop app or this menu), then verify again.");
        return;
      }
      const nowTs = Math.floor(Date.now() / 1000);
      const displayName = friendlyAuthName(String(nextState.local.display_name || ""));
      setAccountSettings((current) => {
        const next = {
          ...current,
          discordVerified: true,
          discordVerifiedAt: nowTs,
        };
        if (typeof window !== "undefined") {
          window.localStorage.setItem(ACCOUNT_SETTINGS_STORAGE_KEY, JSON.stringify(next));
        }
        return next;
      });
      setAccountMessage(displayName ? `Session verified as ${displayName}.` : "Session verified.");
    } catch {
      setAccountMessage("Verification failed. Make sure the local head service is running and you are logged in with your API key.");
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleBaseUrlChoice(choice: HeadBaseUrlChoice, url = "") {
    setAuthError("");
    if (choice === "custom" && !url.trim()) {
      // Wait for the user to type a URL and press Apply; nothing to save yet.
      setCustomUrlPending(true);
      return;
    }
    try {
      await setHeadAuthBaseUrlChoice(choice, url.trim());
      setCustomUrlPending(false);
      if (choice === "vps" && remoteConfigured) {
        await validateHeadAuthRemote();
      }
      await refreshHeadAuthQueries();
    } catch (error) {
      setAuthError(error instanceof Error && error.message ? `Could not change the API base URL: ${error.message}` : "Could not change the API base URL.");
    }
  }

  /** Store the key on the head, check it against the VPS and say why when that fails. Throws only on connect errors. */
  async function connectLocalRemote(apiKey: string, fromGui = false): Promise<string> {
    writeStorage(MANUAL_DISCONNECT_KEY, null);
    await connectHeadAuthRemote(apiKey, { fromGui });
    let failure = "";
    try {
      const checked = await validateHeadAuthRemote();
      if (!checked?.remote?.remote_connected) {
        failure = String(checked?.remote?.last_failure_reason || "").trim() || "The VPS did not confirm the key.";
      }
    } catch {
      failure = "The VPS could not be reached.";
    }
    await refreshHeadAuthQueries();
    return failure;
  }

  async function handleApiKeyLogin(e: React.FormEvent) {
    e.preventDefault();
    const clean = apiKeyInput.trim();
    if (!clean) return;
    if (isLiveRuntimeSite) {
      setIsSubmitting(true);
      setAccountMessage("");
      try {
        setStoredApiKey(clean);
        const authResponse = await fetch("/api/game-updates", {
          headers: {
            Authorization: `Bearer ${clean}`,
          },
          cache: "no-store",
        });
        if (!authResponse.ok) {
          setStoredApiKey("");
          throw new Error("Invalid API key.");
        }
        setLiveApiKeyStored(true);
        setLiveApiKeyMask(maskApiKey(clean));
        const token = await loginWithApiKey(clean);
        setLiveSessionToken(token);
        setApiKeyInput("");
        setAuthError("");
        setAccountMessage("VPS connected successfully.");
      } catch (err: unknown) {
        setAccountMessage(err instanceof Error ? err.message : "Connection failed. Check your API key.");
      } finally {
        setIsSubmitting(false);
      }
      return;
    }
    if (!isLiveRuntimeSite && !localUnlocked) {
      setAccountMessage("Log in to the desktop app with your API key first.");
      return;
    }
    setIsSubmitting(true);
    setAccountMessage("");
    try {
      const failure = await connectLocalRemote(clean);
      setApiKeyInput("");
      setAccountMessage(failure ? `API key saved, but the VPS check failed: ${failure}` : "VPS connected successfully.");
    } catch (err: unknown) {
      setAccountMessage(err instanceof Error ? err.message : "Connection failed. Check your API key.");
    } finally {
      setIsSubmitting(false);
    }
  }

  const localUnlocked = Boolean(headAuthPresence?.local.unlocked);
  // Blocklist (/blocklist) and Trading & Alerts (/favorites) moved to GUI Tools; their operator gate now lives in
  // useOperatorUnlocked.
  const remoteConfigured = isLiveRuntimeSite ? liveApiKeyStored : Boolean(headAuthPresence?.remote.has_api_key);
  const remoteConnected = isLiveRuntimeSite
    ? Boolean(liveApiKeyStored || (headAuthPresence?.remote.remote_connected && headAuthPresence?.remote.has_api_key))
    : Boolean(headAuthPresence?.remote.remote_connected);
  const vpsOnline = remoteConnected;
  const discordOnline = localUnlocked;
  const discordLabel = discordOnline
    ? `Session: ${headAuthPresence?.local.display_name || "Authorized"}`
    : `Session: Offline`;
  const authLabel = useMemo(() => {
    if (remoteConnected) {
      return "VPS Connected";
    }
    if (remoteConfigured) {
      return "VPS key saved - not verified";
    }
    return localUnlocked ? (isLiveRuntimeSite ? "Session Unlocked" : "Desktop app logged in") : "Not connected";
  }, [isLiveRuntimeSite, localUnlocked, remoteConfigured, remoteConnected]);
  const remoteFailureReason = String(headAuthPresence?.remote.last_failure_reason || "").trim();
  const remoteStatusLabel = remoteConnected
    ? "Connected"
    : remoteConfigured
      ? (remoteFailureReason ? `Key saved - ${remoteFailureReason}` : "Key saved - checking...")
      : "Offline";
  const presenceChoice = headAuthPresence?.remote.base_url_choice;
  const baseUrlChoice: HeadBaseUrlChoice = presenceChoice === "local" || presenceChoice === "custom" ? presenceChoice : "vps";
  const savedCustomUrl = String(headAuthPresence?.remote.base_url_custom || "");
  const baseUrlIsLocal = !isLiveRuntimeSite && baseUrlChoice === "local";
  const maskedApiKey = isLiveRuntimeSite ? liveApiKeyMask : String(headAuthPresence?.remote.api_key_masked || "");
  const accountLogoutLabel = remoteConfigured ? "Disconnect VPS" : "Logout";
  const accountButtonName = useMemo(() => {
    const displayName = accountSettings.displayName.trim();
    const osrsUsername = accountSettings.osrsUsername.trim();
    const authUser = friendlyAuthName(String(headAuthState?.local.display_name || headAuthPresence?.local.display_name || ""));
    return displayName || osrsUsername || authUser || "Profile";
  }, [accountSettings.displayName, accountSettings.osrsUsername, headAuthPresence?.local.display_name, headAuthState?.local.display_name]);
  const accountButtonAvatarUrl = accountSettings.profilePictureUrl.trim();
  const accountButtonInitial = accountButtonName.charAt(0).toUpperCase() || "P";

  async function refreshHeadAuthQueries() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: HEAD_AUTH_STATE_QUERY_KEY }),
      queryClient.invalidateQueries({ queryKey: HEAD_AUTH_PRESENCE_QUERY_KEY }),
    ]);
  }

  // Auto-validate VPS on mount if key is stored but remote_connected is false.
  // Also auto-connect from GUI config key if head has no key yet.
  // Only runs locally — /_head/* is blocked at nginx on the live site.
  useEffect(() => {
    if (isLiveRuntimeSite) return;
    async function autoValidateOrConnect() {
      try {
        if (remoteConfigured && !remoteConnected) {
          // Key already stored in head — just ping VPS to update remote_connected
          await validateHeadAuthRemote();
          await refreshHeadAuthQueries();
        } else if (!remoteConfigured) {
          // No key in head yet — check if GUI config has one and auto-connect
          const hint = await getHeadAuthRemoteKeyHint();
          if (hint.has_gui_key && hint.api_connection_enabled) {
            // We can't auto-connect without the raw key (hint never echoes it).
            // Nothing to do here — user must paste key once via Settings.
          }
        }
      } catch {
        // Non-fatal: head may not be running yet
      }
    }
    void autoValidateOrConnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isLiveRuntimeSite, remoteConfigured, remoteConnected]);

  // The local dashboard never connects to the VPS on its own: VPS Settings stays empty until the user presses
  // Connect (owner decision 2026-12-21), even when the desktop app already holds a key.

  // Keep the VPS status honest while the dashboard stays open.
  useEffect(() => {
    if (isLiveRuntimeSite || !remoteConfigured) return undefined;
    const id = window.setInterval(() => {
      void validateHeadAuthRemote().then(() => refreshHeadAuthQueries()).catch(() => {});
    }, 10 * 60_000);
    return () => window.clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isLiveRuntimeSite, remoteConfigured]);

  function applyTheme(next: keyof ThemePalettes, paletteOverride?: ThemePalettes) {
    setThemeModeState(next);
    if (paletteOverride) {
      setThemePalettes(paletteOverride);
    }
    if (typeof window !== "undefined") {
      window.localStorage.setItem("ryurex-theme-mode", next);
      if (paletteOverride) {
        window.localStorage.setItem("ryurex-theme-palettes", JSON.stringify(paletteOverride));
      }
    }
  }

  function saveThemeSettings() {
    if (typeof window !== "undefined") {
      window.localStorage.setItem("ryurex-theme-mode", themeMode);
      window.localStorage.setItem("ryurex-theme-palettes", JSON.stringify(themePalettes));
    }
    // Keep the synced profile in step with this device, otherwise it would later restore an older theme.
    if (headAuthPresence?.remote.has_api_key) {
      void pushSyncedWebConfig({ theme_settings: { mode: themeMode, palettes: themePalettes as unknown as Record<string, unknown> } }).catch(() => {
        // The theme is saved locally either way.
      });
    }
    setThemeMessage("Theme settings saved.");
  }

  function resetThemeSettingsToDefault() {
    applyTheme("night", mergeThemePalettes());
    setThemeMessage("Theme settings reset to default.");
  }

  function exportThemeSettings() {
    if (typeof window === "undefined") {
      return;
    }
    const payload = {
      mode: themeMode,
      palettes: themePalettes,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "ryurex-theme-settings.json";
    anchor.click();
    URL.revokeObjectURL(url);
    setThemeMessage("Theme settings exported.");
  }

  function onImportThemeSettings(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }

    const reader = new FileReader();
    reader.onload = () => {
      try {
        const parsed = JSON.parse(String(reader.result || "{}")) as {
          mode?: keyof ThemePalettes;
          palettes?: Partial<ThemePalettes>;
        };

        const merged: ThemePalettes = {
          day: { ...DEFAULT_THEME_PALETTES.day, ...themePalettes.day, ...(parsed.palettes?.day || {}) },
          night: { ...DEFAULT_THEME_PALETTES.night, ...themePalettes.night, ...(parsed.palettes?.night || {}) },
          custom: { ...DEFAULT_THEME_PALETTES.custom, ...themePalettes.custom, ...(parsed.palettes?.custom || {}) },
          dracula: { ...DEFAULT_THEME_PALETTES.dracula, ...themePalettes.dracula, ...(parsed.palettes?.dracula || {}) },
          solarized: { ...DEFAULT_THEME_PALETTES.solarized, ...themePalettes.solarized, ...(parsed.palettes?.solarized || {}) },
          osrsGold: { ...DEFAULT_THEME_PALETTES.osrsGold, ...themePalettes.osrsGold, ...(parsed.palettes?.osrsGold || {}) },
          midnightBlue: { ...DEFAULT_THEME_PALETTES.midnightBlue, ...themePalettes.midnightBlue, ...(parsed.palettes?.midnightBlue || {}) },
          fourTwenty: { ...DEFAULT_THEME_PALETTES.fourTwenty, ...themePalettes.fourTwenty, ...(parsed.palettes?.fourTwenty || {}) },
          christmas: { ...DEFAULT_THEME_PALETTES.christmas, ...themePalettes.christmas, ...(parsed.palettes?.christmas || {}) },
        };

        const nextMode = parsed.mode === "day" || parsed.mode === "night" || parsed.mode === "custom"
          ? parsed.mode
          : themeMode;

        applyTheme(nextMode, merged);
        setThemeMessage("Theme settings imported.");
      } catch {
        setThemeMessage("Import failed: invalid theme file.");
      }
    };
    reader.readAsText(file);
    event.target.value = "";
  }

  async function performLogin() {
    const clean = apiKeyInput.trim();
    if (!clean) {
      setAuthError("Enter an API key.");
      return;
    }
    if (isLiveRuntimeSite) {
      setIsSubmitting(true);
      try {
        setStoredApiKey(clean);
        const authResponse = await fetch("/api/game-updates", {
          headers: {
            Authorization: `Bearer ${clean}`,
          },
          cache: "no-store",
        });
        if (!authResponse.ok) {
          setStoredApiKey("");
          throw new Error("Invalid API key.");
        }
        setLiveApiKeyStored(true);
        setLiveApiKeyMask(maskApiKey(clean));
        const sessionToken = await loginWithApiKey(clean);
        setLiveSessionToken(sessionToken);
        setAuthError("");
        setApiKeyInput("");
        setPanelOpen(false);
      } catch (error) {
        setAuthError(error instanceof Error ? error.message : "API login failed.");
      } finally {
        setIsSubmitting(false);
      }
      return;
    }
      if (!isLiveRuntimeSite && !localUnlocked) {
      setAuthError("Log in to the desktop app with your API key first.");
      return;
    }
    setIsSubmitting(true);
    try {
      // Validate immediately so remote_connected reflects live VPS reachability
      const failure = await connectLocalRemote(clean);
      setApiKeyInput("");
      setAuthError(failure ? `Key saved, but the VPS check failed: ${failure}` : "");
      if (!failure) setPanelOpen(false);
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : "API login failed.");
    } finally {
      setIsSubmitting(false);
    }
  }

  // ── Master Sync ──────────────────────────────────────────────────────────
  // Syncs everything in one click: account settings, blocklist, tracker, theme.
  // Routes each call to the correct endpoint based on whether we're on the live
  // site (ryurexflipper.bond) or running locally.
  const syncInputRef = useRef<MasterSyncInput>({ live: false, remoteConfigured: false, accountSettings: {}, theme: {} });
  const syncBusyRef = useRef(false);
  useEffect(() => {
    syncInputRef.current = {
      live: isLiveRuntimeSite,
      remoteConfigured,
      target: baseUrlChoice,
      accountSettings: accountSettings as unknown as Record<string, unknown>,
      theme: { mode: themeModeForSync(themeMode), palettes: themePalettes } as unknown as Record<string, unknown>,
    };
  });

  async function performSync(options: { silent: boolean }) {
    if (syncBusyRef.current) return;
    syncBusyRef.current = true;
    if (!options.silent) {
      setIsSyncing(true);
      setSyncResults(null);
    }
    try {
      const outcome = await runMasterSync(syncInputRef.current);
      setSyncResults(outcome.results);
      setSyncDetails(outcome.details);
      if (Object.values(outcome.results).some((result) => result === "ok")) {
        const now = Date.now();
        setLastSyncAt(now);
        writeStorage(LAST_SYNC_STORAGE_KEY, String(now));
      }
    } finally {
      syncBusyRef.current = false;
      if (!options.silent) setIsSyncing(false);
    }
  }

  async function handleMasterSync() {
    await performSync({ silent: false });
  }

  const performSyncRef = useRef(performSync);
  useEffect(() => {
    performSyncRef.current = performSync;
  });

  function updateAutoSync(next: { enabled: boolean; minutes: number }) {
    setAutoSync(next);
    writeStorage(AUTO_SYNC_STORAGE_KEY, JSON.stringify(next));
  }

  // Silent timer: push this desktop client's data to the VPS profile. Local dashboard only; the live site has no
  // desktop data to push, and re-pushing a browser's stale theme there would overwrite another device's.
  const autoSyncActive = !isLiveRuntimeSite && remoteConnected && autoSync.enabled;
  useEffect(() => {
    if (!autoSyncActive) return undefined;
    const first = window.setTimeout(() => void performSyncRef.current({ silent: true }), 4000);
    const id = window.setInterval(() => void performSyncRef.current({ silent: true }), autoSync.minutes * 60_000);
    return () => {
      window.clearTimeout(first);
      window.clearInterval(id);
    };
  }, [autoSyncActive, autoSync.minutes]);

  async function handleLoginSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await performLogin();
  }

  async function handleLogout() {
    setIsSubmitting(true);
    try {
      await logoutUserSession().catch(() => {});
      if (isLiveRuntimeSite) {
        // Revoke the session first: once the key is gone head requests count as anonymous and never resolve.
        await logoutHeadSession();
        setStoredApiKey("");
        setLiveApiKeyStored(false);
        setLiveApiKeyMask("");
        setLiveSessionToken("");
        setApiKeyInput("");
        setAuthError("");
        setAccountMessage("");
        void queryClient.invalidateQueries({ queryKey: ["blocklist"] });
        return;
      }
      if (remoteConfigured) {
        writeStorage(MANUAL_DISCONNECT_KEY, "1");
        await disconnectHeadAuthRemote();
      } else if (localUnlocked) {
        await clearHeadAuth();
      } else {
        setPanelOpen(true);
        return;
      }
      setApiKeyInput("");
      setAuthError("");
      await refreshHeadAuthQueries();
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : "Logout failed.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <nav className="sticky top-0 z-40 border-b border-border backdrop-blur-md" style={{ backgroundColor: "var(--nav-bg)" }}>
      <div className="mx-auto flex min-h-14 w-full max-w-[calc(1600px*var(--container-scale))] items-center gap-2 px-[var(--gutter)] py-2">
        <Link href="/dashboard" className="flex items-center gap-2.5">
          <span className="relative shrink-0">
            <Image
              src={withBasePath("/assets/ryurex_mascot.png")}
              alt="Ryurexflipper"
              width={28}
              height={28}
              className="rounded-md border border-border"
              style={{ width: "auto", height: "auto" }}
            />
            <SantaHat />
          </span>
          <span className="hidden font-extrabold tracking-tight text-rytext sm:block">Ryurexflipper</span>
        </Link>

        <div className="hidden min-w-0 flex-1 items-center gap-1 min-[1160px]:flex">
          {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
            const isActive = pathname === href || pathname.startsWith(`${href}/`);
            return (
              <Link
                key={href}
                href={href}
                aria-current={isActive ? "page" : undefined}
                className={cn(
                  "flex items-center gap-1.5 whitespace-nowrap rounded-lg px-2 py-1.5 text-sm transition-colors min-[1360px]:px-3",
                  isActive
                    ? "border border-border bg-panel2 text-rytext"
                    : "text-muted hover:bg-panel2 hover:text-rytext",
                )}
              >
                <Icon size={14} className="hidden min-[1360px]:block" />
                <span className="hidden min-[1160px]:block">{label}</span>
              </Link>
            );
          })}

          {/* GUI Tools dropdown */}
           <div className="relative" ref={guiMenuRef}>
             <button
               type="button"
               onClick={() => setGuiMenuOpen((o) => !o)}
              className={cn(
                "flex items-center gap-1.5 whitespace-nowrap rounded-lg px-2 py-1.5 text-sm transition-colors min-[1360px]:px-3",
                guiMenuOpen
                  ? "border border-border bg-panel2 text-rytext"
                  : "text-muted hover:bg-panel2 hover:text-rytext",
              )}
            >
              <Layers size={14} className="hidden min-[1360px]:block" />
              <span className="hidden min-[1160px]:block">GUI Tools</span>
              <ChevronDown size={12} className={cn("transition-transform", guiMenuOpen && "rotate-180")} />
            </button>

            {guiMenuOpen ? (
              <div className="absolute left-0 top-[calc(100%+0.4rem)] z-50 w-60 rounded-xl border border-border bg-panel p-1.5 shadow-2xl">
                {guiGroups.map((group) => {
                  const collapsed = !!collapsedGuiGroups[group.id];
                  return (
                    <div key={group.id} role="group" aria-label={group.label}>
                      <button
                        type="button"
                        aria-expanded={!collapsed}
                        onClick={() => setCollapsedGuiGroups((prev) => ({ ...prev, [group.id]: !prev[group.id] }))}
                        className="flex w-full items-center justify-between rounded-lg px-3 py-1 text-[11px] font-semibold uppercase tracking-wide text-muted hover:text-rytext"
                      >
                        {group.label}
                        <ChevronDown size={11} className={cn("transition-transform", collapsed && "-rotate-90")} />
                      </button>
                      {collapsed ? null : group.links.map(({ href, label, Icon }) => {
                        const isActive = pathname === href || pathname.startsWith(`${href}/`);
                        return (
                          <Link
                            key={href}
                            href={href}
                            onClick={() => setGuiMenuOpen(false)}
                            className={cn(
                              "flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm transition-colors",
                              isActive
                                ? "bg-panel2 text-rytext"
                                : "text-muted hover:bg-panel2 hover:text-rytext",
                            )}
                          >
                            <Icon size={13} />
                            {label}
                          </Link>
                        );
                      })}
                    </div>
                  );
                })}
              </div>
            ) : null}
          </div>
        </div>
        <div className="min-w-0 flex-1 min-[1160px]:hidden">
          <label className="sr-only" htmlFor="mobile-main-nav">Navigation</label>
          <select
            id="mobile-main-nav"
            value={pathname.startsWith("/item") ? "/items" : (NAV_ITEMS.find((item) => pathname === item.href || pathname.startsWith(`${item.href}/`))?.href || "/dashboard")}
            onChange={(event) => {
              push(event.target.value);
            }}
            className="h-8 w-full rounded-lg border border-border bg-panel px-2 text-xs text-rytext outline-none"
          >
            {NAV_ITEMS.map((item) => (
              <option key={item.href} value={item.href}>{item.label}</option>
            ))}
            {guiGroups.map((group) => (
              <optgroup key={group.id} label={`GUI Tools - ${group.label}`}>
                {group.links.map((item) => (
                  <option key={item.href} value={item.href}>{item.label}</option>
                ))}
              </optgroup>
            ))}
          </select>
        </div>

        <div className="relative ml-auto flex items-center gap-2">
          <PriceRefreshPill />
          <WorldSwitch />
          {pathname === "/dashboard" ? <SnowToggle /> : null}
          <button
            type="button"
            onClick={() => {
              setStatusMenuOpen((open) => !open);
              setSettingsMenuOpen(false);
            }}
            className="hidden h-6 items-center gap-1 rounded-full border border-border bg-panel px-2 text-[11px] text-muted transition-colors hover:text-rytext sm:inline-flex"
          >
            <Menu size={12} />
            Status
          </button>

          {(localUnlocked || remoteConfigured) ? (
            <button
              type="button"
              onClick={() => {
                setAccountOpen(true);
                setStatusMenuOpen(false);
                setSettingsMenuOpen(false);
              }}
              className="hidden h-6 max-w-[180px] items-center gap-1 rounded-full border border-border bg-panel px-2 text-[11px] text-muted transition-colors hover:text-rytext sm:inline-flex"
              aria-label="Open account settings"
              title={accountButtonName}
            >
              {accountButtonAvatarUrl ? (
                <Image
                  src={accountButtonAvatarUrl}
                  alt={accountButtonName}
                  width={16}
                  height={16}
                  unoptimized
                  className="rounded-full object-cover"
                  style={{ width: "auto", height: "auto" }}
                />
              ) : (
                <span className="inline-flex h-4 w-4 items-center justify-center rounded-full border border-border bg-panel2 text-[9px] font-semibold text-rytext">
                  {accountButtonInitial}
                </span>
              )}
              <span className="truncate min-[1160px]:max-[1535px]:hidden">{accountButtonName}</span>
            </button>
          ) : null}

          <button
            type="button"
            onClick={() => {
              setSettingsMenuOpen((open) => !open);
              setStatusMenuOpen(false);
            }}
            className="hidden h-6 items-center gap-1 rounded-full border border-border bg-panel px-2 text-[11px] text-muted transition-colors hover:text-rytext sm:inline-flex"
          >
            <Settings size={12} />
            Settings
          </button>

          {/* Phones: status, account and settings collapse into one menu button. */}
          <button
            type="button"
            onClick={() => {
              setSettingsMenuOpen((open) => !open);
              setStatusMenuOpen(false);
            }}
            className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-border bg-panel text-muted transition-colors hover:text-rytext sm:hidden"
            aria-label="Menu"
            aria-expanded={settingsMenuOpen}
          >
            <Menu size={16} />
          </button>

            {statusMenuOpen ? (
              <div className="absolute right-0 top-[calc(100%+0.5rem)] z-50 flex w-[min(92vw,320px)] flex-col items-center gap-2 rounded-2xl border border-border bg-panel p-3 shadow-2xl">
                <StatusPill label="VPS" ok={vpsOnline} muted={headAuthError} />
                {userSession
                  ? <StatusPill label={userSession.display_name ? `Signed in: ${userSession.display_name}` : "Signed in"} ok={true} />
                  : <StatusPill label={discordLabel} ok={discordOnline} muted={!discordOnline} />
                }
              </div>
            ) : null}

          {settingsMenuOpen ? (
            <div className="absolute right-0 top-[calc(100%+0.5rem)] z-50 flex w-[min(92vw,320px)] flex-col items-center gap-2 rounded-2xl border border-border bg-panel p-3 shadow-2xl">
              <div className="flex w-full flex-col items-center gap-2 border-b border-border pb-2 sm:hidden">
                <StatusPill label="VPS" ok={vpsOnline} muted={headAuthError} />
                {userSession
                  ? <StatusPill label={userSession.display_name ? `Signed in: ${userSession.display_name}` : "Signed in"} ok={true} />
                  : <StatusPill label={discordLabel} ok={discordOnline} muted={!discordOnline} />
                }
              </div>
              <button
                type="button"
                onClick={() => {
                  setSettingsOpen(true);
                  setSettingsMenuOpen(false);
                }}
                className="inline-flex h-6 w-full items-center justify-center gap-1 rounded-full border border-border bg-panel px-2 text-[11px] text-muted transition-colors hover:text-rytext"
              >
                <Settings size={12} />
                Theme Settings
              </button>
              <button
                type="button"
                onClick={() => {
                  setAccountOpen(true);
                  setSettingsMenuOpen(false);
                }}
                className="inline-flex h-6 w-full items-center justify-center gap-1 rounded-full border border-border bg-panel px-2 text-[11px] text-muted transition-colors hover:text-rytext"
              >
                <User size={12} />
                Account Settings
              </button>
              <button
                type="button"
                onClick={() => {
                  setPanelOpen(true);
                  setSettingsMenuOpen(false);
                }}
                className="inline-flex h-6 w-full items-center justify-center gap-1 rounded-full border border-border bg-panel px-2 text-[11px] text-muted transition-colors hover:text-rytext"
              >
                <KeyRound size={12} />
                VPS Settings
              </button>
              <button
                type="button"
                onClick={() => void handleMasterSync()}
                disabled={isSyncing}
                className="inline-flex h-6 w-full items-center justify-center gap-1 rounded-full border border-border bg-panel px-2 text-[11px] text-muted transition-colors hover:text-rytext disabled:cursor-not-allowed disabled:opacity-50"
              >
                {isSyncing ? <LoaderCircle size={12} className="animate-spin" /> : <RefreshCw size={12} />}
                Sync All
              </button>
            </div>
          ) : null}

          {settingsOpen ? (
            <div className="fixed inset-x-3 top-20 z-[60] mx-auto flex max-h-[calc(100vh-6rem)] w-[min(96vw,420px)] flex-col overflow-hidden rounded-2xl border border-border bg-panel p-4 shadow-2xl">
              <div className="mb-3 flex items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <p className="text-sm font-semibold text-rytext">Theme Settings</p>
                  </div>
                  <p className="text-xs text-muted">Pick a preset, tune colours and layout, then save, export or import.</p>
                </div>
                <button type="button" onClick={() => setSettingsOpen(false)} className="text-muted transition-colors hover:text-rytext" aria-label="Close settings window">
                  <XCircle size={16} />
                </button>
              </div>

              <div className="min-h-0 overflow-y-auto pr-1">
              <section aria-labelledby="theme-sec-presets" className="mb-4">
                <h3 id="theme-sec-presets" className="mb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted">Presets</h3>
<label className="block text-xs text-muted">
                  <span className="sr-only">Theme preset</span>
                  <select
                    aria-label="Theme preset"
                    value={themeMode}
                    onChange={(event) => {
                      setThemeMessage("");
                      applyTheme(event.target.value as keyof ThemePalettes);
                    }}
                    className="w-full rounded-lg border border-border bg-panel px-3 py-2 text-xs font-semibold text-rytext"
                  >
                    {THEME_PRESET_OPTIONS.map((mode) => (
                      <option key={mode.key} value={mode.key}>{mode.label}</option>
                    ))}
                  </select>
                </label>
              </section>

<section aria-labelledby="theme-sec-colours" className="mb-4">
                <h3 id="theme-sec-colours" className="mb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted">Colours</h3>
<button
                  type="button"
                  aria-expanded={coloursOpen}
                  aria-controls="theme-colours-panel"
                  onClick={toggleColoursOpen}
                  className="mb-2 inline-flex items-center gap-1.5 rounded-lg border border-border bg-panel px-3 py-2 text-xs font-semibold text-rytext transition hover:border-accent"
                >
                  {coloursOpen ? "Hide colours" : "Show colours"}
                </button>
                <div id="theme-colours-panel" hidden={!coloursOpen}>
                {coloursOpen ? (
                  <>
<div className="mb-3 grid gap-2 sm:grid-cols-4">
                {[
                  { label: "Panel 2", value: themePalettes[themeMode].panel2 },
                  { label: "Input", value: themePalettes[themeMode].input },
                  { label: "Warn", value: themePalettes[themeMode].warn },
                  { label: "Gold", value: themePalettes[themeMode].gold },
                ].map((swatch) => (
                  <div key={swatch.label} className="rounded-xl border border-border bg-panel px-3 py-2">
                    <p className="text-[11px] uppercase tracking-[0.14em] text-muted">{swatch.label}</p>
                    <div className="mt-2 h-8 rounded-lg border border-border" style={{ backgroundColor: swatch.value }} />
                  </div>
                ))}
              </div>

              
                  {THEME_COLOR_GROUPS.map((group) => (
                    <fieldset key={group.title} className="mb-3 rounded-xl border border-border px-3 pb-3 pt-1">
                      <legend className="px-1 text-[11px] font-semibold text-rytext">{group.title}</legend>
                      <div className="grid gap-2 sm:grid-cols-2">
                        {group.fields.map((entry) => (
                          <label key={entry.key} className="rounded-lg border border-border bg-panel px-3 py-2 text-xs text-muted">
                            {entry.label}
                            <input
                              type="color"
                              value={themePalettes[themeMode][entry.key] ?? (entry.key === "footerBg" ? themePalettes[themeMode].chartBg : themePalettes[themeMode].panel2)}
                              onChange={(event) => {
                                setThemeMessage("");
                                const next: ThemePalettes = {
                                  ...themePalettes,
                                  [themeMode]: {
                                    ...themePalettes[themeMode],
                                    [entry.key]: event.target.value,
                                  },
                                };
                                applyTheme(themeMode, next);
                              }}
                              className="mt-1 h-7 w-full rounded-md border border-border bg-transparent"
                            />
                          </label>
                        ))}
                      </div>
                    </fieldset>
                  ))}
                  </>
                ) : null}
                </div>
              </section>

<section aria-labelledby="theme-sec-layout" className="mb-4">
                <h3 id="theme-sec-layout" className="mb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted">Layout and density</h3>
<div className="mb-3 rounded-xl border border-border bg-panel2 px-3 py-3 text-xs text-muted">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="text-sm font-semibold text-rytext">Theme Shape</p>
                    <p className="mt-1 text-xs text-muted">Adjust the global corner radius used across cards, pills, inputs, and buttons.</p>
                  </div>
                  <div className="rounded-full border border-border bg-panel px-3 py-1 text-[11px] font-semibold text-rytext">
                    {parseRadiusRem(themePalettes[themeMode].radius).toFixed(2)}rem
                  </div>
                </div>
                <input
                  type="range"
                  min="0.35"
                  max="1.6"
                  step="0.05"
                  value={parseRadiusRem(themePalettes[themeMode].radius)}
                  onChange={(event) => {
                    setThemeMessage("");
                    const nextRadius = `${Number(event.target.value).toFixed(2)}rem`;
                    const next: ThemePalettes = {
                      ...themePalettes,
                      [themeMode]: {
                        ...themePalettes[themeMode],
                        radius: nextRadius,
                      },
                    };
                    applyTheme(themeMode, next);
                  }}
                  className="mt-3 w-full accent-[var(--accent)]"
                />
              </div>

              <div className="mb-3 rounded-xl border border-border bg-panel2 px-3 py-3 text-xs text-muted">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="text-sm font-semibold text-rytext">Page Width</p>
                    <p className="mt-1 text-xs text-muted">How wide page content stretches on large screens. Saved on this device.</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="rounded-full border border-border bg-panel px-3 py-1 text-[11px] font-semibold text-rytext">
                      {pageWidth}px
                    </div>
                    <button
                      type="button"
                      onClick={() => handlePageWidthChange(PAGE_WIDTH_DEFAULT)}
                      className="rounded-full border border-border bg-panel px-3 py-1 text-[11px] font-semibold text-muted transition-colors hover:text-rytext"
                    >
                      Reset
                    </button>
                  </div>
                </div>
                <input
                  type="range"
                  min={PAGE_WIDTH_MIN}
                  max={PAGE_WIDTH_MAX}
                  step="20"
                  value={pageWidth}
                  onChange={(event) => handlePageWidthChange(Number(event.target.value))}
                  className="mt-3 w-full accent-[var(--accent)]"
                  aria-label="Page width in pixels"
                />
              </div>

              <div className="mb-3 rounded-xl border border-border bg-panel2 px-3 py-3 text-xs text-muted">
                <p className="text-sm font-semibold text-rytext">Column Width</p>
                <p className="mt-1 text-xs text-muted">
                  How much room table columns get. Auto scales with your screen: compact on phones, medium on tablets, normal on desktop. Saved on this device.
                </p>
                <div className="mt-3 grid grid-cols-4 gap-1.5" role="radiogroup" aria-label="Column width">
                  {COL_WIDTH_OPTIONS.map((o) => (
                    <button
                      key={o.value}
                      type="button"
                      role="radio"
                      aria-checked={colWidth === o.value}
                      onClick={() => handleColWidthChange(o.value)}
                      className={cn(
                        "rounded-full border px-2 py-1 text-[11px] font-semibold transition-colors",
                        colWidth === o.value ? "border-accent bg-panel text-rytext" : "border-border bg-panel text-muted hover:text-rytext",
                      )}
                    >
                      {o.label}
                    </button>
                  ))}
                </div>
              </div>

              
              </section>

<section aria-labelledby="theme-sec-motion" className="mb-4">
                <h3 id="theme-sec-motion" className="mb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted">Tickers and motion</h3>
<div className="mb-3 rounded-xl border border-border bg-panel2 px-3 py-3 text-xs text-muted">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="text-sm font-semibold text-rytext">Ticker Speed</p>
                    <p className="mt-1 text-xs text-muted">How fast both header tickers (profit picks and price drops) scroll. Same speed for both. Saved on this device.</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="rounded-full border border-border bg-panel px-3 py-1 text-[11px] font-semibold text-rytext">
                      {tickerSpeed} px/s
                    </div>
                    <button
                      type="button"
                      onClick={() => writeTickerSpeed(TICKER_SPEED_DEFAULT)}
                      className="rounded-full border border-border bg-panel px-3 py-1 text-[11px] font-semibold text-muted transition-colors hover:text-rytext"
                    >
                      Reset
                    </button>
                  </div>
                </div>
                <input
                  type="range"
                  min={TICKER_SPEED_MIN}
                  max={TICKER_SPEED_MAX}
                  step="5"
                  value={tickerSpeed}
                  onChange={(event) => writeTickerSpeed(Number(event.target.value))}
                  className="mt-3 w-full accent-[var(--accent)]"
                  aria-label="Ticker speed in pixels per second"
                />
              </div>

              
              </section>

<section aria-labelledby="theme-sec-save" className="mb-4">
                <h3 id="theme-sec-save" className="mb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted">Save, reset and share</h3>
<div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={saveThemeSettings}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-panel px-3 py-2 text-xs font-semibold text-rytext transition hover:border-accent"
                >
                  Save
                </button>
                <button
                  type="button"
                  onClick={resetThemeSettingsToDefault}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-panel px-3 py-2 text-xs font-semibold text-rytext transition hover:border-accent"
                >
                  Reset Default
                </button>
                <button
                  type="button"
                  onClick={exportThemeSettings}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-panel px-3 py-2 text-xs font-semibold text-rytext transition hover:border-accent"
                >
                  <Download size={12} /> Export
                </button>
                <button
                  type="button"
                  onClick={() => importThemeRef.current?.click()}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-panel px-3 py-2 text-xs font-semibold text-rytext transition hover:border-accent"
                >
                  <Upload size={12} /> Import
                </button>
                <input
                  ref={importThemeRef}
                  type="file"
                  accept="application/json"
                  className="hidden"
                  onChange={onImportThemeSettings}
                />
              </div>
              </section>

              {themeMessage ? <p className="mt-2 text-xs text-muted">{themeMessage}</p> : null}
              </div>
            </div>
          ) : null}

          {accountOpen ? (
            <div className="absolute right-0 top-[calc(100%+0.6rem)] max-h-[calc(100dvh-5.5rem)] w-[min(96vw,560px)] overflow-y-auto overscroll-contain rounded-2xl border border-border bg-panel p-4 shadow-2xl">
              <div className="mb-3 flex items-center justify-between">
                <div>
                  <div className="flex items-center gap-2">
                    <p className="text-sm font-semibold text-rytext">Account Settings</p>
                  </div>
                  <p className="text-xs text-muted">Display name, time zone, session verification, sync and your VPS connection.</p>
                </div>
                <button type="button" onClick={() => setAccountOpen(false)} className="text-muted transition-colors hover:text-rytext" aria-label="Close account settings">
                  <XCircle size={16} />
                </button>
              </div>

              <div className="grid gap-2 sm:grid-cols-2">
                <label className="rounded-lg border border-border bg-panel px-3 py-2 text-xs text-muted">
                  Display Name
                  <input
                    value={accountSettings.displayName}
                    onChange={(event) => {
                      setAccountMessage("");
                      setAccountSettings((current) => ({ ...current, displayName: event.target.value }));
                    }}
                    placeholder="Your public display name"
                    className="mt-1 w-full rounded-md border border-border bg-panel px-2 py-1 text-sm text-rytext outline-none"
                  />
                </label>
                <label className="rounded-lg border border-border bg-panel px-3 py-2 text-xs text-muted">
                  Timezone
                  <select
                    value={accountSettings.timezone}
                    onChange={(event) => {
                      setAccountMessage("");
                      setAccountSettings((current) => ({ ...current, timezone: event.target.value }));
                    }}
                    className="mt-1 w-full rounded-md border border-border bg-panel px-2 py-1 text-sm text-rytext outline-none"
                  >
                    {getAllTimezones().map((tz) => (
                      <option key={tz} value={tz}>{describeTimezone(tz)}</option>
                    ))}
                  </select>
                </label>
                {isLiveRuntimeSite ? (
                <label className="rounded-lg border border-border bg-panel px-3 py-2 text-xs text-muted">
                  Profile Picture URL
                  <input
                    value={accountSettings.profilePictureUrl}
                    onChange={(event) => {
                      setAccountMessage("");
                      setProfilePicError(null);
                      const url = event.target.value;
                      const err = validateProfilePictureUrl(url);
                      if (err) setProfilePicError(err);
                      setAccountSettings((current) => ({ ...current, profilePictureUrl: url }));
                    }}
                    placeholder="https://i.imgur.com/yourimage.png"
                    className="mt-1 w-full rounded-md border border-border bg-panel px-2 py-1 text-sm text-rytext outline-none"
                  />
                  {profilePicError ? <p className="mt-1 text-[11px] text-bad">{profilePicError}</p> : null}
                </label>
                ) : null}
              </div>

              <div className="mt-3 grid gap-2 sm:grid-cols-2">
                <label className="col-span-2 flex items-center justify-between gap-3 rounded-lg border border-border bg-panel px-3 py-2 text-xs text-muted">
                  <span>
                    Show my display name on the public Members list
                    <span className="block text-[11px] text-muted/80">
                      Off by default. Anyone can see the name on the footer and Members page when on.{" "}
                      <Link href="/privacy#members" className="text-accent hover:underline">Privacy policy</Link>
                    </span>
                  </span>
                  <input
                    type="checkbox"
                    checked={accountSettings.showInMembers}
                    onChange={(event) => {
                      setAccountMessage("");
                      setAccountSettings((current) => ({ ...current, showInMembers: event.target.checked }));
                    }}
                  />
                </label>
              </div>

              <DataRightsPanel />

              <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-lg border border-border bg-panel px-3 py-2 text-xs text-muted">
                  Member Since
                  <p className="mt-1 text-sm text-rytext">
                    <ClientUnixTime unixTs={accountSettings.memberSinceTs} kind="date" empty="Not set" />
                  </p>
                </div>
                <div className="rounded-lg border border-border bg-panel px-3 py-2 text-xs text-muted">
                  Total Profit
                  <p className="mt-1 text-sm text-rytext">{merchantStats.totalProfit.toLocaleString()} gp</p>
                </div>
                <div className="rounded-lg border border-border bg-panel px-3 py-2 text-xs text-muted">
                  Total Transactions
                  <p className="mt-1 text-sm text-rytext">{merchantStats.totalTransactions.toLocaleString()}</p>
                </div>
                <div className="rounded-lg border border-border bg-panel px-3 py-2 text-xs text-muted">
                  Avg Profit
                  <p className="mt-1 text-sm text-rytext">{merchantStats.avgProfit.toLocaleString()} gp</p>
                </div>
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => void verifySession()}
                  disabled={isSubmitting}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-panel px-3 py-2 text-xs font-semibold text-rytext transition hover:border-accent disabled:cursor-not-allowed disabled:opacity-60"
                >
                  Verify now
                </button>
                {localUnlocked && !remoteConfigured ? (
                  <button
                    type="button"
                    onClick={() => {
                      setAccountOpen(false);
                      void handleLogout();
                    }}
                    disabled={isSubmitting}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-panel px-3 py-2 text-xs font-semibold text-rytext transition hover:border-accent disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {accountLogoutLabel}
                  </button>
                ) : null}
                <button
                  type="button"
                  onClick={saveAccountSettings}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-panel px-3 py-2 text-xs font-semibold text-rytext transition hover:border-accent"
                >
                  Save Account Settings
                </button>
                <button
                  type="button"
                  onClick={() => void handleMasterSync()}
                  disabled={isSyncing}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-brand bg-panel px-3 py-2 text-xs font-semibold text-brand transition hover:bg-[rgba(77,163,255,0.10)] disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {isSyncing ? <LoaderCircle size={12} className="animate-spin" /> : <RefreshCw size={12} />}
                  Sync both ways
                </button>
                {!isLiveRuntimeSite ? (
                  <span className={cn("self-center text-[11px] font-semibold", baseUrlIsLocal || remoteConnected ? "text-ok" : "text-muted")}>
                    {baseUrlIsLocal ? "Localhost mode active" : remoteConnected ? "VPS Connected" : "VPS not connected yet"}
                  </span>
                ) : null}
              </div>
              {syncResults ? (
                <div className="mt-2 flex flex-wrap gap-2 text-[11px]">
                  {Object.entries(syncResults).map(([key, result]) => (
                    <span
                      key={key}
                      className={cn(
                        "rounded-full border px-2 py-0.5 font-semibold",
                        result === "ok" ? "border-ok/40 text-ok" : result === "fail" ? "border-bad/40 text-bad" : "border-border text-muted",
                      )}
                      title={syncDetails[key] || undefined}
                    >
                      {key}: {result}
                    </span>
                  ))}
                </div>
              ) : null}
              {syncResults && Object.values(syncResults).some((result) => result === "ok") ? (
                <p className="mt-1 text-[11px] text-ok">
                  Synced: changes added to {syncTargetLabel(isLiveRuntimeSite ? "vps" : baseUrlChoice)}.
                </p>
              ) : null}
              {syncResults && Object.entries(syncResults).some(([key, result]) => result !== "ok" && syncDetails[key]) ? (
                <ul className="mt-1 space-y-0.5 text-[11px] text-muted">
                  {Object.entries(syncResults)
                    .filter(([key, result]) => result !== "ok" && syncDetails[key])
                    .map(([key]) => (
                      <li key={key}><span className="font-semibold text-rytext">{key}:</span> {syncDetails[key]}</li>
                    ))}
                </ul>
              ) : null}
              {!isLiveRuntimeSite ? (
                <div className="mt-2 flex flex-wrap items-center gap-3 rounded-lg border border-border bg-panel px-3 py-2 text-xs text-muted">
                  <label className="flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={autoSync.enabled}
                      onChange={(event) => updateAutoSync({ ...autoSync, enabled: event.target.checked })}
                    />
                    Auto-sync
                  </label>
                  <label className="flex items-center gap-1.5">
                    every
                    <select
                      value={autoSync.minutes}
                      onChange={(event) => updateAutoSync({ ...autoSync, minutes: Number(event.target.value) })}
                      disabled={!autoSync.enabled}
                      className="rounded border border-border bg-panel2 px-1 py-0.5 text-xs text-rytext"
                    >
                      {AUTO_SYNC_MINUTES.map((minutes) => (
                        <option key={minutes} value={minutes}>{minutes} min</option>
                      ))}
                    </select>
                  </label>
                  <span data-testid="last-sync">
                    {lastSyncAt > 0 ? `Last sync ${new Date(lastSyncAt).toLocaleTimeString()}` : "Not synced yet"}
                    {autoSync.enabled && !remoteConnected ? " - waiting for a verified VPS connection" : ""}
                  </span>
                </div>
              ) : null}
              <div className="mt-3 grid gap-2">
                {remoteConfigured ? (
                  <div className={cn("rounded-lg border px-3 py-2 text-xs", remoteConnected ? "border-ok/40 bg-ok/10" : "border-warn/40 bg-warn/10")}>
                    <p className={cn("font-semibold", remoteConnected ? "text-ok" : "text-warn")}>{remoteConnected ? "VPS Connected" : "VPS key saved - not verified"}</p>
                    <p className="mt-0.5 text-rytext">
                      {accountSettings.displayName.trim() || friendlyAuthName(headAuthPresence?.local.display_name || "") || "Your account"}
                      {maskedApiKey ? <span className="ml-2 font-mono text-muted">{maskedApiKey}</span> : null}
                    </p>
                    {!remoteConnected && remoteFailureReason ? <p className="mt-0.5 text-muted">{remoteFailureReason}</p> : null}
                    <button
                      type="button"
                      onClick={() => { void handleLogout(); }}
                      className="mt-1 rounded border border-border px-2 py-0.5 text-[11px] text-muted hover:border-accent hover:text-rytext"
                    >
                      Disconnect
                    </button>
                  </div>
                ) : (
                  <form onSubmit={(e) => { void handleApiKeyLogin(e); }} className="flex flex-col gap-2">
                    <p className="text-xs text-muted font-medium">Sign in with API Key</p>
                    <input
                      type="password"
                      value={apiKeyInput}
                      onChange={(e) => setApiKeyInput(e.target.value)}
                      placeholder="Enter your API key"
                      className="rounded border border-border bg-panel2 px-2 py-1.5 text-xs text-rytext placeholder-rytext/30 focus:border-accent focus:outline-none"
                      disabled={isSubmitting}
                    />
                    <button
                      type="submit"
                      disabled={isSubmitting || !apiKeyInput.trim()}
                      className="rounded border border-accent bg-accent/10 px-3 py-1.5 text-xs font-semibold text-accent hover:bg-accent/20 disabled:opacity-50"
                    >
                      {isSubmitting ? "Signing in…" : "Sign In"}
                    </button>
                  </form>
                )}
              </div>
              {accountMessage ? <p className="mt-2 text-xs text-muted">{accountMessage}</p> : null}
            </div>
          ) : null}

          {panelOpen ? (
            <div className="absolute right-0 top-[calc(100%+0.6rem)] w-[min(92vw,360px)] rounded-2xl border border-border bg-panel p-4 shadow-2xl">
              <div className="mb-3 flex items-center justify-between">
                <div>
                  <p className="text-sm font-semibold text-rytext">VPS Settings</p>
                  <p className="text-xs text-muted">Connect your API key and keep V1 synced to the remote scope.</p>
                </div>
                <button type="button" onClick={() => setPanelOpen(false)} className="text-muted transition-colors hover:text-rytext" aria-label="Close settings">
                  <XCircle size={16} />
                </button>
              </div>

              <form className="space-y-3" onSubmit={handleLoginSubmit}>
                <label className="block text-xs font-medium uppercase tracking-[0.18em] text-muted">
                  API Key
                  <input
                    type="password"
                    autoComplete="off"
                    spellCheck={false}
                    value={apiKeyInput}
                    onChange={(event) => setApiKeyInput(event.target.value)}
                    placeholder={remoteConfigured ? "Paste a new key to replace the saved one" : "Paste VPS API key"}
                    className="mt-1.5 w-full rounded-xl border border-border bg-panel px-3 py-2 text-sm text-rytext outline-none transition-colors placeholder:text-muted focus:border-brand"
                  />
                </label>
                <p className="text-xs text-muted" data-testid="apikey-hint">
                  Get your key with <code>!apikey</code> in{" "}
                  <a href="https://discord.gg/kYqgq2uDvB" target="_blank" rel="noopener noreferrer" className="text-accent hover:underline">
                    our Discord
                  </a>
                  .
                </p>
                {!isLiveRuntimeSite ? (
                  <label className="block text-xs font-medium uppercase tracking-[0.18em] text-muted">
                    API Base URL
                    <select
                      aria-label="API Base URL"
                      value={customUrlPending ? "custom" : baseUrlChoice}
                      onChange={(event) => void handleBaseUrlChoice(event.target.value as HeadBaseUrlChoice, customUrlInput || savedCustomUrl)}
                      className="mt-1.5 w-full rounded-xl border border-border bg-panel px-3 py-2 text-sm normal-case tracking-normal text-rytext outline-none transition-colors focus:border-brand"
                    >
                      <option value="vps">VPS - https://ryurexflipper.bond</option>
                      <option value="local">Local - http://127.0.0.1:3420</option>
                      <option value="custom">Custom - type your own</option>
                    </select>
                  </label>
                ) : null}
                {!isLiveRuntimeSite && (customUrlPending || baseUrlChoice === "custom") ? (
                  <div className="flex items-center gap-2">
                    <input
                      type="text"
                      aria-label="Custom API Base URL"
                      spellCheck={false}
                      value={customUrlInput || savedCustomUrl}
                      onChange={(event) => setCustomUrlInput(event.target.value)}
                      placeholder="https://your-host.example"
                      className="w-full rounded-xl border border-border bg-panel px-3 py-2 text-sm text-rytext outline-none transition-colors placeholder:text-muted focus:border-brand"
                    />
                    <button
                      type="button"
                      onClick={() => void handleBaseUrlChoice("custom", customUrlInput || savedCustomUrl)}
                      className="rounded-xl border border-border px-3 py-2 text-sm text-muted transition-colors hover:text-rytext"
                    >
                      Apply
                    </button>
                  </div>
                ) : null}
                {baseUrlIsLocal ? (
                  <p className="text-xs text-warn">Local engine selected. It is not a VPS, so the VPS connection is off. Choose VPS to connect.</p>
                ) : null}
                {remoteConfigured && maskedApiKey ? (
                  <p className="text-xs text-muted">
                    Saved key: <span className="font-mono text-rytext" data-testid="saved-key-mask">{maskedApiKey}</span>
                  </p>
                ) : null}

                <div className="rounded-xl border border-border bg-panel/70 px-3 py-2 text-xs text-muted">
                  <div className="flex items-center justify-between gap-2">
                    <span>Session</span>
                    <span className={remoteConnected || localUnlocked ? "text-ok" : "text-muted"}>{authLabel}</span>
                  </div>
                  {!remoteConnected ? (
                    <div className="mt-1 flex items-center justify-between gap-2">
                      <span>Remote</span>
                      <span className={remoteConfigured ? "text-warn" : "text-bad"}>{remoteStatusLabel}</span>
                    </div>
                  ) : null}
                </div>

                {authError ? <p className="text-xs text-bad">{authError}</p> : null}

                <div className="flex items-center gap-2">
                  {!remoteConfigured ? (
                    <button
                      type="submit"
                      disabled={isSubmitting || baseUrlIsLocal}
                      className="inline-flex items-center justify-center rounded-xl bg-brand px-3 py-2 text-sm font-semibold text-[#09111f] transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {isSubmitting ? "Connecting..." : "Connect VPS"}
                    </button>
                  ) : null}
                  {remoteConfigured ? (
                    <>
                      <button
                        type="button"
                        onClick={() => void performLogin()}
                        disabled={isSubmitting || baseUrlIsLocal}
                        className="inline-flex items-center justify-center rounded-xl border border-border px-3 py-2 text-sm text-muted transition-colors hover:text-rytext disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        Update VPS Key
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleLogout()}
                        disabled={isSubmitting}
                        className="inline-flex items-center justify-center rounded-xl border border-border px-3 py-2 text-sm text-muted transition-colors hover:text-rytext disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        Disconnect VPS
                      </button>
                    </>
                  ) : null}
                </div>
              </form>
            </div>
          ) : null}
        </div>
      </div>
    </nav>
  );
}
