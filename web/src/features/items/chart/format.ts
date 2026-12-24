/** Compact GP label for the price axis: 1.2K / 3.4M / 1.1B. */
export function formatGpCompact(value: number): string {
  if (!Number.isFinite(value)) return "";
  const abs = Math.abs(value);
  const trim = (n: number) => n.toFixed(2).replace(/\.?0+$/, "");
  if (abs >= 1_000_000_000) return `${trim(value / 1_000_000_000)}B`;
  if (abs >= 1_000_000) return `${trim(value / 1_000_000)}M`;
  if (abs >= 10_000) return `${trim(value / 1_000)}K`;
  return Math.round(value).toLocaleString("en-US");
}

export function formatGpFull(value: number): string {
  return Number.isFinite(value) ? `${Math.round(value).toLocaleString("en-US")} gp` : "-";
}

/** Exact price with thousands separators and no unit: buying and selling is about the exact gp, so axes and labels never abbreviate. */
export function formatGpPlain(value: number): string {
  return Number.isFinite(value) ? Math.round(value).toLocaleString("en-US") : "";
}
