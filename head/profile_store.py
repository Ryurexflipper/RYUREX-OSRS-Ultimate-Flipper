from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from head.paths import DB_PATH


_VALID_WEB_PROFILE_FILTER_KEYS: frozenset[str] = frozenset(
    {
        "minInstabuy",
        "maxInstabuy",
        "minInstasell",
        "maxInstasell",
        "minMargin",
        "maxMargin",
        "minProfit",
        "maxProfit",
        "minMarginVolume",
        "maxMarginVolume",
        "minVolume",
        "maxVolume",
        "minLimit",
        "maxLimit",
        "minHighTime",
        "maxHighTime",
        "minLowTime",
        "maxLowTime",
        "lpSearchInput",
    }
)

_VALID_INTELLIGENCE_TABS: frozenset[str] = frozenset(
    {"potions-saplings", "sets-godswords", "crafting", "high-alch", "herblore"}
)
_VALID_INTELLIGENCE_THRESHOLD_KEYS: frozenset[str] = frozenset(
    {"potions", "sets-godswords", "crafting", "high-alch", "herblore"}
)


# Keys are spelled as in web/src/features/items/chart/chartColors.ts; the other apps use the same names.
CHART_COLOR_KEYS: tuple[str, ...] = (
    "buy", "sell", "live", "sma", "ema", "bollinger", "vwap", "rsi", "spread", "netUp", "netDown",
    "support", "resistance", "donchianUpper", "donchianLower", "supertrendUp", "supertrendDown",
)
_HEX_COLOR_RE = re.compile(r"#[0-9a-fA-F]{6}")


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return int(default)


def _sanitize_user_scope(user_scope: str) -> str:
    safe = str(user_scope or "").strip()[:255]
    return safe or "unknown"


def default_web_profile(user_scope: str = "") -> dict[str, Any]:
    safe_user_scope = _sanitize_user_scope(user_scope)
    return {
        "user_scope": safe_user_scope,
        "schema_version": 1,
        "favorites": [],
        "alerts": [],
        "blocklist": [],
        "live_price": {},
        "presets": {},
        "account_settings": {},
        "theme_settings": {},
        "intelligence_state": {},
        "chart_colors": {},
        "source": "v3",
        "imported_from_legacy_at": 0,
        "last_write_origin": "",
        "created_at": 0,
        "updated_at": 0,
        "synced_at": 0,
        "version": 0,
    }


def _sanitize_favorites(rows: list[str]) -> list[str]:
    clean_rows: list[str] = []
    seen: set[str] = set()
    for raw in list(rows or [])[:2000]:
        name = str(raw or "").strip()
        if not name:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        clean_rows.append(name)
    return clean_rows


def sanitize_blocklist_payload(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clean_rows: list[dict[str, Any]] = []
    seen: set[int] = set()
    for row in list(rows or [])[:20000]:
        if not isinstance(row, dict):
            continue
        item_id = _safe_int(row.get("id"), 0)
        name = str(row.get("name", "") or "").strip()
        if item_id <= 0 or not name:
            continue
        if item_id in seen:
            continue
        seen.add(item_id)
        clean_rows.append({"id": item_id, "name": name})
    return clean_rows


def sanitize_alerts_payload(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clean_rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in list(rows or [])[:500]:
        if not isinstance(raw, dict):
            continue

        item_name = str(raw.get("item_name") or raw.get("name") or "").strip()
        item_id = _safe_int(raw.get("item_id"), 0)
        if not item_name and item_id <= 0:
            continue

        alert_id = str(raw.get("id") or "").strip()[:120]
        dedupe_key = alert_id or (f"id:{item_id}" if item_id > 0 else f"name:{item_name.lower()}")
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)

        conditions_raw = raw.get("conditions")
        safe_conditions: list[dict[str, Any]] = []
        if isinstance(conditions_raw, list):
            for condition in conditions_raw[:20]:
                if not isinstance(condition, dict):
                    continue
                field = str(condition.get("field") or "").strip()[:64]
                op = str(condition.get("op") or "").strip()[:32]
                try:
                    value = float(condition.get("value") or 0)
                except Exception:
                    value = 0.0
                if not field or not op:
                    continue
                safe_conditions.append({"field": field, "op": op, "value": value})

        clean_rows.append(
            {
                "id": alert_id or (f"item-{item_id}" if item_id > 0 else f"alert-{len(clean_rows) + 1}"),
                "item_id": max(0, item_id),
                "item_name": item_name[:120] if item_name else None,
                "name": item_name[:120] if item_name else None,
                "conditions": safe_conditions,
                "hits": max(0, _safe_int(raw.get("hits"), 0)),
                "enabled": bool(raw.get("enabled", True)),
                "last_hit": max(0, _safe_int(raw.get("last_hit"), 0)) or None,
                "min_profit_gp": max(0, _safe_int(raw.get("min_profit_gp"), 0)),
                "min_margin_gp": max(0, _safe_int(raw.get("min_margin_gp"), 0)),
                "updated_at": max(0, _safe_int(raw.get("updated_at"), 0)),
            }
        )
    return clean_rows


def sanitize_account_settings_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    display_name = str(payload.get("displayName", "") or "").strip()[:80]
    osrs_username = str(payload.get("osrsUsername", "") or "").strip()[:80]
    timezone = str(payload.get("timezone", "UTC") or "UTC").strip()[:64]
    profile_picture_url = str(payload.get("profilePictureUrl", "") or "").strip()[:512]
    member_since_ts = _safe_int(payload.get("memberSinceTs"), 0)
    discord_verified_at = _safe_int(payload.get("discordVerifiedAt"), 0)
    safe_payload: dict[str, Any] = {
        "displayName": display_name,
        "osrsUsername": osrs_username,
        "timezone": timezone or "UTC",
        "profilePictureUrl": profile_picture_url,
        "twoFactorEnabled": bool(payload.get("twoFactorEnabled", False)),
        "liveProfileOnly": bool(payload.get("liveProfileOnly", True)),
        "liveTwoFactorOnly": bool(payload.get("liveTwoFactorOnly", True)),
        "discordVerified": bool(payload.get("discordVerified", False)),
        "discordVerifiedAt": max(0, discord_verified_at),
        "memberSinceTs": max(0, member_since_ts),
        # Opt-in: only users who switch this on appear on the public Members list and leaderboard.
        "showInMembers": bool(payload.get("showInMembers", False)),
    }
    if safe_payload["profilePictureUrl"]:
        parsed = urlparse(safe_payload["profilePictureUrl"])
        if parsed.scheme not in {"http", "https"}:
            safe_payload["profilePictureUrl"] = ""
    return safe_payload


def sanitize_live_price_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    safe_payload: dict[str, Any] = {}
    preset = str(payload.get("preset", "") or "").strip()[:64]
    if preset:
        safe_payload["preset"] = preset

    filters_raw = payload.get("filters", {})
    safe_filters: dict[str, str] = {}
    if isinstance(filters_raw, dict):
        for key, value in filters_raw.items():
            key_str = str(key or "").strip()
            if key_str not in _VALID_WEB_PROFILE_FILTER_KEYS:
                continue
            value_str = str(value or "").strip()[:64]
            if value_str:
                safe_filters[key_str] = value_str
    if safe_filters:
        safe_payload["filters"] = safe_filters
    return safe_payload


def sanitize_presets_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}

    safe_presets: dict[str, dict[str, Any]] = {}
    for key, raw_entry in list(payload.items())[:200]:
        preset_key = str(key or "").strip()[:64]
        if not preset_key or not isinstance(raw_entry, dict):
            continue

        label = str(raw_entry.get("label", preset_key) or preset_key).strip()[:120]
        raw_filters = raw_entry.get("filters")
        safe_filters: dict[str, str] = {}
        if isinstance(raw_filters, dict):
            for filter_key, filter_value in list(raw_filters.items())[:64]:
                filter_key_str = str(filter_key or "").strip()[:64]
                if not filter_key_str:
                    continue
                filter_value_str = str(filter_value or "").strip()[:64]
                if filter_value_str:
                    safe_filters[filter_key_str] = filter_value_str

        safe_entry: dict[str, Any] = {
            "label": label or preset_key,
            "filters": safe_filters,
        }

        category = str(raw_entry.get("category") or "").strip()[:32]
        if category:
            safe_entry["category"] = category

        description = str(raw_entry.get("description") or "").strip()[:280]
        if description:
            safe_entry["description"] = description

        strategy_bias = str(raw_entry.get("strategyBias") or "").strip()[:160]
        if strategy_bias:
            safe_entry["strategyBias"] = strategy_bias

        bank_min = _safe_int(raw_entry.get("bankMin"), 0)
        if bank_min > 0:
            safe_entry["bankMin"] = bank_min

        bank_max = _safe_int(raw_entry.get("bankMax"), 0)
        if bank_max > 0:
            safe_entry["bankMax"] = bank_max

        safe_presets[preset_key] = safe_entry

    return safe_presets


def sanitize_theme_settings_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    safe_payload: dict[str, Any] = {}
    mode = str(payload.get("mode", "") or "").strip()[:64]
    if mode:
        safe_payload["mode"] = mode

    palette_raw = payload.get("palette", {})
    safe_palette: dict[str, str] = {}
    if isinstance(palette_raw, dict):
        for key, value in list(palette_raw.items())[:128]:
            key_str = str(key or "").strip()[:64]
            value_str = str(value or "").strip()[:128]
            if key_str and value_str:
                safe_palette[key_str] = value_str
    if safe_palette:
        safe_payload["palette"] = safe_palette

    palettes_raw = payload.get("palettes", {})
    safe_palettes: dict[str, dict[str, str]] = {}
    if isinstance(palettes_raw, dict):
        for palette_name, palette_value in list(palettes_raw.items())[:32]:
            palette_name_str = str(palette_name or "").strip()[:64]
            if not palette_name_str or not isinstance(palette_value, dict):
                continue
            safe_palette_entry: dict[str, str] = {}
            for key, value in list(palette_value.items())[:128]:
                key_str = str(key or "").strip()[:64]
                value_str = str(value or "").strip()[:128]
                if key_str and value_str:
                    safe_palette_entry[key_str] = value_str
            if safe_palette_entry:
                safe_palettes[palette_name_str] = safe_palette_entry
    if safe_palettes:
        safe_payload["palettes"] = safe_palettes
    return safe_payload


def sanitize_intelligence_state_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    safe_payload: dict[str, Any] = {}
    active_tab = str(payload.get("activeTab", "") or "").strip()
    if active_tab in _VALID_INTELLIGENCE_TABS:
        safe_payload["activeTab"] = active_tab

    search = str(payload.get("search", "") or "").strip()[:128]
    if search:
        safe_payload["search"] = search

    overrides_raw = payload.get("thresholdOverrides", {})
    safe_overrides: dict[str, dict[str, float]] = {}
    if isinstance(overrides_raw, dict):
        for key, value in overrides_raw.items():
            key_str = str(key or "").strip()
            if key_str not in _VALID_INTELLIGENCE_THRESHOLD_KEYS or not isinstance(value, dict):
                continue
            safe_value: dict[str, float] = {}
            for field in ("minProfit", "minRoi"):
                if field in value:
                    try:
                        safe_value[field] = float(value[field])
                    except (TypeError, ValueError):
                        continue
            if safe_value:
                safe_overrides[key_str] = safe_value
    if safe_overrides:
        safe_payload["thresholdOverrides"] = safe_overrides
    return safe_payload


def sanitize_chart_colors_payload(payload: dict[str, Any]) -> dict[str, str]:
    """Only the colours the user picked: known keys with a ``#rrggbb`` value, lower case."""
    if not isinstance(payload, dict):
        return {}
    return {
        key: value.lower()
        for key in CHART_COLOR_KEYS
        if isinstance(value := payload.get(key), str) and _HEX_COLOR_RE.fullmatch(value)
    }


def merge_chart_colors(current: dict[str, str], patch: dict[str, Any]) -> dict[str, str]:
    """Per-key merge: a colour sets the key, None removes it, anything else is ignored."""
    merged = dict(current)
    merged.update(sanitize_chart_colors_payload(patch))
    for key, value in patch.items():
        if value is None:
            merged.pop(key, None)
    return merged


def _load_chart_colors(text: Any) -> dict[str, str]:
    try:
        return sanitize_chart_colors_payload(json.loads(str(text or "{}")))
    except Exception:
        return {}


def ensure_profile_tables(db_path: Path = DB_PATH) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path, timeout=30.0) as conn:
        conn.execute(
            """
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
                chart_colors_json TEXT NOT NULL DEFAULT '{}',
                source TEXT NOT NULL DEFAULT 'v3',
                imported_from_legacy_at INTEGER NOT NULL DEFAULT 0,
                last_write_origin TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL DEFAULT 0,
                updated_at INTEGER NOT NULL DEFAULT 0,
                version INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        columns = {
            str(row[1])
            for row in conn.execute("PRAGMA table_info(user_web_profile_v3)").fetchall()
        }
        if "alerts_json" not in columns:
            conn.execute(
                "ALTER TABLE user_web_profile_v3 ADD COLUMN alerts_json TEXT NOT NULL DEFAULT '[]'"
            )
        if "presets_json" not in columns:
            conn.execute(
                "ALTER TABLE user_web_profile_v3 ADD COLUMN presets_json TEXT NOT NULL DEFAULT '{}'"
            )
        if "intelligence_state_json" not in columns:
            conn.execute(
                "ALTER TABLE user_web_profile_v3 ADD COLUMN intelligence_state_json TEXT NOT NULL DEFAULT '{}'"
            )
        if "chart_colors_json" not in columns:
            conn.execute(
                "ALTER TABLE user_web_profile_v3 ADD COLUMN chart_colors_json TEXT NOT NULL DEFAULT '{}'"
            )
        if "version" not in columns:
            conn.execute(
                "ALTER TABLE user_web_profile_v3 ADD COLUMN version INTEGER NOT NULL DEFAULT 0"
            )
        conn.commit()


def load_web_profile(user_scope: str, db_path: Path = DB_PATH) -> dict[str, Any]:
    safe_user_scope = _sanitize_user_scope(user_scope)
    ensure_profile_tables(db_path)
    with sqlite3.connect(db_path, timeout=30.0) as conn:
        row = conn.execute(
            """
            SELECT schema_version, favorites_json, alerts_json, blocklist_json, live_price_json,
                   presets_json, account_settings_json, theme_settings_json, source,
                   imported_from_legacy_at, last_write_origin, created_at, updated_at, version,
                   intelligence_state_json, chart_colors_json
            FROM user_web_profile_v3
            WHERE user_scope = ?
            """,
            (safe_user_scope,),
        ).fetchone()

    if not row:
        return default_web_profile(safe_user_scope)

    defaults = default_web_profile(safe_user_scope)
    try:
        favorites = json.loads(str(row[1] or "[]"))
    except Exception:
        favorites = []
    try:
        alerts = json.loads(str(row[2] or "[]"))
    except Exception:
        alerts = []
    try:
        blocklist = json.loads(str(row[3] or "[]"))
    except Exception:
        blocklist = []
    try:
        live_price = json.loads(str(row[4] or "{}"))
    except Exception:
        live_price = {}
    try:
        presets = json.loads(str(row[5] or "{}"))
    except Exception:
        presets = {}
    try:
        account_settings = json.loads(str(row[6] or "{}"))
    except Exception:
        account_settings = {}
    try:
        theme_settings = json.loads(str(row[7] or "{}"))
    except Exception:
        theme_settings = {}
    try:
        intelligence_state = json.loads(str(row[14] or "{}"))
    except Exception:
        intelligence_state = {}

    updated_at = max(0, _safe_int(row[12], 0))
    return {
        "user_scope": safe_user_scope,
        "schema_version": max(1, _safe_int(row[0], 1)),
        "favorites": _sanitize_favorites(list(favorites if isinstance(favorites, list) else [])),
        "alerts": sanitize_alerts_payload(list(alerts if isinstance(alerts, list) else [])),
        "blocklist": sanitize_blocklist_payload(list(blocklist if isinstance(blocklist, list) else [])),
        "live_price": sanitize_live_price_payload(live_price if isinstance(live_price, dict) else {}),
        "presets": sanitize_presets_payload(presets if isinstance(presets, dict) else {}),
        "account_settings": sanitize_account_settings_payload(account_settings if isinstance(account_settings, dict) else {}),
        "theme_settings": sanitize_theme_settings_payload(theme_settings if isinstance(theme_settings, dict) else {}),
        "intelligence_state": sanitize_intelligence_state_payload(intelligence_state if isinstance(intelligence_state, dict) else {}),
        "chart_colors": _load_chart_colors(row[15]),
        "source": str(row[8] or defaults["source"])[:64] or defaults["source"],
        "imported_from_legacy_at": max(0, _safe_int(row[9], 0)),
        "last_write_origin": str(row[10] or "")[:64],
        "created_at": max(0, _safe_int(row[11], 0)),
        "updated_at": updated_at,
        "synced_at": updated_at,
        "version": max(0, _safe_int(row[13], 0)),
    }


def upsert_web_profile(
    user_scope: str,
    *,
    db_path: Path = DB_PATH,
    favorites: list[str] | None = None,
    alerts: list[dict[str, Any]] | None = None,
    blocklist: list[dict[str, Any]] | None = None,
    live_price: dict[str, Any] | None = None,
    presets: dict[str, Any] | None = None,
    account_settings: dict[str, Any] | None = None,
    theme_settings: dict[str, Any] | None = None,
    intelligence_state: dict[str, Any] | None = None,
    chart_colors: dict[str, Any] | None = None,
    source: str | None = None,
    imported_from_legacy_at: int | None = None,
    last_write_origin: str | None = None,
) -> dict[str, Any]:
    safe_user_scope = _sanitize_user_scope(user_scope)
    current = load_web_profile(safe_user_scope, db_path=db_path)
    ensure_profile_tables(db_path)

    clean_favorites = _sanitize_favorites(
        list(favorites) if favorites is not None else list(current["favorites"])
    )
    clean_alerts = sanitize_alerts_payload(
        list(alerts) if alerts is not None else list(current["alerts"])
    )
    clean_blocklist = sanitize_blocklist_payload(
        list(blocklist) if blocklist is not None else list(current["blocklist"])
    )
    clean_live_price = sanitize_live_price_payload(
        dict(live_price) if live_price is not None else dict(current["live_price"])
    )
    clean_presets = sanitize_presets_payload(
        dict(presets) if presets is not None else dict(current.get("presets") or {})
    )
    clean_account_settings = sanitize_account_settings_payload(
        dict(account_settings) if account_settings is not None else dict(current["account_settings"])
    )
    clean_theme_settings = sanitize_theme_settings_payload(
        dict(theme_settings) if theme_settings is not None else dict(current["theme_settings"])
    )
    clean_intelligence_state = sanitize_intelligence_state_payload(
        dict(intelligence_state) if intelligence_state is not None else dict(current.get("intelligence_state") or {})
    )
    safe_source = str(source if source is not None else current["source"] or "v3").strip()[:64] or "v3"
    safe_imported_from_legacy_at = max(
        0,
        _safe_int(
            imported_from_legacy_at
            if imported_from_legacy_at is not None
            else current.get("imported_from_legacy_at", 0),
            0,
        ),
    )
    safe_last_write_origin = str(
        last_write_origin if last_write_origin is not None else current.get("last_write_origin", "")
    ).strip()[:64]
    now = int(time.time())
    created_at = max(0, _safe_int(current.get("created_at", 0), 0)) or now

    with sqlite3.connect(db_path, timeout=30.0) as conn:
        # Chart colours are read and merged under the write lock, so two apps changing different keys at the same
        # time both keep their change. INSERT OR REPLACE drops any column it does not name, so they are always written.
        conn.execute("BEGIN IMMEDIATE")
        stored = conn.execute(
            "SELECT chart_colors_json, version FROM user_web_profile_v3 WHERE user_scope = ?",
            (safe_user_scope,),
        ).fetchone()
        clean_chart_colors = _load_chart_colors(stored[0]) if stored else {}
        if chart_colors is not None:
            clean_chart_colors = merge_chart_colors(clean_chart_colors, chart_colors)
        # Server-owned monotonic version: every write bumps it. The pull/push sync
        # exchange uses this for last-write-wins reconciliation.
        new_version = max(0, _safe_int(stored[1] if stored else 0, 0)) + 1
        conn.execute(
            """
            INSERT OR REPLACE INTO user_web_profile_v3 (
                user_scope, schema_version, favorites_json, alerts_json, blocklist_json,
                live_price_json, presets_json, account_settings_json, theme_settings_json,
                source, imported_from_legacy_at, last_write_origin,
                created_at, updated_at, version, intelligence_state_json, chart_colors_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                safe_user_scope,
                1,
                json.dumps(clean_favorites, ensure_ascii=False),
                json.dumps(clean_alerts, ensure_ascii=False),
                json.dumps(clean_blocklist, ensure_ascii=False),
                json.dumps(clean_live_price, ensure_ascii=False),
                json.dumps(clean_presets, ensure_ascii=False),
                json.dumps(clean_account_settings, ensure_ascii=False),
                json.dumps(clean_theme_settings, ensure_ascii=False),
                safe_source,
                safe_imported_from_legacy_at,
                safe_last_write_origin,
                created_at,
                now,
                new_version,
                json.dumps(clean_intelligence_state, ensure_ascii=False),
                json.dumps(clean_chart_colors),
            ),
        )
        conn.commit()

    return load_web_profile(safe_user_scope, db_path=db_path)


def delete_web_profile(user_scope: str, db_path: Path = DB_PATH) -> int:
    """Delete the stored web profile (favourites, alerts, settings, theme) for a user. Returns rows removed."""
    safe_user_scope = _sanitize_user_scope(user_scope)
    ensure_profile_tables(db_path)
    with sqlite3.connect(db_path, timeout=30.0) as conn:
        cur = conn.execute("DELETE FROM user_web_profile_v3 WHERE user_scope = ?", (safe_user_scope,))
        conn.commit()
        return max(0, cur.rowcount)


def get_web_profile_status(user_scope: str, db_path: Path = DB_PATH) -> dict[str, Any]:
    profile = load_web_profile(user_scope, db_path=db_path)
    exists = bool(profile.get("created_at"))
    return {
        "user_scope": profile["user_scope"],
        "exists": exists,
        "source": str(profile.get("source") or "v3"),
        "imported_from_legacy_at": max(0, _safe_int(profile.get("imported_from_legacy_at"), 0)),
        "synced_at": max(0, _safe_int(profile.get("synced_at"), 0)),
        "last_write_origin": str(profile.get("last_write_origin") or ""),
    }
