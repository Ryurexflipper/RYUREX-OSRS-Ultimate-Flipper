package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.World;
import bond.ryurexflipper.gui.core.Scans.Alert;
import bond.ryurexflipper.gui.core.Scans.Dip;
import bond.ryurexflipper.gui.core.Scans.Dump;
import bond.ryurexflipper.gui.core.Scans.Kind;
import bond.ryurexflipper.gui.core.Scans.Snipe;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.atomic.AtomicLong;

/** Dips, dumps, snipes, their alerts and settings, with made-up prices. No network, only temporary files. */
public final class ScansTests {
    private static int checks, failed;
    private static final long NOW = 1_800_000_000L;

    private static void check(boolean ok, String what) {
        checks++;
        if (!ok) {
            failed++;
            System.out.println("FAIL " + what);
        }
    }

    private static boolean near(double a, double b) {
        return Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(b));
    }

    private static String item(int id, String name, long limit) {
        return "{\"id\":" + id + ",\"name\":\"" + name + "\",\"limit\":" + limit + "}";
    }

    private static String latest(int id, long low, long high, long time) {
        return "\"" + id + "\":{\"low\":" + low + ",\"high\":" + high + ",\"lowTime\":" + time + ",\"highTime\":" + (time - 30) + "}";
    }

    private static String average(int id, long low, long high, long lowVolume, long highVolume) {
        return "\"" + id + "\":{\"avgLowPrice\":" + low + ",\"avgHighPrice\":" + high + ",\"lowPriceVolume\":" + lowVolume
                + ",\"highPriceVolume\":" + highVolume + "}";
    }

    private static PriceFeed.Market market(List<String> items, List<String> latest, List<String> day, List<String> hour)
            throws IOException {
        return PriceFeed.Market.of(World.MAIN, "[" + String.join(",", items) + "]",
                "{\"data\":{" + String.join(",", latest) + "}}", "{\"data\":{" + String.join(",", day) + "}}",
                "{\"data\":{" + String.join(",", hour) + "}}", NOW);
    }

    private static ScanSettings settings(boolean dips, boolean dumps, long minimum) {
        ScanSettings u = ScanSettings.USUAL;
        return new ScanSettings(u.dipDrop(), u.dipRoi(), u.dumpDrop(), u.dumpRoi(), u.dumpVolume(), u.dumpHours(),
                u.snipeMinPrice(), u.snipeMaxPrice(), u.snipeVolume(), u.snipeHours(), dips, dumps, minimum);
    }

    private static void dips() throws IOException {
        PriceFeed.Market m = market(
                List.of(item(1, "Cheap", 100), item(2, "Lobster", 10_000), item(3, "Old school bond", 40), item(4, "Half", 5),
                        item(5, "Unlimited", 0)),
                List.of(latest(1, 1000, 1050, NOW - 60), latest(2, 1000, 1050, NOW - 60),
                        latest(3, 10_000_000, 11_000_000, NOW - 60), "\"4\":{\"high\":1050}", latest(5, 1000, 1050, NOW - 60)),
                List.of(),
                List.of(average(1, 1100, 1200, 500, 300), average(2, 1100, 1200, 40, 0),
                        average(3, 10_100_000, 12_000_000, 5, 1), average(4, 1100, 1200, 5, 5), average(5, 1100, 1200, 7, 0)));
        List<Dip> rows = Scans.dips(m, ScanSettings.USUAL, Set.of());
        check(rows.stream().map(Dip::id).toList().equals(List.of(1, 2, 5, 3)),
                "flagged first, then total; no price left out: " + rows);
        Dip cheap = rows.get(0);
        check(cheap.sellTarget() == 1200 && cheap.profit() == 176 && near(cheap.roi(), 17.6) && cheap.units() == 100
                && cheap.total() == 17_600 && cheap.flagged() && near(cheap.score(), 1100 / (1000 * 1.02))
                && cheap.dailyVolume() == 800 * 24 && cheap.lastTrade() == NOW - 60 && cheap.hourAverage() == 1100,
                "numbers " + cheap);
        check(rows.get(1).profit() == 200 && rows.get(1).total() == 8000, "tax free " + rows.get(1));
        check(rows.get(2).units() == 7 && rows.get(2).limit() == 0, "no limit " + rows.get(2));
        check(rows.get(3).profit() == 800_000 && rows.get(3).total() == 4_000_000 && !rows.get(3).flagged(),
                "bond fee " + rows.get(3));
        check(Scans.dips(m, ScanSettings.USUAL, Set.of(1, 2, 3)).stream().map(Dip::id).toList().equals(List.of(5)), "blocked");
    }

    private static List<Integer> dumped(long buy, long average, long lowVolume, long highVolume, long later) throws IOException {
        PriceFeed.Market m = market(List.of(item(1, "Cheap", 100)), List.of(latest(1, 950, buy, NOW - 60)),
                List.of(average(1, 0, 0, lowVolume, highVolume)), List.of(average(1, 0, average, 0, 0)));
        return Scans.dumps(m, ScanSettings.USUAL, Set.of(), NOW + later).stream().map(Dump::id).toList();
    }

    private static void dumps() throws IOException {
        PriceFeed.Market m = market(List.of(item(1, "Cheap", 100), item(2, "Lobster", 0), item(3, "Silent", 100)),
                List.of(latest(1, 950, 1000, NOW - 60), latest(2, 950, 1000, NOW - 7200), "\"3\":{\"high\":1000}"),
                List.of(average(1, 0, 0, 30_000, 20_000), average(2, 0, 0, 3_000_000, 20_000),
                        average(3, 0, 0, 30_000, 20_000)),
                List.of(average(1, 0, 1100, 0, 0), average(2, 0, 1100, 0, 0), average(3, 0, 1100, 0, 0)));
        List<Dump> rows = Scans.dumps(m, ScanSettings.USUAL, Set.of(), NOW);
        check(rows.stream().map(Dump::id).toList().equals(List.of(2, 1)), "by score, silent one too old: " + rows);
        Dump cheap = rows.get(1);
        double drop = 100 * 100.0 / 1100;
        check(cheap.buy() == 1000 && cheap.sellNow() == 950 && cheap.sellTarget() == 1100 && cheap.profit() == 78
                && near(cheap.roi(), 7.8) && near(cheap.drop(), drop) && near(cheap.score(), drop * Math.log10(50_000))
                && cheap.units() == 100 && cheap.total() == 7800 && cheap.dailyVolume() == 50_000
                && near(cheap.hoursAgo(), 1 / 60.0) && cheap.lastTrade() == NOW - 60, "numbers " + cheap);
        check(rows.get(0).profit() == 100 && rows.get(0).units() == 20_000 && near(rows.get(0).hoursAgo(), 2), "tax free, no limit");
        check(Scans.dumps(m, ScanSettings.USUAL, Set.of(1, 2), NOW).isEmpty(), "blocked");
        check(dumped(1000, 1030, 30_000, 30_000, 0).isEmpty() && !dumped(1000, 1031, 30_000, 30_000, 0).isEmpty(), "drop limit");
        check(dumped(1000, 1100, 19_999, 0, 0).isEmpty() && !dumped(1000, 1100, 20_000, 0, 0).isEmpty(), "volume limit");
        check(!dumped(1000, 1100, 30_000, 30_000, 23 * 3600).isEmpty() && dumped(1000, 1100, 30_000, 30_000, 25 * 3600).isEmpty(),
                "age limit");
        check(dumped(0, 1100, 30_000, 30_000, 0).isEmpty() && dumped(1000, 0, 30_000, 30_000, 0).isEmpty(), "missing prices");
    }

    private static PriceFeed.SixHours six(String... rows) {
        return new PriceFeed.SixHours(Json.object(Json.parse("{" + String.join(",", rows) + "}")));
    }

    private static void snipes() throws IOException {
        long cap = Integer.MAX_VALUE;
        PriceFeed.Market m = market(
                List.of(item(1, "Quiet", 10), item(2, "Gone", 0), item(3, "Capped", 1), item(4, "Low", 1), item(5, "Busy", 1),
                        item(6, "Ahead", 1)),
                List.of(latest(1, 250_000, 300_000, NOW - 7200), latest(3, cap, cap, NOW - 7200),
                        latest(4, 100_000, 150_000, NOW - 7200), latest(5, 250_000, 300_000, NOW - 7200),
                        latest(6, 250_000, 300_000, NOW + 60)),
                List.of(), List.of());
        PriceFeed.SixHours six = six(average(1, 1, 1, 6, 6), average(2, 400_000, 500_000, 1, 1), average(5, 1, 1, 200, 101));
        List<Snipe> rows = Scans.snipes(m, six, ScanSettings.USUAL, Set.of(), NOW);
        check(rows.stream().map(Snipe::id).toList().equals(List.of(2, 1)), "capped, cheap, busy and future left out: " + rows);
        Snipe gone = rows.get(0), quiet = rows.get(1);
        check(gone.hoursAgo() == 999 && gone.high() == 500_000 && gone.low() == 400_000 && gone.profit() == 90_000
                && gone.total() == 720_000 && gone.limit() == 0, "six hour prices " + gone);
        check(near(quiet.hoursAgo(), 2) && quiet.middle() == 275_000 && near(quiet.volumePerHour(), 2) && near(quiet.spread(), 20)
                && quiet.profit() == 44_000 && near(quiet.roi(), 17.6) && quiet.total() == 440_000, "numbers " + quiet);
        ScanSettings narrow = new ScanSettings(2, 1, 3, 1, 20_000, 24, 200_000, 300_000, 50, 3, false, false, 0);
        check(Scans.snipes(m, six, narrow, Set.of(), NOW).isEmpty(), "highest price and least hours");
        check(Scans.snipes(m, six, ScanSettings.USUAL, Set.of(2), NOW).size() == 1, "blocked");

        List<String> many = new ArrayList<>(), prices = new ArrayList<>();
        for (int i = 1; i <= 600; i++) {
            many.add(item(i, "Item " + i, 1));
            prices.add(latest(i, 250_000, 300_000, i > 598 ? NOW - 9000 : NOW - 3600));
        }
        List<Snipe> all = Scans.snipes(market(many, prices, List.of(), List.of()), six(), ScanSettings.USUAL, Set.of(), NOW);
        check(all.size() == 500 && all.get(0).id() == 599 && all.get(1).id() == 600 && all.get(2).id() == 1,
                "500 rows, equal ones in feed order");
    }

    private static Dip dip(int id, long total, boolean flagged) {
        return new Dip(id, "Item " + id, 90, 100, 120, 10, 11, 1, 1, total, 0, 0, 0, flagged);
    }

    private static Dump dump(int id, long total, long daily) {
        return new Dump(id, "Item " + id, 90, 80, 100, 100, 10, 11, 10, 1, 1, total, 0, daily, 0, 0);
    }

    private static void alerts() {
        List<Dip> dips = new ArrayList<>(List.of(dip(1, 900_000, true), dip(2, 800_000, false), dip(3, 299_999, true)));
        List<Dump> dumps = new ArrayList<>(List.of(dump(1, 500_000, 20_000), dump(4, 500_000, 19_999), dump(5, 300_000, 20_000)));
        for (int i = 10; i < 20; i++) {
            dips.add(dip(i, 400_000, true));
            dumps.add(dump(i + 10, 400_000, 30_000));
        }
        List<Alert> both = Scans.alerts(dips, dumps, settings(true, true, 300_000));
        check(both.stream().map(Alert::id).toList().equals(List.of(1, 5, 20, 21, 22, 10, 11, 12, 13, 14)),
                "five a kind, dumps first, once: " + both.stream().map(Alert::id).toList());
        check(both.get(0).kind() == Kind.DUMP && both.get(0).drop() == 10 && both.get(5).kind() == Kind.DIP
                && near(both.get(5).drop(), 10) && both.get(5).buy() == 90 && both.get(5).sellTarget() == 120, "what is told");
        check(Scans.alerts(dips, dumps, settings(true, false, 300_000)).stream().allMatch(a -> a.kind() == Kind.DIP), "dips only");
        check(Scans.alerts(dips, dumps, settings(false, false, 0)).isEmpty(), "nothing ticked");
    }

    private static Alert alert(Kind kind, int id) {
        return new Alert(kind, id, "Item " + id, 1, 2, 3, 4, 5);
    }

    private static void fresh() {
        ScanAlerts memory = new ScanAlerts();
        Alert a = alert(Kind.DIP, 1), b = alert(Kind.DUMP, 1);
        check(memory.fresh(World.MAIN, List.of(a), NOW).equals(List.of(a)), "new");
        check(memory.fresh(World.HC, List.of(a), NOW).equals(List.of(a)), "worlds apart");
        check(memory.fresh(World.MAIN, List.of(a, b), NOW + 300).equals(List.of(b)), "other kind is new");
        check(memory.fresh(World.MAIN, List.of(a), NOW + 4000).isEmpty(), "quiet while it lasts");
        memory.fresh(World.MAIN, List.of(), NOW + 4300);
        check(memory.fresh(World.MAIN, List.of(a), NOW + 4600).equals(List.of(a)), "back after half an hour");
        memory.fresh(World.MAIN, List.of(), NOW + 4900);
        check(memory.fresh(World.MAIN, List.of(a), NOW + 4600 + 1799).isEmpty(), "told less than half an hour ago");
        memory.fresh(World.MAIN, List.of(), NOW + 6500);
        check(memory.fresh(World.MAIN, List.of(a), NOW + 4600 + 1900).equals(List.of(a)), "and after it again");
    }

    private static void stored(Path dir) throws IOException {
        check(ScanSettings.load(dir).equals(ScanSettings.USUAL), "no file: the usual");
        ScanSettings mine = new ScanSettings(5.5, 2, 4, 0, 5000, 12, 1_000_000, 5_000_000, 0.5, 6, true, true, 1_000_000);
        ScanSettings.save(dir, mine);
        check(ScanSettings.load(dir).equals(mine), "round trip");
        Files.writeString(dir.resolve("scans.json"), "<html>");
        check(ScanSettings.load(dir).equals(ScanSettings.USUAL), "damaged: the usual");
        Files.writeString(dir.resolve("scans.json"), "{\"dipDrop\":-3,\"dipRoi\":\"NaN\",\"dumpDrop\":1e999,\"dumpVolume\":-1,"
                + "\"dumpHours\":0,\"snipeMinPrice\":1e30,\"snipeMaxPrice\":-5,\"snipeVolume\":[],\"dipAlerts\":true,"
                + "\"alertMinimum\":\"x\"}");
        ScanSettings odd = ScanSettings.load(dir);
        check(odd.equals(new ScanSettings(0, 1, 100, 1, 1000, 1, Integer.MAX_VALUE, 0, 50, 0, true, false, 300_000)), "clamped " + odd);
        ScanSettings nan = new ScanSettings(Double.NaN, Double.NaN, Double.NaN, Double.NaN, 0, Double.NaN, -1, Long.MAX_VALUE,
                Double.NaN, Double.NaN, false, false, -1);
        check(nan.equals(new ScanSettings(2, 1, 3, 1, 1000, 24, 0, Integer.MAX_VALUE, 50, 0, false, false, 0)), "NaN " + nan);
    }

    private static void sixHours() throws IOException {
        AtomicLong clock = new AtomicLong();
        List<String> asked = new ArrayList<>();
        String[] answer = {"{\"data\":{\"1\":{\"highPriceVolume\":6}}}"};
        PriceFeed feed = new PriceFeed(url -> {
            asked.add(url);
            return CompletableFuture.completedFuture(answer[0]);
        }, clock::get, () -> NOW);
        check(feed.sixHours(World.MAIN).table.has("1"), "read");
        clock.set(59);
        feed.sixHours(World.MAIN);
        check(asked.equals(List.of(PriceFeed.base(World.MAIN) + "6h")), "cached a minute " + asked);
        feed.sixHours(World.HC);
        check(asked.get(1).equals(PriceFeed.base(World.HC) + "6h"), "hardcore address");
        clock.set(60);
        answer[0] = "<html>";
        try {
            feed.sixHours(World.MAIN);
            check(false, "unusable answer must fail");
        } catch (IOException e) {
            check(asked.size() == 3, "asked again");
        }
    }

    public static void main(String[] args) throws IOException {
        Path dir = Files.createTempDirectory("scans-test");
        try {
            dips();
            dumps();
            snipes();
            alerts();
            fresh();
            stored(dir);
            sixHours();
        } finally {
            try (var files = Files.walk(dir)) {
                files.sorted(java.util.Comparator.reverseOrder()).forEach(p -> p.toFile().delete());
            }
        }
        System.out.println("ScansTests: " + checks + " checks, " + failed + " failed");
        if (failed > 0) {
            System.exit(1);
        }
    }
}
