/**
 * Keeps the slow server-side results warm so no visitor pays for them.
 *
 * `/api/market-watch` needs ~480 price histories from the Wiki (14 s cold) and `/api/analytics` scans ~400 series
 * on the engine (8-30 s). Both cache their result and refresh in the background, but only when something asks.
 * Asking ourselves shortly after start-up and then every few minutes means the first real visitor, and every one
 * after, gets the cached answer in a fraction of a second.
 */
// The first three are what every item page loads first (search directory, news feed, Wiki mapping): cold they take 3-6 s.
export const WARM_PATHS = ["/api/items", "/api/game-updates?limit=8", "/api/v1/proxy/osrs/mapping", "/api/market-watch", "/api/analytics"] as const;
export const WARM_FIRST_DELAY_MS = 20_000;
export const WARM_EVERY_MS = 5 * 60_000;
const WARM_REQUEST_TIMEOUT_MS = 120_000;

export async function warmOnce(port: string, fetchImpl: typeof fetch = fetch): Promise<void> {
  // One after another: they both lean on the same engine, and a cold start should not hit it twice at once.
  for (const path of WARM_PATHS) {
    try {
      await fetchImpl(`http://127.0.0.1:${port}${path}`, {
        cache: "no-store",
        signal: AbortSignal.timeout(WARM_REQUEST_TIMEOUT_MS),
      });
    } catch {
      // Engine still starting or briefly unreachable: the next round tries again.
    }
  }
}

export function startWarmup(port: string, fetchImpl: typeof fetch = fetch): () => void {
  let running = false;
  const round = () => {
    if (running) return; // a slow round must not stack up behind itself
    running = true;
    void warmOnce(port, fetchImpl).finally(() => {
      running = false;
    });
  };
  const first = setTimeout(round, WARM_FIRST_DELAY_MS);
  const every = setInterval(round, WARM_EVERY_MS);
  // Never keep the process alive just for warming.
  first.unref?.();
  every.unref?.();
  return () => {
    clearTimeout(first);
    clearInterval(every);
  };
}
