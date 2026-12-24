import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { isLiveSite } from "@/lib/siteMode";
import { MarketIntelClient } from "@/features/market-intel/MarketIntelClient";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "Fleet Simulator & Market Intel",
  description: "Fleet Simulator & Market Intel: local fleet results and market intelligence signals.",
  path: "/market-intel",
});

export default async function MarketIntelPage({ searchParams }: { searchParams: Promise<{ tab?: string }> }) {
  // Local dashboard and GUI only; neither the fleet simulator nor Market Intel is offered on the public site.
  if (isLiveSite()) notFound();
  const { tab } = await searchParams;
  return <MarketIntelClient initialTab={tab === "fleet" ? "fleet" : "signals"} />;
}
