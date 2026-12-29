"""Phone notification routes (`/api/v1/plugin/push/*`) and the hook that watches the slot posts.

The engine builds one :class:`PushService`. Without usable Firebase credentials it is switched off: the routes say so
and nothing else exists (no database, no thread, no work in the slots route).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Set

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

try:
    from app.backend.srv import key_hash
    from app.backend.srv import push_events as events
    from app.backend.srv.push_sender import FcmClient, PushSender, Sources
    from app.backend.srv.push_store import PushStore
except ImportError:  # started as a plain script from this folder
    import key_hash  # type: ignore
    import push_events as events  # type: ignore
    from push_sender import FcmClient, PushSender, Sources  # type: ignore
    from push_store import PushStore  # type: ignore

log = logging.getLogger("push")

CREDENTIALS_ENV = "RYUREX_FCM_CREDENTIALS"
INSTALL_ID = r"^[A-Za-z0-9-]{8,64}$"
TESTS_PER_MINUTE = 5
ROUTE_DB_TIMEOUT_S = 2.0  # only waited for when an offer finishes; after that saving the slots goes first


class DeviceSettings(BaseModel):
    offer_done: bool = events.DEFAULT_SETTINGS["offer_done"]
    offer_cancelled: bool = events.DEFAULT_SETTINGS["offer_cancelled"]
    price_alert: bool = events.DEFAULT_SETTINGS["price_alert"]
    offer_outpriced: bool = events.DEFAULT_SETTINGS["offer_outpriced"]
    market_move: bool = events.DEFAULT_SETTINGS["market_move"]
    quiet_on: bool = events.DEFAULT_SETTINGS["quiet_on"]
    quiet_from: int = Field(default=events.DEFAULT_SETTINGS["quiet_from"], ge=0, le=1439)
    quiet_to: int = Field(default=events.DEFAULT_SETTINGS["quiet_to"], ge=0, le=1439)


class DevicePayload(BaseModel):
    install_id: str = Field(pattern=INSTALL_ID)
    token: str = Field(min_length=20, max_length=4096)
    platform: str = Field(default="android", max_length=20)
    app_version: str = Field(default="", max_length=40)
    utc_offset_min: int = Field(default=0, ge=-840, le=840)
    settings: DeviceSettings = Field(default_factory=DeviceSettings)


class InstallPayload(BaseModel):
    install_id: str = Field(pattern=INSTALL_ID)


def configured_key_ids(settings: Callable[[], Dict[str, Any]], registry: str, config: str) -> Optional[Set[str]]:
    """Ids of all keys in force, or None when the list would be incomplete: the key registry is missing or a file
    cannot be read. Phones of keys that are not in this list are deleted, so a doubtful list must not be used."""
    for path in (registry, config):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                json.load(fh)
        except FileNotFoundError:
            if path == registry:
                return None
        except (OSError, ValueError):
            return None
    return {key_hash.key_id(stored) for stored in settings()["keys"]}


class PushService:
    def __init__(self, data_dir: str, sources: Sources, *, credentials_path: Optional[str] = None,
                 clock: Callable[[], float] = time.time, **client_options: Any) -> None:
        """``client_options`` (``send_base``, ``token_url``) let tests point the sender at a local fake."""
        self.clock = clock
        self.store: Optional[PushStore] = None
        self.sender: Optional[PushSender] = None
        path = credentials_path if credentials_path is not None else os.environ.get(CREDENTIALS_ENV, "").strip()
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as fh:
                client = FcmClient(json.load(fh), clock=clock, **client_options)
            os.makedirs(data_dir, exist_ok=True)
            self.store = PushStore(os.path.join(data_dir, "push.db"))
            self.sender = PushSender(self.store, client, sources, clock)
        except Exception as exc:  # the type only: a parse error message can quote the credentials
            self.store = None
            log.warning("push: off, the Firebase credentials or push.db cannot be used (%s)", type(exc).__name__)

    @property
    def available(self) -> bool:
        return self.sender is not None

    def start(self) -> None:
        if self.sender is not None:
            self.sender.start()

    def stop(self) -> None:
        if self.sender is not None:
            self.sender.stop()

    # -- the user's own data --------------------------------------------------------------------------

    def export_user(self, scope: str) -> Dict[str, Any]:
        return self.store.export_scope(scope) if self.store is not None else {}

    def erase_user(self, scope: str) -> int:
        return self.store.erase_scope(scope) if self.store is not None else 0

    # -- slot posts -----------------------------------------------------------------------------------

    def observe_slots(self, scope: str, conn: sqlite3.Connection, payload: Any, now: int) -> None:
        """Called inside the write transaction of the user's database, before the stored slots are replaced.

        The event goes to push.db before the slots are committed. After a crash in between, the plugin's next post
        finds the old picture and the old counter, builds the same key and the event is not stored twice.
        """
        if payload.account.endswith(events.HC_SUFFIX):
            return
        try:
            conn.execute("SAVEPOINT push")
            try:
                self._observe(scope, conn, payload, now)
            except Exception:
                conn.execute("ROLLBACK TO push")
                raise
            finally:
                conn.execute("RELEASE push")
        except Exception as exc:
            log.warning("push: slot check failed (%s: %s)", type(exc).__name__, exc)

    def _observe(self, scope: str, conn: sqlite3.Connection, payload: Any, now: int) -> None:
        conn.execute("CREATE TABLE IF NOT EXISTS push_slot_memory ("
                     "account TEXT PRIMARY KEY, seq INTEGER NOT NULL, memory TEXT NOT NULL)")
        old: Dict[int, Dict[str, Any]] = {}
        first_post = True
        for slot, item_id, state, price, total, sold in conn.execute(
                "SELECT slot, item_id, state, price, total_qty, qty_sold FROM plugin_slots WHERE account = ?",
                (payload.account,)):
            if slot < 0:
                first_post = False  # the marker row of save_slots
            else:
                old[slot] = {"item_id": item_id, "state": state, "price": price, "total_qty": total, "qty_sold": sold}
        new = {s.slot: {"slot": s.slot, "item_id": s.item_id, "state": s.state, "price": s.price,
                        "total_qty": s.total_qty, "qty_sold": s.qty_sold,
                        "name": s.name or self.sender.name(s.item_id)}
               for s in payload.slots if s.state != "EMPTY" and s.item_id > 0}
        row = conn.execute("SELECT seq, memory FROM push_slot_memory WHERE account = ?", (payload.account,)).fetchone()
        seq, memory = (row[0], json.loads(row[1])) if row else (0, {})
        finished, memory = events.slot_diff(old, first_post, new, memory, now)
        conn.execute("INSERT OR REPLACE INTO push_slot_memory (account, seq, memory) VALUES (?, ?, ?)",
                     (payload.account, seq + 1, json.dumps(memory)))
        if finished:
            self._store_slot_events(scope, payload.account, seq, finished, now)

    def _store_slot_events(self, scope: str, account: str, seq: int, finished: List[Dict[str, Any]], now: int) -> None:
        with self.store.connect(write=True, timeout=ROUTE_DB_TIMEOUT_S) as db:
            devices = self.store.devices(db, scope)
            if not devices:
                return
            what = [(o["slot"], events.signature(o)) for o in finished]
            digest = hashlib.sha256(json.dumps([scope, account, seq, what]).encode("utf-8")).hexdigest()
            for note in events.slot_notes(finished):
                self.store.add_event(db, scope, note, f"slot:{note['type']}:{digest}", now,
                                     [d["id"] for d in devices if d["settings"].get(note["type"])])

    # -- routes ---------------------------------------------------------------------------------------

    def register_routes(self, app: FastAPI, access: Callable[..., Any],
                        scope_of: Callable[[Dict[str, Any]], str]) -> None:
        @app.post("/api/v1/plugin/push/device")
        def push_device(payload: DevicePayload, api_ctx: Dict[str, Any] = Depends(access)) -> Dict[str, Any]:
            scope = scope_of(api_ctx)
            if self.store is None:
                return {"status": "ok", "available": False}
            with self.store.connect(write=True) as db:
                self.store.register_device(db, scope, payload.model_dump(), str(api_ctx.get("key_id") or ""),
                                           int(self.clock()))
            return {"status": "ok", "available": True}

        @app.post("/api/v1/plugin/push/device/remove")
        def push_remove(payload: InstallPayload, api_ctx: Dict[str, Any] = Depends(access)) -> Dict[str, Any]:
            scope = scope_of(api_ctx)
            if self.store is None:
                return {"status": "ok", "available": False, "removed": False}
            with self.store.connect() as db:
                cur = db.execute("DELETE FROM devices WHERE scope = ? AND install_id = ?", (scope, payload.install_id))
                removed = cur.rowcount > 0
            return {"status": "ok", "removed": removed}

        @app.post("/api/v1/plugin/push/test")
        def push_test(payload: InstallPayload, api_ctx: Dict[str, Any] = Depends(access)) -> Dict[str, Any]:
            scope = scope_of(api_ctx)
            if self.store is None:
                return {"status": "ok", "available": False, "queued": False}
            now = int(self.clock())
            # counted in the database, because each worker has its own in-memory limiter
            with self.store.connect(write=True) as db:
                device = db.execute("SELECT id FROM devices WHERE scope = ? AND install_id = ?",
                                    (scope, payload.install_id)).fetchone()
                if device is None:
                    raise HTTPException(status_code=404, detail="This phone is not registered for notifications")
                recent = db.execute("SELECT COUNT(*) FROM events WHERE scope = ? AND type = 'test' AND created_at > ?",
                                    (scope, now - 60)).fetchone()[0]
                if recent >= TESTS_PER_MINUTE:
                    raise HTTPException(status_code=429, detail="Too many test notifications, wait a minute",
                                        headers={"Retry-After": "60"})
                note = events.note("test", "Test notification", "Notifications from Ryurexflipper work on this phone.")
                self.store.add_event(db, scope, note, f"test:{uuid.uuid4()}", now, [device[0]])
            return {"status": "ok", "queued": True}

        @app.get("/api/v1/plugin/push/history")
        def push_history(api_ctx: Dict[str, Any] = Depends(access)) -> Dict[str, Any]:
            scope = scope_of(api_ctx)
            if self.store is None:
                return {"status": "ok", "available": False, "events": []}
            return {"status": "ok", "available": True, "events": self.store.history(scope, int(self.clock()))}
