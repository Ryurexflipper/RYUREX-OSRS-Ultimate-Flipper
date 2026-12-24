"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState, type Dispatch, type ReactNode } from "react";

import type { Drawing } from "@/lib/schemas/chartLayouts";
import type { ItemChartPoint } from "@/lib/schemas/items";
import type { DrawingAction } from "../drawings/model";
import { formatGpFull } from "../format";
import type { TfDef } from "../timeframes";
import { armAlert } from "./alerts";
import { BACKTEST_META, backtestForKind, backtestForTf, signedPct } from "./backtest";
import { aggregate, fromPattern, fromSignal, logEntries, resolveEntries, weightFor, weightsFrom } from "./history";
import { readAlerts, readHistory, useAlerts, useHistory, writeAlerts, writeHistory } from "./scanStore";
import { ALL_LEVEL_KINDS, netProfitAfterTax, scan, type Level, type PatternHit, type ScanResult, type Signal, type Structure, type TrendLine } from "./engine";
import {
  LEVEL_KIND_LABEL,
  bundleOptions,
  PRESET_LABEL,
  PRESET_MULTIPLIER,
  clearSettings,
  defaultSettings,
  enabledKinds,
  loadSettings,
  resolvePct,
  saveSettings,
  type ScanSettings,
  type SensitivityPreset,
} from "./settings";
import {
  SCAN_PREFIX,
  bestSetupDrawings,
  isScanDrawing,
  levelDrawings,
  describeScanDrawings,
  makeCtx,
  patternDrawings,
  signalDrawings,
  structureDrawings,
  trendLineDrawing,
  zoneDrawing,
} from "./toDrawings";

const pctFmt = (n: number) => `${n.toFixed(2)}%`;
const distPct = (price: number, ref: number) => ((price - ref) / ref) * 100;

export interface ScanPanelProps {
  points: ItemChartPoint[];
  tf: TfDef;
  scope: { symbol: string; timeframe: string };
  drawings: Drawing[];
  dispatch: Dispatch<DrawingAction>;
  /** False until the saved layout has loaded; auto-draw waits so the load can't wipe what it drew. */
  ready?: boolean;
}

/** `grid` lays the children out as cards side by side (1 column on phones, 2 from sm, 3 from xl) instead of stacking full-width rows. */
function Section({ title, count, children, defaultOpen = false, grid = false }: { title: string; count?: number; children: ReactNode; defaultOpen?: boolean; grid?: boolean }) {
  return (
    <details open={defaultOpen} className="rounded-lg border border-border bg-panel2/60 p-2">
      <summary className="cursor-pointer select-none text-xs font-semibold text-rytext">
        {title}
        {count !== undefined ? <span className="ml-2 font-normal text-muted">({count})</span> : null}
      </summary>
      <div className={grid ? "mt-2 grid items-start gap-2 sm:grid-cols-2 xl:grid-cols-3" : "mt-2 space-y-2"}>{children}</div>
    </details>
  );
}

function Chip({ children, tone = "muted" }: { children: ReactNode; tone?: "muted" | "good" | "bad" | "warn" }) {
  const cls = tone === "good" ? "border-ok/40 text-ok" : tone === "bad" ? "border-bad/40 text-bad" : tone === "warn" ? "border-yellow-500/40 text-yellow-400" : "border-border text-muted";
  return <span className={`rounded-full border px-2 py-0.5 text-[11px] ${cls}`}>{children}</span>;
}

function Btn({ children, onClick, primary, disabled }: { children: ReactNode; onClick: () => void; primary?: boolean; disabled?: boolean }) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className={`rounded-md border px-2 py-1 text-xs transition disabled:cursor-not-allowed disabled:opacity-40 ${primary ? "border-accent bg-accent/15 text-rytext" : "border-border text-muted hover:text-rytext"}`}
    >
      {children}
    </button>
  );
}

const numberInput = "mono w-20 rounded border border-border bg-panel px-1 py-0.5 text-right text-rytext";

export function ScanPanel({ points, tf, scope, drawings, dispatch, ready = true }: ScanPanelProps) {
  const [settings, setSettings] = useState<ScanSettings>(() => (typeof window === "undefined" ? defaultSettings(tf) : loadSettings(tf)));

  const patch = (next: Partial<ScanSettings>) => {
    const merged = { ...settings, ...next };
    setSettings(merged);
    saveSettings(tf, merged);
  };
  const reset = () => {
    clearSettings(tf);
    setSettings(defaultSettings(tf));
  };

  const ctxKey = `${scope.symbol}|${tf.id}`;
  const history = useHistory();
  const weights = useMemo(() => weightsFrom(history), [history]);
  const alerts = useAlerts().filter((a) => a.symbol === scope.symbol);

  const requestedPct = resolvePct(settings, tf);
  const kinds = useMemo(() => enabledKinds(settings), [settings]);
  const result = useMemo<ScanResult | null>(() => scan(points, requestedPct, { kinds, maxIdeas: settings.maxIdeas, weights }), [points, requestedPct, kinds, settings.maxIdeas, weights]);
  const scanCount = drawings.filter(isScanDrawing).length;
  const styleName = settings.preset === "custom" ? "Custom" : PRESET_LABEL[settings.preset];

  // Self-tracking: check earlier ideas against the candles that printed since, then log what is shown now.
  useEffect(() => {
    if (!result || !ready) return;
    const now = Math.floor(Date.now() / 1000);
    const resolved = resolveEntries(readHistory(), ctxKey, result.bars, now);
    const ideas = [...result.signals.map(fromSignal), ...result.patterns.map(fromPattern).filter((x): x is NonNullable<typeof x> => x !== null)];
    const logged = logEntries(resolved.history, ctxKey, ideas, result.L.last.c, now);
    if (resolved.changed || logged.added) writeHistory(logged.history);
  }, [result, ready, ctxKey]);

  // Auto-draw: keep the chart's scan drawings in sync with the latest scan. Only scan-* drawings are touched.
  const lastAutoSig = useRef<string>("");
  useEffect(() => {
    // Also re-anchor drawn setups after "Draw best setups": they must keep starting at the newest bar, not drift into the middle.
    if (!(settings.autoDraw || scanCount > 0) || !ready || !result) return;
    const items = bestSetupDrawings(result, makeCtx(result, scope, styleName, settings.horizonBars), bundleOptions(settings));
    const sig = `${scope.symbol}|${scope.timeframe}|${settings.horizonBars}|${result.L.last.t}|${items.map((d) => `${d.id}:${d.points.map((p) => Math.round(p.price)).join(",")}`).join(";")}`;
    if (sig === lastAutoSig.current) return;
    lastAutoSig.current = sig;
    dispatch({ type: "upsertMany", removePrefix: SCAN_PREFIX, items });
  }, [settings, ready, result, scope, styleName, dispatch, scanCount]);

  const armAt = (price: number, label: string) => {
    const now = Math.floor(Date.now() / 1000);
    const current = result?.L.last.c ?? price;
    writeAlerts(armAlert(readAlerts(), scope.symbol, price, label, current, now));
    try {
      if (typeof Notification !== "undefined" && Notification.permission === "default") void Notification.requestPermission();
    } catch {
      /* notifications unavailable */
    }
  };

  const settingsBlock = (
    <Section title="Scan settings" defaultOpen={false}>
      <div className="grid gap-2 text-xs text-muted sm:grid-cols-2" data-testid="scan-settings">
        <div className="space-y-1 sm:col-span-2">
          <div className="text-rytext">Swing size (how big a move counts as a swing)</div>
          <div className="flex flex-wrap items-center gap-2">
            {(Object.keys(PRESET_MULTIPLIER) as Array<Exclude<SensitivityPreset, "custom">>).map((id) => (
              <button
                key={id}
                type="button"
                aria-pressed={settings.preset === id}
                onClick={() => patch({ preset: id })}
                className={`rounded-md border px-2 py-1 transition ${settings.preset === id ? "border-accent bg-accent/15 text-rytext" : "border-border hover:text-rytext"}`}
              >
                {PRESET_LABEL[id]} {(tf.scanPct * PRESET_MULTIPLIER[id]).toFixed(1)}%
              </button>
            ))}
            <button
              type="button"
              aria-pressed={settings.preset === "custom"}
              onClick={() => patch({ preset: "custom" })}
              className={`rounded-md border px-2 py-1 transition ${settings.preset === "custom" ? "border-accent bg-accent/15 text-rytext" : "border-border hover:text-rytext"}`}
            >
              Custom
            </button>
            <label className="flex items-center gap-1">
              %
              <input
                type="number"
                step="0.1"
                min={0.1}
                max={50}
                aria-label="Custom swing size percent"
                value={settings.customPct}
                onChange={(e) => patch({ preset: "custom", customPct: Number(e.target.value) })}
                className={numberInput}
              />
            </label>
          </div>
          <div>Default for {tf.label}: {tf.scanPct}% (Swing). Raised automatically when the item&apos;s buy/sell spread is wider.</div>
        </div>
        <label className="flex items-center justify-between gap-2">
          Minimum reward : risk (after tax)
          <input type="number" step="0.1" min={0} max={20} aria-label="Minimum R:R" value={settings.minRr} onChange={(e) => patch({ minRr: Number(e.target.value) })} className={numberInput} />
        </label>
        <label className="flex items-center justify-between gap-2">
          Most trade ideas
          <input type="number" step="1" min={1} max={12} aria-label="Most trade ideas" value={settings.maxIdeas} onChange={(e) => patch({ maxIdeas: Number(e.target.value) })} className={numberInput} />
        </label>
        <label className="flex items-center justify-between gap-2">
          Draw forward (bars)
          <input type="number" step="1" min={2} max={200} aria-label="Projection bars" value={settings.horizonBars} onChange={(e) => patch({ horizonBars: Number(e.target.value) })} className={numberInput} />
        </label>
        <label className="flex items-center justify-between gap-2">
          Levels drawn with the best pick
          <input type="number" step="1" min={0} max={8} aria-label="Levels drawn" value={settings.drawLevels} onChange={(e) => patch({ drawLevels: Number(e.target.value) })} className={numberInput} />
        </label>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 sm:col-span-2">
          <span className="text-rytext">Also draw:</span>
          <label className="flex items-center gap-1"><input type="checkbox" checked={settings.drawStructures} onChange={(e) => patch({ drawStructures: e.target.checked })} aria-label="Draw structure rails" /> structure rails</label>
          <label className="flex items-center gap-1"><input type="checkbox" checked={settings.drawTrendLine} onChange={(e) => patch({ drawTrendLine: e.target.checked })} aria-label="Draw best trend line" /> best trend line</label>
          <label className="flex items-center gap-1"><input type="checkbox" checked={settings.drawZone} onChange={(e) => patch({ drawZone: e.target.checked })} aria-label="Draw S/R zone" /> S/R zone</label>
        </div>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={settings.autoDraw} onChange={(e) => patch({ autoDraw: e.target.checked })} aria-label="Auto-draw best setups" />
          Auto-draw best setups on the chart
        </label>
        <div className="space-y-1 sm:col-span-2">
          <div className="text-rytext">Levels to look at</div>
          <div className="flex flex-wrap gap-x-4 gap-y-1">
            {ALL_LEVEL_KINDS.map((k) => (
              <label key={k} className="flex items-center gap-1">
                <input type="checkbox" checked={settings.levelKinds[k]} onChange={(e) => patch({ levelKinds: { ...settings.levelKinds, [k]: e.target.checked } })} aria-label={LEVEL_KIND_LABEL[k]} />
                {LEVEL_KIND_LABEL[k]}
              </label>
            ))}
          </div>
        </div>
        <div className="sm:col-span-2"><Btn onClick={reset}>Reset to defaults for {tf.label}</Btn></div>
      </div>
    </Section>
  );

  if (!result) {
    return (
      <div className="space-y-2 rounded-lg border border-border bg-panel2/60 p-3 text-xs text-muted" data-testid="scan-panel">
        <p>Not enough priced bars in this window to scan yet (need at least 12){tf.note ? `. ${tf.note}` : ""}. Try a shorter timeframe.</p>
        {settingsBlock}
      </div>
    );
  }

  const ctx = makeCtx(result, scope, styleName, settings.horizonBars);
  const price = result.L.last.c;
  const add = (items: Drawing[]) => dispatch({ type: "upsertMany", items });

  const signals = result.signals.filter((s) => s.rr >= settings.minRr);
  // Bullish patterns obey the R:R filter; bearish ones are warnings for holders and always shown.
  const patterns = result.patterns.filter((p) => p.dir === "bear" || p.rr >= settings.minRr);
  const levels = [...result.L.all].sort((a, b) => (b.conf?.count ?? 0) - (a.conf?.count ?? 0) || Math.abs(a.price - price) - Math.abs(b.price - price)).slice(0, 12);

  const biasLabel = result.bias === "up" ? "Uptrend" : result.bias === "down" ? "Downtrend: no buy idea" : "No clear trend";
  const biasTone = result.bias === "up" ? "good" : result.bias === "down" ? "bad" : "muted";

  const tfBacktest = backtestForTf(tf.id);

  const renderSignal = (s: Signal, idx: number) => {
    const net = netProfitAfterTax(s.entry, s.target);
    const history = backtestForKind(s.kind);
    return (
      <div className="rounded-md border border-border bg-panel p-2 text-xs" data-testid="scan-signal">
        <div className="flex flex-wrap items-center gap-2">
          <Chip tone="good">{s.mode}</Chip>
          <span className="font-semibold text-rytext">{s.label}</span>
          <Chip>R:R {s.rr.toFixed(2)}</Chip>
          <Chip>{s.reasons} reason{s.reasons === 1 ? "" : "s"}</Chip>
          {idx === 0 ? <Chip tone="warn">top</Chip> : null}
        </div>
        <div className="mono mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-muted">
          <span title="Place your buy offer here: the lowest sensible price">Buy at <b className="text-rytext">{formatGpFull(s.entry)}</b></span>
          <span>Stop <b className="text-bad">{formatGpFull(s.stop)}</b></span>
          <span title="Place your sell offer here">Sell at <b className="text-ok">{formatGpFull(s.target)}</b></span>
        </div>
        <p className="mt-1 text-muted">After the 2% tax a hit target nets <b className={net >= 0 ? "text-ok" : "text-bad"}>{formatGpFull(net)}</b> per item (<b className="text-rytext">{s.roiPct.toFixed(1)}%</b> on your buy).</p>
        {s.stretch ? (
          <p className="text-muted" data-testid="scan-stretch">
            Best recent sell was <b className="text-ok">{formatGpFull(s.stretch)}</b>: if you can wait for it, the same buy nets{" "}
            <b className="text-ok">{formatGpFull(netProfitAfterTax(s.entry, s.stretch))}</b> per item.
          </p>
        ) : null}
        {history ? (
          <p className="text-muted" data-testid="scan-signal-history">
            Past ideas from this kind of level won <b className="text-rytext">{history.winPct}%</b> and returned{" "}
            <b className={history.avgReturnPct >= 0 ? "text-ok" : "text-bad"}>{signedPct(history.avgReturnPct)}</b> per trade after tax ({history.ideas.toLocaleString("en-US")} replayed).
          </p>
        ) : null}
        {s.safety ? <p className="text-muted">Stop is {s.safety.mult.toFixed(1)}x ATR: {s.safety.label}.</p> : null}
        <p className="text-muted">{s.targetNote}</p>
        <div className="mt-1 flex gap-2"><Btn onClick={() => add(signalDrawings(s, ctx))}>Draw on chart</Btn><Btn onClick={() => armAt(s.entry, `Buy ${s.label}`)}>Alert me at {formatGpFull(s.entry)}</Btn></div>
      </div>
    );
  };

  const renderPattern = (p: PatternHit) =>
    p.dir === "bear" ? (
      <div className="rounded-md border border-bad/30 bg-panel p-2 text-xs" data-testid="scan-pattern">
        <div className="flex flex-wrap items-center gap-2">
          <Chip tone="bad">warning</Chip>
          <span className="font-semibold text-rytext">{p.kind}</span>
          <span className="text-muted">{p.note}</span>
        </div>
        <p className="mono mt-1 text-muted">Bearish if price breaks <b className="text-rytext">{formatGpFull(p.entry)}</b>; the pattern points at <b className="text-bad">{formatGpFull(p.target)}</b>. Not a buy: if you hold this item, consider that level.</p>
        <div className="mt-1"><Btn onClick={() => add(patternDrawings(p, ctx))}>Draw warning level</Btn></div>
      </div>
    ) : (
      <div className="rounded-md border border-border bg-panel p-2 text-xs" data-testid="scan-pattern">
        <div className="flex flex-wrap items-center gap-2">
          <Chip tone="good">bullish</Chip>
          <span className="font-semibold text-rytext">{p.kind}</span>
          <Chip>R:R {p.rr.toFixed(2)}</Chip>
          <span className="text-muted">{p.note}</span>
        </div>
        <div className="mono mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-muted">
          <span>Trigger <b className="text-rytext">{formatGpFull(p.entry)}</b></span>
          <span>Stop <b className="text-bad">{formatGpFull(p.stop)}</b></span>
          <span>Target <b className="text-ok">{formatGpFull(p.target)}</b></span>
        </div>
        <div className="mt-1"><Btn onClick={() => add(patternDrawings(p, ctx))}>Draw on chart</Btn></div>
      </div>
    );

  const renderLevel = (l: Level) => (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-md border border-border bg-panel px-2 py-1.5 text-xs" data-testid="scan-level">
      <span className="mono text-rytext">{formatGpFull(l.price)}</span>
      <span className="text-muted">{l.label}</span>
      <Chip tone={(l.conf?.count ?? 0) >= 3 ? "good" : "muted"}>{l.conf?.count ?? 1} reason{(l.conf?.count ?? 1) === 1 ? "" : "s"}</Chip>
      {l.kind === "sr" ? <Chip>{l.taps ?? 0} taps</Chip> : null}
      <span className="text-muted">{pctFmt(distPct(l.price, price))}</span>
      <Btn onClick={() => add(l.kind === "sr" ? [zoneDrawing(l, result.pct / 2, ctx), ...levelDrawings([l], ctx)] : levelDrawings([l], ctx))}>Draw</Btn>
      <Btn onClick={() => armAt(l.price, l.label)}>Alert</Btn>
    </div>
  );

  const renderStruct = (st: Structure) => (
    <div className="rounded-md border border-border bg-panel p-2 text-xs" data-testid="scan-structure">
      <div className="flex flex-wrap items-center gap-2">
        <Chip tone={st.dir === "bull" ? "good" : st.dir === "bear" ? "bad" : "muted"}>{st.dir === "bull" ? "bullish" : st.dir === "bear" ? "bearish" : "neutral"}</Chip>
        <span className="font-semibold text-rytext">{st.label}</span>
        <Chip>{st.touches} touches</Chip>
      </div>
      <div className="mono mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-muted">
        <span>Upper rail <b className="text-rytext">{formatGpFull(st.res.to.price)}</b></span>
        <span>Lower rail <b className="text-rytext">{formatGpFull(st.sup.to.price)}</b></span>
        <span>Break up target <b className="text-ok">{formatGpFull(st.upTarget)}</b></span>
        <span>Break down target <b className="text-bad">{formatGpFull(st.downTarget)}</b></span>
      </div>
      <div className="mt-1"><Btn onClick={() => add(structureDrawings(st, ctx))}>Draw rails + center</Btn></div>
    </div>
  );

  const renderLine = (tl: TrendLine) => (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-md border border-border bg-panel px-2 py-1.5 text-xs" data-testid="scan-trendline">
      <span className="text-rytext">{tl.label}</span>
      <span className="mono text-muted">now {formatGpFull(tl.to.price)}</span>
      <Btn onClick={() => add([trendLineDrawing(tl, ctx)])}>Draw</Btn>
    </div>
  );

  const bestSignal = result.best?.kind === "signal" ? result.best.signal : null;
  const bestPattern = result.best?.kind === "pattern" ? result.best.pattern : null;

  return (
    <div className="space-y-2 rounded-lg border border-border bg-panel2/40 p-3" data-testid="scan-panel">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-semibold text-rytext">Pattern scan</span>
        <Chip>{tf.label} · {tf.candle} candles</Chip>
        <Chip>swing {pctFmt(result.pct)}</Chip>
        <span className="ml-auto flex gap-2">
          <Btn primary onClick={() => dispatch({ type: "upsertMany", removePrefix: SCAN_PREFIX, items: bestSetupDrawings(result, ctx, bundleOptions(settings)) })}>Draw best setups</Btn>
          <Btn disabled={scanCount === 0} onClick={() => dispatch({ type: "removePrefix", prefix: SCAN_PREFIX })}>Clear scan drawings ({scanCount})</Btn>
        </span>
      </div>
      {tfBacktest ? (
        <div
          className={`rounded-md border p-2 text-xs ${tfBacktest.stat.avgReturnPct < 0 ? "border-bad/40 bg-bad/5" : "border-ok/40 bg-ok/5"}`}
          data-testid="scan-backtest"
        >
          <p className="text-rytext">
            <b>Backtest{tfBacktest.approx ? ` (${tfBacktest.basis} charts, the closest replayed)` : ""}:</b> buy ideas like these won{" "}
            <b>{tfBacktest.stat.winPct}%</b> of the time (break-even needs {tfBacktest.stat.breakevenWinPct}%) and returned{" "}
            <b className={tfBacktest.stat.avgReturnPct >= 0 ? "text-ok" : "text-bad"}>{signedPct(tfBacktest.stat.avgReturnPct)}</b> per trade after the 2% tax.
          </p>
          <p className="mt-0.5 text-muted">
            {tfBacktest.stat.avgReturnPct < 0
              ? "Chart levels read the chart; they have not been a profit signal. Use the ideas as a map of support and resistance, not as a reason to buy."
              : "Past results do not guarantee future ones."}{" "}
            Replayed on {BACKTEST_META.items} busy items, {BACKTEST_META.ideas.toLocaleString("en-US")} ideas, {BACKTEST_META.generated}.
          </p>
          {tfBacktest.stat.avgReturnPct < 0 ? (
            <p className="mt-0.5 text-muted" data-testid="scan-backtest-pointer">
              The <Link href="/dumps" className="text-accent hover:underline">Dumps</Link> and <Link href="/dip" className="text-accent hover:underline">Dips</Link> lists have a better replay record (held 4 to 24 hours).
            </p>
          ) : null}
        </div>
      ) : null}
      {scanCount > 0 ? (
        <p className="text-[11px] text-muted" data-testid="scan-drawn-summary">
          On the chart: {describeScanDrawings(drawings)}. Lines start at the newest bar, so scroll right to see the projections.
        </p>
      ) : null}
      {result.pctRaised ? (
        <p className="text-[11px] text-yellow-400">
          This item&apos;s typical buy/sell spread is {pctFmt(result.spreadPct)}, so the swing size was raised to {pctFmt(result.pct)} to avoid treating spread noise as swings.
        </p>
      ) : null}
      {tf.note ? <p className="text-[11px] text-muted">{tf.note}</p> : null}

      <Section title="Right now" defaultOpen>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Chip tone={biasTone}>{biasLabel}</Chip>
          {result.L.regime.label ? <Chip tone={result.L.regime.label === "trending" ? "good" : result.L.regime.label === "choppy" ? "warn" : "muted"}>{result.L.regime.label} (ER {(result.L.regime.er ?? 0).toFixed(2)})</Chip> : null}
          {result.L.overext !== null ? <Chip tone={Math.abs(result.L.overext) > 2 ? "warn" : "muted"}>{result.L.overext >= 0 ? "+" : ""}{result.L.overext.toFixed(1)} ATR from EMA 20</Chip> : null}
          <Chip>{result.bars.length} bars</Chip>
        </div>
        <div className="mono grid gap-1 text-xs text-muted sm:grid-cols-2">
          <span>Next resistance: {result.nearestAbove ? <b className="text-rytext">{formatGpFull(result.nearestAbove.price)} ({pctFmt(distPct(result.nearestAbove.price, price))})</b> : "none with 2+ reasons"}</span>
          <span>Next support: {result.nearestBelow ? <b className="text-rytext">{formatGpFull(result.nearestBelow.price)} ({pctFmt(distPct(result.nearestBelow.price, price))})</b> : "none with 2+ reasons"}</span>
        </div>
        {result.mtf.reads.length > 1 ? (
          <div className="flex flex-wrap items-center gap-2 text-xs" data-testid="scan-mtf">
            <span className="text-muted">Higher timeframes</span>
            {result.mtf.reads.filter((r) => r.label !== "Current").map((r) => (
              <Chip key={r.label} tone={r.bias === "up" ? "good" : r.bias === "down" ? "bad" : "muted"}>{r.label} {r.bias === "up" ? "▲ up" : r.bias === "down" ? "▼ down" : "no trend"}</Chip>
            ))}
            {result.mtf.bias ? <span className="text-muted">{result.mtf.agree} of {result.mtf.reads.length - 1} agree with the current trend{result.mtf.agree >= 2 ? " (+1 reason on ideas)" : ""}</span> : null}
          </div>
        ) : null}
        {bestSignal ? renderSignal(bestSignal, 0) : null}
        {bestPattern ? renderPattern(bestPattern) : null}
        {!bestSignal && !bestPattern ? <p className="text-xs text-muted">No buy setup right now{result.watch ? `: watching ${result.watch.label} at ${formatGpFull(result.watch.price)}` : ""}.</p> : null}
      </Section>

      <Section title="Trade ideas" count={signals.length} grid>
        {signals.length ? signals.map((s, i) => <div key={`${i}-${s.kind}-${Math.round(s.entry)}`}>{renderSignal(s, i)}</div>) : <p className="text-xs text-muted sm:col-span-full">Nothing passes the filters.</p>}
      </Section>
      <Section title="Patterns found" count={patterns.length} grid>
        {patterns.length ? patterns.map((p, i) => <div key={`${i}-${p.kind}-${p.t0}`}>{renderPattern(p)}</div>) : <p className="text-xs text-muted sm:col-span-full">No double top/bottom or head &amp; shoulders at this swing size.</p>}
      </Section>
      <Section title="Levels, ranked by reasons" count={levels.length} grid>
        {levels.map((l, i) => <div key={`${i}-${l.kind}-${Math.round(l.price)}`}>{renderLevel(l)}</div>)}
        <div className="sm:col-span-full"><Btn onClick={() => add(levelDrawings(levels.filter((l) => (l.conf?.count ?? 0) >= 2).slice(0, 6), ctx))}>Draw top levels (2+ reasons)</Btn></div>
      </Section>
      <Section title="Structures (wedges, triangles, channels)" count={result.L.structs.length} grid>
        {result.L.structs.length ? result.L.structs.map((st, i) => <div key={`${i}-${st.base}-${st.from}`}>{renderStruct(st)}</div>) : <p className="text-xs text-muted sm:col-span-full">No converging/diverging structure with enough touches.</p>}
      </Section>
      <Section title="Trend lines (3+ touches)" count={result.L.lines.length} grid>
        {result.L.lines.length ? result.L.lines.map((tl, i) => <div key={`${i}-${tl.type}-${tl.from.t}`}>{renderLine(tl)}</div>) : <p className="text-xs text-muted sm:col-span-full">No line with three touches yet.</p>}
      </Section>
      <Section title="Price alerts" count={alerts.length}>
        {alerts.length ? (
          alerts.map((a) => (
            <div key={a.id} className="flex flex-wrap items-center gap-2 text-xs" data-testid="scan-alert">
              <span className="mono w-24 text-rytext">{formatGpFull(a.price)}</span>
              <span className="text-muted">{a.label} · when price goes {a.side}</span>
              <Btn onClick={() => writeAlerts(readAlerts().filter((x) => x.id !== a.id))}>Remove</Btn>
            </div>
          ))
        ) : (
          <p className="text-xs text-muted">Press &quot;Alert&quot; on a level or idea. It fires once when price reaches it (shown above the chart, and as a browser notification if you allow them).</p>
        )}
      </Section>
      <Section title="Self-tracked accuracy" count={history.filter((h) => h.status === "win" || h.status === "loss").length}>
        {(() => {
          const stats = aggregate(history);
          const kinds = Object.keys(stats).sort((a, b) => stats[b].wins + stats[b].losses - (stats[a].wins + stats[a].losses));
          const pending = history.filter((h) => h.status === "pending").length;
          return (
            <>
              <p className="text-xs text-muted">Every buy idea shown here is logged and checked against the candles that follow (entry fills first, then stop or target). Once a kind has 8+ resolved ideas its score is nudged by its real win rate. {pending} pending.</p>
              {kinds.length ? (
                <div className="mono grid grid-cols-4 gap-x-3 gap-y-1 text-xs text-muted" data-testid="scan-stats">
                  <span className="text-rytext">Kind</span><span className="text-rytext">Wins / losses</span><span className="text-rytext">Win rate</span><span className="text-rytext">Score weight</span>
                  {kinds.map((k) => {
                    const n = stats[k].wins + stats[k].losses;
                    return (
                      <span key={k} className="contents">
                        <span>{k}</span><span>{stats[k].wins} / {stats[k].losses}</span><span>{((stats[k].wins / n) * 100).toFixed(0)}%</span><span>x{weightFor(stats[k]).toFixed(2)}{n < 8 ? " (neutral: <8)" : ""}</span>
                      </span>
                    );
                  })}
                </div>
              ) : (
                <p className="text-xs text-muted">No resolved ideas yet.</p>
              )}
              <Btn disabled={history.length === 0} onClick={() => writeHistory([])}>Reset tracking</Btn>
            </>
          );
        })()}
      </Section>
      {settingsBlock}
      <p className="text-[11px] leading-4 text-muted">
        Ported from the TradingView Pattern Assistant. GE data has no true OHLC (bars use buy = low, sell = high). Ideas are probabilities, not promises, and profits are quoted after the 2% GE tax.
      </p>
    </div>
  );
}
