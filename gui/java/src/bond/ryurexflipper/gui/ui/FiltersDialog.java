package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Model.Filters;
import com.formdev.flatlaf.FlatClientProperties;
import java.awt.BorderLayout;
import java.awt.Component;
import java.awt.FlowLayout;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.GridLayout;
import java.awt.Insets;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.stream.Collectors;
import javax.swing.*;

/** The limits that are not in the toolbar, and which columns the table shows. */
final class FiltersDialog {
    private static final String[] ROWS = {"Buy price", "Sell price", "Profit each", "Est. profit", "ROI %", "Daily volume", "Quantity"};

    /** hidden: the columns not ticked, or null when no tick was changed. */
    record Choice(Filters filters, Set<String> hidden) {}

    final JPanel panel = new JPanel(new GridBagLayout());
    final List<JTextField> fields = new ArrayList<>();
    final List<JCheckBox> boxes = new ArrayList<>();  // one per column, in table order
    final JButton showAll = new JButton("Show all");
    private final Filters f;
    private final JSpinner aggressiveness;
    private final JCheckBox tax;
    private final JLabel problem = new JLabel("Blank means no limit. 500k and 1.5m work too.");
    private final Set<String> before;

    /** columns: all of the table, the name first; shown: those on screen. */
    FiltersDialog(Filters f, List<String> columns, List<String> shown) {
        this.f = f;
        Object[] now = {f.minBuy(), f.maxBuy(), f.minSell(), f.maxSell(), f.minProfitUnit(), f.maxProfitUnit(),
            f.minEstProfit(), f.maxEstProfit(), f.minRoi(), f.maxRoi(), f.minDailyVolume(), f.maxDailyVolume(), f.minQty(), f.maxQty()};
        put(panel, 1, 0, new JLabel("Minimum"));
        put(panel, 2, 0, new JLabel("Maximum"));
        for (int i = 0; i < now.length; i++) {
            JTextField field = new JTextField(now[i] == null ? "" : now[i].toString(), 11);
            fields.add(field);
            if (i % 2 == 0) {
                put(panel, 0, i / 2 + 1, new JLabel(ROWS[i / 2]));
            }
            put(panel, 1 + i % 2, i / 2 + 1, field);
        }
        aggressiveness = new JSpinner(new SpinnerNumberModel(Math.max(0, Math.min(1, f.aggressiveness())), 0.0, 1.0, 0.01));
        tax = new JCheckBox("Subtract Grand Exchange tax", f.useTax());
        put(panel, 0, 8, new JLabel("Aggressiveness"));
        put(panel, 1, 8, aggressiveness);
        GridBagConstraints two = at(1, 9);  // or it would make the Minimum fields wider than the others
        two.gridwidth = 2;
        panel.add(tax, two);
        JButton clear = new JButton("Clear limits");
        clear.addActionListener(e -> fields.forEach(x -> x.setText("")));
        put(panel, 0, 9, clear);
        GridBagConstraints wide = at(0, 10);
        wide.gridwidth = 3;
        panel.add(problem, wide);

        JPanel ticks = new JPanel(new GridLayout(0, 2, 8, 2));
        for (String title : columns) {
            JCheckBox box = new JCheckBox(title, shown.contains(title));
            box.setEnabled(!boxes.isEmpty());  // the name cannot be hidden
            boxes.add(box);
        }
        int rows = (boxes.size() + 1) / 2;
        for (int i = 0; i < rows; i++) {  // table order reads down, then on to the right
            ticks.add(boxes.get(i));
            ticks.add(i + rows < boxes.size() ? boxes.get(i + rows) : new JLabel());
        }
        showAll.addActionListener(e -> boxes.forEach(box -> box.setSelected(true)));
        JPanel side = new JPanel(new BorderLayout(0, 8));
        side.setBorder(BorderFactory.createCompoundBorder(BorderFactory.createEmptyBorder(0, 12, 0, 0),
                BorderFactory.createCompoundBorder(BorderFactory.createTitledBorder("Columns"),
                        BorderFactory.createEmptyBorder(4, 6, 6, 6))));
        side.add(ticks, BorderLayout.NORTH);
        JPanel under = new JPanel(new FlowLayout(FlowLayout.LEFT, 0, 0));
        under.add(showAll);
        side.add(under, BorderLayout.SOUTH);
        GridBagConstraints beside = at(3, 0);
        beside.gridheight = 11;
        beside.fill = GridBagConstraints.BOTH;
        panel.add(side, beside);
        before = hidden();
    }

    private Set<String> hidden() {
        return boxes.stream().filter(box -> !box.isSelected()).map(JCheckBox::getText).collect(Collectors.toSet());
    }

    /** What the dialog says now, or null when a limit is not a number; those are marked. */
    Choice choice() {
        Object[] v = new Object[fields.size()];
        boolean good = true;
        for (int i = 0; i < v.length; i++) {
            JTextField field = fields.get(i);
            field.putClientProperty(FlatClientProperties.OUTLINE, null);
            try {
                if (i == 8 || i == 9) {
                    String s = field.getText().trim().replace(',', '.');
                    v[i] = s.isEmpty() ? null : Double.valueOf(s);
                } else {
                    v[i] = Fmt.amount(field.getText());
                }
            } catch (NumberFormatException e) {
                field.putClientProperty(FlatClientProperties.OUTLINE, FlatClientProperties.OUTLINE_ERROR);
                good = false;
            }
        }
        if (!good) {
            problem.setForeground(Theme.bad());
            problem.setText("The marked fields are not a number.");
            return null;
        }
        Set<String> hidden = hidden();
        return new Choice(new Filters(f.bank(), ((Number) aggressiveness.getValue()).doubleValue(), f.maxAgeMinutes(), tax.isSelected(),
                (Long) v[0], (Long) v[1], (Long) v[2], (Long) v[3], (Long) v[4], (Long) v[5], (Long) v[6], (Long) v[7],
                (Double) v[8], (Double) v[9], (Long) v[10], (Long) v[11], (Long) v[12], (Long) v[13]),
                hidden.equals(before) ? null : hidden);
    }

    /** The new limits and columns, or null when cancelled. */
    static Choice show(Component parent, Filters f, List<String> columns, List<String> shown) {
        FiltersDialog dialog = new FiltersDialog(f, columns, shown);
        Scaling.apply(dialog.panel);
        while (JOptionPane.showConfirmDialog(SwingUtilities.getWindowAncestor(parent), dialog.panel, "Filters",
                JOptionPane.OK_CANCEL_OPTION, JOptionPane.PLAIN_MESSAGE) == JOptionPane.OK_OPTION) {
            Choice choice = dialog.choice();
            if (choice != null) {
                return choice;
            }
        }
        return null;
    }

    private static GridBagConstraints at(int x, int y) {
        GridBagConstraints c = new GridBagConstraints();
        c.gridx = x;
        c.gridy = y;
        c.insets = new Insets(3, 4, 3, 8);
        c.anchor = GridBagConstraints.WEST;
        c.fill = GridBagConstraints.HORIZONTAL;
        return c;
    }

    private static void put(JPanel panel, int x, int y, Component component) {
        panel.add(component, at(x, y));
    }
}
