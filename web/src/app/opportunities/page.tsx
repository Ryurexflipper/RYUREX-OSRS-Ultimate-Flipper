import type { Metadata } from "next";
import { OpportunitiesClient } from "@/features/opportunities/OpportunitiesClient";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "Opportunities",
  description: "Persistent alert signals with backtest verdict, tracker status and live margin after tax.",
  path: "/opportunities",
});

export default function OpportunitiesPage() {
  return <OpportunitiesClient />;
}
