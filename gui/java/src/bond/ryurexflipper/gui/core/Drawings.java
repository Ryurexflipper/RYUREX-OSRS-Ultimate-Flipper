package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.World;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.function.BiConsumer;

/**
 * What the user drew on the charts, per game and item, in drawings.json. Thread-safe. The file is read and written on
 * a thread of its own; get and set only use memory.
 */
public final class Drawings {
    public static final String LINE = "line", LEVEL = "level", BOX = "box";
    public static final int MAX_PER_ITEM = 200;
    static final int MAX_ITEMS = 2000;
    static final long MAX_BYTES = 8L * 1024 * 1024;
    private static final Set<String> KINDS = Set.of(LINE, LEVEL, BOX);

    /** Two corners in time (Unix seconds) and price. A level uses only the first price. color: 0xrrggbb, or null for the usual. */
    public record Drawing(String kind, long t1, double p1, long t2, double p2, Integer color) {
        public Drawing(String kind, long t1, double p1, long t2, double p2) {
            this(kind, t1, p1, t2, p2, null);
        }

        public Drawing withColor(Integer rgb) {
            return new Drawing(kind, t1, p1, t2, p2, rgb);
        }

        boolean valid() {
            return KINDS.contains(kind) && fine(t1) && fine(t2) && fine(p1) && fine(p2);
        }

        private static boolean fine(long time) { return time > 0 && time < 4_102_444_800L; }
        private static boolean fine(double price) { return price > 0 && price < 1e12; }  // false for NaN too
    }

    private static Drawings shared;

    private final Path file;
    private final ScheduledExecutorService worker = Executors.newSingleThreadScheduledExecutor(r -> {
        Thread t = new Thread(r, "drawings");
        t.setDaemon(true);
        return t;
    });
    private final Object writing = new Object();
    /** Least recently changed first. An empty list is an item that was cleared before the file was read. */
    private Map<String, List<Drawing>> items = new LinkedHashMap<>();
    private final List<BiConsumer<World, Integer>> listeners = new CopyOnWriteArrayList<>();
    private final List<Runnable> waiting = new ArrayList<>();
    private boolean ready, dirty, scheduled, readOnly;

    public Drawings(Path folder) {
        file = folder.resolve("drawings.json");
        worker.execute(this::read);
    }

    /** The one for this app's own folder. */
    public static synchronized Drawings open() {
        if (shared == null) {
            shared = new Drawings(AppFiles.config());
            Runtime.getRuntime().addShutdownHook(new Thread(shared::flush));
        }
        return shared;
    }

    /** Runs this once the file has been read: now, or later on another thread. */
    public void whenReady(Runnable action) {
        synchronized (this) {
            if (!ready) {
                waiting.add(action);
                return;
            }
        }
        action.run();
    }

    public synchronized List<Drawing> get(World world, int item) {
        return items.getOrDefault(key(world, item), List.of());
    }

    /** Told after set, on the thread that called it, so boards that show the same item can follow each other. */
    public void onChange(BiConsumer<World, Integer> listener) { listeners.add(listener); }
    public void removeListener(BiConsumer<World, Integer> listener) { listeners.remove(listener); }

    public void set(World world, int item, List<Drawing> drawings) {
        put(world, item, drawings);
        listeners.forEach(listener -> listener.accept(world, item));
    }

    private synchronized void put(World world, int item, List<Drawing> drawings) {
        String key = key(world, item);
        items.remove(key);  // the newest change goes last
        List<Drawing> kept = drawings.stream().filter(Drawing::valid).limit(MAX_PER_ITEM).toList();
        if (!kept.isEmpty() || !ready) {
            items.put(key, kept);
        }
        trim();
        dirty = true;
        if (ready && !scheduled) {
            scheduled = true;
            worker.schedule(this::flush, 500, TimeUnit.MILLISECONDS);
        }
    }

    private void trim() {
        var oldest = items.keySet().iterator();
        while (items.size() > MAX_ITEMS) {
            oldest.next();
            oldest.remove();
        }
    }

    private static String key(World world, int item) {
        return (world == World.HC ? "hc:" : "main:") + item;
    }

    private void read() {
        Map<String, List<Drawing>> found = new LinkedHashMap<>();
        boolean damaged = false, locked = false;
        try {
            if (Files.exists(file)) {
                JsonObject saved = Files.size(file) > MAX_BYTES ? null
                        : Json.object(Json.parse(Files.readString(file, StandardCharsets.UTF_8)));
                JsonObject all = Json.object(Json.get(saved, "items"));
                damaged = all == null;
                if (all != null) {
                    all.entrySet().forEach(e -> found.put(e.getKey(), list(e.getValue())));
                    found.values().removeIf(List::isEmpty);
                }
            }
        } catch (IOException | RuntimeException e) {
            Log.error("The drawings could not be read", e);
            damaged = true;
        }
        if (damaged) {
            String stamp = LocalDateTime.now().format(DateTimeFormatter.ofPattern("yyyyMMdd-HHmmss"));
            try {
                Files.copy(file, file.resolveSibling("drawings.json.damaged-" + stamp), StandardCopyOption.REPLACE_EXISTING);
                Log.info("The drawings file was damaged; it was set aside.");
            } catch (IOException e) {
                Log.error("The damaged drawings file could not be copied, so drawings are not saved", e);
                locked = true;
            }
        }
        List<Runnable> actions;
        synchronized (this) {
            items.forEach((key, drawn) -> {  // drawn while the file was being read
                found.remove(key);
                if (!drawn.isEmpty()) {
                    found.put(key, drawn);
                }
            });
            items = found;
            readOnly = locked;
            ready = true;
            trim();
            actions = List.copyOf(waiting);
            waiting.clear();
        }
        actions.forEach(Runnable::run);
        flush();
    }

    private static List<Drawing> list(JsonElement e) {
        List<Drawing> drawings = new ArrayList<>();
        if (e.isJsonArray()) {
            for (JsonElement one : e.getAsJsonArray()) {
                JsonObject o = Json.object(one);
                Drawing d = new Drawing(Json.text(o, "kind", ""), Json.num(o, "t1"), Json.toDouble(Json.get(o, "p1"), 0),
                        Json.num(o, "t2"), Json.toDouble(Json.get(o, "p2"), 0), ChartStyle.rgb(Json.text(o, "color", "")));
                if (d.valid() && drawings.size() < MAX_PER_ITEM) {
                    drawings.add(d);
                }
            }
        }
        return List.copyOf(drawings);
    }

    /** Writes now what is not written yet. */
    public void flush() {
        synchronized (writing) {
            JsonObject all = new JsonObject();
            synchronized (this) {
                scheduled = false;
                if (!ready || !dirty || readOnly) {
                    return;
                }
                dirty = false;
                items.forEach((key, drawings) -> all.add(key, json(drawings)));
            }
            JsonObject root = new JsonObject();
            root.addProperty("version", 1);
            root.add("items", all);
            try {
                Files.createDirectories(file.getParent());
                Path temp = file.resolveSibling("drawings.json.tmp");
                Files.writeString(temp, root.toString(), StandardCharsets.UTF_8);
                Files.move(temp, file, StandardCopyOption.REPLACE_EXISTING);
            } catch (IOException | RuntimeException e) {
                Log.error("The drawings could not be saved", e);
                synchronized (this) {
                    dirty = true;  // tried again at the next change or when closing
                }
            }
        }
    }

    private static JsonArray json(List<Drawing> drawings) {
        JsonArray array = new JsonArray();
        for (Drawing d : drawings) {
            JsonObject o = new JsonObject();
            o.addProperty("kind", d.kind);
            o.addProperty("t1", d.t1);
            o.addProperty("p1", d.p1);
            o.addProperty("t2", d.t2);
            o.addProperty("p2", d.p2);
            if (d.color != null) {
                o.addProperty("color", ChartStyle.hex(d.color));
            }
            array.add(o);
        }
        return array;
    }
}
