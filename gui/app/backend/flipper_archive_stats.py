from __future__ import annotations

import time
from tkinter import messagebox, simpledialog
from typing import Any, Dict, List

import numpy as np

from flipper_api_notifier import get_json
from flipper_utils import safe_int


def archive_latest_snapshot(self) -> int:
    """
    Archive the current 'latest' snapshot for all items to price_history.
    Returns number of inserted rows (best-effort).
    """
    if not getattr(self, "conn", None):
        return 0
    try:
        ua = "RYUREXUltimateFlipper - ArchiveLatest"
        latest = get_json("latest", ua).get("data", {})
        ts = int(time.time())
        to_insert = []
        for sid, data in latest.items():
            try:
                item_id = int(sid)
                name = self.item_name_map.get(item_id, None) or data.get("name") or None
                low = safe_int(data.get("low"))
                high = safe_int(data.get("high"))
                avg_low = safe_int(data.get("avgLowPrice") or data.get("avg_low") or 0) or None
                avg_high = safe_int(data.get("avgHighPrice") or data.get("avg_high") or 0) or None
                low_vol = safe_int(data.get("lowPriceVolume") or 0) or None
                high_vol = safe_int(data.get("highPriceVolume") or 0) or None
                to_insert.append((item_id, name, ts, low, high, avg_low, avg_high, low_vol, high_vol, "snapshot"))
            except Exception:
                continue
        if not getattr(self, "_db_alive", True):
            return 0
        cur = self.conn.cursor()
        inserted = 0
        for row in to_insert:
            if not getattr(self, "_db_alive", True):
                break
            try:
                cur.execute("""INSERT OR IGNORE INTO price_history
                               (item_id,name,ts,low,high,avg_low,avg_high,low_volume,high_volume,timeframe)
                               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", row)
                if cur.rowcount:
                    inserted += 1
            except Exception:
                continue
        if getattr(self, "_db_alive", True):
            self.conn.commit()
        self.logger.info("Archived latest snapshot rows=%d", inserted)
        return inserted
    except Exception:
        self.logger.exception("Failed to archive latest snapshot")
        return 0


def archive_timeseries(self, item_id: int, timeframe: str = "6h") -> int:
    """
    Fetch timeseries for an item and insert points into price_history.
    Returns number of inserted rows.
    """
    if not getattr(self, "conn", None):
        return 0
    try:
        ua = "RYUREXUltimateFlipper - ArchiveTimeseries"
        ts_resp = get_json(f"timeseries?timestep={timeframe}&id={item_id}", ua)
        points = ts_resp.get("data", []) if isinstance(ts_resp, dict) else []
        cur = self.conn.cursor()
        inserted = 0
        for point in points:
            ts_value = point.get("timestamp") or point.get("ts") or None
            if not ts_value:
                continue
            low = safe_int(point.get("avgLowPrice") or point.get("avg_low") or point.get("avg_buy") or 0) or None
            high = safe_int(point.get("avgHighPrice") or point.get("avg_high") or point.get("avg_sell") or 0) or None
            low_vol = safe_int(point.get("lowPriceVolume") or point.get("low_volume") or 0) or None
            high_vol = safe_int(point.get("highPriceVolume") or point.get("high_volume") or 0) or None
            name = self.item_name_map.get(item_id)
            try:
                cur.execute("""INSERT OR IGNORE INTO price_history
                               (item_id,name,ts,low,high,avg_low,avg_high,low_volume,high_volume,timeframe)
                               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                            (item_id, name, int(ts_value),
                             safe_int(point.get("low") or point.get("lowPrice") or low),
                             safe_int(point.get("high") or point.get("highPrice") or high),
                             low, high, low_vol, high_vol, timeframe))
                if cur.rowcount:
                    inserted += 1
            except Exception:
                continue
        self.conn.commit()
        self.logger.info("Archived timeseries for item=%d timeframe=%s rows=%d", item_id, timeframe, inserted)
        return inserted
    except Exception:
        self.logger.exception("Failed to archive timeseries")
        return 0


def get_price_history(self, item_id: int, since_ts: int = 0, timeframe: str | None = None) -> List[Dict[str, Any]]:
    """Return rows from price_history for an item (optionally filtered by since_ts and timeframe)."""
    if not getattr(self, "conn", None):
        return []
    try:
        cur = self.conn.cursor()
        if timeframe:
            rows = cur.execute(
                "SELECT ts,low,high,avg_low,avg_high,low_volume,high_volume,timeframe FROM price_history WHERE item_id=? AND ts>=? AND timeframe=? ORDER BY ts ASC",
                (item_id, since_ts, timeframe),
            ).fetchall()
        else:
            rows = cur.execute(
                "SELECT ts,low,high,avg_low,avg_high,low_volume,high_volume,timeframe FROM price_history WHERE item_id=? AND ts>=? ORDER BY ts ASC",
                (item_id, since_ts),
            ).fetchall()
        return [{
            "ts": row[0],
            "low": row[1],
            "high": row[2],
            "avg_low": row[3],
            "avg_high": row[4],
            "low_volume": row[5],
            "high_volume": row[6],
            "timeframe": row[7],
        } for row in rows]
    except Exception:
        self.logger.exception("Failed to get price history for %d", item_id)
        return []


def compute_price_summary(self, item_id: int, lookback_hours: int = 24) -> Dict[str, Any]:
    """Compute simple summary metrics (avg price, volatility, pct change) over lookback window (hours)."""
    now_ts = int(time.time())
    since_ts = now_ts - lookback_hours * 3600
    rows = self.get_price_history(item_id, since_ts=since_ts)
    if not rows:
        return {}

    prices = []
    for row in rows:
        if row["low"] and row["high"]:
            prices.append((row["low"] + row["high"]) / 2)

    avg_price = sum(prices) / len(prices) if prices else None
    volatility = np.std(prices) if prices else None
    pct_change = None
    if prices and len(prices) >= 2:
        pct_change = (prices[-1] - prices[0]) / prices[0] * 100 if prices[0] else None
    return {"avg_price": avg_price, "volatility": volatility, "pct_change": pct_change, "samples": len(prices)}


def get_db_stats(self) -> Dict[str, Any]:
    """Get analytics statistics from database: total flips, avg profit, avg ROI, and top items."""
    try:
        if not getattr(self, "conn", None):
            return {"total": 0, "avg_profit": 0, "avg_roi": 0, "top": []}

        cur = self.conn.cursor()
        row = cur.execute("""
            SELECT COUNT(*), AVG(est_profit), AVG(roi_pct)
            FROM flips
        """).fetchone()

        total = row[0] if row and row[0] else 0
        avg_profit = int(row[1]) if row and row[1] else 0
        avg_roi = float(row[2]) if row and row[2] else 0.0

        top_rows = cur.execute("""
            SELECT name, SUM(est_profit) as total_profit, COUNT(*) as flip_count
            FROM flips
            GROUP BY name
            ORDER BY total_profit DESC
            LIMIT 10
        """).fetchall()

        top_items = [{"name": row[0], "total_profit": row[1], "flip_count": row[2]} for row in top_rows]

        return {
            "total": total,
            "avg_profit": avg_profit,
            "avg_roi": avg_roi,
            "top": top_items,
        }
    except Exception as error:
        self.logger.exception("Failed to get DB stats: %s", error)
        return {"total": 0, "avg_profit": 0, "avg_roi": 0, "top": []}


def analytics_archive_latest(self):
    inserted = self.archive_latest_snapshot()
    messagebox.showinfo("Archive Latest", f"Inserted {inserted} snapshot rows into local DB.")
    self.run_analytics_refresh()


def analytics_archive_timeseries_dialog(self):
    item_id = simpledialog.askinteger("Archive Timeseries", "Enter item ID to archive:", minvalue=1)
    if not item_id:
        return
    timeframe = simpledialog.askstring("Timeseries Timestep", "Enter timestep (e.g. 5m,1h,6h,24h):", initialvalue="6h")
    timeframe = timeframe or "6h"
    inserted = self.archive_timeseries(item_id, timeframe)
    messagebox.showinfo("Archive Timeseries", f"Inserted {inserted} rows for item {item_id} ({timeframe}).")
    self.run_analytics_refresh()


def analytics_query_item_history(self):
    item_id = simpledialog.askinteger("Query Item History", "Enter item ID to query:", minvalue=1)
    if not item_id:
        return
    lookback_hours = simpledialog.askinteger("Lookback (hours)", "How many hours lookback?", initialvalue=24, minvalue=1)
    lookback_hours = lookback_hours or 24
    summary = self.compute_price_summary(item_id, lookback_hours=lookback_hours)
    if not summary:
        messagebox.showinfo("Query Result", "No archived data for this item in the given window.")
        return
    pct_str = f"{summary['pct_change']:.2f}%" if summary.get("pct_change") is not None else "N/A"
    txt = (
        f"Item {item_id} - avg price: {int(summary['avg_price']):,} ; volatility: {summary['volatility']:.2f} ; "
        f"pct change: {pct_str} ; samples: {summary['samples']}"
    )
    messagebox.showinfo("Query Result", txt)
