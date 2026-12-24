/**
 * Shared import/export for the blocklist and favorites lists. CSV (`item_id,name`) is the primary format because it is what the
 * desktop app exports; JSON is accepted in several shapes. Importing merges into the current list and skips duplicates.
 */

export type ListEntry = { id: number; name: string };
export type ListFormat = "csv" | "json";
export type MergeResult = { merged: ListEntry[]; added: ListEntry[]; skipped: number };

const ID_HEADERS = new Set(["item_id", "itemid", "id"]);
const NAME_HEADERS = new Set(["name", "item_name", "itemname", "item"]);
const JSON_LIST_KEYS = ["blocklist", "favorites", "favourites", "rows", "items", "list"];

function cleanEntry(id: unknown, name: unknown): ListEntry | null {
  const numeric = Number(id);
  const safeId = Number.isFinite(numeric) && numeric > 0 ? Math.trunc(numeric) : 0;
  const safeName = typeof name === "string" ? name.trim() : "";
  if (!safeId && !safeName) return null;
  return { id: safeId, name: safeName };
}

/** Splits one CSV text into rows of fields. Handles quotes, doubled quotes, CRLF/LF and a BOM. */
export function splitCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let field = "";
  let inQuotes = false;
  const src = text.replace(/^﻿/, "");
  for (let i = 0; i < src.length; i += 1) {
    const ch = src[i];
    if (inQuotes) {
      if (ch === '"') {
        if (src[i + 1] === '"') {
          field += '"';
          i += 1;
        } else {
          inQuotes = false;
        }
      } else {
        field += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === ",") {
      row.push(field);
      field = "";
    } else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && src[i + 1] === "\n") i += 1;
      row.push(field);
      field = "";
      if (row.some((cell) => cell.trim() !== "")) rows.push(row);
      row = [];
    } else {
      field += ch;
    }
  }
  row.push(field);
  if (row.some((cell) => cell.trim() !== "")) rows.push(row);
  return rows;
}

export function parseCsvEntries(text: string): ListEntry[] {
  const rows = splitCsv(text);
  if (!rows.length) return [];
  const header = rows[0].map((cell) => cell.trim().toLowerCase());
  let idCol = header.findIndex((cell) => ID_HEADERS.has(cell));
  let nameCol = header.findIndex((cell) => NAME_HEADERS.has(cell));
  let body = rows;
  if (idCol >= 0 || nameCol >= 0) {
    body = rows.slice(1);
  } else if (/^\d+$/.test(rows[0][0]?.trim() ?? "")) {
    // no header: "id,name" or "id" lines
    idCol = 0;
    nameCol = rows[0].length > 1 ? 1 : -1;
  } else {
    nameCol = 0;
  }
  const out: ListEntry[] = [];
  for (const cells of body) {
    const entry = cleanEntry(idCol >= 0 ? cells[idCol] : 0, nameCol >= 0 ? cells[nameCol] : "");
    if (entry) out.push(entry);
  }
  return out;
}

function entriesFromJsonValue(value: unknown): ListEntry[] {
  let list: unknown = value;
  if (list && typeof list === "object" && !Array.isArray(list)) {
    const record = list as Record<string, unknown>;
    const key = JSON_LIST_KEYS.find((candidate) => Array.isArray(record[candidate]));
    list = key ? record[key] : [];
  }
  if (!Array.isArray(list)) return [];
  const out: ListEntry[] = [];
  for (const raw of list) {
    let entry: ListEntry | null = null;
    if (typeof raw === "string") {
      entry = /^\d+$/.test(raw.trim()) ? cleanEntry(raw, "") : cleanEntry(0, raw);
    } else if (typeof raw === "number") {
      entry = cleanEntry(raw, "");
    } else if (raw && typeof raw === "object") {
      const record = raw as Record<string, unknown>;
      entry = cleanEntry(record.id ?? record.item_id ?? record.itemId, record.name ?? record.item_name ?? record.itemName);
    }
    if (entry) out.push(entry);
  }
  return out;
}

export function parseJsonEntries(text: string): ListEntry[] {
  try {
    return entriesFromJsonValue(JSON.parse(text.replace(/^﻿/, "")) as unknown);
  } catch {
    return [];
  }
}

export function formatFromFilename(name: string): ListFormat | null {
  const lower = name.toLowerCase();
  if (lower.endsWith(".csv")) return "csv";
  if (lower.endsWith(".json")) return "json";
  return null;
}

/** Picks the parser from the file name; falls back to sniffing the first character when the extension is unknown. */
export function parseListText(text: string, filename = ""): ListEntry[] {
  const format = formatFromFilename(filename) ?? (/^\s*[[{]/.test(text.replace(/^﻿/, "")) ? "json" : "csv");
  return format === "json" ? parseJsonEntries(text) : parseCsvEntries(text);
}

function entryKey(entry: ListEntry): string {
  return entry.id > 0 ? `id:${entry.id}` : `name:${entry.name.toLowerCase()}`;
}

/** Appends entries that are not in the list yet (by id, or by name when there is no id). Existing rows are never changed. */
export function mergeEntries(current: ListEntry[], incoming: ListEntry[]): MergeResult {
  const seen = new Set<string>();
  const seenNames = new Set<string>();
  const merged: ListEntry[] = [];
  const remember = (entry: ListEntry) => {
    seen.add(entryKey(entry));
    if (entry.name) seenNames.add(entry.name.toLowerCase());
  };
  for (const entry of current) {
    merged.push(entry);
    remember(entry);
  }
  const added: ListEntry[] = [];
  let skipped = 0;
  for (const entry of incoming) {
    const duplicate = seen.has(entryKey(entry)) || (entry.id === 0 && seenNames.has(entry.name.toLowerCase()));
    if (duplicate) {
      skipped += 1;
      continue;
    }
    merged.push(entry);
    added.push(entry);
    remember(entry);
  }
  return { merged, added, skipped };
}

/** Fills in the missing id or name from the item list. Entries that cannot be resolved come back in `unresolved`. */
export function resolveEntries(
  entries: ListEntry[],
  items: ReadonlyArray<{ item_id?: number | null; name?: string | null }>,
): { resolved: ListEntry[]; unresolved: ListEntry[] } {
  const byId = new Map<number, string>();
  const byName = new Map<string, number>();
  for (const item of items) {
    const id = Number(item.item_id || 0);
    const name = String(item.name || "").trim();
    if (id > 0 && name) {
      byId.set(id, name);
      byName.set(name.toLowerCase(), id);
    }
  }
  const resolved: ListEntry[] = [];
  const unresolved: ListEntry[] = [];
  for (const entry of entries) {
    const name = entry.name || byId.get(entry.id) || "";
    const id = entry.id || byName.get(name.toLowerCase()) || 0;
    if (name && id) resolved.push({ id, name });
    else unresolved.push(entry);
  }
  return { resolved, unresolved };
}

function csvField(value: string): string {
  return /[",\r\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
}

export function toCsv(entries: ListEntry[]): string {
  return ["item_id,name", ...entries.map((entry) => `${entry.id > 0 ? entry.id : ""},${csvField(entry.name)}`)].join("\n") + "\n";
}

export function toJson(entries: ListEntry[], listKey: "blocklist" | "favorites"): string {
  return `${JSON.stringify({ [listKey]: entries.map((entry) => ({ id: entry.id, name: entry.name })) }, null, 2)}\n`;
}

export function serializeList(entries: ListEntry[], format: ListFormat, listKey: "blocklist" | "favorites"): string {
  return format === "csv" ? toCsv(entries) : toJson(entries, listKey);
}

/** Browser-only: downloads text as a file. */
export function downloadText(filename: string, text: string, mime: string): void {
  const url = URL.createObjectURL(new Blob([text], { type: mime }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
