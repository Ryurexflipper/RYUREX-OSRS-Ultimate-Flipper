package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.ui.DrawingLayer.Tool;
import com.formdev.flatlaf.FlatClientProperties;
import java.awt.BasicStroke;
import java.awt.Component;
import java.awt.FlowLayout;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.geom.Ellipse2D;
import java.awt.geom.Path2D;
import java.awt.geom.Rectangle2D;
import java.util.EnumMap;
import java.util.Map;
import javax.swing.AbstractButton;
import javax.swing.Box;
import javax.swing.BoxLayout;
import javax.swing.ButtonGroup;
import javax.swing.Icon;
import javax.swing.JButton;
import javax.swing.JPanel;
import javax.swing.JToggleButton;

/** The small buttons of a chart: the drawing tools in a bar on its left, the view buttons beside the time ranges. */
final class ChartTools {
    /** What the mouse does, undo and delete, from top to bottom. */
    final JPanel side = new JPanel();
    /** The zoom, the indicators, the colours and the larger window. */
    final JPanel view = new JPanel(new FlowLayout(FlowLayout.LEFT, 0, 0));
    private final PriceChart chart;
    private final Map<Tool, JToggleButton> tools = new EnumMap<>(Tool.class);
    private final JButton undo, delete, clear, reset;

    /** larger: opens the larger window; null leaves that button out. */
    ChartTools(PriceChart chart, Runnable larger) {
        this.chart = chart;
        side.setLayout(new BoxLayout(side, BoxLayout.Y_AXIS));
        ButtonGroup group = new ButtonGroup();
        for (Tool tool : Tool.values()) {
            JToggleButton b = new JToggleButton();
            dress(b, tool.name(), switch (tool) {
                case MOVE -> "Move the chart, or a drawing. The mouse wheel zooms";
                case LINE -> "Draw a trend line";
                case LEVEL -> "Draw a price line";
                case BOX -> "Draw a rectangle";
                case MEASURE -> "Measure from a buy price to a sell price, after tax";
            });
            b.addActionListener(e -> {
                chart.tool(tool);
                chart.requestFocusInWindow();
            });
            group.add(b);
            tools.put(tool, b);
            side.add(b);
        }
        side.add(Box.createVerticalStrut(6));
        undo = button(side, "UNDO", "Undo (Ctrl+Z)", chart.board()::undo);
        delete = button(side, "DELETE", "Delete the selected drawing (Delete)", chart.board()::deleteSelected);
        clear = button(side, "CLEAR", "Remove all drawings of this item. Undo brings them back", chart.board()::clearAll);
        reset = button(view, "RESET", "Show the whole period (double click)", chart::resetView);
        button(view, "INDICATORS", "Indicators...", chart::chooseIndicators);
        button(view, "COLOURS", "Colours...", chart::chooseColours);
        if (larger != null) {
            button(view, "LARGER", "Larger chart in its own window", larger);
        }
        chart.onState(this::sync);
        sync();
    }

    private static JButton button(JPanel to, String shape, String tip, Runnable action) {
        JButton b = new JButton();
        dress(b, shape, tip);
        b.addActionListener(e -> action.run());
        to.add(b);
        return b;
    }

    private static void dress(AbstractButton b, String shape, String tip) {
        b.setIcon(new Shape(shape));
        b.setToolTipText(tip);
        b.getAccessibleContext().setAccessibleName(tip);
        b.putClientProperty(FlatClientProperties.BUTTON_TYPE, FlatClientProperties.BUTTON_TYPE_TOOLBAR_BUTTON);
        b.putClientProperty(FlatClientProperties.STYLE, "margin: 3,4,3,4");
    }

    private void sync() {
        tools.get(chart.tool()).setSelected(true);
        tools.forEach((tool, b) -> b.setEnabled(tool == Tool.MOVE || chart.hasData()));
        undo.setEnabled(chart.board().canUndo());
        delete.setEnabled(chart.board().selected() >= 0);
        clear.setEnabled(!chart.board().drawings().isEmpty());
        reset.setEnabled(chart.zoomed());
    }

    /** Line pictures in the colour of the text, 16 by 16. */
    private record Shape(String name) implements Icon {
        @Override public int getIconWidth() { return Scaling.px(16); }
        @Override public int getIconHeight() { return Scaling.px(16); }

        @Override public void paintIcon(Component c, Graphics graphics, int x, int y) {
            Graphics2D g = (Graphics2D) graphics.create();
            g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
            g.setRenderingHint(RenderingHints.KEY_STROKE_CONTROL, RenderingHints.VALUE_STROKE_PURE);
            g.translate(x, y);
            g.scale(Scaling.factor(), Scaling.factor());
            g.setColor(c.isEnabled() ? Theme.ink() : Theme.mix(Theme.surface(), Theme.ink(), 0.35));
            g.setStroke(new BasicStroke(1.5f, BasicStroke.CAP_ROUND, BasicStroke.JOIN_ROUND));
            switch (name) {
                case "MOVE" -> {
                    path(g, 8, 1.5, 8, 14.5);
                    path(g, 1.5, 8, 14.5, 8);
                    path(g, 6, 3.5, 8, 1.5, 10, 3.5);
                    path(g, 6, 12.5, 8, 14.5, 10, 12.5);
                    path(g, 3.5, 6, 1.5, 8, 3.5, 10);
                    path(g, 12.5, 6, 14.5, 8, 12.5, 10);
                }
                case "LINE" -> {
                    path(g, 4, 12, 12, 4);
                    g.draw(new Ellipse2D.Double(1, 11.5, 3.5, 3.5));
                    g.draw(new Ellipse2D.Double(11.5, 1, 3.5, 3.5));
                }
                case "LEVEL" -> {
                    path(g, 1, 8, 5.7, 8);
                    path(g, 10.3, 8, 15, 8);
                    g.draw(new Ellipse2D.Double(6, 6, 4, 4));
                }
                case "BOX" -> g.draw(new Rectangle2D.Double(1.5, 3.5, 13, 9));
                case "MEASURE" -> {
                    path(g, 1.5, 11, 11, 1.5, 14.5, 5, 5, 14.5, 1.5, 11);
                    path(g, 4, 8.5, 5.7, 10.2);
                    path(g, 6.4, 6.1, 8.1, 7.8);
                    path(g, 8.8, 3.7, 10.5, 5.4);
                }
                case "COLOURS" -> {
                    g.draw(new Ellipse2D.Double(1.5, 1.5, 13, 13));
                    g.fill(new Ellipse2D.Double(4, 5, 2.8, 2.8));
                    g.fill(new Ellipse2D.Double(8.2, 3.5, 2.8, 2.8));
                    g.fill(new Ellipse2D.Double(9.8, 8.2, 2.8, 2.8));
                }
                case "INDICATORS" -> path(g, 1.5, 9, 4.5, 9, 6.5, 2.5, 9.5, 13.5, 11.5, 7, 14.5, 7);
                case "UNDO" -> {
                    path(g, 5, 2.5, 2, 5.5, 5, 8.5);
                    Path2D p = new Path2D.Double();
                    p.moveTo(2, 5.5);
                    p.lineTo(9.5, 5.5);
                    p.curveTo(15.5, 5.5, 15.5, 13.5, 9.5, 13.5);
                    p.lineTo(5, 13.5);
                    g.draw(p);
                }
                case "DELETE" -> {
                    path(g, 2, 4, 14, 4);
                    path(g, 6, 4, 6, 1.8, 10, 1.8, 10, 4);
                    path(g, 3.5, 4, 4.3, 14.3, 11.7, 14.3, 12.5, 4);
                }
                case "CLEAR" -> {
                    path(g, 1.5, 10, 9, 2.5, 14, 7.5, 7.5, 14, 5.5, 14, 1.5, 10);
                    path(g, 5.2, 6.3, 10.2, 11.3);
                    path(g, 9, 14, 14.5, 14);
                }
                case "RESET" -> {
                    path(g, 1.5, 8, 14.5, 8);
                    path(g, 4.5, 5, 1.5, 8, 4.5, 11);
                    path(g, 11.5, 5, 14.5, 8, 11.5, 11);
                    path(g, 1.2, 2, 1.2, 14);
                    path(g, 14.8, 2, 14.8, 14);
                }
                default -> {
                    path(g, 9.5, 1.5, 14.5, 1.5, 14.5, 6.5);
                    path(g, 6.5, 14.5, 1.5, 14.5, 1.5, 9.5);
                    path(g, 14.5, 1.5, 9.5, 6.5);
                    path(g, 1.5, 14.5, 6.5, 9.5);
                }
            }
            g.dispose();
        }

        private static void path(Graphics2D g, double... xy) {
            Path2D p = new Path2D.Double();
            p.moveTo(xy[0], xy[1]);
            for (int i = 2; i < xy.length; i += 2) {
                p.lineTo(xy[i], xy[i + 1]);
            }
            g.draw(p);
        }
    }
}
