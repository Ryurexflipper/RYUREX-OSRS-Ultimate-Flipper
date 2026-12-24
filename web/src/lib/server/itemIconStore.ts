import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import { ITEM_ICON_MIRROR, ITEM_ICON_ORIGIN } from "@/lib/itemIcon";

const PNG = [0x89, 0x50, 0x4e, 0x47];
const MAX_ICON_BYTES = 100_000;
const MAX_PARALLEL_FETCHES = 3;
const FETCH_TIMEOUT_MS = 10_000;
const NOT_FOUND_MEMORY_MS = 6 * 60 * 60 * 1000;

export interface IconStoreOptions {
  /** Icons shipped with the site. */
  bundledDir?: string;
  /** Where icons downloaded on demand are kept. */
  cacheDir?: string;
  fetchImpl?: typeof fetch;
  now?: () => number;
}

export function isValidIconId(value: string): boolean {
  return /^[1-9]\d{0,6}$/.test(value);
}

function looksLikePng(bytes: Buffer): boolean {
  return bytes.length > 0 && bytes.length <= MAX_ICON_BYTES && PNG.every((b, i) => bytes[i] === b);
}

const bundledDefault = () => path.join(process.cwd(), "public", "icons", "item");
const cacheDefault = () => process.env.ICON_CACHE_DIR || path.join(os.tmpdir(), "ryurex-item-icons");

async function readIfPresent(file: string): Promise<Buffer | null> {
  try {
    const bytes = await readFile(file);
    return looksLikePng(bytes) ? bytes : null;
  } catch {
    return null;
  }
}

/** Ids no source has, so a repeated request for a nonexistent icon costs nothing upstream. */
const notFoundUntil = new Map<number, number>();
/** One download per id at a time, however many visitors ask at once. */
const inflight = new Map<number, Promise<Buffer | null>>();
let active = 0;
const waiting: Array<() => void> = [];

async function withSlot<T>(task: () => Promise<T>): Promise<T> {
  if (active >= MAX_PARALLEL_FETCHES) await new Promise<void>((resolve) => waiting.push(resolve));
  active += 1;
  try {
    return await task();
  } finally {
    active -= 1;
    waiting.shift()?.();
  }
}

async function fetchPng(url: string, fetchImpl: typeof fetch): Promise<Buffer | "missing" | "failed"> {
  try {
    const res = await fetchImpl(url, {
      headers: { "User-Agent": "ryurex-web (https://ryurexflipper.bond)" },
      signal: AbortSignal.timeout(FETCH_TIMEOUT_MS),
    });
    if (res.status === 404) return "missing";
    if (!res.ok) return "failed";
    const bytes = Buffer.from(await res.arrayBuffer());
    return looksLikePng(bytes) ? bytes : "failed";
  } catch {
    return "failed";
  }
}

async function download(id: number, cacheDir: string, fetchImpl: typeof fetch): Promise<Buffer | null> {
  // The mirror first; RuneLite's own server only when the mirror has nothing (a brand new item) or refuses.
  for (const base of [ITEM_ICON_MIRROR, ITEM_ICON_ORIGIN]) {
    const result = await fetchPng(`${base}/${id}.png`, fetchImpl);
    if (Buffer.isBuffer(result)) {
      try {
        await mkdir(cacheDir, { recursive: true });
        const file = path.join(cacheDir, `${id}.png`);
        await writeFile(`${file}.tmp`, result);
        await rename(`${file}.tmp`, file);
      } catch {
        // Could not keep it (read-only disk): still serve it this time.
      }
      return result;
    }
  }
  return null;
}

/** The PNG for an item id: bundled file, else the kept download, else fetched once now. Null when no source has it. */
export async function loadItemIcon(id: number, options: IconStoreOptions = {}): Promise<Buffer | null> {
  const bundledDir = options.bundledDir ?? bundledDefault();
  const cacheDir = options.cacheDir ?? cacheDefault();
  const fetchImpl = options.fetchImpl ?? fetch;
  const now = options.now ?? Date.now;

  const bundled = await readIfPresent(path.join(bundledDir, `${id}.png`));
  if (bundled) return bundled;
  const kept = await readIfPresent(path.join(cacheDir, `${id}.png`));
  if (kept) return kept;

  if ((notFoundUntil.get(id) ?? 0) > now()) return null;
  let pending = inflight.get(id);
  if (!pending) {
    pending = withSlot(() => download(id, cacheDir, fetchImpl)).finally(() => inflight.delete(id));
    inflight.set(id, pending);
  }
  const bytes = await pending;
  if (!bytes) notFoundUntil.set(id, now() + NOT_FOUND_MEMORY_MS);
  return bytes;
}

export function resetItemIconMemoryForTests() {
  notFoundUntil.clear();
  inflight.clear();
}
