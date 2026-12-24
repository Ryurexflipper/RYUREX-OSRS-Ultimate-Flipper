"""Community flips: one global, anonymous list of real flips that users made and the VPS verified.

Source: every user's sync database (``paper_trader_sync/<scope>.db``, table ``tracked_flips``). Users' clients
already send their flips there with their API key (RuneLite plugin offers stream and flip import), so nothing new
is needed on the client side.

A flip is copied only when all of these hold:
  * status ``closed`` and ``leaderboard_ok = 1`` (passed the server's own checks in ``assess_flip_batch``:
    no trade bigger than the buy limit allows, and the batch matches the account's existing history);
  * main game only (no ``(HCW)`` flips), no manual trades, no recipe flips (their inputs cannot be checked);
  * profit for the whole flip after GE tax is at least ``MIN_PROFIT_GP`` (100,000 gp);
  * buy, sell and quantity are positive.

Stored per flip: item, buy price, sell price, quantity, profit per item and for the flip (both after tax), ROI and
the close time. The contributor is a one-way hash of the sync file name, used only to count distinct users and to
de-duplicate; no Discord id, key label or name is stored. All amounts are exact gp.

The table is rebuilt from scratch on every refresh, so a flip a user deletes, or one that loses its verified flag,
disappears on the next refresh.
"""
from __future__ import annotations

import hashlib
import os
import sqlite3
import time
from typing import Dict, Optional

MIN_PROFIT_GP = 100_000

SCHEMA = """
CREATE TABLE IF NOT EXISTS community_flips (
    contributor  TEXT    NOT NULL,
    source_id    INTEGER NOT NULL,
    item_id      INTEGER NOT NULL,
    item_name    TEXT    NOT NULL,
    buy          INTEGER NOT NULL,
    sell         INTEGER NOT NULL,
    qty          INTEGER NOT NULL,
    profit_unit  INTEGER NOT NULL,
    profit_gp    INTEGER NOT NULL,
    roi_pct      REAL    NOT NULL,
    ts           INTEGER NOT NULL,
    PRIMARY KEY (contributor, source_id)
)
"""

_QUERY = """
SELECT source_id, item_id, name, buy, sell, qty, profit_unit, est_profit, roi_pct, ts
FROM tracked_flips
WHERE status = 'closed' AND leaderboard_ok = 1
  AND COALESCE(timeframe, '') != 'recipe'
  AND COALESCE(notes, '') NOT LIKE '%(HCW)%'
  AND COALESCE(notes, '') NOT LIKE '%manual trade%'
  AND buy > 0 AND sell > 0 AND qty > 0 AND est_profit >= ?
"""


def contributor_id(fname: str) -> str:
    return hashlib.sha256(("ryurex-community:" + fname).encode("utf-8")).hexdigest()[:16]


def refresh_community_flips(sync_dir: str, out_db: str, min_profit_gp: int = MIN_PROFIT_GP,
                            now_ts: Optional[int] = None) -> Dict[str, int]:
    """Rebuild ``community_flips`` in ``out_db`` from every user DB in ``sync_dir``. Returns counts."""
    now_ts = int(now_ts or time.time())
    rows = []
    users = 0
    if os.path.isdir(sync_dir):
        for fname in sorted(os.listdir(sync_dir)):
            if not fname.endswith(".db"):
                continue
            path = os.path.join(sync_dir, fname)
            try:
                with sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5.0) as conn:
                    has = conn.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='tracked_flips'").fetchone()
                    if not has:
                        continue
                    cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(tracked_flips)").fetchall()}
                    if "leaderboard_ok" not in cols:
                        continue
                    found = conn.execute(_QUERY, (int(min_profit_gp),)).fetchall()
            except sqlite3.Error:
                continue
            if not found:
                continue
            users += 1
            cid = contributor_id(fname)
            for sid, iid, name, buy, sell, qty, pu, profit, roi, ts in found:
                rows.append((cid, int(sid), int(iid or 0), str(name or f"Item {iid}"), int(buy), int(sell), int(qty),
                             int(pu or 0), int(profit or 0), float(roi or 0.0), int(ts or 0)))
    os.makedirs(os.path.dirname(out_db) or ".", exist_ok=True)
    with sqlite3.connect(out_db, timeout=30) as conn:
        conn.execute(SCHEMA)
        conn.execute("DELETE FROM community_flips")
        conn.executemany("INSERT OR REPLACE INTO community_flips VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
        conn.execute("CREATE TABLE IF NOT EXISTS community_flips_meta (k TEXT PRIMARY KEY, v INTEGER)")
        conn.executemany("INSERT OR REPLACE INTO community_flips_meta VALUES (?, ?)",
                         [("updated_at", now_ts), ("flips", len(rows)), ("users", users)])
        conn.commit()
    return {"flips": len(rows), "users": users}
