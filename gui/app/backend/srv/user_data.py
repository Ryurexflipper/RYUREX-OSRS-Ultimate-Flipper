"""Export and erase one user's data held by the engine (GDPR Articles 15, 17 and 20).

Everything the engine keeps for a user lives in three places:
  * the user's own sync database (one file per user: paper trader, tracked flips, web profile, chart layouts, ...),
  * their rows in the shared usage log (which hold the client IP address), and
  * their API key in the key registry (flipper config + shared key file).

These helpers work on paths only, so they are testable without the web server. They never return or log the API key.
"""

from __future__ import annotations

import base64
import json
import os
import sqlite3
import tempfile
from contextlib import closing
from typing import Any

try:
    from app.backend.srv import key_hash as _key_hash
except ImportError:  # started as a plain script from this folder
    import key_hash as _key_hash  # type: ignore

EXPORT_ROW_CAP = 200_000
CONFIRM_PHRASE = "DELETE MY DATA"


def api_key_id(stored_or_raw_key: str) -> str:
    """The short id the engine logs for a key (never the key itself). Works from the stored hash, so the key is not needed."""
    return _key_hash.key_id(stored_or_raw_key)


def user_db_path(sync_dir: str, scope: str) -> str:
    """Path of a user's own sync database. Same rule as the engine's own helper."""
    safe = scope.replace("/", "_").replace("\\", "_").replace(".", "_")
    return os.path.join(sync_dir, f"{safe}.db")


def cases_for_user(cases: dict[int, dict[str, Any]], user_id: int) -> list[dict[str, Any]]:
    """The Discord verification cases that belong to a user."""
    return [dict(c) for c in cases.values() if int(c.get("user_id") or 0) == int(user_id)]


def delete_cases_for_user(cases: dict[int, dict[str, Any]], user_id: int) -> int:
    """Remove a user's verification cases in place. Returns how many were removed."""
    doomed = [cid for cid, c in cases.items() if int(c.get("user_id") or 0) == int(user_id)]
    for cid in doomed:
        del cases[cid]
    return len(doomed)


def _json_safe(value: Any) -> Any:
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"base64": base64.b64encode(bytes(value)).decode("ascii")}
    return value


def export_sqlite(db_path: str) -> dict[str, list[dict[str, Any]]]:
    """Every row of every table in a SQLite file, as plain dicts. Missing file means no data."""
    if not db_path or not os.path.exists(db_path):
        return {}
    out: dict[str, list[dict[str, Any]]] = {}
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10.0)
    try:
        conn.row_factory = sqlite3.Row
        tables = [
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
        ]
        for table in tables:
            quoted = '"' + table.replace('"', '""') + '"'
            rows = conn.execute(f"SELECT * FROM {quoted} LIMIT {EXPORT_ROW_CAP}").fetchall()
            out[table] = [{k: _json_safe(row[k]) for k in row.keys()} for row in rows]
    finally:
        conn.close()
    return out


def export_usage_logs(main_db_path: str, key_id: str) -> list[dict[str, Any]]:
    """The caller's own rows in the usage log: when, which endpoint, from which IP address."""
    if not key_id or not os.path.exists(main_db_path):
        return []
    conn = sqlite3.connect(f"file:{main_db_path}?mode=ro", uri=True, timeout=10.0)
    try:
        conn.row_factory = sqlite3.Row
        has = conn.execute("SELECT 1 FROM sqlite_master WHERE name='api_usage_logs'").fetchone()
        if not has:
            return []
        rows = conn.execute(
            "SELECT ts, endpoint, method, client_ip, outcome, detail FROM api_usage_logs WHERE key_id = ? ORDER BY ts",
            (key_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def erase_sqlite_file(db_path: str) -> bool:
    """Delete a user's database file together with its journal files. True if a file was removed."""
    removed = False
    for suffix in ("", "-wal", "-shm", "-journal"):
        path = db_path + suffix
        if os.path.exists(path):
            os.remove(path)
            removed = removed or suffix == ""
    return removed


def erase_usage_logs(main_db_path: str, key_id: str) -> int:
    if not key_id or not os.path.exists(main_db_path):
        return 0
    with closing(sqlite3.connect(main_db_path, timeout=30.0)) as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='api_usage_logs'").fetchone():
            return 0
        cur = conn.execute("DELETE FROM api_usage_logs WHERE key_id = ?", (key_id,))
        conn.commit()
        return max(0, cur.rowcount)


def _rewrite_json(path: str, mutate) -> bool:
    if not path or not os.path.exists(path):
        return False
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or not mutate(data):
        return False
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return True


def remove_api_key(raw_key: str, label: str, json_paths: list[str]) -> int:
    """Remove the user's key from each registry file (by label, and any other label holding the same key).

    Returns how many files changed. The key itself is never returned or logged.
    """
    raw_key = str(raw_key or "").strip()
    changed = 0

    def mutate(data: dict) -> bool:
        keys = data.get("api_access_keys")
        if not isinstance(keys, dict):
            return False
        doomed = [k for k, v in keys.items() if k == label or (raw_key and _key_hash.matches(raw_key, v))]
        for k in doomed:
            keys.pop(k, None)
        return bool(doomed)

    for path in json_paths:
        try:
            changed += 1 if _rewrite_json(path, mutate) else 0
        except (OSError, ValueError):
            continue
    return changed
