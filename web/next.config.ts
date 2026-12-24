import type { NextConfig } from "next";
import path from "node:path";

/**
 * `/api/v1/sync/*` belongs to two services. The head owns the per-session routes the website uses (bootstrap,
 * favorites, blocklist, preferences, item-alerts, pull, push). The engine owns the key-authenticated routes the
 * desktop client pushes to. These must be matched before the generic head rule, otherwise the head answers
 * 404 and the desktop's tracker, web-config, paper-trader, chart-layout and snapshot sync can never arrive.
 */
export const ENGINE_SYNC_SEGMENTS = ["flips", "web-config", "paper-trader", "chart-layouts", "gui-snapshot", "me"] as const;

const nextConfig: NextConfig = {
  basePath: process.env.NEXT_PUBLIC_BASE_PATH || "",
  output: "standalone",
  // Do not announce the framework in an X-Powered-By header.
  poweredByHeader: false,
  // Lets `next upgrade` offer security-only patch upgrades (set by `next upgrade --agent=security`).
  experimental: {
    agentUpgrade: "security",
  },
  outputFileTracingRoot: path.resolve(__dirname),
  turbopack: {
    root: path.resolve(__dirname),
  },

  images: {
    remotePatterns: [
      { protocol: "http", hostname: "127.0.0.1" },
    ],
  },
  async rewrites() {
    // Server-side proxy targets. Rewrites are resolved at build time. ENGINE_INTERNAL_URL / HEAD_INTERNAL_URL
    // (in-container addresses) win; when unset the public build values are used, as on the VPS.
    const apiBase = process.env.ENGINE_INTERNAL_URL || process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:3420";
    const headAuthBase = process.env.HEAD_INTERNAL_URL || process.env.NEXT_PUBLIC_HEAD_AUTH_BASE_URL || "http://127.0.0.1:3069";
    const afterFiles: Array<{ source: string; destination: string; basePath?: false }> = [
      // The guides are static pages in public/docs, served without .html: /docs and /docs/<page>.
      { source: "/docs", destination: "/docs/index.html" },
      { source: "/docs/:page([a-z0-9-]+)", destination: "/docs/:page.html" },
      {
        source: "/health",
        destination: `${apiBase}/health`,
        basePath: false,
      },
      {
        source: "/_head/:path*",
        destination: `${headAuthBase}/:path*`,
        basePath: false,
      },
      {
        source: "/api/v1/auth/:path*",
        destination: `${headAuthBase}/api/v1/auth/:path*`,
        basePath: false,
      },
      ...ENGINE_SYNC_SEGMENTS.map((segment) => ({
        source: `/api/v1/sync/${segment}/:path*`,
        destination: `${apiBase}/api/v1/sync/${segment}/:path*`,
        basePath: false as const,
      })),
      {
        source: "/api/v1/sync/paper-trader",
        destination: `${apiBase}/api/v1/sync/paper-trader`,
        basePath: false,
      },
      {
        source: "/api/v1/sync/:path*",
        destination: `${headAuthBase}/api/v1/sync/:path*`,
        basePath: false,
      },
      {
        source: "/api/:path*",
        destination: `${apiBase}/api/:path*`,
        basePath: false,
      },
    ];
    // One address for every item icon: /icons/item/<id>.png. The bundled file answers it as a plain static asset (the
    // proxy serves .png paths without the bot check, so Discord can fetch it). This rewrite runs only when there is no such
    // file (public files are matched first), an item newer than the bundled set: the route downloads it once, keeps it, and
    // serves it from then on. (A `fallback` rewrite to an app route answers 500 in the production server; this does not.)
    afterFiles.unshift({ source: "/icons/item/:file", destination: "/api/item-icon" });
    return afterFiles;
  },
  async headers() {
    // Pages that list people's display names must stay out of search engines, even if a crawler ignores the page's meta tag.
    return [
      { source: "/members", headers: [{ key: "X-Robots-Tag", value: "noindex, nofollow, noarchive" }] },
      {
        // Baseline hardening for every page and API route. HSTS and CSP stay at the edge / later: a CSP needs a
        // report-only trial first because Next injects inline scripts.
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "SAMEORIGIN" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=(), usb=()" },
          { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
        ],
      },
    ];
  },
  async redirects() {
    return [
      // Old .html addresses of the guides. Temporary on purpose: a cached permanent redirect would loop in visitors'
      // browsers if an older build, which sends /docs to /docs/index.html, were ever rolled back to.
      { source: "/docs/index.html", destination: "/docs", permanent: false },
      { source: "/docs/index", destination: "/docs", permanent: false },
      { source: "/docs/:page([a-z0-9-]+).html", destination: "/docs/:page", permanent: false },
      {
        source: "/v1",
        destination: "/dashboard",
        permanent: true,
      },
      {
        source: "/v1/:path*",
        destination: "/:path*",
        permanent: true,
      },
      {
        source: "/overview",
        destination: "/dashboard",
        permanent: true,
      },
      // Live Prices now lives on the dashboard (query string, e.g. ?index=, is carried over).
      {
        source: "/live-prices",
        destination: "/dashboard",
        permanent: true,
      },
    ];
  },
};

export default nextConfig;
