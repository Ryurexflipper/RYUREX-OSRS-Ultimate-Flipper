import type { Metadata } from "next";
import { TrackingShell } from "@/features/tracking/TrackingShell";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "Tracking",
  description: "Track, review, and sync your registered flips between local app and VPS profile in Ryurexflipper.",
  path: "/tracking",
});

export default function TrackingPage() {
  return <TrackingShell />;
}
