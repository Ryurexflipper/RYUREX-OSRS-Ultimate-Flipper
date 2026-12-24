"use client";

import type { ReactNode } from "react";

import { MiniItemChart } from "@/components/shared/MiniItemChart";

export function TrendChartModal({
  itemId,
  itemName,
  header,
  stats,
  onClose,
}: {
  itemId: number;
  itemName: string;
  header: ReactNode;
  stats: ReactNode;
  onClose: () => void;
}) {
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Trend information"
      tabIndex={-1}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm"
      onClick={(event) => { if (event.target === event.currentTarget) onClose(); }}
      onKeyDown={(event) => { if (event.key === "Escape") onClose(); }}
    >
      <div
        role="presentation"
        className="relative mx-4 w-full max-w-md rounded-2xl border border-border bg-panel p-6 shadow-2xl"
        onClick={(event) => event.stopPropagation()}
      >
        <button type="button" onClick={onClose} className="absolute right-4 top-4 text-muted hover:text-rytext transition">✕</button>
        {header}
        <div className="mb-4 rounded-lg border border-border bg-panel2 p-2">
          {itemId > 0 ? <MiniItemChart itemId={itemId} itemName={itemName} /> : (
            <div className="flex h-24 w-full items-center justify-center text-xs text-muted">No chart available.</div>
          )}
        </div>
        {stats}
      </div>
    </div>
  );
}
