package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.FlipLog.Entry;
import bond.ryurexflipper.gui.core.Model.World;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.google.gson.stream.JsonReader;
import com.google.gson.stream.JsonToken;
import java.io.IOException;
import java.io.StringReader;
import java.math.BigDecimal;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.StandardCharsets;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/** flips.json: reading it, setting a damaged one aside, and replacing it safely. Not thread-safe: FlipLog locks. */
final class FlipFile {
    private static final int VERSION = 1;

    /** Everything in the file. Never changed in place. deleted: the trades of removed flips, as in Entry.trades. */
    record State(List<Entry> flips, Set<String> deleted, long nextId) {}

    private final Path file, backup;
    private String warning = "";
    private boolean readOnly;  // the file could not be read or set aside: never overwrite it then
    private boolean keep;      // the file on disk is good, so it becomes the backup at the next save

    FlipFile(Path folder) {
        file = folder.resolve("flips.json");
        backup = folder.resolve("flips.json.bak");
    }

    String warning() {
        return warning;
    }

    void checkWritable() throws IOException {
        if (readOnly) {
            throw new IOException("The flip log file could not be read, so nothing is changed. Restart the app and try again.");
        }
    }

    State read() {
        List<Entry> flips = new ArrayList<>();
        Set<String> deleted = new LinkedHashSet<>();
        State empty = new State(List.of(), Set.of(), 1);
        if (Files.notExists(file)) {
            return empty;
        }
        byte[] bytes;
        try {
            bytes = Files.readAllBytes(file);
        } catch (IOException e) {
            Log.error("The flip log could not be read", e);
            readOnly = true;
            warning = "The flip log file could not be read, so changes are not possible until the app is restarted.";
            return empty;
        }
        boolean damaged = false;
        String text;
        try {
            text = StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(bytes)).toString();
        } catch (CharacterCodingException e) {
            text = new String(bytes, StandardCharsets.UTF_8);
            damaged = true;
        }
        long nextId = 1, version = 0;
        boolean hasFlips = false, hasDeleted = false;
        Set<Long> ids = new HashSet<>();
        List<Entry> doubles = new ArrayList<>();
        // Read piece by piece, so that the flips before a broken place are still found.
        try (JsonReader in = new JsonReader(new StringReader(text))) {
            in.beginObject();
            while (in.hasNext()) {
                switch (in.nextName()) {
                    case "version" -> version = whole(JsonParser.parseReader(in));
                    case "nextId" -> nextId = Math.max(nextId, whole(JsonParser.parseReader(in)));
                    case "deleted" -> {
                        in.beginArray();
                        while (in.hasNext()) {
                            JsonElement e = JsonParser.parseReader(in);
                            if (e.isJsonPrimitive() && e.getAsJsonPrimitive().isString()) {
                                deleted.add(e.getAsString());
                            } else {
                                damaged = true;
                            }
                        }
                        in.endArray();
                        hasDeleted = true;
                    }
                    case "flips" -> {
                        in.beginArray();
                        while (in.hasNext()) {
                            Entry entry = entry(JsonParser.parseReader(in));
                            if (entry == null) {
                                damaged = true;
                            } else if (ids.add(entry.id())) {
                                flips.add(entry);
                            } else {
                                doubles.add(entry);
                            }
                        }
                        in.endArray();
                        hasFlips = true;
                    }
                    default -> in.skipValue();
                }
            }
            in.endObject();
            damaged |= in.peek() != JsonToken.END_DOCUMENT;
        } catch (IOException | RuntimeException | StackOverflowError e) {
            damaged = true;
        }
        boolean newer = version > VERSION;
        damaged |= !hasFlips || !hasDeleted || version < 1 || !doubles.isEmpty();
        for (Entry e : flips) {
            nextId = Math.max(nextId, e.id() + 1);
        }
        for (Entry e : doubles) {
            flips.add(new Entry(nextId++, e.world(), e.itemId(), e.name(), e.buy(), e.sell(), e.qty(), e.profitUnit(),
                    e.time(), e.notes(), e.source(), e.trades()));
        }
        if (damaged || newer) {
            setAside(newer);
        } else {
            keep = true;
        }
        return new State(List.copyOf(flips), deleted, nextId);
    }

    private void setAside(boolean newer) {
        String what = newer ? "was written by a newer version of the app" : "was damaged";
        String name = "flips.json.damaged-" + LocalDateTime.now().format(DateTimeFormatter.ofPattern("yyyyMMdd-HHmmss"));
        try {
            Path copy = file.resolveSibling(name);
            for (int n = 2; ; n++) {
                try {
                    Files.copy(file, copy);
                    break;
                } catch (FileAlreadyExistsException e) {
                    copy = file.resolveSibling(name + "-" + n);
                }
            }
            warning = "The flip log " + what + "; a copy was set aside as " + copy.getFileName() + ".";
        } catch (IOException e) {
            Log.error("The flip log could not be copied aside", e);
            readOnly = true;
            warning = "The flip log " + what + " and could not be copied aside, so changes are not possible.";
        }
        Log.info(warning);
    }

    /** A whole number; anything else throws. */
    private static long whole(JsonElement e) {
        if (!e.isJsonPrimitive() || !e.getAsJsonPrimitive().isNumber()) {
            throw new IllegalArgumentException("not a number");
        }
        return new BigDecimal(e.getAsString()).longValueExact();
    }

    private static String string(JsonObject o, String key) {
        JsonElement e = o.get(key);
        if (e == null || !e.isJsonPrimitive() || !e.getAsJsonPrimitive().isString()) {
            throw new IllegalArgumentException("not a text: " + key);
        }
        return e.getAsString();
    }

    /** Null when it cannot be used. */
    private static Entry entry(JsonElement element) {
        try {
            JsonObject o = element.getAsJsonObject();
            long id = whole(o.get("id")), item = whole(o.get("itemId")), buy = whole(o.get("buy")),
                    sell = whole(o.get("sell")), qty = whole(o.get("qty")), profit = whole(o.get("profitUnit")),
                    time = whole(o.get("time"));
            String name = string(o, "name");
            if (id <= 0 || id > Long.MAX_VALUE / 2 || item < 0 || item > Integer.MAX_VALUE || name.isBlank()
                    || !FlipLog.amount(buy) || !FlipLog.amount(qty) || (sell != 0 && !FlipLog.amount(sell))
                    || Math.abs(profit) > Integer.MAX_VALUE || time <= 0) {
                return null;
            }
            List<String> trades = new ArrayList<>();
            for (JsonElement t : o.getAsJsonArray("trades")) {
                trades.add(t.getAsString());
            }
            return new Entry(id, World.valueOf(string(o, "world")), (int) item, name, buy, sell, qty, profit, time,
                    string(o, "notes"), string(o, "source"), List.copyOf(trades));
        } catch (RuntimeException e) {
            return null;
        }
    }

    private static String json(State state) {
        JsonObject root = new JsonObject();
        root.addProperty("version", VERSION);
        root.addProperty("nextId", state.nextId);
        // Before the flips: a file that was cut off then still knows what was deleted.
        JsonArray deleted = new JsonArray();
        state.deleted.forEach(deleted::add);
        root.add("deleted", deleted);
        JsonArray flips = new JsonArray();
        for (Entry e : state.flips) {
            JsonObject o = new JsonObject();
            o.addProperty("id", e.id());
            o.addProperty("world", e.world().name());
            o.addProperty("itemId", e.itemId());
            o.addProperty("name", e.name());
            o.addProperty("buy", e.buy());
            o.addProperty("sell", e.sell());
            o.addProperty("qty", e.qty());
            o.addProperty("profitUnit", e.profitUnit());
            o.addProperty("time", e.time());
            o.addProperty("notes", e.notes());
            o.addProperty("source", e.source());
            JsonArray trades = new JsonArray();
            e.trades().forEach(trades::add);
            o.add("trades", trades);
            flips.add(o);
        }
        root.add("flips", flips);
        return new GsonBuilder().setPrettyPrinting().disableHtmlEscaping().create().toJson(root);
    }

    /** Writes beside the file and moves over it, so there is always a whole file. */
    void write(State state) throws IOException {
        checkWritable();
        Path folder = file.getParent();
        Files.createDirectories(folder);
        Path temp = Files.createTempFile(folder, "flips", ".tmp");
        Path copy = null;
        try {
            try (FileChannel out = FileChannel.open(temp, StandardOpenOption.WRITE)) {
                ByteBuffer data = ByteBuffer.wrap(json(state).getBytes(StandardCharsets.UTF_8));
                while (data.hasRemaining()) {
                    out.write(data);
                }
                out.force(true);
            }
            if (keep && Files.exists(file)) {
                copy = Files.createTempFile(folder, "flips", ".tmp");
                Files.copy(file, copy, StandardCopyOption.REPLACE_EXISTING);
                move(copy, backup);
            }
            move(temp, file);
            keep = true;
        } finally {
            Files.deleteIfExists(temp);
            if (copy != null) {
                Files.deleteIfExists(copy);
            }
        }
    }

    private static void move(Path from, Path to) throws IOException {
        for (int attempt = 1; ; attempt++) {
            try {
                try {
                    Files.move(from, to, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
                } catch (AtomicMoveNotSupportedException e) {
                    Files.move(from, to, StandardCopyOption.REPLACE_EXISTING);
                }
                return;
            } catch (IOException e) {  // a virus scanner can hold the file for a moment
                if (attempt == 5) {
                    throw new IOException("The flip log could not be saved.", e);
                }
                try {
                    Thread.sleep(100L * attempt);
                } catch (InterruptedException stop) {
                    Thread.currentThread().interrupt();
                    throw new IOException("The flip log could not be saved.", e);
                }
            }
        }
    }
}
