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
ARMOUR_SETS = [
    # ── Barrows ────────────────────────────────────────────────────────────
    {"name": "Dharok's set",       "set_id": 4715,  "pieces": [4716, 4718, 4720, 4722]},
    {"name": "Guthan's set",       "set_id": 4723,  "pieces": [4724, 4726, 4728, 4730]},
    {"name": "Ahrim's set",        "set_id": 4707,  "pieces": [4708, 4710, 4712, 4714]},
    {"name": "Karil's set",        "set_id": 4731,  "pieces": [4732, 4734, 4736, 4738]},
    {"name": "Torag's set",        "set_id": 4744,  "pieces": [4745, 4747, 4749, 4751]},
    {"name": "Verac's set",        "set_id": 4752,  "pieces": [4753, 4755, 4757, 4759]},
    # ── GWD ────────────────────────────────────────────────────────────────
    {"name": "Bandos armour set",  "set_id": 13237, "pieces": [11832, 11834, 11836]},
    {"name": "Armadyl armour set", "set_id": 13239, "pieces": [11826, 11828, 11830]},
    # ── Nex armour ─────────────────────────────────────────────────────────
    {"name": "Torva armour set",   "set_id": 31145, "pieces": [26382, 26384, 26386]},
    {"name": "Virtus armour set",  "set_id": 31148, "pieces": [26241, 26243, 26245]},
    # ── Raids / other ──────────────────────────────────────────────────────
    {"name": "Ancestral set",      "set_id": 21049, "pieces": [21018, 21021, 21024]},
    {"name": "Justiciar set",      "set_id": 22331, "pieces": [22326, 22327, 22328]},
    # ── Classic metal ──────────────────────────────────────────────────────
    {"name": "Dragon armour set (lg)", "set_id": 12920, "pieces": [1149, 1115, 1079, 1187]},
    {"name": "Rune armour set (lg)",   "set_id": 11842, "pieces": [1163, 1127, 1079, 1201]},
    {"name": "Rune armour set (sk)",   "set_id": 11840, "pieces": [1163, 1127, 1087, 1201]},
]

# ---------------------------------------------------------------------------
# Godswords  (blade + 3 shards + hilt → assembled GS)
# ---------------------------------------------------------------------------
_BLADE_ID  = 11798
_SHARD_IDS = [11818, 11820, 11822]
GODSWORDS = [
    {"name": "Armadyl Godsword",  "assembled_id": 11802, "hilt_id": 11810},
    {"name": "Bandos Godsword",   "assembled_id": 11804, "hilt_id": 11812},
    {"name": "Saradomin Godsword","assembled_id": 11806, "hilt_id": 11814},
    {"name": "Zamorak Godsword",  "assembled_id": 11808, "hilt_id": 11816},
    {"name": "Ancient Godsword",  "assembled_id": 26233, "hilt_id": 26370},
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


def _set_core_token(set_name: str) -> str:
    token = (set_name or "").strip().lower().split(" ")[0]
    token = token.replace("'s", "")
    return "".join(ch for ch in token if ch.isalnum())


def _is_valid_armour_set_definition(
    set_name: str,
    set_id: int,
    piece_ids: list[int],
    name_map: dict[int, str],
) -> bool:
    set_item_name = str(name_map.get(set_id, "")).lower()
    core = _set_core_token(set_name)

    if not set_item_name or "set" not in set_item_name:
        return False
    if core and core not in set_item_name:
        return False

    for pid in piece_ids:
        pname = str(name_map.get(pid, "")).lower()
        if not pname:
            return False
        if core and core not in pname:
            return False
    return True


# ---------------------------------------------------------------------------
# Main compute function
# ---------------------------------------------------------------------------

def compute_conversions(
    latest: dict[int, dict[str, Any]],
    agg1h: dict[int, dict[str, Any]],
    name_map: dict[int, str],
    blocklist: set[int] | None = None,
) -> list[dict[str, Any]]:
    """
    Compute profit for all defined conversion families.

    Parameters
    ----------
    latest      : {item_id: {high, low, ...}}
    agg1h       : {item_id: {avgHighPrice, avgLowPrice, ...}}
    name_map    : {item_id: display_name}
    blocklist   : set of item IDs to skip

    Returns
    -------
        list of dicts for Sets/Godswords, each containing detailed pricing
        and component breakdown for Conversion Arb overview UI.
    """
    if blocklist is None:
        blocklist = set()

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
        volume_h: int,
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
        profit_hr_k = (profit_unit * max(0, volume_h)) / 1000.0
        results.append({
            "category": category,
            "name": set_name,
            "direction": direction,
            "buy_price": buy_price,
            "sell_price": sell_price,
            "sell_price_net": sell_price_net,
            "volume_h": max(0, volume_h),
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
        if sid in blocklist or any(p in blocklist for p in pieces):
            continue
        if not _is_valid_armour_set_definition(arset["name"], sid, pieces, name_map):
            continue

        set_buy = _get_buy(sid, latest, agg1h)
        set_sell = _get_sell(sid, latest, agg1h)
        set_sell_net = set_sell - _ge_tax(set_sell) if set_sell else 0
        set_buy_vol = _get_buy_vol(sid, agg1h)
        set_sell_vol = _get_sell_vol(sid, agg1h)

        # Direction: Assemble (buy pieces -> sell set)
        piece_buys = [_get_buy(p, latest, agg1h) for p in pieces]
        piece_buy_vols = [_get_buy_vol(p, agg1h) for p in pieces]
        if all(piece_buys) and set_sell:
            buy_price = sum(piece_buys)
            volume_h = min(piece_buy_vols + [set_sell_vol]) if piece_buy_vols else set_sell_vol
            buy_lines = [f"{n(pid)} @ {price:,}" for pid, price in zip(pieces, piece_buys)]
            sell_lines = [f"{n(sid)} @ {set_sell:,} -> {set_sell_net:,} net"]
            _append_row(
                category="Sets",
                set_name=arset["name"],
                direction="Assemble",
                buy_price=buy_price,
                sell_price=set_sell,
                sell_price_net=set_sell_net,
                volume_h=volume_h,
                buy_lines=buy_lines,
                sell_lines=sell_lines,
                component_lines=[f"Set: {n(sid)}", f"Pieces: {', '.join(n(pid) for pid in pieces)}"],
                input_ids=pieces,
                output_id=sid,
            )

        # Direction: Disassemble (buy set → sell pieces)
        piece_sells = [_get_sell(p, latest, agg1h) for p in pieces]
        piece_sell_nets = [ps - _ge_tax(ps) if ps else 0 for ps in piece_sells]
        piece_sell_vols = [_get_sell_vol(p, agg1h) for p in pieces]
        if set_buy and all(piece_sells):
            sell_price_net = sum(piece_sell_nets)
            volume_h = min([set_buy_vol] + piece_sell_vols) if piece_sell_vols else set_buy_vol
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
                volume_h=volume_h,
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
        all_inputs = [_BLADE_ID] + _SHARD_IDS + [hilt]
        if aid in blocklist or any(x in blocklist for x in all_inputs):
            continue

        input_buys = [_get_buy(x, latest, agg1h) for x in all_inputs]
        input_buy_vols = [_get_buy_vol(x, agg1h) for x in all_inputs]
        gs_sell = _get_sell(aid, latest, agg1h)
        gs_sell_net = gs_sell - _ge_tax(gs_sell) if gs_sell else 0
        gs_sell_vol = _get_sell_vol(aid, agg1h)
        if all(input_buys) and gs_sell:
            buy_price = sum(input_buys)
            volume_h = min(input_buy_vols + [gs_sell_vol]) if input_buy_vols else gs_sell_vol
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
                volume_h=volume_h,
                buy_lines=buy_lines,
                sell_lines=sell_lines,
                component_lines=[
                    f"Output: {n(aid)}",
                    f"Blade/Shards/Hilt: {n(_BLADE_ID)}, {n(_SHARD_IDS[0])}, {n(_SHARD_IDS[1])}, {n(_SHARD_IDS[2])}, {n(hilt)}",
                ],
                input_ids=all_inputs,
                output_id=aid,
            )

    return results
