import type { Metadata } from "next";
import { DipClient } from "@/features/dip/DipClient";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "Dip Scanner",
  description: "Dip Scan — items trading below their hourly average with profit potential.",
  path: "/dip",
});

export default function DipPage() {
  return <DipClient />;
}
