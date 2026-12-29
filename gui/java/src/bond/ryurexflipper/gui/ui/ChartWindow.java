package bond.ryurexflipper.gui.ui;

import com.formdev.flatlaf.FlatClientProperties;
import java.awt.BorderLayout;
import java.awt.Component;
import java.awt.Dimension;
import java.awt.GraphicsEnvironment;
import java.awt.Rectangle;
import java.awt.Window;
import java.awt.event.WindowAdapter;
import java.awt.event.WindowEvent;
import java.util.List;
import javax.swing.*;

/** A chart in a window of its own. It follows the item and the drawings of the chart it was opened from. */
final class ChartWindow {
    final JFrame frame = new JFrame();
    final PriceChart chart;
    private final JLabel name = new JLabel();
    private final JLabel note = new JLabel();

    ChartWindow(DrawingBoard board, JComponent ranges, Component near, Runnable onClose) {
        chart = new PriceChart(board);
        name.putClientProperty(FlatClientProperties.STYLE, "font: bold +6");
        name.putClientProperty("html.disable", true);
        name.setIconTextGap(10);
        name.setMinimumSize(new Dimension(50, 32));
        note.putClientProperty("html.disable", true);
        note.setMinimumSize(new Dimension(10, 10));
        note.setVisible(false);

        ChartTools tools = new ChartTools(chart, null);
        JPanel top = new JPanel(new BorderLayout(0, 10));
        top.add(name, BorderLayout.NORTH);
        top.add(ChartPane.row(ranges, tools));
        JPanel body = new JPanel(new BorderLayout(0, 2));
        body.add(ChartPane.beside(tools, chart));
        body.add(note, BorderLayout.SOUTH);
        JPanel root = new JPanel(new BorderLayout(0, 10));
        root.setBorder(BorderFactory.createEmptyBorder(12, 14, 12, 14));
        root.add(top, BorderLayout.NORTH);
        root.add(body);
        frame.setContentPane(root);
        frame.setIconImages(List.of(Notifier.icon(16), Notifier.icon(32), Notifier.icon(64)));
        frame.setDefaultCloseOperation(WindowConstants.DISPOSE_ON_CLOSE);
        frame.addWindowListener(new WindowAdapter() {
            @Override public void windowClosing(WindowEvent e) { onClose.run(); }
        });
        Scaling.apply(frame);  // the factor of the main window; this window keeps its own size
        Rectangle screen = GraphicsEnvironment.getLocalGraphicsEnvironment().getMaximumWindowBounds();
        frame.setMinimumSize(new Dimension(720, 420));
        frame.setSize(Math.min(1200, screen.width), Math.min(760, screen.height));
        frame.setLocationRelativeTo(near instanceof Window window ? window : SwingUtilities.getWindowAncestor(near));
    }

    void item(int id, String text) {
        frame.setTitle(text.isEmpty() ? "Price chart" : text + " - price chart");
        name.setText(text.isEmpty() ? "No item selected" : text);
        name.setIcon(id > 0 ? ItemIcons.icon(id, 32) : null);
        chart.itemName(text);
    }

    void note(String text) {
        note.setText(text);
        note.setToolTipText(text == null || text.isEmpty() ? null : text);
        note.setVisible(text != null && !text.isEmpty());
        note.setForeground(Theme.muted());
    }
}
