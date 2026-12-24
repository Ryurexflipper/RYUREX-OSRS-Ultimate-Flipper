from __future__ import annotations

import json
import os
import time
from typing import Any, Callable, Dict

import requests


HEAD_AUTH_DEFAULT_BASE_URL = "http://127.0.0.1:3069"
HEAD_AUTH_TIMEOUT_SEC = 2.0


def head_auth_base_url() -> str:
    env_url = os.getenv("RYUREX_HEAD_BASE_URL", "").strip()
    if env_url:
        return env_url.rstrip("/")
    return HEAD_AUTH_DEFAULT_BASE_URL


def load_head_auth_presence(
    *,
    logger: Any | None = None,
    log_level: str = "debug",
) -> Dict[str, Any]:
    try:
        response = requests.get(f"{head_auth_base_url()}/auth/presence", timeout=HEAD_AUTH_TIMEOUT_SEC)
        response.raise_for_status()
        payload = response.json()
        if isinstance(payload, dict):
            return payload
    except Exception as exc:
        if logger is not None:
            log_fn = getattr(logger, str(log_level).lower(), None)
            if callable(log_fn):
                log_fn("Head auth presence unavailable: %s", exc)
    return {}


def resolve_discord_presence(
    *,
    cache_root: str,
    default_online: bool = False,
    default_auth: str = "webhook",
    default_status_text: str = "Discord: offline",
    logger: Any | None = None,
    log_level: str = "debug",
    load_presence: Callable[[], Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    discord_display_name = ""
    discord_connection_id = ""
    discord_online = bool(default_online)
    discord_auth = str(default_auth or "webhook") or "webhook"
    discord_status_text = str(default_status_text or "Discord: offline") or "Discord: offline"

    presence_loader = load_presence or (lambda: load_head_auth_presence(logger=logger, log_level=log_level))
    head_presence = presence_loader() or {}
    local_presence = head_presence.get("local") if isinstance(head_presence, dict) else None
    head_presence_available = isinstance(local_presence, dict)
    head_local_unlocked = bool(local_presence.get("unlocked")) if head_presence_available else False

    if head_presence_available and head_local_unlocked:
        discord_display_name = str(local_presence.get("display_name", "") or local_presence.get("user_scope", "")).strip()
        discord_auth = str(local_presence.get("auth_mode", "") or discord_auth).strip() or discord_auth
        discord_online = True
        if discord_display_name:
            discord_status_text = f"Discord: Authorized ({discord_display_name})"
        else:
            discord_status_text = "Discord: Authorized"
    # When the head answers, it is the authority: a locked head means signed out, even if a Discord cache file from
    # earlier is still inside its 6 hour window. The cache files below are only for when the head cannot be reached
    # (for example while it is still starting).
    head_is_authority = head_presence_available

    auth_cache_file = os.path.join(cache_root, "discord_auth_session.json")
    try:
        if (not head_is_authority) and (not discord_online) and os.path.exists(auth_cache_file):
            with open(auth_cache_file, "r", encoding="utf-8") as f:
                auth_cache = json.load(f)
            if isinstance(auth_cache, dict):
                authenticated_at = int(auth_cache.get("authenticated_at", 0) or 0)
                auth_success = bool(auth_cache.get("auth_success", False))
                discord_display_name = str(
                    auth_cache.get("display_name", "")
                    or auth_cache.get("global_name", "")
                    or auth_cache.get("username", "")
                    or auth_cache.get("user_scope", "")
                    or auth_cache.get("key_id", "")
                ).strip()
                discord_connection_id = str(auth_cache.get("connection_id", "") or "").strip()
                discord_auth = str(auth_cache.get("auth_mode", "") or discord_auth).strip() or discord_auth
                if auth_success and authenticated_at > 0 and (time.time() - authenticated_at) < (6 * 60 * 60):
                    discord_online = True
                    if discord_display_name and discord_connection_id:
                        discord_status_text = f"Discord: Authorized ({discord_display_name} ({discord_connection_id}))"
                    elif discord_display_name:
                        discord_status_text = f"Discord: Authorized ({discord_display_name})"
                    elif discord_connection_id:
                        discord_status_text = f"Discord: Authorized ({discord_connection_id})"
                    else:
                        discord_status_text = "Discord: Authorized"
                elif auth_success:
                    discord_status_text = "Discord: Expired"
    except Exception as exc:
        if logger is not None:
            log_fn = getattr(logger, str(log_level).lower(), None)
            if callable(log_fn):
                log_fn("Discord auth cache read failed: %s", exc)

    users_file = os.path.join(cache_root, "discord_connected_users.json")
    try:
        if (not head_is_authority) and (not discord_online) and (not discord_display_name or discord_auth == "webhook") and os.path.exists(users_file):
            with open(users_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            conns = data.get("connections", []) if isinstance(data, dict) else []
            if conns:
                first = conns[0] if isinstance(conns[0], dict) else {}
                discord_display_name = str(first.get("display_name", "") or "").strip()
                discord_connection_id = str(first.get("connection_id", "") or "").strip()
                if discord_display_name:
                    discord_auth = "api_key"
                    discord_online = True
                    if discord_connection_id:
                        discord_status_text = f"Discord: Authorized ({discord_display_name} ({discord_connection_id}))"
                    else:
                        discord_status_text = f"Discord: Authorized ({discord_display_name})"
    except Exception as exc:
        if logger is not None:
            log_fn = getattr(logger, str(log_level).lower(), None)
            if callable(log_fn):
                log_fn("Discord users cache read failed: %s", exc)

    discord_display = f"{discord_display_name} {discord_connection_id}".strip()
    return {
        "discord_display_name": discord_display_name,
        "discord_connection_id": discord_connection_id,
        "discord_display": discord_display,
        "discord_online": discord_online,
        "discord_auth": discord_auth,
        "discord_status_text": discord_status_text,
        "head_presence_available": head_presence_available,
        "head_local_unlocked": head_local_unlocked,
    }
