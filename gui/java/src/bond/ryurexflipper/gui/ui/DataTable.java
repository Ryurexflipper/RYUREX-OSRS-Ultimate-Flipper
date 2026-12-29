package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.ViewSizes;
import com.formdev.flatlaf.FlatClientProperties;
import java.awt.Color;
import java.awt.Component;
import java.awt.Cursor;
import java.awt.Dimension;
import java.awt.Font;
import java.awt.FontMetrics;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.Point;
import java.awt.Rectangle;
import java.awt.RenderingHints;
import java.awt.event.ActionEvent;
import java.awt.event.MouseAdapter;
import java.awt.event.MouseEvent;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.function.Consumer;
import java.util.function.Function;
import java.util.function.ToIntFunction;
import java.util.stream.Collectors;
import javax.swing.AbstractAction;
import javax.swing.BorderFactory;
import javax.swing.JLabel;
import javax.swing.JMenuItem;
import javax.swing.JPopupMenu;
import javax.swing.JTable;
import javax.swing.KeyStroke;
import javax.swing.ListSelectionModel;
import javax.swing.SortOrder;
import javax.swing.SwingConstants;
import javax.swing.Timer;
import javax.swing.plaf.basic.BasicHTML;
import javax.swing.table.AbstractTableModel;
import javax.swing.table.DefaultTableCellRenderer;
import javax.swing.table.TableCellRenderer;
import javax.swing.table.TableColumn;
import javax.swing.table.TableRowSorter;

/** A table of records. New rows replace the old ones without moving the scroll position, the selection or the sort. */
final class DataTable<T> extends JTable {
    private static final long FLASH_MS = 1600;
    /** Around a header boundary: how near counts, the narrowest a drag makes a column, and the narrowest a small window does. */
    private static final int GRIP = 4, NARROWEST = 28, FLOOR = 16;

    enum Kind { TEXT, CENTER, NUMBER, TREND, QUALITY }

    /**
     * flashes: a changed number lights up. extra: not shown unless asked for. first: stays written in full
     * for as long as that is possible. shortTitle and shortText are for a narrow column; without a
     * shortText large numbers are abbreviated. icon: the item whose picture goes in front, or null.
     */
    record Column<T>(String title, int width, Kind kind, Function<T, Comparable<?>> value, Function<T, String> text,
                     boolean flashes, boolean extra, boolean first, String shortTitle, Function<T, String> shortText,
                     ToIntFunction<T> icon) {
        static <T> Column<T> of(String title, int width, Kind kind, Function<T, Comparable<?>> value, Function<T, String> text) {
            return new Column<>(title, width, kind, value, text, false, false, false, title, null, null);
        }

        Column<T> flashing() { return new Column<>(title, width, kind, value, text, true, extra, first, shortTitle, shortText, icon); }
        Column<T> optional() { return new Column<>(title, width, kind, value, text, flashes, true, first, shortTitle, shortText, icon); }
        Column<T> exactFirst() { return new Column<>(title, width, kind, value, text, flashes, extra, true, shortTitle, shortText, icon); }
        Column<T> brief(String name) { return brief(name, shortText); }
        Column<T> brief(String name, Function<T, String> written) {
            return new Column<>(title, width, kind, value, text, flashes, extra, first, name, written, icon);
        }
        /** The picture of this item id in front of the text. */
        Column<T> icon(ToIntFunction<T> item) {
            return new Column<>(title, width, kind, value, text, flashes, extra, first, shortTitle, shortText, item);
        }

        /** What a cell shows at this density. */
        String shown(T row, Density density) {
            if (density == Density.FULL) {
                return text.apply(row);
            }
            if (kind == Kind.QUALITY) {
                return density == Density.TIGHT ? "" : text.apply(row);
            }
            if (shortText != null) {
                return shortText.apply(row);
            }
            String full = text.apply(row);
            return kind == Kind.NUMBER && value.apply(row) instanceof Number n && full.equals(Fmt.gp(n.longValue()))
                    ? Fmt.brief(n.longValue(), density == Density.TIGHT ? 3 : 4) : full;
        }
    }

    /** How a column is written: everything, shorter, or as short as it gets. */
    enum Density { FULL, SHORT, TIGHT }

    /** Prices that just changed, per column: positive when it went up. */
    private record Flash(Map<Integer, Integer> directions, long start) {}

    private final class Rows extends AbstractTableModel {
        private List<T> rows = List.of();
        @Override public int getRowCount() { return rows.size(); }
        @Override public int getColumnCount() { return columns.size(); }
        @Override public String getColumnName(int c) { return columns.get(c).title; }
        @Override public Class<?> getColumnClass(int c) { return columns.get(c).kind == Kind.TEXT ? String.class : Comparable.class; }
        @Override public Object getValueAt(int r, int c) { return columns.get(c).value.apply(rows.get(r)); }
    }

    private final List<Column<T>> columns;
    private final List<TableColumn> all = new ArrayList<>();  // every column, in the defined order
    private final Map<String, Function<T, String>> tips = new HashMap<>();
    private final Function<T, Object> key;
    private final Rows model = new Rows();
    private final Map<Object, Flash> flashes = new HashMap<>();
    private final Timer flashTimer;
    /** The widest text seen per column and density. It only grows, so columns do not jump at a refresh. */
    private final String[][] widest;
    private final Density[] density;
    private final int[] pad;  // per column, as density
    /** The widths set by hand, as shares per column title; empty means automatic. */
    private Map<String, Double> shares = new HashMap<>();
    private ViewSizes sizes;
    private String sizesKey;
    private boolean onBoundary;  // the last press on the header was for a width, not for sorting
    private Font measuredWith;
    private int padding = 10;
    private float smaller;
    private boolean updating;
    private String emptyText = "";
    private Consumer<T> open = row -> {};
    private Function<T, JPopupMenu> menu;

    DataTable(List<Column<T>> columns, Function<T, Object> key) {
        this.columns = columns;
        this.key = key;
        widest = new String[columns.size()][Density.values().length];
        density = new Density[columns.size()];
        Arrays.fill(density, Density.FULL);
        pad = new int[columns.size()];
        Arrays.fill(pad, padding);
        setModel(model);
        TableRowSorter<Rows> sorter = new TableRowSorter<>(model) {
            @Override public void toggleSortOrder(int column) {  // numbers start with the highest first
                if (onBoundary) {
                    return;
                }
                boolean fresh = getSortKeys().isEmpty() || getSortKeys().get(0).getColumn() != column;
                if (fresh && columns.get(column).kind != Kind.TEXT) {
                    setSortKeys(List.of(new SortKey(column, SortOrder.DESCENDING)));
                } else {
                    super.toggleSortOrder(column);
                }
            }
        };
        setRowSorter(sorter);
        setSelectionMode(ListSelectionModel.SINGLE_SELECTION);
        setRowHeight(30);
        setShowGrid(false);
        setFillsViewportHeight(true);
        putClientProperty("terminateEditOnFocusLost", true);
        setDefaultEditor(Object.class, null);
        getTableHeader().setReorderingAllowed(false);
        getTableHeader().setResizingAllowed(false);
        getTableHeader().putClientProperty(FlatClientProperties.STYLE, "sortIconPosition: top");
        Cell cell = new Cell();
        Header header = new Header();
        for (int i = 0; i < columns.size(); i++) {
            TableColumn column = getColumnModel().getColumn(i);
            column.setPreferredWidth(columns.get(i).width);
            column.setCellRenderer(cell);
            column.setHeaderRenderer(header);
            all.add(column);
        }
        flashTimer = new Timer(60, e -> {
            long now = System.currentTimeMillis();
            flashes.values().removeIf(f -> now - f.start > FLASH_MS);
            repaint();
            if (flashes.isEmpty()) {
                ((Timer) e.getSource()).stop();
            }
        });
        addMouseListener(new MouseAdapter() {
            @Override public void mouseClicked(MouseEvent e) {
                if (e.getClickCount() == 2 && e.getButton() == MouseEvent.BUTTON1 && rowAtPoint(e.getPoint()) >= 0) {
                    openSelected();
                }
            }
        });
        bind("ENTER", this::openSelected);
        bind("shift F10", this::showMenu);
        bind("CONTEXT_MENU", this::showMenu);
        Resize resize = new Resize();
        getTableHeader().addMouseListener(resize);
        getTableHeader().addMouseMotionListener(resize);
    }

    /** Keeps the widths set by hand under this name. */
    void keepWidths(ViewSizes store, String name) {
        sizes = store;
        sizesKey = name;
        shares = store.columns(name);
        revalidate();
    }

    void automaticWidths() {
        shares.clear();
        save();
        doLayout();
    }

    private void save() {
        if (sizes != null) {
            sizes.setColumns(sizesKey, shares);
        }
    }

    JPopupMenu headerMenu() {
        JPopupMenu menu = new JPopupMenu();
        JMenuItem automatic = App.menuItem(menu, "Automatic column widths", this::automaticWidths);
        automatic.setEnabled(!shares.isEmpty());
        return menu;
    }

    /** The column whose right edge is under this point of the header, or -1. The last edge is the table's own. */
    private int boundary(int x) {
        int edge = 0;
        for (int i = 0; i < getColumnCount() - 1; i++) {
            edge += getColumnModel().getColumn(i).getWidth();
            if (Math.abs(x - edge) <= Scaling.px(GRIP)) {
                return i;
            }
        }
        return -1;
    }

    /** Dragging a boundary trades width between the two columns beside it; all others stay. */
    private final class Resize extends MouseAdapter {
        private int left = -1, from;
        private int[] widths;
        private boolean moved;

        @Override public void mouseMoved(MouseEvent e) {
            // Not the east cursor: the look and feel takes that one away again, as its own resizing is off.
            getTableHeader().setCursor(boundary(e.getX()) < 0 ? null : Cursor.getPredefinedCursor(Cursor.W_RESIZE_CURSOR));
        }

        @Override public void mouseExited(MouseEvent e) {
            if (left < 0) {
                getTableHeader().setCursor(null);
            }
        }

        @Override public void mousePressed(MouseEvent e) {
            int at = boundary(e.getX());
            onBoundary = at >= 0 && e.getButton() == MouseEvent.BUTTON1;
            left = -1;
            if (e.isPopupTrigger()) {
                popup(e);
            } else if (onBoundary && e.getClickCount() > 1) {
                automaticWidths();
            } else if (onBoundary) {
                left = at;
                from = e.getX();
                moved = false;
                widths = new int[getColumnCount()];
                for (int i = 0; i < widths.length; i++) {
                    widths[i] = getColumnModel().getColumn(i).getWidth();
                }
            }
        }

        @Override public void mouseDragged(MouseEvent e) {
            if (left < 0 || widths.length != getColumnCount()) {
                return;
            }
            int narrowest = Scaling.px(NARROWEST);
            int by = Math.max(Math.min(0, narrowest - widths[left]),
                    Math.min(e.getX() - from, Math.max(0, widths[left + 1] - narrowest)));
            if (by == 0 && !moved) {
                return;
            }
            moved = true;
            for (int i = 0; i < widths.length; i++) {
                int width = widths[i] + (i == left ? by : i == left + 1 ? -by : 0);
                shares.put(columns.get(convertColumnIndexToModel(i)).title, width / (double) getWidth());
            }
            doLayout();
        }

        @Override public void mouseReleased(MouseEvent e) {
            if (left >= 0 && moved) {
                save();
            }
            left = -1;
            if (e.isPopupTrigger()) {
                popup(e);
            }
        }

        private void popup(MouseEvent e) {
            headerMenu().show(getTableHeader(), e.getX(), e.getY());
        }
    }

    void bind(String stroke, Runnable action) {
        getInputMap(WHEN_ANCESTOR_OF_FOCUSED_COMPONENT).put(KeyStroke.getKeyStroke(stroke), stroke);
        getActionMap().put(stroke, new AbstractAction() {
            @Override public void actionPerformed(ActionEvent e) { action.run(); }
        });
    }

    void onOpen(Consumer<T> action) { open = action; }

    /** An own tooltip for the cells of this column. */
    void tip(String title, Function<T, String> text) { tips.put(title, text); }

    void onMenu(Function<T, JPopupMenu> builder) {
        menu = builder;
        addMouseListener(new MouseAdapter() {
            @Override public void mousePressed(MouseEvent e) { popup(e); }
            @Override public void mouseReleased(MouseEvent e) { popup(e); }
            private void popup(MouseEvent e) {
                int row = rowAtPoint(e.getPoint());
                if (e.isPopupTrigger() && row >= 0) {
                    if (!isRowSelected(row)) {
                        setRowSelectionInterval(row, row);
                    }
                    menu.apply(model.rows.get(convertRowIndexToModel(row))).show(DataTable.this, e.getX(), e.getY());
                }
            }
        });
    }

    private void showMenu() {
        if (menu != null && selected() != null) {
            Rectangle cell = getCellRect(getSelectedRow(), 0, true);
            Point at = new Point(cell.x + Scaling.px(20), cell.y + cell.height);
            menu.apply(selected()).show(this, at.x, at.y);
        }
    }

    private void openSelected() {
        T row = selected();
        if (row != null) {
            open.accept(row);
        }
    }

    void setEmptyText(String text) {
        emptyText = text;
        repaint();
    }

    void showExtras(boolean show) {
        place(show ? Set.of() : extraTitles());
    }

    /** Shows every column but these, in the defined order. The first one, the name, always stays. */
    void hideColumns(Set<String> titles) {
        place(titles);
        var sort = getRowSorter().getSortKeys();
        if (!sort.isEmpty() && convertColumnIndexToView(sort.get(0).getColumn()) < 0) {
            getRowSorter().setSortKeys(null);  // no order by a column that cannot be seen
        }
    }

    private void place(Set<String> hidden) {
        all.forEach(this::removeColumn);
        for (int i = 0; i < all.size(); i++) {
            if (i == 0 || !hidden.contains(columns.get(i).title)) {
                addColumn(all.get(i));
            }
        }
    }

    /** All columns there are, shown or not. */
    List<String> titles() {
        return columns.stream().map(Column::title).toList();
    }

    Set<String> extraTitles() {
        return columns.stream().filter(Column::extra).map(Column::title).collect(Collectors.toSet());
    }

    void setRows(List<T> rows, boolean newPrices) {
        List<Object> chosen = selectedRows().stream().map(key).toList();
        if (newPrices) {
            noteChanges(rows);
        }
        updating = true;  // the selection is cleared and put back: listeners should not see that as a new choice
        try {
            model.rows = List.copyOf(rows);
            measure();
            model.fireTableDataChanged();
            for (Object id : chosen) {
                int view = viewOf(id);
                if (view >= 0) {
                    addRowSelectionInterval(view, view);
                }
            }
        } finally {
            updating = false;
        }
    }

    private void noteChanges(List<T> rows) {
        Map<Object, T> before = new HashMap<>();
        model.rows.forEach(r -> before.put(key.apply(r), r));
        long now = System.currentTimeMillis();
        for (T row : rows) {
            T old = before.get(key.apply(row));
            if (old == null) {
                continue;
            }
            Map<Integer, Integer> changed = new HashMap<>();
            for (int c = 0; c < columns.size(); c++) {
                Column<T> column = columns.get(c);
                if (column.flashes && !Objects.equals(column.value.apply(old), column.value.apply(row))) {
                    changed.put(c, Long.compare(((Number) column.value.apply(row)).longValue(),
                            ((Number) column.value.apply(old)).longValue()));
                }
            }
            if (!changed.isEmpty()) {
                flashes.put(key.apply(row), new Flash(changed, now));
            }
        }
        if (!flashes.isEmpty()) {
            flashTimer.start();
        }
    }

    boolean isUpdating() { return updating; }

    boolean select(Object id) {
        int view = viewOf(id);
        if (view >= 0) {
            setRowSelectionInterval(view, view);
        }
        return view >= 0;
    }

    private int viewOf(Object id) {
        for (int i = 0; i < model.rows.size(); i++) {
            if (Objects.equals(key.apply(model.rows.get(i)), id)) {
                return convertRowIndexToView(i);
            }
        }
        return -1;
    }

    /** Ctrl and Shift pick several rows. */
    void multiSelect() { setSelectionMode(ListSelectionModel.MULTIPLE_INTERVAL_SELECTION); }

    /** The selected rows in the order on screen. */
    List<T> selectedRows() {
        List<T> rows = new ArrayList<>();
        for (int row : getSelectedRows()) {
            if (row < getRowCount()) {
                rows.add(model.rows.get(convertRowIndexToModel(row)));
            }
        }
        return rows;
    }

    /** For a tooltip: a text that would be read as HTML is shown as it is written. */
    static String plain(String text) {
        return text != null && BasicHTML.isHTMLString(text) ? "<html>" + escape(text) : text;
    }

    static String escape(String text) {
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;");
    }

    T selected() {
        int row = getSelectedRow();
        return row < 0 || row >= getRowCount() ? null : model.rows.get(convertRowIndexToModel(row));
    }

    /** The rows in the order on screen. */
    List<T> viewRows() {
        List<T> rows = new ArrayList<>();
        for (int i = 0; i < getRowCount(); i++) {
            rows.add(model.rows.get(convertRowIndexToModel(i)));
        }
        return rows;
    }

    /** The columns as shown, for exporting. */
    List<Column<T>> visibleColumns() {
        List<Column<T>> shown = new ArrayList<>();
        for (int i = 0; i < getColumnCount(); i++) {
            shown.add(columns.get(convertColumnIndexToModel(i)));
        }
        return shown;
    }

    /** All columns always fit: they get narrower with the window, and their texts shorter. */
    @Override public boolean getScrollableTracksViewportWidth() { return true; }

    private Font cellFont() {
        return smaller == 0 ? getFont() : getFont().deriveFont(getFont().getSize2D() - smaller);
    }

    private void measure() {
        if (!getFont().equals(measuredWith)) {
            measuredWith = getFont();
            for (String[] texts : widest) {
                Arrays.fill(texts, "");
            }
        }
        FontMetrics fm = getFontMetrics(getFont());
        for (int c = 0; c < columns.size(); c++) {
            Column<T> column = columns.get(c);
            for (Density d : Density.values()) {
                int most = fm.stringWidth(widest[c][d.ordinal()]);
                for (T row : model.rows) {
                    String text = column.kind == Kind.QUALITY && d != Density.TIGHT ? "100" : column.shown(row, d);
                    int width = fm.stringWidth(text);
                    if (width > most) {
                        most = width;
                        widest[c][d.ordinal()] = text;
                    }
                }
            }
        }
    }

    /** What a column needs at this density with this padding and the current font. */
    private int need(int c, Density d, int padding) {
        Column<T> column = columns.get(c);
        FontMetrics fm = getFontMetrics(cellFont());
        String[] title = lines(d == Density.FULL ? column.title : column.shortTitle, fm);
        int header = Math.max(fm.stringWidth(title[0]), fm.stringWidth(title[1]));
        int text = column.kind == Kind.TEXT ? 0 : fm.stringWidth(widest[c][d.ordinal()]);
        int badge = column.kind == Kind.QUALITY ? new Grade("A").getIconWidth() + (d == Density.TIGHT ? 0 : Scaling.px(6)) : 0;
        return Math.max(header, text + badge) + 2 * padding + Scaling.px(3);  // 3: spacing between cells and rounding at 150% scaling
    }

    /** The room an item name should keep before other columns are shortened or, at the end, itself. */
    private int nameRoom(Density d, Column<T> column) {
        return Scaling.px(d == Density.FULL ? column.width : d == Density.SHORT ? 130 : 72) + iconRoom(d, column);
    }

    private static int iconSize(Density d) { return d == Density.TIGHT ? 16 : 22; }

    private static int iconRoom(Density d, Column<?> column) {
        return column.icon == null ? 0 : Scaling.px(iconSize(d)) + Scaling.px(d == Density.TIGHT ? 4 : 8);
    }

    @Override public void doLayout() {
        int room = getWidth(), count = getColumnCount();
        if (room <= 0 || count == 0) {
            return;
        }
        if (!getFont().equals(measuredWith)) {
            measure();
        }
        int[] at = new int[count], wanted = new int[count];
        for (int i = 0; i < count; i++) {
            at[i] = convertColumnIndexToModel(i);
        }
        // From roomy to as tight as it gets; the first step that fits wins.
        int[] paddings = {10, 8, 5, 4, 3, 2, 1, 1};
        float[] sizes = {0, 0, 0, 1, 1, 2, 2, 3};
        Density[] steps = {Density.FULL, Density.SHORT, Density.SHORT, Density.SHORT, Density.TIGHT, Density.TIGHT,
            Density.TIGHT, Density.TIGHT};
        int total = 0;
        for (int step = 0; step < steps.length; step++) {
            padding = Scaling.px(paddings[step]);
            smaller = sizes[step];
            total = 0;
            for (int i = 0; i < count; i++) {
                boolean exact = columns.get(at[i]).first && step < steps.length - 1;
                density[at[i]] = exact ? Density.FULL : steps[step];
                wanted[i] = need(at[i], density[at[i]], padding);
                if (columns.get(at[i]).kind == Kind.TEXT) {
                    wanted[i] = Math.max(wanted[i], nameRoom(steps[step], columns.get(at[i])));
                }
                total += wanted[i];
            }
            if (total <= room) {
                break;
            }
        }
        for (int i = 0; i < count; i++) {  // what is left goes to exact numbers, from left to right
            if (density[at[i]] != Density.FULL && columns.get(at[i]).kind != Kind.TEXT) {
                int more = Math.max(wanted[i], need(at[i], Density.FULL, padding));
                if (total + more - wanted[i] <= room) {
                    density[at[i]] = Density.FULL;
                    total += more - wanted[i];
                    wanted[i] = more;
                }
            }
        }
        Arrays.fill(pad, padding);
        int[] widths = new int[count];
        int used = 0, sum = 0;
        for (int i = 0; i < count; i++) {
            sum += wanted[i];
            int until = (int) ((long) room * sum / total);
            widths[i] = until - used;
            used = until;
        }
        if (byHand(at, widths, room)) {
            for (int i = 0; i < count; i++) {
                fit(at[i], widths[i]);
            }
        }
        for (int i = 0; i < count; i++) {
            TableColumn column = getColumnModel().getColumn(i);
            column.setMinWidth(1);
            column.setPreferredWidth(widths[i]);
            column.setWidth(widths[i]);
        }
        getTableHeader().repaint();
    }

    /**
     * Turns the automatic widths into the ones set by hand, if any column on screen has one. A column without a
     * share keeps its automatic width and the others are scaled into the rest.
     */
    private boolean byHand(int[] at, int[] widths, int room) {
        int count = at.length, known = 0, others = 0;
        double share = 0;
        for (int i = 0; i < count; i++) {
            Double s = shares.get(columns.get(at[i]).title);
            if (s == null) {
                others += widths[i];
            } else {
                known++;
                share += s;
            }
        }
        if (known == 0) {
            return false;
        }
        int rest = room - others;
        double[] exact = new double[count];
        double total = 0;
        for (int i = 0; i < count; i++) {
            Double s = shares.get(columns.get(at[i]).title);
            // no room left for the known ones: then all are scaled together
            exact[i] = s == null ? widths[i] : rest < known * Scaling.px(NARROWEST) ? s * room : rest * s / share;
            total += exact[i];
        }
        double short_ = 0, spare = 0;
        int floor = Scaling.px(FLOOR);
        for (int i = 0; i < count; i++) {
            exact[i] *= room / total;
            short_ += Math.max(0, floor - exact[i]);
            spare += Math.max(0, exact[i] - floor);
        }
        double sum = 0;
        int used = 0;
        for (int i = 0; i < count; i++) {
            if (short_ > 0 && spare > short_) {
                exact[i] = exact[i] < floor ? floor : exact[i] - short_ * (exact[i] - floor) / spare;
            }
            sum += exact[i];
            int until = (int) Math.round(sum);
            widths[i] = until - used;
            used = until;
        }
        return true;
    }

    /** The fullest way of writing this column that fits its width, with less padding before shorter texts. */
    private void fit(int c, int width) {
        Column<T> column = columns.get(c);
        for (Density d : Density.values()) {
            for (int p : new int[] {padding, Math.min(padding, Scaling.px(4))}) {
                int wanted = need(c, d, p);
                if (column.kind == Kind.TEXT) {
                    wanted = Math.max(wanted, nameRoom(d, column));
                }
                if (wanted <= width) {
                    density[c] = d;
                    pad[c] = p;
                    return;
                }
            }
        }
        density[c] = Density.TIGHT;
        pad[c] = Math.min(padding, Scaling.px(2));
    }

    /** A title over at most two lines, broken where the longest line is shortest. */
    private static String[] lines(String title, FontMetrics fm) {
        String[] best = {title, ""};
        for (int i = title.indexOf(' '); i > 0; i = title.indexOf(' ', i + 1)) {
            String a = title.substring(0, i), b = title.substring(i + 1);
            if (Math.max(fm.stringWidth(a), fm.stringWidth(b)) < Math.max(fm.stringWidth(best[0]), fm.stringWidth(best[1]))) {
                best = new String[] {a, b};
            }
        }
        return best;
    }

    /** The look and feel's own header, with the title over two lines when the column is narrow. */
    private final class Header implements TableCellRenderer {
        @Override public Component getTableCellRendererComponent(JTable t, Object value, boolean sel, boolean focus, int row, int col) {
            Component c = getTableHeader().getDefaultRenderer().getTableCellRendererComponent(t, value, sel, focus, row, col);
            if (c instanceof JLabel label) {
                Column<T> column = columns.get(convertColumnIndexToModel(col));
                int padding = pad[convertColumnIndexToModel(col)];
                String title = density[convertColumnIndexToModel(col)] == Density.FULL ? column.title : column.shortTitle;
                FontMetrics fm = getFontMetrics(cellFont());
                label.setFont(cellFont());
                String[] parts = lines(title, fm);
                boolean broken = !parts[1].isEmpty() && fm.stringWidth(title) > getColumnModel().getColumn(col).getWidth() - 2 * padding;
                label.setText(broken ? "<html><div align=center>" + parts[0] + "<br>" + parts[1] + "</div></html>" : title);
                label.setHorizontalAlignment(SwingConstants.CENTER);  // also above text, whose cells stay left
                label.setBorder(BorderFactory.createEmptyBorder(Scaling.px(8), padding, Scaling.px(4), padding));
                label.setPreferredSize(new Dimension(10, 2 * getFontMetrics(getFont()).getHeight() + Scaling.px(14)));
                label.setToolTipText(column.title);
            }
            return c;
        }
    }

    @Override protected void paintComponent(Graphics graphics) {
        super.paintComponent(graphics);
        if (getRowCount() == 0 && !emptyText.isEmpty()) {
            Graphics2D g = (Graphics2D) graphics.create();
            g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING, RenderingHints.VALUE_TEXT_ANTIALIAS_ON);
            g.setColor(Theme.muted());
            g.setFont(getFont());
            Rectangle seen = getVisibleRect();
            g.drawString(emptyText, seen.x + Math.max(Scaling.px(8), (seen.width - g.getFontMetrics().stringWidth(emptyText)) / 2), seen.y + Scaling.px(40));
            g.dispose();
        }
    }

    private final class Cell extends DefaultTableCellRenderer {
        Cell() { putClientProperty("html.disable", true); }

        @Override public Component getTableCellRendererComponent(JTable t, Object value, boolean sel, boolean focus, int row, int col) {
            super.getTableCellRendererComponent(t, value, sel, false, row, col);
            int c = convertColumnIndexToModel(col);
            Column<T> column = columns.get(c);
            T record = model.rows.get(convertRowIndexToModel(row));
            int padding = pad[c];
            setHorizontalAlignment(column.kind == Kind.TEXT ? SwingConstants.LEFT : SwingConstants.CENTER);
            String full = column.text.apply(record), text = column.shown(record, density[c]);
            setFont(cellFont());
            setIcon(null);
            setToolTipText(null);
            if (column.icon != null) {
                setIcon(ItemIcons.icon(column.icon.applyAsInt(record), iconSize(density[c])));
                setIconTextGap(iconRoom(density[c], column) - Scaling.px(iconSize(density[c])));
            }
            if (column.kind == Kind.QUALITY) {  // the text is "A  71": the grade goes in the box
                String[] parts = full.split("\\s+", 2);
                setIcon(new Grade(parts[0]));
                setIconTextGap(density[c] == Density.TIGHT ? 0 : Scaling.px(6));
                text = density[c] == Density.TIGHT || parts.length < 2 ? "" : parts[1];
                setToolTipText("Quality " + parts[0] + (parts.length < 2 ? "" : ", " + parts[1] + " out of 100"));
            } else if (!text.equals(full)
                    || getFontMetrics(getFont()).stringWidth(full) > getColumnModel().getColumn(col).getWidth() - 2 * padding
                            - iconRoom(density[c], column)) {
                setToolTipText(plain(full));
            }
            if (tips.containsKey(column.title)) {
                setToolTipText(tips.get(column.title).apply(record));
            }
            setText(text);
            Color ink = sel ? t.getSelectionForeground() : t.getForeground();
            if (!sel && column.kind == Kind.TREND) {
                int rank = ((Number) column.value.apply(record)).intValue();
                ink = rank == 3 ? Theme.good() : rank == 1 ? Theme.bad() : ink;
            }
            setForeground(ink);
            Color back = sel ? t.getSelectionBackground() : t.getBackground();
            Flash flash = flashes.get(key.apply(record));
            int direction = flash == null ? 0 : flash.directions.getOrDefault(c, 0);
            if (direction != 0 && !sel) {
                double left = 1 - (System.currentTimeMillis() - flash.start) / (double) FLASH_MS;
                back = Theme.mix(back, direction > 0 ? Theme.good() : Theme.bad(), left * 0.45);
            }
            setBackground(back);
            setBorder(BorderFactory.createEmptyBorder(0, padding, 0, padding));
            return this;
        }
    }
}
