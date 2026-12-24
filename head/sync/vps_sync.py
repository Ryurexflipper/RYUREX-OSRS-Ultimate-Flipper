"""Local ↔ VPS per-user profile sync bridge.

A local head instance pushes/pulls a user's profile to/from the VPS head over the
public per-user surface (`/api/v1/auth/login` + `/api/v1/sync/pull|push`).

Reconciliation is **last-write-wins by `updated_at`** at the whole-profile level:
the side whose profile was modified more recently wins. This matches the
whole-blob storage in `user_web_profile_v3` and is sufficient for one user syncing
their own devices. (Row-level merge with per-resource tombstones — see
`VPS/SYNC_API_SPEC.md` — is a future refinement.)

The caller is responsible for validating `base_url` (use
`AuthService._validate_remote_base_url` for the SSRF-safe HTTPS/allowlist check)
before calling here. HTTP is injected via `post_json` so it can be tested without
a network.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from head.auth.service import tls_context
from head.paths import DB_PATH
from head.profile_store import load_web_profile, upsert_web_profile

_TIMEOUT_SECONDS = 15

_SYNC_RESOURCE_KEYS = (
    "favorites",
    "blocklist",
    "alerts",
    "account_settings",
    "theme_settings",
    "live_price",
    "presets",
)

PostJson = Callable[[str, dict[str, Any], dict[str, str] | None], "tuple[int, dict[str, Any]]"]


def _post_json(url: str, body: dict[str, Any], headers: dict[str, str] | None = None) -> tuple[int, dict[str, Any]]:
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "User-Agent": "ryurex-head/1.0",
            **(headers or {}),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS, context=tls_context()) as response:
            raw = response.read().decode("utf-8") or "{}"
            return int(getattr(response, "status", 200) or 200), json.loads(raw)
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8") or "{}")
        except Exception:
            payload = {}
        return int(exc.code or 502), payload
    except Exception as exc:  # network/DNS/timeout
        return 0, {"detail": f"request failed: {exc}"}


def _resources_from_profile(profile: dict[str, Any]) -> dict[str, Any]:
    return {
        "favorites": list(profile.get("favorites") or []),
        "blocklist": list(profile.get("blocklist") or []),
        "alerts": list(profile.get("alerts") or []),
        "account_settings": dict(profile.get("account_settings") or {}),
        "theme_settings": dict(profile.get("theme_settings") or {}),
        "live_price": dict(profile.get("live_price") or {}),
        "presets": dict(profile.get("presets") or {}),
    }


def _apply_resources_locally(user_scope: str, resources: dict[str, Any], *, db_path: Path) -> dict[str, Any]:
    kwargs: dict[str, Any] = {}
    for key in ("favorites", "blocklist", "alerts"):
        value = resources.get(key)
        kwargs[key] = list(value) if isinstance(value, list) else None
    for key in ("account_settings", "theme_settings", "live_price", "presets"):
        value = resources.get(key)
        kwargs[key] = dict(value) if isinstance(value, dict) else None
    return upsert_web_profile(
        user_scope,
        db_path=db_path,
        source="vps-pull",
        last_write_origin="vps-sync-pull",
        **kwargs,
    )


def _coerce_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def sync_profile_with_vps(
    *,
    api_key: str,
    base_url: str,
    local_user_scope: str,
    db_path: Path = DB_PATH,
    post_json: PostJson = _post_json,
) -> dict[str, Any]:
    """Sync one user's profile between this local head and the VPS head.

    Returns a result dict: ``{"status": "ok", "direction": "local->vps"|"vps->local"|"in-sync",
    "local_version", "vps_version"}`` on success, or ``{"status": "error", "stage", ...}``.
    """
    base = str(base_url or "").rstrip("/")
    if not base:
        return {"status": "error", "stage": "config", "detail": "VPS base URL is empty"}
    if not str(api_key or "").strip():
        return {"status": "error", "stage": "config", "detail": "api key is empty"}

    # 1. authenticate to the VPS head
    status, login = post_json(f"{base}/api/v1/auth/login", {"api_key": api_key}, None)
    token = str((login or {}).get("session_token") or "")
    if status != 200 or not token:
        return {"status": "error", "stage": "login", "http_status": status,
                "detail": (login or {}).get("detail") or "vps login failed"}
    auth = {"Authorization": f"Bearer {token}"}

    # 2. pull the VPS snapshot
    status, pull = post_json(f"{base}/api/v1/sync/pull", {"since_version": 0}, auth)
    if status != 200:
        return {"status": "error", "stage": "pull", "http_status": status,
                "detail": (pull or {}).get("detail") or "vps pull failed"}
    vps_version = _coerce_int((pull or {}).get("version"))
    vps_updated_at = _coerce_int((pull or {}).get("updated_at"))
    vps_resources = (pull or {}).get("resources") if isinstance((pull or {}).get("resources"), dict) else {}

    # 3. local snapshot
    local = load_web_profile(local_user_scope, db_path=db_path)
    local_updated_at = _coerce_int(local.get("updated_at"))

    # 4. last-write-wins by updated_at
    if local_updated_at == 0 and vps_updated_at == 0:
        return {"status": "ok", "direction": "in-sync", "local_version": _coerce_int(local.get("version")),
                "vps_version": vps_version}

    if local_updated_at >= vps_updated_at:
        # push local → VPS (base_version is the version we just pulled)
        status, push = post_json(
            f"{base}/api/v1/sync/push",
            {"base_version": vps_version, "resources": _resources_from_profile(local)},
            auth,
        )
        if status != 200:
            return {"status": "error", "stage": "push", "http_status": status,
                    "detail": (push or {}).get("detail") or (push or {}).get("status") or "vps push failed"}
        return {"status": "ok", "direction": "local->vps",
                "local_version": _coerce_int(local.get("version")),
                "vps_version": _coerce_int((push or {}).get("version"))}

    # apply VPS → local
    applied = _apply_resources_locally(local_user_scope, dict(vps_resources or {}), db_path=db_path)
    return {"status": "ok", "direction": "vps->local",
            "local_version": _coerce_int(applied.get("version")),
            "vps_version": vps_version}
