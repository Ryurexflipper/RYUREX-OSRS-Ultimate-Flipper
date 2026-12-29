package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.AppFiles;
import bond.ryurexflipper.gui.core.ChartStyle;
import bond.ryurexflipper.gui.core.Conversions;
import bond.ryurexflipper.gui.core.Indicators.Kind;
import bond.ryurexflipper.gui.core.Model.Alert;
import bond.ryurexflipper.gui.core.Model.Flip;
import bond.ryurexflipper.gui.core.SiteTheme;
import com.formdev.flatlaf.FlatLaf;
import java.awt.Component;
import java.awt.Container;
import java.awt.Graphics2D;
import java.awt.event.InputEvent;
import java.awt.event.MouseEvent;
import java.awt.image.BufferedImage;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.BooleanSupplier;
import javax.imageio.ImageIO;
import javax.swing.JRootPane;
import javax.swing.SwingUtilities;
import javax.swing.Timer;

/**
 * "--shot-themes folder": every tab in every theme, off the screen, with the text that is cut off or hard to read.
 * "--shot folder": pictures of the window for testing, and the longest stall of the Swing thread during two refreshes.
 */
final class Shot extends Thread {
    private final App app;
    private final AppWindow window;
    private final Path folder;

    private final boolean themes;

    Shot(App app, AppWindow window, Path folder, boolean themes) {
        super("shot");
        this.app = app;
        this.window = window;
        this.folder = folder;
        this.themes = themes;
    }

    @Override public void run() {
        try {
            Files.createDirectories(folder);
            ui(() -> {
                app.update(d -> {
                    d.autoRefresh = false;
                    d.uiScale = 0;
                });
                if (themes) {  // nobody has to watch, or lose the focus
                    window.frame.setFocusableWindowState(false);
                }
                window.open();
                if (themes) {
                    window.frame.setLocation(-20_000, 0);
                }
            });
            if (!await(window.flipping::upToDate, 40_000)) {
                System.out.println("No prices within 40 s: " + window.prices.error());
            }
            ui(this::sampleData);
            ui(() -> {
                if (window.flipping.table.getRowCount() > 0) {
                    window.flipping.table.setRowSelectionInterval(0, 0);
                }
            });
            await(window.flipping.item::chartSettled, 20_000);
            if (themes) {
                everyTheme();
                System.exit(0);
            }
            theme(true);
            shoot(3, 1400, 860, "dark-slots-empty-1400.png");
            ui(() -> {
                window.slots.sample();
                window.tabs.setSelectedIndex(3);
            });
            await(window.slots::upToDate, 5_000);
            theme(true);
            String[] names = {"flipping", "watchlist", "conversions", "slots", "suggested", "scans", "analytics", "tracking", "settings"};
            for (int i = 0; i < names.length; i++) {
                shoot(i, 1400, 860, "dark-" + names[i] + "-1400.png");
            }
            shoot(0, 1000, 600, "dark-flipping-1000.png");
            shoot(1, 1000, 600, "dark-watchlist-1000.png");
            shoot(3, 1000, 600, "dark-slots-1000.png");
            largeViews(names, "dark");
            overflow();
            theme(false);
            largeViews(names, "light");
            shoot(0, 1000, 600, "light-flipping-1000.png");
            shoot(0, 1400, 860, "light-flipping-1400.png");
            shoot(3, 1400, 860, "light-slots-1400.png");
            theme(true);
            scanViews();
            ownLog();
            chartViews();
            savedHistory();
            System.out.println("Windows encryption in this runtime: " + encryption());
            ui(() -> window.tabs.setSelectedIndex(0));
            System.out.println("Longest gap between Swing ticks during two refreshes: " + measure() + " ms");
            System.out.println("Rows: " + window.flipping.table.getRowCount() + ", pictures in " + folder.toAbsolutePath());
            System.exit(0);
        } catch (Exception e) {
            e.printStackTrace();
            System.exit(1);
        }
    }

    private void everyTheme() throws Exception {
        ui(window.slots::sample);
        await(window.slots::upToDate, 5_000);
        for (int i = 0; i < window.tabs.getTabCount(); i++) {  // each loads its figures when first shown
            int tab = i;
            ui(() -> window.tabs.setSelectedIndex(tab));
            pause(400);
        }
        ui(() -> window.tabs.setSelectedComponent(window.scans));
        await(window.scans::settled, 20_000);
        pause(2_000);
        List<String> all = new ArrayList<>(List.of("light", "dark"));
        all.addAll(SiteTheme.labels().keySet());
        all.remove("custom");  // the colours of Night until an account brings its own
        int[] problems = new int[1];
        for (String theme : all) {
            ui(() -> {
                Theme.apply(theme, null);
                Scaling.keepingPlaces(FlatLaf::updateUI);
            });
            List<BufferedImage> pictures = new ArrayList<>();
            for (int i = 0; i < window.tabs.getTabCount(); i++) {
                int tab = i;
                Component shown = window.tabs.getComponentAt(i);
                int views = shown == window.scans ? 3 : shown == window.tracking ? 2 : 1;
                for (int v = 0; v < views; v++) {
                    int view = v;
                    ui(() -> {
                        window.tabs.setSelectedIndex(tab);
                        if (shown == window.scans) {
                            window.scans.view(view);
                        } else if (shown == window.tracking) {
                            window.tracking.view(view == 1);
                        }
                    });
                    pause(120);
                    await(window.scans::settled, 10_000);
                    await(window.tracking::settled, 5_000);
                    ui(() -> {
                        pictures.add(paint(window.frame.getRootPane(), 1400, 860));
                        for (String flaw : DialogShots.flaws(window.frame.getContentPane())) {
                            problems[0]++;
                            System.out.println(theme + ", " + window.tabs.getTitleAt(tab) + " " + (view + 1) + ": " + flaw);
                        }
                    });
                }
            }
            ImageIO.write(DialogShots.together(pictures, 3 * pictures.get(0).getWidth() + 64), "png", folder.resolve("tabs-" + theme + ".png").toFile());
        }
        System.out.println("Problems: " + problems[0]);
    }

    /** Every tab in a large window, where text and controls are larger. */
    private void largeViews(String[] names, String theme) throws Exception {
        for (int i = 0; i < names.length; i++) {
            shoot(i, 2240, 1300, theme + "-" + names[i] + "-2240.png");
        }
    }

    /** How much of the column beside the table does not fit, for every conversion on screen and for Analytics. */
    private void overflow() throws Exception {
        for (int[] size : new int[][] {{1400, 860}, {2560, 1400}}) {
            String at = size[0] + "x" + size[1];
            ConversionsTab conversions = (ConversionsTab) window.tabs.getComponentAt(2);
            for (Conversions.Kind kind : Conversions.Kind.values()) {
                ui(() -> conversions.choose(kind));
                shoot(2, size[0], size[1], "dark-conversions-" + kind.name().toLowerCase(java.util.Locale.ROOT) + "-" + size[0] + ".png");
                ui(() -> System.out.println("Too long at " + at + ", " + kind + ": " + tooLong(conversions) + " px"));
            }
            ui(() -> conversions.choose(Conversions.Kind.POTIONS));
            shoot(6, size[0], size[1], "dark-analytics-" + size[0] + ".png");
            ui(() -> System.out.println("Too long at " + at + ", Analytics: " + tooLong(window.tabs.getComponentAt(6)) + " px"));
        }
    }

    /** Of the column with facts: a scrolled view that is not a table. */
    private static int tooLong(Component c) {
        int most = 0;
        if (c instanceof javax.swing.JViewport port && port.getView() instanceof javax.swing.JPanel view) {
            most = Math.max(0, view.getPreferredSize().height - port.getHeight());
        } else if (c instanceof Container container) {
            for (Component child : container.getComponents()) {
                most = Math.max(most, tooLong(child));
            }
        }
        return most;
    }

    /** The three views of the Scans tab, dark and light. */
    private void scanViews() throws Exception {
        String[] names = {"dips", "dumps", "snipes"};
        for (boolean dark : new boolean[] {true, false}) {
            theme(dark);
            for (int i = 0; i < names.length; i++) {
                int view = i;
                ui(() -> {
                    window.tabs.setSelectedComponent(window.scans);
                    window.scans.view(view);
                });
                await(window.scans::settled, 20_000);
                pause(1500);  // the chart of the first row
                int tab = window.tabs.indexOfComponent(window.scans);
                String start = (dark ? "dark" : "light") + "-scans-" + names[i];
                shoot(tab, 1400, 860, start + "-1400.png");
                shoot(tab, 1000, 600, start + "-1000.png");
                shoot(tab, 2240, 1300, start + "-2240.png");
            }
        }
        theme(true);
    }

    /** The Tracking tab with the made-up own log, dark and light. */
    private void ownLog() throws Exception {
        int tab = window.tabs.indexOfComponent(window.tracking);
        for (boolean dark : new boolean[] {true, false}) {
            theme(dark);
            ui(() -> {
                window.tabs.setSelectedIndex(tab);
                window.tracking.view(true);
            });
            await(window.tracking::settled, 5_000);
            String start = (dark ? "dark" : "light") + "-tracking-log";
            shoot(tab, 1400, 860, start + "-1400.png");
            shoot(tab, 1000, 600, start + "-1000.png");
            shoot(tab, 2240, 1300, start + "-2240.png");
        }
        theme(true);
        ui(() -> window.tracking.view(false));
    }

    /** The Flipping tab wider, with some indicators on, and with the chart dragged over the table and to the side. */
    private void chartViews() throws Exception {
        ui(() -> window.tabs.setSelectedIndex(0));
        shoot(0, 1480, 860, "dark-flipping-1480.png");
        ChartStyle style = ChartStyle.shared();
        for (String time : List.of("1m", "15m", "30m", "All time", "1h")) {
            ui(() -> window.flipping.item.chooseRange(time));
            await(window.flipping.item::chartSettled, 20_000);
            shoot(0, 1480, 860, "dark-volume-" + time.replace(" ", "-") + "-1480.png");
        }
        ui(() -> style.show(Kind.VOLUME, false));
        shoot(0, 1480, 860, "dark-volume-off-1480.png");
        ui(() -> style.show(Kind.VOLUME, true));
        for (int[] size : new int[][] {{1000, 600}, {1400, 860}, {2560, 1400}}) {
            shoot(0, size[0], size[1], "dark-flipping-" + size[0] + ".png");
            Integer was = style.colour(ChartStyle.Part.SMA);
            javax.swing.JDialog[] colours = new javax.swing.JDialog[1];
            ui(() -> {
                style.colour(ChartStyle.Part.SMA, 0xffffff);
                colours[0] = ColourDialog.create(window.frame, new DrawingBoard(null));
            });
            pause(200);
            ui(() -> {
                JRootPane root = colours[0].getRootPane();
                picture(root, root.getWidth(), root.getHeight(), "dark-colours-" + size[0] + ".png");
                colours[0].dispose();
                style.colour(ChartStyle.Part.SMA, was);
            });
        }
        ui(() -> {
            style.show(Kind.SMA, true);
            style.show(Kind.BOLLINGER, true);
            style.show(Kind.RSI, true);
        });
        shoot(0, 1480, 860, "dark-indicators-1480.png");
        shoot(0, 1000, 600, "dark-indicators-1000.png");
        shoot(2, 1400, 860, "dark-conversions-indicators-1400.png");
        ui(() -> window.flipping.item.enlarge());
        await(window.flipping.item::chartSettled, 20_000);
        pause(500);
        ui(() -> {
            ChartWindow large = window.flipping.item.large();
            picture(large.frame.getRootPane(), 900, 600, "dark-window-900.png");
            large.frame.dispose();
        });
        ui(() -> drag(0));
        shoot(0, 1480, 860, "dark-covered-1480.png");
        shoot(0, 1000, 600, "dark-covered-1000.png");
        ui(() -> {
            drag(-1);
            drag(10_000);
        });
        shoot(0, 1000, 600, "dark-side-1000.png");
        shoot(0, 1480, 920, "dark-side-1480.png");
        shoot(0, 2240, 1516, "dark-side-2240.png");
        ui(() -> {
            drag(-1);
            style.resetIndicators();
        });
    }

    /** Drags the divider above the chart to this height; -1: double click, back to the usual share. */
    private void drag(int to) {
        Component split = SwingUtilities.getAncestorOfClass(FixedSplit.class, window.flipping.table).getParent();
        Component above = ((Container) split).getComponent(0);
        int gap = above.getY() + above.getHeight() + 5;
        for (int id : new int[] {MouseEvent.MOUSE_PRESSED, to < 0 ? 0 : MouseEvent.MOUSE_DRAGGED, MouseEvent.MOUSE_RELEASED}) {
            if (id != 0) {
                split.dispatchEvent(new MouseEvent(split, id, 0, InputEvent.BUTTON1_DOWN_MASK, 100,
                        id == MouseEvent.MOUSE_PRESSED || to < 0 ? gap : to, to < 0 ? 2 : 1, false, MouseEvent.BUTTON1));
            }
        }
    }

    /** Reads the archive, if there is one; it is never created or filled from here. */
    private void savedHistory() throws Exception {
        if (!Files.isRegularFile(AppFiles.root().resolve("data/history.sqlite"))) {
            System.out.println("No saved history to show");
            return;
        }
        ui(() -> window.flipping.item.chooseRange("All time"));
        boolean done = await(window.flipping.item::chartSettled, 60_000);
        shoot(0, 1400, 860, "dark-all-time-1400.png");
        ui(() -> {
            System.out.println("All time: " + (done ? window.flipping.item.chartNote() : "not loaded within 60 s"));
            window.flipping.item.chooseRange("1h");
        });
    }

    /** Encrypts and decrypts a few bytes in memory, which proves the native library loads in the packaged runtime. */
    private static String encryption() {
        try {
            Class<?> type = Class.forName("bond.ryurexflipper.gui.core.Dpapi");
            var constructor = type.getDeclaredConstructor();
            constructor.setAccessible(true);
            Object vault = constructor.newInstance();
            var protect = type.getDeclaredMethod("protect", byte[].class);
            var unprotect = type.getDeclaredMethod("unprotect", byte[].class);
            protect.setAccessible(true);
            unprotect.setAccessible(true);
            byte[] plain = {1, 2, 3};
            Object back = unprotect.invoke(vault, protect.invoke(vault, (Object) plain));
            return Arrays.equals(plain, (byte[]) back) ? "works" : "gave other bytes back";
        } catch (Exception e) {
            return "failed: " + (e.getCause() != null ? e.getCause() : e);
        }
    }

    /** Something to see on the Watchlist tab. Stays in memory. */
    private void sampleData() {
        List<Flip> rows = window.flipping.table.viewRows();
        if (!app.settings().favorites().isEmpty() || rows.size() < 3) {
            return;
        }
        app.update(d -> {
            rows.stream().limit(3).forEach(f -> d.favorites.add(f.id()));
            Flip a = rows.get(0), b = rows.get(1);
            d.alerts.add(new Alert(a.id(), a.name(), a.buy() * 2, null, false, 0, false));
            d.alerts.add(new Alert(b.id(), b.name(), null, b.sell() * 2, true, 0, false));
            d.alerts.add(new Alert(rows.get(2).id(), rows.get(2).name(), null, null, true, 0, false, Alert.USUAL_SPIKE));
        });
        app.listsChanged();
        window.prices.checkAlerts();
    }

    private long measure() throws Exception {
        long[] last = new long[1], worst = new long[1];
        Timer[] ticks = new Timer[1];
        ui(() -> {
            last[0] = System.nanoTime();
            ticks[0] = new Timer(10, e -> {
                long now = System.nanoTime();
                worst[0] = Math.max(worst[0], now - last[0]);
                last[0] = now;
            });
            ticks[0].start();
        });
        for (int i = 0; i < 2; i++) {
            ui(() -> window.prices.load(true));
            await(window.flipping::upToDate, 40_000);
            pause(400);
        }
        ui(() -> ticks[0].stop());
        return worst[0] / 1_000_000;
    }

    private void theme(boolean dark) throws Exception {
        ui(() -> {
            Theme.apply(dark ? "dark" : "light", null);
            Scaling.keepingPlaces(FlatLaf::updateUI);
        });
        pause(300);
    }

    /** Lays the window out at this size, whatever the screen allows, and paints it. */
    private void shoot(int tab, int width, int height, String name) throws Exception {
        ui(() -> window.tabs.setSelectedIndex(tab));
        pause(150);
        ui(() -> picture(window.frame.getRootPane(), width, height, name));
    }

    /** On the Swing thread. */
    private void picture(JRootPane root, int width, int height, String name) {
        try {
            ImageIO.write(paint(root, width, height), "png", folder.resolve(name).toFile());
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    private BufferedImage paint(JRootPane root, int width, int height) {
        if (SwingUtilities.getWindowAncestor(root) == window.frame) {
            window.rescale(width, height);
        }
        root.setSize(width, height);
        layout(root);
        layout(root);
        window.flipping.placeDivider(0);
        layout(root);
        layout(root);
        // at the scale of the screen: text is measured for it, and drawn at another scale it would look cut off
        double pixels = window.frame.getGraphicsConfiguration().getDefaultTransform().getScaleX();
        BufferedImage image = new BufferedImage((int) Math.ceil(width * pixels), (int) Math.ceil(height * pixels), BufferedImage.TYPE_INT_RGB);
        Graphics2D g = image.createGraphics();
        g.scale(pixels, pixels);
        root.printAll(g);
        g.dispose();
        return image;
    }

    private static void layout(Component component) {
        component.doLayout();
        if (component instanceof Container container) {
            for (Component child : container.getComponents()) {
                layout(child);
            }
        }
    }

    private static boolean await(BooleanSupplier ready, long millis) throws Exception {
        long end = System.currentTimeMillis() + millis;
        AtomicBoolean done = new AtomicBoolean();
        while (System.currentTimeMillis() < end) {
            SwingUtilities.invokeAndWait(() -> done.set(ready.getAsBoolean()));
            if (done.get()) {
                return true;
            }
            pause(50);
        }
        return false;
    }

    private static void ui(Runnable action) throws Exception {
        SwingUtilities.invokeAndWait(action);
    }

    private static void pause(long millis) throws InterruptedException {
        Thread.sleep(millis);
    }
}
