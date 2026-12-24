"""Bridge from the engine to the head service's website profile store.

The website (head) keeps favourites and the blocklist in ``user_web_profile_v3``
inside ``head/data/ryurex_v3.db``. The engine used to keep its own per-user copy
in ``paper_trader_sync/<scope>.db``, and the two never synced. When the env var
``RYUREX_HEAD_PROFILE_DB`` points at an existing head database file, the engine
reads and writes the head table instead, so the plugin and the website share one
list.

This module is stdlib only and schema-compatible with ``head/profile_store.py``:
writes keep every other column (alerts, live_price, presets, account settings,
theme, intelligence state) and bump ``version`` / ``updated_at`` the same way.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from contextlib import closing
from typing import Any, Dict, List, Optional

HEAD_PROFILE_DB_ENV = "RYUREX_HEAD_PROFILE_DB"
# Optional extra mappings, "engine_scope=head_scope" comma separated (e.g. "owner=user:operator").
SCOPE_ALIASES_ENV = "RYUREX_HEAD_SCOPE_ALIASES"

MAX_FAVORITES = 2000
MAX_BLOCKLIST = 5000

_DISCORD_SCOPE_RE = re.compile(r"^discord[_:](\d+)$", re.IGNORECASE)

_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user_web_profile_v3 (
    user_scope TEXT PRIMARY KEY,
    schema_version INTEGER NOT NULL DEFAULT 1,
    favorites_json TEXT NOT NULL DEFAULT '[]',
    alerts_json TEXT NOT NULL DEFAULT '[]',
    blocklist_json TEXT NOT NULL DEFAULT '[]',
    live_price_json TEXT NOT NULL DEFAULT '{}',
    presets_json TEXT NOT NULL DEFAULT '{}',
    account_settings_json TEXT NOT NULL DEFAULT '{}',
    theme_settings_json TEXT NOT NULL DEFAULT '{}',
    intelligence_state_json TEXT NOT NULL DEFAULT '{}',
    source TEXT NOT NULL DEFAULT 'v3',
    imported_from_legacy_at INTEGER NOT NULL DEFAULT 0,
    last_write_origin TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL DEFAULT 0,
    updated_at INTEGER NOT NULL DEFAULT 0,
    version INTEGER NOT NULL DEFAULT 0
)
"""


def head_db_path() -> Optional[str]:
    """The head profile DB when the env var names an existing file, else None (legacy per-user store)."""
    path = str(os.environ.get(HEAD_PROFILE_DB_ENV) or "").strip()
    if path and os.path.isfile(path):
        return path
    return None


def _aliases() -> Dict[str, str]:
    out: Dict[str, str] = {}
    for token in str(os.environ.get(SCOPE_ALIASES_ENV) or "").split(","):
        if "=" in token:
            src, dst = token.split("=", 1)
            if src.strip() and dst.strip():
                out[src.strip().lower()] = dst.strip()
    return out


def engine_scope_to_head_scope(scope: str) -> str:
    """Map an engine user scope (lowercased key label) to head's ``user_scope``.

    Mirrors ``head.auth.api_keys.user_scope_from_owner``: ``discord_<id>`` becomes
    ``user:discord:<id>``, any other label ``user:<label>``. Scopes already in head
    form (``user:...``) pass through unchanged.
    """
    text = str(scope or "").strip()
    alias = _aliases().get(text.lower())
    if alias:
        return alias
    if text.startswith("user:"):
        return text[:255]
    match = _DISCORD_SCOPE_RE.match(text)
    if match:
        return f"user:discord:{match.group(1)}"
    safe = re.sub(r"[^A-Za-z0-9._:-]", "-", text)[:64].strip("-")
    return f"user:{safe or 'unknown'}"


def clean_favorites(rows: List[Any]) -> List[str]:
    out: List[str] = []
    seen: set = set()
    for raw in list(rows or []):
        name = str(raw.get("name", "") if isinstance(raw, dict) else raw or "").strip()
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        out.append(name)
    return out[:MAX_FAVORITES]


def clean_blocklist(rows: List[Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen: set = set()
    for row in list(rows or []):
        if not isinstance(row, dict):
            continue
        try:
            item_id = int(row.get("id") or 0)
        except (TypeError, ValueError):
            continue
        name = str(row.get("name", "") or "").strip()
        if item_id <= 0 or not name or item_id in seen:
            continue
        seen.add(item_id)
        out.append({"id": item_id, "name": name})
    return out[:MAX_BLOCKLIST]


def _connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, timeout=30.0)
    conn.execute(_TABLE_SQL)
    cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(user_web_profile_v3)").fetchall()}
    for col, ddl in (
        ("alerts_json", "TEXT NOT NULL DEFAULT '[]'"),
        ("presets_json", "TEXT NOT NULL DEFAULT '{}'"),
        ("intelligence_state_json", "TEXT NOT NULL DEFAULT '{}'"),
        ("version", "INTEGER NOT NULL DEFAULT 0"),
    ):
        if col not in cols:
            conn.execute(f"ALTER TABLE user_web_profile_v3 ADD COLUMN {col} {ddl}")
    conn.commit()
    return conn


def _loads(text: Any, default: Any) -> Any:
    try:
        value = json.loads(str(text or ""))
    except Exception:
        return default
    return value if isinstance(value, type(default)) else default


def load_profile(head_scope: str, db_path: str) -> Dict[str, Any]:
    """Favourites/blocklist (plus the settings the engine reads) for one head scope."""
    with closing(_connect(db_path)) as conn:
        row = conn.execute(
            "SELECT favorites_json, blocklist_json, live_price_json, account_settings_json, "
            "theme_settings_json, intelligence_state_json, updated_at FROM user_web_profile_v3 WHERE user_scope = ?",
            (head_scope,),
        ).fetchone()
    if not row:
        return {"favorites": [], "blocklist": [], "live_price": {}, "account_settings": {},
                "theme_settings": {}, "intelligence_state": {}, "synced_at": 0}
    return {
        "favorites": clean_favorites(_loads(row[0], [])),
        "blocklist": clean_blocklist(_loads(row[1], [])),
        "live_price": _loads(row[2], {}),
        "account_settings": _loads(row[3], {}),
        "theme_settings": _loads(row[4], {}),
        "intelligence_state": _loads(row[5], {}),
        "synced_at": int(row[6] or 0),
    }


_SETTINGS_COLUMNS = {
    "live_price": "live_price_json",
    "account_settings": "account_settings_json",
    "theme_settings": "theme_settings_json",
    "intelligence_state": "intelligence_state_json",
}


def upsert_lists(
    head_scope: str,
    db_path: str,
    *,
    favorites: Optional[List[Any]] = None,
    blocklist: Optional[List[Any]] = None,
    origin: str = "engine-plugin",
    settings: Optional[Dict[str, Optional[Dict[str, Any]]]] = None,
) -> None:
    """Replace favourites and/or the blocklist for one scope, keeping every other column.

    ``settings`` optionally replaces JSON settings columns: keys ``live_price``, ``account_settings``,
    ``theme_settings``, ``intelligence_state``. A key set to None is left unchanged."""
    now = int(time.time())
    with closing(_connect(db_path)) as conn:
        conn.execute("BEGIN IMMEDIATE")
        exists = conn.execute(
            "SELECT 1 FROM user_web_profile_v3 WHERE user_scope = ?", (head_scope,)
        ).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO user_web_profile_v3 (user_scope, schema_version, source, created_at, updated_at, version) "
                "VALUES (?, 1, 'v3-public', ?, ?, 0)",
                (head_scope, now, now),
            )
        sets = ["updated_at = ?", "version = version + 1", "last_write_origin = ?"]
        args: List[Any] = [now, str(origin)[:64]]
        if favorites is not None:
            sets.append("favorites_json = ?")
            args.append(json.dumps(clean_favorites(favorites), ensure_ascii=False))
        if blocklist is not None:
            sets.append("blocklist_json = ?")
            args.append(json.dumps(clean_blocklist(blocklist), ensure_ascii=False))
        for key, value in (settings or {}).items():
            if key in _SETTINGS_COLUMNS and isinstance(value, dict) and value:  # {} means "not sent"
                sets.append(f"{_SETTINGS_COLUMNS[key]} = ?")
                args.append(json.dumps(value, ensure_ascii=False))
        args.append(head_scope)
        conn.execute(f"UPDATE user_web_profile_v3 SET {', '.join(sets)} WHERE user_scope = ?", args)
        conn.commit()


def clean_alerts(rows: List[Any]) -> List[Dict[str, Any]]:
    """Same cleaning head applies (``head.profile_store.sanitize_alerts_payload``), so both writers store one shape."""
    try:
        from head.profile_store import sanitize_alerts_payload  # type: ignore
        return sanitize_alerts_payload([r for r in list(rows or []) if isinstance(r, dict)])
    except Exception:
        out: List[Dict[str, Any]] = []
        seen: set = set()
        for raw in list(rows or [])[:500]:
            if not isinstance(raw, dict):
                continue
            alert_id = str(raw.get("id") or "").strip()[:120]
            if not alert_id or alert_id in seen:
                continue
            seen.add(alert_id)
            out.append(dict(raw, id=alert_id))
        return out


def load_alerts(head_scope: str, db_path: str) -> List[Dict[str, Any]]:
    """Item alerts for one head scope (head is the only store; web, GUI and plugin all read this)."""
    with closing(_connect(db_path)) as conn:
        row = conn.execute(
            "SELECT alerts_json FROM user_web_profile_v3 WHERE user_scope = ?", (head_scope,)
        ).fetchone()
    if not row:
        return []
    return clean_alerts(_loads(row[0], []))


def save_alerts(head_scope: str, db_path: str, alerts: List[Any], *, origin: str = "engine-alerts") -> List[Dict[str, Any]]:
    """Replace the alert list for one scope, keeping every other column. Returns what was stored."""
    clean = clean_alerts(alerts)
    now = int(time.time())
    with closing(_connect(db_path)) as conn:
        conn.execute("BEGIN IMMEDIATE")
        exists = conn.execute(
            "SELECT 1 FROM user_web_profile_v3 WHERE user_scope = ?", (head_scope,)
        ).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO user_web_profile_v3 (user_scope, schema_version, source, created_at, updated_at, version) "
                "VALUES (?, 1, 'v3-public', ?, ?, 0)",
                (head_scope, now, now),
            )
        conn.execute(
            "UPDATE user_web_profile_v3 SET alerts_json = ?, updated_at = ?, version = version + 1, "
            "last_write_origin = ? WHERE user_scope = ?",
            (json.dumps(clean, ensure_ascii=False), now, str(origin)[:64], head_scope),
        )
        conn.commit()
    return clean
