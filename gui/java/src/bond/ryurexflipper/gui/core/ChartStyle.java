package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Indicators.Kind;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.EnumMap;
import java.util.EnumSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * How the charts look: the chosen colours, the part of the height the volume takes, the chart time chosen last and
 * the indicators that are on, in chart-style.json. No colour means the colour of the theme. Anything missing or damaged is a default. All charts share one. Until open is called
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

    private final Map<Part, Integer> colours = new EnumMap<>(Part.class);
    private final List<Runnable> listeners = new CopyOnWriteArrayList<>();
    private final Object writing = new Object();
    private final ExecutorService worker = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "chart-style");
        t.setDaemon(true);
        return t;
    });
    private final Set<Kind> on = EnumSet.of(Kind.AVERAGE, Kind.LIVE);
    private final Map<Kind, Integer> periods = new EnumMap<>(Kind.class);
    private ChartTime time = ChartTime.H1;
    private double share = USUAL_SHARE;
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
                if (rgb != null) {
                    colours.put(part, rgb);
                }
            }
            String chosen = Json.text(saved, "time", "");
            time = ChartTime.H1;
            for (ChartTime one : ChartTime.values()) {
                if (name(one).equals(chosen)) {
                    time = one;
                }
            }
            share = clamp(Json.toDouble(Json.get(saved, "volumeShare"), USUAL_SHARE));
            usualIndicators();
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

    /** Only the average and the live price line, with the usual periods. */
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
            if (rgb == null) {
                colours.remove(part);
            } else {
                colours.put(part, rgb & 0xffffff);
            }
        }
        changed();
        save();
    }

    /** Back to the theme's colours. The size of the volume stays. */
    public void resetColours() {
        synchronized (this) {
            colours.clear();
        }
        changed();
        save();
    }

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
                root.addProperty("volumeShare", share);
                root.addProperty("time", name(time));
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
