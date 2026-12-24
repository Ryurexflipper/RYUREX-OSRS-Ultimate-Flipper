import { type NextRequest } from "next/server";

import { itemIconUrl } from "@/lib/itemIcon";
import { serverEngineHeaders } from "@/lib/publicBoundary";
import { fetchWithTimeout } from "@/lib/server/fetchWithTimeout";

// The engine's cached copy of the item mapping: this route never talks to the Wiki itself.
const MAPPING_URL = `${process.env.ENGINE_INTERNAL_URL || "http://127.0.0.1:3420"}/api/v1/proxy/osrs/mapping`;

const FALLBACK_ICON_PATH = itemIconUrl(995); // coins — recognisable placeholder
const CACHE_TTL_MS = 6 * 60 * 60 * 1000; // 6 hours

type MappingEntry = { id: number; name: string };

let nameToId: Map<string, number> | null = null;
let cacheLoadedAt = 0;

async function getMapping(): Promise<Map<string, number>> {
  const now = Date.now();
  if (nameToId && now - cacheLoadedAt < CACHE_TTL_MS) {
    return nameToId;
  }

  try {
    const res = await fetchWithTimeout(MAPPING_URL, {
      headers: serverEngineHeaders(),
      cache: "no-store", // the in-memory map below is the cache (6 h)
    });
    if (!res.ok) throw new Error(`mapping ${res.status}`);
    const data: MappingEntry[] = await res.json();
    const map = new Map<string, number>();
    for (const entry of data) {
      map.set(entry.name.toLowerCase(), entry.id);
    }
    nameToId = map;
    cacheLoadedAt = now;
    return map;
  } catch {
    // Return stale cache if available, otherwise empty map
    return nameToId ?? new Map();
  }
}

export async function GET(request: NextRequest) {
  // Redirect to our own copy of the icon, with a RELATIVE Location: inside the container Next reports its own address
  // as https://0.0.0.0:3670, so an absolute redirect built from the request sends visitors to a dead address.
  const to = (path: string, headers: Record<string, string> = {}) =>
    new Response(null, { status: 302, headers: { Location: path, ...headers } });
  const name = request.nextUrl.searchParams.get("name");
  if (!name) {
    return to(FALLBACK_ICON_PATH);
  }

  const map = await getMapping();
  const id = map.get(name.toLowerCase());

  if (id == null) {
    return to(FALLBACK_ICON_PATH);
  }

  return to(itemIconUrl(id), { "Cache-Control": "public, max-age=86400, stale-while-revalidate=3600" });
}
