package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.Model.Point;
import bond.ryurexflipper.gui.core.Model.World;
import bond.ryurexflipper.gui.core.ScanAlerts;
import bond.ryurexflipper.gui.core.ScanSettings;
import bond.ryurexflipper.gui.core.Scans;
import bond.ryurexflipper.gui.core.Store;
import java.awt.Component;
import java.awt.Container;
import java.awt.Graphics2D;
import java.awt.image.BufferedImage;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Random;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.concurrent.CompletableFuture;
import java.util.function.BooleanSupplier;
import javax.imageio.ImageIO;
import javax.swing.JPanel;
import javax.swing.JTabbedPane;
import javax.swing.SwingUtilities;

/**
 * The Scans tab with made-up rows and a fake source: no prices are loaded and no chart is downloaded.
 * With a folder as argument it also draws pictures of the tab there.
 */
public final class ScansTabTests {
    private static int failures;

    private static final class Fake implements ScansTab.Source {
        Object prices;
        List<Scans.Dip> dips = sampleDips();
        List<Scans.Dump> dumps = sampleDumps();
        List<Scans.Snipe> snipes = sampleSnipes();
        List<Scans.Alert> fresh = List.of();
        /** When set, the next dips request waits for it. */
        CompletableFuture<List<Scans.Dip>> held;
        ScanSettings asked;
        Set<Integer> blocked;
        int dipsAsked, dumpsAsked, snipesAsked, alertsAsked, freshAsked;

        public Object prices() { return prices; }

        public Callable<List<Scans.Dip>> dips(ScanSettings s, Set<Integer> without) {
            dipsAsked++;
            asked = s;
            blocked = without;
            CompletableFuture<List<Scans.Dip>> wait = held;
            held = null;
            List<Scans.Dip> rows = dips;
            return wait != null ? wait::get : () -> rows;
        }

        public Callable<List<Scans.Dump>> dumps(ScanSettings s, Set<Integer> without) {
            dumpsAsked++;
            return () -> dumps;
        }

        public Callable<List<Scans.Snipe>> snipes(ScanSettings s, Set<Integer> without) {
            snipesAsked++;
            return () -> snipes;
        }

        public Callable<List<Scans.Alert>> alerts(ScanSettings s, Set<Integer> without) {
            alertsAsked++;
            return List::of;
        }

        @Override public List<Scans.Alert> fresh(ScanAlerts told, World world, List<Scans.Alert> now) {
            freshAsked++;
            return fresh;
        }
    }

    private static App app;
    private static Fake fake;
    private static ScansTab tab;
    private static final List<Integer> charted = new ArrayList<>();

    public static void main(String[] args) throws Exception {
        System.setProperty("java.awt.headless", "true");
        Path folder = Files.createTempDirectory("scans-tab");
        System.setProperty("ryurex.home", folder.toString());  // drawings of the test chart stay out of the app's folder
        Theme.apply("dark", null);
        lists(folder);
        limits(folder);
        alerts(folder);
        if (args.length > 0) {
            pictures(folder, Path.of(args[0]));
        }
        System.out.println(failures == 0 ? "ScansTabTests passed" : failures + " ScansTabTests failed");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void check(boolean ok, String what) {
        if (!ok) {
            failures++;
            System.out.println("FAIL " + what);
        }
    }

    private static void ui(Runnable action) throws Exception {
        SwingUtilities.invokeAndWait(action);
    }

    private static void await(BooleanSupplier ready, String what) throws Exception {
        boolean[] done = new boolean[1];
        for (int i = 0; i < 200 && !done[0]; i++) {
            Thread.sleep(10);
            ui(() -> done[0] = ready.getAsBoolean());
        }
        check(done[0], what);
    }

    /** Lets background work and its answer pass. */
    private static void settle() throws Exception {
        Thread.sleep(150);
        ui(() -> {});
    }

    private static void make(Path folder) {
        app = new App(new Store(folder), true);
        fake = new Fake();
        tab = new ScansTab(app, new Prices(app, null), new Notifier(app));
        tab.source = fake;
        charted.clear();
        tab.chart = (id, name, reload) -> charted.add(id);
    }

    private static void load() {
        fake.prices = new Object();
        tab.pricesChanged(true);
    }

    private static void lists(Path folder) throws Exception {
        ui(() -> make(folder));
        ui(ScansTabTests::load);
        check(fake.dipsAsked == 0, "nothing is worked out while the tab is not on screen");
        ui(() -> {
            tab.shown = () -> true;
            tab.view(ScansTab.DIPS);
        });
        await(() -> tab.settled(), "dips arrive");
        check(tab.dips.table.getRowCount() == 3, "only real dips: " + tab.dips.table.getRowCount());
        check(charted.equals(List.of(4151)), "the first row is charted: " + charted);
        check(fake.dumpsAsked == 0 && fake.snipesAsked == 0 && fake.alertsAsked == 0, "only the view on screen; alerts are off");
        ui(() -> tab.realOnly.doClick(0));
        await(() -> tab.dips.table.getRowCount() == 4, "all dips without the tick");
        ui(() -> tab.realOnly.doClick(0));
        await(() -> tab.dips.table.getRowCount() == 3, "and back");

        ui(() -> tab.dips.table.setRowSelectionInterval(1, 1));
        ui(ScansTabTests::load);
        await(() -> tab.settled(), "new prices");
        check(tab.dips.table.selected() != null && tab.dips.table.selected().id() == 563, "the selection is kept");

        // two requests: the late answer of the older one is dropped, and the old rows stay meanwhile
        CompletableFuture<List<Scans.Dip>> slow = new CompletableFuture<>();
        ui(() -> {
            fake.held = slow;
            tab.pricesChanged(true);
        });
        check(tab.dips.table.getRowCount() == 3 && !tab.settled(), "old rows stay while working");
        ui(() -> {
            fake.dips = sampleDips().subList(0, 2);
            tab.pricesChanged(true);
        });
        await(() -> tab.dips.table.getRowCount() == 2, "the newer answer");
        slow.complete(sampleDips());
        settle();
        check(tab.dips.table.getRowCount() == 2, "the older answer is dropped");

        ui(() -> tab.view(ScansTab.SNIPES));
        await(() -> tab.settled(), "snipes");
        check(fake.snipesAsked == 1 && tab.snipes.table.getRowCount() == 4, "snipes are read when looked at");
        check(tab.snipes.table.viewRows().get(0).id() == 11802, "the order of the source");
        check("unknown".equals(cell(tab.snipes.table, 0, 1)), "unknown last trade: " + cell(tab.snipes.table, 0, 1));
        check(charted.get(charted.size() - 1) == 11802, "the chart follows the view");
        check(!tab.dumpDrop.getParent().isVisible() && tab.snipeMin.getParent().isVisible() && !tab.dipAlerts.getParent().isVisible(),
                "only the limits of the view");
        ui(() -> tab.view(ScansTab.DUMPS));
        await(() -> tab.settled(), "dumps");
        check(tab.dumps.table.getRowCount() == 3 && tab.dumps.table.titles().containsAll(List.of("Drop %", "Sells now at")), "dumps");
        check(tab.dumpAlerts.getParent().isVisible() && !tab.realOnly.isVisible(), "ticks on the dumps view");

        ui(() -> app.block(new Item(4151, "Abyssal whip")));
        ui(() -> tab.view(ScansTab.DIPS));
        await(() -> tab.settled(), "after a block");
        check(fake.blocked.contains(4151), "blocked items are passed on");

        ui(() -> {
            app.update(d -> d.world = World.HC);
            fake.prices = null;
            tab.pricesChanged(false);
        });
        check(tab.dips.table.getRowCount() == 0 && tab.dumps.table.getRowCount() == 0 && tab.snipes.table.getRowCount() == 0,
                "the other game's rows go at once");
    }

    private static Object cell(DataTable<?> table, int row, int column) {
        var renderer = table.getCellRenderer(row, column);
        return ((javax.swing.JLabel) table.prepareRenderer(renderer, row, column)).getText();
    }

    private static void limits(Path folder) throws Exception {
        ui(() -> {
            make(folder);
            tab.shown = () -> true;
            load();
        });
        ui(() -> {
            tab.dipDrop.setText("3,5");
            tab.snipeMax.setText("5m");
            tab.minimum.setText("1.5m");
            tab.apply();
        });
        check(tab.settings.dipDrop() == 3.5 && tab.settings.snipeMaxPrice() == 5_000_000 && tab.settings.alertMinimum() == 1_500_000,
                "typed limits: " + tab.settings);
        check(fake.asked.equals(tab.settings), "the new limits are used");
        ui(() -> {
            tab.dipDrop.setText("abc");
            tab.snipeMax.setText("");
            tab.apply();
        });
        check(tab.settings.dipDrop() == 3.5 && tab.settings.snipeMaxPrice() == 0, "unreadable keeps the old; empty max is none");
        check("error".equals(tab.dipDrop.getClientProperty("JComponent.outline")), "outlined");
        ui(() -> tab.usual.doClick(0));
        check(tab.settings.dipDrop() == ScanSettings.USUAL.dipDrop() && tab.settings.alertMinimum() == 300_000
                && tab.dipDrop.getText().equals("2") && tab.dipDrop.getClientProperty("JComponent.outline") == null, "usual values");
    }

    private static void alerts(Path folder) throws Exception {
        ui(() -> make(folder));
        check(!tab.dipAlerts.isSelected() && !tab.dumpAlerts.isSelected(), "off by default");
        fake.fresh = List.of(new Scans.Alert(Scans.Kind.DUMP, 4151, "Abyssal whip", 1_400_000, 1_500_000, 4_200_000, 5, 6.25));
        ui(ScansTabTests::load);
        settle();
        check(fake.alertsAsked == 0 && notices() == 0, "nothing while unticked");
        ui(() -> tab.dumpAlerts.doClick(0));
        await(() -> fake.freshAsked == 1, "the first look");
        check(notices() == 0, "the first look tells nothing");
        ui(ScansTabTests::load);
        await(() -> notices() == 1, "a new dump is told, also when the tab was never opened");
        check(fake.dumpsAsked == 0 && fake.dipsAsked == 0, "no table work for a hidden tab");

        ui(() -> {
            app.update(d -> d.world = World.HC);
            fake.prices = null;
            tab.pricesChanged(false);
            fake.fresh = List.of(new Scans.Alert(Scans.Kind.DIP, 563, "Law rune", 140, 150, 400_000, 5, 3));
        });
        int before = notices();
        ui(ScansTabTests::load);
        await(() -> fake.freshAsked == 3, "a look at the other game");
        check(notices() == before, "the first look after a world switch tells nothing");
        ui(ScansTabTests::load);
        await(() -> notices() == before + 1, "the next one tells");
        check(ScansTab.notice(fake.fresh.get(0)).equals("Dip: Law rune. Buy at 140, sell target 150, profit 400,000 gp."),
                ScansTab.notice(fake.fresh.get(0)));
    }

    /** The number on the notices button. */
    private static int notices() {
        String text = app.messages.button.getText().replaceAll("\\D", "");
        return text.isEmpty() ? 0 : Integer.parseInt(text);
    }

    // ---- made-up rows ----

    private static final int[] IDS = {4151, 563, 2, 11802, 560, 565, 1515, 13190, 12934, 385};
    private static final String[] NAMES = {"Abyssal whip", "Law rune", "Cannonball", "Armadyl godsword", "Death rune",
        "Blood rune", "Yew logs", "Old school bond", "Zulrah's scales", "Shark"};
    private static final long[] PRICES = {1_500_000, 150, 190, 9_800_000, 180, 320, 210, 9_000_000, 140, 760};

    private static List<Scans.Dip> sampleDips() {
        long now = System.currentTimeMillis() / 1000;
        List<Scans.Dip> rows = new ArrayList<>();
        for (int i = 0; i < 4; i++) {
            long buy = PRICES[i], average = buy + buy / 25, profit = buy / 40, units = buy > 100_000 ? 8 : 11_000;
            rows.add(new Scans.Dip(IDS[i], NAMES[i], buy, average, average, profit, 2.5, 4 - i, units, profit * units, units,
                    units * 40, now - 60L * (i + 1), i < 3));
        }
        return rows;
    }

    private static List<Scans.Dump> sampleDumps() {
        long now = System.currentTimeMillis() / 1000;
        List<Scans.Dump> rows = new ArrayList<>();
        for (int i = 0; i < 3; i++) {
            long buy = PRICES[i], average = buy + buy / 12, profit = buy / 20, units = buy > 100_000 ? 8 : 11_000;
            rows.add(new Scans.Dump(IDS[i], NAMES[i], buy, buy - buy / 30, average, average, profit, 5.1, 7.7 - i, 3 - i, units,
                    profit * units, units, units * 40, 0.1, now - 90L * (i + 1)));
        }
        return rows;
    }

    private static List<Scans.Snipe> sampleSnipes() {
        List<Scans.Snipe> rows = new ArrayList<>();
        int[] of = {3, 7, 0, 9};
        double[] hours = {999, 31.5, 8.2, 3};
        for (int i = 0; i < of.length; i++) {
            long price = PRICES[of[i]];
            rows.add(new Scans.Snipe(IDS[of[i]], NAMES[of[i]], hours[i], price, price + price / 20, price - price / 20,
                    i * 4.5, 10.5, price / 15, 7.2, price / 15 * 8, i == 3 ? 0 : 8));
        }
        return rows;
    }

    // ---- pictures ----

    private static void pictures(Path folder, Path to) throws Exception {
        Files.createDirectories(to);
        List<Point> points = new ArrayList<>();
        Random random = new Random(5);
        long now = System.currentTimeMillis() / 1000, price = 1_500_000;
        for (int i = 300; i >= 0; i--) {
            price += random.nextInt(20_001) - 10_000;
            points.add(new Point(now - i * 300L, price + 12_000, price - 12_000, 20 + random.nextInt(60), 20 + random.nextInt(60)));
        }
        String[] views = {"dips", "dumps", "snipes"};
        for (String theme : new String[] {"dark", "light"}) {
            JPanel[] root = new JPanel[1];
            ui(() -> {
                Theme.apply(theme, null);
                com.formdev.flatlaf.FlatLaf.updateUI();
                make(folder);
                tab.shown = () -> true;
                tab.chart = (id, name, reload) -> {
                    tab.pane.chart().itemName(name);
                    tab.pane.chart().showPoints(points);
                };
                root[0] = new JPanel(new java.awt.BorderLayout());
                root[0].setBorder(javax.swing.BorderFactory.createEmptyBorder(8, 14, 10, 14));
                JTabbedPane tabs = new JTabbedPane();
                tabs.addTab("Scans (made-up data)", tab);
                root[0].add(tabs);
                load();
            });
            for (int i = 0; i < views.length; i++) {
                int view = i;
                ui(() -> tab.view(view));
                await(() -> tab.settled(), "rows for the picture");
                // the window minus its title bar and the status line
                shoot(root[0], 1000, 535, to.resolve(theme + "-" + views[i] + "-1000x600.png"));
                shoot(root[0], 1500, 835, to.resolve(theme + "-" + views[i] + "-1500x900.png"));
            }
        }
    }

    private static void shoot(JPanel root, int width, int height, Path file) throws Exception {
        for (int pass = 0; pass < 2; pass++) {  // wrapping and item pictures settle after the first painting
            IOException[] failed = new IOException[1];
            ui(() -> {
                root.setSize(width, height);
                for (int i = 0; i < 3; i++) {
                    layout(root);
                }
                BufferedImage image = new BufferedImage(width, height, BufferedImage.TYPE_INT_RGB);
                Graphics2D g = image.createGraphics();
                root.printAll(g);
                g.dispose();
                try {
                    ImageIO.write(image, "png", file.toFile());
                } catch (IOException e) {
                    failed[0] = e;
                }
            });
            if (failed[0] != null) {
                throw failed[0];
            }
            Thread.sleep(500);
        }
    }

    private static void layout(Component component) {
        // a table outside a window has no header yet
        if (component instanceof javax.swing.JScrollPane scroll && scroll.getViewport().getView() instanceof javax.swing.JTable table) {
            scroll.setColumnHeaderView(table.getTableHeader());
        }
        component.doLayout();
        if (component instanceof Container container) {
            for (Component child : container.getComponents()) {
                layout(child);
            }
        }
    }
}
