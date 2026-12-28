package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.AccountSync;
import bond.ryurexflipper.gui.core.AccountSync.Change;
import bond.ryurexflipper.gui.core.AccountSync.Move;
import bond.ryurexflipper.gui.core.AccountSync.Plan;
import bond.ryurexflipper.gui.core.AccountSync.Price;
import bond.ryurexflipper.gui.core.AccountSync.What;
import com.formdev.flatlaf.FlatClientProperties;
import java.awt.BorderLayout;
import java.awt.Dimension;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.util.Comparator;
import javax.swing.*;

/** What a sync would change, before it is done. */
final class SyncDialog {
    private SyncDialog() {}

    static boolean confirm(App app, Plan plan) {
        String[] options = {"Sync", "Cancel"};
        return JOptionPane.showOptionDialog(SwingUtilities.getWindowAncestor(app.messages), panel(plan),
                "Sync with your account", JOptionPane.DEFAULT_OPTION, JOptionPane.PLAIN_MESSAGE, null, options,
                options[1]) == 0;
    }

    static JPanel panel(Plan plan) {
        JPanel counts = new JPanel(new GridBagLayout());
        String[] head = {"", "To account", "To this computer", "Removed from account", "Removed here"};
        Move[] moves = {Move.PUSH, Move.PULL, Move.REMOVE_THERE, Move.REMOVE_HERE};
        String[] names = {"Favorites", "Blocked items", "Alerts"};
        for (int column = 0; column < head.length; column++) {
            cell(counts, new JLabel(head[column]), column, 0);
        }
        for (What what : What.values()) {
            cell(counts, new JLabel(names[what.ordinal()]), 0, what.ordinal() + 1);
            for (int column = 0; column < moves.length; column++) {
                JLabel number = new JLabel(Fmt.gp(plan.count(what, moves[column])));
                number.putClientProperty(FlatClientProperties.STYLE, "font: bold");
                cell(counts, number, column + 1, what.ordinal() + 1);
            }
        }

        Box top = Box.createVerticalBox();
        if (plan.tooMany()) {
            top.add(line("Careful: this removes a large part of a list, or all of it. Check the names below."));
            top.add(Box.createVerticalStrut(8));
        }
        counts.setAlignmentX(0);
        top.add(counts);
        top.add(Box.createVerticalStrut(8));
        if (plan.keptHere() > 0) {
            top.add(line("Alerts that stay on this computer only: " + plan.keptHere()));
            top.add(line("(two prices, several for one item, or the account has a margin alert for it)"));
        }
        if (plan.count(Move.DIFFER) > 0) {
            top.add(line("Alerts that differ and are left as they are on both sides: " + plan.count(Move.DIFFER)));
        }
        if (plan.unknownNames() > 0) {
            top.add(line("Account favorites this app does not know, left alone: " + plan.unknownNames()));
        }

        DefaultListModel<String> rows = new DefaultListModel<>();
        // removals first: they are what matters most to check
        plan.changes().stream().sorted(Comparator.comparingInt((Change c) -> order(c.move())).thenComparing(Change::what)
                .thenComparing(Change::name, String.CASE_INSENSITIVE_ORDER)).forEach(c -> rows.addElement(describe(c)));
        if (rows.isEmpty()) {
            rows.addElement("Both sides are the same: nothing to change now.");
        }
        JList<String> list = new JList<>(rows);
        list.setCellRenderer(new DefaultListCellRenderer() {
            @Override public java.awt.Component getListCellRendererComponent(JList<?> l, Object value, int i, boolean sel, boolean focus) {
                putClientProperty("html.disable", true);
                return super.getListCellRendererComponent(l, value, i, sel, focus);
            }
        });
        list.setVisibleRowCount(10);
        JScrollPane scroll = new JScrollPane(list);
        scroll.setPreferredSize(new Dimension(640, 220));

        JPanel panel = new JPanel(new BorderLayout(0, 10));
        panel.add(top, BorderLayout.NORTH);
        panel.add(scroll);
        panel.add(new JLabel("Alerts synced to the account also show up on the website and in the RuneLite plugin."),
                BorderLayout.SOUTH);
        return panel;
    }

    private static int order(Move move) {
        return switch (move) {
            case REMOVE_THERE -> 0;
            case REMOVE_HERE -> 1;
            case DIFFER -> 2;
            case PUSH -> 3;
            default -> 4;
        };
    }

    static String describe(Change c) {
        String kind = c.what() == What.FAVORITES ? "favorite" : c.what() == What.BLOCKED ? "blocked item" : "alert";
        String text = switch (c.move()) {
            case PUSH -> "To account";
            case PULL -> "To this computer";
            case REMOVE_THERE -> "Remove from account";
            case REMOVE_HERE -> "Remove here";
            default -> "Differs, left as it is";
        } + ", " + kind + ": " + c.name();
        if (c.what() == What.ALERTS) {
            text += switch (c.move()) {
                case PUSH, REMOVE_HERE -> " (" + price(c.here()) + ")";
                case PULL, REMOVE_THERE -> " (" + price(c.there()) + ")";
                default -> " (here " + price(c.here()) + ", account " + price(c.there()) + ")";
            };
        }
        return text;
    }

    private static String price(Price price) {
        return (price.kind().equals("buy_below") ? "buy at or below " : "sell at or above ") + Fmt.gp(price.value());
    }

    private static JLabel line(String text) {
        JLabel label = new JLabel(text);
        label.setAlignmentX(0);
        return label;
    }

    private static void cell(JPanel grid, JLabel label, int column, int row) {
        GridBagConstraints c = new GridBagConstraints();
        label.setBorder(BorderFactory.createEmptyBorder(0, 0, 0, 2));  // or the last letter is cut at some scalings
        c.gridx = column;
        c.gridy = row;
        c.anchor = column == 0 ? GridBagConstraints.WEST : GridBagConstraints.EAST;
        c.weightx = column == 0 ? 1 : 0;
        c.insets = new Insets(2, 0, 2, column == 4 ? 0 : 18);
        grid.add(label, c);
    }
}
