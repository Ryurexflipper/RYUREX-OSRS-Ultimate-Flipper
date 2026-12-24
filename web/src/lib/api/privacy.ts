import { apiFetch, getStoredApiKey } from "@/lib/api/client";
import { getStoredSessionToken as getDashboardSessionToken } from "@/lib/api/dashboard";
import { getStoredSessionToken } from "@/lib/api/userAuth";

/** The phrase the server requires before it erases anything. Must match the engine and head. */
export const ERASE_CONFIRM_PHRASE = "DELETE MY DATA";

/** Browser keys that hold credentials. They are never put in the download (the person already has them). */
const SECRET_KEYS = new Set(["ryurex_api_key", "ryurex_session_token", "ryurex_user_session_token"]);

function isOurKey(key: string): boolean {
  return key.startsWith("ryurex");
}

/** What this site keeps in the visitor's own browser, minus credentials. */
export function readBrowserData(): Record<string, string> {
  const out: Record<string, string> = {};
  if (typeof window === "undefined") return out;
  try {
    for (let i = 0; i < window.localStorage.length; i += 1) {
      const key = window.localStorage.key(i);
      if (key && isOurKey(key) && !SECRET_KEYS.has(key)) out[key] = window.localStorage.getItem(key) ?? "";
    }
  } catch {
    // storage blocked: nothing to export
  }
  return out;
}

/** Remove everything this site keeps in the browser, including the login. */
export function clearBrowserData(): void {
  if (typeof window === "undefined") return;
  try {
    const keys: string[] = [];
    for (let i = 0; i < window.localStorage.length; i += 1) {
      const key = window.localStorage.key(i);
      if (key && isOurKey(key)) keys.push(key);
    }
    keys.forEach((key) => window.localStorage.removeItem(key));
    window.sessionStorage.clear();
  } catch {
    // storage blocked: nothing to clear
  }
}

/** The site keeps its login session under one of two names depending on the sign-in path; either one identifies the person. */
function sessionToken(): string {
  return getDashboardSessionToken() || getStoredSessionToken() || "";
}

async function headFetch(path: string, init?: RequestInit): Promise<Response | null> {
  const token = sessionToken();
  if (!token) return null;
  return fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}`, ...(init?.headers ?? {}) },
  });
}

/** Gather everything held about the person: engine data, account service data and what is in this browser. */
export async function collectMyData(): Promise<Record<string, unknown>> {
  const bundle: Record<string, unknown> = {
    generated_at: new Date().toISOString(),
    note: "Your data from ryurexflipper.bond. Your API key and login tokens are left out on purpose.",
    browser: readBrowserData(),
  };
  if (getStoredApiKey()) {
    bundle.engine = await apiFetch<unknown>("/api/v1/sync/me/export");
  }
  const head = await headFetch("/api/v1/auth/me/export");
  if (head) {
    if (!head.ok) throw new Error(`Account export failed (${head.status})`);
    bundle.account = await head.json();
  }
  return bundle;
}

export function downloadJson(filename: string, data: unknown): void {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

/**
 * Erase the person's data everywhere the site keeps it, then clear this browser.
 * The engine goes first (it needs the API key). If it refuses, nothing else is touched, so the person is never left
 * half-erased without knowing it.
 */
export async function eraseMyData(): Promise<void> {
  const body = JSON.stringify({ confirm: ERASE_CONFIRM_PHRASE });
  if (getStoredApiKey()) {
    await apiFetch<unknown>("/api/v1/sync/me", { method: "DELETE", body });
  }
  const head = await headFetch("/api/v1/auth/me", { method: "DELETE", body });
  if (head && !head.ok && head.status !== 401) {
    throw new Error(`Account erase failed (${head.status})`);
  }
  clearBrowserData();
}
