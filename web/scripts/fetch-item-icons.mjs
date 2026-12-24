// Downloads every Grand Exchange item icon once into public/icons/item/<id>.png so the site serves them itself.
//
//   node scripts/fetch-item-icons.mjs            fetch only the icons that are missing (safe to re-run, e.g. after a game update)
//   node scripts/fetch-item-icons.mjs --force    fetch everything again
//
// Source: the jsDelivr mirror of RuneLite's static icon files (a CDN, so this does not load RuneLite's server). The
// list of items comes from the OSRS Wiki mapping.
import { mkdir, readdir, rename, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const MAPPING_URL = "https://prices.runescape.wiki/api/v1/osrs/mapping";
const MIRROR = "https://cdn.jsdelivr.net/gh/runelite/static.runelite.net@gh-pages/cache/item/icon";
// Only for the rare icon the mirror refuses (a couple of ids): one request each, once, then the file is ours.
const ORIGIN = "https://static.runelite.net/cache/item/icon";
const USER_AGENT = "ryurex-icon-sync (https://ryurexflipper.bond)";
const OUT_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../public/icons/item");
const CONCURRENCY = 3;
const MAX_ICON_BYTES = 100_000;
const PNG = [0x89, 0x50, 0x4e, 0x47];

const force = process.argv.includes("--force");

async function getJson(url) {
  const res = await fetch(url, { headers: { "User-Agent": USER_AGENT }, signal: AbortSignal.timeout(30_000) });
  if (!res.ok) throw new Error(`${url} -> ${res.status}`);
  return res.json();
}

async function fetchPng(url) {
  const res = await fetch(url, { headers: { "User-Agent": USER_AGENT }, signal: AbortSignal.timeout(20_000) });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`status ${res.status}`);
  const bytes = Buffer.from(await res.arrayBuffer());
  if (bytes.length === 0 || bytes.length > MAX_ICON_BYTES || !PNG.every((b, i) => bytes[i] === b)) throw new Error("not a PNG icon");
  return bytes;
}

async function save(id, bytes) {
  const file = path.join(OUT_DIR, `${id}.png`);
  await writeFile(`${file}.tmp`, bytes);
  await rename(`${file}.tmp`, file);
}

/** @returns {Promise<"ok"|"missing"|"failed">} */
async function download(id) {
  let lastError = "";
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    try {
      const bytes = await fetchPng(`${MIRROR}/${id}.png`);
      if (!bytes) return "missing";
      await save(id, bytes);
      return "ok";
    } catch (error) {
      lastError = error instanceof Error ? error.message : String(error);
      await new Promise((resolve) => setTimeout(resolve, 400 * attempt));
    }
  }
  try {
    const bytes = await fetchPng(`${ORIGIN}/${id}.png`);
    if (!bytes) return "missing";
    await save(id, bytes);
    return "ok";
  } catch (error) {
    console.warn(`  ${id}: mirror said "${lastError}", origin said "${error instanceof Error ? error.message : error}"`);
    return "failed";
  }
}

await mkdir(OUT_DIR, { recursive: true });
const mapping = await getJson(MAPPING_URL);
// Items the site shows that are not in the tradeable-item mapping: coins (the placeholder icon) and platinum tokens.
const EXTRA_IDS = [995, 13204];
const ids = [...new Set([...mapping.map((m) => Number(m.id)), ...EXTRA_IDS].filter((id) => Number.isInteger(id) && id > 0))].sort((a, b) => a - b);
const have = new Set((await readdir(OUT_DIR)).filter((f) => f.endsWith(".png")).map((f) => Number(f.slice(0, -4))));
const todo = force ? ids : ids.filter((id) => !have.has(id));
console.log(`${ids.length} items in the Wiki mapping, ${have.size} icons already here, ${todo.length} to fetch`);

const tally = { ok: 0, missing: [], failed: [] };
let next = 0;
let done = 0;
await Promise.all(
  Array.from({ length: CONCURRENCY }, async () => {
    while (next < todo.length) {
      const id = todo[next++];
      const result = await download(id);
      if (result === "ok") tally.ok += 1;
      else if (result === "missing") tally.missing.push(id);
      else tally.failed.push(id);
      done += 1;
      if (done % 500 === 0) console.log(`  ${done}/${todo.length}`);
    }
  }),
);
console.log(`downloaded ${tally.ok}, no icon on the mirror ${tally.missing.length}, failed ${tally.failed.length}`);
if (tally.missing.length) console.log(`  no icon: ${tally.missing.slice(0, 20).join(", ")}${tally.missing.length > 20 ? " ..." : ""}`);
if (tally.failed.length) {
  console.error(`  failed (run again to retry): ${tally.failed.slice(0, 20).join(", ")}`);
  process.exitCode = 1;
}
