package bond.ryurexflipper.gui.core;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * What to do with each Grand Exchange offer at the latest prices. It began as a copy of slot_advisor.py. Where that
 * module is wrong, this class differs on purpose; parity_slot_advisor.py lists the differences and fails on any other.
 */
public final class SlotAdvisor {
    public static final int SLOTS = 8;

    public enum Action { RAISE_BID, LOWER_ASK, LOWER_BID, RAISE_ASK, ABORT, SELL_NOW, HOLD_LOSS, COMPLETE, COLLECT_CANCELLED, OK,
        NO_DATA, NO_PRICE }

    /**
     * One occupied slot, counted from 0. status: BUYING, SELLING, BOUGHT, SOLD, CANCELLED_BUY or CANCELLED_SELL.
     * started: when the offer last changed (Unix seconds, 0 when unknown); the plugin does not send when it was placed.
     */
    public record Offer(int slot, int id, String name, boolean buying, String status, long price, long filled, long total,
                        double started) {}

    /** What the plugin sent last. account: the character, or "" when nothing was ever sent. savedAt: Unix seconds. */
    public record Feed(String account, long savedAt, List<Offer> offers) {
        /** Hardcore characters are kept apart by the server with this ending. */
        public boolean hardcore() { return account.endsWith("__hc"); }
        public String character() { return hardcore() ? account.substring(0, account.length() - 4) : account; }
    }

    /** adjust, cancel: how far the market may be off, as a share. A large gap after staleSeconds without change means cancel. */
    public record Limits(double adjust, double cancel, double staleSeconds) {
        public static final Limits DEFAULT = new Limits(0.01, 0.05, 2 * 3600);
    }

    /** high and low are 0 when there is no price. suggested and impact are null when they do not apply. */
    public record Advice(Offer offer, long high, long low, Action action, Long suggested, Long impact, String detail) {}

    /** A cancelled offer keeps its slot until it is collected. */
    private static final Set<String> OCCUPIED = Set.of("BUYING", "SELLING", "BOUGHT", "SOLD", "CANCELLED_BUY", "CANCELLED_SELL");

    private SlotAdvisor() {}

    /** The answer of GET /api/v1/plugin/slots. Slots that cannot be read are left out. */
    static Feed feed(JsonObject answer) {
        List<Offer> offers = new ArrayList<>();
        JsonObject slots = Json.object(Json.get(answer, "lastOffers"));
        if (slots != null) {
            for (var entry : slots.entrySet()) {
                Offer offer = offer(entry.getKey(), Json.object(entry.getValue()));
                if (offer != null) {
                    offers.add(offer);
                }
            }
        }
        offers.sort(Comparator.comparingInt(Offer::slot));
        return new Feed(Json.text(answer, "accountName", ""), Json.num(answer, "saved_at"), List.copyOf(offers));
    }

    private static Offer offer(String slot, JsonObject o) {
        String status = Json.text(o, "st", "EMPTY");
        if (o == null || !OCCUPIED.contains(status) || !slot.matches("[0-7]")) {
            return null;
        }
        int id = (int) Json.num(o, "id");
        JsonElement name = o.get("name");
        double started = Json.toDouble(o.get("tradeStartedAt"), 0);
        started = started <= 0 ? 0 : started > 1e12 ? started / 1000 : started;
        return new Offer(Integer.parseInt(slot), id, name == null || name.isJsonNull() ? "item#" + id : Json.text(o, "name", ""),
                Json.bool(o, "b", true), status, Json.num(o, "p"), Json.num(o, "cQIT"), Json.num(o, "tQIT"), started);
    }

    /** The slots without an offer in this list. */
    public static int free(List<Offer> offers) {
        return SLOTS - (int) offers.stream().map(Offer::slot).distinct().count();
    }

    public static List<Advice> analyze(List<Offer> offers, PriceFeed.Market market, Limits limits, double now) {
        return offers.stream().map(o -> {
            var item = o.name().isBlank() || o.name().startsWith("item#") ? market.item(o.id()) : null;
            Offer named = item == null ? o : new Offer(o.slot(), o.id(), item.name(), o.buying(), o.status(), o.price(),
                    o.filled(), o.total(), o.started());  // the tax depends on the name
            return advise(named, market.high(o.id()), market.low(o.id()), limits, now);
        }).toList();
    }

    static Advice advise(Offer o, long high, long low, Limits limits, double now) {
        long price = o.price();
        if (o.status().equals("SOLD")) {
            return new Advice(o, high, low, Action.COMPLETE, null, null, "Sold — collect GP");
        }
        if (o.status().startsWith("CANCELLED")) {
            return new Advice(o, high, low, Action.COLLECT_CANCELLED, null, null, "Cancelled " + (o.buying() ? "buy" : "sell")
                    + " offer, " + gp(o.filled()) + " of " + gp(o.total()) + (o.buying() ? " bought" : " sold")
                    + ". Collect it: the slot stays taken until you do.");
        }
        if (o.status().equals("BOUGHT")) {
            return bought(o, high, low);
        }
        if (price <= 0) {
            return new Advice(o, high, low, Action.NO_PRICE, null, null, "The plugin did not send this offer's listed price");
        }
        if (high == 0 && low == 0) {
            return new Advice(o, high, low, Action.NO_DATA, null, null, "No live price available");
        }
        // Offers that pay more, or ask less, than the market needs.
        String filling = " Such an offer normally fills at once at the best counter offer, so this matters mostly if it is still open.";
        if (o.buying() && high > 0 && (double) (price - high) / high > limits.adjust()) {
            return new Advice(o, high, low, Action.LOWER_BID, high, null, "Bid " + gp(price) + " is "
                    + percent((double) (price - high) / high) + " above market hi " + gp(high) + " → " + gp(high) + " is enough." + filling);
        }
        if (!o.buying() && low > 0 && (double) (low - price) / low > limits.adjust()) {
            return new Advice(o, high, low, Action.RAISE_ASK, low, null, "Ask " + gp(price) + " is "
                    + decimal((double) (low - price) / low * 100) + "% below market lo " + gp(low) + " → " + gp(low) + " is enough." + filling);
        }
        double age = o.started() > 0 ? now - o.started() : 0;
        long left = Math.max(0, o.total() - o.filled());
        if (o.buying() && low > 0) {
            double drift = (double) (low - price) / price;
            long better = low + 1, impact = -(better - price) * left;
            if (drift <= limits.adjust()) {
                return new Advice(o, high, low, Action.OK, null, null,
                        "Bid " + gp(price) + " vs market lo " + gp(low) + " (" + percent(drift) + ")");
            }
            if (age > limits.staleSeconds() && drift > limits.cancel()) {
                return new Advice(o, high, low, Action.ABORT, better, impact, "No change for " + decimal(age / 3600) + " h, market "
                        + percent(drift) + " above bid — cancel & re-enter at " + gp(better));
            }
            return new Advice(o, high, low, Action.RAISE_BID, better, impact, "Market lo " + gp(low) + " is " + percent(drift)
                    + " above bid " + gp(price) + " → raise to " + gp(better));
        }
        if (!o.buying() && high > 0) {
            double drift = (double) (price - high) / high;
            long better = Math.max(1, high - 1);
            long impact = (better - GeTax.tax(better, o.name())) * left - (price - GeTax.tax(price, o.name())) * left;
            if (drift <= limits.adjust()) {
                return new Advice(o, high, low, Action.OK, null, null,
                        "Ask " + gp(price) + " vs market hi " + gp(high) + " (" + percent(drift) + ")");
            }
            if (age > limits.staleSeconds() && drift > limits.cancel()) {
                return new Advice(o, high, low, Action.ABORT, better, impact, "No change for " + decimal(age / 3600) + " h, ask "
                        + percent(drift) + " above market — cancel & re-enter at " + gp(better));
            }
            return new Advice(o, high, low, Action.LOWER_ASK, better, impact, "Ask " + gp(price) + " is " + percent(drift)
                    + " above market hi " + gp(high) + " → lower to " + gp(better));
        }
        return new Advice(o, high, low, Action.NO_DATA, null, null, "Incomplete price data for this offer");
    }

    /** A bought item still to be sold. The offer price stands for what was paid; the plugin does not send the GP spent. */
    private static Advice bought(Offer o, long high, long low) {
        if (high == 0) {
            return new Advice(o, high, low, Action.NO_DATA, null, null, "No live price for sell suggestion");
        }
        long price = o.price(), sell = Math.max(1, high - 1), net = sell - GeTax.resaleCost(sell, o.name()), gross = net - price;
        String after = GeTax.bond(o.name()) ? " after the 10% bond fee" : GeTax.exempt(o.name()) ? ", no tax on this item" : " after 2% tax";
        if (price > 0 && gross < 0) {
            return new Advice(o, high, low, Action.HOLD_LOSS, null, gross * o.filled(), "Selling at " + gp(sell) + " gives "
                    + gp(net) + "/ea" + after + ": " + signed(gross) + " (" + percent((double) gross / price) + ") on your "
                    + gp(price) + ", " + signed(gross * o.filled()) + " for " + gp(o.filled()) + ". Break-even sell price: "
                    + gp(breakEven(price, o.name())) + ". Market now: high " + gp(high) + ", low " + (low > 0 ? gp(low) : "unknown")
                    + ". Wait or sell: your choice.");
        }
        String detail = "List at " + gp(sell) + " → net " + gp(net) + "/ea" + after;
        if (price > 0) {
            detail += " | margin " + signed(gross) + " (" + percent((double) gross / price) + ") × " + gp(o.filled()) + " = "
                    + signed(gross * o.filled());
        }
        return new Advice(o, high, low, Action.SELL_NOW, sell, price > 0 ? gross * o.filled() : null, detail);
    }

    /** The lowest sell price that gives back at least what was paid, after tax (for a bond: after the fee). */
    public static long breakEven(long paid, String name) {
        long from = Math.max(1, paid), to = from * 2 + 5_000_010;  // the net never falls when the price rises
        while (from < to) {
            long middle = (from + to) / 2;
            if (middle - GeTax.resaleCost(middle, name) >= paid) {
                to = middle;
            } else {
                from = middle + 1;
            }
        }
        return from;
    }

    private static String gp(long v) { return String.format(Locale.US, "%,d", v); }

    private static String signed(long v) { return String.format(Locale.US, "%+,d", v); }

    /** Python's "+.1%": rounds the exact binary value, and keeps the sign of a small negative number. */
    private static String percent(double share) { return (share < 0 ? "" : "+") + decimal(share * 100) + "%"; }

    private static String decimal(double v) {
        String text = new BigDecimal(v).setScale(1, RoundingMode.HALF_EVEN).toPlainString();
        return v < 0 && !text.startsWith("-") ? "-" + text : text;
    }

    // ---- slots filled in by hand ----

    /** Slots filled in by hand; an empty list when there are none or the file is damaged. */
    public static List<Offer> load(Path file) {
        List<Offer> offers = new ArrayList<>();
        try {
            JsonElement all = Files.exists(file) ? Json.parse(Files.readString(file)) : null;
            if (all != null && all.isJsonArray()) {
                for (JsonElement e : all.getAsJsonArray()) {
                    JsonObject o = Json.object(e);
                    Offer offer = offer(Json.text(o, "slot", ""), o);
                    // A cancelled slot is simply removed by hand, so the form has no such status.
                    if (offer != null && !offer.status().startsWith("CANCELLED") && offer.id() > 0 && offers.stream().noneMatch(x -> x.slot() == offer.slot())) {
                        offers.add(offer);
                    }
                }
            }
        } catch (IOException e) {
            Log.info("The slots filled in by hand could not be read: " + e.getClass().getSimpleName());
        }
        offers.sort(Comparator.comparingInt(Offer::slot));
        return List.copyOf(offers);
    }

    public static void save(Path file, List<Offer> offers) throws IOException {
        JsonArray all = new JsonArray();
        for (Offer o : offers) {
            JsonObject row = new JsonObject();
            row.addProperty("slot", o.slot());
            row.addProperty("id", o.id());
            row.addProperty("name", o.name());
            row.addProperty("b", o.buying());
            row.addProperty("st", o.status());
            row.addProperty("p", o.price());
            row.addProperty("cQIT", o.filled());
            row.addProperty("tQIT", o.total());
            row.addProperty("tradeStartedAt", o.started());
            all.add(row);
        }
        Files.createDirectories(file.toAbsolutePath().getParent());
        Path temp = file.resolveSibling(file.getFileName() + ".tmp");
        Files.writeString(temp, all.toString());
        Files.move(temp, file, StandardCopyOption.REPLACE_EXISTING);
    }
}
