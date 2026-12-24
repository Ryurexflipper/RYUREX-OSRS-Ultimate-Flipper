"use client";

import { Suspense } from "react";

import { ChristmasHero } from "@/components/christmas/ChristmasHero";
import { HeroBanner } from "@/components/dashboard/HeroBanner";
import { Shell } from "@/components/layout/Shell";
import { LivePricesPanel } from "@/features/live-prices/LivePricesShell";

/**
 * The dashboard is the hero banner plus the live prices panel (filters, presets, favorites, table).
 * Live Prices used to be a separate page; /live-prices now redirects here and its `?index=` filter still works.
 */
export function DashboardShell() {
  return (
    <Shell>
      <ChristmasHero />
      <div className="christmas-hide">
        <HeroBanner />
      </div>
      <Suspense fallback={<div className="rounded-2xl border border-border bg-panel p-6 text-sm text-muted">Loading live prices…</div>}>
        <LivePricesPanel />
      </Suspense>
    </Shell>
  );
}
