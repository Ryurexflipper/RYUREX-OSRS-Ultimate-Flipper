package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Account;
import bond.ryurexflipper.gui.core.AppFiles;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.Model.World;
import bond.ryurexflipper.gui.core.PriceFeed;
import bond.ryurexflipper.gui.core.SlotAdvisor;
import bond.ryurexflipper.gui.core.SlotAdvisor.Action;
import bond.ryurexflipper.gui.core.SlotAdvisor.Advice;
import bond.ryurexflipper.gui.core.SlotAdvisor.Feed;
import bond.ryurexflipper.gui.core.SlotAdvisor.Limits;
import bond.ryurexflipper.gui.core.SlotAdvisor.Offer;
import bond.ryurexflipper.gui.core.SlotLimits;
import com.formdev.flatlaf.FlatClientProperties;
import java.awt.BorderLayout;
import java.awt.Color;
import java.awt.Dimension;
import java.awt.FlowLayout;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.GridLayout;
import java.awt.Insets;
import java.awt.RenderingHints;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.function.ToLongFunction;
import java.util.stream.IntStream;
import javax.swing.*;

/** Slot Advisor: the offers in the Grand Exchange now, from the plugin or filled in by hand, with advice at the latest prices. */
final class SlotAdvisorTab extends JPanel {
    /** The server calls slots older than this out of date. */
    private static final long OLD_SECONDS = 6 * 3600;
    private static final int READ_EVERY_MS = 30_000;
    private static final String[] STATUSES = {"BUYING", "SELLING", "BOUGHT", "SOLD"};
    private static final String NOT_SENT = "The plugin has not sent any slots yet";

    private final App app;
    private final Prices prices;
    private final Path file = AppFiles.config().resolve("slots.json");
    private final Object saving = new Object();
    private volatile Limits limits = Limits.DEFAULT;
    private final JToggleButton fromPlugin = new JToggleButton("From plugin"), byHand = new JToggleButton("By hand", true);
    private final JLabel source = new JLabel(" ") {
        @Override public Color getForeground() { return warning ? Theme.bad() : Theme.muted(); }  // follows a change of theme
    };
    private final JButton read = new JButton("Refresh"), add = new JButton("Add slot"), edit = new JButton("Edit"),
            remove = new JButton("Remove");
    private final DataTable<Advice> table = new DataTable<>(columns(), a -> a.offer().slot());
    private final Details details = new Details();
    private final JSpinner adjust = spinner(1, 100, 0.5), cancel = spinner(5, 100, 0.5), hours = spinner(2, 240, 0.5);
    private final JCheckBox auto = new JCheckBox("Read the plugin every 30 s", true);
    private final Timer timer = new Timer(READ_EVERY_MS, e -> tick());
    private volatile List<Offer> hand = List.of();
    private Feed feed;
    private String problem = "", login = "";
    private PriceFeed.Market shown;
    private boolean warning, reading, chosenByOwner;
    private int number, request;

    SlotAdvisorTab(App app, Prices prices) {
        super(new BorderLayout(0, 10));
        this.app = app;
        this.prices = prices;
        setBorder(BorderFactory.createEmptyBorder(10, 0, 0, 0));

        ButtonGroup group = new ButtonGroup();
        JPanel left = new JPanel(new FlowLayout(FlowLayout.LEFT, 4, 0));
        left.setBorder(BorderFactory.createEmptyBorder(0, -4, 0, 0));
        for (JToggleButton b : new JToggleButton[] {fromPlugin, byHand}) {
            group.add(b);
            left.add(b);
            b.addActionListener(e -> {
                chosenByOwner = true;
                sourceChanged();
            });
        }
        fromPlugin.setToolTipText("The offers the RuneLite plugin sent to the website");
        byHand.setToolTipText("Offers you fill in yourself; no login needed");
        JPanel right = new JPanel(new FlowLayout(FlowLayout.RIGHT, 4, 0));
        right.setBorder(BorderFactory.createEmptyBorder(0, 0, 0, -4));
        for (JButton b : new JButton[] {read, add, edit, remove}) {
            right.add(b);
        }
        for (AbstractButton b : new AbstractButton[] {fromPlugin, byHand, read, add, edit, remove}) {
            b.setPreferredSize(new Dimension(b.getPreferredSize().width + 3, 32));
        }
        read.addActionListener(e -> readPlugin());
        add.addActionListener(e -> edit(null));
        edit.addActionListener(e -> edit(table.selected()));
        remove.addActionListener(e -> remove(table.selected()));
        source.setMinimumSize(new Dimension(10, 10));
        source.putClientProperty("html.disable", true);
        JPanel top = new JPanel(new BorderLayout(10, 0));
        top.add(left, BorderLayout.WEST);
        top.add(source);
        top.add(right, BorderLayout.EAST);
        add(top, BorderLayout.NORTH);

        table.getSelectionModel().addListSelectionListener(e -> {
            if (!e.getValueIsAdjusting() && !table.isUpdating()) {
                selected();
            }
        });
        table.keepWidths(app.sizes, "slots");
        table.onOpen(a -> app.openSite(a.offer().name()));
        table.onMenu(this::menu);
        table.bind("DELETE", () -> {
            if (byHand.isSelected()) {
                remove(table.selected());
            }
        });
        JScrollPane scroll = new JScrollPane(table);
        scroll.setHorizontalScrollBarPolicy(ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER);
        JScrollPane side = new JScrollPane(details);
        side.setBorder(BorderFactory.createEmptyBorder());
        side.setHorizontalScrollBarPolicy(ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER);
        add(new FixedSplit(true, 2 / 3.0, 420, 360, 12, scroll, side));

        JPanel fields = new JPanel(new FlowLayout(FlowLayout.LEFT, 8, 0));
        fields.setBorder(BorderFactory.createEmptyBorder(0, -8, 0, 0));
        field(fields, "Change price above %", adjust, "Advise another price when the market is further away than this");
        field(fields, "Cancel above %", cancel, "Advise to cancel when the market is further away than this, and the offer has not changed for a while");
        field(fields, "and no change for hours", hours, "Counted from the last change of the offer, not from when it was placed");
        JPanel bottom = new JPanel(new BorderLayout(12, 0));
        bottom.add(fields, BorderLayout.WEST);
        bottom.add(auto, BorderLayout.EAST);
        add(bottom, BorderLayout.SOUTH);
        if (!app.testing) {
            limits = SlotLimits.load(AppFiles.config());
            adjust.setValue(limits.adjust() * 100);
            cancel.setValue(limits.cancel() * 100);
            hours.setValue(limits.staleSeconds() / 3600);
        }
        for (JSpinner s : new JSpinner[] {adjust, cancel, hours}) {
            s.addChangeListener(e -> limitsChanged());
        }

        prices.onChange(arrived -> compute(arrived));
        app.onAccount(this::accountChanged);
        app.onListsChanged(this::selected);
        timer.start();
        addHierarchyListener(e -> {  // nothing is read or worked out until the tab is looked at
            if ((e.getChangeFlags() & java.awt.event.HierarchyEvent.SHOWING_CHANGED) != 0 && isShowing()) {
                sourceChanged();
            }
        });
        if (!app.testing) {
            app.background(() -> SlotAdvisor.load(file), offers -> {
                if (hand.isEmpty()) {
                    hand = offers;
                    compute(false);
                }
            }, e -> {});
        }
        sourceChanged();
    }

    private static void field(JPanel fields, String text, JSpinner spinner, String tip) {
        JLabel label = new JLabel(text) {
            @Override public Dimension getPreferredSize() {  // at 150% scaling a text can need a fraction more
                Dimension d = super.getPreferredSize();
                return new Dimension(d.width + 3, d.height);
            }
        };
        label.setLabelFor(spinner);
        label.setToolTipText(tip);
        spinner.setToolTipText(tip);
        fields.add(label);
        fields.add(spinner);
    }

    private static JSpinner spinner(double value, double max, double step) {
        JSpinner s = new JSpinner(new SpinnerNumberModel(value, 0.0, max, step));
        JSpinner.NumberEditor editor = new JSpinner.NumberEditor(s, "0.##");
        s.setEditor(editor);
        ((javax.swing.text.DefaultFormatter) editor.getTextField().getFormatter()).setCommitsOnValidEdit(true);
        s.setPreferredSize(new Dimension(72, 32));
        return s;
    }

    private void limitsChanged() {
        limits = new Limits(number(adjust) / 100, number(cancel) / 100, number(hours) * 3600);
        compute(false);
        if (!app.testing) {
            app.background(() -> {
                synchronized (saving) {  // the last one to write always writes the newest limits
                    SlotLimits.save(AppFiles.config(), limits);
                }
                return true;
            }, ok -> {}, e -> app.messages.error("Could not save the limits: " + App.reason(e)));
        }
    }

    private static double number(JSpinner s) { return ((Number) s.getValue()).doubleValue(); }

    // ---- where the slots come from ----

    private boolean loggedIn() { return app.account() != null && app.account().state().loggedIn(); }

    private void accountChanged() {
        Account.State state = loggedIn() ? app.account().state() : null;
        String now = state == null ? "" : state.server() + "|" + state.name();
        if (!now.equals(login)) {  // never show the slots of another login
            login = now;
            feed = null;
            problem = "";
            request++;
            reading = false;
            if (!chosenByOwner) {
                (state == null ? byHand : fromPlugin).setSelected(true);
            }
            sourceChanged();
        }
    }

    private void sourceChanged() {
        boolean plugin = fromPlugin.isSelected();
        read.setVisible(plugin);
        for (JButton b : new JButton[] {add, edit, remove}) {
            b.setVisible(!plugin);
        }
        auto.setVisible(plugin);
        if (plugin && isShowing()) {
            readPlugin();
        }
        compute(false);
    }

    private void tick() {
        if (isShowing() && fromPlugin.isSelected()) {
            if (auto.isSelected()) {
                readPlugin();
            }
            showSource();  // its age goes on
        }
    }

    private void readPlugin() {
        if (reading || app.testing || !loggedIn()) {
            return;
        }
        reading = true;
        read.setEnabled(false);
        int mine = ++request;
        Account account = app.account();
        app.quietly(account::slots, found -> {
            if (mine == request) {
                feed = found;
                problem = "";
                readDone();
            }
        }, error -> {
            if (mine == request) {
                problem = App.reason(error);
                readDone();
            }
        });
    }

    private void readDone() {
        reading = false;
        compute(false);
    }

    /** The plugin's character plays the other game than the one whose prices are loaded. */
    private boolean otherGame() {
        return feed != null && !feed.account().isEmpty() && feed.hardcore() != (app.settings().world() == World.HC);
    }

    private List<Offer> offers() {
        return byHand.isSelected() ? hand : feed == null || otherGame() ? List.of() : feed.offers();
    }

    private void showSource() {
        List<Offer> offers = offers();
        String free = SlotAdvisor.free(offers) + " of " + SlotAdvisor.SLOTS + " slots without an offer";
        warning = false;
        String text;
        if (byHand.isSelected()) {
            text = "Filled in by hand, kept on this computer  |  " + free;
        } else if (!loggedIn()) {
            text = "Not logged in";
        } else if (feed == null) {
            text = problem.isEmpty() ? "Reading the slots..." : problem;
            warning = !problem.isEmpty();
        } else if (feed.account().isEmpty() && feed.offers().isEmpty()) {
            text = NOT_SENT;
        } else {
            boolean old = System.currentTimeMillis() / 1000 - feed.savedAt() > OLD_SECONDS;
            warning = old || !problem.isEmpty();
            text = feed.character() + (feed.hardcore() ? " (Hardcore)" : "") + ", sent by the plugin " + Fmt.ago(feed.savedAt())
                    + (!problem.isEmpty() ? "  |  Not refreshed: " + problem : old ? "  |  Out of date: open the Grand Exchange in RuneLite"
                    : otherGame() ? "" : "  |  " + free);
        }
        source.setText(text);
        source.setToolTipText(text);
        read.setEnabled(loggedIn() && !reading);
        source.repaint();
    }

    private String emptyText() {
        if (byHand.isSelected()) {
            return "No slots filled in. Use Add slot, or log in on the Settings tab to read them from the plugin.";
        }
        if (!loggedIn()) {
            return "Log in on the Settings tab to read your slots from the plugin, or choose By hand.";
        }
        if (feed == null) {
            return problem.isEmpty() ? "Reading the slots..." : "The slots could not be read. Try Refresh, or choose By hand.";
        }
        if (otherGame()) {
            return "These slots are from " + (feed.hardcore() ? "Hardcore" : "the main game") + ", but the prices are not. Switch the game on the Flipping tab.";
        }
        return feed.account().isEmpty() ? "Turn on \"Send my GE offers\" in the plugin, then open the Grand Exchange once."
                : "No offers in the Grand Exchange";
    }

    // ---- the advice ----

    boolean upToDate() { return shown != null && shown == prices.market(); }

    private void compute(boolean newPrices) {
        PriceFeed.Market market = prices.market();
        int mine = ++number;
        showSource();
        List<Offer> offers = offers();
        if (market == null || offers.isEmpty()) {
            shown = market;
            table.setEmptyText(offers.isEmpty() ? emptyText() : "Loading prices...");
            table.setRows(List.of(), false);
            selected();
            return;
        }
        Limits now = limits;
        app.background(() -> SlotAdvisor.analyze(offers.stream().map(o -> named(o, market)).toList(), market, now,
                System.currentTimeMillis() / 1000.0), advice -> {
            if (mine == number) {
                shown = market;
                table.setRows(advice, newPrices);
                if (table.selected() == null) {
                    table.setRowSelectionInterval(0, 0);
                }
                selected();
            }
        }, error -> {
            if (mine == number) {
                table.setEmptyText("The advice could not be worked out: " + App.reason(error));
                table.setRows(List.of(), false);
                selected();
            }
        });
    }

    private static Offer named(Offer o, PriceFeed.Market market) {
        Item item = o.name().isBlank() || o.name().startsWith("item#") ? market.item(o.id()) : null;
        String name = item != null ? item.name() : o.name().isBlank() ? "Item " + o.id() : o.name();
        return new Offer(o.slot(), o.id(), name, o.buying(), o.status(), o.price(), o.filled(), o.total(), o.started());
    }

    private void selected() {
        Advice a = table.selected();
        edit.setEnabled(a != null);
        remove.setEnabled(a != null);
        add.setEnabled(hand.size() < SlotAdvisor.SLOTS);
        details.show(a);
    }

    private static String label(Action action) {
        return switch (action) {
            case RAISE_BID -> "Raise bid";
            case LOWER_ASK -> "Lower ask";
            case LOWER_BID -> "Lower bid";
            case RAISE_ASK -> "Raise ask";
            case ABORT -> "Cancel";
            case SELL_NOW -> "List to sell";
            case HOLD_LOSS -> "At a loss";
            case COMPLETE, COLLECT_CANCELLED -> "Collect";
            case OK -> "Keep";
            case NO_DATA -> "No price";
            case NO_PRICE -> "Offer unknown";
        };
    }

    /** The table and the panel colour 3 as good and 1 as bad. */
    private static int rank(Advice a) {
        return switch (a.action()) {
            case OK, COMPLETE, SELL_NOW -> 3;
            case ABORT, HOLD_LOSS -> 1;
            default -> 2;
        };
    }

    private static String status(String status) {
        if (status.startsWith("CANCELLED")) {
            return "Cancelled";  // the panel says whether it was a buy or a sell
        }
        return status.charAt(0) + status.substring(1).toLowerCase(Locale.ROOT);
    }

    private static String effect(Long gp) { return gp == null ? "-" : (gp > 0 ? "+" : "") + Fmt.gp(gp); }

    private static double filled(Offer o) { return o.total() > 0 ? 100.0 * o.filled() / o.total() : 0; }

    private static List<DataTable.Column<Advice>> columns() {
        return List.of(
                DataTable.Column.of("Slot", 45, DataTable.Kind.CENTER, a -> a.offer().slot(), a -> "" + (a.offer().slot() + 1)),
                DataTable.Column.<Advice>of("Item", 150, DataTable.Kind.TEXT, a -> a.offer().name(), a -> a.offer().name())
                        .icon(a -> a.offer().id()),
                DataTable.Column.of("Status", 80, DataTable.Kind.CENTER, a -> a.offer().status(), a -> status(a.offer().status())),
                gp("Your price", a -> a.offer().price()),
                gp("Market high", Advice::high).flashing(),
                gp("Market low", Advice::low).flashing(),
                DataTable.Column.of("Advice", 100, DataTable.Kind.TREND, SlotAdvisorTab::rank, a -> label(a.action())),
                gp("Suggested price", a -> a.suggested() == null ? 0 : a.suggested()).exactFirst(),
                DataTable.Column.<Advice>of("GP effect", 90, DataTable.Kind.NUMBER, a -> a.impact() == null ? 0L : a.impact(),
                        a -> effect(a.impact())).brief("GP effect", a -> a.impact() == null ? "-" : (a.impact() > 0 ? "+" : "") + Fmt.brief(a.impact(), 3)),
                DataTable.Column.of("Filled", 60, DataTable.Kind.NUMBER, a -> filled(a.offer()),
                        a -> String.format(Locale.US, "%.0f%%", filled(a.offer()))));
    }

    private static DataTable.Column<Advice> gp(String title, ToLongFunction<Advice> value) {
        return DataTable.Column.of(title, 90, DataTable.Kind.NUMBER, value::applyAsLong, a -> Fmt.price(value.applyAsLong(a)));
    }

    private JPopupMenu menu(Advice a) {
        JPopupMenu menu = new JPopupMenu();
        Item item = new Item(a.offer().id(), a.offer().name());
        App.menuItem(menu, "Open chart", () -> app.openChart(item.id(), item.name()));
        App.menuItem(menu, "Open on website", () -> app.openSite(item.name()));
        App.menuItem(menu, "Open in plugin", () -> app.openInPlugin(item.id(), item.name()));
        App.menuItem(menu, "Copy name", () -> app.copy(item.name()));
        if (a.suggested() != null) {
            App.menuItem(menu, "Copy suggested price", () -> app.copy(Long.toString(a.suggested())));
        }
        boolean watched = app.watched(item.id());
        App.menuItem(menu, watched ? "Remove from watchlist" : "Add to watchlist", () -> app.watch(item.id(), !watched));
        App.menuItem(menu, "Set alert...", () -> AlertDialog.add(app, prices, item));
        if (byHand.isSelected()) {
            menu.addSeparator();
            App.menuItem(menu, "Edit slot...", () -> edit(a));
            App.menuItem(menu, "Remove slot", () -> remove(a));
        }
        return menu;
    }

    // ---- slots filled in by hand ----

    private void keep(List<Offer> offers) {
        hand = offers.stream().sorted(Comparator.comparingInt(Offer::slot)).toList();
        compute(false);
        if (!app.testing) {
            app.background(() -> {
                synchronized (saving) {  // the last one to write always writes the newest list
                    SlotAdvisor.save(file, hand);
                }
                return true;
            }, ok -> {}, e -> messageNotSaved(e));
        }
    }

    private void messageNotSaved(Throwable e) { app.messages.error("Could not save the slots: " + App.reason(e)); }

    private void remove(Advice a) {
        if (a != null) {
            keep(hand.stream().filter(o -> o.slot() != a.offer().slot()).toList());
        }
    }

    /** Asks for one slot; a null row means a new one. */
    private void edit(Advice row) {
        PriceFeed.Market market = prices.market();
        if (market == null) {
            app.messages.post("The items are still loading. Try again in a moment.");
            return;
        }
        Offer old = row == null ? null : row.offer();
        Integer[] open = IntStream.range(0, SlotAdvisor.SLOTS).filter(i -> old != null && i == old.slot()
                || hand.stream().noneMatch(o -> o.slot() == i)).mapToObj(i -> i + 1).toArray(Integer[]::new);
        JComboBox<Integer> slot = new JComboBox<>(open);
        JComboBox<String> state = new JComboBox<>(new String[] {"Buying", "Selling", "Bought, not sold yet", "Sold, not collected yet"});
        List<Item> items = market.items();
        SuggestField search = new SuggestField(() -> items, item -> {});
        JTextField price = new JTextField(), total = new JTextField(), done = new JTextField("0");
        if (old != null) {
            slot.setSelectedItem(old.slot() + 1);
            state.setSelectedIndex(List.of(STATUSES).indexOf(old.status()));
            search.setText(old.name());
            price.setText(Fmt.gp(old.price()));
            total.setText(Fmt.gp(old.total()));
            done.setText(Fmt.gp(old.filled()));
        }
        state.addActionListener(e -> done.setEnabled(state.getSelectedIndex() < 2));
        done.setEnabled(state.getSelectedIndex() < 2);
        JLabel problem = new JLabel(" ");
        JPanel panel = new JPanel(new GridLayout(0, 1, 0, 4));
        Object[] parts = {"Slot", slot, "Item", search, "Status", state, "Your price each (gp, or 500k / 1.5m)", price,
            "Quantity", total, "Filled so far", done};
        for (int i = 0; i < parts.length; i += 2) {
            JLabel label = new JLabel((String) parts[i]);
            label.setLabelFor((JComponent) parts[i + 1]);
            panel.add(label);
            panel.add((JComponent) parts[i + 1]);
        }
        panel.add(problem);
        while (JOptionPane.showConfirmDialog(SwingUtilities.getWindowAncestor(this), panel, old == null ? "Add slot" : "Edit slot",
                JOptionPane.OK_CANCEL_OPTION, JOptionPane.PLAIN_MESSAGE) == JOptionPane.OK_OPTION) {
            Item item = old != null && search.getText().trim().equals(old.name()) ? new Item(old.id(), old.name()) : search.exact();
            if (item == null) {
                problem.setText("Choose an item from the suggestions.");
                continue;
            }
            Long each, quantity, filled;
            try {
                each = Fmt.amount(price.getText());
                quantity = Fmt.amount(total.getText());
                filled = state.getSelectedIndex() < 2 ? Fmt.amount(done.getText()) : quantity;
            } catch (NumberFormatException e) {
                problem.setText("A price or quantity is not a number.");
                continue;
            }
            filled = filled == null ? Long.valueOf(0) : filled;
            if (each == null || each < 1 || each > Integer.MAX_VALUE || quantity == null || quantity < 1 || quantity > Integer.MAX_VALUE) {
                problem.setText("Fill in a price and a quantity, from 1 to 2,147,483,647.");
                continue;
            }
            if (filled > quantity) {
                problem.setText("Filled cannot be more than the quantity.");
                continue;
            }
            String status = STATUSES[state.getSelectedIndex()];
            boolean sameOffer = old != null && old.id() == item.id() && old.price() == each && old.status().equals(status)
                    && old.filled() == filled && old.total() == quantity;
            double started = sameOffer ? old.started() : System.currentTimeMillis() / 1000;
            int at = (Integer) slot.getSelectedItem() - 1;
            List<Offer> offers = new ArrayList<>(hand);
            offers.removeIf(o -> o.slot() == at || old != null && o.slot() == old.slot());
            offers.add(new Offer(at, item.id(), item.name(), status.startsWith("B"), status, each, filled, quantity, started));
            keep(offers);
            return;
        }
    }

    /** Offers around the current prices for the test pictures. Stays in memory. */
    void sample() {
        PriceFeed.Market market = prices.market();
        if (market == null || !app.testing) {
            return;
        }
        double now = System.currentTimeMillis() / 1000.0;
        // One slot per kind of advice: keep, raise ask, lower bid, cancel (buy), lower or cancel (sell), at a loss,
        // list to sell, collect a cancelled offer.
        int[] ids = {4151, 2, 561, 11802, 1513, 453, 440, 385};
        String[] statuses = {"BUYING", "SELLING", "BUYING", "BUYING", "SELLING", "BOUGHT", "BOUGHT", "CANCELLED_BUY"};
        double[] factors = {1, 0.9, 1.2, 0.9, 1.1, 1.1, 0.9, 1};
        long[] totals = {8, 10_000, 12_000, 1, 5_000, 13_000, 2_000, 700};
        List<Offer> offers = new ArrayList<>();
        for (int i = 0; i < ids.length; i++) {
            boolean buying = !statuses[i].equals("SELLING"), done = statuses[i].equals("BOUGHT");
            long base = i == 2 || done ? market.high(ids[i]) : buying ? market.low(ids[i]) : i == 1 ? market.low(ids[i]) : market.high(ids[i]);
            offers.add(new Offer(i, ids[i], "", buying, statuses[i], Math.max(1, Math.round(base * factors[i])),
                    done ? totals[i] : totals[i] / 3, totals[i], now - (i == 3 || i == 4 ? 3 : 1) * 3600));
        }
        byHand.setSelected(true);
        keep(offers);
        shown = null;  // the picture waits for the advice
        sourceChanged();
        table.clearSelection();
    }

    // ---- the selected slot ----

    private final class Details extends JPanel implements Scrollable {
        private final JLabel name = new JLabel("No slot selected");
        private final JLabel advice = new JLabel(" ") {
            @Override public Color getForeground() {  // follows a change of theme
                int rank = row == null ? 2 : rank(row);
                return rank == 3 ? Theme.good() : rank == 1 ? Theme.bad() : Theme.ink();
            }
        };
        private final JTextArea reason = text(false);
        private final JLabel[] facts = new JLabel[6];
        private JLabel suggestedTitle;
        private final JButton site = new JButton("Open on website"), plugin = new JButton("Open in plugin"), watch = new JButton("Watch");
        private Advice row;

        Details() {
            super(new BorderLayout(0, 14));
            setBorder(BorderFactory.createEmptyBorder(4, 0, 0, 0));
            name.putClientProperty(FlatClientProperties.STYLE, "font: bold +6");
            name.putClientProperty("html.disable", true);
            name.setMinimumSize(new Dimension(50, 24));
            JPanel tiles = new JPanel(new GridLayout(2, 3, 6, 6));
            String[] titles = {"Your price", "Market high", "Market low", "Suggested price", "GP effect", "Filled"};
            for (int i = 0; i < facts.length; i++) {
                facts[i] = new JLabel("-");
                facts[i].putClientProperty(FlatClientProperties.STYLE, "font: bold +1");
                JPanel tile = new Tile();
                JLabel title = new JLabel(titles[i]) {
                    @Override public Color getForeground() { return Theme.muted(); }
                };
                if (i == 3) {
                    suggestedTitle = title;
                }
                tile.add(title, BorderLayout.NORTH);
                tile.add(facts[i]);
                tiles.add(tile);
            }
            JPanel buttons = new JPanel(new GridLayout(1, 3, 6, 0));
            for (JButton b : new JButton[] {site, plugin, watch}) {
                b.setMargin(new Insets(2, 4, 2, 4));
                buttons.add(b);
            }
            site.addActionListener(e -> app.openSite(row.offer().name()));
            plugin.addActionListener(e -> app.openInPlugin(row.offer().id(), row.offer().name()));
            watch.addActionListener(e -> app.watch(row.offer().id(), !app.watched(row.offer().id())));
            JPanel head = new JPanel(new BorderLayout(0, 10));
            head.add(name, BorderLayout.NORTH);
            head.add(tiles);
            head.add(buttons, BorderLayout.SOUTH);
            add(head, BorderLayout.NORTH);
            advice.putClientProperty(FlatClientProperties.STYLE, "font: bold +3");
            JTextArea note = text(true);
            note.setText("Suggestions from the latest prices, not a promise: an offer may not fill, and prices can change at any moment. "
                    + "GP effect compares the suggested price with yours for what is still open; for a bought item it is the margin, or loss, after tax.");
            JPanel why = new JPanel(new BorderLayout(0, 6));
            why.add(advice, BorderLayout.NORTH);
            why.add(reason);
            why.add(note, BorderLayout.SOUTH);
            JPanel body = new JPanel(new BorderLayout());
            body.add(why, BorderLayout.NORTH);
            add(body);
            show((Advice) null);
        }

        void show(Advice a) {
            row = a;
            for (JButton b : new JButton[] {site, plugin, watch}) {
                b.setEnabled(a != null);
            }
            String[] texts = {"-", "-", "-", "-", "-", "-"};
            suggestedTitle.setText("Suggested price");
            if (a == null) {
                name.setText("No slot selected");
                advice.setText(" ");
                reason.setText("");
            } else {
                Offer o = a.offer();
                name.setText(o.name());
                name.setToolTipText(o.name());
                advice.setText("Slot " + (o.slot() + 1) + ", " + status(o.status()).toLowerCase(Locale.ROOT) + ": " + label(a.action()));
                reason.setText(a.detail());
                watch.setText(app.watched(o.id()) ? "Unwatch" : "Watch");
                texts = new String[] {Fmt.price(o.price()), Fmt.price(a.high()), Fmt.price(a.low()),
                    a.suggested() == null ? "-" : Fmt.gp(a.suggested()), effect(a.impact()), Fmt.gp(o.filled()) + "/" + Fmt.gp(o.total())};
                if (a.action() == Action.HOLD_LOSS) {
                    suggestedTitle.setText("Break-even price");
                    texts[3] = Fmt.gp(SlotAdvisor.breakEven(o.price(), o.name()));
                }
            }
            for (int i = 0; i < facts.length; i++) {
                facts[i].setText(texts[i]);
                facts[i].setToolTipText(texts[i]);
            }
        }

        private JTextArea text(boolean quiet) {
            JTextArea area = new JTextArea() {
                @Override public Color getForeground() { return quiet ? Theme.muted() : Theme.ink(); }
            };
            area.setLineWrap(true);
            area.setWrapStyleWord(true);
            area.setEditable(false);
            area.setFocusable(false);
            area.setOpaque(false);
            area.setBorder(BorderFactory.createEmptyBorder());
            return area;
        }

        @Override public boolean getScrollableTracksViewportWidth() { return true; }
        @Override public boolean getScrollableTracksViewportHeight() { return false; }
        @Override public Dimension getPreferredScrollableViewportSize() { return getPreferredSize(); }
        @Override public int getScrollableUnitIncrement(java.awt.Rectangle r, int orientation, int direction) { return 16; }
        @Override public int getScrollableBlockIncrement(java.awt.Rectangle r, int orientation, int direction) { return r.height - 16; }
    }

    /** The same rounded box the other tabs use for their facts. */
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
            g.fillRoundRect(0, 0, getWidth(), getHeight(), 8, 8);
            g.dispose();
        }
    }
}
