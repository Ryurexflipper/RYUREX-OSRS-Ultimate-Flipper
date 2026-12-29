package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.FlipFile.State;
import bond.ryurexflipper.gui.core.FlipLog.Entry;
import bond.ryurexflipper.gui.core.Model.World;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.function.IntFunction;
import org.sqlite.SQLiteConfig;

/**
 * Reads the Python app's and the plugin's flips and works out which are new. A trade is written down as
 * "item_id|time|qty|buy|sell|world|name". In Entry.trades and the deleted list one line is one trade; lines after the
 * first are the same trade as another source wrote it (another time or price).
 */
final class FlipImport {
    private static final int TWIN_SECONDS = 900, PARTIAL_FILL_SECONDS = 1800;

    private FlipImport() {}

    record Trade(int itemId, long time, long qty, long buy, long sell, World world, String name) {
        static Trade of(Entry e) {
            return new Trade(e.itemId(), e.time(), e.qty(), e.buy(), e.sell(), e.world(), e.name());
        }

        /** Null when the line is not a trade. */
        static Trade parse(String line) {
            String[] p = line.split("\\|", 7);
            try {
                return p.length < 7 ? null : new Trade(Integer.parseInt(p[0]), Long.parseLong(p[1]), Long.parseLong(p[2]),
                        Long.parseLong(p[3]), Long.parseLong(p[4]), World.valueOf(p[5]), p[6]);
            } catch (IllegalArgumentException e) {
                return null;
            }
        }

        String line() {
            return itemId + "|" + time + "|" + qty + "|" + buy + "|" + sell + "|" + world + "|" + name;
        }

        /** Without an item id only the name tells two items apart. */
        String item() {
            return itemId > 0 ? Integer.toString(itemId) : name.toLowerCase(Locale.ROOT);
        }

        String key() {
            return item() + "|" + time + "|" + qty + "|" + buy + "|" + sell + "|" + world;
        }

        boolean twin(Trade other) {
            boolean sameItem = itemId > 0 && other.itemId > 0 ? itemId == other.itemId : name.equalsIgnoreCase(other.name);
            return sameItem && sell > 0 && other.sell > 0 && world == other.world && qty == other.qty
                    && Math.abs(time - other.time) <= TWIN_SECONDS;
        }
    }

    /** A usable trade of a source. */
    record Found(Trade trade, long profitUnit, String notes) {}

    record Source(List<Found> trades, String note) {}

    record Merged(State state, boolean changed, int added, int known) {}

    // ---- the Python app

    static Source python(Path database, long latest) throws IOException {
        if (!Files.isRegularFile(database)) {
            throw new IOException("The Python app's database was not found.");
        }
        List<Found> found = new ArrayList<>();
        int recipes = 0, unusable = 0;
        SQLiteConfig config = new SQLiteConfig();
        config.setReadOnly(true);
        config.setBusyTimeout(2000);
        // One short query into memory, so the running Python app is hardly kept waiting.
        try (Connection db = config.createConnection("jdbc:sqlite:" + database.toAbsolutePath());
                Statement query = db.createStatement();
                ResultSet r = query.executeQuery("SELECT * FROM flips ORDER BY id")) {
            Set<String> columns = new HashSet<>();
            for (int i = 1; i <= r.getMetaData().getColumnCount(); i++) {
                columns.add(r.getMetaData().getColumnName(i).toLowerCase(Locale.ROOT));
            }
            while (r.next()) {
                if ("recipe".equals(text(r, columns, "timeframe"))) {
                    recipes++;
                    continue;
                }
                long item = number(r, columns, "item_id"), buy = number(r, columns, "buy"),
                        sell = number(r, columns, "sell"), qty = number(r, columns, "qty"), time = number(r, columns, "ts");
                String name = FlipLog.cleanName(text(r, columns, "name"));
                item = item > 0 && item <= Integer.MAX_VALUE ? item : 0;
                if (name.isEmpty() && item > 0) {
                    name = "Item " + item;
                }
                sell = Math.max(0, sell);
                if (name.isEmpty() || !FlipLog.amount(buy) || !FlipLog.amount(qty) || (sell > 0 && !FlipLog.amount(sell))
                        || time <= 0 || time > latest) {
                    unusable++;
                    continue;
                }
                // The status is not looked at: every flip made by hand there is "open", also a sold one.
                String notes = text(r, columns, "notes");
                World world = notes.contains("(HCW)") ? World.HC : World.MAIN;
                if (world == World.HC) {
                    notes = notes.replace("(HCW)", " ").replaceAll(" {2,}", " ");
                }
                long profit = 0;
                if (sell > 0) {
                    Long stored = stored(r, columns, "profit_unit");
                    profit = stored != null && Math.abs(stored) <= Integer.MAX_VALUE ? stored
                            : FlipLog.profitUnit(name, buy, sell);
                }
                found.add(new Found(new Trade((int) item, time, qty, buy, sell, world, name), profit,
                        FlipLog.cleanNotes(notes)));
            }
        } catch (SQLException e) {
            Log.error("The Python app's flips could not be read", e);
            throw new IOException("The flips in the Python app's database could not be read.", e);
        }
        List<String> note = new ArrayList<>();
        if (recipes > 0) {
            note.add(recipes == 1 ? "1 recipe flip was left out." : recipes + " recipe flips were left out.");
        }
        unusableNote(note, unusable);
        return new Source(found, String.join(" ", note));
    }

    private static void unusableNote(List<String> note, int unusable) {
        if (unusable > 0) {
            note.add((unusable == 1 ? "1 row" : unusable + " rows")
                    + " without a usable name, price, quantity or time left out.");
        }
    }

    private static String text(ResultSet r, Set<String> columns, String column) throws SQLException {
        String s = columns.contains(column) ? r.getString(column) : null;
        return s == null ? "" : s;
    }

    /** Null when empty or not there. */
    private static Long stored(ResultSet r, Set<String> columns, String column) throws SQLException {
        Object value = columns.contains(column) ? r.getObject(column) : null;
        return value instanceof Number n ? (Long) n.longValue() : null;
    }

    private static long number(ResultSet r, Set<String> columns, String column) throws SQLException {
        Long n = stored(r, columns, column);
        return n == null ? 0 : n;
    }

    // ---- the plugin

    static Source plugin(Path folder, IntFunction<String> names, long latest) throws IOException {
        List<Path> files = new ArrayList<>();
        if (Files.isDirectory(folder)) {
            try (DirectoryStream<Path> all = Files.newDirectoryStream(folder, "flips-*.json")) {
                all.forEach(files::add);
            } catch (IOException | java.nio.file.DirectoryIteratorException e) {
                throw new IOException("The plugin's folder could not be read.", e);
            }
            files.removeIf(f -> Set.of("flips-accounts.json", "flips-dev.json").contains(f.getFileName().toString()));
            files.sort(null);
            Path single = folder.resolve("flips.json");
            if (Files.exists(single)) {
                files.add(single);
            }
        }
        if (files.isEmpty()) {
            throw new IOException("The Ryurex plugin has no flip log on this PC yet.");
        }
        List<Found> found = new ArrayList<>();
        int unusable = 0;
        for (Path file : files) {
            String problem = "The plugin's log " + file.getFileName() + " could not be read, so nothing was imported.";
            JsonElement data;
            try {
                data = Json.parse(Files.readString(file, StandardCharsets.UTF_8));
            } catch (IOException e) {
                throw new IOException(problem, e);
            }
            if (data == null || data.isJsonNull()) {
                throw new IOException(problem);
            }
            if (!data.isJsonArray()) {
                continue;
            }
            for (JsonElement e : data.getAsJsonArray()) {
                JsonObject o = Json.object(e);
                if (o == null || !Json.truthy(o.get("account"))) {
                    continue;  // the developer simulator writes flips with no account: not real trades
                }
                long item = Json.num(o, "itemId"), qty = Json.num(o, "qty"), buy = Json.num(o, "buy"),
                        sell = Json.num(o, "sell"), time = Json.num(o, "ts");
                if (item <= 0 || item > Integer.MAX_VALUE || !FlipLog.amount(qty) || !FlipLog.amount(buy)
                        || !FlipLog.amount(sell) || time <= 0 || time > latest) {
                    unusable++;
                    continue;
                }
                String name = FlipLog.cleanName(names.apply((int) item));
                if (name.isEmpty()) {
                    name = "Item " + item;
                }
                World world = Json.text(o, "account", "").endsWith("__hc") ? World.HC : World.MAIN;
                found.add(new Found(new Trade((int) item, time, qty, buy, sell, world, name),
                        FlipLog.profitUnit(name, buy, sell), ""));
            }
        }
        List<String> note = new ArrayList<>();
        unusableNote(note, unusable);
        return new Source(found, String.join(" ", note));
    }

    // ---- what is new

    /** A trade that is in the log or was deleted from it. Its line can get the same trade's other spelling added. */
    private static final class Known {
        final Trade trade;
        final int flip;  // index in the flips, or -1: deleted
        String line;
        boolean paired, changed;

        Known(Trade trade, int flip, String line) {
            this.trade = trade;
            this.flip = flip;
            this.line = line;
        }
    }

    static Merged merge(State state, List<Found> source, String sourceName) {
        List<Known> known = new ArrayList<>();
        Map<String, Known> byKey = new HashMap<>();
        for (int i = 0; i < state.flips().size(); i++) {
            Entry e = state.flips().get(i);
            if (e.trades().isEmpty()) {  // made by hand: it has no line until an import meets it
                Known k = new Known(Trade.of(e), i, null);
                known.add(k);
                byKey.putIfAbsent(k.trade.key(), k);
            }
            for (String line : e.trades()) {
                index(line, i, known, byKey);
            }
        }
        for (String line : state.deleted()) {
            index(line, -1, known, byKey);
        }

        Map<String, Found> unique = new LinkedHashMap<>();
        source.forEach(f -> unique.putIfAbsent(f.trade.key(), f));
        // Equal trades first, so that a near one cannot take the partner of an equal one.
        List<Found> rest = new ArrayList<>();
        int same = 0;
        for (Found f : unique.values()) {
            Known k = byKey.get(f.trade.key());
            if (k == null) {
                rest.add(f);
                continue;
            }
            same++;
            k.paired = true;
            if (k.line == null) {
                k.line = f.trade.line();
                k.changed = true;
            }
        }
        List<Found> fresh = new ArrayList<>();
        for (Found f : rest) {
            Known best = null;
            for (Known k : known) {
                if (!k.paired && k.trade.twin(f.trade) && (best == null
                        || Math.abs(k.trade.time - f.trade.time) < Math.abs(best.trade.time - f.trade.time))) {
                    best = k;
                }
            }
            if (best == null) {
                fresh.add(f);
                continue;
            }
            same++;
            best.paired = true;
            best.line = (best.line == null ? best.trade.line() : best.line) + "\n" + f.trade.line();
            best.changed = true;
        }

        boolean changed = !fresh.isEmpty();
        List<Entry> flips = new ArrayList<>(state.flips());
        List<String> deleted = new ArrayList<>(state.deleted());
        Map<Integer, List<Known>> touched = new HashMap<>();
        for (Known k : known) {
            if (!k.changed) {
                continue;
            }
            changed = true;
            if (k.flip >= 0) {
                touched.computeIfAbsent(k.flip, i -> new ArrayList<>()).add(k);
            } else {  // a deleted line that got another spelling added: the old one is where it starts
                deleted.replaceAll(old -> k.line.startsWith(old + "\n") ? k.line : old);
            }
        }
        touched.forEach((i, lines) -> {
            Entry e = flips.get(i);
            List<String> trades = new ArrayList<>(e.trades());
            for (Known k : lines) {
                int at = -1;
                for (int n = 0; n < trades.size(); n++) {
                    if (k.line.equals(trades.get(n)) || k.line.startsWith(trades.get(n) + "\n")) {
                        at = n;
                    }
                }
                if (at < 0) {
                    trades.add(k.line);
                } else {
                    trades.set(at, k.line);
                }
            }
            flips.set(i, new Entry(e.id(), e.world(), e.itemId(), e.name(), e.buy(), e.sell(), e.qty(), e.profitUnit(),
                    e.time(), e.notes(), e.source(), List.copyOf(trades)));
        });

        long nextId = state.nextId();
        List<Entry> added = group(fresh, sourceName);
        for (Entry e : added) {
            flips.add(new Entry(nextId++, e.world(), e.itemId(), e.name(), e.buy(), e.sell(), e.qty(), e.profitUnit(),
                    e.time(), e.notes(), e.source(), e.trades()));
        }
        return new Merged(new State(List.copyOf(flips), new LinkedHashSet<>(deleted), nextId), changed, added.size(), same);
    }

    private static void index(String line, int flip, List<Known> known, Map<String, Known> byKey) {
        Known k = null;
        for (String part : line.split("\n")) {
            Trade trade = Trade.parse(part);
            if (trade == null) {
                continue;
            }
            if (k == null) {
                k = new Known(trade, flip, line);
                known.add(k);
            }
            byKey.putIfAbsent(trade.key(), k);
        }
    }

    /** Partial fills of one offer become one flip, as in flip_grouping.py. Ids are not set; oldest first. */
    private static List<Entry> group(List<Found> fresh, String source) {
        List<Found> sorted = new ArrayList<>(fresh);
        sorted.sort(Comparator.comparingLong(f -> f.trade.time));
        List<List<Found>> groups = new ArrayList<>();
        Map<List<Object>, List<Found>> open = new HashMap<>();
        for (Found f : sorted) {
            Trade t = f.trade;
            List<Object> key = List.of(t.item(), t.world, t.buy, t.sell, f.notes, f.profitUnit);
            List<Found> group = open.get(key);
            if (group == null || t.time - group.get(group.size() - 1).trade.time > PARTIAL_FILL_SECONDS
                    || !FlipLog.amount(group.stream().mapToLong(g -> g.trade.qty).sum() + t.qty)) {
                group = new ArrayList<>();
                open.put(key, group);
                groups.add(group);
            }
            group.add(f);
        }
        groups.sort(Comparator.comparingLong(g -> g.get(g.size() - 1).trade.time));
        List<Entry> entries = new ArrayList<>();
        for (List<Found> group : groups) {
            Found last = group.get(group.size() - 1);
            Trade t = last.trade;
            entries.add(new Entry(0, t.world, t.itemId, t.name, t.buy, t.sell, group.stream().mapToLong(g -> g.trade.qty).sum(),
                    last.profitUnit, t.time, last.notes, source, group.stream().map(g -> g.trade.line()).toList()));
        }
        return entries;
    }
}
