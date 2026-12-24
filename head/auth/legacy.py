from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from head.auth.store import default_session


def _first_str(raw: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = raw.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def _first_int(raw: dict[str, Any], *keys: str) -> int:
    for key in keys:
        value = raw.get(key)
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return 0


def _is_legacy_unlocked(raw: dict[str, Any], issued_at: int) -> bool:
    auth_success = bool(raw.get("auth_success", False))
    if not auth_success:
        return False

    if issued_at <= 0:
        return False

    return (int(time.time()) - issued_at) < (6 * 60 * 60)


def load_legacy_session(path: Path) -> tuple[dict[str, Any] | None, bool, str]:
    if not path.is_file():
        return None, False, ""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None, True, "corrupt legacy auth session"
    if not isinstance(raw, dict):
        return None, True, "corrupt legacy auth session"

    user = raw.get("user") if isinstance(raw.get("user"), dict) else {}
    defaults = default_session()
    issued_at = _first_int(raw, "issued_at", "created_at", "authenticated_at")
    user_id = _first_str(raw, "user_id", "discord_user_id", "discord_id") or _first_str(user, "id")
    display_name = (
        _first_str(raw, "display_name", "global_name", "username", "discord_username", "key_id")
        or _first_str(user, "display_name", "name", "username")
    )
    unlocked = _is_legacy_unlocked(raw, issued_at)

    defaults.update(
        {
            "issued_at": issued_at,
            "expires_at": _first_int(raw, "expires_at", "expiry", "expires"),
            "unlocked": unlocked,
            "user_id": user_id,
            "display_name": display_name,
            "user_scope": _first_str(raw, "user_scope", "scope", "connection_id", "key_id"),
            "auth_mode": _first_str(raw, "auth_mode") or defaults["auth_mode"],
            "last_success_at": _first_int(raw, "last_success_at", "issued_at", "authenticated_at"),
        }
    )
    return defaults, True, ""


def build_legacy_session_mirror(session: dict[str, Any]) -> dict[str, Any]:
    issued_at = _first_int(session, "issued_at", "last_success_at")
    display_name = _first_str(session, "display_name", "user_scope", "user_id")
    return {
        "auth_success": bool(session.get("unlocked")),
        "authenticated_at": issued_at,
        "display_name": display_name,
        "global_name": display_name,
        "username": display_name,
        "user_scope": _first_str(session, "user_scope"),
        "key_id": _first_str(session, "user_scope", "user_id"),
        "connection_id": "",
        "auth_mode": _first_str(session, "auth_mode") or "api_key",
        "user_id": _first_str(session, "user_id"),
    }
