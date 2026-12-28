package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.*;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;
import java.util.concurrent.CompletableFuture;

/** Run with main(); exits 1 when a check fails. No network, only temporary files. */
public final class CoreTests {
    private static int checks, failed;
    private static final long NOW = 1_800_000_000L;

    private static void check(boolean ok, String what) {
        checks++;
        if (!ok) {
            failed++;
            System.out.println("FAIL " + what);
        }
    }

    private static String item(int id, String name, long limit) {
        return "{\"id\":" + id + ",\"name\":\"" + name + "\",\"members\":true,\"limit\":" + limit + "}";
    }

    private static String price(long low, long high) {
        return "{\"low\":" + low + ",\"high\":" + high + ",\"lowTime\":" + (NOW - 60) + ",\"highTime\":" + (NOW - 90) + "}";
    }

    private static PriceFeed.Market market(String mapping, String latest, String daily, String hourly) throws IOException {
        return PriceFeed.Market.of(World.MAIN, mapping, "{\"data\":" + latest + "}", "{\"data\":" + daily + "}",
                "{\"data\":" + hourly + "}", NOW);
    }

    private static PriceFeed.Market sample() throws IOException {
        return market("[" + item(1, "Cheap", 100) + "," + item(2, "Dear", 8) + "]",
                "{\"1\":" + price(1000, 1200) + ",\"2\":" + price(1_000_000, 1_100_000) + "}",
                "{\"1\":{\"lowPriceVolume\":5000,\"highPriceVolume\":\"6,000\"},\"2\":{\"lowPriceVolume\":100,\"highPriceVolume\":200}}",
                "{\"1\":{\"avgLowPrice\":900.5,\"avgHighPrice\":null}}");
    }

    private static Filters limits(long bank, Long minProfit, Double minRoi) {
        return new Filters(bank, 0.10, 30, true, null, null, null, null, minProfit, null, null, null, minRoi, null,
                null, null, null, null);
    }

    private static boolean fails(String mapping, String latest) {
        try {
            PriceFeed.Market.of(World.MAIN, mapping, latest, "<html>", "[]", NOW);
            return false;
        } catch (IOException e) {
            return e.getMessage().length() < 80;
        }
    }

    private static void tax() {
        check(FlipScanner.tax(49) == 0 && FlipScanner.tax(50) == 1 && FlipScanner.tax(199) == 3, "tax small");
        check(FlipScanner.tax(1_000_000_000L) == 5_000_000 && FlipScanner.tax(250_000_000) == 5_000_000, "tax cap");
    }

    private static void damaged() throws IOException {
        String list = "[" + item(1, "A", 100) + "]";
        String good = "{\"data\":{\"1\":" + price(1000, 1200) + "}}";
        for (String bad : new String[] {"<html>oops</html>", "{}", "[]", "", "null", "{\"data\":[]}", "{\"data\":{}}"}) {
            check(fails(bad, good), "mapping shape " + bad);
            check(fails(list, bad), "latest shape " + bad);
        }
        check(fails("[1,2,\"x\",null]", good), "no usable items");
        PriceFeed.Market m = PriceFeed.Market.of(World.MAIN, list, good, "<html>", "[]", NOW);
        check(FlipScanner.scan(m, Presets.defaults(), false, Set.of(), NOW).flips().size() == 1, "no averages needed");

        m = market("[5,\"x\",{\"members\":true}," + item(1, "A", 100) + "," + item(2, "B", 100) + "," + item(3, "C", 100) + "]",
                "{\"1\":" + price(1000, 1200) + ",\"2\":\"broken\",\"3\":{\"low\":null,\"high\":\"1,200\"}}",
                "{\"1\":{\"lowPriceVolume\":null,\"volume\":\"2k\",\"highPriceVolume\":\"x\"}}", "{\"1\":7}");
        ScanResult r = FlipScanner.scan(m, Presets.defaults(), false, Set.of(), NOW);
        check(r.flips().size() == 1 && r.flips().get(0).volumeBuy() == 2000 && r.flips().get(0).volumeSell() == 0, "bad rows kept out");
        check(r.damagedRows() == 4, "damaged count " + r.damagedRows());
        check(m.low(3) == 0 && m.high(3) == 1200 && m.low(99) == 0 && m.item(99) == null && m.items().size() == 3, "lookups");
        check(FlipScanner.favorites(m, List.of(1, 2, 3, 99)).size() == 1, "favorites skip bad rows");
    }

    private static void exemptItems() throws IOException {
        PriceFeed.Market m = market("[" + item(1, "Lobster", 100) + "," + item(2, "Old school bond", 100) + "," + item(3, "Coal", 100) + "]",
                "{\"1\":" + price(1000, 1200) + ",\"2\":" + price(1000, 1200) + ",\"3\":" + price(1000, 1200) + "}", "{}", "{}");
        var flips = FlipScanner.scan(m, limits(100_000_000, null, null), false, Set.of(), NOW).flips();
        long[] profits = {160, 42, 137};  // buy 1020, sell 1180: no tax, the 10% bond fee, 2% tax
        for (Flip f : flips) {
            check(f.profitUnit() == profits[f.id() - 1] && f.afterTax() == f.buy() + f.profitUnit(), "scan, " + f.name() + ": " + f.profitUnit());
        }
        check(flips.size() == 3, "all three");
        check(FlipScanner.favorites(m, List.of(1, 2, 3)).stream().map(f -> f.profit()).toList().equals(List.of(200L, 80L, 176L)), "favorites");
        Path folder = Files.createTempDirectory("slot-limits");
        check(SlotLimits.load(folder).equals(SlotAdvisor.Limits.DEFAULT), "no limits saved: the usual");
        SlotLimits.save(folder, new SlotAdvisor.Limits(0.025, 0.1, 5400));
        check(SlotLimits.load(folder).equals(new SlotAdvisor.Limits(0.025, 0.1, 5400)), "limits read back");
        Files.writeString(folder.resolve("slot-limits.json"), "{\"adjust\":-1,\"cancel\":\"x\",\"staleSeconds\":1e99}");
        check(SlotLimits.load(folder).equals(SlotAdvisor.Limits.DEFAULT), "damaged limits: the usual");
    }

    private static void scanning() throws IOException {
        PriceFeed.Market m = sample();
        ScanResult all = FlipScanner.scan(m, limits(100_000_000, null, null), false, Set.of(), NOW);
        check(all.flips().size() == 2, "both items");
        Flip cheap = all.flips().stream().filter(f -> f.id() == 1).findFirst().orElseThrow();
        check(cheap.buy() == 1020 && cheap.sell() == 1180 && cheap.profitUnit() == 137 && cheap.afterTax() == 1157, "prices");
        check(cheap.qty() == 100 && cheap.volumeSell() == 6000 && cheap.trend() == Trend.UP, "qty, volume, trend");
        check(FlipScanner.scan(m, limits(500_000, null, null), false, Set.of(), NOW).flips().size() == 1, "bank hides dear item");
        check(FlipScanner.scan(m, limits(0, null, null), false, Set.of(), NOW).flips().size() == 2, "bank 0 hides nothing");
        check(FlipScanner.scan(m, limits(100_000_000, null, null), false, Set.of(1, 2), NOW).flips().isEmpty(), "blocked");
        check(FlipScanner.scan(m, Presets.defaults(), false, Set.of(), NOW + 3600).flips().isEmpty(), "stale");

        // 137 gp per unit: a minimum of 300 only passes when relaxed to 120
        Filters strict = limits(100_000_000, 300L, null);
        check(FlipScanner.scan(m, strict, false, Set.of(1 + 1), NOW).flips().isEmpty(), "custom never relaxes");
        ScanResult relaxed = FlipScanner.scan(m, strict, true, Set.of(2), NOW);
        check(relaxed.relaxed() && relaxed.flips().size() == 1, "preset relaxes");
        ScanResult none = FlipScanner.scan(m, limits(100_000_000, 1_000_000L, null), true, Set.of(), NOW);
        check(!none.relaxed() && none.flips().isEmpty(), "nothing even when relaxed");

        // 15 minutes old: too old for 10 minutes, found by the variant passes that allow 20
        Filters tight = new Filters(100_000_000, 0.10, 10, true, null, null, null, null, null, null, null, null, null,
                null, null, null, null, null);
        check(FlipScanner.scan(m, tight, false, Set.of(), NOW + 900).flips().isEmpty(), "custom has no variants");
        ScanResult variants = FlipScanner.scan(m, tight, true, Set.of(), NOW + 900);
        check(variants.flips().size() == 2 && !variants.relaxed(), "variants widen the age");
        check(variants.flips().get(0).score() >= variants.flips().get(1).score(), "variant order by score");

        check(Presets.builtin().size() == 10 && Presets.builtin().keySet().iterator().next().equals("Safe High-Vol"), "builtin order");
        Filters taxFree = Presets.builtin().get("Tax Free (Low Margin)");
        check(taxFree.useTax() && taxFree.maxBuy() == 49 && taxFree.bank() == 50_000_000, "preset values");
    }

    private static void alerts() throws IOException {
        PriceFeed.Market m = sample();
        List<Alert> alerts = List.of(new Alert(1, "Cheap", 1000L, null, true, 0, false),
                new Alert(1, "Cheap", null, 1200L, false, 0, false), new Alert(2, "Dear", 5L, null, true, 0, false));
        AlertCheck first = FlipScanner.checkAlerts(m, alerts);
        check(first.messages().size() == 2 && first.messages().get(0).equals("Cheap: buy price 1,000, at or below 1,000"), "alert message");
        AlertCheck second = FlipScanner.checkAlerts(m, first.alerts());
        check(second.messages().size() == 1, "once alerts speak once");
        check(second.alerts().get(0).hits() == 2 && second.alerts().get(1).hits() == 2 && second.alerts().get(2).hits() == 0, "hits");
        check(second.alerts().get(0).notified() && !second.alerts().get(1).notified(), "notified");

        // volume: item 1 usually 2,400 / 24 = 100 an hour, item 2 hardly trades
        String day = "{\"1\":{\"lowPriceVolume\":1400,\"highPriceVolume\":1000},\"2\":{\"lowPriceVolume\":2,\"highPriceVolume\":null}}";
        String items = "[" + item(1, "Cheap", 100) + "," + item(2, "Dear", 8) + "]";
        String latest = "{\"1\":" + price(1000, 1200) + ",\"2\":" + price(1_000_000, 1_100_000) + "}";
        List<Alert> spikes = List.of(new Alert(1, "Cheap", null, null, true, 0, false, 5.0), new Alert(2, "Dear", null, null, false, 0, false, 5.0));
        AlertCheck below = FlipScanner.checkAlerts(market(items, latest, day,
                "{\"1\":{\"lowPriceVolume\":300,\"highPriceVolume\":199},\"2\":{\"lowPriceVolume\":4}}"), spikes);
        check(below.messages().isEmpty() && below.alerts().equals(spikes), "just under five times, and a thin item: " + below);
        PriceFeed.Market busy = market(items, latest, day, "{\"1\":{\"lowPriceVolume\":300,\"highPriceVolume\":200},\"2\":{\"lowPriceVolume\":5}}");
        AlertCheck spiked = FlipScanner.checkAlerts(busy, spikes);
        check(spiked.messages().equals(List.of("Cheap: volume spike, 500 traded in the latest full hour, 5.0 times the usual 100",
                "Dear: volume spike, 5 traded in the latest full hour, 5.0 times the usual 1")), "volume spike: " + spiked.messages());
        check(spiked.alerts().get(0).notified() && spiked.alerts().get(0).spike() == 5, "a hit keeps the volume condition");
        check(FlipScanner.checkAlerts(busy, spiked.alerts()).messages().size() == 1, "once also for volume");
        check(FlipScanner.checkAlerts(market(items, latest, day, "{}"), spikes).messages().isEmpty(), "no hourly volumes, no alert");
        check(FlipScanner.checkAlerts(market(items, latest, "{}", "{\"1\":{\"lowPriceVolume\":300}}"), spikes).messages().isEmpty(),
                "no daily volumes, no alert");
    }

    private static void store(Path dir) throws IOException {
        Store fresh = new Store(dir);
        Settings d = fresh.get();
        check(d.theme().isEmpty() && d.refreshSeconds() == 60 && d.windowWidth() == 1400 && d.windowHeight() == 860
                && d.filters().equals(Presets.defaults()) && fresh.startupWarning().isEmpty(), "defaults");
        Filters f = new Filters(5, 0.2, 60, false, 1L, null, null, null, null, null, null, null, 1.5, null, null, null, null, 9L);
        Map<String, Filters> presets = new LinkedHashMap<>();
        presets.put("z", f);
        presets.put("a", Presets.defaults());
        fresh.update(s -> new Settings(World.HC, "day", true, true, 5, "z", f, presets, List.of(3, 4),
                List.of(new Item(5, "Five")), List.of(new Alert(6, "Six", 7L, null, false, 2, true),
                new Alert(7, "Seven", null, null, true, 0, false, 2.5)), 1600, 900, 300));
        check(fresh.get().refreshSeconds() == 30, "minimum refresh");
        fresh.flush();
        Settings back = new Store(dir).get();
        check(back.equals(fresh.get()), "round trip");
        check(new ArrayList<>(back.customPresets().keySet()).equals(List.of("z", "a")), "preset order");

        fresh.update(s -> new Settings(World.MAIN, "dark", false, false, 90, "Custom", f, Map.of(), List.of(), List.of(),
                List.of(), 1400, 860, 0));
        try {
            Thread.sleep(1200);
        } catch (InterruptedException e) {
            throw new IllegalStateException(e);
        }
        check(new Store(dir).get().refreshSeconds() == 90, "written in the background");

        Files.writeString(dir.resolve("settings.json"), "{ not json");
        Store broken = new Store(dir);
        check(broken.startupWarning().contains("damaged") && broken.get().filters().equals(Presets.defaults()), "damaged warning");
        try (var files = Files.list(dir)) {
            check(files.anyMatch(p -> p.getFileName().toString().startsWith("settings.json.damaged-")), "damaged copy");
        }
        Files.writeString(dir.resolve("settings.json"),
                "{\"dark\":null,\"refreshSeconds\":\"x\",\"filters\":[],\"favorites\":[1,\"a\",null],\"windowWidth\":1}");
        Settings odd = new Store(dir).get();
        check(odd.theme().isEmpty() && odd.refreshSeconds() == 60 && odd.favorites().equals(List.of(1)) && odd.windowWidth() == 800, "odd values");
    }

    private static void importing(Path dir) throws IOException {
        Path python = dir.resolve("python.json");
        String text = "{\"other\":\"ignored\",\"favorites\":[1,2,2,{\"id\":3}],\"blocklist\":[{\"id\":4,\"name\":\"Four\"},{\"name\":\"x\"}],"
                + "\"alerts\":[{\"id\":5,\"name\":\"Five\",\"buy_alert\":10,\"sell_alert\":null,\"notify_once\":false,\"hits\":3},"
                + "{\"id\":6,\"name\":\"Spike\",\"volume_spike\":true,\"buy_alert\":0}],"
                + "\"custom_presets\":{\"Mine\":{\"bank\":\"5000000\",\"aggr\":\"0.2\",\"max_data_age_min\":\"45\",\"use_tax\":false,\"min_vol\":7},"
                + "\"Safe High-Vol\":{}}}";
        Files.writeString(python, text);
        ImportPreview p = Store.previewImport(python);
        check(p.equals(new ImportPreview(3, 1, 2, 1)), "preview " + p);
        Store store = new Store(dir.resolve("imported"));
        store.update(s -> new Settings(s.world(), s.theme(), s.allColumns(), s.autoRefresh(), s.refreshSeconds(),
                s.activePreset(), s.filters(), s.customPresets(), List.of(9, 2), s.blocked(), s.alerts(),
                s.windowWidth(), s.windowHeight(), s.dividerLocation()));
        store.importFrom(python);
        store.importFrom(python);
        Settings s = new Store(dir.resolve("imported")).get();
        check(s.favorites().equals(List.of(9, 2, 1, 3)), "merged favorites " + s.favorites());
        check(s.blocked().size() == 1 && s.alerts().size() == 2 && s.alerts().get(0).hits() == 3, "no duplicates");
        check(s.alerts().get(1).equals(new Alert(6, "Spike", null, null, true, 0, false, 5.0)), "a volume alert, with the usual multiplier: " + s.alerts());
        Files.writeString(python, text.replace("\"other\"", "\"volume_spike_multiplier\":3.0,\"other\""));
        Store three = new Store(dir.resolve("three"));
        three.importFrom(python);
        check(three.get().alerts().get(1).spike() == 3, "the multiplier of the Python app");
        Files.writeString(python, text);
        Filters mine = s.customPresets().get("Mine");
        check(s.customPresets().size() == 1 && mine.bank() == 5_000_000 && mine.useTax() && mine.maxAgeMinutes() == 30
                && mine.minDailyVolume() == 7, "imported preset");
        check(Files.readString(python).equals(text), "python file untouched");
        Files.writeString(python, "<html>secret</html>");
        try {
            Store.previewImport(python);
            check(false, "damaged import");
        } catch (IOException e) {
            check(!e.getMessage().contains("secret") && e.getCause() == null, "error shows no content");
        }
    }

    /** Which hour the volume alerts look at. */
    private static void newestHour() throws IOException {
        long[] clock = {10 * 3600 + 5};
        Map<Long, String> hours = new LinkedHashMap<>();
        List<String> asked = new ArrayList<>();
        PriceFeed feed = new PriceFeed(url -> {
            int at = url.indexOf("1h?timestamp=");
            if (at < 0) {
                return CompletableFuture.completedFuture(url.endsWith("mapping") ? "[" + item(1, "A", 1) + "]"
                        : url.endsWith("latest") ? "{\"data\":{\"1\":" + price(1, 2) + "}}"
                        : "{\"data\":{\"1\":{\"avgLowPrice\":7,\"lowPriceVolume\":" + (url.endsWith("24h") ? 240 : 11) + "}}}");
            }
            asked.add(url);
            String body = hours.get(Long.parseLong(url.substring(at + 13)));
            return body == null ? CompletableFuture.failedFuture(new IllegalStateException("404")) : CompletableFuture.completedFuture(body);
        }, () -> clock[0], () -> clock[0]);
        hours.put(9L * 3600, "{\"data\":{}}");
        check(feed.load(World.MAIN, false).hourVolume(1) == 11, "an hour that is not there yet: the plain answer");
        hours.put(9L * 3600, "{\"data\":{\"1\":{\"highPriceVolume\":40,\"lowPriceVolume\":2}}}");
        PriceFeed.Market m = feed.load(World.MAIN, false);
        check(m.hourVolume(1) == 42 && m.usualHourVolume(1) == 10, "the hour that just ended: " + m.hourVolume(1));
        check(Json.num(Json.object(m.hourly.get("1")), "avgLowPrice") == 7, "the prices of the plain hour stay");
        check(FlipScanner.checkAlerts(m, List.of(new Alert(1, "A", null, null, true, 0, false, 4.0))).messages().size() == 1, "a spike in it");
        int before = asked.size();
        feed.load(World.MAIN, true);
        check(asked.size() == before, "not asked again at once");
        clock[0] += 300;
        feed.load(World.MAIN, false);
        check(asked.size() == before + 1, "but later, in case it was not complete");
        clock[0] = 11 * 3600 + 5;
        check(feed.load(World.MAIN, false).hourVolume(1) == 42, "the hour before stays while the next one is missing");
        clock[0] = 12 * 3600 + 5;
        check(feed.load(World.MAIN, false).hourVolume(1) == 11, "but not for longer");
        check(feed.load(World.HC, false).hourVolume(1) == 11 && asked.get(asked.size() - 1).startsWith(PriceFeed.base(World.HC)), "each world its own");
    }

    private static void feed(Path dir) throws IOException {
        long[] clock = {0};
        List<String> asked = new ArrayList<>();
        PriceFeed feed = new PriceFeed(url -> {
            asked.add(url);
            String body = url.endsWith("mapping") ? "[" + item(1, "A", 1) + "]"
                    : url.contains("timeseries") ? "{\"data\":[{\"timestamp\":5,\"avgHighPrice\":10.7,\"avgLowPrice\":null,\"lowPriceVolume\":2},3]}"
                    : "{\"data\":{\"1\":" + price(1, 2) + "}}";
            return CompletableFuture.completedFuture(body);
        }, () -> clock[0], () -> 7200 + clock[0]);
        feed.load(World.MAIN, false);
        feed.load(World.MAIN, false);
        check(asked.size() == 5 && asked.contains(PriceFeed.base(World.MAIN) + "1h?timestamp=3600"), "cached");
        feed.load(World.MAIN, true);
        check(asked.size() == 8, "force keeps the item list and the hour");
        clock[0] = 25;
        feed.load(World.MAIN, false);
        check(asked.size() == 9, "latest expires first");
        check(feed.series(World.MAIN, 1, "5m").equals(List.of(new Point(5, 10, 0, 0, 2))), "series point");
        for (int i = 0; i < 80; i++) {
            feed.series(World.MAIN, i, "1h");
        }
        check(feed.cachedSeries() == PriceFeed.MAX_SERIES, "series bound");
        feed.series(World.HC, 1, "5m");
        check(asked.get(asked.size() - 1).endsWith("osrs-hc/timeseries?id=1&lookback=24h"), "hardcore history");
        check(AppFiles.itemUrl("Saradomin brew(4)", World.HC).equals("https://ryurexflipper.bond/item/Saradomin%20brew%284%29?world=hc"), "url");
        Log.init(dir.resolve("logs"));
        Log.error("test", new RuntimeException("x"));
        check(Files.size(dir.resolve("logs/java-gui.log")) > 0, "log written");
        Log.init(dir.resolve("logs/java-gui.log"));
        Log.info("ignored");  // the folder is a file: must not throw
    }

    public static void main(String[] args) throws IOException {
        Path dir = Files.createTempDirectory("core-tests");
        try {
            tax();
            exemptItems();
            damaged();
            scanning();
            alerts();
            store(dir.resolve("store"));
            importing(dir);
            feed(dir);
            newestHour();
        } catch (Throwable t) {
            t.printStackTrace();
            failed++;
        } finally {
            try (var files = Files.walk(dir)) {
                files.sorted(Comparator.reverseOrder()).forEach(p -> p.toFile().delete());
            }
        }
        System.out.println(checks + " checks, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);
    }
}
