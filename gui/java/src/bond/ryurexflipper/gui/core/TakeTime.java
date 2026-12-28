package bond.ryurexflipper.gui.core;

import com.google.gson.JsonObject;
import java.util.Locale;

/**
 * About how long it takes to buy and then sell a quantity. People who sell at once fill our buy offer and people who
 * buy at once fill our sell offer, so each side has its own pace: the mean of the last hour and an average hour of the
 * last day. Only a share of that volume comes at our price and to us. On top of that comes a wait until the market
 * reaches our price.
 *
 * The shares and the waits come from tools-java/take_time_check.py: 112 items, 15 days, fitted on half of the items and
 * the first half of the days, tested on the others. About half of the tested cases took LOW to HIGH times the estimate,
 * a quarter took longer. The check assumes we get half of the volume at our price; prices cannot show the real share.
 */
public final class TakeTime {
    static final double BUY_SHARE = 0.3, SELL_SHARE = 0.4, BUY_WAIT = 1, SELL_WAIT = 2;
    static final double LOW = 0.5, HIGH = 2.8;
    private static final double LIMIT_HOURS = 4;

    private TakeTime() {}

    /** Hours. An unknown time is NaN. */
    public record Take(double buyHours, double sellHours) {
        public static final Take UNKNOWN = new Take(Double.NaN, Double.NaN);

        public double hours() { return buyHours + sellHours; }
        public boolean known() { return !Double.isNaN(hours()); }

        /** For sorting; unknown counts as the longest. */
        public long minutes() { return known() ? Math.round(Math.min(hours(), 1e9) * 60) : Long.MAX_VALUE; }

        /** "2 h to 11 h". */
        public String text() {
            return known() ? span(hours() * LOW) + " to " + span(hours() * HIGH) : "Unknown";
        }

        /** "2-11h", for a narrow column. */
        public String brief() {
            if (!known()) {
                return "?";
            }
            double low = hours() * LOW, high = hours() * HIGH;
            return high >= 48 ? number(low / 24) + "-" + number(high / 24) + "d" : number(low) + "-" + number(high) + "h";
        }

        public String detail() {
            return known() ? "Buying " + about(buyHours) + ", selling " + about(sellHours) + ". In a test on past prices about"
                    + " half of the flips took " + text() + ", a quarter took longer."
                    : "Unknown: nobody traded on one of the two sides.";
        }
    }

    public static Take of(PriceFeed.Market market, int id, long quantity, long limit) {
        double[] pace = pace(market, id);
        return of(pace[0], pace[1], quantity, limit);
    }

    /** Units per hour: {sold at once, which fills our buy offer; bought at once, which fills our sell offer}. */
    static double[] pace(PriceFeed.Market market, int id) {
        String key = Integer.toString(id);
        JsonObject day = Json.object(market.daily.get(key)), hour = Json.object(market.hourly.get(key));
        boolean hours = !market.hourly.isEmpty();  // without the table there is only the day; an item missing in it did not trade
        return new double[] {side(day, hour, hours, "lowPriceVolume"), side(day, hour, hours, "highPriceVolume")};
    }

    private static double side(JsonObject day, JsonObject hour, boolean hours, String key) {
        double usual = Math.max(0, Json.num(day, key)) / 24.0;
        return hours ? (usual + Math.max(0, Json.num(hour, key))) / 2 : usual;
    }

    static Take of(double soldPerHour, double boughtPerHour, long quantity, long limit) {
        if (!(soldPerHour > 0 && boughtPerHour > 0) || quantity <= 0) {
            return Take.UNKNOWN;
        }
        double buy = BUY_WAIT + quantity / (soldPerHour * BUY_SHARE);
        if (limit > 0 && quantity > limit) {  // the next batch can only start when the 4 hours are over
            buy = Math.max(buy, (quantity - 1) / limit * LIMIT_HOURS + BUY_WAIT);
        }
        return new Take(buy, SELL_WAIT + quantity / (boughtPerHour * SELL_SHARE));
    }

    /** The most that is bought and sold within this many hours, or 0. */
    static long quantityWithin(double[] pace, double hours) {
        double room = hours - BUY_WAIT - SELL_WAIT;
        if (!(pace[0] > 0 && pace[1] > 0) || room <= 0) {
            return 0;
        }
        return (long) Math.min(1e12, room / (1 / (pace[0] * BUY_SHARE) + 1 / (pace[1] * SELL_SHARE)));
    }

    public static String about(double hours) {
        return "about " + span(hours);
    }

    /** "40 min", "3 h" or "4 days". */
    static String span(double hours) {
        if (hours < 0.96) {
            return Math.max(5, Math.round(hours * 12) * 5) + " min";
        }
        if (hours < 48) {
            return number(hours) + " h";
        }
        return number(hours / 24) + " days";
    }

    private static String number(double v) {
        double halves = Math.round(v * 2) / 2.0;
        return v < 5 && halves != Math.rint(halves) ? String.format(Locale.US, "%.1f", halves) : String.format(Locale.US, "%,d", Math.round(v));
    }
}
