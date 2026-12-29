package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.Alert;
import bond.ryurexflipper.gui.core.Model.Filters;
import bond.ryurexflipper.gui.core.Model.ImportPreview;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.Model.Settings;
import bond.ryurexflipper.gui.core.Model.World;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.function.ToDoubleFunction;
import java.util.function.UnaryOperator;

/** The saved settings in settings.json. Thread-safe. */
public final class Store {
    private final Path file;
    private final ScheduledExecutorService writer = Executors.newSingleThreadScheduledExecutor(r -> {
        Thread t = new Thread(r, "settings-writer");
        t.setDaemon(true);
        return t;
    });
    private final Object writing = new Object();
    private Settings settings;
    private String warning = "";
    private boolean dirty, scheduled;
    private final boolean startedEmpty;
    private boolean readOnly;  // set when a damaged file could not be copied aside: never overwrite it then

    public Store(Path folder) {
        file = folder.resolve("settings.json");
        startedEmpty = !Files.exists(file);
        settings = read();
    }

    private Settings read() {
        if (!Files.exists(file)) {
            return settingsFrom(new JsonObject());
        }
        JsonObject saved = null;
        try {
            saved = Json.object(Json.parse(Files.readString(file, StandardCharsets.UTF_8)));
        } catch (IOException e) {
            Log.error("Settings could not be read", e);
        }
        if (saved != null) {
            return settingsFrom(saved);
        }
        String stamp = LocalDateTime.now().format(DateTimeFormatter.ofPattern("yyyyMMdd-HHmmss"));
        Path copy = file.resolveSibling("settings.json.damaged-" + stamp);
        try {
            Files.copy(file, copy, StandardCopyOption.REPLACE_EXISTING);
            warning = "The settings file was damaged; it was set aside as " + copy.getFileName()
                    + " and default settings are in use.";
        } catch (IOException e) {
            Log.error("Damaged settings could not be copied", e);
            readOnly = true;
            warning = "The settings file could not be read, so changes will not be saved.";
        }
        Log.info(warning);
        return settingsFrom(new JsonObject());
    }

    public synchronized Settings get() {
        return settings;
    }

    public synchronized void update(UnaryOperator<Settings> change) {
        settings = clamp(change.apply(settings));
        dirty = true;
        if (!scheduled) {
            scheduled = true;
            writer.schedule(this::flush, 500, TimeUnit.MILLISECONDS);
        }
    }

    /** False when the settings on disk are not what is in memory. */
    public boolean flush() {
        synchronized (writing) {
            Settings snapshot;
            synchronized (this) {
                scheduled = false;
                if (!dirty || readOnly) {
                    return !readOnly;
                }
                dirty = false;
                snapshot = settings;
            }
            try {
                write(new GsonBuilder().setPrettyPrinting().disableHtmlEscaping().create().toJson(snapshot));
                return true;
            } catch (IOException | RuntimeException e) {
                Log.error("Settings could not be saved", e);
                synchronized (this) {
                    dirty = true;  // tried again at the next change or flush
                }
                return false;
            }
        }
    }

    private void write(String json) throws IOException {
        Files.createDirectories(file.getParent());
        Path temp = Files.createTempFile(file.getParent(), "settings", ".tmp");
        try {
            Files.writeString(temp, json, StandardCharsets.UTF_8);
            for (int attempt = 1; ; attempt++) {
                try {
                    move(temp);
                    return;
                } catch (IOException e) {  // a virus scanner can hold the file for a moment
                    if (attempt == 5) {
                        throw e;
                    }
                    try {
                        Thread.sleep(100L * attempt);
                    } catch (InterruptedException stop) {
                        Thread.currentThread().interrupt();
                        throw e;
                    }
                }
            }
        } finally {
            Files.deleteIfExists(temp);
        }
    }

    private void move(Path temp) throws IOException {
        try {
            Files.move(temp, file, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } catch (AtomicMoveNotSupportedException e) {
            Files.move(temp, file, StandardCopyOption.REPLACE_EXISTING);
        }
    }

    /** True when the lists did not come from a saved file: there was none, or it was damaged. */
    boolean startedEmpty() {
        return startedEmpty || !warning.isEmpty();
    }

    public synchronized String startupWarning() {
        return warning;
    }

    // ---- reading saved settings

    private static Settings settingsFrom(JsonObject o) {
        Map<String, Filters> presets = new LinkedHashMap<>();
        JsonObject custom = Json.object(o.get("customPresets"));
        if (custom != null) {
            custom.entrySet().forEach(e -> {
                if (e.getValue().isJsonObject()) {
                    presets.put(e.getKey(), filtersFrom(e.getValue().getAsJsonObject()));
                }
            });
        }
        return clamp(new Settings("HC".equals(Json.text(o, "world", "")) ? World.HC : World.MAIN,
                theme(o), Json.bool(o, "allColumns", false), Json.bool(o, "autoRefresh", false),
                integer(o, "refreshSeconds", 60), Json.text(o, "activePreset", Presets.CUSTOM),
                filtersFrom(Json.object(o.get("filters"))), presets, ids(o.get("favorites")),
                items(o.get("blocked")), alerts(o.get("alerts"), "buyBelow", "sellAbove", "once",
                        a -> Json.toDouble(Json.get(a, "spike"), 0)),
                integer(o, "windowWidth", 1400), integer(o, "windowHeight", 860), integer(o, "dividerLocation", 0),
                integer(o, "uiScale", 0)));
    }

    /**
     * Before the website themes there was only "dark", written whether chosen or not. Light was always a choice; dark
     * may just be the default, so it counts as never chosen.
     */
    private static String theme(JsonObject o) {
        String theme = Json.text(o, "theme", null);
        if (theme == null) {
            return Json.bool(o, "dark", true) ? Model.THEME_NONE : Model.THEME_LIGHT;
        }
        boolean known = theme.equals(Model.THEME_SITE) || theme.equals(Model.THEME_DARK) || theme.equals(Model.THEME_LIGHT)
                || SiteTheme.known(theme);
        return known ? theme : Model.THEME_NONE;
    }

    private static int integer(JsonObject o, String key, int fallback) {
        return (int) Math.max(Integer.MIN_VALUE, Math.min(Integer.MAX_VALUE, Json.toLong(Json.get(o, key), fallback)));
    }

    private static Filters filtersFrom(JsonObject o) {
        Filters d = Presets.defaults();
        if (o == null) {
            return d;
        }
        return new Filters(Json.toLong(o.get("bank"), d.bank()),
                Json.toDouble(o.get("aggressiveness"), d.aggressiveness()),
                integer(o, "maxAgeMinutes", d.maxAgeMinutes()), Json.bool(o, "useTax", true),
                number(o, "minBuy"), number(o, "maxBuy"), number(o, "minSell"), number(o, "maxSell"),
                number(o, "minProfitUnit"), number(o, "maxProfitUnit"), number(o, "minEstProfit"),
                number(o, "maxEstProfit"), decimal(o, "minRoi"), decimal(o, "maxRoi"), number(o, "minDailyVolume"),
                number(o, "maxDailyVolume"), number(o, "minQty"), number(o, "maxQty"));
    }

    private static Long number(JsonObject o, String key) {
        long none = Long.MIN_VALUE;
        long value = Json.toLong(o.get(key), none);
        return value == none ? null : value;
    }

    private static Double decimal(JsonObject o, String key) {
        double value = Json.toDouble(o.get(key), Double.NaN);
        return Double.isNaN(value) ? null : value;
    }

    private static JsonArray array(JsonElement e) {
        return e != null && e.isJsonArray() ? e.getAsJsonArray() : new JsonArray();
    }

    private static int itemId(JsonElement e) {
        long id = Json.toLong(e, 0);
        return id > 0 && id <= Integer.MAX_VALUE ? (int) id : 0;
    }

    /** Favorite ids: numbers, or the older objects with an id. */
    private static List<Integer> ids(JsonElement e) {
        LinkedHashSet<Integer> ids = new LinkedHashSet<>();
        for (JsonElement x : array(e)) {
            int id = itemId(x.isJsonObject() ? x.getAsJsonObject().get("id") : x);
            if (id > 0) {
                ids.add(id);
            }
        }
        return List.copyOf(ids);
    }

    private static List<Item> items(JsonElement e) {
        Map<Integer, Item> items = new LinkedHashMap<>();
        for (JsonElement x : array(e)) {
            JsonObject o = Json.object(x);
            int id = itemId(Json.get(o, "id"));
            if (id > 0) {
                items.putIfAbsent(id, new Item(id, Json.text(o, "name", "Unknown")));
            }
        }
        return List.copyOf(items.values());
    }

    /** Alerts that watch nothing are left out; a price or spike of 0 is none. */
    private static List<Alert> alerts(JsonElement e, String buyKey, String sellKey, String onceKey,
                                      ToDoubleFunction<JsonObject> spikeOf) {
        List<Alert> alerts = new ArrayList<>();
        for (JsonElement x : array(e)) {
            JsonObject o = Json.object(x);
            int id = itemId(Json.get(o, "id"));
            long buy = Json.num(o, buyKey), sell = Json.num(o, sellKey);
            double spike = o == null ? 0 : spikeOf.applyAsDouble(o);
            boolean volume = spike > 0 && Double.isFinite(spike);
            if (id > 0 && (buy > 0 || sell > 0 || volume)) {
                alerts.add(new Alert(id, Json.text(o, "name", "Unknown"), buy > 0 ? buy : null,
                        sell > 0 ? sell : null, Json.bool(o, onceKey, true),
                        Math.max(0, integer(o, "hits", 0)), Json.bool(o, "notified", false),
                        volume ? Math.max(Alert.LEAST_SPIKE, Math.min(Alert.MOST_SPIKE, spike)) : null));
            }
        }
        return List.copyOf(alerts);
    }

    private static Settings clamp(Settings s) {
        Filters f = s.filters() == null ? Presets.defaults() : s.filters();
        Filters filters = new Filters(Math.max(0, f.bank()),
                Double.isNaN(f.aggressiveness()) ? 0.10 : FlipScanner.clampAggressiveness(f.aggressiveness()),
                Math.max(0, Math.min(525_600, f.maxAgeMinutes())), f.useTax(), f.minBuy(), f.maxBuy(), f.minSell(),
                f.maxSell(), f.minProfitUnit(), f.maxProfitUnit(), f.minEstProfit(), f.maxEstProfit(), f.minRoi(),
                f.maxRoi(), f.minDailyVolume(), f.maxDailyVolume(), f.minQty(), f.maxQty());
        return new Settings(s.world() == null ? World.MAIN : s.world(), s.theme() == null ? Model.THEME_NONE : s.theme(), s.allColumns(), s.autoRefresh(),
                Math.max(30, Math.min(86_400, s.refreshSeconds())),
                s.activePreset() == null || s.activePreset().isBlank() ? Presets.CUSTOM : s.activePreset(), filters,
                // copies keep the settings unchangeable, and the presets in their order
                java.util.Collections.unmodifiableMap(new LinkedHashMap<>(
                        s.customPresets() == null ? Map.of() : s.customPresets())),
                s.favorites() == null ? List.of() : List.copyOf(s.favorites()),
                s.blocked() == null ? List.of() : List.copyOf(s.blocked()),
                s.alerts() == null ? List.of() : List.copyOf(s.alerts()),
                Math.max(800, Math.min(10_000, s.windowWidth())), Math.max(500, Math.min(10_000, s.windowHeight())),
                Math.max(0, Math.min(10_000, s.dividerLocation())),
                Model.UI_SCALES.contains(s.uiScale()) ? s.uiScale() : 0);
    }

    // ---- import from the Python app

    private record Import(List<Integer> favorites, List<Item> blocked, List<Alert> alerts,
                          Map<String, Filters> presets) {}

    /** Only the four lists are read. Nothing of the file is logged or put in an error: it holds an API key. */
    private static Import readPython(Path config) throws IOException {
        String text;
        try {
            text = Files.readString(config, StandardCharsets.UTF_8);
        } catch (IOException e) {
            throw new IOException("The Python app's settings file could not be read.");
        }
        JsonObject o = Json.object(Json.parse(text.startsWith("\uFEFF") ? text.substring(1) : text));
        if (o == null) {
            throw new IOException("The Python app's settings file is damaged.");
        }
        Map<String, Filters> presets = new LinkedHashMap<>();
        JsonObject custom = Json.object(o.get("custom_presets"));
        if (custom != null) {
            var builtin = Presets.builtin().keySet();
            custom.entrySet().forEach(e -> {
                if (e.getValue().isJsonObject() && !e.getKey().equals(Presets.CUSTOM) && !builtin.contains(e.getKey())) {
                    presets.put(e.getKey(), Presets.fromPython(e.getValue().getAsJsonObject()));
                }
            });
        }
        double times = Json.toDouble(o.get("volume_spike_multiplier"), Alert.USUAL_SPIKE);  // one for all alerts there
        return new Import(ids(o.get("favorites")), items(o.get("blocklist")),
                merge(List.of(), alerts(o.get("alerts"), "buy_alert", "sell_alert", "notify_once",
                        a -> Json.bool(a, "volume_spike", false) ? times > 0 ? times : Alert.USUAL_SPIKE : 0)), presets);
    }

    /** Two alerts are the same when they watch the same item for the same prices and volume. */
    private static List<Alert> merge(List<Alert> mine, List<Alert> theirs) {
        Map<List<Object>, Alert> all = new LinkedHashMap<>();
        List<Alert> result = new ArrayList<>(mine);
        mine.forEach(a -> all.put(a.key(), a));
        for (Alert a : theirs) {
            if (all.putIfAbsent(a.key(), a) == null) {
                result.add(a);
            }
        }
        return result;
    }

    public static ImportPreview previewImport(Path pythonConfig) throws IOException {
        Import in = readPython(pythonConfig);
        return new ImportPreview(in.favorites.size(), in.blocked.size(), in.alerts.size(), in.presets.size());
    }

    public void importFrom(Path pythonConfig) throws IOException {
        Import in = readPython(pythonConfig);
        update(s -> {
            LinkedHashSet<Integer> favorites = new LinkedHashSet<>(s.favorites());
            favorites.addAll(in.favorites);
            Map<Integer, Item> blocked = new LinkedHashMap<>();
            s.blocked().forEach(i -> blocked.put(i.id(), i));
            in.blocked.forEach(i -> blocked.putIfAbsent(i.id(), i));
            Map<String, Filters> presets = new LinkedHashMap<>(s.customPresets());
            in.presets.forEach(presets::putIfAbsent);
            return new Settings(s.world(), s.theme(), s.allColumns(), s.autoRefresh(), s.refreshSeconds(),
                    s.activePreset(), s.filters(), presets, List.copyOf(favorites), List.copyOf(blocked.values()),
                    merge(s.alerts(), in.alerts), s.windowWidth(), s.windowHeight(), s.dividerLocation(),
                    s.uiScale());
        });
        flush();
    }
}
