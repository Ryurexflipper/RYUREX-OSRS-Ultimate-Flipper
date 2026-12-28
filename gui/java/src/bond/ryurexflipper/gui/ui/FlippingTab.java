package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.FlipScanner;
import bond.ryurexflipper.gui.core.Model.Filters;
import bond.ryurexflipper.gui.core.Model.Flip;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.Model.ScanResult;
import bond.ryurexflipper.gui.core.PriceFeed;
import bond.ryurexflipper.gui.core.Presets;
import bond.ryurexflipper.gui.core.TakeTime;
import java.awt.BorderLayout;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.function.BiConsumer;
import java.util.stream.Collectors;
import javax.swing.*;

/** The table of flips with the selected item, search and presets above, the filters below. */
final class FlippingTab extends JPanel {
    private Map<Integer, TakeTime.Take> takes = Map.of();  // of the rows in the table
    final DataTable<Flip> table = new DataTable<>(columns(), Flip::id);
    final ItemPanel item;
    final FilterBar bar;
    private final App app;
    private final Prices prices;
    private final BiConsumer<String, Boolean> status;
    private final Timer filterDelay = new Timer(120, e -> scan(false));
    private PriceFeed.Market shown;
    private int scanNumber;
    private boolean unshownPrices;
    private String summary = "";

    FlippingTab(App app, Prices prices, BiConsumer<String, Boolean> status) {
        super(new BorderLayout(0, 10));
        this.app = app;
        this.prices = prices;
        this.status = status;
        item = new ItemPanel(app, prices);
        bar = new FilterBar(app, prices, this::filtersChanged);
        filterDelay.setRepeats(false);
        setBorder(BorderFactory.createEmptyBorder(10, 0, 0, 0));
        add(bar.top, BorderLayout.NORTH);
        add(bar, BorderLayout.SOUTH);

        JScrollPane scroll = new JScrollPane(table);
        scroll.setHorizontalScrollBarPolicy(ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER);
        JScrollPane side = new JScrollPane(item);
        side.setBorder(BorderFactory.createEmptyBorder());
        side.setHorizontalScrollBarPolicy(ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER);
        FixedSplit split = new FixedSplit(true, 2 / 3.0, 420, 360, 12, scroll, side);
        // the chart has the full width below the table and the facts; dragged down, it goes under the facts
        add(new FixedSplit(false, 0.42, 150, 220, 14, split, item.graph).coverable(80).sideable(item::holdChart)
                .adjustable(app.sizes, "flipping chart"));
        item.graph.tableButton(bar.refresh, width -> item.holdsChart() ? width : split.firstSize(width));
        table.keepWidths(app.sizes, "flipping");

        showColumns();
        table.getSelectionModel().addListSelectionListener(e -> {
            Flip f = table.selected();
            if (!e.getValueIsAdjusting() && !table.isUpdating() && f != null) {
                item.show(f, true);
            }
        });
        table.onOpen(f -> app.openSite(f.name()));
        table.onMenu(this::menu);
        table.tip("Takes", f -> take(f).detail());
        bar.allColumns.addActionListener(e -> {
            app.update(d -> d.allColumns = bar.allColumns.isSelected());
            showColumns();
        });
        bar.filters.addActionListener(e -> {
            FiltersDialog.Choice choice = FiltersDialog.show(this, app.settings().filters(), table.titles(),
                    table.visibleColumns().stream().map(DataTable.Column::title).toList());
            if (choice != null) {
                chooseColumns(choice.hidden());  // first: applying the filters shows the settings in the bar
                bar.apply(choice.filters());
            }
        });
        bar.export.addActionListener(e -> Csv.export(app, this, table));
        prices.onChange(this::pricesChanged);
        app.onListsChanged(() -> scan(false));
    }

    /** The split is fixed now; the saved number stays as it was. */
    int dividerLocation() { return app.settings().dividerLocation(); }

    /** Nothing to place: table and item panel always share the window in the same proportion. */
    void placeDivider(int saved) {}

    void focusSearch() {
        bar.search.requestFocusInWindow();
        bar.search.selectAll();
    }

    /** After an import: presets, filters and lists may all differ. */
    void reload() {
        bar.sync();
        showColumns();
        scan(false);
    }

    /** "All columns" shows everything; otherwise the own choice, and without one everything but the extras. */
    private void showColumns() {
        Set<String> own = app.sizes.hidden("flipping");
        table.hideColumns(app.settings().allColumns() ? Set.of() : own != null ? own : table.extraTitles());
    }

    /** What the dialog asks for; null leaves the columns as they are. Hiding nothing is "All columns". */
    void chooseColumns(Set<String> hidden) {
        if (hidden == null) {
            return;
        }
        boolean all = hidden.isEmpty();
        if (!all) {
            app.sizes.setHidden("flipping", hidden);
        }
        app.update(d -> d.allColumns = all);
        bar.allColumns.setSelected(all);
        showColumns();
    }

    /** True when the table shows the prices that were loaded last. */
    boolean upToDate() {
        return prices.market() != null && shown == prices.market() && !prices.loading();
    }

    private void filtersChanged() {
        filterDelay.restart();
    }

    private void pricesChanged(boolean fresh) {
        if (prices.market() == null) {
            scanNumber++;  // a scan still running belongs to the other game
            shown = null;
            summary = "";
            table.setRows(List.of(), false);
            table.setEmptyText(prices.error().isEmpty() ? "Loading prices..." : "Prices unavailable");
            item.clear();
            showStatus();
        } else if (fresh) {
            scan(true);
        } else {
            showStatus();  // the load failed: the old rows stay
        }
    }

    /** Filters the prices already in memory; no download. Only the newest request reaches the table. */
    private void scan(boolean newPrices) {
        PriceFeed.Market market = prices.market();
        if (market == null) {
            return;
        }
        int number = ++scanNumber;
        unshownPrices |= newPrices;  // stays set when a filter change overtakes this scan
        Filters filters = app.settings().filters();
        boolean preset = !Presets.CUSTOM.equals(app.settings().activePreset());
        Set<Integer> blocked = app.settings().blocked().stream().map(Item::id).collect(Collectors.toSet());
        String query = bar.search.getText().trim().toLowerCase(Locale.ROOT);
        app.background(() -> {
            ScanResult result = FlipScanner.scan(market, filters, preset, blocked, System.currentTimeMillis() / 1000);
            return new Scanned(result, result.flips().stream()
                    .collect(Collectors.toMap(Flip::id, f -> TakeTime.of(market, f.id(), f.qty(), f.limit()), (a, b) -> a)));
        }, (Scanned scanned) -> {
            if (number != scanNumber) {
                return;
            }
            ScanResult result = scanned.result;
            List<Flip> rows = result.flips().stream().filter(f -> f.name().toLowerCase(Locale.ROOT).contains(query)).toList();
            boolean first = table.getRowCount() == 0 && table.getSelectedRow() < 0;
            boolean fresh = unshownPrices;
            unshownPrices = false;
            shown = market;
            table.setEmptyText(query.isEmpty() ? "No flips match these filters" : "No flips match this search");
            takes = scanned.takes;
            table.setRows(rows, fresh);
            List<String> parts = new ArrayList<>();
            parts.add(String.format(Locale.US, "%,d flips", rows.size()));
            parts.add("prices from " + Fmt.clock(market.loadedAtSeconds()));
            if (result.relaxed()) {
                parts.add("preset loosened: no exact matches");
            }
            if (result.damagedRows() > 0) {
                parts.add(result.damagedRows() + " damaged rows skipped");
            }
            summary = String.join("  |  ", parts);
            showStatus();
            if (first && !rows.isEmpty()) {
                table.setRowSelectionInterval(0, 0);
            } else if (table.selected() != null) {
                item.show(table.selected(), fresh);  // filtered away: keep showing the last item
            }
        }, error -> {
            if (number == scanNumber) {
                status.accept("Scan failed: " + App.reason(error), true);
            }
        });
    }

    private void showStatus() {
        if (prices.error().isEmpty()) {
            status.accept(summary.isEmpty() ? "Loading prices..." : summary, false);
        } else {
            String failed = "Prices unavailable, list not updated: " + prices.error();
            status.accept(summary.isEmpty() ? failed : failed + "  |  " + summary, true);
        }
    }

    private JPopupMenu menu(Flip f) {
        JPopupMenu menu = new JPopupMenu();
        App.menuItem(menu, "Open chart", () -> app.openChart(f.id(), f.name()));
        Item chosen = new Item(f.id(), f.name());
        App.menuItem(menu, "Open on website", () -> app.openSite(f.name()));
        App.menuItem(menu, "Open in plugin", () -> app.openInPlugin(f.id(), f.name()));
        App.menuItem(menu, "Copy name", () -> app.copy(f.name()));
        boolean watched = app.watched(f.id());
        App.menuItem(menu, watched ? "Remove from watchlist" : "Add to watchlist", () -> app.watch(f.id(), !watched));
        App.menuItem(menu, "Set alert...", () -> AlertDialog.add(app, prices, chosen));
        menu.addSeparator();
        App.menuItem(menu, "Block", () -> app.block(chosen));
        return menu;
    }

    private record Scanned(ScanResult result, Map<Integer, TakeTime.Take> takes) {}

    private TakeTime.Take take(Flip f) {
        return takes.getOrDefault(f.id(), TakeTime.Take.UNKNOWN);
    }

    private List<DataTable.Column<Flip>> columns() {
        return List.of(
                DataTable.Column.<Flip>of("Item", 190, DataTable.Kind.TEXT, Flip::name, Flip::name).icon(Flip::id),
                DataTable.Column.<Flip>of("Quality", 70, DataTable.Kind.QUALITY, Flip::qualityScore, f -> f.grade() + "  " + f.qualityScore()),
                number("Buy", 90, Flip::buy).flashing().exactFirst(),
                number("Sell", 90, Flip::sell).flashing().exactFirst(),
                number("Profit each", 90, Flip::profitUnit),
                DataTable.Column.<Flip>of("ROI", 70, DataTable.Kind.NUMBER, Flip::roi, f -> Fmt.roi(f.roi())).brief("ROI", f -> Fmt.briefRoi(f.roi())),
                number("Quantity", 80, Flip::qty).brief("Qty"),
                DataTable.Column.<Flip>of("Takes", 95, DataTable.Kind.CENTER, f -> take(f).minutes(), f -> take(f).text())
                        .brief("Takes", f -> take(f).brief()),
                number("Est. profit", 100, Flip::estProfit),
                number("Buy limit", 80, Flip::limit),
                number("Profit at limit", 105, Flip::profitAtLimit).brief("Limit profit"),
                number("Buy volume 24h", 115, Flip::volumeBuy).brief("Buy 24h"),
                number("Sell volume 24h", 115, Flip::volumeSell).brief("Sell 24h"),
                DataTable.Column.<Flip>of("Trend", 80, DataTable.Kind.TREND, f -> Fmt.rank(f.trend()), f -> Fmt.trend(f.trend()))
                        .brief("Trend", f -> Fmt.trendMark(f.trend())),
                number("Sell after tax", 100, Flip::afterTax).optional(),
                number("GP for limit", 105, Flip::gpForLimit).optional());
    }

    private static DataTable.Column<Flip> number(String title, int width, java.util.function.ToLongFunction<Flip> value) {
        return DataTable.Column.<Flip>of(title, width, DataTable.Kind.NUMBER, value::applyAsLong, f -> Fmt.gp(value.applyAsLong(f)));
    }
}
