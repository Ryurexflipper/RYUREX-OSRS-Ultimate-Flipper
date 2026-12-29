package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.Point;
import bond.ryurexflipper.gui.core.Model.World;
import com.sun.net.httpserver.HttpServer;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.List;
import java.util.zip.GZIPOutputStream;

public final class HistoryTests {
    private static int failures;
    private static final History.Series NO_WIKI = (world, item, step) -> {
        throw new IOException("offline");
    };

    public static void main(String[] args) throws Exception {
        Path folder = Files.createTempDirectory("history-test");
        try {
            importing(folder);
            damagedSources(folder);
            merging();
            reducing();
            resampling();
            quarters(folder);
            volumes();
            periods();
            halfHours(folder);
            serverAndNotes(folder);
        } finally {
            try (var files = Files.walk(folder)) {
                files.sorted(Comparator.reverseOrder()).forEach(p -> p.toFile().delete());
            }
        }
        System.out.println(failures == 0 ? "HistoryTests passed" : failures + " HistoryTests failed");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void check(boolean ok, String what) {
        if (!ok) {
            failures++;
            System.out.println("FAIL " + what);
        }
    }

    private static void sql(Path db, String... statements) throws SQLException {
        try (Connection c = DriverManager.getConnection("jdbc:sqlite:" + db); Statement s = c.createStatement()) {
            for (String statement : statements) {
                s.execute(statement);
            }
        }
    }

    private static long count(History history, String where) throws Exception {
        try (Connection c = history.archive(); Statement s = c.createStatement();
             ResultSet r = s.executeQuery("SELECT count(*) FROM price " + where)) {
            r.next();
            return r.getLong(1);
        }
    }

    private static String table(String name) {
        return "CREATE TABLE " + name + "(id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER, item_name TEXT,"
                + " buy_price INTEGER, sell_price INTEGER, timestamp TIMESTAMP)";
    }

    private static String row(String table, String item, String low, String high, String time) {
        return "INSERT INTO " + table + "(item_id, item_name, buy_price, sell_price, timestamp) VALUES (" + item
                + ", 'x', " + low + ", " + high + ", " + time + ")";
    }

    private static void importing(Path folder) throws Exception {
        Path live = folder.resolve("live.db"), copy = folder.resolve("copy.db");
        sql(live, table("price_snapshots"), table("price_snapshots_hc"),
                row("price_snapshots", "4151", "100", "110", "'2026-01-02 00:00:00'"),
                row("price_snapshots", "4151", "101", "111", "'2026-01-02 00:05:00'"),
                row("price_snapshots", "4151", "NULL", "111", "'2026-01-02 00:10:00'"),
                row("price_snapshots", "4151", "101", "NULL", "'2026-01-02 00:11:00'"),
                row("price_snapshots", "4151", "101", "111", "NULL"),
                row("price_snapshots", "4151", "101", "111", "'nonsense'"),
                row("price_snapshots_hc", "4151", "900", "950", "'2026-01-02 00:00:00'"));
        Files.copy(live, copy);
        Path archive = folder.resolve("sub/history.sqlite");
        History history = new History(archive, List.of(live, copy, folder.resolve("absent.db")), NO_WIKI, "");
        byte[] before = Files.readAllBytes(live);

        String first = history.update();
        check(first.contains("3 new prices"), "first import: " + first);
        check(count(history, "") == 3, "null and unreadable rows are skipped, copies ignored");
        check(count(history, "WHERE world = 1 AND low = 900 AND high = 950") == 1, "Hardcore kept apart");
        check(count(history, "WHERE world = 0 AND time = 1767312000 AND low = 100 AND high = 110") == 1,
                "times are UTC, buy is low");
        check(history.update().equals("Saved history is up to date."), "second run adds nothing");
        check(java.util.Arrays.equals(before, Files.readAllBytes(live)), "source unchanged");

        sql(live, row("price_snapshots", "4151", "102", "112", "'2026-01-02 00:15:00'"),
                "DELETE FROM price_snapshots WHERE buy_price = 100");
        String next = history.update();
        check(next.contains("1 new prices"), "incremental: " + next);
        check(count(history, "") == 4, "nothing is trimmed when the source deletes");

        // a new file in the same place starts its ids again
        Files.delete(live);
        sql(live, table("price_snapshots"), row("price_snapshots", "2", "5", "6", "'2026-02-01 00:00:00'"));
        history.update();
        check(count(history, "WHERE item = 2") == 1, "a replaced file is read from the start");
    }

    private static void damagedSources(Path folder) throws Exception {
        Path broken = folder.resolve("broken.db"), junk = folder.resolve("junk.db"), good = folder.resolve("good.db");
        List<String> statements = new ArrayList<>(List.of("PRAGMA page_size = 4096", table("price_snapshots")));
        statements.add("WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 20000)"
                + " INSERT INTO price_snapshots(item_id, item_name, buy_price, sell_price, timestamp)"
                + " SELECT i, 'x', 10, 11, '2026-03-01 00:00:00' FROM n");
        sql(broken, statements.toArray(String[]::new));
        try (RandomAccessFile file = new RandomAccessFile(broken.toFile(), "rw")) {
            byte[] noise = new byte[3 * 4096];
            java.util.Arrays.fill(noise, (byte) 0x5a);
            file.seek(file.length() / 2 / 4096 * 4096);
            file.write(noise);
        }
        Files.writeString(junk, "this is not a database ".repeat(500));
        sql(good, table("price_snapshots"), row("price_snapshots", "99999", "1", "2", "'2026-03-02 00:00:00'"));

        History history = new History(folder.resolve("damaged.sqlite"), List.of(broken, junk, good), NO_WIKI, "");
        String status = history.update();
        long rows = count(history, "");
        check(rows > 18000 && rows < 20001, "readable rows of a damaged file are taken: " + rows);
        check(count(history, "WHERE item = 99999") == 1, "sources after a damaged one are read");
        check(status.contains("Damaged"), "damage is reported: " + status);
    }

    private static Point at(long time, long price) {
        return new Point(time, price, price, 0, 0);
    }

    private static void merging() {
        long day = 86400, t = 100 * day;
        List<Point> daily = List.of(at(t - 2 * day, 1), at(t - day, 2), at(t, 3), at(t + day, 4));
        List<Point> six = List.of(at(t - day, 10), at(t, 11), at(t + 21600, 12));
        List<Point> saved = List.of(at(t + 100, 20), at(t + 1000, 21));
        List<Point> server = List.of(at(t + 120, 30), at(t + 180, 31), new Point(t + 240, 0, 0, 0, 0));
        List<Long> prices = History.merge(saved, server, six, daily).stream().map(Point::high).toList();
        // t-2d daily; t-1d six-hourly instead of daily; then server and saved; no average where they are
        check(prices.equals(List.of(1L, 10L, 30L, 31L, 21L, 12L, 4L)), "merge: " + prices);
    }

    private static void reducing() {
        List<Point> points = new ArrayList<>();
        for (int i = 0; i < 10_000; i++) {
            points.add(new Point(1000 + i * 60L, i % 2 == 0 ? 10 : 20, i % 2 == 0 ? 0 : 8, 1, 0));
        }
        List<Point> small = History.reduce(points, 3000);
        check(small.size() <= 3000 && small.size() > 2000, "size " + small.size());
        check(small.stream().mapToLong(Point::volume).sum() == 10_000, "volume kept");
        check(small.stream().allMatch(p -> p.low() == 8 && p.high() >= 10 && p.high() <= 20), "zero is no price");
        for (int i = 1; i < small.size(); i++) {
            check(small.get(i).time() > small.get(i - 1).time(), "order");
        }
        check(History.reduce(points.subList(0, 5), 3000).size() == 5, "short lists stay");
    }

    private static void resampling() {
        List<Point> points = List.of(new Point(899, 5, 4, 1, 0), new Point(900, 10, 0, 2, 0), new Point(1000, 0, 8, 0, 3),
                new Point(1799, 20, 9, 3, 1), new Point(1800, 0, 0, 5, 0), new Point(5400, 7, 6, 0, 0));
        check(History.resample(points, 900).equals(List.of(new Point(0, 5, 4, 1, 0), new Point(900, 15, 9, 5, 4),
                new Point(1800, 0, 0, 5, 0), new Point(5400, 7, 6, 0, 0))), "resample: " + History.resample(points, 900));
        check(History.resample(List.of(), 900).isEmpty(), "resample nothing");
    }

    private static Point traded(long time, long sold, long bought) { return new Point(time, 9, 8, sold, bought); }

    private static void volumes() {
        List<Point> minutes = new ArrayList<>();
        for (long t = 7200; t < 5 * 3600; t += 60) {
            if (t < 12_000 || t >= 12_600) {  // a hole of ten minutes
                minutes.add(new Point(t, 10, 9, 0, 0));
            }
        }
        List<Point> fives = new ArrayList<>(), hours = List.of(traded(3600, 999, 999), traded(7200, 61, 7), traded(10_800, 100, 0), traded(14_400, 5000, 5000));
        for (long t = 11_100; t < 5 * 3600; t += 300) {  // begins within an hour: the hourly total counts up to the next whole one
            fives.add(traded(t, 11, t == 12_300 ? 3 : 0));
        }
        List<Point> all = Volumes.spread(minutes, List.of(new Volumes.Source(fives, 300), new Volumes.Source(hours, 3600)));
        java.util.function.BiFunction<Long, Long, List<Long>> sum = (from, to) -> List.of(
                all.stream().filter(p -> p.time() >= from && p.time() < to).mapToLong(Point::sellVolume).sum(),
                all.stream().filter(p -> p.time() >= from && p.time() < to).mapToLong(Point::buyVolume).sum());
        check(sum.apply(7200L, 10_800L).equals(List.of(61L, 7L)), "an hour keeps its total: " + sum.apply(7200L, 10_800L));
        check(sum.apply(10_800L, 14_400L).equals(List.of(100L, 0L)), "one source per hour, not two: " + sum.apply(10_800L, 14_400L));
        check(sum.apply(14_400L, 18_000L).equals(List.of(132L, 0L)), "5-minute totals: " + sum.apply(14_400L, 18_000L));
        check(all.stream().filter(p -> p.high() > 0).count() == minutes.size(), "no price is lost or made up");
        List<Point> late = Volumes.spread(minutes, List.of(new Volumes.Source(List.of(traded(12_000, 4, 1), traded(12_300, 2, 0)), 300)));
        check(late.size() == minutes.size() + 2 && late.stream().mapToLong(Point::volume).sum() == 7, "volume in a hole of the prices is kept");
        check(Volumes.spread(minutes, List.of()).equals(minutes) && Volumes.spread(List.of(), List.of()).isEmpty(), "nothing to add");
        List<Point> days = Volumes.perPeriod(List.of(at(100, 5), at(200, 5), at(90_000, 5)), new Volumes.Source(List.of(traded(0, 8, 2), traded(86_400, 1, 1)), 86_400));
        check(days.stream().map(Point::volume).toList().equals(List.of(10L, 0L, 2L)), "a day's volume once: " + days);
    }

    private static void quarters(Path folder) throws Exception {
        String[] rows = {"{\"timestamp\":900,\"avg_high\":10,\"avg_low\":8},{\"timestamp\":960,\"avg_high\":12,"
                + "\"avg_low\":8},{\"timestamp\":1800,\"avg_high\":13,\"avg_low\":9}"};
        List<String> asked = new ArrayList<>();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/api/charts", x -> {
            asked.add(x.getRequestURI().getQuery());
            byte[] body = ("{\"item_series\":[" + rows[0] + "]}").getBytes(StandardCharsets.UTF_8);
            x.sendResponseHeaders(200, body.length);
            x.getResponseBody().write(body);
            x.close();
        });
        server.start();
        try {
            String address = "http://127.0.0.1:" + server.getAddress().getPort();
            History.Series wiki = (world, item, step) -> step.equals("5m")
                    ? List.of(at(900, 5), at(1200, 7), at(1800, 9)) : List.of();
            History history = new History(folder.resolve("q.sqlite"), List.of(), wiki, address);
            History.Saved good = history.quarters(World.MAIN, 1);
            check(good.points().equals(List.of(new Point(900, 11, 8, 0, 0), new Point(1800, 13, 9, 0, 0)))
                    && good.note().isEmpty(), "quarters: " + good);
            check(asked.equals(List.of("item_id=1&timestep=1m&days=7&world=main")), "asked: " + asked);
            rows[0] = "";
            History.Saved empty = history.quarters(World.MAIN, 2);
            check(empty.points().equals(List.of(at(900, 6), at(1800, 9))) && empty.note().contains("has no prices"),
                    "quarters without server prices: " + empty);
            History.Saved down = new History(folder.resolve("q.sqlite"), List.of(), wiki, "http://127.0.0.1:1")
                    .quarters(World.MAIN, 1);
            check(down.points().size() == 2 && down.note().contains("could not be loaded"), "server down: " + down);
        } finally {
            server.stop(0);
        }
    }

    private static void periods() {
        long now = 1_800_000_000L, day = 86400, hour = 3600;
        List<Point> hourly = new ArrayList<>();
        for (long t = now - 14 * day; t <= now; t += hour) {
            hourly.add(new Point(t, 20, 10, 1, 2));
        }
        List<Point> week = ChartTime.WEEK.shape(World.MAIN, hourly, now).points();
        check(week.size() == 7 * 24 + 1 && week.get(0).time() == now - 7 * day, "a week: " + week.size());
        check(ChartTime.H1.shape(World.MAIN, hourly, now).points().equals(hourly), "1h is everything");
        List<Point> four = ChartTime.H4.shape(World.MAIN, hourly, now).points();
        check(four.stream().allMatch(p -> p.time() % (4 * hour) == 0) && four.size() >= 84 && four.size() <= 86, "4h: " + four.size());
        check(four.stream().mapToLong(Point::sellVolume).sum() == hourly.size()
                && four.stream().mapToLong(Point::buyVolume).sum() == 2 * hourly.size(), "4h adds the volumes");
        check(ChartTime.MONTH.shape(World.MAIN, hourly, now).points().size() == hourly.size(), "less than a month stays");
        History.Saved year = ChartTime.YEAR.shape(World.HC, hourly, now);
        check(year.note().startsWith("Hardcore prices only go back to "), "Hardcore says how far: " + year.note());
        check(ChartTime.YEAR.shape(World.MAIN, hourly, now).note().isEmpty()
                && ChartTime.MONTH.shape(World.HC, hourly, now).note().isEmpty()
                && ChartTime.WEEK.shape(World.HC, hourly, now).note().isEmpty()
                && ChartTime.YEAR.shape(World.HC, List.of(), now).note().isEmpty(), "no note otherwise");
        check(Arrays.stream(ChartTime.values()).map(t -> t.label).toList().equals(List.of("1m", "15m", "30m", "1h", "4h",
                "1 week", "1 month", "3 months", "6 months", "1 year", "All time")), "the times in order");
    }

    private static void halfHours(Path folder) throws Exception {
        History.Series wiki = (world, item, step) -> step.equals("5m") ? List.of(at(1800, 5), at(2100, 7), at(3600, 9)) : List.of();
        History.Saved down = new History(folder.resolve("h.sqlite"), List.of(), wiki, "http://127.0.0.1:1").halfHours(World.MAIN, 1);
        check(down.points().equals(List.of(at(1800, 6), at(3600, 9))) && down.note().contains("shorter history"), "30m without a server: " + down);
        List<String> asked = new ArrayList<>();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/api/charts", x -> {
            asked.add(x.getRequestURI().getQuery());
            byte[] body = ("{\"item_series\":[{\"timestamp\":1800,\"avg_high\":10,\"avg_low\":8},{\"timestamp\":2700,"
                    + "\"avg_high\":12,\"avg_low\":8},{\"timestamp\":3600,\"avg_high\":13,\"avg_low\":9}]}").getBytes(StandardCharsets.UTF_8);
            x.sendResponseHeaders(200, body.length);
            x.getResponseBody().write(body);
            x.close();
        });
        server.start();
        try {
            History.Saved good = new History(folder.resolve("h.sqlite"), List.of(), wiki,
                    "http://127.0.0.1:" + server.getAddress().getPort()).halfHours(World.MAIN, 1);
            check(good.points().equals(List.of(new Point(1800, 11, 8, 0, 0), new Point(3600, 13, 9, 0, 0))) && good.note().isEmpty(), "30m: " + good);
            check(asked.equals(List.of("item_id=1&timestep=1m&days=0&world=main")), "everything asked: " + asked);
        } finally {
            server.stop(0);
        }
    }

    private static void serverAndNotes(Path folder) throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        List<String> asked = new ArrayList<>();
        server.createContext("/api/charts", x -> {
            asked.add(x.getRequestURI().getQuery());
            ByteArrayOutputStream body = new ByteArrayOutputStream();
            try (var gzip = new GZIPOutputStream(body)) {
                gzip.write(("{\"item_series\":[{\"timestamp\":1798000000,\"avg_high\":7,\"avg_low\":6,"
                        + "\"high_vol\":1,\"low_vol\":2}]}").getBytes(StandardCharsets.UTF_8));
            }
            x.getResponseHeaders().add("Content-Encoding", "gzip");
            x.sendResponseHeaders(200, body.size());
            x.getResponseBody().write(body.toByteArray());
            x.close();
        });
        server.start();
        try {
            String address = "http://127.0.0.1:" + server.getAddress().getPort();
            History.Series wiki = (world, item, step) -> {
                if (step.equals("6h")) {
                    throw new IOException("no");
                }
                return List.of(at(1_767_000_000, 9));
            };
            History history = new History(folder.resolve("s.sqlite"), List.of(), wiki, address);
            List<Point> minutes = history.minutes(World.HC, 4151);
            check(minutes.equals(List.of(new Point(1798000000, 7, 6, 1, 2))), "gzip answer: " + minutes);
            history.minutes(World.HC, 4151);
            check(asked.size() == 1 && asked.get(0).equals("item_id=4151&timestep=1m&days=1&world=hc"),
                    "cached: " + asked);
            History.Saved saved = history.everything(World.MAIN, 4151);
            check(saved.points().size() == 2, "wiki and server");
            check(saved.note().startsWith("since 29 Dec 2025; server and wiki prices included")
                    && saved.note().contains("could not load 3 months of wiki history"), "note: " + saved.note());
        } finally {
            server.stop(0);
        }
        History.Saved none = new History(folder.resolve("n.sqlite"), List.of(), NO_WIKI, "http://127.0.0.1:1")
                .everything(World.MAIN, 1);
        check(none.points().isEmpty() && none.note().startsWith("no price history found"), "nothing: " + none.note());
    }
}
