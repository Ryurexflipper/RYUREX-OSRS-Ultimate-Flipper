package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Conversions.Kind;
import bond.ryurexflipper.gui.core.Conversions.Limits;
import bond.ryurexflipper.gui.core.Conversions.Part;
import bond.ryurexflipper.gui.core.Conversions.Row;
import bond.ryurexflipper.gui.core.Model.Trend;
import bond.ryurexflipper.gui.core.Model.World;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Run with main(); exits 1 when a check fails. No network. The expected numbers were worked out by hand.
 * item-names.tsv holds the ids and names of the wiki price mapping that the recipes use.
 */
public final class ConversionsTests {
    private static final long NOW = 1_800_000_000, HOUR = 3600;
    private static final int PLENTY = 1_000_000;
    private static final Limits ANY = new Limits(Long.MIN_VALUE, -1e300, -1e300, 0);
    private static int checks, failed;

    private static void check(boolean ok, String what) {
        checks++;
        if (!ok) {
            failed++;
            System.out.println("FAIL " + what);
        }
    }

    private final List<String> items = new ArrayList<>(), latest = new ArrayList<>(), hour = new ArrayList<>(),
            day = new ArrayList<>(), six = new ArrayList<>();

    private ConversionsTests item(int id, String name, String more, long low, long high, long volume) {
        return item(id, name, more, low, high, volume, NOW - 60);
    }

    private ConversionsTests item(int id, String name, String more, long low, long high, long volume, long time) {
        items.add("{\"id\":" + id + ",\"name\":\"" + name + "\"" + more + "}");
        if (low > 0 || high > 0) {
            latest.add("\"" + id + "\":{\"low\":" + low + ",\"high\":" + high
                    + (time > 0 ? ",\"lowTime\":" + time + ",\"highTime\":" + time : "") + "}");
        }
        String side = "\"lowPriceVolume\":" + volume + ",\"highPriceVolume\":" + volume;
        hour.add("\"" + id + "\":{\"avgLowPrice\":" + low + ",\"avgHighPrice\":" + high + "," + side + "}");
        day.add("\"" + id + "\":{" + side + "}");
        six.add("\"" + id + "\":{" + side + "}");
        return this;
    }

    private static String table(List<String> rows) { return "{\"data\":{" + String.join(",", rows) + "}}"; }

    private PriceFeed.Market market() throws IOException {
        return PriceFeed.Market.of(World.MAIN, "[" + String.join(",", items) + "]", table(latest), table(day), table(hour), NOW);
    }

    private Map<Kind, List<Row>> run(Integer... blocked) throws IOException {
        return Conversions.compute(market(), Conversions.SixHours.of(table(six)), Set.of(blocked));
    }

    private static Row find(List<Row> rows, String name) {
        return rows.stream().filter(r -> r.name().equals(name)).findFirst().orElse(null);
    }

    private static ConversionsTests dharok() {
        return new ConversionsTests().item(12877, "Dharok's armour set", "", 1_000_000, 1_100_000, 20)
                .item(4716, "Dharok's helm", "", 200_000, 210_000, 9).item(4718, "Dharok's greataxe", "", 200_000, 210_000, 8)
                .item(4720, "Dharok's platebody", "", 300_000, 310_000, 7).item(4722, "Dharok's platelegs", "", 200_000, 410_000, 6);
    }

    /** Every id in the recipes exists in the wiki mapping, under the name the recipe gives. */
    private static void ids() throws IOException {
        Map<Integer, String> names = new HashMap<>();
        for (String line : Files.readAllLines(Path.of("test/item-names.tsv"))) {
            String[] parts = line.split("\t");
            names.put(Integer.parseInt(parts[0]), parts[1]);
        }
        JsonObject all = Json.object(Json.parse(Files.readString(Path.of("resources/conversions.json"))));
        int seen = 0;
        for (String section : List.of("sets", "godswords", "potions", "crafts", "trees")) {
            for (JsonElement e : all.getAsJsonArray(section)) {
                JsonObject recipe = e.getAsJsonObject();
                List<JsonObject> used = new ArrayList<>(List.of(recipe.getAsJsonObject("output")));
                recipe.getAsJsonArray("inputs").forEach(i -> used.add(i.getAsJsonObject()));
                for (JsonObject item : used) {
                    seen++;
                    int id = item.get("id").getAsInt();
                    check(item.get("item").getAsString().equals(names.get(id)) && item.get("amount").getAsInt() > 0,
                            recipe.get("name") + ": " + id + " is " + names.get(id) + ", not " + item.get("item"));
                }
                check(used.stream().map(i -> i.get("id")).distinct().count() == used.size(), "an item twice in " + recipe.get("name"));
            }
        }
        check(seen > 150, "recipes were read, " + seen);
        for (JsonElement free : all.getAsJsonArray("tax_free")) {
            check(names.containsValue(free.getAsString()), "tax-free item " + free);
        }
    }

    private static void sets() throws IOException {
        List<Row> rows = dharok().run().get(Kind.SETS);
        check(rows.size() == 2, "both directions, " + rows.size());
        Row build = rows.stream().filter(r -> r.action().equals("Buy pieces, sell set")).findFirst().orElseThrow();
        check(build.cost() == 900_000 && build.tax() == 22_000 && build.revenue() == 1_078_000 && build.profit() == 178_000, "assemble " + build);
        check(build.volumeIn() == 6 && build.perHour() == 1068.0 && build.roi() == 19.78 && build.itemId() == 12877, "assemble volume " + build);
        check(build.limitedBy().equals("Volume, buying") && build.limitedItem().equals("Dharok's platelegs"), "what limits it " + build);
        Row apart = rows.stream().filter(r -> r.action().equals("Buy set, sell pieces")).findFirst().orElseThrow();
        check(apart.tax() == 4200 + 4200 + 6200 + 8200 && apart.profit() == 1_140_000 - 22_800 - 1_000_000, "take apart " + apart);
        check(dharok().run(4720).get(Kind.SETS).isEmpty(), "a blocked piece blocks the set");
        ConversionsTests wrong = new ConversionsTests().item(12877, "Dharok's armour set", "", 1, 2, 1).item(4716, "Bronze axe", "", 1, 2, 1)
                .item(4718, "Dharok's greataxe", "", 1, 2, 1).item(4720, "Dharok's platebody", "", 1, 2, 1).item(4722, "Dharok's platelegs", "", 1, 2, 1);
        check(wrong.run().get(Kind.SETS).isEmpty(), "ids that are other items");
        // the shards are inside the blade: they must not be paid for again
        Row sword = new ConversionsTests().item(11802, "Armadyl godsword", "", 9_000_000, 10_000_000, 9).item(11798, "Godsword blade", "", 400_000, 410_000, 9)
                .item(11810, "Armadyl hilt", "", 8_000_000, 8_100_000, 9).item(11818, "Godsword shard 1", "", 150_000, 160_000, 9)
                .item(11820, "Godsword shard 2", "", 150_000, 160_000, 9).item(11822, "Godsword shard 3", "", 150_000, 160_000, 9)
                .run().get(Kind.SETS).get(0);
        check(sword.cost() == 8_400_000 && sword.profit() == 1_400_000 && sword.buys().size() == 2, "godsword " + sword);
    }

    private static ConversionsTests herbs(long snapeGrass) {
        return new ConversionsTests().item(207, "Grimy ranarr weed", "", 7000, 7100, PLENTY).item(227, "Vial of water", "", 5, 6, PLENTY)
                .item(231, "Snape grass", "", snapeGrass, snapeGrass, PLENTY).item(139, "Prayer potion(3)", "", 9000, 10_000, PLENTY);
    }

    private static void making() throws IOException {
        ConversionsTests t = new ConversionsTests().item(2353, "Steel bar", ",\"limit\":10000", 500, 510, PLENTY)
                .item(2, "Steel cannonball", "", 190, 200, PLENTY);
        Row balls = t.run().get(Kind.CRAFTING).get(0);
        check(balls.tax() == 16 && balls.profit() == 284 && balls.perHour() == 213.0 && balls.limitedBy().equals("Speed"), "cannonballs " + balls);
        Row held = new ConversionsTests().item(2353, "Steel bar", ",\"limit\":1000", 500, 510, PLENTY)
                .item(2, "Steel cannonball", "", 190, 200, PLENTY).run().get(Kind.CRAFTING).get(0);
        check(held.volumeIn() == 250 && held.perHour() == 71.0 && held.limitedBy().equals("Buy limit"), "buy limit " + held);
        check(t.run(2).get(Kind.CRAFTING).isEmpty() && t.run(2353).get(Kind.CRAFTING).isEmpty(), "blocked crafting");
        ConversionsTests gems = new ConversionsTests().item(6573, "Onyx", "", 2_200_000, 2_210_000, 30).item(9194, "Onyx bolt tips", "", 8000, 100_000, 48)
                .item(19529, "Zenyte shard", "", 14_500_000, 14_600_000, 1).item(19493, "Zenyte", "", 16_000_000, 17_000_000, 0)
                .item(2357, "Gold bar", "", 100, 110, 9);
        Row tips = find(gems.run().get(Kind.CRAFTING), "Onyx bolt tips"), zenyte = find(gems.run().get(Kind.CRAFTING), "Zenyte");
        check(tips.sells().get(0).quantity() == 24 && tips.profit() == 152_000 && tips.volumeIn() == 2, "24 onyx tips " + tips);
        check(zenyte.cost() == 16_700_000 && zenyte.profit() == -40_000 && zenyte.perHour() == 0, "zenyte takes an onyx " + zenyte);
        check(zenyte.warnings().equals(List.of("Zenyte: none traded in the last hour")), "nothing traded " + zenyte.warnings());

        Row prayer = herbs(300).run().get(Kind.HERBS).get(0);
        check(prayer.cost() == 7305 && prayer.profit() == 2495 && prayer.perUnit() == 831.7 && prayer.perHour() == 6736.5, "three doses " + prayer);
        check(herbs(0).run().get(Kind.HERBS).isEmpty(), "a missing ingredient is not free");
        check(herbs(300).run(231).get(Kind.HERBS).isEmpty() && herbs(300).run(139).get(Kind.HERBS).isEmpty(), "blocked herbs");
        check(!Conversions.passes(prayer, new Limits(2496, 0, 0, 0)) && Conversions.passes(prayer, new Limits(2495, 34, 6736, 1)), "herb limits");
        Row combat = new ConversionsTests().item(219, "Grimy torstol", "", 3000, 3100, 99).item(2436, "Super attack(4)", "", 1000, 1100, 99)
                .item(2440, "Super strength(4)", "", 2000, 2100, 99).item(2442, "Super defence(4)", "", 2500, 2600, 99)
                .item(12695, "Super combat potion(4)", "", 10_000, 11_000, 99).run().get(Kind.HERBS).get(0);
        check(combat.cost() == 8500 && combat.profit() == 2280 && combat.perUnit() == 570 && combat.buys().size() == 4, "super combat " + combat);
        Row stamina = new ConversionsTests().item(3016, "Super energy(4)", "", 2000, 2100, 99).item(12640, "Amylase crystal", "", 200, 210, 99)
                .item(12625, "Stamina potion(4)", "", 2900, 3000, 99).run().get(Kind.HERBS).get(0);
        check(stamina.cost() == 2800 && stamina.profit() == 140 && stamina.volumeIn() == 24, "four crystals " + stamina);
    }

    private static void alch() throws IOException {
        ConversionsTests t = new ConversionsTests().item(561, "Nature rune", ",\"limit\":100", 90, 100, 500)
                .item(10, "Rune thing", ",\"highalch\":1200,\"limit\":70", 900, 1000, 40)
                .item(11, "Loss", ",\"highalch\":1000,\"limit\":70", 900, 1000, 40);
        List<Row> rows = t.run().get(Kind.ALCH);
        check(rows.size() == 1 && rows.get(0).profit() == 100 && rows.get(0).perHour() == 1.75 && rows.get(0).limitedBy().equals("Buy limit"), "alch " + rows);
        check(rows.get(0).tax() == 0 && rows.get(0).age() == HOUR && rows.get(0).warnings().isEmpty(), "no tax on alching, averages are an hour old");
        Row fast = new ConversionsTests().item(561, "Nature rune", "", 90, 100, 500)
                .item(10, "Rune thing", ",\"highalch\":1200,\"limit\":18000", 900, 1000, PLENTY).run().get(Kind.ALCH).get(0);
        check(fast.perHour() == 120.0 && fast.limitedBy().equals("Speed"), "1,200 casts an hour at most " + fast);
        check(t.run(10).get(Kind.ALCH).isEmpty(), "blocked alch");
    }

    private static ConversionsTests doses(String name, long volume) {
        ConversionsTests t = new ConversionsTests();
        for (int d = 1; d <= 4; d++) {
            t.item(20 + d, name + "(" + d + ")", ",\"limit\":2000", 1000L * d, d == 4 ? 5000 : 1000L * d, volume);
        }
        return t;
    }

    private static void potions() throws IOException {
        ConversionsTests t = doses("Test mix", 60_000).item(30, "Games necklace(1)", "", 1, 2, 1);
        Map<Kind, List<Row>> rows = t.run();
        Row r = rows.get(Kind.POTIONS).get(0);
        // limit 2,000 x 3 doses holds it back: 2,000 bought, 1,500 sold
        check(rows.get(Kind.POTIONS).size() == 1 && r.volumeIn() == 2000 && r.volumeOut() == 1500 && r.limitedBy().equals("Buy limit"), "plan " + r);
        check(r.cost() == 6_000_000 && r.tax() == 150_000 && r.profit() == 1500 * 4900 - 6_000_000 && r.perUnit() == 900, "3 to 4 " + r);
        check(rows.get(Kind.DECANTS).size() == 2 && rows.get(Kind.DECANTS).stream().allMatch(x -> x.itemId() == 24), "1 and 2 to 4");
        check(t.run(23).get(Kind.POTIONS).isEmpty() && t.run(23).get(Kind.DECANTS).size() == 2, "blocked (3)");
        check(t.run(24).get(Kind.POTIONS).isEmpty() && t.run(24).get(Kind.DECANTS).isEmpty(), "blocked (4)");
        check(Conversions.compute(t.market(), null, Set.of()).get(Kind.POTIONS).isEmpty(), "no 6-hour volumes");
        check(doses("Test mix", 9).run().get(Kind.POTIONS).isEmpty(), "too little traded for one whole trade");
        check(doses("Energy potion", 60_000).run().get(Kind.POTIONS).get(0).tax() == 0, "energy potions are tax-free");
        check(doses("Olive oil", 60_000).run().get(Kind.POTIONS).isEmpty(), "olive oil is not decanted");
    }

    private static ConversionsTests yew(long sell) {
        return new ConversionsTests().item(5315, "Yew seed", "", 20_000, 21_000, 90).item(5354, "Filled plant pot", "", 5, 6, 90)
                .item(5373, "Yew sapling", "", 30_000, sell, 30);
    }

    private static void saplings() throws IOException {
        Row r = yew(31_001).run().get(Kind.SAPLINGS).get(0);
        check(r.tax() == 620 * 200 && r.cost() == 4_001_000 && r.profit() == 6_200_200 - 124_000 - 4_001_000, "tax per sapling " + r);
        check(r.volumeIn() == 120 && r.volumeOut() == 40 && r.limitedItem().equals("Yew sapling") && r.warnings().size() == 2, "yew volume " + r);
        check(r.trend() == Trend.SIDEWAYS, "trend");
        check(yew(300_000_000).run().get(Kind.SAPLINGS).get(0).tax() == 5_000_000L * 200, "the 5M cap is per item");
        check(yew(31_001).run(5315).get(Kind.SAPLINGS).isEmpty() && yew(31_001).run(5373).get(Kind.SAPLINGS).isEmpty(), "blocked saplings");
    }

    private static Row aged(long seconds) throws IOException {
        return new ConversionsTests().item(2353, "Steel bar", "", 500, 510, PLENTY, seconds == 0 ? 0 : NOW - seconds)
                .item(2, "Steel cannonball", "", 190, 200, PLENTY).run().get(Kind.CRAFTING).get(0);
    }

    private static void ages() throws IOException {
        Limits usual = Conversions.defaults(Kind.CRAFTING);
        check(aged(HOUR).age() == HOUR && aged(HOUR).warnings().isEmpty() && Conversions.passes(aged(HOUR), usual), "an hour is fine");
        check(aged(3 * HOUR).warnings().equals(List.of("Steel bar: price is 3 hours old")) && Conversions.passes(aged(3 * HOUR), usual), "three hours warns");
        check(!Conversions.passes(aged(25 * HOUR), usual) && Conversions.passes(aged(25 * HOUR), ANY), "older than a day is hidden");
        check(aged(0).age() == -1 && aged(0).warnings().size() == 1 && !Conversions.passes(aged(0), usual), "unknown age");
        // no live price: the average of the last hour is used, and it is called an hour old
        ConversionsTests t = new ConversionsTests().item(2353, "Steel bar", "", 500, 510, PLENTY).item(2, "Steel cannonball", "", 190, 200, PLENTY);
        t.latest.remove(0);
        check(t.run().get(Kind.CRAFTING).get(0).age() == HOUR, "average as price");
    }

    /** Cost plus tax plus profit is what the sold items bring in, for every kind. */
    private static void sums() throws IOException {
        List<Row> all = new ArrayList<>();
        for (ConversionsTests t : List.of(dharok(), herbs(300), doses("Test mix", 60_000), yew(31_001))) {
            t.run().values().forEach(all::addAll);
        }
        check(all.size() == 7, "rows to add up, " + all.size());
        for (Row r : all) {
            check(sum(r.buys()) == r.cost() && sum(r.sells()) - r.tax() - r.cost() == r.profit(), "adds up " + r);
        }
    }

    private static long sum(List<Part> parts) { return parts.stream().mapToLong(p -> p.price() * p.quantity()).sum(); }

    private static void saved() throws IOException {
        Path folder = Files.createTempDirectory("conversion-limits");
        try {
            Map<Kind, Limits> limits = ConversionLimits.load(folder);
            check(limits.get(Kind.SETS).equals(Conversions.defaults(Kind.SETS)) && limits.size() == Kind.values().length, "defaults without a file");
            limits.put(Kind.SETS, new Limits(12_000, 1.5, 20, 6));
            ConversionLimits.save(folder, limits);
            check(ConversionLimits.load(folder).equals(limits), "saved and read back");
            Files.writeString(folder.resolve("conversion-limits.json"), "{\"SETS\":{\"minProfit\":7,\"minRoi\":\"x\"},\"HERBS\":3");
            check(ConversionLimits.load(folder).get(Kind.SETS).equals(Conversions.defaults(Kind.SETS)), "a damaged file gives defaults");
            Files.writeString(folder.resolve("conversion-limits.json"), "{\"SETS\":{\"minProfit\":7,\"minRoi\":\"x\"},\"HERBS\":3}");
            check(ConversionLimits.load(folder).get(Kind.SETS).equals(new Limits(7, 0, 0, 24)), "missing values are defaults");
        } finally {
            Files.deleteIfExists(folder.resolve("conversion-limits.json"));
            Files.deleteIfExists(folder);
        }
    }

    public static void main(String[] args) throws Exception {
        ids();
        sets();
        making();
        alch();
        potions();
        saplings();
        ages();
        sums();
        saved();
        check(Conversions.round(2.675, 2) == 2.67 && Conversions.round(0.125, 2) == 0.12, "rounding as Python");
        try {
            Conversions.SixHours.of("<html>");
            check(false, "damaged 6-hour answer");
        } catch (IOException e) {
            check(true, "");
        }
        System.out.println("ConversionsTests: " + checks + " checks, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);
    }
}
