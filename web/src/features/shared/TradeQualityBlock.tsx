"use client";

import { cn } from "@/lib/utils/cn";
import type { TradeGrade } from "@/lib/api/live-prices";

const GRADE_STYLES: Record<TradeGrade, { border: string; bg: string; text: string; bar: string }> = {
  S: { border: "border-[#d7b900]", bg: "bg-[rgba(215,185,0,0.1)]", text: "text-[#d7b900]", bar: "bg-[#d7b900]" },
  A: { border: "border-ok", bg: "bg-[rgba(0,210,110,0.08)]", text: "text-ok", bar: "bg-ok" },
  B: { border: "border-accent", bg: "bg-[rgba(77,163,255,0.1)]", text: "text-accent", bar: "bg-accent" },
  C: { border: "border-[#d97706]", bg: "bg-[rgba(217,119,6,0.08)]", text: "text-[#d97706]", bar: "bg-[#d97706]" },
  D: { border: "border-bad", bg: "bg-[rgba(255,92,122,0.07)]", text: "text-bad", bar: "bg-bad" },
};

const GRADE_LABEL: Record<TradeGrade, string> = {
  S: "Excellent",
  A: "Good",
  B: "Average",
  C: "Below average",
  D: "Poor",
};

interface TradeQualityBlockProps {
  grade: TradeGrade;
  score: number;
  rationale: string[];
  className?: string;
}

export function TradeQualityBlock({ grade, score, rationale, className }: TradeQualityBlockProps) {
  const styles = GRADE_STYLES[grade];
  const pct = Math.round(score);

  return (
    <div className={cn("rounded-xl border p-4", styles.border, styles.bg, className)}>
      <div className="flex items-center justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-muted">Trade quality</p>
          <div className="mt-0.5 flex items-baseline gap-2">
            <span className={cn("text-2xl font-extrabold", styles.text)}>{grade}</span>
            <span className="text-sm text-muted">{GRADE_LABEL[grade]}</span>
          </div>
        </div>
        <div className="text-right">
          <span className={cn("text-3xl font-extrabold tabular-nums", styles.text)}>{score}</span>
          <span className="ml-0.5 text-xs text-muted">/100</span>
        </div>
      </div>

      {/* Score bar */}
      <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-panel2">
        <div
          className={cn("h-full rounded-full transition-all", styles.bar)}
          style={{ width: `${pct}%` }}
        />
      </div>

      {/* Rationale tags */}
      <div className="mt-3 flex flex-wrap gap-1.5">
        {rationale.map((tag) => (
          <span
            key={tag}
            className="rounded-md border border-border bg-panel2 px-2 py-0.5 text-[11px] text-muted"
          >
            {tag}
          </span>
        ))}
      </div>
    </div>
  );
}
