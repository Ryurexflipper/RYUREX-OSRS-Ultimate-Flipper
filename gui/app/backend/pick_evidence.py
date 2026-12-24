"""Tamper-evident log of Picks plus a strict judge that decides, later, whether each Pick would have made money.

Phase 0 of tasks/paper-engine-phase0-1-design.md. Pure functions and SQLite only; nothing here calls the network
and nothing is wired into the engine yet.

Rules that must not be broken:
  * pick_log and pick_result are insert-only. No UPDATE or DELETE on them anywhere (a test greps for it).
  * A Pick is judged only from 1-minute rows that carry lowTime/highTime. Rows without them are not evidence.
  * Profit is after GE tax. A buy fills only on a trade strictly after the Pick was logged.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

try:
    from ge_tax import ge_tax
except ImportError:  # imported as a package
    from .ge_tax import ge_tax

GENESIS = "0" * 64
BUY_WINDOW_SEC = 4 * 3600
SELL_WINDOW_SEC = 8 * 3600
VOLUME_SHARE_CAP = 0.10  # never assume more than 10% of the hourly volume traded

# P2P only: the Stat Engine scores members items only (checked 2026-12-18: 60 of 60 rows members), so F2P scenarios
# would always be empty. Add "f2p" here once the Stat Engine can score free-to-play items.
SCENARIOS = tuple(f"{cap}_{kind}" for cap in ("cap_10m", "cap_100m", "cap_1b") for kind in ("p2p",))
SCENARIO_CAPITAL = {"cap_10m": 10_000_000, "cap_100m": 100_000_000, "cap_1b": 1_000_000_000}


def init_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS pick_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts INTEGER NOT NULL,
            scenario TEXT NOT NULL,
            rank INTEGER NOT NULL,
            item_id INTEGER NOT NULL,
            buy INTEGER NOT NULL,
            sell INTEGER NOT NULL,
            qty INTEGER NOT NULL,
            inputs_json TEXT NOT NULL,
            prev_hash TEXT NOT NULL,
            row_hash TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_pick_log_ts ON pick_log(ts);
        CREATE TABLE IF NOT EXISTS pick_result (
            pick_id INTEGER PRIMARY KEY,
            status TEXT NOT NULL,
            buy_fill_ts INTEGER,
            sell_fill_ts INTEGER,
            buy_price INTEGER,
            sell_price INTEGER,
            qty INTEGER,
            tax INTEGER,
            profit INTEGER,
            hold_sec INTEGER,
            judged_ts INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS pick_log_anchor (
            day TEXT PRIMARY KEY,
            last_id INTEGER NOT NULL,
            row_hash TEXT NOT NULL,
            written_ts INTEGER NOT NULL
        );
        """
    )


def _canonical(row: Mapping[str, Any]) -> str:
    return json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def compute_hash(prev_hash: str, row: Mapping[str, Any]) -> str:
    return hashlib.sha256((prev_hash + _canonical(row)).encode("utf-8")).hexdigest()


def _hashed_fields(ts: int, scenario: str, rank: int, item_id: int, buy: int, sell: int, qty: int, inputs_json: str) -> Dict[str, Any]:
    return {"ts": ts, "scenario": scenario, "rank": rank, "item_id": item_id, "buy": buy, "sell": sell, "qty": qty, "inputs": inputs_json}


def last_hash(conn: sqlite3.Connection) -> str:
    row = conn.execute("SELECT row_hash FROM pick_log ORDER BY id DESC LIMIT 1").fetchone()
    return row[0] if row else GENESIS


def append_picks(conn: sqlite3.Connection, ts: int, scenario: str, picks: Sequence[Mapping[str, Any]]) -> int:
    """Append one batch of picks to the chain. Returns rows written. Each pick needs id, buy, sell, qty."""
    prev = last_hash(conn)
    n = 0
    for rank, p in enumerate(picks, start=1):
        inputs_json = _canonical(p.get("inputs", p))
        fields = _hashed_fields(ts, scenario, rank, int(p["id"]), int(p["buy"]), int(p["sell"]), int(p["qty"]), inputs_json)
        h = compute_hash(prev, fields)
        conn.execute(
            "INSERT INTO pick_log (ts, scenario, rank, item_id, buy, sell, qty, inputs_json, prev_hash, row_hash) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (ts, scenario, rank, fields["item_id"], fields["buy"], fields["sell"], fields["qty"], inputs_json, prev, h),
        )
        prev = h
        n += 1
    conn.commit()
    return n


def verify_chain(conn: sqlite3.Connection) -> Optional[int]:
    """Return None if the whole chain verifies, else the id of the first bad row."""
    prev = GENESIS
    for rid, ts, sc, rank, iid, buy, sell, qty, inputs_json, prev_hash, row_hash in conn.execute(
        "SELECT id, ts, scenario, rank, item_id, buy, sell, qty, inputs_json, prev_hash, row_hash FROM pick_log ORDER BY id"
    ):
        if prev_hash != prev or compute_hash(prev, _hashed_fields(ts, sc, rank, iid, buy, sell, qty, inputs_json)) != row_hash:
            return rid
        prev = row_hash
    return None


def write_anchor(conn: sqlite3.Connection, day: str, now: Optional[int] = None) -> Optional[str]:
    """Record the current chain head for ``day`` (YYYY-MM-DD). One anchor per day, never replaced."""
    row = conn.execute("SELECT id, row_hash FROM pick_log ORDER BY id DESC LIMIT 1").fetchone()
    if not row:
        return None
    conn.execute("INSERT OR IGNORE INTO pick_log_anchor (day, last_id, row_hash, written_ts) VALUES (?,?,?,?)",
                 (day, row[0], row[1], int(now or time.time())))
    conn.commit()
    return row[1]


# ---------------------------------------------------------------------------------------------------------
# Judge
# ---------------------------------------------------------------------------------------------------------

def _num(v: Any) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def judge_pick(
    pick: Mapping[str, Any],
    rows: Iterable[Mapping[str, Any]],
    now: int,
    *,
    hourly_volume: int = 0,
    buy_limit: int = 0,
    name: Optional[str] = None,
    buy_window: int = BUY_WINDOW_SEC,
    sell_window: int = SELL_WINDOW_SEC,
    strict: bool = False,
) -> Optional[Dict[str, Any]]:
    """Decide one Pick from 1-minute rows (ts, low, high, lowTime, highTime), oldest first.

    Returns None while the Pick is still open, else a result dict (status no_fill, closed or timeout_exit).
    A buy fills at the first row with low <= buy and lowTime strictly after the Pick, inside the buy window.
    A sell fills at the first later row with high >= sell and highTime strictly after the buy fill.
    No sell inside the sell window: exit at the lowest-risk price seen, the row's low at the deadline.

    strict is the conservative fill rule: the price must trade THROUGH our price (low below the buy, high above the
    sell), because a print exactly at our price may have filled ahead of us in the queue. The default (False) is the
    rule the live log has used since the start, so recorded results stay comparable.
    """
    t0, buy, sell, qty = _num(pick["ts"]), _num(pick["buy"]), _num(pick["sell"]), _num(pick["qty"])
    if buy_limit > 0:
        qty = min(qty, buy_limit)
    if hourly_volume > 0:
        qty = min(qty, max(1, int(hourly_volume * VOLUME_SHARE_CAP * buy_window / 3600)))
    ordered: List[Mapping[str, Any]] = sorted(rows, key=lambda r: _num(r.get("ts")))
    usable = [r for r in ordered if _num(r.get("lowTime")) > 0 and _num(r.get("highTime")) > 0]

    buy_ts = None
    for r in usable:
        lt = _num(r["lowTime"])
        if lt > t0 + buy_window:
            break
        if 0 < _num(r["low"]) and (_num(r["low"]) < buy if strict else _num(r["low"]) <= buy) and lt > t0:
            buy_ts = lt
            break
    if buy_ts is None:
        if now >= t0 + buy_window:
            return {"status": "no_fill", "buy_fill_ts": None, "sell_fill_ts": None, "buy_price": None, "sell_price": None,
                    "qty": qty, "tax": 0, "profit": 0, "hold_sec": 0}
        return None

    deadline = buy_ts + sell_window
    last_low = None
    for r in usable:
        if _num(r["ts"]) < buy_ts - 60:
            continue
        ht = _num(r["highTime"])
        if ht > deadline:
            break
        if (_num(r["high"]) > sell if strict else _num(r["high"]) >= sell) and ht > buy_ts:
            tax = ge_tax(sell, name) * qty
            return {"status": "closed", "buy_fill_ts": buy_ts, "sell_fill_ts": ht, "buy_price": buy, "sell_price": sell,
                    "qty": qty, "tax": tax, "profit": (sell - buy) * qty - tax, "hold_sec": ht - buy_ts}
        if _num(r["low"]) > 0 and _num(r["ts"]) <= deadline:
            last_low = _num(r["low"])
    if now < deadline:
        return None
    exit_price = last_low or buy
    tax = ge_tax(exit_price, name) * qty
    return {"status": "timeout_exit", "buy_fill_ts": buy_ts, "sell_fill_ts": deadline, "buy_price": buy, "sell_price": exit_price,
            "qty": qty, "tax": tax, "profit": (exit_price - buy) * qty - tax, "hold_sec": sell_window}


def save_result(conn: sqlite3.Connection, pick_id: int, res: Mapping[str, Any], now: int) -> None:
    """Insert a result. A second call for the same pick is ignored: results are never rewritten."""
    conn.execute(
        "INSERT OR IGNORE INTO pick_result (pick_id, status, buy_fill_ts, sell_fill_ts, buy_price, sell_price, qty, tax, profit, hold_sec, judged_ts)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (pick_id, res["status"], res["buy_fill_ts"], res["sell_fill_ts"], res["buy_price"], res["sell_price"], res["qty"],
         res["tax"], res["profit"], res["hold_sec"], now),
    )
    conn.commit()
