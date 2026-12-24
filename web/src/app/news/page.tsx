import type { Metadata } from "next";
import { Shell } from "@/components/layout/Shell";
import { NewsClient } from "@/features/news/NewsClient";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "News",
  description: "Old School RuneScape news and game updates, so you can see what moved a price.",
  path: "/news",
});

export default function NewsPage() {
  return (
    <Shell>
      <NewsClient />
    </Shell>
  );
}
