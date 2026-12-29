package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Indicators.Kind;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.EnumMap;
import java.util.EnumSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * How the charts look: the chosen colours, the part of the height the volume takes, the chart time chosen last and
 * the indicators that are on, in chart-style.json. Most colours follow the account (ChartColourSync). No colour means the colour of the theme. Anything missing or damaged is a default. All charts share one. Until open is called
 * it only lives in memory. Writing happens on a thread of its own.
 */
public final class ChartStyle {
    public enum Part {
        SELL, BUY, SELL_VOLUME, BUY_VOLUME, DRAWING, AVERAGE, SMA, EMA, BOLLINGER, VWAP, DONCHIAN_HIGH, DONCHIAN_LOW,
        SUPERTREND_UP, SUPERTREND_DOWN, TREND_SELL, TREND_BUY, SUPPORT, RESISTANCE, RSI, SPREAD, NET_UP, NET_DOWN, LIVE
    }

    public static final double USUAL_SHARE = 1.0 / 6, LEAST_SHARE = 0.08, MOST_SHARE = 0.6;
    private static final long MAX_BYTES = 64 * 1024;
    private static final ChartStyle SHARED = new ChartStyle();

    /** The colours that follow the account, with their names there. The other parts stay on this computer. */
    private static final Map<Part, String> ACCOUNT_KEYS = accountKeys();
    /** The defaults before buy became green and sell red: a saved one was not picked. */
    private static final Map<Part, Integer> OLD_DEFAULTS = Map.of(Part.BUY, 0x62b0ff, Part.SELL, 0xf7c948,
            Part.LIVE, 0x9ad67a);

    private final Map<Part, Integer> colours = new EnumMap<>(Part.class);
    /** Changed here and not yet accepted by the server, resets too. All belong to the account in owner. */
    private final Set<Part> pending = EnumSet.noneOf(Part.class);
    private String owner = "";  // server and account id; "" before the first login
    private boolean synced;  // false: colours that are not pending may be picks that no account has seen
    private int edits;  // counts changes made here that the account does not have
    private final List<Runnable> listeners = new CopyOnWriteArrayList<>();
    private final Object writing = new Object();
    private final ExecutorService worker = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "chart-style");
        t.setDaemon(true);
        return t;
    });
    private final Set<Kind> on = EnumSet.of(Kind.AVERAGE, Kind.LIVE, Kind.VOLUME);
    private final Map<Kind, Integer> periods = new EnumMap<>(Kind.class);
    private ChartTime time = ChartTime.H1;
    private double share = USUAL_SHARE;
    private boolean wholeSpikes;
    private int version;
    private Path file;  // null: nothing is read or saved
    private boolean dirty;

    public static ChartStyle shared() { return SHARED; }

    /** Reads the file in this folder, and saves there from now on. */
    public void open(Path folder) {
        Path at = folder.resolve("chart-style.json");
        JsonObject saved = null;
        try {
            if (Files.exists(at) && Files.size(at) <= MAX_BYTES) {
                saved = Json.object(Json.parse(Files.readString(at, StandardCharsets.UTF_8)));
            }
        } catch (IOException | RuntimeException e) {
            Log.error("The chart colours could not be read", e);
        }
        synchronized (this) {
            if (file == null) {
                Runtime.getRuntime().addShutdownHook(new Thread(this::flush));
            }
            file = at;
            colours.clear();
            for (Part part : Part.values()) {
                Integer rgb = rgb(Json.text(saved, name(part), ""));
                if (rgb != null && !(Json.get(saved, "sync") == null && rgb.equals(OLD_DEFAULTS.get(part)))) {
                    colours.put(part, rgb);
                }
            }
            readSync(Json.object(Json.get(saved, "sync")));
            String chosen = Json.text(saved, "time", "");
            time = ChartTime.H1;
            for (ChartTime one : ChartTime.values()) {
                if (name(one).equals(chosen)) {
                    time = one;
                }
            }
            share = clamp(Json.toDouble(Json.get(saved, "volumeShare"), USUAL_SHARE));
            usualIndicators();
            wholeSpikes = Json.bool(saved, "wholeSpikes", false);
            JsonObject shown = Json.object(Json.get(saved, "indicators")), lengths = Json.object(Json.get(saved, "periods"));
            for (Kind kind : Kind.values()) {
                JsonElement ticked = Json.get(shown, name(kind));
                if (ticked != null && ticked.isJsonPrimitive() && ticked.getAsJsonPrimitive().isBoolean()) {
                    tick(kind, ticked.getAsBoolean());
                }
                long length = Json.toLong(Json.get(lengths, name(kind)), 0);
                if (kind.period > 0 && length > 0) {
                    periods.put(kind, Indicators.clampPeriod(length));
                }
            }
        }
        changed();
    }

    /** "#rrggbb" as a number, or null when it is something else. */
    public static Integer rgb(String text) {
        return text != null && text.matches("#[0-9a-fA-F]{6}") ? Integer.parseInt(text.substring(1), 16) : null;
    }

    public static String hex(int rgb) {
        return String.format("#%06x", rgb & 0xffffff);
    }

    private static String name(Enum<?> part) { return part.name().toLowerCase(Locale.ROOT); }

    private void tick(Kind kind, boolean shown) {
        if (shown) {
            on.add(kind);
        } else {
            on.remove(kind);
        }
    }

    private void usualIndicators() {
        on.clear();
        on.add(Kind.AVERAGE);
        on.add(Kind.LIVE);
        on.add(Kind.VOLUME);
        periods.clear();
    }

    public synchronized boolean shows(Kind kind) { return on.contains(kind); }

    public void show(Kind kind, boolean shown) {
        synchronized (this) {
            tick(kind, shown);
        }
        changed();
        save();
    }

    /** The chart time chosen last; a new chart starts with it. */
    public synchronized ChartTime time() { return time; }

    public void time(ChartTime chosen) {
        synchronized (this) {
            time = chosen;
        }
        save();  // no chart looks different
    }

    /** The chosen number of points, or the usual one; 0 for an indicator without one. */
    public synchronized int period(Kind kind) { return periods.getOrDefault(kind, kind.period); }

    public void period(Kind kind, int length) {
        if (kind.period == 0) {
            return;
        }
        synchronized (this) {
            periods.put(kind, Indicators.clampPeriod(length));
        }
        changed();
        save();
    }

    /** Only the average, the live price line and the volume, with the usual periods. */
    public void resetIndicators() {
        synchronized (this) {
            usualIndicators();
        }
        changed();
        save();
    }

    /** Goes up with every change, for pictures that are kept. */
    public synchronized int version() { return version; }

    public static double clamp(double share) {
        return Double.isFinite(share) ? Math.max(LEAST_SHARE, Math.min(MOST_SHARE, share)) : USUAL_SHARE;
    }

    /** The chosen colour as 0xrrggbb, or null for the theme's own. */
    public synchronized Integer colour(Part part) { return colours.get(part); }

    public void colour(Part part, Integer rgb) {
        synchronized (this) {
            Integer before = rgb == null ? colours.remove(part) : colours.put(part, rgb & 0xffffff);
            if (!Objects.equals(before, colours.get(part))) {
                changedHere(part);
            }
        }
        changed();
        save();
    }

    /** Back to the theme's colours. The size of the volume stays. */
    public void resetColours() {
        synchronized (this) {
            colours.keySet().forEach(this::changedHere);
            colours.clear();
        }
        changed();
        save();
    }

    // ---- the colours that follow the account ----

    private static Map<Part, String> accountKeys() {
        Map<Part, String> keys = new EnumMap<>(Part.class);
        keys.put(Part.BUY, "buy");
        keys.put(Part.SELL, "sell");
        keys.put(Part.LIVE, "live");
        keys.put(Part.SMA, "sma");
        keys.put(Part.EMA, "ema");
        keys.put(Part.BOLLINGER, "bollinger");
        keys.put(Part.VWAP, "vwap");
        keys.put(Part.RSI, "rsi");
        keys.put(Part.SPREAD, "spread");
        keys.put(Part.NET_UP, "netUp");
        keys.put(Part.NET_DOWN, "netDown");
        keys.put(Part.SUPPORT, "support");
        keys.put(Part.RESISTANCE, "resistance");
        keys.put(Part.DONCHIAN_HIGH, "donchianUpper");
        keys.put(Part.DONCHIAN_LOW, "donchianLower");
        keys.put(Part.SUPERTREND_UP, "supertrendUp");
        keys.put(Part.SUPERTREND_DOWN, "supertrendDown");
        return keys;
    }

    private void changedHere(Part part) {
        if (ACCOUNT_KEYS.containsKey(part)) {
            pending.add(part);
            edits++;
        }
    }

    private void readSync(JsonObject saved) {
        owner = Json.text(saved, "owner", "");
        synced = Json.bool(saved, "synced", false);
        pending.clear();
        JsonElement keys = Json.get(saved, "pending");
        if (keys != null && keys.isJsonArray()) {
            for (JsonElement key : keys.getAsJsonArray()) {
                ACCOUNT_KEYS.forEach((part, name) -> {
                    if (key.isJsonPrimitive() && name.equals(key.getAsString())) {
                        pending.add(part);
                    }
                });
            }
        }
    }

    /** The account that is logged in. Changes waiting for another account are dropped, never sent to this one. */
    void bind(String account) {
        synchronized (this) {
            if (account.isEmpty() || account.equals(owner)) {
                return;
            }
            if (owner.isEmpty()) {
                pending.removeIf(part -> !colours.containsKey(part));  // a reset before any login stays here
            } else {
                pending.clear();
                synced = true;  // what is here is of the other account
            }
            owner = account;
        }
        save();
    }

    /** The colours the server has for this account: a pending one stays, every other one takes the server's. */
    void merge(String account, Map<String, Integer> server) {
        boolean different = false;
        synchronized (this) {
            if (!account.equals(owner)) {
                return;
            }
            for (Map.Entry<Part, String> key : ACCOUNT_KEYS.entrySet()) {
                Part part = key.getKey();
                Integer there = server.get(key.getValue()), here = colours.get(part);
                if (pending.contains(part) || Objects.equals(here, there)) {
                    continue;
                }
                if (!synced && there == null) {
                    changedHere(part);  // picked before colours followed the account
                } else if (there == null) {
                    colours.remove(part);
                    different = true;
                } else {
                    colours.put(part, there);
                    different = true;
                }
            }
            synced = true;
        }
        if (different) {
            changed();
        }
        save();
    }

    /** What to send for this account, by account name; a null value is a reset. */
    synchronized Map<String, Integer> pending(String account) {
        Map<String, Integer> send = new LinkedHashMap<>();
        if (account.equals(owner)) {
            pending.forEach(part -> send.put(ACCOUNT_KEYS.get(part), colours.get(part)));
        }
        return send;
    }

    /** The server has these now. One that changed again meanwhile stays pending. */
    void accepted(String account, Map<String, Integer> sent) {
        synchronized (this) {
            if (!account.equals(owner)) {
                return;
            }
            pending.removeIf(part -> sent.containsKey(ACCOUNT_KEYS.get(part))
                    && Objects.equals(sent.get(ACCOUNT_KEYS.get(part)), colours.get(part)));
        }
        save();
    }

    synchronized int edits() { return edits; }

    public synchronized double volumeShare() { return share; }

    /** keep false: shown while the mouse is still down, not saved yet. */
    public void volumeShare(double wanted, boolean keep) {
        synchronized (this) {
            share = clamp(wanted);
        }
        changed();
        if (keep) {
            save();
        }
    }

    /** Whether the price scale reaches rare extreme prices too, which makes the rest of the line flatter. */
    public synchronized boolean wholeSpikes() { return wholeSpikes; }

    public void wholeSpikes(boolean whole) {
        synchronized (this) {
            wholeSpikes = whole;
        }
        changed();
        save();
    }

    public void onChange(Runnable listener) { listeners.add(listener); }
    public void removeListener(Runnable listener) { listeners.remove(listener); }
    private void changed() {
        synchronized (this) {
            version++;
        }
        listeners.forEach(Runnable::run);
    }

    private void save() {
        synchronized (this) {
            if (file == null) {
                return;
            }
            dirty = true;
        }
        worker.execute(this::flush);
    }

    /** Writes now what is not written yet. Written beside the old file first, so a crash cannot leave half a file. */
    public void flush() {
        synchronized (writing) {
            JsonObject root = new JsonObject();
            Path to;
            synchronized (this) {
                if (file == null || !dirty) {
                    return;
                }
                dirty = false;
                to = file;
                colours.forEach((part, rgb) -> root.addProperty(name(part), hex(rgb)));
                JsonObject account = new JsonObject();
                account.addProperty("owner", owner);
                account.addProperty("synced", synced);
                JsonArray waiting = new JsonArray();
                pending.forEach(part -> waiting.add(ACCOUNT_KEYS.get(part)));
                account.add("pending", waiting);
                root.add("sync", account);
                root.addProperty("volumeShare", share);
                root.addProperty("time", name(time));
                root.addProperty("wholeSpikes", wholeSpikes);
                JsonObject shown = new JsonObject(), lengths = new JsonObject();
                for (Kind kind : Kind.values()) {
                    shown.addProperty(name(kind), on.contains(kind));
                }
                periods.forEach((kind, length) -> lengths.addProperty(name(kind), length));
                root.add("indicators", shown);
                root.add("periods", lengths);
            }
            try {
                Files.createDirectories(to.getParent());
                Path temp = to.resolveSibling("chart-style.json.tmp");
                Files.writeString(temp, root.toString(), StandardCharsets.UTF_8);
                Files.move(temp, to, StandardCopyOption.REPLACE_EXISTING);
            } catch (IOException | RuntimeException e) {
                Log.error("The chart colours could not be saved", e);
                synchronized (this) {
                    dirty = true;  // tried again at the next change or when closing
                }
            }
        }
    }
}
