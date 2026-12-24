"""Single source of truth for Grand Exchange sales tax in the Python backend.

Rule: 2% of the sale price per item, rounded down. Nothing on sales under 50 gp. Capped at 5,000,000 gp per item.
Some items are exempt and pay no tax at all. The exemption list is keyed by item name (lower case) because the
price feed carries names.

Every Python site that works out tax or net profit should import from here instead of defining its own copy.
The plugin (runelite-plugin SessionLog.java) and the web (web/src/lib/geTax.ts) mirror this list. The parity test
gui/tools/test_ge_tax.py fails if they drift apart.
"""

from __future__ import annotations

from typing import Optional

GE_TAX_RATE_PERCENT = 2
GE_TAX_MIN_PRICE = 50
GE_TAX_CAP = 5_000_000

# Items the Grand Exchange does not tax (OSRS Wiki, Grand Exchange page). Names, lower case.
# Keep this list short. Diff it against the wiki now and then.
TAX_EXEMPT_NAMES = frozenset(
    n.lower() for n in [
        "Old school bond", "Energy potion(1)", "Energy potion(2)", "Energy potion(3)", "Energy potion(4)",
        "Bronze arrow", "Iron arrow", "Steel arrow", "Bronze dart", "Iron dart", "Steel dart", "Mind rune",
        "Bass", "Bread", "Cake", "Cooked chicken", "Cooked meat", "Herring", "Lobster", "Mackerel", "Meat pie", "Pike",
        "Salmon", "Shrimps", "Tuna",
        "Ardougne teleport", "Camelot teleport", "Civitas illa fortis teleport", "Falador teleport",
        "Kourend castle teleport", "Lumbridge teleport", "Varrock teleport", "Teleport to house",
        "Games necklace(8)", "Ring of dueling(8)",
        "Chisel", "Gardening trowel", "Glassblowing pipe", "Hammer", "Needle", "Pestle and mortar", "Rake", "Saw",
        "Secateurs", "Seed dibber", "Shears", "Spade", "Watering can",
    ]
)


def is_exempt(name: Optional[str]) -> bool:
    """True when this item name pays no GE tax."""
    return bool(name) and str(name).strip().lower() in TAX_EXEMPT_NAMES


def ge_tax(price: float, name: Optional[str] = None) -> int:
    """GE tax for one sale of one item at ``price``. Zero for exempt items (when ``name`` is given)."""
    if name is not None and is_exempt(name):
        return 0
    if price is None or price < GE_TAX_MIN_PRICE:
        return 0
    return min(int(price) * GE_TAX_RATE_PERCENT // 100, GE_TAX_CAP)


def net_sell(price: float, name: Optional[str] = None) -> int:
    """What you keep per item after tax when you sell at ``price``."""
    return int(price) - ge_tax(price, name)


# An Old school bond bought on the Grand Exchange must be converted before it can be sold again.
BOND_NAME = "old school bond"


def resale_cost(price: float, name: Optional[str] = None) -> int:
    """What reselling one bought item costs: the GE tax, or for a bond the 10% conversion fee instead.

    The game takes the fee from the bond's guide price; the sell price stands in for it here. Same rule as resaleCost
    in web/src/lib/geTax.ts. Use this for flips (buy, then sell), and ge_tax for the tax on a sale alone.
    """
    if name is not None and str(name).strip().lower() == BOND_NAME:
        return max(0, int(price or 0)) // 10
    return ge_tax(price, name)
