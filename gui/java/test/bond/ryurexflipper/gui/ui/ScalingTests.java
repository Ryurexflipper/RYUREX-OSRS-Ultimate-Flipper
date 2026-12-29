package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Model;
import bond.ryurexflipper.gui.core.Model.Flip;
import bond.ryurexflipper.gui.core.Store;
import java.awt.BorderLayout;
import java.awt.Component;
import java.awt.Container;
import java.awt.FlowLayout;
import java.awt.GridBagLayout;
import java.awt.GridLayout;
import java.awt.LayoutManager;
import java.awt.Point;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import javax.swing.BorderFactory;
import javax.swing.JComponent;
import javax.swing.JLabel;
import javax.swing.JPanel;
import javax.swing.JScrollPane;
import javax.swing.JTable;
import javax.swing.JViewport;
import javax.swing.SwingUtilities;
import javax.swing.UIManager;

/** The size of text and controls: the factor, the whole window through several changes, and the saved choice. */
public final class ScalingTests {
    private static int failures;

    public static void main(String[] args) throws Exception {
        Path folder = Files.createTempDirectory("scaling-tests");
        System.setProperty("ryurex.home", folder.toString());
        Theme.apply("dark", null);
        factor();
        settings(folder.resolve("settings"));
        AppWindow[] made = new AppWindow[1];
        App[] app = new App[1];
        SwingUtilities.invokeAndWait(() -> {
            try {
                app[0] = new App(new Store(folder), true);
                made[0] = new AppWindow(app[0], () -> {});
                window(app[0], made[0]);
            } catch (Exception e) {
                e.printStackTrace();
                failures++;
            }
        });
        try {
            dialogs();
        } catch (Exception e) {  // the Swing thread would keep the process alive
            e.printStackTrace();
            failures++;
        }
        System.out.println(failures == 0 ? "ScalingTests passed" : failures + " ScalingTests failed");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void check(boolean good, String what) {
        if (!good) {
            failures++;
            System.out.println("FAILED: " + what);
        }
    }

    private static void factor() {
        check(Scaling.automatic(100, 1400, 860) == 100, "100% at the usual size");
        check(Scaling.automatic(100, 1000, 600) == 85, "not under 85%");
        check(Scaling.automatic(100, 4000, 2400) == 150, "not over 150%");
        check(Scaling.automatic(100, 2800, 860) == 100, "the smaller of width and height counts");
        check(Scaling.automatic(100, 1610, 989) == 115, "115%");
        check(Scaling.automatic(100, 1540, 946) == 110, "steps of 5%");
        // 103.4% and 103.6% of the usual size
        check(Scaling.automatic(100, 1448, 900) == 100, "a small change is not followed");
        check(Scaling.automatic(100, 1451, 900) == 105, "more than 3.5 points is");
        check(Scaling.automatic(105, 1451, 900) == 105 && Scaling.automatic(105, 1430, 900) == 105, "and stays on the way back");
        check(Scaling.automatic(105, 1420, 900) == 100, "until it is far enough");
        for (int width = 1000; width < 2600; width += 7) {
            int got = Scaling.automatic(100, width, 2000);
            check(got % 5 == 0 && got >= 85 && got <= 150, "a step within the limits at width " + width + ": " + got);
        }
        check(Scaling.effective(0, 115) == 115, "automatic");
        check(Scaling.effective(150, 85) == 100, "a large choice in a small window is limited to 100%");
        check(Scaling.effective(150, 120) == 120, "or to what the window holds");
        check(Scaling.effective(85, 150) == 85 && Scaling.effective(125, 150) == 125, "a smaller choice holds");
    }

    private static void settings(Path folder) throws IOException {
        Files.createDirectories(folder);
        Path file = folder.resolve("settings.json");
        Store store = new Store(folder);
        check(store.get().uiScale() == 0, "automatic when nothing was saved");
        store.update(s -> Draft.change(s, d -> d.uiScale = 125));
        store.flush();
        check(new Store(folder).get().uiScale() == 125, "the choice comes back");
        String saved = Files.readString(file);
        check(saved.contains("\"uiScale\""), "saved in settings.json");
        Files.writeString(file, saved.replaceAll("\"uiScale\"\\s*:\\s*125", "\"uiScale\": 117"));
        check(new Store(folder).get().uiScale() == 0, "an unknown number means automatic");
        Files.writeString(file, saved.replaceAll("\"uiScale\"\\s*:\\s*125", "\"uiScale\": \"large\""));
        check(new Store(folder).get().uiScale() == 0, "a word too");
        Files.writeString(file, "{\"theme\": \"dark\"}");
        check(new Store(folder).get().uiScale() == 0, "and a missing one");
    }

    private static void window(App app, AppWindow window) {
        List<Flip> rows = new ArrayList<>();
        for (int i = 1; i <= 300; i++) {
            rows.add(new Flip(i, "Item " + i, 100 + i, 200 + i, 195 + i, 90, 1000, 500, 45_000 - i, 12.5, 4000, 5000, 70, "B",
                    "", Model.Trend.UP, 1000, 1000, 1));
        }
        window.frame.pack();  // real peers, never shown
        window.frame.setSize(1400, 860);
        window.slots.sample();
        DataTable<Flip> table = window.flipping.table;
        app.sizes.setColumns("flipping", Map.of("Item", 0.2, "Buy", 0.1));
        app.sizes.setDivider("flipping chart", 0.3);
        table.keepWidths(app.sizes, "flipping");
        table.setRows(rows, false);
        window.flipping.bar.search.setText("Item");
        table.setRows(rows, false);
        for (int i = 0; i < window.tabs.getTabCount(); i++) {  // every tab laid out once
            window.tabs.setSelectedIndex(i);
            window.frame.validate();
        }
        window.tabs.setSelectedIndex(0);
        layout(window.frame);
        table.setRowSelectionInterval(57, 57);
        Flip chosen = table.selected();
        JViewport port = (JViewport) table.getParent();
        port.setViewPosition(new Point(0, 40 * table.getRowHeight()));

        List<String> before = sizes(window.frame.getContentPane(), new ArrayList<>());
        List<Integer> widths = widths(table);
        Map<String, Double> columns = app.sizes.columns("flipping");
        check(Scaling.percent() == 100 && UIManager.getFont("Label.font").getSize() == 12, "starts at 100%");

        List<Long> times = new ArrayList<>();
        for (int percent : new int[] {150, 85, 100}) {
            times.add(change(window, percent));
            check(UIManager.getFont("Label.font").getSize() == Math.round(12 * percent / 100f),
                    "font at " + percent + ": " + UIManager.getFont("Label.font").getSize());
            check(table.getRowHeight() == Scaling.px(30), "row height at " + percent);
            check(table.selected() != null && table.selected().id() == chosen.id(), "selection kept at " + percent);
            check(Math.abs(port.getViewPosition().y - 40 * table.getRowHeight()) <= 1,
                    "scroll kept at " + percent + ": row " + port.getViewPosition().y / (double) table.getRowHeight());
            check(app.sizes.columns("flipping").equals(columns), "saved column widths untouched at " + percent);
            check(app.sizes.divider("flipping chart") == 0.3, "saved divider untouched at " + percent);
            check(window.flipping.bar.search.getText().equals("Item") && window.tabs.getSelectedIndex() == 0,
                    "typed text and open tab kept at " + percent);
        }
        List<String> after = sizes(window.frame.getContentPane(), new ArrayList<>());
        check(before.size() == after.size(), "as many components: " + before.size() + " and " + after.size());
        int different = 0;
        for (int i = 0; i < Math.min(before.size(), after.size()); i++) {
            if (!before.get(i).equals(after.get(i)) && different++ < 8) {
                System.out.println("  was " + before.get(i) + "\n  is  " + after.get(i));
            }
        }
        check(different == 0, different + " components differ after 100, 150, 85, 100");
        check(widths(table).equals(widths), "columns on screen as before: " + widths + " " + widths(table));

        // no layout may remember the height of an earlier factor
        window.tabs.setSelectedComponent(window.scans);
        window.scans.view(1);
        layout(window.frame);
        int row = window.scans.minimum.getParent().getPreferredSize().height;
        change(window, 150);
        change(window, 100);
        check(window.scans.minimum.getParent().getPreferredSize().height == row, "row of a text field as before: "
                + window.scans.minimum.getParent().getPreferredSize().height + " and " + row);
        window.tabs.setSelectedIndex(0);

        // the status lines of the settings must not pull the page down to themselves afterwards
        change(window, 125);
        check(still(window.settings), "non-editable text does not move the page");
        change(window, 100);

        // a view built while the factor is not 100%, and a theme change
        change(window, 125);
        JPanel late = new JPanel(new BorderLayout(10, 4));
        late.setBorder(BorderFactory.createEmptyBorder(10, 8, 4, 2));
        Scaling.apply(late);
        Scaling.apply(late);
        check(late.getInsets().top == 13 && late.getInsets().left == 10 && ((BorderLayout) late.getLayout()).getHgap() == 13,
                "a new view gets the factor, once: " + late.getInsets());
        Theme.apply("light", null);
        com.formdev.flatlaf.FlatLaf.updateUI();
        check(UIManager.getFont("Label.font").getSize() == 15, "the factor survives a change of theme");
        Theme.apply("dark", null);
        com.formdev.flatlaf.FlatLaf.updateUI();
        change(window, 100);

        // the choice in the settings, limited by the window
        app.update(d -> d.uiScale = 150);
        window.rescale(1000, 600);
        check(Scaling.percent() == 100, "150% in the smallest window is limited: " + Scaling.percent());
        check(said(window.settings, "limited to 100%"), "and says so");
        window.rescale(2240, 1400);
        check(Scaling.percent() == 150, "150% in a large window");
        app.update(d -> d.uiScale = 0);
        window.rescale(1610, 989);
        check(Scaling.percent() == 115 && said(window.settings, "now 115%"), "automatic says its percentage");
        change(window, 100);

        for (int i = 0; i < 4; i++) {
            times.add(change(window, 115));
            times.add(change(window, 100));
        }
        long[] sorted = times.stream().mapToLong(Long::longValue).toArray();
        Arrays.sort(sorted);
        System.out.println("One change of factor with all tabs built: median " + sorted[sorted.length / 2] + " ms, fastest "
                + sorted[0] + " ms, slowest " + sorted[sorted.length - 1] + " ms (" + before.size() + " components)");
    }

    /** A dialog is packed at once; what is scaled only afterwards would no longer fit in it. */
    private static void dialogs() throws Exception {
        for (int percent : new int[] {85, 100, 150}) {
            javax.swing.JDialog[] made = new javax.swing.JDialog[3];
            SwingUtilities.invokeAndWait(() -> {
                Scaling.set(percent);
                made[0] = ColourDialog.create(new JLabel(), new DrawingBoard(null));
                JPanel form = new JPanel(new GridLayout(0, 1, 10, 10));
                form.setBorder(BorderFactory.createEmptyBorder(20, 20, 20, 20));
                for (int i = 0; i < 6; i++) {
                    form.add(new JLabel("Row " + i));
                }
                made[1] = new javax.swing.JOptionPane(form).createDialog("Test");
                made[2] = new javax.swing.JOptionPane("Delete the preset \"Quick Flips (Low Risk)\"?",
                        javax.swing.JOptionPane.QUESTION_MESSAGE).createDialog("Text");
            });
            SwingUtilities.invokeAndWait(() -> {});  // whatever is scaled later has been
            SwingUtilities.invokeAndWait(() -> {
                for (javax.swing.JDialog dialog : made) {
                    check(ClosingFlash.off(dialog), "Windows closes a dialog without a fade");
                    java.awt.Dimension has = dialog.getContentPane().getSize(), needs = dialog.getContentPane().getPreferredSize();
                    check(has.width >= needs.width && has.height >= needs.height,
                            dialog.getTitle() + " fits at " + percent + "%: " + has + ", needs " + needs);
                    dialog.dispose();
                }
            });
        }
    }

    private static boolean still(java.awt.Component c) {
        if (c instanceof javax.swing.JTextArea area && !area.isEditable()) {
            return ((javax.swing.text.DefaultCaret) area.getCaret()).getUpdatePolicy() == javax.swing.text.DefaultCaret.NEVER_UPDATE;
        }
        return !(c instanceof java.awt.Container all) || Arrays.stream(all.getComponents()).allMatch(ScalingTests::still);
    }

    /** Milliseconds the Swing thread is busy with it, laying out included. */
    private static long change(AppWindow window, int percent) {
        long start = System.nanoTime();
        Scaling.set(percent);
        window.frame.validate();
        long took = (System.nanoTime() - start) / 1_000_000;
        layout(window.frame);
        return took;
    }

    private static boolean said(Component c, String text) {
        if (c instanceof JLabel label && label.getText().contains(text)) {
            return true;
        }
        return c instanceof Container container && Arrays.stream(container.getComponents()).anyMatch(child -> said(child, text));
    }

    private static void layout(Component c) {
        c.doLayout();
        if (c instanceof Container container) {
            for (Component child : container.getComponents()) {
                layout(child);
            }
        }
    }

    private static List<Integer> widths(JTable table) {
        List<Integer> widths = new ArrayList<>();
        for (int i = 0; i < table.getColumnCount(); i++) {
            widths.add(table.getColumnModel().getColumn(i).getWidth());
        }
        return widths;
    }

    /** Every size the app can set, of every component of its own. */
    private static List<String> sizes(Component c, List<String> into) {
        if (c instanceof JComponent own) {
            StringBuilder text = new StringBuilder(c.getClass().getName());
            if (own.isPreferredSizeSet()) {
                text.append(" preferred ").append(own.getPreferredSize());
            }
            if (own.isMinimumSizeSet()) {
                text.append(" minimum ").append(own.getMinimumSize());
            }
            if (own.isMaximumSizeSet()) {
                text.append(" maximum ").append(own.getMaximumSize());
            }
            if (own.getBorder() != null) {
                text.append(" insets ").append(own.getInsets());
            }
            LayoutManager layout = own.getLayout();
            if (layout instanceof BorderLayout l) {
                text.append(" gaps ").append(l.getHgap()).append(',').append(l.getVgap());
            } else if (layout instanceof FlowLayout l) {
                text.append(" gaps ").append(l.getHgap()).append(',').append(l.getVgap());
            } else if (layout instanceof GridLayout l) {
                text.append(" gaps ").append(l.getHgap()).append(',').append(l.getVgap());
            }
            if (c.getParent() != null && c.getParent().getLayout() instanceof GridBagLayout bag) {
                text.append(" cell ").append(bag.getConstraints(c).insets);
            }
            if (c instanceof JTable table) {
                text.append(" row ").append(table.getRowHeight());
            }
            if (c.getFont() != null) {
                text.append(" font ").append(c.getFont().getSize()).append(c.getFont().isBold() ? " bold" : "");
            }
            into.add(text.toString());
        }
        // what the look and feel builds anew at every change is not compared
        if (c instanceof JScrollPane scroll) {
            sizes(scroll.getViewport(), into);
        } else if (c instanceof Container container && !(c instanceof javax.swing.JComboBox || c instanceof javax.swing.JSpinner
                || c instanceof javax.swing.text.JTextComponent || c instanceof javax.swing.CellRendererPane
                || c instanceof javax.swing.table.JTableHeader || c instanceof javax.swing.JTabbedPane)) {
            for (Component child : container.getComponents()) {
                sizes(child, into);
            }
        }
        if (c instanceof javax.swing.JTabbedPane tabs) {
            for (int i = 0; i < tabs.getTabCount(); i++) {
                sizes(tabs.getComponentAt(i), into);
            }
        }
        return into;
    }
}
