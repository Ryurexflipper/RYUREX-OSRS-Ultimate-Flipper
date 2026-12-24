import type { Metadata } from "next";
import { DumpsClient } from "@/features/dumps/DumpsClient";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "Dumps",
  description: "Dumps scanner — items trading at a significant discount.",
  path: "/dumps",
});

export default function DumpsPage() {
  return <DumpsClient />;
}
