package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Model.Alert;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.PriceFeed;
import com.formdev.flatlaf.FlatClientProperties;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.List;
import java.util.Locale;
import javax.swing.*;

/** Add or edit one price or volume alert. */
final class AlertDialog {
    private AlertDialog() {}

    /** item may be null: then it is chosen in the dialog. */
    static void add(App app, Prices prices, Item item) {
        show(app, prices, item, null);
    }

    static void edit(App app, Prices prices, Alert alert) {
        show(app, prices, new Item(alert.id(), alert.name()), alert);
    }

    /** The same alert, even when the price check has counted a hit on it meanwhile. */
    static boolean same(Alert a, Alert b) {
        return a.key().equals(b.key()) && a.once() == b.once();
    }

    private static void show(App app, Prices prices, Item item, Alert old) {
        JLabel now = new JLabel(" "), traded = new JLabel(" ");
        PriceFeed.Market market = prices.market();
        List<Item> items = market == null ? List.of() : market.items();
        SuggestField search = new SuggestField(() -> items, chosen -> {
            now.setText(current(market, chosen));
            traded.setText(traded(market, chosen));
        });
        JTextField buy = new JTextField(old == null || old.buyBelow() == null ? "" : Fmt.gp(old.buyBelow()));
        JTextField sell = new JTextField(old == null || old.sellAbove() == null ? "" : Fmt.gp(old.sellAbove()));
        JTextField spike = new JTextField(old == null || old.spike() == null ? "" : Fmt.times(old.spike()));
        spike.setToolTipText("Leave empty for no volume alert. " + Fmt.times(Alert.USUAL_SPIKE) + " is a good start");
        JCheckBox once = new JCheckBox("Only once", old != null && old.once());
        String range = "Volume: a number from " + Fmt.times(Alert.LEAST_SPIKE) + " to " + Fmt.times(Alert.MOST_SPIKE) + ".";
        Form panel = new Form(range, "Now: buy 2,147,483,647, sell 2,147,483,647", "Latest full hour: 10,000,000 traded, usually 10,000,000");
        if (item == null) {
            panel.field("Item", search);
        } else {
            JLabel name = new JLabel(item.name());
            name.putClientProperty(FlatClientProperties.STYLE, "font: bold +2");
            panel.line(name);
            now.setText(current(market, item));
            traded.setText(traded(market, item));
        }
        panel.line(now);
        panel.line(traded);
        panel.field("Buy at or below (gp, or 500k / 1.5m)", buy);
        panel.field("Sell at or above", sell);
        panel.field("Volume in the latest full hour, times the usual (for example 5)", spike);
        panel.line(once);
        JLabel problem = new JLabel(" ");
        problem.setForeground(Theme.bad());
        panel.line(problem);

        Scaling.apply(panel);
        while (JOptionPane.showConfirmDialog(SwingUtilities.getWindowAncestor(app.messages), panel,
                old == null ? "Add alert" : "Edit alert", JOptionPane.OK_CANCEL_OPTION, JOptionPane.PLAIN_MESSAGE) == JOptionPane.OK_OPTION) {
            Item target = item != null ? item : search.exact();
            if (target == null) {
                problem.setText("Choose an item from the suggestions.");
                continue;
            }
            Long below, above;
            try {
                below = Fmt.amount(buy.getText());
                above = Fmt.amount(sell.getText());
            } catch (NumberFormatException e) {
                problem.setText("A price is not a number.");
                continue;
            }
            Double times;
            try {
                times = spike(spike.getText());
            } catch (NumberFormatException e) {
                problem.setText(range);
                continue;
            }
            if (below == null && above == null && times == null) {
                problem.setText("Fill in at least one price or the volume.");
                continue;
            }
            Alert result = new Alert(target.id(), target.name(), below, above, once.isSelected(), 0, false, times);
            app.update(d -> {
                for (int i = 0; old != null && i < d.alerts.size(); i++) {
                    if (same(d.alerts.get(i), old)) {
                        d.alerts.set(i, result);
                        return;
                    }
                }
                d.alerts.add(result);
            });
            app.listsChanged();
            prices.checkAlerts();
            return;
        }
    }

    /** Null when empty. A comma counts as a point, and "5x" as 5. */
    static Double spike(String text) {
        String s = text.trim().toLowerCase(Locale.ROOT).replace(',', '.');
        s = s.endsWith("x") ? s.substring(0, s.length() - 1).trim() : s;
        if (s.isEmpty()) {
            return null;
        }
        double value = new BigDecimal(s).setScale(2, RoundingMode.HALF_UP).doubleValue();
        if (value < Alert.LEAST_SPIKE || value > Alert.MOST_SPIKE) {
            throw new NumberFormatException(text);
        }
        return value;
    }

    private static String current(PriceFeed.Market market, Item item) {
        return market == null ? " " : "Now: buy " + Fmt.price(market.low(item.id())) + ", sell " + Fmt.price(market.high(item.id()));
    }

    private static String traded(PriceFeed.Market market, Item item) {
        return market == null ? " " : "Latest full hour: " + Fmt.gp(market.hourVolume(item.id())) + " traded, usually "
                + Fmt.gp(Math.round(market.usualHourVolume(item.id())));
    }
}
