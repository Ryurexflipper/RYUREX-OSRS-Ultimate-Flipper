import { ApiError, getStoredApiKey } from "@/lib/api/client";
import { LOGIN_CHANGED_EVENT } from "@/lib/loginChanged";
import { isLiveSite } from "@/lib/siteMode";

export const HEAD_AUTH_STATE_QUERY_KEY = ["head-auth-state"] as const;
export const HEAD_AUTH_PRESENCE_QUERY_KEY = ["head-auth-presence"] as const;

const HEAD_AUTH_PROXY_PREFIX = "/_head";
const HEAD_AUTH_BASE = process.env.NEXT_PUBLIC_HEAD_AUTH_BASE_URL || "http://127.0.0.1:3069";

export type HeadAuthProvider = "discord";

export type HeadBaseUrlChoice = "vps" | "local" | "custom";

export type HeadAuthSource = "canonical" | "legacy-shim" | "missing";

export type HeadAuthState = {
  local: {
    schema_version: number;
    provider: HeadAuthProvider;
    issued_at: number;
    expires_at: number;
    unlocked: boolean;
    user_id: string;
    display_name: string;
    user_scope: string;
    auth_mode: string;
    last_success_at: number;
    last_failure_at: number;
    last_failure_reason: string;
  };
  remote: {
    schema_version: number;
    has_api_key: boolean;
    api_key_ref: string;
    remote_connected: boolean;
    last_success_at: number;
    last_failure_at: number;
    last_failure_reason: string;
    last_validated_at: number;
  };
  source: {
    session: HeadAuthSource;
    remote: HeadAuthSource;
  };
};

export type HeadAuthPresence = {
  local: {
    unlocked: boolean;
    display_name: string;
    user_scope: string;
    auth_mode: string;
    last_success_at: number;
    last_failure_at: number;
    last_failure_reason: string;
  };
  remote: {
    has_api_key: boolean;
    api_key_ref: string;
    /** `****abcd`: only the last characters of the stored key, never the key. */
    api_key_masked?: string;
    /** Base URL chosen in VPS Settings: the VPS (default) or the local engine. */
    base_url_choice?: HeadBaseUrlChoice;
    base_url?: string;
    base_url_custom?: string;
    remote_connected: boolean;
    last_validated_at: number;
    last_success_at: number;
    last_failure_at: number;
    last_failure_reason: string;
  };
  source: {
    session: HeadAuthSource;
    remote: HeadAuthSource;
  };
};

type HeadUnlockPayload = {
  provider?: HeadAuthProvider;
  auth_mode?: string;
  unlocked?: boolean;
  display_name?: string;
  user_scope?: string;
};

function getHeadAuthUrl(path: string) {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  if (typeof window !== "undefined") {
    return `${HEAD_AUTH_PROXY_PREFIX}${normalizedPath}`;
  }
  return `${HEAD_AUTH_BASE}${normalizedPath}`;
}

function _anonOnLive(): boolean {
  if (typeof window === "undefined") return false;
  if (!isLiveSite()) return false;
  return !getStoredApiKey();
}

const _EMPTY_STATE: HeadAuthState = {
  local: { schema_version: 0, provider: "discord", issued_at: 0, expires_at: 0, unlocked: false, user_id: "", display_name: "", user_scope: "", auth_mode: "", last_success_at: 0, last_failure_at: 0, last_failure_reason: "" },
  remote: { schema_version: 0, has_api_key: false, api_key_ref: "", remote_connected: false, last_success_at: 0, last_failure_at: 0, last_failure_reason: "", last_validated_at: 0 },
  source: { session: "missing", remote: "missing" },
};
const _EMPTY_PRESENCE: HeadAuthPresence = {
  local: { unlocked: false, display_name: "", user_scope: "", auth_mode: "", last_success_at: 0, last_failure_at: 0, last_failure_reason: "" },
  remote: { has_api_key: false, api_key_ref: "", remote_connected: false, last_validated_at: 0, last_success_at: 0, last_failure_at: 0, last_failure_reason: "" },
  source: { session: "missing", remote: "missing" },
};

async function headAuthFetch<T>(path: string, init?: RequestInit): Promise<T> {
  // The public edge blocks /_head/auth/presence on purpose (it is the operator's local control plane), so the live
  // site never asks for it; answering "nobody unlocked" here avoids a 403 on every page.
  if (path === "/auth/presence" && typeof window !== "undefined" && isLiveSite()) {
    return _EMPTY_PRESENCE as unknown as T;
  }
  if (_anonOnLive()) {
    if (path === "/auth/state") return _EMPTY_STATE as unknown as T;
    if (path === "/auth/presence") return _EMPTY_PRESENCE as unknown as T;
    // For mutations / validate / remote-connect etc., return a never-resolving
    // promise so react-query stays pending and no error UI surfaces.
    return new Promise<T>(() => {});
  }
  const headers = new Headers(init?.headers || undefined);
  if (!headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(getHeadAuthUrl(path), {
    ...init,
    headers,
    cache: "no-store",
  });

  if (!response.ok) {
    throw new ApiError(response.status, `${response.status} ${response.statusText} - ${path}`);
  }

  return response.json() as Promise<T>;
}

export async function getHeadAuthState() {
  return headAuthFetch<HeadAuthState>("/auth/state");
}

export async function getHeadAuthPresence() {
  return headAuthFetch<HeadAuthPresence>("/auth/presence");
}

export async function unlockHeadAuth(payload: HeadUnlockPayload = {}) {
  const state = await headAuthFetch<HeadAuthState>("/auth/unlock", {
    method: "POST",
    body: JSON.stringify({
      provider: "discord",
      auth_mode: "api_key",
      unlocked: true,
      ...payload,
    }),
  });
  // On the local website the profile follows this login; the live site signs in with a session token instead.
  if (typeof window !== "undefined") window.dispatchEvent(new Event(LOGIN_CHANGED_EVENT));
  return state;
}

/**
 * Store the VPS API key on the local head. With `fromGui` the head reads the key the desktop app already holds
 * (server side), so the key never passes through the browser.
 */
export async function connectHeadAuthRemote(apiKey: string, options: { fromGui?: boolean } = {}) {
  return headAuthFetch<HeadAuthState>("/auth/remote/connect", {
    method: "POST",
    body: JSON.stringify({
      api_key: apiKey,
      api_key_ref: "local",
      ...(options.fromGui ? { from_gui: true } : {}),
    }),
  });
}

export async function disconnectHeadAuthRemote() {
  return headAuthFetch<HeadAuthState>("/auth/remote/disconnect", {
    method: "POST",
  });
}

export async function clearHeadAuth() {
  return headAuthFetch<HeadAuthState>("/auth/clear", {
    method: "POST",
  });
}

export type HeadAuthRemoteKeyHint = {
  has_gui_key: boolean;
  remote_base_url: string;
  api_connection_enabled: boolean;
};

/** The head answers with its full auth state; `remote.remote_connected` / `remote.last_failure_reason` say how the check went. */
export async function validateHeadAuthRemote() {
  return headAuthFetch<HeadAuthState>("/auth/remote/validate", {
    method: "POST",
  });
}

/** Persist the VPS Settings base URL choice on the head (VPS is the default; Local means no VPS connection; Custom is a typed URL the head validates). */
export async function setHeadAuthBaseUrlChoice(choice: HeadBaseUrlChoice, url = "") {
  try {
    return await headAuthFetch<HeadAuthState>("/auth/remote/base-url", {
      method: "POST",
      body: JSON.stringify({ choice, url }),
    });
  } catch (error) {
    // Surface the head's own validation message (for example "host is not allowlisted") instead of a bare status.
    if (error instanceof ApiError && error.status === 400) {
      let detail = "";
      try {
        const response = await fetch(getHeadAuthUrl("/auth/remote/base-url"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ choice, url }),
          cache: "no-store",
        });
        const body = (await response.json()) as { detail?: unknown };
        detail = typeof body.detail === "string" ? body.detail : "";
      } catch {
        detail = "";
      }
      throw new ApiError(400, detail || error.message);
    }
    throw error;
  }
}

export async function getHeadAuthRemoteKeyHint() {
  return headAuthFetch<HeadAuthRemoteKeyHint>("/auth/remote/api-key-hint");
}

export async function logoutHeadAuth() {
  return headAuthFetch<HeadAuthState>("/auth/logout", {
    method: "POST",
  });
}
