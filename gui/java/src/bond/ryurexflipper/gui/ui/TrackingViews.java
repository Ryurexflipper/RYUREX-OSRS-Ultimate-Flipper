package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Tracking.Day;
import bond.ryurexflipper.gui.core.Tracking.ItemStat;
import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.Dimension;
import java.awt.FontMetrics;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.event.MouseEvent;
import java.awt.geom.Line2D;
import java.awt.geom.Path2D;
import java.awt.geom.Rectangle2D;
import java.util.List;
import javax.swing.JComponent;
import javax.swing.ToolTipManager;
import javax.swing.UIManager;

/** The two drawings of the Tracking tab, as on the website: profit over time and the best items. */
final class TrackingViews {
    private TrackingViews() {}

    private static Graphics2D smooth(Graphics graphics, JComponent on) {
        Graphics2D g = (Graphics2D) graphics.create();
        g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
        g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING, RenderingHints.VALUE_TEXT_ANTIALIAS_ON);
        g.setFont(on.getFont() != null ? on.getFont() : UIManager.getFont("Label.font"));
        return g;
    }

    private static Color faded(Color c, int alpha) {
        return new Color(c.getRed(), c.getGreen(), c.getBlue(), alpha);
    }

    /** Line: the running profit. Bars: the profit of each day. */
    static final class ProfitChart extends JComponent {
        private static final int PAD = 4;
        private List<Day> days = List.of();

        ProfitChart() {
            Scaling.font(this, java.awt.Font.PLAIN, 0);
            setPreferredSize(new Dimension(360, 150));
            ToolTipManager.sharedInstance().registerComponent(this);
        }

        void show(List<Day> daily) {
            days = daily;
            repaint();
        }

        private double x(int i) {
            return Scaling.px(PAD) + i * (getWidth() - 2.0 * Scaling.px(PAD)) / Math.max(1, days.size() - 1);
        }

        @Override public String getToolTipText(MouseEvent e) {
            if (days.size() < 2) {
                return null;
            }
            int i = (int) Math.round((e.getX() - Scaling.px(PAD)) * (days.size() - 1) / Math.max(1, getWidth() - 2.0 * Scaling.px(PAD)));
            Day d = days.get(Math.max(0, Math.min(days.size() - 1, i)));
            return TrackingTab.day(d.day()) + ": " + TrackingTab.signed(d.profit()) + " that day, "
                    + TrackingTab.signed(d.cumulative()) + " in total";
        }

        @Override protected void paintComponent(Graphics graphics) {
            Graphics2D g = smooth(graphics, this);
            FontMetrics fm = g.getFontMetrics();
            int width = getWidth(), height = getHeight();
            if (days.size() < 2) {
                g.setColor(Theme.muted());
                String text = "The chart needs flips on at least two different days.";
                g.drawString(text, Math.max(0, (width - fm.stringWidth(text)) / 2), height / 2);
                g.dispose();
                return;
            }
            long min = 0, max = 0, most = 1;
            for (Day d : days) {
                min = Math.min(min, d.cumulative());
                max = Math.max(max, d.cumulative());
                most = Math.max(most, Math.abs(d.profit()));
            }
            int line = fm.getHeight(), pad = Scaling.px(PAD);
            double top = Scaling.px(4), plot = Math.max(10, height - top - 2 * line - 2), bottom = top + plot;
            double range = Math.max(1, max - min), zero = bottom + min / range * plot;
            Color ink = days.get(days.size() - 1).cumulative() >= 0 ? Theme.good() : Theme.bad();

            Path2D path = new Path2D.Double(), area = new Path2D.Double();
            area.moveTo(x(0), zero);
            for (int i = 0; i < days.size(); i++) {
                double y = bottom - (days.get(i).cumulative() - min) / range * plot;
                if (i == 0) {
                    path.moveTo(x(i), y);
                } else {
                    path.lineTo(x(i), y);
                }
                area.lineTo(x(i), y);
            }
            area.lineTo(x(days.size() - 1), zero);
            area.closePath();
            g.setColor(faded(ink, 36));
            g.fill(area);

            double bar = Math.max(1, Math.min(Scaling.px(14), (width - 2.0 * pad) / days.size() - 2));
            for (int i = 0; i < days.size(); i++) {
                long p = days.get(i).profit();
                if (p != 0) {
                    double h = Math.max(1, Math.abs(p) / (double) most * plot * 0.16);
                    double left = Math.max(0, Math.min(width - bar, x(i) - bar / 2));
                    g.setColor(faded(p >= 0 ? Theme.good() : Theme.bad(), 140));
                    g.fill(new Rectangle2D.Double(left, bottom - h, bar, h));
                }
            }
            g.setColor(Theme.axis());
            g.setStroke(new BasicStroke(1f, BasicStroke.CAP_BUTT, BasicStroke.JOIN_ROUND, 1f, new float[] {4, 4}, 0));
            g.draw(new Line2D.Double(pad, zero, width - pad, zero));
            g.setColor(ink);
            g.setStroke(new BasicStroke(2f, BasicStroke.CAP_ROUND, BasicStroke.JOIN_ROUND));
            g.draw(path);

            g.setColor(Theme.muted());
            int dates = (int) bottom + fm.getAscent() + 1;
            String first = TrackingTab.day(days.get(0).day()), last = TrackingTab.day(days.get(days.size() - 1).day());
            g.drawString(first, pad, dates);
            g.drawString(last, width - pad - fm.stringWidth(last), dates);
            String caption = "Line: running profit after tax. Bars: per day. Lowest " + Fmt.gp(min) + " gp, highest " + Fmt.gp(max) + " gp.";
            if (fm.stringWidth(caption) > width - 2 * pad) {
                caption = "Lowest " + Fmt.brief(min, 4) + " gp, highest " + Fmt.brief(max, 4) + " gp.";
            }
            g.drawString(caption, pad, dates + line);
            g.dispose();
        }
    }

    /** The items with the most profit, as many as fit, at most eight. */
    static final class BestItems extends JComponent {
        private static final int MOST = 8, ROW = 22;
        private List<ItemStat> items = List.of();

        BestItems() {
            Scaling.font(this, java.awt.Font.PLAIN, 0);
            setPreferredSize(new Dimension(250, 150));
            ToolTipManager.sharedInstance().registerComponent(this);
        }

        void show(List<ItemStat> ranked) {
            items = ranked;
            repaint();
        }

        private int rows() {
            return Math.min(Math.min(MOST, items.size()), getHeight() / Scaling.px(ROW));
        }

        @Override public String getToolTipText(MouseEvent e) {
            int i = e.getY() / Scaling.px(ROW);
            if (i < 0 || i >= rows()) {
                return null;
            }
            ItemStat s = items.get(i);
            return (i + 1) + ". " + s.name() + ": " + Fmt.gp(s.flips()) + (s.flips() == 1 ? " flip, " : " flips, ")
                    + TrackingTab.signed(s.profit()) + ", ROI " + Fmt.roi(s.roi());
        }

        @Override protected void paintComponent(Graphics graphics) {
            Graphics2D g = smooth(graphics, this);
            FontMetrics fm = g.getFontMetrics();
            for (int i = 0; i < rows(); i++) {
                ItemStat s = items.get(i);
                int row = Scaling.px(ROW), y = i * row, base = y + (row - fm.getHeight()) / 2 + fm.getAscent();
                g.setColor(Theme.muted());
                String rank = String.valueOf(i + 1);
                g.drawString(rank, Scaling.px(12) - fm.stringWidth(rank), base);
                if (s.itemId() > 0) {
                    ItemIcons.icon(s.itemId(), 18).paintIcon(this, g, Scaling.px(18), y + (row - Scaling.px(18)) / 2);
                }
                String profit = (s.profit() > 0 ? "+" : "") + Fmt.brief(s.profit(), 4);
                int right = getWidth() - fm.stringWidth(profit);
                g.setColor(s.profit() > 0 ? Theme.good() : s.profit() < 0 ? Theme.bad() : Theme.ink());
                g.drawString(profit, right, base);
                String name = s.name() + "  " + s.flips() + "\u00d7";
                int room = right - Scaling.px(42) - Scaling.px(8);
                if (fm.stringWidth(name) > room) {
                    while (!name.isEmpty() && fm.stringWidth(name + "\u2026") > room) {
                        name = name.substring(0, name.length() - 1);
                    }
                    name += "\u2026";
                }
                g.setColor(Theme.ink());
                g.drawString(name, Scaling.px(42), base);
            }
            g.dispose();
        }
    }
}
