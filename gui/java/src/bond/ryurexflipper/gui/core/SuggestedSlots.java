package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.Filters;
import bond.ryurexflipper.gui.core.Model.Flip;
import bond.ryurexflipper.gui.core.Model.Trend;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * One item for each Grand Exchange slot. The candidates are the flips of the Flipping tab's scan with the same filters;
 * they must also look the same as over the last 24 hours, so a one-off price does not get a slot. A slot is scarce, so
 * the order is by profit per hour. The bar is never lowered to fill all slots. An item that got a slot keeps it, also when
 * another becomes better, until it no longer passes, no longer fits or is skipped.
 */
public final class SuggestedSlots {
    public static final int MEMBER_SLOTS = 8, FREE_SLOTS = 3;
    private static final String GRADES = "SABCD";
    /** dailyTrades: on the slower side. spread and rise: at most this many times the 24-hour average. */
    public enum Risk {
        CAREFUL("Careful", "A", 500, 30, 1.5, 1.03, 1.0, 25),
        NORMAL("Normal", "B", 100, 60, 2, 1.08, 1.0, 50),
        BOLD("Bold", "C", 30, 180, 3, 1.15, 0.5, 100);

        public final String title;
        final String grade;
        final long dailyTrades;
        final int ageMinutes;
        final double spread, rise, minRoi, maxRoi;

        Risk(String title, String grade, long dailyTrades, int ageMinutes, double spread, double rise, double minRoi, double maxRoi) {
            this.title = title;
            this.grade = grade;
            this.dailyTrades = dailyTrades;
            this.ageMinutes = ageMinutes;
            this.spread = spread;
            this.rise = rise;
            this.minRoi = minRoi;
            this.maxRoi = maxRoi;
        }

        @Override public String toString() { return title; }
    }

    public record Options(long bank, double maxHours, boolean members, Risk risk) {
        public int slots() { return members ? MEMBER_SLOTS : FREE_SLOTS; }
    }

    /** The flip holds the prices; quantity, cost and profit are for this slot. */
    public record Pick(Flip flip, long quantity, long cost, long profit, TakeTime.Take take, String reason) {
        public double profitPerHour() { return profit / take.hours(); }
    }

    /** shortage: why there are fewer picks than slots, or "". */
    public record Result(List<Pick> picks, int slots, long spent, String shortage) {}

    private record Candidate(Flip flip, double[] pace, double margin, long safeProfit) {}

    private SuggestedSlots() {}

    public static Result pick(PriceFeed.Market market, Filters filters, Options options, Set<Integer> blocked,
                              Set<Integer> skipped, Set<Integer> onScreen, long now) throws IOException {
        int slots = options.slots();
        Risk risk = options.risk();
        if (options.bank() <= 0) {
            return new Result(List.of(), slots, 0, "Fill in your bank below to get suggestions.");
        }
        Filters f = new Filters(options.bank(), filters.aggressiveness(), filters.maxAgeMinutes(), filters.useTax(),
                filters.minBuy(), filters.maxBuy(), filters.minSell(), filters.maxSell(), filters.minProfitUnit(),
                filters.maxProfitUnit(), null, null, highest(filters.minRoi(), risk.minRoi), filters.maxRoi(),
                (long) highest(filters.minDailyVolume(), risk.dailyTrades), filters.maxDailyVolume(), null, null);  // quantity and total profit: per slot, below
        PriceFeed.Market from = options.members() ? market : freeToPlay(market);
        List<Flip> flips = from == null ? List.of() : FlipScanner.scan(from, f, false, blocked, now).flips();
        Map<String, Integer> refused = new LinkedHashMap<>();
        List<Candidate> left = new ArrayList<>();
        int skips = 0;
        for (Flip flip : flips) {
            if (skipped.contains(flip.id())) {
                skips++;
                continue;
            }
            double[] margins = margins(market, flip, filters.useTax());
            String why = refuse(market, flip, options, margins, now);
            if (why == null) {
                left.add(new Candidate(flip, TakeTime.pace(market, flip.id()), margins[0], Math.min(flip.profitUnit(), (long) margins[1])));
            } else {
                refused.merge(why, 1, Integer::sum);
            }
        }

        List<Pick> picks = new ArrayList<>();
        long rest = options.bank();
        while (picks.size() < slots && !left.isEmpty()) {
            // An even share of what is left, so money a cheap item does not need goes to the next slots.
            long budget = Math.min(rest / (slots - picks.size()), options.bank() / slots * 2);
            Candidate best = null;
            Pick chosen = null;
            double top = 0;
            boolean stays = false;
            for (Candidate c : left) {
                Pick p = fill(c, budget, options, filters);
                if (p == null) {
                    continue;
                }
                double score = (double) c.safeProfit * p.quantity / p.take.hours();
                boolean here = onScreen.contains(c.flip.id());
                if (here == stays ? score > top : here && score > 0) {
                    top = score;
                    stays = here;
                    best = c;
                    chosen = p;
                }
            }
            if (best == null) {
                break;
            }
            left.remove(best);
            picks.add(chosen);
            rest -= chosen.cost;
        }
        if (!left.isEmpty() && picks.size() < slots) {
            refused.put("do not fit the bank per slot, the time or your minimum profit", left.size());
        }
        picks.sort(Comparator.comparingDouble(Pick::profitPerHour).reversed());
        return new Result(List.copyOf(picks), slots, options.bank() - rest,
                picks.size() == slots ? "" : shortage(flips.size(), skips, refused));
    }

    /** {today's margin as a multiple of the 24-hour one, profit each at the 24-hour averages}, or null without those averages. */
    private static double[] margins(PriceFeed.Market market, Flip flip, boolean useTax) {
        JsonObject day = Json.object(market.daily.get(Integer.toString(flip.id())));
        double low = Json.toDouble(Json.get(day, "avgLowPrice"), 0), high = Json.toDouble(Json.get(day, "avgHighPrice"), 0);
        if (!(low > 0 && high > low)) {
            return null;
        }
        double profit = high - low - (useTax ? GeTax.resaleCost((long) high, flip.name()) : 0);
        return new double[] {(market.high(flip.id()) - market.low(flip.id())) / (high - low), profit, high, low};
    }

    /** Why this flip gets no slot, or null. */
    private static String refuse(PriceFeed.Market market, Flip f, Options o, double[] margins, long now) {
        Risk r = o.risk();
        if (Math.min(f.volumeBuy(), f.volumeSell()) < r.dailyTrades) {  // the scan lets a side without trades through
            return "trade too little";
        }
        long oldest = Math.min(f.highTime(), f.lowTime());
        if (oldest <= 0 || now - oldest > r.ageMinutes * 60L) {
            return "have old prices";
        }
        if (margins == null || margins[1] <= 0 || margins[0] > r.spread || market.high(f.id()) > margins[2] * r.rise
                || f.roi() > r.maxRoi) {
            return "have a margin that was not there over the last 24 hours";
        }
        if (GRADES.indexOf(f.grade()) > GRADES.indexOf(r.grade)) {
            return "score too low for this risk";
        }
        if (r != Risk.BOLD && market.high(f.id()) - market.low(f.id()) <= 1) {
            return "have only 1 gp between buying and selling, so you wait behind everyone else";
        }
        // Falling fast: what is bought now may have to be sold for less.
        if (market.low(f.id()) < margins[3] * (2 - r.rise) || r == Risk.CAREFUL && f.trend() == Trend.DOWN) {
            return "are falling in price";
        }
        return null;
    }

    /** This flip in a slot with this much money, or null when it does not fit. */
    private static Pick fill(Candidate c, long budget, Options o, Filters filters) {
        Flip f = c.flip;
        long volume = Math.max(1, (long) (Math.min(f.volumeBuy(), f.volumeSell()) * 0.1));  // as the scan
        long quantity = Math.min(Math.min(f.limit(), volume), Math.min(budget / f.buy(), TakeTime.quantityWithin(c.pace, o.maxHours())));
        long profit = quantity * f.profitUnit();
        if (quantity < 1 || filters.minEstProfit() != null && profit < filters.minEstProfit()
                || filters.maxEstProfit() != null && profit > filters.maxEstProfit()
                || filters.minQty() != null && quantity < filters.minQty() || filters.maxQty() != null && quantity > filters.maxQty()) {
            return null;
        }
        TakeTime.Take take = TakeTime.of(c.pace[0], c.pace[1], quantity, f.limit());
        String margin = c.margin >= 0.8 && c.margin <= 1.25 ? "usual margin" : String.format(Locale.US, "%.1fx usual margin", c.margin);
        return new Pick(f, quantity, quantity * f.buy(), profit, take,
                count(Math.min(f.volumeBuy(), f.volumeSell())) + " traded a day, " + margin);
    }

    private static String count(long n) {
        return n < 10_000 ? String.format(Locale.US, "%,d", n) : n < 1_000_000 ? n / 1000 + "K" : String.format(Locale.US, "%.1fM", n / 1e6);
    }

    private static double highest(Number chosen, double least) {
        return chosen == null ? least : Math.max(chosen.doubleValue(), least);
    }

    private static String shortage(int flips, int skipped, Map<String, Integer> refused) {
        if (flips == 0) {
            return "No item passes your filters and this risk right now.";
        }
        List<String> parts = new ArrayList<>();
        refused.entrySet().stream().sorted(Map.Entry.<String, Integer>comparingByValue().reversed()).limit(3)
                .forEach(e -> parts.add(String.format(Locale.US, "%,d %s", e.getValue(), e.getKey())));
        if (skipped > 0) {
            parts.add(String.format(Locale.US, "%,d skipped by you", skipped));
        }
        return String.format(Locale.US, "No other item is good enough. Of %,d flips: %s.", flips, String.join("; ", parts));
    }

    /** The scan only looks at members' items, so it gets a list in which the free items take their place. */
    private static PriceFeed.Market freeToPlay(PriceFeed.Market market) throws IOException {
        JsonArray free = new JsonArray();
        JsonObject latest = new JsonObject(), daily = new JsonObject(), hourly = new JsonObject();
        Set<String> ids = new HashSet<>();
        for (JsonElement e : market.mapping) {
            JsonObject item = Json.object(e);
            if (item != null && item.has("members") && !Json.truthy(item.get("members")) && ids.add(Long.toString(Json.num(item, "id")))) {
                JsonObject copy = item.deepCopy();
                copy.addProperty("members", true);
                free.add(copy);
            }
        }
        if (free.isEmpty()) {
            return null;
        }
        for (String id : ids) {
            copy(market.latest, latest, id);
            copy(market.daily, daily, id);
            copy(market.hourly, hourly, id);
        }
        return latest.isEmpty() ? null : PriceFeed.Market.of(market.world(), free.toString(), data(latest), data(daily), data(hourly), market.loadedAtSeconds());
    }

    private static void copy(JsonObject from, JsonObject to, String id) {
        if (from.has(id)) {
            to.add(id, from.get(id));
        }
    }

    private static String data(JsonObject table) {
        JsonObject o = new JsonObject();
        o.add("data", table);
        return o.toString();
    }
}
