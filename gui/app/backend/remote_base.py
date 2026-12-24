"""The API base URL choice shared by the desktop app and the local website: VPS, Local or Custom.

The desktop app keeps the choice in its config (``remote_base_mode`` plus ``remote_api_base_url``, which always holds
the resolved URL so older code keeps working). The head keeps the same choice (``/auth/remote/base-url``) for the
website's VPS Settings. ``push_to_head`` / ``pull_from_head`` keep the two in step; both are best effort because the
head may not be running.
"""
from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse

VPS_URL = "https://ryurexflipper.bond"
LOCAL_URL = "http://127.0.0.1:3420"
LOCAL_HEAD_URL = "http://127.0.0.1:3069"

MODE_VPS = "vps"
MODE_LOCAL = "local"
MODE_CUSTOM = "custom"
MODES = (MODE_VPS, MODE_LOCAL, MODE_CUSTOM)

MODE_LABELS = {
    MODE_VPS: "VPS - https://ryurexflipper.bond",
    MODE_LOCAL: "Local - http://127.0.0.1:3420",
    MODE_CUSTOM: "Custom - type your own",
}

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def normalize_url(url: Any) -> str:
    return str(url or "").strip().rstrip("/")


def is_local_url(url: Any) -> bool:
    host = (urlparse(normalize_url(url)).hostname or "").lower()
    return host in _LOOPBACK_HOSTS


def normalize_mode(mode: Any) -> str:
    value = str(mode or "").strip().lower()
    return value if value in MODES else ""


def infer_mode(url: Any) -> str:
    """Mode for an old config that only has a URL."""
    base = normalize_url(url)
    if not base or base.lower() == VPS_URL:
        return MODE_VPS
    if is_local_url(base):
        return MODE_LOCAL
    return MODE_CUSTOM


def mode_from_config(cfg: Dict[str, Any]) -> str:
    saved = normalize_mode(cfg.get("remote_base_mode"))
    if saved:
        return saved
    url = cfg.get("remote_api_base_url") or cfg.get("remote_site_url") or ""
    return infer_mode(url) if normalize_url(url) else MODE_VPS


def resolve_base_url(mode: Any, custom_url: Any = "") -> str:
    chosen = normalize_mode(mode) or MODE_VPS
    if chosen == MODE_LOCAL:
        return LOCAL_URL
    if chosen == MODE_CUSTOM:
        return normalize_url(custom_url)
    return VPS_URL


def list_sync_target(base_url: Any) -> str:
    """Where the list sync talks. The local engine (3420) does not hold profiles; the local head does, so Local mode
    syncs with the head that the local website reads. Any other URL is used as typed."""
    base = normalize_url(base_url)
    parsed = urlparse(base)
    if is_local_url(base) and (parsed.port or 80) == 3420:
        return LOCAL_HEAD_URL
    return base


def target_name(base_url: Any) -> str:
    """What the list sync talks to, for messages: "the local website", "the VPS" or "the custom server"."""
    base = normalize_url(base_url)
    if is_local_url(base):
        return "the local website"
    if not base or base.lower() == VPS_URL:
        return "the VPS"
    return "the custom server"


def check_api_key(base_url: Any, api_key: str, *, timeout: float = 6.0) -> Optional[bool]:
    """Does the server accept this key? True or False, or None when it cannot be told (offline, server error).

    Asks /plugin/link because it takes the API key itself. On the live site /auth/me only takes a website session, so it
    answers 401 to every API key."""
    base = normalize_url(base_url)
    if not base or not api_key:
        return None
    try:
        resp = _requests().get(f"{base}/api/v1/plugin/link", timeout=timeout, allow_redirects=False,
                               headers={"Authorization": f"Bearer {api_key}", "User-Agent": "RyurexFlipperGUI/1.0"})
    except Exception:
        return None
    if resp.status_code == 200:
        return True
    return False if resp.status_code in (401, 403) else None


def mode_label(base_url: Any, *, has_key: bool, connected: Optional[bool] = None,
               key_ok: Optional[bool] = None) -> str:
    """Status text next to the sync button. ``connected`` is the last list sync, ``key_ok`` the last key check."""
    base = normalize_url(base_url)
    if not base:
        return "Set the API base URL"
    if is_local_url(base):
        return "Localhost mode active"
    if not has_key:
        return "VPS not connected - enter your API key"
    if key_ok is False:
        return "VPS not connected - the server rejected this API key"
    if connected:
        return "VPS Connected - lists synced"
    if connected is False:
        return "Last list sync failed - press Sync both ways to try again"
    if key_ok:
        return "VPS Connected - press Sync both ways to sync your lists"
    return "Checking the VPS connection..."


def _requests():
    import requests

    return requests


_uncached_lock = threading.RLock()


@contextmanager
def uncached():
    """Turn off the app's 5-minute web cache for a request whose answer must be current. One thread at a time: two
    overlapping ones would leave the cache off for good."""
    try:
        import requests_cache
    except ImportError:
        yield
        return
    with _uncached_lock, requests_cache.disabled():
        yield


def push_to_head(mode: str, custom_url: str = "", head_url: str = LOCAL_HEAD_URL, timeout: float = 2.0) -> Tuple[bool, str]:
    """Tell the head which base URL was chosen. Returns (ok, message); the head's own validation message is passed on."""
    try:
        resp = _requests().post(
            f"{head_url}/auth/remote/base-url",
            json={"choice": normalize_mode(mode) or MODE_VPS, "url": normalize_url(custom_url)},
            timeout=timeout,
        )
    except Exception as exc:  # head not running is normal
        return False, f"head not reachable: {exc}"
    if resp.status_code == 200:
        return True, ""
    try:
        detail = str(resp.json().get("detail") or "")
    except Exception:
        detail = ""
    return False, detail or f"head answered HTTP {resp.status_code}"


def pull_from_head(head_url: str = LOCAL_HEAD_URL, timeout: float = 2.0) -> Optional[Tuple[str, str]]:
    """The head's current (mode, custom_url), or None when it cannot be read."""
    try:
        with uncached():
            resp = _requests().get(f"{head_url}/auth/presence", timeout=timeout)
        if resp.status_code != 200:
            return None
        remote = (resp.json() or {}).get("remote") or {}
    except Exception:
        return None
    mode = normalize_mode(remote.get("base_url_choice"))
    if not mode:
        return None
    return mode, normalize_url(remote.get("base_url_custom"))
