package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.PriceFeed.Market;
import bond.ryurexflipper.gui.core.PriceFeed.SixHours;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** The market scans of the Python app: dips, dumps and snipes. Pure calculations on prices that are already loaded. */
public final class Scans {
    public enum Kind { DIP, DUMP }

    /** A dip or dump worth telling about. total: the profit on all units. drop: percent under the average of the last hour. */
    public record Alert(Kind kind, int id, String name, long buy, long sellTarget, long total, double roi, double drop) {}

    /** An item under its average of the last hour. units: how many the volume and buy limit allow. Flagged: far enough under it. */
    public record Dip(int id, String name, long buy, long hourAverage, long sellTarget, long profit, double roi, double score,
                      long units, long total, long limit, long dailyVolume, long lastTrade, boolean flagged) {}

    /** An item whose price to buy at once fell under its average of the last hour. drop: in percent. sellNow: what a sale gives at once. */
    public record Dump(int id, String name, long buy, long sellNow, long hourAverage, long sellTarget, long profit, double roi,
                       double drop, double score, long units, long total, long limit, long dailyVolume, double hoursAgo,
                       long lastTrade) {}

    /** An item that is hardly traded, longest silent first. hoursAgo is 999 when it is unknown. */
    public record Snipe(int id, String name, double hoursAgo, double middle, long high, long low, double volumePerHour,
                        double spread, long profit, double roi, long total, long limit) {}

    private static final int ALERTS_PER_KIND = 5;
    /** A dump is only worth telling about when the item is traded this much, whatever the list was asked for. */
    private static final long ALERT_VOLUME = 20_000;
    /** The highest price the game holds; a price at it means nothing. */
    private static final long PRICE_CAP = 2_147_483_647L;

    private Scans() {}

    /** _compute_single_dip_row and _dip_sort_results. */
    public static List<Dip> dips(Market market, ScanSettings settings, Set<Integer> blocked) {
        double alpha = 1 + settings.dipDrop() / 100;
        List<Dip> rows = new ArrayList<>();
        for (JsonElement e : market.mapping) {
            JsonObject item = Json.object(e);
            int id = (int) Json.num(item, "id");
            if (id <= 0 || blocked.contains(id)) {
                continue;
            }
            String key = Integer.toString(id);
            JsonObject latest = Json.object(market.latest.get(key));
            JsonObject hour = Json.object(market.hourly.get(key));
            long low = Json.num(latest, "low"), hourLow = Json.num(hour, "avgLowPrice");
            if (low <= 0 || hourLow <= 0) {
                continue;
            }
            String name = Json.text(item, "name", "Item " + id);
            long sell = Math.max(Math.max(Json.num(hour, "avgHighPrice"), hourLow), Json.num(latest, "high"));
            long profit = sell - low - GeTax.resaleCost(sell, name);
            double roi = (double) profit / low * 100;
            if (profit <= 0 || roi < settings.dipRoi()) {
                continue;
            }
            long hourVolume = Json.num(hour, "lowPriceVolume");
            long limit = Json.num(item, "limit");
            long units = Math.max(0, limit > 0 ? Math.min(limit, hourVolume) : hourVolume);
            long daily = volume(market.daily, key);
            if (daily <= 0) {
                daily = Math.max(0, volume(market.hourly, key)) * 24;
            }
            rows.add(new Dip(id, name, low, hourLow, sell, profit, roi, hourLow / (low * alpha), units, profit * units,
                    limit, Math.max(0, daily), lastTrade(latest), hourLow > low * alpha));
        }
        rows.sort(Comparator.comparing((Dip d) -> !d.flagged())
                .thenComparing(Comparator.comparingLong(Dip::total).reversed()));
        return List.copyOf(rows);
    }

    /** _compute_single_dump_row and _dump_sort_results. */
    public static List<Dump> dumps(Market market, ScanSettings settings, Set<Integer> blocked, long nowSeconds) {
        double alpha = 1 + settings.dumpDrop() / 100;
        List<Dump> rows = new ArrayList<>();
        for (JsonElement e : market.mapping) {
            JsonObject item = Json.object(e);
            int id = (int) Json.num(item, "id");
            if (id <= 0 || blocked.contains(id)) {
                continue;
            }
            String key = Integer.toString(id);
            JsonObject latest = Json.object(market.latest.get(key));
            long buy = Json.num(latest, "high");
            long average = Json.num(Json.object(market.hourly.get(key)), "avgHighPrice");
            if (buy <= 0 || average <= 0) {
                continue;
            }
            JsonObject day = Json.object(market.daily.get(key));
            long lowVolume = Json.num(day, "lowPriceVolume"), highVolume = Json.num(day, "highPriceVolume");
            long daily = lowVolume + highVolume;
            long lastTrade = lastTrade(latest);
            double hoursAgo = lastTrade > 0 ? Math.max(0, (nowSeconds - lastTrade) / 3600.0) : 999;
            if (daily < settings.dumpVolume() || hoursAgo > settings.dumpHours() || average <= buy * alpha) {
                continue;
            }
            String name = Json.text(item, "name", "Item " + id);
            long sell = Math.max(average, buy);
            long profit = sell - buy - GeTax.resaleCost(sell, name);
            double roi = (double) profit / buy * 100;
            if (profit <= 0 || roi < settings.dumpRoi()) {
                continue;
            }
            long limit = Json.num(item, "limit");
            long side = Math.min(lowVolume, highVolume);
            long units = Math.max(0, limit > 0 ? Math.min(limit, side) : side);
            double drop = (double) (average - buy) / average * 100;
            rows.add(new Dump(id, name, buy, Json.num(latest, "low"), average, sell, profit, roi, drop,
                    drop * Math.log10(Math.max(daily, 10)), units, profit * units, limit, Math.max(0, daily), hoursAgo,
                    lastTrade));
        }
        rows.sort(Comparator.comparingDouble(Dump::score).reversed()
                .thenComparing(Comparator.comparingLong(Dump::total).reversed()));
        return List.copyOf(rows);
    }

    /**
     * compute_snipe_candidates and _snipe_row_profit_metrics of snipe.py and the app. Unlike the Python app, items shown
     * before are not hidden and the list is always up to 500 long.
     */
    public static List<Snipe> snipes(Market market, SixHours sixHours, ScanSettings settings, Set<Integer> blocked,
                                     long nowSeconds) {
        List<Snipe> rows = new ArrayList<>();
        for (JsonElement e : market.mapping) {
            JsonObject item = Json.object(e);
            int id = (int) Json.num(item, "id");
            if (id <= 0 || blocked.contains(id)) {
                continue;
            }
            String key = Integer.toString(id);
            JsonObject latest = Json.object(market.latest.get(key));
            JsonObject six = Json.object(sixHours.table.get(key));
            long high = Json.num(latest, "high"), low = Json.num(latest, "low");
            high = high != 0 ? high : Json.num(six, "avgHighPrice");
            low = low != 0 ? low : Json.num(six, "avgLowPrice");
            if (high == PRICE_CAP || low == PRICE_CAP) {
                continue;
            }
            boolean both = high != 0 && low != 0;
            double middle = both ? (high + low) / 2.0 : 0;
            double perHour = volume(sixHours.table, key) / 6.0;
            if (middle < settings.snipeMinPrice()
                    || settings.snipeMaxPrice() > 0 && middle > settings.snipeMaxPrice()
                    || perHour > settings.snipeVolume()) {
                continue;
            }
            // not held at 0: as in Python, a trade stamped after "now" drops the item even without a minimum
            long lastTrade = lastTrade(latest);
            double hoursAgo = lastTrade > 0 ? (nowSeconds - lastTrade) / 3600.0 : 999;
            if (hoursAgo < settings.snipeHours()) {
                continue;
            }
            String name = Json.text(item, "name", "");
            double spread = low > 0 ? (double) (high - low) / low * 100 : 0;
            boolean priced = high > 0 && low > 0;
            long profit = priced ? high - low - GeTax.resaleCost(high, name) : 0;
            double roi = priced ? (double) profit / low * 100 : 0;
            long limit = Json.num(item, "limit");
            double units = limit != 0 ? Math.min(limit, perHour * 24) : perHour * 24;
            long total = profit > 0 && units > 0 ? Math.round(profit * units) : 0;
            rows.add(new Snipe(id, name, hoursAgo, middle, high, low, perHour, spread, profit, roi, total, limit));
        }
        rows.sort(Comparator.comparingDouble(Snipe::hoursAgo).reversed());
        return List.copyOf(rows.subList(0, Math.min(FlipScanner.MAX_ROWS, rows.size())));
    }

    /** The best few of the ticked kinds from the minimum profit on, dumps first; an item only once. */
    public static List<Alert> alerts(List<Dip> dips, List<Dump> dumps, ScanSettings settings) {
        List<Alert> found = new ArrayList<>();
        Set<Integer> told = new HashSet<>();
        if (settings.dumpAlerts()) {
            for (Dump d : dumps) {
                if (found.size() < ALERTS_PER_KIND && d.total() >= settings.alertMinimum()
                        && d.dailyVolume() >= ALERT_VOLUME && told.add(d.id())) {
                    found.add(new Alert(Kind.DUMP, d.id(), d.name(), d.buy(), d.sellTarget(), d.total(), d.roi(), d.drop()));
                }
            }
        }
        if (settings.dipAlerts()) {
            int most = found.size() + ALERTS_PER_KIND;
            for (Dip d : dips) {
                if (found.size() < most && d.flagged() && d.total() >= settings.alertMinimum() && told.add(d.id())) {
                    double drop = (double) (d.hourAverage() - d.buy()) / d.hourAverage() * 100;
                    found.add(new Alert(Kind.DIP, d.id(), d.name(), d.buy(), d.sellTarget(), d.total(), d.roi(), drop));
                }
            }
        }
        return List.copyOf(found);
    }

    private static long volume(JsonObject table, String key) {
        JsonObject row = Json.object(table.get(key));
        return Json.num(row, "highPriceVolume") + Json.num(row, "lowPriceVolume");
    }

    private static long lastTrade(JsonObject latest) {
        return Math.max(Json.num(latest, "highTime"), Json.num(latest, "lowTime"));
    }
}
