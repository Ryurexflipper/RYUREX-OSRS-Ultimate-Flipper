import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { requestHostnameFromRequest } from "@/lib/publicBoundary";
import { isPrivateSliceHostname } from "@/lib/siteMode";

export function proxy(request: NextRequest) {
  const pathname = request.nextUrl.pathname;
  const blockedPrivateRoutes = pathname === "/tracking" || pathname.startsWith("/tracking/") || pathname === "/market-intel" || pathname.startsWith("/market-intel/");

  // Tracking + Market Intel are local-first pages backed by the engine's
  // /api/v1/local/* endpoints. They are valid on localhost (operator machine)
  // and on the live VPS host, but must stay hidden on the suspended-cutover
  // "private slice" deployment, which has no local engine and must not leak
  // local-only surfaces. Block ONLY the private slice — not localhost.
  if (blockedPrivateRoutes && isPrivateSliceHostname(requestHostnameFromRequest(request))) {
    return new NextResponse("Not Found", { status: 404, headers: { "content-type": "text/plain; charset=utf-8" } });
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/tracking/:path*", "/market-intel/:path*"],
};
