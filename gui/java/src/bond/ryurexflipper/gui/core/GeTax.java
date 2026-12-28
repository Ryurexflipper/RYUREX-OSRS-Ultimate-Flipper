package bond.ryurexflipper.gui.core;

import java.util.Locale;
import java.util.Set;
import java.util.stream.Collectors;
import java.util.stream.Stream;

/**
 * Grand Exchange sales tax, the same rules as app/backend/ge_tax.py: 2% of the price per item, rounded down, nothing
 * under 50 gp, at most 5,000,000 gp per item, and no tax at all on the exempt items (known by name).
 */
public final class GeTax {
    private static final long MIN_PRICE = 50, CAP = 5_000_000;
    private static final String BOND = "old school bond";

    private static final Set<String> EXEMPT = Stream.of(
            "Old school bond", "Energy potion(1)", "Energy potion(2)", "Energy potion(3)", "Energy potion(4)",
            "Bronze arrow", "Iron arrow", "Steel arrow", "Bronze dart", "Iron dart", "Steel dart", "Mind rune",
            "Bass", "Bread", "Cake", "Cooked chicken", "Cooked meat", "Herring", "Lobster", "Mackerel", "Meat pie", "Pike",
            "Salmon", "Shrimps", "Tuna",
            "Ardougne teleport", "Camelot teleport", "Civitas illa fortis teleport", "Falador teleport",
            "Kourend castle teleport", "Lumbridge teleport", "Varrock teleport", "Teleport to house",
            "Games necklace(8)", "Ring of dueling(8)",
            "Chisel", "Gardening trowel", "Glassblowing pipe", "Hammer", "Needle", "Pestle and mortar", "Rake", "Saw",
            "Secateurs", "Seed dibber", "Shears", "Spade", "Watering can")
            .map(GeTax::key).collect(Collectors.toUnmodifiableSet());

    private GeTax() {}

    private static String key(String name) { return name.strip().toLowerCase(Locale.ROOT); }

    public static boolean exempt(String name) { return name != null && EXEMPT.contains(key(name)); }

    public static boolean bond(String name) { return name != null && BOND.equals(key(name)); }

    /** The tax on one sale of one item. The name may be null when it is unknown. */
    public static long tax(long price, String name) {
        return exempt(name) || price < MIN_PRICE ? 0 : Math.min(price * 2 / 100, CAP);
    }

    /**
     * What it costs to resell one bought item: the tax, or for a bond the 10% conversion fee instead. The game takes
     * the fee from the guide price; the sell price stands in for it here. For a sale alone, use tax.
     */
    public static long resaleCost(long price, String name) {
        return bond(name) ? Math.max(0, price) / 10 : tax(price, name);
    }
}
