"""Phase 1 paper engine: honest paper results from the pick evidence log (tasks/paper-engine-phase0-1-design.md s5).

What it does, every ``interval`` seconds, in one background thread inside the engine:
  1. Logs a plain spread-ranking baseline for each scenario (same filters, qty and universe as the Stat Engine picks)
     into its own insert-only tables, and judges those with the same Phase 0 fill rule (pick_evidence.judge_pick).
  2. Replays both pick streams through a slot model: 8 slots per P2P scenario. A slot holds a pick until its
     pick_result closes it, then takes the next unseen pick logged after it freed up. One item per scenario at a time.
  3. Computes metrics only from the pick_result rows of the picks that got a slot (paper_metrics.compute_pick_metrics)
     and stores one report row per tick. Under 300 round trips a scenario reports counts only.

Memory: picks are streamed from SQLite with a cursor; RAM holds the slots and the taken results of one scenario at a
time (a few thousand small dicts over four weeks), far under the 150 MB budget. Off unless RYUREX_PAPER_PHASE1=1.
Tables written here: baseline_pick, baseline_result, paper_phase1_report. pick_log/pick_result are only read.
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

try:
    import pick_evidence as pe
    import paper_metrics as pm
except ImportError:  # imported as a package
    from . import pick_evidence as pe
    from . import paper_metrics as pm

log = logging.getLogger("paper_phase1")
SLOTS_P2P = 8
TOP_N = 10
MIN_COVERAGE = 0.8
MAX_JUDGE_PER_TICK = 2000
STRATEGIES = ("stat", "baseline")
_SLOT_FREE_STATUSES = ("no_fill", "data_gap")


def init_tables(conn: sqlite3.Connection) -> None:
    pe.init_tables(conn)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS baseline_pick (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts INTEGER NOT NULL, scenario TEXT NOT NULL, rank INTEGER NOT NULL, item_id INTEGER NOT NULL,
            buy INTEGER NOT NULL, sell INTEGER NOT NULL, qty INTEGER NOT NULL, inputs_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_baseline_pick_sc_ts ON baseline_pick(scenario, ts);
        CREATE TABLE IF NOT EXISTS baseline_result (
            pick_id INTEGER PRIMARY KEY, status TEXT NOT NULL, buy_fill_ts INTEGER, sell_fill_ts INTEGER,
            buy_price INTEGER, sell_price INTEGER, qty INTEGER, tax INTEGER, profit INTEGER, hold_sec INTEGER,
            judged_ts INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS paper_phase1_report (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL, report_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_pick_log_sc_ts ON pick_log(scenario, ts);
        """
    )


# ---------------------------------------------------------------------------------------------------------
# Baseline: rank by after-tax margin times min(volume, limit), same filters and qty rule as build_picks
# ---------------------------------------------------------------------------------------------------------

def build_baseline(market: Iterable[Dict[str, Any]], *, capital: int, limit: int = TOP_N) -> List[Dict[str, Any]]:
    out = []
    for m in market:
        buy, vol, lim = int(m.get("buy") or 0), int(m.get("vol24h") or 0), int(m.get("limit") or 0)
        margin, roi = int(m.get("margin_net") or 0), float(m.get("roi_net") or 0)
        if buy < 100 or buy > capital or margin <= 0 or roi > 60 or vol < 500:
            continue
        qty = min(capital // buy, lim or capital // buy, max(1, vol // 6))
        if qty <= 0:
            continue
        out.append({"id": int(m["id"]), "buy": buy, "sell": int(m.get("sell") or 0), "qty": int(qty),
                    "score": margin * min(vol // 6, lim or vol // 6), "vol24h": vol, "limit": lim})
    out.sort(key=lambda p: p["score"], reverse=True)
    return out[:limit]


def log_baseline(conn: sqlite3.Connection, now: int, market: List[Dict[str, Any]]) -> int:
    n = 0
    for scenario in pe.SCENARIOS:
        cap_key, kind = scenario.rsplit("_", 1)
        rows = [r for r in market if bool(r.get("members")) == (kind == "p2p")]
        for rank, p in enumerate(build_baseline(rows, capital=pe.SCENARIO_CAPITAL[cap_key]), start=1):
            inputs = json.dumps({"market": {"vol24h": p["vol24h"], "limit": p["limit"]}, "score": p["score"]}, sort_keys=True)
            conn.execute("INSERT INTO baseline_pick (ts, scenario, rank, item_id, buy, sell, qty, inputs_json) VALUES (?,?,?,?,?,?,?,?)",
                         (now, scenario, rank, p["id"], p["buy"], p["sell"], p["qty"], inputs))
            n += 1
    conn.commit()
    return n


def judge_baseline(conn: sqlite3.Connection, now: int) -> int:
    """Same judge and data-gap rule as PickScheduler.judge_open, on the baseline tables."""
    if not {"lowTime", "highTime"} <= {r[1] for r in conn.execute("PRAGMA table_info(price_history_1m)")}:
        return 0
    horizon = pe.BUY_WINDOW_SEC + pe.SELL_WINDOW_SEC
    pending = conn.execute(
        "SELECT l.id, l.ts, l.item_id, l.buy, l.sell, l.qty, l.inputs_json FROM baseline_pick l "
        "LEFT JOIN baseline_result r ON r.pick_id = l.id WHERE r.pick_id IS NULL AND l.ts > ? ORDER BY l.id LIMIT ?",
        (now - 3 * horizon, MAX_JUDGE_PER_TICK)).fetchall()
    done = 0
    for pid, ts, item_id, buy, sell, qty, inputs_json in pending:
        rows = [dict(zip(("ts", "low", "high", "lowTime", "highTime"), r)) for r in conn.execute(
            "SELECT ts, low, high, lowTime, highTime FROM price_history_1m WHERE item_id=? AND ts>=? AND ts<=? ORDER BY ts",
            (item_id, ts - 60, ts + horizon + 120))]
        try:
            market = json.loads(inputs_json).get("market", {})
        except ValueError:
            market = {}
        res = pe.judge_pick({"ts": ts, "buy": buy, "sell": sell, "qty": qty}, rows, now,
                            hourly_volume=int((market.get("vol24h") or 0) // 24), buy_limit=int(market.get("limit") or 0))
        if res is None:
            continue
        end = res["sell_fill_ts"] if res["buy_fill_ts"] else ts + pe.BUY_WINDOW_SEC
        if len({r["ts"] for r in rows if r["ts"] <= end}) < MIN_COVERAGE * max(1, (int(end) - ts) // 60):
            res = {"status": "data_gap", "buy_fill_ts": None, "sell_fill_ts": None, "buy_price": None, "sell_price": None,
                   "qty": 0, "tax": 0, "profit": 0, "hold_sec": 0}
        conn.execute(
            "INSERT OR IGNORE INTO baseline_result (pick_id, status, buy_fill_ts, sell_fill_ts, buy_price, sell_price, qty, tax, profit, hold_sec, judged_ts)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (pid, res["status"], res["buy_fill_ts"], res["sell_fill_ts"], res["buy_price"], res["sell_price"], res["qty"],
             res["tax"], res["profit"], res["hold_sec"], now))
        done += 1
    conn.commit()
    return done


# ---------------------------------------------------------------------------------------------------------
# Slot model
# ---------------------------------------------------------------------------------------------------------

_RESULT_COLS = ("status", "buy_fill_ts", "sell_fill_ts", "profit", "hold_sec")


def _slot_end(ts: int, res: Dict[str, Any]) -> int:
    if res["status"] in _SLOT_FREE_STATUSES or not res.get("sell_fill_ts"):
        return ts + pe.BUY_WINDOW_SEC
    return int(res["sell_fill_ts"])


def simulate_slots(stream: Iterable[Tuple[Any, ...]], slots: int) -> Dict[str, Any]:
    """Replay picks (id, ts, item_id, status, buy_fill_ts, sell_fill_ts, profit, hold_sec), ordered by ts then rank.

    status None means the pick is not judged yet. A free slot takes the next pick whose item is not already held.
    The replay stops at the first taken pick that is still open, because the slot's release time is unknown.
    Returns the taken results, the elapsed seconds the slots were in play and the open count.
    """
    held: List[Tuple[int, int]] = []  # (end_ts, item_id)
    taken: List[Dict[str, Any]] = []
    first_ts: Optional[int] = None
    last_end = 0
    for row in stream:
        pid, ts, item_id = int(row[0]), int(row[1]), int(row[2])
        held = [h for h in held if h[0] > ts]
        if len(held) >= slots or any(h[1] == item_id for h in held):
            continue
        if row[3] is None:
            return {"taken": taken, "elapsed_sec": max(0, max(last_end, ts) - (first_ts or ts)), "open": 1}
        res = dict(zip(_RESULT_COLS, row[3:8]))
        end = _slot_end(ts, res)
        held.append((end, item_id))
        taken.append(res)
        first_ts = ts if first_ts is None else first_ts
        last_end = max(last_end, end)
    return {"taken": taken, "elapsed_sec": max(0, last_end - (first_ts or 0)) if first_ts is not None else 0, "open": 0}


def _stream(conn: sqlite3.Connection, strategy: str, scenario: str):
    log_t, res_t = ("pick_log", "pick_result") if strategy == "stat" else ("baseline_pick", "baseline_result")
    cur = conn.execute(
        f"SELECT l.id, l.ts, l.item_id, r.status, r.buy_fill_ts, r.sell_fill_ts, r.profit, r.hold_sec FROM {log_t} l "
        f"LEFT JOIN {res_t} r ON r.pick_id = l.id WHERE l.scenario = ? ORDER BY l.ts, l.rank", (scenario,))
    while True:
        batch = cur.fetchmany(500)
        if not batch:
            return
        yield from batch


def build_report(conn: sqlite3.Connection, now: int, slots: int = SLOTS_P2P) -> Dict[str, Any]:
    scenarios: Dict[str, Any] = {}
    for scenario in pe.SCENARIOS:
        entry: Dict[str, Any] = {"slots": slots}
        for strategy in STRATEGIES:
            sim = simulate_slots(_stream(conn, strategy, scenario), slots)
            m = pm.compute_pick_metrics(sim["taken"], slots=slots, elapsed_sec=sim["elapsed_sec"])
            m["elapsed_sec"] = sim["elapsed_sec"]
            entry[strategy] = m
        s, b = entry["stat"], entry["baseline"]
        entry["edge_vs_baseline"] = (s["profit_per_slot_hour"] - b["profit_per_slot_hour"]
                                     if s["gate"] == "pass" and b["gate"] == "pass"
                                     and s["profit_per_slot_hour"] is not None and b["profit_per_slot_hour"] is not None else None)
        scenarios[scenario] = entry
    return {"ts": now, "min_trips": pm.PHASE1_MIN_TRIPS, "buy_window_sec": pe.BUY_WINDOW_SEC,
            "sell_window_sec": pe.SELL_WINDOW_SEC, "scenarios": scenarios}


def latest_report(db_path: str) -> Optional[Dict[str, Any]]:
    """Newest stored report, for a read-only API endpoint. Works from any worker."""
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5.0)
    except sqlite3.Error:
        return None
    try:
        row = conn.execute("SELECT report_json FROM paper_phase1_report ORDER BY id DESC LIMIT 1").fetchone()
        return json.loads(row[0]) if row else None
    except sqlite3.Error:
        return None
    finally:
        conn.close()


class PaperPhase1:
    def __init__(self, db_path: str, market_rows: Callable[[], List[Dict[str, Any]]], interval: int = 900,
                 clock: Callable[[], float] = time.time) -> None:
        self.db_path, self.market_rows, self.interval, self.clock = db_path, market_rows, interval, clock
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def acquire_leader(self) -> bool:
        path = os.path.join(os.path.dirname(self.db_path) or ".", "paper_phase1.lock")
        fh = open(path, "a+b")
        try:
            try:
                import fcntl
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except ImportError:  # Windows: byte-range lock on the first byte, held while the handle stays open
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            fh.close()
            return False
        self._lock_fh = fh  # keep open for the process lifetime; closing releases the lock
        return True

    def tick(self, now: Optional[int] = None) -> Dict[str, Any]:
        now = int(now or self.clock())
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        try:
            init_tables(conn)
            market = self.market_rows() or []
            logged = log_baseline(conn, now, market) if market else 0
            judged = judge_baseline(conn, now)
            report = build_report(conn, now)
            conn.execute("INSERT INTO paper_phase1_report (ts, report_json) VALUES (?, ?)", (now, json.dumps(report)))
            conn.commit()
        finally:
            conn.close()
        return {"logged": logged, "judged": judged, "report": report}

    def _run(self) -> None:
        while not self._stop.wait(self.interval):
            try:
                self.tick()
            except Exception:
                log.exception("paper phase1 tick failed")

    def start(self) -> None:
        if self._thread is None and self.acquire_leader():
            self._thread = threading.Thread(target=self._run, name="paper-phase1", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
