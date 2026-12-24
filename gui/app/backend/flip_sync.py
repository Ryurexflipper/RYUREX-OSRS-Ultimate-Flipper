"""Combine the app's flips with the account's flips on the VPS. Nothing is ever deleted or replaced on either side.

The server stores a pushed flip under ``source_id`` and replaces whatever already has that number. The app used to send
its own row numbers, which start at 1 again in a new database, so other flips were overwritten. So this module first
reads the account's flips and sends only trades that are missing there, under a number made from the trade itself.

A trade is the same trade when item, time, quantity, buy and sell price are equal. Rules for special rows:
  * No sell price yet: skipped both ways. An open position changes or disappears when it is sold.
  * No time (ts 0): the item name is compared too, and equal rows count as one trade.
  * The RuneLite plugin also reports to the VPS itself, sometimes with a slightly different time. A plugin flip and an
    imported flip with the same item and quantity within 15 minutes are one trade (the server uses the same rule).

No GUI code. ``get_json`` and ``post_json`` are injectable, so it runs without a network in tests.
"""
from __future__ import annotations

import hashlib
import sqlite3
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

try:
    from app.backend import remote_base
    from app.backend.vps_list_sync import _default_get_json, _default_post_json
except ImportError:  # flat layout (the frozen app puts the backend folder on the path)
    import remote_base  # type: ignore
    from vps_list_sync import _default_get_json, _default_post_json  # type: ignore

COLUMNS = ("item_id", "name", "buy", "sell", "profit_unit", "qty", "est_profit", "roi_pct", "vol_buy", "vol_sell",
           "timeframe", "ts", "status", "notes")
READ_ROUTE = "/api/tracker"  # through the website: the public server blocks every /api/v1/local/ address
READ_LIMIT = 5000  # the most rows the server returns per game mode
PUSH_BATCH = 1000
IMPORTED = "import"  # rows the app reads again from the plugin's log on every sync
PULLED = "synced"  # an imported row that came from the VPS: the plugin import must not clear it
PLUGIN = "runelite"  # rows the plugin sent to the VPS itself
TWIN_SECONDS = 900
_ID_BASE = 1 << 52  # above every row number, below the plugin's own range, which starts at 2**53

Row = Dict[str, Any]


def _int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def signature(item_id: Any, ts: Any, qty: Any, buy: Any, sell: Any) -> str:
    return f"{item_id}|{ts}|{qty}|{buy}|{sell}"


def row_signature(row: Row) -> str:
    return signature(*(_int(row.get(k)) for k in ("item_id", "ts", "qty", "buy", "sell")))


def _identity(row: Row) -> str:
    sig = row_signature(row)
    return sig if _int(row.get("ts")) > 0 else f"{sig}|{str(row.get('name') or '').strip().lower()}"


def source_id(identity: str) -> int:
    digest = hashlib.sha256(identity.encode("utf-8")).digest()
    return _ID_BASE + int.from_bytes(digest[:8], "big") % _ID_BASE


def _finished(row: Row) -> bool:
    return _int(row.get("sell")) > 0 and _int(row.get("qty")) > 0


def _twin(a: Row, b: Row) -> bool:
    return (abs(_int(a.get("ts")) - _int(b.get("ts"))) <= TWIN_SECONDS
            and all(_int(a.get(k)) == _int(b.get(k)) for k in ("item_id", "qty"))
            and (a.get("status") or "open") == (b.get("status") or "open"))


def pair_twins(imported: Iterable[Row], plugin: Iterable[Row]) -> Tuple[Set[int], Set[int]]:
    """Positions in both lists that are the same trade with a slightly different time. Each row pairs at most once."""
    free: Dict[Tuple[int, int], List[Tuple[int, Row]]] = {}
    for i, row in enumerate(imported):
        free.setdefault((_int(row.get("item_id")), _int(row.get("qty"))), []).append((i, row))
    left, right = set(), set()
    for j, row in enumerate(plugin):
        options = [(i, r) for i, r in free.get((_int(row.get("item_id")), _int(row.get("qty"))), [])
                   if i not in left and _twin(r, row)]
        if options:
            left.add(min(options, key=lambda o: abs(_int(o[1].get("ts")) - _int(row.get("ts"))))[0])
            right.add(j)
    return left, right


def _new_imports(rows: Iterable[Row], stored: Iterable[Row]) -> List[int]:
    """Positions of the plugin-log rows that are not among the ``stored`` rows."""
    rows, stored = list(rows), list(stored)
    known = {row_signature(r) for r in stored}
    fresh = [(i, r) for i, r in enumerate(rows) if row_signature(r) not in known]
    sigs = {row_signature(r) for r in rows}
    twins, _ = pair_twins([r for _, r in fresh],
                          [r for r in stored if r.get("timeframe") == PLUGIN and row_signature(r) not in sigs])
    return [i for n, (i, _r) in enumerate(fresh) if n not in twins]


def ensure_tombstones(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS flip_tombstones (sig TEXT PRIMARY KEY)")


def remember_deleted(conn: sqlite3.Connection, where: str = "1=1", params: Tuple[Any, ...] = ()) -> None:
    """Remember the flips that are about to be deleted, so no import and no VPS sync brings them back."""
    ensure_tombstones(conn)
    rows = conn.execute(f"SELECT item_id, ts, qty, buy, sell FROM flips WHERE COALESCE(timeframe,'') != 'recipe' AND ({where})",
                        params).fetchall()
    conn.executemany("INSERT OR IGNORE INTO flip_tombstones (sig) VALUES (?)", [(signature(*map(_int, r)),) for r in rows])


def _tombstones(conn: sqlite3.Connection) -> Set[str]:
    ensure_tombstones(conn)
    return {r[0] for r in conn.execute("SELECT sig FROM flip_tombstones")}


def _deleted_rows(deleted: Iterable[str]) -> List[Row]:
    return [dict(zip(("item_id", "ts", "qty", "buy", "sell"), sig.split("|")), status="closed", timeframe=PLUGIN) for sig in deleted]


def rows_to_import(conn: sqlite3.Connection, rows: List[Tuple[Any, ...]]) -> List[Tuple[Any, ...]]:
    """The plugin-log rows (in ``COLUMNS`` order) to store: not the deleted ones, nor trades that came from the VPS already."""
    stored = [r for r in local_flips(conn) if r.get("timeframe") != IMPORTED] + _deleted_rows(_tombstones(conn))
    return [rows[i] for i in _new_imports([dict(zip(COLUMNS, r)) for r in rows], stored)]


def local_flips(conn: sqlite3.Connection) -> List[Row]:
    rows = conn.execute(f"SELECT {', '.join(COLUMNS)} FROM flips WHERE COALESCE(timeframe,'') != 'recipe' ORDER BY id").fetchall()
    return [dict(zip(COLUMNS, r)) for r in rows]


def _error(detail: Any, code: int = 0) -> Dict[str, Any]:
    return {"status": "error", "detail": str(detail), "http_status": code}


def read_remote(*, base_url: str, api_key: str, get_json: Optional[Callable[..., Any]] = None) -> Dict[str, Any]:
    """The account's flips of both game modes. ``full`` means there may be more than the server returned."""
    base, get_json = remote_base.normalize_url(base_url), get_json or _default_get_json
    if remote_base.is_local_url(base):
        return _error("flips are only synced with a VPS")
    if not base.lower().startswith("https://") or not api_key:
        return _error("the server needs an https:// address and an API key")
    headers = {"Authorization": f"Bearer {api_key}", "X-API-Key": api_key}
    rows: List[Row] = []
    full = False
    for world in ("main", "hc"):
        query = f"?status=all&limit={READ_LIMIT}&world={world}"
        code, body = get_json(f"{base}{READ_ROUTE}{query}", headers)
        if code == 404:  # a custom server that is only the engine, without the website
            code, body = get_json(f"{base}/api/v1/local/flip-tracker{query}", headers)
        body = body if isinstance(body, dict) else {}
        if code != 200:
            return _error(body.get("detail") or f"could not read the flips on the server (HTTP {code})", code)
        if not body.get("authenticated") or not isinstance(body.get("rows"), list):
            return _error("the server did not return your account's flips", code)
        part = [r for r in body["rows"] if isinstance(r, dict)]
        # The server leaves out an imported row when a plugin row shows the same trade. Those still count to its limit.
        full = full or len(part) + len([r for r in part if r.get("timeframe") != IMPORTED]) >= READ_LIMIT
        rows += part
    return {"status": "ok", "rows": rows, "full": full}


def _unique(rows: Iterable[Row]) -> List[Row]:
    out: Dict[str, Row] = {}
    for row in rows:
        out.setdefault(_identity(row), row)
    return list(out.values())


def plan(local: List[Row], remote: List[Row], deleted: Set[str]) -> Tuple[List[Row], List[Row]]:
    """(flips to send, flips to add to the app)."""
    in_app, on_vps = {_identity(r) for r in local}, {_identity(r) for r in remote}
    send = _unique(r for r in local if _finished(r) and _identity(r) not in on_vps)
    add = _unique(r for r in remote if _finished(r) and r.get("timeframe") != "recipe"
                  and _identity(r) not in in_app and row_signature(r) not in deleted)
    imports = [r for r in local if r.get("timeframe") == IMPORTED and _identity(r) not in on_vps]
    plugin = [r for r in remote if r.get("timeframe") == PLUGIN]
    on_vps_sigs = {row_signature(r) for r in remote}
    gone = _deleted_rows(s for s in deleted if s not in on_vps_sigs)
    candidates = [r for r in add if r.get("timeframe") == PLUGIN]
    _, known = pair_twins(imports + gone, candidates)
    twins = {id(candidates[n]) for n in known}
    by_item: Dict[int, List[Row]] = {}
    for r in plugin:
        by_item.setdefault(_int(r.get("item_id")), []).append(r)
    send = [r for r in send if r.get("timeframe") not in (IMPORTED, PULLED)
            or not any(_twin(r, p) for p in by_item.get(_int(r.get("item_id")), []))]
    return send, [r for r in add if id(r) not in twins]


def _payload(rows: List[Row], used_ids: Set[int]) -> Dict[str, Any]:
    out = []
    for row in rows:
        number = source_id(_identity(row))
        while number in used_ids:
            number = _ID_BASE + (number + 1) % _ID_BASE
        used_ids.add(number)
        sent = {k: row.get(k) for k in COLUMNS}
        sent.update(source_id=number, ts=_int(row.get("ts")), timeframe=IMPORTED if row.get("timeframe") == PULLED else row.get("timeframe"))
        out.append(sent)
    return {"rows": out, "columns": list(COLUMNS)}


def _insert(conn: sqlite3.Connection, rows: List[Row]) -> None:
    values = []
    for row in rows:
        clean = {**row, "name": str(row.get("name") or ""), "notes": str(row.get("notes") or ""),
                 "status": "closed" if str(row.get("status") or "") == "closed" else "open",
                 "timeframe": PULLED if row.get("timeframe") in (IMPORTED, "", None) else str(row["timeframe"])}
        for key in ("item_id", "buy", "sell", "profit_unit", "qty", "est_profit", "vol_buy", "vol_sell", "ts"):
            clean[key] = _int(row.get(key))
        values.append(tuple(clean.get(k) for k in COLUMNS))
    conn.executemany(f"INSERT INTO flips ({', '.join(COLUMNS)}) VALUES ({', '.join('?' * len(COLUMNS))})", values)


def sync_flips(conn: sqlite3.Connection, *, base_url: str, api_key: str, get_json: Optional[Callable[..., Any]] = None,
               post_json: Optional[Callable[..., Any]] = None, pull: bool = True) -> Dict[str, Any]:
    """Send the trades the VPS misses and (``pull``) add the trades the app misses. Running it again changes nothing.
    ``{"status": "ok", "sent", "added", "total", "full"}`` or ``{"status": "error", "detail", "http_status"}``."""
    remote = read_remote(base_url=base_url, api_key=api_key, get_json=get_json)
    if remote["status"] != "ok":
        return remote
    deleted = _tombstones(conn)
    conn.commit()
    local = local_flips(conn)
    send, add = plan(local, remote["rows"], deleted)
    if pull and add:
        _insert(conn, add)
        conn.commit()
    result = {"status": "ok", "sent": 0, "added": len(add) if pull else 0, "total": len(local), "full": remote["full"],
              "not_sent": len(send) if remote["full"] else 0}
    if remote["full"]:
        return result
    used = {_int(r.get("source_id")) for r in remote["rows"]}
    url = f"{remote_base.normalize_url(base_url)}/api/v1/sync/flips/push"
    headers = {"Authorization": f"Bearer {api_key}", "X-API-Key": api_key}
    for start in range(0, len(send), PUSH_BATCH):
        batch = send[start:start + PUSH_BATCH]
        code, body = (post_json or _default_post_json)(url, _payload(batch, used), headers)
        if code != 200:
            error = _error((body or {}).get("detail") or f"the server did not accept the flips (HTTP {code})", code)
            return {**result, **error}
        result["sent"] += len(batch)
    return result


def summary(result: Dict[str, Any], target: str = "the VPS") -> str:
    done = [f"{n} {text}" for n, text in ((result.get("added", 0), "added to the app"), (result.get("sent", 0), f"added to {target}")) if n]
    if result.get("status") != "ok":
        done.append(f"not finished: {result.get('detail', 'unknown error')}")
    elif result.get("full"):
        done.append(f"nothing sent: {target} may hold more than {READ_LIMIT:,} flips, so the app cannot check which are missing "
                    f"({result.get('not_sent', 0)} waiting)")
    return "Flips: " + (", ".join(done) if done else "already in sync")
