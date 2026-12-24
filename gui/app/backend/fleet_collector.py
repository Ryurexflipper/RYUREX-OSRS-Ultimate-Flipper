"""Owner-triggered fleet collector: plan the local paper fleets and turn their results into Market Intel rows.

Nothing here starts a process. The desktop GUI asks the owner for the number of fleets and the capital per
fleet, then starts app/backend/local_paper_fleet.py with RYUREX_FLEET_COLLECTOR_PLAN pointing at a small JSON
file ({"fleets": N, "capital_gp": C}). The fleet runner calls plan_fleet_entries() with live market data so
each fleet gets a style that fits the current market.

Two styles:
  * Low volume / high price: items bought at 1,000,000 gp or more with at most 400 traded per hour. Buys a
    few items only (at most 5, and at most a quarter of the hourly volume).
  * High volume / lower price: items under 1,000,000 gp with at least 2,000 traded per hour. Buys up to the
    item's GE buy limit (the remaining 4h limit; the trader never re-buys an item within 4h), still capped at
    half the hourly volume because other flippers share it, and at 20% of the fleet's free cash.

Optional third style, only when the owner asks for it (plan key "hold_fleets"; never picked automatically):
  * Hold to target: buy at the low on a trade-through, hold, and sell only at the smallest price that keeps
    HOLD_TARGET_NET_PCT (5%) per item after GE tax. No stop-loss. Held stock older than HOLD_MAX_DAYS (7) is
    dumped at the insta-sell low (exit_reason "timeout"). Stats must show open positions marked to market,
    because a near-100% closed win rate is what this style produces even when stock is stuck.

Market Intel rows are built only from the local fleet database (gui/app/data/local_paper_fleet.db), only from
runs this collector started (label "fleetN · <style>") and only from runs that began after the trade-through
fill fix. All numbers are simulated and net of GE tax.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from ge_tax import net_sell  # noqa: E402

STYLE_LOW = "low_vol"
STYLE_HIGH = "high_vol"
STYLE_HOLD = "hold_target"
STYLE_LABELS = {STYLE_LOW: "Low volume", STYLE_HIGH: "High volume", STYLE_HOLD: "Hold to target"}
STYLE_SHORT = {STYLE_LOW: "Low vol / high price", STYLE_HIGH: "High vol / lower price",
               STYLE_HOLD: "Hold until +5% after tax"}

PRICE_SPLIT_GP = 1_000_000      # Low-vol items cost at least this; high-vol items cost less.
LOW_VOL_MAX_1H = 400            # Low-vol: at most this many traded per hour.
LOW_VOL_MIN_1H = 3              # ...but at least this many, or nothing ever fills.
LOW_VOL_MAX_QTY = 5             # Low-vol: buy only a few items.
LOW_VOL_VOLUME_SHARE = 0.25
HIGH_VOL_MIN_1H = 2_000         # High-vol: at least this many traded per hour.
HIGH_VOL_VOLUME_SHARE = 0.50    # Other flippers share the volume; never assume all of it.
MAX_FLIP_BUDGET_PCT = 0.20      # One flip uses at most 20% of the fleet's free cash.

MIN_FLEETS, MAX_FLEETS = 1, 16
MIN_CAPITAL_GP, MAX_CAPITAL_GP = 1_000_000, 500_000_000   # PaperTrader clamps budgets to this range.

# Runs that started before the trade-through fill fix (2026-12-09) have free fills and must not be shown.
FILL_FIX_TS = 1_796_774_400     # 2026-12-09 00:00 UTC

PLAN_ENV = "RYUREX_FLEET_COLLECTOR_PLAN"
SIGNAL_PREFIX = "Fleet collector"
MIN_LIST_PROFIT_GP = 100_000    # Market Intel / Proven: profit per flip after tax at buy=low, sell=high.

# Owner profit floors (2026-12-20), after GE tax, buying at the low and selling at the high:
LOW_VOL_MIN_PROFIT_EACH_GP = 100_000        # Low volume: every single item must make this much.
HIGH_VOL_MIN_PROFIT_PER_LIMIT_GP = 200_000  # High volume: one full GE buy limit must make this much.

# Hold-to-target (owner-approved defaults 2026-12-22).
HOLD_TARGET_NET_PCT = 0.05      # Sell only once net (after GE tax) is >= buy * 1.05 per item.
HOLD_MAX_DAYS = 7               # Then force exit at the insta-sell low, exit_reason "timeout". No stop-loss.
HOLD_MIN_1H = 100               # Enough hourly volume that the buy and the later sell can trade through.
HOLD_VOLUME_SHARE = 0.25
HOLD_MIN_TARGET_PROFIT_GP = MIN_LIST_PROFIT_GP   # A full target hit must make at least this per flip.


def passes_style_floor(style: str, margin_each: int, buy_limit: int) -> bool:
    """True when a flip clears the owner's floor for its style. ``margin_each`` is per item, after tax."""
    margin_each, buy_limit = int(margin_each or 0), int(buy_limit or 0)
    if style == STYLE_HOLD:
        # Profit comes from the price moving to the target, not from today's spread; only a buy limit is needed.
        return buy_limit > 0
    if margin_each <= 0:
        return False
    if style == STYLE_LOW:
        return margin_each >= LOW_VOL_MIN_PROFIT_EACH_GP
    if style == STYLE_HIGH:
        return buy_limit > 0 and margin_each * buy_limit >= HIGH_VOL_MIN_PROFIT_PER_LIMIT_GP
    return False


def style_filters(style: str) -> Dict[str, Any]:
    """PaperTrader filter overrides for one style."""
    common = {"max_data_age_min": 60, "use_tax": True, "max_flip_budget_pct": MAX_FLIP_BUDGET_PCT, "min_roi": 0.5}
    if style == STYLE_LOW:
        return {
            **common,
            "min_buy_price": PRICE_SPLIT_GP,
            "min_vol_1h": LOW_VOL_MIN_1H,
            "max_vol_1h": LOW_VOL_MAX_1H,
            "volume_cap_pct": LOW_VOL_VOLUME_SHARE,
            "max_qty": LOW_VOL_MAX_QTY,
            "min_profit_unit": LOW_VOL_MIN_PROFIT_EACH_GP,
        }
    if style == STYLE_HIGH:
        return {
            **common,
            "max_buy_price": PRICE_SPLIT_GP - 1,
            "min_vol_1h": HIGH_VOL_MIN_1H,
            "volume_cap_pct": HIGH_VOL_VOLUME_SHARE,
            "min_profit_unit": 2,
            "min_profit_per_limit": HIGH_VOL_MIN_PROFIT_PER_LIMIT_GP,
        }
    if style == STYLE_HOLD:
        return {
            **common,
            "min_vol_1h": HOLD_MIN_1H,
            "volume_cap_pct": HOLD_VOLUME_SHARE,
            "min_profit_unit": 1,
            "min_est_profit": HOLD_MIN_TARGET_PROFIT_GP,
            "hold_target_pct": HOLD_TARGET_NET_PCT,
            "hold_max_secs": HOLD_MAX_DAYS * 86_400,
        }
    raise ValueError(f"unknown style {style!r}")


def style_qty(style: str, vol_1h: int, remaining_limit: int, buy_price: int, free_cash: int) -> int:
    """Quantity one flip buys. Same rule the paper trader applies through style_filters()."""
    if buy_price <= 0 or remaining_limit <= 0 or vol_1h <= 0 or buy_price > free_cash:
        return 0
    f = style_filters(style)
    bank = max(1, int(free_cash * f["max_flip_budget_pct"]))
    qty = min(remaining_limit, max(1, int(vol_1h * f["volume_cap_pct"])), max(1, bank // buy_price))
    if f.get("max_qty"):
        qty = min(qty, int(f["max_qty"]))
    return max(0, qty)


def choose_styles(n_fleets: int, low_candidates: int, high_candidates: int) -> List[str]:
    """Split the fleets between the two styles by how many tradable items each style has right now.

    One fleet takes the style with more candidates (ties go to high volume, which fills faster). With two or
    more fleets each style gets at least one fleet unless it has no candidates at all; the rest follow the
    candidate share. The order alternates so fleet1, fleet2 ... mix both styles.
    """
    n = max(MIN_FLEETS, min(MAX_FLEETS, int(n_fleets)))
    low_c, high_c = max(0, int(low_candidates)), max(0, int(high_candidates))
    if n == 1:
        return [STYLE_LOW if low_c > high_c else STYLE_HIGH]
    if low_c == 0 and high_c == 0:
        n_low = n // 2
    elif low_c == 0:
        n_low = 0
    elif high_c == 0:
        n_low = n
    else:
        n_low = min(n - 1, max(1, round(n * low_c / (low_c + high_c))))
    n_high = n - n_low
    order: List[str] = []
    while len(order) < n:
        if n_high > 0:
            order.append(STYLE_HIGH)
            n_high -= 1
        if n_low > 0 and len(order) < n:
            order.append(STYLE_LOW)
            n_low -= 1
    return order


def choose_styles_equal(n_fleets: int) -> List[str]:
    """Equal split between the two styles (high volume first, alternating). Used by the always-on VPS fleet."""
    n = max(MIN_FLEETS, min(MAX_FLEETS, int(n_fleets)))
    return [STYLE_HIGH if i % 2 == 0 else STYLE_LOW for i in range(n)]


def with_hold_fleets(styles: Sequence[str], hold_fleets: int) -> List[str]:
    """Replace the last ``hold_fleets`` auto-picked styles with STYLE_HOLD (owner opt-in only).

    At least one fleet always keeps an automatic style unless the owner asks for every fleet to hold.
    """
    out = list(styles)
    k = max(0, min(len(out), int(hold_fleets or 0)))
    for i in range(len(out) - k, len(out)):
        out[i] = STYLE_HOLD
    return out


def fleet_label(index: int, style: str) -> str:
    return f"fleet{index} · {STYLE_LABELS[style]}"


def build_fleet_entries(n_fleets: int, capital_gp: int, styles: Sequence[str], interval_sec: int = 300) -> List[Dict[str, Any]]:
    """Fleet config entries for local_paper_fleet.py (one per fleet)."""
    n = max(MIN_FLEETS, min(MAX_FLEETS, int(n_fleets)))
    capital = max(MIN_CAPITAL_GP, min(MAX_CAPITAL_GP, int(capital_gp)))
    if len(styles) < n:
        raise ValueError("need one style per fleet")
    entries = []
    for i in range(n):
        style = styles[i]
        f = style_filters(style)
        entries.append({
            "label": fleet_label(i + 1, style),
            "style": style,
            "budget_gp": capital,
            "interval_sec": interval_sec,
            "min_vol": f["min_vol_1h"],
            "min_roi": f["min_roi"],
            "volume_cap_pct": f["volume_cap_pct"],
            "filters": f,
        })
    return entries


def count_style_candidates(mapping: Iterable[Dict[str, Any]], latest: Dict[str, Any], vol_1h: Dict[str, Any],
                           capital_gp: int, now_ts: Optional[int] = None) -> Dict[str, int]:
    """How many items each style would trade right now (uses the paper trader's own scorer)."""
    import paper_trader as pt  # local import: it sets up logging and the wiki client

    now_ts = int(now_ts or time.time())
    counts = {STYLE_LOW: 0, STYLE_HIGH: 0}
    filters = {s: {**pt.DEFAULT_FILTERS, **style_filters(s)} for s in counts}
    for item in mapping:
        iid = item.get("id")
        if not iid:
            continue
        l_row = latest.get(str(iid), {})
        d_row = vol_1h.get(str(iid), {})
        for s in counts:
            if pt._score_candidate(item, l_row, d_row, capital_gp, filters[s], now_ts):
                counts[s] += 1
    return counts


def plan_fleet_entries(plan: Dict[str, Any], mapping, latest, vol_1h, now_ts: Optional[int] = None) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    n = int(plan.get("fleets", 1) or 1)
    capital = int(plan.get("capital_gp", 50_000_000) or 50_000_000)
    counts = count_style_candidates(mapping or [], latest or {}, vol_1h or {}, capital, now_ts)
    if str(plan.get("split", "")).lower() == "equal":
        styles = choose_styles_equal(n)
    else:
        styles = choose_styles(n, counts[STYLE_LOW], counts[STYLE_HIGH])
    hold = int(plan.get("hold_fleets", 0) or 0)
    if hold > 0:
        styles = with_hold_fleets(styles, hold)
    return build_fleet_entries(n, capital, styles), counts


def parse_gp(text: str) -> int:
    """Parse '50,000,000' or '50000000' into an int. Raises ValueError on anything else."""
    cleaned = str(text or "").replace(",", "").replace(" ", "").replace("_", "").strip()
    if not cleaned.isdigit():
        raise ValueError("Enter a whole number of gp, for example 50,000,000")
    return int(cleaned)


def write_plan_request(path: str, n_fleets: int, capital_gp: int, hold_fleets: int = 0) -> Dict[str, Any]:
    """Validate the owner's choice and write the plan request the fleet runner reads."""
    n = int(n_fleets)
    if not MIN_FLEETS <= n <= MAX_FLEETS:
        raise ValueError(f"Number of fleets must be {MIN_FLEETS} to {MAX_FLEETS}")
    cap = int(capital_gp)
    if not MIN_CAPITAL_GP <= cap <= MAX_CAPITAL_GP:
        raise ValueError(f"Capital per fleet must be {MIN_CAPITAL_GP:,} to {MAX_CAPITAL_GP:,} gp")
    hold = int(hold_fleets or 0)
    if not 0 <= hold <= n:
        raise ValueError(f"Hold-to-target fleets must be 0 to {n}")
    req = {"fleets": n, "capital_gp": cap, "requested_at": int(time.time())}
    if hold:
        req["hold_fleets"] = hold
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(req, fh, indent=2)
    return req


# ---------------------------------------------------------------------------
# Market Intel rows from the local fleet DB
# ---------------------------------------------------------------------------

def _style_from_label(label: str) -> Optional[str]:
    for style, name in STYLE_LABELS.items():
        if str(label or "").endswith(f"· {name}"):
            return style
    return None


def collector_runs(conn: sqlite3.Connection, run_ids: Optional[Sequence[int]] = None,
                   min_start_ts: int = FILL_FIX_TS) -> Dict[int, Dict[str, Any]]:
    cur = conn.execute("SELECT id, label, budget_start, start_ts, status FROM paper_trader_runs WHERE start_ts >= ?",
                       (int(min_start_ts),))
    out: Dict[int, Dict[str, Any]] = {}
    wanted = set(int(r) for r in run_ids) if run_ids else None
    for rid, label, budget, start_ts, status in cur.fetchall():
        style = _style_from_label(label)
        if not style or not str(label).startswith("fleet"):
            continue
        if wanted is not None and int(rid) not in wanted:
            continue
        out[int(rid)] = {"label": label, "style": style, "budget": int(budget or 0),
                         "start_ts": int(start_ts or 0), "status": status}
    return out


def format_duration(secs: float) -> str:
    secs = max(0, int(secs))
    if secs < 3600:
        return f"~{max(1, round(secs / 60))} min"
    hours, rem = divmod(secs, 3600)
    mins = round(rem / 60)
    return f"~{hours} h {mins} min" if mins else f"~{hours} h"


def build_fleet_signal_rows(db_path: str, latest: Optional[Dict[str, Any]] = None, run_ids: Optional[Sequence[int]] = None,
                            now_ts: Optional[int] = None, min_start_ts: int = FILL_FIX_TS,
                            proven_only: bool = False, min_profit_gp: int = 0) -> List[Dict[str, Any]]:
    """One row per (item, style) from the collector's runs in the local fleet DB.

    Buy at / Sell at are the current market low (insta-sell) and high (insta-buy) when ``latest`` is given,
    else the market low/high the fleet saw when it last bought. Margin and profit are after GE tax.
    """
    now_ts = int(now_ts or time.time())
    if not db_path or not os.path.isfile(db_path):
        return []
    with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10) as conn:
        proven_ids = None
        if proven_only:
            try:
                from proven_flips import compute_proven  # local import: proven_flips imports this module
            except ImportError:  # VPS-only module (apps/VPS/runtime/tracker) absent in the public tree: nothing is proven
                return []
            proven_ids = {r["item_id"] for r in compute_proven(conn, now_ts, min_start_ts)}
            conn.row_factory = None
        runs = collector_runs(conn, run_ids, min_start_ts)
        if not runs:
            return []
        marks = ",".join("?" * len(runs))
        conn.row_factory = sqlite3.Row
        trades = conn.execute(
            f"""SELECT * FROM paper_trades WHERE run_id IN ({marks})
                AND status != 'cancelled' AND COALESCE(exit_reason,'') != 'buy_unfilled'
                ORDER BY open_ts""",
            list(runs),
        ).fetchall()

    # One row per (fleet, item): each fleet's flips stay separate, even when two fleets share a style.
    groups: Dict[Tuple[int, int], List[sqlite3.Row]] = {}
    for t in trades:
        groups.setdefault((int(t["run_id"]), int(t["item_id"])), []).append(t)

    rows: List[Dict[str, Any]] = []
    for (run_id, item_id), ts in groups.items():
        if proven_ids is not None and item_id not in proven_ids:
            continue
        style = runs[run_id]["style"]
        last = ts[-1]
        name = str(last["item_name"])
        closed = [t for t in ts if t["status"] == "closed"]
        holding = [t for t in ts if t["status"] != "closed"]
        live = (latest or {}).get(str(item_id)) or {}
        low = int(live.get("low") or 0)
        high = int(live.get("high") or 0)
        price_source = "market now"
        if not (low and high):
            low, high = int(last["market_low_entry"] or last["buy_price"]), int(last["market_high_entry"] or last["sell_price"])
            price_source = "market at last buy"
        margin = net_sell(high, name) - low
        if min_profit_gp and not passes_style_floor(style, margin, int(last["buy_limit"] or 0)):
            continue  # owner floor per style: buy at the low, sell at the high, after tax
        margin_pct = (margin / low * 100.0) if low else 0.0
        qty = int(last["qty"] or 0)
        wins = sum(1 for t in closed if int(t["actual_profit"] or 0) > 0)
        realized = sum(int(t["actual_profit"] or 0) for t in closed)
        holds = [int(t["closed_ts"]) - int(t["open_ts"]) for t in closed if t["closed_ts"] and t["open_ts"]]
        hold_secs = sum(holds) / len(holds) if holds else None
        notes: List[str] = []
        if holding:
            h_qty = sum(int(t["qty"] or 0) for t in holding)
            state = "waiting for buy" if all(t["status"] in ("open", "buy_queued") for t in holding) else "bought, selling"
            notes.append(f"Holding {h_qty:,} ({state})")
        if closed:
            avg_buy = round(sum(int(t["buy_price"]) for t in closed) / len(closed))
            avg_exit = round(sum(int(t["price_at_close"] or t["sell_price"]) for t in closed) / len(closed))
            notes.append(f"Sim bought at {avg_buy:,}, sold at {avg_exit:,} on average")
        else:
            notes.append("No sim sale yet")
        if price_source != "market now":
            notes.append("Prices from last buy")
        rows.append({
            "item_id": item_id,
            "item_name": name,
            "style": style,
            "run_id": run_id,
            "fleet": str(runs[run_id]["label"]),
            "buy_at": low,
            "sell_at": high,
            "now": (low + high) // 2,
            "margin_each": margin,
            "margin_pct": round(margin_pct, 2),
            "qty": qty,
            "buy_limit": int(last["buy_limit"] or 0),
            "profit_per_flip": margin * qty,
            "hold_secs": hold_secs,
            "closed": len(closed),
            "wins": wins,
            "realized": realized,
            "holding": len(holding),
            "confidence_pct": round(float(last["confidence"] or 0.0) * 100),
            "first_ts": int(ts[0]["open_ts"] or now_ts),
            "last_ts": int(last["open_ts"] or now_ts),
            "notes": ". ".join(notes),
        })
    # Grouped per fleet (fleet1 first), best realized profit on top within each fleet.
    rows.sort(key=lambda r: (r["run_id"], -r["realized"], -r["profit_per_flip"]))
    return rows


def confidence_band(pct: float) -> str:
    """Map the 0-100 confidence to the HIGH/MEDIUM/LOW text the rest of the app reads."""
    return "HIGH" if pct >= 70 else "MEDIUM" if pct >= 45 else "LOW"


def write_fleet_signals(main_db: str, rows: Sequence[Dict[str, Any]]) -> int:
    """Replace the collector's rows in investment_signals. Manual rows are never touched."""
    with sqlite3.connect(main_db, timeout=30) as conn:
        ensure_details_column(conn)
        conn.execute("DELETE FROM investment_signals WHERE signal_type LIKE ?", (f"{SIGNAL_PREFIX}%",))
        for r in rows:
            conn.execute(
                """INSERT INTO investment_signals
                       (item_id, item_name, signal_type, direction, confidence, entry_price, current_price,
                        target_price, notes, created_at, updated_at, details_json)
                   VALUES (?, ?, ?, 'UP', ?, ?, ?, ?, ?, ?, strftime('%s','now'), ?)""",
                (r["item_id"], r["item_name"], f"{SIGNAL_PREFIX}: {STYLE_LABELS[r['style']]}",
                 confidence_band(r["confidence_pct"]), r["buy_at"], r["now"], r["sell_at"], r["notes"],
                 r["first_ts"], json.dumps(r)),
            )
        conn.commit()
    return len(rows)


def ensure_details_column(conn: sqlite3.Connection) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(investment_signals)").fetchall()}
    if cols and "details_json" not in cols:
        conn.execute("ALTER TABLE investment_signals ADD COLUMN details_json TEXT DEFAULT ''")


def collector_status(db_path: str, run_ids: Sequence[int]) -> List[Dict[str, Any]]:
    """Per-fleet summary for the status panel: style, capital, items held, trades so far, realized net profit."""
    if not run_ids or not os.path.isfile(db_path):
        return []
    with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10) as conn:
        runs = collector_runs(conn, run_ids, 0)
        out = []
        for rid, info in sorted(runs.items()):
            held, closed, realized = conn.execute(
                """SELECT SUM(CASE WHEN status NOT IN ('closed','cancelled') THEN 1 ELSE 0 END),
                          SUM(CASE WHEN status='closed' AND COALESCE(exit_reason,'')!='buy_unfilled' THEN 1 ELSE 0 END),
                          SUM(CASE WHEN status='closed' THEN actual_profit ELSE 0 END)
                   FROM paper_trades WHERE run_id=?""", (rid,)).fetchone()
            out.append({"run_id": rid, "label": info["label"], "style": info["style"], "capital": info["budget"],
                        "held": int(held or 0), "closed": int(closed or 0), "realized": int(realized or 0)})
        return out


def hold_style_report(db_path: str, run_ids: Sequence[int], latest: Optional[Dict[str, Any]] = None,
                      now_ts: Optional[int] = None) -> List[Dict[str, Any]]:
    """Per-fleet honest report: closed P&L plus open positions marked to market at the insta-sell low after
    tax, open count, average hold time and exit-reason mix. Works for every style; built for hold_target."""
    import paper_trader as pt  # local import: it sets up logging

    if not run_ids or not os.path.isfile(db_path):
        return []
    now_ts = int(now_ts or time.time())
    with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10) as conn:
        runs = collector_runs(conn, run_ids, 0)
        conn.row_factory = sqlite3.Row
        out = []
        for rid, info in sorted(runs.items()):
            trades = [dict(r) for r in conn.execute("SELECT * FROM paper_trades WHERE run_id=?", (rid,))]
            m = pt.mark_to_market(trades, latest or {}, now_ts)
            wins = sum(1 for t in trades if t["status"] == "closed" and t.get("exit_reason") != "buy_unfilled"
                       and int(t.get("actual_profit") or 0) > 0)
            out.append({"run_id": rid, "label": info["label"], "style": info["style"],
                        "closed_win_rate": (wins / m["closed_count"]) if m["closed_count"] else None, **m})
        return out
