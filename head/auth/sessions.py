from __future__ import annotations

import hashlib
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Any

from head.paths import DB_PATH

_SESSION_TTL_SECONDS = 30 * 24 * 60 * 60  # 30 days


def ensure_session_tables(db_path: Path = DB_PATH) -> None:
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS user_sessions_v1 (
                session_token TEXT PRIMARY KEY,
                user_scope TEXT NOT NULL,
                api_key_hash TEXT NOT NULL,
                display_name TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,
                last_seen_at INTEGER NOT NULL DEFAULT 0,
                revoked INTEGER NOT NULL DEFAULT 0
            )
        """)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_sessions_user_scope ON user_sessions_v1 (user_scope)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_sessions_api_key_hash ON user_sessions_v1 (api_key_hash)"
        )
        conn.commit()


def purge_dead_sessions(*, db_path: Path = DB_PATH, now: int | None = None) -> int:
    """Delete sessions that can no longer be used (expired or revoked). Returns the number of rows removed."""
    ensure_session_tables(db_path)
    now = int(time.time()) if now is None else int(now)
    with sqlite3.connect(str(db_path)) as conn:
        cur = conn.execute(
            "DELETE FROM user_sessions_v1 WHERE revoked = 1 OR expires_at <= ?",
            (now,),
        )
        conn.commit()
        return max(0, cur.rowcount)


def list_sessions(user_scope: str, *, db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    """The user's login sessions without the secret parts (no token, no key hash)."""
    ensure_session_tables(db_path)
    with sqlite3.connect(str(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT display_name, created_at, expires_at, last_seen_at, revoked
            FROM user_sessions_v1 WHERE user_scope = ? ORDER BY created_at
            """,
            (user_scope,),
        ).fetchall()
    return [dict(r) for r in rows]


def delete_sessions_for_scope(user_scope: str, *, db_path: Path = DB_PATH) -> int:
    """Delete every session of a user (used when they erase their account). Returns rows removed."""
    ensure_session_tables(db_path)
    with sqlite3.connect(str(db_path)) as conn:
        cur = conn.execute("DELETE FROM user_sessions_v1 WHERE user_scope = ?", (user_scope,))
        conn.commit()
        return max(0, cur.rowcount)


def hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.strip().encode()).hexdigest()


def user_scope_from_hash(api_key_hash: str) -> str:
    return f"user:{api_key_hash[:16]}"


def create_session(
    api_key: str,
    *,
    display_name: str = "",
    db_path: Path = DB_PATH,
    ttl_seconds: int = _SESSION_TTL_SECONDS,
    user_scope: str | None = None,
) -> dict[str, Any]:
    ensure_session_tables(db_path)
    purge_dead_sessions(db_path=db_path)  # every login also clears out sessions that can no longer be used
    api_key_hash = hash_api_key(api_key)
    # Caller resolves the per-user scope from the key's registry owner (stable
    # across key rotation). Fall back to the key-hash scope for unlabeled keys.
    user_scope = str(user_scope or "").strip() or user_scope_from_hash(api_key_hash)
    session_token = secrets.token_urlsafe(32)
    now = int(time.time())
    expires_at = now + ttl_seconds

    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            """
            INSERT INTO user_sessions_v1
                (session_token, user_scope, api_key_hash, display_name, created_at, expires_at, last_seen_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (session_token, user_scope, api_key_hash, display_name or "", now, expires_at, now),
        )
        conn.commit()

    return {
        "session_token": session_token,
        "user_scope": user_scope,
        "display_name": display_name or "",
        "created_at": now,
        "expires_at": expires_at,
    }


def validate_session(session_token: str, *, db_path: Path = DB_PATH) -> dict[str, Any] | None:
    if not session_token:
        return None
    ensure_session_tables(db_path)
    now = int(time.time())
    with sqlite3.connect(str(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            """
            SELECT * FROM user_sessions_v1
            WHERE session_token = ? AND revoked = 0 AND expires_at > ?
            """,
            (session_token, now),
        ).fetchone()
        if row is None:
            return None
        conn.execute(
            "UPDATE user_sessions_v1 SET last_seen_at = ? WHERE session_token = ?",
            (now, session_token),
        )
        conn.commit()
        return dict(row)


def revoke_session(session_token: str, *, db_path: Path = DB_PATH) -> None:
    ensure_session_tables(db_path)
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            "UPDATE user_sessions_v1 SET revoked = 1 WHERE session_token = ?",
            (session_token,),
        )
        conn.commit()


def revoke_all_sessions_for_key(api_key: str, *, db_path: Path = DB_PATH) -> None:
    api_key_hash = hash_api_key(api_key)
    ensure_session_tables(db_path)
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            "UPDATE user_sessions_v1 SET revoked = 1 WHERE api_key_hash = ?",
            (api_key_hash,),
        )
        conn.commit()


def update_display_name(session_token: str, display_name: str, *, db_path: Path = DB_PATH) -> None:
    ensure_session_tables(db_path)
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            "UPDATE user_sessions_v1 SET display_name = ? WHERE session_token = ?",
            (display_name, session_token),
        )
        conn.commit()
