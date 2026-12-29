package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Model.Filters;
import bond.ryurexflipper.gui.core.Model.World;
import bond.ryurexflipper.gui.core.Presets;
import com.formdev.flatlaf.FlatClientProperties;
import java.awt.BorderLayout;
import java.awt.Component;
import java.awt.Container;
import java.awt.Dimension;
import java.awt.LayoutManager;
import java.text.DecimalFormat;
import java.util.LinkedHashMap;
import java.util.Map;
import javax.swing.*;
import javax.swing.event.DocumentEvent;
import javax.swing.event.DocumentListener;

/**
 * The controls of the Flipping tab: this panel with the filters goes below the table, top goes above it, and refresh
 * goes into the chart's row of times. It keeps the settings in step with what its controls show.
 */
final class FilterBar extends JPanel {
    private static final int CONTROL = 32;
    final JPanel top;
    final JTextField search = new JTextField();
    private final App app;
    private final Prices prices;
    private final Runnable changed;
    private final JComboBox<String> preset = new JComboBox<>();
    private final JSpinner bank = spinner(100_000, 10, "0.###");
    private final JSpinner minProfit = spinner(10_000_000, 25, "0.###");
    private final JSpinner minRoi = spinner(1000, 0.5, "0.##");
    private final JComboBox<Integer> age = new JComboBox<>(new Integer[] {10, 30, 60, 360, 1440});
    private final JButton delete = new JButton("Delete");
    private final JToggleButton main = new JToggleButton("Main game");
    private final JToggleButton hardcore = new JToggleButton("Hardcore");
    final JButton refresh = new JButton("Refresh");
    private final JCheckBox auto = new JCheckBox("Auto-refresh");
    final JCheckBox allColumns = new JCheckBox("All columns");
    final JButton export = new JButton("Export CSV");
    final JButton filters = new JButton("Filters...");  // the tab opens the dialog: it knows the columns
    private Map<String, Filters> presets = new LinkedHashMap<>();
    private boolean syncing;

    FilterBar(App app, Prices prices, Runnable changed) {
        super(new BorderLayout());
        this.app = app;
        this.prices = prices;
        this.changed = changed;

        search.putClientProperty(FlatClientProperties.PLACEHOLDER_TEXT, "Search items (Ctrl+F)");
        search.putClientProperty(FlatClientProperties.TEXT_FIELD_SHOW_CLEAR_BUTTON, true);
        search.setPreferredSize(new Dimension(130, CONTROL));
        search.getDocument().addDocumentListener(new DocumentListener() {
            @Override public void insertUpdate(DocumentEvent e) { changed.run(); }
            @Override public void removeUpdate(DocumentEvent e) { changed.run(); }
            @Override public void changedUpdate(DocumentEvent e) { changed.run(); }
        });
        preset.setPrototypeDisplayValue("Big Value Items (10M+)");
        preset.setRenderer(new DefaultListCellRenderer() {
            @Override public Component getListCellRendererComponent(JList<?> list, Object value, int index, boolean sel, boolean focus) {
                super.getListCellRendererComponent(list, value, index, sel, focus);
                if (index < 0 && changedPreset()) {
                    setText(value + " (changed)");
                }
                return this;
            }
        });
        age.setRenderer(new DefaultListCellRenderer() {
            @Override public Component getListCellRendererComponent(JList<?> list, Object value, int index, boolean sel, boolean focus) {
                super.getListCellRendererComponent(list, value, index, sel, focus);
                int m = value == null ? 0 : (Integer) value;
                setText(m == 60 ? "1 hour" : m == 360 ? "6 hours" : m == 1440 ? "1 day" : m + " min");
                return this;
            }
        });

        JButton save = new JButton("Save");
        save.setToolTipText("Save the filters as a preset");
        delete.setToolTipText("Delete this preset");
        ButtonGroup worlds = new ButtonGroup();
        worlds.add(main);
        worlds.add(hardcore);
        refresh.setToolTipText("F5");

        JPanel find = new JPanel(new BorderLayout(14, 0));
        find.add(search);
        find.add(group("Preset", preset, save, delete), BorderLayout.EAST);
        top = row(find, groups(group("Traded within", age), group(null, filters)));
        add(row(groups(group("Bank (M)", bank), group("Min profit (K)", minProfit), group("Min ROI %", minRoi),
                group(null, auto), group(null, allColumns), group(null, export)), group(null, main, hardcore)));

        preset.addActionListener(e -> choosePreset());
        bank.addChangeListener(e -> edit(f -> copy(f, Math.round(number(bank) * 1_000_000), f.maxAgeMinutes(), f.minEstProfit(), f.minRoi())));
        minProfit.addChangeListener(e -> edit(f -> copy(f, f.bank(), f.maxAgeMinutes(),
                number(minProfit) == 0 ? null : Math.round(number(minProfit) * 1000), f.minRoi())));
        minRoi.addChangeListener(e -> edit(f -> copy(f, f.bank(), f.maxAgeMinutes(), f.minEstProfit(),
                number(minRoi) == 0 ? null : number(minRoi))));
        age.addActionListener(e -> edit(f -> copy(f, f.bank(), (Integer) age.getSelectedItem(), f.minEstProfit(), f.minRoi())));
        save.addActionListener(e -> savePreset());
        delete.addActionListener(e -> deletePreset());
        main.addActionListener(e -> prices.switchWorld(World.MAIN));
        hardcore.addActionListener(e -> prices.switchWorld(World.HC));
        refresh.addActionListener(e -> prices.load(true));
        auto.addActionListener(e -> {
            app.update(d -> d.autoRefresh = auto.isSelected());
            prices.stateChanged();
        });
        sync();
    }

    /** Shows what the settings say. */
    void sync() {
        syncing = true;
        try {
            presets = new LinkedHashMap<>(Presets.builtin());
            presets.putAll(app.settings().customPresets());
            DefaultComboBoxModel<String> names = new DefaultComboBoxModel<>();
            names.addElement(Presets.CUSTOM);
            presets.keySet().stream().filter(n -> !n.equals(Presets.CUSTOM)).forEach(names::addElement);
            preset.setModel(names);
            String active = app.settings().activePreset();
            preset.setSelectedItem(presets.containsKey(active) ? active : Presets.CUSTOM);
            Filters f = app.settings().filters();
            bank.setValue(f.bank() / 1_000_000.0);
            minProfit.setValue(f.minEstProfit() == null ? 0.0 : f.minEstProfit() / 1000.0);
            minRoi.setValue(f.minRoi() == null ? 0.0 : f.minRoi());
            if (((DefaultComboBoxModel<Integer>) age.getModel()).getIndexOf(f.maxAgeMinutes()) < 0) {
                age.addItem(f.maxAgeMinutes());
            }
            age.setSelectedItem(f.maxAgeMinutes());
            (app.settings().world() == World.MAIN ? main : hardcore).setSelected(true);
            auto.setSelected(app.settings().autoRefresh());
            allColumns.setSelected(app.settings().allColumns());
            delete.setEnabled(app.settings().customPresets().containsKey((String) preset.getSelectedItem()));
        } finally {
            syncing = false;
        }
        preset.repaint();
    }

    void loading(boolean busy) {
        refresh.setEnabled(!busy);
    }

    private boolean changedPreset() {
        Filters saved = presets.get(app.settings().activePreset());
        return saved != null && !app.settings().activePreset().equals(Presets.CUSTOM) && !saved.equals(app.settings().filters());
    }

    private interface Edit { Filters apply(Filters f); }

    private void edit(Edit change) {
        if (!syncing) {
            app.update(d -> d.filters = change.apply(d.filters));
            preset.repaint();
            changed.run();
        }
    }

    void apply(Filters filters) {
        app.update(d -> d.filters = filters);
        sync();
        changed.run();
    }

    private void choosePreset() {
        String name = (String) preset.getSelectedItem();
        if (syncing || name == null) {
            return;
        }
        Filters usual = Presets.defaults();
        // "Custom" clears the limits, but how much money there is does not change with it
        Filters filters = !name.equals(Presets.CUSTOM) ? presets.get(name)
                : copy(usual, app.settings().filters().bank(), usual.maxAgeMinutes(), usual.minEstProfit(), usual.minRoi());
        app.update(d -> d.activePreset = name);
        apply(filters);
    }

    void savePreset() {
        String active = app.settings().activePreset();
        String suggestion = app.settings().customPresets().containsKey(active) ? active : "";
        Object answer = JOptionPane.showInputDialog(SwingUtilities.getWindowAncestor(this), "Name of the preset", "Save preset",
                JOptionPane.PLAIN_MESSAGE, null, null, suggestion);
        String name = answer == null ? "" : answer.toString().trim();
        if (name.isEmpty()) {
            return;
        }
        if (name.equalsIgnoreCase(Presets.CUSTOM) || Presets.builtin().containsKey(name)) {
            app.messages.post("\"" + name + "\" is a built-in preset. Choose another name.");
            return;
        }
        app.update(d -> {
            d.customPresets.put(name, d.filters);
            d.activePreset = name;
        });
        sync();
    }

    void deletePreset() {
        String name = (String) preset.getSelectedItem();
        if (JOptionPane.showConfirmDialog(SwingUtilities.getWindowAncestor(this), "Delete the preset \"" + name + "\"?",
                "Delete preset", JOptionPane.OK_CANCEL_OPTION) != JOptionPane.OK_OPTION) {
            return;
        }
        app.update(d -> {
            d.customPresets.remove(name);
            d.activePreset = Presets.CUSTOM;
        });
        sync();
        changed.run();  // the filters stay, but without a preset the scan is no longer loosened
    }

    private static Filters copy(Filters f, long bank, int age, Long minEstProfit, Double minRoi) {
        return new Filters(bank, f.aggressiveness(), age, f.useTax(), f.minBuy(), f.maxBuy(), f.minSell(), f.maxSell(),
                f.minProfitUnit(), f.maxProfitUnit(), minEstProfit, f.maxEstProfit(), minRoi, f.maxRoi(),
                f.minDailyVolume(), f.maxDailyVolume(), f.minQty(), f.maxQty());
    }

    private static JSpinner spinner(double max, double step, String pattern) {
        JSpinner s = new JSpinner(new SpinnerNumberModel(0.0, 0.0, max, step));
        JSpinner.NumberEditor editor = new JSpinner.NumberEditor(s, pattern);
        DecimalFormat format = editor.getFormat();
        format.setGroupingUsed(false);
        s.setEditor(editor);
        ((javax.swing.text.DefaultFormatter) editor.getTextField().getFormatter()).setCommitsOnValidEdit(true);
        s.setPreferredSize(new Dimension(72, CONTROL));
        return s;
    }

    private static double number(JSpinner s) {
        return ((Number) s.getValue()).doubleValue();
    }

    /** The left part takes the room that is left; the right part keeps its place at the edge. */
    private static JPanel row(JPanel left, JPanel right) {
        JPanel row = new JPanel(new BorderLayout(14, 0));
        row.add(left);
        row.add(right, BorderLayout.EAST);
        return row;
    }

    private static JPanel groups(JPanel... parts) {
        JPanel panel = new JPanel(new Line(11));
        for (JPanel part : parts) {
            panel.add(part);
        }
        return panel;
    }

    private static JPanel group(String label, JComponent... fields) {
        JPanel panel = new JPanel(new Line(6));
        if (label != null) {
            JLabel text = new JLabel(label);
            text.setLabelFor(fields[0]);
            panel.add(text);
        }
        for (JComponent field : fields) {
            panel.add(field);
        }
        return panel;
    }

    /** Controls next to each other, each as wide as it asks for and all equally high. */
    private record Line(int gap) implements LayoutManager {
        @Override public void addLayoutComponent(String name, Component c) {}
        @Override public void removeLayoutComponent(Component c) {}
        /** Texts get a little extra: with display scaling they can be a few pixels wider than they ask for. */
        private static int width(Component c) {
            int extra = c instanceof JLabel ? 3 : c instanceof AbstractButton ? 5 : 0;
            return c.getPreferredSize().width + Scaling.px(extra);
        }

        @Override public Dimension minimumLayoutSize(Container panel) { return preferredLayoutSize(panel); }

        @Override public Dimension preferredLayoutSize(Container panel) {
            int between = Scaling.px(gap), width = -between;
            for (Component c : panel.getComponents()) {
                width += width(c) + between;
            }
            return new Dimension(Math.max(0, width), Scaling.px(CONTROL));
        }

        @Override public void layoutContainer(Container panel) {
            int x = 0;
            for (Component c : panel.getComponents()) {
                int width = width(c);
                c.setBounds(x, 0, width, panel.getHeight());
                x += width + Scaling.px(gap);
            }
        }
    }
}
