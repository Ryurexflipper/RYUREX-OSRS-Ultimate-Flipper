"use client";

import { useMemo, useSyncExternalStore } from "react";

type ClientUnixTimeProps = {
  unixTs: number | null | undefined;
  kind?: "date" | "time" | "datetime";
  empty?: string;
};

function formatUnixTime(unixTs: number | null | undefined, kind: "date" | "time" | "datetime"): string {
  const parsed = Number(unixTs || 0);
  if (!Number.isFinite(parsed) || parsed <= 0) {
    return "";
  }

  const date = new Date(parsed * 1000);
  if (kind === "date") {
    return date.toLocaleDateString();
  }
  if (kind === "time") {
    return date.toLocaleTimeString();
  }
  return date.toLocaleString();
}

export function ClientUnixTime({ unixTs, kind = "datetime", empty = "-" }: ClientUnixTimeProps) {
  const mounted = useSyncExternalStore(
    () => () => {},
    () => true,
    () => false,
  );

  const formatted = useMemo(() => formatUnixTime(unixTs, kind), [kind, unixTs]);

  return <span suppressHydrationWarning>{mounted ? (formatted || empty) : empty}</span>;
}
