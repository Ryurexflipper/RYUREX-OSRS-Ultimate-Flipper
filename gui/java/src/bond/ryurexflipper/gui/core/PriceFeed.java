package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.Model.Point;
import bond.ryurexflipper.gui.core.Model.World;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Function;
import java.util.function.LongSupplier;

/** Read-only client for the public OSRS Wiki price feed. Calls block, so never use it on the Swing thread. */
public final class PriceFeed {
    static final String USER_AGENT = "RyurexFlipperJava/0.3";
    static final int MAX_SERIES = 60;
    private static final long LATEST_TTL = 20, AVERAGE_TTL = 60, SERIES_TTL = 60, MAPPING_TTL = 6 * 3600;
    /** An hour that is over hardly changes any more; asked again in case the feed was still filling it. */
    private static final long HOUR = 3600, HOUR_TTL = 300;
    private static final Map<String, String> HC_LOOKBACK = Map.of("5m", "24h", "1h", "7d", "6h", "30d", "24h", "30d");

    /** One refresh of one economy: the item list, latest prices, 24-hour volumes and 1-hour averages. */
    public static final class Market {
        private final World world;
        final JsonArray mapping;
        final JsonObject latest, daily, hourly;
        private JsonObject newest;  // the volumes of the newest full hour; often an hour newer than hourly
        private final long loadedAt;
        private final List<Item> items;
        private final Map<Integer, Item> byId = new LinkedHashMap<>();

        private Market(World world, JsonArray mapping, JsonObject latest, JsonObject daily, JsonObject hourly,
                       long loadedAt) {
            this.world = world;
            this.mapping = mapping;
            this.latest = latest;
            this.daily = daily;
            this.hourly = hourly;
            newest = hourly;
            this.loadedAt = loadedAt;
            for (JsonElement e : mapping) {
                JsonObject o = Json.object(e);
                int id = (int) Json.num(o, "id");
                String name = Json.text(o, "name", null);
                if (id > 0 && name != null) {
                    byId.putIfAbsent(id, new Item(id, name));
                }
            }
            items = List.copyOf(byId.values());
        }

        /** From the four raw answers of the feed. The 24h and 1h answers may be unusable; the other two may not. */
        static Market of(World world, String mapping, String latest, String daily, String hourly, long loadedAt)
                throws IOException {
            return of(world, mappingOf(Json.parse(mapping)), tableOf(Json.parse(latest)), tableOf(Json.parse(daily)),
                    tableOf(Json.parse(hourly)), loadedAt);
        }

        private static Market of(World world, JsonArray mapping, JsonObject latest, JsonObject daily,
                                 JsonObject hourly, long loadedAt) throws IOException {
            if (mapping == null) {
                throw new IOException("The price feed sent no item list.");
            }
            if (latest == null) {
                throw new IOException("The price feed sent no prices.");
            }
            Market market = new Market(world, mapping, latest, daily == null ? new JsonObject() : daily,
                    hourly == null ? new JsonObject() : hourly, loadedAt);
            if (market.items.isEmpty()) {
                throw new IOException("The price feed sent no item list.");
            }
            return market;
        }

        public World world() { return world; }
        public List<Item> items() { return items; }
        public long loadedAtSeconds() { return loadedAt; }
        public Item item(int id) { return byId.get(id); }
        public long low(int id) { return price(id, "low"); }
        public long high(int id) { return price(id, "high"); }

        /** False when the feed sent no volumes of a day: then nobody knows what is usual. */
        public boolean knowsUsual() { return daily.size() > 0; }

        /** How many were traded in the newest full hour the feed has. */
        public long hourVolume(int id) { return volume(newest, id); }

        /**
         * How many are usually traded in an hour: a 24th of a day, and at least 1. The feed's day is a finished day
         * from before that hour, so a spike does not raise its own measure.
         */
        public double usualHourVolume(int id) { return Math.max(1, volume(daily, id) / 24.0); }

        private static long volume(JsonObject table, int id) {
            JsonObject row = Json.object(table.get(Integer.toString(id)));
            return Json.num(row, "highPriceVolume") + Json.num(row, "lowPriceVolume");
        }

        private long price(int id, String side) {
            return Json.num(Json.object(latest.get(Integer.toString(id))), side);
        }
    }

    /** Prices and volumes of the last six hours, for the snipe scan. */
    public static final class SixHours {
        final JsonObject table;

        SixHours(JsonObject table) { this.table = table; }
    }

    /** Blocking, cached for a minute like the other averages. */
    public SixHours sixHours(World world) throws IOException {
        JsonObject table = join(table(world, "6h", AVERAGE_TTL, false, PriceFeed::tableOf));
        if (table == null) {
            throw new IOException("The price feed sent no prices of the last six hours.");
        }
        return new SixHours(table);
    }

    private record Cached<T>(long at, T value) {}

    /** The volumes of the hour that starts at this time. */
    private record Hour(long start, long at, JsonObject table) {}

    private final Function<String, CompletableFuture<String>> http;
    private final LongSupplier seconds, wall;
    private final Map<String, Cached<Object>> tables = new ConcurrentHashMap<>();
    private final Map<World, Object> locks = Map.of(World.MAIN, new Object(), World.HC, new Object());
    private final Map<World, Hour> hours = new ConcurrentHashMap<>();
    private final LinkedHashMap<String, Cached<List<Point>>> series = new LinkedHashMap<>();

    public PriceFeed() {
        this(downloader(), () -> System.nanoTime() / 1_000_000_000L, () -> System.currentTimeMillis() / 1000);
    }

    /** For tests: the download function, a clock in seconds that only runs forward, and the time of day in Unix seconds. */
    PriceFeed(Function<String, CompletableFuture<String>> http, LongSupplier seconds, LongSupplier wall) {
        this.wall = wall;
        this.http = http;
        this.seconds = seconds;
    }

    private static Function<String, CompletableFuture<String>> downloader() {
        HttpClient client = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10))
                .followRedirects(HttpClient.Redirect.NORMAL).build();
        return url -> {
            HttpRequest request = HttpRequest.newBuilder(URI.create(url)).timeout(Duration.ofSeconds(30))
                    .header("User-Agent", USER_AGENT).build();
            return client.sendAsync(request, HttpResponse.BodyHandlers.ofString()).thenApply(r -> {
                if (r.statusCode() != 200) {
                    throw new IllegalStateException("The price feed answered " + r.statusCode() + ".");
                }
                return r.body();
            });
        };
    }

    static String base(World world) {
        return world == World.HC ? "https://prices.runescape.wiki/api/v2/osrs-hc/"
                : "https://prices.runescape.wiki/api/v1/osrs/";
    }

    public Market load(World world, boolean force) throws IOException {
        synchronized (locks.get(world)) {  // a second caller waits and then finds the answers in the cache
            var mapping = table(world, "mapping", MAPPING_TTL, false, PriceFeed::mappingOf);
            var latest = table(world, "latest", LATEST_TTL, force, PriceFeed::tableOf);
            var daily = table(world, "24h", AVERAGE_TTL, force, PriceFeed::tableOf);
            var hourly = table(world, "1h", AVERAGE_TTL, force, PriceFeed::tableOf);
            var newest = newestHour(world);
            // volumes and averages are extras: without them the list still loads, as in the Python app
            Market market = Market.of(world, join(mapping), join(latest), joinOrNull(daily), joinOrNull(hourly),
                    System.currentTimeMillis() / 1000);
            JsonObject volumes = joinOrNull(newest);
            if (volumes != null) {
                market.newest = volumes;
            }
            return market;
        }
    }

    /**
     * The last hour that is over. The feed's plain 1h answer often runs an hour behind; asking for the hour itself does
     * not. Until the feed has it, the hour before stays when that was loaded, else null: then the plain answer counts.
     */
    private CompletableFuture<JsonObject> newestHour(World world) {
        long start = Math.floorDiv(wall.getAsLong(), HOUR) * HOUR - HOUR;
        Hour last = hours.get(world);
        if (last != null && last.start == start && seconds.getAsLong() - last.at < HOUR_TTL) {
            return CompletableFuture.completedFuture(last.table);
        }
        JsonObject before = last != null && last.start >= start - HOUR && last.start <= start ? last.table : null;
        return http.apply(base(world) + "1h?timestamp=" + start).thenApply(body -> {
            JsonObject table = tableOf(Json.parse(body));
            if (table == null) {
                return before;
            }
            hours.put(world, new Hour(start, seconds.getAsLong(), table));
            return table;
        }).exceptionally(e -> {
            Log.error("The newest hour could not be loaded", e);
            return before;
        });
    }

    @SuppressWarnings("unchecked")
    private <T> CompletableFuture<T> table(World world, String path, long ttl, boolean force,
                                           Function<JsonElement, T> shape) {
        String key = world + "/" + path;
        Cached<Object> cached = tables.get(key);
        if (!force && cached != null && seconds.getAsLong() - cached.at < ttl) {
            return CompletableFuture.completedFuture((T) cached.value);
        }
        return http.apply(base(world) + path).thenApply(body -> {
            T value = shape.apply(Json.parse(body));
            if (value != null) {  // unusable answers are never kept
                tables.put(key, new Cached<>(seconds.getAsLong(), value));
            }
            return value;
        });
    }

    private static JsonArray mappingOf(JsonElement e) {
        return e != null && e.isJsonArray() && !e.getAsJsonArray().isEmpty() ? e.getAsJsonArray() : null;
    }

    private static JsonObject tableOf(JsonElement e) {
        JsonObject data = Json.object(Json.get(Json.object(e), "data"));
        return data == null || data.isEmpty() ? null : data;
    }

    public List<Point> series(World world, int itemId, String step) throws IOException {
        if (!HC_LOOKBACK.containsKey(step)) {
            throw new IOException("Unknown history step: " + step);
        }
        String key = world + "/" + itemId + "/" + step;
        synchronized (series) {
            Cached<List<Point>> cached = series.get(key);
            if (cached != null && seconds.getAsLong() - cached.at < SERIES_TTL) {
                return cached.value;
            }
        }
        String query = world == World.HC ? "&lookback=" + HC_LOOKBACK.get(step) : "&timestep=" + step;
        JsonElement data = Json.get(Json.object(Json.parse(
                join(http.apply(base(world) + "timeseries?id=" + itemId + query)))), "data");
        if (data == null || !data.isJsonArray()) {
            throw new IOException("The price feed sent no history.");
        }
        List<Point> points = new ArrayList<>();
        for (JsonElement e : data.getAsJsonArray()) {
            JsonObject o = Json.object(e);
            long time = Json.num(o, "timestamp");
            if (time > 0) {
                points.add(new Point(time, Json.num(o, "avgHighPrice"), Json.num(o, "avgLowPrice"),
                        Json.num(o, "highPriceVolume"), Json.num(o, "lowPriceVolume")));
            }
        }
        List<Point> result = List.copyOf(points);
        synchronized (series) {
            series.remove(key);  // so the map stays in order of loading
            series.put(key, new Cached<>(seconds.getAsLong(), result));
            var oldest = series.keySet().iterator();
            while (series.size() > MAX_SERIES) {
                oldest.next();
                oldest.remove();
            }
        }
        return result;
    }

    int cachedSeries() {
        synchronized (series) {
            return series.size();
        }
    }

    private static <T> T join(CompletableFuture<T> future) throws IOException {
        try {
            return future.join();
        } catch (RuntimeException e) {
            Throwable cause = e.getCause() == null ? e : e.getCause();
            throw new IOException(cause instanceof IllegalStateException ? cause.getMessage()
                    : "The price feed could not be reached.", cause);
        }
    }

    private static <T> T joinOrNull(CompletableFuture<T> future) {
        try {
            return future.join();
        } catch (RuntimeException e) {
            Log.error("A price average could not be loaded", e);
            return null;
        }
    }
}
