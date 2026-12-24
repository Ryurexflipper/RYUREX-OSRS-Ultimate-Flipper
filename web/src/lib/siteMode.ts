const LIVE_HOSTNAME = "ryurexflipper.bond";
const LOCAL_HOSTNAMES = new Set(["", "localhost", "127.0.0.1", "0.0.0.0", "::1"]);

export function isLiveHostname(hostname: string | null | undefined): boolean {
  return String(hostname || "").toLowerCase() === LIVE_HOSTNAME;
}

export function isPrivateSliceHostname(hostname: string | null | undefined): boolean {
  const normalized = String(hostname || "").toLowerCase();
  return normalized.length > 0 && !LOCAL_HOSTNAMES.has(normalized) && !isLiveHostname(normalized);
}

export function getBrowserHostname(): string {
  if (typeof window === "undefined") {
    return "";
  }
  return window.location.hostname;
}

// Build-time site hostname, derived from NEXT_PUBLIC_SITE_URL. Next inlines this
// value identically into the server render and the client bundle, so basing
// isLiveSite()/isPrivateSliceSite() on it (instead of the runtime
// window.location.hostname, which is "" during SSR) makes them deterministic
// across SSR and hydration. That prevents React #418 hydration mismatches in the
// shared client chrome (Navbar, MarketHealthBar, DashboardShell, …) which branch
// on site mode. Falls back to the runtime hostname only when the env var is
// absent (e.g. some local `next dev` setups) — behaviour identical to before.
function getSiteHostname(): string {
  const configured = process.env.NEXT_PUBLIC_SITE_URL;
  if (configured) {
    try {
      return new URL(configured).hostname.toLowerCase();
    } catch {
      // Malformed URL — fall through to the runtime hostname.
    }
  }
  return getBrowserHostname();
}

export function isLiveSite(): boolean {
  return isLiveHostname(getSiteHostname());
}

export function isPrivateSliceSite(): boolean {
  return isPrivateSliceHostname(getSiteHostname());
}
