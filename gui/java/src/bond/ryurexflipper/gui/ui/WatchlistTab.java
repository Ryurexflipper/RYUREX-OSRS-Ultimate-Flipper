package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.FlipScanner;
import bond.ryurexflipper.gui.core.Model.Alert;
import bond.ryurexflipper.gui.core.Model.Favorite;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.PriceFeed;
import com.formdev.flatlaf.FlatClientProperties;
import java.awt.BorderLayout;
import java.util.List;
import java.util.function.Supplier;
import javax.swing.*;

/** Favorites with live prices, and the price and volume alerts. */
final class WatchlistTab extends JPanel {
    private final App app;
    private final Prices prices;
    private final DataTable<Favorite> favorites = new DataTable<>(favoriteColumns(), Favorite::id);
    private final DataTable<Alert> alerts;
    private final SuggestField add;

    WatchlistTab(App app, Prices prices) {
        super(new BorderLayout());
        this.app = app;
        this.prices = prices;
        alerts = new DataTable<>(alertColumns(prices::market),
                a -> List.of(a.key(), a.once()));
        setBorder(BorderFactory.createEmptyBorder(10, 0, 0, 0));
        add = new SuggestField(() -> prices.market() == null ? List.of() : prices.market().items(), this::watch);

        JButton addButton = new JButton("Add");
        JButton remove = new JButton("Remove");
        addButton.addActionListener(e -> watch(add.best()));
        add.addActionListener(e -> watch(add.best()));
        remove.addActionListener(e -> removeFavorite());
        remove.setEnabled(false);
        favorites.getSelectionModel().addListSelectionListener(e -> remove.setEnabled(favorites.selected() != null));
        favorites.onOpen(f -> app.openSite(f.name()));
        favorites.onMenu(this::favoriteMenu);
        favorites.bind("DELETE", this::removeFavorite);

        JButton addAlert = new JButton("Add alert...");
        JButton edit = new JButton("Edit...");
        JButton reset = new JButton("Reset");
        JButton drop = new JButton("Remove");
        addAlert.addActionListener(e -> AlertDialog.add(app, prices, null));
        edit.addActionListener(e -> editAlert());
        reset.addActionListener(e -> resetAlert());
        drop.addActionListener(e -> removeAlert());
        for (JButton b : new JButton[] {edit, reset, drop}) {
            b.setEnabled(false);
        }
        alerts.getSelectionModel().addListSelectionListener(e -> {
            for (JButton b : new JButton[] {edit, reset, drop}) {
                b.setEnabled(alerts.selected() != null);
            }
        });
        alerts.onOpen(a -> editAlert());
        alerts.bind("DELETE", this::removeAlert);
        alerts.onMenu(a -> {
            JPopupMenu menu = new JPopupMenu();
            App.menuItem(menu, "Open chart", () -> app.openChart(a.id(), a.name()));
            App.menuItem(menu, "Edit...", this::editAlert);
            App.menuItem(menu, "Reset", this::resetAlert);
            App.menuItem(menu, "Remove", this::removeAlert);
            menu.addSeparator();
            App.menuItem(menu, "Open on website", () -> app.openSite(a.name()));
            App.menuItem(menu, "Copy name", () -> app.copy(a.name()));
            return menu;
        });
        alerts.setEmptyText("No alerts yet");

        add(new FixedSplit(false, 0.6, 170, 150, 14,
                section("Favorites", favorites, add, addButton, remove),
                section("Alerts", alerts, addAlert, edit, reset, drop)).adjustable(app.sizes, "watchlist"));
        favorites.keepWidths(app.sizes, "favorites");
        alerts.keepWidths(app.sizes, "alerts");

        prices.onChange(this::refresh);
        app.onListsChanged(() -> refresh(false));
        refresh(false);
    }

    private void refresh(boolean fresh) {
        PriceFeed.Market market = prices.market();
        List<Integer> ids = app.settings().favorites();
        favorites.setEmptyText(ids.isEmpty() ? "Nothing watched yet. Type an item name above and press Enter."
                : market == null ? "Waiting for prices..." : "");
        favorites.setRows(market == null ? List.of() : FlipScanner.favorites(market, ids), fresh);
        alerts.setRows(app.settings().alerts(), false);
    }

    private void watch(Item item) {
        if (item != null) {
            app.watch(item.id(), true);
            add.setText("");
            favorites.select(item.id());
        }
    }

    private void removeFavorite() {
        Favorite f = favorites.selected();
        if (f != null) {
            app.watch(f.id(), false);
        }
    }

    private JPopupMenu favoriteMenu(Favorite f) {
        JPopupMenu menu = new JPopupMenu();
        App.menuItem(menu, "Open chart", () -> app.openChart(f.id(), f.name()));
        App.menuItem(menu, "Open on website", () -> app.openSite(f.name()));
        App.menuItem(menu, "Open in plugin", () -> app.openInPlugin(f.id(), f.name()));
        App.menuItem(menu, "Copy name", () -> app.copy(f.name()));
        App.menuItem(menu, "Set alert...", () -> AlertDialog.add(app, prices, new Item(f.id(), f.name())));
        menu.addSeparator();
        App.menuItem(menu, "Remove from watchlist", () -> app.watch(f.id(), false));
        return menu;
    }

    private void editAlert() {
        Alert a = alerts.selected();
        if (a != null) {
            AlertDialog.edit(app, prices, a);
        }
    }

    private void resetAlert() {
        Alert a = alerts.selected();
        if (a == null) {
            return;
        }
        app.update(d -> d.alerts.replaceAll(x -> AlertDialog.same(x, a)
                ? x.withHits(0, false) : x));
        app.listsChanged();
        prices.checkAlerts();
    }

    private void removeAlert() {
        Alert a = alerts.selected();
        if (a != null) {
            app.update(d -> d.alerts.removeIf(x -> AlertDialog.same(x, a)));
            app.listsChanged();
        }
    }

    private static JPanel section(String title, JTable table, JComponent... tools) {
        JPanel row = new JPanel(new WrapLayout(8, 4));
        row.setBorder(BorderFactory.createEmptyBorder(-4, -8, -4, 0));
        WrapLayout.follow(row);
        JLabel heading = new JLabel(title);
        heading.putClientProperty(FlatClientProperties.STYLE, "font: bold +4");
        heading.setBorder(BorderFactory.createEmptyBorder(0, 0, 0, 12));
        row.add(heading);
        for (JComponent tool : tools) {
            row.add(tool);
        }
        JPanel panel = new JPanel(new BorderLayout(0, 8));
        panel.add(row, BorderLayout.NORTH);
        JScrollPane scroll = new JScrollPane(table);
        scroll.setHorizontalScrollBarPolicy(ScrollPaneConstants.HORIZONTAL_SCROLLBAR_NEVER);
        panel.add(scroll);
        return panel;
    }

    private static List<DataTable.Column<Favorite>> favoriteColumns() {
        return List.of(
                DataTable.Column.<Favorite>of("Item", 240, DataTable.Kind.TEXT, Favorite::name, Favorite::name).icon(Favorite::id),
                DataTable.Column.<Favorite>of("Buy", 110, DataTable.Kind.NUMBER, Favorite::buy, f -> Fmt.price(f.buy())).flashing(),
                DataTable.Column.<Favorite>of("Sell", 110, DataTable.Kind.NUMBER, Favorite::sell, f -> Fmt.price(f.sell())).flashing(),
                DataTable.Column.<Favorite>of("Profit after tax", 120, DataTable.Kind.NUMBER, Favorite::profit,
                        f -> f.buy() == 0 || f.sell() == 0 ? "-" : Fmt.gp(f.profit())),
                DataTable.Column.<Favorite>of("ROI", 80, DataTable.Kind.NUMBER, Favorite::roi,
                        f -> f.buy() == 0 || f.sell() == 0 ? "-" : Fmt.roi(f.roi())),
                DataTable.Column.<Favorite>of("Volume 24h", 110, DataTable.Kind.NUMBER, Favorite::volume, f -> Fmt.gp(f.volume())),
                DataTable.Column.<Favorite>of("Last trade", 100, DataTable.Kind.NUMBER, Favorite::lastTrade, f -> Fmt.ago(f.lastTrade())),
                DataTable.Column.<Favorite>of("Trend", 80, DataTable.Kind.TREND, f -> Fmt.rank(f.trend()), f -> Fmt.trend(f.trend())));
    }

    private static String state(Alert a, PriceFeed.Market market) {
        if (a.once() && a.notified()) {
            return "Done";
        }
        if (market == null) {
            return "Waiting";
        }
        boolean spiked = FlipScanner.spiked(market, a);
        int met = FlipScanner.reached(market, a).size();
        return met == 0 ? "Waiting" : met == 1 && spiked ? "Volume spike" : "Price reached";
    }

    private static List<DataTable.Column<Alert>> alertColumns(Supplier<PriceFeed.Market> prices) {
        return List.of(
                DataTable.Column.<Alert>of("Item", 240, DataTable.Kind.TEXT, Alert::name, Alert::name).icon(Alert::id),
                DataTable.Column.<Alert>of("Buy at or below", 130, DataTable.Kind.NUMBER, Alert::buyBelow,
                        a -> a.buyBelow() == null ? "-" : Fmt.gp(a.buyBelow())),
                DataTable.Column.<Alert>of("Sell at or above", 130, DataTable.Kind.NUMBER, Alert::sellAbove,
                        a -> a.sellAbove() == null ? "-" : Fmt.gp(a.sellAbove())),
                DataTable.Column.<Alert>of("Volume at least", 120, DataTable.Kind.NUMBER, Alert::spike,
                        a -> a.spike() == null ? "-" : Fmt.times(a.spike()) + "x usual"),
                DataTable.Column.<Alert>of("Once", 70, DataTable.Kind.CENTER, a -> a.once() ? 1 : 0, a -> a.once() ? "Yes" : "No"),
                DataTable.Column.<Alert>of("Hits", 70, DataTable.Kind.NUMBER, Alert::hits, a -> Fmt.gp(a.hits())),
                DataTable.Column.<Alert>of("State", 110, DataTable.Kind.CENTER, a -> state(a, prices.get()), a -> state(a, prices.get())));
    }
}
