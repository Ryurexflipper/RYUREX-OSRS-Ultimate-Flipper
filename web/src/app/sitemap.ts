import type { MetadataRoute } from "next";

/** The guides in public/docs, at their clean addresses (see the rewrites in next.config.ts). */
const DOCS_PAGES = [
  "about",
  "discord",
  "features",
  "gui-tools",
  "live-website",
  "local-setup",
  "methodology",
  "plugin",
  "privacy",
  "sync",
  "terms",
];

/** Public pages only. No lastModified: there is no true per-page change date to report. */
export default function sitemap(): MetadataRoute.Sitemap {
  const baseUrl = (process.env.NEXT_PUBLIC_SITE_URL || "https://ryurexflipper.bond").replace(/\/$/, "");

  const paths = [
    "/dashboard",
    "/start",
    "/items",
    "/intelligence",
    "/news",
    "/methodology",
    "/about",
    "/terms",
    "/privacy",
    "/contact",
    "/docs",
    ...DOCS_PAGES.map((page) => `/docs/${page}`),
  ];

  return paths.map((path) => ({
    url: `${baseUrl}${path}`,
    priority: path === "/dashboard" ? 1 : 0.8,
  }));
}
