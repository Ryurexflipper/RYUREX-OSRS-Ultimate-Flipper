"""Body of GET /api/v1/plugin/proven: real flips and simulated flips, kept clearly apart.

Two sources, never mixed into one number:
  * ``actual``: real flips users made and the server verified (``community_flips``, anonymous, at least
    100,000 gp per flip after tax). One verified flip is enough to be listed; the card says how many there were.
  * ``simulated``: items the VPS paper fleets and watchlist tracker proved under the strict rule
    (``proven_flips`` in the fleet DB). Still being tested: a simulator can be wrong.

``both`` returns the two lists one after the other, each row tagged with its source. Simulated rows are hidden when
live prices no longer clear the owner's floor for their style (low volume 100,000 gp per item, high volume
200,000 gp per full buy limit). Amounts are exact gp after GE tax.
"""
from __future__ import annotations

import os
import sqlite3
import time
from typing import Any, Callable, Dict, List, Optional

from app.backend import fleet_collector as fc

SOURCES = ("actual", "simulated", "both")
LIMIT_PER_SOURCE = 50
ACTUAL_MAX_AGE_SECS = 30 * 86_400   # real flips older than 30 days are history, not a current tip

LatestFn = Callable[[], Dict[int, Dict[str, int]]]      # item id -> {"low": .., "high": ..}
MappingFn = Callable[[], Dict[int, Dict[str, Any]]]     # item id -> {"name": .., "limit": ..}


def _ro(path: str) -> Optional[sqlite3.Connection]:
    if not path or not os.path.isfile(path):
        return None
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def _live(item_id: int, latest: Dict[int, Dict[str, int]], name: str) -> Dict[str, int]:
    row = latest.get(int(item_id)) or {}
    low, high = int(row.get("low") or 0), int(row.get("high") or 0)
    margin = fc.net_sell(high, name) - low if (low and high) else 0
    return {"buyNow": low, "sellNow": high, "marginNow": margin}


def actual_items(community_db: str, latest: Dict[int, Dict[str, int]], now_ts: int) -> List[Dict[str, Any]]:
    conn = _ro(community_db)
    if conn is None:
        return []
    try:
        if not _has_table(conn, "community_flips"):
            return []
        rows = conn.execute(
            """SELECT item_id, MAX(item_name) AS name, COUNT(*) AS flips, COUNT(DISTINCT contributor) AS users,
                      ROUND(AVG(buy)) AS avg_buy, ROUND(AVG(sell)) AS avg_sell, ROUND(AVG(qty)) AS avg_qty,
                      ROUND(AVG(profit_gp)) AS avg_profit, SUM(profit_gp) AS net, MAX(ts) AS last_ts
               FROM community_flips WHERE ts >= ? GROUP BY item_id
               ORDER BY users DESC, flips DESC, avg_profit DESC LIMIT ?""",
            (now_ts - ACTUAL_MAX_AGE_SECS, LIMIT_PER_SOURCE),
        ).fetchall()
    finally:
        conn.close()
    out = []
    for r in rows:
        name = str(r["name"])
        out.append({
            "source": "actual", "itemId": int(r["item_id"]), "name": name,
            "flips": int(r["flips"]), "users": int(r["users"]), "wins": int(r["flips"]), "winRate": 1.0,
            "avgBuyGp": int(r["avg_buy"]), "avgSellGp": int(r["avg_sell"]), "avgQty": int(r["avg_qty"]),
            "avgProfitGp": int(r["avg_profit"]), "netGp": int(r["net"]), "lastTs": int(r["last_ts"]),
            **_live(int(r["item_id"]), latest, name),
        })
    return out


def simulated_items(fleet_db: str, latest: Dict[int, Dict[str, int]], mapping: Dict[int, Dict[str, Any]]) -> List[Dict[str, Any]]:
    conn = _ro(fleet_db)
    if conn is None:
        return []
    try:
        if not _has_table(conn, "proven_flips"):
            return []
        rows = conn.execute("SELECT * FROM proven_flips ORDER BY net_gp DESC").fetchall()
    finally:
        conn.close()
    out = []
    for r in rows:
        iid, name = int(r["item_id"]), str(r["item_name"])
        live = _live(iid, latest, name)
        limit = int((mapping.get(iid) or {}).get("limit") or 0)
        styles = [s for s in str(r["styles"]).split(",") if s]
        if live["buyNow"] and not any(fc.passes_style_floor(s, live["marginNow"], limit) for s in styles):
            continue  # live prices no longer clear the floor: hide until they recover
        keys = r.keys()
        out.append({
            "source": "simulated", "itemId": iid, "name": name, "styles": styles,
            "flips": int(r["flips"]), "days": int(r["days"]), "wins": int(r["wins"]),
            "winRate": round(float(r["win_pct"]) / 100.0, 3),
            "avgBuyGp": int(r["avg_buy_gp"]), "avgSellGp": int(r["avg_sell_gp"]), "avgQty": int(r["avg_qty"]),
            "avgProfitGp": int(r["avg_profit_gp"]), "netGp": int(r["net_gp"]), "lastTs": int(r["last_closed_ts"]),
            "tStat": r["t_stat"], "avgHoldSec": int(r["avg_hold_secs"] or 0),
            "fleetFlips": int(r["fleet_flips"]) if "fleet_flips" in keys else 0,
            "trackerFlips": int(r["tracker_flips"]) if "tracker_flips" in keys else 0,
            "candidateSources": [c for c in str(r["candidate_sources"] or "").split(",") if c] if "candidate_sources" in keys else [],
            **live,
        })
        if len(out) >= LIMIT_PER_SOURCE:
            break
    return out


def tracked_count(fleet_db: str) -> int:
    conn = _ro(fleet_db)
    if conn is None:
        return 0
    try:
        return int(conn.execute("SELECT COUNT(*) FROM tracker_items").fetchone()[0]) if _has_table(conn, "tracker_items") else 0
    finally:
        conn.close()


def build_body(source: str, *, fleet_db: str, community_db: str, latest: Dict[int, Dict[str, int]],
               mapping: Dict[int, Dict[str, Any]], now_ts: Optional[int] = None) -> Dict[str, Any]:
    now_ts = int(now_ts or time.time())
    source = source if source in SOURCES else "both"
    actual = actual_items(community_db, latest, now_ts) if source in ("actual", "both") else []
    simulated = simulated_items(fleet_db, latest, mapping) if source in ("simulated", "both") else []
    return {
        "status": "ok",
        "source": source,
        "rule": ("Real flips: made by Ryurex users and verified by the server, at least 100,000 gp profit per flip after "
                 "tax, users stay anonymous. Simulated flips: Ryurex's own paper fleets and tracker, at least 5 flips "
                 "over 3 days, 70% won, still being tested."),
        "actualCount": len(actual),
        "simulatedCount": len(simulated),
        "itemsTracked": tracked_count(fleet_db),
        "itemsProven": len(actual) + len(simulated),
        "evidenceDays": 0.0,
        "items": actual + simulated,
        "generatedAt": now_ts,
    }
