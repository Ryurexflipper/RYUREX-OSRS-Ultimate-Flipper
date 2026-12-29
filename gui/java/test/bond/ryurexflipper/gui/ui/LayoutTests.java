package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.ChartTime;
import bond.ryurexflipper.gui.core.Drawings;
import bond.ryurexflipper.gui.core.Model.Filters;
import bond.ryurexflipper.gui.core.Model.Point;
import bond.ryurexflipper.gui.core.Presets;
import bond.ryurexflipper.gui.core.Store;
import bond.ryurexflipper.gui.core.ViewSizes;
import java.awt.Component;
import java.awt.Container;
import java.awt.Rectangle;
import java.awt.event.InputEvent;
import java.awt.event.MouseEvent;
import java.awt.event.MouseWheelEvent;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Consumer;
import javax.swing.AbstractButton;
import javax.swing.JCheckBox;
import javax.swing.JLabel;
import javax.swing.JMenuItem;
import javax.swing.JPanel;
import javax.swing.JScrollPane;
import javax.swing.SwingConstants;
import javax.swing.SwingUtilities;
import javax.swing.table.JTableHeader;

/** Column widths and columns set by hand, the dividers and the place of the filter controls and Refresh. */
public final class LayoutTests {
    private static int failures;

    private record Entry(String name, long a, long b, long c) {}

    public static void main(String[] args) throws Exception {
        System.setProperty("java.awt.headless", "true");
        Path folder = Files.createTempDirectory("layout-tests");
        System.setProperty("ryurex.home", folder.toString());  // drawings of the test tab stay out of the app's folder
        Theme.apply("dark", null);
        SwingUtilities.invokeAndWait(() -> {
            try {
                columns(own(folder, "columns"));
                divider(own(folder, "divider"));
                covering(own(folder, "covering"));
                aside(own(folder, "aside"));
                chartAside(own(folder, "chartAside"));
                filterBar(own(folder, "filterBar"));
                chosenColumns(own(folder, "chosenColumns"));
                columnDialog();
                tabColumns(own(folder, "tabColumns"));
                headers();
            } catch (Exception e) {
                e.printStackTrace();
                failures++;
            }
        });
        System.out.println(failures == 0 ? "LayoutTests passed" : failures + " LayoutTests failed");
        System.exit(failures == 0 ? 0 : 1);
    }

    /** A folder per part: sizes are saved a moment later, and a late save of one part must not land in the file of the next. */
    private static Path own(Path folder, String part) throws IOException {
        return Files.createDirectory(folder.resolve(part));
    }

    private static DataTable<Entry> table() {
        DataTable<Entry> t = new DataTable<>(List.of(
                DataTable.Column.<Entry>of("Item", 190, DataTable.Kind.TEXT, Entry::name, Entry::name),
                number("Buy price", 90, Entry::a), number("Sell price", 90, Entry::b),
                number("Volume", 100, Entry::c), number("Extra amount", 100, Entry::c).optional()), Entry::name);
        t.setRows(List.of(new Entry("Abyssal whip", 1_234_567, 1_300_000, 45_000), new Entry("Rune", 5, 6, 7)), false);
        return t;
    }

    private static DataTable.Column<Entry> number(String title, int width, java.util.function.ToLongFunction<Entry> value) {
        return DataTable.Column.of(title, width, DataTable.Kind.NUMBER, value::applyAsLong, e -> Fmt.gp(value.applyAsLong(e)));
    }

    private static void columns(Path folder) throws IOException {
        DataTable<Entry> t = table();
        size(t, 900);
        List<Integer> automatic = widths(t);
        check(sum(automatic) == 900, "automatic widths fill the table");
        ViewSizes sizes = new ViewSizes(folder);
        t.keepWidths(sizes, "one");
        t.doLayout();
        check(widths(t).equals(automatic), "an untouched table is as before");

        // a click on a boundary changes nothing and does not sort
        int edge = automatic.get(0) + automatic.get(1);
        click(t, edge, 1);
        check(widths(t).equals(automatic) && sizes.columns("one").isEmpty(), "a click keeps automatic widths");
        check(t.getRowSorter().getSortKeys().isEmpty(), "a click on a boundary does not sort");

        drag(t, edge, edge + 30);
        List<Integer> dragged = widths(t);
        check(dragged.get(1) == automatic.get(1) + 30 && dragged.get(2) == automatic.get(2) - 30, "the two neighbours trade: " + automatic + " " + dragged);
        check(dragged.get(0).equals(automatic.get(0)) && dragged.get(3).equals(automatic.get(3))
                && dragged.get(4).equals(automatic.get(4)) && sum(dragged) == 900, "the others stay");
        check(t.getRowSorter().getSortKeys().isEmpty(), "a drag does not sort");
        drag(t, edge + 30, -500);
        check(widths(t).get(1) == 28 && sum(widths(t)) == 900, "not narrower than the minimum: " + widths(t));
        drag(t, automatic.get(0) + 28, edge + 30);
        check(widths(t).equals(dragged), "and back: " + widths(t));

        click(t, automatic.get(0) / 2, 1);
        check(!t.getRowSorter().getSortKeys().isEmpty(), "a click inside a title still sorts");

        size(t, 1350);
        List<Integer> wide = widths(t);
        boolean scaled = sum(wide) == 1350;
        for (int i = 0; i < 5; i++) {
            scaled &= Math.abs(wide.get(i) - dragged.get(i) * 1.5) <= 1;
        }
        check(scaled, "shares scale with the window: " + wide);
        size(t, 900);
        check(widths(t).equals(dragged), "and back again");

        t.showExtras(false);
        size(t, 900);
        check(t.getColumnCount() == 4 && sum(widths(t)) == 900, "hidden extras: the rest still fills");
        t.showExtras(true);
        size(t, 900);
        check(widths(t).equals(dragged), "shown again, as before: " + widths(t));

        // saved without the extra column, then shown: that one gets an automatic width
        DataTable<Entry> other = table();
        other.showExtras(false);
        size(other, 900);
        other.keepWidths(sizes, "two");
        int first = widths(other).get(0);
        drag(other, first, first + 40);
        check(sizes.columns("two").size() == 4, "only the columns on screen are saved");
        other.showExtras(true);
        size(other, 900);
        check(sum(widths(other)) == 900 && widths(other).get(4) == automatic.get(4), "a column without a share: " + widths(other));

        sizes.flush();
        check(!Files.exists(folder.resolve("columns.json.new")), "no temp file left");
        ViewSizes again = new ViewSizes(folder);
        DataTable<Entry> fresh = table();
        fresh.keepWidths(again, "one");
        size(fresh, 900);
        check(widths(fresh).equals(dragged), "saved and loaded: " + widths(fresh));

        // narrow columns write shorter
        size(fresh, 420);
        check(sum(widths(fresh)) == 420 && widths(fresh).stream().allMatch(w -> w >= 16), "tiny window: " + widths(fresh));

        size(fresh, 900);
        click(fresh, dragged.get(0), 2);
        check(widths(fresh).equals(automatic), "double click on a boundary resets");
        check(again.columns("one").isEmpty() && fresh.getRowSorter().getSortKeys().isEmpty(), "reset is saved and does not sort");
        drag(fresh, edge, edge + 10);
        ((JMenuItem) fresh.headerMenu().getComponent(0)).doClick(0);
        check(widths(fresh).equals(automatic) && again.columns("one").isEmpty(), "the menu resets");

        Files.writeString(folder.resolve("columns.json"), "{\"tables\": {\"one\": {\"Item\": \"x\", \"Volume\": -1}, \"two\": 5},"
                + " \"dividers\": {\"watchlist\": 7}}");
        ViewSizes damaged = new ViewSizes(folder);
        check(damaged.columns("one").isEmpty() && damaged.columns("two").isEmpty() && damaged.divider("watchlist") == null, "bad values");
        Files.writeString(folder.resolve("columns.json"), "{ half");
        check(new ViewSizes(folder).columns("one").isEmpty(), "a damaged file");
        Files.delete(folder.resolve("columns.json"));
        ViewSizes memory = new ViewSizes();
        memory.setColumns("one", Map.of("Item", 0.5));
        memory.flush();
        check(!Files.exists(folder.resolve("columns.json")), "test mode saves nothing");
    }

    private static List<String> shown(DataTable<?> t) {
        return t.visibleColumns().stream().map(DataTable.Column::title).toList();
    }

    /** Hiding and showing: the order, the widths, the sort and what is saved. */
    private static void chosenColumns(Path folder) throws IOException {
        DataTable<Entry> t = table();
        List<String> every = t.titles();
        ViewSizes sizes = new ViewSizes();
        t.keepWidths(sizes, "three");
        size(t, 900);
        int edge = widths(t).get(0) + widths(t).get(1);
        drag(t, edge, edge + 30);
        List<Integer> dragged = widths(t);
        for (Set<String> hide : List.of(Set.of("Buy price"), Set.of("Buy price", "Volume"), Set.of("Volume"),
                Set.of("Extra amount", "Sell price"), Set.<String>of())) {
            t.hideColumns(hide);
            size(t, 900);
            check(shown(t).equals(every.stream().filter(c -> !hide.contains(c)).toList()) && sum(widths(t)) == 900,
                    "order without " + hide + ": " + shown(t));
        }
        check(widths(t).equals(dragged), "widths kept through hiding: " + widths(t) + " " + dragged);
        t.showExtras(false);
        t.hideColumns(Set.of("Buy price"));
        t.showExtras(true);
        check(shown(t).equals(every), "order after extras and own choice: " + shown(t));
        t.hideColumns(Set.of("Item", "No such column"));
        check(shown(t).equals(every), "the name cannot be hidden");

        size(t, 900);
        click(t, widths(t).get(0) + widths(t).get(1) / 2, 1);  // the title of column 1
        t.hideColumns(Set.of("Volume"));
        check(t.getRowSorter().getSortKeys().get(0).getColumn() == 1, "another column hidden: the sort stays");
        t.hideColumns(Set.of("Buy price"));
        check(t.getRowSorter().getSortKeys().isEmpty(), "the sorted column hidden: no sort");

        check(sizes.hidden("three") == null, "nothing chosen");
        ViewSizes disk = new ViewSizes(folder);
        disk.setHidden("three", Set.of("Volume", "No such column"));
        disk.setHidden("none", Set.of());
        disk.flush();
        ViewSizes again = new ViewSizes(folder);
        check(again.hidden("three").equals(Set.of("Volume", "No such column")), "choice saved");
        check(again.hidden("none").isEmpty() && again.hidden("other") == null, "hiding nothing is not the same as no choice");
        DataTable<Entry> restored = table();
        restored.hideColumns(again.hidden("three"));
        check(shown(restored).size() == 4 && !shown(restored).contains("Volume"), "unknown titles are ignored");

        Path file = folder.resolve("columns.json");
        Files.writeString(file, "{\"tables\": {\"one\": {\"Item\": 0.5}}, \"dividers\": {}}");
        ViewSizes old = new ViewSizes(folder);
        check(old.hidden("flipping") == null && old.columns("one").size() == 1, "an old file");
        Files.writeString(file, "{\"hidden\": {\"a\": 5, \"b\": [1, null, {}], \"c\": [2, \"Volume\"]}}");
        ViewSizes damaged = new ViewSizes(folder);
        check(damaged.hidden("a") == null && damaged.hidden("b") == null && damaged.hidden("c").equals(Set.of("Volume")),
                "damaged values");
        Files.writeString(file, "{\"hidden\": []}");
        check(new ViewSizes(folder).hidden("a") == null, "a damaged map");
        Files.delete(file);
        ViewSizes memory = new ViewSizes();
        memory.setHidden("one", Set.of("Volume"));
        memory.flush();
        check(!Files.exists(file), "no file, nothing saved");
    }

    private static void columnDialog() {
        Filters f = Presets.defaults();
        List<String> columns = List.of("Item", "Buy", "Sell", "ROI", "Extra");
        FiltersDialog d = new FiltersDialog(f, columns, List.of("Item", "Buy", "Sell", "ROI"));
        check(d.boxes.stream().map(JCheckBox::getText).toList().equals(columns), "a box per column, in order");
        check(!d.boxes.get(0).isEnabled() && d.boxes.get(0).isSelected() && d.boxes.get(1).isEnabled(), "the name is fixed");
        check(!d.boxes.get(4).isSelected(), "ticks start as on screen");
        check(d.choice().hidden() == null && d.choice().filters().equals(f), "nothing changed");
        d.boxes.get(1).doClick(0);
        d.boxes.get(0).doClick(0);
        check(d.choice().hidden().equals(Set.of("Buy", "Extra")), "unticked: " + d.choice().hidden());
        d.fields.get(0).setText("abc");
        check(d.choice() == null && !d.boxes.get(1).isSelected(), "a wrong number: ticks stay");
        d.fields.get(0).setText("500k");
        check(d.choice().filters().minBuy() == 500_000 && d.choice().hidden().size() == 2, "and then fine");
        d.boxes.get(1).doClick(0);
        check(d.choice().hidden() == null, "ticked back: nothing changed");
        d.showAll.doClick(0);
        check(d.choice().hidden().isEmpty(), "show all");
    }

    /** "All columns" against the own choice, on the tab. */
    private static void tabColumns(Path folder) {
        App app = new App(new Store(folder), true);
        app.update(s -> s.allColumns = false);
        FlippingTab tab = new FlippingTab(app, new Prices(app, new Notifier(app)), (text, bad) -> {});
        List<String> every = tab.table.titles();
        List<String> usual = every.stream().filter(c -> !c.equals("Sell after tax") && !c.equals("GP for limit")).toList();
        List<String> own = every.stream().filter(c -> !c.equals("Buy")).toList();
        check(shown(tab.table).equals(usual), "default: all but the extras");
        tab.bar.allColumns.doClick(0);
        check(shown(tab.table).equals(every), "All columns ticked");
        tab.bar.allColumns.doClick(0);
        check(shown(tab.table).equals(usual) && app.sizes.hidden("flipping") == null, "unticked without a choice");
        tab.chooseColumns(null);
        check(shown(tab.table).equals(usual) && app.sizes.hidden("flipping") == null, "unchanged dialog");
        tab.chooseColumns(Set.of("Buy"));
        check(shown(tab.table).equals(own) && !app.settings().allColumns(), "own choice: " + shown(tab.table));
        tab.bar.allColumns.doClick(0);
        check(shown(tab.table).equals(every) && app.settings().allColumns(), "All columns wins");
        tab.chooseColumns(null);
        check(app.settings().allColumns(), "unchanged dialog keeps All columns");
        tab.bar.allColumns.doClick(0);
        check(shown(tab.table).equals(own), "own choice is back");
        tab.chooseColumns(Set.of());
        check(shown(tab.table).equals(every) && app.settings().allColumns() && tab.bar.allColumns.isSelected()
                && app.sizes.hidden("flipping").equals(Set.of("Buy")), "everything ticked: All columns, choice untouched");
        tab.chooseColumns(Set.of("Sell"));
        check(!app.settings().allColumns() && !tab.bar.allColumns.isSelected() && !shown(tab.table).contains("Sell")
                && shown(tab.table).contains("GP for limit"), "from All columns to a choice");
        tab.reload();
        check(!shown(tab.table).contains("Sell") && shown(tab.table).contains("Buy"), "kept at a reload");
        app.update(s -> s.allColumns = false);
    }

    private static void headers() {
        DataTable<Entry> t = table();
        for (int width : new int[] {900, 300}) {
            size(t, width);
            for (int i = 0; i < t.getColumnCount(); i++) {
                JLabel label = (JLabel) t.getColumnModel().getColumn(i).getHeaderRenderer()
                        .getTableCellRendererComponent(t, t.getColumnName(i), false, false, -1, i);
                check(label.getHorizontalAlignment() == SwingConstants.CENTER, "title centred: " + t.getColumnName(i));
                check(!label.getText().contains("align=left"), "both lines centred");
            }
            JLabel cell = (JLabel) t.prepareRenderer(t.getCellRenderer(0, 0), 0, 0);
            check(cell.getHorizontalAlignment() == SwingConstants.LEFT, "names stay left");
        }
    }

    private static void divider(Path folder) {
        ViewSizes sizes = new ViewSizes(folder);
        JPanel top = new JPanel(), bottom = new JPanel();
        FixedSplit split = new FixedSplit(false, 0.6, 170, 150, 14, top, bottom).adjustable(sizes, "watchlist");
        high(split, 514);
        check(top.getHeight() == 300 && bottom.getHeight() == 200, "default share");
        move(split, 305, 255);
        check(top.getHeight() == 250 && bottom.getHeight() == 250, "dragged up: " + top.getHeight());
        high(split, 1014);
        check(top.getHeight() == 500, "scales with the window");
        high(split, 514);
        move(split, 255, 0);
        check(top.getHeight() == 170, "minimum of the upper part");
        move(split, 175, 900);
        check(bottom.getHeight() == 150, "minimum of the lower part");
        move(split, 100, 200);
        check(bottom.getHeight() == 150, "only the gap can be grabbed");
        sizes.flush();
        FixedSplit again = new FixedSplit(false, 0.6, 170, 150, 14, new JPanel(), new JPanel()).adjustable(new ViewSizes(folder), "watchlist");
        high(again, 514);
        check(again.getComponent(0).getHeight() == 350, "saved");
        int gap = top.getHeight() + 5;
        event(split, MouseEvent.MOUSE_PRESSED, 100, gap, 2);
        event(split, MouseEvent.MOUSE_RELEASED, 100, gap, 2);
        check(top.getHeight() == 300 && sizes.divider("watchlist") == null, "double click restores");
        event(split, MouseEvent.MOUSE_MOVED, 100, 305, 0);
        check(split.isCursorSet(), "resize cursor over the gap");
        event(split, MouseEvent.MOUSE_MOVED, 100, 100, 0);
        check(!split.isCursorSet(), "not elsewhere");

        JPanel a = new JPanel();
        FixedSplit fixed = new FixedSplit(false, 0.6, 170, 150, 14, a, new JPanel());
        high(fixed, 514);
        move(fixed, 305, 255);
        check(a.getHeight() == 300, "other splits stay fixed");
    }

    /** The chart may cover the table: under 80 pixels the upper part is gone, and that is kept. */
    private static void covering(Path folder) {
        ViewSizes sizes = new ViewSizes(folder);
        JPanel top = new JPanel(), bottom = new JPanel();
        FixedSplit split = new FixedSplit(false, 0.42, 150, 220, 14, top, bottom).coverable(80).adjustable(sizes, "cover");
        high(split, 614);
        check(top.getHeight() == 252, "usual share: " + top.getHeight());
        move(split, 257, 105);
        check(top.getHeight() == 100, "smaller than the old minimum: " + top.getHeight());
        move(split, 105, 90);
        check(top.getHeight() == 85, "just above the snap: " + top.getHeight());
        move(split, 90, 80);
        check(top.getHeight() == 0 && bottom.getHeight() == 600 && bottom.getY() == 14, "snaps shut: " + top.getHeight());
        check(sizes.divider("cover") != null && sizes.divider("cover") == 0, "share 0 is saved");
        sizes.flush();
        JPanel again = new JPanel();
        FixedSplit loaded = new FixedSplit(false, 0.42, 150, 220, 14, again, new JPanel()).coverable(80).adjustable(new ViewSizes(folder), "cover");
        high(loaded, 614);
        check(again.getHeight() == 0, "share 0 is restored: " + again.getHeight());
        move(split, 5, 900);
        check(bottom.getHeight() == 220, "dragged down it keeps a chart of 220: " + bottom.getHeight());
        move(split, top.getHeight() + 5, 0);
        event(split, MouseEvent.MOUSE_PRESSED, 100, 5, 2);
        event(split, MouseEvent.MOUSE_RELEASED, 100, 5, 2);
        check(top.getHeight() == 252 && sizes.divider("cover") == null, "double click at the top restores: " + top.getHeight());
    }

    /** Dragged well past the smallest chart, the lower part goes to the side; the split keeps share 1. */
    private static void aside(Path folder) {
        ViewSizes sizes = new ViewSizes(folder);
        sizes.setDivider("side", null);
        JPanel top = new JPanel(), bottom = new JPanel(), elsewhere = new JPanel();
        List<Boolean> moves = new ArrayList<>();
        Consumer<Boolean> move = gone -> {
            moves.add(gone);
            if (gone) {
                elsewhere.add(bottom);
            }
        };
        FixedSplit split = new FixedSplit(false, 0.42, 150, 220, 14, top, bottom).coverable(80).sideable(move)
                .adjustable(sizes, "side");
        high(split, 614);  // room 600: the chart's limit is at 380, the side is reached beyond 420
        event(split, MouseEvent.MOUSE_PRESSED, 100, 257, 1);
        drag(split, 425);
        check(top.getHeight() == 380 && bottom.getParent() == split, "stops at the limit: " + top.getHeight());
        drag(split, 426);
        check(bottom.getParent() == elsewhere && top.getHeight() == 600, "to the side: " + top.getHeight());
        drag(split, 390);
        check(bottom.getParent() == elsewhere && top.getHeight() == 600, "slack: still at the side");
        drag(split, 385);
        check(bottom.getParent() == split && top.getHeight() == 380 && bottom.getHeight() == 220, "back below");
        drag(split, 424);
        check(bottom.getParent() == split && top.getHeight() == 380, "slack: still below");
        drag(split, 305);
        check(top.getHeight() == 300 && bottom.getHeight() == 300, "at the size of the pointer: " + bottom.getHeight());
        drag(split, 900);
        event(split, MouseEvent.MOUSE_RELEASED, 100, 900, 1);
        check(moves.equals(List.of(true, false, true)), "moved only at the thresholds: " + moves);
        check(sizes.divider("side") != null && sizes.divider("side") == 1, "share 1 is saved");
        sizes.flush();

        JPanel again = new JPanel(), other = new JPanel(), there = new JPanel();
        FixedSplit loaded = new FixedSplit(false, 0.42, 150, 220, 14, again, other).coverable(80)
                .sideable(gone -> {
                    if (gone) {
                        there.add(other);
                    }
                }).adjustable(new ViewSizes(folder), "side");
        high(loaded, 614);
        check(other.getParent() == there && again.getHeight() == 600, "share 1 is restored: " + again.getHeight());

        event(split, MouseEvent.MOUSE_PRESSED, 100, 605, 1);  // the divider is at the bottom now
        drag(split, 546);
        check(bottom.getParent() == elsewhere, "a small move up does nothing yet");
        drag(split, 544);
        check(bottom.getParent() == split && bottom.getHeight() == 220, "60 px up brings it back");
        drag(split, 580);
        check(bottom.getParent() == split, "no flicker near the place where it came back");
        drag(split, 590);
        check(bottom.getParent() == elsewhere, "and away again in the same drag");
        event(split, MouseEvent.MOUSE_RELEASED, 100, 590, 1);

        move(split, 605, 105);
        check(bottom.getParent() == split && top.getHeight() == 100, "dragged up from the bottom: " + top.getHeight());
        move(split, 105, 700);
        move(split, 605, 0);
        check(bottom.getParent() == split && top.getHeight() == 0, "from the side all the way up covers");
        move(split, 5, 700);
        event(split, MouseEvent.MOUSE_PRESSED, 100, 605, 2);
        event(split, MouseEvent.MOUSE_RELEASED, 100, 605, 2);
        check(bottom.getParent() == split && top.getHeight() == 252 && sizes.divider("side") == null, "double click at the bottom");
        sizes.setDivider("side", null);
        sizes.flush();
    }

    /** On the tab: the same chart moves under the facts with all it shows, and everything stays usable there. */
    private static void chartAside(Path folder) {
        App app = new App(new Store(folder), true);
        FlippingTab tab = new FlippingTab(app, new Prices(app, new Notifier(app)), (text, bad) -> {});
        place(tab, 1480, 800);
        ChartPane graph = tab.item.graph;
        PriceChart chart = tab.item.chart();
        FixedSplit split = (FixedSplit) graph.getParent();
        long now = System.currentTimeMillis() / 1000;
        List<Point> points = new ArrayList<>();
        for (int i = 0; i < 300; i++) {
            points.add(new Point(now - (300 - i) * 3600L, 1000 + i % 40, 900 + i % 30, 500, 400));
        }
        choose(graph, "4h");  // selected without a click: a click would load from the network
        String range = chosen(graph);
        chart.showPoints(points);
        chart.getMouseWheelListeners()[0].mouseWheelMoved(new MouseWheelEvent(chart, MouseEvent.MOUSE_WHEEL, 0, 0,
                chart.getWidth() / 2, chart.getHeight() / 2, 0, false, MouseWheelEvent.WHEEL_UNIT_SCROLL, 3, -2));
        chart.board().show(app.settings().world(), 4151);
        Drawings.Drawing level = new Drawings.Drawing(Drawings.LEVEL, now, 950, now, 950);
        chart.board().add(level);
        String zoom = view(graph);

        int bar = split.getComponent(0).getHeight() + 5;
        event(split, MouseEvent.MOUSE_PRESSED, 100, bar, 1);
        drag(split, 5000);
        event(split, MouseEvent.MOUSE_RELEASED, 100, 5000, 1);
        check(graph.getParent() == tab.item && tab.item.graph == graph && tab.item.chart() == chart, "the same chart at the side");
        for (int[] size : new int[][] {{1000, 440}, {1480, 800}, {2240, 1400}}) {
            place(tab, size[0], size[1]);
            checkSide(tab, size[0]);
        }
        check(chosen(graph).equals(range) && range.equals("4h"), "the time is kept: " + chosen(graph));
        check(chart.board().drawings().equals(List.of(level)), "the drawing is kept");
        check(view(graph).equals(zoom), "points and zoom are kept, nothing loads: " + view(graph) + " / " + zoom);
        check(app.sizes.divider("flipping chart") == 1, "saved as at the side");

        place(tab, 1480, 800);
        int low = split.getHeight() - 9;
        event(split, MouseEvent.MOUSE_PRESSED, 100, low, 2);
        event(split, MouseEvent.MOUSE_RELEASED, 100, low, 2);
        place(tab, 1480, 800);
        check(graph.getParent() == split && graph.getWidth() == split.getWidth(), "double click: below again, full width");
        check(chosen(graph).equals(range) && view(graph).equals(zoom), "and still the same");
    }

    private static void checkSide(FlippingTab tab, int window) {
        ItemPanel item = tab.item;
        ChartPane graph = item.graph;
        JScrollPane side = (JScrollPane) SwingUtilities.getAncestorOfClass(JScrollPane.class, item);
        Component table = SwingUtilities.getAncestorOfClass(JScrollPane.class, tab.table);
        FixedSplit whole = (FixedSplit) table.getParent().getParent();
        check(table.getHeight() == whole.getHeight() - 14, "the table has the full height at " + window);
        check(graph.getWidth() == item.getWidth() - item.getInsets().left && graph.getY() + graph.getHeight() == item.getHeight(),
                "the chart fills the column at " + window + ": " + graph.getBounds() + " in " + item.getSize());
        check(graph.getHeight() >= 340 && item.chart().getHeight() >= 230, "a chart of at least 340 at " + window + ": " + graph.getHeight());
        boolean scrolls = item.getHeight() > side.getViewport().getHeight();
        check(scrolls == item.getPreferredSize().height > side.getViewport().getHeight(), "scrolls only without room at " + window);
        check(window < 2240 || !scrolls && graph.getHeight() > 340, "no scrolling in a large window: " + graph.getHeight());

        List<Component> controls = new ArrayList<>();
        collect(graph, controls);
        List<Rectangle> taken = new ArrayList<>();
        int buttons = 0;
        for (Component c : controls) {
            if (c instanceof AbstractButton && c.getHeight() > 0 && c.getParent().getHeight() > 0) {
                Rectangle r = SwingUtilities.convertRectangle(c.getParent(), c.getBounds(), graph);
                String what = ((AbstractButton) c).getText() + " / " + ((AbstractButton) c).getToolTipText();
                check(r.x >= 0 && r.y >= 0 && r.x + r.width <= graph.getWidth() && r.y + r.height <= graph.getHeight()
                        && c.getWidth() >= c.getPreferredSize().width, "not cut off at " + window + ": " + what + " " + r);
                check(taken.stream().noneMatch(r::intersects), "no overlap at " + window + ": " + what);
                taken.add(r);
                buttons++;
            }
        }
        check(SwingUtilities.isDescendingFrom(tab.bar.refresh, graph) && tab.bar.refresh.getHeight() > 0, "Refresh at " + window);
        System.out.println("side " + window + ": column " + graph.getWidth() + "x" + graph.getHeight() + ", chart "
                + item.chart().getWidth() + "x" + item.chart().getHeight() + ", buttons " + buttons + ", scrolls " + scrolls);
    }

    /** The tab in a window this wide; 28: the border of the window. */
    private static void place(FlippingTab tab, int window, int height) {
        tab.setSize(window - 28, height);
        for (int i = 0; i < 4; i++) {
            layout(tab);
        }
    }

    private static void choose(ChartPane graph, String label) {
        List<Component> all = new ArrayList<>();
        collect(graph, all);
        all.stream().filter(c -> c instanceof TextToggle b && label.equals(b.getText()))
                .forEach(c -> ((TextToggle) c).setSelected(true));
    }

    private static String chosen(ChartPane graph) {
        List<Component> all = new ArrayList<>();
        collect(graph, all);
        return all.stream().filter(c -> c instanceof TextToggle b && b.isSelected()
                        && Arrays.stream(ChartTime.values()).anyMatch(t -> t.label.equals(b.getText())))
                .map(c -> ((TextToggle) c).getText()).findFirst().orElse("");
    }

    /** The points the chart has, the stretch of time on screen and how often it has loaded. */
    private static String view(ChartPane graph) {
        TimeView time = (TimeView) field(graph.chart(), "view");
        return ((List<?>) field(graph.chart(), "loaded")).size() + " points, " + time.from() + " to " + time.to()
                + ", load " + field(graph, "chartNumber");
    }

    private static Object field(Object of, String name) {
        try {
            var field = of.getClass().getDeclaredField(name);
            field.setAccessible(true);
            return field.get(of);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }

    private static void drag(FixedSplit split, int to) {
        event(split, MouseEvent.MOUSE_DRAGGED, 100, to, 1);
    }

    private static void filterBar(Path folder) {
        App app = new App(new Store(folder), true);
        FlippingTab tab = new FlippingTab(app, new Prices(app, new Notifier(app)), (text, bad) -> {});
        for (int window : new int[] {1000, 1480, 2000}) {
            tab.setSize(window - 28, 700);  // 28: the border of the window
            for (int i = 0; i < 3; i++) {
                layout(tab);
            }
            Component scroll = SwingUtilities.getAncestorOfClass(JScrollPane.class, tab.table);
            List<Component> controls = new ArrayList<>();
            collect(tab.bar, controls);
            collect(tab.bar.top, controls);
            int boxes = 0, filters = 0, worlds = 0;
            boolean inside = true;
            for (Component c : controls) {
                int x = SwingUtilities.convertPoint(c.getParent(), c.getLocation(), tab).x;
                inside &= x >= 0 && x + c.getWidth() <= tab.getWidth() && c.getWidth() >= c.getPreferredSize().width;
                if (c instanceof AbstractButton b && b.getText().equals("Filters...")) {
                    filters = x + c.getWidth();
                    check(SwingUtilities.isDescendingFrom(c, tab.bar.top), "Filters in the top row");
                }
                if (c instanceof AbstractButton b && b.getText().equals("Hardcore")) {
                    worlds = x + c.getWidth();
                    check(SwingUtilities.isDescendingFrom(c, tab.bar), "the worlds in the bottom bar");
                }
                boxes += c instanceof JCheckBox ? 1 : 0;
            }
            check(inside && boxes == 2, "all controls fully visible at " + window);
            check(filters == tab.getWidth() && worlds == tab.getWidth(), "traded, filters and worlds at the right at " + window);

            int edge = scroll.getWidth(), times = 0, lines = 0;
            Rectangle refresh = SwingUtilities.convertRectangle(tab.bar.refresh.getParent(), tab.bar.refresh.getBounds(), tab);
            check(SwingUtilities.isDescendingFrom(tab.bar.refresh, tab.item.graph), "Refresh in the chart's row");
            List<Component> inChart = new ArrayList<>();
            collect(tab.item.graph, inChart);
            for (Component c : inChart) {
                if (c instanceof TextToggle b && Arrays.stream(ChartTime.values()).anyMatch(t -> t.label.equals(b.getText()))) {
                    Rectangle r = SwingUtilities.convertRectangle(c.getParent(), c.getBounds(), tab);
                    check(!r.intersects(refresh) && r.width > 0, "Refresh is clear of " + b.getText() + " at " + window);
                    times = Math.max(times, r.x + r.width);
                    lines = Math.max(lines, r.y);
                }
            }
            int end = refresh.x + refresh.width;
            System.out.println("window " + window + ": table ends " + edge + ", times end " + times + ", Refresh ends " + end);
            check(refresh.width >= tab.bar.refresh.getPreferredSize().width && end <= tab.getWidth(), "Refresh fully visible at " + window);
            check(end == edge || end > edge && refresh.x - times <= 8, "Refresh at the table's edge or right after the times at " + window);
            check(window < 1480 || end == edge, "Refresh at the table's edge when there is room, at " + window);
        }
        tab.bar.loading(true);
        check(!tab.bar.refresh.isEnabled(), "no refresh while loading");
        tab.bar.loading(false);
        check(tab.bar.refresh.isEnabled(), "and again afterwards");
    }

    private static void collect(Container from, List<Component> into) {
        for (Component c : from.getComponents()) {
            if (c instanceof JPanel panel) {
                collect(panel, into);
            } else {
                into.add(c);
            }
        }
    }

    private static void layout(Component component) {
        component.doLayout();
        if (component instanceof Container container) {
            for (Component child : container.getComponents()) {
                layout(child);
            }
        }
    }

    private static void size(DataTable<?> t, int width) {
        t.setSize(width, 300);
        t.getTableHeader().setSize(width, 40);
        t.doLayout();
    }

    private static void high(FixedSplit split, int height) {
        split.setSize(400, height);
        split.doLayout();
    }

    private static List<Integer> widths(DataTable<?> t) {
        List<Integer> widths = new ArrayList<>();
        for (int i = 0; i < t.getColumnCount(); i++) {
            widths.add(t.getColumnModel().getColumn(i).getWidth());
        }
        return widths;
    }

    private static int sum(List<Integer> widths) {
        return widths.stream().mapToInt(Integer::intValue).sum();
    }

    private static void drag(DataTable<?> t, int from, int to) {
        JTableHeader h = t.getTableHeader();
        event(h, MouseEvent.MOUSE_PRESSED, from, 10, 1);
        event(h, MouseEvent.MOUSE_DRAGGED, to, 10, 1);
        event(h, MouseEvent.MOUSE_RELEASED, to, 10, 1);
    }

    private static void click(DataTable<?> t, int x, int times) {
        JTableHeader h = t.getTableHeader();
        for (int i = 1; i <= times; i++) {
            event(h, MouseEvent.MOUSE_PRESSED, x, 10, i);
            event(h, MouseEvent.MOUSE_RELEASED, x, 10, i);
            event(h, MouseEvent.MOUSE_CLICKED, x, 10, i);
        }
    }

    private static void move(FixedSplit split, int from, int to) {
        event(split, MouseEvent.MOUSE_PRESSED, 100, from, 1);
        event(split, MouseEvent.MOUSE_DRAGGED, 100, to, 1);
        event(split, MouseEvent.MOUSE_RELEASED, 100, to, 1);
    }

    private static void event(Component c, int id, int x, int y, int clicks) {
        int button = id == MouseEvent.MOUSE_MOVED || id == MouseEvent.MOUSE_DRAGGED ? MouseEvent.NOBUTTON : MouseEvent.BUTTON1;
        int down = id == MouseEvent.MOUSE_MOVED ? 0 : InputEvent.BUTTON1_DOWN_MASK;
        c.dispatchEvent(new MouseEvent(c, id, 0, down, x, y, clicks, false, button));
    }

    private static void check(boolean ok, String what) {
        if (!ok) {
            failures++;
            System.out.println("FAILED: " + what);
        }
    }
}
