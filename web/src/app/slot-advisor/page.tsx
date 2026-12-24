import type { Metadata } from "next";
import { SlotAdvisorClient } from "@/features/slot-advisor/SlotAdvisorClient";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "GE Slots",
  description: "GE Slot Advisor — live offer analysis and action recommendations.",
  path: "/slot-advisor",
});

export default function SlotAdvisorPage() {
  return <SlotAdvisorClient />;
}
