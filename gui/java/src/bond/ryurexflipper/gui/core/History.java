package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.Point;
import bond.ryurexflipper.gui.core.Model.World;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.net.http.HttpClient;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.NavigableMap;
import java.util.TreeMap;
import java.util.concurrent.locks.ReentrantLock;
import org.sqlite.SQLiteConfig;

/**
 * Price history from three places: this app's own archive (which saves the wiki's hourly prices and the Python app's
 * snapshots, and never trims), the wiki and the server. Calls block, so never use it on the Swing thread.
 */
public final class History {
    static final int MAX_POINTS = 3000;
    private static final int MAX_CACHED = 60;
    private static final long CACHE_NANOS = 60_000_000_000L;
    private static final long QUARTER = 15 * 60, HALF_HOUR = 30 * 60, SIX_HOURS = 6 * 3600, DAY = 24 * 3600;
    /** A saved snapshot this close to a server price adds nothing. */
    private static final long SAME_MOMENT = 150;
    private static final DateTimeFormatter DATE = DateTimeFormatter.ofPattern("d MMM yyyy", Locale.ENGLISH);
    private static final DateTimeFormatter MOMENT = DateTimeFormatter.ofPattern("d MMM HH:mm", Locale.ENGLISH);
    private static final List<String> SOURCES = List.of("ryurex_flipper.db",
            "ryurex_flipper.db.bak-flipmirror-20261024132340", "ryurex_flipper.db.corrupt-20261110",
            "ryurex_flipper.db.corrupt-20261122", "vps_ryurex_flipper.db", "vps_ryurex_flipper_syncd.db");

    public record Saved(List<Point> points, String note) {}

    /** The wiki history of one item: {@link PriceFeed#series}. */
    interface Series {
        List<Point> get(World world, int itemId, String step) throws IOException;
    }

    private interface Load {
        List<Point> points() throws Exception;
    }

    private record Cached(long at, List<Point> points) {}

    private final Path archive;
    private final List<Path> sources;
    private final Series wiki;
    private final String server;
    private final HourlyPrices hourly;
    /** Only one update at a time. Not the History lock: charts need that one while an update downloads. */
    private final ReentrantLock updating = new ReentrantLock();
    private volatile boolean catchingUp;
    private final HttpClient client = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10))
            .followRedirects(HttpClient.Redirect.NORMAL).build();
    private final LinkedHashMap<String, Cached> cache = new LinkedHashMap<>();
    private boolean created;

    public History(Path archive, List<Path> sources) {
        this(archive, sources, new PriceFeed()::series, Account.DEFAULT_SERVER, HourlyPrices.live());
    }

    /** For tests: the wiki history and the server address. No hourly prices are downloaded. */
    History(Path archive, List<Path> sources, Series wiki, String server) {
        this(archive, sources, wiki, server, null);
    }

    History(Path archive, List<Path> sources, Series wiki, String server, HourlyPrices hourly) {
        this.hourly = hourly;
        this.archive = archive.toAbsolutePath();
        this.sources = List.copyOf(sources);
        this.wiki = wiki;
        this.server = server;
    }

    public static History open() {
        Path data = AppFiles.root().resolve("../data").normalize();
        return new History(AppFiles.root().resolve("data/history.sqlite"),
                SOURCES.stream().map(data::resolve).toList());
    }

    /** Takes minutes when many hours are missing. The answer is a sentence for Settings. */
    public String update() throws IOException {
        if (!updating.tryLock()) {
            return "The saved history is already being updated.";
        }
        try (Connection db = archive()) {
            catchingUp = false;
            HistoryImport.Result old = null;
            try {
                old = HistoryImport.run(db, sources);
            } catch (SQLException | RuntimeException e) {
                Log.error("The Python databases could not be imported", e);
            }
            HourlyPrices.Result fresh = null;
            if (hourly != null) {
                try {
                    fresh = hourly.run(db);
                    catchingUp = fresh.left() > 0 && !fresh.slowDown();
                } catch (SQLException | RuntimeException e) {
                    Log.error("The hourly prices could not be saved", e);
                }
            }
            return status(old, fresh);
        } catch (SQLException e) {
            Log.error("The history archive could not be written", e);
            throw new IOException("The saved history could not be written: " + e.getMessage(), e);
        } finally {
            updating.unlock();
        }
    }

    /** True when the last update left hours to download. */
    public boolean catchingUp() {
        return catchingUp;
    }

    private String status(HistoryImport.Result old, HourlyPrices.Result fresh) {
        long added = (old == null ? 0 : old.added()) + (fresh == null ? 0 : fresh.added());
        boolean complete = old != null && (hourly == null || fresh != null && fresh.left() == 0);
        String status = added > 0 ? String.format(Locale.US, "Saved history: %,d new prices added.", added)
                : complete ? "Saved history is up to date." : "Saved history: no new prices added.";
        if (fresh != null) {
            if (fresh.savedUpTo() > 0) {
                status += " Prices are saved up to "
                        + MOMENT.format(Instant.ofEpochSecond(fresh.savedUpTo()).atZone(ZoneId.systemDefault())) + ".";
            }
            if (fresh.left() > 0) {
                status += String.format(Locale.US, " Still catching up: %,d %s left.", fresh.left(),
                        fresh.left() == 1 ? "hour" : "hours");
            }
            if (fresh.slowDown()) {
                status += " The wiki asked to slow down, so this is tried again later.";
            } else if (fresh.failed()) {
                status += " Some prices could not be downloaded from the wiki this time.";
            }
        } else if (hourly != null) {
            status += " The wiki's prices could not be saved this time.";
        }
        return status + (old == null ? " The Python app's prices could not be imported this time." : old.problems());
    }

    private synchronized void create() throws IOException, SQLException {
        if (created && Files.exists(archive)) {
            return;
        }
        Files.createDirectories(archive.getParent());
        try (Connection db = connect(); Statement s = db.createStatement()) {
            s.execute("PRAGMA journal_mode=WAL");  // readers do not wait for the import
            s.execute("CREATE TABLE IF NOT EXISTS price(world INTEGER, item INTEGER, time INTEGER, low INTEGER,"
                    + " high INTEGER, PRIMARY KEY(world, item, time)) WITHOUT ROWID");
            s.execute("CREATE TABLE IF NOT EXISTS source(path TEXT, name TEXT, size INTEGER, mtime INTEGER,"
                    + " last_id INTEGER, last_time INTEGER, PRIMARY KEY(path, name))");
            s.execute("CREATE TABLE IF NOT EXISTS hour(world INTEGER, time INTEGER, PRIMARY KEY(world, time))"
                    + " WITHOUT ROWID");
        }
        created = true;
    }

    private Connection connect() throws SQLException {
        SQLiteConfig config = new SQLiteConfig();
        config.setBusyTimeout(15_000);
        config.setSynchronous(SQLiteConfig.SynchronousMode.NORMAL);
        config.setCacheSize(-65_536);
        return config.createConnection("jdbc:sqlite:" + archive);
    }

    Connection archive() throws IOException, SQLException {
        create();
        return connect();
    }

    private List<Point> saved(World world, int itemId) throws IOException, SQLException {
        try (Connection db = archive(); PreparedStatement q = db.prepareStatement(
                "SELECT time, high, low FROM price WHERE world = ? AND item = ? ORDER BY time")) {
            q.setInt(1, world.ordinal());
            q.setInt(2, itemId);
            List<Point> points = new ArrayList<>();
            try (ResultSet r = q.executeQuery()) {
                while (r.next()) {
                    points.add(new Point(r.getLong(1), r.getLong(2), r.getLong(3), 0, 0));
                }
            }
            return points;
        }
    }

    public List<Point> minutes(World world, int itemId) throws IOException {
        return withVolumes(world, itemId, server(world, itemId, 1));
    }

    /** The last 7 days in 15-minute steps, from the server's 1-minute prices or else from the wiki. */
    public Saved quarters(World world, int itemId) throws IOException {
        return stepped(world, itemId, 7, QUARTER, "The server has no prices of this item for the last 7 days");
    }

    /** Everything the server has (about 15 days) in 30-minute steps, or else the wiki's. */
    public Saved halfHours(World world, int itemId) throws IOException {
        return stepped(world, itemId, 0, HALF_HOUR, "The server has no prices of this item");
    }

    private Saved stepped(World world, int itemId, int days, long seconds, String why) throws IOException {
        try {
            List<Point> points = resample(withVolumes(world, itemId, server(world, itemId, days)), seconds);
            if (points.size() >= 2) {
                return new Saved(points, "");
            }
        } catch (IOException e) {
            Log.error("Could not load server prices", e);
            why = "The server's prices could not be loaded";
        }
        return new Saved(resample(wiki.get(world, itemId, "5m"), seconds),
                why + ", so this shows the wiki's shorter history.");
    }

    /** The server's prices have no volumes. The wiki has them per 5 minutes for the last 30 hours, before that per hour. */
    private List<Point> withVolumes(World world, int itemId, List<Point> points) {
        if (points.isEmpty()) {
            return points;
        }
        List<Volumes.Source> sources = new ArrayList<>();
        Object[][] steps = {{"5m", 300L}, {"1h", 3600L}, {"6h", SIX_HOURS}};
        for (Object[] step : steps) {
            try {
                List<Point> part = wiki.get(world, itemId, (String) step[0]);
                sources.add(new Volumes.Source(part, (Long) step[1]));
                if (!part.isEmpty() && part.get(0).time() <= points.get(0).time()) {
                    break;  // far enough back
                }
            } catch (IOException e) {  // the prices are worth showing without
                Log.error("Could not load the volumes per " + step[0], e);
            }
        }
        return Volumes.spread(points, sources);
    }

    /** The server's 1-minute prices; days 0 is everything it has. */
    private List<Point> server(World world, int itemId, int days) throws IOException {
        String url = server + "/api/charts?item_id=" + itemId + "&timestep=1m&days=" + days + "&world="
                + (world == World.HC ? "hc" : "main");
        synchronized (cache) {
            Cached hit = cache.get(url);
            if (hit != null && System.nanoTime() - hit.at < CACHE_NANOS) {
                return hit.points;
            }
        }
        List<Point> points = download(url);
        synchronized (cache) {
            cache.remove(url);  // so the map stays in order of loading
            cache.put(url, new Cached(System.nanoTime(), points));
            var oldest = cache.keySet().iterator();
            while (cache.size() > MAX_CACHED) {
                oldest.next();
                oldest.remove();
            }
        }
        return points;
    }

    private List<Point> download(String url) throws IOException {
        HourlyPrices.Answer answer = HourlyPrices.fetch(client, url);
        if (answer.status() != 200) {
            throw new IOException("The server answered HTTP " + answer.status() + ".");
        }
        JsonElement rows = Json.get(Json.object(Json.parse(answer.body())), "item_series");
        if (rows == null || !rows.isJsonArray()) {
            throw new IOException("The server sent no price history.");
        }
        List<Point> points = new ArrayList<>();
        for (JsonElement e : rows.getAsJsonArray()) {
            JsonObject o = Json.object(e);
            long time = Json.num(o, "timestamp");
            if (time > 0) {
                points.add(new Point(time, Json.num(o, "avg_high"), Json.num(o, "avg_low"),
                        Json.num(o, "high_vol"), Json.num(o, "low_vol")));
            }
        }
        return List.copyOf(points);
    }

    public Saved everything(World world, int itemId) throws IOException {
        List<String> missing = new ArrayList<>();
        List<Point> saved = attempt("saved prices", missing, () -> saved(world, itemId));
        List<Point> live = attempt("server prices", missing, () -> server(world, itemId, 0));
        List<Point> six = attempt("3 months of wiki history", missing, () -> wiki.get(world, itemId, "6h"));
        List<Point> daily = attempt("a year of wiki history", missing, () -> wiki.get(world, itemId, "24h"));
        List<Point> points = reduce(Volumes.perPeriod(merge(saved, live, six, daily), new Volumes.Source(daily, DAY)), MAX_POINTS);

        List<String> included = new ArrayList<>();
        if (!live.isEmpty()) {
            included.add("server");
        }
        if (!saved.isEmpty()) {
            included.add("saved");
        }
        if (!six.isEmpty() || !daily.isEmpty()) {
            included.add("wiki");
        }
        String note = points.isEmpty() ? "no price history found"
                : "since " + DATE.format(Instant.ofEpochSecond(points.get(0).time()).atZone(ZoneId.systemDefault()))
                        + "; " + list(included) + " prices included";
        if (!missing.isEmpty()) {
            note += "; could not load " + list(missing);
        }
        return new Saved(points, note);
    }

    private static List<Point> attempt(String what, List<String> missing, Load load) {
        try {
            return load.points();
        } catch (Exception e) {
            Log.error("Could not load " + what, e);
            missing.add(what);
            return List.of();
        }
    }

    private static String list(List<String> words) {
        int last = words.size() - 1;
        return last < 1 ? String.join("", words)
                : String.join(", ", words.subList(0, last)) + " and " + words.get(last);
    }

    /** Oldest first. Finer data wins: a wiki average is only used for a period nothing finer says anything about. */
    static List<Point> merge(List<Point> saved, List<Point> server, List<Point> sixHourly, List<Point> daily) {
        NavigableMap<Long, Point> fine = new TreeMap<>();
        server.forEach(p -> add(fine, p));
        NavigableMap<Long, Point> all = new TreeMap<>(fine);
        for (Point p : saved) {
            if (fine.subMap(p.time() - SAME_MOMENT, true, p.time() + SAME_MOMENT, true).isEmpty()) {
                add(all, p);
            }
        }
        fill(all, sixHourly, SIX_HOURS);
        fill(all, daily, DAY);
        return new ArrayList<>(all.values());
    }

    private static void fill(NavigableMap<Long, Point> all, List<Point> coarse, long step) {
        for (Point p : coarse) {
            // a wiki time is the start of the period its average is over
            if (all.subMap(p.time(), true, p.time() + step, false).isEmpty()) {
                add(all, p);
            }
        }
    }

    private static void add(NavigableMap<Long, Point> into, Point p) {
        if (p.high() > 0 || p.low() > 0) {
            into.put(p.time(), p);
        }
    }

    /** How many steps of this width, counted from the first point, hold a point. */
    private static int steps(List<Point> points, long width) {
        long first = points.get(0).time(), last = -1;
        int used = 0;
        for (Point p : points) {
            long step = (p.time() - first) / width;
            if (step != last) {
                used++;
                last = step;
            }
        }
        return used;
    }

    /** At most max points, by averaging everything within equal time steps, as short as that allows. */
    static List<Point> reduce(List<Point> points, int max) {
        if (points.size() <= max) {
            return List.copyOf(points);
        }
        long first = points.get(0).time();
        // many steps are empty between sparse old points, so search instead of dividing the whole period by max
        long width = 1, enough = (points.get(points.size() - 1).time() - first) / max + 1;
        while (width < enough) {
            long middle = (width + enough) / 2;
            if (steps(points, middle) > max) {
                width = middle + 1;
            } else {
                enough = middle;
            }
        }
        List<Point> result = new ArrayList<>();
        for (int i = 0; i < points.size();) {
            int from = i;
            long step = (points.get(i).time() - first) / width, times = 0;
            for (; i < points.size() && (points.get(i).time() - first) / width == step; i++) {
                times += points.get(i).time();
            }
            result.add(average(points.subList(from, i), times / (i - from)));
        }
        return List.copyOf(result);
    }

    /** Steps of this many seconds on the clock, each at its start time. Points must be oldest first. */
    static List<Point> resample(List<Point> points, long seconds) {
        List<Point> result = new ArrayList<>();
        for (int i = 0; i < points.size();) {
            int from = i;
            long step = points.get(i).time() / seconds;
            while (i < points.size() && points.get(i).time() / seconds == step) {
                i++;
            }
            result.add(average(points.subList(from, i), step * seconds));
        }
        return List.copyOf(result);
    }

    /** Volumes are added up. A price of 0 means no trades and does not count for the average. */
    private static Point average(List<Point> points, long time) {
        long high = 0, low = 0, sold = 0, bought = 0, highs = 0, lows = 0;
        for (Point p : points) {
            sold += p.sellVolume();
            bought += p.buyVolume();
            if (p.high() > 0) {
                high += p.high();
                highs++;
            }
            if (p.low() > 0) {
                low += p.low();
                lows++;
            }
        }
        return new Point(time, highs == 0 ? 0 : Math.round((double) high / highs),
                lows == 0 ? 0 : Math.round((double) low / lows), sold, bought);
    }
}
