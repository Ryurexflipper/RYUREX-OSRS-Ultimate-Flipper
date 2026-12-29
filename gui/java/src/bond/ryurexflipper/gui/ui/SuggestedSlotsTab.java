package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.AppFiles;
import bond.ryurexflipper.gui.core.Model.Filters;
import bond.ryurexflipper.gui.core.Model.Flip;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.PriceFeed;
import bond.ryurexflipper.gui.core.SlotChoices;
import bond.ryurexflipper.gui.core.SuggestedSlots;
import bond.ryurexflipper.gui.core.SuggestedSlots.Options;
import bond.ryurexflipper.gui.core.SuggestedSlots.Pick;
import bond.ryurexflipper.gui.core.SuggestedSlots.Result;
import bond.ryurexflipper.gui.core.SuggestedSlots.Risk;
import bond.ryurexflipper.gui.core.TakeTime;
import com.formdev.flatlaf.FlatClientProperties;
import java.awt.BasicStroke;
import java.awt.BorderLayout;
import java.awt.CardLayout;
import java.awt.Color;
import java.awt.Dimension;
import java.awt.Font;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.GridLayout;
import java.awt.Insets;
import java.awt.Rectangle;
import java.awt.RenderingHints;
import java.awt.event.ComponentAdapter;
import java.awt.event.ComponentEvent;
import java.awt.event.HierarchyEvent;
import java.awt.geom.RoundRectangle2D;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.function.Supplier;
import java.util.stream.Collectors;
import javax.swing.*;
import javax.swing.event.DocumentEvent;
import javax.swing.event.DocumentListener;

/** Suggested slots: an item for each Grand Exchange slot, with the prices, the quantity and an estimate of the time. */
final class SuggestedSlotsTab extends JPanel {
    private static final int CARD_WIDTH = 226, GAP = 10;

    private record Hours(String title, double hours) {
        @Override public String toString() { return title; }
    }

    private final App app;
    private final Prices prices;
    private final List<Card> cards = new ArrayList<>();
    private final Grid grid = new Grid();
    private final JLabel summary = new Muted(" ", Theme::ink);
    private final JTextField bank = new JTextField(11);
    private final JComboBox<Hours> longest = new JComboBox<>(new Hours[] {new Hours("4 hours", 4), new Hours("8 hours", 8),
            new Hours("12 hours", 12), new Hours("1 day", 24), new Hours("2 days", 48), new Hours("Any", 1e6)});
    private final JComboBox<String> game = new JComboBox<>(new String[] {"Members (8)", "Free-to-play (3)"});
    private final JComboBox<Risk> risk = new JComboBox<>(Risk.values());
    private final JButton again = new JButton("Show skipped again");
    private final Set<Integer> skipped = new HashSet<>();
    private final Timer typing = new Timer(300, e -> compute(false));
    private PriceFeed.Market shown;
    private int number;
    /** As saved; the writer takes the newest, so quick changes cannot land in the wrong order. */
    private volatile SlotChoices choices;
    private final Object writing = new Object();

    SuggestedSlotsTab(App app, Prices prices) {
        super(new BorderLayout(0, 10));
        this.app = app;
        this.prices = prices;
        setBorder(BorderFactory.createEmptyBorder(10, 0, 0, 0));

        summary.setMinimumSize(new Dimension(10, 10));
        JPanel top = new JPanel(new BorderLayout(12, 0));
        top.add(summary);
        top.add(new Muted("Estimates from past prices and volumes, no promise of profit", Theme::muted), BorderLayout.EAST);
        add(top, BorderLayout.NORTH);

        for (int i = 0; i < SuggestedSlots.MEMBER_SLOTS; i++) {
            cards.add(new Card());
            grid.add(cards.get(i));
        }
        JScrollPane scroll = new JScrollPane(grid);
        scroll.setBorder(BorderFactory.createEmptyBorder());
        scroll.setHorizontalScrollBarPolicy(ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER);
        scroll.getVerticalScrollBar().setUnitIncrement(24);
        add(scroll);

        choices = app.testing ? SlotChoices.USUAL : SlotChoices.load(AppFiles.config());
        bank.setText(choices.bank() > 0 ? Fmt.gp(choices.bank()) : "");
        longest.setSelectedIndex(SlotChoices.HOURS.indexOf(choices.hours()));
        game.setSelectedIndex(choices.members() ? 0 : 1);
        risk.setSelectedItem(choices.risk());
        JPanel controls = new JPanel(new WrapLayout(8, 4));
        controls.setBorder(BorderFactory.createEmptyBorder(-4, -8, -4, -8));
        WrapLayout.follow(controls);
        field(controls, "Bank", bank, "Money to spread over the slots, such as 50m. Empty: the bank of the Flipping tab.");
        field(controls, "Longest time", longest, "To buy and sell one slot, by the middle of the estimate. One in four can take much longer.");
        field(controls, "Slots", game, "Free-to-play worlds have 3 slots and only free items");
        field(controls, "Risk", risk, "Careful: busy, steady items with grade A or S. Bold also allows quieter items, grade C and wider margins.");
        again.setPreferredSize(new Dimension(Scaling.unpx(again.getPreferredSize().width) + 6, 32));
        again.setVisible(false);
        controls.add(again);
        add(controls, BorderLayout.SOUTH);

        typing.setRepeats(false);
        bank.getDocument().addDocumentListener(new DocumentListener() {
            @Override public void insertUpdate(DocumentEvent e) { typing.restart(); }
            @Override public void removeUpdate(DocumentEvent e) { typing.restart(); }
            @Override public void changedUpdate(DocumentEvent e) {}
        });
        for (JComboBox<?> box : List.of(longest, game, risk)) {
            box.addActionListener(e -> compute(false));
        }
        again.addActionListener(e -> {
            skipped.clear();
            compute(false);
        });
        prices.onChange(fresh -> compute(true));
        app.onListsChanged(() -> compute(true));
        new Timer(30_000, e -> compute(true)).start();  // prices get older, also without a refresh
        addHierarchyListener(e -> {  // nothing is worked out until the tab is looked at
            if ((e.getChangeFlags() & HierarchyEvent.SHOWING_CHANGED) != 0 && isShowing()) {
                compute(true);
            }
        });
        show(new Result(List.of(), SuggestedSlots.MEMBER_SLOTS, 0, "Loading prices..."), 0);
    }

    private static void field(JPanel to, String text, JComponent input, String tip) {
        JLabel label = new JLabel(text);
        label.setLabelFor(input);
        label.setToolTipText(tip);
        input.setToolTipText(tip);
        input.setPreferredSize(new Dimension(Scaling.unpx(input.getPreferredSize().width) + 4, 32));
        to.add(label);
        to.add(input);
    }

    /** True when the cards show the prices that were loaded last. */
    boolean upToDate() {
        return shown != null && shown == prices.market();
    }

    /** Saves what is picked when it differs from last time. bank: 0 when the field is empty. */
    private void remember(long bank) {
        SlotChoices now = new SlotChoices(bank, SlotChoices.HOURS.get(longest.getSelectedIndex()), game.getSelectedIndex() == 0,
                (Risk) risk.getSelectedItem());
        if (app.testing || now.equals(choices)) {
            return;
        }
        choices = now;
        app.background(() -> {
            synchronized (writing) {
                SlotChoices.save(AppFiles.config(), choices);
            }
            return true;
        }, ok -> {}, e -> app.messages.error("Could not save the choices: " + App.reason(e)));
    }

    /** keep: an item on screen keeps its slot for as long as it is good enough. */
    private void compute(boolean keep) {
        if (!isShowing()) {
            return;
        }
        int mine = ++number;
        PriceFeed.Market market = prices.market();
        boolean members = game.getSelectedIndex() == 0;
        int slots = members ? SuggestedSlots.MEMBER_SLOTS : SuggestedSlots.FREE_SLOTS;
        if (market == null) {
            shown = null;
            show(new Result(List.of(), slots, 0, prices.error().isEmpty() ? "Loading prices..." : "Prices unavailable: " + prices.error()), 0);
            return;
        }
        Filters filters = app.settings().filters();
        bank.putClientProperty(FlatClientProperties.PLACEHOLDER_TEXT, filters.bank() > 0 ? Fmt.gp(filters.bank()) : "not filled in");
        Long typed;
        try {
            typed = Fmt.amount(bank.getText());
            bank.putClientProperty(FlatClientProperties.OUTLINE, null);
        } catch (NumberFormatException e) {
            bank.putClientProperty(FlatClientProperties.OUTLINE, FlatClientProperties.OUTLINE_ERROR);
            return;
        }
        remember(typed == null ? 0 : typed);
        Options options = new Options(typed == null ? filters.bank() : typed, ((Hours) longest.getSelectedItem()).hours, members, (Risk) risk.getSelectedItem());
        Set<Integer> blocked = app.settings().blocked().stream().map(Item::id).collect(Collectors.toSet());
        Set<Integer> skips = Set.copyOf(skipped), onScreen = keep ? onScreen() : Set.of();
        app.background(() -> SuggestedSlots.pick(market, filters, options, blocked, skips, onScreen, System.currentTimeMillis() / 1000), result -> {
            if (mine == number) {
                shown = market;
                show(result, options.bank());
            }
        }, error -> {
            if (mine == number) {
                show(new Result(List.of(), slots, 0, "Could not work out the suggestions: " + App.reason(error)), 0);
            }
        });
    }

    private Set<Integer> onScreen() {
        return cards.stream().filter(c -> c.pick != null).map(c -> c.pick.flip().id()).collect(Collectors.toSet());
    }

    /** An item that is still suggested keeps its place; the others fill the gaps. */
    private void show(Result result, long budget) {
        List<Pick> left = new ArrayList<>(result.picks());
        Pick[] places = new Pick[cards.size()];
        for (int i = 0; i < result.slots(); i++) {
            Pick old = cards.get(i).pick;
            for (Pick p : result.picks()) {
                if (old != null && p.flip().id() == old.flip().id()) {
                    places[i] = p;
                    left.remove(p);
                }
            }
        }
        boolean told = false;
        for (int i = 0; i < places.length; i++) {
            if (i < result.slots() && places[i] == null && !left.isEmpty()) {
                places[i] = left.remove(0);
            }
            cards.get(i).setVisible(i < result.slots());
            cards.get(i).show(places[i], told ? "" : result.shortage());
            told |= i < result.slots() && places[i] == null;
        }
        double perHour = result.picks().stream().mapToDouble(Pick::profitPerHour).sum();
        summary.setText(result.picks().isEmpty() ? "No suggestions" : String.format(Locale.US, "%d of %d slots  |  %s of %s gp used  |  about %s gp profit per hour together",
                result.picks().size(), result.slots(), Fmt.brief(result.spent(), 4), Fmt.brief(budget, 4), Fmt.brief(Math.round(perHour), 3)));
        summary.setToolTipText(summary.getText());
        again.setVisible(!skipped.isEmpty());
        grid.revalidate();
        repaint();
    }

    private static class Muted extends JLabel {
        private final Supplier<Color> ink;
        Muted(String text, Supplier<Color> ink) {
            super(text);
            this.ink = ink;
            putClientProperty("html.disable", true);
        }
        @Override public Color getForeground() { return ink == null ? super.getForeground() : ink.get(); }  // follows the theme
    }

    /** Up to four cards next to each other, fewer when they would become too narrow. */
    private static final class Grid extends JPanel implements Scrollable {
        private final GridLayout layout = new GridLayout(0, 4, GAP, GAP);

        Grid() {
            setLayout(layout);
            addComponentListener(new ComponentAdapter() {
                @Override public void componentResized(ComponentEvent e) { fit(); }
            });
        }

        private void fit() {
            int columns = Math.max(1, Math.min(4, (getWidth() + Scaling.px(GAP)) / (Scaling.px(CARD_WIDTH) + Scaling.px(GAP))));
            if (getWidth() > 0 && columns != layout.getColumns()) {
                layout.setColumns(columns);
                revalidate();
            }
        }

        @Override public void doLayout() {
            fit();
            int columns = layout.getColumns(), i = 0;
            int gap = Scaling.px(GAP);
            int width = (getWidth() - (columns - 1) * gap) / columns, high = 0, lines = 0;
            for (java.awt.Component c : getComponents()) {
                if (c.isVisible()) {
                    high = Math.max(high, c.getPreferredSize().height);
                    lines = i++ / columns + 1;
                }
            }
            int height = Math.max(high, Math.min(high + Scaling.px(60), (getHeight() - (lines - 1) * gap) / Math.max(1, lines)));
            i = 0;
            for (java.awt.Component c : getComponents()) {
                if (c.isVisible()) {
                    c.setBounds(i % columns * (width + gap), i / columns * (height + gap), width, height);
                    i++;
                }
            }
        }

        @Override public Dimension getPreferredSize() {
            int columns = layout.getColumns(), count = 0, high = 0;
            for (java.awt.Component c : getComponents()) {
                if (c.isVisible()) {
                    count++;
                    high = Math.max(high, c.getPreferredSize().height);
                }
            }
            int lines = (count + columns - 1) / columns;
            return new Dimension(Scaling.px(CARD_WIDTH), lines * high + Math.max(0, lines - 1) * Scaling.px(GAP));
        }

        @Override public Dimension getPreferredScrollableViewportSize() { return getPreferredSize(); }
        @Override public int getScrollableUnitIncrement(Rectangle seen, int orientation, int direction) { return 24; }
        @Override public int getScrollableBlockIncrement(Rectangle seen, int orientation, int direction) { return seen.height; }
        @Override public boolean getScrollableTracksViewportWidth() { return true; }
        @Override public boolean getScrollableTracksViewportHeight() {
            return getParent() != null && getParent().getHeight() > getPreferredSize().height;
        }
    }

    /** One slot. */
    private final class Card extends JPanel {
        private static final String[] LINES = {"Buy at", "Sell at", "Quantity", "Cost", "Profit after tax", "Profit per hour", "Takes", "Price age"};
        private final CardLayout sides = new CardLayout();
        private final JLabel name = new Muted("", null), grade = new JLabel();
        private final JLabel reason = new Muted("", Theme::muted) {  // one line, also when it is empty
            @Override public Dimension getPreferredSize() {
                return new Dimension(Scaling.px(10), getFontMetrics(getFont()).getHeight());
            }
        };
        private final JLabel[] values = new JLabel[LINES.length];
        private final JTextArea why = new JTextArea() {
            @Override public Color getForeground() { return Theme.muted(); }
        };
        private final JButton skip = button("Skip", "Suggest the next best item instead"), site = button("Website", "Open the item page on the website"),
                plugin = button("Plugin", "Open the item in the RuneLite plugin"), watch = button("Watch", "");
        private Pick pick;
        /** The right-click menu of a filled card. */
        private final JPopupMenu menu = new JPopupMenu();

        Card() {
            setLayout(sides);
            setOpaque(false);
            setBorder(BorderFactory.createEmptyBorder(9, 11, 9, 11));

            Scaling.font(name, Font.BOLD, 1);
            name.setIconTextGap(8);
            name.setMinimumSize(new Dimension(10, 32));
            name.setPreferredSize(new Dimension(10, 32));
            JPanel head = clear(new BorderLayout(6, 0));
            head.add(name);
            head.add(grade, BorderLayout.EAST);

            JPanel lines = clear(new GridLayout(0, 1, 0, 1));
            for (int i = 0; i < LINES.length; i++) {
                int line = i;
                values[i] = new Muted("", () -> line == 0 ? Theme.legible(Theme.buy())
                        : line == 1 ? Theme.legible(Theme.sell()) : line == 4 || line == 5 ? Theme.good() : Theme.ink());
                values[i].setHorizontalAlignment(SwingConstants.RIGHT);
                values[i].setMinimumSize(new Dimension(10, 10));
                JPanel row = clear(new BorderLayout(6, 0));
                row.add(new Muted(LINES[i], Theme::muted), BorderLayout.WEST);
                row.add(values[i]);
                lines.add(row);
            }

            reason.setMinimumSize(new Dimension(10, 10));
            JPanel buttons = clear(new GridLayout(1, 4, 4, 0));
            for (JButton b : new JButton[] {skip, site, plugin, watch}) {
                buttons.add(b);
            }
            JPanel foot = clear(new BorderLayout(0, 7));
            foot.add(reason);
            foot.add(buttons, BorderLayout.SOUTH);

            JPanel full = clear(new BorderLayout(0, 6));
            full.add(head, BorderLayout.NORTH);
            full.add(lines);
            full.add(foot, BorderLayout.SOUTH);

            why.setLineWrap(true);
            why.setWrapStyleWord(true);
            why.setEditable(false);
            why.setFocusable(false);
            why.setOpaque(false);
            why.setBorder(BorderFactory.createEmptyBorder());
            JPanel empty = clear(new BorderLayout(0, 8));
            empty.add(new Muted("Empty slot", Theme::muted), BorderLayout.NORTH);
            empty.add(why);
            add(full, "full");
            add(empty, "empty");

            skip.addActionListener(e -> {
                skipped.add(pick.flip().id());
                compute(true);
            });
            site.addActionListener(e -> app.openSite(pick.flip().name()));
            plugin.addActionListener(e -> app.openInPlugin(pick.flip().id(), pick.flip().name()));
            watch.addActionListener(e -> app.watch(pick.flip().id(), !app.watched(pick.flip().id())));
            App.menuItem(menu, "Open chart", () -> app.openChart(pick.flip().id(), pick.flip().name()));
            App.menuItem(menu, "Open on website", () -> app.openSite(pick.flip().name()));
            App.menuItem(menu, "Copy name", () -> app.copy(pick.flip().name()));
            inherit(this);
        }

        /** A right click anywhere on the card opens its menu. */
        private static void inherit(java.awt.Container of) {
            for (java.awt.Component c : of.getComponents()) {
                if (c instanceof JComponent child) {
                    child.setInheritsPopupMenu(true);
                    inherit(child);
                }
            }
        }

        private static JPanel clear(java.awt.LayoutManager layout) {
            JPanel p = new JPanel(layout);
            p.setOpaque(false);
            return p;
        }

        private static JButton button(String text, String tip) {
            JButton b = new JButton(text);
            b.setMargin(new Insets(2, 0, 2, 0));
            b.putClientProperty(FlatClientProperties.STYLE, "minimumWidth: 0; font: -1");
            b.setToolTipText(tip);
            return b;
        }

        void show(Pick p, String shortage) {
            pick = p;
            setComponentPopupMenu(p == null ? null : menu);
            sides.show(this, p == null ? "empty" : "full");
            why.setText(shortage);
            if (p == null) {
                return;
            }
            Flip f = p.flip();
            name.setText(f.name());
            name.setToolTipText(f.name());
            name.setIcon(ItemIcons.icon(f.id(), 32));
            grade.setIcon(new Grade(f.grade()));
            grade.setToolTipText("Quality " + f.grade() + ", " + f.qualityScore() + " out of 100");
            String[] texts = {Fmt.gp(f.buy()), Fmt.gp(f.sell()), Fmt.gp(p.quantity()), Fmt.gp(p.cost()), Fmt.gp(p.profit()),
                    "about " + Fmt.brief(Math.round(p.profitPerHour()), 3), TakeTime.about(p.take().hours()) + " (" + p.take().brief() + ")",
                    Fmt.ago(Math.min(f.highTime(), f.lowTime()))};
            for (int i = 0; i < texts.length; i++) {
                values[i].setText(texts[i]);
            }
            values[2].setToolTipText("Buy limit " + Fmt.gp(f.limit()) + " per 4 hours");
            values[4].setToolTipText(Fmt.gp(f.profitUnit()) + " each, " + Fmt.roi(f.roi()));
            values[5].setToolTipText("The profit divided by the estimated time");
            values[6].setToolTipText(p.take().detail());
            values[7].setToolTipText("The older of the two prices");
            reason.setText(p.reason());
            reason.setToolTipText("Picked for the profit per hour. " + p.reason() + ".");
            boolean watched = app.watched(f.id());
            watch.setText(watched ? "Unwatch" : "Watch");
            watch.setToolTipText(watched ? "Remove from the watchlist" : "Add to the watchlist");
        }

        @Override protected void paintComponent(Graphics graphics) {
            Graphics2D g = (Graphics2D) graphics.create();
            g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
            var box = new RoundRectangle2D.Double(0.5, 0.5, getWidth() - 1, getHeight() - 1, 10, 10);
            if (pick != null) {
                g.setColor(Theme.mix(Theme.surface(), Theme.ink(), 0.035));
                g.fill(box);
            } else {
                g.setStroke(new BasicStroke(1f, BasicStroke.CAP_BUTT, BasicStroke.JOIN_ROUND, 1f, new float[] {4, 4}, 0));
            }
            g.setColor(Theme.axis());
            g.draw(box);
            g.dispose();
        }
    }
}
