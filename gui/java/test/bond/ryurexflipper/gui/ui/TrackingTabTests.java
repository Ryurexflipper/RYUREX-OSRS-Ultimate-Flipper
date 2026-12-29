package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Model.World;
import bond.ryurexflipper.gui.core.Store;
import bond.ryurexflipper.gui.core.Tracking;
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
import java.util.concurrent.Callable;
import java.util.concurrent.CompletableFuture;
import java.util.function.BooleanSupplier;
import javax.imageio.ImageIO;
import javax.swing.JPanel;
import javax.swing.JTabbedPane;
import javax.swing.SwingUtilities;

/**
 * The states of the Tracking tab with made-up flips and a fake source: no server and no account.
 * With a folder as argument it also draws pictures of the tab there.
 */
public final class TrackingTabTests {
    private static int failures;

    private static final class Fake implements TrackingTab.Source {
        boolean ready = true, in = true;
        int session = 1;
        final List<CompletableFuture<Tracking.Result>> asked = new ArrayList<>();
        final List<World> worlds = new ArrayList<>();
        public boolean ready() { return ready; }
        public boolean loggedIn() { return in; }
        public int session() { return session; }
        public Callable<Tracking.Result> request(World world) {
            CompletableFuture<Tracking.Result> answer = new CompletableFuture<>();
            asked.add(answer);
            worlds.add(world);
            return () -> {
                try {
                    return answer.get();
                } catch (java.util.concurrent.ExecutionException e) {
                    throw (Exception) e.getCause();
                }
            };
        }
    }

    private static App app;
    private static Fake fake;
    private static TrackingTab tab;
    private static long nanos;

    public static void main(String[] args) throws Exception {
        System.setProperty("java.awt.headless", "true");
        Path folder = Files.createTempDirectory("tracking-tab");
        Theme.apply("dark", null);
        states(folder);
        if (args.length > 0) {
            pictures(folder, Path.of(args[0]));
        }
        System.out.println(failures == 0 ? "TrackingTabTests passed" : failures + " TrackingTabTests failed");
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

    private static void make(Path folder) {
        app = new App(new Store(folder), true);
        fake = new Fake();
        tab = new TrackingTab(app, new Prices(app, null), fake);
        tab.nanos = () -> nanos;
    }

    private static Tracking.Flip flip(long id, int item, String name, long buy, long sell, long qty, long unit, long time) {
        boolean open = sell == 0;
        return new Tracking.Flip(id, item, name, buy, sell, qty, unit, unit * qty, buy == 0 ? 0 : unit * 100.0 / buy, time, open);
    }

    private static Tracking.Result sample() {
        long now = System.currentTimeMillis() / 1000;
        return new Tracking.Result(List.of(flip(2, 4151, "Abyssal whip", 1_500_000, 1_600_000, 2, 68_000, now - 60),
                flip(3, 2, "Cannonball", 190, 0, 5000, 0, now - 120),
                flip(1, 563, "Law rune", 150, 140, 1000, -12, now - 3 * Tracking.DAY)), false);
    }

    private static void states(Path folder) throws Exception {
        ui(() -> make(folder));
        ui(() -> tab.refresh());
        check(fake.asked.isEmpty(), "nothing is read while the tab is not on screen");
        ui(() -> {
            tab.view(false);  // chosen by hand: it stays when the login goes
            fake.in = false;
            tab.shown = () -> true;
            tab.refresh();
        });
        check(fake.asked.isEmpty() && tab.heading.getText().equals("Not logged in") && tab.text.getText().contains("Settings"),
                "not logged in: " + tab.heading.getText());

        ui(() -> {
            fake.in = true;
            tab.refresh();
            tab.refresh();
        });
        check(fake.asked.size() == 1 && tab.heading.getText().startsWith("Loading"), "one read, loading");
        fake.asked.get(0).complete(sample());
        await(() -> tab.table.getRowCount() == 3, "rows arrive");
        check(tab.total.value.getText().equals("+124,000 gp"), "profit: " + tab.total.value.getText());
        check(tab.total.under().startsWith("3 flips (1 still open)"), "open flips are named: " + tab.total.under());
        check(tab.today.value.getText().equals("+136,000 gp") && tab.week.value.getText().equals("+124,000 gp"), "periods");
        check(tab.winRate.value.getText().equals("33%"), "win rate: " + tab.winRate.value.getText());
        ui(() -> tab.show.setSelectedIndex(1));
        check(tab.table.getRowCount() == 1 && tab.total.value.getText().equals("0 gp") && tab.week.value.getText().equals("+124,000 gp"),
                "open only; the periods count every flip");
        ui(() -> tab.show.setSelectedIndex(2));
        check(tab.table.getRowCount() == 2 && tab.winRate.value.getText().equals("50%"), "closed only");
        ui(() -> tab.show.setSelectedIndex(0));

        ui(() -> {
            nanos += 30_000_000_000L;
            tab.refresh();
        });
        check(fake.asked.size() == 1, "not again within a minute");
        ui(() -> {
            nanos += 31_000_000_000L;
            tab.refresh();
        });
        check(fake.asked.size() == 2, "again after a minute");
        fake.asked.get(1).completeExceptionally(new IOException("Could not reach the server."));
        await(() -> tab.note.getText().startsWith("Not refreshed: Could not reach"), "unreachable is said");
        check(tab.table.getRowCount() == 3, "the old rows stay");

        // another game: the rows go at once, and the late answer of the first game is dropped
        ui(() -> {
            nanos += 61_000_000_000L;
            tab.refresh();
            app.update(d -> d.world = World.HC);
            tab.refresh();
        });
        check(fake.asked.size() == 4 && fake.worlds.get(3) == World.HC && tab.table.getRowCount() == 0, "new game, new read");
        fake.asked.get(2).complete(sample());
        Thread.sleep(100);
        ui(() -> {});
        check(tab.table.getRowCount() == 0 && tab.heading.getText().startsWith("Loading"), "the late answer of the main game is dropped");
        fake.asked.get(3).complete(new Tracking.Result(List.of(), false));
        await(() -> tab.heading.getText().equals("Your profit will show up here"), "no flips yet");
        check(tab.text.getText().contains("Hardcore"), "for the Hardcore game");

        ui(() -> {
            nanos += 61_000_000_000L;
            tab.refresh();
        });
        fake.asked.get(4).complete(new Tracking.Result(sample().flips(), true));
        await(() -> tab.table.getRowCount() == 3 && tab.note.getText().contains("newest 2,000"), "a cut list is said");

        // logout: cleared at once; a late answer for the old account is dropped
        ui(() -> {
            nanos += 61_000_000_000L;
            tab.refresh();
            fake.in = false;
            fake.session++;
            app.accountChanged();
        });
        check(tab.table.getRowCount() == 0 && tab.heading.getText().equals("Not logged in"), "logout clears");
        fake.asked.get(5).complete(sample());
        Thread.sleep(100);
        ui(() -> {});
        check(tab.table.getRowCount() == 0, "nothing of the earlier account");

        ui(() -> {
            fake.in = true;
            fake.session++;
            app.accountChanged();
        });
        check(fake.asked.size() == 7, "the new account is read");
        // an answer that arrives after another login, before the tab was told
        ui(() -> fake.session++);
        fake.asked.get(6).complete(sample());
        await(() -> fake.asked.size() == 8, "asked again for the newest account");
        check(tab.table.getRowCount() == 0, "the answer of the account before is dropped");

        fake.asked.get(7).completeExceptionally(refused());
        await(() -> tab.heading.getText().equals("The API key was refused"), "401");
        ui(() -> app.accountChanged());
        check(fake.asked.size() == 9, "a new login is tried again");
        fake.asked.get(8).completeExceptionally(new IOException("Could not reach the server."));
        await(() -> tab.heading.getText().equals("Could not read your flips"), "unreachable without rows");
    }

    private static Exception refused() throws Exception {
        var constructor = Tracking.Refused.class.getDeclaredConstructor();
        constructor.setAccessible(true);
        return constructor.newInstance();
    }

    /** Made-up flips, only for the pictures. */
    private static Tracking.Result madeUp() {
        int[] ids = {4151, 563, 2, 11802, 560, 565, 1515, 13190, 12934, 385};
        String[] names = {"Abyssal whip", "Law rune", "Cannonball", "Armadyl godsword", "Death rune", "Blood rune",
            "Yew logs", "Old school bond", "Zulrah's scales", "Shark"};
        long[] buys = {1_500_000, 150, 190, 9_800_000, 180, 320, 210, 9_000_000, 140, 760};
        Random random = new Random(3);
        long now = System.currentTimeMillis() / 1000;
        List<Tracking.Flip> flips = new ArrayList<>();
        for (int i = 0; i < 60; i++) {
            int n = random.nextInt(ids.length);
            boolean open = i % 13 == 2;
            long unit = open ? 0 : Math.round(buys[n] * (random.nextDouble() * 0.07 - 0.02));
            long qty = buys[n] > 100_000 ? 1 + random.nextInt(8) : 100 + random.nextInt(8000);
            flips.add(flip(i + 1, ids[n], names[n], buys[n], open ? 0 : buys[n] + unit + buys[n] / 50, qty, unit,
                    now - i * 46_000L - 300));
        }
        return new Tracking.Result(flips, false);
    }

    private static void pictures(Path folder, Path to) throws Exception {
        Files.createDirectories(to);
        ui(() -> make(folder));
        JPanel[] root = new JPanel[1];
        ui(() -> {
            tab.shown = () -> true;
            root[0] = new JPanel(new java.awt.BorderLayout());
            root[0].setBorder(javax.swing.BorderFactory.createEmptyBorder(8, 14, 10, 14));
            JTabbedPane tabs = new JTabbedPane();
            tabs.addTab("Tracking (made-up data)", tab);
            root[0].add(tabs);
            tab.view(false);
        });
        fake.asked.get(0).complete(madeUp());
        await(() -> tab.table.getRowCount() == 60, "sample rows");
        // the window minus its title bar and the status line
        shoot(root[0], 1000, 535, to.resolve("tracking-1000.png"));
        shoot(root[0], 1480, 830, to.resolve("tracking-1480.png"));
        ui(() -> Theme.apply("light", null));
        ui(() -> com.formdev.flatlaf.FlatLaf.updateUI());
        ui(() -> SwingUtilities.updateComponentTreeUI(root[0]));
        shoot(root[0], 1000, 535, to.resolve("tracking-light-1000.png"));
        ui(() -> {
            Theme.apply("dark", null);
            SwingUtilities.updateComponentTreeUI(root[0]);
            fake.session++;
            tab.refresh();
        });
        fake.asked.get(1).complete(new Tracking.Result(List.of(), false));
        await(() -> tab.heading.getText().startsWith("Your profit"), "empty");
        shoot(root[0], 1000, 535, to.resolve("tracking-empty-1000.png"));
    }

    private static void shoot(JPanel root, int width, int height, Path file) throws Exception {
        for (int pass = 0; pass < 2; pass++) {  // item pictures load after the first painting
            IOException[] failed = new IOException[1];
            ui(() -> {
                root.setSize(width, height);
                layout(root);
                layout(root);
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
            Thread.sleep(700);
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
