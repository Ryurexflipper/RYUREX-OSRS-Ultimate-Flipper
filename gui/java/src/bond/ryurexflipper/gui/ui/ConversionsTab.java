package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.AppFiles;
import bond.ryurexflipper.gui.core.ConversionLimits;
import bond.ryurexflipper.gui.core.Conversions;
import bond.ryurexflipper.gui.core.Conversions.Kind;
import bond.ryurexflipper.gui.core.Conversions.Limits;
import bond.ryurexflipper.gui.core.Conversions.Part;
import bond.ryurexflipper.gui.core.Conversions.Row;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.Model.World;
import bond.ryurexflipper.gui.core.PriceFeed;
import com.formdev.flatlaf.FlatClientProperties;
import java.awt.BorderLayout;
import java.awt.CardLayout;
import java.awt.Color;
import java.awt.Dimension;
import java.awt.FlowLayout;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.GridLayout;
import java.awt.Insets;
import java.awt.RenderingHints;
import java.awt.event.ComponentAdapter;
import java.awt.event.ComponentEvent;
import java.awt.event.HierarchyEvent;
import java.util.Comparator;
import java.util.EnumMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.function.Function;
import java.util.function.ToLongFunction;
import java.util.stream.Collectors;
import javax.swing.*;
import javax.swing.event.DocumentEvent;
import javax.swing.event.DocumentListener;

/** Conversions: a table per kind, the selected one worked out as a sum on the right and the limits below. */
final class ConversionsTab extends JPanel {
    private static final int COINS = 995;

    private static final Map<Kind, String> TITLES = new EnumMap<>(Map.of(Kind.POTIONS, "Potions",
            Kind.DECANTS, "Decants", Kind.SAPLINGS, "Saplings", Kind.SETS, "Sets",
            Kind.CRAFTING, "Crafting", Kind.ALCH, "High alch", Kind.HERBS, "Herbs"));

    private static final Map<Kind, String> TIPS = new EnumMap<>(Map.of(
            Kind.POTIONS, "Buy potions with 3 doses, sell them with 4",
            Kind.DECANTS, "Every other change of doses that pays",
            Kind.SAPLINGS, "Buy seeds, grow them, sell the saplings",
            Kind.SETS, "Put armour sets and godswords together, or take them apart",
            Kind.CRAFTING, "Buy parts, make the item, sell it",
            Kind.ALCH, "Buy items and cast High Level Alchemy on them",
            Kind.HERBS, "Buy herbs and other ingredients, sell the potion"));

    private record Found(Map<Kind, List<Row>> rows, String problem) {}

    private final App app;
    private final Prices prices;
    private final Map<Kind, DataTable<Row>> tables = new EnumMap<>(Kind.class);
    private final Map<Kind, JToggleButton> buttons = new EnumMap<>(Kind.class);
    private final Map<Kind, Limits> limits = new EnumMap<>(Kind.class);
    private final Map<Kind, Row> chosen = new EnumMap<>(Kind.class);
    private final JTextField search = new JTextField();
    private final CardLayout cards = new CardLayout();
    private final JPanel deck = new JPanel(cards);
    private final Details details;
    private final JSpinner minProfit = spinner(10_000_000, 25);
    private final JSpinner minRoi = spinner(1000, 0.5);
    private final JSpinner minHour = spinner(10_000_000, 100);
    private final JSpinner maxAge = spinner(10_000, 1);
    private final JButton reset = new JButton("Reset limits");
    private final JLabel hourLabel = new Caption("Min per hour (K)");
    private final JLabel summary = new JLabel(" ");
    private Kind kind = Kind.POTIONS;
    private Map<Kind, List<Row>> rows = Map.of();
    private PriceFeed.Market shown;
    private String problem = "";
    private int number;
    private final Timer saveSoon;
    private boolean fresh, syncing;

    ConversionsTab(App app, Prices prices) {
        super(new BorderLayout(0, 10));
        this.app = app;
        this.prices = prices;
        details = new Details();  // its chart needs both
        setBorder(BorderFactory.createEmptyBorder(10, 0, 0, 0));

        search.putClientProperty(FlatClientProperties.PLACEHOLDER_TEXT, "Search conversions");
        search.putClientProperty(FlatClientProperties.TEXT_FIELD_SHOW_CLEAR_BUTTON, true);
        search.setPreferredSize(new Dimension(130, 32));
        search.getDocument().addDocumentListener(new DocumentListener() {
            @Override public void insertUpdate(DocumentEvent e) { fill(); }
            @Override public void removeUpdate(DocumentEvent e) { fill(); }
            @Override public void changedUpdate(DocumentEvent e) { fill(); }
        });
        JPanel kinds = new JPanel(new FlowLayout(FlowLayout.RIGHT, 4, 0));
        ButtonGroup group = new ButtonGroup();
        // test pictures start with the usual limits and save nothing
        limits.putAll(app.testing ? defaults() : ConversionLimits.load(AppFiles.config()));
        saveSoon = new Timer(400, e -> saveLimits());
        saveSoon.setRepeats(false);
        for (Kind k : Kind.values()) {
            JToggleButton b = new JToggleButton(TITLES.get(k), k == kind) {
                @Override public Dimension getPreferredSize() { return new Dimension(super.getPreferredSize().width + Scaling.px(3), Scaling.px(32)); }
            };
            b.setToolTipText(TIPS.get(k));
            b.addActionListener(e -> choose(k));
            group.add(b);
            buttons.put(k, b);
            kinds.add(b);
            deck.add(table(k), k.name());
        }
        JPanel top = new JPanel(new BorderLayout(10, 0));
        top.add(search);
        top.add(kinds, BorderLayout.EAST);
        add(top, BorderLayout.NORTH);

        JScrollPane side = new JScrollPane(details);
        side.setBorder(BorderFactory.createEmptyBorder());
        side.setHorizontalScrollBarPolicy(ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER);
        // the chart is under the table, where it can be wide; beside it the facts would need scrolling
        FixedSplit left = new FixedSplit(false, 0.5, 120, 190, 14, deck, details.graphBox).adjustable(app.sizes, "conversions");
        add(new FixedSplit(true, 2 / 3.0, 420, 360, 12, left, side));

        JPanel fields = new JPanel(new FlowLayout(FlowLayout.LEFT, 8, 0));
        fields.setBorder(BorderFactory.createEmptyBorder(0, -8, 0, 0));
        JLabel profit = new Caption("Min profit (K)"), roi = new Caption("Min ROI %"), age = new Caption("Max price age (h)");
        profit.setLabelFor(minProfit);
        roi.setLabelFor(minRoi);
        hourLabel.setLabelFor(minHour);
        age.setLabelFor(maxAge);
        maxAge.setToolTipText("Hides conversions with an older price in them. 0 shows every age.");
        reset.setToolTipText("The usual limits for this kind");
        reset.addActionListener(e -> {
            limits.put(kind, Conversions.defaults(kind));
            showLimits();
            saveSoon.restart();
            fill();
        });
        for (JComponent c : new JComponent[] {profit, minProfit, roi, minRoi, hourLabel, minHour, age, maxAge, reset}) {
            fields.add(c);
        }
        JPanel bottom = new JPanel(new BorderLayout(12, 0));
        bottom.add(fields, BorderLayout.WEST);
        summary.setHorizontalAlignment(SwingConstants.RIGHT);
        summary.setMinimumSize(new Dimension(10, 10));
        summary.putClientProperty("html.disable", true);
        bottom.add(summary);
        add(bottom, BorderLayout.SOUTH);
        for (JSpinner s : new JSpinner[] {minProfit, minRoi, minHour, maxAge}) {
            s.addChangeListener(e -> limitsChanged());
        }
        showLimits();

        prices.onChange(this::pricesChanged);
        app.onListsChanged(() -> compute(false));
        addHierarchyListener(e -> {  // the work waits until the tab is looked at
            if (isShowing() && shown != prices.market()) {
                compute(fresh);
            }
            if ((e.getChangeFlags() & HierarchyEvent.SHOWING_CHANGED) != 0 && isShowing()) {
                details.chart(false);
            }
        });
        fill();
    }

    /** As clicking the button of this kind. */
    void choose(Kind k) {
        kind = k;
        buttons.get(k).setSelected(true);
        cards.show(deck, k.name());
        showLimits();
        fill();
    }

    private static Map<Kind, Limits> defaults() {
        Map<Kind, Limits> usual = new EnumMap<>(Kind.class);
        for (Kind k : Kind.values()) {
            usual.put(k, Conversions.defaults(k));
        }
        return usual;
    }

    private void saveLimits() {
        if (!app.testing) {
            Map<Kind, Limits> copy = new EnumMap<>(limits);
            app.background(() -> {
                ConversionLimits.save(AppFiles.config(), copy);
                return true;
            }, done -> {}, error -> app.messages.error("The conversion limits could not be saved: " + App.reason(error)));
        }
    }

    boolean upToDate() {
        return shown != null && shown == prices.market();
    }

    private JScrollPane table(Kind k) {
        DataTable<Row> table = new DataTable<>(columns(k), Row::key);
        tables.put(k, table);
        table.getSelectionModel().addListSelectionListener(e -> {
            if (!e.getValueIsAdjusting() && !table.isUpdating() && table.selected() != null) {
                chosen.put(k, table.selected());
                details.show(table.selected());
            }
        });
        table.showExtras(true);
        table.keepWidths(app.sizes, "conversions." + k.name());
        table.onOpen(r -> app.openSite(main(r).name()));
        table.onMenu(this::menu);
        JScrollPane scroll = new JScrollPane(table);
        scroll.setHorizontalScrollBarPolicy(ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER);
        scroll.addComponentListener(new ComponentAdapter() {  // on a small window the names need the room; the details have it all
            private boolean all = true;

            @Override public void componentResized(ComponentEvent e) {
                if (all != scroll.getWidth() >= 760) {
                    all = !all;
                    table.showExtras(all);
                }
            }
        });
        return scroll;
    }

    /** The item a conversion is about: what is sold, or the set that is taken apart. */
    private static Item main(Row r) {
        Part set = r.buys().get(0);
        return r.kind() == Kind.SETS && r.buys().size() == 1 ? new Item(set.id(), set.name()) : new Item(r.itemId(), r.itemName());
    }

    /** The real items bought and sold, each once, bought first. Not coins and not the alch value. */
    static List<Item> charted(Row r) {
        Map<Integer, Item> items = new LinkedHashMap<>();
        for (List<Part> side : List.of(r.buys(), r.sells())) {
            for (Part p : side) {
                if (p.id() > 0 && p.id() != COINS && p.time() != Conversions.FIXED) {
                    items.putIfAbsent(p.id(), new Item(p.id(), p.name()));
                }
            }
        }
        return List.copyOf(items.values());
    }

    private JPopupMenu menu(Row r) {
        JPopupMenu menu = new JPopupMenu();
        for (Item part : charted(r).stream().limit(6).toList()) {
            App.menuItem(menu, "Open chart: " + part.name(), () -> app.openChart(part.id(), part.name()));
        }
        menu.addSeparator();
        Item item = main(r);
        App.menuItem(menu, "Open on website", () -> app.openSite(item.name()));
        App.menuItem(menu, "Open in plugin", () -> app.openInPlugin(item.id(), item.name()));
        App.menuItem(menu, "Copy name", () -> app.copy(item.name()));
        boolean watched = app.watched(item.id());
        App.menuItem(menu, watched ? "Remove from watchlist" : "Add to watchlist", () -> app.watch(item.id(), !watched));
        App.menuItem(menu, "Set alert...", () -> AlertDialog.add(app, prices, item));
        menu.addSeparator();
        App.menuItem(menu, "Block " + item.name(), () -> app.block(item));
        return menu;
    }

    private void pricesChanged(boolean arrived) {
        if (prices.market() == null) {
            number++;  // the other game was chosen
            shown = null;
            rows = Map.of();
            problem = "";
            chosen.clear();
            fill();
        } else if (arrived) {
            compute(true);
        }
    }

    private void compute(boolean newPrices) {
        PriceFeed.Market market = prices.market();
        fresh |= newPrices;
        if (market == null || !isShowing()) {
            return;
        }
        int mine = ++number;
        World world = market.world();
        Set<Integer> blocked = app.settings().blocked().stream().map(Item::id).collect(Collectors.toSet());
        app.background(() -> {
            Conversions.SixHours six = null;
            String failed = "";
            try {
                six = Conversions.SixHours.load(world);
            } catch (java.io.IOException e) {
                failed = "6-hour volumes unavailable: " + App.reason(e);
            }
            return new Found(Conversions.compute(market, six, blocked), failed);
        }, found -> {
            if (mine == number) {
                rows = found.rows;
                problem = found.problem;
                shown = market;
                fill();
                fresh = false;
            }
        }, error -> {
            if (mine == number) {
                problem = "Conversions could not be worked out: " + App.reason(error);
                fill();
            }
        });
    }

    /** Puts the rows that pass the limits and the search in the table of the kind on screen. */
    private void fill() {
        DataTable<Row> table = tables.get(kind);
        String query = search.getText().trim().toLowerCase(Locale.ROOT);
        List<Row> all = rows.getOrDefault(kind, List.of());
        List<Row> passing = all.stream().filter(r -> Conversions.passes(r, limits.get(kind)))
                .filter(r -> (r.name() + " " + r.itemName()).toLowerCase(Locale.ROOT).contains(query)).toList();
        boolean needsVolumes = kind == Kind.POTIONS || kind == Kind.DECANTS || kind == Kind.SAPLINGS;
        String trouble = needsVolumes || rows.isEmpty() ? problem : "";
        table.setEmptyText(!trouble.isEmpty() ? trouble : shown == null ? "Loading prices..."
                : all.isEmpty() ? "Nothing profitable here right now"
                : !query.isEmpty() ? "Nothing matches this search and these limits"
                : whyEmpty(all, limits.get(kind)));
        table.setRows(passing, fresh);
        boolean newPrices = fresh;
        Row last = chosen.get(kind);
        if (table.selected() == null && !passing.isEmpty() && (last == null || !table.select(last.key()))) {
            table.setRowSelectionInterval(0, 0);
        }
        Row selected = table.selected();
        if (selected != null) {
            chosen.put(kind, selected);
        }
        details.show(selected);
        if (newPrices) {
            details.chart(true);
        }
        summary.setText(shown == null ? trouble.isEmpty() ? " " : trouble
                : String.format(Locale.US, "%,d of %,d shown", passing.size(), all.size()) + (trouble.isEmpty() ? "" : "  |  " + trouble));
        summary.setToolTipText(shown == null ? null : summary.getText() + ", prices from " + Fmt.clock(shown.loadedAtSeconds()));
    }

    /** Which limit hides everything, and what would show it. */
    private static String whyEmpty(List<Row> all, Limits limits) {
        Row best = all.stream().max(Comparator.comparingLong(Row::profit)).orElseThrow();
        long most = best.profit();
        String found = String.format(Locale.US, "%,d found, ", all.size());
        if (most <= 0 && limits.minProfit() >= 0) {
            return found + "but none makes a profit right now";
        }
        if (most < limits.minProfit()) {
            return found + "but the best makes " + Fmt.gp(most) + ". Lower Min profit to see it.";
        }
        if (all.stream().noneMatch(r -> Conversions.freshEnough(r, limits))) {
            return found + "but their prices are too old. Raise Max price age to see them.";
        }
        return found + "but none reaches all limits below";
    }

    private void showLimits() {
        syncing = true;
        Limits l = limits.get(kind);
        minProfit.setValue(l.minProfit() / 1000.0);
        minRoi.setValue(l.minRoi());
        minHour.setValue(l.minPerHour());
        maxAge.setValue(l.maxAgeHours());
        syncing = false;
        // Python's "per hour" is just the profit itself for these kinds, so a second field would say the same
        boolean hours = kind == Kind.SETS || kind == Kind.CRAFTING || kind == Kind.ALCH || kind == Kind.HERBS;
        hourLabel.setVisible(hours);
        minHour.setVisible(hours);
        minProfit.setToolTipText(needsPlan() ? "Per 4 hours"
                : kind == Kind.SAPLINGS ? "Per batch" : "For making or trading one");
    }

    private boolean needsPlan() { return kind == Kind.POTIONS || kind == Kind.DECANTS; }

    private void limitsChanged() {
        if (!syncing) {
            limits.put(kind, new Limits(Math.round(number(minProfit) * 1000), number(minRoi),
                    minHour.isVisible() ? number(minHour) : 0, number(maxAge)));
            saveSoon.restart();
            fill();
        }
    }

    private static double number(JSpinner s) { return ((Number) s.getValue()).doubleValue(); }

    private static JSpinner spinner(double max, double step) {
        JSpinner s = new JSpinner(new SpinnerNumberModel(0.0, 0.0, max, step));
        JSpinner.NumberEditor editor = new JSpinner.NumberEditor(s, "0.##");
        editor.getFormat().setGroupingUsed(false);
        s.setEditor(editor);
        ((javax.swing.text.DefaultFormatter) editor.getTextField().getFormatter()).setCommitsOnValidEdit(true);
        s.setPreferredSize(new Dimension(74, 32));
        return s;
    }

    // ---- columns ----

    /** Every kind starts the same: item, profit, return, cost, what limits it and how old its prices are. */
    private static List<DataTable.Column<Row>> columns(Kind kind) {
        DataTable.Column<Row> roi = DataTable.Column.<Row>of("ROI", 70, DataTable.Kind.NUMBER, Row::roi, r -> Fmt.roi(r.roi()))
                .brief("ROI", r -> Fmt.briefRoi(r.roi()));
        DataTable.Column<Row> trend = DataTable.Column.<Row>of("Trend", 80, DataTable.Kind.TREND, r -> Fmt.rank(r.trend()),
                r -> Fmt.trend(r.trend())).brief("Trend", r -> Fmt.trendMark(r.trend())).optional();
        DataTable.Column<Row> age = DataTable.Column.<Row>of("Price age", 75, DataTable.Kind.NUMBER,
                r -> r.age() < 0 ? Long.MAX_VALUE : r.age(), r -> age(r.age()) + (r.old() ? " \u26a0" : ""));
        DataTable.Column<Row> limited = text("Limited by", 90, ConversionsTab::limitedBy);
        DataTable.Column<Row> hour = thousands("Profit per hour", Row::perHour);
        DataTable.Column<Row> cost = gp("Cost", Row::cost);
        return switch (kind) {
            case POTIONS -> List.of(name("Potion"), gp("Profit 4h", Row::profit), roi, cost, limited, age,
                    first("Buy (3)", 0, true).optional(), first("Sell (4)", 0, false).optional(),
                    gp("Buy amount", Row::volumeIn).optional(), gp("Profit day", Row::dayProfit).optional());
            case DECANTS -> List.of(name("Potion"), text("Doses", 90, Row::action), gp("Profit 4h", Row::profit), roi, cost,
                    limited, age, first("Buy", 0, true).optional(), first("Sell", 0, false).optional(),
                    gp("Buy amount", Row::volumeIn).optional());
            case SAPLINGS -> List.of(name("Tree"), gp("Profit", Row::profit), roi, cost, limited, age,
                    first("Buy seed", 0, true).optional(), first("Sell sapling", 0, false).optional(),
                    gp("Saplings traded 4h", Row::volumeOut).optional(), trend);
            case SETS -> List.of(name("Set"), text("What to do", 150, Row::action).brief("What to do",
                    r -> r.buys().size() == 1 ? "Sell pieces" : "Sell set"), gp("Profit", Row::profit), roi, cost, hour, limited, age, trend);
            case CRAFTING -> List.of(name("Item"), gp("Profit", Row::profit), roi, cost, hour, limited, age,
                    gp("Made per hour", r -> r.volumeIn() * r.sells().get(0).quantity()).optional(), trend);
            case ALCH -> List.of(name("Item"), gp("Profit each", Row::profit), roi, cost, hour, limited, age, gp("Alch value", Row::revenue).optional(),
                    gp("Buy limit", Row::limit).optional(), trend);
            case HERBS -> List.of(name("Potion"), gp("Profit each", Row::profit), roi, cost, hour, limited, age,
                    gp("Profit per dose", r -> Math.round(r.perUnit())).optional(), trend);
        };
    }

    /** In two words; the details name the item. */
    private static String limitedBy(Row r) {
        return r.thin() ? "Few trades" : r.limitedBy().startsWith("Volume") ? "Volume" : r.limitedBy();
    }

    private static String age(long seconds) {
        return seconds < 0 ? "?" : seconds < 60 ? "<1 min" : seconds < 3600 ? seconds / 60 + " min"
                : seconds < 48 * 3600 ? seconds / 3600 + " h" : seconds / 86_400 + " d";
    }

    private static DataTable.Column<Row> name(String title) {
        return DataTable.Column.<Row>of(title, 160, DataTable.Kind.TEXT, Row::name, Row::name).icon(r -> main(r).id());
    }

    private static DataTable.Column<Row> text(String title, int width, Function<Row, String> value) {
        return DataTable.Column.of(title, width, DataTable.Kind.CENTER, value::apply, value);
    }

    private static DataTable.Column<Row> gp(String title, ToLongFunction<Row> value) {
        return DataTable.Column.of(title, 95, DataTable.Kind.NUMBER, value::applyAsLong, r -> Fmt.gp(value.applyAsLong(r)));
    }

    /** The price of one of the parts. It lights up when it changes. */
    private static DataTable.Column<Row> first(String title, int at, boolean bought) {
        return gp(title, r -> (bought ? r.buys() : r.sells()).get(at).price()).flashing();
    }

    /** Kept in thousands by the rules, shown in gp like every other amount. */
    private static DataTable.Column<Row> thousands(String title, Function<Row, Double> value) {
        return gp(title, r -> Math.round(value.apply(r) * 1000));
    }

    // ---- the selected conversion ----

    private final class Details extends JPanel implements Scrollable {
        private final JLabel name = new JLabel("No conversion selected");
        private final JLabel action = quiet(" ");
        private final JTextArea pace = note(), warnings = note();
        private final JLabel[] titles = new JLabel[6], facts = new JLabel[6];
        private final JPanel parts = new JPanel(new GridBagLayout());
        private final JButton site = new JButton("Open on website");
        private final JButton plugin = new JButton("Open in plugin");
        private final JButton watch = new JButton("Watch");
        private Row row;
        private final ChartPane graph = new ChartPane(app, prices);
        private final JPanel choice = new JPanel(new WrapLayout(0, 2));
        private final JPanel graphBox = new JPanel(new BorderLayout(0, 4));
        /** What can be charted, which of it is, and of which conversion. */
        private List<Item> items = List.of();
        private Item charting;
        private Object chartedRow;

        Details() {
            super(new BorderLayout(0, 14));
            setBorder(BorderFactory.createEmptyBorder(4, 0, 0, 0));
            name.putClientProperty(FlatClientProperties.STYLE, "font: bold +6");
            name.putClientProperty("html.disable", true);
            name.setMinimumSize(new Dimension(50, 24));
            JPanel heading = new JPanel(new BorderLayout(0, 2));
            heading.add(name, BorderLayout.NORTH);
            heading.add(action);
            name.setIconTextGap(8);
            JPanel tiles = new JPanel(new GridLayout(2, 3, 6, 6));
            for (int i = 0; i < facts.length; i++) {
                titles[i] = quiet(" ");
                facts[i] = new JLabel("-");
                facts[i].putClientProperty(FlatClientProperties.STYLE, "font: bold +1");
                JPanel tile = new Tile();
                tile.add(titles[i], BorderLayout.NORTH);
                tile.add(facts[i]);
                tiles.add(tile);
            }
            JPanel buttons = new JPanel(new GridLayout(1, 3, 6, 0));
            for (JButton b : new JButton[] {site, plugin, watch}) {
                b.setMargin(new Insets(2, 4, 2, 4));
                buttons.add(b);
            }
            site.addActionListener(e -> app.openSite(main(row).name()));
            plugin.addActionListener(e -> app.openInPlugin(main(row).id(), main(row).name()));
            watch.addActionListener(e -> app.watch(main(row).id(), !app.watched(main(row).id())));
            JPanel notes = new JPanel(new BorderLayout(0, 4));
            notes.add(pace, BorderLayout.NORTH);
            notes.add(warnings);
            JPanel facts = new JPanel(new BorderLayout(0, 8));
            facts.add(tiles, BorderLayout.NORTH);
            facts.add(notes);
            JPanel head = new JPanel(new BorderLayout(0, 10));
            head.add(heading, BorderLayout.NORTH);
            head.add(facts);
            head.add(buttons, BorderLayout.SOUTH);
            add(head, BorderLayout.NORTH);
            parts.setBorder(BorderFactory.createEmptyBorder(0, 0, 8, 5));
            WrapLayout.follow(choice);
            graphBox.add(choice, BorderLayout.NORTH);
            graphBox.add(graph);
            JPanel body = new JPanel(new BorderLayout());
            body.add(parts, BorderLayout.NORTH);
            add(body);
            show((Row) null);
        }

        void show(Row r) {
            row = r;
            for (JButton b : new JButton[] {site, plugin, watch}) {
                b.setEnabled(r != null);
            }
            parts.removeAll();
            String[] texts = {"Profit", "-", "ROI", "-", "Cost", "-", "Profit per hour", "-", "Limited by", "-", "Price age", "-"};
            if (r == null) {
                name.setText("No conversion selected");
                name.setIcon(null);
                action.setText(" ");
                pace.setText("");
                warnings.setText("");
            } else {
                Item item = main(r);
                name.setText(r.name());
                name.setToolTipText(r.name());
                name.setIcon(ItemIcons.icon(item.id(), 28));
                action.setText(r.kind() == Kind.POTIONS || r.kind() == Kind.DECANTS
                        ? "Buy " + r.action().replace(" to ", ", decant, sell ") : r.action());
                watch.setText(app.watched(item.id()) ? "Unwatch" : "Watch");
                watch.setToolTipText(item.name());
                pace.setText(pace(r));
                warnings.setText(String.join("\n", r.warnings()));
                texts[0] = needsPlan() ? "Profit in 4 hours" : r.kind() == Kind.SAPLINGS ? "Profit per batch" : "Profit";
                texts[1] = Fmt.gp(r.profit());
                texts[3] = Fmt.roi(r.roi());
                texts[5] = Fmt.gp(r.cost());
                texts[6] = switch (r.kind()) {
                    case POTIONS, DECANTS -> "Profit per day";
                    case SAPLINGS -> "Profit each";
                    case SETS, CRAFTING, HERBS, ALCH -> "Profit per hour";
                };
                texts[7] = Fmt.gp(switch (r.kind()) {
                    case POTIONS, DECANTS -> r.dayProfit();
                    case SAPLINGS -> Math.round(r.perUnit());
                    case SETS, CRAFTING, HERBS, ALCH -> Math.round(r.perHour() * 1000);
                });
                texts[9] = limitedBy(r);
                texts[11] = age(r.age());
                sum(r);
            }
            choose(r);
            pace.setVisible(r != null);
            warnings.setVisible(r != null && !r.warnings().isEmpty());
            for (int i = 0; i < facts.length; i++) {
                titles[i].setText(texts[2 * i]);
                facts[i].setText(texts[2 * i + 1]);
                facts[i].setToolTipText(r == null ? null : texts[2 * i + 1]);
            }
            colour();
            parts.revalidate();
            parts.repaint();
        }

        /** The buttons of the chart. The same conversion with new prices keeps the chosen item. */
        private void choose(Row r) {
            List<Item> next = r == null ? List.of() : charted(r);
            Object key = r == null ? null : r.key();
            boolean same = Objects.equals(key, chartedRow) && next.equals(items);
            if (same) {
                chart(false);
                return;
            }
            Item kept = Objects.equals(key, chartedRow) && next.contains(charting) ? charting : null;
            chartedRow = key;
            items = next;
            charting = kept != null ? kept : next.isEmpty() ? null : next.get(0);
            choice.removeAll();
            if (next.size() > 4) {
                JComboBox<String> box = new JComboBox<>(next.stream().map(Item::name).toArray(String[]::new));
                box.setSelectedIndex(next.indexOf(charting));
                box.addActionListener(e -> {
                    charting = items.get(box.getSelectedIndex());
                    chart(false);
                });
                choice.add(box);
            } else {
                ButtonGroup group = new ButtonGroup();
                for (Item one : next) {
                    JToggleButton b = new JToggleButton(one.name(), one.equals(charting));
                    b.putClientProperty(FlatClientProperties.BUTTON_TYPE, FlatClientProperties.BUTTON_TYPE_TOOLBAR_BUTTON);
                    b.putClientProperty(FlatClientProperties.STYLE, "font: -1; margin: 3,6,3,6");
                    b.putClientProperty("html.disable", true);
                    b.addActionListener(e -> {
                        charting = one;
                        chart(false);
                    });
                    group.add(b);
                    choice.add(b);
                }
            }
            choice.revalidate();
            chart(false);
        }

        /** Loads only while the tab is looked at. reload: the prices are new. */
        void chart(boolean reload) {
            if (charting == null) {
                if (graph.item() > 0) {
                    graph.clear();
                }
            } else if (isShowing()) {
                graph.show(charting.id(), charting.name(), reload);
            }
        }

        /** How many can be done, and what stops there being more. */
        private static String pace(Row r) {
            String of = " " + r.limitedItem();
            boolean limit = r.limitedBy().equals("Buy limit");
            return switch (r.kind()) {
                case POTIONS, DECANTS -> "Amounts for 4 hours: " + (limit ? "the buy limit of" : "a tenth of the trades in") + of;
                case SAPLINGS -> Fmt.gp(r.buys().get(0).quantity()) + " at a time. "
                        + (limit ? "Held back by the buy limit of" : "Held back by the trades in") + of;
                case SETS, CRAFTING, HERBS, ALCH -> (r.volumeIn() == 0 ? "Less than once an hour" : "At most " + Fmt.gp(r.volumeIn()) + (r.volumeIn() == 1 ? " time an hour" : " times an hour"))
                        + (r.limitedItem().isEmpty() ? r.kind() == Kind.ALCH ? ", as fast as it can be cast" : ", as fast as it can be made"
                        : (limit ? ": the buy limit of" : ": the trades in") + of);
            };
        }

        private void colour() {
            facts[0].setForeground(row == null || row.profit() == 0 ? null : row.profit() > 0 ? Theme.good() : Theme.bad());
            facts[4].setForeground(row != null && row.thin() ? Theme.bad() : null);
            facts[5].setForeground(row != null && row.old() ? Theme.bad() : null);
            pace.setForeground(Theme.muted());
            warnings.setForeground(Theme.bad());
        }

        @Override public void updateUI() {  // a change of theme
            super.updateUI();
            if (facts != null) {
                show(row);
            }
        }

        /** What is bought, what is sold, and the way from one to the other: every amount below adds up to the profit. */
        private void sum(Row r) {
            int y = 0;
            y = head("Buy", y);
            for (Part p : r.buys()) {
                y = line(p, y);
            }
            y = total("Total cost", r.cost(), null, true, y);
            y = head(r.kind() == Kind.ALCH ? "Cast" : "Sell", y);
            for (Part p : r.sells()) {
                y = line(p, y);
            }
            if (r.kind() != Kind.ALCH) {
                y = total(r.tax() == 0 ? "No tax on this" : "Tax", -r.tax(), null, false, y);
            }
            y = total("Total cost", -r.cost(), null, false, y);
            total("Profit", r.profit(), r.profit() > 0 ? Theme.good() : r.profit() < 0 ? Theme.bad() : null, true, y);
        }

        private int head(String title, int y) {
            JLabel heading = new JLabel(title);
            heading.putClientProperty(FlatClientProperties.STYLE, "font: bold +1");
            Insets around = new Insets(y == 0 ? 0 : 14, 0, 4, 0);
            put(heading, 0, y, 1, around);
            String[] names = {"Amount", "Price", "Total"};
            for (int i = 0; i < names.length; i++) {
                JLabel label = quiet(names[i]);
                label.setHorizontalAlignment(SwingConstants.RIGHT);
                put(label, i + 1, y, 1, new Insets(around.top, 10, 4, 0));
            }
            return y + 1;
        }

        private int line(Part p, int y) {
            JLabel item = new JLabel(p.name(), ItemIcons.icon(p.id(), 20), SwingConstants.LEADING);
            item.putClientProperty("html.disable", true);
            item.setToolTipText(p.name());
            item.setMinimumSize(new Dimension(40, 20));
            item.setPreferredSize(new Dimension(40, 22));
            put(item, 0, y, 1, new Insets(2, 0, 2, 0));
            put(amount(p.quantity(), null), 1, y, 1, new Insets(2, 10, 2, 0));
            long age = shown == null ? 0 : shown.loadedAtSeconds() - p.time();
            boolean old = p.time() != Conversions.FIXED && (p.time() == 0 || age > Conversions.OLD);
            JLabel price = amount(p.price(), old ? Theme.bad() : null);
            price.setToolTipText(p.time() == Conversions.FIXED ? "Never changes" : p.time() == 0 ? "Age unknown" : "Price of " + age(age) + " ago");
            put(price, 2, y, 1, new Insets(2, 10, 2, 0));
            put(amount(p.quantity() * p.price(), null), 3, y, 1, new Insets(2, 10, 2, 0));
            return y + 1;
        }

        private int total(String title, long gp, Color colour, boolean bold, int y) {
            JLabel label = bold ? new Caption(title) : quiet(title), value = amount(gp, colour);
            if (bold) {
                put(new JSeparator(), 0, y++, 4, new Insets(4, 0, 4, 0));
                label.putClientProperty(FlatClientProperties.STYLE, "font: bold");
                value.putClientProperty(FlatClientProperties.STYLE, "font: bold");
            }
            put(label, 0, y, 2, new Insets(2, 0, 2, 0));
            put(value, 2, y, 2, new Insets(2, 10, 2, 0));
            return y + 1;
        }

        private static JLabel amount(long gp, Color colour) {
            JLabel label = new Caption(Fmt.gp(gp));
            label.setHorizontalAlignment(SwingConstants.RIGHT);
            label.setForeground(colour);
            label.setBorder(BorderFactory.createEmptyBorder(0, 0, 0, 3));  // bold digits can be painted a little wider
            return label;
        }

        private void put(JComponent c, int x, int y, int span, Insets around) {
            parts.add(c, new GridBagConstraints(x, y, span, 1, x == 0 ? 1 : 0, 0,
                    x == 0 ? GridBagConstraints.WEST : GridBagConstraints.EAST,
                    GridBagConstraints.HORIZONTAL, around, 0, 0));
        }

        @Override public boolean getScrollableTracksViewportWidth() { return true; }
        @Override public boolean getScrollableTracksViewportHeight() {
            return getParent() != null && getParent().getHeight() >= getPreferredSize().height;
        }
        @Override public Dimension getPreferredScrollableViewportSize() { return getPreferredSize(); }
        @Override public int getScrollableUnitIncrement(java.awt.Rectangle r, int orientation, int direction) { return 16; }
        @Override public int getScrollableBlockIncrement(java.awt.Rectangle r, int orientation, int direction) { return r.height - 16; }
    }

    /** Text that wraps; empty when there is nothing to say. */
    private static JTextArea note() {
        JTextArea area = new JTextArea();
        area.setLineWrap(true);
        area.setWrapStyleWord(true);
        area.setEditable(false);
        area.setFocusable(false);
        area.setOpaque(false);
        area.setMargin(new Insets(0, 0, 0, 0));
        area.setBorder(BorderFactory.createEmptyBorder());
        area.putClientProperty(FlatClientProperties.STYLE, "font: $defaultFont");
        return area;
    }

    /** A little wider than it asks for: at 150% scaling a text can need a fraction more. */
    private static final class Caption extends JLabel {
        Caption(String text) { super(text); }

        @Override public Dimension getPreferredSize() {
            Dimension d = super.getPreferredSize();
            return new Dimension(d.width + Scaling.px(3), d.height);
        }
    }

    private static JLabel quiet(String text) {
        JLabel label = new JLabel(text) {
            @Override public Color getForeground() { return Theme.muted(); }  // follows a change of theme
        };
        label.putClientProperty("html.disable", true);
        return label;
    }

    /** The same rounded box the item panel on Flipping uses for its facts. */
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
