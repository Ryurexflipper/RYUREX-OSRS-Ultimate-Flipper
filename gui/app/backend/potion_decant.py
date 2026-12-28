"""Potion decanting routes for the Intelligence page.

A potion is a pool of doses. Decanting (free, at the Grand Exchange) keeps the total number of doses, so 4 of the
(3) potion hold the same 12 doses as 3 of the (4) potion. Any dose can be bought and any dose sold. For each of the
16 (source dose, target dose) routes this module works out what a dose costs, what it pays after Grand Exchange tax,
and how many doses the market and the buy limit allow, for the last 4 hours and for the whole day.

Prices follow the rest of the Intelligence scans: buy at the wiki ``low`` price, sell at the ``high`` price.
Tax is worked out on the one item sold (``ge_tax``: 2 percent rounded down, nothing under 50 gp, 5,000,000 gp cap,
exempt items pay none), so a dearer dose pays more tax and that is inside the net figure.
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence

try:  # package import (engine) and plain import (tests with app/backend on sys.path)
    from app.backend.ge_tax import ge_tax
except ImportError:  # pragma: no cover
    from ge_tax import ge_tax  # type: ignore

DOSES = (1, 2, 3, 4)
VOLUME_SHARE = 0.10          # never plan to trade more than this share of what the market traded
DAY_BUY_LIMIT_CYCLES = 6     # a 4 hour buy limit resets six times a day
DEFAULT_BUY_LIMIT = 2000

_DOSE_NAME = re.compile(r"^(.*)\(([1-4])\)$")
# Items with charges or slices that look like potions by name but cannot be decanted.
_NOT_POTIONS = (
    "necklace", "ring", "amulet", "bracelet", "glory", "skills", "wealth", "passage", "burning", "waterskin",
    "slaughter", "expeditious", "digsite", "flamtaer", "teleport", "pie", "pizza", "cake", "sapling", "seed",
    "olive oil", "sacred oil",
)


def find_potion_families(mapping: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """Group mapping rows into potions that exist in all four doses. Returns [{name, ids{dose: id}, names{dose: name}, limit}]."""
    groups: Dict[str, Dict[int, Mapping[str, Any]]] = {}
    for m in mapping:
        name = str(m.get("name", "") or "")
        hit = _DOSE_NAME.match(name.strip())
        if not hit:
            continue
        base, dose = hit.group(1).strip(), int(hit.group(2))
        if any(w in base.lower() for w in _NOT_POTIONS):
            continue
        groups.setdefault(base, {})[dose] = m
    out: List[Dict[str, Any]] = []
    for base, by_dose in groups.items():
        if not all(d in by_dose for d in DOSES):
            continue
        limits = [int(by_dose[d].get("limit") or 0) for d in DOSES]
        out.append({
            "name": base,
            "ids": {d: int(by_dose[d]["id"]) for d in DOSES},
            "names": {d: str(by_dose[d]["name"]) for d in DOSES},
            "limit": max([x for x in limits if x > 0], default=DEFAULT_BUY_LIMIT),
        })
    return out


def _i(v: Any) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def _vol(feed: Mapping[str, Any], item_id: int, key: str) -> int:
    row = feed.get(str(item_id)) if isinstance(feed, Mapping) else None
    return _i(row.get(key)) if isinstance(row, Mapping) else 0


def dose_snapshot(family: Mapping[str, Any], latest: Mapping[str, Any], six_hour: Mapping[str, Any], day: Mapping[str, Any]) -> Dict[int, Dict[str, Any]]:
    """Per dose: prices, volumes (4 hour = six hour scaled, day = 24 hour) and the buy limit."""
    snap: Dict[int, Dict[str, Any]] = {}
    for d in DOSES:
        iid = family["ids"][d]
        row = latest.get(str(iid)) if isinstance(latest, Mapping) else None
        row = row if isinstance(row, Mapping) else {}
        snap[d] = {
            "dose": d,
            "itemId": iid,
            "name": family["names"][d],
            "buyPrice": _i(row.get("low")),     # what we pay
            "sellPrice": _i(row.get("high")),   # what we receive
            "buyVolume4h": int(round(_vol(six_hour, iid, "lowPriceVolume") * 4.0 / 6.0)),
            "sellVolume4h": int(round(_vol(six_hour, iid, "highPriceVolume") * 4.0 / 6.0)),
            "buyVolumeDay": _vol(day, iid, "lowPriceVolume"),
            "sellVolumeDay": _vol(day, iid, "highPriceVolume"),
            "buyLimit": family["limit"],
        }
    return snap


def _plan(src: Mapping[str, Any], dst: Mapping[str, Any], window: str, share: float) -> Dict[str, Any]:
    """Sized trade for one window ('4h' or 'day'): whole potions on both sides, no leftover doses."""
    s, t = int(src["dose"]), int(dst["dose"])
    limit_units = src["buyLimit"] * (1 if window == "4h" else DAY_BUY_LIMIT_CYCLES)
    buy_vol = src["buyVolume4h"] if window == "4h" else src["buyVolumeDay"]
    sell_vol = dst["sellVolume4h"] if window == "4h" else dst["sellVolumeDay"]
    caps = {
        "limit": limit_units * s,
        "volume (buy side)": int(buy_vol * share) * s,
        "volume (sell side)": int(sell_vol * share) * t,
    }
    limiter = min(caps, key=lambda k: caps[k])
    step = (s * t) // math.gcd(s, t)          # doses that split evenly into both potion sizes
    doses = (caps[limiter] // step) * step
    units_buy, units_sell = doses // s, doses // t
    return {"doses": doses, "unitsBuy": units_buy, "unitsSell": units_sell, "limitedBy": limiter}


def build_routes(snap: Mapping[int, Mapping[str, Any]], names: Optional[Mapping[int, str]] = None, share: float = VOLUME_SHARE) -> List[Dict[str, Any]]:
    """All priced (source dose, target dose) routes, best first by estimated 4 hour profit, then by day profit."""
    routes: List[Dict[str, Any]] = []
    for s in DOSES:
        src = snap[s]
        if src["buyPrice"] <= 0:
            continue
        for t in DOSES:
            dst = snap[t]
            if dst["sellPrice"] <= 0:
                continue
            tax = ge_tax(dst["sellPrice"], dst["name"])
            net_item = dst["sellPrice"] - tax
            cost_dose = src["buyPrice"] / s
            net_dose = net_item / t
            profit_dose = net_dose - cost_dose
            plan4, planD = _plan(src, dst, "4h", share), _plan(src, dst, "day", share)
            route = {
                "from": s, "to": t,
                "buyItemId": src["itemId"], "sellItemId": dst["itemId"],
                "buyPrice": src["buyPrice"], "sellPrice": dst["sellPrice"],
                "taxPerItem": tax, "netPerItem": net_item,
                # one flip = one potion of the target dose sold: what it nets minus what its doses cost
                "profitPerUnit": int(round(net_item - t * cost_dose)),
                "costPerDose": round(cost_dose, 2), "netPerDose": round(net_dose, 2), "profitPerDose": round(profit_dose, 2),
                "roiPct": round(100.0 * profit_dose / cost_dose, 2) if cost_dose > 0 else 0.0,
            }
            for key, plan in (("plan4h", plan4), ("planDay", planD)):
                cost = plan["unitsBuy"] * src["buyPrice"]
                revenue = plan["unitsSell"] * net_item
                route[key] = {
                    **plan, "costGp": cost, "returnGp": revenue, "taxGp": plan["unitsSell"] * tax, "profitGp": revenue - cost,
                }
            routes.append(route)
    routes.sort(key=lambda r: (r["plan4h"]["profitGp"], r["planDay"]["profitGp"]), reverse=True)
    return routes


def best_route(routes: Sequence[Mapping[str, Any]]) -> Optional[Mapping[str, Any]]:
    """Highest estimated 4 hour profit with a positive profit per dose, else None."""
    for r in routes:
        if r["profitPerDose"] > 0 and r["plan4h"]["profitGp"] > 0:
            return r
    return None


def best_single(routes: Sequence[Mapping[str, Any]]) -> Optional[Mapping[str, Any]]:
    """Highest margin per single flip (one potion sold, after tax) among routes the market can actually fill."""
    ok = [r for r in routes if r["profitPerUnit"] > 0 and r["plan4h"]["unitsSell"] > 0]
    return max(ok, key=lambda r: r["profitPerUnit"]) if ok else None


def route_text(r: Mapping[str, Any]) -> str:
    return f"Buy ({r['from']}) @ {r['buyPrice']:,}, decant, sell ({r['to']}) @ {r['sellPrice']:,} (tax {r['taxPerItem']:,} each)"
