"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Search, Shuffle, Star } from "lucide-react";
import { ItemIconImg } from "@/components/shared/ItemIconImg";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { itemHref } from "@/components/shared/ItemLink";
import { useItemList } from "@/features/items/useItemList";
import { pickWeightedItem } from "@/features/items/randomizer";
import { useLivePrices } from "@/features/live-prices/useLivePrices";
import { loadRemoteFavoritesState, saveBrowserUserSyncState, saveRemoteFavoritesState } from "@/features/shared/userSync";
import { getBlocklist } from "@/lib/api/dashboard";
import { cn } from "@/lib/utils/cn";
import { popularItems } from "./popularItems";
import { searchItems } from "./searchItems";

/** Same centred column as the page content (see Shell). */
const FRAME = "mx-auto w-full max-w-[calc(var(--page-maxw)*var(--container-scale))] px-[var(--gutter)] pt-3";

/** Pages that already have their own search bar (dashboard table search, item page search + Randomizer). */
function hasOwnSearch(pathname: string | null): boolean {
  const path = pathname || "";
  return path === "/dashboard" || path.startsWith("/dashboard/") || path.startsWith("/item/");
}

/**
 * Item search for every page that doesn't have its own: type a name, pick a result (or press Enter) and go to
 * that item's page. Clicking into the empty bar suggests items that are busy right now. Results carry a
 * favourite star, like the item page's search. Also holds the Randomizer.
 */
export function GlobalSearch() {
  const pathname = usePathname();
  const router = useRouter();
  const queryClient = useQueryClient();
  const { data: itemList } = useItemList();
  const { data: livePrices } = useLivePrices();
  const { data: blocklist } = useQuery({
    queryKey: ["blocklist"],
    queryFn: getBlocklist,
    staleTime: 30_000,
    refetchInterval: 60_000,
  });
  const { data: favorites = [], isFetched: favoritesHydrated } = useQuery<string[]>({
    queryKey: ["remote-favorites"],
    queryFn: loadRemoteFavoritesState,
    enabled: typeof window !== "undefined",
    staleTime: Number.POSITIVE_INFINITY,
    gcTime: Number.POSITIVE_INFINITY,
    // placeholderData, not initialData: initialData + a never-stale query is "fresh" from the start and never loads.
    placeholderData: [],
  });

  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  // The highlighted row belongs to the query it was chosen for; typing resets it to none without an effect.
  const [activeState, setActiveState] = useState<{ query: string; index: number }>({ query: "", index: -1 });
  const boxRef = useRef<HTMLDivElement>(null);

  const blocked = useMemo(() => {
    const ids = new Set<number>();
    const names = new Set<string>();
    const rows = Array.isArray(blocklist?.rows) ? blocklist.rows : [];
    for (const row of rows) {
      const data = row as Record<string, unknown>;
      const id = Number(data.id || 0);
      const name = String(data.name || "").trim().toLowerCase();
      if (id > 0) ids.add(id);
      if (name) names.add(name);
    }
    return { ids, names };
  }, [blocklist]);

  const visibleItems = useMemo(
    () =>
      (itemList ?? []).filter(
        (entry) => !blocked.ids.has(Number(entry.item_id || 0)) && !blocked.names.has(String(entry.name || "").trim().toLowerCase()),
      ),
    [itemList, blocked],
  );
  const typed = query.trim().length > 0;
  const matches = useMemo(() => searchItems(visibleItems, query, 8), [visibleItems, query]);
  const popular = useMemo(() => popularItems(livePrices ?? [], 6), [livePrices]);
  const shown: Array<{ item_id: number; name: string }> = typed ? matches : popular.map((p) => ({ item_id: p.itemId, name: p.itemName }));

  const active = activeState.query === query ? activeState.index : -1;
  const setActive = (next: number | ((current: number) => number)) =>
    setActiveState({ query, index: typeof next === "function" ? next(active) : next });

  useEffect(() => {
    if (!open) return undefined;
    function onPointerDown(event: MouseEvent) {
      if (boxRef.current && !boxRef.current.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onPointerDown);
    return () => document.removeEventListener("mousedown", onPointerDown);
  }, [open]);

  if (hasOwnSearch(pathname)) return null;

  function go(name: string) {
    const target = name.trim();
    if (!target) return;
    setOpen(false);
    setQuery("");
    router.push(itemHref(target));
  }

  function submit() {
    if (active >= 0 && shown[active]) return go(shown[active].name);
    if (typed && matches[0]) return go(matches[0].name);
    return go(query);
  }

  function randomItem() {
    const picked = pickWeightedItem(livePrices ?? [], { blockedIds: blocked.ids, blockedNames: blocked.names });
    const pool = visibleItems.map((entry) => entry.name).filter((name) => name?.trim());
    const name = picked ?? (pool.length ? pool[Math.floor(Math.random() * pool.length)] : null);
    if (name) go(name);
  }

  function toggleFavorite(name: string) {
    if (!favoritesHydrated) return;
    const next = favorites.includes(name) ? favorites.filter((entry) => entry !== name) : [...favorites, name];
    queryClient.setQueryData(["remote-favorites"], next);
    saveBrowserUserSyncState({ favorites: next });
    void saveRemoteFavoritesState(next).catch(() => {
      // Keep the browser copy even when remote favorites sync is unavailable.
    });
  }

  const showList = open && shown.length > 0;
  return (
    <div className={FRAME} data-testid="global-search">
      <div ref={boxRef} className="relative mx-auto max-w-[1100px]">
        <form
          role="search"
          onSubmit={(event) => {
            event.preventDefault();
            submit();
          }}
          className="flex items-center gap-2 rounded-xl border border-border bg-panel px-3 py-2"
        >
          <Search size={14} className="shrink-0 text-muted" />
          <input
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setOpen(true);
            }}
            onFocus={() => setOpen(true)}
            onKeyDown={(event) => {
              if (event.key === "Escape") {
                setOpen(false);
              } else if (event.key === "ArrowDown") {
                event.preventDefault();
                setOpen(true);
                setActive((current) => Math.min(shown.length - 1, current + 1));
              } else if (event.key === "ArrowUp") {
                event.preventDefault();
                setActive((current) => Math.max(-1, current - 1));
              }
            }}
            placeholder="Search any item and open its page"
            aria-label="Search items"
            role="combobox"
            aria-expanded={showList}
            aria-controls="global-search-results"
            aria-autocomplete="list"
            autoComplete="off"
            className="w-full min-w-0 border-0 bg-transparent text-sm text-rytext outline-none placeholder:text-muted"
          />
          <button
            type="button"
            onClick={randomItem}
            className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-lg border border-border bg-panel2 px-3 py-1.5 text-xs font-medium text-rytext transition hover:border-accent"
          >
            <Shuffle size={12} /> Randomizer
          </button>
        </form>
        {open && (typed || shown.length > 0) ? (
          <div
            id="global-search-results"
            className="absolute left-0 right-0 top-[calc(100%+0.35rem)] z-30 max-h-80 overflow-y-auto rounded-xl border border-border bg-panel p-1.5 shadow-2xl"
          >
            {!typed ? <div className="px-2 pb-1 pt-0.5 text-[11px] uppercase tracking-wide text-muted">Popular right now</div> : null}
            {shown.length === 0 ? (
              <div className="px-3 py-2 text-sm text-muted">No item matches. Press Enter to try the exact name anyway.</div>
            ) : (
              <ul role="listbox">
                {shown.map((entry, index) => (
                  <li key={entry.item_id} role="option" aria-selected={index === active} className={cn("flex items-center gap-2 rounded-lg px-2 py-1.5", index === active ? "bg-panel2" : "theme-hover-bg")}>
                    <button
                      type="button"
                      onClick={() => go(entry.name)}
                      onMouseEnter={() => setActive(index)}
                      className="flex min-w-0 flex-1 items-center gap-2 text-left text-sm text-rytext"
                    >
                      <ItemIconImg itemId={entry.item_id} size={20} className="image-render-pixel h-5 w-5 shrink-0 object-contain" />
                      <span className="truncate">{entry.name}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => toggleFavorite(entry.name)}
                      className={cn("rounded-full p-1 transition", favorites.includes(entry.name) ? "text-[#d7b900]" : "text-muted hover:text-rytext")}
                      aria-label={`Toggle favorite ${entry.name}`}
                    >
                      <Star size={14} fill={favorites.includes(entry.name) ? "currentColor" : "none"} />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        ) : null}
      </div>
    </div>
  );
}
