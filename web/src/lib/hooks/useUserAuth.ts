"use client";

import { useCallback, useEffect, useState } from "react";
import {
  fetchCurrentUser,
  loginWithApiKey,
  logoutUser,
  type UserSession,
  updateDisplayName,
} from "@/lib/api/userAuth";

export type UserAuthStatus = "idle" | "loading" | "authenticated" | "unauthenticated";

export interface UseUserAuthReturn {
  session: UserSession | null;
  status: UserAuthStatus;
  login: (apiKey: string, displayName?: string) => Promise<void>;
  logout: () => Promise<void>;
  setDisplayName: (name: string) => Promise<void>;
  refresh: () => Promise<void>;
}

export function useUserAuth(): UseUserAuthReturn {
  const [session, setSession] = useState<UserSession | null>(null);
  const [status, setStatus] = useState<UserAuthStatus>("loading");

  const refresh = useCallback(async () => {
    setStatus("loading");
    const user = await fetchCurrentUser();
    if (user) {
      setSession(user);
      setStatus("authenticated");
    } else {
      setSession(null);
      setStatus("unauthenticated");
    }
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function bootstrap() {
      const user = await fetchCurrentUser();
      if (cancelled) return;
      if (user) {
        setSession(user);
        setStatus("authenticated");
      } else {
        setSession(null);
        setStatus("unauthenticated");
      }
    }

    void bootstrap();
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(
    async (apiKey: string, displayName?: string) => {
      setStatus("loading");
      const user = await loginWithApiKey(apiKey, displayName);
      setSession(user);
      setStatus("authenticated");
    },
    []
  );

  const logout = useCallback(async () => {
    await logoutUser();
    setSession(null);
    setStatus("unauthenticated");
  }, []);

  const setDisplayName = useCallback(
    async (name: string) => {
      const updated = await updateDisplayName(name);
      setSession((prev) => (prev ? { ...prev, display_name: updated.display_name } : null));
    },
    []
  );

  return { session, status, login, logout, setDisplayName, refresh };
}
