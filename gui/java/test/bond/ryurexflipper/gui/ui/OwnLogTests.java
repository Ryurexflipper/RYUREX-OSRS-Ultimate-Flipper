package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.FlipLog;
import bond.ryurexflipper.gui.core.FlipLog.Entry;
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
import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.function.BooleanSupplier;
import java.util.function.IntFunction;
import javax.imageio.ImageIO;
import javax.swing.JButton;
import javax.swing.JMenuItem;
import javax.swing.JPanel;
import javax.swing.JPopupMenu;
import javax.swing.JTabbedPane;
import javax.swing.SwingUtilities;

/**
 * The "My own log" view of the Tracking tab with a made-up log in memory: nothing is read or written and no dialog opens.
 * With a folder as argument it also draws pictures there.
 */
public final class OwnLogTests {
    private static int failures;

    private static final class Account implements TrackingTab.Source {
        boolean ready = true, in;
        public boolean ready() { return ready; }
        public boolean loggedIn() { return in; }
        public int session() { return 1; }
        public Callable<Tracking.Result> request(World world) {
            return () -> new Tracking.Result(List.of(), false);
        }
    }

    private static final class Log extends SampleLog {
        volatile String warning = "", failure = "";
        volatile CountDownLatch holdRead, holdChange;
        volatile int warnings, adds, removes, imports;

        @Override public String startupWarning() {
            warnings++;
            return warning;
        }

        @Override public List<Entry> entries(World world) {
            List<Entry> now = super.entries(world);
            CountDownLatch wait = holdRead;
            holdRead = null;
            pause(wait);
            return now;
        }

        @Override public Entry add(World world, FlipLog.Input input) throws IOException {
            adds++;
            pause(holdChange);
            if (!failure.isEmpty()) {
                throw new IOException(failure);
            }
            return super.add(world, input);
        }

        @Override public List<Entry> remove(java.util.Collection<Long> ids) throws IOException {
            removes++;
            pause(holdChange);
            return super.remove(ids);
        }

        @Override public FlipLog.Imported importPython() throws IOException {
            imports++;
            pause(holdChange);
            return new FlipLog.Imported(12, 460, "");
        }

        @Override public FlipLog.Imported importPlugin(IntFunction<String> names) throws IOException {
            throw new IOException("The plugin folder was not found.");
        }

        private static void pause(CountDownLatch wait) {
            try {
                if (wait != null) {
                    wait.await(5, TimeUnit.SECONDS);
                }
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        }
    }

    private static App app;
    private static Account account;
    private static Log log;
    private static TrackingTab tab;

    public static void main(String[] args) throws Exception {
        System.setProperty("java.awt.headless", "true");
        Path folder = Files.createTempDirectory("own-log");
        Theme.apply("dark", null);
        views(folder);
        changes(folder);
        form();
        if (args.length > 0) {
            pictures(folder, Path.of(args[0]));
        }
        System.out.println(failures == 0 ? "OwnLogTests passed" : failures + " OwnLogTests failed");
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
        for (int i = 0; i < 300 && !done[0]; i++) {
            Thread.sleep(10);
            ui(() -> done[0] = ready.getAsBoolean());
        }
        check(done[0], what);
    }

    private static void make(Path folder) {
        app = new App(new Store(folder), true);
        account = new Account();
        log = new Log();
        tab = new TrackingTab(app, new Prices(app, null), account, log);
        tab.shown = () -> true;
    }

    private static void views(Path folder) throws Exception {
        ui(() -> {
            make(folder);
            log.warning = "The old log was damaged and set aside.";
            tab.refresh();
        });
        await(() -> tab.table.getRowCount() == 0 && tab.own.getRowCount() == 8, "not logged in: the own log is shown");
        check(tab.logView.isSelected() && tab.add.isShowing() == false && tab.add.getParent().isVisible(), "own log view with its buttons");
        check(notice("set aside"), "the startup warning is a notice");
        ui(() -> tab.view(false));
        check(tab.heading.getText().equals("Not logged in") && !tab.add.getParent().isVisible(), "my account, not logged in");
        ui(() -> {
            account.in = true;
            tab.refresh();
        });
        check(tab.accountView.isSelected(), "the clicked view stays");
        ui(() -> tab.view(true));
        await(tab::settled, "back to the log");
        check(log.warnings == 1, "the warning is asked once");

        ui(() -> {
            make(folder);
            account.in = true;
            tab.refresh();
        });
        check(tab.accountView.isSelected(), "logged in: my account first");
        ui(() -> {
            account.ready = false;
            make(folder);
            account.ready = false;
            tab.refresh();
            account.ready = true;
            tab.refresh();
        });
        check(tab.logView.isSelected(), "the view follows the login once it is read");

        ui(() -> {
            make(folder);
            tab.refresh();
        });
        await(tab::settled, "read");
        check(tab.winRate.under().equals("6 of 7 flips made profit"), "an open flip is no loss in the win rate: " + tab.winRate.under());
        ui(() -> tab.show.setSelectedIndex(1));
        check(tab.own.getRowCount() == 1, "open only");
        ui(() -> tab.show.setSelectedIndex(0));

        // another game: the rows go at once, and a late answer of the first game is dropped
        CountDownLatch late = new CountDownLatch(1);
        ui(() -> {
            app.update(d -> d.world = World.HC);
            tab.refresh();
        });
        await(() -> tab.heading.getText().equals("Your log is empty"), "no Hardcore flips");
        check(tab.own.getRowCount() == 0 && tab.text.getText().contains("Hardcore") && tab.add.isEnabled()
                && !tab.export.isEnabled(), "empty log keeps its buttons");
        ui(() -> {
            app.update(d -> d.world = World.MAIN);
            log.holdRead = late;
            tab.refresh();
            app.update(d -> d.world = World.HC);
            tab.refresh();
        });
        await(tab::settled, "Hardcore again");
        late.countDown();
        Thread.sleep(100);
        ui(() -> {});
        check(tab.own.getRowCount() == 0 && tab.heading.getText().equals("Your log is empty"), "the late answer is dropped");
    }

    private static void changes(Path folder) throws Exception {
        ui(() -> {
            make(folder);
            tab.refresh();
        });
        await(tab::settled, "read");

        CountDownLatch held = new CountDownLatch(1);
        ui(() -> {
            log.holdChange = held;
            tab.ask = (title, form) -> {
                form.item.setText("Fire rune");
                form.buy.setText("5");
                form.sell.setText("8");
                form.qty.setText("10k");
                return form.check();
            };
            tab.addFlip();
            tab.addFlip();
        });
        check(!tab.add.isEnabled() && !tab.bring.isEnabled(), "buttons wait");
        held.countDown();
        await(() -> tab.own.getRowCount() == 9, "added");
        check(log.adds == 1 && tab.add.isEnabled(), "a second click adds nothing: " + log.adds);
        Entry added = log.entries(World.MAIN).stream().filter(e -> e.name().equals("Fire rune")).findFirst().orElseThrow();
        check(added.itemId() == 0 && added.qty() == 10_000, "unknown item has id 0");

        ui(() -> {
            tab.ask = (title, form) -> {
                check(form.item.getText().equals("Fire rune") && form.sell.getText().equals("8"), "the dialog is filled in");
                form.notes.setText("changed");
                return form.check();
            };
            tab.editFlip(added);
        });
        await(() -> tab.settled() && log.entries(World.MAIN).stream().anyMatch(e -> e.notes().equals("changed")), "edited");
        check(log.entries(World.MAIN).stream().filter(e -> e.id() == added.id()).findFirst().orElseThrow().time() == added.time(),
                "an untouched time keeps its seconds");

        ui(() -> {
            tab.own.clearSelection();
            tab.own.addRowSelectionInterval(0, 1);
        });
        check(tab.own.selectedRows().size() == 2, "several rows");
        ui(() -> {
            tab.refresh();
            check(tab.own.selectedRows().size() == 2, "the selection survives new rows");
            JPopupMenu menu = tab.ownMenu(tab.own.selectedRows().get(0));
            check(item(menu, "Delete 2 flips") != null && item(menu, "Edit...") != null && item(menu, "Copy name") != null, "menu");
            item(menu, "Delete 2 flips").doClick();
        });
        await(() -> tab.settled() && tab.own.getRowCount() == 7, "deleted");
        check(notice("Deleted 2 flips"), "delete is told");
        ui(() -> button(app.messages, "Undo").doClick());
        await(() -> tab.settled() && tab.own.getRowCount() == 9, "undone");
        check(button(app.messages, "Undo") == null, "the notice closes");

        Entry open = log.entries(World.MAIN).stream().filter(Entry::open).findFirst().orElseThrow();
        ui(() -> {
            check(item(tab.ownMenu(open), "Mark as sold...") != null, "an open flip can be marked sold");
            tab.ask = (title, form) -> {
                check(title.equals("Mark as sold") && form.sell.getText().isEmpty() && form.result.getText().equals("Not sold yet"),
                        "no price known: the sell field is empty");
                form.sell.setText("250");
                return form.check();
            };
            tab.sold(open);
        });
        await(() -> tab.settled() && log.entries(World.MAIN).stream().noneMatch(Entry::open), "sold");

        ui(() -> item(tab.importMenu(), "From the Python app").doClick());
        await(() -> tab.settled() && notice("12 flips added, 460 were already in the log."), "import result");
        ui(() -> item(tab.importMenu(), "From the RuneLite plugin's log").doClick());
        await(() -> tab.settled() && notice("Import failed: The plugin folder was not found."), "import failure");

        CountDownLatch importing = new CountDownLatch(1);
        ui(() -> {
            log.holdChange = importing;
            item(tab.importMenu(), "From the Python app").doClick();
            item(tab.importMenu(), "From the Python app").doClick();
            check(tab.note.getText().equals("Importing...") && !tab.bring.isEnabled(), "importing is said");
            app.update(d -> d.world = World.HC);
            tab.refresh();
        });
        importing.countDown();
        await(() -> tab.settled() && tab.add.isEnabled(), "import done after a game change");
        check(log.imports == 2 && tab.own.getRowCount() == 0, "one import, and the rows are of the new game");

        ui(() -> {
            log.failure = "Disk full.";
            tab.ask = (title, form) -> new FlipLog.Input(0, "Fire rune", 5, 8, 1, 1, "");
            tab.addFlip();
        });
        await(() -> tab.settled() && notice("Could not save the flip: Disk full."), "a failed save is said");

        ui(() -> {
            app.update(d -> d.world = World.MAIN);
            tab.refresh();
        });
        await(tab::settled, "main again");
        ui(() -> {
            tab.own.selectAll();
            tab.deleteSelected();
        });
        await(() -> tab.settled() && tab.heading.getText().equals("Your log is empty"), "zero rows");
        ui(() -> {
            tab.own.getActionMap().get("DELETE").actionPerformed(null);
            tab.show.setSelectedIndex(2);
        });
        check(log.removes == 2, "nothing selected deletes nothing");

        check(TrackingTab.importText(new FlipLog.Imported(1, 1, "")).equals("1 flip added, 1 was already in the log."), "singular");
        check(TrackingTab.importText(new FlipLog.Imported(0, 3, "")).equals("No new flips added, 3 were already in the log."), "none new");
        check(TrackingTab.importText(new FlipLog.Imported(0, 0, "No file.")).equals("No flips found to import. No file."), "note");
        check(TrackingTab.noteTip(" ") == null && TrackingTab.noteTip("<html><img src=x>").contains("&lt;img"), "notes are not HTML");
        check(DataTable.plain("<html>x").equals("<html>&lt;html&gt;x") && DataTable.plain("Shark").equals("Shark"), "names neither");
    }

    private static void form() throws Exception {
        ui(() -> {
            SampleLog log = new SampleLog();
            FlipForm form = new FlipForm(null, log, null, false);
            check(form.time.getText().matches("\\d{4}-\\d\\d-\\d\\d \\d\\d:\\d\\d"), "now is filled in");
            check(form.check() == null && form.problem.getText().equals("Fill in the item."), "no item");
            form.item.setText(" Fire rune ");
            check(form.check() == null && form.problem.getText().equals("Fill in the buy price."), "no buy price");
            form.buy.setText("x");
            check(form.check() == null && "error".equals(form.buy.getClientProperty("JComponent.outline")), "buy is outlined");
            form.buy.setText("1.5m");
            check(form.check() == null && form.problem.getText().equals("Fill in the quantity."), "no quantity");
            check(form.buy.getClientProperty("JComponent.outline") == null, "the outline goes");
            form.qty.setText("500k");
            form.time.setText("2026-02-30 10:00");
            check(form.check() == null && form.problem.getText().contains("yyyy-MM-dd HH:mm"), "no such day");
            form.time.setText("2026-03-01 9:05");
            FlipLog.Input input = form.check();
            check(input != null && input.name().equals("Fire rune") && input.buy() == 1_500_000 && input.sell() == 0
                    && input.qty() == 500_000 && input.itemId() == 0, "parsed: " + input);
            check(input != null && java.time.Instant.ofEpochSecond(input.time()).atZone(java.time.ZoneId.systemDefault())
                    .toLocalDateTime().equals(java.time.LocalDateTime.of(2026, 3, 1, 9, 5)), "local time");
            form.sell.setText("1.6m");
            check(form.result.getText().startsWith("After tax: +68,000 gp each, +34,000,000,000 gp in total, ROI 4.53%"),
                    "live line: " + form.result.getText());
            form.buy.setText("0");
            check(form.check() == null && form.problem.getText().equals("The buy price must be above 0.")
                    && "error".equals(form.buy.getClientProperty("JComponent.outline")), "the log's own sentence");

            Entry stored = new Entry(1, World.MAIN, 4151, "Abyssal whip", 100, 200, 3, 77, 1000, "", FlipLog.PYTHON, List.of());
            FlipForm edit = new FlipForm(null, log, stored, false);
            check(edit.result.getText().contains("+77 gp each"), "the stored profit: " + edit.result.getText());
            FlipLog.Input same = edit.check();
            check(same != null && same.itemId() == 4151 && same.time() == 1000, "unchanged");
            edit.sell.setText("300");
            check(edit.result.getText().contains("+194 gp each"), "worked out again: " + edit.result.getText());
        });
    }

    private static boolean notice(String part) {
        return text(app.messages, part);
    }

    private static boolean text(Container in, String part) {
        for (Component c : in.getComponents()) {
            if (c instanceof javax.swing.JTextArea area && area.getText().contains(part)
                    || c instanceof Container inner && text(inner, part)) {
                return true;
            }
        }
        // only three notices are on screen; the others are behind "+N more"
        return in == app.messages && app.messages.said(part);
    }

    private static JButton button(Container in, String name) {
        for (Component c : in.getComponents()) {
            if (c instanceof JButton b && name.equals(b.getText())) {
                return b;
            }
            JButton inner = c instanceof Container container ? button(container, name) : null;
            if (inner != null) {
                return inner;
            }
        }
        return null;
    }

    private static JMenuItem item(JPopupMenu menu, String name) {
        for (Component c : menu.getComponents()) {
            if (c instanceof JMenuItem m && name.equals(m.getText())) {
                return m;
            }
        }
        return null;
    }

    private static void pictures(Path folder, Path to) throws Exception {
        Files.createDirectories(to);
        JPanel[] root = new JPanel[1];
        ui(() -> {
            make(folder);
            root[0] = new JPanel(new java.awt.BorderLayout());
            root[0].setBorder(javax.swing.BorderFactory.createEmptyBorder(8, 14, 10, 14));
            JTabbedPane tabs = new JTabbedPane();
            tabs.addTab("Tracking (made-up data)", tab);
            root[0].add(app.messages.over(tabs, () -> 10));
            tab.refresh();
        });
        await(tab::settled, "read for pictures");
        for (String theme : new String[] {"dark", "light"}) {
            ui(() -> {
                Theme.apply(theme, null);
                com.formdev.flatlaf.FlatLaf.updateUI();
                SwingUtilities.updateComponentTreeUI(root[0]);
            });
            // the window minus its title bar and the status line
            shoot(root[0], 1000, 535, to.resolve(theme + "-log-1000.png"));
            shoot(root[0], 1400, 795, to.resolve(theme + "-log-1400.png"));
            ui(() -> {
                FlipForm form = new FlipForm(null, log, log.entries(World.MAIN).get(0), false);
                JPanel box = new JPanel(new java.awt.BorderLayout());
                box.setBorder(javax.swing.BorderFactory.createEmptyBorder(16, 20, 16, 20));
                box.add(form);
                paint(box, box.getPreferredSize().width, box.getPreferredSize().height, to.resolve(theme + "-dialog.png"));
                form.qty.setText("lots");
                form.check();
                paint(box, box.getPreferredSize().width, box.getPreferredSize().height, to.resolve(theme + "-dialog-wrong.png"));
            });
        }
        ui(() -> {
            Theme.apply("dark", null);
            com.formdev.flatlaf.FlatLaf.updateUI();
            SwingUtilities.updateComponentTreeUI(root[0]);
            tab.own.addRowSelectionInterval(0, 0);
            tab.deleteSelected();
        });
        await(tab::settled, "deleted for the picture");
        shoot(root[0], 1000, 535, to.resolve("dark-log-undo-1000.png"));
        ui(() -> {
            tab.own.selectAll();
            tab.deleteSelected();
        });
        await(tab::settled, "emptied for the picture");
        shoot(root[0], 1000, 535, to.resolve("dark-log-empty-1000.png"));
    }

    private static void shoot(JPanel root, int width, int height, Path file) throws Exception {
        for (int pass = 0; pass < 2; pass++) {  // item pictures load after the first painting
            ui(() -> paint(root, width, height, file));
            Thread.sleep(700);
        }
    }

    private static void paint(JPanel root, int width, int height, Path file) {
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
            throw new java.io.UncheckedIOException(e);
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
