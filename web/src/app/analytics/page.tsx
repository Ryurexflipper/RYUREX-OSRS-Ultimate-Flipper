import type { Metadata } from "next";
import { AnalyticsClient } from "@/features/analytics/AnalyticsClient";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "Analytics",
  description: "Analytics — strategy analytics sorted by expected daily GP.",
  path: "/analytics",
});

export default function AnalyticsPage() {
  return <AnalyticsClient />;
}
