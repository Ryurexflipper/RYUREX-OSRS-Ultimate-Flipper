import type { Metadata } from "next";
import { AlertsClient } from "@/features/alerts/AlertsClient";
import { pageMetadata } from "@/lib/siteMeta";

export const metadata: Metadata = pageMetadata({
  title: "Alerts",
  description: "View and manage your price alerts in Ryurexflipper.",
  path: "/alerts",
});

export default function AlertsPage() {
  return <AlertsClient />;
}
