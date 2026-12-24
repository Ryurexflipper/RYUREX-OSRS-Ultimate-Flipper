"use client";

import { useEffect, useState } from "react";
import { cn } from "@/lib/utils/cn";

type RefreshStatus = { lastTs: number | null; intervalSec: number; nextTs: number | null; ok: boolean };

const RESYNC_MS = 60_000;
const STALE_AFTER_SEC = 180;

export function formatCountdown(sec: number): string {
  const s = Math.max(0, Math.floor(sec));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function clock(ts: number): string {
  const d = new Date(ts * 1000);
  return [d.getHours(), d.getMinutes(), d.getSeconds()].map((n) => String(n).padStart(2, "0")).join(":");
}

/** Top-bar pill: when prices last refreshed and a live countdown to the next 1-minute refresh. */
export function PriceRefreshPill() {
  const [status, setStatus] = useState<RefreshStatus | null>(null);
  const [now, setNow] = useState(() => Math.floor(Date.now() / 1000));

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const res = await fetch("/api/prices/refresh-status", { cache: "no-store" });
        const data = (await res.json()) as RefreshStatus;
        if (alive) setStatus(data);
      } catch {
        if (alive) setStatus(null);
      }
    };
    void load();
    const sync = setInterval(load, RESYNC_MS);
    const tick = setInterval(() => setNow(Math.floor(Date.now() / 1000)), 1000);
    return () => {
      alive = false;
      clearInterval(sync);
      clearInterval(tick);
    };
  }, []);

  if (!status || status.lastTs == null) return null;
  const stale = now - status.lastTs > STALE_AFTER_SEC;
  const remaining = (status.nextTs ?? status.lastTs + status.intervalSec) - now;
  return (
    <span
      data-testid="price-refresh-pill"
      title={`Prices updated ${clock(status.lastTs)}, refreshed every minute`}
      className={cn(
        "hidden h-6 shrink-0 items-center gap-1 rounded-full border border-border bg-panel px-2 text-[11px] md:inline-flex",
        stale ? "text-bad" : "text-muted",
      )}
    >
      {stale ? (
        <>
          Prices stale<span className="hidden min-[1600px]:inline"> · updated {clock(status.lastTs)}</span>
        </>
      ) : (
        <>
          {/* Narrower screens get the countdown only, so the toolbar menu keeps to one line. */}
          <span className="hidden min-[1600px]:inline">Prices updated {clock(status.lastTs)} · next</span>
          <span className="min-[1600px]:hidden">Prices</span> {remaining > 0 ? formatCountdown(remaining) : "now"}
        </>
      )}
    </span>
  );
}
