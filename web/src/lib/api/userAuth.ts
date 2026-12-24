const USER_SESSION_KEY = "ryurex_user_session_token";

export interface UserSession {
  session_token: string;
  user_scope: string;
  display_name: string;
  expires_at: number;
  is_operator?: boolean;
}

export function getStoredSessionToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(USER_SESSION_KEY);
}

export function setStoredSessionToken(token: string): void {
  localStorage.setItem(USER_SESSION_KEY, token);
}

export function clearStoredSessionToken(): void {
  localStorage.removeItem(USER_SESSION_KEY);
}

export function sessionAuthHeader(): Record<string, string> {
  const token = getStoredSessionToken();
  if (!token) return {};
  return { Authorization: `Bearer ${token}` };
}

export async function loginWithApiKey(
  apiKey: string,
  displayName?: string
): Promise<UserSession> {
  const res = await fetch("/api/v1/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ api_key: apiKey, display_name: displayName ?? "" }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Login failed");
  }
  const data = (await res.json()) as UserSession & { status: string };
  setStoredSessionToken(data.session_token);
  return data;
}

export async function logoutUser(): Promise<void> {
  const token = getStoredSessionToken();
  if (token) {
    await fetch("/api/v1/auth/logout", {
      method: "POST",
      headers: { ...sessionAuthHeader(), "Content-Type": "application/json" },
    }).catch(() => {});
  }
  clearStoredSessionToken();
}

export async function fetchCurrentUser(): Promise<UserSession | null> {
  const token = getStoredSessionToken();
  if (!token) return null;
  const res = await fetch("/api/v1/auth/me", {
    headers: sessionAuthHeader(),
  });
  if (!res.ok) {
    clearStoredSessionToken();
    return null;
  }
  return res.json() as Promise<UserSession>;
}

export async function updateDisplayName(displayName: string): Promise<UserSession> {
  const res = await fetch("/api/v1/auth/me", {
    method: "PATCH",
    headers: { ...sessionAuthHeader(), "Content-Type": "application/json" },
    body: JSON.stringify({ display_name: displayName }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Update failed");
  }
  return res.json() as Promise<UserSession>;
}
