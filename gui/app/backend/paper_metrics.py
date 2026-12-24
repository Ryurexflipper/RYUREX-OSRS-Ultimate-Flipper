"""Honest summary statistics for simulated GE flips.

Python twin of ``web/src/lib/paperTraderMetrics.ts``; keep both in step.

- Trades closed as ``buy_unfilled`` never held a position: they count toward
  slot-hours and the exit mix, but not toward profit statistics.
- t-stat = mean ROI / sample std ROI * sqrt(n). Under 2 the result could be luck.
- Hold-out = the latest 30% of closed trades, so drift between the full run and
  recent trades is visible.
"""
from __future__ import annotations

import math
import os
import sys
from typing import Any, Dict, Iterable, List, Mapping, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from ge_tax import ge_tax, net_sell  # noqa: E402

HOLDOUT_FRACTION = 0.3


def _num(v: Any) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.0
    return f if math.isfinite(f) else 0.0


def _is_closed(t: Mapping[str, Any]) -> bool:
    return t.get("status") == "closed"


def _is_position(t: Mapping[str, Any]) -> bool:
    return _is_closed(t) and t.get("exit_reason") != "buy_unfilled"


def sample_stats(trades: List[Mapping[str, Any]]) -> Dict[str, Optional[float]]:
    n = len(trades)
    if n == 0:
        return {"trades": 0, "net_profit": 0.0, "expectancy": None, "t_stat": None, "win_rate": None}
    net = sum(_num(t.get("actual_profit")) for t in trades)
    rois = [_num(t.get("actual_roi_pct")) for t in trades]
    mean = sum(rois) / n
    t_stat: Optional[float] = None
    if n >= 2:
        variance = sum((r - mean) ** 2 for r in rois) / (n - 1)
        sd = math.sqrt(variance)
        t_stat = (mean / sd) * math.sqrt(n) if sd > 0 else None
    wins = sum(1 for t in trades if _num(t.get("actual_profit")) > 0)
    return {"trades": n, "net_profit": net, "expectancy": net / n, "t_stat": t_stat, "win_rate": wins / n}


def _exit_tax(t: Mapping[str, Any]) -> float:
    qty = _num(t.get("qty"))
    if t.get("exit_reason") == "target_reached":
        return _num(t.get("tax")) * qty
    price = _num(t.get("price_at_close"))
    return ge_tax(price, t.get("item_name")) * qty if price > 0 else 0.0


def add_open_values(trades: Iterable[Dict[str, Any]], latest: Mapping[Any, Any]) -> None:
    """Set ``unrealised_profit`` on trades that hold stock: value at the current insta-sell low after tax, minus cost.

    ``latest`` maps item id (int or str) to ``{"low": price}``. Queued buys hold nothing and are left alone; without
    a live price the value is None (unknown), never zero.
    """
    for t in trades:
        if t.get("status") in ("closed", "cancelled", "buy_queued", "aborted"):
            continue
        live = latest.get(t.get("item_id")) or latest.get(str(t.get("item_id"))) or {}
        low = int(_num(live.get("low")))
        buy = int(_num(t.get("buy_price")))
        t["unrealised_profit"] = (
            (net_sell(low, t.get("item_name")) - buy) * int(_num(t.get("qty"))) if low > 0 and buy > 0 else None)


def _median(values: List[float]) -> Optional[float]:
    if not values:
        return None
    s = sorted(values)
    mid = len(s) // 2
    return s[mid] if len(s) % 2 else (s[mid - 1] + s[mid]) / 2


def compute_paper_metrics(all_trades: Iterable[Mapping[str, Any]]) -> Dict[str, Any]:
    trades = list(all_trades)
    closed = [t for t in trades if _is_closed(t)]
    positions = sorted((t for t in closed if _is_position(t)), key=lambda t: _num(t.get("closed_ts")))

    base = sample_stats(positions)
    tax_paid = sum(_exit_tax(t) for t in positions)

    wins_gp = losses_gp = equity = peak = max_dd = 0.0
    for t in positions:
        p = _num(t.get("actual_profit"))
        if p > 0:
            wins_gp += p
        else:
            losses_gp += -p
        equity += p
        peak = max(peak, equity)
        max_dd = max(max_dd, peak - equity)

    slot_hours = 0.0
    for t in closed:
        opened, ended = _num(t.get("open_ts")), _num(t.get("closed_ts"))
        if opened > 0 and ended > opened:
            slot_hours += (ended - opened) / 3600

    exit_mix: Dict[str, int] = {}
    for t in closed:
        key = t.get("exit_reason") or "unknown"
        exit_mix[key] = exit_mix.get(key, 0) + 1

    ratios: List[float] = []
    for t in positions:
        if t.get("exit_reason") != "target_reached":
            continue
        est = _num(t.get("est_buy_fill_secs")) + _num(t.get("est_sell_fill_secs"))
        actual = _num(t.get("actual_fill_secs")) or (_num(t.get("closed_ts")) - _num(t.get("open_ts")))
        if est > 0 and actual > 0:
            ratios.append(actual / est)

    held = [t for t in trades if t.get("status") not in ("closed", "cancelled", "buy_queued", "aborted")]
    open_values = [_num(t["unrealised_profit"]) for t in held if t.get("unrealised_profit") is not None]

    holdout_start = math.floor(len(positions) * (1 - HOLDOUT_FRACTION))
    net = base["net_profit"] or 0.0

    return {
        **base,
        "gross_profit": net + tax_paid,
        "tax_paid": tax_paid,
        "profit_factor": wins_gp / losses_gp if losses_gp > 0 else None,
        "max_drawdown": max_dd,
        "slot_hours": slot_hours,
        "gp_per_slot_hour": net / slot_hours if slot_hours > 0 else None,
        "unfilled_buys": exit_mix.get("buy_unfilled", 0),
        "exit_mix": exit_mix,
        "fill_time_ratio": _median(ratios),
        "holdout": sample_stats(positions[holdout_start:]),
        "held_count": len(held),
        "open_unrealised": sum(open_values) if open_values else None,
        "open_unpriced": len(held) - len(open_values),
    }


def t_stat_note(t: Optional[float]) -> str:
    if t is None:
        return "needs 2+ trades"
    if abs(t) < 2:
        return "could be luck (under 2)"
    if abs(t) < 3:
        return "promising (2 to 3)"
    return "strong (3+)"


def find_paper_dbs(paths: Iterable[str]) -> List[Dict[str, Any]]:
    """Describe each existing SQLite file that holds paper trades.

    Returns ``[{"path", "trades", "last_open_ts"}]`` newest activity first, skipping
    missing files, files without a ``paper_trades`` table and empty tables. Opened
    read-only so a running fleet is never blocked or modified.
    """
    import sqlite3

    found: List[Dict[str, Any]] = []
    seen: set = set()
    for raw in paths:
        path = os.path.abspath(raw)
        if path in seen or not os.path.isfile(path):
            continue
        seen.add(path)
        try:
            uri = "file:" + path.replace("\\", "/") + "?mode=ro"
            with sqlite3.connect(uri, uri=True, timeout=5) as conn:
                row = conn.execute("SELECT COUNT(*), MAX(open_ts) FROM paper_trades").fetchone()
        except sqlite3.Error:
            continue
        count = int(row[0] or 0) if row else 0
        if count > 0:
            found.append({"path": path, "trades": count, "last_open_ts": int(row[1] or 0)})
    found.sort(key=lambda d: d["last_open_ts"], reverse=True)
    return found


# ---------------------------------------------------------------------------
# View helpers for the desktop paper-trader tab. Pure functions so the tkinter
# code only lays out widgets; everything shown is computed (and tested) here.
# ---------------------------------------------------------------------------

# The GUI detail query aliases columns (TradeID, ActualProfit, ...). The metrics
# expect raw paper_trades column names.
GUI_ALIAS_TO_RAW = {
    "ItemID": "item_id",
    "ItemName": "item_name",
    "BuyPrice": "buy_price",
    "Status": "status",
    "Qty": "qty",
    "ActualProfit": "actual_profit",
    "UnrealisedProfit": "unrealised_profit",
    "ActualROIPct": "actual_roi_pct",
    "OpenTS": "open_ts",
    "ClosedTS": "closed_ts",
    "ExitReason": "exit_reason",
    "Outcome": "outcome",
    "Tax": "tax",
    "PriceAtClose": "price_at_close",
    "EstBuyFillSecs": "est_buy_fill_secs",
    "EstSellFillSecs": "est_sell_fill_secs",
    "ActualFillSecs": "actual_fill_secs",
}


def metric_rows_from_gui(rows: Iterable[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """Map GUI-aliased detail rows to the raw column names compute_paper_metrics reads."""
    return [{raw: row.get(alias) for alias, raw in GUI_ALIAS_TO_RAW.items()} for row in rows]


def open_value_line(m: Mapping[str, Any]) -> str:
    """Open positions at current prices; closed-only profit hides losses that are still being held."""
    held = int(m.get("held_count") or 0)
    if not held:
        return "Open positions: none held"
    unreal = m.get("open_unrealised")
    if unreal is None:
        return f"Open positions: {held:,} held, no live price"
    missing = int(m.get("open_unpriced") or 0)
    tail = f" ({missing:,} without a live price)" if missing else ""
    total = (m.get("net_profit") or 0) + unreal
    return (f"Open positions: {held:,} held, {unreal:+,.0f} gp if sold now after tax{tail}"
            f"  |  Closed plus open: {total:+,.0f} gp")


def trade_tag(row: Mapping[str, Any]) -> str:
    """Row colour class for a GUI trade row: win, loss, no_fill or open."""
    status = str(row.get("Status", row.get("status", "")) or "")
    exit_reason = str(row.get("ExitReason", row.get("exit_reason", "")) or "")
    if exit_reason == "buy_unfilled":
        return "no_fill"
    if status != "closed":
        return "open"
    return "win" if _num(row.get("ActualProfit", row.get("actual_profit"))) > 0 else "loss"


def _gp(v: Optional[float]) -> str:
    if v is None:
        return "-"
    sign = "-" if v < 0 else ""
    a = abs(v)
    if a >= 1_000_000:
        return f"{sign}{a / 1_000_000:.2f}m"
    if a >= 10_000:
        return f"{sign}{a / 1_000:.1f}k"
    return f"{sign}{a:,.0f}"


def _t_note(t: Optional[float], variants: int) -> str:
    """t_stat_note, but stricter when several presets were tried at once."""
    if t is not None and variants > 1 and 2 <= abs(t) < 3:
        return f"{variants} presets tried: want 3+"
    return t_stat_note(t)


def kpi_cards(m: Mapping[str, Any], variants: int = 1) -> List[Dict[str, str]]:
    """Six KPI cards: label, value, note and tone (good / bad / neutral)."""

    def tone(v: Optional[float], good_if_positive: bool = True) -> str:
        if v is None or v == 0:
            return "neutral"
        return "good" if (v > 0) == good_if_positive else "bad"

    t = m.get("t_stat")
    t_tone = "neutral" if t is None or abs(t) < 2 else ("good" if t > 0 else "bad")
    pf = m.get("profit_factor")
    pf_tone = "neutral" if pf is None else ("good" if pf > 1 else "bad")
    n = int(m.get("trades") or 0)
    win_rate = m.get("win_rate")
    return [
        {"label": "Net profit", "value": _gp(m.get("net_profit")), "tone": tone(m.get("net_profit")),
         "note": f"after tax, {n:,} flips"},
        {"label": "t-stat", "value": "-" if t is None else f"{t:.2f}", "tone": t_tone,
         "note": _t_note(t, variants)},
        {"label": "Avg per flip", "value": _gp(m.get("expectancy")), "tone": tone(m.get("expectancy")),
         "note": "-" if win_rate is None else f"win rate {win_rate * 100:.0f}% (alone means little)"},
        {"label": "Profit factor", "value": "-" if pf is None else f"{pf:.2f}", "tone": pf_tone,
         "note": "no losing flips yet" if pf is None and n else "won GP / lost GP"},
        {"label": "Max drawdown", "value": _gp(m.get("max_drawdown")),
         "tone": "neutral", "note": "worst peak-to-trough"},
        {"label": "GP / slot-hour", "value": _gp(m.get("gp_per_slot_hour")), "tone": tone(m.get("gp_per_slot_hour")),
         "note": f"{(m.get('slot_hours') or 0):,.0f} slot-hours used"},
    ]


def detail_line(m: Mapping[str, Any], last_trade_ts: int = 0) -> str:
    """Second line: hold-out, exit mix, fill-time ratio, gross vs tax, data age."""
    from datetime import datetime

    parts: List[str] = []
    h = m.get("holdout") or {}
    if h.get("trades"):
        ht = h.get("t_stat")
        parts.append(
            f"Hold-out (latest 30%, {h['trades']:,} flips): {_gp(h.get('net_profit'))} net, "
            f"{_gp(h.get('expectancy'))}/flip, t {'-' if ht is None else f'{ht:.2f}'}"
        )
    mix = m.get("exit_mix") or {}
    closed = sum(mix.values())
    if closed:
        top = sorted(mix.items(), key=lambda kv: kv[1], reverse=True)
        parts.append("Exits: " + ", ".join(f"{k} {v / closed * 100:.0f}%" for k, v in top))
    ratio = m.get("fill_time_ratio")
    if ratio is not None:
        parts.append(f"Fill time actual/est {ratio:.2f}x")
    if m.get("trades"):
        parts.append(f"Gross {_gp(m.get('gross_profit'))}, tax {_gp(m.get('tax_paid'))}")
    if last_trade_ts > 0:
        parts.append("Last trade " + datetime.fromtimestamp(last_trade_ts).strftime("%Y-%m-%d"))
    return "   |   ".join(parts) if parts else "No closed flips yet."


DISCLAIMER = (
    "Simulated results, not real GE trades. Fills need the market to trade through the price and "
    "every sale is taxed, but other flippers share the volume, so real fills can be slower."
)


# ---------------------------------------------------------------------------------------------------------
# Phase 1 pick metrics (tasks/paper-engine-phase0-1-design.md section 5). Input is pick_result rows only.
# ---------------------------------------------------------------------------------------------------------

PHASE1_MIN_TRIPS = 300  # below this a scenario reports counts only, never a profit claim
_TRIP_STATUSES = ("closed", "timeout_exit")


def compute_pick_metrics(results: Iterable[Mapping[str, Any]], *, slots: int, elapsed_sec: float,
                         min_trips: int = PHASE1_MIN_TRIPS) -> Dict[str, Any]:
    """Metrics from pick_result rows (status, buy_fill_ts, sell_fill_ts, profit, hold_sec), any order.

    data_gap rows are not evidence and are ignored. A round trip is a filled buy that closed (target or timeout).
    Until ``min_trips`` round trips exist, every profit figure is None and ``gate`` is "count_only".
    """
    rows = [r for r in results if r.get("status") != "data_gap"]
    placed = len(rows)
    trips = sorted((r for r in rows if r.get("status") in _TRIP_STATUSES), key=lambda r: _num(r.get("sell_fill_ts")))
    n = len(trips)
    out: Dict[str, Any] = {
        "placed": placed, "round_trips": n, "no_fill": sum(1 for r in rows if r.get("status") == "no_fill"),
        "timeout_exits": sum(1 for r in trips if r.get("status") == "timeout_exit"),
        "fill_ratio": (n / placed) if placed else None, "min_trips": min_trips,
        "gate": "pass" if n >= min_trips else "count_only",
        "net_profit": None, "profit_per_slot_hour": None, "expectancy": None, "t_stat": None,
        "max_drawdown": None, "hold_median_sec": None, "hold_mean_sec": None,
    }
    holds = [_num(r.get("hold_sec")) for r in trips]
    if holds:
        out["hold_median_sec"] = _median(holds)
        out["hold_mean_sec"] = sum(holds) / len(holds)
    if n < min_trips:
        return out
    profits = [_num(r.get("profit")) for r in trips]
    net = sum(profits)
    mean = net / n
    sd = math.sqrt(sum((p - mean) ** 2 for p in profits) / (n - 1)) if n >= 2 else 0.0
    peak = cum = dd = 0.0
    for p in profits:
        cum += p
        peak = max(peak, cum)
        dd = max(dd, peak - cum)
    slot_hours = slots * max(0.0, elapsed_sec) / 3600.0
    out.update({"net_profit": net, "expectancy": mean, "t_stat": (mean / sd * math.sqrt(n)) if sd > 0 else None,
                "max_drawdown": dd, "profit_per_slot_hour": (net / slot_hours) if slot_hours > 0 else None})
    return out
