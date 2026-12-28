package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Drawings;
import bond.ryurexflipper.gui.core.Drawings.Drawing;
import bond.ryurexflipper.gui.core.Model.World;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.List;
import java.util.function.BiConsumer;
import javax.swing.SwingUtilities;

/** The drawings of the item on screen, with undo. The small and the large chart share one board. Swing thread only. */
final class DrawingBoard {
    private static final int MAX_UNDO = 50;

    private final Drawings store;  // null: nothing is kept
    private final Deque<List<Drawing>> undo = new ArrayDeque<>();
    private final List<Runnable> listeners = new ArrayList<>();
    private List<Drawing> drawings = List.of();
    /** How it was before the mouse started to change something. */
    private List<Drawing> before;
    private int selected = -1;
    private World world;
    private int item;
    /** True while this board saves, so it does not follow itself. */
    private boolean saving;
    /** Another board changed the drawings of this item: show those. Undo starts again, so it cannot bring back an old list. */
    private final BiConsumer<World, Integer> follow = (at, id) -> {
        if (!saving && at == world && id == item) {
            drawings = stored();
            undo.clear();
            before = null;
            selected = -1;
            changed();
        }
    };

    DrawingBoard(Drawings store) {
        this.store = store;
        if (store != null) {
            store.onChange(follow);
            store.whenReady(() -> SwingUtilities.invokeLater(() -> {
                if (item > 0 && undo.isEmpty() && before == null) {
                    drawings = store.get(world, item);
                    changed();
                }
            }));
        }
    }

    /** When the board is no longer used. */
    void close() {
        if (store != null) {
            store.removeListener(follow);
        }
    }

    private List<Drawing> stored() {
        return store.get(world, item);
    }

    void onChange(Runnable listener) { listeners.add(listener); }
    void removeListener(Runnable listener) { listeners.remove(listener); }
    private void changed() { List.copyOf(listeners).forEach(Runnable::run); }

    void show(World world, int item) {
        if (world != this.world || item != this.item) {
            this.world = world;
            this.item = item;
            drawings = store == null || item <= 0 ? List.of() : store.get(world, item);
            undo.clear();
            before = null;
            selected = -1;
            changed();
        }
    }

    List<Drawing> drawings() { return drawings; }
    int selected() { return selected; }
    boolean canUndo() { return !undo.isEmpty(); }

    void select(int index) {
        if (index != selected) {
            selected = index;
            changed();
        }
    }

    /** Adds one and selects it. Returns false when this item has as many as fit. */
    boolean add(Drawing d) {
        if (drawings.size() >= Drawings.MAX_PER_ITEM) {
            return false;
        }
        List<Drawing> next = new ArrayList<>(drawings);
        next.add(d);
        selected = next.size() - 1;
        change(next);
        return true;
    }

    void deleteSelected() {
        if (before == null && selected >= 0 && selected < drawings.size()) {
            List<Drawing> next = new ArrayList<>(drawings);
            next.remove(selected);
            selected = -1;
            change(next);
        }
    }

    /** Gives the selected drawing this colour; null: the usual one. */
    void recolor(Integer rgb) {
        if (before == null && selected >= 0 && selected < drawings.size()) {
            List<Drawing> next = new ArrayList<>(drawings);
            next.set(selected, drawings.get(selected).withColor(rgb));
            if (!next.equals(drawings)) {
                change(next);
            }
        }
    }

    void clearAll() {
        if (before == null && !drawings.isEmpty()) {
            selected = -1;
            change(List.of());
        }
    }

    void undo() {
        if (before == null && !undo.isEmpty()) {
            drawings = undo.pop();
            selected = -1;
            save();
            changed();
        }
    }

    /** Shows a change while the mouse is still down. */
    void preview(int index, Drawing d) {
        if (index >= drawings.size()) {
            return;  // removed with a key while the mouse held it
        }
        if (before == null) {
            before = drawings;
        }
        List<Drawing> next = new ArrayList<>(drawings);
        next.set(index, d);
        drawings = List.copyOf(next);
        changed();
    }

    /** The mouse was released: what was shown is kept. */
    void keep() {
        if (before != null) {
            List<Drawing> next = drawings;
            drawings = before;
            before = null;
            if (!next.equals(drawings)) {
                change(next);
            }
        }
    }

    void cancel() {
        if (before != null) {
            drawings = before;
            before = null;
            changed();
        }
    }

    private void change(List<Drawing> next) {
        undo.push(drawings);
        while (undo.size() > MAX_UNDO) {
            undo.removeLast();
        }
        drawings = List.copyOf(next);
        save();
        changed();
    }

    private void save() {
        if (store != null && item > 0) {
            saving = true;
            store.set(world, item, drawings);
            saving = false;
        }
    }
}
