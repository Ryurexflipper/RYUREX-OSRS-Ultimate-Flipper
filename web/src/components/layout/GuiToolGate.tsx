"use client";

import { useEffect, useState, type ReactNode } from "react";
import { Lock } from "lucide-react";
import { useUserAuth } from "@/lib/hooks/useUserAuth";
import { getStoredApiKey } from "@/lib/api/client";
import { isLiveSite } from "@/lib/siteMode";

/**
 * Walls the GUI Tools pages on the live site: they need a connection to the Ryurex server, the same rule the
 * settings menu uses ("VPS Connected"): a web login session OR a saved VPS API key. Without either, the page is
 * shown greyed out with an explanation and nothing is fetched, so there are no 401 errors.
 * Local runs (localhost) are never gated.
 */
export function useServerConnection() {
  const { status } = useUserAuth();
  // null until read after mount (localStorage is not available during the server render).
  const [hasKey, setHasKey] = useState<boolean | null>(null);
  useEffect(() => {
    const read = () => setHasKey(Boolean(getStoredApiKey()));
    read();
    // Picks up a key saved or removed in the menu (same tab polls cheaply, other tabs fire "storage").
    window.addEventListener("storage", read);
    const timer = window.setInterval(read, 2000);
    return () => {
      window.removeEventListener("storage", read);
      window.clearInterval(timer);
    };
  }, []);

  const connected = !isLiveSite() || status === "authenticated" || Boolean(hasKey);
  const checking = !connected && (hasKey === null || status === "loading" || status === "idle");
  return { connected, checking };
}

/** Renders children only when connected (or local); nothing otherwise. For header widgets that fetch data. */
export function ConnectedOnly({ children }: { children: ReactNode }) {
  const { connected } = useServerConnection();
  return connected ? <>{children}</> : null;
}

export function GuiToolGate({ title, children }: { title: string; children: ReactNode }) {
  const { connected, checking } = useServerConnection();
  if (connected) {
    return <>{children}</>;
  }
  return (
    <div className="relative mx-auto w-full max-w-3xl px-[var(--gutter)] py-10">
      <div aria-hidden className="pointer-events-none select-none space-y-3 opacity-30 grayscale">
        <div className="h-8 w-1/2 rounded-lg bg-panel2" />
        <div className="h-40 rounded-2xl border border-border bg-panel" />
        <div className="h-40 rounded-2xl border border-border bg-panel" />
      </div>
      <div className="absolute inset-0 flex items-center justify-center px-[var(--gutter)]">
        <div className="max-w-md rounded-2xl border border-border bg-panel/95 p-6 text-center shadow-2xl">
          <Lock className="mx-auto mb-3 text-muted" size={28} />
          <h1 className="mb-2 text-lg font-semibold text-rytext">{title}</h1>
          {checking ? (
            <p className="text-sm text-muted">Checking your connection…</p>
          ) : (
            <>
              <p className="mb-2 text-sm text-muted">
                You are not connected to the Ryurexflipper server, so this tool is not available here.
              </p>
              <p className="text-sm text-muted">
                Log in with your API key (menu at the top right; get a key with <code>!apikey</code> in the
                Ryurexflipper Discord), or run Ryurexflipper on your own computer.
              </p>
              <p className="mt-2 text-sm text-muted">
                Desktop app (Python GUI): log in there with the same API key, and you will be authenticated here too.
              </p>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
