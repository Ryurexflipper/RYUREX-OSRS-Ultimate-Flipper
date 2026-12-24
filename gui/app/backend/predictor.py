"""
predictor.py — fills the empty scaffold from OSRS-Market-Predictor-master
Computes RSI-14 + SMA trend labels from price_snapshots → writes momentum_data.
"""
from __future__ import annotations
import logging
import sqlite3
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)

MIN_DATA_POINTS = 14  # minimum rows needed before any signal is emitted


# ---------------------------------------------------------------------------
# Pure signal functions (numpy only, no I/O)
# ---------------------------------------------------------------------------

def compute_rsi(prices: np.ndarray, period: int = 14) -> float:
    """Wilder RSI over the trailing `period` candles. Returns -1.0 if insufficient data."""
    if len(prices) < period + 1:
        return -1.0
    deltas   = np.diff(prices[-(period + 1):]).astype(float)
    gains    = np.where(deltas > 0,  deltas, 0.0)
    losses   = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = float(np.mean(gains))
    avg_loss = float(np.mean(losses))
    if avg_loss == 0.0:
        return 100.0
    return 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))


def compute_sma(prices: np.ndarray, window: int) -> Optional[float]:
    """Simple moving average over the last `window` prices, or None."""
    if len(prices) < window:
        return None
    return float(np.mean(prices[-window:]))


def label_trend(sma_fast: Optional[float], sma_slow: Optional[float]) -> str:
    """
    SMA-7 vs SMA-14 comparison with 0.5 % noise threshold.
    Returns 'bullish', 'bearish', or 'sideways'.
    """
    if sma_fast is None or sma_slow is None or sma_slow == 0:
        return "sideways"
    diff_pct = (sma_fast - sma_slow) / sma_slow * 100.0
    if diff_pct >  0.5:
        return "bullish"
    if diff_pct < -0.5:
        return "bearish"
    return "sideways"


def price_change_pct(prices: np.ndarray, lookback: int = 14) -> float:
    """% change from `lookback` candles ago to the most-recent candle."""
    if len(prices) < lookback + 1:
        return 0.0
    old = float(prices[-(lookback + 1)])
    new = float(prices[-1])
    return 0.0 if old == 0.0 else (new - old) / old * 100.0


# ---------------------------------------------------------------------------
# DB-aware computation — reads price_snapshots, writes momentum_data
# ---------------------------------------------------------------------------

def compute_momentum_signals(
    item_id: int,
    item_name: str,
    conn: sqlite3.Connection,
) -> bool:
    """
    Load sell_price series for one item from price_snapshots, compute RSI-14
    and SMA-7/14 trend label, then persist results to momentum_data.
    Returns True on success, False if insufficient data.
    """
    try:
        cur = conn.cursor()
        cur.execute(
            # the newest 200 prices, oldest first
            """SELECT sell_price FROM (SELECT id, sell_price FROM price_snapshots WHERE item_id = ?
               ORDER BY id DESC LIMIT 200) ORDER BY id ASC""",
            (item_id,),
        )
        rows = cur.fetchall()
        if len(rows) < MIN_DATA_POINTS:
            return False

        prices = np.array([r[0] for r in rows], dtype=float)
        rsi    = compute_rsi(prices)
        trend  = label_trend(compute_sma(prices, 7), compute_sma(prices, 14))
        pct    = price_change_pct(prices)

        cur.execute(
            """INSERT OR REPLACE INTO momentum_data
               (item_id, item_name, rsi_14, price_change_percent,
                volume_change_percent, trend, bull_run, bear_run, last_updated)
               VALUES (?, ?, ?, ?, 0, ?, ?, ?, CURRENT_TIMESTAMP)""",
            (
                item_id, item_name, rsi, pct, trend,
                1 if trend == "bullish" else 0,
                1 if trend == "bearish" else 0,
            ),
        )
        conn.commit()
        return True
    except Exception as exc:
        logger.error("predictor: error for %s: %s", item_name, exc)
        return False


def run_all_predictions(conn: sqlite3.Connection) -> int:
    """
    Compute momentum signals for every item that has at least MIN_DATA_POINTS
    rows in price_snapshots. Returns the number of items updated.
    """
    try:
        cur = conn.cursor()
        cur.execute(
            """SELECT item_id, item_name, COUNT(*) FROM price_snapshots
               GROUP BY item_id HAVING COUNT(*) >= ?""",
            (MIN_DATA_POINTS,),
        )
        items = cur.fetchall()
    except Exception as exc:
        logger.error("predictor: run_all_predictions error: %s", exc)
        return 0

    updated = sum(
        1 for iid, iname, _ in items
        if compute_momentum_signals(iid, iname, conn)
    )
    logger.info("predictor: %d momentum signals updated", updated)
    return updated
