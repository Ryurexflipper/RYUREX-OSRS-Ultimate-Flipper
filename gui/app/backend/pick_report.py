"""Phase 1 of the paper engine: honest results from the Picks evidence log, and the "Proven flips" list.

Everything here reads ``pick_log`` and ``pick_result`` (written by ``pick_evidence``) and never writes to them.

Two views:

* ``slot_report``: replays the Picks through a fixed number of GE slots. A slot is busy from the moment a Pick is
  placed until its sell fills (or it times out, or the buy never fills). A Pick that arrives while every slot is
  busy, or while the same item is already held, is skipped. That removes the double counting you get from adding up
  every Pick as if it had its own slot. Result: profit per slot-hour, fill ratio, hold time, drawdown, t-stat.

* ``proven_flips``: per item, from realised after-tax results only. An item is "proven" when the lower confidence
  bound of its profit per trip is above zero over a minimum span of days. How many trips that takes depends on the
  item: a fast seller piles up trips and clears the bar quickly, a slow one needs fewer trips over a longer time.
  Items are ranked by profit per slot-hour, so a quick small flip can beat a slow big one.
"""
from __future__ import annotations

import math
import sqlite3
import statistics
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    from app.backend.pick_evidence import BUY_WINDOW_SEC
except ImportError:  # pragma: no cover
    from pick_evidence import BUY_WINDOW_SEC  # type: ignore

CONFIDENCE_Z = {0.80: 0.8416, 0.90: 1.2816, 0.95: 1.6449}
MIN_TRIPS = 5
MIN_SPAN_DAYS = 3.0
DEFAULT_CONFIDENCE = 0.90


def load_judged(conn: sqlite3.Connection, scenario: Optional[str] = None) -> List[Dict[str, Any]]:
    """Judged Picks, oldest first: one dict per pick with its result. Open Picks (no result yet) are left out."""
    sql = (
        "SELECT l.id, l.ts, l.scenario, l.rank, l.item_id, l.buy, l.sell, l.qty, "
        "r.status, r.buy_fill_ts, r.sell_fill_ts, r.qty, r.profit, r.hold_sec "
        "FROM pick_log l JOIN pick_result r ON r.pick_id = l.id "
    )
    args: Tuple[Any, ...] = ()
    if scenario:
        sql += "WHERE l.scenario = ? "
        args = (scenario,)
    sql += "ORDER BY l.ts, l.scenario, l.rank"
    cols = ("id", "ts", "scenario", "rank", "item_id", "buy", "sell", "qty_pick", "status", "buy_fill_ts", "sell_fill_ts", "qty", "profit", "hold_sec")
    return [dict(zip(cols, row)) for row in conn.execute(sql, args)]


def _busy_until(p: Dict[str, Any]) -> int:
    """When the slot frees up: sell fill (or timeout exit), or the end of the buy window for an unfilled buy."""
    if p["status"] == "no_fill" or not p.get("sell_fill_ts"):
        return int(p["ts"]) + BUY_WINDOW_SEC
    return int(p["sell_fill_ts"])


def _tstat(values: Sequence[float]) -> float:
    n = len(values)
    if n < 2:
        return 0.0
    sd = statistics.stdev(values)
    return statistics.fmean(values) / (sd / math.sqrt(n)) if sd > 0 else 0.0


def _max_drawdown(profits_in_time_order: Sequence[float]) -> int:
    peak = equity = worst = 0.0
    for x in profits_in_time_order:
        equity += x
        peak = max(peak, equity)
        worst = max(worst, peak - equity)
    return int(worst)


def slot_report(picks: Sequence[Dict[str, Any]], slots: int = 8) -> Dict[str, Any]:
    """Replay judged Picks through ``slots`` GE slots. Picks must be oldest first (as ``load_judged`` returns them)."""
    free_at = [0] * slots                  # when each slot becomes free
    held: Dict[int, int] = {}              # item id -> time its slot frees up
    taken: List[Dict[str, Any]] = []
    skipped_busy = skipped_held = 0
    for p in picks:
        ts = int(p["ts"])
        if held.get(p["item_id"], 0) > ts:
            skipped_held += 1
            continue
        k = min(range(slots), key=lambda i: free_at[i])
        if free_at[k] > ts:
            skipped_busy += 1
            continue
        end = _busy_until(p)
        free_at[k] = end
        held[p["item_id"]] = end
        taken.append({**p, "busy_from": ts, "busy_until": end})
    if not taken:
        return {"slots": slots, "placed": 0, "skippedBusy": skipped_busy, "skippedHeld": skipped_held}
    start = min(t["busy_from"] for t in taken)
    stop = max(t["busy_until"] for t in taken)
    slot_hours = slots * max(stop - start, 1) / 3600.0
    filled = [t for t in taken if t["status"] != "no_fill"]
    closed = [t for t in taken if t["status"] == "closed"]
    by_end = sorted(filled, key=lambda t: t["busy_until"])
    profits = [float(t["profit"] or 0) for t in filled]
    total = sum(profits)
    holds = [t["hold_sec"] for t in closed if t["hold_sec"]]
    return {
        "slots": slots,
        "placed": len(taken),
        "filled": len(filled),
        "closed": len(closed),
        "timeoutExit": sum(t["status"] == "timeout_exit" for t in taken),
        "noFill": sum(t["status"] == "no_fill" for t in taken),
        "fillRatio": round(len(filled) / len(taken), 4),
        "winRate": round(sum(x > 0 for x in profits) / len(profits), 4) if profits else 0.0,
        "profitGp": int(total),
        "profitPerSlotHourGp": int(total / slot_hours),
        "avgPerTripGp": int(total / len(profits)) if profits else 0,
        "tStat": round(_tstat(profits), 2),
        "maxDrawdownGp": _max_drawdown([float(t["profit"] or 0) for t in by_end]),
        "medianHoldSec": int(statistics.median(holds)) if holds else 0,
        "spanHours": round((stop - start) / 3600.0, 1),
        "skippedBusy": skipped_busy,
        "skippedHeld": skipped_held,
    }


def proven_flips(
    picks: Sequence[Dict[str, Any]],
    *,
    min_trips: int = MIN_TRIPS,
    min_span_days: float = MIN_SPAN_DAYS,
    confidence: float = DEFAULT_CONFIDENCE,
) -> List[Dict[str, Any]]:
    """Per item, from filled Picks only. Returns every item with its evidence and a ``proven`` flag, best first.

    ``lowerBoundPerTrip`` is mean minus z x standard error. An item is proven when that bound is above zero, it has at
    least ``min_trips`` filled trips, and the trips span at least ``min_span_days``. Unfilled Picks never count as
    trips, but ``fillRatio`` reports how often the item's buy actually filled.
    """
    z = CONFIDENCE_Z.get(confidence)
    if z is None:
        raise ValueError(f"confidence must be one of {sorted(CONFIDENCE_Z)}")
    by_item: Dict[int, List[Dict[str, Any]]] = {}
    for p in picks:
        by_item.setdefault(int(p["item_id"]), []).append(p)
    out: List[Dict[str, Any]] = []
    for item_id, ps in by_item.items():
        trips = [p for p in ps if p["status"] != "no_fill"]
        if not trips:
            continue
        profits = [float(p["profit"] or 0) for p in trips]
        n = len(profits)
        mean = statistics.fmean(profits)
        sd = statistics.stdev(profits) if n > 1 else 0.0
        se = sd / math.sqrt(n) if n > 1 else float("inf")
        lower = mean - z * se
        first = min(int(p["ts"]) for p in trips)
        last = max(_busy_until(p) for p in trips)
        span_days = (last - first) / 86400.0
        # slot time one trip takes: wait for the buy, then hold until the sell (or timeout)
        slot_sec = [max(_busy_until(p) - int(p["ts"]), 1) for p in trips]
        pnl_per_slot_hour = sum(profits) / (sum(slot_sec) / 3600.0)
        holds = sorted(p["hold_sec"] for p in trips if p["status"] == "closed" and p["hold_sec"])
        out.append({
            "itemId": item_id,
            "trips": n,
            "wins": sum(x > 0 for x in profits),
            "winRate": round(sum(x > 0 for x in profits) / n, 4),
            "timeoutExits": sum(p["status"] == "timeout_exit" for p in trips),
            "fillRatio": round(n / len(ps), 4),
            "meanPerTripGp": int(mean),
            "lowerBoundPerTrip": int(lower) if math.isfinite(lower) else None,
            "totalProfitGp": int(sum(profits)),
            "profitPerSlotHourGp": int(pnl_per_slot_hour),
            "spanDays": round(span_days, 2),
            "medianHoldSec": int(holds[len(holds) // 2]) if holds else 0,
            "proven": bool(n >= min_trips and span_days >= min_span_days and math.isfinite(lower) and lower > 0),
        })
    out.sort(key=lambda r: (r["proven"], r["profitPerSlotHourGp"]), reverse=True)
    return out


def rejudge(conn: sqlite3.Connection, picks: Sequence[Dict[str, Any]], now: int, *, strict: bool = True) -> List[Dict[str, Any]]:
    """Judge the same Picks again from the 1-minute prices, without touching the stored results.

    The stored ``pick_result`` rows use the live rule (a print exactly at our price counts as a fill). ``strict=True``
    asks for the price to trade through ours, the safer assumption when a queue sits at our price. Picks that are still
    open under the new rule are left out. Needs ``price_history_1m`` with ``lowTime`` and ``highTime``.
    """
    try:
        from app.backend import pick_evidence as pe
    except ImportError:  # pragma: no cover
        import pick_evidence as pe  # type: ignore
    horizon = pe.BUY_WINDOW_SEC + pe.SELL_WINDOW_SEC
    out: List[Dict[str, Any]] = []
    for p in picks:
        ts = int(p["ts"])
        rows = [dict(zip(("ts", "low", "high", "lowTime", "highTime"), r)) for r in conn.execute(
            "SELECT ts, low, high, lowTime, highTime FROM price_history_1m WHERE item_id=? AND ts>=? AND ts<=? ORDER BY ts",
            (p["item_id"], ts - 60, ts + horizon + 120))]
        res = pe.judge_pick({"ts": ts, "buy": p["buy"], "sell": p["sell"], "qty": p["qty_pick"]}, rows, now, strict=strict)
        if res is None:
            continue
        out.append({**p, "status": res["status"], "buy_fill_ts": res["buy_fill_ts"], "sell_fill_ts": res["sell_fill_ts"],
                    "qty": res["qty"], "profit": res["profit"], "hold_sec": res["hold_sec"]})
    return out


def spread_baseline(
    conn: sqlite3.Connection,
    pick_times: Sequence[int],
    now: int,
    *,
    per_time: int = 3,
    min_price: int = 1000,
    capital: int = 10_000_000,
    strict: bool = True,
) -> List[Dict[str, Any]]:
    """The dumb benchmark the Stat Engine has to beat.

    At each time a Pick was logged, take the ``per_time`` items with the widest after-tax gap between the lowest
    buy and highest sell of the last few minutes (no model, no volume filter beyond a price floor), and judge them
    with the same fill rule and windows as real Picks. Same output shape as ``load_judged`` so ``slot_report`` and
    ``proven_flips`` work on it unchanged. Needs ``price_history_1m`` with ``lowTime`` and ``highTime``.
    """
    try:
        from app.backend import pick_evidence as pe
        from app.backend.ge_tax import ge_tax
    except ImportError:  # pragma: no cover
        import pick_evidence as pe  # type: ignore
        from ge_tax import ge_tax  # type: ignore
    horizon = pe.BUY_WINDOW_SEC + pe.SELL_WINDOW_SEC
    out: List[Dict[str, Any]] = []
    for ts in sorted(set(int(t) for t in pick_times)):
        cand = conn.execute(
            "SELECT item_id, MIN(low), MAX(high) FROM price_history_1m WHERE ts BETWEEN ? AND ? AND low > ? AND high > 0 GROUP BY item_id",
            (ts - 300, ts, min_price),
        ).fetchall()
        ranked = sorted(
            ((hi - lo - ge_tax(hi), item, lo, hi) for item, lo, hi in cand if hi > lo),
            reverse=True,
        )[:per_time]
        for rank, (_net, item, lo, hi) in enumerate(ranked, 1):
            rows = [dict(zip(("ts", "low", "high", "lowTime", "highTime"), r)) for r in conn.execute(
                "SELECT ts, low, high, lowTime, highTime FROM price_history_1m WHERE item_id=? AND ts>=? AND ts<=? ORDER BY ts",
                (item, ts - 60, ts + horizon + 120))]
            qty = max(1, int(capital // max(1, lo)))  # buy as many as the capital allows, like the capital-capped Pick scenarios
            res = pe.judge_pick({"ts": ts, "buy": lo, "sell": hi, "qty": qty}, rows, now, strict=strict)
            if res is None:
                continue
            out.append({"id": 0, "ts": ts, "scenario": "spread_baseline", "rank": rank, "item_id": int(item), "buy": lo, "sell": hi,
                        "qty_pick": qty, "status": res["status"], "buy_fill_ts": res["buy_fill_ts"], "sell_fill_ts": res["sell_fill_ts"],
                        "qty": res["qty"], "profit": res["profit"], "hold_sec": res["hold_sec"]})
    return out
