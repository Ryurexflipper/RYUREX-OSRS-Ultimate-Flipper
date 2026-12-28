"""
modules/conversion.py
---------------------
GE item conversion arbitrage for armour sets and godsword assembly/disassembly.

All profits are calculated after the 2% GE tax on the sell side.
"""
from __future__ import annotations

import math
from typing import Any
from app.backend.ge_tax import ge_tax

# ---------------------------------------------------------------------------
# Armour sets  (buy pieces → sell set, OR buy set → sell pieces)
# ---------------------------------------------------------------------------
def _set(name: str, whole: tuple[int, str], *pieces: tuple[int, str]) -> dict:
    """One set. The item names are checked against the price feed, so a wrong id shows nothing."""
    return {"name": name, "set_id": whole[0], "pieces": [i for i, _ in pieces], "items": dict([whole, *pieces])}


ARMOUR_SETS = [
    # Barrows
    _set("Dharok's set", (12877, "Dharok's armour set"),
         (4716, "Dharok's helm"),
         (4720, "Dharok's platebody"),
         (4722, "Dharok's platelegs"),
         (4718, "Dharok's greataxe")),
    _set("Guthan's set", (12873, "Guthan's armour set"),
         (4724, "Guthan's helm"),
         (4728, "Guthan's platebody"),
         (4730, "Guthan's chainskirt"),
         (4726, "Guthan's warspear")),
    _set("Ahrim's set", (12881, "Ahrim's armour set"),
         (4708, "Ahrim's hood"),
         (4712, "Ahrim's robetop"),
         (4714, "Ahrim's robeskirt"),
         (4710, "Ahrim's staff")),
    _set("Karil's set", (12883, "Karil's armour set"),
         (4732, "Karil's coif"),
         (4736, "Karil's leathertop"),
         (4738, "Karil's leatherskirt"),
         (4734, "Karil's crossbow")),
    _set("Torag's set", (12879, "Torag's armour set"),
         (4745, "Torag's helm"),
         (4749, "Torag's platebody"),
         (4751, "Torag's platelegs"),
         (4747, "Torag's hammers")),
    _set("Verac's set", (12875, "Verac's armour set"),
         (4753, "Verac's helm"),
         (4757, "Verac's brassard"),
         (4759, "Verac's plateskirt"),
         (4755, "Verac's flail")),
    # Nex, raids and others
    _set("Torva set", (31145, "Torva armour set"),
         (26382, "Torva full helm"),
         (26384, "Torva platebody"),
         (26386, "Torva platelegs")),
    _set("Virtus set", (31148, "Virtus armour set"),
         (26241, "Virtus mask"),
         (26243, "Virtus robe top"),
         (26245, "Virtus robe bottom")),
    _set("Ancestral set", (21049, "Ancestral robes set"),
         (21018, "Ancestral hat"),
         (21021, "Ancestral robe top"),
         (21024, "Ancestral robe bottom")),
    _set("Justiciar set", (22438, "Justiciar armour set"),
         (22326, "Justiciar faceguard"),
         (22327, "Justiciar chestguard"),
         (22328, "Justiciar legguards")),
    # Metal
    _set("Dragon set (lg)", (21882, "Dragon armour set (lg)"),
         (11335, "Dragon full helm"),
         (21892, "Dragon platebody"),
         (4087, "Dragon platelegs"),
         (21895, "Dragon kiteshield")),
    _set("Rune set (lg)", (13024, "Rune armour set (lg)"),
         (1163, "Rune full helm"),
         (1127, "Rune platebody"),
         (1079, "Rune platelegs"),
         (1201, "Rune kiteshield")),
    _set("Rune set (sk)", (13026, "Rune armour set (sk)"),
         (1163, "Rune full helm"),
         (1127, "Rune platebody"),
         (1093, "Rune plateskirt"),
         (1201, "Rune kiteshield")),
]

# ---------------------------------------------------------------------------
# Godswords  (blade + hilt → godsword; the blade is already made from the shards)
# ---------------------------------------------------------------------------
_BLADE_ID = 11798
GODSWORDS = [
    {"name": f"{god} godsword", "assembled_id": aid, "hilt_id": hilt,
     "items": {aid: f"{god} godsword", _BLADE_ID: "Godsword blade", hilt: f"{god} hilt"}}
    for god, aid, hilt in (("Armadyl", 11802, 11810), ("Bandos", 11804, 11812), ("Saradomin", 11806, 11814),
                           ("Zamorak", 11808, 11816), ("Ancient", 26233, 26370))
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_ge_tax = ge_tax  # shared rule, see app/backend/ge_tax.py


def _get_buy(iid: int, latest: dict, agg1h: dict) -> int:
    """Return the best buy-in price (low/avgLowPrice)."""
    lat = latest.get(iid, {})
    a1  = agg1h.get(iid, {})
    return int(lat.get("low") or a1.get("avgLowPrice") or 0)


def _get_sell(iid: int, latest: dict, agg1h: dict) -> int:
    """Return the best sell-out price (high/avgHighPrice)."""
    lat = latest.get(iid, {})
    a1  = agg1h.get(iid, {})
    return int(lat.get("high") or a1.get("avgHighPrice") or 0)


def _get_buy_vol(iid: int, agg1h: dict) -> int:
    return int(agg1h.get(iid, {}).get("lowPriceVolume") or 0)


def _get_sell_vol(iid: int, agg1h: dict) -> int:
    return int(agg1h.get(iid, {}).get("highPriceVolume") or 0)


def _names_match(items: dict[int, str], name_map: dict[int, str]) -> bool:
    return all(str(name_map.get(iid, "")).lower() == name.lower() for iid, name in items.items())


def _pace(buys: list[int], sells: list[int], agg1h: dict, limits: dict[int, int]) -> tuple[int, float]:
    """Trades in an hour of the least traded part, and how often an hour it can be done with the buy limits too."""
    traded = min([_get_buy_vol(i, agg1h) for i in buys] + [_get_sell_vol(i, agg1h) for i in sells])
    return traded, min([traded] + [limits[i] / 4 for i in buys if limits.get(i, 0) > 0])


# ---------------------------------------------------------------------------
# Main compute function
# ---------------------------------------------------------------------------

def compute_conversions(
    latest: dict[int, dict[str, Any]],
    agg1h: dict[int, dict[str, Any]],
    name_map: dict[int, str],
    blocklist: set[int] | None = None,
    limits: dict[int, int] | None = None,
) -> list[dict[str, Any]]:
    """
    Compute profit for all defined conversion families.

    Parameters
    ----------
    latest      : {item_id: {high, low, ...}}
    agg1h       : {item_id: {avgHighPrice, avgLowPrice, ...}}
    name_map    : {item_id: display_name}
    blocklist   : set of item IDs to skip
    limits      : {item_id: buy limit per 4 hours}; holds back profit per hour

    Returns
    -------
        list of dicts for Sets/Godswords, each containing detailed pricing
        and component breakdown for Conversion Arb overview UI.
    """
    if blocklist is None:
        blocklist = set()
    limits = limits or {}

    results: list[dict[str, Any]] = []

    def n(iid: int) -> str:
        return name_map.get(iid, f"Item {iid}")

    def _append_row(
        category: str,
        set_name: str,
        direction: str,
        buy_price: int,
        sell_price: int,
        sell_price_net: int,
        pace: tuple[int, float],
        buy_lines: list[str],
        sell_lines: list[str],
        component_lines: list[str],
        input_ids: list[int],
        output_id: int,
    ) -> None:
        if buy_price <= 0:
            return
        profit_unit = sell_price_net - buy_price
        roi = (profit_unit / buy_price * 100.0) if buy_price > 0 else 0.0
        volume_h, runs = pace
        profit_hr_k = (profit_unit * runs) / 1000.0
        results.append({
            "category": category,
            "name": set_name,
            "direction": direction,
            "buy_price": buy_price,
            "sell_price": sell_price,
            "sell_price_net": sell_price_net,
            "volume_h": max(0, volume_h),
            "runs": runs,
            "profit_unit": profit_unit,
            "profit_hr_k": round(profit_hr_k, 1),
            "roi_pct": round(roi, 2),
            "buy_lines": buy_lines,
            "sell_lines": sell_lines,
            "component_lines": component_lines,
            "input_ids": input_ids,
            "output_id": output_id,
            "cost": buy_price,
            "revenue": sell_price_net,
            "profit": profit_unit,
            "liquidity": max(0, volume_h),
        })

    # ── Armour sets ───────────────────────────────────────────────────────
    for arset in ARMOUR_SETS:
        sid    = arset["set_id"]
        pieces = arset["pieces"]
        if any(i in blocklist for i in arset["items"]):
            continue
        if not _names_match(arset["items"], name_map):
            continue

        set_buy = _get_buy(sid, latest, agg1h)
        set_sell = _get_sell(sid, latest, agg1h)
        set_sell_net = set_sell - _ge_tax(set_sell) if set_sell else 0

        # Direction: Assemble (buy pieces -> sell set)
        piece_buys = [_get_buy(p, latest, agg1h) for p in pieces]
        if all(piece_buys) and set_sell:
            buy_price = sum(piece_buys)
            buy_lines = [f"{n(pid)} @ {price:,}" for pid, price in zip(pieces, piece_buys)]
            sell_lines = [f"{n(sid)} @ {set_sell:,} -> {set_sell_net:,} net"]
            _append_row(
                category="Sets",
                set_name=arset["name"],
                direction="Assemble",
                buy_price=buy_price,
                sell_price=set_sell,
                sell_price_net=set_sell_net,
                pace=_pace(pieces, [sid], agg1h, limits),
                buy_lines=buy_lines,
                sell_lines=sell_lines,
                component_lines=[f"Set: {n(sid)}", f"Pieces: {', '.join(n(pid) for pid in pieces)}"],
                input_ids=pieces,
                output_id=sid,
            )

        # Direction: Disassemble (buy set → sell pieces)
        piece_sells = [_get_sell(p, latest, agg1h) for p in pieces]
        piece_sell_nets = [ps - _ge_tax(ps, n(p)) if ps else 0 for p, ps in zip(pieces, piece_sells)]
        if set_buy and all(piece_sells):
            sell_price_net = sum(piece_sell_nets)
            buy_lines = [f"{n(sid)} @ {set_buy:,}"]
            sell_lines = [
                f"{n(pid)} @ {gross:,} -> {net:,} net"
                for pid, gross, net in zip(pieces, piece_sells, piece_sell_nets)
            ]
            _append_row(
                category="Sets",
                set_name=arset["name"],
                direction="Disassemble",
                buy_price=set_buy,
                sell_price=sum(piece_sells),
                sell_price_net=sell_price_net,
                pace=_pace([sid], pieces, agg1h, limits),
                buy_lines=buy_lines,
                sell_lines=sell_lines,
                component_lines=[f"Set: {n(sid)}", f"Pieces: {', '.join(n(pid) for pid in pieces)}"],
                input_ids=[sid],
                output_id=pieces[0] if pieces else sid,
            )

    # ── Godsword assembly ─────────────────────────────────────────────────
    for gs in GODSWORDS:
        aid  = gs["assembled_id"]
        hilt = gs["hilt_id"]
        all_inputs = [_BLADE_ID, hilt]
        if any(i in blocklist for i in gs["items"]) or not _names_match(gs["items"], name_map):
            continue

        input_buys = [_get_buy(x, latest, agg1h) for x in all_inputs]
        gs_sell = _get_sell(aid, latest, agg1h)
        gs_sell_net = gs_sell - _ge_tax(gs_sell) if gs_sell else 0
        if all(input_buys) and gs_sell:
            buy_price = sum(input_buys)
            buy_lines = [
                f"{n(iid)} @ {price:,}"
                for iid, price in zip(all_inputs, input_buys)
            ]
            sell_lines = [f"{n(aid)} @ {gs_sell:,} -> {gs_sell_net:,} net"]
            _append_row(
                category="Godswords",
                set_name=gs["name"],
                direction="Assemble",
                buy_price=buy_price,
                sell_price=gs_sell,
                sell_price_net=gs_sell_net,
                pace=_pace(all_inputs, [aid], agg1h, limits),
                buy_lines=buy_lines,
                sell_lines=sell_lines,
                component_lines=[
                    f"Output: {n(aid)}",
                    f"Blade/Hilt: {n(_BLADE_ID)}, {n(hilt)}",
                ],
                input_ids=all_inputs,
                output_id=aid,
            )

    return results
