import type { Metadata } from "next";
import { BlocklistClient } from "@/features/blocklist/BlocklistClient";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "Favorites & Blocklist",
  description: "Manage your favorite items and the items excluded from Ryurexflipper flip suggestions.",
  path: "/blocklist",
});

export default function BlocklistPage() {
  return <BlocklistClient />;
}
