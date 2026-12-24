/**
 * Grand Exchange sales tax, one rule for the whole web app.
 *
 * Rule: 2% of the sale price per item, rounded down. Nothing under 50 gp. Capped at 5,000,000 gp per item.
 * Exempt items pay no tax. The list is the same as the server's (gui/app/backend/ge_tax.py, TAX_EXEMPT_NAMES).
 * Exemptions are by item name, so pass the name when you have it. Without a name nothing is exempt.
 */
export const GE_TAX_MIN_PRICE = 50;
export const GE_TAX_CAP = 5_000_000;

/** Lower-case item names the Grand Exchange does not tax. Keep in step with ge_tax.py. */
export const TAX_EXEMPT_NAMES: ReadonlySet<string> = new Set(
  [
    "Old school bond", "Energy potion(1)", "Energy potion(2)", "Energy potion(3)", "Energy potion(4)",
    "Bronze arrow", "Iron arrow", "Steel arrow", "Bronze dart", "Iron dart", "Steel dart", "Mind rune",
    "Bass", "Bread", "Cake", "Cooked chicken", "Cooked meat", "Herring", "Lobster", "Mackerel", "Meat pie", "Pike",
    "Salmon", "Shrimps", "Tuna",
    "Ardougne teleport", "Camelot teleport", "Civitas illa fortis teleport", "Falador teleport",
    "Kourend castle teleport", "Lumbridge teleport", "Varrock teleport", "Teleport to house",
    "Games necklace(8)", "Ring of dueling(8)",
    "Chisel", "Gardening trowel", "Glassblowing pipe", "Hammer", "Needle", "Pestle and mortar", "Rake", "Saw",
    "Secateurs", "Seed dibber", "Shears", "Spade", "Watering can",
  ].map((n) => n.toLowerCase()),
);

export function isTaxExempt(name: string | null | undefined): boolean {
  return !!name && TAX_EXEMPT_NAMES.has(name.trim().toLowerCase());
}

/** GE tax per item at this sell price. Zero for exempt items when `name` is given. */
export function geTax(sellPrice: number, name?: string | null): number {
  if (name != null && isTaxExempt(name)) return 0;
  if (!(sellPrice >= GE_TAX_MIN_PRICE)) return 0;
  return Math.min(GE_TAX_CAP, Math.floor(sellPrice * 0.02));
}

/** An Old school bond bought on the Grand Exchange must be converted before it can be sold again. */
export const BOND_NAME = "old school bond";

export function isBond(name: string | null | undefined): boolean {
  return !!name && name.trim().toLowerCase() === BOND_NAME;
}

/**
 * What reselling one bought item costs: the GE tax, or for a bond the 10% conversion fee instead. The game takes the
 * fee from the bond's guide price; the sell price stands in for it here. Same rule as resale_cost in ge_tax.py.
 * Use this for flips (buy, then sell). Use geTax for the tax on a sale alone.
 */
export function resaleCost(sellPrice: number, name?: string | null): number {
  if (isBond(name)) return sellPrice > 0 ? Math.floor(sellPrice / 10) : 0;
  return geTax(sellPrice, name);
}
