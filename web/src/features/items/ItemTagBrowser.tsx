"use client";

import Link from "next/link";
import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { useItemList } from "@/features/items/useItemList";
import { getBlocklist } from "@/lib/api/dashboard";
import { getItemTags } from "@/lib/market-indexes";

const FALLBACK_TAGS: Array<{ tag: string; count: number }> = [
  { tag: "Consumable", count: 159 },
  { tag: "Herblore", count: 158 },
  { tag: "Runecraft", count: 129 },
  { tag: "Farming", count: 81 },
  { tag: "Smithing", count: 64 },
  { tag: "Mining", count: 28 },
  { tag: "Prayer", count: 27 },
  { tag: "Consumables", count: 8 },
  { tag: "God Wars Dungeon", count: 8 },
  { tag: "Herbs & Farming", count: 8 },
  { tag: "High Alch Targets", count: 8 },
  { tag: "Ores & Bars", count: 8 },
  { tag: "Raid Drops", count: 8 },
  { tag: "Runes", count: 8 },
  { tag: "PvM", count: 7 },
  { tag: "Skilling Supplies", count: 7 },
  { tag: "Boss", count: 5 },
  { tag: "Melee", count: 5 },
  { tag: "PvP & Wilderness", count: 5 },
  { tag: "Raids", count: 5 },
  { tag: "Magic", count: 4 },
  { tag: "Herb", count: 3 },
  { tag: "Skilling", count: 3 },
  { tag: "Construction", count: 2 },
  { tag: "Ore", count: 2 },
  { tag: "PvP", count: 2 },
  { tag: "Ranged", count: 2 },
  { tag: "Supply", count: 2 },
  { tag: "Theatre of Blood", count: 2 },
  { tag: "Tombs of Amascut", count: 2 },
  { tag: "Bar", count: 1 },
  { tag: "Chambers of Xeric", count: 1 },
  { tag: "High Alchemy", count: 1 },
  { tag: "Slayer", count: 1 },
];

export function ItemTagBrowser() {
  const { data: itemList } = useItemList();
  const { data: blocklistPayload } = useQuery({
    queryKey: ["blocklist"],
    queryFn: getBlocklist,
    staleTime: 30_000,
    refetchInterval: 60_000,
  });

  const visibleItemList = useMemo(() => {
    const rows = Array.isArray(blocklistPayload?.rows) ? blocklistPayload.rows : [];
    const blockedIds = new Set<number>();
    const blockedNames = new Set<string>();
    rows.forEach((row) => {
      const r = row as Record<string, unknown>;
      const id = Number(r.id || 0);
      const name = String(r.name || "").trim().toLowerCase();
      if (id > 0) blockedIds.add(id);
      if (name) blockedNames.add(name);
    });
    return (itemList ?? []).filter((entry) => {
      const id = Number(entry.item_id || 0);
      const name = String(entry.name || "").trim().toLowerCase();
      return !blockedIds.has(id) && !blockedNames.has(name);
    });
  }, [itemList, blocklistPayload]);

  const displayTags = useMemo(() => {
    if (!visibleItemList.length) {
      return FALLBACK_TAGS;
    }

    const counts = new Map<string, number>();
    for (const entry of visibleItemList) {
      const upstreamTags = Array.isArray(entry.tags) ? entry.tags : [];
      const tags = getItemTags(entry.name, upstreamTags);
      for (const tag of tags) {
        const key = String(tag || "").trim();
        if (!key) {
          continue;
        }
        counts.set(key, (counts.get(key) || 0) + 1);
      }
    }

    const dynamicTags = Array.from(counts.entries())
      .map(([tag, count]) => ({ tag, count }))
      .sort((left, right) => {
        if (right.count !== left.count) {
          return right.count - left.count;
        }
        return left.tag.localeCompare(right.tag);
      });

    return dynamicTags.length ? dynamicTags : FALLBACK_TAGS;
  }, [visibleItemList]);

  return (
    <section className="mt-8 rounded-[1.5rem] border border-border bg-panel p-5 shadow-[0_8px_24px_rgba(0,0,0,0.18)]">
      <div className="mb-3">
        <h2 className="text-base font-bold text-rytext">GE Tags Explorer</h2>
      </div>

      <div className="mb-4 flex flex-wrap gap-2">
        {displayTags.map((entry) => (
          <Link
            key={entry.tag}
            href={`/dashboard?tag=${encodeURIComponent(entry.tag)}`}
            className="rounded-full border border-border bg-panel2 px-2.5 py-1 text-xs font-semibold text-muted transition hover:border-accent hover:text-rytext"
          >
            {entry.tag} ({entry.count})
          </Link>
        ))}
      </div>
    </section>
  );
}
