package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Account;
import bond.ryurexflipper.gui.core.Model.World;
import bond.ryurexflipper.gui.core.Tracking;
import bond.ryurexflipper.gui.core.Tracking.Flip;
import java.awt.BorderLayout;
import java.awt.CardLayout;
import java.awt.Color;
import java.awt.Dimension;
import java.awt.Font;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.GridLayout;
import java.awt.Insets;
import java.awt.RenderingHints;
import java.awt.event.HierarchyEvent;
import java.awt.geom.RoundRectangle2D;
import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.Callable;
import java.util.function.BooleanSupplier;
import java.util.function.Supplier;
import javax.swing.*;

/** Tracking: the owner's own flips and profit, read from the server. Nothing is changed there. */
final class TrackingTab extends JPanel {
    private static final long AGAIN_NANOS = 60 * 1_000_000_000L;
    private static final DateTimeFormatter WHEN = DateTimeFormatter.ofPattern("d MMM yyyy HH:mm", Locale.ENGLISH);
    private static final DateTimeFormatter DAY = DateTimeFormatter.ofPattern("d MMM", Locale.ENGLISH);
    private static final String[] SHOW = {"All flips", "Open", "Closed"};

    /** Where the flips come from. */
    interface Source {
        /** False while the saved login is still being read. */
        boolean ready();
        boolean loggedIn();
        /** Changes when the account does. */
        int session();
        /** The blocking read, made on the Swing thread and run on a worker. */
        Callable<Tracking.Result> request(World world);
    }

    private final App app;
    private final Source source;
    final JComboBox<String> show = new JComboBox<>(SHOW);
    final DataTable<Flip> table = new DataTable<>(columns(), f -> f.id() > 0 ? f.id() : f);
    private final CardLayout cards = new CardLayout();
    private final JPanel middle = new JPanel(cards);
    final JLabel note = new Muted(" ", Theme::muted);
    private final JLabel game = new Muted("", Theme::muted);
    final JLabel heading = new Muted(" ", Theme::ink), text = new Muted(" ", Theme::muted);
    final Tile total = new Tile(), today = new Tile(), week = new Tile(), month = new Tile(), winRate = new Tile(),
            average = new Tile(), returned = new Tile(), tax = new Tile(), worst = new Tile();
    final TrackingViews.ProfitChart chart = new TrackingViews.ProfitChart();
    final TrackingViews.BestItems best = new TrackingViews.BestItems();
    /** Is the tab on screen; tests set this. */
    BooleanSupplier shown = this::isShowing;
    Supplier<Long> nanos = System::nanoTime;

    private World world;
    private int session, number;
    private Tracking.Result result;
    private String error = "";
    private boolean loading, asked, refused;
    private long askedAt, readAt;

    TrackingTab(App app, Prices prices) {
        this(app, prices, accountOf(app));
    }

    TrackingTab(App app, Prices prices, Source source) {
        super(new BorderLayout(0, 8));
        this.app = app;
        this.source = source;
        world = app.settings().world();
        session = source.session();
        setBorder(BorderFactory.createEmptyBorder(10, 0, 0, 0));

        note.setMinimumSize(new Dimension(10, 10));
        JLabel label = new JLabel("Show");
        label.setLabelFor(show);
        show.setToolTipText("Open: bought and not sold yet. Closed: sold. The period tiles always count every flip.");
        JPanel choice = new JPanel(new BorderLayout(8, 0));
        choice.add(label, BorderLayout.WEST);
        choice.add(show);
        JPanel top = new JPanel(new BorderLayout(12, 0));
        top.add(choice, BorderLayout.WEST);
        top.add(note);
        top.add(game, BorderLayout.EAST);
        add(top, BorderLayout.NORTH);

        middle.add(data(), "data");
        middle.add(message(), "message");
        add(middle);

        show.addActionListener(e -> render());

        table.keepWidths(app.sizes, "tracking");
        table.onOpen(f -> app.openSite(f.name()));
        table.onMenu(this::menu);

        prices.onChange(arrived -> refresh());
        app.onAccount(() -> {
            if (refused) {  // the same key may work again
                asked = false;
            }
            refresh();
        });
        addHierarchyListener(e -> {  // nothing is loaded until the tab is looked at
            if ((e.getChangeFlags() & HierarchyEvent.SHOWING_CHANGED) != 0 && isShowing()) {
                refresh();
            }
        });
        render();
    }

    private static Source accountOf(App app) {
        return new Source() {
            @Override public boolean ready() { return app.account() != null; }
            @Override public boolean loggedIn() { return ready() && app.account().state().loggedIn(); }
            @Override public int session() { return ready() ? app.account().session() : 0; }
            @Override public Callable<Tracking.Result> request(World world) {
                Account account = app.account();
                return () -> Tracking.load(account, world);
            }
        };
    }

    /** Drops what belongs to another game or account, and reads again when the tab is on screen and it is time. */
    void refresh() {
        if (world != app.settings().world() || session != source.session() || !source.loggedIn()) {
            world = app.settings().world();
            session = source.session();
            number++;  // an answer on its way is of no use any more
            result = null;
            error = "";
            loading = asked = refused = false;
        }
        if (shown.getAsBoolean() && source.loggedIn() && !loading && (!asked || nanos.get() - askedAt >= AGAIN_NANOS)) {
            load();
        }
        render();
    }

    private void load() {
        int mine = ++number;
        loading = asked = true;
        askedAt = nanos.get();
        app.quietly(source.request(world), loaded -> {
            if (current(mine)) {
                loading = refused = false;
                result = loaded;
                error = "";
                readAt = System.currentTimeMillis() / 1000;
                render();
            }
        }, failure -> {
            if (current(mine)) {
                loading = false;
                refused = failure instanceof Tracking.Refused;
                if (refused) {
                    result = null;
                }
                error = App.reason(failure);
                render();
            }
        });
    }

    /** False for an answer that was overtaken: by another game or account, or a newer request. */
    private boolean current(int mine) {
        if (mine != number) {
            return false;
        }
        if (world != app.settings().world() || session != source.session()) {
            refresh();
            return false;
        }
        return true;
    }

    private void render() {
        String gameName = world == World.HC ? "Hardcore" : "Main game";
        game.setText("Your own flips  |  " + gameName);
        String line = " ";
        if (source.ready() && !source.loggedIn()) {
            say("Not logged in", "Log in on the Settings tab to see your own flips and profit. Use the same API key as the RuneLite plugin.");
        } else if (!source.ready()) {
            say("Loading...", "Reading the saved login.");
        } else if (refused) {
            say("The API key was refused", "The server did not accept the key (401). Log in again on the Settings tab.");
        } else if (result == null && !error.isEmpty()) {
            say("Could not read your flips", error + " It is tried again at a later price refresh.");
        } else if (result == null) {
            say("Loading your flips...", " ");
        } else {
            String read = Fmt.clock(readAt);
            line = !error.isEmpty() ? "Not refreshed: " + error + " Showing the flips read at " + read + "."
                    : (result.cut() ? "Only the newest " + Fmt.gp(Tracking.LIMIT) + " flips are read: the figures do not cover older ones."
                    : "Read at " + read + ".") + (loading ? " Refreshing..." : "");
            if (!error.isEmpty() && result.cut()) {
                line += " Only the newest " + Fmt.gp(Tracking.LIMIT) + " flips are covered.";
            }
            if (result.flips().isEmpty()) {
                say("Your profit will show up here", "<html><div style='width:420px;text-align:center'>No flips tracked yet for the "
                        + (world == World.HC ? "Hardcore game" : "main game")
                        + ". Finished flips appear after you sell. With the RuneLite plugin, turn on \"Send my GE offers\" and your"
                        + " buys and sells are matched into flips automatically.</div></html>");
            } else {
                fill(result.flips());
                cards.show(middle, "data");
            }
        }
        if (result == null) {
            table.setRows(List.of(), false);  // nothing of an earlier game or account stays behind
            chart.show(List.of());
            best.show(List.of());
        }
        note.setText(line);
        note.setToolTipText(line.isBlank() ? null : line);
    }

    private void say(String title, String body) {
        heading.setText(title);
        text.putClientProperty("html.disable", !body.startsWith("<html>"));
        text.setText(body);
        cards.show(middle, "message");
    }

    private void fill(List<Flip> all) {
        int choice = show.getSelectedIndex();
        List<Flip> rows = choice == 0 ? all : all.stream().filter(f -> f.open() == (choice == 1)).toList();
        long now = System.currentTimeMillis() / 1000;
        Tracking.Stats s = Tracking.stats(rows, now);
        long open = rows.stream().filter(Flip::open).count();

        String count = Fmt.gp(s.flips()) + (s.flips() == 1 ? " flip" : " flips")
                + (choice == 0 && open > 0 ? " (" + Fmt.gp(open) + " still open)" : "");
        total.show("Profit after tax  |  " + SHOW[choice], signed(s.profit()), count
                + (s.best() == null ? "" : "  |  best " + signed(s.best().profit()) + " on " + s.best().name()), s.profit());
        total.big();
        period(today, "Today", "the last 24 hours", all, now, 1);
        period(week, "7 days", "the last 7 days", all, now, 7);
        period(month, "30 days", "the last 30 days", all, now, 30);
        winRate.show("Win rate", String.format(Locale.US, "%.0f%%", s.winRate()),
                Fmt.gp(s.wins()) + " of " + Fmt.gp(s.flips()) + " flips made profit", 0);
        average.show("Average per flip", signed(s.avgProfit()), " ", s.avgProfit());
        returned.show("Return on spend", Fmt.roi(s.roi()), Fmt.gp(s.spent()) + " gp bought", s.roi());
        tax.show("GE tax paid", Fmt.gp(s.taxPaid()) + " gp", " ", 0);
        worst.show("Worst flip", s.worst() == null ? "-" : signed(s.worst().profit()),
                s.worst() == null ? " " : "on " + s.worst().name(), s.worst() == null ? 0 : s.worst().profit());

        chart.show(s.daily());
        best.show(s.items());
        table.setEmptyText(choice == 1 ? "No open flips" : choice == 2 ? "No closed flips" : "");
        table.setRows(rows, false);
    }

    private static void period(Tile tile, String title, String tip, List<Flip> all, long now, int days) {
        long profit = Tracking.profitSince(all, now, days * Tracking.DAY);
        tile.show(title, signed(profit), " ", profit);
        tile.setToolTipText("Profit of " + tip);
    }

    static String signed(long value) {
        return (value > 0 ? "+" : "") + Fmt.gp(value) + " gp";
    }

    static String day(long seconds) {
        return DAY.format(Instant.ofEpochSecond(seconds).atZone(java.time.ZoneOffset.UTC));
    }

    private JPanel data() {
        JPanel first = new JPanel(new GridBagLayout());
        GridBagConstraints at = new GridBagConstraints();
        at.fill = GridBagConstraints.BOTH;
        for (Tile tile : new Tile[] {total, today, week, month}) {
            at.weightx = tile == total ? 2.4 : 1;
            at.insets = new Insets(0, tile == total ? 0 : 8, 0, 0);
            tile.setPreferredSize(new Dimension(tile == total ? 24 : 10, tile.getPreferredSize().height));
            first.add(tile, at);
        }
        JPanel second = new JPanel(new GridLayout(1, 0, 8, 0));
        for (Tile tile : new Tile[] {winRate, average, returned, tax, worst}) {
            second.add(tile);
        }
        JPanel tiles = new JPanel(new BorderLayout(0, 8));
        tiles.add(first, BorderLayout.NORTH);
        tiles.add(second);

        JScrollPane scroll = new JScrollPane(table);
        scroll.setHorizontalScrollBarPolicy(ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER);
        JPanel drawings = new FixedSplit(true, 0.66, 360, 250, 10, boxed("Profit over time", chart), boxed("Best items", best));
        JPanel data = new JPanel(new BorderLayout(0, 8));
        data.add(tiles, BorderLayout.NORTH);
        data.add(new FixedSplit(false, 0.44, 120, 140, 10, drawings, scroll).adjustable(app.sizes, "tracking"));
        return data;
    }

    private static JPanel boxed(String title, JComponent inside) {
        JPanel box = new Card();
        box.setLayout(new BorderLayout(0, 4));
        JLabel label = new Muted(title, Theme::ink);
        label.setFont(label.getFont().deriveFont(Font.BOLD));
        box.add(label, BorderLayout.NORTH);
        box.add(inside);
        return box;
    }

    private JPanel message() {
        heading.setFont(heading.getFont().deriveFont(Font.BOLD, heading.getFont().getSize2D() + 6));
        JPanel panel = new JPanel(new GridBagLayout());
        GridBagConstraints at = new GridBagConstraints();
        at.gridx = 0;
        at.insets = new Insets(4, 4, 4, 4);
        panel.add(heading, at);
        panel.add(text, at);
        return panel;
    }

    JPopupMenu menu(Flip f) {
        JPopupMenu menu = new JPopupMenu();
        App.menuItem(menu, "Open chart", () -> app.openChart(f.itemId(), f.name())).setEnabled(f.itemId() > 0);
        App.menuItem(menu, "Open on website", () -> app.openSite(f.name()));
        App.menuItem(menu, "Open in plugin", () -> app.openInPlugin(f.itemId(), f.name())).setEnabled(f.itemId() > 0);
        App.menuItem(menu, "Copy name", () -> app.copy(f.name()));
        return menu;
    }

    private static List<DataTable.Column<Flip>> columns() {
        return List.of(
                DataTable.Column.<Flip>of("Item", 220, DataTable.Kind.TEXT, Flip::name, Flip::name).icon(Flip::itemId),
                DataTable.Column.<Flip>of("Buy", 100, DataTable.Kind.NUMBER, Flip::buy, f -> Fmt.price(f.buy())),
                DataTable.Column.<Flip>of("Sell", 100, DataTable.Kind.NUMBER, Flip::sell, f -> Fmt.price(f.sell())),
                DataTable.Column.<Flip>of("Profit each", 100, DataTable.Kind.NUMBER, Flip::profitUnit,
                        f -> f.open() && f.profitUnit() == 0 ? "-" : Fmt.gp(f.profitUnit())),
                DataTable.Column.<Flip>of("Qty", 80, DataTable.Kind.NUMBER, Flip::qty, f -> Fmt.gp(f.qty())),
                DataTable.Column.<Flip>of("Profit total", 120, DataTable.Kind.NUMBER, Flip::profit,
                        f -> f.open() && f.profit() == 0 ? "-" : Fmt.gp(f.profit())).exactFirst().brief("Profit"),
                DataTable.Column.<Flip>of("ROI", 80, DataTable.Kind.NUMBER, Flip::roi,
                        f -> f.open() && f.roi() == 0 ? "-" : Fmt.roi(f.roi())),
                DataTable.Column.<Flip>of("Status", 70, DataTable.Kind.CENTER, f -> f.open() ? "Open" : "Closed",
                        f -> f.open() ? "Open" : "Closed"),
                DataTable.Column.<Flip>of("Date", 140, DataTable.Kind.NUMBER, Flip::time,
                        f -> f.time() <= 0 ? "-" : WHEN.format(Instant.ofEpochSecond(f.time()).atZone(ZoneId.systemDefault())))
                        .brief("Date", f -> f.time() <= 0 ? "-"
                                : DAY.format(Instant.ofEpochSecond(f.time()).atZone(ZoneId.systemDefault()))));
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

    /** A rounded panel a little lighter than the window. */
    private static class Card extends JPanel {
        Card() {
            setOpaque(false);
            setBorder(BorderFactory.createEmptyBorder(4, 11, 4, 11));
        }

        @Override protected void paintComponent(Graphics graphics) {
            Graphics2D g = (Graphics2D) graphics.create();
            g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
            var box = new RoundRectangle2D.Double(0.5, 0.5, getWidth() - 1, getHeight() - 1, 10, 10);
            g.setColor(Theme.mix(Theme.surface(), Theme.ink(), 0.035));
            g.fill(box);
            g.setColor(Theme.axis());
            g.draw(box);
            g.dispose();
        }
    }

    /** One figure: its name, the value and a line under it. The sign of the tone gives the value its colour. */
    static final class Tile extends Card {
        private double tone;
        private final JLabel title = new Muted(" ", Theme::muted), sub = new Muted(" ", Theme::muted);
        final JLabel value = new Muted(" ", null) {
            @Override public Color getForeground() { return tone > 0 ? Theme.good() : tone < 0 ? Theme.bad() : Theme.ink(); }
        };
        private boolean big;

        Tile() {
            setLayout(new GridLayout(0, 1));
            value.setFont(value.getFont().deriveFont(Font.BOLD, value.getFont().getSize2D() + 3));
            sub.setFont(sub.getFont().deriveFont(sub.getFont().getSize2D() - 1));
            for (JLabel label : new JLabel[] {title, value, sub}) {
                label.setMinimumSize(new Dimension(10, 10));
                add(label);
            }
        }

        void big() {
            if (!big) {
                big = true;
                value.setFont(value.getFont().deriveFont(value.getFont().getSize2D() + 6));
            }
        }

        void show(String name, String figure, String under, double sign) {
            tone = sign;
            title.setText(name);
            value.setText(figure);
            sub.setText(under);
            String all = name + ": " + figure + (under.isBlank() ? "" : ", " + under.strip());
            setToolTipText(all);
            repaint();
        }

        String under() { return sub.getText(); }
    }
}
