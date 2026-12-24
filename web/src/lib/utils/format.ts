import { formatDistanceToNowStrict } from "date-fns";

/** Exact gp with thousands separators: buying and selling is about the exact price, so prices are never abbreviated to K / M / B. */
export function formatGP(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) {
    return "-";
  }
  return Math.round(value).toLocaleString("en-US");
}

export function formatVolume(value: number | null | undefined): string {
  if (value == null) {
    return "-";
  }
  if (value >= 1_000_000) {
    return `${(value / 1_000_000).toFixed(1)}M`;
  }
  if (value >= 1_000) {
    return `${(value / 1_000).toFixed(0)}K`;
  }
  return value.toLocaleString();
}

export function formatAge(unixTs: number | string | null | undefined): string {
  if (unixTs == null || unixTs === "") {
    return "-";
  }

  const parsed = typeof unixTs === "string" ? Date.parse(unixTs) : unixTs * 1000;
  if (!Number.isFinite(parsed) || parsed <= 0) {
    return "-";
  }

  return formatDistanceToNowStrict(new Date(parsed), { addSuffix: true });
}