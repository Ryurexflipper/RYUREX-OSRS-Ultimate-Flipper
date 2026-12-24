"use client";

import { useEffect, useState } from "react";
import { Download, LoaderCircle } from "lucide-react";
import { getConfig, saveConfig } from "@/lib/api/dashboard";
import type { AppConfig } from "@/lib/schemas/config";
import { useOperatorUnlocked } from "@/lib/hooks/useOperatorUnlocked";

export function TradingAlertsPanel() {
  const { readOnly } = useOperatorUnlocked();
  const [tradingDraft, setTradingDraft] = useState<AppConfig | null>(null);
  const [tradingLoading, setTradingLoading] = useState(true);
  const [tradingMessage, setTradingMessage] = useState("");
  const [tradingSaving, setTradingSaving] = useState(false);

  const loading = tradingLoading && !readOnly;

  useEffect(() => {
    if (readOnly) {
      return;
    }
    let cancelled = false;
    getConfig()
      .then((data) => {
        if (!cancelled) {
          setTradingDraft((data as AppConfig) ?? null);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setTradingMessage("Failed to load config.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setTradingLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [readOnly]);

  return (
    <fieldset disabled={readOnly} className="min-w-0 border-0 p-0">
      {readOnly ? (
        <p className="mt-5 rounded-xl border border-border bg-panel p-3 text-xs text-muted">
          Trading &amp; Alerts is read-only: login or a VPS API key is required to edit it.
        </p>
      ) : null}
      <div className="mt-5 rounded-[1.5rem] border border-border bg-panel p-5 shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <p className="text-sm font-semibold text-rytext">Trading &amp; Alerts</p>
            <p className="text-xs text-muted">Configure trading thresholds, Discord alerts, and data collection.</p>
          </div>
        </div>

        {loading ? (
          <div className="flex items-center justify-center py-6">
            <LoaderCircle size={18} className="animate-spin text-muted" />
          </div>
        ) : (
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            <section data-testid="group-trading" className="flex flex-col gap-2 rounded-xl border border-border bg-panel p-3">
              <p className="text-[10px] font-semibold uppercase tracking-widest text-muted">Trading Thresholds</p>
              <div className="flex flex-wrap gap-3">
                <label className="flex flex-col gap-1 text-xs text-muted">
                  Min Profit (GP)
                  <span className="flex items-center gap-1">
                    <input
                      type="number"
                      value={tradingDraft?.min_profit ?? 0}
                      onChange={(e) => setTradingDraft((d) => ({ ...(d ?? {}), min_profit: parseInt(e.target.value) || 0 }) as AppConfig)}
                      className="w-28 rounded-md border border-border bg-panel px-2 py-1 text-sm text-rytext outline-none"
                    />
                    <span>gp</span>
                  </span>
                </label>
                <label className="flex flex-col gap-1 text-xs text-muted">
                  Min ROI (%)
                  <span className="flex items-center gap-1">
                    <input
                      type="number"
                      step="0.1"
                      value={tradingDraft?.min_roi ?? 0}
                      onChange={(e) => setTradingDraft((d) => ({ ...(d ?? {}), min_roi: parseFloat(e.target.value) || 0 }) as AppConfig)}
                      className="w-20 rounded-md border border-border bg-panel px-2 py-1 text-sm text-rytext outline-none"
                    />
                    <span>%</span>
                  </span>
                </label>
                <label className="flex flex-col gap-1 text-xs text-muted">
                  Bank Stack (GP)
                  <span className="flex items-center gap-1">
                    <input
                      type="number"
                      value={tradingDraft?.bank_gp ?? 0}
                      onChange={(e) => setTradingDraft((d) => ({ ...(d ?? {}), bank_gp: parseInt(e.target.value) || 0 }) as AppConfig)}
                      className="w-32 rounded-md border border-border bg-panel px-2 py-1 text-sm text-rytext outline-none"
                    />
                    <span>gp</span>
                  </span>
                </label>
              </div>
            </section>

            <section data-testid="group-data" className="flex flex-col gap-2 rounded-xl border border-border bg-panel p-3">
              <p className="text-[10px] font-semibold uppercase tracking-widest text-muted">Data Collection</p>
              <label className="flex items-center gap-2 text-xs text-muted">
                <input
                  type="checkbox"
                  checked={!!tradingDraft?.collect_ts_enabled}
                  onChange={(e) => setTradingDraft((d) => ({ ...(d ?? {}), collect_ts_enabled: e.target.checked }) as AppConfig)}
                  className="h-4 w-4 accent-brand"
                />
                Collect Historical Data (5-min background thread)
              </label>
            </section>

            <section data-testid="group-discord" className="flex flex-col gap-2 rounded-xl border border-border bg-panel p-3 md:col-span-2 xl:col-span-1">
              <p className="text-[10px] font-semibold uppercase tracking-widest text-muted">Discord Notifications</p>
              <label className="flex items-center gap-2 text-xs text-muted">
                <input
                  type="checkbox"
                  checked={!!tradingDraft?.discord_enabled}
                  onChange={(e) => setTradingDraft((d) => ({ ...(d ?? {}), discord_enabled: e.target.checked }) as AppConfig)}
                  className="h-4 w-4 accent-brand"
                />
                Enable Discord
              </label>
              <fieldset
                disabled={!tradingDraft?.discord_enabled}
                data-testid="discord-options"
                className={`flex min-w-0 flex-col gap-2 border-0 p-0 ${tradingDraft?.discord_enabled ? "" : "opacity-50"}`}
              >
                <label className="flex flex-col gap-1 text-xs text-muted">
                  Dump Alert Channel ID
                  <input
                    value={tradingDraft?.dump_alert_channel_id ?? ""}
                    onChange={(e) => setTradingDraft((d) => ({ ...(d ?? {}), dump_alert_channel_id: e.target.value }) as AppConfig)}
                    className="w-56 max-w-full rounded-md border border-border bg-panel px-2 py-1 text-sm text-rytext outline-none"
                  />
                </label>
                <label className="flex items-center gap-2 text-xs text-muted">
                  <input
                    type="checkbox"
                    checked={!!tradingDraft?.discord_price_alerts}
                    onChange={(e) => setTradingDraft((d) => ({ ...(d ?? {}), discord_price_alerts: e.target.checked }) as AppConfig)}
                    className="h-4 w-4 accent-brand"
                  />
                  Price Alerts
                </label>
                <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
                  <input
                    type="checkbox"
                    checked={!!tradingDraft?.notify_potions}
                    onChange={(e) => setTradingDraft((d) => ({ ...(d ?? {}), notify_potions: e.target.checked }) as AppConfig)}
                    className="h-4 w-4 accent-brand"
                  />
                  <span>Notify Potions</span>
                  <span className="ml-auto">Threshold (K GP):</span>
                  <input
                    type="number"
                    value={Math.round(((tradingDraft?.potions_value ?? 200000)) / 1000)}
                    onChange={(e) => setTradingDraft((d) => ({ ...(d ?? {}), potions_value: (parseInt(e.target.value) || 0) * 1000 }) as AppConfig)}
                    className="w-20 rounded-md border border-border bg-panel px-2 py-1 text-sm text-rytext outline-none"
                  />
                </div>
                <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
                  <input
                    type="checkbox"
                    checked={!!tradingDraft?.notify_saplings}
                    onChange={(e) => setTradingDraft((d) => ({ ...(d ?? {}), notify_saplings: e.target.checked }) as AppConfig)}
                    className="h-4 w-4 accent-brand"
                  />
                  <span>Notify Saplings</span>
                  <span className="ml-auto">Threshold (K GP):</span>
                  <input
                    type="number"
                    value={Math.round(((tradingDraft?.saplings_value ?? 400000)) / 1000)}
                    onChange={(e) => setTradingDraft((d) => ({ ...(d ?? {}), saplings_value: (parseInt(e.target.value) || 0) * 1000 }) as AppConfig)}
                    className="w-20 rounded-md border border-border bg-panel px-2 py-1 text-sm text-rytext outline-none"
                  />
                </div>
                <label className="flex flex-col gap-1 text-xs text-muted">
                  Conversion Cooldown (min)
                  <span className="flex items-center gap-1">
                    <input
                      type="number"
                      value={tradingDraft?.conversion_alert_cooldown ?? 30}
                      onChange={(e) => setTradingDraft((d) => ({ ...(d ?? {}), conversion_alert_cooldown: parseInt(e.target.value) || 0 }) as AppConfig)}
                      className="w-20 rounded-md border border-border bg-panel px-2 py-1 text-sm text-rytext outline-none"
                    />
                    <span>min</span>
                  </span>
                </label>
              </fieldset>
            </section>
          </div>
        )}

        <div className="mt-3 flex items-center justify-end gap-3">
          {tradingMessage ? <span className="text-xs text-muted">{tradingMessage}</span> : null}
          <button
            type="button"
            disabled={tradingSaving || loading || !tradingDraft}
            onClick={() => {
              if (!tradingDraft) return;
              setTradingSaving(true);
              setTradingMessage("");
              saveConfig(tradingDraft)
                .then(() => setTradingMessage("Saved."))
                .catch(() => setTradingMessage("Save failed."))
                .finally(() => setTradingSaving(false));
            }}
            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-panel px-3 py-2 text-xs font-semibold text-rytext transition hover:border-accent disabled:cursor-not-allowed disabled:opacity-50"
          >
            {tradingSaving ? <LoaderCircle size={12} className="animate-spin" /> : <Download size={12} />}
            Save Config
          </button>
        </div>
      </div>
    </fieldset>
  );
}
