package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.ChartStyle;
import bond.ryurexflipper.gui.core.ChartStyle.Part;
import com.formdev.flatlaf.FlatClientProperties;
import java.awt.BorderLayout;
import java.awt.Color;
import java.awt.Component;
import java.awt.Dialog;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.util.function.Consumer;
import java.util.function.Supplier;
import javax.swing.*;

/** The colours of the charts. With a drawing selected, the drawing colour is that of the selected one. */
final class ColourDialog {
    private ColourDialog() {}

    static void show(Component near, DrawingBoard board) {
        JDialog dialog = new JDialog(SwingUtilities.getWindowAncestor(near), "Chart colours", Dialog.ModalityType.APPLICATION_MODAL);
        dialog.setDefaultCloseOperation(WindowConstants.DISPOSE_ON_CLOSE);
        JPanel content = panel(board, dialog::dispose);
        dialog.setContentPane(content);
        dialog.getRootPane().registerKeyboardAction(e -> dialog.dispose(), KeyStroke.getKeyStroke("ESCAPE"),
                JComponent.WHEN_IN_FOCUSED_WINDOW);
        dialog.pack();
        dialog.setResizable(false);
        dialog.setLocationRelativeTo(near);
        dialog.setVisible(true);
    }

    /** The rows of the dialog. */
    static JPanel panel(DrawingBoard board, Runnable close) {
        ChartStyle style = ChartStyle.shared();
        int selected = board.selected();
        boolean one = selected >= 0 && selected < board.drawings().size();
        JPanel rows = new JPanel(new GridBagLayout());
        heading(rows, 0, 0, "Prices and volume");
        String[] prices = {"Sell line", "Buy line", "Average line", "Live price line", "Sell volume", "Buy volume"};
        Part[] priceParts = {Part.SELL, Part.BUY, Part.AVERAGE, Part.LIVE, Part.SELL_VOLUME, Part.BUY_VOLUME};
        for (int i = 0; i < prices.length; i++) {
            row(rows, 0, 1 + i, prices[i], style, priceParts[i]);
        }
        row(rows, 0, 7, one ? "Selected drawing" : "New drawings",
                () -> pick(one ? board.drawings().get(selected).color() : style.colour(Part.DRAWING), DrawingLayer.color()),
                rgb -> {
                    if (one) {
                        board.select(selected);
                        board.recolor(rgb);
                    } else {
                        style.colour(Part.DRAWING, rgb);
                    }
                });
        group(rows, 0, 8, "Trend and support", style, new String[] {"Sell trend", "Buy trend", "Support", "Resistance",
            "Supertrend up", "Supertrend down"}, Part.TREND_SELL, Part.TREND_BUY, Part.SUPPORT, Part.RESISTANCE,
                Part.SUPERTREND_UP, Part.SUPERTREND_DOWN);
        group(rows, 1, 0, "Indicators", style, new String[] {"SMA", "EMA", "Bollinger Bands", "VWAP", "Donchian high",
            "Donchian low"}, Part.SMA, Part.EMA, Part.BOLLINGER, Part.VWAP, Part.DONCHIAN_HIGH, Part.DONCHIAN_LOW);
        group(rows, 1, 8, "Below the prices", style, new String[] {"RSI", "Spread %", "Net margin, profit", "Net margin, loss"},
                Part.RSI, Part.SPREAD, Part.NET_UP, Part.NET_DOWN);
        JButton all = new JButton("Reset all");
        all.setToolTipText("The colours of the theme again. Drawings keep their own colour");
        all.addActionListener(e -> {
            style.resetColours();
            rows.repaint();
        });
        JButton done = new JButton("Close");
        done.addActionListener(e -> close.run());
        JPanel foot = new JPanel(new BorderLayout(24, 0));
        foot.add(all, BorderLayout.WEST);
        foot.add(done, BorderLayout.EAST);
        JPanel panel = new JPanel(new BorderLayout(0, 14));
        panel.setBorder(BorderFactory.createEmptyBorder(14, 16, 14, 16));
        panel.add(rows);
        panel.add(foot, BorderLayout.SOUTH);
        return panel;
    }

    private static Color pick(Integer rgb, Color usual) {
        return rgb == null ? usual : new Color(rgb);
    }

    private static void heading(JPanel rows, int column, int y, String text) {
        JLabel label = new JLabel(text);
        label.setForeground(Theme.muted());
        rows.add(label, new GridBagConstraints(column * 3, y, 3, 1, 0, 0, GridBagConstraints.WEST, GridBagConstraints.NONE,
                new Insets(y == 0 ? 0 : 8, column * 24, 2, 0), 0, 0));
    }

    private static void group(JPanel rows, int column, int y, String title, ChartStyle style, String[] names, Part... parts) {
        heading(rows, column, y, title);
        for (int i = 0; i < parts.length; i++) {
            row(rows, column, y + 1 + i, names[i], style, parts[i]);
        }
    }

    private static void row(JPanel rows, int column, int y, String name, ChartStyle style, Part part) {
        row(rows, column, y, name, () -> ChartIndicators.colour(style, part), rgb -> style.colour(part, rgb));
    }

    private static void row(JPanel rows, int column, int y, String name, Supplier<Color> now, Consumer<Integer> set) {
        JButton swatch = new JButton(new Swatch(now));
        swatch.setToolTipText("Pick a colour");
        swatch.getAccessibleContext().setAccessibleName(name + " colour");
        swatch.addActionListener(e -> {
            Color picked = JColorChooser.showDialog(swatch, name, now.get());
            if (picked != null) {
                set.accept(picked.getRGB() & 0xffffff);
                rows.repaint();
            }
        });
        JButton usual = new JButton("Default");
        usual.putClientProperty(FlatClientProperties.STYLE, "font: -1; margin: 1,6,1,6");
        usual.addActionListener(e -> {
            set.accept(null);
            rows.repaint();
        });
        Insets around = new Insets(2, 0, 2, 8);
        rows.add(swatch, new GridBagConstraints(column * 3, y, 1, 1, 0, 0, GridBagConstraints.WEST, GridBagConstraints.NONE, new Insets(2, column * 24, 2, 8), 0, 0));
        JLabel label = new JLabel(name);
        label.setBorder(BorderFactory.createEmptyBorder(0, 0, 0, 3));  // at 150% scaling a text can need a fraction more
        rows.add(label, new GridBagConstraints(column * 3 + 1, y, 1, 1, 1, 0, GridBagConstraints.WEST, GridBagConstraints.NONE, around, 0, 0));
        rows.add(usual, new GridBagConstraints(column * 3 + 2, y, 1, 1, 0, 0, GridBagConstraints.EAST, GridBagConstraints.NONE,
                new Insets(2, 8, 2, 0), 0, 0));
    }

    private record Swatch(Supplier<Color> colour) implements Icon {
        @Override public int getIconWidth() { return 28; }
        @Override public int getIconHeight() { return 16; }

        @Override public void paintIcon(Component c, Graphics graphics, int x, int y) {
            Graphics2D g = (Graphics2D) graphics.create();
            g.setColor(colour.get());
            g.fillRect(x, y, 28, 16);
            g.setColor(Theme.axis());
            g.drawRect(x, y, 27, 15);
            g.dispose();
        }
    }
}
