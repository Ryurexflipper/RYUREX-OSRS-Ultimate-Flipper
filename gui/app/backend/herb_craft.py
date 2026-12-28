"""
modules/herb_craft.py
---------------------
Herb/potion-making and general crafting profit calculator.

Uses item names to resolve IDs from the GE mapping at runtime, so no
hardcoded item IDs are needed — resilient to wiki updates.

Profit formulas (one action of a recipe)
  revenue    = out_qty × (output_sell − tax per item)
  profit     = revenue − sum(in_qty × input_buy), with every ingredient, the vial too
  potions    : profit/dose = profit / doses of the potion that is made
  profit/hr  = profit × actions per hour (in thousands GP), where the actions are held back by
               the speed, by what was traded in the last hour and by a quarter of the buy limits
"""
from __future__ import annotations

from typing import Any
from app.backend.ge_tax import ge_tax

POTION_ACTIONS_PER_HOUR = 2700


# ---------------------------------------------------------------------------
# Recipes, as on the OSRS wiki. Item names match the GE mapping.
# inputs: (amount, item); output: (amount, item)
# ---------------------------------------------------------------------------
def _recipe(name: str, actions_per_hr: int, inputs: tuple, output: tuple) -> dict:
    return {"name": name, "inputs": [n for _, n in inputs], "qtys_in": [q for q, _ in inputs],
            "output": output[1], "qty_out": output[0], "actions_per_hr": actions_per_hr}


def _potion(name: str, herb: str, secondary: str, vial: str = "Vial of water") -> dict:
    return _recipe(name, POTION_ACTIONS_PER_HOUR, ((1, herb), (1, vial), (1, secondary)), (1, f"{name}(3)"))


HERB_POTIONS: list[dict] = [
    _potion("Prayer potion",     "Grimy ranarr weed", "Snape grass"),
    _potion("Super restore",     "Grimy snapdragon",  "Red spiders' eggs"),
    _potion("Saradomin brew",    "Grimy toadflax",    "Crushed nest"),
    _potion("Ranging potion",    "Grimy dwarf weed",  "Wine of Zamorak"),
    _potion("Super strength",    "Grimy kwuarm",      "Limpwurt root"),
    _potion("Super defence",     "Grimy cadantine",   "White berries"),
    _potion("Super attack",      "Grimy irit leaf",   "Eye of newt"),
    _potion("Super energy",      "Grimy avantoe",     "Mort myre fungus"),
    _potion("Magic potion",      "Grimy lantadyme",   "Potato cactus"),
    _potion("Antifire potion",   "Grimy lantadyme",   "Dragon scale dust"),
    _potion("Battlemage potion", "Grimy cadantine",   "Potato cactus", "Vial of blood"),
    _potion("Bastion potion",    "Grimy cadantine",   "Wine of Zamorak", "Vial of blood"),
    _recipe("Super combat potion", POTION_ACTIONS_PER_HOUR,
            ((1, "Grimy torstol"), (1, "Super attack(4)"), (1, "Super strength(4)"), (1, "Super defence(4)")),
            (1, "Super combat potion(4)")),
    _recipe("Stamina potion", POTION_ACTIONS_PER_HOUR,
            ((1, "Super energy(4)"), (4, "Amylase crystal")), (1, "Stamina potion(4)")),
    _recipe("Extended antifire", POTION_ACTIONS_PER_HOUR,
            ((1, "Antifire potion(4)"), (4, "Lava scale shard")), (1, "Extended antifire(4)")),
]

CRAFT_RECIPES: list[dict] = [
    _recipe("Steel cannonballs", 750, ((1, "Steel bar"),), (4, "Steel cannonball")),
    *[_recipe(f"{orb} battlestaff", 1300, ((1, "Battlestaff"), (1, f"{orb} orb")), (1, f"{orb} battlestaff"))
      for orb in ("Earth", "Fire", "Water", "Air")],
    *[_recipe(f"{gem} bolt tips", 1200, ((1, gem),), (qty, f"{gem} bolt tips"))
      for gem, qty in (("Ruby", 12), ("Diamond", 12), ("Dragonstone", 12), ("Onyx", 24))],
    _recipe("Zenyte", 1200, ((1, "Onyx"), (1, "Zenyte shard")), (1, "Zenyte")),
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


def _priced(recipes: list[dict], mapping: list[dict], latest: dict, agg1h: dict | None,
            blocklist: set | None) -> list[tuple[dict, dict]]:
    """(recipe, numbers) for every recipe that has all its prices and no blocked item."""
    agg1h, blocklist = agg1h or {}, blocklist or set()
    ids = _build_name_map(mapping)
    limits = {item.get("id", 0): int(item.get("limit") or 0) for item in mapping}
    found: list[tuple[dict, dict]] = []
    for recipe in recipes:
        inputs = [ids.get(n.lower(), 0) for n in recipe["inputs"]]
        out_id = ids.get(recipe["output"].lower(), 0)
        if not out_id or not all(inputs) or blocklist & {out_id, *inputs}:
            continue
        buys = [_price_buy(i, latest, agg1h) for i in inputs]
        sell = _price_sell(out_id, latest, agg1h)
        if not sell or not all(buys):
            continue
        out_qty = recipe["qty_out"]
        cost = sum(b * q for b, q in zip(buys, recipe["qtys_in"]))
        revenue = (sell - ge_tax(sell, recipe["output"])) * out_qty
        profit = revenue - cost
        traded = min([(agg1h.get(i, {}).get("lowPriceVolume") or 0) / q for i, q in zip(inputs, recipe["qtys_in"])]
                     + [(agg1h.get(out_id, {}).get("highPriceVolume") or 0) / out_qty])
        runs = min([recipe["actions_per_hr"], traded]
                   + [limits[i] / 4 / q for i, q in zip(inputs, recipe["qtys_in"]) if limits[i] > 0])
        found.append((recipe, {
            "input_prices":     buys,
            "sell":             sell,
            "cost":             cost,
            "revenue":          revenue,
            "profit":           profit,
            "roi_pct":          round(profit / cost * 100.0, 2),
            "runs":             runs,
            "traded":           int(traded),
            "profit_per_hr_k":  round(profit * runs / 1000.0, 1),
            "output_id":        out_id,
        }))
    return found


def _ranked(rows: list[dict]) -> list[dict]:
    rows.sort(key=lambda x: (x["profit_per_hr_k"], x["profit"]), reverse=True)
    return rows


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
    Compute potion making profit for every recipe in HERB_POTIONS.

    "grimy" is the first ingredient and "secondary" all the others, so grimy_buy + sec_buy = cost.
    Returns list of dicts sorted by profit_per_hr_k descending.
    """
    results: list[dict] = []
    for recipe, row in _priced(HERB_POTIONS, mapping, latest, agg1h, blocklist):
        first = row["input_prices"][0] * recipe["qtys_in"][0]
        results.append({
            **row,
            "name":             recipe["name"],
            "inputs":           recipe["inputs"],
            "qtys_in":          recipe["qtys_in"],
            "grimy":            recipe["inputs"][0],
            "secondary":        " + ".join(f"{q}x {n}" if q > 1 else n
                                           for n, q in zip(recipe["inputs"][1:], recipe["qtys_in"][1:])),
            "finished":         recipe["output"],
            "grimy_buy":        first,
            "sec_buy":          row["cost"] - first,
            "fin_sell":         row["sell"],
            "profit_per_dose":  round(row["profit"] / int(recipe["output"][-2]), 1),
        })
    return _ranked(results)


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
    return _ranked([{**recipe, **row} for recipe, row in _priced(CRAFT_RECIPES, mapping, latest, agg1h, blocklist)])
