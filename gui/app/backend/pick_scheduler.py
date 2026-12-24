"""Background loop for the pick evidence log (Phase 0, tasks/paper-engine-phase0-1-design.md).

Every ``interval`` seconds: log the top picks for each scenario, judge picks old enough to be decided, and write one
hash-chain anchor per UTC day. Off unless RYUREX_PICK_LOG=1. All data access comes in through callables, so the
loop is testable without the engine. Any error in one tick is logged and the loop carries on; nothing here may
break the API.
"""
from __future__ import annotations

import logging
import os
import sqlite3
import threading
import time
from typing import Any, Callable, Dict, List, Optional

try:
    import pick_evidence as pe
except ImportError:  # imported as a package
    from . import pick_evidence as pe

log = logging.getLogger("pick_scheduler")
TOP_N = 10
MIN_COVERAGE = 0.8  # share of expected 1-minute rows that must exist, else the pick is a data gap, not a result
MAX_JUDGE_PER_TICK = 2000


class PickScheduler:
    def __init__(
        self,
        db_path: str,
        stat_rows: Callable[[int], List[Dict[str, Any]]],
        market_rows: Callable[[], List[Dict[str, Any]]],
        build_picks: Callable[..., List[Dict[str, Any]]],
        interval: int = 900,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.db_path, self.stat_rows, self.market_rows, self.build_picks = db_path, stat_rows, market_rows, build_picks
        self.interval, self.clock = interval, clock
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def acquire_leader(self) -> bool:
        """Only one process may log: uvicorn runs several workers, and two writers would fork the hash chain.

        The first worker to take an exclusive lock on a file next to the DB is the leader for its whole life.
        """
        path = os.path.join(os.path.dirname(self.db_path) or ".", "pick_scheduler.lock")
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

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        pe.init_tables(conn)
        return conn

    def log_picks(self, conn: sqlite3.Connection, now: int) -> int:
        market = self.market_rows()
        if not market:
            log.warning("pick log skipped: no market rows")
            return 0
        written = 0
        stat_cache: Dict[int, List[Dict[str, Any]]] = {}
        for scenario in pe.SCENARIOS:
            cap_key, kind = scenario.rsplit("_", 1)
            capital = pe.SCENARIO_CAPITAL[cap_key]
            if capital not in stat_cache:
                stat_cache[capital] = self.stat_rows(capital) or []
            rows = [r for r in market if bool(r.get("members")) == (kind == "p2p")]
            picks = self.build_picks(stat_cache[capital], rows, capital=capital, limit=TOP_N)
            by_id = {r["id"]: r for r in rows}
            logged = []
            for p in picks:
                m = by_id.get(p["id"], {})
                inputs = {"pick": {k: p[k] for k in ("id", "name", "buy", "sell", "qty", "margin_net", "score", "regime", "trend")},
                          "market": {k: m.get(k) for k in ("buy", "sell", "vol24h", "limit", "updated", "stale", "thin")}}
                logged.append({"id": p["id"], "buy": p["buy"], "sell": p["sell"], "qty": p["qty"], "inputs": inputs})
            written += pe.append_picks(conn, now, scenario, logged)
        return written

    def judge_open(self, conn: sqlite3.Connection, now: int) -> int:
        horizon = pe.BUY_WINDOW_SEC + pe.SELL_WINDOW_SEC
        pending = conn.execute(
            "SELECT l.id, l.ts, l.item_id, l.buy, l.sell, l.qty, l.inputs_json FROM pick_log l "
            "LEFT JOIN pick_result r ON r.pick_id = l.id WHERE r.pick_id IS NULL AND l.ts > ? ORDER BY l.id LIMIT ?",
            (now - 3 * horizon, MAX_JUDGE_PER_TICK),
        ).fetchall()
        done = 0
        import json
        if not {"lowTime", "highTime"} <= {r[1] for r in conn.execute("PRAGMA table_info(price_history_1m)")}:
            log.warning("price_history_1m has no lowTime/highTime yet (collector not updated): judging skipped")
            return 0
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
            if res is not None:
                end = res["sell_fill_ts"] if res["buy_fill_ts"] else ts + pe.BUY_WINDOW_SEC
                expected = max(1, (int(end) - ts) // 60)
                if len({r["ts"] for r in rows if r["ts"] <= end}) < MIN_COVERAGE * expected:
                    res = {"status": "data_gap", "buy_fill_ts": None, "sell_fill_ts": None, "buy_price": None, "sell_price": None,
                           "qty": 0, "tax": 0, "profit": 0, "hold_sec": 0}
                pe.save_result(conn, pid, res, now)
                done += 1
        return done

    def tick(self, now: Optional[int] = None) -> Dict[str, Any]:
        now = int(now or self.clock())
        out: Dict[str, Any] = {"logged": 0, "judged": 0, "chain_bad_row": None}
        conn = self._connect()
        try:
            bad = None
            last = conn.execute("SELECT id FROM pick_log ORDER BY id DESC LIMIT 1").fetchone()
            if last:  # full verification is cheap at about 6 x 10 x 96 = 5,760 rows a day
                bad = pe.verify_chain(conn)
            out["chain_bad_row"] = bad
            if bad is not None:
                log.error("pick chain broken at row %s: writes stopped", bad)
                return out
            out["logged"] = self.log_picks(conn, now)
            out["judged"] = self.judge_open(conn, now)
            pe.write_anchor(conn, time.strftime("%Y-%m-%d", time.gmtime(now)), now)
        finally:
            conn.close()
        return out

    def _run(self) -> None:
        while not self._stop.wait(self.interval):
            try:
                self.tick()
            except Exception:  # never let a bad tick kill the loop
                log.exception("pick scheduler tick failed")

    def start(self) -> None:
        if self._thread is None and self.acquire_leader():
            self._thread = threading.Thread(target=self._run, name="pick-scheduler", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
