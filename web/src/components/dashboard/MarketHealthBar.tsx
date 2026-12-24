"use client";

import { useQuery } from "@tanstack/react-query";
import { RefreshCw, Wifi, WifiOff } from "lucide-react";
import { getHeadAuthPresence, HEAD_AUTH_PRESENCE_QUERY_KEY } from "@/lib/api/headAuth";
import { getStoredApiKey } from "@/lib/api/client";
import { isLiveSite } from "@/lib/siteMode";
import { cn } from "@/lib/utils/cn";

export function MarketHealthBar({ onRefresh }: { onRefresh: () => void }) {
  const presenceEnabled = typeof window === "undefined" ? false : (!isLiveSite() || Boolean(getStoredApiKey()));
  const { data: authPresence, isError: authPresenceError } = useQuery({
    queryKey: HEAD_AUTH_PRESENCE_QUERY_KEY,
    queryFn: getHeadAuthPresence,
    enabled: presenceEnabled,
    retry: 1,
    refetchInterval: 60_000,
  });

  const remoteOk = Boolean(authPresence?.remote.remote_connected);
  const discordOk = Boolean(authPresence?.local.unlocked);
  const authLabel = "Session";
  const discordText = discordOk
    ? `${authLabel}: ${authPresence?.local.display_name || "Authorized"}`
    : `${authLabel}: Offline`;

  return (
    <div className="mb-4 flex items-center gap-3 rounded-xl border border-border bg-panel px-3 py-2 text-sm">
      <span className={cn("flex items-center gap-1.5", remoteOk ? "text-ok" : "text-bad")}>
        {remoteOk ? <Wifi size={14} /> : <WifiOff size={14} />}
        VPS
      </span>
      <span className={cn("truncate rounded-md border px-2 py-1 text-xs", discordOk ? "border-ok/40 text-ok" : "border-border text-muted")}>
        {discordText}
      </span>
      {authPresenceError ? (
        <span className="rounded-md border border-bad/40 px-2 py-1 text-xs text-bad">API probe degraded</span>
      ) : null}
      <button
        type="button"
        onClick={onRefresh}
        className="ml-auto flex items-center gap-1.5 text-muted transition-colors hover:text-rytext"
        aria-label="Refresh"
      >
        <RefreshCw size={13} />
        Refresh
      </button>
    </div>
  );
}
