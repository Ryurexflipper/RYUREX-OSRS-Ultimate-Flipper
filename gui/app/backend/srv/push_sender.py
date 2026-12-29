"""Delivery to Firebase Cloud Messaging (HTTP v1) and the background thread that feeds it.

One thread in one uvicorn worker does the sending and the price checks; a file lock picks the worker. All data comes
in through :class:`Sources`, so the thread can be tested without the engine.
"""
from __future__ import annotations

import logging
import os
import sqlite3
import threading
import time
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

import requests

try:
    from app.backend.srv import push_events as events
    from app.backend.srv import plugin_routes as market
    from app.backend.srv.push_store import PushStore
except ImportError:  # started as a plain script from this folder
    import push_events as events  # type: ignore
    import plugin_routes as market  # type: ignore
    from push_store import PushStore  # type: ignore

log = logging.getLogger("push")

SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
SEND_BASE = "https://fcm.googleapis.com"
TOKEN_URL = "https://oauth2.googleapis.com/token"
TIMEOUT_S = 10
RETRY_DELAYS_S = (5, 30, 120, 600)
# 401 and 403 are our credentials or project setup, not the message: keep it until it expires.
RETRY_STATUSES = (401, 403, 429, 500, 502, 503, 504)
DELIVERY_BUDGET_S = 10  # so a slow Firebase cannot push the price check past a minute
PRICE_EVERY_S = 45
MARKET_EVERY_S = 300
LEADER_RETRY_S = 30


@dataclass
class Result:
    kind: str  # ok | retry | unregistered | rejected | dropped
    retry_after: float = 0.0
    offline: bool = False  # Google could not be reached at all, so the rest of the batch would fail too


def _retry_after(value: str, now: float) -> float:
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            return max(0.0, parsedate_to_datetime(value).timestamp() - now)
        except (TypeError, ValueError):
            return 0.0


class FcmClient:
    """Sends one message at a time. Constructing it imports google-auth and fails on unusable credentials."""

    def __init__(self, info: Dict[str, Any], *, send_base: str = SEND_BASE, token_url: str = TOKEN_URL,
                 clock: Callable[[], float] = time.time) -> None:
        from google.auth import crypt, jwt  # only needed when push is on; the desktop app runs without it

        self._jwt = jwt
        self._signer = crypt.RSASigner.from_service_account_info(info)
        self._email = str(info["client_email"])
        self._url = f"{send_base.rstrip('/')}/v1/projects/{info['project_id']}/messages:send"
        self._token_url = token_url
        self._clock = clock
        self._session = requests.Session()
        self._token = ""
        self._token_until = 0.0

    def _access_token(self) -> str:
        now = self._clock()
        if self._token and now < self._token_until:
            return self._token
        claims = {"iss": self._email, "scope": SCOPE, "aud": self._token_url, "iat": int(now), "exp": int(now) + 3600}
        answer = self._session.post(self._token_url, timeout=TIMEOUT_S, data={
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "assertion": self._jwt.encode(self._signer, claims)})
        answer.raise_for_status()
        body = answer.json()
        self._token = str(body["access_token"])
        self._token_until = now + float(body.get("expires_in", 3600)) - 300
        return self._token

    def send(self, message: Dict[str, Any]) -> Result:
        try:
            token = self._access_token()
            answer = self._session.post(self._url, json={"message": message}, timeout=TIMEOUT_S,
                                        headers={"Authorization": f"Bearer {token}"})
        except (requests.RequestException, KeyError, ValueError) as exc:
            log.warning("push: Firebase not reachable (%s)", type(exc).__name__)
            return Result("retry", offline=True)
        if answer.status_code == 200:
            return Result("ok")
        status, code = "", ""
        try:
            error = answer.json()["error"]
            status = str(error.get("status") or "")
            code = next((str(d["errorCode"]) for d in error.get("details") or [] if d.get("errorCode")), "")
        except (ValueError, KeyError, TypeError, AttributeError):
            pass
        log.warning("push: Firebase answered %s %s", answer.status_code, code or status)
        if code == "UNREGISTERED":
            return Result("unregistered")
        if code in ("INVALID_ARGUMENT", "SENDER_ID_MISMATCH") or (answer.status_code == 400 and status == "INVALID_ARGUMENT"):
            return Result("rejected")
        if answer.status_code == 401:
            self._token = ""
        if answer.status_code in RETRY_STATUSES:
            return Result("retry", _retry_after(answer.headers.get("Retry-After", ""), self._clock()))
        return Result("dropped")


def fcm_message(row: Dict[str, Any], channel: str) -> Dict[str, Any]:
    return {
        "token": row["token"],
        "notification": {"title": row["title"], "body": row["body"]},
        "data": {"type": row["type"], "item_id": str(row["item_id"] or ""), "event_id": str(row["event_id"])},
        "android": {
            "priority": "HIGH", "ttl": f"{events.TYPES[row['type']][2]}s",
            # the tag makes a repeated send replace the first one, so a retry is never visible twice
            "notification": {"channel_id": channel, "tag": f"e{row['event_id']}", "icon": "ic_notification",
                             "color": "#4DA3FF"},
        },
    }


class LeaderLock:
    """An exclusive lock on a file, held for the life of the process (as in pick_scheduler.py)."""

    def __init__(self, path: str) -> None:
        self.path = path
        self._fh: Optional[Any] = None

    def acquire(self) -> bool:
        if self._fh is not None:
            return True
        fh = open(self.path, "a+b")
        try:
            try:
                import fcntl
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except ImportError:  # Windows: byte-range lock on the first byte
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            fh.close()
            return False
        self._fh = fh
        return True

    def release(self) -> None:
        if self._fh is not None:
            self._fh.close()
            self._fh = None


@dataclass
class Sources:
    """What the sender needs from the engine."""
    alerts: Callable[[str], List[Dict[str, Any]]]
    latest: Callable[[], Dict[str, Any]]
    mapping: Callable[[], List[Dict[str, Any]]]
    aggregate: Callable[[str], Dict[str, Any]]
    user_db_path: Callable[[str], str]
    tax: Callable[[int], int]
    key_ids: Callable[[], Optional[Set[str]]]  # None or empty when the key list cannot be trusted right now


def _live(row: Any) -> Tuple[int, int]:
    """(buy, sell) of a price row, 0 for a side without a price."""
    return int((row or {}).get("low") or 0), int((row or {}).get("high") or 0)


class PushSender:
    def __init__(self, store: PushStore, client: FcmClient, sources: Sources,
                 clock: Callable[[], float] = time.time) -> None:
        self.store, self.client, self.sources, self.clock = store, client, sources, clock
        self.lock = LeaderLock(store.path + ".lock")
        self.names: Dict[int, str] = {}  # read by the slots route, which must not load anything itself
        self._names_at = 0.0
        self._next = {"prices": 0.0, "market": 0.0, "cleanup": 0.0}
        self._market_prev: Optional[Set[int]] = None
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    # -- thread ---------------------------------------------------------------------------------------

    def start(self) -> None:
        if self._thread is None:
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="push-sender", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=TIMEOUT_S + 1)
            self._thread = None
        self.lock.release()

    def _run(self) -> None:
        while not self._stop.is_set():
            wait = 1.0
            try:
                self._safely("item names", self.refresh_names)
                if self.lock.acquire():
                    self.tick()
                else:
                    wait = LEADER_RETRY_S
            except Exception as exc:  # the thread must outlive anything
                log.warning("push: loop failed (%s)", type(exc).__name__)
                wait = LEADER_RETRY_S
            self._stop.wait(wait)

    def tick(self) -> None:
        now = self.clock()
        for job, every, run in (("prices", PRICE_EVERY_S, self.check_prices),
                                ("market", MARKET_EVERY_S, self.check_market),
                                ("cleanup", 3600, lambda: self.store.cleanup(int(self.clock())))):
            if now >= self._next[job]:
                self._next[job] = now + every
                self._safely(job, run)
        self._safely("delivery", self.deliver)

    def _safely(self, what: str, run: Callable[[], Any]) -> None:
        try:
            run()
        except Exception:
            log.exception("push: %s failed", what)

    def refresh_names(self) -> None:
        now = self.clock()
        if now - self._names_at < 3600:
            return
        self._names_at = now - 3600 + 60  # a failed load is tried again in a minute, not every second
        fresh = {int(r["id"]): str(r.get("name") or "") for r in self.sources.mapping() or [] if r.get("id") is not None}
        if fresh:
            self.names, self._names_at = fresh, now

    def name(self, item_id: int) -> str:
        return self.names.get(item_id) or f"Item {item_id}"

    # -- delivery -------------------------------------------------------------------------------------

    def deliver(self) -> None:
        rows = self.store.due(self.clock())
        if not rows:
            return
        keys = self.sources.key_ids()
        if not keys:
            return  # hold everything: an unreadable key list must not delete anybody's phone
        started = time.monotonic()
        for row in rows:
            if self._stop.is_set() or time.monotonic() - started > DELIVERY_BUDGET_S:
                return
            try:
                if self._deliver_one(row, keys).offline:
                    return
            except Exception as exc:  # type name only: the row carries a token
                log.warning("push: sending event %s failed (%s)", row["event_id"], type(exc).__name__)
                self._safely("reschedule", lambda: self._retry(row, 0.0))

    def _deliver_one(self, row: Dict[str, Any], keys: Set[str]) -> Result:
        now = self.clock()
        if row["expires_at"] <= now:
            self.store.drop(row["id"])
            return Result("dropped")
        if row["key_id"] not in keys:
            self.store.delete_device(row)  # the key was replaced or revoked: that phone may be lost
            return Result("dropped")
        channel = events.channel_for(row["type"], row["settings"], row["utc_offset_min"],
                                     self.store.last_sound_at(row["device_id"]), now)
        result = self.client.send(fcm_message(row, channel))
        if result.kind == "ok":
            self.store.sent(row, channel != events.QUIET_CHANNEL, int(now))
        elif result.kind == "unregistered":
            self.store.delete_device(row)
        elif result.kind == "rejected":
            self.store.rejected(row)
        elif result.kind == "retry":
            self._retry(row, result.retry_after)
        else:
            self.store.drop(row["id"])
        return result

    def _retry(self, row: Dict[str, Any], retry_after: float) -> None:
        delay = max(RETRY_DELAYS_S[min(row["attempts"], len(RETRY_DELAYS_S) - 1)], retry_after)
        next_at = self.clock() + delay
        if next_at >= row["expires_at"]:
            self.store.drop(row["id"])
        else:
            self.store.reschedule(row["id"], row["attempts"] + 1, next_at)

    # -- price alerts and outpriced offers ------------------------------------------------------------

    def check_prices(self) -> None:
        alerting = self.store.scopes_wanting("price_alert")
        watching = self.store.scopes_wanting("offer_outpriced")
        if not alerting and not watching:
            return
        latest = self.sources.latest() or {}
        if not latest:
            return
        mapping = self.sources.mapping() or []
        names = {str(r.get("name") or "").strip().lower(): int(r["id"]) for r in mapping if r.get("id") is not None}
        limits = {int(r["id"]): int(r.get("limit") or 0) for r in mapping if r.get("id") is not None}
        for scope, devices in alerting.items():
            self._safely("alert check of one account",
                         lambda: self._check_alerts(scope, devices, latest, names, limits))
        for scope, devices in watching.items():
            self._safely("outpriced check of one account", lambda: self._check_outpriced(scope, devices, latest))

    def _check_alerts(self, scope: str, devices: List[Dict[str, Any]], latest: Dict[str, Any],
                      name_index: Dict[str, int], limits: Dict[int, int]) -> None:
        alerts = self.sources.alerts(scope)

        def price_of(item_id: int) -> Optional[Tuple[int, int]]:
            row = latest.get(str(item_id))
            return None if row is None else _live(row)

        def margin_after_tax(alert: Dict[str, Any], name: str, buy: int, sell: int) -> Optional[int]:
            if not str(alert.get("id") or "").startswith("plugin-"):
                return None  # other alerts mean the plain spread, as on the website
            return sell - market.tax_for(name or self.name(int(alert.get("item_id") or 0)), sell, self.sources.tax) - buy

        now = int(self.clock())
        with self.store.connect(write=True) as db:
            before = self.store.alert_states(db, scope)
            # keep the state of enabled alerts only, so a removed or switched off alert starts anew
            enabled = {str(a.get("id") or "") for a in alerts if isinstance(a, dict) and a.get("enabled", True)}
            # an alert without an id is known by its fingerprint, which starts with "("
            after = {i: s for i, s in before.items() if i in enabled or i.startswith("(")}
            fired = []
            seen = set()
            for hit in events.evaluate_alerts(alerts, price_of, name_index, limits, margin_after_tax):
                key = events.alert_key(hit["alert"], hit["item_id"])
                if key is not None and key in seen:
                    continue  # the same alert from another device: one message is enough
                seen.add(key)
                fingerprint = events.alert_fingerprint(hit["alert"], hit["item_id"])
                alert_id = str(hit["alert"].get("id") or "") or fingerprint
                known = events.alert_has_prices(hit["alert"], hit["values"]["buy"], hit["values"]["sell"])
                after[alert_id], fire = events.alert_step(
                    before.get(alert_id), fingerprint, hit["met"] if known else None, now)
                if fire:
                    fired.append(hit)
            if after != before:
                self.store.save_alert_states(db, scope, after)
            if fired:
                self.store.add_event(db, scope, events.price_alert_note(fired, self.names), f"alert:{scope}:{now}", now,
                                     [d["id"] for d in devices])

    def _slot_pictures(self, scope: str, now: int) -> Dict[str, Dict[int, Dict[str, Any]]]:
        """Main game accounts of this user whose slot picture is recent. Read-only: never creates the user's file."""
        path = self.sources.user_db_path(scope)
        if not os.path.exists(path):
            return {}
        db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=1.0)
        try:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'plugin_slots'").fetchone():
                return {}
            rows = db.execute("SELECT account, slot, item_id, state, price, total_qty, updated_at, name, saved_at"
                              " FROM plugin_slots").fetchall()
        finally:
            db.close()
        pictures = {r[0]: {} for r in rows
                    if r[1] < 0 and now - r[8] <= events.SLOT_MAX_AGE_S and not r[0].endswith(events.HC_SUFFIX)}
        for account, slot, item_id, state, price, total, updated_at, name, _ in rows:
            if slot >= 0 and account in pictures:
                pictures[account][slot] = {"slot": slot, "item_id": item_id, "state": state, "price": price,
                                           "total_qty": total, "updated_at": updated_at,
                                           "name": name or self.name(item_id)}
        return pictures

    def _check_outpriced(self, scope: str, devices: List[Dict[str, Any]], latest: Dict[str, Any]) -> None:
        now = int(self.clock())
        pictures = self._slot_pictures(scope, now)
        with self.store.connect(write=True) as db:
            states = self.store.outpriced_states(db, scope)
            passed = []
            for account, slots in pictures.items():
                for slot in sorted(set(slots) | {s for a, s in states if a == account}):
                    offer = slots.get(slot)
                    price = latest.get(str(offer["item_id"])) if offer else None
                    old = states.get((account, slot))
                    new, notify = events.outpriced_step(old, offer, price, now)
                    if new != old:
                        self.store.save_outpriced(db, scope, account, slot, new)
                    if notify:
                        passed.append({**offer, "live": _live(price)[0 if offer["state"] == "BUYING" else 1]})
            if passed:
                self.store.add_event(db, scope, events.outpriced_note(passed), f"outpriced:{scope}:{now}", now,
                                     [d["id"] for d in devices])

    # -- market moves ---------------------------------------------------------------------------------

    def _scan(self) -> Optional[List[Dict[str, Any]]]:
        """Current dumps and dips, or None while price data is missing."""
        mapping = self.sources.mapping() or []
        latest = self.sources.latest() or {}
        day = self.sources.aggregate("24h") or {}

        def rows(window: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
            return market.build_market_rows(mapping, latest, day, tax=self.sources.tax, window=window)

        now_rows, hour_rows, day_rows = rows(None), rows(self.sources.aggregate("1h") or {}), rows(day)
        if not hour_rows or not day_rows:
            return None
        found: List[Dict[str, Any]] = []
        for kind in ("dumps", "dips"):
            found += market.scan_rows(kind, now_rows, hour_rows, day_rows, min_buy=events.MARKET_MIN_BUY,
                                      min_volume=events.MARKET_MIN_VOLUME, tax=self.sources.tax)["rows"]
        return found

    def check_market(self) -> None:
        scopes = self.store.scopes_wanting("market_move")
        if not scopes:
            self._market_prev = None  # the next scan is a baseline again, not a day of "news"
            return
        found = self._scan()
        if found is None:
            return
        previous, self._market_prev = self._market_prev, {r["id"] for r in found}
        if previous is None:
            return
        now = int(self.clock())
        with self.store.connect(write=True) as db:
            recent = {r[0] for r in db.execute("SELECT item_id FROM market_seen WHERE at > ?",
                                               (now - events.MARKET_ITEM_GAP_S,))}
            best = events.market_best([r for r in found if r["id"] not in previous and r["id"] not in recent])
            if not best:
                return
            told = False
            for scope, devices in scopes.items():
                ready = [d["id"] for d in devices if now - d["last_market_at"] >= events.MARKET_DEVICE_GAP_S]
                if not ready:
                    continue
                if self.store.add_event(db, scope, events.market_note(best), f"market:{scope}:{now}", now, ready):
                    db.executemany("UPDATE devices SET last_market_at = ? WHERE id = ?", [(now, i) for i in ready])
                    told = True
            if told:
                db.executemany("INSERT OR REPLACE INTO market_seen (item_id, at) VALUES (?, ?)",
                               [(r["id"], now) for r in best])
