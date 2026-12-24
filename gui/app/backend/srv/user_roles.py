"""Per-user Discord role, stored by user scope.

The role comes from the person's Discord server roles (name, colour, position; the highest position wins). It is kept
in its own small SQLite file (``data/user_roles.db``), keyed by the user's data scope, so a role change never touches a
user's key label or their data. Everyone with an API key counts as at least "Verified"; the owner is set to "Founder"
by hand (``!set_role`` in the bot, or the command line at the bottom of this file).

Both the engine and the Discord bot import this module, so they read and write the same file. Nothing here talks to
Discord: the bot hands over plain (name, colour, position) tuples, which keeps this testable without a bot.

Command line (run where the engine's data folder is):
    python3 user_roles.py show <scope>
    python3 user_roles.py set <scope> <role name> [#colour] [position]
"""

from __future__ import annotations

import os
import re
import sqlite3
import sys
import threading
import time
from contextlib import closing
from pathlib import Path
from typing import Any, Iterable, Optional

_BASE_DIR = Path(__file__).resolve().parents[3]

FOUNDER_ROLE = {"name": "Founder", "colour": "#f5b301", "position": 1_000_000}
VERIFIED_ROLE = {"name": "Verified", "colour": "#9b59b6", "position": 1}

_CACHE_TTL_SEC = 20.0
_cache: dict[tuple[str, str], tuple[float, Optional[dict[str, Any]]]] = {}
_cache_lock = threading.Lock()


def db_path() -> str:
    """The role database. ``RYUREX_USER_ROLES_DB`` overrides the default ``data/user_roles.db``."""
    override = str(os.getenv("RYUREX_USER_ROLES_DB", "") or "").strip()
    return override or str(_BASE_DIR / "data" / "user_roles.db")


def normalize_scope(value: str) -> str:
    """Same rule as the engine's ``_user_scope_from_label``: lower case, other characters become an underscore."""
    raw = str(value or "").strip().lower()
    return re.sub(r"[^a-z0-9_-]+", "_", raw).strip("_")


def normalize_colour(value: Any) -> str:
    """A ``#rrggbb`` string, or "" when the value is not a usable colour (Discord's default colour is black = none)."""
    if isinstance(value, int):
        return "" if value <= 0 else f"#{value & 0xFFFFFF:06x}"
    text = str(value or "").strip().lower()
    if re.fullmatch(r"#[0-9a-f]{6}", text):
        return "" if text == "#000000" else text
    return ""


def _connect(path: Optional[str] = None) -> sqlite3.Connection:
    target = path or db_path()
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target, timeout=5.0)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS user_roles ("
        "scope TEXT PRIMARY KEY, role_name TEXT NOT NULL, colour TEXT NOT NULL DEFAULT '', "
        "position INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT '', updated_at INTEGER NOT NULL DEFAULT 0)"
    )
    return conn


def pick_top_role(roles: Iterable[tuple[str, Any, int]]) -> dict[str, Any]:
    """Highest-position role of (name, colour, position) tuples; the Verified fallback when there is none."""
    best: Optional[tuple[str, Any, int]] = None
    for name, colour, position in roles:
        if not str(name or "").strip():
            continue
        if best is None or int(position) > int(best[2]):
            best = (str(name).strip(), colour, int(position))
    if best is None:
        return dict(VERIFIED_ROLE)
    return {"name": best[0], "colour": normalize_colour(best[1]), "position": best[2]}


def set_role(scope: str, name: str, colour: Any = "", position: int = 0, source: str = "",
             path: Optional[str] = None) -> bool:
    safe = normalize_scope(scope)
    clean_name = str(name or "").strip()[:64]
    if not safe or not clean_name:
        return False
    with closing(_connect(path)) as conn:
        conn.execute(
            "INSERT INTO user_roles (scope, role_name, colour, position, source, updated_at) VALUES (?,?,?,?,?,?) "
            "ON CONFLICT(scope) DO UPDATE SET role_name=excluded.role_name, colour=excluded.colour, "
            "position=excluded.position, source=excluded.source, updated_at=excluded.updated_at",
            (safe, clean_name, normalize_colour(colour), int(position), str(source or "")[:32], int(time.time())),
        )
        conn.commit()
    with _cache_lock:
        _cache.clear()
    return True


def set_founder(scope: str, path: Optional[str] = None) -> bool:
    return set_role(scope, FOUNDER_ROLE["name"], FOUNDER_ROLE["colour"], FOUNDER_ROLE["position"], "owner", path)


def _row_to_role(row: Any) -> dict[str, Any]:
    return {"name": row[0], "colour": row[1], "position": int(row[2])}


def get_role(scope: str, path: Optional[str] = None) -> Optional[dict[str, Any]]:
    """The stored role for a scope, or None. Reads are cached for a few seconds (this runs on every API request)."""
    safe = normalize_scope(scope)
    if not safe:
        return None
    target = path or db_path()
    key = (target, safe)
    now = time.monotonic()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < _CACHE_TTL_SEC:
            return hit[1]
    role: Optional[dict[str, Any]] = None
    if os.path.exists(target):
        try:
            with closing(_connect(target)) as conn:
                row = conn.execute(
                    "SELECT role_name, colour, position FROM user_roles WHERE scope = ?", (safe,)
                ).fetchone()
            role = _row_to_role(row) if row else None
        except sqlite3.Error:
            role = None
    with _cache_lock:
        _cache[key] = (now, role)
    return role


def all_roles(path: Optional[str] = None) -> dict[str, dict[str, Any]]:
    """Every stored role by scope (one query, for the public members list)."""
    target = path or db_path()
    if not os.path.exists(target):
        return {}
    try:
        with closing(_connect(target)) as conn:
            rows = conn.execute("SELECT scope, role_name, colour, position FROM user_roles").fetchall()
    except sqlite3.Error:
        return {}
    return {r[0]: _row_to_role(r[1:]) for r in rows}


def permission_for_role(name: str) -> str:
    """Engine permission a role name grants: "owner" (Founder), "moderator" (Mod) or "" (nothing special).

    Server role names look like "Rule of Order • Mod", so each part around a bullet or slash is checked on its own.
    """
    parts = [p.strip().lower() for p in re.split(r"[•·|/,]", str(name or "")) if p.strip()]
    if "founder" in parts:
        return "owner"
    if "mod" in parts or "moderator" in parts:
        return "moderator"
    return ""


def _main(argv: list[str]) -> int:
    if len(argv) >= 3 and argv[1] == "show":
        print(get_role(argv[2]) or "no stored role")
        return 0
    if len(argv) >= 4 and argv[1] == "set":
        name = argv[3]
        if name.strip().lower() == "founder":
            ok = set_founder(argv[2])
        else:
            colour = argv[4] if len(argv) > 4 else ""
            position = int(argv[5]) if len(argv) > 5 else 0
            ok = set_role(argv[2], name, colour, position, "cli")
        print("saved" if ok else "not saved")
        return 0 if ok else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
