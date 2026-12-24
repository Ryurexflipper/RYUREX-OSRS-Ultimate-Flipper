"""
modules/snipe.py
----------------
Snipe candidates: items sorted by time-since-last-trade (stalest first).

A snipe is a resting buy offer placed below market on items where the GE
order book is so thin that you may be the only buyer in the queue.

Methodology:
  - Volume from /6h divided by 6 gives a stable hourly rate.
  - Last trade timestamp comes from max(highTime, lowTime) in /latest.
  - Items at the GE integer cap (2,147,483,647) are excluded.
  - Sort descending by hours_ago — the longer the silence, the more
    likely your bid is the only one in the book.
"""
from __future__ import annotations

import time

GE_INT_CAP = 2_147_483_647


def compute_snipe_candidates(
    mapping: list[dict],
    latest: dict[int, dict],
    agg6h: dict[int, dict],
    min_price: int = 200_000,
    max_price: int | None = None,
    max_vol_hr: float = 50.0,
    min_hours_ago: float = 0.0,
    top_n: int = 200,
    blocklist: set | None = None,
) -> list[dict]:
    """
    Parameters
    ----------
    mapping     : raw list from /mapping
    latest      : {item_id: {high, highTime, low, lowTime, ...}}
    agg6h       : {item_id: {avgHighPrice, highPriceVolume, avgLowPrice, lowPriceVolume}}
    min_price   : minimum mid-price threshold (default 200k)
    max_price   : optional maximum mid-price cap
    max_vol_hr  : maximum hourly trade volume (lower = rarer items)
    min_hours_ago : only include items not traded for at least N hours
    top_n       : max results to return
    blocklist   : set of item IDs to exclude

    Returns
    -------
    list of dicts sorted by hours_ago descending (stalest first).
    """
    if blocklist is None:
        blocklist = set()

    now = time.time()
    results: list[dict] = []

    for item in mapping:
        iid  = item.get("id")
        name = item.get("name", "")
        limit = item.get("limit") or 0

        if not iid or iid in blocklist:
            continue

        lat = latest.get(iid, {})
        a6  = agg6h.get(iid, {})

        lat_high = lat.get("high")  or a6.get("avgHighPrice")  or 0
        lat_low  = lat.get("low")   or a6.get("avgLowPrice")   or 0

        # Skip GE integer-capped (price is meaningless)
        if lat_high == GE_INT_CAP or lat_low == GE_INT_CAP:
            continue

        mid = (lat_high + lat_low) / 2.0 if (lat_high and lat_low) else 0.0
        if mid < min_price:
            continue
        if max_price is not None and mid > max_price:
            continue

        # Volume: 6h total / 6 → avg hourly rate
        vol_6h = (a6.get("highPriceVolume") or 0) + (a6.get("lowPriceVolume") or 0)
        vol_hr  = vol_6h / 6.0
        if vol_hr > max_vol_hr:
            continue

        # Timestamps
        ht = lat.get("highTime") or 0
        lt = lat.get("lowTime")  or 0
        last_trade_ts = max(ht, lt)
        hours_ago = (now - last_trade_ts) / 3600.0 if last_trade_ts > 0 else 999.0
        if hours_ago < min_hours_ago:
            continue

        spread_pct = (
            (lat_high - lat_low) / lat_low * 100.0 if lat_low > 0 else 0.0
        )

        results.append({
            "iid":           iid,
            "name":          name,
            "last_trade_ts": last_trade_ts,
            "hours_ago":     hours_ago,
            "mid":           mid,
            "high":          lat_high,
            "low":           lat_low,
            "vol_hr":        vol_hr,
            "spread_pct":    spread_pct,
            "limit":         limit,
        })

    results.sort(key=lambda x: x["hours_ago"], reverse=True)
    return results[:top_n]
