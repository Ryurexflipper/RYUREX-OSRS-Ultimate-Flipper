package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.FlipLog;
import bond.ryurexflipper.gui.core.FlipLog.Entry;
import bond.ryurexflipper.gui.core.GeTax;
import bond.ryurexflipper.gui.core.Model.World;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.List;
import java.util.function.IntFunction;

/** A made-up own log that lives in memory only, for test pictures and tests: nothing is read from or written to disk. */
class SampleLog implements TrackingTab.OwnLog {
    private final List<Entry> all = new ArrayList<>();
    private long ids;

    SampleLog() {
        long now = System.currentTimeMillis() / 1000, day = 86_400;
        made(4151, "Abyssal whip", 1_500_000, 1_600_000, 2, now - 3600, "Sold during the evening peak");
        made(2, "Cannonball", 190, 0, 5000, now - 7200, "");
        made(563, "Law rune", 150, 140, 1000, now - day, "Price dropped after the update, sold at a loss to free the slot");
        made(11802, "Armadyl godsword", 9_800_000, 10_250_000, 1, now - 2 * day, "");
        made(565, "Blood rune", 320, 345, 8000, now - 4 * day, "Overnight offer");
        made(385, "Shark", 760, 815, 3000, now - 6 * day, "");
        made(13190, "Old school bond", 9_000_000, 10_100_000, 1, now - 9 * day, "");
        made(1515, "Yew logs", 210, 232, 12_000, now - 12 * day, "");
    }

    private void made(int itemId, String name, long buy, long sell, long qty, long time, String note) {
        all.add(entry(++ids, World.MAIN, new FlipLog.Input(itemId, name, buy, sell, qty, time, note)));
    }

    private Entry entry(long id, World world, FlipLog.Input in) {
        return new Entry(id, world, in.itemId(), in.name(), in.buy(), in.sell(), in.qty(),
                profitUnit(in.name(), in.buy(), in.sell()), in.time(), in.notes(), FlipLog.MANUAL, List.of());
    }

    @Override public String problem(FlipLog.Input input) {
        return input.buy() <= 0 ? "The buy price must be above 0." : input.problem();
    }

    @Override public long profitUnit(String name, long buy, long sell) {
        return sell <= 0 ? 0 : sell - buy - GeTax.resaleCost(sell, name);
    }

    @Override public String startupWarning() { return ""; }

    @Override public synchronized List<Entry> entries(World world) {
        return all.stream().filter(e -> e.world() == world)
                .sorted(Comparator.comparingLong(Entry::time).reversed()).toList();
    }

    @Override public synchronized Entry add(World world, FlipLog.Input input) throws IOException {
        Entry added = entry(++ids, world, input);
        all.add(added);
        return added;
    }

    @Override public synchronized Entry edit(long id, FlipLog.Input input) throws IOException {
        for (int i = 0; i < all.size(); i++) {
            if (all.get(i).id() == id) {
                all.set(i, entry(id, all.get(i).world(), input));
                return all.get(i);
            }
        }
        return null;
    }

    @Override public synchronized List<Entry> remove(Collection<Long> which) throws IOException {
        List<Entry> removed = all.stream().filter(e -> which.contains(e.id())).toList();
        all.removeAll(removed);
        return removed;
    }

    @Override public synchronized void restore(List<Entry> removed) throws IOException {
        all.addAll(removed);
    }

    @Override public FlipLog.Imported importPython() throws IOException {
        return new FlipLog.Imported(0, all.size(), "");
    }

    @Override public FlipLog.Imported importPlugin(IntFunction<String> names) throws IOException {
        return new FlipLog.Imported(0, all.size(), "");
    }
}
