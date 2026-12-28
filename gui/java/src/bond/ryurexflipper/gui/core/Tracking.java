package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.World;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.net.http.HttpResponse;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * The owner's own flips as the server tracked them, and the profit figures of them. The figures are a port of
 * trackingStats.ts of the website: profit is est_profit, a win is a profit above zero, ROI is profit over gold spent,
 * tax is what the sale price lost beyond the profit per unit.
 */
public final class Tracking {
    /** The most the server sends in one answer. */
    public static final int LIMIT = 2000;
    public static final long DAY = 86_400;
    private static final int CHART_DAYS = 120, NAME_LENGTH = 80;

    private Tracking() {}

    /** One tracked flip. An open one has no sale yet. Times are Unix seconds, money is in gp. */
    public record Flip(long id, int itemId, String name, long buy, long sell, long qty, long profitUnit, long profit,
                       double roi, long time, boolean open) {}

    /** The newest flips first. cut: the server's limit was reached, so older ones may be missing. */
    public record Result(List<Flip> flips, boolean cut) {}

    public record Day(long day, long profit, long cumulative) {}

    public record ItemStat(int itemId, String name, int flips, long profit, long spent, double roi) {}

    public record Extreme(String name, long profit) {}

    /** best and worst are null without flips. */
    public record Stats(int flips, long profit, int wins, double winRate, long avgProfit, long spent, double roi,
                        long taxPaid, Extreme best, Extreme worst, List<Day> daily, List<ItemStat> items) {}

    /** The server refused the API key. */
    public static final class Refused extends IOException {
        Refused() {
            super("The server rejected the API key. Log in again on the Settings tab.");
        }
    }

    /** Blocking. All flips, open and closed, of one game. */
    public static Result load(Account account, World world) throws IOException {
        HttpResponse<String> response = account.getWithKey("/api/v1/plugin/tracking?status=all&limit=" + LIMIT
                + "&world=" + (world == World.HC ? "hc" : "main"));
        int status = response.statusCode();
        if (status == 401 || status == 403) {
            throw new Refused();
        }
        if (status != 200) {
            throw new IOException(switch (status) {
                case 400 -> world == World.HC ? "This server has Hardcore support switched off."
                        : "The server did not accept the request (HTTP 400).";
                case 404 -> "This server has no tracking (an older engine).";
                case 429 -> "Too many requests. The flips are read again later.";
                default -> "The flips could not be read (HTTP " + status + ").";
            });
        }
        return parse(response.body(), LIMIT);
    }

    static Result parse(String body, int limit) throws IOException {
        JsonElement rows = Json.get(Json.object(Json.parse(body)), "rows");
        if (rows == null || !rows.isJsonArray()) {
            throw new IOException("The server sent an unusable answer about your flips.");
        }
        List<Flip> flips = new ArrayList<>();
        for (JsonElement e : rows.getAsJsonArray()) {
            JsonObject row = Json.object(e);
            if (row == null) {
                continue;
            }
            int itemId = (int) Math.max(0, Math.min(Integer.MAX_VALUE, number(row, "item_id")));
            String name = text(row, "name", "item_name");
            if (name.isEmpty()) {
                name = itemId > 0 ? "Item " + itemId : "Unknown item";
            }
            flips.add(new Flip(Math.round(number(row, "id")), itemId, name,
                    Math.round(number(row, "buy", "buy_price")), Math.round(number(row, "sell", "sell_price")),
                    Math.round(number(row, "qty")), Math.round(number(row, "profit_unit", "margin_gp")),
                    Math.round(number(row, "est_profit")), number(row, "roi_pct"),
                    Math.round(number(row, "ts", "timestamp", "created_at")),
                    !"closed".equalsIgnoreCase(text(row, "status"))));
        }
        return new Result(List.copyOf(flips), rows.getAsJsonArray().size() >= limit);
    }

    /** The first of these fields that holds a number other than zero. */
    private static double number(JsonObject row, String... keys) {
        for (String key : keys) {
            double value = Json.toDouble(Json.get(row, key), 0);
            if (Double.isFinite(value) && value != 0) {
                return value;
            }
        }
        return 0;
    }

    private static String text(JsonObject row, String... keys) {
        for (String key : keys) {
            StringBuilder out = new StringBuilder();
            Json.text(row, key, "").strip().codePoints().filter(c -> !Character.isISOControl(c))
                    .limit(NAME_LENGTH).forEach(out::appendCodePoint);
            if (!out.isEmpty()) {
                return out.toString();
            }
        }
        return "";
    }

    /** Profit of the flips of the last so many seconds before now. */
    public static long profitSince(List<Flip> flips, long now, long seconds) {
        return flips.stream().filter(f -> f.time() >= now - seconds).mapToLong(Flip::profit).sum();
    }

    public static Stats stats(List<Flip> flips, long now) {
        long profit = 0, spent = 0, taxPaid = 0;
        int wins = 0;
        Extreme best = null, worst = null;
        Map<Long, Long> byDay = new HashMap<>();
        Map<Integer, ItemStat> items = new LinkedHashMap<>();
        for (Flip f : flips) {
            long p = f.profit(), paid = f.buy() * f.qty();
            profit += p;
            wins += p > 0 ? 1 : 0;
            spent += paid;
            taxPaid += Math.max(0, (f.sell() - f.buy() - f.profitUnit()) * f.qty());
            if (best == null || p > best.profit()) {
                best = new Extreme(f.name(), p);
            }
            if (worst == null || p < worst.profit()) {
                worst = new Extreme(f.name(), p);
            }
            if (f.time() > 0) {
                byDay.merge(f.time() / DAY, p, Long::sum);
            }
            int key = f.itemId() > 0 ? f.itemId() : -1 - items.size();  // without an id every flip is on its own
            ItemStat old = items.getOrDefault(key, new ItemStat(f.itemId(), f.name(), 0, 0, 0, 0));
            items.put(key, new ItemStat(old.itemId(), old.name(), old.flips() + 1, old.profit() + p, old.spent() + paid, 0));
        }
        List<ItemStat> ranked = items.values().stream()
                .map(s -> new ItemStat(s.itemId(), s.name(), s.flips(), s.profit(), s.spent(), percent(s.profit(), s.spent())))
                .sorted(Comparator.comparingLong(ItemStat::profit).reversed()).toList();
        int count = flips.size();
        return new Stats(count, profit, wins, percent(wins, count), count == 0 ? 0 : Math.round(profit / (double) count),
                spent, percent(profit, spent), taxPaid, best, worst, daily(byDay, now), ranked);
    }

    /** Every day up to today, at most CHART_DAYS of them; the days before those still count in the running total. */
    private static List<Day> daily(Map<Long, Long> byDay, long now) {
        List<Day> daily = new ArrayList<>();
        if (byDay.isEmpty()) {
            return daily;
        }
        long first = Long.MAX_VALUE, last = now / DAY;
        for (long day : byDay.keySet()) {
            first = Math.min(first, day);
            last = Math.max(last, day);
        }
        first = Math.max(first, last - (CHART_DAYS - 1));
        long running = 0;
        for (Map.Entry<Long, Long> e : byDay.entrySet()) {
            running += e.getKey() < first ? e.getValue() : 0;
        }
        for (long day = first; day <= last; day++) {
            long value = byDay.getOrDefault(day, 0L);
            running += value;
            daily.add(new Day(day * DAY, value, running));
        }
        return daily;
    }

    private static double percent(double part, double whole) {
        return whole == 0 ? 0 : part * 100 / whole;
    }
}
