"use client";

import { useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { ItemIconImg } from "@/components/shared/ItemIconImg";
import { Shell } from "@/components/layout/Shell";
import { Skeleton } from "@/components/ui/skeleton";
import { useAlerts } from "@/hooks/useAlerts";
import { TradingAlertsPanel } from "@/features/favorites/TradingAlertsPanel";
import { usePluginLists } from "@/hooks/usePluginLists";
import { useMyLimits } from "@/hooks/useMyLimits";
import { deletePluginAlert, setItemAlerts } from "@/lib/api/dashboard";
import { type AlertRow } from "@/lib/schemas/alerts";
import { formatAge, formatGP } from "@/lib/utils/format";
import { ItemLink } from "@/components/shared/ItemLink";
import { useItemList } from "@/features/items/useItemList";
import { searchItems } from "@/components/layout/searchItems";
import { ALERT_FIELDS, conditionValue, isPluginAlert, otherConditions, setConditionValue } from "./alertConditions";

/** What the RuneLite plugin keeps on your account: shown here so every device agrees. Edit it in the plugin or the desktop app. */
function PluginListsSection() {
  const { data } = usePluginLists();
  const watch = data?.watch ?? [];
  if (!data || data.status === "forbidden" || watch.length === 0) return null;
  return (
    <section className="mt-5 rounded-[1.5rem] border border-border bg-panel p-5 shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
      <h2 className="text-lg font-bold tracking-tight">Plugin watchlist</h2>
      <p className="mt-1 text-xs text-muted">
        Synced with your account. Items you watch in the RuneLite plugin. Their price alerts are in the table above.
      </p>
      <div className="mt-4 grid gap-4">
        <div className="rounded-2xl border border-border bg-panel-2 p-3">
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Watchlist ({watch.length})</h3>
          {watch.length === 0 ? (
            <p className="text-sm text-muted">None.</p>
          ) : (
            <ul className="space-y-1 text-sm">
              {watch.map((w) => (
                <li key={`w-${w.id}`} className="flex items-center justify-between gap-2">
                  <span className="font-medium text-text">{w.name || `Item ${w.id}`}</span>
                  <span className="text-muted">
                    {w.buy > 0 ? `saved at ${w.buy.toLocaleString()} / ${w.sell.toLocaleString()}` : ""}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </section>
  );
}

const INPUT = "w-28 rounded-lg border border-border bg-panel px-2 py-1 text-right text-sm text-text outline-none";

function ItemPicker({ onPick }: { onPick: (item: { item_id: number; name: string }) => void }) {
  const { data: itemList } = useItemList();
  const [query, setQuery] = useState("");
  const results = useMemo(() => searchItems(itemList ?? [], query, 8), [itemList, query]);
  return (
    <div className="relative">
      <input
        aria-label="Search item"
        placeholder="Search item…"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        className="w-64 rounded-lg border border-border bg-panel px-3 py-1.5 text-sm text-text outline-none"
      />
      {results.length > 0 ? (
        <ul role="listbox" className="absolute z-20 mt-1 max-h-64 w-64 overflow-auto rounded-lg border border-border bg-panel-2 shadow-lg">
          {results.map((item) => (
            <li key={item.item_id}>
              <button
                type="button"
                role="option"
                aria-selected={false}
                onClick={() => { onPick(item); setQuery(""); }}
                className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-sm text-text hover:bg-hover-bg"
              >
                <ItemIconImg itemId={item.item_id} size={18} />
                {item.name}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

function AddAlertForm({ onAdd, allowedFields }: { onAdd: (row: AlertRow) => void; allowedFields: string[] | null }) {
  const [item, setItem] = useState<{ item_id: number; name: string } | null>(null);
  const [values, setValues] = useState<Record<string, string>>({});
  const parsed = ALERT_FIELDS.filter((f) => allowedFields === null || allowedFields.includes(f.field))
    .map((f) => ({ f, v: Number((values[f.field] ?? "").replace(/,/g, "")) })).filter(({ v }) => v > 0);
  const canAdd = item !== null && parsed.length > 0;

  function submit() {
    if (!item || parsed.length === 0) return;
    onAdd({
      id: `web-${item.item_id}-${Date.now()}`,
      item_id: item.item_id,
      item_name: item.name,
      name: item.name,
      enabled: true,
      conditions: parsed.map(({ f, v }) => ({ field: f.field, op: f.op, value: v })),
    } as AlertRow);
    setItem(null);
    setValues({});
  }

  return (
    <div className="mb-4 flex flex-wrap items-end gap-3 rounded-2xl border border-border bg-panel-2 p-3">
      <div>
        <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted">Item</div>
        {item ? (
          <div className="flex items-center gap-2 text-sm font-medium text-text">
            <ItemIconImg itemId={item.item_id} size={18} />
            {item.name}
            <button type="button" onClick={() => setItem(null)} className="text-xs text-muted hover:text-text">change</button>
          </div>
        ) : (
          <ItemPicker onPick={setItem} />
        )}
      </div>
      {ALERT_FIELDS.map((f) => {
        const locked = allowedFields !== null && !allowedFields.includes(f.field);
        return (
        <label key={f.field} className="text-xs font-semibold uppercase tracking-wide text-muted" title={locked ? "This condition is not available." : undefined}>
          <span className="mb-1 block">{f.label} {f.symbol}{locked ? " (locked)" : ""}</span>
          <input
            type="number"
            min={0}
            disabled={locked}
            aria-label={`New ${f.label} ${f.symbol}`}
            value={values[f.field] ?? ""}
            onChange={(event) => setValues((cur) => ({ ...cur, [f.field]: event.target.value }))}
            className={`${INPUT}${locked ? " opacity-40" : ""}`}
          />
        </label>
        );
      })}
      <button
        type="button"
        onClick={submit}
        disabled={!canAdd}
        className="inline-flex items-center gap-1 rounded-xl border border-border bg-panel px-3 py-2 text-xs text-text hover:bg-hover-bg disabled:opacity-50"
      >
        <Plus size={14} /> Add alert
      </button>
    </div>
  );
}

export const DISCORD_INVITE_URL = "https://discord.gg/kYqgq2uDvB";

export function AlertsClient() {
  const { data, isFetching, isLoading, refetch } = useAlerts();
  const { data: pluginLists } = usePluginLists();
  const { data: limits } = useMyLimits();
  const allowedFields = limits?.allowed_condition_fields ?? null;
  const queryClient = useQueryClient();
  const [deleteMsg, setDeleteMsg] = useState<string | null>(null);
  const cutoverBlocked = data?.status === "forbidden";
  // Edits are kept as a draft until "Save to VPS"; the server list is shown while there is no draft.
  const [draft, setDraft] = useState<AlertRow[] | null>(null);
  // Alerts the RuneLite plugin owns (id "plugin-<item>") are listed too but edited in the plugin; they are kept
  // untouched when this list is saved. Plugin alerts not yet mirrored into the account list are shown from the plugin lists.
  const serverAlerts = data?.alerts ?? [];
  const pluginOwned = serverAlerts.filter(isPluginAlert);
  const editable = serverAlerts.filter((row) => !isPluginAlert(row));
  const alerts = draft ?? editable;
  const shownPlugin = useMemo(() => {
    const have = new Set(pluginOwned.map((r) => String((r as { id?: unknown }).id)));
    const extra: AlertRow[] = [];
    for (const a of pluginLists?.alerts ?? []) {
      const id = `plugin-${a.id}`;
      if (have.has(id)) continue;
      const field = a.kind === "buy_below" ? "buy" : a.kind === "sell_above" ? "sell" : a.kind === "margin_above" ? "margin" : null;
      if (!field) continue;
      const op = field === "buy" ? "<=" : ">=";
      extra.push({ id, item_id: a.id, item_name: a.name || `Item ${a.id}`, name: a.name || `Item ${a.id}`, enabled: true, conditions: [{ field, op, value: a.value }] } as AlertRow);
    }
    return [...pluginOwned, ...extra];
  }, [pluginOwned, pluginLists]);
  const dirty = draft !== null;
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState<string | null>(null);
  const [limitRejected, setLimitRejected] = useState(false);

  function updateRow(index: number, change: (row: AlertRow) => AlertRow) {
    setDraft((current) => (current ?? editable).map((row, i) => (i === index ? change(row) : row)));
  }

  function removeRow(index: number) {
    const row = alerts[index];
    const label = row?.item_name ?? row?.name ?? "this item";
    if (typeof window !== "undefined" && !window.confirm(`Remove the alert for ${label}?`)) return;
    setDraft((current) => (current ?? editable).filter((_, i) => i !== index));
  }

  async function removePluginAlert(alert: AlertRow) {
    const label = alert.item_name ?? alert.name ?? "this item";
    if (typeof window !== "undefined" && !window.confirm(`Remove the plugin alert for ${label}? It is removed in the plugin and desktop app too.`)) return;
    const itemId = Number(alert.item_id ?? String(alert.id ?? "").replace(/^plugin-/, ""));
    if (!Number.isFinite(itemId) || itemId <= 0) return;
    setDeleteMsg(null);
    try {
      await deletePluginAlert(itemId);
      setDeleteMsg("Removed ✓");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["alerts"] }),
        queryClient.invalidateQueries({ queryKey: ["plugin-lists"] }),
      ]);
    } catch {
      setDeleteMsg("Could not remove the alert, try again");
    } finally {
      setTimeout(() => setDeleteMsg(null), 3000);
    }
  }

  function addRow(row: AlertRow) {
    setDraft((current) => [...(current ?? editable), row]);
  }

  async function handleSave() {
    setSaving(true);
    setSaveMsg(null);
    setLimitRejected(false);
    try {
      if (cutoverBlocked) {
        setSaveMsg("Sign in to sync");
        return;
      }
      await setItemAlerts([...alerts, ...pluginOwned] as unknown as Array<Record<string, unknown>>);
      setSaveMsg("Saved ✓");
      setDraft(null);
      void refetch();
      void queryClient.invalidateQueries({ queryKey: ["my-limits"] });
    } catch (error) {
      // Role limit rejections carry a readable message from the server; show it as is.
      const message = error instanceof Error ? error.message : "";
      const code = (error as { code?: string } | null)?.code;
      if (code === "alert_limit" || code === "condition_not_allowed") setLimitRejected(true);
      setSaveMsg(message && !/^\d{3} /.test(message) ? message : "Network error");
    } finally {
      setSaving(false);
      setTimeout(() => setSaveMsg(null), 6000);
    }
  }

  function renderRow(alert: AlertRow, key: string, index: number | null) {
    const name = alert.item_name ?? alert.name ?? "";
    const readOnly = index === null;
    const others = otherConditions(alert);
    return (
      <tr key={key} className="border-t border-border/60 hover:bg-hover-bg transition-colors">
        <td className="px-3 py-2 font-medium text-text">
          <span className="inline-flex items-center gap-2">
            {alert.item_id ? <ItemIconImg itemId={alert.item_id} size={18} /> : null}
            {name ? <ItemLink name={name} className="text-text">{name}</ItemLink> : "—"}
          </span>
        </td>
        {ALERT_FIELDS.map((f) => {
          const v = conditionValue(alert, f.field);
          return (
            <td key={f.field} className="px-3 py-2 text-center">
              {readOnly ? (
                <span className={v === null ? "text-muted" : "text-text"}>{v === null ? "—" : formatGP(v)}</span>
              ) : (
                <input
                  type="number"
                  min={0}
                  aria-label={`${f.label} ${f.symbol} for ${name}`}
                  value={v ?? ""}
                  disabled={allowedFields !== null && !allowedFields.includes(f.field) && v === null}
                  placeholder="—"
                  onChange={(event) => {
                    const n = Number(event.target.value);
                    updateRow(index, (row) => setConditionValue(row, f.field, event.target.value === "" || n <= 0 ? null : n));
                  }}
                  className={INPUT}
                />
              )}
            </td>
          );
        })}
        <td className="px-3 py-2 text-center text-xs text-muted">{others.length ? others.join(", ") : "—"}</td>
        <td className="px-3 py-2 text-center text-xs text-muted">{readOnly ? "Plugin (values edited in plugin)" : "Account"}</td>
        <td className="px-3 py-2 text-center text-text">{alert.hits ?? 0}</td>
        <td className="px-3 py-2 text-center text-muted">{formatAge(alert.last_hit)}</td>
        <td className="px-3 py-2 text-center">
          <input
            type="checkbox"
            aria-label="Enabled"
            disabled={readOnly}
            checked={Boolean(alert.enabled)}
            onChange={(event) => { if (index !== null) updateRow(index, (row) => ({ ...row, enabled: event.target.checked })); }}
          />
        </td>
        <td className="px-3 py-2 text-center">
          <button
            type="button"
            aria-label={`Remove alert for ${name}`}
            onClick={() => (index === null ? void removePluginAlert(alert) : removeRow(index))}
            className="text-muted transition hover:text-bad"
          >
            <Trash2 size={14} />
          </button>
        </td>
      </tr>
    );
  }

  return (
    <Shell>
      <section className="mb-5 rounded-[1.5rem] border border-border bg-panel p-6 shadow-[0_14px_40px_rgba(0,0,0,0.24)]">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-3xl font-extrabold tracking-tight">Alerts</h1>
            <p className="mt-1 text-sm text-muted">
              {alerts.length + shownPlugin.length} configured{limits ? ` · ${limits.alerts_used} / ${limits.max_alerts ?? "unlimited"} alerts used` : ""}{limits && (limits.role_name || limits.label) ? <span className="ml-2 rounded-full border border-border bg-panel-2 px-2 py-0.5 text-xs text-text" data-testid="role-badge">{limits.role_name || limits.label}</span> : null}{dirty ? ", unsaved changes" : ""}{isFetching && <span className="ml-2">↻</span>}{deleteMsg && <span className="ml-2" role="status">{deleteMsg}</span>}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => { setDraft(null); void refetch(); }}
              disabled={isFetching || cutoverBlocked}
              className="rounded-xl border border-border bg-panel-2 px-3 py-2 text-xs text-muted hover:text-text disabled:opacity-50 transition-colors"
            >
              {cutoverBlocked ? "Sign in to sync" : isFetching ? "Loading…" : "Reload from VPS"}
            </button>
            <button
              onClick={handleSave}
              disabled={saving || cutoverBlocked || !dirty}
              className="rounded-xl border border-border bg-panel-2 px-3 py-2 text-xs text-muted hover:text-text disabled:opacity-50 transition-colors"
            >
              {cutoverBlocked ? "Sign in to save" : saving ? "Saving…" : saveMsg ?? (dirty ? "Save to VPS" : "Saved")}
            </button>
          </div>
        </div>
        {limitRejected ? (
          <p className="mt-3 text-sm text-muted" role="alert">
            This change is over the alert limit.
          </p>
        ) : null}
        {limits && limits.max_alerts !== null && limits.alerts_used >= limits.max_alerts - 1 ? (
          <div className="mt-4 rounded-xl border border-border bg-panel-2 p-3 text-sm text-muted" data-testid="limit-notice">
            <p>
              You&apos;ve used {limits.alerts_used} of {limits.max_alerts} alerts.
            </p>
            <p className="mt-1 text-xs">Check anytime in Discord with <code>!limits</code></p>
          </div>
        ) : null}
      </section>

      {cutoverBlocked ? (
        <section className="mb-5 rounded-[1.5rem] border border-border bg-panel p-4 text-sm text-muted shadow-[0_14px_40px_rgba(0,0,0,0.18)]">
          Sign in with your API key to sync alerts. They are stored per user.
        </section>
      ) : null}

      {isLoading ? (
        <Skeleton className="h-64 rounded-2xl bg-panel" />
      ) : (
        <section className="rounded-[1.5rem] border border-border bg-panel p-5 shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
          {cutoverBlocked ? null : <AddAlertForm onAdd={addRow} allowedFields={allowedFields} />}
          {alerts.length + shownPlugin.length === 0 ? (
            <p className="py-8 text-center text-sm text-muted">No alerts configured.</p>
          ) : (
            <div className="overflow-x-auto rounded-2xl border border-border bg-panel-2">
              <table className="w-full border-collapse text-sm">
                <thead>
                  <tr className="bg-panel text-xs font-semibold uppercase tracking-wide text-muted">
                    <th className="px-3 py-2 text-center">Item</th>
                    {ALERT_FIELDS.map((f) => (
                      <th key={f.field} className="px-3 py-2 text-center">{f.label} {f.symbol}</th>
                    ))}
                    <th className="px-3 py-2 text-center">Other</th>
                    <th className="px-3 py-2 text-center">Source</th>
                    <th className="px-3 py-2 text-center">Hits</th>
                    <th className="px-3 py-2 text-center">Last Hit</th>
                    <th className="px-3 py-2 text-center">Enabled</th>
                    <th className="px-3 py-2 text-center">Remove</th>
                  </tr>
                </thead>
                <tbody>
                  {alerts.map((alert, i) => renderRow(alert, `${alert.id || alert.item_name || "alert"}-${i}`, i))}
                  {shownPlugin.map((alert, i) => renderRow(alert, `plugin-${String((alert as { id?: unknown }).id)}-${i}`, null))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
      <section className="mt-5">
        <h2 className="mb-3 text-lg font-bold text-rytext">Discord &amp; server</h2>
        <TradingAlertsPanel />
      </section>
      <PluginListsSection />
    </Shell>
  );
}
