import type { Metadata } from "next";
import { SnipeClient } from "@/features/snipe/SnipeClient";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "Snipe",
  description: "Snipe Candidates — items with high spread potential and low recent volume.",
  path: "/snipe",
});

export default function SnipePage() {
  return <SnipeClient />;
}
