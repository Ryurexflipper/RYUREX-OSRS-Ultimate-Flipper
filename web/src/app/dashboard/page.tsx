import type { Metadata } from "next";
import { DashboardShell } from "@/features/dashboard/DashboardShell";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "Dashboard",
  description: "Live Old School RuneScape Grand Exchange prices and flips, with every profit shown after tax.",
  path: "/dashboard",
});

export default function DashboardPage() {
  return <DashboardShell />;
}