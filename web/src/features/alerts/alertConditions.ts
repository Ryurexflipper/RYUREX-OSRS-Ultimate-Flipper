import type { AlertRow } from "@/lib/schemas/alerts";

/** The conditions the engine can evaluate (see `_alert_conditions_met` in the engine), with the operator each uses. */
export const ALERT_FIELDS = [
  { field: "buy", op: "<=", label: "Buy price", symbol: "≤" },
  { field: "sell", op: ">=", label: "Sell price", symbol: "≥" },
  { field: "margin", op: ">=", label: "Margin", symbol: "≥" },
  { field: "profit", op: ">=", label: "Potential profit", symbol: "≥" },
] as const;

export type AlertField = (typeof ALERT_FIELDS)[number]["field"];

/** The desktop apps store their two prices under these names, and only read these names back. */
const DESKTOP_NAMES: Record<string, AlertField> = { buy_price: "buy", sell_price: "sell" };

function knownField(name: string): string {
  return DESKTOP_NAMES[name] ?? name;
}

/** Made in a desktop app: there each price counts on its own. */
export function isDesktopAlert(row: AlertRow): boolean {
  return String((row as { id?: unknown }).id ?? "").startsWith("item-") || (row.conditions ?? []).some((c) => c.field in DESKTOP_NAMES);
}

export function isPluginAlert(row: AlertRow): boolean {
  return String((row as { id?: unknown }).id ?? "").startsWith("plugin-");
}

/** Value of one condition, falling back to the older min_margin_gp / min_profit_gp fields. Null when not set. */
export function conditionValue(row: AlertRow, field: AlertField): number | null {
  const cond = (row.conditions ?? []).find((c) => knownField(c.field) === field);
  if (cond) return Number(cond.value) || 0;
  if (!(row.conditions ?? []).length) {
    const legacy = (row as Record<string, unknown>)[field === "margin" ? "min_margin_gp" : field === "profit" ? "min_profit_gp" : ""];
    if (typeof legacy === "number" && legacy > 0) return legacy;
  }
  return null;
}

/** Row with one condition set (or cleared when value is null), keeping the others and any older min_* values. */
export function setConditionValue(row: AlertRow, field: AlertField, value: number | null): AlertRow {
  const current = new Map<string, number>();
  for (const f of ALERT_FIELDS) {
    const v = conditionValue(row, f.field);
    if (v !== null) current.set(f.field, v);
  }
  if (value === null) current.delete(field);
  else current.set(field, value);
  const known = new Set<string>(ALERT_FIELDS.map((f) => f.field));
  const others = (row.conditions ?? []).filter((c) => !known.has(knownField(c.field)));
  const desktop = isDesktopAlert(row);
  const stored = (f: AlertField) => (desktop && (f === "buy" || f === "sell") ? `${f}_price` : f);
  const conditions = [
    ...ALERT_FIELDS.filter((f) => current.has(f.field)).map((f) => ({ field: stored(f.field), op: f.op, value: current.get(f.field) as number })),
    ...others,
  ];
  return { ...row, conditions };
}

/** Conditions outside the four known ones, as readable text (nothing is hidden). */
export function otherConditions(row: AlertRow): string[] {
  const known = new Set<string>(ALERT_FIELDS.map((f) => f.field));
  return (row.conditions ?? []).filter((c) => !known.has(knownField(c.field)))
    .map((c) => (c.field === "volume_spike" ? "Volume spike" : `${c.field} ${c.op} ${formatNum(c.value)}`));
}

function formatNum(v: number) {
  return Math.round(v).toLocaleString("en-US");
}
