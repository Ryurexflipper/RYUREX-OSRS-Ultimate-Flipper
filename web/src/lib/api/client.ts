import { isLiveSite } from "@/lib/siteMode";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:3420";
export const API_KEY_STORAGE_KEY = "ryurex_api_key";

// Routes that require authentication — only these get the API key header.
// Public proxy routes (e.g. /api/v1/proxy/) pass through without auth headers.
const AUTH_REQUIRED_PREFIXES = [
  "/api/v1/auth/",
  "/api/v1/local/",
  "/api/v1/sync/",
  "/api/analytics",
  "/api/slot-advisor",
  "/api/web-config",
  "/api/tracker",
  "/api/paper-trader",
  "/api/market-intel",
  "/api/config",
  "/api/dumps",
  "/api/snipe",
  "/api/opportunities",
  "/api/dip-scan",
];

function _requiresAuth(path: string): boolean {
  return AUTH_REQUIRED_PREFIXES.some((prefix) => path.startsWith(prefix));
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export function getStoredApiKey() {
  if (typeof window === "undefined") {
    return "";
  }
  return String(window.localStorage.getItem(API_KEY_STORAGE_KEY) || "").trim();
}

export function setStoredApiKey(value: string) {
  if (typeof window === "undefined") {
    return;
  }
  const clean = String(value || "").trim();
  if (clean) {
    window.localStorage.setItem(API_KEY_STORAGE_KEY, clean);
  } else {
    window.localStorage.removeItem(API_KEY_STORAGE_KEY);
  }
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const isApiPath = path.startsWith("/api/");
  const isBrowser = typeof window !== "undefined";
  // Silence on live for anon users: route requires auth and no key stored.
  // Return a never-resolving promise so react-query stays in "loading" state
  // (no network request, no error UI). Skipped on local where engine may
  // accept unauthenticated requests.
  if (isBrowser && _requiresAuth(path) && isLiveSite() && !getStoredApiKey()) {
    return new Promise<T>(() => {});
  }
  // Browser requests must stay same-origin so nginx/Next routing handles API proxying.
  const url = isApiPath
    ? (isBrowser ? path : `${API_BASE}${path}`)
    : path;
  const mergedHeaders = new Headers(init?.headers || undefined);
  if (!mergedHeaders.has("Content-Type")) {
    mergedHeaders.set("Content-Type", "application/json");
  }
  // Only attach auth headers to routes that require authentication.
  // Public proxy routes (e.g. /api/v1/proxy/osrs/*) are excluded to avoid
  // leaking the API key in headers that may be logged by intermediate proxies.
  if (_requiresAuth(path)) {
    const storedApiKey = getStoredApiKey();
    if (storedApiKey) {
      if (!mergedHeaders.has("Authorization")) {
        mergedHeaders.set("Authorization", `Bearer ${storedApiKey}`);
      }
    }
  }

  const response = await fetch(url, {
    ...init,
    headers: mergedHeaders,
  });

  if (!response.ok) {
    throw new ApiError(response.status, `${response.status} ${response.statusText} - ${path}${await errorDetail(response)}`);
  }

  return response.json() as Promise<T>;
}

/** The server's own explanation (`{"detail": ...}`), so "502 Bad Gateway" says what actually went wrong. */
async function errorDetail(response: Response): Promise<string> {
  try {
    const body = (await response.clone().json()) as { detail?: unknown };
    const detail = typeof body.detail === "string" ? body.detail : body.detail != null ? JSON.stringify(body.detail) : "";
    return detail ? ` - ${detail.replace(/\s+/g, " ").slice(0, 300)}` : "";
  } catch {
    return "";
  }
}
