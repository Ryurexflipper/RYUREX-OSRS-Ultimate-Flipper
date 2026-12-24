"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Download, LoaderCircle, Plus, RefreshCw, Search, Trash2, Upload } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { Shell } from "@/components/layout/Shell";
import { ItemIconImg } from "@/components/shared/ItemIconImg";
import { getLocalBlocklist, getRemoteBlocklist, getRemoteFavorites, manageLocalBlocklist, saveRemoteBlocklist, saveRemoteFavorites } from "@/lib/api/dashboard";
import { saveBrowserUserSyncState } from "@/features/shared/userSync";
import { blocklistKey, favoriteKey, mergeThreeWay, readSyncBase, writeSyncBase } from "@/lib/listMerge";
import { useItemList } from "@/features/items/useItemList";
import { useOperatorUnlocked } from "@/lib/hooks/useOperatorUnlocked";
import { isLiveSite } from "@/lib/siteMode";
import {
  downloadText,
  mergeEntries,
  parseListText,
  resolveEntries,
  serializeList,
  type ListEntry,
  type ListFormat,
} from "@/lib/listIo";

type ItemOption = { item_id?: number | null; name?: string | null };

const BUTTON = "inline-flex items-center gap-1.5 rounded-lg border border-border bg-panel px-3 py-2 text-xs font-semibold text-rytext transition hover:border-accent disabled:opacity-60";

function cleanRows(input: unknown): ListEntry[] {
  if (!Array.isArray(input)) return [];
  return input
    .map((row) => ({
      id: Number((row as Record<string, unknown>)?.id || 0),
      name: String((row as Record<string, unknown>)?.name || "").trim(),
    }))
    .filter((row) => row.id > 0 && row.name);
}

/** One list (favorites or blocklist): search and add, filter, remove per row, clear all, import and export. */
function ListPanel({
  title,
  hint,
  listKey,
  entries,
  itemList,
  busy,
  onAdd,
  onRemove,
  onClear,
  onImport,
  message,
  toolbar,
}: {
  title: string;
  hint: string;
  listKey: "blocklist" | "favorites";
  entries: ListEntry[];
  itemList: ItemOption[];
  busy: boolean;
  onAdd: (entry: ListEntry) => void;
  onRemove: (entry: ListEntry) => void;
  onClear: () => void;
  onImport: (incoming: ListEntry[]) => void;
  message: string;
  toolbar?: React.ReactNode;
}) {
  const [query, setQuery] = useState("");
  const [format, setFormat] = useState<ListFormat>("csv");
  const importRef = useRef<HTMLInputElement | null>(null);
  const [importError, setImportError] = useState("");

  const have = useMemo(() => new Set(entries.map((entry) => entry.name.toLowerCase())), [entries]);
  const matches = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    if (!normalized) return [];
    return itemList.filter((entry) => String(entry.name || "").toLowerCase().includes(normalized)).slice(0, 12);
  }, [query, itemList]);
  const shownEntries = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    if (!normalized) return entries;
    return entries.filter((row) => row.name.toLowerCase().includes(normalized) || String(row.id).includes(normalized));
  }, [query, entries]);

  async function onFile(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setImportError("");
    const lower = file.name.toLowerCase();
    if (!lower.endsWith(".csv") && !lower.endsWith(".json")) {
      setImportError("Import failed: choose a .csv or .json file.");
      return;
    }
    const parsed = parseListText(await file.text(), file.name);
    if (!parsed.length) {
      setImportError("Import failed: no items found in that file.");
      return;
    }
    onImport(parsed);
  }

  function exportList() {
    const text = serializeList(entries, format, listKey);
    downloadText(`${listKey}.${format}`, text, format === "csv" ? "text/csv" : "application/json");
  }

  function confirmClear() {
    if (window.confirm(`Remove all ${entries.length.toLocaleString()} items from the ${title.toLowerCase()}?`)) onClear();
  }

  return (
    <section className="rounded-[1.5rem] border border-border bg-panel p-5 shadow-[0_14px_40px_rgba(0,0,0,0.22)]">
      <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-lg font-bold text-rytext">{title} <span className="text-sm font-normal text-muted">({entries.length.toLocaleString()})</span></h2>
          <p className="text-xs text-muted">{hint}</p>
        </div>
      </div>

      <div className="mb-3 flex flex-wrap items-center gap-2">
        {toolbar}
        <button type="button" onClick={confirmClear} disabled={busy || !entries.length} className={BUTTON}>
          <Trash2 size={12} /> Clear all
        </button>
        <button type="button" onClick={() => importRef.current?.click()} disabled={busy} className={BUTTON}>
          <Upload size={12} /> Import
        </button>
        <input ref={importRef} type="file" accept=".csv,.json,text/csv,application/json" className="hidden" onChange={(event) => void onFile(event)} />
        <select
          aria-label={`${title} export format`}
          value={format}
          onChange={(event) => setFormat(event.target.value as ListFormat)}
          className="rounded-lg border border-border bg-panel px-2 py-2 text-xs text-rytext"
        >
          <option value="csv">.csv</option>
          <option value="json">.json</option>
        </select>
        <button type="button" onClick={exportList} disabled={busy || !entries.length} className={BUTTON}>
          <Download size={12} /> Export
        </button>
      </div>

      <label className="block rounded-lg border border-border bg-panel px-3 py-2 text-xs text-muted">
        Search items to add, or filter the list
        <div className="mt-1 flex items-center gap-2">
          <Search size={12} />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Type an item name"
            className="w-full border-0 bg-transparent text-sm text-rytext outline-none"
          />
        </div>
      </label>

      {matches.length ? (
        <div className="mt-2 max-h-44 overflow-y-auto rounded-lg border border-border bg-panel p-1.5">
          {matches.map((entry) => {
            const id = Number(entry.item_id || 0);
            const name = String(entry.name || "");
            const already = have.has(name.toLowerCase());
            return (
              <div key={`match-${id}`} className="theme-hover-bg flex items-center justify-between gap-2 rounded-md px-2 py-1">
                <span className="flex min-w-0 items-center gap-2 text-xs text-rytext">
                  <ItemIconImg itemId={id} size={18} />
                  <span className="truncate">{name}</span>
                </span>
                <button
                  type="button"
                  onClick={() => { onAdd({ id, name }); setQuery(""); }}
                  disabled={busy || already}
                  className="inline-flex items-center gap-1 rounded-md border border-border bg-panel2 px-2 py-1 text-[11px] text-rytext transition hover:border-accent disabled:opacity-60"
                >
                  <Plus size={11} /> {already ? "Added" : "Add"}
                </button>
              </div>
            );
          })}
        </div>
      ) : null}

      <div className="mt-3 max-h-72 overflow-y-auto rounded-lg border border-border bg-panel p-1.5">
        {shownEntries.length ? (
          shownEntries.map((row) => (
            <div key={`row-${row.id}-${row.name}`} className="theme-hover-bg flex items-center justify-between gap-2 rounded-md px-2 py-1">
              <span className="flex min-w-0 items-center gap-2 text-xs text-rytext">
                {row.id > 0 ? <ItemIconImg itemId={row.id} size={18} /> : <span className="inline-block w-[18px]" />}
                <span className="truncate">{row.name}{row.id > 0 ? <span className="text-muted"> ({row.id})</span> : null}</span>
              </span>
              <button
                type="button"
                onClick={() => onRemove(row)}
                disabled={busy}
                className="inline-flex items-center gap-1 rounded-md border border-border bg-panel2 px-2 py-1 text-[11px] text-rytext transition hover:border-accent disabled:opacity-60"
              >
                <Trash2 size={11} /> Remove
              </button>
            </div>
          ))
        ) : (
          <p className="px-2 py-2 text-xs text-muted">{entries.length ? "Nothing matches the filter." : `No ${title.toLowerCase()} entries yet.`}</p>
        )}
      </div>

      {importError ? <p className="mt-2 text-xs text-bad">{importError}</p> : null}
      {message ? <p className="mt-2 text-xs text-muted">{message}</p> : null}
    </section>
  );
}

export function BlocklistClient() {
  const { readOnly } = useOperatorUnlocked();
  const queryClient = useQueryClient();
  const { data: itemListData } = useItemList();
  const itemList = useMemo<ItemOption[]>(() => itemListData || [], [itemListData]);

  // The live site has no local config service: never call the local endpoints there (they return 403).
  const live = isLiveSite();

  const [blocklistRows, setBlocklistRows] = useState<ListEntry[]>([]);
  const [blocklistMessage, setBlocklistMessage] = useState("");
  const [blocklistBusy, setBlocklistBusy] = useState(false);

  // Account scope from the last VPS payload: keys the "last synced snapshot" used to tell removals from additions.
  const blocklistScope = useRef<string | undefined>(undefined);
  const favoritesScope = useRef<string | undefined>(undefined);

  const [favoriteNames, setFavoriteNames] = useState<string[]>([]);
  const [favoritesMessage, setFavoritesMessage] = useState("");
  const [favoritesBusy, setFavoritesBusy] = useState(false);

  const loadFavorites = useCallback(async () => {
    setFavoritesBusy(true);
    try {
      const payload = await getRemoteFavorites();
      favoritesScope.current = payload.user_scope;
      setFavoriteNames(payload.favorites);
      writeSyncBase("favorites", payload.favorites.map(favoriteKey), payload.user_scope);
      saveBrowserUserSyncState({ favorites: payload.favorites });
      queryClient.setQueryData(["remote-favorites"], payload.favorites);
      setFavoritesMessage(`Loaded ${payload.favorites.length.toLocaleString()} favorites from your account.`);
    } catch {
      setFavoritesMessage("Sign in with your API key to sync favorites.");
    } finally {
      setFavoritesBusy(false);
    }
  }, [queryClient]);

  useEffect(() => {
    if (readOnly) return;
    if (live) void loadBlocklistRemote();
    else void loadBlocklistLocal();
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial fetch from the account; sets state only after the request resolves
    void loadFavorites();
  }, [readOnly, live, loadFavorites]);

  // Favorites are stored by name; ids come from the item list so rows can show an icon and be exported as item_id,name.
  const favoriteRows = useMemo<ListEntry[]>(() => {
    const idByName = new Map<string, number>();
    for (const item of itemList) {
      const id = Number(item.item_id || 0);
      const name = String(item.name || "").trim().toLowerCase();
      if (id > 0 && name) idByName.set(name, id);
    }
    return favoriteNames.map((name) => ({ id: idByName.get(name.toLowerCase()) ?? 0, name }));
  }, [favoriteNames, itemList]);

  // ---- blocklist ----

  async function loadBlocklistLocal() {
    setBlocklistBusy(true);
    try {
      const payload = await getLocalBlocklist();
      const rows = cleanRows(payload.rows);
      setBlocklistRows(rows);
      setBlocklistMessage(`Loaded ${rows.length.toLocaleString()} blocklist items from local config.`);
    } catch {
      setBlocklistMessage("Failed to load blocklist from local config.");
    } finally {
      setBlocklistBusy(false);
    }
  }

  async function loadBlocklistRemote() {
    setBlocklistBusy(true);
    try {
      const payload = await getRemoteBlocklist();
      const rows = cleanRows(payload.rows);
      blocklistScope.current = payload.user_scope;
      // No unsaved local edits here (every edit pushes at once): the VPS list is the truth.
      setBlocklistRows(rows);
      writeSyncBase("blocklist", rows.map(blocklistKey), payload.user_scope);
      setBlocklistMessage(`Loaded ${rows.length.toLocaleString()} blocklist items from VPS.`);
    } catch {
      setBlocklistMessage("Failed to load blocklist from VPS. Sign in with your API key.");
    } finally {
      setBlocklistBusy(false);
    }
  }

  async function saveBlocklistLocal(rowsArg?: ListEntry[], options: { silent?: boolean } = {}) {
    const rowsToSave = cleanRows(rowsArg ?? blocklistRows);
    if (live) return rowsToSave;
    try {
      const payload = await manageLocalBlocklist({ action: "replace", rows: rowsToSave });
      const savedRows = Array.isArray(payload.rows) ? cleanRows(payload.rows) : rowsToSave;
      setBlocklistRows(savedRows);
      if (!options.silent) setBlocklistMessage(`Saved ${savedRows.length.toLocaleString()} blocklist items locally.`);
      return savedRows;
    } catch (error) {
      const reason = error instanceof Error && error.message ? error.message : "local save failed";
      if (!options.silent) setBlocklistMessage(`Failed to save local blocklist: ${reason}.`);
      throw error;
    }
  }

  /** Three-way merge against the last synced snapshot: additions flow both ways, removals on either side stay removed. */
  async function syncBlocklistFromVps() {
    setBlocklistBusy(true);
    try {
      const payload = await getRemoteBlocklist();
      const scope = payload.user_scope;
      blocklistScope.current = scope;
      const remoteRows = cleanRows(payload.rows);
      const result = mergeThreeWay(blocklistRows, remoteRows, readSyncBase("blocklist", scope), blocklistKey);
      setBlocklistRows(result.merged);
      if (result.needsLocalSave) await saveBlocklistLocal(result.merged, { silent: true }).catch(() => undefined);
      if (result.needsPush) await saveRemoteBlocklist(result.merged);
      writeSyncBase("blocklist", result.merged.map(blocklistKey), scope);
      setBlocklistMessage(
        `Synced with VPS: ${result.added.length.toLocaleString()} added here, ${result.droppedLocal.length.toLocaleString()} removed here (cleared elsewhere), ${result.droppedRemote.length.toLocaleString()} removed on VPS. ${result.merged.length.toLocaleString()} total.`,
      );
    } catch {
      setBlocklistMessage("Failed to sync blocklist from VPS.");
    } finally {
      setBlocklistBusy(false);
    }
  }

  async function syncBlocklistToVps(rowsArg?: ListEntry[]) {
    setBlocklistBusy(true);
    try {
      const localRows = await saveBlocklistLocal(cleanRows(rowsArg ?? blocklistRows), { silent: true });
      const payload = await saveRemoteBlocklist(localRows);
      const syncedCount = Array.isArray(payload.rows) ? payload.rows.length : localRows.length;
      writeSyncBase("blocklist", (Array.isArray(payload.rows) ? cleanRows(payload.rows) : localRows).map(blocklistKey), payload.user_scope ?? blocklistScope.current);
      setBlocklistMessage(`Synced ${syncedCount.toLocaleString()} blocklist items to VPS.`);
    } catch (error) {
      const reason = error instanceof Error && error.message ? error.message : "VPS sync failed";
      setBlocklistMessage(`Failed syncing to VPS: ${reason}.`);
    } finally {
      setBlocklistBusy(false);
    }
  }

  /** Saves a changed list locally (desktop build only) and, so the plugin and desktop app see it too, to the VPS. */
  async function persistBlocklist(nextRows: ListEntry[], doneText: string) {
    setBlocklistRows(nextRows);
    if (live) {
      setBlocklistMessage(doneText);
    } else {
      try {
        await saveBlocklistLocal(nextRows, { silent: true });
        setBlocklistMessage(`${doneText} Saved locally.`);
      } catch {
        setBlocklistMessage(`${doneText} Local save is unavailable right now.`);
      }
    }
    try {
      const saved = await saveRemoteBlocklist(nextRows);
      writeSyncBase("blocklist", (Array.isArray(saved.rows) ? cleanRows(saved.rows) : nextRows).map(blocklistKey), saved.user_scope ?? blocklistScope.current);
      setBlocklistMessage((current) => `${current} Synced to VPS.`);
    } catch {
      // Not signed in or offline: the explicit Sync To VPS button reports the reason.
    }
  }

  function addBlocklistItem(entry: ListEntry) {
    if (!entry.id || !entry.name) return;
    if (blocklistRows.some((row) => row.id === entry.id)) {
      setBlocklistMessage(`${entry.name} is already in the blocklist.`);
      return;
    }
    void persistBlocklist([...blocklistRows, entry], `Added ${entry.name}.`);
  }

  function importBlocklist(incoming: ListEntry[]) {
    const { resolved, unresolved } = resolveEntries(incoming, itemList);
    const { merged, added, skipped } = mergeEntries(blocklistRows, resolved);
    const extra = unresolved.length ? ` ${unresolved.length.toLocaleString()} not found in the item list.` : "";
    if (!added.length) {
      setBlocklistMessage(`Nothing new to import: ${skipped.toLocaleString()} already blocked.${extra}`);
      return;
    }
    void persistBlocklist(merged, `Imported ${added.length.toLocaleString()} new, skipped ${skipped.toLocaleString()} duplicates.${extra}`);
  }

  // ---- favorites ----

  /** Three-way merge by name (case-insensitive) against the last synced snapshot, so cleared favorites stay cleared. */
  async function syncFavoritesFromVps() {
    setFavoritesBusy(true);
    try {
      const payload = await getRemoteFavorites();
      const scope = payload.user_scope;
      favoritesScope.current = scope;
      const result = mergeThreeWay(favoriteNames, payload.favorites, readSyncBase("favorites", scope), favoriteKey);
      setFavoriteNames(result.merged);
      if (result.needsPush) await saveRemoteFavorites(result.merged);
      writeSyncBase("favorites", result.merged.map(favoriteKey), scope);
      saveBrowserUserSyncState({ favorites: result.merged });
      queryClient.setQueryData(["remote-favorites"], result.merged);
      setFavoritesMessage(
        `Synced with VPS: ${result.added.length.toLocaleString()} added here, ${result.droppedLocal.length.toLocaleString()} removed here (cleared elsewhere), ${result.droppedRemote.length.toLocaleString()} removed on VPS. ${result.merged.length.toLocaleString()} total.`,
      );
    } catch {
      setFavoritesMessage("Failed to sync favorites from VPS. Sign in with your API key.");
    } finally {
      setFavoritesBusy(false);
    }
  }

  async function syncFavoritesToVps() {
    setFavoritesBusy(true);
    try {
      const saved = await saveRemoteFavorites(favoriteNames);
      writeSyncBase("favorites", saved.favorites.map(favoriteKey), saved.user_scope ?? favoritesScope.current);
      saveBrowserUserSyncState({ favorites: saved.favorites });
      queryClient.setQueryData(["remote-favorites"], saved.favorites);
      setFavoritesMessage(`Synced ${saved.favorites.length.toLocaleString()} favorites to VPS.`);
    } catch (error) {
      const reason = error instanceof Error && error.message ? error.message : "VPS sync failed";
      setFavoritesMessage(`Failed syncing favorites to VPS: ${reason}.`);
    } finally {
      setFavoritesBusy(false);
    }
  }

  async function persistFavorites(nextNames: string[], doneText: string) {
    setFavoriteNames(nextNames);
    setFavoritesBusy(true);
    try {
      const saved = await saveRemoteFavorites(nextNames);
      setFavoriteNames(saved.favorites);
      writeSyncBase("favorites", saved.favorites.map(favoriteKey), saved.user_scope ?? favoritesScope.current);
      saveBrowserUserSyncState({ favorites: saved.favorites });
      queryClient.setQueryData(["remote-favorites"], saved.favorites);
      setFavoritesMessage(`${doneText} Synced to VPS.`);
    } catch {
      setFavoritesMessage(`${doneText} Not synced: sign in with your API key.`);
    } finally {
      setFavoritesBusy(false);
    }
  }

  function addFavorite(entry: ListEntry) {
    if (!entry.name) return;
    if (favoriteNames.some((name) => name.toLowerCase() === entry.name.toLowerCase())) {
      setFavoritesMessage(`${entry.name} is already a favorite.`);
      return;
    }
    void persistFavorites([...favoriteNames, entry.name], `Added ${entry.name}.`);
  }

  function importFavorites(incoming: ListEntry[]) {
    const { resolved, unresolved } = resolveEntries(incoming, itemList);
    const current = favoriteRows;
    const { merged, added, skipped } = mergeEntries(current, resolved);
    const extra = unresolved.length ? ` ${unresolved.length.toLocaleString()} not found in the item list.` : "";
    if (!added.length) {
      setFavoritesMessage(`Nothing new to import: ${skipped.toLocaleString()} already favorites.${extra}`);
      return;
    }
    void persistFavorites(merged.map((row) => row.name), `Imported ${added.length.toLocaleString()} new, skipped ${skipped.toLocaleString()} duplicates.${extra}`);
  }

  return (
    <Shell>
      <div className="christmas-under-snow mb-5">
        <h1 className="text-3xl font-extrabold tracking-tight">Favorites &amp; Blocklist</h1>
        <p className="mt-1 text-xs text-muted">Both lists sync with your account, so the desktop app and the RuneLite plugin use the same items.</p>
      </div>
      {readOnly ? (
        <p className="mb-3 rounded-xl border border-border bg-panel p-3 text-xs text-muted">
          Read-only: login or a VPS API key is required to edit the blocklist.
        </p>
      ) : null}
      <fieldset disabled={readOnly} className="grid min-w-0 gap-5 border-0 p-0 xl:grid-cols-2">
        <ListPanel
          title="Favorites"
          hint="Items you star in the flip scanner. Add by search, import or export a list."
          listKey="favorites"
          entries={favoriteRows}
          itemList={itemList}
          busy={favoritesBusy}
          onAdd={addFavorite}
          onRemove={(entry) => void persistFavorites(favoriteNames.filter((name) => name !== entry.name), `Removed ${entry.name}.`)}
          onClear={() => void persistFavorites([], "Favorites cleared.")}
          onImport={importFavorites}
          message={favoritesMessage}
          toolbar={
            <>
              <button type="button" onClick={() => void syncFavoritesFromVps()} disabled={favoritesBusy} className={BUTTON}>
                {favoritesBusy ? <LoaderCircle size={12} className="animate-spin" /> : <RefreshCw size={12} />}
                Sync From VPS
              </button>
              <button type="button" onClick={() => void syncFavoritesToVps()} disabled={favoritesBusy} className={BUTTON}>
                <RefreshCw size={12} /> Sync To VPS
              </button>
            </>
          }
        />
        <ListPanel
          title="Blocklist"
          hint="Items hidden from flip suggestions. Right-click an item in the plugin to unblock it."
          listKey="blocklist"
          entries={blocklistRows}
          itemList={itemList}
          busy={blocklistBusy}
          onAdd={addBlocklistItem}
          onRemove={(entry) => void persistBlocklist(blocklistRows.filter((row) => row.id !== entry.id), `Removed ${entry.name}.`)}
          onClear={() => void persistBlocklist([], "Blocklist cleared.")}
          onImport={importBlocklist}
          message={blocklistMessage}
          toolbar={
            <>
              {live ? null : (
                <button type="button" onClick={() => void loadBlocklistLocal()} disabled={blocklistBusy} className={BUTTON}>
                  {blocklistBusy ? <LoaderCircle size={12} className="animate-spin" /> : <RefreshCw size={12} />}
                  Load Local
                </button>
              )}
              <button type="button" onClick={() => void syncBlocklistFromVps()} disabled={blocklistBusy} className={BUTTON}>
                <RefreshCw size={12} /> Sync From VPS
              </button>
              <button type="button" onClick={() => void syncBlocklistToVps()} disabled={blocklistBusy} className={BUTTON}>
                <RefreshCw size={12} /> Sync To VPS
              </button>
            </>
          }
        />
      </fieldset>
    </Shell>
  );
}
