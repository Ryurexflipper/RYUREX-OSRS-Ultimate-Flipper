export interface SearchableItem {
  item_id: number;
  name: string;
}

function norm(value: string): string {
  return String(value || "").toLowerCase().replace(/[^a-z0-9]/g, "");
}

/**
 * Items whose name matches what was typed, best first: exact name, then names that start with it, then names
 * that merely contain it (shorter names before longer ones). Punctuation and case are ignored, so "dragon
 * boots", "Dragon boots" and "dragonboots" all find the same item.
 */
export function searchItems<T extends SearchableItem>(items: readonly T[], query: string, limit = 8): T[] {
  const q = norm(query);
  if (!q) return [];
  const scored: Array<{ item: T; rank: number }> = [];
  for (const item of items) {
    const name = norm(item.name);
    if (!name) continue;
    let rank: number;
    if (name === q) rank = 0;
    else if (name.startsWith(q)) rank = 1;
    else if (name.includes(q)) rank = 2;
    else continue;
    scored.push({ item, rank });
  }
  scored.sort((a, b) => a.rank - b.rank || a.item.name.length - b.item.name.length || a.item.name.localeCompare(b.item.name));
  return scored.slice(0, limit).map((entry) => entry.item);
}
