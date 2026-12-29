package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Account;
import bond.ryurexflipper.gui.core.FlipLog;
import bond.ryurexflipper.gui.core.FlipLog.Entry;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.Model.World;
import bond.ryurexflipper.gui.core.PriceFeed;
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
import java.io.IOException;
import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.Callable;
import java.util.function.BiFunction;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;
import java.util.function.Function;
import java.util.function.IntFunction;
import java.util.function.Supplier;
import java.util.stream.Collectors;
import javax.swing.*;

/**
 * Tracking: flips and profit, either the account's as the server tracked them (read only) or the log the user keeps on
 * this PC. The two are never added up.
 */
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

    /** The log on this PC. Everything but problem and profitUnit is run on a worker. Tests bring their own. */
    interface OwnLog {
        String startupWarning();
        List<Entry> entries(World world);
        Entry add(World world, FlipLog.Input input) throws IOException;
        Entry edit(long id, FlipLog.Input input) throws IOException;
        List<Entry> remove(Collection<Long> ids) throws IOException;
        void restore(List<Entry> removed) throws IOException;
        FlipLog.Imported importPython() throws IOException;
        FlipLog.Imported importPlugin(IntFunction<String> names) throws IOException;

        default String problem(FlipLog.Input input) { return input.problem(); }
        default long profitUnit(String name, long buy, long sell) { return FlipLog.profitUnit(name, buy, sell); }
    }

    private record Read(String warning, List<Entry> entries) {}

    private final App app;
    private final Prices prices;
    private final Source source;
    private final OwnLog log;
    final JComboBox<String> show = new JComboBox<>(SHOW);
    final DataTable<Flip> table = new DataTable<>(columns(f -> f), f -> f.id() > 0 ? f.id() : f);
    final DataTable<Entry> own = new DataTable<>(ownColumns(), Entry::id);
    final TextToggle accountView = new TextToggle("My account", null), logView = new TextToggle("My own log", null);
    final JButton add = new JButton("Add flip..."), bring = new JButton("Import..."), export = new JButton("Export CSV");
    private final JPanel actions = new JPanel(new GridLayout(1, 0, 6, 0));
    private final CardLayout tableCards = new CardLayout();
    private final JPanel tables = new JPanel(tableCards);
    /** Shows the Add or Edit dialog and gives what was filled in, or null; tests set this. */
    BiFunction<String, FlipForm, FlipLog.Input> ask = this::dialog;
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
    /** The own log is on screen; the user chose a view by hand. */
    private boolean ownShown, chosen;
    /** Null until the log of this game has been read. */
    private List<Entry> entries;
    private String logError = "";
    private boolean reading, stale, warned;
    private int reads, changing, imports;

    TrackingTab(App app, Prices prices) {
        this(app, prices, accountOf(app));
    }

    TrackingTab(App app, Prices prices, Source source) {
        this(app, prices, source, app.testing ? new SampleLog() : logOnDisk());
    }

    TrackingTab(App app, Prices prices, Source source, OwnLog log) {
        super(new BorderLayout(0, 8));
        this.app = app;
        this.prices = prices;
        this.source = source;
        this.log = log;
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
        JPanel views = new JPanel(new GridLayout(1, 0, 2, 0));
        ButtonGroup group = new ButtonGroup();
        for (TextToggle toggle : new TextToggle[] {accountView, logView}) {
            group.add(toggle);
            views.add(toggle);
        }
        accountView.setToolTipText("The flips the website tracked for your account. Needs a login.");
        logView.setToolTipText("The flips you keep yourself. Kept only on this PC; no login needed.");
        accountView.addActionListener(e -> view(false));
        logView.addActionListener(e -> view(true));
        actions.add(add);
        actions.add(bring);
        actions.add(export);
        add.setToolTipText("Write down a flip in your own log");
        bring.setToolTipText("Bring in older flips. It only reads the other log, and can be done again.");
        export.setToolTipText("Save the rows of the table as a CSV file");
        add.addActionListener(e -> addFlip());
        bring.addActionListener(e -> importMenu().show(bring, 0, bring.getHeight()));
        export.addActionListener(e -> Csv.export(app, this, own));
        JPanel left = new JPanel();
        left.setLayout(new BoxLayout(left, BoxLayout.X_AXIS));
        left.add(views);
        left.add(Box.createHorizontalStrut(14));
        left.add(choice);
        left.add(Box.createHorizontalStrut(14));
        left.add(actions);
        choice.setMaximumSize(choice.getPreferredSize());
        actions.setMaximumSize(actions.getPreferredSize());
        JPanel top = new JPanel(new BorderLayout(12, 0));
        top.add(left, BorderLayout.WEST);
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
        own.multiSelect();
        own.keepWidths(app.sizes, "tracking-log");
        own.tip("Notes", e -> noteTip(e.notes()));
        own.onOpen(this::editFlip);
        own.onMenu(this::ownMenu);
        own.bind("DELETE", this::deleteSelected);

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
        pickView();
        render();
    }

    /** The log in data/flips.json, opened on the first use, which is on a worker. */
    private static OwnLog logOnDisk() {
        return new OwnLog() {
            private FlipLog log;
            private synchronized FlipLog log() {
                if (log == null) {
                    log = FlipLog.open();
                }
                return log;
            }
            @Override public String startupWarning() { return log().startupWarning(); }
            @Override public List<Entry> entries(World world) { return log().entries(world); }
            @Override public Entry add(World world, FlipLog.Input input) throws IOException { return log().add(world, input); }
            @Override public Entry edit(long id, FlipLog.Input input) throws IOException { return log().edit(id, input); }
            @Override public List<Entry> remove(Collection<Long> ids) throws IOException { return log().remove(ids); }
            @Override public void restore(List<Entry> removed) throws IOException { log().restore(removed); }
            @Override public FlipLog.Imported importPython() throws IOException {
                return log().importPython(FlipLog.pythonDatabase());
            }
            @Override public FlipLog.Imported importPlugin(IntFunction<String> names) throws IOException {
                return log().importPlugin(FlipLog.pluginFolder(), names);
            }
        };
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

    /** The user's own choice of view; it stays for the rest of the run. */
    void view(boolean ownLog) {
        chosen = true;
        ownShown = ownLog;
        refresh();
    }

    /** Until the user chooses: the account when logged in, else the own log. */
    private void pickView() {
        if (!chosen) {
            ownShown = source.ready() && !source.loggedIn();
        }
    }

    /** True when the view on screen shows what was last read. */
    boolean settled() {
        return ownShown ? entries != null && !reading && !stale && changing == 0 : result != null && !loading;
    }

    /** Drops what belongs to another game or account, and reads again when the tab is on screen and it is time. */
    void refresh() {
        pickView();
        if (world != app.settings().world()) {  // the log of the other game
            reads++;
            entries = null;
            logError = "";
            reading = stale = false;
            own.setRows(List.of(), false);
        }
        if (world != app.settings().world() || session != source.session() || !source.loggedIn()) {
            world = app.settings().world();
            session = source.session();
            number++;  // an answer on its way is of no use any more
            result = null;
            error = "";
            loading = asked = refused = false;
            table.setRows(List.of(), false);  // nothing of an earlier game or account stays behind
        }
        if (ownShown) {
            if (shown.getAsBoolean() && !reading && (entries == null || stale)) {
                read();
            }
        } else if (shown.getAsBoolean() && source.loggedIn() && !loading && (!asked || nanos.get() - askedAt >= AGAIN_NANOS)) {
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

    private void read() {
        int mine = ++reads;
        World of = world;
        boolean warn = !warned;
        reading = true;
        stale = false;
        app.background(() -> new Read(warn ? log.startupWarning() : "", log.entries(of)), read -> {
            if (!warned) {
                warned = true;
                if (!read.warning().isEmpty()) {
                    app.messages.error(read.warning());
                }
            }
            if (currentRead(mine)) {
                reading = false;
                logError = "";
                entries = read.entries();
                render();
            }
        }, failure -> {
            if (currentRead(mine)) {
                reading = false;
                stale = true;  // tried again at a later refresh
                logError = App.reason(failure);
                render();
            }
        });
    }

    /** False for an answer that was overtaken: by another game or a change of the log. */
    private boolean currentRead(int mine) {
        if (mine == reads && world != app.settings().world()) {
            refresh();
            return false;
        }
        return mine == reads;
    }

    private void render() {
        String gameName = world == World.HC ? "Hardcore" : "Main game";
        game.setText((ownShown ? "Your own log" : "Your own flips") + "  |  " + gameName);
        (ownShown ? logView : accountView).setSelected(true);
        actions.setVisible(ownShown);
        tableCards.show(tables, ownShown ? "own" : "account");
        String line = ownShown ? renderLog() : renderAccount();
        note.setText(line);
        note.setToolTipText(line.isBlank() ? null : line);
    }

    /** Fills the view and gives the line for the top. */
    private String renderLog() {
        add.setEnabled(changing == 0);
        bring.setEnabled(changing == 0);
        export.setEnabled(false);
        String line = imports > 0 ? "Importing..." : !logError.isEmpty() ? "Not refreshed: " + logError : "Kept only on this PC.";
        if (entries == null) {
            if (logError.isEmpty()) {
                say("Reading your log...", " ");
            } else {
                say("Could not read your log", logError + " It is tried again at a later price refresh.");
            }
            own.setRows(List.of(), false);
        } else if (entries.isEmpty()) {
            say("Your log is empty", "<html><div style='width:420px;text-align:center'>No flips yet for the "
                    + (world == World.HC ? "Hardcore game" : "main game")
                    + ". Write one down with \"Add flip...\", or bring in older ones with \"Import...\"."
                    + " This log is kept only on this PC; nothing of it is sent anywhere.</div></html>");
            own.setRows(List.of(), false);
        } else {
            fill(entries.stream().map(Entry::flip).toList());
            List<Entry> rows = entries.stream().filter(e -> wanted(e.open())).toList();
            own.setEmptyText(emptyText());
            own.setRows(rows, false);
            export.setEnabled(changing == 0 && !rows.isEmpty());
            cards.show(middle, "data");
        }
        return line;
    }

    private String renderAccount() {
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
                table.setEmptyText(emptyText());
                table.setRows(result.flips().stream().filter(f -> wanted(f.open())).toList(), false);
                cards.show(middle, "data");
            }
        }
        if (result == null) {
            table.setRows(List.of(), false);  // nothing of an earlier game or account stays behind
            chart.show(List.of());
            best.show(List.of());
        }
        return line;
    }

    private void say(String title, String body) {
        heading.setText(title);
        text.putClientProperty("html.disable", !body.startsWith("<html>"));
        text.setText(body);
        cards.show(middle, "message");
    }

    /** Whether the All, Open or Closed choice lets this flip through. */
    private boolean wanted(boolean open) {
        int choice = show.getSelectedIndex();
        return choice == 0 || open == (choice == 1);
    }

    private String emptyText() {
        return show.getSelectedIndex() == 1 ? "No open flips" : show.getSelectedIndex() == 2 ? "No closed flips" : "";
    }

    /** The tiles and the two drawings. */
    private void fill(List<Flip> all) {
        int choice = show.getSelectedIndex();
        List<Flip> rows = all.stream().filter(f -> wanted(f.open())).toList();
        long now = System.currentTimeMillis() / 1000;
        // The account's figures are those of the website, which counts open flips too. In the own log they cover finished flips.
        Tracking.Stats s = Tracking.stats(ownShown ? rows.stream().filter(f -> !f.open()).toList() : rows, now);
        long open = rows.stream().filter(Flip::open).count();

        String count = Fmt.gp(rows.size()) + (rows.size() == 1 ? " flip" : " flips")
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
        total.big();  // before the heights are taken over below
        JPanel first = new JPanel(new GridBagLayout());
        GridBagConstraints at = new GridBagConstraints();
        at.fill = GridBagConstraints.BOTH;
        for (Tile tile : new Tile[] {total, today, week, month}) {
            at.weightx = tile == total ? 2.4 : 1;
            at.insets = new Insets(0, tile == total ? 0 : 8, 0, 0);
            tile.narrow = tile == total ? 24 : 10;
            first.add(tile, at);
        }
        JPanel second = new JPanel(new GridLayout(1, 0, 8, 0));
        for (Tile tile : new Tile[] {winRate, average, returned, tax, worst}) {
            second.add(tile);
        }
        JPanel tiles = new JPanel(new BorderLayout(0, 8));
        tiles.add(first, BorderLayout.NORTH);
        tiles.add(second);

        for (JTable each : new JTable[] {table, own}) {
            JScrollPane scroll = new JScrollPane(each);
            scroll.setHorizontalScrollBarPolicy(ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER);
            tables.add(scroll, each == own ? "own" : "account");
        }
        JPanel drawings = new FixedSplit(true, 0.66, 360, 250, 10, boxed("Profit over time", chart), boxed("Best items", best));
        JPanel data = new JPanel(new BorderLayout(0, 8));
        data.add(tiles, BorderLayout.NORTH);
        data.add(new FixedSplit(false, 0.44, 120, 140, 10, drawings, tables).adjustable(app.sizes, "tracking"));
        return data;
    }

    private static JPanel boxed(String title, JComponent inside) {
        JPanel box = new Card();
        box.setLayout(new BorderLayout(0, 4));
        JLabel label = new Muted(title, Theme::ink);
        Scaling.font(label, Font.BOLD, 0);
        box.add(label, BorderLayout.NORTH);
        box.add(inside);
        return box;
    }

    private JPanel message() {
        Scaling.font(heading, Font.BOLD, 6);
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
        itemEntries(menu, f);
        return menu;
    }

    private void itemEntries(JPopupMenu menu, Flip f) {
        App.menuItem(menu, "Open chart", () -> app.openChart(f.itemId(), f.name())).setEnabled(f.itemId() > 0);
        App.menuItem(menu, "Open on website", () -> app.openSite(f.name()));
        App.menuItem(menu, "Open in plugin", () -> app.openInPlugin(f.itemId(), f.name())).setEnabled(f.itemId() > 0);
        App.menuItem(menu, "Copy name", () -> app.copy(f.name()));
    }

    // ---- the own log ----

    JPopupMenu ownMenu(Entry entry) {
        JPopupMenu menu = new JPopupMenu();
        boolean free = changing == 0;
        App.menuItem(menu, "Edit...", () -> editFlip(entry)).setEnabled(free);
        if (entry.open()) {
            App.menuItem(menu, "Mark as sold...", () -> sold(entry)).setEnabled(free);
        }
        int count = own.selectedRows().size();
        App.menuItem(menu, count > 1 ? "Delete " + count + " flips" : "Delete", this::deleteSelected).setEnabled(free);
        menu.addSeparator();
        itemEntries(menu, entry.flip());
        return menu;
    }

    JPopupMenu importMenu() {
        JPopupMenu menu = new JPopupMenu();
        App.menuItem(menu, "From the Python app", this::importPython)
                .setToolTipText("The flip log of the Python app. It is only read, and this can be done again.");
        App.menuItem(menu, "From the RuneLite plugin's log", this::importPlugin)
                .setToolTipText("The finished flips the RuneLite plugin kept on this PC. Only read; can be done again.");
        return menu;
    }

    FlipForm form(Entry old, boolean sold) {
        return new FlipForm(prices.market(), log, old, sold);
    }

    void addFlip() {
        if (changing > 0) {
            return;
        }
        World of = app.settings().world();
        FlipLog.Input input = ask.apply("Add flip (" + (of == World.HC ? "Hardcore" : "main game") + ")", form(null, false));
        if (input != null) {
            change(() -> log.add(of, input), added -> {}, "Could not save the flip");
        }
    }

    void editFlip(Entry entry) {
        edit("Edit flip", entry, false);
    }

    void sold(Entry entry) {
        edit("Mark as sold", entry, true);
    }

    private void edit(String title, Entry entry, boolean sold) {
        if (changing > 0) {
            return;
        }
        FlipLog.Input input = ask.apply(title, form(entry, sold));
        if (input != null) {
            change(() -> log.edit(entry.id(), input), changed -> {
                if (changed == null) {
                    app.messages.error("That flip is not in your log any more.");
                }
            }, "Could not save the flip");
        }
    }

    void deleteSelected() {
        List<Long> ids = own.selectedRows().stream().map(Entry::id).toList();
        if (changing > 0 || ids.isEmpty()) {
            return;
        }
        change(() -> log.remove(ids), removed -> {
            if (!removed.isEmpty()) {
                String what = removed.size() == 1 ? removed.get(0).name() : Fmt.gp(removed.size()) + " flips";
                app.messages.post("Deleted " + what + " from your log.", "Undo", () -> change(() -> {
                    log.restore(removed);
                    return true;
                }, done -> {}, "Could not undo the delete"));
            }
        }, "Could not delete");
    }

    private void importPython() {
        bringIn(log::importPython);
    }

    private void importPlugin() {
        PriceFeed.Market market = prices.market();
        Map<Integer, String> names = market == null ? Map.of()
                : market.items().stream().collect(Collectors.toMap(Item::id, Item::name, (a, b) -> a));
        bringIn(() -> log.importPlugin(names::get));
    }

    private void bringIn(Callable<FlipLog.Imported> work) {
        if (changing > 0) {
            return;
        }
        imports++;
        change(() -> {
            try {
                return work.call();
            } finally {
                SwingUtilities.invokeLater(() -> imports--);  // runs before the answer is handled
            }
        }, imported -> app.messages.post(importText(imported)), "Import failed");
    }

    static String importText(FlipLog.Imported imported) {
        String text = imported.added() == 0 && imported.known() == 0 ? "No flips found to import."
                : (imported.added() == 0 ? "No new flips added" : Fmt.gp(imported.added())
                        + (imported.added() == 1 ? " flip added" : " flips added"))
                        + (imported.known() == 0 ? "." : ", " + Fmt.gp(imported.known())
                                + (imported.known() == 1 ? " was" : " were") + " already in the log.");
        return imported.note().isEmpty() ? text : text + " " + imported.note();
    }

    /** One change of the log, on a worker. The table is read again when it is done. */
    private <T> void change(Callable<T> work, Consumer<T> done, String failed) {
        changing++;
        render();
        app.background(work, result -> {
            changing--;
            done.accept(result);
            readAgain();
        }, failure -> {
            changing--;
            app.messages.error(failed + ": " + App.reason(failure));
            readAgain();
        });
    }

    private void readAgain() {
        reads++;  // a read on its way may be from before the change
        reading = false;
        stale = true;
        refresh();
    }

    FlipLog.Input dialog(String title, FlipForm form) {
        Scaling.apply(form);
        while (JOptionPane.showConfirmDialog(SwingUtilities.getWindowAncestor(this), form, title,
                JOptionPane.OK_CANCEL_OPTION, JOptionPane.PLAIN_MESSAGE) == JOptionPane.OK_OPTION) {
            FlipLog.Input input = form.check();
            if (input != null) {
                return input;
            }
        }
        return null;
    }

    /** The whole note, wrapped and never read as HTML; null without one. */
    static String noteTip(String note) {
        return note.isBlank() ? null : "<html><body style='width:320px'>" + DataTable.escape(note).replace("\n", "<br>") + "</body></html>";
    }

    private static List<DataTable.Column<Entry>> ownColumns() {
        List<DataTable.Column<Entry>> columns = new ArrayList<>(columns(Entry::flip));
        columns.add(DataTable.Column.<Entry>of("Notes", 160, DataTable.Kind.TEXT, Entry::notes,
                e -> e.notes().replaceAll("\\s+", " ")));
        return columns;
    }

    private static <T> List<DataTable.Column<T>> columns(Function<T, Flip> of) {
        return List.of(
                column(of, "Item", 220, DataTable.Kind.TEXT, Flip::name, Flip::name).icon(r -> of.apply(r).itemId()),
                column(of, "Buy", 100, DataTable.Kind.NUMBER, Flip::buy, f -> Fmt.price(f.buy())),
                column(of, "Sell", 100, DataTable.Kind.NUMBER, Flip::sell, f -> Fmt.price(f.sell())),
                column(of, "Profit each", 100, DataTable.Kind.NUMBER, Flip::profitUnit,
                        f -> f.open() && f.profitUnit() == 0 ? "-" : Fmt.gp(f.profitUnit())),
                column(of, "Qty", 80, DataTable.Kind.NUMBER, Flip::qty, f -> Fmt.gp(f.qty())),
                column(of, "Profit total", 120, DataTable.Kind.NUMBER, Flip::profit,
                        f -> f.open() && f.profit() == 0 ? "-" : Fmt.gp(f.profit())).exactFirst().brief("Profit"),
                column(of, "ROI", 80, DataTable.Kind.NUMBER, Flip::roi,
                        f -> f.open() && f.roi() == 0 ? "-" : Fmt.roi(f.roi())),
                column(of, "Status", 70, DataTable.Kind.CENTER, f -> f.open() ? "Open" : "Closed",
                        f -> f.open() ? "Open" : "Closed"),
                // the value is not a number, so that a CSV file gets the written date
                column(of, "Date", 140, DataTable.Kind.NUMBER, f -> Instant.ofEpochSecond(f.time()),
                        f -> f.time() <= 0 ? "-" : WHEN.format(Instant.ofEpochSecond(f.time()).atZone(ZoneId.systemDefault())))
                        .brief("Date", r -> of.apply(r).time() <= 0 ? "-"
                                : DAY.format(Instant.ofEpochSecond(of.apply(r).time()).atZone(ZoneId.systemDefault()))));
    }

    private static <T> DataTable.Column<T> column(Function<T, Flip> of, String title, int width, DataTable.Kind kind,
            Function<Flip, Comparable<?>> value, Function<Flip, String> text) {
        return DataTable.Column.<T>of(title, width, kind, r -> value.apply(of.apply(r)), r -> text.apply(of.apply(r)));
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
        /** Above 0: asks for this width at 100%, so that the tiles of a row share it by weight. */
        private int narrow;

        @Override public Dimension getPreferredSize() {
            Dimension size = super.getPreferredSize();
            return narrow > 0 ? new Dimension(Scaling.px(narrow), size.height) : size;
        }

        Tile() {
            setLayout(new BorderLayout());
            Scaling.font(value, Font.BOLD, 3);
            Scaling.font(sub, Font.PLAIN, -1);
            for (JLabel label : new JLabel[] {title, value, sub}) {
                label.setMinimumSize(new Dimension(10, 10));
            }
            add(title, BorderLayout.NORTH);
            add(value);
            add(sub, BorderLayout.SOUTH);
        }

        void big() {
            if (!big) {
                big = true;
                Scaling.font(value, Font.BOLD, 9);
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
