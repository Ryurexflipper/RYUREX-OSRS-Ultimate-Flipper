"""
modules/herb_craft.py
---------------------
Herb/potion-making and general crafting profit calculator.

Uses item names to resolve IDs from the GE mapping at runtime, so no
hardcoded item IDs are needed — resilient to wiki updates.

Profit formulas
  Potions  : profit = (finished_sell − 2% tax − grimy_buy − secondary_buy)
             profit/dose = profit / 4  (4-dose output)
             profit/hr   = profit * 2700 actions/hr / 1000  (in thousands GP)
  Crafting : profit = (out_qty × output_sell − tax) − sum(in_qty × input_buy)
             profit/hr   = profit × actions_per_hr / 1000
"""
from __future__ import annotations

import math
from typing import Any
from app.backend.ge_tax import ge_tax

POTION_ACTIONS_PER_HOUR   = 2700   # standard herb → potion (3t alternate)
CRAFTING_ACTIONS_PER_HOUR = 2000   # general crafting baseline

# ---------------------------------------------------------------------------
# Herb → Potion recipes
# ---------------------------------------------------------------------------
# Keys: name, grimy, secondary, finished
# All item names match the OSRS wiki / GE mapping exactly.
HERB_POTIONS: list[dict[str, str]] = [
    {"name": "Prayer potion",         "grimy": "Grimy ranarr weed",  "secondary": "Snape grass",          "finished": "Prayer potion(4)"},
    {"name": "Super restore",         "grimy": "Grimy snapdragon",   "secondary": "Red spiders' eggs",    "finished": "Super restore(4)"},
    {"name": "Saradomin brew",        "grimy": "Grimy toadflax",     "secondary": "Crushed nest",         "finished": "Saradomin brew(4)"},
    {"name": "Ranging potion",        "grimy": "Grimy dwarf weed",   "secondary": "Wine of zamorak",      "finished": "Ranging potion(4)"},
    {"name": "Super strength",        "grimy": "Grimy kwuarm",       "secondary": "Limpwurt root",        "finished": "Super strength(4)"},
    {"name": "Super defence",         "grimy": "Grimy cadantine",    "secondary": "White berries",        "finished": "Super defence(4)"},
    {"name": "Super attack",          "grimy": "Grimy irit leaf",    "secondary": "Eye of newt",          "finished": "Super attack(4)"},
    {"name": "Super energy",          "grimy": "Grimy avantoe",      "secondary": "Mort myre fungus",     "finished": "Super energy(4)"},
    {"name": "Magic potion",          "grimy": "Grimy lantadyme",    "secondary": "Potato cactus",        "finished": "Magic potion(3)"},
    {"name": "Antifire potion",       "grimy": "Grimy lantadyme",    "secondary": "Dragon scale dust",    "finished": "Antifire potion(3)"},
    {"name": "Super combat potion",   "grimy": "Grimy torstol",      "secondary": "Super attack(4)",      "finished": "Super combat potion(3)"},
    {"name": "Stamina potion",        "grimy": "Grimy amylase crystal","secondary": "Super energy(4)",    "finished": "Stamina potion(4)"},
    {"name": "Battlemage potion",     "grimy": "Grimy cadantine",    "secondary": "Potato cactus",        "finished": "Battlemage potion(3)"},
    {"name": "Bastion potion",        "grimy": "Grimy cadantine",    "secondary": "Wine of zamorak",      "finished": "Bastion potion(3)"},
    {"name": "Extended antifire",     "grimy": "Grimy lantadyme",    "secondary": "Antifire potion(4)",   "finished": "Extended antifire(3)"},
]

# ---------------------------------------------------------------------------
# Crafting recipes
# ---------------------------------------------------------------------------
# Keys: name, inputs (list of item names), qtys_in, output (item name),
#       qty_out, actions_per_hr
CRAFT_RECIPES: list[dict] = [
    {
        "name": "Cannonballs",
        "inputs": ["Steel bar"],    "qtys_in": [1],
        "output": "Cannonball",     "qty_out": 4,
        "actions_per_hr": 8400,
    },
    {
        "name": "Earth battlestaff",
        "inputs": ["Battlestaff", "Earth orb"], "qtys_in": [1, 1],
        "output": "Earth battlestaff",          "qty_out": 1,
        "actions_per_hr": 1300,
    },
    {
        "name": "Fire battlestaff",
        "inputs": ["Battlestaff", "Fire orb"],  "qtys_in": [1, 1],
        "output": "Fire battlestaff",           "qty_out": 1,
        "actions_per_hr": 1300,
    },
    {
        "name": "Water battlestaff",
        "inputs": ["Battlestaff", "Water orb"], "qtys_in": [1, 1],
        "output": "Water battlestaff",          "qty_out": 1,
        "actions_per_hr": 1300,
    },
    {
        "name": "Air battlestaff",
        "inputs": ["Battlestaff", "Air orb"],   "qtys_in": [1, 1],
        "output": "Air battlestaff",            "qty_out": 1,
        "actions_per_hr": 1300,
    },
    {
        "name": "Ruby bolt tips",
        "inputs": ["Ruby"],         "qtys_in": [1],
        "output": "Ruby bolt tips", "qty_out": 12,
        "actions_per_hr": 18000,
    },
    {
        "name": "Diamond bolt tips",
        "inputs": ["Diamond"],           "qtys_in": [1],
        "output": "Diamond bolt tips",   "qty_out": 12,
        "actions_per_hr": 18000,
    },
    {
        "name": "Dragonstone bolt tips",
        "inputs": ["Dragonstone"],              "qtys_in": [1],
        "output": "Dragonstone bolt tips",      "qty_out": 12,
        "actions_per_hr": 18000,
    },
    {
        "name": "Onyx bolt tips",
        "inputs": ["Onyx"],         "qtys_in": [1],
        "output": "Onyx bolt tips", "qty_out": 12,
        "actions_per_hr": 18000,
    },
    {
        "name": "Zenyte (unstrung amulet)",
        "inputs": ["Zenyte shard", "Gold bar"],  "qtys_in": [1, 1],
        "output": "Zenyte",                      "qty_out": 1,
        "actions_per_hr": 800,
    },
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_ge_tax = ge_tax  # shared rule, see app/backend/ge_tax.py


def _build_name_map(mapping: list[dict]) -> dict[str, int]:
    """Case-insensitive name → item_id map from /mapping list."""
    return {item.get("name", "").lower(): item.get("id", 0) for item in mapping}


def _price_buy(iid: int, latest: dict, agg1h: dict) -> int:
    lat = latest.get(iid, {})
    a1  = agg1h.get(iid, {})
    return int(lat.get("low") or a1.get("avgLowPrice") or 0)


def _price_sell(iid: int, latest: dict, agg1h: dict) -> int:
    lat = latest.get(iid, {})
    a1  = agg1h.get(iid, {})
    return int(lat.get("high") or a1.get("avgHighPrice") or 0)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compute_herb_profits(
    mapping: list[dict],
    latest: dict[int, dict],
    agg1h: dict[int, dict] | None = None,
    blocklist: set | None = None,
) -> list[dict]:
    """
    Compute herb → potion profit for every recipe in HERB_POTIONS.

    Returns list of dicts sorted by profit_per_hr_k descending.
    """
    if blocklist is None:
        blocklist = set()
    if agg1h is None:
        agg1h = {}

    name_map = _build_name_map(mapping)

    def buy(name: str) -> int:
        iid = name_map.get(name.lower(), 0)
        return _price_buy(iid, latest, agg1h) if iid else 0

    def sell(name: str) -> int:
        iid = name_map.get(name.lower(), 0)
        return _price_sell(iid, latest, agg1h) if iid else 0

    def resolve_id(name: str) -> int:
        return name_map.get(name.lower(), 0)

    results: list[dict] = []
    for recipe in HERB_POTIONS:
        grimy_buy = buy(recipe["grimy"])
        sec_buy   = buy(recipe["secondary"])
        fin_sell  = sell(recipe["finished"])
        fin_id    = resolve_id(recipe["finished"])

        if not grimy_buy or not fin_sell:
            continue
        if fin_id and fin_id in blocklist:
            continue

        action_cost   = grimy_buy + sec_buy
        if action_cost <= 0:
            continue

        # Dose(3) recipes aren't crafted directly — herblore only produces dose(4)
        # potions. Model 3 crafted dose(4) potions decanted into 4 dose(3) potions
        # (same 12 total doses), sold at the dose(3) price.
        is_dose3 = recipe["finished"].endswith("(3)")
        if is_dose3:
            cost    = action_cost * 3
            revenue = fin_sell * 4 - _ge_tax(fin_sell) * 4
        else:
            cost    = action_cost
            revenue = fin_sell - _ge_tax(fin_sell)

        raw_profit      = revenue - cost
        profit_per_dose = raw_profit / 12.0 if is_dose3 else raw_profit / 4.0
        profit_per_hr_k = profit_per_dose * 4.0 * POTION_ACTIONS_PER_HOUR / 1000.0
        roi             = raw_profit / cost * 100.0 if cost > 0 else 0.0

        results.append({
            "name":             recipe["name"],
            "grimy":            recipe["grimy"],
            "secondary":        recipe["secondary"],
            "finished":         recipe["finished"],
            "grimy_buy":        grimy_buy,
            "sec_buy":          sec_buy,
            "fin_sell":         fin_sell,
            "cost":             cost,
            "profit_per_dose":  round(profit_per_dose, 1),
            "profit_per_hr_k":  round(profit_per_hr_k, 1),
            "roi_pct":          round(roi, 2),
            "output_id":        fin_id,
        })

    results.sort(key=lambda x: x["profit_per_hr_k"], reverse=True)
    return results


def compute_craft_profits(
    mapping: list[dict],
    latest: dict[int, dict],
    agg1h: dict[int, dict] | None = None,
    blocklist: set | None = None,
) -> list[dict]:
    """
    Compute crafting profit for every recipe in CRAFT_RECIPES.

    Returns list of dicts sorted by profit_per_hr_k descending.
    """
    if blocklist is None:
        blocklist = set()
    if agg1h is None:
        agg1h = {}

    name_map = _build_name_map(mapping)

    def buy(name: str) -> int:
        iid = name_map.get(name.lower(), 0)
        return _price_buy(iid, latest, agg1h) if iid else 0

    def sell(name: str) -> int:
        iid = name_map.get(name.lower(), 0)
        return _price_sell(iid, latest, agg1h) if iid else 0

    def resolve_id(name: str) -> int:
        return name_map.get(name.lower(), 0)

    results: list[dict] = []
    for recipe in CRAFT_RECIPES:
        input_buys = [buy(n) for n in recipe["inputs"]]
        if any(x == 0 for x in input_buys):
            continue

        out_sell = sell(recipe["output"])
        if not out_sell:
            continue

        out_qty = recipe["qty_out"]
        cost    = sum(b * q for b, q in zip(input_buys, recipe["qtys_in"]))
        if cost <= 0:
            continue

        tax     = _ge_tax(out_sell) * out_qty
        revenue = out_sell * out_qty - tax
        profit  = revenue - cost
        roi     = profit / cost * 100.0 if cost > 0 else 0.0
        ahr     = recipe.get("actions_per_hr", CRAFTING_ACTIONS_PER_HOUR)
        profit_per_hr_k = profit * ahr / 1000.0
        out_id  = resolve_id(recipe["output"])

        results.append({
            "name":             recipe["name"],
            "inputs":           recipe["inputs"],
            "qtys_in":          recipe["qtys_in"],
            "input_prices":     input_buys,
            "output":           recipe["output"],
            "qty_out":          out_qty,
            "actions_per_hr":   ahr,
            "cost":             cost,
            "revenue":          revenue,
            "profit":           profit,
            "roi_pct":          round(roi, 2),
            "profit_per_hr_k":  round(profit_per_hr_k, 1),
            "output_id":        out_id,
        })

    results.sort(key=lambda x: x["profit_per_hr_k"], reverse=True)
    return results
