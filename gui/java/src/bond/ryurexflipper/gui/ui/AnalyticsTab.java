package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.AnalyticsSettings;
import bond.ryurexflipper.gui.core.AppFiles;
import bond.ryurexflipper.gui.core.FlipScanner;
import bond.ryurexflipper.gui.core.HistoryCheck;
import bond.ryurexflipper.gui.core.HistoryCheck.End;
import bond.ryurexflipper.gui.core.HistoryCheck.Report;
import bond.ryurexflipper.gui.core.HistoryCheck.Trade;
import bond.ryurexflipper.gui.core.HistoryCheck.Verdict;
import bond.ryurexflipper.gui.core.Model.Filters;
import bond.ryurexflipper.gui.core.Model.Flip;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.Model.Point;
import bond.ryurexflipper.gui.core.Model.World;
import bond.ryurexflipper.gui.core.PriceFeed;
import bond.ryurexflipper.gui.core.Presets;
import com.formdev.flatlaf.FlatClientProperties;
import java.awt.BasicStroke;
import java.awt.BorderLayout;
import java.awt.Color;
import java.awt.Dimension;
import java.awt.FontMetrics;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.GridLayout;
import java.awt.Insets;
import java.awt.RenderingHints;
import java.awt.event.HierarchyEvent;
import java.awt.event.MouseAdapter;
import java.awt.event.MouseEvent;
import java.awt.geom.Path2D;
import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.Function;
import java.util.function.ToDoubleFunction;
import java.util.stream.Collectors;
import javax.swing.*;

/** Analytics: an honest history check. The best candidates of the scan, each replayed on its own hourly prices. */
final class AnalyticsTab extends JPanel {
    private static final int AT_ONCE = 4, PAUSE_MS = 150, LIST_ROWS = 8;
    private static final long KEEP_SECONDS = 30 * 60;
    private static final int HIDDEN_MS = 2 * 60_000;
    private static final DateTimeFormatter WHEN = DateTimeFormatter.ofPattern("d MMM HH:mm", Locale.ENGLISH);

    private record Row(int id, String name, Report report) {}
    private record Series(long at, List<Point> points) {}

    private final App app;
    private final Prices prices;
    private final DataTable<Row> table = new DataTable<>(columns(), Row::id);
    private final Details details = new Details();
    private final JLabel summary = new JLabel(" ") {
        @Override public Color getForeground() { return Theme.ink(); }  // follows a change of theme
    };
    private final JComboBox<Integer> count = new JComboBox<>(new Integer[] {25, 50, 100});
    private final JComboBox<String> hold = new JComboBox<>(new String[] {"12 hours", "24 hours", "48 hours"});
    private final JButton again = new JButton("Check again");
    /** The history of each item, kept here longer than the price feed does. */
    private final Map<String, Series> kept = new ConcurrentHashMap<>();
    private final ExecutorService loaders = Executors.newFixedThreadPool(AT_ONCE, r -> {
        Thread t = new Thread(r, "history-check");
        t.setDaemon(true);
        return t;
    });
    private final Map<Integer, Row> rows = new HashMap<>();
    private final Timer refill = new Timer(250, e -> fill());
    private final Timer away = new Timer(HIDDEN_MS, e -> stop());
    /** The run that counts; older ones give up. */
    private volatile int run;
    private World world;
    private int total, done, failed;
    private long finishedAt;
    private boolean wanted = true, running;

    AnalyticsTab(App app, Prices prices) {
        super(new BorderLayout(0, 10));
        this.app = app;
        this.prices = prices;
        setBorder(BorderFactory.createEmptyBorder(10, 0, 0, 0));
        refill.setRepeats(false);
        away.setRepeats(false);

        summary.setMinimumSize(new Dimension(10, 10));
        summary.putClientProperty("html.disable", true);
        JPanel top = new JPanel(new BorderLayout(12, 0));
        top.add(summary);
        top.add(new JLabel("Past prices, no promise of profit") {
            @Override public Color getForeground() { return Theme.muted(); }
        }, BorderLayout.EAST);
        add(top, BorderLayout.NORTH);

        JScrollPane scroll = new JScrollPane(table);
        scroll.setHorizontalScrollBarPolicy(ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER);
        JScrollPane side = new JScrollPane(details);
        side.setBorder(BorderFactory.createEmptyBorder());
        side.setHorizontalScrollBarPolicy(ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER);
        side.getVerticalScrollBar().setUnitIncrement(16);
        // under the table there is room for the drawing and the flips; beside it they would need scrolling
        FixedSplit left = new FixedSplit(false, 0.62, 120, 150, 14, scroll, details.replay()).adjustable(app.sizes, "analytics");
        add(new FixedSplit(true, 2 / 3.0, 420, 360, 12, left, side));

        JPanel controls = new JPanel(new WrapLayout(8, 4));
        controls.setBorder(BorderFactory.createEmptyBorder(-4, -8, -4, -8));
        WrapLayout.follow(controls);
        field(controls, "Items", count, "How many items to check: the best by estimated profit under the filters of the Flipping tab");
        field(controls, "Longest hold", hold, "Not sold after this long: sold at once, at the low price");
        again.setPreferredSize(new Dimension(Scaling.unpx(again.getPreferredSize().width) + 6, 32));
        again.setToolTipText("Scan and replay again. Price history younger than 30 minutes is reused.");
        controls.add(again);
        add(controls, BorderLayout.SOUTH);

        AnalyticsSettings saved = app.testing ? AnalyticsSettings.USUAL : AnalyticsSettings.load(AppFiles.config());
        count.setSelectedItem(saved.count());
        hold.setSelectedIndex(saved.hold() == 12 ? 0 : saved.hold() == 48 ? 2 : 1);
        for (JComboBox<?> box : List.of(count, hold)) {
            box.addActionListener(e -> choicesChanged());
        }
        again.addActionListener(e -> start());

        table.keepWidths(app.sizes, "analytics");
        table.getSelectionModel().addListSelectionListener(e -> {
            if (!e.getValueIsAdjusting() && !table.isUpdating()) {
                selected();
            }
        });
        table.onOpen(r -> app.openSite(r.name()));
        table.onMenu(this::menu);
        tips();

        prices.onChange(arrived -> {  // prices that only got newer start nothing
            PriceFeed.Market market = prices.market();
            if (world != null && world != app.settings().world()) {
                stop();
                world = null;
                rows.clear();
                wanted = true;
                finishedAt = 0;
                fill();
            }
            if (market != null && wanted && isShowing()) {
                start();
            } else if (rows.isEmpty() && !running) {
                status();
            }
        });
        app.onListsChanged(() -> {
            Set<Integer> blocked = blocked();
            if (rows.keySet().removeIf(blocked::contains)) {
                fill();
            }
            selected();
        });
        addHierarchyListener(e -> {  // nothing is loaded until the tab is looked at
            if ((e.getChangeFlags() & HierarchyEvent.SHOWING_CHANGED) == 0) {
                return;
            }
            if (isShowing()) {
                away.stop();
                if (wanted) {
                    start();
                }
            } else if (running) {
                away.restart();
            }
        });
        fill();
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

    private int maxHold() { return new int[] {12, 24, 48}[hold.getSelectedIndex()]; }

    private void choicesChanged() {
        if (!app.testing) {
            AnalyticsSettings settings = new AnalyticsSettings((Integer) count.getSelectedItem(), maxHold());
            app.background(() -> {
                AnalyticsSettings.save(AppFiles.config(), settings);
                return true;
            }, ok -> {}, e -> app.messages.error("Could not save the choices: " + App.reason(e)));
        }
        start();
    }

    private Set<Integer> blocked() {
        return app.settings().blocked().stream().map(Item::id).collect(Collectors.toSet());
    }

    // ---- loading ----

    private void stop() {
        if (running) {
            run++;
            running = false;
            wanted = true;  // goes on when the tab is looked at again; what was loaded is kept
            status();
        }
    }

    private void start() {
        PriceFeed.Market market = prices.market();
        if (market == null) {
            wanted = true;
            status();
            return;
        }
        int mine = ++run;
        wanted = false;
        running = true;
        world = market.world();
        total = done = failed = 0;
        rows.clear();
        fill();
        Filters filters = app.settings().filters();
        boolean preset = !Presets.CUSTOM.equals(app.settings().activePreset());
        Set<Integer> blocked = blocked();
        int most = (Integer) count.getSelectedItem(), longest = maxHold();
        app.background(() -> FlipScanner.scan(market, filters, preset, blocked, System.currentTimeMillis() / 1000).flips()
                .stream().sorted(Comparator.comparingLong(Flip::estProfit).reversed()).limit(most).toList(), best -> {
            if (mine != run) {
                return;
            }
            total = best.size();
            if (total == 0) {
                finish();
            }
            status();
            for (Flip f : best) {
                loaders.execute(() -> check(mine, market.world(), f, filters.bank(), longest));
            }
        }, error -> {
            if (mine == run) {
                running = false;
                summary.setText("The check could not start: " + App.reason(error));
            }
        });
    }

    /** One item, on a loader thread. */
    private void check(int mine, World game, Flip flip, long bank, int longest) {
        if (mine != run) {
            return;
        }
        Report report = null;
        try {
            String key = game + "/" + flip.id();
            long now = System.nanoTime() / 1_000_000_000L;
            Series series = kept.get(key);
            if (series == null || now - series.at >= KEEP_SECONDS) {
                series = new Series(now, prices.feed().series(game, flip.id(), "1h"));
                kept.put(key, series);
                Thread.sleep(PAUSE_MS);  // politely
            }
            report = HistoryCheck.run(series.points, flip.name(), flip.limit(), bank, longest);
        } catch (Exception e) {
            // counted as not loaded
        }
        Report found = report;
        SwingUtilities.invokeLater(() -> {
            if (mine != run) {
                return;
            }
            done++;
            if (found == null) {
                failed++;
            } else {
                rows.put(flip.id(), new Row(flip.id(), flip.name(), found));
            }
            if (done == total) {
                finish();
                fill();
            } else {
                refill.start();
            }
            status();
        });
    }

    private void finish() {
        running = false;
        finishedAt = System.currentTimeMillis() / 1000;
        long now = System.nanoTime() / 1_000_000_000L;
        kept.values().removeIf(s -> now - s.at >= KEEP_SECONDS);
    }

    // ---- showing ----

    /** "Held up" first, then by the average result of a flip. */
    private void fill() {
        refill.stop();
        List<Row> sorted = new ArrayList<>(rows.values());
        sorted.sort(Comparator.<Row>comparingInt(r -> rank(r.report.verdict())).thenComparingDouble(r -> low(r.report.average()))
                .reversed().thenComparing(Row::name));
        table.setEmptyText(prices.market() == null ? prices.error().isEmpty() ? "Loading prices..." : "Prices unavailable"
                : running || wanted ? "Loading the price history..." : failed > 0 ? "The price history could not be loaded"
                : "No items pass the filters of the Flipping tab");
        table.setRows(sorted, false);
        if (table.selected() == null && !sorted.isEmpty() && !running) {
            table.setRowSelectionInterval(0, 0);
        }
        selected();
    }

    private void status() {
        String text;
        if (prices.market() == null) {
            text = prices.error().isEmpty() ? "Loading prices..." : "Prices unavailable: " + prices.error();
        } else if (running) {
            text = total == 0 ? "Choosing items..." : done + " of " + total + " checked";
        } else if (wanted && done < total) {
            text = "Stopped at " + done + " of " + total + " while the tab was hidden";
        } else if (finishedAt == 0) {
            text = "Not checked yet";
        } else {
            long held = rows.values().stream().filter(r -> r.report.verdict() == Verdict.HELD_UP).count();
            text = rows.size() + " items checked at " + Fmt.clock(finishedAt) + "  |  " + held + " held up";
        }
        if (failed > 0) {
            text += "  |  " + failed + " could not be loaded";
        }
        summary.setText(text);
        summary.setToolTipText(text);
    }

    private void selected() {
        details.show(table.selected());
    }

    private JPopupMenu menu(Row r) {
        JPopupMenu menu = new JPopupMenu();
        Item item = new Item(r.id(), r.name());
        App.menuItem(menu, "Open chart", () -> app.openChart(r.id(), r.name()));
        App.menuItem(menu, "Open on website", () -> app.openSite(r.name()));
        App.menuItem(menu, "Open in plugin", () -> app.openInPlugin(r.id(), r.name()));
        App.menuItem(menu, "Copy name", () -> app.copy(r.name()));
        boolean watched = app.watched(r.id());
        App.menuItem(menu, watched ? "Remove from watchlist" : "Add to watchlist", () -> app.watch(r.id(), !watched));
        App.menuItem(menu, "Set alert...", () -> AlertDialog.add(app, prices, item));
        menu.addSeparator();
        App.menuItem(menu, "Block", () -> app.block(item));
        return menu;
    }

    private static int rank(Verdict v) {
        return switch (v) {
            case HELD_UP -> 3;
            case MIXED -> 2;
            case LOST -> 1;
            case TOO_FEW -> 0;
        };
    }

    private static String word(Verdict v) {
        return switch (v) {
            case HELD_UP -> "Held up";
            case MIXED -> "Mixed";
            case LOST -> "Lost money";
            case TOO_FEW -> "Too few flips";
        };
    }

    private static String rule(Report r) {
        return switch (r.verdict()) {
            case HELD_UP -> "A flip made money on average, over all flips and over the newest part. Almost as many items pass this with their prices shuffled at random, so it can be luck.";
            case MIXED -> "A flip made money on average over the whole period, but not over the newest part.";
            case LOST -> "On average a flip made no money.";
            case TOO_FEW -> "Fewer than " + r.needed() + " finished flips: too few to judge.";
        };
    }

    private static double low(double v) { return Double.isNaN(v) ? Double.NEGATIVE_INFINITY : v; }

    private static String share(double v) { return Double.isNaN(v) ? "-" : String.format(Locale.US, "%.0f%%", 100 * v); }

    private static String percent(double v) { return Double.isNaN(v) ? "-" : String.format(Locale.US, "%.1f%%", v); }

    private static String signedPercent(double v) { return Double.isNaN(v) ? "-" : String.format(Locale.US, "%+.1f%%", v); }

    private static String gp(double v) { return Double.isNaN(v) ? "-" : (Math.round(v) > 0 ? "+" : "") + Fmt.gp(Math.round(v)); }

    private static String shortGp(double v) { return Double.isNaN(v) ? "-" : (Math.round(v) > 0 ? "+" : "") + Fmt.brief(Math.round(v), 3); }

    private static String hours(double v) { return Double.isNaN(v) ? "-" : String.format(Locale.US, "%.0f h", v); }

    private static String when(long seconds) { return WHEN.format(Instant.ofEpochSecond(seconds).atZone(ZoneId.systemDefault())); }

    private static String period(Report r) {
        long days = Math.round(r.spanHours() / 24.0);
        return days >= 13 && days <= 16 ? "two weeks" : days == 7 ? "week" : days + " days";
    }

    private static DataTable.Column<Row> number(String title, int width, ToDoubleFunction<Report> value, Function<Report, String> text) {
        return DataTable.Column.<Row>of(title, width, DataTable.Kind.NUMBER, r -> low(value.applyAsDouble(r.report)), r -> text.apply(r.report));
    }

    private static List<DataTable.Column<Row>> columns() {
        return List.of(
                DataTable.Column.<Row>of("Item", 170, DataTable.Kind.TEXT, Row::name, Row::name).icon(Row::id),
                DataTable.Column.<Row>of("Verdict", 90, DataTable.Kind.TREND, r -> rank(r.report.verdict()), r -> word(r.report.verdict()))
                        .brief("Verdict", r -> switch (r.report.verdict()) {
                            case HELD_UP -> "Held";
                            case MIXED -> "Mixed";
                            case LOST -> "Lost";
                            case TOO_FEW -> "Few";
                        }),
                number("Margin positive", 75, Report::marginShare, r -> share(r.marginShare())).brief("Margin +"),
                number("Usual margin", 80, Report::margin, r -> gp(r.margin())).brief("Margin", r -> shortGp(r.report.margin())),
                number("Flips", 45, Report::flips, r -> "" + r.flips()),
                number("Won", 50, Report::won, r -> share(r.won())),
                number("Average per flip", 90, Report::average, r -> gp(r.average())).brief("Average", r -> shortGp(r.report.average())),
                number("Newest part", 85, Report::newest, r -> gp(r.newest())).brief("Newest", r -> shortGp(r.report.newest())),
                number("Bought", 60, Report::boughtShare, r -> share(r.boughtShare())),
                number("Hours per flip", 60, Report::hoursPerFlip, r -> hours(r.hoursPerFlip())).brief("Hours"),
                number("Swing", 55, Report::swing, r -> percent(r.swing())),
                number("Trend", 60, Report::trend, r -> signedPercent(r.trend())));
    }

    /** The meaning of a column with the numbers of the row. */
    private void tips() {
        table.tip("Verdict", r -> word(r.report.verdict()) + ". " + rule(r.report));
        table.tip("Margin positive", r -> "Share of the hours with trades on both sides where high minus low was above 0 after tax ("
                + r.report.hoursBoth() + " hours). This is not a win rate.");
        table.tip("Usual margin", r -> "Median margin of one item after tax: " + gp(r.report.margin()) + " gp, "
                + percent(r.report.marginPercent()) + " of the buy price");
        table.tip("Flips", r -> "Finished flips in the replay" + (r.report.open() == null ? "" : ", plus one still held"));
        table.tip("Won", r -> "Share of the finished flips that made money. Many small gains can hide a few large losses.");
        table.tip("Average per flip", r -> "Average result of a finished flip after tax: " + gp(r.report.average()) + " gp; "
                + "all results together are " + signedPercent(r.report.percent()) + " of all they cost");
        table.tip("Newest part", r -> "The same average for the newest 30% of the finished flips: " + gp(r.report.newest()) + " gp");
        table.tip("Bought", r -> "Share of the wanted units that was bought within " + HistoryCheck.BUY_WINDOW + " hours: "
                + Fmt.gp(r.report.bought()) + " of " + Fmt.gp(r.report.wanted()) + ". " + r.report.filled() + " of "
                + r.report.placed() + " buy offers got at least one.");
        table.tip("Hours per flip", r -> "Median time from placing the buy to the last unit sold");
        table.tip("Swing", r -> "The usual (median) change of the middle price from one hour to the next");
        table.tip("Trend", r -> "Middle price of the last quarter of the period against the first quarter");
    }

    // ---- the selected item ----

    private final class Details extends JPanel implements Scrollable {
        private final JLabel name = new JLabel("No item selected");
        private final JLabel verdict = new JLabel(" ") {
            @Override public Color getForeground() {  // follows a change of theme
                Verdict v = row == null ? Verdict.TOO_FEW : row.report.verdict();
                return v == Verdict.HELD_UP ? Theme.good() : v == Verdict.LOST ? Theme.bad() : Theme.ink();
            }
        };
        private final JTextArea why = text(false), note = text(true);
        private final String[] titles = {"Margin positive", "Usual margin", "Units per hour", "Finished flips", "Won", "Average per flip",
                "Newest part", "Total", "Worst flip", "Largest drop", "Sold at target", "Bought"};
        private final JLabel[] facts = new JLabel[titles.length];
        private final RunningTotal chart = new RunningTotal();
        private final DataTable<Trade> list = new DataTable<>(tradeColumns(), Trade::placedAt);
        private final JButton site = new JButton("Open on website"), plugin = new JButton("Open in plugin"), watch = new JButton("Watch");
        private Row row;

        Details() {
            super(new BorderLayout());
            setBorder(BorderFactory.createEmptyBorder(4, 0, 0, 0));
            name.putClientProperty(FlatClientProperties.STYLE, "font: bold +6");
            name.putClientProperty("html.disable", true);
            name.setMinimumSize(new Dimension(50, 32));
            name.setIconTextGap(8);
            verdict.putClientProperty(FlatClientProperties.STYLE, "font: bold +3");
            JPanel tiles = new JPanel(new GridLayout(0, 3, 6, 6));
            for (int i = 0; i < facts.length; i++) {
                facts[i] = new JLabel("-");
                facts[i].putClientProperty(FlatClientProperties.STYLE, "font: bold +1");
                JPanel tile = new Tile();
                JLabel title = new JLabel(titles[i]) {
                    @Override public Color getForeground() { return Theme.muted(); }
                };
                tile.add(title, BorderLayout.NORTH);
                tile.add(facts[i]);
                tiles.add(tile);
            }
            JPanel buttons = new JPanel(new GridLayout(1, 3, 6, 0));
            for (JButton b : new JButton[] {site, plugin, watch}) {
                b.setMargin(new Insets(2, 4, 2, 4));
                buttons.add(b);
            }
            site.addActionListener(e -> app.openSite(row.name()));
            plugin.addActionListener(e -> app.openInPlugin(row.id(), row.name()));
            watch.addActionListener(e -> app.watch(row.id(), !app.watched(row.id())));
            list.setFocusable(false);
            list.setRowSelectionAllowed(false);

            JPanel column = new JPanel();
            column.setLayout(new BoxLayout(column, BoxLayout.Y_AXIS));
            for (JComponent part : new JComponent[] {name, verdict, why, tiles, buttons, note}) {
                part.setAlignmentX(LEFT_ALIGNMENT);
                column.add(part);
                column.add(Box.createVerticalStrut(8));
            }
            add(column, BorderLayout.NORTH);
            show((Row) null);
        }

        /** The running total and the last flips of the selected item, side by side. */
        JComponent replay() {
            JScrollPane trades = new JScrollPane(list);
            trades.setHorizontalScrollBarPolicy(ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER);
            return new FixedSplit(true, 0.5, 200, 200, 12, titled("Running total of the replayed flips", chart), titled("Last replayed flips", trades));
        }

        private JPanel titled(String title, JComponent content) {
            JPanel box = new JPanel(new BorderLayout(0, 4));
            box.add(heading(title), BorderLayout.NORTH);
            box.add(content);
            return box;
        }

        private JLabel heading(String text) {
            return new JLabel(text) {
                @Override public Color getForeground() { return Theme.muted(); }
            };
        }

        void show(Row r) {
            row = r;
            for (JButton b : new JButton[] {site, plugin, watch}) {
                b.setEnabled(r != null);
            }
            String[] texts = new String[titles.length];
            java.util.Arrays.fill(texts, "-");
            List<Trade> last = new ArrayList<>();
            if (r == null) {
                name.setText("No item selected");
                name.setToolTipText(null);
                name.setIcon(null);
                verdict.setText(" ");
                why.setText("");
                chart.show(List.of(), 0, 0);
                note.setText("");
            } else {
                Report p = r.report;
                name.setText(r.name());
                name.setToolTipText(r.name());
                name.setIcon(ItemIcons.icon(r.id(), 32));
                verdict.setText(word(p.verdict()));
                why.setText(rule(p));
                watch.setText(app.watched(r.id()) ? "Unwatch" : "Watch");
                texts = new String[] {share(p.marginShare()), shortGp(p.margin()) + " (" + percent(p.marginPercent()) + ")",
                        Double.isNaN(p.unitsPerHour()) ? "-" : Fmt.gp(Math.round(p.unitsPerHour())), "" + p.flips(), share(p.won()),
                        shortGp(p.average()) + (p.flips() == 0 ? "" : " (" + signedPercent(p.percent()) + ")"), shortGp(p.newest()), p.flips() == 0 ? "-" : shortGp(p.total()),
                        p.flips() == 0 ? "-" : shortGp(p.worst()), p.flips() == 0 ? "-" : Fmt.brief(p.drop(), 3),
                        p.targets() + " of " + p.flips(), share(p.boughtShare())};
                if (p.open() != null) {
                    last.add(p.open());
                }
                for (int i = p.flips() - 1; i >= 0 && last.size() < LIST_ROWS; i--) {
                    last.add(p.trades().get(i));
                }
                long from = p.trades().isEmpty() ? 0 : p.trades().get(0).placedAt();
                chart.show(p.trades(), from, p.trades().isEmpty() ? 0 : p.trades().get(p.flips() - 1).soldAt());
                note.setText("Replayed from hourly average prices of the last " + period(p) + ", not a promise. Each hour only part "
                        + "of the units traded at our price counts as ours, an assumption about other traders, so quiet items fill partly and slowly.");
            }
            for (int i = 0; i < facts.length; i++) {
                facts[i].setText(texts[i]);
                facts[i].setToolTipText(tileTip(i, texts[i]));
            }
            list.setEmptyText(r == null ? "" : "No flips");
            list.setRows(last, false);
            revalidate();
            repaint();
        }

        private String tileTip(int i, String value) {
            if (row == null) {
                return null;
            }
            Report p = row.report;
            return switch (i) {
                case 2 -> "Median units traded in an hour, on the quieter side";
                case 7 -> "All finished flips together: " + gp(p.total()) + " gp";
                case 8 -> "The finished flip with the lowest result: " + gp(p.worst()) + " gp";
                case 9 -> "The largest fall of the running total from an earlier high: " + Fmt.gp(p.drop()) + " gp";
                case 5 -> "Gp per finished flip, and all results together divided by all they cost";
                case 10 -> "Flips with every unit sold at the price set when buying. " + p.partly() + " sold only partly at it, "
                        + p.timeouts() + " not at all; the rest of those was sold at once after " + maxHold() + " hours.";
                case 11 -> "Units bought of the units wanted: " + Fmt.gp(p.bought()) + " of " + Fmt.gp(p.wanted());
                default -> titles[i] + ": " + value;
            };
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
            // a new text must not scroll the panel down to itself
            ((javax.swing.text.DefaultCaret) area.getCaret()).setUpdatePolicy(javax.swing.text.DefaultCaret.NEVER_UPDATE);
            return area;
        }

        @Override public boolean getScrollableTracksViewportWidth() { return true; }
        @Override public boolean getScrollableTracksViewportHeight() { return false; }
        @Override public Dimension getPreferredScrollableViewportSize() { return getPreferredSize(); }
        @Override public int getScrollableUnitIncrement(java.awt.Rectangle r, int orientation, int direction) { return 16; }
        @Override public int getScrollableBlockIncrement(java.awt.Rectangle r, int orientation, int direction) { return r.height - 16; }
    }

    private static List<DataTable.Column<Trade>> tradeColumns() {
        return List.of(
                DataTable.Column.<Trade>of("Bought", 95, DataTable.Kind.CENTER, Trade::boughtAt, t -> when(t.boughtAt()))
                        .brief("Bought", t -> when(t.boughtAt()).replaceAll(" \\d\\d:\\d\\d$", "")),
                DataTable.Column.<Trade>of("Units", 60, DataTable.Kind.NUMBER, Trade::qty, t -> Fmt.gp(t.qty()) + " of " + Fmt.gp(t.wanted()))
                        .brief("Units", t -> Fmt.brief(t.qty(), 3)),
                DataTable.Column.<Trade>of("Buy", 65, DataTable.Kind.NUMBER, Trade::buy, t -> Fmt.gp(t.buy())),
                DataTable.Column.<Trade>of("Sold", 65, DataTable.Kind.NUMBER, Trade::sell, t -> Fmt.gp(t.sell())),
                DataTable.Column.<Trade>of("Result", 70, DataTable.Kind.TREND, t -> t.profit() > 0 ? 3 : t.profit() < 0 ? 1 : 2,
                        t -> gp(t.profit())).brief("Result", t -> shortGp(t.profit())),
                DataTable.Column.<Trade>of("Ended", 70, DataTable.Kind.CENTER, t -> t.end().name(), t -> switch (t.end()) {
                    case TARGET -> "At target";
                    case PART -> "Partly at target";
                    case TIMEOUT -> "Timed out";
                    case OPEN -> "Still held";
                }).brief("Ended", t -> switch (t.end()) {
                    case TARGET -> "Target";
                    case PART -> "Part";
                    case TIMEOUT -> "Late";
                    case OPEN -> "Held";
                }));
    }

    /** The result of all finished flips added up over time, with a zero line. Point at it for one flip. */
    private static final class RunningTotal extends JComponent {
        private List<Trade> trades = List.of();
        private long from, to;
        private int under = -1;

        RunningTotal() {
            setPreferredSize(new Dimension(100, 150));
            MouseAdapter mouse = new MouseAdapter() {
                @Override public void mouseMoved(MouseEvent e) { point(e.getX()); }
                @Override public void mouseExited(MouseEvent e) { point(-1); }
            };
            addMouseListener(mouse);
            addMouseMotionListener(mouse);
        }

        void show(List<Trade> list, long start, long end) {
            trades = list;
            from = start;
            to = end;
            under = -1;
            repaint();
        }

        private int x(long time) { return Scaling.px(6) + (int) ((getWidth() - 2 * Scaling.px(6)) * (double) (time - from) / Math.max(1, to - from)); }

        private void point(int x) {
            int best = -1;
            for (int i = 0; x >= 0 && i < trades.size(); i++) {
                if (best < 0 || Math.abs(x(trades.get(i).soldAt()) - x) < Math.abs(x(trades.get(best).soldAt()) - x)) {
                    best = i;
                }
            }
            if (best != under) {
                under = best;
                repaint();
            }
        }

        @Override protected void paintComponent(Graphics graphics) {
            Graphics2D g = (Graphics2D) graphics.create();
            g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
            g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING, RenderingHints.VALUE_TEXT_ANTIALIAS_ON);
            g.setColor(Theme.chart());
            g.fillRoundRect(0, 0, getWidth(), getHeight(), 8, 8);
            g.setFont(UIManager.getFont("Label.font").deriveFont(UIManager.getFont("Label.font").getSize2D() - 1));
            FontMetrics fm = g.getFontMetrics();
            if (trades.isEmpty()) {
                g.setColor(Theme.chartText());
                String none = "No finished flips";
                g.drawString(none, (getWidth() - fm.stringWidth(none)) / 2, getHeight() / 2);
                g.dispose();
                return;
            }
            long[] totals = new long[trades.size()];
            long sum = 0, high = 0, lowest = 0;
            for (int i = 0; i < totals.length; i++) {
                sum += trades.get(i).profit();
                totals[i] = sum;
                high = Math.max(high, sum);
                lowest = Math.min(lowest, sum);
            }
            int edge = Scaling.px(8), side = Scaling.px(6), under_ = Scaling.px(5);
            int top = fm.getHeight() + edge, bottom = getHeight() - fm.getHeight() - side;
            double range = Math.max(1, high - lowest);
            long most = high, least = lowest;
            java.util.function.LongToIntFunction y = v -> (int) Math.round(bottom - (bottom - top) * (v - least) / range);
            g.setColor(Theme.axis());
            g.drawLine(side, y.applyAsInt(0), getWidth() - side, y.applyAsInt(0));
            Path2D line = new Path2D.Double();
            line.moveTo(x(from), y.applyAsInt(0));
            for (int i = 0; i < totals.length; i++) {
                line.lineTo(x(trades.get(i).soldAt()), y.applyAsInt(i == 0 ? 0 : totals[i - 1]));
                line.lineTo(x(trades.get(i).soldAt()), y.applyAsInt(totals[i]));
            }
            g.setColor(sum < 0 ? Theme.bad() : Theme.good());
            g.setStroke(new BasicStroke(1.8f, BasicStroke.CAP_ROUND, BasicStroke.JOIN_ROUND));
            g.draw(line);
            g.setStroke(new BasicStroke(1f));
            String readout;
            if (under >= 0) {
                Trade t = trades.get(under);
                int at = x(t.soldAt());
                g.setColor(Theme.chartText());
                g.drawLine(at, top, at, bottom);
                g.fillOval(at - 3, y.applyAsInt(totals[under]) - 3, 7, 7);
                readout = when(t.soldAt()) + ": flip " + gp(t.profit()) + ", total " + gp(totals[under]);
            } else {
                readout = "Now " + gp(sum) + " gp after " + totals.length + " flips";
            }
            g.setColor(Theme.ink());
            g.drawString(readout, edge, fm.getAscent() + Scaling.px(4));
            g.setColor(Theme.chartText());
            g.drawString(when(from), edge, getHeight() - under_);
            String end = when(to);
            g.drawString(end, getWidth() - edge - fm.stringWidth(end), getHeight() - under_);
            String range_ = "from " + shortGp(least) + " to " + shortGp(most);
            if (fm.stringWidth(range_) + fm.stringWidth(when(from)) * 2 + Scaling.px(40) < getWidth()) {
                g.drawString(range_, (getWidth() - fm.stringWidth(range_)) / 2, getHeight() - under_);
            }
            g.dispose();
        }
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
