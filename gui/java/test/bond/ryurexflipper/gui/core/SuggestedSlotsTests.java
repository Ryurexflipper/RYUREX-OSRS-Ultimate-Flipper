package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.Filters;
import bond.ryurexflipper.gui.core.Model.World;
import bond.ryurexflipper.gui.core.SuggestedSlots.Options;
import bond.ryurexflipper.gui.core.SuggestedSlots.Pick;
import bond.ryurexflipper.gui.core.SuggestedSlots.Result;
import bond.ryurexflipper.gui.core.SuggestedSlots.Risk;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.stream.Collectors;

/** The time estimate and the choice of items. Run with main(); exits 1 when a check fails. No network. */
public final class SuggestedSlotsTests {
    private static final long NOW = 1_800_000_000L;
    private static int checks, failed;

    private static void check(boolean ok, String what) {
        checks++;
        if (!ok) {
            failed++;
            System.out.println("FAIL " + what);
        }
    }

    /** An item with its live prices, the averages of a day and the volume per side of a day. */
    private record Row(int id, long low, long high, double avgLow, double avgHigh, long sold, long bought, long limit, boolean members, long age) {
        static Row good(int id, long low) { return new Row(id, low, low * 110 / 100, low, low * 1.1, 200_000, 240_000, 10_000, true, 60); }
        Row live(long l, long h) { return new Row(id, l, h, avgLow, avgHigh, sold, bought, limit, members, age); }
        Row volume(long s, long b) { return new Row(id, low, high, avgLow, avgHigh, s, b, limit, members, age); }
        Row limit(long l) { return new Row(id, low, high, avgLow, avgHigh, sold, bought, l, members, age); }
        Row old(long seconds) { return new Row(id, low, high, avgLow, avgHigh, sold, bought, limit, members, seconds); }
        Row free() { return new Row(id, low, high, avgLow, avgHigh, sold, bought, limit, false, age); }
    }

    private static PriceFeed.Market market(List<Row> rows) throws IOException {
        List<String> mapping = new ArrayList<>(), latest = new ArrayList<>(), daily = new ArrayList<>(), hourly = new ArrayList<>();
        for (Row r : rows) {
            String id = "\"" + r.id + "\":";
            mapping.add("{\"id\":" + r.id + ",\"name\":\"Item " + r.id + "\",\"members\":" + r.members + ",\"limit\":" + r.limit + "}");
            latest.add(id + "{\"low\":" + r.low + ",\"high\":" + r.high + ",\"lowTime\":" + (NOW - r.age) + ",\"highTime\":" + (NOW - 30) + "}");
            daily.add(id + "{\"avgLowPrice\":" + r.avgLow + ",\"avgHighPrice\":" + r.avgHigh + ",\"lowPriceVolume\":" + r.sold + ",\"highPriceVolume\":" + r.bought + "}");
            hourly.add(id + "{\"lowPriceVolume\":" + r.sold / 24 + ",\"highPriceVolume\":" + r.bought / 24 + "}");
        }
        return PriceFeed.Market.of(World.MAIN, "[" + String.join(",", mapping) + "]", table(latest), table(daily), table(hourly), NOW);
    }

    private static String table(List<String> rows) { return "{\"data\":{" + String.join(",", rows) + "}}"; }

    private static final Filters FILTERS = new Filters(1, 0.0, 0, true, null, null, null, null, null, null, null, null, null, null, null, null, null, null);

    private static Result pick(List<Row> rows, Options o, Set<Integer> blocked, Set<Integer> skipped) throws IOException {
        return SuggestedSlots.pick(market(rows), FILTERS, o, blocked, skipped, Set.of(), NOW);
    }

    private static Result pick(List<Row> rows, Options o) throws IOException { return pick(rows, o, Set.of(), Set.of()); }

    private static Options options(long bank) { return new Options(bank, 24, true, Risk.NORMAL); }

    private static Set<Integer> ids(Result r) { return r.picks().stream().map(p -> p.flip().id()).collect(Collectors.toSet()); }

    private static List<Row> many(int count) {
        List<Row> rows = new ArrayList<>();
        for (int i = 1; i <= count; i++) {
            rows.add(Row.good(i, 1000 + i * 50));
        }
        return rows;
    }

    private static boolean near(double a, double b) { return Math.abs(a - b) < 1e-6; }

    private static void time() throws IOException {
        TakeTime.Take t = TakeTime.of(100, 50, 60, 1000);
        check(near(t.buyHours(), 1 + 60 / 30.0) && near(t.sellHours(), 2 + 60 / 20.0), "each side at its own pace");
        check(TakeTime.of(1000, 1000, 10, 100).minutes() < TakeTime.of(1000, 1000, 90, 100).minutes(), "more takes longer");
        for (TakeTime.Take none : List.of(TakeTime.of(0, 50, 1, 1), TakeTime.of(50, 0, 1, 1), TakeTime.of(5, 5, 0, 1), TakeTime.of(Double.NaN, 5, 1, 1))) {
            check(!none.known() && none.text().equals("Unknown") && none.brief().equals("?") && none.minutes() == Long.MAX_VALUE, "unknown, never 0");
        }
        check(near(TakeTime.of(1e6, 1e6, 100, 100).buyHours(), 1 + 100 / 3e5), "at the limit there is no extra wait");
        check(near(TakeTime.of(1e6, 1e6, 101, 100).buyHours(), 5) && near(TakeTime.of(1e6, 1e6, 301, 100).buyHours(), 13), "every full limit adds 4 hours");
        check(new TakeTime.Take(1, 3).text().equals("2 h to 11 h") && new TakeTime.Take(1, 3).brief().equals("2-11h"), "range " + new TakeTime.Take(1, 3).text());
        check(TakeTime.about(2 / 3.0).equals("about 40 min") && TakeTime.about(0.001).equals("about 5 min") && TakeTime.about(3).equals("about 3 h")
                && TakeTime.about(72).equals("about 3 days"), "words");
        check(new TakeTime.Take(30, 30).brief().equals("1.5-7d"), "days " + new TakeTime.Take(30, 30).brief());
        double[] pace = TakeTime.pace(market(List.of(Row.good(1, 1000).volume(2400, 4800))), 1);
        check(near(pace[0], 100) && near(pace[1], 200), "sold fills the buy offer, bought fills the sell offer");
        PriceFeed.Market quiet = PriceFeed.Market.of(World.MAIN, "[{\"id\":1,\"name\":\"A\",\"members\":true,\"limit\":5}]", "{\"data\":{\"1\":{\"low\":1,\"high\":2}}}",
                "{\"data\":{\"1\":{\"lowPriceVolume\":2400,\"highPriceVolume\":2400}}}", "{\"data\":{\"2\":{\"lowPriceVolume\":1}}}", NOW);
        check(near(TakeTime.pace(quiet, 1)[0], 50), "no trades in the last hour halves the pace");
        long most = TakeTime.quantityWithin(new double[] {100, 50}, 8.01);
        check(TakeTime.of(100, 50, most, 1 << 30).hours() <= 8.01 && TakeTime.of(100, 50, most + 1, 1 << 30).hours() > 8.01, "quantity within a time");
        check(TakeTime.quantityWithin(new double[] {100, 50}, 3) == 0 && TakeTime.quantityWithin(new double[] {0, 50}, 9) == 0, "no time, no quantity");
    }

    private static void choice() throws IOException {
        Result r = pick(many(12), options(20_000_000));
        check(r.picks().size() == 8 && ids(r).size() == 8 && r.shortage().isEmpty(), "eight different items");
        check(r.spent() <= 20_000_000 && r.spent() == r.picks().stream().mapToLong(Pick::cost).sum(), "never more than the bank");
        for (Pick p : r.picks()) {
            check(p.cost() <= 5_000_000 && p.quantity() >= 1 && p.quantity() <= p.flip().limit() && p.quantity() <= 20_000, "share, limit and volume");
            check(p.profit() == p.quantity() * p.flip().profitUnit() && p.cost() == p.quantity() * p.flip().buy(), "totals");
            check(p.flip().profitUnit() == p.flip().sell() - p.flip().buy() - FlipScanner.tax(p.flip().sell()), "after tax");
        }
        for (int i = 1; i < r.picks().size(); i++) {
            check(r.picks().get(i - 1).profitPerHour() >= r.picks().get(i).profitPerHour(), "best per hour first");
        }
        int first = r.picks().get(0).flip().id();
        check(!ids(pick(many(12), options(20_000_000), Set.of(first), Set.of())).contains(first), "blocked");
        Result next = pick(many(12), options(20_000_000), Set.of(), Set.of(first));
        check(!ids(next).contains(first) && next.picks().size() == 8, "skipped, the next one takes its place");
        check(pick(many(8), options(20_000_000), Set.of(), Set.of(3)).shortage().contains("1 skipped by you"), "says what was skipped");
        check(pick(List.of(Row.good(1, 1000).limit(7)), options(20_000_000)).picks().get(0).quantity() == 7, "buy limit");
        check(pick(List.of(Row.good(1, 1000).volume(200, 9000)), options(20_000_000)).picks().get(0).quantity() == 20, "a tenth of the slower side");
        Result small = pick(many(12), options(20_000));
        check(small.spent() <= 20_000 && !small.picks().isEmpty(), "small bank");
        Pick quick = pick(List.of(Row.good(1, 1000).volume(4800, 4800)), new Options(100_000_000, 4, true, Risk.NORMAL)).picks().get(0);
        check(quick.take().hours() <= 4 && quick.quantity() < 480, "fewer units when time is short");
        Result nine = pick(many(9), options(20_000_000));
        int out = java.util.stream.IntStream.rangeClosed(1, 9).filter(i -> !ids(nine).contains(i)).findFirst().orElse(0);
        check(ids(SuggestedSlots.pick(market(many(9)), FILTERS, options(20_000_000), Set.of(), Set.of(), Set.of(out), NOW)).contains(out),
                "what is on screen stays when others are hardly better");
        List<Row> better = many(12);
        better.add(Row.good(99, 1000).volume(2400, 2400));
        check(!ids(pick(better, options(20_000_000))).contains(99), "the weak one is not picked by itself");
        Result kept = SuggestedSlots.pick(market(better), FILTERS, options(20_000_000), Set.of(), Set.of(), Set.of(99), NOW);
        check(ids(kept).contains(99) && kept.picks().size() == 8 && kept.spent() <= 20_000_000, "on screen it stays, however good the others are");
        check(!ids(SuggestedSlots.pick(market(better), FILTERS, options(20_000_000), Set.of(), Set.of(99), Set.of(99), NOW)).contains(99), "skipping still frees its slot");
        better.set(12, better.get(12).old(2 * 3600));
        check(!ids(SuggestedSlots.pick(market(better), FILTERS, options(20_000_000), Set.of(), Set.of(), Set.of(99), NOW)).contains(99), "no longer good enough: it makes way");
        List<Row> two = List.of(Row.good(1, 1000), Row.good(2, 1000).live(1000, 1105));
        Result held = SuggestedSlots.pick(market(two), FILTERS, options(2000), Set.of(), Set.of(), Set.of(1), NOW);
        check(held.picks().isEmpty() && held.shortage().contains("do not fit"), "a bank per slot too small for one unit");
    }

    private static void bar() throws IOException {
        Row good = Row.good(1, 1000);
        check(ids(pick(List.of(good), options(10_000_000))).equals(Set.of(1)), "the good one passes");
        Row[] bad = {good.live(1000, 1400), good.live(1000, 1250), good.live(800, 880), good.volume(50, 9000), good.volume(0, 9000), good.old(2 * 3600)};
        String[] why = {"24 hours", "24 hours", "falling", "", "", "old prices"};
        for (int i = 0; i < bad.length; i++) {
            Result r = pick(List.of(bad[i]), options(10_000_000));
            check(r.picks().isEmpty() && !r.shortage().isEmpty() && r.shortage().contains(why[i]), "refused " + i + ": " + r.shortage());
        }
        Row noAverage = new Row(1, 1000, 1100, 0, 0, 200_000, 200_000, 10_000, true, 60);
        check(pick(List.of(noAverage), options(10_000_000)).picks().isEmpty(), "no 24-hour prices to compare with");
        Row penny = new Row(1, 5, 6, 5, 6, 9_000_000, 9_000_000, 50_000, true, 60);
        check(pick(List.of(penny), options(1_000_000)).shortage().contains("only 1 gp")
                && pick(List.of(penny), new Options(1_000_000, 24, true, Risk.BOLD)).picks().size() == 1, "1 gp of margin only when bold");
        List<Row> rows = many(3);
        rows.add(Row.good(50, 5000).volume(10, 10));
        Result r = pick(rows, options(50_000_000));
        check(r.picks().size() == 3 && r.slots() == 8 && !r.shortage().isEmpty(), "slots stay empty");
        Row quiet = Row.good(1, 100_000).volume(60, 60);
        check(pick(List.of(quiet), new Options(100_000_000, 48, true, Risk.BOLD)).picks().size() <= 1
                && pick(List.of(quiet), new Options(100_000_000, 48, true, Risk.CAREFUL)).picks().isEmpty(), "careful refuses quiet items");
    }

    private static void other() throws IOException {
        List<Row> rows = new ArrayList<>(many(4));
        for (int i = 20; i < 25; i++) {
            rows.add(Row.good(i, 2000 + i).free());
        }
        Result free = pick(rows, new Options(10_000_000, 24, false, Risk.NORMAL));
        check(free.slots() == 3 && free.picks().size() == 3 && ids(free).stream().allMatch(id -> id >= 20), "free-to-play: 3 slots, free items");
        check(pick(many(4), new Options(10_000_000, 24, false, Risk.NORMAL)).picks().isEmpty(), "no free items");
        check(pick(many(4), options(0)).shortage().contains("bank"), "asks for the bank");
        Result none = pick(List.of(Row.good(1, 1000).live(1000, 1000)), options(1_000_000));
        check(none.picks().isEmpty() && none.spent() == 0 && none.shortage().contains("No item passes"), "empty market");
    }

    private static void saved() throws IOException {
        java.nio.file.Path folder = java.nio.file.Files.createTempDirectory("slot-choices");
        check(SlotChoices.load(folder).equals(SlotChoices.USUAL), "no file: the usual");
        for (Risk risk : Risk.values()) {
            for (int hours : SlotChoices.HOURS) {
                SlotChoices picked = new SlotChoices(2_147_483_648L, hours, risk != Risk.BOLD, risk);
                SlotChoices.save(folder, picked);
                check(SlotChoices.load(folder).equals(picked), "saved and read back: " + picked);
            }
        }
        java.nio.file.Files.writeString(folder.resolve("suggested-slots.json"), "{\"bank\": -5, \"hours\": 7, \"risk\": \"WILD\"}");
        check(SlotChoices.load(folder).equals(SlotChoices.USUAL), "values that cannot be picked: the usual");
        java.nio.file.Files.writeString(folder.resolve("suggested-slots.json"), "{oops");
        check(SlotChoices.load(folder).equals(SlotChoices.USUAL), "a damaged file: the usual");
    }

    public static void main(String[] args) throws IOException {
        time();
        choice();
        bar();
        other();
        saved();
        System.out.println(checks + " checks, " + failed + " failed");
        if (failed > 0) {
            System.exit(1);
        }
    }
}
