package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.World;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.io.InputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.Duration;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.LongSupplier;
import java.util.zip.GZIPInputStream;

/**
 * Fills the archive with the wiki's hourly average prices: one row per item and finished hour, at the start of the
 * hour. The hour table holds the hours that are done, so hours in which the app was closed are fetched later.
 */
final class HourlyPrices {
    static final int MAX_REQUESTS = 60;  // per world and run
    /** More than one, or an hour that always goes wrong would hold back all older ones. */
    static final int MAX_FAILURES = 3;
    private static final long HOUR = 3600, DAY = 24 * HOUR, KEPT = 30 * DAY;
    /** The wiki needs a moment to finish the average of an hour. */
    private static final long SETTLE = 5 * 60;

    record Answer(int status, String body) {}

    interface Download {
        Answer get(String url) throws IOException;
    }

    /** Waits between two requests. */
    interface Pause {
        void pause() throws InterruptedException;
    }

    /**
     * added: new price rows. left: wanted hours still to ask. savedUpTo: the end of the newest done hour, or 0.
     * failed and slowDown: a request went wrong, or the wiki answered 429.
     */
    record Result(long added, int left, long savedUpTo, boolean failed, boolean slowDown) {}

    private record Price(long item, long low, long high) {}

    private final Download download;
    private final LongSupplier seconds;
    private final Pause pause;

    HourlyPrices(Download download, LongSupplier seconds, Pause pause) {
        this.download = download;
        this.seconds = seconds;
        this.pause = pause;
    }

    static HourlyPrices live() {
        HttpClient client = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10))
                .followRedirects(HttpClient.Redirect.NORMAL).build();
        return new HourlyPrices(url -> fetch(client, url), () -> System.currentTimeMillis() / 1000,
                () -> Thread.sleep(1000));
    }

    /** A GET under the app's name; a gzipped answer is unpacked. */
    static Answer fetch(HttpClient client, String url) throws IOException {
        HttpRequest request = HttpRequest.newBuilder(URI.create(url)).timeout(Duration.ofSeconds(30))
                .header("User-Agent", PriceFeed.USER_AGENT).header("Accept-Encoding", "gzip").build();
        try {
            HttpResponse<InputStream> response = client.send(request, HttpResponse.BodyHandlers.ofInputStream());
            try (InputStream raw = response.body()) {
                boolean gzip = response.headers().firstValue("content-encoding").orElse("").equalsIgnoreCase("gzip");
                // an error page is not needed, and may not be what its header says
                String body = response.statusCode() != 200 ? "" : new String(
                        (gzip ? new GZIPInputStream(raw) : raw).readAllBytes(), StandardCharsets.UTF_8);
                return new Answer(response.statusCode(), body);
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IOException("Loading was interrupted.", e);
        }
    }

    /**
     * Downloads outside any transaction, so readers of the archive never wait. SQLException is only thrown for trouble
     * with the archive itself.
     */
    Result run(Connection db) throws SQLException {
        long now = seconds.getAsLong(), added = 0;
        int left = 0;
        boolean failed = false, slowDown = false, asked = false;
        for (World world : World.values()) {
            List<Long> wanted = wanted(db, world, now);
            int done = 0, failures = 0;
            for (long time : wanted.subList(0, Math.min(wanted.size(), MAX_REQUESTS))) {
                if (slowDown || failures == MAX_FAILURES) {
                    break;
                }
                try {
                    if (asked) {
                        pause.pause();
                    }
                    asked = true;
                    Answer answer = download.get(PriceFeed.base(world) + "1h?timestamp=" + time);
                    if (answer.status() == 429) {
                        slowDown = true;
                        break;
                    }
                    List<Price> prices = prices(answer, time);
                    // an empty answer for a young hour may only mean that the wiki is late
                    if (!prices.isEmpty() || time < now - DAY) {
                        added += store(db, world, time, prices);
                    }
                    done++;
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                    return new Result(added, left + wanted.size() - done, savedUpTo(db), true, slowDown);
                } catch (IOException | RuntimeException e) {
                    Log.error("Could not load the " + world + " prices of hour " + time, e);
                    failed = true;
                    failures++;
                }
            }
            left += wanted.size() - done;
        }
        return new Result(added, left, savedUpTo(db), failed, slowDown);
    }

    /** The finished hours of the last 30 days that are not done, newest first. */
    private static List<Long> wanted(Connection db, World world, long now) throws SQLException {
        Set<Long> done = new HashSet<>();
        try (PreparedStatement q = db.prepareStatement("SELECT time FROM hour WHERE world = ? AND time >= ?")) {
            q.setInt(1, world.ordinal());
            q.setLong(2, now - KEPT);
            try (ResultSet r = q.executeQuery()) {
                while (r.next()) {
                    done.add(r.getLong(1));
                }
            }
        }
        List<Long> wanted = new ArrayList<>();
        for (long time = (now - SETTLE) / HOUR * HOUR - HOUR; time >= now - KEPT; time -= HOUR) {
            if (!done.contains(time)) {
                wanted.add(time);
            }
        }
        return wanted;
    }

    /** The rows of one answer; empty when nothing traded. An answer that cannot be trusted is an IOException. */
    private static List<Price> prices(Answer answer, long time) throws IOException {
        if (answer.status() != 200) {
            throw new IOException("The price feed answered " + answer.status() + ".");
        }
        JsonObject root = Json.object(Json.parse(answer.body()));
        JsonElement data = Json.get(root, "data");
        boolean empty = data != null && data.isJsonArray() && data.getAsJsonArray().isEmpty();
        if (Json.num(root, "timestamp") != time || !(empty || Json.object(data) != null)) {
            throw new IOException("The price feed sent no usable hourly prices.");
        }
        List<Price> prices = new ArrayList<>();
        if (!empty) {
            for (Map.Entry<String, JsonElement> e : data.getAsJsonObject().entrySet()) {
                long item = Long.parseLong(e.getKey());
                JsonObject o = Json.object(e.getValue());
                long low = gp(o, "avgLowPrice"), high = gp(o, "avgHighPrice");
                if (item > 0 && (low > 0 || high > 0)) {
                    prices.add(new Price(item, low, high));
                }
            }
        }
        return prices;
    }

    private static long gp(JsonObject o, String key) {
        return Math.max(0, Math.round(Json.toDouble(Json.get(o, key), 0)));
    }

    /** The rows and the mark, in one transaction. Existing rows stay as they are. */
    private static long store(Connection db, World world, long time, List<Price> prices) throws SQLException {
        db.setAutoCommit(false);
        try (PreparedStatement insert = db.prepareStatement("INSERT OR IGNORE INTO price VALUES (?,?,?,?,?)");
             PreparedStatement mark = db.prepareStatement("INSERT OR IGNORE INTO hour VALUES (?,?)")) {
            for (Price price : prices) {
                insert.setInt(1, world.ordinal());
                insert.setLong(2, price.item);
                insert.setLong(3, time);
                insert.setLong(4, price.low);
                insert.setLong(5, price.high);
                insert.addBatch();
            }
            long added = 0;
            for (int n : insert.executeBatch()) {
                added += Math.max(n, 0);
            }
            mark.setInt(1, world.ordinal());
            mark.setLong(2, time);
            mark.executeUpdate();
            db.commit();
            return added;
        } catch (SQLException e) {
            db.rollback();
            throw e;
        } finally {
            db.setAutoCommit(true);
        }
    }

    /** The end of the newest done hour, of the world that is furthest behind. */
    private static long savedUpTo(Connection db) throws SQLException {
        try (var s = db.createStatement(); ResultSet r = s.executeQuery(
                "SELECT min(newest) FROM (SELECT max(time) AS newest FROM hour GROUP BY world)")) {
            r.next();
            long newest = r.getLong(1);
            return r.wasNull() ? 0 : newest + HOUR;
        }
    }
}
