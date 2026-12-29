package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.ChartStyle;
import bond.ryurexflipper.gui.core.Drawings;
import bond.ryurexflipper.gui.core.Drawings.Drawing;
import bond.ryurexflipper.gui.core.GeTax;
import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.FontMetrics;
import java.awt.Graphics2D;
import java.awt.Point;
import java.awt.Rectangle;
import java.awt.geom.Ellipse2D;
import java.awt.geom.Line2D;
import java.awt.geom.Rectangle2D;
import java.util.List;

/** Drawing on a chart: the chosen tool, what the mouse does with it, and the painting. */
final class DrawingLayer {
    /** MOVE drags the chart, or a drawing that is under the mouse. */
    enum Tool { MOVE, LINE, LEVEL, BOX, MEASURE }

    /** From pixels to time and price and back. */
    interface Plane {
        double x(double time);
        double y(double price);
        long time(double x);
        double price(double y);
        /** The part of the chart with prices. */
        Rectangle plot();
        /** Some items pay no tax. */
        String itemName();
    }

    private static final int NEAR = 6, CLICK = 4;

    private final Plane plane;
    private final DrawingBoard board;
    private final Runnable changed;
    private Tool tool = Tool.MOVE;
    /** Being drawn, or the last measurement; not on the board. */
    private Drawing open;
    private boolean drawing, measured;
    /** What the mouse holds: a drawing and one of its corners, or -1 for the whole of it. */
    private Drawing held;
    private int heldIndex, corner;
    private Point pressed;

    DrawingLayer(Plane plane, DrawingBoard board, Runnable changed) {
        this.plane = plane;
        this.board = board;
        this.changed = changed;
    }

    Tool tool() { return tool; }

    void tool(Tool next) {
        drop();
        tool = next;
        changed.run();
    }

    /** Forgets what is unfinished, for another item or range. */
    void drop() {
        open = null;
        drawing = false;
        measured = false;
        held = null;
        board.cancel();
    }

    /** Escape: first what is unfinished, then the tool, then the selection. */
    void escape() {
        if (open != null || held != null) {
            drop();
        } else if (tool != Tool.MOVE) {
            tool = Tool.MOVE;
        } else {
            board.select(-1);
        }
        changed.run();
    }

    /** False when the chart itself should be dragged. */
    boolean press(Point at) {
        pressed = at;
        if (tool == Tool.MOVE) {
            corner = -1;
            heldIndex = cornerAt(at) ? board.selected() : find(at);
            measured = false;
            open = null;
            board.select(heldIndex);
            held = heldIndex < 0 ? null : board.drawings().get(heldIndex);
            changed.run();
            return held != null;
        }
        if (drawing) {  // the second click of click, move, click
            stretch(at);
            finish();
            return true;
        }
        long time = plane.time(at.x);
        double price = plane.price(at.y);
        open = new Drawing(tool == Tool.LEVEL ? Drawings.LEVEL : tool == Tool.BOX ? Drawings.BOX : Drawings.LINE, time, price, time, price,
                tool == Tool.MEASURE ? null : ChartStyle.shared().colour(ChartStyle.Part.DRAWING));
        measured = tool == Tool.MEASURE;
        drawing = true;
        changed.run();
        return true;
    }

    /** With the button down, or on the way to the second click. */
    void drag(Point at) {
        if (drawing) {
            stretch(at);
            changed.run();
        } else if (held != null) {
            board.preview(heldIndex, corner >= 0 ? cornerTo(at) : shifted(at));
        }
    }

    void release(Point at) {
        if (held != null) {
            held = null;
            board.keep();
        } else if (drawing) {
            stretch(at);
            if (tool == Tool.LEVEL || at.distance(pressed) >= Scaling.px(CLICK)) {
                finish();
            }  // else it was a click: the next one sets the other end
        }
    }

    boolean unfinished() { return drawing; }

    private void stretch(Point at) {
        long time = plane.time(at.x);
        double price = plane.price(at.y);
        open = tool == Tool.LEVEL ? new Drawing(open.kind(), time, price, time, price, open.color())
                : new Drawing(open.kind(), open.t1(), open.p1(), time, price, open.color());
    }

    private void finish() {
        drawing = false;
        Drawing made = open;
        boolean point = tool != Tool.LEVEL && made.t1() == made.t2() && made.p1() == made.p2();
        if (tool != Tool.MEASURE || point) {
            open = null;
        }
        if (tool != Tool.MEASURE && !point) {
            board.add(made);
        }
        tool = Tool.MOVE;
        changed.run();
    }

    private Drawing shifted(Point at) {
        double dx = at.x - pressed.x, dy = at.y - pressed.y;
        double p1 = plane.price(plane.y(held.p1()) + dy), p2 = plane.price(plane.y(held.p2()) + dy);
        if (held.kind().equals(Drawings.LEVEL)) {
            return new Drawing(held.kind(), held.t1(), p1, held.t2(), p1, held.color());
        }
        long dt = Math.round((plane.time(plane.x(held.t1()) + dx) - held.t1()));
        return new Drawing(held.kind(), held.t1() + dt, p1, held.t2() + dt, p2, held.color());
    }

    /** Bit 0: the second time, bit 1: the second price. */
    private Drawing cornerTo(Point at) {
        long time = plane.time(at.x);
        double price = plane.price(at.y);
        boolean t2 = (corner & 1) != 0, p2 = (corner & 2) != 0;
        return new Drawing(held.kind(), t2 ? held.t1() : time, p2 ? held.p1() : price, t2 ? time : held.t2(), p2 ? price : held.p2(), held.color());
    }

    private static int[] corners(Drawing d) {
        return d.kind().equals(Drawings.LEVEL) ? new int[0] : d.kind().equals(Drawings.BOX) ? new int[] {0, 1, 2, 3} : new int[] {0, 3};
    }

    private Point cornerPoint(Drawing d, int which) {
        return new Point((int) Math.round(plane.x((which & 1) != 0 ? d.t2() : d.t1())),
                (int) Math.round(plane.y((which & 2) != 0 ? d.p2() : d.p1())));
    }

    private boolean cornerAt(Point at) {
        int index = board.selected();
        if (index >= 0 && index < board.drawings().size()) {
            for (int which : corners(board.drawings().get(index))) {
                if (cornerPoint(board.drawings().get(index), which).distance(at) <= Scaling.px(NEAR + 2)) {
                    corner = which;
                    return true;
                }
            }
        }
        return false;
    }

    /** The drawing at this point, or -1. */
    int drawingAt(Point at) {
        return find(at);
    }

    /** Something under the mouse that can be dragged. */
    boolean over(Point at) {
        return tool == Tool.MOVE && (find(at) >= 0 || cornerAt(at));
    }

    /** The topmost drawing near this point, or -1. Only the selected box also counts inside. */
    private int find(Point at) {
        List<Drawing> all = board.drawings();
        int near = Scaling.px(NEAR);
        for (int i = all.size() - 1; i >= 0; i--) {
            Drawing d = all.get(i);
            double x1 = plane.x(d.t1()), y1 = plane.y(d.p1()), x2 = plane.x(d.t2()), y2 = plane.y(d.p2());
            boolean hit = switch (d.kind()) {
                case Drawings.LEVEL -> Math.abs(at.y - y1) <= near;
                case Drawings.BOX -> {
                    Rectangle2D box = box(x1, y1, x2, y2);
                    Rectangle2D outer = new Rectangle2D.Double(box.getX() - near, box.getY() - near, box.getWidth() + 2 * near, box.getHeight() + 2 * near);
                    boolean inside = at.x > box.getX() + near && at.x < box.getMaxX() - near && at.y > box.getY() + near && at.y < box.getMaxY() - near;
                    yield outer.contains(at) && (!inside || i == board.selected());
                }
                default -> Line2D.ptSegDist(x1, y1, x2, y2, at.x, at.y) <= near;
            };
            if (hit) {
                return i;
            }
        }
        return -1;
    }

    private static Rectangle2D box(double x1, double y1, double x2, double y2) {
        return new Rectangle2D.Double(Math.min(x1, x2), Math.min(y1, y2), Math.abs(x2 - x1), Math.abs(y2 - y1));
    }

    static Color color() {
        return Theme.readable(new Color(0xc084fc), 3, Theme.chart());
    }

    void paint(Graphics2D g) {
        Graphics2D inside = (Graphics2D) g.create();
        inside.clip(plane.plot());
        for (int i = 0; i < board.drawings().size(); i++) {
            paint(inside, board.drawings().get(i), i == board.selected());
        }
        if (open != null && !measured) {
            paint(inside, open, false);
        }
        inside.dispose();
        if (open != null && measured) {
            paintMeasure(g, open);
        }
    }

    private void paint(Graphics2D g, Drawing d, boolean chosen) {
        double x1 = plane.x(d.t1()), y1 = plane.y(d.p1()), x2 = plane.x(d.t2()), y2 = plane.y(d.p2());
        Color color = d.color() == null ? color() : new Color(d.color());
        g.setColor(color);
        g.setStroke(new BasicStroke(chosen ? 2.4f : 1.6f, BasicStroke.CAP_ROUND, BasicStroke.JOIN_ROUND));
        switch (d.kind()) {
            case Drawings.LEVEL -> {
                Rectangle plot = plane.plot();
                g.draw(new Line2D.Double(plot.x, y1, plot.getMaxX(), y1));
                boolean below = y1 - Scaling.px(16) < plot.y;
                label(g, Fmt.gp(Math.round(d.p1())), plot.x + Scaling.px(4), y1 + Scaling.px(below ? 4 : -19),
                        d.color() == null ? Theme.readable(color, 4.5, Theme.chart()) : color);
            }
            case Drawings.BOX -> {
                Rectangle2D box = box(x1, y1, x2, y2);
                g.setColor(new Color(color.getRed(), color.getGreen(), color.getBlue(), 36));
                g.fill(box);
                g.setColor(color);
                g.draw(box);
            }
            default -> g.draw(new Line2D.Double(x1, y1, x2, y2));
        }
        if (chosen) {
            for (int which : corners(d)) {
                Point p = cornerPoint(d, which);
                g.setColor(Theme.chart());
                double out = Scaling.px(5f), in = Scaling.px(4f);
                g.fill(new Ellipse2D.Double(p.x - out, p.y - out, 2 * out, 2 * out));
                g.setColor(color);
                g.setStroke(new BasicStroke(2f));
                g.draw(new Ellipse2D.Double(p.x - in, p.y - in, 2 * in, 2 * in));
            }
        }
    }

    /** Text on the chart's own background, so lines behind it do not disturb. */
    private static void label(Graphics2D g, String text, double x, double y, Color color) {
        FontMetrics fm = g.getFontMetrics();
        Color ground = Theme.chart();
        g.setColor(new Color(ground.getRed(), ground.getGreen(), ground.getBlue(), 215));
        g.fill(new Rectangle2D.Double(x - Scaling.px(2), y, fm.stringWidth(text) + Scaling.px(4), Scaling.px(15)));
        g.setColor(color);
        g.drawString(text, (float) x, (float) y + Scaling.px(12));
    }

    private void paintMeasure(Graphics2D g, Drawing d) {
        double x1 = plane.x(d.t1()), y1 = plane.y(d.p1()), x2 = plane.x(d.t2()), y2 = plane.y(d.p2());
        Rectangle plot = plane.plot();
        Color color = d.p2() - GeTax.resaleCost(Math.round(d.p2()), plane.itemName()) >= d.p1() ? Theme.good() : Theme.bad();
        Graphics2D inside = (Graphics2D) g.create();
        inside.clip(plot);
        inside.setColor(new Color(color.getRed(), color.getGreen(), color.getBlue(), 34));
        inside.fill(box(x1, y1, x2, y2));
        inside.setColor(color);
        inside.setStroke(new BasicStroke(1.6f, BasicStroke.CAP_ROUND, BasicStroke.JOIN_ROUND));
        inside.draw(new Line2D.Double(x1, y1, x2, y2));
        inside.dispose();

        FontMetrics fm = g.getFontMetrics();
        String[] lines = measure(d.p1(), d.p2(), d.t2() - d.t1(), plane.itemName());
        int inset = Scaling.px(8), width = 2 * inset, height = lines.length * fm.getHeight() + Scaling.px(10);
        for (String line : lines) {
            width = Math.max(width, fm.stringWidth(line) + 2 * inset);
        }
        double x = Math.max(plot.x, Math.min(plot.getMaxX() - width, (x1 + x2) / 2 - width / 2.0));
        double y = Math.min(y1, y2) - height - Scaling.px(6);
        if (y < plot.y) {
            y = Math.max(plot.y, Math.min(plot.getMaxY() - height, Math.max(y1, y2) + Scaling.px(6)));
        }
        g.setColor(Theme.mix(Theme.chart(), Theme.ink(), 0.1));
        g.fillRoundRect((int) x, (int) y, width, height, 8, 8);
        g.setColor(color);
        g.setStroke(new BasicStroke(1f));
        g.drawRoundRect((int) x, (int) y, width, height, 8, 8);
        g.setColor(Theme.ink());
        for (int i = 0; i < lines.length; i++) {
            g.drawString(lines[i], (int) x + inset, (int) y + Scaling.px(5) + fm.getAscent() + i * fm.getHeight());
        }
    }

    /** From buying at the first price to selling at the second: the difference, what is left after tax, and the time. */
    static String[] measure(double buyAt, double sellAt, long seconds, String name) {
        long buy = Math.max(1, Math.round(buyAt)), sell = Math.round(sellAt), left = sell - GeTax.resaleCost(sell, name) - buy;
        long minutes = Math.abs(seconds) / 60, hours = minutes / 60, days = hours / 24;
        String time = days > 0 ? days + " d " + hours % 24 + " h" : hours > 0 ? hours + " h " + minutes % 60 + " min" : minutes + " min";
        return new String[] {signed(sell - buy) + " gp in " + time,
            "After tax " + signed(left) + " gp (" + String.format(java.util.Locale.US, "%+.2f%%", 100.0 * left / buy) + ")"};
    }

    private static String signed(long v) {
        return (v > 0 ? "+" : "") + Fmt.gp(v);
    }
}
