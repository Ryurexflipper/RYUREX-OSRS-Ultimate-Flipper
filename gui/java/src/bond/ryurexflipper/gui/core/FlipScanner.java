package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.Alert;
import bond.ryurexflipper.gui.core.Model.AlertCheck;
import bond.ryurexflipper.gui.core.Model.Favorite;
import bond.ryurexflipper.gui.core.Model.Filters;
import bond.ryurexflipper.gui.core.Model.Flip;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.Model.ScanResult;
import bond.ryurexflipper.gui.core.Model.Trend;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * The Flipping tab's scan, the favorites and the alerts, with the rules of flipper_tabs_flipping_favorites.py and
 * flipper_utils.py. The momentum database is not used, so the trend is the live one and never changes the score.
 * Unlike the Python app, tax-free items pay no tax here and a bond pays its conversion fee.
 */
public final class FlipScanner {
    public static final int MAX_ROWS = 500;

    private static final class DamagedRow extends RuntimeException {
        DamagedRow() {
            super(null, null, false, false);
        }
    }

    private record Pass(List<Flip> rows, int damaged) {}

    private FlipScanner() {}

    public static ScanResult scan(PriceFeed.Market market, Filters filters, boolean preset, Set<Integer> blocked,
                                  long nowSeconds) {
        Filters f = withAggressiveness(filters, clampAggressiveness(filters.aggressiveness()));
        Pass first = pass(market, f, blocked, nowSeconds);
        List<Flip> top = first.rows;
        // MAX_ROWS is Python's "n"; a preset with a short list is filled up with looser passes
        if (preset && top.size() < 120) {
            top = variants(market, f, top, blocked, nowSeconds);
        }
        if (top.isEmpty() && preset && hasLimits(f)) {
            List<Flip> relaxed = pass(market, relax(f), blocked, nowSeconds).rows;
            return new ScanResult(relaxed, !relaxed.isEmpty(), first.damaged);
        }
        return new ScanResult(top, false, first.damaged);
    }

    /** calculate_flips: one pass over the item list. */
    private static Pass pass(PriceFeed.Market market, Filters f, Set<Integer> blocked, long now) {
        List<Flip> rows = new ArrayList<>();
        Set<Integer> seen = new HashSet<>();
        int damaged = 0;
        for (JsonElement e : market.mapping) {
            try {
                JsonObject item = require(Json.object(e));
                if (!Json.truthy(item.get("members"))) {
                    continue;
                }
                long rawId = Json.toLong(item.get("id"), -1);
                if (rawId < 0 || rawId > Integer.MAX_VALUE) {
                    throw new DamagedRow();
                }
                int id = (int) rawId;
                if (blocked.contains(id) || seen.contains(id)) {
                    continue;
                }
                JsonElement latest = market.latest.get(Integer.toString(id));
                if (!Json.truthy(latest)) {
                    continue;
                }
                Flip flip = build(market, item, id, require(Json.object(latest)), f, now);
                if (flip != null) {
                    rows.add(flip);
                    seen.add(id);
                }
            } catch (DamagedRow bad) {
                damaged++;  // one bad row in the feed must not cost the whole list
            }
        }
        rows.sort(Comparator.comparingLong(Flip::estProfit).thenComparingDouble(Flip::roi)
                .thenComparingLong(Flip::profitUnit).reversed());
        return new Pass(List.copyOf(rows.subList(0, Math.min(MAX_ROWS, rows.size()))), damaged);
    }

    private static <T> T require(T value) {
        if (value == null) {
            throw new DamagedRow();
        }
        return value;
    }

    /** _build_flip_row. Null means the item does not pass. */
    private static Flip build(PriceFeed.Market market, JsonObject item, int id, JsonObject latest, Filters f,
                              long now) {
        long limit = Json.num(item, "limit");
        if (limit <= 0) {
            return null;
        }
        long high = Json.num(latest, "high");
        long low = Json.num(latest, "low");
        if (!(high > 0 && low > 0 && high > low)) {
            return null;
        }
        long maxAge = f.maxAgeMinutes() * 60L;
        long lowTime = Json.num(latest, "lowTime");
        long highTime = Json.num(latest, "highTime");
        if (maxAge > 0 && lowTime != 0 && highTime != 0 && (now - lowTime > maxAge || now - highTime > maxAge)) {
            return null;
        }
        long spread = high - low;
        long step = spread <= 1 ? 0 : Math.max(1, (long) (spread * f.aggressiveness()));
        long buy = low + step;
        long sell = high - step;
        if (sell <= buy) {
            return null;
        }
        long tax = f.useTax() ? GeTax.resaleCost(sell, Json.text(item, "name", null)) : 0;
        long profit = sell - buy - tax;
        if (profit <= 0) {
            return null;
        }
        JsonElement dailyRaw = market.daily.get(Integer.toString(id));
        JsonObject daily = Json.truthy(dailyRaw) ? require(Json.object(dailyRaw)) : null;
        long volBuy = sideVolume(daily, "lowPriceVolume");
        long volSell = sideVolume(daily, "highPriceVolume");
        long volume = volBuy != 0 && volSell != 0 ? Math.min(volBuy, volSell) : 0;
        if (volume < 0 || (f.bank() > 0 && f.bank() < buy)) {  // a bank of 0 means not filled in
            return null;
        }
        long qty = Math.max(1, Math.min(Math.min(Math.max(1, (long) (volume * 0.1)),
                Math.max(1, Math.floorDiv(f.bank(), buy))), limit));
        if (below(volume, f.minDailyVolume()) || above(volume, f.maxDailyVolume())
                || below(qty, f.minQty()) || above(qty, f.maxQty())) {
            return null;
        }
        long estProfit = profit * qty;
        double roi = buy * qty > 0 ? (double) estProfit / (buy * qty) * 100 : 0;
        if (below(buy, f.minBuy()) || above(buy, f.maxBuy()) || below(sell, f.minSell()) || above(sell, f.maxSell())
                || below(profit, f.minProfitUnit()) || above(profit, f.maxProfitUnit())
                || (f.minRoi() != null && roi < f.minRoi()) || (f.maxRoi() != null && roi > f.maxRoi())
                || below(estProfit, f.minEstProfit()) || above(estProfit, f.maxEstProfit())) {
            return null;
        }
        String name = require(Json.text(item, "name", null));
        double age = highTime != 0 || lowTime != 0 ? Math.max(0, (now - Math.max(highTime, lowTime)) / 60.0) : 9999;
        int score = quality(volBuy + volSell, roi, profit * Math.max(limit, 1), age);
        String grade = score >= 80 ? "S" : score >= 65 ? "A" : score >= 45 ? "B" : score >= 25 ? "C" : "D";
        JsonObject hourly = Json.object(market.hourly.get(Integer.toString(id)));
        return new Flip(id, name, buy, sell, sell - tax, profit, limit, qty, estProfit, roi, volBuy, volSell, score,
                grade, sellTime(volume, qty, stability(high, low), limit), liveTrend(latest, hourly), highTime,
                lowTime, profit * qty * (1 + Math.min(1, roi / 20)));
    }

    private static long sideVolume(JsonObject daily, String key) {
        JsonElement e = Json.get(daily, key);
        return Json.toLong(Json.truthy(e) ? e : Json.get(daily, "volume"), 0);
    }

    private static boolean below(long value, Long min) {
        return min != null && value < min;
    }

    private static boolean above(long value, Long max) {
        return max != null && value > max;
    }

    private static double stability(long high, long low) {
        double spreadPct = (high - low) / ((high + low) / 2.0);
        return Math.max(0, 1 - spreadPct * 2);
    }

    private static String sellTime(long volume, long qty, double stability, long limit) {
        if (volume <= 0 || qty <= 0) {
            return "Unknown";
        }
        double hours = qty / (volume / 24.0) * (1 + (1 - stability));
        if (limit > 0 && qty > limit) {
            hours = Math.max(hours, Math.ceil((double) qty / limit) * 4);
        }
        if (hours < 1) {
            return "< 1h";
        }
        return hours < 24 ? "~" + (long) Math.ceil(hours) + "h" : "~" + (long) Math.ceil(hours / 24) + "d";
    }

    private static int quality(long volume, double roi, long potential, double ageMinutes) {
        double k = potential / 1000.0;
        int score = volume >= 200_000 ? 30 : volume >= 50_000 ? 25 : volume >= 5_000 ? 18 : volume >= 500 ? 8 : 0;
        score += roi >= 10 ? 25 : roi >= 5 ? 20 : roi >= 2 ? 14 : roi >= 0.5 ? 8 : 0;
        score += k >= 1000 ? 25 : k >= 200 ? 18 : k >= 50 ? 12 : k >= 5 ? 6 : 0;
        return score + (ageMinutes > 360 ? 0 : ageMinutes > 180 ? 4 : ageMinutes > 60 ? 10 : ageMinutes > 30 ? 16 : 20);
    }

    /** live_trend: the live price against the 1-hour average. The averages can have decimals and are not cut off. */
    private static Trend liveTrend(JsonObject latest, JsonObject hourly) {
        double now = 0, average = 0;
        for (String[] side : new String[][] {{"low", "avgLowPrice"}, {"high", "avgHighPrice"}}) {
            double price = Json.toDouble(Json.get(latest, side[0]), 0);
            double mean = Json.toDouble(Json.get(hourly, side[1]), 0);
            if (price > 0 && mean > 0) {
                now += price;
                average += mean;
            }
        }
        if (average <= 0) {
            return Trend.NONE;
        }
        double change = (now - average) / average * 100;
        return change >= 1 ? Trend.UP : change <= -1 ? Trend.DOWN : Trend.SIDEWAYS;
    }

    /** _run_multi_variant_core_scan with the passes of _build_core_variant_filters_for_retry. */
    private static List<Flip> variants(PriceFeed.Market market, Filters f, List<Flip> seed, Set<Integer> blocked,
                                       long now) {
        int age = Math.max(5, f.maxAgeMinutes());
        Map<Integer, Flip> merged = new LinkedHashMap<>();
        seed.stream().filter(r -> r.id() > 0).forEach(r -> merged.put(r.id(), r));
        double[][] profiles = {{20, 0.03}, {40, 0.07}, {60, 0.11}};  // minimum age, extra aggressiveness
        for (double[] p : profiles) {
            double aggressiveness = new BigDecimal(clampAggressiveness(f.aggressiveness() + p[1]))
                    .setScale(3, RoundingMode.HALF_EVEN).doubleValue();
            Filters looser = new Filters(f.bank(), aggressiveness, Math.max(age, (int) p[0]), f.useTax(), f.minBuy(),
                    f.maxBuy(), f.minSell(), f.maxSell(), f.minProfitUnit(), f.maxProfitUnit(), f.minEstProfit(),
                    f.maxEstProfit(), f.minRoi(), f.maxRoi(), f.minDailyVolume(), f.maxDailyVolume(), f.minQty(),
                    f.maxQty());
            for (Flip row : pass(market, looser, blocked, now).rows) {
                Flip old = merged.get(row.id());
                if (row.id() > 0 && (old == null || row.score() > old.score()
                        || (row.score() == old.score() && row.estProfit() > old.estProfit()))) {
                    merged.put(row.id(), row);
                }
            }
            if (merged.size() >= MAX_ROWS) {
                break;
            }
        }
        List<Flip> rows = new ArrayList<>(merged.values());
        rows.sort(Comparator.comparingDouble(Flip::score).thenComparingLong(Flip::estProfit)
                .thenComparingDouble(Flip::roi).reversed());
        return List.copyOf(rows.subList(0, Math.min(MAX_ROWS, rows.size())));
    }

    private static boolean hasLimits(Filters f) {
        return java.util.stream.Stream.of(f.minBuy(), f.maxBuy(), f.minSell(), f.maxSell(), f.minProfitUnit(),
                f.maxProfitUnit(), f.minEstProfit(), f.maxEstProfit(), f.minRoi(), f.maxRoi(), f.minDailyVolume(),
                f.maxDailyVolume(), f.minQty(), f.maxQty()).anyMatch(java.util.Objects::nonNull);
    }

    /** _relax_preset_filters_for_retry. */
    static Filters relax(Filters f) {
        return new Filters(f.bank(), f.aggressiveness(), Math.max(30, f.maxAgeMinutes()), f.useTax(), f.minBuy(),
                f.maxBuy(), f.minSell(), f.maxSell(), scaled(f.minProfitUnit(), 0.4), f.maxProfitUnit(),
                scaled(f.minEstProfit(), 0.5), f.maxEstProfit(),
                f.minRoi() == null ? null : Math.max(0.0, f.minRoi() * 0.5), f.maxRoi(),
                scaled(f.minDailyVolume(), 0.5), f.maxDailyVolume(), f.minQty(), f.maxQty());
    }

    private static Long scaled(Long value, double factor) {
        return value == null ? null : Math.max(0L, (long) (value * factor));
    }

    static double clampAggressiveness(double value) {
        return Math.max(0, Math.min(0.5, value));
    }

    private static Filters withAggressiveness(Filters f, double a) {
        return new Filters(f.bank(), a, f.maxAgeMinutes(), f.useTax(), f.minBuy(), f.maxBuy(), f.minSell(),
                f.maxSell(), f.minProfitUnit(), f.maxProfitUnit(), f.minEstProfit(), f.maxEstProfit(), f.minRoi(),
                f.maxRoi(), f.minDailyVolume(), f.maxDailyVolume(), f.minQty(), f.maxQty());
    }

    public static List<Favorite> favorites(PriceFeed.Market market, List<Integer> ids) {
        List<Favorite> rows = new ArrayList<>();
        for (int id : ids) {
            String key = Integer.toString(id);
            JsonObject latest = Json.object(market.latest.get(key));
            long low = Json.num(latest, "low");
            long high = Json.num(latest, "high");
            if (low <= 0 || high <= 0) {
                continue;
            }
            Item item = market.item(id);
            JsonObject daily = Json.object(market.daily.get(key));
            long profit = high - low - GeTax.resaleCost(high, item == null ? null : item.name());
            rows.add(new Favorite(id, item == null ? "Unknown (" + id + ")" : item.name(), low, high, profit,
                    (double) profit / low * 100, Json.num(daily, "highPriceVolume") + Json.num(daily, "lowPriceVolume"),
                    Json.num(latest, "highTime"), midTrend(low, high, Json.object(market.hourly.get(key)))));
        }
        return rows;
    }

    /** _compute_trend_label, which the favorites tab uses: without all four prices it says sideways. */
    private static Trend midTrend(long low, long high, JsonObject hourly) {
        long avgLow = Json.num(hourly, "avgLowPrice");
        long avgHigh = Json.num(hourly, "avgHighPrice");
        if (avgLow <= 0 || avgHigh <= 0) {
            return Trend.SIDEWAYS;
        }
        double mid = (low + high) / 2.0, average = (avgLow + avgHigh) / 2.0;
        double change = (mid - average) / average * 100;
        return change >= 1 ? Trend.UP : change <= -1 ? Trend.DOWN : Trend.SIDEWAYS;
    }

    /** The conditions of this alert that are met now, in words. */
    public static List<String> reached(PriceFeed.Market market, Alert a) {
        long low = market.low(a.id());
        long high = market.high(a.id());
        List<String> parts = new ArrayList<>();
        if (a.buyBelow() != null && low > 0 && low <= a.buyBelow()) {
            parts.add(String.format(Locale.US, "buy price %,d, at or below %,d", low, a.buyBelow()));
        }
        if (a.sellAbove() != null && high > 0 && high >= a.sellAbove()) {
            parts.add(String.format(Locale.US, "sell price %,d, at or above %,d", high, a.sellAbove()));
        }
        if (spiked(market, a)) {
            long volume = market.hourVolume(a.id());
            double usual = market.usualHourVolume(a.id());
            parts.add(String.format(Locale.US, "volume spike, %,d traded in the latest full hour, %.1f times the usual %,d", volume,
                    volume / usual, Math.round(usual)));
        }
        return parts;
    }

    public static boolean spiked(PriceFeed.Market market, Alert a) {
        return a.spike() != null && market.knowsUsual()
                && market.hourVolume(a.id()) >= a.spike() * market.usualHourVolume(a.id());
    }

    public static AlertCheck checkAlerts(PriceFeed.Market market, List<Alert> alerts) {
        List<Alert> updated = new ArrayList<>();
        List<String> messages = new ArrayList<>();
        for (Alert a : alerts) {
            List<String> parts = reached(market, a);
            if (parts.isEmpty()) {
                updated.add(a);
                continue;
            }
            if (!a.once() || !a.notified()) {
                messages.add(a.name() + ": " + String.join("; ", parts));
            }
            updated.add(a.withHits(a.hits() + 1, a.notified() || a.once()));
        }
        return new AlertCheck(List.copyOf(updated), List.copyOf(messages));
    }

    public static long tax(long price) {
        return price < 50 ? 0 : price >= 250_000_000 ? 5_000_000 : price * 2 / 100;
    }
}
