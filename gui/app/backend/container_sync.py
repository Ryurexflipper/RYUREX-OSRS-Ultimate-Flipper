"""Keep the app and its own Docker container equal. No GUI code.

The app's own data is the main copy. The container has its own database in its own volume, so the two are compared over
HTTP on this PC and never open the same file.

  * Lists (favourites, blocklist, alerts, presets, filters): ``vps_list_sync`` with the head in the container. That module
    gives every store in a container its own snapshot, so a new or emptied container never looks like removed items.
  * Flips: one request to the engine in the container (``srv/container_routes.py``) with the app's finished flips and the
    deleted ones. Both sides then run ``merge_flips``.
    Every exchange leaves the same random token in both databases. When the tokens differ (first meeting, or a database
    was replaced or put back from a backup) the container's marks of deleted flips do not count: nothing leaves the app.
"""
from __future__ import annotations

import http.client
import json
import os
import secrets
import sqlite3
import time
import urllib.error
import urllib.request
from collections import Counter
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

try:
    from app.backend import flip_sync, remote_base, vps_list_sync
except ImportError:  # flat layout (the frozen app puts the backend folder on the path)
    import flip_sync  # type: ignore
    import remote_base  # type: ignore
    import vps_list_sync  # type: ignore

ROUTE = "/api/v1/local/container-sync"
CONTAINER_ENV = "RYUREX_EDITION_CONTAINER"  # set to 1 only by docker/docker-compose.yml of an edition

Row = Dict[str, Any]


# --------------------------------------------------------------------------------------------------
# Flips: used on both sides
# --------------------------------------------------------------------------------------------------


def flip_state(conn: sqlite3.Connection) -> Dict[str, Any]:
    """What one side tells the other: its finished flips and the marks of deleted flips."""
    rows = [r for r in flip_sync.local_flips(conn) if flip_sync._finished(r)]
    return {"rows": rows, "deleted": sorted(flip_sync._tombstones(conn)), "token": _token(conn)}


def _token(conn: sqlite3.Connection) -> str:
    conn.execute("CREATE TABLE IF NOT EXISTS container_sync_token (id INTEGER PRIMARY KEY CHECK (id = 1), token TEXT)")
    row = conn.execute("SELECT token FROM container_sync_token").fetchone()
    return str(row[0]) if row else ""


def _valid_rows(rows: Any) -> List[Row]:
    return [r for r in rows if isinstance(r, dict) and flip_sync._int(r.get("item_id")) > 0] if isinstance(rows, list) else []


def _newly_deleted(deleted: Any, known: Set[str], rows: Iterable[Row]) -> Set[str]:
    """Flips the user deleted on the other side and this side has not heard of yet. A mark counts once, so a flip that
    is entered again later stays. Not counted: a flip the other side still has, and rows without a time or sell price,
    where two different trades can look the same."""
    kept = {flip_sync.row_signature(r) for r in rows}
    out = set()
    for sig in deleted if isinstance(deleted, list) else []:
        parts = str(sig).split("|")
        if len(parts) == 5 and all(p.isdigit() for p in parts) and int(parts[1]) > 0 and int(parts[4]) > 0:
            out.add(str(sig))
    return out - known - kept


def answer_app(conn: sqlite3.Connection, app: Dict[str, Any]) -> Dict[str, Any]:
    """The container's half of an exchange. ``same``: the tokens matched, so its own deleted marks may count in the app."""
    same = bool(app.get("token")) and app.get("token") == _token(conn)
    if not same:  # the app's data is the main copy: a flip it has is not a deleted one
        flip_sync.ensure_tombstones(conn)
        conn.executemany("DELETE FROM flip_tombstones WHERE sig=?",
                         [(flip_sync.row_signature(r),) for r in _valid_rows(app.get("rows"))])
    done = merge_flips(conn, app, token=secrets.token_hex(16))
    return {"status": "ok", "same": same, **done, **flip_state(conn)}


def merge_flips(conn: sqlite3.Connection, other: Dict[str, Any], *, token: str, remove: bool = True,
                before_removal: Optional[Callable[[List[Row]], Any]] = None) -> Dict[str, int]:
    """Add the other side's flips that are missing here and (``remove``) take out the ones the user deleted there.
    ``before_removal(rows)`` runs first; when it fails nothing is changed."""
    rows = _valid_rows(other.get("rows"))
    known = flip_sync._tombstones(conn)
    _token(conn)
    conn.commit()
    conn.execute("BEGIN IMMEDIATE")
    try:
        mine = flip_sync.local_flips(conn)
        gone_marks = _newly_deleted(other.get("deleted"), known, rows)
        count = Counter(flip_sync.row_signature(r) for r in mine)
        # Two equal trades here: unclear which one is meant, so keep both.
        gone_marks = {s for s in gone_marks if count[s] < (2 if remove else 1)}
        gone = [r for r in mine if flip_sync.row_signature(r) in gone_marks]
        if gone and before_removal is not None:
            before_removal(gone)
        for sig in (flip_sync.row_signature(r) for r in gone):
            conn.execute("DELETE FROM flips WHERE COALESCE(timeframe,'') != 'recipe' AND item_id=? AND ts=? AND qty=? "
                         "AND buy=? AND sell=?", tuple(int(p) for p in sig.split("|")))
        conn.executemany("INSERT OR IGNORE INTO flip_tombstones (sig) VALUES (?)", [(s,) for s in gone_marks])
        mine = [r for r in mine if flip_sync.row_signature(r) not in gone_marks]
        _send, add = flip_sync.plan(mine, rows, known | gone_marks)
        flip_sync._insert(conn, add)
        conn.execute("INSERT OR REPLACE INTO container_sync_token (id, token) VALUES (1, ?)", (token,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {"added": len(add), "removed": len(gone)}


# --------------------------------------------------------------------------------------------------
# The app's side
# --------------------------------------------------------------------------------------------------


def local_call(url: str, body: Optional[Dict[str, Any]] = None, key: str = "", timeout: float = 3.0) -> Tuple[int, Dict[str, Any]]:
    """(HTTP status, JSON answer) from a service on this PC; status 0 when nothing answers. Not through ``requests``: the
    app keeps those answers for five minutes, also of a service that has stopped since."""
    headers = {"Content-Type": "application/json", **({"X-API-Key": key} if key else {})}
    data = None if body is None else json.dumps(body).encode("utf-8")
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(urllib.request.Request(url, data=data, headers=headers), timeout=timeout) as resp:
            status, raw = resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, {}
    except (OSError, http.client.HTTPException):
        return 0, {}
    try:
        answer = json.loads(raw)
    except ValueError:
        answer = {}
    return status, answer if isinstance(answer, dict) else {}


def is_running(key: str) -> bool:
    """True when the engine on this PC is the one in this edition's container: only that one accepts the key here."""
    return local_call(remote_base.LOCAL_URL + ROUTE, key=key)[0] == 200


def unlock(api_key: str, timeout: float = 30.0) -> int:
    """Sign the container's website in with the user's key, like the app does with its own. Returns the HTTP status, 0
    when there was no answer."""
    return local_call(remote_base.LOCAL_HEAD_URL + "/auth/unlock", {"api_key": api_key, "auth_mode": "api_key"},
                      timeout=timeout)[0]


def sync_lists(**kwargs: Any) -> Dict[str, Any]:
    """Combine the lists with the container. The snapshot is not saved here: the caller does that with the returned
    ``account`` and ``base`` after it has put the lists in the app.

    In VPS mode the head only gives out the lists when a VPS key is connected in it, so it is put in Local mode for the
    moment of the sync."""
    chosen = remote_base.pull_from_head()
    try:
        return vps_list_sync.sync_lists(api_key="", base_url=remote_base.LOCAL_URL, direction="merge",
                                        save_snapshot=False, **kwargs)
    finally:
        after = remote_base.pull_from_head()
        if chosen and after and chosen[0] != after[0] == remote_base.MODE_LOCAL:
            remote_base.push_to_head(*chosen)


def sync_flips(conn: sqlite3.Connection, key: str, backup_folder: str, timeout: float = 30.0) -> Dict[str, Any]:
    """Combine the flips with the container. ``{"status": "ok", "added", "removed", "sent", "removed_there"}``."""
    status, body = local_call(remote_base.LOCAL_URL + ROUTE, flip_state(conn), key, timeout)
    if status != 200 or not isinstance(body.get("rows"), list) or not isinstance(body.get("deleted"), list):
        return {"status": "error", "detail": f"the container answered HTTP {status}" if status else "the container did not answer"}
    done = merge_flips(conn, body, token=str(body.get("token") or ""), remove=body.get("same") is True,
                       before_removal=lambda rows: _save_removed(backup_folder, rows))
    return {"status": "ok", **done, "sent": flip_sync._int(body.get("added")), "removed_there": flip_sync._int(body.get("removed"))}


def _save_removed(folder: str, rows: List[Row]) -> None:
    """Flips deleted on the container's website also leave the app; keep a copy of them in a file."""
    os.makedirs(folder, exist_ok=True)
    name = f"flips-removed-{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 1_000_000:06d}.json"
    with open(os.path.join(folder, name), "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False)


def flip_summary(result: Dict[str, Any]) -> str:
    if result.get("status") != "ok":
        return f"Flips: not synced: {result.get('detail', 'unknown error')}"
    parts = [f"{result[k]} {text}" for k, text in (
        ("added", "added to the app"), ("sent", "added to the container"), ("removed", "deleted in the app too"),
        ("removed_there", "deleted in the container too")) if result.get(k)]
    return "Flips: " + (", ".join(parts) if parts else "already in sync")
