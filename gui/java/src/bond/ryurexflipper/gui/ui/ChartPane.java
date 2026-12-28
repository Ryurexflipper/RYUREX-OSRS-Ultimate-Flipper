package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.ChartStyle;
import bond.ryurexflipper.gui.core.ChartTime;
import bond.ryurexflipper.gui.core.Drawings;
import bond.ryurexflipper.gui.core.History;
import bond.ryurexflipper.gui.core.Model.World;
import bond.ryurexflipper.gui.core.PriceFeed;
import com.formdev.flatlaf.FlatClientProperties;
import java.awt.BorderLayout;
import java.awt.Component;
import java.awt.Container;
import java.awt.Dimension;
import java.awt.LayoutManager;
import java.util.ArrayList;
import java.util.List;
import java.util.function.IntUnaryOperator;
import javax.swing.*;

/** The price history of one item: time ranges and view buttons above, drawing tools on the left, and a larger window. */
final class ChartPane extends JPanel {
    private final App app;
    private final Prices prices;
    private final DrawingBoard board = new DrawingBoard(Drawings.open());
    private final PriceChart chart = new PriceChart(board);
    private final JTextArea note = new JTextArea();
    private final List<JToggleButton> rangeButtons = new ArrayList<>();
    private ChartWindow large;  // null while it is closed
    private Component near = this;
    private Runnable closed = () -> {};
    private final JPanel top;
    private ChartTime step = ChartStyle.shared().time();
    private int item;  // 0: none
    private String name = "";
    private int chartNumber;
    private boolean chartPending;

    ChartPane(App app, Prices prices) {
        super(new BorderLayout(0, 6));
        this.app = app;
        this.prices = prices;
        note.setEditable(false);
        note.setFocusable(false);
        note.setLineWrap(true);
        note.setWrapStyleWord(true);
        note.setOpaque(false);
        note.setBorder(BorderFactory.createEmptyBorder());
        note.setVisible(false);
        ChartTools tools = new ChartTools(chart, this::enlarge);
        chart.onLarger(this::enlarge);
        top = row(ranges(), tools);
        add(top, BorderLayout.NORTH);
        add(beside(tools, chart));
        add(note, BorderLayout.SOUTH);
        chart.showMessage("Select an item");
    }

    /** The time ranges with the view buttons at the right end of their row. */
    static JPanel row(JComponent ranges, ChartTools tools) {
        JPanel view = new JPanel(new BorderLayout());
        view.add(tools.view, BorderLayout.NORTH);
        JPanel row = new JPanel(new BorderLayout(4, 0));
        row.add(ranges);
        row.add(view, BorderLayout.EAST);
        return row;
    }

    /**
     * Puts a button in the row of times, its right edge where the table above ends. edge: where that is, for a given
     * width. When the times need that room on one line, the button comes right after them. In a row too narrow for
     * both on one line, it goes under the view buttons.
     */
    void tableButton(JButton button, IntUnaryOperator edge) {
        Component ranges = ((BorderLayout) top.getLayout()).getLayoutComponent(BorderLayout.CENTER);
        Component view = ((BorderLayout) top.getLayout()).getLayoutComponent(BorderLayout.EAST);
        button.putClientProperty(FlatClientProperties.STYLE, "font: -1; margin: 3,8,3,8");
        top.setLayout(new LayoutManager() {
            @Override public void addLayoutComponent(String name, Component c) {}
            @Override public void removeLayoutComponent(Component c) {}
            @Override public Dimension minimumLayoutSize(Container c) { return preferredLayoutSize(c); }
            @Override public Dimension preferredLayoutSize(Container c) {
                int right = view.getPreferredSize().height
                        + (narrow(c.getWidth()) ? 2 + button.getPreferredSize().height : 0);
                return new Dimension(oneLine(), Math.max(ranges.getPreferredSize().height, right));
            }

            private int oneLine() {
                return line() + 4 + button.getPreferredSize().width + 4 + view.getPreferredSize().width;
            }

            private boolean narrow(int width) {
                return width > 0 && width < oneLine();
            }

            /** How wide the times are on one line. */
            private int line() {
                int width = 0;
                for (Component c : ((Container) ranges).getComponents()) {
                    width += c.getPreferredSize().width;
                }
                return width;
            }

            @Override public void layoutContainer(Container c) {
                int width = c.getWidth(), height = c.getHeight();
                Dimension own = button.getPreferredSize();
                int side = view.getPreferredSize().width;
                if (narrow(width)) {
                    int column = Math.max(side, own.width), under = view.getPreferredSize().height;
                    ranges.setBounds(0, 0, Math.max(0, width - column - 4), height);
                    view.setBounds(width - side, 0, side, under);
                    button.setBounds(width - own.width, under + 2, own.width, own.height);
                    return;
                }
                int room = Math.max(0, width - side - 4);
                int x = Math.min(edge.applyAsInt(width), room) - own.width;
                if (x < line() + 4) {
                    x = Math.min(line() + 4, room - own.width);
                }
                ranges.setBounds(0, 0, Math.max(0, x - 4), height);
                button.setBounds(x, 0, own.width, Math.min(own.height, height));
                view.setBounds(width - side, 0, side, height);
            }
        });
        top.add(button);
    }

    /** The chart with the drawing tools on its left. */
    static JPanel beside(ChartTools tools, PriceChart chart) {
        JPanel side = new JPanel(new BorderLayout());
        side.add(tools.side, BorderLayout.NORTH);
        JPanel both = new JPanel(new BorderLayout(4, 0));
        both.add(side, BorderLayout.WEST);
        both.add(chart);
        return both;
    }

    /** A row of range buttons. The larger window has its own row; both show the same choice. */
    private JPanel ranges() {
        JPanel ranges = new JPanel(new WrapLayout(0, 2));
        ranges.setBorder(BorderFactory.createEmptyBorder(-2, 0, -2, 0));
        WrapLayout.follow(ranges);
        ButtonGroup group = new ButtonGroup();
        for (ChartTime time : ChartTime.values()) {
            if (time == ChartTime.FIRST_PERIOD) {  // point sizes before it, periods from here on
                JSeparator between = new JSeparator(SwingConstants.VERTICAL);
                between.setPreferredSize(new Dimension(11, 18));
                ranges.add(between);
            }
            JToggleButton b = new TextToggle(time.label, null);
            b.setSelected(time == step);
            b.setToolTipText(time.tip);
            b.addActionListener(e -> {
                step = time;
                ChartStyle.shared().time(time);
                rangeButtons.stream().filter(other -> other.getText().equals(time.label)).forEach(other -> other.setSelected(true));
                message("Loading...");
                loadChart();
            });
            group.add(b);
            rangeButtons.add(b);
            ranges.add(b);
        }
        return ranges;
    }

    /** The chart in its own window, or that window to the front. */
    void enlarge() {
        if (large != null) {
            large.frame.setExtendedState(large.frame.getExtendedState() & ~JFrame.ICONIFIED);
            large.frame.toFront();
            return;
        }
        List<JToggleButton> before = List.copyOf(rangeButtons);
        large = new ChartWindow(board, ranges(), near, () -> {
            rangeButtons.retainAll(before);
            board.removeListener(large.chart.boardListener());
            large = null;
            closed.run();
        });
        large.item(item, name);
        large.chart.copy(chart);
        large.note(note());
        large.frame.setVisible(true);
    }

    /** For a pane that is not on screen itself: its window opens over this one. */
    void near(Component window) { near = window; }

    /** Runs after the larger window was closed. */
    void onClosed(Runnable action) { closed = action; }

    /** When the pane is no longer used. */
    void release() {
        chartNumber++;
        board.close();
    }

    ChartWindow large() { return large; }
    PriceChart chart() { return chart; }
    int item() { return item; }
    String itemName() { return name; }

    private void message(String text) {
        chart.showMessage(text);
        if (large != null) {
            large.chart.showMessage(text);
        }
    }

    /** Shows this item. reload: the prices are new, so load again also when the item is the same. */
    void show(int id, String text, boolean reload) {
        if (id <= 0) {
            clear();
            return;
        }
        boolean other = item != id;
        item = id;
        name = text;
        chart.itemName(text);
        if (large != null) {
            large.chart.itemName(text);
        }
        live(livePrice());
        if (other) {
            if (large != null) {
                large.item(id, text);
            }
            message("Loading...");
        }
        if (reload && step != ChartTime.ALL || other) {  // the saved history hardly moves: not on every refresh
            loadChart();
        }
    }

    /** Midway between the prices of this moment, or 0 when one of them is missing. */
    private long livePrice() {
        PriceFeed.Market market = prices.market();
        if (market == null || market.world() != app.settings().world()) {
            return 0;
        }
        long low = market.low(item), high = market.high(item);
        return low > 0 && high > 0 ? Math.round((low + high) / 2.0) : 0;
    }

    private void live(long price) {
        chart.live(price);
        if (large != null) {
            large.chart.live(price);
        }
    }

    void clear() {
        item = 0;
        live(0);
        name = "";
        chartNumber++;
        chartPending = false;
        if (large != null) {
            large.item(0, "");
        }
        showNote("");
        message("Select an item");
        board.show(app.settings().world(), 0);
    }

    /** As clicking the range button with this text. */
    void chooseRange(String label) {
        rangeButtons.stream().filter(b -> b.getText().equals(label)).findFirst().ifPresent(JToggleButton::doClick);
    }

    String note() {
        return note.getText();
    }

    boolean settled() {
        return item > 0 && !chartPending;
    }

    private void loadChart() {
        if (item <= 0) {
            return;
        }
        int number = ++chartNumber;
        int id = item;
        ChartTime wanted = step;
        World world = app.settings().world();
        board.show(world, id);
        chartPending = true;
        if (wanted != ChartTime.ALL) {
            showNote("");
        }
        app.background(() -> switch (wanted) {
            case M1 -> new History.Saved(app.history.get().minutes(world, id), "");
            case M15 -> app.history.get().quarters(world, id);
            case M30 -> app.history.get().halfHours(world, id);
            case ALL -> app.history.get().everything(world, id);
            default -> wanted.shape(world, prices.feed().series(world, id, wanted.series), System.currentTimeMillis() / 1000);
        }, loaded -> {
            if (number == chartNumber) {
                chartPending = false;
                chart.showPoints(loaded.points());
                if (large != null) {
                    large.chart.showPoints(loaded.points());
                }
                showNote(loaded.note());
            }
        }, error -> {
            if (number == chartNumber) {
                chartPending = false;
                message("Price history unavailable");
                showNote("");
            }
        });
    }

    private void showNote(String text) {
        note.setText(text);
        note.setVisible(text != null && !text.isEmpty());
        note.setForeground(Theme.muted());
        if (large != null) {
            large.note(text);
        }
        revalidate();
    }

    /** At least this high, the chart itself. */
    void chartHeight(int pixels) {
        chart.setPreferredSize(new Dimension(chart.getPreferredSize().width, pixels));
        chart.setMinimumSize(new Dimension(chart.getMinimumSize().width, pixels));
    }
}
