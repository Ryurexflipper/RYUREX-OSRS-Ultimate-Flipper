/**
 * Where item icons come from.
 *
 * Every icon is stored in this project (public/icons/item, filled by `npm run icons:sync`) and served by the site
 * itself, so a visitor never triggers a request to RuneLite or a CDN: the browser keeps each one for a week and
 * the server has them on disk. An item that is newer than the bundled set is downloaded once by the
 * /api/item-icon route (next.config.ts sends a missing /icons/item/<id>.png there), kept, and served from then on.
 */
const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH || "";

/** The public mirror of RuneLite's icon files. Only the server (route + sync script) uses it; the browser never does, so visitors' IPs stay with us. */
export const ITEM_ICON_MIRROR = "https://cdn.jsdelivr.net/gh/runelite/static.runelite.net@gh-pages/cache/item/icon";
/** RuneLite's own server: a last resort, once per icon, when the mirror refuses or does not have it yet. */
export const ITEM_ICON_ORIGIN = "https://static.runelite.net/cache/item/icon";

export function iconId(itemId: number): number {
  return Math.max(0, Math.floor(Number(itemId) || 0));
}

/** The one address for an icon: the bundled file, or (for a newer item) the server's kept download. */
export function itemIconUrl(itemId: number): string {
  return `${BASE_PATH}/icons/item/${iconId(itemId)}.png`;
}
