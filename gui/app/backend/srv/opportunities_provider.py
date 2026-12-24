"""Body of GET /api/v1/opportunities: persistent alert signals, merged per item, read-only.

Sources (all optional; a missing or unreadable file just contributes nothing):
  * ``alert_backtest.json``   per-item verdict from tools/alert_backtest.py (valid alerts only, with hold-out)
  * ``candidate_feed.json``   the bot's persistent-alert list (source weekly/alerts, alert count, last seen)
  * fleet DB                  ``tracker_items`` (pinned / tracking), ``tracker_rejections`` (latest reason),
                              ``proven_flips`` (proven badge)

Live margin is after GE tax (ge_tax via fleet_collector.net_sell), per item, from the engine's latest prices.
The 7-day high/low is never used as a profit. Nothing here is a promise: results are simulated.
"""
from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, List, Optional

from app.backend.srv import proven_provider as pp

ROW_CAP = 200
VERDICT_RANK = {"worth tracking": 1, "noise": 2, "insufficient data": 3}


def _read_json(path: str) -> Any:
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError, TypeError):
        return None


def _int(v: Any, default: int = 0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _backtest(path: str) -> Dict[int, Dict[str, Any]]:
    data = _read_json(path)
    items = data.get("items") if isinstance(data, dict) else None
    out: Dict[int, Dict[str, Any]] = {}
    for e in items if isinstance(items, list) else []:
        if not isinstance(e, dict) or e.get("item_id") is None:
            continue
        ho = e.get("hold_out_latest_30pct") if isinstance(e.get("hold_out_latest_30pct"), dict) else {}
        out[_int(e["item_id"])] = {
            "name": str(e.get("name") or ""),
            "verdict": str(e.get("verdict") or "insufficient data"),
            "validAlerts": _int(e.get("alerts")),
            "closedFlips": _int(e.get("closed_flips")),
            "winRate": e.get("win_rate"),
            "expectancyGp": e.get("expectancy_gp"),
            "holdOutTStat": ho.get("t_stat"),
        }
    return out


def _feed(path: str) -> Dict[int, Dict[str, Any]]:
    data = _read_json(path)
    items = data.get("items") if isinstance(data, dict) else None
    out: Dict[int, Dict[str, Any]] = {}
    for e in items if isinstance(items, list) else []:
        if isinstance(e, dict) and e.get("item_id") is not None:
            out[_int(e["item_id"])] = e
    return out


def _fleet(fleet_db: str) -> Dict[str, Dict[int, Dict[str, Any]]]:
    res: Dict[str, Dict[int, Dict[str, Any]]] = {"tracked": {}, "rejected": {}, "proven": {}}
    conn = pp._ro(fleet_db)
    if conn is None:
        return res
    try:
        if pp._has_table(conn, "tracker_items"):
            cols = {r[1] for r in conn.execute("PRAGMA table_info(tracker_items)")}
            sel = "item_id, item_name" + (", candidate_source" if "candidate_source" in cols else ", NULL AS candidate_source")
            for r in conn.execute(f"SELECT {sel} FROM tracker_items"):
                res["tracked"][int(r["item_id"])] = {"name": r["item_name"], "pinned": bool(r["candidate_source"]),
                                                     "source": r["candidate_source"]}
        if pp._has_table(conn, "tracker_rejections"):
            for r in conn.execute("SELECT item_id, item_name, source, reason FROM tracker_rejections"):
                res["rejected"][int(r["item_id"])] = {"name": r["item_name"], "source": r["source"], "reason": r["reason"]}
        if pp._has_table(conn, "proven_flips"):
            for r in conn.execute("SELECT item_id, item_name FROM proven_flips"):
                res["proven"][int(r["item_id"])] = {"name": r["item_name"]}
    except Exception:
        pass
    finally:
        conn.close()
    return res


def _rank(row: Dict[str, Any]) -> int:
    if row["proven"]:
        return 0
    return VERDICT_RANK.get((row["backtest"] or {}).get("verdict", ""), 4)


def build_body(*, fleet_db: str, backtest_path: str, feed_path: str, latest: Dict[int, Dict[str, int]],
               mapping: Dict[int, Dict[str, Any]], now_ts: Optional[int] = None) -> Dict[str, Any]:
    now_ts = int(now_ts or time.time())
    bt, feed, fleet = _backtest(backtest_path), _feed(feed_path), _fleet(fleet_db)
    # Backtest-only items are listed only with a real verdict: the 'insufficient data' bulk would swamp the list.
    ids = set(feed) | set(fleet["rejected"]) | {i for i, t in fleet["tracked"].items() if t["pinned"]} \
        | {i for i, b in bt.items() if b["verdict"] != "insufficient data"}
    rows: List[Dict[str, Any]] = []
    for iid in ids:
        f, t, rej, b = feed.get(iid), fleet["tracked"].get(iid), fleet["rejected"].get(iid), bt.get(iid)
        # Display name from the item mapping first: alert titles can lack suffixes ("Dragonfruit" for the sapling).
        name = (mapping.get(iid) or {}).get("name") or (t or {}).get("name") or (rej or {}).get("name") \
            or (f or {}).get("name") or (b or {}).get("name") or ""
        if not name:
            continue
        name = str(name)
        live = pp._live(iid, latest, name)
        limit = _int((mapping.get(iid) or {}).get("limit")) or None
        if t:
            status = {"state": "pinned" if t["pinned"] else "tracking", "reason": None}
        elif rej:
            status = {"state": "rejected", "reason": rej["reason"]}
        else:
            status = {"state": "none", "reason": None}
        rows.append({
            "itemId": iid, "name": name,
            "source": str((f or {}).get("source") or (t or {}).get("source") or (rej or {}).get("source") or "alerts"),
            "alertCount": _int((f or {}).get("alert_count")) or None,
            "lastSeenTs": _int((f or {}).get("last_seen_ts")) or None,
            "buyNow": live["buyNow"], "sellNow": live["sellNow"], "marginNow": live["marginNow"],
            "geLimit": limit,
            "backtest": b, "tracker": status, "proven": iid in fleet["proven"],
        })
    rows.sort(key=lambda r: (_rank(r), -(r["alertCount"] or 0), -r["marginNow"], r["name"]))
    rows = rows[:ROW_CAP]
    return {"status": "ok", "count": len(rows), "items": rows, "generatedAt": now_ts,
            "disclaimer": "Persistent alert signals. Not proven unless marked Proven. Simulated results, not financial advice."}
