package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.AppFiles;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.Model.World;
import bond.ryurexflipper.gui.core.PriceFeed;
import bond.ryurexflipper.gui.core.ScanAlerts;
import bond.ryurexflipper.gui.core.ScanSettings;
import bond.ryurexflipper.gui.core.Scans;
import com.formdev.flatlaf.FlatClientProperties;
import java.awt.BorderLayout;
import java.awt.CardLayout;
import java.awt.Color;
import java.awt.Dimension;
import java.awt.event.HierarchyEvent;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.function.BiFunction;
import java.util.function.BooleanSupplier;
import java.util.function.Function;
import java.util.function.ToDoubleFunction;
import java.util.function.ToIntFunction;
import java.util.function.ToLongFunction;
import java.util.stream.Collectors;
import javax.swing.*;
import javax.swing.event.DocumentEvent;
import javax.swing.event.DocumentListener;

/** Market scans: dips, dumps and snipes, with the chart of the selected item and notices about new dips and dumps. */
final class ScansTab extends JPanel {
    static final int DIPS = 0, DUMPS = 1, SNIPES = 2;

    /** Where the rows come from. The requests are made on the Swing thread and run in the background. Tests bring their own. */
    interface Source {
        /** The loaded prices, or null when there are none. */
        Object prices();
        Callable<List<Scans.Dip>> dips(ScanSettings settings, Set<Integer> blocked);
        Callable<List<Scans.Dump>> dumps(ScanSettings settings, Set<Integer> blocked);
        Callable<List<Scans.Snipe>> snipes(ScanSettings settings, Set<Integer> blocked);
        /** The dips and dumps worth telling about, of the ticked kinds. */
        Callable<List<Scans.Alert>> alerts(ScanSettings settings, Set<Integer> blocked);

        default List<Scans.Alert> fresh(ScanAlerts told, World world, List<Scans.Alert> now) {
            return told.fresh(world, now, seconds());
        }
    }

    interface ChartShow {
        void show(int id, String name, boolean reload);
    }

    private final App app;
    private final Prices prices;
    private final Notifier notifier;
    final ChartPane pane;
    private final ScanAlerts told = new ScanAlerts();
    Source source;
    ChartShow chart;
    BooleanSupplier shown = this::isShowing;
    ScanSettings settings;

    final View<Scans.Dip> dips;
    final View<Scans.Dump> dumps;
    final View<Scans.Snipe> snipes;
    private final List<View<?>> views;
    private View<?> current;

    private final CardLayout cards = new CardLayout();
    private final JPanel tables = new JPanel(cards);
    private final JLabel sentence = new JLabel(" ") {
        @Override public Color getForeground() { return Theme.muted(); }  // follows a change of theme
    };
    private final Timer typing = new Timer(300, e -> apply());

    final JTextField dipDrop = field(4), dipRoi = field(4), dumpDrop = field(4), dumpRoi = field(4), dumpVolume = field(7),
            dumpHours = field(4), snipeMin = field(8), snipeMax = field(8), snipeVolume = field(4), snipeHours = field(4),
            minimum = field(8);
    final JCheckBox realOnly = new JCheckBox("Only real dips", true), dipAlerts = new JCheckBox("Tell me about new dips"),
            dumpAlerts = new JCheckBox("Tell me about new dumps");
    final JButton usual = new JButton("Usual values");

    private int number, checks, item;
    private String itemName = "";
    /** The game whose dips and dumps were noted once; only after that is something new told. */
    private World filled;

    ScansTab(App app, Prices prices, Notifier notifier) {
        super(new BorderLayout(0, 10));
        this.app = app;
        this.prices = prices;
        this.notifier = notifier;
        source = loaded(prices);
        pane = new ChartPane(app, prices);
        chart = pane::show;
        settings = app.testing ? ScanSettings.USUAL : ScanSettings.load(AppFiles.config());
        setBorder(BorderFactory.createEmptyBorder(10, 0, 0, 0));
        typing.setRepeats(false);

        dips = new View<>("Dips", "The price is under its average of the last hour. The target assumes it returns there, which is not certain.",
                dipColumns(), Scans.Dip::id, Scans.Dip::name, (s, blocked) -> {
                    Callable<List<Scans.Dip>> all = source.dips(s, blocked);
                    boolean real = realOnly.isSelected();
                    return () -> all.call().stream().filter(d -> !real || d.flagged()).toList();
                });
        dumps = new View<>("Dumps", "The price fell under its average of the last hour. The target assumes it returns there, which is not certain.",
                dumpColumns(), Scans.Dump::id, Scans.Dump::name, (s, blocked) -> source.dumps(s, blocked));
        snipes = new View<>("Snipes", "Hardly traded items: a low bid may wait days, and old prices may no longer be true.",
                snipeColumns(), Scans.Snipe::id, Scans.Snipe::name, (s, blocked) -> source.snipes(s, blocked));
        views = List.of(dips, dumps, snipes);
        current = dips;
        dips.table.tip("Buy limit units", d -> units(d.units(), d.limit()));
        dumps.table.tip("Buy limit units", d -> units(d.units(), d.limit()));
        snipes.table.tip("Profit on limit", s -> "On what trades in a day, at most the buy limit. 0 when hardly anything trades.");

        sentence.setMinimumSize(new Dimension(10, 10));
        JPanel top = new JPanel(new BorderLayout(0, 4));
        top.add(controls(), BorderLayout.NORTH);
        top.add(sentence);
        add(top, BorderLayout.NORTH);
        add(new FixedSplit(false, 0.42, 120, 190, 14, tables, pane).adjustable(app.sizes, "scans"));

        fill(settings);
        for (JTextField f : List.of(dipDrop, dipRoi, dumpDrop, dumpRoi, dumpVolume, dumpHours, snipeMin, snipeMax, snipeVolume,
                snipeHours, minimum)) {
            f.getDocument().addDocumentListener(new DocumentListener() {
                @Override public void insertUpdate(DocumentEvent e) { typing.restart(); }
                @Override public void removeUpdate(DocumentEvent e) { typing.restart(); }
                @Override public void changedUpdate(DocumentEvent e) {}
            });
            f.addActionListener(e -> apply());
        }
        dipAlerts.addActionListener(e -> apply());
        dumpAlerts.addActionListener(e -> apply());
        realOnly.addActionListener(e -> compute(current));

        prices.onChange(this::pricesChanged);
        app.onListsChanged(() -> compute(current));
        addHierarchyListener(e -> {  // nothing is worked out until the tab is looked at
            if ((e.getChangeFlags() & HierarchyEvent.SHOWING_CHANGED) != 0 && isShowing()) {
                compute(current);
                reloadChart();
            }
        });
        view(DIPS);
    }

    private Source loaded(Prices prices) {
        return new Source() {
            @Override public Object prices() { return prices.market(); }

            @Override public Callable<List<Scans.Dip>> dips(ScanSettings s, Set<Integer> blocked) {
                PriceFeed.Market market = prices.market();
                return () -> Scans.dips(market, s, blocked);
            }

            @Override public Callable<List<Scans.Dump>> dumps(ScanSettings s, Set<Integer> blocked) {
                PriceFeed.Market market = prices.market();
                return () -> Scans.dumps(market, s, blocked, seconds());
            }

            @Override public Callable<List<Scans.Snipe>> snipes(ScanSettings s, Set<Integer> blocked) {
                PriceFeed.Market market = prices.market();
                return () -> Scans.snipes(market, prices.feed().sixHours(market.world()), s, blocked, seconds());
            }

            @Override public Callable<List<Scans.Alert>> alerts(ScanSettings s, Set<Integer> blocked) {
                PriceFeed.Market market = prices.market();
                return () -> Scans.alerts(s.dipAlerts() ? Scans.dips(market, s, blocked) : List.of(),
                        s.dumpAlerts() ? Scans.dumps(market, s, blocked, seconds()) : List.of(), s);
            }
        };
    }

    private static long seconds() {
        return System.currentTimeMillis() / 1000;
    }

    // ---- the bar ----

    private JPanel controls() {
        JPanel controls = new JPanel(new WrapLayout(8, 4));
        controls.setBorder(BorderFactory.createEmptyBorder(-4, -8, -4, -8));
        WrapLayout.follow(controls);
        JPanel toggle = new JPanel(new java.awt.GridLayout(1, 0, 2, 0));
        ButtonGroup group = new ButtonGroup();
        for (int i = 0; i < views.size(); i++) {
            int index = i;
            View<?> v = views.get(i);
            v.toggle.addActionListener(e -> view(index));
            group.add(v.toggle);
            toggle.add(v.toggle);
        }
        controls.add(toggle);

        limit(controls, dips, "Drop at least %", dipDrop, "How far under the average of the last hour, in percent");
        limit(controls, dips, "ROI at least %", dipRoi, "Profit after tax as a share of the buy price");
        limit(controls, dumps, "Drop at least %", dumpDrop, "How far the price to buy at once fell under its average of the last hour");
        limit(controls, dumps, "ROI at least %", dumpRoi, "Profit after tax as a share of the buy price");
        limit(controls, dumps, "Volume a day at least", dumpVolume, "Units traded in 24 hours, such as 20k");
        limit(controls, dumps, "Hours old at most", dumpHours, "The age of the last trade");
        limit(controls, snipes, "Price from", snipeMin, "Lowest price, such as 200k");
        limit(controls, snipes, "to", snipeMax, "Highest price. Empty: no limit.");
        snipeMax.putClientProperty(FlatClientProperties.PLACEHOLDER_TEXT, "any");
        limit(controls, snipes, "Traded an hour at most", snipeVolume, "Units traded in an hour");
        limit(controls, snipes, "Silent hours at least", snipeHours, "Hours since the last trade");
        realOnly.setToolTipText("Hide items that are not far enough under their average");
        dips.parts.add(realOnly);
        controls.add(realOnly);
        usual.setToolTipText("Put the limits of this view back to the usual ones");
        usual.setPreferredSize(new Dimension(Scaling.unpx(usual.getPreferredSize().width) + 6, 32));
        usual.addActionListener(e -> usualValues());
        controls.add(usual);

        dipAlerts.setToolTipText("A notice, a tray message and a beep for a new dip, also while another tab is open");
        dumpAlerts.setToolTipText("A notice, a tray message and a beep for a new dump, also while another tab is open");
        JPanel from = pair("from", minimum, "Tell only when the profit on all units is at least this, such as 300k");
        from.add(new JLabel("gp profit"));
        JPanel alerts = new JPanel();  // one piece, so that the ticks and their minimum stay together
        alerts.setLayout(new BoxLayout(alerts, BoxLayout.X_AXIS));
        for (JComponent c : new JComponent[] {dipAlerts, dumpAlerts, from}) {
            alerts.add(c);
            alerts.add(Box.createHorizontalStrut(8));
        }
        dips.parts.add(alerts);
        dumps.parts.add(alerts);
        controls.add(alerts);
        return controls;
    }

    private static JTextField field(int columns) {
        return new JTextField(columns);
    }

    /** A label and its field that stay on one line. */
    private static JPanel pair(String text, JTextField input, String tip) {
        JPanel pair = new JPanel();
        pair.setLayout(new BoxLayout(pair, BoxLayout.X_AXIS));
        JLabel label = new JLabel(text);
        label.setLabelFor(input);
        label.setToolTipText(tip);
        input.setToolTipText(tip);
        Dimension size = new Dimension(Scaling.unpx(input.getPreferredSize().width) + 4, 32);
        input.setPreferredSize(size);
        input.setMaximumSize(size);
        pair.add(label);
        pair.add(Box.createHorizontalStrut(8));
        pair.add(input);
        pair.add(Box.createHorizontalStrut(6));
        return pair;
    }

    private static void limit(JPanel to, View<?> of, String text, JTextField input, String tip) {
        JPanel pair = pair(text, input, tip);
        of.parts.add(pair);
        to.add(pair);
    }

    private void fill(ScanSettings s) {
        dipDrop.setText(Fmt.times(s.dipDrop()));
        dipRoi.setText(Fmt.times(s.dipRoi()));
        dumpDrop.setText(Fmt.times(s.dumpDrop()));
        dumpRoi.setText(Fmt.times(s.dumpRoi()));
        dumpVolume.setText(Fmt.gp(s.dumpVolume()));
        dumpHours.setText(Fmt.times(s.dumpHours()));
        snipeMin.setText(Fmt.gp(s.snipeMinPrice()));
        snipeMax.setText(s.snipeMaxPrice() == 0 ? "" : Fmt.gp(s.snipeMaxPrice()));
        snipeVolume.setText(Fmt.times(s.snipeVolume()));
        snipeHours.setText(Fmt.times(s.snipeHours()));
        minimum.setText(Fmt.gp(s.alertMinimum()));
        dipAlerts.setSelected(s.dipAlerts());
        dumpAlerts.setSelected(s.dumpAlerts());
    }

    /** Takes over what is in the bar. A field that cannot be read is outlined and keeps its old value. */
    void apply() {
        typing.stop();
        ScanSettings old = settings;
        ScanSettings u = ScanSettings.USUAL;
        ScanSettings now = new ScanSettings(
                decimal(dipDrop, old.dipDrop(), 0), decimal(dipRoi, old.dipRoi(), 0),
                decimal(dumpDrop, old.dumpDrop(), 0), decimal(dumpRoi, old.dumpRoi(), 0),
                whole(dumpVolume, old.dumpVolume(), 0), decimal(dumpHours, old.dumpHours(), u.dumpHours()),
                whole(snipeMin, old.snipeMinPrice(), 0), whole(snipeMax, old.snipeMaxPrice(), 0),
                decimal(snipeVolume, old.snipeVolume(), u.snipeVolume()), decimal(snipeHours, old.snipeHours(), 0),
                dipAlerts.isSelected(), dumpAlerts.isSelected(), whole(minimum, old.alertMinimum(), u.alertMinimum()));
        if (now.equals(old)) {
            return;
        }
        settings = now;
        if (!app.testing) {
            app.background(() -> {
                ScanSettings.save(AppFiles.config(), now);
                return true;
            }, ok -> {}, e -> app.messages.error("Could not save the choices: " + App.reason(e)));
        }
        if (now.dipAlerts() && !old.dipAlerts() || now.dumpAlerts() && !old.dumpAlerts()) {
            filled = null;  // what is there at the moment of ticking is not news
            check();
        }
        compute(current);
    }

    private static double decimal(JTextField field, double old, double empty) {
        String text = field.getText().trim().replace("%", "").replace(',', '.');
        double value = empty;
        try {
            if (!text.isEmpty()) {
                value = Double.parseDouble(text);
            }
        } catch (NumberFormatException e) {
            value = -1;
        }
        boolean good = value >= 0 && value <= 1e9;
        outline(field, good);
        return good ? value : old;
    }

    private static long whole(JTextField field, long old, long empty) {
        try {
            Long value = Fmt.amount(field.getText());
            outline(field, true);
            return value == null ? empty : value;
        } catch (NumberFormatException e) {
            outline(field, false);
            return old;
        }
    }

    private static void outline(JTextField field, boolean good) {
        field.putClientProperty(FlatClientProperties.OUTLINE, good ? null : FlatClientProperties.OUTLINE_ERROR);
    }

    /** The limits of the view on screen; the alert ticks stay as they are. */
    private void usualValues() {
        ScanSettings u = ScanSettings.USUAL;
        if (current == dips) {
            dipDrop.setText(Fmt.times(u.dipDrop()));
            dipRoi.setText(Fmt.times(u.dipRoi()));
            minimum.setText(Fmt.gp(u.alertMinimum()));
            realOnly.setSelected(true);
        } else if (current == dumps) {
            dumpDrop.setText(Fmt.times(u.dumpDrop()));
            dumpRoi.setText(Fmt.times(u.dumpRoi()));
            dumpVolume.setText(Fmt.gp(u.dumpVolume()));
            dumpHours.setText(Fmt.times(u.dumpHours()));
            minimum.setText(Fmt.gp(u.alertMinimum()));
        } else {
            snipeMin.setText(Fmt.gp(u.snipeMinPrice()));
            snipeMax.setText("");
            snipeVolume.setText(Fmt.times(u.snipeVolume()));
            snipeHours.setText(Fmt.times(u.snipeHours()));
        }
        apply();
        compute(current);
    }

    // ---- showing ----

    void view(int index) {
        current = views.get(index);
        current.toggle.setSelected(true);
        for (View<?> v : views) {
            v.parts.forEach(p -> p.setVisible(false));
        }
        current.parts.forEach(p -> p.setVisible(true));
        cards.show(tables, current.name);
        sentence.setText(current.sentence);
        sentence.setToolTipText(current.sentence);
        compute(current);
        current.showSelected();
        revalidate();
        repaint();
    }

    private Set<Integer> blocked() {
        return app.settings().blocked().stream().map(Item::id).collect(Collectors.toSet());
    }

    /** Only the newest request reaches its table; the old rows stay until then. */
    private <T> void compute(View<T> v) {
        int mine = ++number;
        v.settled = false;
        if (!shown.getAsBoolean()) {
            return;
        }
        if (source.prices() == null) {
            v.table.setRows(List.of(), false);
            v.table.setEmptyText(noPrices());
            return;
        }
        if (v.table.getRowCount() == 0) {
            v.table.setEmptyText("Looking for " + v.name.toLowerCase(Locale.ROOT) + "...");
        }
        app.background(v.request.apply(settings, blocked()), rows -> {
            if (mine == number) {
                v.show(rows);
            }
        }, error -> {
            if (mine == number) {
                String text = "Could not work out the " + v.name.toLowerCase(Locale.ROOT) + ": " + App.reason(error);
                v.table.setEmptyText(text);
                if (v.table.getRowCount() > 0) {
                    app.messages.error(text);
                }
            }
        });
    }

    private String noPrices() {
        String error = prices.error();
        return error.isEmpty() ? "Loading prices..." : "Prices unavailable: " + error;
    }

    void pricesChanged(boolean arrived) {
        if (source.prices() == null) {  // another game, or nothing loaded yet: these rows would be wrong
            number++;
            checks++;
            filled = null;
            for (View<?> v : views) {
                v.table.setRows(List.of(), false);
                v.table.setEmptyText(noPrices());
                v.settled = false;
            }
            item = 0;
            itemName = "";
            pane.clear();
        } else if (arrived) {
            compute(current);
            check();
            reloadChart();
        }
    }

    private void showChart(int id, String name) {
        item = id;
        itemName = name;
        chart.show(id, name, false);
    }

    private void reloadChart() {
        if (item > 0 && shown.getAsBoolean()) {
            chart.show(item, itemName, true);
        }
    }

    // ---- alerts ----

    /** Looks for new dips and dumps, whether or not the tab was ever opened. */
    private void check() {
        int mine = ++checks;
        if (!settings.dipAlerts() && !settings.dumpAlerts() || source.prices() == null) {
            return;
        }
        World world = app.settings().world();
        app.background(source.alerts(settings, blocked()), found -> {
            if (mine != checks || world != app.settings().world()) {
                return;
            }
            List<Scans.Alert> fresh = source.fresh(told, world, found);
            if (filled != world) {  // the first look only notes what is there
                filled = world;
                return;
            }
            if (fresh.isEmpty()) {
                return;
            }
            notifier.alerts(fresh.stream().map(ScansTab::notice).toList(), true);
            if (app.discord != null) {
                app.discord.scanAlerts(world, fresh);
            }
        }, error -> {});  // already in the log
    }

    static String notice(Scans.Alert a) {
        String what = a.kind() == Scans.Kind.DIP ? "Dip: " + a.name()
                : "Dump: " + a.name() + " fell " + String.format(Locale.US, "%.1f%%", a.drop());
        return what + ". Buy at " + Fmt.gp(a.buy()) + ", sell target " + Fmt.gp(a.sellTarget()) + ", profit " + Fmt.gp(a.total()) + " gp.";
    }

    // ---- the tables ----

    /** One of the three lists with its part of the bar. */
    final class View<T> {
        final String name, sentence;
        final DataTable<T> table;
        final TextToggle toggle;
        final List<JComponent> parts = new ArrayList<>();
        private final BiFunction<ScanSettings, Set<Integer>, Callable<List<T>>> request;
        private final ToIntFunction<T> id;
        private final Function<T, String> title;
        /** The rows on screen are the answer to the last request. */
        boolean settled;

        private View(String name, String sentence, List<DataTable.Column<T>> columns, ToIntFunction<T> id, Function<T, String> title,
                     BiFunction<ScanSettings, Set<Integer>, Callable<List<T>>> request) {
            this.name = name;
            this.sentence = sentence;
            this.id = id;
            this.title = title;
            this.request = request;
            toggle = new TextToggle(name, null);
            table = new DataTable<>(columns, id::applyAsInt);
            table.getAccessibleContext().setAccessibleName(name);
            table.keepWidths(app.sizes, "scans " + name.toLowerCase(Locale.ROOT));
            table.getSelectionModel().addListSelectionListener(e -> {
                T row = table.selected();
                if (!e.getValueIsAdjusting() && !table.isUpdating() && row != null && current == this) {
                    showChart(id.applyAsInt(row), title.apply(row));
                }
            });
            table.onOpen(row -> app.openSite(title.apply(row)));
            table.onMenu(row -> menu(id.applyAsInt(row), title.apply(row)));
            JScrollPane scroll = new JScrollPane(table);
            scroll.setHorizontalScrollBarPolicy(ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER);
            tables.add(scroll, name);
        }

        private void show(List<T> rows) {
            boolean first = table.getRowCount() == 0;
            table.setEmptyText("No " + name.toLowerCase(Locale.ROOT) + " right now. Lower limits show more.");
            table.setRows(rows, true);
            settled = true;
            if (first && !rows.isEmpty()) {
                table.setRowSelectionInterval(0, 0);
            }
        }

        private void showSelected() {
            T row = table.selected();
            if (row != null) {
                showChart(id.applyAsInt(row), title.apply(row));
            }
        }
    }

    /** True when the view on screen shows the answer to the last request. */
    boolean settled() {
        return current.settled;
    }

    JPopupMenu menu(int id, String name) {
        JPopupMenu menu = new JPopupMenu();
        Item chosen = new Item(id, name);
        App.menuItem(menu, "Open chart", () -> app.openChart(id, name));
        App.menuItem(menu, "Open on website", () -> app.openSite(name));
        App.menuItem(menu, "Open in plugin", () -> app.openInPlugin(id, name));
        App.menuItem(menu, "Copy name", () -> app.copy(name));
        boolean watched = app.watched(id);
        App.menuItem(menu, watched ? "Remove from watchlist" : "Add to watchlist", () -> app.watch(id, !watched));
        App.menuItem(menu, "Set alert...", () -> AlertDialog.add(app, prices, chosen));
        menu.addSeparator();
        App.menuItem(menu, "Block", () -> app.block(chosen));
        return menu;
    }

    private static String units(long units, long limit) {
        return Fmt.gp(units) + " units the volume and buy limit allow; buy limit "
                + (limit > 0 ? Fmt.gp(limit) + " per 4 hours" : "unknown");
    }

    private static <T> DataTable.Column<T> name(Function<T, String> name, ToIntFunction<T> id) {
        return DataTable.Column.<T>of("Item", 190, DataTable.Kind.TEXT, name::apply, name).icon(id);
    }

    private static <T> DataTable.Column<T> gp(String title, int width, ToLongFunction<T> value) {
        return DataTable.Column.<T>of(title, width, DataTable.Kind.NUMBER, value::applyAsLong, r -> Fmt.gp(value.applyAsLong(r)));
    }

    private static <T> DataTable.Column<T> percent(String title, ToDoubleFunction<T> value) {
        return DataTable.Column.<T>of(title, 75, DataTable.Kind.NUMBER, value::applyAsDouble, r -> Fmt.roi(value.applyAsDouble(r)))
                .brief(title, r -> Fmt.briefRoi(value.applyAsDouble(r)));
    }

    private static <T> DataTable.Column<T> lastTrade(ToLongFunction<T> value) {
        return DataTable.Column.<T>of("Last trade", 90, DataTable.Kind.NUMBER, value::applyAsLong, r -> Fmt.ago(value.applyAsLong(r)));
    }

    private static List<DataTable.Column<Scans.Dip>> dipColumns() {
        return List.of(
                name(Scans.Dip::name, Scans.Dip::id),
                ScansTab.<Scans.Dip>gp("Buy at", 95, Scans.Dip::buy).flashing().exactFirst(),
                ScansTab.<Scans.Dip>gp("Average last hour", 120, Scans.Dip::hourAverage).brief("Hour avg"),
                ScansTab.<Scans.Dip>gp("Sell target", 95, Scans.Dip::sellTarget).brief("Target").exactFirst(),
                ScansTab.<Scans.Dip>gp("Profit each", 90, Scans.Dip::profit).brief("Profit"),
                ScansTab.<Scans.Dip>gp("Buy limit units", 100, Scans.Dip::units).brief("Units"),
                ScansTab.<Scans.Dip>gp("Profit on those", 110, Scans.Dip::total).brief("Total"),
                percent("ROI", Scans.Dip::roi),
                ScansTab.<Scans.Dip>gp("Volume 24h", 100, Scans.Dip::dailyVolume).brief("Vol 24h"),
                ScansTab.<Scans.Dip>lastTrade(Scans.Dip::lastTrade).brief("Traded"));
    }

    private static List<DataTable.Column<Scans.Dump>> dumpColumns() {
        return List.of(
                name(Scans.Dump::name, Scans.Dump::id),
                percent("Drop %", Scans.Dump::drop),
                ScansTab.<Scans.Dump>gp("Buy at", 95, Scans.Dump::buy).flashing().exactFirst(),
                ScansTab.<Scans.Dump>gp("Sells now at", 100, Scans.Dump::sellNow).brief("Sells now").flashing(),
                ScansTab.<Scans.Dump>gp("Average last hour", 120, Scans.Dump::hourAverage).brief("Hour avg"),
                ScansTab.<Scans.Dump>gp("Sell target", 95, Scans.Dump::sellTarget).brief("Target").exactFirst(),
                ScansTab.<Scans.Dump>gp("Profit each", 90, Scans.Dump::profit).brief("Profit"),
                ScansTab.<Scans.Dump>gp("Buy limit units", 100, Scans.Dump::units).brief("Units"),
                ScansTab.<Scans.Dump>gp("Profit on those", 110, Scans.Dump::total).brief("Total"),
                percent("ROI", Scans.Dump::roi),
                ScansTab.<Scans.Dump>gp("Volume 24h", 100, Scans.Dump::dailyVolume).brief("Vol 24h"),
                ScansTab.<Scans.Dump>lastTrade(Scans.Dump::lastTrade).brief("Traded"));
    }

    private static List<DataTable.Column<Scans.Snipe>> snipeColumns() {
        return List.of(
                name(Scans.Snipe::name, Scans.Snipe::id),
                DataTable.Column.<Scans.Snipe>of("Last trade", 90, DataTable.Kind.NUMBER, Scans.Snipe::hoursAgo,
                        s -> s.hoursAgo() >= 999 ? "unknown" : String.format(Locale.US, "%.1f h", s.hoursAgo())).brief("Traded"),
                ScansTab.<Scans.Snipe>gp("High", 100, Scans.Snipe::high).flashing(),
                ScansTab.<Scans.Snipe>gp("Low", 100, Scans.Snipe::low).flashing(),
                DataTable.Column.<Scans.Snipe>of("Per hour", 75, DataTable.Kind.NUMBER, Scans.Snipe::volumePerHour,
                        s -> String.format(Locale.US, "%.1f", s.volumePerHour())).brief("An hour"),
                percent("Spread %", Scans.Snipe::spread),
                ScansTab.<Scans.Snipe>gp("Profit each", 95, Scans.Snipe::profit).brief("Profit"),
                percent("ROI", Scans.Snipe::roi),
                ScansTab.<Scans.Snipe>gp("Profit on limit", 110, Scans.Snipe::total).brief("Total"),
                DataTable.Column.<Scans.Snipe>of("Buy limit", 80, DataTable.Kind.NUMBER, Scans.Snipe::limit, s -> Fmt.price(s.limit()))
                        .brief("Limit"));
    }
}
