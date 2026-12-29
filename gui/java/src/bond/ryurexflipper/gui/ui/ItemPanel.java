package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Model.Flip;
import bond.ryurexflipper.gui.core.Model.Item;
import com.formdev.flatlaf.FlatClientProperties;
import java.awt.BorderLayout;
import java.awt.Color;
import java.awt.Dimension;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.GridLayout;
import java.awt.Insets;
import java.awt.Rectangle;
import java.awt.RenderingHints;
import javax.swing.*;

/** The selected item: facts and actions. Its price history is in graph, below the tab's table or under the facts. */
final class ItemPanel extends JPanel implements Scrollable {
    /** Under the facts the chart is at least this high: times and drawing tools all fit. */
    private static final int SIDE_HEIGHT = 340;

    /** The slightly raised box around one fact. */
    private static final class Tile extends JPanel {
        Tile() {
            super(new BorderLayout(0, 2));
            setOpaque(false);
            setBorder(BorderFactory.createEmptyBorder(7, 10, 7, 6));
        }

        @Override protected void paintComponent(Graphics graphics) {
            Graphics2D g = (Graphics2D) graphics.create();
            g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
            g.setColor(Theme.mix(Theme.surface(), Theme.ink(), 0.05));
            g.fillRoundRect(0, 0, getWidth(), getHeight(), 10, 10);
            g.dispose();
        }
    }

    private final App app;
    private final Prices prices;
    final ChartPane graph;
    private final JLabel name = new JLabel("No item selected");
    private final JLabel[] facts = new JLabel[6];
    private final JButton open = new JButton("Open on website");
    private final JButton watch = new JButton("Watch");
    private final JButton alert = new JButton("Set alert...");
    private final JButton block = new JButton("Block");
    private final JButton copy = new JButton("Copy name");
    private final JButton plugin = new JButton("Open in plugin");
    private final JButton[] actions = {open, plugin, watch, alert, block, copy};
    private Flip item;

    ItemPanel(App app, Prices prices) {
        super(new BorderLayout(0, 8));
        this.app = app;
        this.prices = prices;
        setBorder(BorderFactory.createEmptyBorder(4, 8, 0, 0));

        JPanel head = new JPanel(new BorderLayout(0, 10));
        name.putClientProperty(FlatClientProperties.STYLE, "font: bold +6");
        name.putClientProperty("html.disable", true);
        name.setMinimumSize(new Dimension(50, 30));
        name.setPreferredSize(new Dimension(50, 30));
        name.setIconTextGap(10);
        head.add(name, BorderLayout.NORTH);
        JPanel tiles = new JPanel(new GridLayout(2, 3, 6, 6));
        String[] titles = {"Buy at", "Sell at", "Profit each", "Est. profit", "ROI", "Buy limit"};
        for (int i = 0; i < titles.length; i++) {
            JLabel title = new JLabel(titles[i]) {  // the grey of switched off controls is too light on the box
                @Override public Color getForeground() { return Theme.muted(); }
            };
            title.putClientProperty(FlatClientProperties.STYLE, "font: -1");
            facts[i] = new JLabel("-");
            facts[i].putClientProperty(FlatClientProperties.STYLE, "font: bold +2");
            for (JLabel label : new JLabel[] {title, facts[i]}) {
                label.setMinimumSize(new Dimension(20, 10));  // a very long number is shortened, not the panel widened
            }
            JPanel tile = new Tile();
            tile.setToolTipText(i == 2 || i == 3 ? "After tax" : null);
            tile.add(title, BorderLayout.NORTH);
            tile.add(facts[i]);
            tiles.add(tile);
        }
        head.add(tiles);
        JPanel buttons = new JPanel(new GridLayout(2, 3, 6, 6));
        for (JButton b : actions) {
            b.setEnabled(false);
            b.setMargin(new Insets(4, 4, 4, 4));
            buttons.add(b);
        }
        head.add(buttons, BorderLayout.SOUTH);

        graph = new ChartPane(app, prices);
        add(head, BorderLayout.NORTH);

        open.addActionListener(e -> app.openSite(item.name()));
        plugin.addActionListener(e -> app.openInPlugin(item.id(), item.name()));
        watch.addActionListener(e -> app.watch(item.id(), !app.watched(item.id())));
        alert.addActionListener(e -> AlertDialog.add(app, prices, new Item(item.id(), item.name())));
        block.addActionListener(e -> app.block(new Item(item.id(), item.name())));
        copy.addActionListener(e -> app.copy(item.name()));
        app.onListsChanged(this::labelWatch);
    }

    /** Takes the chart under the facts, where it fills the height that is left; false: it has gone back. */
    void holdChart(boolean here) {
        if (here) {
            Scaling.preferred(graph, 50, SIDE_HEIGHT);
        } else {
            graph.setPreferredSize(null);
        }
        if (here) {
            add(graph);
        }
        revalidate();
        repaint();
    }

    boolean holdsChart() {
        return graph.getParent() == this;
    }

    /** The chart in its own window, or that window to the front. */
    void enlarge() {
        graph.enlarge();
    }

    ChartWindow large() { return graph.large(); }
    PriceChart chart() { return graph.chart(); }

    void show(Flip f, boolean reloadChart) {
        boolean other = item == null || item.id() != f.id();
        item = f;
        name.setText(f.name());
        name.setToolTipText(f.name());
        if (other) {
            name.setIcon(ItemIcons.icon(f.id(), 30));
        }
        String[] values = {Fmt.gp(f.buy()), Fmt.gp(f.sell()), Fmt.gp(f.profitUnit()), Fmt.gp(f.estProfit()), Fmt.roi(f.roi()),
            f.limit() > 0 ? Fmt.gp(f.limit()) : "-"};
        for (int i = 0; i < values.length; i++) {
            facts[i].setText(values[i]);
        }
        for (JButton b : actions) {
            b.setEnabled(true);
        }
        labelWatch();
        graph.show(f.id(), f.name(), reloadChart);
    }

    void clear() {
        item = null;
        name.setText("No item selected");
        name.setToolTipText(null);
        name.setIcon(null);
        for (JLabel fact : facts) {
            fact.setText("-");
        }
        for (JButton b : actions) {
            b.setEnabled(false);
        }
        graph.clear();
    }

    /** As clicking the range button with this text. */
    void chooseRange(String label) {
        graph.chooseRange(label);
    }

    String chartNote() {
        return graph.note();
    }

    boolean chartSettled() {
        return item != null && graph.settled();
    }

    private void labelWatch() {
        watch.setText(item != null && app.watched(item.id()) ? "Unwatch" : "Watch");
    }

    // As wide as the scroll pane; scrolls only when the window is too low for everything. A chart held here has a
    // minimum of its own, SIDE_HEIGHT, so then the preferred height counts.
    @Override public boolean getScrollableTracksViewportWidth() { return true; }
    @Override public boolean getScrollableTracksViewportHeight() {
        return getParent() != null
                && getParent().getHeight() >= (holdsChart() ? getPreferredSize() : getMinimumSize()).height;
    }
    @Override public Dimension getPreferredScrollableViewportSize() { return getPreferredSize(); }
    @Override public int getScrollableUnitIncrement(Rectangle r, int orientation, int direction) { return 16; }
    @Override public int getScrollableBlockIncrement(Rectangle r, int orientation, int direction) { return r.height - 16; }
}
