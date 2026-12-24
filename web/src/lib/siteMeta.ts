import type { Metadata } from "next";

export const SITE_NAME = "Ryurexflipper";

export const DEFAULT_DESCRIPTION =
  "Free, open-source Grand Exchange flipping tools for Old School RuneScape: live prices, charts and flip tracking, with every profit shown after tax.";

export const OG_IMAGE = {
  url: "/og-image.png",
  width: 1200,
  height: 630,
  alt: "Ryurexflipper: free Grand Exchange flipping tools for Old School RuneScape. Every profit shown after tax.",
};

/**
 * Canonical address and social cards for one page. A page's `openGraph` and `twitter` replace the layout's as a whole
 * (Next does not merge them), so both are written out in full here.
 */
export function pageMetadata({ title, description, path }: { title: string; description: string; path: string }): Metadata {
  const shareTitle = `${title} | ${SITE_NAME}`;
  return {
    title,
    description,
    alternates: { canonical: path },
    openGraph: { type: "website", siteName: SITE_NAME, title: shareTitle, description, url: path, images: [OG_IMAGE] },
    twitter: { card: "summary_large_image", title: shareTitle, description, images: [OG_IMAGE] },
  };
}
