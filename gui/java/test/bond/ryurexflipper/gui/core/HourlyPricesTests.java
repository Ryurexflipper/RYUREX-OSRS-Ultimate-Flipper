package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.World;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.function.BiFunction;

public final class HourlyPricesTests {
    private static final long HOUR = 3600, DAY = 24 * HOUR;
    /** 10 minutes past a whole hour. */
    private static final long START = 500_000 * HOUR + 600;
    private static final int ALL = 30 * 24 - 1;  // whole hours that started within 30 days and have ended

    private static int failures;

    /** What was asked and answered, with a clock that the test moves. */
    private static final class Wiki {
        long now = START;
        int pauses;
        final List<String> asked = new ArrayList<>();
        BiFunction<World, Long, HourlyPrices.Answer> answer = (world, time) -> full(time);

        HourlyPrices prices() {
            return new HourlyPrices(url -> {
                World world = url.startsWith(PriceFeed.base(World.HC)) ? World.HC : World.MAIN;
                String start = PriceFeed.base(world) + "1h?timestamp=";
                check(url.startsWith(start), "address " + url);
                long time = Long.parseLong(url.substring(start.length()));
                asked.add(world + " " + time);
                HourlyPrices.Answer a = answer.apply(world, time);
                if (a == null) {
                    throw new IOException("offline");
                }
                return a;
            }, () -> now, () -> pauses++);
        }

        List<Long> times(World world) {
            return asked.stream().filter(a -> a.startsWith(world + " "))
                    .map(a -> Long.parseLong(a.substring(a.indexOf(' ') + 1))).toList();
        }
    }

    public static void main(String[] args) throws Exception {
        Path folder = Files.createTempDirectory("hourly-test");
        try {
            hoursAndLimits(folder);
            answers(folder);
            failing(folder);
            oldArchive(folder);
            importAndHourly(folder);
            readingWhileDownloading(folder);
        } finally {
            try (var files = Files.walk(folder)) {
                files.sorted(Comparator.reverseOrder()).forEach(p -> p.toFile().delete());
            }
        }
        System.out.println(failures == 0 ? "HourlyPricesTests passed" : failures + " HourlyPricesTests failed");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void check(boolean ok, String what) {
        if (!ok) {
            failures++;
            System.out.println("FAIL " + what);
        }
    }

    private static HourlyPrices.Answer ok(long time, String data) {
        return new HourlyPrices.Answer(200, "{\"data\":" + data + ",\"timestamp\":" + time + "}");
    }

    private static HourlyPrices.Answer full(long time) {
        return ok(time, "{\"4151\":{\"avgHighPrice\":110,\"highPriceVolume\":4,\"avgLowPrice\":100,\"lowPriceVolume\":7}}");
    }

    private static History history(Path archive, Wiki wiki) {
        History.Series none = (world, item, step) -> List.of();
        return new History(archive, List.of(), none, "http://127.0.0.1:1", wiki.prices());
    }

    private static long number(History history, String query) throws Exception {
        try (Connection c = history.archive(); Statement s = c.createStatement(); ResultSet r = s.executeQuery(query)) {
            r.next();
            return r.getLong(1);
        }
    }

    private static long rows(History history, String where) throws Exception {
        return number(history, "SELECT count(*) FROM price " + where);
    }

    private static long marks(History history) throws Exception {
        return number(history, "SELECT count(*) FROM hour");
    }

    private static void hoursAndLimits(Path folder) throws Exception {
        Wiki wiki = new Wiki();
        History history = history(folder.resolve("limits.sqlite"), wiki);
        long newest = START - 600 - HOUR;  // the last finished hour

        String first = history.update();
        List<Long> main = wiki.times(World.MAIN), hc = wiki.times(World.HC);
        check(main.size() == 60 && hc.size() == 60, "60 per world: " + main.size() + " " + hc.size());
        for (int i = 0; i < main.size(); i++) {
            check(main.get(i) == newest - i * HOUR && hc.get(i).equals(main.get(i)), "newest first " + i);
        }
        check(wiki.pauses == 119, "a pause between requests: " + wiki.pauses);
        check(rows(history, "") == 120 && marks(history) == 120, "rows and marks");
        check(history.catchingUp(), "more to do");
        String upTo = DateTimeFormatter.ofPattern("d MMM HH:mm", Locale.ENGLISH)
                .format(Instant.ofEpochSecond(newest + HOUR).atZone(ZoneId.systemDefault()));
        check(first.equals(String.format(Locale.US, "Saved history: 120 new prices added. Prices are saved up to %s."
                + " Still catching up: %,d hours left.", upTo, 2 * (ALL - 60))), "status: " + first);

        for (int i = 0; i < 20; i++) {
            history.update();
        }
        check(wiki.asked.size() == 2 * ALL && wiki.asked.stream().distinct().count() == 2 * ALL,
                "each hour once: " + wiki.asked.size());
        check(wiki.times(World.MAIN).stream().allMatch(t -> t >= START - 30 * DAY), "not older than 30 days");
        check(!history.catchingUp(), "caught up");
        wiki.asked.clear();
        String done = history.update();
        check(wiki.asked.isEmpty() && done.startsWith("Saved history is up to date."), "nothing new: " + done);

        // the running hour, then an hour that ended 4 minutes 59 seconds ago, then one that ended 5 minutes ago
        wiki.now = START - 600 + HOUR + 299;
        history.update();
        check(wiki.asked.isEmpty(), "too young: " + wiki.asked);
        wiki.now++;
        history.update();
        check(wiki.times(World.MAIN).equals(List.of(newest + HOUR)), "5 minutes after: " + wiki.asked);

        // closed for 2 days
        wiki.asked.clear();
        wiki.now += 2 * DAY;
        history.update();
        check(wiki.times(World.MAIN).size() == 48 && wiki.times(World.MAIN).get(47) == newest + 2 * HOUR
                && !history.catchingUp(), "gap filled: " + wiki.times(World.MAIN).size());
    }

    /** Runs one update of a new archive in which every hour gets the same kind of answer. */
    private static History answered(Path archive, Wiki wiki, BiFunction<World, Long, HourlyPrices.Answer> answer)
            throws Exception {
        wiki.answer = answer;
        History history = history(archive, wiki);
        history.update();
        return history;
    }

    private static void answers(Path folder) throws Exception {
        Wiki wiki = new Wiki();
        History history = answered(folder.resolve("values.sqlite"), wiki, (world, time) -> ok(time,
                "{\"1\":{\"avgHighPrice\":10.5,\"avgLowPrice\":9.4},\"2\":{\"avgHighPrice\":null,\"avgLowPrice\":7},"
                        + "\"3\":{\"avgHighPrice\":8,\"avgLowPrice\":null},\"4\":{\"avgHighPrice\":null,\"avgLowPrice\":null}}"));
        long newest = START - 600 - HOUR;
        String at = "WHERE world = 0 AND time = " + newest;
        check(rows(history, at) == 3, "both sides missing is left out");
        check(rows(history, at + " AND item = 1 AND high = 11 AND low = 9") == 1, "decimals are rounded");
        check(rows(history, at + " AND item = 2 AND high = 0 AND low = 7") == 1, "no high is 0");
        check(rows(history, at + " AND item = 3 AND high = 8 AND low = 0") == 1, "no low is 0");

        // an existing row stays
        Wiki again = new Wiki();
        history = history(folder.resolve("kept.sqlite"), again);
        try (Connection c = history.archive(); Statement s = c.createStatement()) {
            s.execute("INSERT INTO price VALUES (0, 4151, " + newest + ", 1, 2)");
        }
        history.update();
        check(rows(history, at + " AND item = 4151 AND low = 1 AND high = 2") == 1 && rows(history, at) == 1,
                "not overwritten");

        for (String empty : List.of("[]", "{}")) {
            Wiki quiet = new Wiki();
            history = answered(folder.resolve("empty" + empty.charAt(0) + ".sqlite"), quiet, (w, time) -> ok(time, empty));
            // of the 60 asked per world, 23 started within 24 hours and stay open; the 37 older ones are done
            check(marks(history) == 2 * 37 && number(history, "SELECT max(time) FROM hour") < START - DAY,
                    "only old empty hours are done: " + marks(history));
            quiet.asked.clear();
            history.update();
            check(quiet.times(World.MAIN).get(0) == newest && quiet.times(World.MAIN).get(23) == newest - 60 * HOUR,
                    "young empty ones are asked again, then on: " + quiet.times(World.MAIN));
            check(marks(history) == 4 * 37, "more old ones done: " + marks(history));
        }
    }

    private static void failing(Path folder) throws Exception {
        List<BiFunction<World, Long, HourlyPrices.Answer>> bad = List.of(
                (w, t) -> ok(t + HOUR, "{}"),
                (w, t) -> new HourlyPrices.Answer(200, "{\"data\":{}}"),
                (w, t) -> new HourlyPrices.Answer(200, "{\"data\":{\"4151\":{\"avgHigh"),
                (w, t) -> ok(t, "[1]"),
                (w, t) -> ok(t, "null"),
                (w, t) -> new HourlyPrices.Answer(500, full(t).body()),
                (w, t) -> null);
        for (int i = 0; i < bad.size(); i++) {
            var answer = bad.get(i);
            Wiki wiki = new Wiki();
            // Main fails at its second hour; Hardcore is fine
            long second = START - 600 - 2 * HOUR;
            History history = answered(folder.resolve("bad" + i + ".sqlite"), wiki,
                    (w, t) -> w == World.MAIN && t == second ? answer.apply(w, t) : full(t));
            check(wiki.times(World.MAIN).size() == 60 && wiki.times(World.HC).size() == 60,
                    "failure " + i + " does not hold back older hours: " + wiki.times(World.MAIN).size() + " " + wiki.times(World.HC).size());
            check(marks(history) == 119 && rows(history, "WHERE time = " + second + " AND world = 0") == 0,
                    "failure " + i + " is not marked: " + marks(history));
            wiki.answer = (w, t) -> full(t);
            wiki.asked.clear();
            history.update();
            check(wiki.times(World.MAIN).get(0) == second, "failure " + i + " is tried again");
        }

        // when everything goes wrong it gives up soon, per world
        Wiki down = new Wiki();
        down.answer = (w, t) -> new HourlyPrices.Answer(500, "");
        History none = history(folder.resolve("down.sqlite"), down);
        none.update();
        check(down.times(World.MAIN).size() == 3 && down.times(World.HC).size() == 3 && marks(none) == 0,
                "gives up after three failures: " + down.asked.size());

        Wiki wiki = new Wiki();
        wiki.answer = (w, t) -> new HourlyPrices.Answer(429, "");
        History history = history(folder.resolve("429.sqlite"), wiki);
        String status = history.update();
        check(wiki.asked.size() == 1 && marks(history) == 0, "429 stops everything: " + wiki.asked);
        check(status.contains("slow down") && status.contains(String.format(Locale.US, "%,d hours left", 2 * ALL))
                && !history.catchingUp(), "429: " + status);
    }

    private static void oldArchive(Path folder) throws Exception {
        Path archive = folder.resolve("old.sqlite");
        try (Connection c = DriverManager.getConnection("jdbc:sqlite:" + archive); Statement s = c.createStatement()) {
            s.execute("CREATE TABLE price(world INTEGER, item INTEGER, time INTEGER, low INTEGER,"
                    + " high INTEGER, PRIMARY KEY(world, item, time)) WITHOUT ROWID");
            s.execute("CREATE TABLE source(path TEXT, name TEXT, size INTEGER, mtime INTEGER,"
                    + " last_id INTEGER, last_time INTEGER, PRIMARY KEY(path, name))");
            s.execute("INSERT INTO price VALUES (0, 4151, 100, 1, 2), (1, 2, 200, 3, 4),"
                    + " (0, 4151, " + (START - 600 - HOUR) + ", 5, 6)");
            s.execute("INSERT INTO source VALUES ('a', 'price_snapshots', 1, 2, 3, 4)");
        }
        History history = history(archive, new Wiki());
        history.update();
        check(rows(history, "WHERE time = 100 AND low = 1 AND high = 2 OR time = 200 AND low = 3 AND high = 4"
                + " OR low = 5 AND high = 6") == 3, "old rows kept");
        check(rows(history, "") == 3 + 119, "new rows beside them: " + rows(history, ""));
        check(number(history, "SELECT count(*) FROM source WHERE last_time = 4") == 1, "old progress kept");
    }

    private static void importAndHourly(Path folder) throws Exception {
        Path source = folder.resolve("python.db");
        try (Connection c = DriverManager.getConnection("jdbc:sqlite:" + source); Statement s = c.createStatement()) {
            s.execute("CREATE TABLE price_snapshots(id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER,"
                    + " item_name TEXT, buy_price INTEGER, sell_price INTEGER, timestamp TIMESTAMP)");
            s.execute("INSERT INTO price_snapshots VALUES (1, 7, 'x', 10, 11, '2026-01-02 00:00:00')");
        }
        History.Series none = (world, item, step) -> List.of();
        Wiki wiki = new Wiki();
        History history = new History(folder.resolve("both.sqlite"), List.of(source), none, "", wiki.prices());
        String status = history.update();
        check(status.startsWith("Saved history: 121 new prices added.") && rows(history, "WHERE item = 7") == 1,
                "both counted: " + status);

        // an import that cannot write its progress does not stop the hourly prices
        Path archive = folder.resolve("broken-import.sqlite");
        History broken = new History(archive, List.of(source), none, "", new Wiki().prices());
        try (Connection c = broken.archive(); Statement s = c.createStatement()) {
            s.execute("DROP TABLE source");
        }
        status = broken.update();
        check(rows(broken, "") == 120 && status.contains("could not be imported"), "import failed: " + status);

        // and hourly prices that cannot be written do not stop the import
        History half = new History(folder.resolve("broken-hours.sqlite"), List.of(source), none, "", new Wiki().prices());
        try (Connection c = half.archive(); Statement s = c.createStatement()) {
            s.execute("DROP TABLE hour");
        }
        status = half.update();
        check(rows(half, "") == 1 && status.startsWith("Saved history: 1 new prices added.")
                && status.contains("could not be saved"), "hourly failed: " + status);
    }

    private static void readingWhileDownloading(Path folder) throws Exception {
        CountDownLatch asked = new CountDownLatch(1), release = new CountDownLatch(1);
        Wiki wiki = new Wiki();
        long stopAt = START - 600 - 2 * HOUR;
        wiki.answer = (world, time) -> {
            if (world == World.MAIN && time == stopAt) {
                asked.countDown();
                try {
                    release.await();
                } catch (InterruptedException e) {
                    throw new IllegalStateException(e);
                }
            }
            return full(time);
        };
        History history = history(folder.resolve("blocked.sqlite"), wiki);
        CompletableFuture<Void> update = CompletableFuture.runAsync(() -> {
            try {
                history.update();
            } catch (IOException e) {
                throw new IllegalStateException(e);
            }
        });
        try {
            check(asked.await(20, TimeUnit.SECONDS), "download started");
            CompletableFuture<String> other = CompletableFuture.supplyAsync(() -> {
                try {
                    int points = history.everything(World.MAIN, 4151).points().size();
                    // writing must work too, so no transaction is open during a download
                    try (Connection c = history.archive(); Statement s = c.createStatement()) {
                        s.execute("INSERT INTO price VALUES (0, 1, 1, 1, 1)");
                    }
                    return points + " " + history.update();
                } catch (IOException | SQLException e) {
                    throw new IllegalStateException(e);
                }
            });
            String seen = other.get(8, TimeUnit.SECONDS);
            check(seen.equals("1 The saved history is already being updated."), "read while downloading: " + seen);
        } catch (java.util.concurrent.TimeoutException e) {
            check(false, "reading waited for the download");
        } finally {
            release.countDown();
        }
        update.get(60, TimeUnit.SECONDS);
    }
}
