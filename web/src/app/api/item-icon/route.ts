import { type NextRequest } from "next/server";

import { isValidIconId, loadItemIcon } from "@/lib/server/itemIconStore";

/**
 * An item icon from our own copy for an item that is not in the bundled set: next.config.ts sends a missing
 * /icons/item/<id>.png here (the handler still sees that original path). A bare ?id=4151 also works for calling it directly.
 *
 * The bundled set answers almost everything straight from disk; an item newer than the set is downloaded once and
 * kept. The address is /icons/item/..., not /api/..., on purpose: the proxy serves .png paths outside /api straight from
 * the web server, so Discord's fetcher is not shown the bot check.
 */
export async function GET(request: NextRequest) {
  // The visitor asked for /icons/item/4151.png (the rewrite only steers it here; the handler still sees that path).
  const lastSegment = request.nextUrl.pathname.split("/").filter(Boolean).pop() ?? "";
  const fromPath = lastSegment === "item-icon" ? "" : lastSegment;
  const raw = fromPath || request.nextUrl.searchParams.get("id") || request.nextUrl.searchParams.get("file") || "";
  const id = raw.replace(/\.png$/, "");
  if (!isValidIconId(id)) return new Response("not found", { status: 404 });

  let bytes: Buffer | null;
  try {
    bytes = await loadItemIcon(Number(id));
  } catch (error) {
    console.error("[item-icon] could not load icon", id, error);
    return new Response("icon unavailable", { status: 502, headers: { "Cache-Control": "no-store" } });
  }
  if (!bytes) {
    return new Response("not found", { status: 404, headers: { "Cache-Control": "public, max-age=600" } });
  }
  return new Response(new Uint8Array(bytes), {
    status: 200,
    headers: { "Content-Type": "image/png", "Cache-Control": "public, max-age=31536000, immutable" },
  });
}
