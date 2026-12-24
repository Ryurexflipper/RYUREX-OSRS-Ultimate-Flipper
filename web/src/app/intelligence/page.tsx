import type { Metadata } from "next";
import { IntelligenceShell } from "@/features/intelligence/IntelligenceShell";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "Intelligence",
  description: "Market intelligence conversions, filters, and trend-aware actions.",
  path: "/intelligence",
});

export default function IntelligencePage() {
  return <IntelligenceShell />;
}