package bond.ryurexflipper.gui.core;

import com.google.gson.GsonBuilder;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

/**
 * What the owner set up by hand, in columns.json: the column widths per table and the dividers, all as shares,
 * and the columns chosen to be hidden. Anything missing or damaged means automatic. Thread-safe.
 */
public final class ViewSizes {
    private final Path file;  // null: nothing is read or saved
    private final Map<String, Map<String, Double>> tables = new TreeMap<>();
    private final Map<String, Double> dividers = new TreeMap<>();
    private final Map<String, Set<String>> hidden = new TreeMap<>();  // no entry: nothing chosen yet
    private final ScheduledExecutorService writer = Executors.newSingleThreadScheduledExecutor(r -> {
        Thread t = new Thread(r, "sizes-writer");
        t.setDaemon(true);
        return t;
    });
    private final Object writing = new Object();
    private boolean dirty, scheduled;

    /** Keeps the sizes for this run only. */
    public ViewSizes() {
        file = null;
    }

    public ViewSizes(Path folder) {
        file = folder.resolve("columns.json");
        read();
    }

    private void read() {
        JsonObject saved = null;
        try {
            if (Files.exists(file)) {
                saved = Json.object(Json.parse(Files.readString(file, StandardCharsets.UTF_8)));
            }
        } catch (IOException e) {
            Log.error("The column widths could not be read", e);
        }
        JsonObject columns = Json.object(Json.get(saved, "tables"));
        if (columns != null) {
            for (String table : columns.keySet()) {
                JsonObject one = Json.object(columns.get(table));
                Map<String, Double> shares = new LinkedHashMap<>();
                if (one != null) {
                    for (String title : one.keySet()) {
                        double share = Json.toDouble(one.get(title), 0);
                        if (share > 0 && share <= 1) {
                            shares.put(title, share);
                        }
                    }
                }
                if (!shares.isEmpty()) {
                    tables.put(table, shares);
                }
            }
        }
        JsonObject splits = Json.object(Json.get(saved, "dividers"));
        if (splits != null) {
            for (String name : splits.keySet()) {
                double share = Json.toDouble(splits.get(name), -1);
                if (share >= 0 && share <= 1) {  // 0: the upper part is covered; 1: the chart is at the side
                    dividers.put(name, share);
                }
            }
        }
        JsonObject hides = Json.object(Json.get(saved, "hidden"));
        if (hides != null) {
            for (String table : hides.keySet()) {
                if (hides.get(table).isJsonArray()) {
                    JsonArray list = hides.get(table).getAsJsonArray();
                    Set<String> titles = new LinkedHashSet<>();
                    for (JsonElement title : list) {
                        if (title.isJsonPrimitive() && title.getAsJsonPrimitive().isString()) {
                            titles.add(title.getAsString());
                        }
                    }
                    if (!titles.isEmpty() || list.isEmpty()) {  // nothing but damage is no choice
                        hidden.put(table, titles);
                    }
                }
            }
        }
    }

    /** The titles of the columns chosen to be hidden; null when nothing was chosen, empty when nothing is hidden. */
    public synchronized Set<String> hidden(String table) {
        Set<String> titles = hidden.get(table);
        return titles == null ? null : new LinkedHashSet<>(titles);
    }

    public synchronized void setHidden(String table, Set<String> titles) {
        hidden.put(table, new LinkedHashSet<>(titles));
        saveSoon();
    }

    /** The shares per column title; empty when the widths are automatic. */
    public synchronized Map<String, Double> columns(String table) {
        return new LinkedHashMap<>(tables.getOrDefault(table, Map.of()));
    }

    /** An empty map goes back to automatic widths. */
    public synchronized void setColumns(String table, Map<String, Double> shares) {
        if (shares.isEmpty()) {
            tables.remove(table);
        } else {
            tables.put(table, new LinkedHashMap<>(shares));
        }
        saveSoon();
    }

    /** Null when the divider is where it started. */
    public synchronized Double divider(String name) {
        return dividers.get(name);
    }

    public synchronized void setDivider(String name, Double share) {
        if (share == null) {
            dividers.remove(name);
        } else {
            dividers.put(name, share);
        }
        saveSoon();
    }

    private void saveSoon() {
        if (file != null) {
            dirty = true;
            if (!scheduled) {
                scheduled = true;
                writer.schedule(this::flush, 400, TimeUnit.MILLISECONDS);
            }
        }
    }

    /** Blocking: writes what has not been written yet. Beside the old file first, so a crash cannot leave half a file. */
    public void flush() {
        synchronized (writing) {
            String text;
            synchronized (this) {
                scheduled = false;
                if (!dirty) {
                    return;
                }
                dirty = false;
                text = new GsonBuilder().setPrettyPrinting().disableHtmlEscaping().create()
                        .toJson(Map.of("tables", tables, "dividers", dividers, "hidden", hidden));
            }
            try {
                Files.createDirectories(file.getParent());
                Path fresh = file.resolveSibling("columns.json.new");
                Files.writeString(fresh, text, StandardCharsets.UTF_8);
                Files.move(fresh, file, StandardCopyOption.REPLACE_EXISTING);
            } catch (IOException e) {
                Log.error("The column widths could not be saved", e);
                synchronized (this) {
                    dirty = true;  // tried again at the next change or flush
                }
            }
        }
    }
}
