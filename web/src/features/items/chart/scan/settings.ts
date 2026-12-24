import type { TfDef } from "../timeframes";
import { ALL_LEVEL_KINDS, type LevelKind } from "./engine";

export type SensitivityPreset = "scalp" | "intraday" | "swing" | "position" | "custom";

/** Presets scale the timeframe's own default swing size, so "Swing" means something sensible on 5m and on 1W alike. */
export const PRESET_MULTIPLIER: Record<Exclude<SensitivityPreset, "custom">, number> = {
  scalp: 0.5,
  intraday: 0.75,
  swing: 1,
  position: 2,
};

export const PRESET_LABEL: Record<Exclude<SensitivityPreset, "custom">, string> = {
  scalp: "Scalp",
  intraday: "Intraday",
  swing: "Swing",
  position: "Position",
};

/** Bumped when a default changes so devices that saved the old one pick up the new one. v2: structures, trend line and zone are drawn by default. */
export const SETTINGS_VERSION = 2;

export interface ScanSettings {
  v: number;
  preset: SensitivityPreset;
  /** Swing size in percent, used when preset === "custom". */
  customPct: number;
  /** Hide ideas below this reward:risk (after tax). */
  minRr: number;
  /** Most trade ideas listed. */
  maxIdeas: number;
  /** How many bars the drawings project forward from the newest bar. */
  horizonBars: number;
  levelKinds: Record<LevelKind, boolean>;
  autoDraw: boolean;
  /** How many strong levels are drawn next to the best pick. */
  drawLevels: number;
  drawStructures: boolean;
  drawTrendLine: boolean;
  drawZone: boolean;
}

export const LEVEL_KIND_LABEL: Record<LevelKind, string> = {
  sr: "Support / resistance",
  ema: "EMAs",
  fib: "Fibonacci",
  round: "Round numbers",
  pivot: "Daily pivots",
  vwap: "VWAP",
};

export function defaultSettings(tf: TfDef): ScanSettings {
  return {
    v: SETTINGS_VERSION,
    preset: "swing",
    customPct: tf.scanPct,
    minRr: 0,
    maxIdeas: 5,
    horizonBars: Math.max(8, Math.round(tf.visibleBars * 0.18)),
    levelKinds: Object.fromEntries(ALL_LEVEL_KINDS.map((k) => [k, true])) as Record<LevelKind, boolean>,
    autoDraw: true,
    drawLevels: 2,
    drawStructures: true,
    drawTrendLine: true,
    drawZone: true,
  };
}

/** The swing size (%) a scan starts from, before the item's own spread raises it if needed. */
export function resolvePct(settings: ScanSettings, tf: TfDef): number {
  if (settings.preset === "custom") return Math.max(0.1, Math.min(50, settings.customPct));
  return tf.scanPct * PRESET_MULTIPLIER[settings.preset];
}

export function bundleOptions(settings: ScanSettings) {
  return { maxLevels: settings.drawLevels, structures: settings.drawStructures, trendLine: settings.drawTrendLine, zone: settings.drawZone };
}

export function enabledKinds(settings: ScanSettings): LevelKind[] {
  return ALL_LEVEL_KINDS.filter((k) => settings.levelKinds[k]);
}

const key = (tf: TfDef) => `ryurex.itemChart.scan.${tf.id}`;

const clampNum = (v: unknown, lo: number, hi: number, fallback: number) => {
  const n = Number(v);
  return Number.isFinite(n) ? Math.max(lo, Math.min(hi, n)) : fallback;
};

/** Anything malformed falls back to the default for that field. */
export function sanitizeSettings(raw: unknown, tf: TfDef): ScanSettings {
  const d = defaultSettings(tf);
  if (!raw || typeof raw !== "object") return d;
  const r = raw as Record<string, unknown>;
  const preset = ["scalp", "intraday", "swing", "position", "custom"].includes(String(r.preset)) ? (r.preset as SensitivityPreset) : d.preset;
  const kinds = { ...d.levelKinds };
  if (r.levelKinds && typeof r.levelKinds === "object") {
    for (const k of ALL_LEVEL_KINDS) {
      const v = (r.levelKinds as Record<string, unknown>)[k];
      if (typeof v === "boolean") kinds[k] = v;
    }
  }
  // Settings saved before v2 carry the old "off" defaults for the drawn lines, so those three follow the new default once.
  const current = r.v === SETTINGS_VERSION;
  return {
    v: SETTINGS_VERSION,
    preset,
    customPct: clampNum(r.customPct, 0.1, 50, d.customPct),
    minRr: clampNum(r.minRr, 0, 20, d.minRr),
    maxIdeas: Math.round(clampNum(r.maxIdeas, 1, 12, d.maxIdeas)),
    horizonBars: Math.round(clampNum(r.horizonBars, 2, 200, d.horizonBars)),
    levelKinds: kinds,
    autoDraw: typeof r.autoDraw === "boolean" ? r.autoDraw : d.autoDraw,
    drawLevels: Math.round(clampNum(r.drawLevels, 0, 8, d.drawLevels)),
    drawStructures: current && typeof r.drawStructures === "boolean" ? r.drawStructures : d.drawStructures,
    drawTrendLine: current && typeof r.drawTrendLine === "boolean" ? r.drawTrendLine : d.drawTrendLine,
    drawZone: current && typeof r.drawZone === "boolean" ? r.drawZone : d.drawZone,
  };
}

export function loadSettings(tf: TfDef): ScanSettings {
  try {
    const raw = window.localStorage.getItem(key(tf));
    return sanitizeSettings(raw ? JSON.parse(raw) : null, tf);
  } catch {
    return defaultSettings(tf);
  }
}

export function saveSettings(tf: TfDef, settings: ScanSettings): void {
  try {
    window.localStorage.setItem(key(tf), JSON.stringify(settings));
  } catch {
    /* storage unavailable */
  }
}

export function clearSettings(tf: TfDef): void {
  try {
    window.localStorage.removeItem(key(tf));
  } catch {
    /* storage unavailable */
  }
}
