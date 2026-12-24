"""Group partial fills of one GE offer into one trade for display.

The plugin reports every partial fill of an offer as its own flip, so one sale of 1,500 potions can show as a dozen
rows. Rows with the same item, status, buy and sell price and notes, within PARTIAL_FILL_WINDOW_S of each other, are
shown as one trade with their quantities and profits added up.
"""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

PARTIAL_FILL_WINDOW_S = 30 * 60


def group_partial_fills(rows: Sequence[Sequence[Any]]) -> Tuple[List[Tuple[Any, ...]], Dict[str, List[int]]]:
    """Merge rows (id, name, status, buy, sell, qty, profit_unit, est_profit, roi_pct, notes, ts), newest first.

    Returns (rows, {id of the shown row as str: [every flip id in it]}). The shown row keeps the newest id and time.
    """
    out: List[Tuple[Any, ...]] = []
    groups: Dict[str, List[int]] = {}
    last_ts = 0
    for row in rows:
        rid, name, status, buy, sell, qty, ppu, est, roi, notes, ts = row
        if out:
            last = out[-1]
            same = (last[1], last[2], last[3], last[4], last[9] or "") == (name, status, buy, sell, notes or "")
            if same and abs(last_ts - int(ts or 0)) <= PARTIAL_FILL_WINDOW_S:
                merged_est = None if last[7] is None and est is None else int(last[7] or 0) + int(est or 0)
                out[-1] = (last[0], name, status, buy, sell, int(last[5] or 0) + int(qty or 0), ppu, merged_est, roi,
                           last[9], last[10])
                groups[str(last[0])].append(int(rid))
                last_ts = int(ts or 0)
                continue
        out.append(tuple(row))
        groups[str(rid)] = [int(rid)]
        last_ts = int(ts or 0)
    return out, groups
