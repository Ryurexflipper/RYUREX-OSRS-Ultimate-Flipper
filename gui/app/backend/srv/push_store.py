"""`push.db`: the phones, the events and the outbox of the notification service, plus what the checks remember.

Every call opens its own connection, because the request threads, the sender thread and two uvicorn workers all use
the file. WAL lets readers carry on while one of them writes.
"""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from typing import Any, Dict, Iterable, Iterator, List, Optional, Tuple

try:
    from app.backend.srv import push_events as events
except ImportError:  # started as a plain script from this folder
    import push_events as events  # type: ignore

MAX_DEVICES = 10
HISTORY_LIMIT = 50
KEEP_S = 14 * 86400

_SCHEMA = """
CREATE TABLE IF NOT EXISTS devices (
    id INTEGER PRIMARY KEY AUTOINCREMENT, scope TEXT NOT NULL, install_id TEXT NOT NULL, token TEXT NOT NULL UNIQUE,
    key_id TEXT NOT NULL, platform TEXT NOT NULL, app_version TEXT NOT NULL, utc_offset_min INTEGER NOT NULL,
    settings TEXT NOT NULL, updated_at INTEGER NOT NULL, last_sound_at INTEGER NOT NULL DEFAULT 0,
    last_market_at INTEGER NOT NULL DEFAULT 0, bad_count INTEGER NOT NULL DEFAULT 0, UNIQUE (scope, install_id));
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, scope TEXT NOT NULL, type TEXT NOT NULL, title TEXT NOT NULL,
    body TEXT NOT NULL, item_id INTEGER, created_at INTEGER NOT NULL, ukey TEXT NOT NULL UNIQUE);
CREATE INDEX IF NOT EXISTS idx_events_scope ON events (scope, created_at);
CREATE INDEX IF NOT EXISTS idx_events_age ON events (created_at);
CREATE TABLE IF NOT EXISTS outbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT, event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE, attempts INTEGER NOT NULL DEFAULT 0,
    next_at REAL NOT NULL, expires_at REAL NOT NULL, UNIQUE (event_id, device_id));
CREATE INDEX IF NOT EXISTS idx_outbox_due ON outbox (next_at);
CREATE INDEX IF NOT EXISTS idx_outbox_device ON outbox (device_id);
CREATE TABLE IF NOT EXISTS alert_state (
    scope TEXT NOT NULL, alert_id TEXT NOT NULL, fingerprint TEXT NOT NULL, armed INTEGER NOT NULL,
    fired_at INTEGER NOT NULL, PRIMARY KEY (scope, alert_id));
CREATE TABLE IF NOT EXISTS outpriced (
    scope TEXT NOT NULL, account TEXT NOT NULL, slot INTEGER NOT NULL, item_id INTEGER NOT NULL,
    price INTEGER NOT NULL, total_qty INTEGER NOT NULL, first_seen INTEGER NOT NULL, notified INTEGER NOT NULL,
    PRIMARY KEY (scope, account, slot));
CREATE TABLE IF NOT EXISTS market_seen (item_id INTEGER PRIMARY KEY, at INTEGER NOT NULL);
"""


class PushStore:
    def __init__(self, path: str) -> None:
        self.path = path
        for attempt in range(5):
            try:
                with self.connect() as db:
                    db.execute("PRAGMA journal_mode=WAL")
                    db.executescript(_SCHEMA)
                return
            except sqlite3.OperationalError:  # the other worker is creating the file at the same moment
                if attempt == 4:
                    raise
                time.sleep(0.2)

    @contextmanager
    def connect(self, *, write: bool = False, timeout: float = 5.0) -> Iterator[sqlite3.Connection]:
        """One connection, committed on success. ``write`` takes the write lock first, so read-then-write is safe."""
        db = sqlite3.connect(self.path, timeout=timeout)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=NORMAL")
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        finally:
            db.close()

    # -- devices --------------------------------------------------------------------------------------

    @staticmethod
    def register_device(db: sqlite3.Connection, scope: str, device: Dict[str, Any], key_id: str, now: int) -> None:
        # A token is one phone: it must stop receiving for whoever used it before.
        db.execute("DELETE FROM devices WHERE token = ? AND NOT (scope = ? AND install_id = ?)",
                   (device["token"], scope, device["install_id"]))
        db.execute(
            "INSERT INTO devices (scope, install_id, token, key_id, platform, app_version, utc_offset_min, settings,"
            " updated_at) VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT (scope, install_id) DO UPDATE SET"
            " bad_count = CASE WHEN token = excluded.token THEN bad_count ELSE 0 END, token = excluded.token,"
            " key_id = excluded.key_id, platform = excluded.platform, app_version = excluded.app_version,"
            " utc_offset_min = excluded.utc_offset_min, settings = excluded.settings, updated_at = excluded.updated_at",
            (scope, device["install_id"], device["token"], key_id, device["platform"], device["app_version"],
             device["utc_offset_min"], json.dumps(device["settings"]), now))
        db.execute("DELETE FROM devices WHERE scope = ? AND id NOT IN (SELECT id FROM devices WHERE scope = ?"
                   " ORDER BY updated_at DESC, id DESC LIMIT ?)", (scope, scope, MAX_DEVICES))

    @staticmethod
    def devices(db: sqlite3.Connection, scope: Optional[str] = None) -> List[Dict[str, Any]]:
        where, args = ("WHERE scope = ?", (scope,)) if scope is not None else ("", ())
        out = []
        for row in db.execute(f"SELECT * FROM devices {where} ORDER BY id", args):
            device = dict(row)
            device["settings"] = {**events.DEFAULT_SETTINGS, **json.loads(device["settings"])}
            out.append(device)
        return out

    def scopes_wanting(self, kind: str) -> Dict[str, List[Dict[str, Any]]]:
        """Accounts with a phone that has this type on, so that only those are ever read."""
        with self.connect() as db:
            devices = self.devices(db)
        out: Dict[str, List[Dict[str, Any]]] = {}
        for device in devices:
            if device["settings"].get(kind):
                out.setdefault(device["scope"], []).append(device)
        return out

    # -- events ---------------------------------------------------------------------------------------

    @staticmethod
    def add_event(db: sqlite3.Connection, scope: str, note: Dict[str, Any], ukey: str, now: int,
                  device_ids: Iterable[int]) -> Optional[int]:
        """Store an event once (by ``ukey``) with one outbox row per phone. None when it was already there."""
        cur = db.execute(
            "INSERT OR IGNORE INTO events (scope, type, title, body, item_id, created_at, ukey) VALUES (?,?,?,?,?,?,?)",
            (scope, note["type"], note["title"], note["body"], note["item_id"], now, ukey))
        if cur.rowcount != 1:
            return None
        expires = now + events.TYPES[note["type"]][2]
        db.executemany("INSERT OR IGNORE INTO outbox (event_id, device_id, next_at, expires_at) VALUES (?,?,?,?)",
                       [(cur.lastrowid, device_id, now, expires) for device_id in device_ids])
        return int(cur.lastrowid)

    def history(self, scope: str, now: int) -> List[Dict[str, Any]]:
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM devices WHERE scope = ? LIMIT 1", (scope,)).fetchone():
                return []
            rows = db.execute(
                "SELECT id, type, title, body, item_id, created_at FROM events WHERE scope = ? AND type != 'test'"
                " AND created_at >= ? ORDER BY id DESC LIMIT ?", (scope, now - KEEP_S, HISTORY_LIMIT)).fetchall()
        # 0 stands for "several items": the app reads item ids as positive numbers
        return [{"id": r["id"], "type": r["type"], "title": r["title"], "body": r["body"],
                 "item_id": r["item_id"] or 0, "at": r["created_at"]} for r in rows]

    # -- the user's own data (GDPR export and erasure) ------------------------------------------------

    def export_scope(self, scope: str) -> Dict[str, List[Dict[str, Any]]]:
        with self.connect() as db:
            return {
                "devices": [dict(r) for r in db.execute(
                    "SELECT install_id, token, platform, app_version, utc_offset_min, settings, updated_at"
                    " FROM devices WHERE scope = ?", (scope,))],
                "events": [dict(r) for r in db.execute(
                    "SELECT type, title, body, item_id, created_at FROM events WHERE scope = ? ORDER BY id", (scope,))],
                "alert_state": [dict(r) for r in db.execute(
                    "SELECT alert_id, fingerprint, armed, fired_at FROM alert_state WHERE scope = ?", (scope,))],
                "outpriced": [dict(r) for r in db.execute(
                    "SELECT account, slot, item_id, price, total_qty, first_seen, notified FROM outpriced"
                    " WHERE scope = ?", (scope,))],
            }

    def erase_scope(self, scope: str) -> int:
        """Remove everything about one user; the outbox rows go with their device and event."""
        with self.connect(write=True) as db:
            return sum(db.execute(f"DELETE FROM {table} WHERE scope = ?", (scope,)).rowcount
                       for table in ("devices", "events", "alert_state", "outpriced"))

    # -- outbox ---------------------------------------------------------------------------------------

    def due(self, now: float, limit: int = 100) -> List[Dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT o.id, o.event_id, o.device_id, o.attempts, o.expires_at, e.type, e.title, e.body, e.item_id,"
                " d.token, d.key_id, d.settings, d.utc_offset_min"
                " FROM outbox o JOIN events e ON e.id = o.event_id JOIN devices d ON d.id = o.device_id"
                " WHERE o.next_at <= ? ORDER BY o.next_at, o.id LIMIT ?", (now, limit)).fetchall()
        return [{**dict(r), "settings": {**events.DEFAULT_SETTINGS, **json.loads(r["settings"])}} for r in rows]

    def last_sound_at(self, device_id: int) -> int:
        with self.connect() as db:
            row = db.execute("SELECT last_sound_at FROM devices WHERE id = ?", (device_id,)).fetchone()
        return int(row[0]) if row else 0

    def sent(self, row: Dict[str, Any], sound: bool, now: int) -> None:
        with self.connect(write=True) as db:
            db.execute("DELETE FROM outbox WHERE id = ?", (row["id"],))
            db.execute("UPDATE devices SET bad_count = 0, last_sound_at = CASE WHEN ? THEN ? ELSE last_sound_at END"
                       " WHERE id = ?", (sound, now, row["device_id"]))

    def reschedule(self, outbox_id: int, attempts: int, next_at: float) -> None:
        with self.connect() as db:
            db.execute("UPDATE outbox SET attempts = ?, next_at = ? WHERE id = ?", (attempts, next_at, outbox_id))

    def drop(self, outbox_id: int) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM outbox WHERE id = ?", (outbox_id,))

    def delete_device(self, row: Dict[str, Any]) -> None:
        """Only if it still has the token the verdict was about: the phone may have registered anew meanwhile."""
        with self.connect() as db:
            db.execute("DELETE FROM devices WHERE id = ? AND token = ?", (row["device_id"], row["token"]))

    def rejected(self, row: Dict[str, Any], limit: int = 3) -> None:
        with self.connect(write=True) as db:
            db.execute("DELETE FROM outbox WHERE id = ?", (row["id"],))
            db.execute("UPDATE devices SET bad_count = bad_count + 1 WHERE id = ? AND token = ?",
                       (row["device_id"], row["token"]))
            db.execute("DELETE FROM devices WHERE id = ? AND bad_count >= ?", (row["device_id"], limit))

    # -- what the checks remember ---------------------------------------------------------------------

    @staticmethod
    def alert_states(db: sqlite3.Connection, scope: str) -> Dict[str, Dict[str, Any]]:
        rows = db.execute("SELECT alert_id, fingerprint, armed, fired_at FROM alert_state WHERE scope = ?", (scope,))
        return {r["alert_id"]: {"fingerprint": r["fingerprint"], "armed": bool(r["armed"]), "fired_at": r["fired_at"]}
                for r in rows}

    @staticmethod
    def save_alert_states(db: sqlite3.Connection, scope: str, states: Dict[str, Dict[str, Any]]) -> None:
        db.execute("DELETE FROM alert_state WHERE scope = ?", (scope,))
        db.executemany("INSERT INTO alert_state (scope, alert_id, fingerprint, armed, fired_at) VALUES (?,?,?,?,?)",
                       [(scope, i, s["fingerprint"], s["armed"], s["fired_at"]) for i, s in states.items()])

    @staticmethod
    def outpriced_states(db: sqlite3.Connection, scope: str) -> Dict[Tuple[str, int], Dict[str, Any]]:
        rows = db.execute("SELECT * FROM outpriced WHERE scope = ?", (scope,))
        return {(r["account"], r["slot"]): {"item_id": r["item_id"], "price": r["price"], "total_qty": r["total_qty"],
                                            "first_seen": r["first_seen"], "notified": bool(r["notified"])}
                for r in rows}

    @staticmethod
    def save_outpriced(db: sqlite3.Connection, scope: str, account: str, slot: int,
                       state: Optional[Dict[str, Any]]) -> None:
        db.execute("DELETE FROM outpriced WHERE scope = ? AND account = ? AND slot = ?", (scope, account, slot))
        if state is not None:
            db.execute("INSERT INTO outpriced VALUES (?,?,?,?,?,?,?,?)",
                       (scope, account, slot, state["item_id"], state["price"], state["total_qty"],
                        state["first_seen"], state["notified"]))

    def cleanup(self, now: int) -> None:
        with self.connect(write=True) as db:
            db.execute("DELETE FROM events WHERE created_at < ?", (now - KEEP_S,))
            db.execute("DELETE FROM outbox WHERE expires_at <= ?", (now,))
            db.execute("DELETE FROM outpriced WHERE first_seen < ?", (now - KEEP_S,))
            db.execute("DELETE FROM market_seen WHERE at <= ?", (now - events.MARKET_ITEM_GAP_S,))
