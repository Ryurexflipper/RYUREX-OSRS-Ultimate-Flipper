package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.AccountSync.Change;
import bond.ryurexflipper.gui.core.AccountSync.Move;
import bond.ryurexflipper.gui.core.AccountSync.Plan;
import bond.ryurexflipper.gui.core.AccountSync.Price;
import bond.ryurexflipper.gui.core.AccountSync.What;
import bond.ryurexflipper.gui.core.Model.Alert;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.FlipLog.Entry;
import bond.ryurexflipper.gui.core.Model.World;
import bond.ryurexflipper.gui.core.SiteTheme;
import bond.ryurexflipper.gui.core.SlotAdvisor.Advice;
import bond.ryurexflipper.gui.core.SlotAdvisor.Offer;
import com.formdev.flatlaf.FlatLaf;
import java.awt.Color;
import java.awt.Component;
import java.awt.Container;
import java.awt.Dimension;
import java.awt.Graphics2D;
import java.awt.Window;
import java.awt.image.BufferedImage;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;
import javax.imageio.ImageIO;
import javax.swing.AbstractButton;
import javax.swing.JColorChooser;
import javax.swing.JComboBox;
import javax.swing.JDialog;
import javax.swing.JFileChooser;
import javax.swing.JFormattedTextField;
import javax.swing.JLabel;
import javax.swing.JRootPane;
import javax.swing.JScrollBar;
import javax.swing.JSpinner;
import javax.swing.JTable;
import javax.swing.JTextField;
import javax.swing.SwingUtilities;
import javax.swing.UIManager;
import javax.swing.text.JTextComponent;

/**
 * "--shot-dialogs folder": opens every dialog in several themes and sizes, puts the pictures of one theme and size on
 * one sheet, and names text that is cut off or hard to read. Every dialog is closed again without an answer.
 */
final class DialogShots extends Thread {
    private static final double READABLE = 4.5;
    /** Enough to see every kind of control and both sorts of error in a theme. */
    private static final Set<String> EVERY_THEME = Set.of("colours", "indicators", "filters", "edit alert", "add slot", "sync",
            "delete preset", "export", "mark as sold", "alert: volume", "flip: time", "filters: number");

    private final App app;
    private final AppWindow window;
    private final Path folder;
    private Path replaced;
    private int problems;

    DialogShots(App app, AppWindow window, Path folder) {
        super("dialog-shots");
        this.app = app;
        this.window = window;
        this.folder = folder;
    }

    @Override public void run() {
        try {
            Files.createDirectories(folder);
            SwingUtilities.invokeAndWait(window::open);
            await(window.flipping::upToDate, 40_000);
            replaced = folder.resolve("replace.csv");
            Files.writeString(replaced, "");
            Map<String, Scene> scenes = scenes();
            for (Object[] look : new Object[][] {{"light", 85}, {"light", 150}, {"dark", 150}}) {
                sheet((String) look[0], (Integer) look[1], scenes);
            }
            scenes.keySet().retainAll(EVERY_THEME);
            for (String theme : SiteTheme.labels().keySet()) {
                if (!theme.equals("custom")) {  // the colours of Night until an account brings its own
                    sheet(theme, 100, scenes);
                    mainWindow(theme);
                }
            }
            mainWindow("light");
            mainWindow("dark");
            Files.delete(replaced);
            System.out.println("Problems: " + problems);
            System.exit(0);
        } catch (Exception e) {
            e.printStackTrace();
            System.exit(1);
        }
    }

    /** What opens the dialog, and what is then done in it before the picture; null: nothing. */
    private record Scene(Runnable open, Consumer<JDialog> then) {}

    private Map<String, Scene> scenes() {
        Map<String, Scene> all = new LinkedHashMap<>();
        dialogs().forEach((name, open) -> all.put(name, new Scene(open, null)));
        Entry flip = new Entry(1, World.MAIN, 4151, "Abyssal whip", 1_400_000, 0, 3, 0, 1_700_000_000, "A note", "", List.of());
        Offer offer = new Offer(0, 4151, "Abyssal whip", true, "BUYING", 1_400_000, 2, 8, 1_700_000_000);
        all.put("edit slot", new Scene(() -> window.slots.edit(new Advice(offer, 0, 0, null, null, null, "")), null));
        all.put("edit flip", new Scene(() -> window.tracking.dialog("Edit flip", window.tracking.form(flip, false)), null));
        all.put("mark as sold", new Scene(() -> window.tracking.dialog("Mark as sold", window.tracking.form(flip, true)), null));
        all.put("import", new Scene(() -> window.settings.importFromPython(false), null));
        all.put("replace file", new Scene(() -> Csv.export(app, window.flipping, window.flipping.table), dialog -> {
            JFileChooser chooser = find(dialog.getContentPane(), JFileChooser.class).get(0);
            chooser.setSelectedFile(replaced.toFile());
            chooser.approveSelection();
        }));
        String whip = "Abyssal whip";
        Runnable alert = () -> AlertDialog.add(app, window.prices, null), slot = () -> window.slots.edit(null);
        Runnable add = () -> window.tracking.dialog("Add flip", window.tracking.form(null, false));
        all.put("alert: no item", wrong(alert));
        all.put("alert: nothing", wrong(alert, whip));
        all.put("alert: price", wrong(alert, whip, "abc"));
        all.put("alert: volume", wrong(alert, whip, "", "", "9999"));
        all.put("slot: no item", wrong(slot));
        all.put("slot: number", wrong(slot, whip, "abc"));
        all.put("slot: range", wrong(slot, whip));
        all.put("slot: filled", wrong(slot, whip, "1", "1", "5"));
        all.put("flip: no item", wrong(add));
        all.put("flip: buy", wrong(add, whip, "abc"));
        all.put("flip: too much", wrong(add, whip, "9999m", "9999m", "9999m"));
        all.put("flip: quantity", wrong(add, whip, "1", "", "9999m"));
        all.put("flip: time", wrong(add, whip, "1", "", "1", "yesterday"));
        all.put("flip: future", wrong(add, whip, "1", "", "1", "2999-01-01 00:00"));
        all.put("flip: note", wrong(add, whip, "1", "", "1", "2026-01-01 00:00", "x".repeat(301)));
        all.put("filters: number", wrong(dialogs().get("filters"), "abc", "", "abc"));
        return all;
    }

    /** Fills in the text fields from the top and presses OK: the dialog comes back with what is wrong. */
    private static Scene wrong(Runnable open, String... texts) {
        return new Scene(open, dialog -> {
            List<JTextField> fields = find(dialog.getContentPane(), JTextField.class);
            fields.removeIf(JFormattedTextField.class::isInstance);
            for (int i = 0; i < texts.length; i++) {
                fields.get(i).setText(texts[i]);
            }
            dialog.getRootPane().getDefaultButton().doClick(0);
        });
    }

    private static <T extends Component> List<T> find(Container in, Class<T> type) {
        List<T> found = new ArrayList<>();
        for (Component c : in.getComponents()) {
            if (type.isInstance(c)) {
                found.add(type.cast(c));
            } else if (c instanceof Container inner) {
                found.addAll(find(inner, type));
            }
        }
        return found;
    }

    /** The window itself with an error and a notice over it. */
    private void mainWindow(String theme) throws Exception {
        look(theme, 100);
        SwingUtilities.invokeAndWait(() -> {
            app.messages.post("Exported 120 flips to flips.csv.");
            app.messages.error("Export failed: the file is open in another program. Close it there and try again.");
        });
        Thread.sleep(400);
        SwingUtilities.invokeAndWait(() -> {
            try {
                ImageIO.write(picture(window.frame.getRootPane()), "png", folder.resolve("window-" + theme + ".png").toFile());
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
            check(window.flipping, theme + ", window");
            check(app.messages, theme + ", notices");
        });
    }

    private Map<String, Runnable> dialogs() {
        Item whip = new Item(4151, "Abyssal whip");
        Alert alert = new Alert(4151, "Abyssal whip", 1_400_000L, 1_600_000L, true, 0, false, Alert.USUAL_SPIKE);
        Map<String, Runnable> all = new LinkedHashMap<>();
        all.put("colours", () -> ColourDialog.show(window.frame, new DrawingBoard(null)));
        all.put("indicators", () -> IndicatorPopup.show(window.flipping));
        all.put("filters", () -> FiltersDialog.show(window.flipping, app.settings().filters(), window.flipping.table.titles(),
                window.flipping.table.visibleColumns().stream().map(DataTable.Column::title).toList()));
        all.put("add alert", () -> AlertDialog.add(app, window.prices, null));
        all.put("set alert", () -> AlertDialog.add(app, window.prices, whip));
        all.put("edit alert", () -> AlertDialog.edit(app, window.prices, alert));
        all.put("add slot", () -> window.slots.edit(null));
        all.put("add flip", () -> window.tracking.dialog("Add flip", window.tracking.form(null, false)));
        all.put("sync", () -> SyncDialog.confirm(app, plan()));
        all.put("save preset", window.flipping.bar::savePreset);
        all.put("delete preset", window.flipping.bar::deletePreset);
        all.put("pick a colour", () -> JColorChooser.showDialog(window.frame, "Sell line", Theme.sell()));
        all.put("export", () -> Csv.export(app, window.flipping, window.flipping.table));
        return all;
    }

    /** A made-up sync with every kind of line in it. */
    private static Plan plan() {
        Price low = new Price("buy_below", 1_400_000), high = new Price("sell_above", 1_600_000);
        return new Plan(List.of(new Change(What.FAVORITES, 4151, "Abyssal whip", Move.PUSH, null, null),
                new Change(What.BLOCKED, 561, "Nature rune", Move.REMOVE_HERE, null, null),
                new Change(What.ALERTS, 4151, "Abyssal whip", Move.DIFFER, low, high),
                new Change(What.ALERTS, 561, "Nature rune", Move.REMOVE_THERE, null, low)), 2, 1, true, "sample");
    }

    private static void look(String theme, int percent) throws Exception {
        SwingUtilities.invokeAndWait(() -> {
            Theme.apply(theme, null);
            Scaling.keepingPlaces(FlatLaf::updateUI);
            Scaling.set(percent);
        });
    }

    private void sheet(String theme, int percent, Map<String, Scene> scenes) throws Exception {
        look(theme, percent);
        List<BufferedImage> pictures = new ArrayList<>();
        for (Map.Entry<String, Scene> scene : scenes.entrySet()) {
            String at = theme + " " + percent + "%, " + scene.getKey();
            SwingUtilities.invokeLater(scene.getValue().open());
            if (!await(() -> open() != null, 5_000)) {
                report(at + ": did not open");
                continue;
            }
            Consumer<JDialog> then = scene.getValue().then();
            if (then != null) {
                JDialog[] first = new JDialog[1];
                SwingUtilities.invokeAndWait(() -> first[0] = open());
                SwingUtilities.invokeLater(() -> then.accept(first[0]));
                if (!await(() -> open() != null && open() != first[0], 5_000)) {
                    report(at + ": no answer");
                    SwingUtilities.invokeAndWait(first[0]::dispose);
                    continue;
                }
            }
            Thread.sleep(80);
            SwingUtilities.invokeAndWait(() -> {
                JDialog shown = open();
                if (shown != null) {
                    pictures.add(picture(shown.getRootPane()));
                    check(shown.getContentPane(), at);
                    shown.dispose();
                } else {
                    report(at + ": closed by itself");
                }
            });
            await(() -> open() == null, 5_000);
        }
        ImageIO.write(together(pictures, 3200), "png", folder.resolve("dialogs-" + theme + "-" + percent + ".png").toFile());
    }

    private static JDialog open() {
        return Arrays.stream(Window.getWindows()).filter(w -> w.isShowing() && w instanceof JDialog).map(JDialog.class::cast)
                .findFirst().orElse(null);
    }

    private static BufferedImage picture(JRootPane root) {
        double pixels = root.getGraphicsConfiguration().getDefaultTransform().getScaleX();
        BufferedImage image = new BufferedImage((int) Math.ceil(root.getWidth() * pixels), (int) Math.ceil(root.getHeight() * pixels),
                BufferedImage.TYPE_INT_RGB);
        Graphics2D g = image.createGraphics();
        g.scale(pixels, pixels);
        root.printAll(g);
        g.dispose();
        return image;
    }

    /** In rows of at most this width, on magenta so that every edge shows. */
    static BufferedImage together(List<BufferedImage> pictures, int most) {
        int gap = 16, x = gap, y = gap, tall = 0;
        List<int[]> places = new ArrayList<>();
        for (BufferedImage p : pictures) {
            if (x > gap && x + p.getWidth() + gap > most) {
                x = gap;
                y += tall + gap;
                tall = 0;
            }
            places.add(new int[] {x, y});
            x += p.getWidth() + gap;
            tall = Math.max(tall, p.getHeight());
        }
        BufferedImage sheet = new BufferedImage(most, y + tall + gap, BufferedImage.TYPE_INT_RGB);
        Graphics2D g = sheet.createGraphics();
        g.setColor(Color.MAGENTA);
        g.fillRect(0, 0, sheet.getWidth(), sheet.getHeight());
        for (int i = 0; i < places.size(); i++) {
            g.drawImage(pictures.get(i), places.get(i)[0], places.get(i)[1], null);
        }
        g.dispose();
        return sheet;
    }

    private void report(String text) {
        problems++;
        System.out.println(text);
    }

    private void check(Component c, String at) {
        flaws(c).forEach(flaw -> report(at + ": " + flaw));
    }

    /** Text that is cut off or hard to read, in this component and everything in it. */
    static List<String> flaws(Component c) {
        List<String> found = new ArrayList<>();
        flaws(c, found);
        return found;
    }

    private static void flaws(Component c, List<String> found) {
        if (!c.isVisible() || c instanceof JFileChooser || c instanceof JColorChooser || c instanceof JScrollBar) {
            return;  // the first two are Java's own
        }
        String text = c instanceof JLabel label ? label.getText() : c instanceof AbstractButton button ? button.getText() : null;
        Dimension needs = c.getPreferredSize();
        boolean named = text != null && !text.isBlank();
        if ((named || c instanceof JComboBox || c instanceof JSpinner) && (c.getWidth() < needs.width || c.getHeight() < needs.height)) {
            found.add("cut off, " + (named ? text : c.getClass().getSimpleName()) + ", " + c.getWidth() + "x" + c.getHeight()
                    + " of " + needs.width + "x" + needs.height);
        }
        boolean written = c instanceof JTextComponent area && !area.getText().isBlank();
        if ((named || written) && c.isEnabled()) {
            if (c instanceof javax.swing.JButton button && button.isDefaultButton()) {
                contrast(text, UIManager.getColor("Button.default.foreground"), UIManager.getColor("Button.default.background"), found);
            } else {
                Component ground = c;
                while (!ground.isOpaque() && ground.getParent() != null) {
                    ground = ground.getParent();
                }
                contrast(named ? text : ((JTextComponent) c).getText(), c.getForeground(), ground.getBackground(), found);
            }
        }
        if (c instanceof JTable table) {
            for (int row = 0; row < Math.min(40, table.getRowCount()); row++) {
                for (int column = 0; column < table.getColumnCount(); column++) {
                    Component cell = table.prepareRenderer(table.getCellRenderer(row, column), row, column);
                    if (cell instanceof JLabel label && label.getText() != null && !label.getText().isBlank()) {
                        contrast("cell " + table.getColumnName(column) + " " + label.getText(), cell.getForeground(),
                                cell.isOpaque() ? cell.getBackground() : table.getBackground(), found);
                    }
                }
            }
        } else if (c instanceof Container container && !(c instanceof JComboBox) && !(c instanceof JSpinner)) {
            for (Component child : container.getComponents()) {
                flaws(child, found);
            }
        }
    }

    private static void contrast(String text, Color ink, Color ground, List<String> found) {
        double contrast = Theme.contrast(ink, ground);
        if (contrast < READABLE) {
            found.add("hard to read, " + text + String.format(", contrast %.1f", contrast));
        }
    }

    private static boolean await(BooleanSupplier ready, long millis) throws Exception {
        long end = System.currentTimeMillis() + millis;
        boolean[] done = new boolean[1];
        while (System.currentTimeMillis() < end) {
            SwingUtilities.invokeAndWait(() -> done[0] = ready.getAsBoolean());
            if (done[0]) {
                return true;
            }
            Thread.sleep(40);
        }
        return false;
    }
}
