"use client";

import { useEffect, useRef } from "react";

/**
 * Phone card mode for a table (see `.stack-table` in globals.css).
 * Put the returned ref and the `stack-table` class on the <table>. After every render each body
 * cell gets `data-label` from its column header text (sort arrows removed), so the card shows
 * "LABEL  value" lines. Pass `labels` to override the header text (for example when the header
 * is not plain text).
 */
export function applyStackTableLabels(table: HTMLTableElement, labels?: string[]) {
  const names =
    labels ??
    Array.from(table.querySelectorAll(":scope > thead > tr:last-child > th")).flatMap((th) => {
      const span = Number((th as HTMLTableCellElement).colSpan) || 1;
      const text = (th.textContent ?? "").replace(/[↑↓▲▼]/g, "").replace(/\s+/g, " ").trim();
      return Array.from({ length: span }, () => text);
    });
  table.querySelectorAll(":scope > tbody > tr").forEach((tr) => {
    let col = 0;
    Array.from(tr.children).forEach((cell) => {
      const span = Number((cell as HTMLTableCellElement).colSpan) || 1;
      if (span === 1 && names[col]) cell.setAttribute("data-label", names[col]);
      else cell.removeAttribute("data-label");
      col += span;
    });
  });
}

export function useStackTableLabels(labels?: string[]) {
  const ref = useRef<HTMLTableElement | null>(null);
  useEffect(() => {
    if (ref.current) applyStackTableLabels(ref.current, labels);
  });
  return ref;
}
