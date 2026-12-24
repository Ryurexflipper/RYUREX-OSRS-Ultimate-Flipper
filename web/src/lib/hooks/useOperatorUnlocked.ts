"use client";

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { HEAD_AUTH_PRESENCE_QUERY_KEY, getHeadAuthPresence } from "@/lib/api/headAuth";
import { getStoredApiKey } from "@/lib/api/client";
import { useUserAuth } from "@/lib/hooks/useUserAuth";
import { isLiveSite } from "@/lib/siteMode";

/**
 * Blocklist and Trading & Alerts edit the single shared engine instance's config and global blocklist. On the live
 * site they unlock for any logged-in user OR anyone with a stored VPS API key ("VPS Connected"); locally they unlock
 * with the local head auth presence. Same rule the top-right menu used before these panels moved to GUI Tools.
 */
export function useOperatorUnlocked() {
  const isLiveRuntimeSite = isLiveSite();
  const { session } = useUserAuth();
  // localStorage-derived: start false and hydrate after mount so the first client render matches the SSR HTML.
  const [liveApiKeyStored, setLiveApiKeyStored] = useState(false);
  useEffect(() => {
    if (!isLiveRuntimeSite) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- hydrate from localStorage after mount
    setLiveApiKeyStored(Boolean(getStoredApiKey()));
  }, [isLiveRuntimeSite]);
  const { data: headAuthPresence } = useQuery({
    queryKey: HEAD_AUTH_PRESENCE_QUERY_KEY,
    queryFn: getHeadAuthPresence,
    enabled: !isLiveRuntimeSite,
    retry: 1,
    refetchInterval: 30_000,
  });
  const localUnlocked = Boolean(headAuthPresence?.local.unlocked);
  const operatorUnlocked = isLiveRuntimeSite ? Boolean(session) || liveApiKeyStored : localUnlocked;
  // Only the live site ever locks these panels; local runs stay editable like the old menu buttons.
  const readOnly = isLiveRuntimeSite && !operatorUnlocked;
  return { isLiveRuntimeSite, operatorUnlocked, readOnly };
}
