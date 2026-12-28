package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.Model.Trend;
import bond.ryurexflipper.gui.core.Model.World;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.io.InputStream;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.EnumMap;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Buying items, changing them into others and selling those: the Conversions tab. It started as a copy of
 * conversion.py, herb_craft.py, potion_decant.py and the row builders in flipper.py, and differs from them on purpose:
 * recipes and ids were checked against the wiki, a part without a price makes a conversion unavailable, blocked items
 * count everywhere, tax is per item, and profit per hour is held back by trades and buy limits. The differences are
 * listed and checked by tools-java/parity_conversions.py.
 */
public final class Conversions {
    public enum Kind { POTIONS, DECANTS, SAPLINGS, SETS, CRAFTING, ALCH, HERBS }

    /**
     * One item that is bought or sold. The price is per item, before tax. time: when it was last traded at that price,
     * in seconds; 0 when that is unknown and FIXED for a value that never changes.
     */
    public record Part(int id, String name, long quantity, long price, long time) {}

    /** Limits per kind. minPerHour is in thousands of gp; maxAgeHours is 0 when any age will do. */
    public record Limits(long minProfit, double minRoi, double minPerHour, double maxAgeHours) {}

    /**
     * One conversion. itemId and itemName are what is sold (for a set that is taken apart: its first piece).
     * cost, revenue (after tax), tax and profit belong to everything in buys and sells together.
     * perUnit: profit per dose (herbs), per potion sold (potions) or per item (the others).
     * perHour: thousands of gp. volumeIn and volumeOut: how often it can be done in an hour and how often its least
     * traded item would allow that (sets, crafting, herbs, alch),
     * potions bought and sold in four hours (potions) or trades in four hours (saplings).
     * limitedBy: what holds back the amount; limitedItem: which item does, or empty.
     * age: seconds since the oldest price in it, when the prices were loaded; -1 when unknown.
     */
    public record Row(Kind kind, int itemId, String itemName, String name, String action, List<Part> buys,
                      List<Part> sells, long cost, long revenue, long tax, long profit, double roi, double perUnit,
                      double perHour, long volumeIn, long volumeOut, long dayProfit, long limit,
                      String limitedBy, String limitedItem, Trend trend, long age, List<String> warnings) {
        public String key() { return kind + "/" + name + "/" + action + "/" + itemId; }

        /** Does a price in it need a warning about its age? */
        public boolean old() { return age < 0 || age > OLD; }

        /** Is so little traded that buying or selling it can take long? */
        public boolean thin() {
            return switch (kind) {
                case POTIONS, DECANTS -> false;  // the amounts are already a tenth of what is traded
                case SAPLINGS -> Math.min(volumeIn, volumeOut) < SAPLINGS;
                case SETS, CRAFTING, HERBS, ALCH -> volumeOut < THIN;
            };
        }
    }

    /** The feed's 6-hour averages, which only potions and saplings need. */
    public static final class SixHours {
        private record Cached(long at, SixHours value) {}
        private static final Map<World, Cached> CACHE = new EnumMap<>(World.class);
        private static final long KEEP_NANOS = 60_000_000_000L;
        private static final HttpClient CLIENT = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10))
                .followRedirects(HttpClient.Redirect.NORMAL).build();
        private final JsonObject data;

        private SixHours(JsonObject data) { this.data = data; }

        static SixHours of(String body) throws IOException {
            JsonObject data = Json.object(Json.get(Json.object(Json.parse(body)), "data"));
            if (data == null || data.isEmpty()) {
                throw new IOException("The price feed sent no 6-hour volumes.");
            }
            return new SixHours(data);
        }

        /** Blocking. Kept for a minute. */
        public static SixHours load(World world) throws IOException {
            synchronized (CACHE) {
                Cached hit = CACHE.get(world);
                if (hit != null && System.nanoTime() - hit.at < KEEP_NANOS) {
                    return hit.value;
                }
            }
            HttpRequest request = HttpRequest.newBuilder(URI.create(PriceFeed.base(world) + "6h"))
                    .timeout(Duration.ofSeconds(30)).header("User-Agent", PriceFeed.USER_AGENT).build();
            try {
                HttpResponse<String> answer = CLIENT.send(request, HttpResponse.BodyHandlers.ofString());
                if (answer.statusCode() != 200) {
                    throw new IOException("The price feed answered " + answer.statusCode() + ".");
                }
                SixHours loaded = of(answer.body());
                synchronized (CACHE) {
                    CACHE.put(world, new Cached(System.nanoTime(), loaded));
                }
                return loaded;
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                throw new IOException("Loading was interrupted.", e);
            }
        }

        private long volume(int id, String side) {
            return Json.num(Json.object(data.get(Integer.toString(id))), side);
        }

        private long fourHoursBothSides(int id) {
            return (long) Math.rint((volume(id, "lowPriceVolume") + volume(id, "highPriceVolume")) * (4.0 / 6.0));
        }

        /** The decant code multiplies first, which can round the other way. */
        private long fourHoursDecant(int id, String side) { return (long) Math.rint(volume(id, side) * 4.0 / 6.0); }
    }

    public static final long FIXED = -1;
    /** Prices older than this many seconds get a warning. */
    public static final long OLD = 2 * 3600;
    private static final int THIN = 5;  // fewer trades than this in an hour get a warning
    private static final int NATURE_RUNE = 561, ALCHS_PER_HOUR = 1200, SAPLINGS = 200;
    private static final int DEFAULT_BUY_LIMIT = 2000, LIMITS_PER_DAY = 6;
    private static final double VOLUME_SHARE = 0.10;
    private static final Pattern DOSE = Pattern.compile("^(.*)\\(([1-4])\\)$");
    private static final JsonObject RECIPES = recipes();
    private static final Set<String> TAX_FREE = Set.copyOf(texts(RECIPES, "tax_free").stream().map(n -> n.toLowerCase(Locale.ROOT)).toList());
    private static final List<String> NOT_POTIONS = texts(RECIPES, "not_potions");

    private final PriceFeed.Market market;
    private final SixHours six;
    private final Set<Integer> blocked;
    private final Map<Integer, Long> buyLimits = new HashMap<>();

    private Conversions(PriceFeed.Market market, SixHours six, Set<Integer> blocked) {
        this.market = market;
        this.six = six;
        this.blocked = blocked;
        for (JsonElement e : market.mapping) {
            buyLimits.put((int) Json.num(Json.object(e), "id"), Json.num(Json.object(e), "limit"));
        }
    }

    /**
     * Every conversion that can be priced, before the limits, best first. Without 6-hour volumes
     * (null) the potion and sapling kinds stay empty.
     */
    public static Map<Kind, List<Row>> compute(PriceFeed.Market market, SixHours six, Set<Integer> blocked) {
        Conversions c = new Conversions(market, six, blocked);
        Map<Kind, List<Row>> rows = new EnumMap<>(Kind.class);
        rows.put(Kind.POTIONS, new ArrayList<>());
        rows.put(Kind.DECANTS, new ArrayList<>());
        if (six != null) {
            c.potions(rows.get(Kind.POTIONS), rows.get(Kind.DECANTS));
        }
        rows.put(Kind.SAPLINGS, six == null ? List.of() : c.saplings());
        rows.put(Kind.SETS, c.sets());
        rows.put(Kind.CRAFTING, c.making(Kind.CRAFTING, "crafts", "Buy parts, sell item"));
        rows.put(Kind.ALCH, c.alch());
        rows.put(Kind.HERBS, c.making(Kind.HERBS, "potions", "Buy ingredients, sell potion"));
        rows.replaceAll((kind, list) -> List.copyOf(list));
        return rows;
    }

    /** The limits to start with: no loss, and no price older than a day. */
    public static Limits defaults(Kind kind) {
        return new Limits(kind == Kind.POTIONS || kind == Kind.SAPLINGS ? 50_000 : kind == Kind.DECANTS ? 10_000 : 0, 0, 0, 24);
    }

    public static boolean freshEnough(Row row, Limits limits) {
        return limits.maxAgeHours <= 0 || row.age >= 0 && row.age <= limits.maxAgeHours * 3600;
    }

    public static boolean passes(Row row, Limits limits) {
        return row.profit >= limits.minProfit && row.roi >= limits.minRoi && row.perHour >= limits.minPerHour
                && freshEnough(row, limits);
    }

    // ---- sets and godswords ----

    private List<Row> sets() {
        List<Row> rows = new ArrayList<>();
        for (JsonObject set : list("sets")) {
            assemble(rows, set);
            Part whole = output(set);
            List<Part> buys = List.of(bought(whole.id, 1)), sells = inputs(set).stream().map(p -> sold(p.id, 1)).toList();
            if (usable(set, buys, sells)) {
                rows.add(made(Kind.SETS, set, "Buy set, sell pieces", buys, sells, Double.MAX_VALUE, 1));
            }
        }
        list("godswords").forEach(sword -> assemble(rows, sword));
        rows.sort(Comparator.comparingLong(Row::profit).reversed());
        return rows;
    }

    private void assemble(List<Row> rows, JsonObject set) {
        List<Part> buys = inputs(set), sells = List.of(output(set));
        if (usable(set, buys, sells)) {
            rows.add(made(Kind.SETS, set, "Buy pieces, sell set", buys, sells, Double.MAX_VALUE, 1));
        }
    }

    // ---- crafting and herbs ----

    private List<Row> making(Kind kind, String recipes, String action) {
        List<Row> rows = new ArrayList<>();
        for (JsonObject recipe : list(recipes)) {
            List<Part> buys = inputs(recipe), sells = List.of(output(recipe));
            if (usable(recipe, buys, sells)) {
                Matcher dose = DOSE.matcher(sells.get(0).name);
                int units = kind == Kind.HERBS && dose.matches() ? Integer.parseInt(dose.group(2)) : 1;
                rows.add(made(kind, recipe, action, buys, sells, Json.num(recipe, "per_hour"), units));
            }
        }
        rows.sort(Comparator.comparingDouble(Row::perHour).thenComparingLong(Row::profit).reversed());
        return rows;
    }

    /** How often something can be done in an hour, and what holds that back. */
    private record Pace(double runs, String why, String item) {
        Pace least(double other, String reason, String name) { return other < runs ? new Pace(other, reason, name) : this; }
    }

    private Row made(Kind kind, JsonObject recipe, String action, List<Part> buys, List<Part> sells, double speed, int units) {
        long cost = total(buys), tax = sells.stream().mapToLong(p -> tax(p) * p.quantity).sum();
        long revenue = total(sells) - tax, profit = revenue - cost;
        Pace trades = new Pace(Double.MAX_VALUE, "", "");
        for (Part p : buys) {
            trades = trades.least((double) hourly(p.id, "lowPriceVolume") / p.quantity, "Volume, buying", p.name);
        }
        for (Part p : sells) {
            trades = trades.least((double) hourly(p.id, "highPriceVolume") / p.quantity, "Volume, selling", p.name);
        }
        Pace pace = new Pace(speed, "Speed", "").least(trades.runs, trades.why, trades.item);
        for (Part p : buys) {
            long limit = buyLimits.getOrDefault(p.id, 0L);
            if (limit > 0) {
                pace = pace.least(limit / 4.0 / p.quantity, "Buy limit", p.name);
            }
        }
        List<String> warnings = warnings(buys, sells);
        if (trades.runs < THIN) {
            long traded = hourly(trades.item, buys, sells);
            warnings.add(trades.item + ": " + (traded == 0 ? "none" : "only " + traded) + " traded in the last hour");
        }
        int id = sells.get(0).id;
        return new Row(kind, id, name(id), Json.text(recipe, "name", ""), action, buys, sells, cost, revenue, tax, profit,
                round((double) profit / cost * 100.0, 2), round((double) profit / units, 1),
                round(profit * pace.runs / 1000.0, 1), (long) pace.runs, (long) trades.runs, 0, 0, pace.why, pace.item,
                trend(id), age(buys, sells), List.copyOf(warnings));
    }

    private long hourly(String item, List<Part> buys, List<Part> sells) {
        for (Part p : buys) {
            if (p.name.equals(item)) {
                return hourly(p.id, "lowPriceVolume");
            }
        }
        return sells.stream().filter(p -> p.name.equals(item)).mapToLong(p -> hourly(p.id, "highPriceVolume")).findFirst().orElse(0);
    }

    // ---- high alchemy ----

    private List<Row> alch() {
        List<Row> rows = new ArrayList<>();
        long rune = averageHigh(NATURE_RUNE);
        if (rune <= 0) {
            return rows;
        }
        for (JsonElement e : market.mapping) {
            JsonObject item = Json.object(e);
            int id = (int) Json.num(item, "id");
            long value = Json.num(item, "highalch"), limit = Json.num(item, "limit");
            if (id <= 0 || blocked.contains(id) || value <= 0) {
                continue;
            }
            long price = averageHigh(id), cost = price + rune, profit = value - cost;
            if (price <= 0 || profit <= 0) {
                continue;
            }
            long volume = hourly(id, "lowPriceVolume");
            String name = Json.text(item, "name", "Item " + id);
            Pace pace = new Pace(ALCHS_PER_HOUR, "Speed", "").least(volume, "Volume, buying", name);
            if (limit > 0) {
                pace = pace.least(limit / 4.0, "Buy limit", name);
            }
            List<Part> buys = List.of(new Part(id, name, 1, price, averageHighTime(id)),
                    new Part(NATURE_RUNE, "Nature rune", 1, rune, averageHighTime(NATURE_RUNE)));
            List<Part> sells = List.of(new Part(id, "High alch value", 1, value, FIXED));
            List<String> warnings = warnings(buys, sells);
            if (volume < THIN) {
                warnings.add(name + ": " + (volume == 0 ? "none" : "only " + volume) + " traded in the last hour");
            }
            rows.add(new Row(Kind.ALCH, id, name, name, "Buy item, cast High Alchemy", buys, sells, cost, value, 0, profit,
                    (double) profit / cost * 100, profit, profit * pace.runs / 1000.0, (long) pace.runs, volume, 0, limit,
                    pace.why, pace.item, trend(id), age(buys, sells), List.copyOf(warnings)));
        }
        rows.sort(Comparator.comparingDouble(Row::perHour).thenComparingLong(Row::profit).reversed());
        return rows;
    }

    private long averageHigh(int id) {
        JsonElement average = Json.get(hour(id), "avgHighPrice");
        return Json.truthy(average) ? Json.toLong(average, 0) : market.high(id);
    }

    private long averageHighTime(int id) {
        return Json.truthy(Json.get(hour(id), "avgHighPrice")) ? averageTime() : latestTime(id, "highTime");
    }

    // ---- potions and saplings ----

    private List<Row> saplings() {
        List<Row> rows = new ArrayList<>();
        for (JsonObject tree : list("trees")) {
            List<Part> buys = scaled(inputs(tree)), sells = scaled(List.of(output(tree)));
            if (!usable(tree, buys, sells)) {
                continue;
            }
            Part seed = buys.get(0), sapling = sells.get(0);
            long cost = total(buys), tax = tax(sapling) * SAPLINGS, revenue = total(sells) - tax, profit = revenue - cost;
            long seeds = six.fourHoursBothSides(seed.id), grown = six.fourHoursBothSides(sapling.id);
            long limit = buyLimits.getOrDefault(seed.id, 0L);
            boolean selling = grown <= seeds;
            boolean limited = limit > 0 && limit <= Math.min(seeds, grown);
            List<String> warnings = warnings(buys, sells);
            for (Part p : List.of(seed, sapling)) {
                long traded = p == seed ? seeds : grown;
                if (traded < SAPLINGS) {
                    warnings.add(p.name + ": only " + traded + " traded in 4 hours, for a batch of " + SAPLINGS);
                }
            }
            rows.add(new Row(Kind.SAPLINGS, sapling.id, sapling.name, Json.text(tree, "name", ""), "Buy seeds, sell saplings",
                    buys, sells, cost, revenue, tax, profit, (double) profit / cost * 100, (double) profit / SAPLINGS,
                    Math.max(0, profit / 1000.0), seeds, grown, 0, limit,
                    limited ? "Buy limit" : selling ? "Volume, selling" : "Volume, buying",
                    limited || !selling ? seed.name : sapling.name, trend(sapling.id), age(buys, sells), List.copyOf(warnings)));
        }
        rows.sort(Comparator.comparingLong(Row::profit).reversed());
        return rows;
    }

    private static List<Part> scaled(List<Part> parts) {
        return parts.stream().map(p -> new Part(p.id, p.name, p.quantity * SAPLINGS, p.price, p.time)).toList();
    }

    private record Family(String name, int[] ids, String[] names, long limit) {}

    private record Plan(long buys, long sells, String limitedBy, long profit) {}

    private record Route(int from, int to, Row row, long day, boolean pays) {}

    private void potions(List<Row> threeToFour, List<Row> others) {
        for (Family family : families()) {
            List<Route> routes = new ArrayList<>();
            for (int from = 1; from <= 4; from++) {
                for (int to = 1; to <= 4; to++) {
                    Route route = route(family, from, to);
                    if (route != null) {
                        routes.add(route);
                    }
                }
            }
            routes.sort(Comparator.comparingLong((Route r) -> r.row.profit).thenComparingLong(r -> r.day).reversed());
            for (Route r : routes) {
                if (r.pays && r.row.profit > 0 && r.from != r.to) {
                    (r.from == 3 && r.to == 4 ? threeToFour : others).add(r.row);
                }
            }
        }
        threeToFour.sort(Comparator.comparingLong(Row::profit).reversed());
        others.sort(Comparator.comparingLong(Row::profit).reversed());
    }

    /** Potions that exist in all four doses. */
    private List<Family> families() {
        Map<String, JsonObject[]> groups = new LinkedHashMap<>();
        for (JsonElement e : market.mapping) {
            JsonObject item = Json.object(e);
            Matcher m = DOSE.matcher(Json.text(item, "name", "").strip());
            if (!m.matches()) {
                continue;
            }
            String base = m.group(1).strip(), lower = base.toLowerCase(Locale.ROOT);
            if (NOT_POTIONS.stream().noneMatch(lower::contains)) {
                groups.computeIfAbsent(base, k -> new JsonObject[5])[Integer.parseInt(m.group(2))] = item;
            }
        }
        List<Family> found = new ArrayList<>();
        groups.forEach((base, doses) -> {
            int[] ids = new int[5];
            String[] names = new String[5];
            long limit = 0;
            for (int d = 1; d <= 4; d++) {
                if (doses[d] == null) {
                    return;
                }
                ids[d] = (int) Json.num(doses[d], "id");
                names[d] = Json.text(doses[d], "name", "");
                limit = Math.max(limit, Json.num(doses[d], "limit"));
            }
            found.add(new Family(base, ids, names, limit > 0 ? limit : DEFAULT_BUY_LIMIT));
        });
        return found;
    }

    private Route route(Family f, int from, int to) {
        int source = f.ids[from], target = f.ids[to];
        long buy = market.low(source), sell = market.high(target);
        if (buy <= 0 || sell <= 0 || blocked.contains(source) || blocked.contains(target)) {
            return null;
        }
        long tax = tax(f.names[to], sell);
        long net = sell - tax;
        double costDose = (double) buy / from, profitDose = (double) net / to - costDose;
        Plan now = plan(f.limit * from, six.fourHoursDecant(source, "lowPriceVolume"),
                six.fourHoursDecant(target, "highPriceVolume"), from, to, buy, net);
        Plan day = plan(f.limit * LIMITS_PER_DAY * from, daily(source, "lowPriceVolume"),
                daily(target, "highPriceVolume"), from, to, buy, net);
        long cost = now.buys * buy, revenue = now.sells * net;
        boolean main = from == 3 && to == 4;
        double roi = !main ? round(100.0 * profitDose / costDose, 2)
                : cost > 0 ? (double) now.profit / cost * 100 : 0;
        List<Part> buys = List.of(new Part(source, f.names[from], now.buys, buy, latestTime(source, "lowTime")));
        List<Part> sells = List.of(new Part(target, f.names[to], now.sells, sell, latestTime(target, "highTime")));
        return new Route(from, to, new Row(main ? Kind.POTIONS : Kind.DECANTS, target, f.names[to], f.name,
                "(" + from + ") to (" + to + ")", buys, sells, cost, revenue, now.sells * tax, now.profit, roi,
                Math.rint(net - to * costDose), Math.max(0, now.profit / 1000.0), now.buys, now.sells, day.profit,
                f.limit, now.limitedBy, now.limitedBy.equals("Volume, selling") ? f.names[to] : f.names[from], trend(target),
                age(buys, sells), List.copyOf(warnings(buys, sells))), day.profit, round(profitDose, 2) > 0);
    }

    /** Whole potions on both sides, held back by the buy limit or a tenth of what is traded. */
    private static Plan plan(long limitDoses, long buyVolume, long sellVolume, int from, int to, long buy, long net) {
        long buySide = (long) (buyVolume * VOLUME_SHARE) * from, sellSide = (long) (sellVolume * VOLUME_SHARE) * to;
        long least = Math.min(limitDoses, Math.min(buySide, sellSide));
        String why = least == limitDoses ? "Buy limit" : least == buySide ? "Volume, buying" : "Volume, selling";
        long step = from;  // the fewest doses that fill both sizes exactly
        while (step % to != 0) {
            step += from;
        }
        long doses = least / step * step;
        return new Plan(doses / from, doses / to, why, doses / to * net - doses / from * buy);
    }

    // ---- prices ----

    private long buy(int id) { return either(market.low(id), id, "avgLowPrice"); }
    private long sell(int id) { return either(market.high(id), id, "avgHighPrice"); }
    private long either(long latest, int id, String average) { return latest != 0 ? latest : hourly(id, average); }
    private JsonObject hour(int id) { return Json.object(market.hourly.get(Integer.toString(id))); }
    private long hourly(int id, String key) { return Json.num(hour(id), key); }
    private long daily(int id, String key) { return Json.num(Json.object(market.daily.get(Integer.toString(id))), key); }

    private long latestTime(int id, String side) { return Json.num(Json.object(market.latest.get(Integer.toString(id))), side); }

    /** The averages are over the last whole hour: call them an hour old. */
    private long averageTime() { return market.loadedAtSeconds() - 3600; }

    private Part bought(int id, long quantity) {
        return new Part(id, name(id), quantity, buy(id), market.low(id) != 0 ? latestTime(id, "lowTime") : averageTime());
    }

    private Part sold(int id, long quantity) {
        return new Part(id, name(id), quantity, sell(id), market.high(id) != 0 ? latestTime(id, "highTime") : averageTime());
    }

    private static long tax(Part sold) { return tax(sold.name, sold.price); }

    /** For one item; some cheap items are exempt. */
    private static long tax(String name, long price) {
        return TAX_FREE.contains(name.strip().toLowerCase(Locale.ROOT)) ? 0 : FlipScanner.tax(price);
    }

    /** Seconds since the oldest price in it, or -1 when one of them has no known time. */
    private long age(List<Part> buys, List<Part> sells) {
        long oldest = market.loadedAtSeconds();
        for (Part p : both(buys, sells)) {
            if (p.time == 0) {
                return -1;
            }
            oldest = p.time == FIXED ? oldest : Math.min(oldest, p.time);
        }
        return market.loadedAtSeconds() - oldest;
    }

    private List<String> warnings(List<Part> buys, List<Part> sells) {
        List<String> found = new ArrayList<>();
        for (Part p : both(buys, sells)) {
            long age = market.loadedAtSeconds() - p.time;
            if (p.time == 0) {
                found.add(p.name + ": age of the price is unknown");
            } else if (p.time != FIXED && age > OLD) {
                found.add(p.name + ": price is " + (age < 48 * 3600 ? age / 3600 + " hours" : age / 86_400 + " days") + " old");
            }
        }
        return found;
    }

    private static List<Part> both(List<Part> buys, List<Part> sells) {
        List<Part> all = new ArrayList<>(buys);
        all.addAll(sells);
        return all;
    }

    private String name(int id) {
        Item item = market.item(id);
        return item == null ? "Item " + id : item.name();
    }

    private Part output(JsonObject recipe) {
        JsonObject made = Json.object(recipe.get("output"));
        return sold((int) Json.num(made, "id"), Json.num(made, "amount"));
    }

    private List<Part> inputs(JsonObject recipe) {
        List<Part> found = new ArrayList<>();
        for (JsonElement e : recipe.getAsJsonArray("inputs")) {
            found.add(bought((int) Json.num(Json.object(e), "id"), Json.num(Json.object(e), "amount")));
        }
        return found;
    }

    /** Every part has a price, none is blocked, and every id is still the item the recipe means. */
    private boolean usable(JsonObject recipe, List<Part> buys, List<Part> sells) {
        List<JsonObject> named = new ArrayList<>(List.of(Json.object(recipe.get("output"))));
        recipe.getAsJsonArray("inputs").forEach(e -> named.add(Json.object(e)));
        return named.stream().allMatch(o -> name((int) Json.num(o, "id")).equalsIgnoreCase(Json.text(o, "item", "")))
                && both(buys, sells).stream().allMatch(p -> p.price > 0 && !blocked.contains(p.id));
    }

    private static long total(List<Part> parts) { return parts.stream().mapToLong(p -> p.price * p.quantity).sum(); }

    /** _compute_trend_label: the live middle price against the 1-hour one; steady when one of the four is missing. */
    private Trend trend(int id) {
        long low = market.low(id), high = market.high(id);
        long averageLow = hourly(id, "avgLowPrice"), averageHigh = hourly(id, "avgHighPrice");
        if (low <= 0 || high <= 0 || averageLow <= 0 || averageHigh <= 0) {
            return Trend.SIDEWAYS;
        }
        double average = (averageLow + averageHigh) / 2.0;
        double change = ((low + high) / 2.0 - average) / average * 100;
        return change >= 1 ? Trend.UP : change <= -1 ? Trend.DOWN : Trend.SIDEWAYS;
    }

    /** As Python's round(): on the exact value, halves to even. */
    static double round(double value, int places) {
        return new BigDecimal(value).setScale(places, RoundingMode.HALF_EVEN).doubleValue();
    }

    // ---- recipes ----

    private static JsonObject recipes() {
        try (InputStream in = Conversions.class.getResourceAsStream("/conversions.json")) {
            String text = in != null ? new String(in.readAllBytes(), StandardCharsets.UTF_8)
                    : java.nio.file.Files.readString(AppFiles.root().resolve("resources/conversions.json"));
            JsonObject all = Json.object(Json.parse(text));
            if (all != null) {
                return all;
            }
        } catch (IOException e) {
            Log.error("The conversion recipes could not be read", e);
        }
        return new JsonObject();
    }

    private static List<JsonObject> list(String key) {
        List<JsonObject> found = new ArrayList<>();
        if (Json.get(RECIPES, key) instanceof JsonArray rows) {
            rows.forEach(e -> found.add(Json.object(e)));
        }
        return found;
    }

    private static List<String> texts(JsonObject from, String key) {
        List<String> found = new ArrayList<>();
        if (Json.get(from, key) instanceof JsonArray rows) {
            rows.forEach(e -> found.add(e.getAsString()));
        }
        return found;
    }
}
