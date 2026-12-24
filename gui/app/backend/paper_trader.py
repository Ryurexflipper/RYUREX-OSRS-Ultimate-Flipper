"""
RYUREX Paper Trader
====================
Server-side simulation agent that:
  • Maintains a fake GE account (1M–500M GP budget, 8 slots)
  • Selects trades using the same scoring pipeline as the desktop flipper
  • Simulates buy-fill → sell-fill lifecycle. A fill needs BOTH a trade-through
    (the market traded at or through our limit price after the order was placed)
    AND the volume-based time estimate to have elapsed. Time alone never fills.
  • Records every trade with rich entry features + exit labels → ML training set
  • Tracks cumulative P&L, win rate, approximate Sharpe, and score accuracy
  • Runs forever as a daemon subprocess (see __main__ block)

Terminology quick-map
----------------------
  paper_trades         – individual simulated flip positions
  paper_trader_runs    – one session (one budget allocation)
  status flow          – open → buy_queued → buy_filled → sell_queued → closed
  exit_reason          – target_reached | stop_loss | timeout | buy_unfilled
                         (buy_unfilled = buy offer never traded through before the
                         timeout; no position was held, profit 0, excluded from stats)
"""
from __future__ import annotations

import json
import logging
import math
import os
import signal
import sqlite3
import sys
import time
import threading
from typing import Any, Dict, List, Optional, Tuple

import requests

# ---------------------------------------------------------------------------
# Path bootstrap — lets this module import flipper_utils even when run directly
# ---------------------------------------------------------------------------
_MODULES_DIR = os.path.dirname(os.path.abspath(__file__))
_BASE_DIR = os.path.dirname(_MODULES_DIR)
_FRONTEND_DIR = os.path.join(_BASE_DIR, "frontend")
if _MODULES_DIR not in sys.path:
    sys.path.insert(0, _MODULES_DIR)
if _FRONTEND_DIR not in sys.path:
    sys.path.insert(0, _FRONTEND_DIR)

from flipper_utils import (
    ge_tax,
    choose_prices,
    safe_int,
    calculate_price_stability,
    calculate_confidence,
    estimate_sell_time,
)
from ge_tax import GE_TAX_CAP, ge_tax as ge_tax_named, net_sell  # noqa: E402  (single tax source)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
WIKI_BASE = "https://prices.runescape.wiki/api/v1/osrs"
UA = "RYUREX-PaperTrader/1.0 (paper-trading agent; contact: https://ryurexflipper.bond)"
HEADERS = {"User-Agent": UA}

try:
    from app.backend.runtime_paths import writable_root
except ImportError:
    from runtime_paths import writable_root
DB_FILE = os.path.join(writable_root(_BASE_DIR), "data", "ryurex_flipper.db")
LOGS_DIR = os.environ.get("RYUREX_LOG_DIR") or os.path.join(writable_root(_BASE_DIR), "logs")
os.makedirs(LOGS_DIR, exist_ok=True)

# Scoring filters — intentionally liberal so the agent can explore a wide
# range of items and generate varied training data.
# NOTE: volume data comes from the /1h endpoint (1-hour window). The volume
# floor is "min_vol_1h". The legacy key "min_vol_24h" is still accepted (fleet
# presets and the desktop app send it) and means the same 1h threshold.
# 200 1h-vol ≈ 4 800 daily vol — reasonable mid-tier liquidity floor.
DEFAULT_MIN_VOL_1H = 200
DEFAULT_FILTERS: Dict[str, Any] = {
    "aggr": 0.0,          # 0 = queue near insta prices (step=1 GP away)
    "use_tax": True,
    "min_vol_1h": DEFAULT_MIN_VOL_1H,
    "min_profit_unit": 100,
    "min_roi": 0.3,       # 0.3% minimum net ROI — wide net for training data
    "min_est_profit": None,
    "max_est_profit": None,
    "volume_cap_pct": 0.10,
    "max_data_age_min": 60,
    "n": 500,
}

# GE slot count
MAX_SLOTS = 8

# How long to wait after sell is queued before declaring a fill (in seconds).
# Real formula: qty / hourly_vol * stability_factor * 3600
# Minimum cap: 60 s so fast-turnover items aren't instantly closed.
MIN_FILL_SECONDS = 60

# Stop-loss: if item price drops so that unrealised loss exceeds this fraction of
# invested capital, close the position at current market (simulated).
STOP_LOSS_ROI = -0.05   # -5%

# Timeout: close any position open longer than 24h (4h × 6 cycles safety margin)
POSITION_TIMEOUT_SECS = 24 * 3600

# Hold-to-target style (fleet collector STYLE_HOLD). Enabled per run by filters["hold_target_pct"].
# Buy at the low, hold, sell only at the smallest price whose after-tax value is at least
# buy * (1 + pct). No stop-loss. A held position older than hold_max_secs (counted from the buy fill)
# is dumped at the insta-sell low with exit_reason "timeout". A buy that never trades through still
# cancels after POSITION_TIMEOUT_SECS as buy_unfilled.
HOLD_TARGET_PCT_DEFAULT = 0.05
HOLD_MAX_SECS_DEFAULT = 7 * 86_400


def hold_target_sell_price(buy_price: int, name: Optional[str], target_pct: float) -> int:
    """Smallest sell price p with net_sell(p, name) >= ceil(buy_price * (1 + target_pct)).

    net_sell is non-decreasing in p, and tax is capped, so the answer lies in [T, T + GE_TAX_CAP].
    """
    buy_price = int(buy_price)
    target_net = int(math.ceil(buy_price * (1.0 + float(target_pct)) - 1e-9))
    lo, hi = target_net, target_net + GE_TAX_CAP
    while lo < hi:
        mid = (lo + hi) // 2
        if net_sell(mid, name) >= target_net:
            hi = mid
        else:
            lo = mid + 1
    return lo


def _hold_mode(filters: Dict[str, Any]) -> bool:
    return filters.get("hold_target_pct") is not None


def mark_to_market(trades: List[Dict[str, Any]], latest: Dict[str, Any], now_ts: int) -> Dict[str, Any]:
    """Honest summary of a run's trades: realised closed P&L plus open positions valued at the current
    insta-sell low after tax (unrealised). Queued buys hold no stock and count as zero.

    Returns open_count, held_count, open_unrealised, avg_hold_secs (closed held trades), exit_reason_mix,
    closed_count, closed_profit and total_with_open (realised + unrealised).
    """
    open_count = held = 0
    unreal = 0
    mix: Dict[str, int] = {}
    holds: List[float] = []
    closed_n = closed_profit = 0
    for t in trades:
        status = t.get("status")
        if status == "cancelled":
            continue
        if status == "closed":
            reason = t.get("exit_reason") or ""
            if reason == "buy_unfilled":
                continue
            closed_n += 1
            closed_profit += int(t.get("actual_profit") or 0)
            mix[reason or "unknown"] = mix.get(reason or "unknown", 0) + 1
            start = safe_int(t.get("buy_filled_ts")) or safe_int(t.get("open_ts"))
            if start and t.get("closed_ts"):
                holds.append(float(int(t["closed_ts"]) - start))
            continue
        open_count += 1
        if status == "buy_queued":
            continue
        held += 1
        live = latest.get(str(t.get("item_id")), {}) or {}
        low = safe_int(live.get("low", 0)) or int(t.get("buy_price") or 0)
        unreal += (net_sell(low, t.get("item_name")) - int(t.get("buy_price") or 0)) * int(t.get("qty") or 0)
    return {
        "open_count": open_count,
        "held_count": held,
        "open_unrealised": unreal,
        "avg_hold_secs": (sum(holds) / len(holds)) if holds else None,
        "exit_reason_mix": mix,
        "closed_count": closed_n,
        "closed_profit": closed_profit,
        "total_with_open": closed_profit + unreal,
    }

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
log = logging.getLogger("RYUREX.PaperTrader")
if not log.handlers:
    _h = logging.StreamHandler(sys.stdout)
    _h.setFormatter(logging.Formatter("%(asctime)s [PT] %(levelname)s %(message)s"))
    log.addHandler(_h)
    _fh = logging.FileHandler(os.path.join(LOGS_DIR, "paper_trader.log"), encoding="utf-8")
    _fh.setFormatter(logging.Formatter("%(asctime)s [PT] %(levelname)s %(message)s"))
    log.addHandler(_fh)
    log.setLevel(logging.INFO)


# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------

def _init_paper_tables(conn: sqlite3.Connection) -> None:
    """Create paper-trader tables if they don't exist (idempotent)."""
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS paper_trader_runs (
        id                INTEGER PRIMARY KEY AUTOINCREMENT,
        label             TEXT    NOT NULL DEFAULT '',
        budget_start      INTEGER NOT NULL,
        budget_current    INTEGER NOT NULL,
        budget_reserved   INTEGER NOT NULL DEFAULT 0,
        start_ts          INTEGER NOT NULL,
        last_cycle_ts     INTEGER DEFAULT 0,
        total_trades      INTEGER DEFAULT 0,
        winning_trades    INTEGER DEFAULT 0,
        total_profit      INTEGER DEFAULT 0,
        avg_roi           REAL    DEFAULT 0.0,
        win_rate          REAL    DEFAULT 0.0,
        sharpe_approx     REAL    DEFAULT 0.0,
        roi_stddev        REAL    DEFAULT 0.0,
        cycle_count       INTEGER DEFAULT 0,
        status            TEXT    NOT NULL DEFAULT 'running'
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS paper_trades (
        id                  INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id              INTEGER NOT NULL REFERENCES paper_trader_runs(id),
        item_id             INTEGER NOT NULL,
        item_name           TEXT    NOT NULL,
        slot                INTEGER NOT NULL,

        -- entry prices (insta / limit)
        buy_price           INTEGER NOT NULL,
        sell_price          INTEGER NOT NULL,
        qty                 INTEGER NOT NULL,
        buy_limit           INTEGER DEFAULT 0,

        -- cost breakdown
        budget_used         INTEGER NOT NULL,
        tax                 INTEGER NOT NULL DEFAULT 0,

        -- predicted metrics at entry
        pred_profit_unit    INTEGER NOT NULL,
        pred_roi_pct        REAL    NOT NULL,
        pred_score          REAL    NOT NULL DEFAULT 0,
        confidence          REAL    NOT NULL DEFAULT 0,
        stability           REAL    NOT NULL DEFAULT 0,
        vol_daily           INTEGER NOT NULL DEFAULT 0,

        -- market context at entry (for ML features)
        market_high_entry   INTEGER DEFAULT 0,
        market_low_entry    INTEGER DEFAULT 0,
        spread_entry        INTEGER DEFAULT 0,
        spread_pct_entry    REAL    DEFAULT 0.0,
        vol_ratio_entry     REAL    DEFAULT 0.0,   -- lowVol/highVol
        mid_price_entry     REAL    DEFAULT 0.0,

        -- lifecycle timestamps
        open_ts             INTEGER NOT NULL,
        buy_filled_ts       INTEGER DEFAULT 0,
        sell_queued_ts      INTEGER DEFAULT 0,
        closed_ts           INTEGER DEFAULT 0,

        -- estimated vs actual fill durations (seconds)
        est_buy_fill_secs   REAL    DEFAULT 0,
        est_sell_fill_secs  REAL    DEFAULT 0,
        actual_fill_secs    REAL    DEFAULT 0,  -- buy open → closed

        -- outcome labels (populated on close)
        actual_profit       INTEGER DEFAULT 0,
        actual_roi_pct      REAL    DEFAULT 0.0,
        price_at_close      INTEGER DEFAULT 0,   -- live market_low when closed
        price_delta_pct     REAL    DEFAULT 0.0, -- (close_low - entry_low) / entry_low
        outcome             TEXT    DEFAULT '',  -- 'win' | 'loss' | 'break_even'
        exit_reason         TEXT    DEFAULT '',  -- 'target_reached'|'stop_loss'|'timeout'|'buy_unfilled'

        status              TEXT    NOT NULL DEFAULT 'open'
        -- open → buy_queued → buy_filled → sell_queued → closed
    )
    """)

    # Migrations for DBs created before trade-through fills existed.
    # buy_touch_ts / sell_touch_ts = first time the market was seen trading at or
    # through our buy / sell limit after the order was placed (0 = not yet).
    existing = {r[1] for r in cur.execute("PRAGMA table_info(paper_trades)").fetchall()}
    for col in ("buy_touch_ts", "sell_touch_ts"):
        if col not in existing:
            cur.execute(f"ALTER TABLE paper_trades ADD COLUMN {col} INTEGER DEFAULT 0")

    cur.execute("CREATE INDEX IF NOT EXISTS idx_pt_run  ON paper_trades(run_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_pt_status ON paper_trades(status)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_pt_item ON paper_trades(item_id)")

    conn.commit()
    log.info("Paper trader DB tables ready.")


# ---------------------------------------------------------------------------
# Wiki API helpers
# ---------------------------------------------------------------------------

def _fetch_mapping() -> List[Dict[str, Any]]:
    try:
        r = requests.get(f"{WIKI_BASE}/mapping", headers=HEADERS, timeout=15)
        r.raise_for_status()
        return r.json()
    except Exception as exc:
        log.warning("Failed to fetch mapping: %s", exc)
        return []


def _fetch_latest() -> Dict[str, Any]:
    try:
        r = requests.get(f"{WIKI_BASE}/latest", headers=HEADERS, timeout=15)
        r.raise_for_status()
        return r.json().get("data", {})
    except Exception as exc:
        log.warning("Failed to fetch latest: %s", exc)
        return {}


def _fetch_1h() -> Dict[str, Any]:
    try:
        r = requests.get(f"{WIKI_BASE}/1h", headers=HEADERS, timeout=15)
        r.raise_for_status()
        return r.json().get("data", {})
    except Exception as exc:
        log.warning("Failed to fetch 1h: %s", exc)
        return {}


def _normalized_volume_cap_pct(filters: Dict[str, Any]) -> float:
    try:
        raw = float(filters.get("volume_cap_pct", 0.10) or 0.10)
    except Exception:
        raw = 0.10
    return min(1.0, max(0.01, raw))


def _calculate_paper_qty(
    volume: int,
    buy_limit: int,
    buy_price: int,
    bank: int,
    volume_cap_pct: float,
) -> int:
    """Paper-trader sizing with configurable 1h-volume participation cap."""
    if buy_price <= 0 or buy_limit <= 0:
        return 0
    vol_cap = max(1, int(volume * volume_cap_pct))
    budget_cap = max(1, bank // buy_price)
    return max(1, min(vol_cap, budget_cap, buy_limit))


def _passes_paper_price_profit_filters(
    filters: Dict[str, Any],
    buy: int,
    sell: int,
    profit_unit: int,
    roi_pct: float,
    est_profit: int,
) -> bool:
    if filters.get("min_buy_price") is not None and buy < int(filters["min_buy_price"]):
        return False
    if filters.get("max_buy_price") is not None and buy > int(filters["max_buy_price"]):
        return False
    if filters.get("min_sell_price") is not None and sell < int(filters["min_sell_price"]):
        return False
    if filters.get("max_sell_price") is not None and sell > int(filters["max_sell_price"]):
        return False
    if filters.get("min_profit_unit") is not None and profit_unit < int(filters["min_profit_unit"]):
        return False
    if filters.get("max_profit_unit") is not None and profit_unit > int(filters["max_profit_unit"]):
        return False
    if filters.get("min_roi") is not None and roi_pct < float(filters["min_roi"]):
        return False
    if filters.get("max_roi") is not None and roi_pct > float(filters["max_roi"]):
        return False
    if filters.get("min_est_profit") is not None and est_profit < int(filters["min_est_profit"]):
        return False
    if filters.get("max_est_profit") is not None and est_profit > int(filters["max_est_profit"]):
        return False
    return True


def _format_filter_summary(filters: Dict[str, Any]) -> str:
    min_est_profit = filters.get("min_est_profit")
    min_profit_text = f"{int(min_est_profit):,} GP" if min_est_profit is not None else "none"
    min_ppu = filters.get("min_profit_unit")
    min_ppu_text = f"{int(min_ppu):,}" if min_ppu is not None else "none"
    return (
        f"min_est_profit={min_profit_text} | "
        f"min_roi={float(filters.get('min_roi', 0.0)):.2f}% | "
        f"min_vol_1h={_min_vol_1h(filters):,} | "
        f"min_ppu={min_ppu_text} | "
        f"volume_cap={_normalized_volume_cap_pct(filters) * 100:.0f}%"
    )


# ---------------------------------------------------------------------------
# Scoring helpers (mirrors _build_flip_row without Tkinter dependency)
# ---------------------------------------------------------------------------

def _min_vol_1h(filters: Dict[str, Any]) -> int:
    """1h volume floor. Accepts the new key and the legacy 'min_vol_24h' alias."""
    for key in ("min_vol_1h", "min_vol_24h"):
        if filters.get(key) is not None:
            return max(0, safe_int(filters[key]))
    return DEFAULT_MIN_VOL_1H


def _buy_traded_through(live: Dict[str, Any], buy_price: int, since_ts: int) -> bool:
    """True if an insta-sell trade at or below our buy limit happened after since_ts.

    The wiki ``low`` field is the most recent insta-sell price and ``lowTime`` its
    timestamp. A seller filling our bid shows up there at our price or lower.
    Only the latest trade per poll is visible, so trades between polls that
    later reverted are missed: this errs on the side of fewer fills.
    """
    low = safe_int(live.get("low", 0))
    low_time = safe_int(live.get("lowTime", 0))
    return low > 0 and low <= buy_price and low_time >= since_ts


def _sell_traded_through(live: Dict[str, Any], sell_price: int, since_ts: int) -> bool:
    """True if an insta-buy trade at or above our sell limit happened after since_ts."""
    high = safe_int(live.get("high", 0))
    high_time = safe_int(live.get("highTime", 0))
    return high > 0 and high >= sell_price and high_time >= since_ts


def _score_candidate(
    item: Dict[str, Any],
    latest_row: Dict[str, Any],
    daily_row: Dict[str, Any],
    budget: int,
    filters: Dict[str, Any],
    now_ts: int,
) -> Optional[Dict[str, Any]]:
    """Return a scored candidate dict or None if it fails any filter."""
    iid = int(item.get("id", 0))
    if not item.get("members", False):
        return None
    limit = safe_int(item.get("limit", 0))
    if limit <= 0:
        return None

    high = safe_int(latest_row.get("high"))
    low  = safe_int(latest_row.get("low"))
    if not (high > 0 and low > 0 and high > low):
        return None

    # Freshness gate
    max_age_sec = filters.get("max_data_age_min", 30) * 60
    low_time  = safe_int(latest_row.get("lowTime",  0))
    high_time = safe_int(latest_row.get("highTime", 0))
    if max_age_sec > 0 and low_time and high_time:
        if (now_ts - low_time) > max_age_sec or (now_ts - high_time) > max_age_sec:
            return None

    aggr = filters.get("aggr", 0.0)
    buy, sell = choose_prices(low, high, aggr)
    if sell <= buy:
        return None

    if _hold_mode(filters):
        # Hold-to-target: the sell limit is set by the target profit after tax, not by today's high.
        name = item.get("name")
        sell = hold_target_sell_price(buy, name, float(filters["hold_target_pct"]))
        tax = ge_tax_named(sell, name)
    else:
        tax = ge_tax(sell) if filters.get("use_tax", True) else 0
    profit_unit = sell - buy - tax
    if profit_unit < filters.get("min_profit_unit", 200):
        return None

    vol_low  = safe_int(daily_row.get("lowPriceVolume",  0))
    vol_high = safe_int(daily_row.get("highPriceVolume", 0))
    vol = min(vol_low, vol_high) if (vol_low and vol_high) else max(vol_low, vol_high)
    if vol < _min_vol_1h(filters):
        return None
    # Optional 1h volume ceiling (fleet collector "Low volume / high price" style).
    if filters.get("max_vol_1h") is not None and vol > safe_int(filters["max_vol_1h"]):
        return None

    stability  = calculate_price_stability(high, low)
    confidence = calculate_confidence(vol, high, low)
    # Optional cap on the share of the free cash one flip may use (sizing rule: 10-20%).
    bank = budget
    if filters.get("max_flip_budget_pct"):
        bank = max(1, int(budget * min(1.0, max(0.01, float(filters["max_flip_budget_pct"])))))
    qty = _calculate_paper_qty(vol, limit, buy, bank, _normalized_volume_cap_pct(filters))
    # Optional hard quantity cap (fleet collector low-volume style buys only a few items).
    if filters.get("max_qty"):
        qty = min(qty, max(1, safe_int(filters["max_qty"])))
    if qty <= 0 or buy * qty > budget:
        return None

    est_profit = profit_unit * qty
    roi_pct    = (est_profit / (buy * qty)) * 100 if buy * qty > 0 else 0.0
    if not _passes_paper_price_profit_filters(filters, buy, sell, profit_unit, roi_pct, est_profit):
        return None
    # Optional floor on the profit of one full GE buy limit (fleet collector high-volume style).
    if filters.get("min_profit_per_limit") is not None and profit_unit * limit < int(filters["min_profit_per_limit"]):
        return None

    score = profit_unit * qty * (1.0 + min(1.0, roi_pct / 20.0))

    # Volume ratio (buy pressure indicator)
    vol_ratio = (vol_low / vol_high) if vol_high > 0 else 1.0

    # Estimated fill times (seconds).
    # vol comes from the /1h endpoint — it IS the hourly volume already.
    # Do NOT divide by 24; that was designed for daily-volume data.
    hourly_vol = max(float(vol), 1.0)
    stab_factor = 1.0 + (1.0 - stability)
    est_buy_fill_secs  = max(MIN_FILL_SECONDS, (qty / hourly_vol) * stab_factor * 3600.0)
    est_sell_fill_secs = max(MIN_FILL_SECONDS, (qty / hourly_vol) * stab_factor * 3600.0)

    return {
        "item_id":            iid,
        "item_name":          item.get("name", str(iid)),
        "buy_price":          buy,
        "sell_price":         sell,
        "buy_limit":          limit,
        "qty":                qty,
        "budget_used":        buy * qty,
        "tax":                tax,
        "pred_profit_unit":   profit_unit,
        "pred_roi_pct":       roi_pct,
        "pred_score":         score,
        "confidence":         confidence,
        "stability":          stability,
        "vol_daily":          vol,
        # market context features
        "market_high_entry":  high,
        "market_low_entry":   low,
        "spread_entry":       high - low,
        "spread_pct_entry":   round((high - low) / low * 100, 4) if low > 0 else 0.0,
        "vol_ratio_entry":    round(vol_ratio, 4),
        "mid_price_entry":    (high + low) / 2.0,
        # fill estimates
        "est_buy_fill_secs":  est_buy_fill_secs,
        "est_sell_fill_secs": est_sell_fill_secs,
    }


# ---------------------------------------------------------------------------
# PaperTrader class
# ---------------------------------------------------------------------------

class _NoLock:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


_NO_LOCK = _NoLock()


class ItemClaims:
    """Shared between fleets in one process: an item traded by one fleet is off limits to the others.

    ``window_secs`` is how long a fleet keeps its claim after it last opened the item (default 7 days, the
    proven rule's freshness window), so each item's evidence comes from a single fleet.
    """

    def __init__(self, window_secs: int = 7 * 86_400) -> None:
        self.lock = threading.Lock()
        self.run_ids: List[int] = []
        self.window_secs = int(window_secs)


class PaperTrader:
    """
    Autonomous paper-trading agent.

    Parameters
    ----------
    budget_gp : int
        Starting GP (1_000_000 to 500_000_000).
    label : str
        Human-readable session label.
    db_path : str
        Path to the SQLite database file.
    cycle_interval : int
        Seconds between scan cycles (default 300 = 5 min).
    filters : dict | None
        Override default scoring filters.
    run_id : int | None
        Resume an existing run by ID instead of creating a new one.
    """

    def __init__(
        self,
        budget_gp: int = 50_000_000,
        label: str = "",
        db_path: str = DB_FILE,
        cycle_interval: int = 300,
        filters: Optional[Dict[str, Any]] = None,
        run_id: Optional[int] = None,
    ) -> None:
        self.budget_gp       = max(1_000_000, min(budget_gp, 500_000_000))
        self.label           = label or f"run_{int(time.time())}"
        self.db_path         = db_path
        self.cycle_interval  = cycle_interval
        self.filters         = {**DEFAULT_FILTERS, **(filters or {})}
        self.filters["volume_cap_pct"] = _normalized_volume_cap_pct(self.filters)
        self._stop_flag      = threading.Event()

        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30.0)
        self.conn.row_factory = sqlite3.Row
        _init_paper_tables(self.conn)

        if run_id is not None:
            self.run_id = run_id
            log.info("Resuming paper trader run #%d", run_id)
        else:
            self.run_id = self._create_run()
            log.info(
                "New paper trader run #%d | budget=%s GP | label=%s",
                self.run_id,
                f"{self.budget_gp:,}",
                self.label,
            )

    # ------------------------------------------------------------------
    # Run record management
    # ------------------------------------------------------------------

    def _create_run(self) -> int:
        cur = self.conn.cursor()
        cur.execute(
            """INSERT INTO paper_trader_runs
               (label, budget_start, budget_current, budget_reserved, start_ts, status)
               VALUES (?,?,?,0,?,'running')""",
            (self.label, self.budget_gp, self.budget_gp, int(time.time())),
        )
        self.conn.commit()
        return cur.lastrowid  # type: ignore[return-value]

    def _get_run(self) -> sqlite3.Row:
        cur = self.conn.cursor()
        cur.execute("SELECT * FROM paper_trader_runs WHERE id=?", (self.run_id,))
        return cur.fetchone()

    def _update_run(self, **kwargs: Any) -> None:
        if not kwargs:
            return
        sets  = ", ".join(f"{k}=?" for k in kwargs)
        vals  = list(kwargs.values()) + [self.run_id]
        self.conn.execute(f"UPDATE paper_trader_runs SET {sets} WHERE id=?", vals)
        self.conn.commit()

    # ------------------------------------------------------------------
    # Available budget / slot arithmetic
    # ------------------------------------------------------------------

    def _available_budget(self) -> int:
        run = self._get_run()
        return int(run["budget_current"]) - int(run["budget_reserved"])

    def _open_slot_count(self) -> int:
        cur = self.conn.cursor()
        cur.execute(
            "SELECT COUNT(*) FROM paper_trades WHERE run_id=? AND status NOT IN ('closed','cancelled')",
            (self.run_id,),
        )
        return cur.fetchone()[0]

    def _used_slots(self) -> List[int]:
        cur = self.conn.cursor()
        cur.execute(
            "SELECT slot FROM paper_trades WHERE run_id=? AND status NOT IN ('closed','cancelled')",
            (self.run_id,),
        )
        return [r[0] for r in cur.fetchall()]

    def _next_free_slot(self) -> Optional[int]:
        used = set(self._used_slots())
        for s in range(1, MAX_SLOTS + 1):
            if s not in used:
                return s
        return None

    def _item_blocked(self, item_id: int, now: int) -> bool:
        """Return True if this item cannot be bought right now.

        Two conditions block a new buy:
        1. An active (non-closed) position already exists — no stacking same
           item across multiple slots.
        2. Any buy offer was placed within the last 4 hours — the GE buy-limit
           window has not yet reset (per §2 / §15: 4h rolling buy-limit cycle).
        """
        cur = self.conn.cursor()
        # Block: active trade exists
        cur.execute(
            """SELECT 1 FROM paper_trades
               WHERE run_id=? AND item_id=?
               AND status NOT IN ('closed','cancelled')
               LIMIT 1""",
            (self.run_id, item_id),
        )
        if cur.fetchone():
            return True
        # Block: another fleet in the same group owns this item (traded it within the claim window).
        claims = getattr(self, "shared_claims", None)
        if claims is not None:
            others = [r for r in claims.run_ids if r != self.run_id]
            if others:
                marks = ",".join("?" * len(others))
                cur.execute(
                    f"""SELECT 1 FROM paper_trades
                        WHERE run_id IN ({marks}) AND item_id=?
                        AND (status NOT IN ('closed','cancelled') OR open_ts > ?)
                        LIMIT 1""",
                    (*others, item_id, now - claims.window_secs),
                )
                if cur.fetchone():
                    return True
        # Block: buy-limit window still active (last open_ts within 4h)
        four_hours_ago = now - 4 * 3600
        cur.execute(
            """SELECT 1 FROM paper_trades
               WHERE run_id=? AND item_id=?
               AND open_ts > ?
               LIMIT 1""",
            (self.run_id, item_id, four_hours_ago),
        )
        return cur.fetchone() is not None

    # ------------------------------------------------------------------
    # Trade lifecycle
    # ------------------------------------------------------------------

    def _open_trade(self, candidate: Dict[str, Any], slot: int) -> int:
        now = int(time.time())
        cur = self.conn.cursor()
        cur.execute(
            """INSERT INTO paper_trades (
               run_id, item_id, item_name, slot,
               buy_price, sell_price, qty, buy_limit,
               budget_used, tax,
               pred_profit_unit, pred_roi_pct, pred_score,
               confidence, stability, vol_daily,
               market_high_entry, market_low_entry,
               spread_entry, spread_pct_entry,
               vol_ratio_entry, mid_price_entry,
               open_ts, est_buy_fill_secs, est_sell_fill_secs,
               status
            ) VALUES (
               ?,?,?,?,
               ?,?,?,?,
               ?,?,
               ?,?,?,
               ?,?,?,
               ?,?,
               ?,?,
               ?,?,
               ?,?,?,
               'buy_queued'
            )""",
            (
                self.run_id,
                candidate["item_id"], candidate["item_name"], slot,
                candidate["buy_price"], candidate["sell_price"],
                candidate["qty"], candidate["buy_limit"],
                candidate["budget_used"], candidate["tax"],
                candidate["pred_profit_unit"], candidate["pred_roi_pct"],
                candidate["pred_score"],
                candidate["confidence"], candidate["stability"],
                candidate["vol_daily"],
                candidate["market_high_entry"], candidate["market_low_entry"],
                candidate["spread_entry"], candidate["spread_pct_entry"],
                candidate["vol_ratio_entry"], candidate["mid_price_entry"],
                now,
                candidate["est_buy_fill_secs"], candidate["est_sell_fill_secs"],
            ),
        )
        trade_id = cur.lastrowid
        self.conn.commit()

        # Reserve the capital
        run = self._get_run()
        self._update_run(
            budget_reserved=int(run["budget_reserved"]) + candidate["budget_used"]
        )
        log.info(
            "  OPEN  slot=%d id=%d %s | buy=%d sell=%d qty=%d | est_profit=%s GP",
            slot, trade_id, candidate["item_name"],
            candidate["buy_price"], candidate["sell_price"], candidate["qty"],
            f"{candidate['pred_profit_unit'] * candidate['qty']:,}",
        )
        return trade_id

    def _advance_trade(self, trade: sqlite3.Row, latest: Dict[str, Any]) -> None:
        """Advance a single trade through its lifecycle.

        A limit order fills only when BOTH hold:
          1. trade-through: the market traded at or through our limit price after
             the order was placed (recorded once in buy_touch_ts / sell_touch_ts);
          2. the volume-based fill-time estimate has elapsed.
        Elapsed time alone never fills an order.
        """
        now        = int(time.time())
        trade_id   = trade["id"]
        status     = trade["status"]
        open_ts    = trade["open_ts"]
        live       = latest.get(str(trade["item_id"]), {})
        keys       = trade.keys()
        buy_touch  = safe_int(trade["buy_touch_ts"]) if "buy_touch_ts" in keys else 0
        sell_touch = safe_int(trade["sell_touch_ts"]) if "sell_touch_ts" in keys else 0

        hold_mode = _hold_mode(self.filters)
        if hold_mode and status in ("buy_filled", "sell_queued"):
            # Hold-to-target: held stock is kept up to hold_max_secs from the buy fill, then dumped at low.
            held_since = safe_int(trade["buy_filled_ts"]) or open_ts
            max_hold = safe_int(self.filters.get("hold_max_secs")) or HOLD_MAX_SECS_DEFAULT
            if now - held_since > max_hold:
                self._close_trade(trade, latest, exit_reason="timeout", force_close=True)
                return
        # --- Timeout gate (anything open > 24h) -----------------------------
        elif now - open_ts > POSITION_TIMEOUT_SECS and status != "closed":
            if status == "buy_queued":
                # Buy never filled: cancel the offer, no position was held.
                self._close_trade(trade, latest, exit_reason="buy_unfilled", force_close=True)
            else:
                self._close_trade(trade, latest, exit_reason="timeout", force_close=True)
            return

        # --- buy_queued → buy_filled ----------------------------------------
        if status == "buy_queued":
            if not buy_touch and _buy_traded_through(live, trade["buy_price"], open_ts):
                buy_touch = now
                self.conn.execute(
                    "UPDATE paper_trades SET buy_touch_ts=? WHERE id=?", (now, trade_id)
                )
                self.conn.commit()
            if buy_touch and now - open_ts >= trade["est_buy_fill_secs"]:
                self.conn.execute(
                    "UPDATE paper_trades SET status='buy_filled', buy_filled_ts=? WHERE id=?",
                    (now, trade_id),
                )
                self.conn.commit()
                log.debug("  BUY_FILLED trade=%d %s", trade_id, trade["item_name"])
                status = "buy_filled"  # fall through to sell_queued in same pass
            else:
                return  # still waiting for a trade-through and/or fill time

        # --- buy_filled → sell_queued (instantly queue sell) ----------------
        sell_queued_ts = safe_int(trade["sell_queued_ts"])
        if status == "buy_filled":
            sell_queued_ts = now
            self.conn.execute(
                "UPDATE paper_trades SET status='sell_queued', sell_queued_ts=? WHERE id=?",
                (now, trade_id),
            )
            self.conn.commit()
            status = "sell_queued"

        # --- sell_queued: stop-loss / trade-through + fill time -------------
        if status == "sell_queued":
            if not sell_queued_ts:
                sell_queued_ts = safe_int(trade["buy_filled_ts"]) or open_ts
            elapsed_sell = now - sell_queued_ts
            live_low = safe_int(live.get("low", 0))

            # Stop-loss: insta-sell price fell sharply below our cost (hold-to-target has none)
            if live_low > 0 and not hold_mode:
                unrealised_roi = (live_low - trade["buy_price"]) / trade["buy_price"]
                if unrealised_roi <= STOP_LOSS_ROI:
                    self._close_trade(trade, latest, exit_reason="stop_loss")
                    return

            if not sell_touch and _sell_traded_through(live, trade["sell_price"], sell_queued_ts):
                sell_touch = now
                self.conn.execute(
                    "UPDATE paper_trades SET sell_touch_ts=? WHERE id=?", (now, trade_id)
                )
                self.conn.commit()

            if sell_touch and elapsed_sell >= trade["est_sell_fill_secs"]:
                self._close_trade(trade, latest, exit_reason="target_reached")

    def _exit_tax(self, price: int) -> int:
        return ge_tax(price) if self.filters.get("use_tax", True) else 0

    def _close_trade(
        self,
        trade: sqlite3.Row,
        latest: Dict[str, Any],
        exit_reason: str = "target_reached",
        force_close: bool = False,
    ) -> None:
        now      = int(time.time())
        trade_id = trade["id"]
        qty      = trade["qty"]

        live     = latest.get(str(trade["item_id"]), {})
        live_low = safe_int(live.get("low", 0))

        if exit_reason == "buy_unfilled":
            # Offer cancelled before any fill: nothing bought, nothing sold.
            price_at_close = 0
            actual_profit  = 0
        elif exit_reason == "target_reached":
            # Sell limit traded through: filled at our limit sell price
            price_at_close = trade["sell_price"]
            actual_profit  = (
                trade["sell_price"] * qty
                - trade["buy_price"] * qty
                - trade["tax"] * qty
            )
        else:
            # stop_loss / timeout: dump into the bid. An instant exit on the GE
            # sells at the insta-sell (low) price, never the spread midpoint.
            # No live price: assume we get our cost back, minus tax.
            price_at_close = live_low if live_low > 0 else trade["buy_price"]
            exit_tax = (ge_tax_named(price_at_close, trade["item_name"]) if _hold_mode(self.filters)
                        else self._exit_tax(price_at_close))
            actual_profit  = (
                price_at_close * qty
                - trade["buy_price"] * qty
                - exit_tax * qty
            )

        entry_invest   = trade["buy_price"] * trade["qty"]
        actual_roi_pct = (actual_profit / entry_invest * 100) if entry_invest > 0 else 0.0

        # Market price delta since entry
        entry_low      = trade["market_low_entry"] or trade["buy_price"]
        price_delta    = (live_low - entry_low) / entry_low * 100 if entry_low > 0 and live_low > 0 else 0.0

        if exit_reason == "buy_unfilled":
            outcome = "no_fill"
        else:
            outcome = "win" if actual_profit > 0 else ("loss" if actual_profit < 0 else "break_even")
        actual_fill_secs = float(now - trade["open_ts"])

        self.conn.execute(
            """UPDATE paper_trades SET
               status='closed', closed_ts=?,
               actual_profit=?, actual_roi_pct=?,
               price_at_close=?, price_delta_pct=?,
               outcome=?, exit_reason=?,
               actual_fill_secs=?
               WHERE id=?""",
            (
                now,
                actual_profit, actual_roi_pct,
                price_at_close, round(price_delta, 4),
                outcome, exit_reason,
                actual_fill_secs,
                trade_id,
            ),
        )
        self.conn.commit()

        # Release capital reservation + update free budget
        run = self._get_run()
        new_reserved = max(0, int(run["budget_reserved"]) - int(trade["budget_used"]))
        new_current  = int(run["budget_current"]) + actual_profit
        self._update_run(budget_reserved=new_reserved, budget_current=new_current)

        log.info(
            "  CLOSE trade=%d %s | profit=%+d GP | roi=%+.2f%% | reason=%s",
            trade_id, trade["item_name"],
            actual_profit, actual_roi_pct,
            exit_reason,
        )

        self._refresh_stats()

    # ------------------------------------------------------------------
    # Stats aggregation
    # ------------------------------------------------------------------

    def _refresh_stats(self) -> None:
        cur = self.conn.cursor()
        cur.execute(
            """SELECT
               COUNT(*) AS n,
               SUM(CASE WHEN outcome='win' THEN 1 ELSE 0 END) AS wins,
               SUM(actual_profit) AS total_profit,
               AVG(actual_roi_pct) AS avg_roi,
               AVG(actual_roi_pct * actual_roi_pct) AS avg_roi_sq
               FROM paper_trades
               WHERE run_id=? AND status='closed'
               AND COALESCE(exit_reason, '') != 'buy_unfilled'""",
            (self.run_id,),
        )
        row = cur.fetchone()
        if not row or not row["n"]:
            return

        n           = row["n"]
        wins        = row["wins"] or 0
        total_pft   = row["total_profit"] or 0
        avg_roi     = row["avg_roi"] or 0.0
        avg_roi_sq  = row["avg_roi_sq"] or 0.0
        roi_var     = max(0.0, avg_roi_sq - avg_roi ** 2)
        roi_std     = math.sqrt(roi_var) if roi_var > 0 else 0.0
        win_rate    = wins / n
        sharpe      = avg_roi / roi_std if roi_std > 0 else 0.0

        self._update_run(
            total_trades=n,
            winning_trades=wins,
            total_profit=total_pft,
            avg_roi=round(avg_roi, 4),
            win_rate=round(win_rate, 4),
            sharpe_approx=round(sharpe, 4),
            roi_stddev=round(roi_std, 4),
        )

    # ------------------------------------------------------------------
    # Main cycle
    # ------------------------------------------------------------------

    def run_cycle(self) -> None:
        """One full scan-and-advance cycle."""
        now     = int(time.time())
        log.info("=== Cycle start (run #%d) ===", self.run_id)

        # 1. Fetch market data
        mapping = _fetch_mapping()
        latest  = _fetch_latest()
        daily   = _fetch_1h()

        if not mapping or not latest:
            log.warning("Market data unavailable — skipping cycle.")
            return

        mapping_map = {int(m["id"]): m for m in mapping if "id" in m}

        # 2. Advance all open positions
        cur = self.conn.cursor()
        cur.execute(
            """SELECT * FROM paper_trades
               WHERE run_id=? AND status NOT IN ('closed','cancelled')
               ORDER BY open_ts""",
            (self.run_id,),
        )
        open_trades = cur.fetchall()
        for trade in open_trades:
            try:
                self._advance_trade(trade, latest)
            except Exception:
                log.exception("Error advancing trade #%d", trade["id"])

        # 3. Open new trades in free slots
        free_slots = MAX_SLOTS - self._open_slot_count()
        # Keep 1–2 slots free as liquidity buffer (per §15 instructions)
        free_slots = max(0, free_slots - 1)
        available  = self._available_budget()

        if free_slots > 0 and available >= 1_000_000:
            candidates = self._score_all(mapping, latest, daily, available, now)
            log.info("  Scored %d candidates (free_slots=%d, avail=%s GP)",
                     len(candidates), free_slots, f"{available:,}")
            opened = 0
            for cand in candidates:
                if opened >= free_slots:
                    break
                slot = self._next_free_slot()
                if slot is None:
                    break
                if cand["budget_used"] > available:
                    continue
                # Block if active trade exists OR 4h GE buy-limit window still active
                claims = getattr(self, "shared_claims", None)
                with (claims.lock if claims is not None else _NO_LOCK):
                    if self._item_blocked(cand["item_id"], now):
                        continue
                    self._open_trade(cand, slot)
                available -= cand["budget_used"]
                opened    += 1

        self._update_run(last_cycle_ts=now, cycle_count=self._get_run()["cycle_count"] + 1)

        run = self._get_run()
        log.info(
            "  Cycle done | budget=%s GP | reserved=%s | open=%d | wins=%d/%d",
            f"{run['budget_current']:,}",
            f"{run['budget_reserved']:,}",
            self._open_slot_count(),
            run["winning_trades"],
            run["total_trades"],
        )

    def _score_all(
        self,
        mapping: List[Dict[str, Any]],
        latest: Dict[str, Any],
        daily: Dict[str, Any],
        available_budget: int,
        now_ts: int,
    ) -> List[Dict[str, Any]]:
        """Score all items and return sorted candidates."""
        results = []
        for item in mapping:
            iid = item.get("id")
            if not iid:
                continue
            l_row = latest.get(str(iid), {})
            d_row = daily.get(str(iid), {})
            cand  = _score_candidate(item, l_row, d_row, available_budget, self.filters, now_ts)
            if cand:
                results.append(cand)
        results.sort(key=lambda x: x["pred_score"], reverse=True)
        return results

    # ------------------------------------------------------------------
    # Run-forever loop
    # ------------------------------------------------------------------

    def run_forever(self) -> None:
        """Block forever, running cycles every `cycle_interval` seconds.
        Catches SIGINT/SIGTERM for clean shutdown."""
        def _handle_stop(sig, frame):
            log.info("Shutdown signal received — stopping paper trader.")
            self._stop_flag.set()
            self._update_run(status="stopped")

        import threading
        if threading.current_thread() is threading.main_thread():
            try:
                signal.signal(signal.SIGINT,  _handle_stop)
                signal.signal(signal.SIGTERM, _handle_stop)
            except ValueError:
                pass

        log.info(
            "Paper trader started | run_id=%d budget=%s GP | interval=%ds",
            self.run_id, f"{self.budget_gp:,}", self.cycle_interval,
        )
        log.info("Paper trader filters | %s", _format_filter_summary(self.filters))

        while not self._stop_flag.is_set():
            try:
                self.run_cycle()
            except Exception:
                log.exception("Unhandled error in run_cycle — continuing.")
            self._stop_flag.wait(self.cycle_interval)

        log.info("Paper trader stopped cleanly.")

    def stop(self) -> None:
        """Signal clean stop (for use when running in a thread)."""
        self._stop_flag.set()
        self._update_run(status="stopped")

    # ------------------------------------------------------------------
    # Public stats snapshot (used by headless_api)
    # ------------------------------------------------------------------

    def get_stats_snapshot(self, latest: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Run summary. Pass ``latest`` (wiki /latest) so open positions are marked to market at the
        insta-sell low after tax; without it held stock is valued at its buy price minus exit tax."""
        run = self._get_run()
        cur = self.conn.cursor()
        cur.execute(
            """SELECT * FROM paper_trades
               WHERE run_id=? ORDER BY open_ts DESC LIMIT 50""",
            (self.run_id,),
        )
        recent_trades = [dict(r) for r in cur.fetchall()]

        cur.execute(
            """SELECT * FROM paper_trades
               WHERE run_id=? AND status NOT IN ('closed','cancelled')""",
            (self.run_id,),
        )
        open_positions = [dict(r) for r in cur.fetchall()]

        cur.execute("SELECT * FROM paper_trades WHERE run_id=?", (self.run_id,))
        mtm = mark_to_market([dict(r) for r in cur.fetchall()], latest or {}, int(time.time()))

        return {
            "run_id":          self.run_id,
            "label":           run["label"],
            "budget_start":    run["budget_start"],
            "budget_current":  run["budget_current"],
            "budget_reserved": run["budget_reserved"],
            "total_trades":    run["total_trades"],
            "winning_trades":  run["winning_trades"],
            "win_rate":        run["win_rate"],
            "avg_roi":         run["avg_roi"],
            "total_profit":    run["total_profit"],
            "sharpe_approx":   run["sharpe_approx"],
            "roi_stddev":      run["roi_stddev"],
            "cycle_count":     run["cycle_count"],
            "status":          run["status"],
            "open_positions":  open_positions,
            "recent_trades":   recent_trades,
            # Honest view: closed win rate alone hides stuck losers.
            "open_count":      mtm["open_count"],
            "held_count":      mtm["held_count"],
            "open_unrealised": mtm["open_unrealised"],
            "avg_hold_secs":   mtm["avg_hold_secs"],
            "exit_reason_mix": mtm["exit_reason_mix"],
            "total_with_open": mtm["total_with_open"],
        }


# ---------------------------------------------------------------------------
# CLI entry-point (runs as `python -m paper_trader` or directly)
# ---------------------------------------------------------------------------

def _parse_env_int(key: str, default: int) -> int:
    try:
        return int(os.environ.get(key, default))
    except (ValueError, TypeError):
        return default


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="RYUREX Paper Trader daemon")
    parser.add_argument("--budget",   type=int,   default=_parse_env_int("PT_BUDGET", 50_000_000),
                        help="Starting budget in GP (default 50M)")
    parser.add_argument("--label",    type=str,   default=os.environ.get("PT_LABEL", ""),
                        help="Run label")
    parser.add_argument("--interval", type=int,   default=_parse_env_int("PT_INTERVAL", 300),
                        help="Cycle interval in seconds (default 300)")
    parser.add_argument("--run-id",   type=int,   default=None,
                        help="Resume an existing run by ID")
    parser.add_argument("--db-path",  type=str,   default=os.environ.get("PT_DB_PATH", DB_FILE),
                        help="SQLite DB path for paper trader data")
    parser.add_argument("--min-vol",  type=int,   default=_parse_env_int("PT_MIN_VOL", 200),
                        help="Minimum 1h-window volume filter (default 200 ≈ 4800 daily)")
    parser.add_argument("--min-roi",  type=float, default=float(os.environ.get("PT_MIN_ROI", "0.3")),
                        help="Minimum ROI %% filter")
    args = parser.parse_args()

    overrides = {
        "min_vol_24h": args.min_vol,
        "min_roi":     args.min_roi,
    }

    agent = PaperTrader(
        budget_gp=args.budget,
        label=args.label or f"paper_{args.budget // 1_000_000}M",
        db_path=args.db_path,
        cycle_interval=args.interval,
        filters=overrides,
        run_id=args.run_id,
    )
    agent.run_forever()
