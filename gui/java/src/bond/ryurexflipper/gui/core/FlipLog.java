package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.FlipFile.State;
import bond.ryurexflipper.gui.core.Model.World;
import java.io.IOException;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.function.IntFunction;

/**
 * The flips the user keeps on this PC, in data/flips.json. Nothing of it is sent anywhere. Thread-safe. Every change is
 * written before the method returns; when that fails nothing has changed. Blocking: not on the Swing thread.
 */
public final class FlipLog {
    public static final String MANUAL = "manual", PYTHON = "python", PLUGIN = "plugin";
    public static final int MAX_NOTE = 300;

    /**
     * One flip. sell 0: not sold yet. profitUnit is after tax and 0 while open. time: Unix seconds, of the sale or, while
     * open, of the purchase. trades: the signatures of the imported trades in it, so that they are not imported again.
     */
    public record Entry(long id, World world, int itemId, String name, long buy, long sell, long qty, long profitUnit,
                        long time, String notes, String source, List<String> trades) {
        public boolean open() { return sell <= 0; }
        public long profit() { return profitUnit * qty; }
        public double roi() { return buy <= 0 || open() ? 0 : profitUnit * 100.0 / buy; }

        /** For the figures and the charts of the Tracking tab. */
        public Tracking.Flip flip() {
            return new Tracking.Flip(id, itemId, name, buy, sell, qty, profitUnit, profit(), roi(), time, open());
        }
    }

    /** What the user filled in. itemId 0 when unknown, sell 0 when not sold yet. */
    public record Input(int itemId, String name, long buy, long sell, long qty, long time, String notes) {
        /** "" when it can be saved, else one sentence for the user. */
        public String problem() {
            if (name == null || cleanName(name).isEmpty()) {
                return "Enter the item name.";
            }
            if (buy <= 0) {
                return "The buy price must be more than 0.";
            }
            if (qty <= 0) {
                return "The quantity must be more than 0.";
            }
            if (sell < 0) {
                return "The sell price cannot be below 0.";
            }
            if (buy > Integer.MAX_VALUE || sell > Integer.MAX_VALUE) {
                return "A price cannot be more than 2,147,483,647.";
            }
            if (qty > Integer.MAX_VALUE) {
                return "The quantity cannot be more than 2,147,483,647.";
            }
            if (time <= 0) {
                return "Enter the date and time.";
            }
            if (time > latest()) {
                return "The date cannot be in the future.";
            }
            if (notes != null && notes.strip().length() > MAX_NOTE) {
                return "The note can be at most " + MAX_NOTE + " characters.";
            }
            return "";
        }
    }

    /** added: new flips. known: trades that were in the log already or were deleted from it. note: "" or what was left out. */
    public record Imported(int added, int known, String note) {}

    private final FlipFile file;
    private State state;

    /** The file is flips.json in this folder. A damaged file is set aside, never overwritten. */
    public FlipLog(Path folder) {
        file = new FlipFile(folder);
        state = file.read();
    }

    public static FlipLog open() { return new FlipLog(AppFiles.root().resolve("data")); }

    /** "" or one sentence, for example that a damaged file was set aside. */
    public synchronized String startupWarning() { return file.warning(); }

    /** Newest first. */
    public synchronized List<Entry> entries(World world) {
        return state.flips().stream().filter(e -> e.world() == world)
                .sorted(Comparator.comparingLong(Entry::time).thenComparingLong(Entry::id).reversed()).toList();
    }

    /** Profit of one unit after tax; 0 while sell is 0. */
    public static long profitUnit(String name, long buy, long sell) {
        return sell <= 0 ? 0 : sell - buy - GeTax.resaleCost(sell, name);
    }

    public synchronized Entry add(World world, Input input) throws IOException {
        check(input);
        String name = cleanName(input.name());
        Entry entry = new Entry(state.nextId(), world, Math.max(0, input.itemId()), name, input.buy(), input.sell(),
                input.qty(), profitUnit(name, input.buy(), input.sell()), input.time(), cleanNotes(input.notes()), MANUAL,
                List.of());
        List<Entry> flips = new ArrayList<>(state.flips());
        flips.add(entry);
        save(new State(List.copyOf(flips), state.deleted(), state.nextId() + 1));
        return entry;
    }

    /** Null when the flip is gone. The profit is only worked out again when the item, buy or sell price changed. */
    public synchronized Entry edit(long id, Input input) throws IOException {
        check(input);
        List<Entry> flips = new ArrayList<>(state.flips());
        for (int i = 0; i < flips.size(); i++) {
            Entry old = flips.get(i);
            if (old.id() != id) {
                continue;
            }
            String name = cleanName(input.name());
            boolean same = name.equals(old.name()) && input.buy() == old.buy() && input.sell() == old.sell();
            Entry entry = new Entry(id, old.world(), Math.max(0, input.itemId()), name, input.buy(), input.sell(),
                    input.qty(), same ? old.profitUnit() : profitUnit(name, input.buy(), input.sell()), input.time(),
                    cleanNotes(input.notes()), old.source(), old.trades());
            flips.set(i, entry);
            save(new State(List.copyOf(flips), state.deleted(), state.nextId()));
            return entry;
        }
        return null;
    }

    /** The removed flips, for restore. Their trades are remembered and not imported again. */
    public synchronized List<Entry> remove(Collection<Long> ids) throws IOException {
        file.checkWritable();
        Set<Long> wanted = new HashSet<>(ids);
        List<Entry> kept = new ArrayList<>(), removed = new ArrayList<>();
        Set<String> deleted = new LinkedHashSet<>(state.deleted());
        for (Entry e : state.flips()) {
            if (wanted.contains(e.id())) {
                removed.add(e);
                deleted.addAll(e.trades());
            } else {
                kept.add(e);
            }
        }
        if (!removed.isEmpty()) {
            save(new State(List.copyOf(kept), deleted, state.nextId()));
        }
        return List.copyOf(removed);
    }

    /** Puts removed flips back as they were. */
    public synchronized void restore(List<Entry> removed) throws IOException {
        file.checkWritable();
        Set<Long> ids = new HashSet<>();
        state.flips().forEach(e -> ids.add(e.id()));
        List<Entry> flips = new ArrayList<>(state.flips());
        Set<String> deleted = new LinkedHashSet<>(state.deleted());
        long nextId = state.nextId();
        for (Entry e : removed) {
            if (ids.add(e.id())) {
                flips.add(e);
                // an import may have added another spelling to the deleted line since
                for (String line : e.trades()) {
                    deleted.removeIf(d -> d.equals(line) || d.startsWith(line + "\n"));
                }
                nextId = Math.max(nextId, e.id() + 1);
            }
        }
        if (flips.size() > state.flips().size()) {
            save(new State(List.copyOf(flips), deleted, nextId));
        }
    }

    /** The finished and open flips of the Python app's flip log. Reads only. */
    public Imported importPython(Path database) throws IOException {
        return take(FlipImport.python(database, latest()), PYTHON);
    }

    /** The finished flips in the RuneLite plugin's own log on this PC. Reads only. names: item name by id, null when unknown. */
    public Imported importPlugin(Path folder, IntFunction<String> names) throws IOException {
        return take(FlipImport.plugin(folder, names, latest()), PLUGIN);
    }

    // The source is read before this, so that the log is not locked while another program is waited for.
    private synchronized Imported take(FlipImport.Source source, String name) throws IOException {
        file.checkWritable();
        FlipImport.Merged merged = FlipImport.merge(state, source.trades(), name);
        if (merged.changed()) {
            save(merged.state());
        }
        return new Imported(merged.added(), merged.known(), source.note());
    }

    private void check(Input input) throws IOException {
        file.checkWritable();
        String problem = input.problem();
        if (!problem.isEmpty()) {
            throw new IOException(problem);
        }
    }

    /** Memory only changes once the file has. */
    private void save(State next) throws IOException {
        file.write(next);
        state = next;
    }

    /** A price or quantity that can be kept; profit times quantity then fits in a long. */
    static boolean amount(long value) { return value > 0 && value <= Integer.MAX_VALUE; }

    private static long latest() { return System.currentTimeMillis() / 1000 + Tracking.DAY; }

    /** One line: a trade line must not be cut in two by a name. */
    static String cleanName(String name) {
        return name == null ? "" : name.replaceAll("\\p{Cntrl}", " ").strip();
    }

    static String cleanNotes(String notes) {
        String s = notes == null ? "" : notes.strip();
        if (s.length() <= MAX_NOTE) {
            return s;
        }
        return s.substring(0, Character.isHighSurrogate(s.charAt(MAX_NOTE - 1)) ? MAX_NOTE - 1 : MAX_NOTE);
    }

    /** root()/../data/ryurex_flipper.db; it may not exist. */
    public static Path pythonDatabase() { return AppFiles.root().resolve("../data/ryurex_flipper.db").normalize(); }

    /** .runelite/plugin-data/ryurex-flipper in the user's folder; it may not exist. */
    public static Path pluginFolder() { return Path.of(System.getProperty("user.home"), ".runelite", "plugin-data", "ryurex-flipper"); }
}
