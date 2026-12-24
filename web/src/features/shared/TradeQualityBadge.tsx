"use client";

import { useState, useRef, useEffect } from "react";
import { cn } from "@/lib/utils/cn";
import type { TradeGrade } from "@/lib/api/live-prices";

const GRADE_STYLES: Record<TradeGrade, string> = {
  S: "border-[#d7b900] bg-[rgba(215,185,0,0.12)] text-[#d7b900]",
  A: "border-ok bg-[rgba(0,210,110,0.1)] text-ok",
  B: "border-accent bg-[rgba(77,163,255,0.12)] text-accent",
  C: "border-[#d97706] bg-[rgba(217,119,6,0.1)] text-[#d97706]",
  D: "border-bad bg-[rgba(255,92,122,0.08)] text-bad",
};

interface TradeQualityBadgeProps {
  grade: TradeGrade;
  score: number;
  rationale: string[];
  onClick?: (event: React.MouseEvent) => void;
}

export function TradeQualityBadge({ grade, score, rationale, onClick }: TradeQualityBadgeProps) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function handler(event: MouseEvent) {
      if (ref.current && !ref.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [open]);

  return (
    <div ref={ref} className="relative inline-block">
      <button
        type="button"
        onClick={(event) => {
          event.stopPropagation();
          onClick?.(event);
          setOpen((prev) => !prev);
        }}
        className={cn(
          "inline-flex h-6 w-8 items-center justify-center rounded border text-[11px] font-bold transition hover:opacity-90",
          GRADE_STYLES[grade],
        )}
        aria-label={`Trade quality ${grade} (score ${score})`}
        title={`Quality ${grade} — ${score}/100`}
      >
        {grade}
      </button>

      {open ? (
        <div
          className="absolute bottom-full left-1/2 z-50 mb-2 w-52 -translate-x-1/2 rounded-xl border border-border bg-panel p-3 shadow-2xl"
          onClick={(e) => e.stopPropagation()}
        >
          <div className="mb-2 flex items-center justify-between">
            <span className={cn("text-xs font-bold uppercase tracking-wide", GRADE_STYLES[grade].split(" ").pop())}>
              Grade {grade}
            </span>
            <span className="text-xs text-muted">{score}/100</span>
          </div>
          <ul className="space-y-1">
            {rationale.map((tag) => (
              <li key={tag} className="flex items-start gap-1.5 text-xs text-muted">
                <span className="mt-0.5 text-rytext">▸</span>
                <span>{tag}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
