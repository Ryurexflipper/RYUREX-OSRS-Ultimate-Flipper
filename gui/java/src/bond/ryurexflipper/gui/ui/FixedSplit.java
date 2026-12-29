package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.ViewSizes;
import java.awt.Component;
import java.awt.Container;
import java.awt.Cursor;
import java.awt.Dimension;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.Insets;
import java.awt.LayoutManager;
import java.awt.RenderingHints;
import java.awt.event.MouseAdapter;
import java.awt.event.MouseEvent;
import java.util.function.Consumer;
import javax.swing.JPanel;

/** Two parts that always share the room in the same proportion. Only an adjustable one has a divider to drag. */
final class FixedSplit extends JPanel {
    private final boolean sideBySide;
    private final double usualShare;
    private final int firstMinimum, secondMinimum, gap;
    private final Component first, second;
    private double share;
    private boolean adjustable, over;
    private static final int LEAVE = 40, RETURN = 60;  // how far to drag before the second part goes and comes back
    private int snap;  // above 0: the first part can be dragged away, and is when it gets smaller than this
    private Consumer<Boolean> aside;  // null: the second part always stays here

    FixedSplit(boolean sideBySide, double firstShare, int firstMinimum, int secondMinimum, int gap, Component first, Component second) {
        this.sideBySide = sideBySide;
        this.usualShare = firstShare;
        this.share = firstShare;
        this.firstMinimum = firstMinimum;
        this.secondMinimum = secondMinimum;
        this.gap = gap;
        this.first = first;
        this.second = second;
        setLayout(new LayoutManager() {
            @Override public void addLayoutComponent(String name, Component c) {}
            @Override public void removeLayoutComponent(Component c) {}
            @Override public Dimension preferredLayoutSize(Container c) {
                return along(first.getPreferredSize(), isAside() ? new Dimension() : second.getPreferredSize());
            }
            @Override public Dimension minimumLayoutSize(Container c) {
                int least = firstMinimum() + gap() + secondMinimum();
                return sideBySide ? new Dimension(least, Scaling.px(120)) : new Dimension(Scaling.px(300), least);
            }

            private Dimension along(Dimension a, Dimension b) {
                return sideBySide ? new Dimension(a.width + gap() + b.width, Math.max(a.height, b.height))
                        : new Dimension(Math.max(a.width, b.width), a.height + gap() + b.height);
            }

            @Override public void layoutContainer(Container c) {
                Insets in = c.getInsets();
                int width = c.getWidth() - in.left - in.right, height = c.getHeight() - in.top - in.bottom;
                int gap = gap();
                int room = Math.max(0, (sideBySide ? width : height) - gap);
                int one = firstSize(sideBySide ? width : height);
                if (sideBySide) {
                    first.setBounds(in.left, in.top, one, height);
                    second.setBounds(in.left + one + gap, in.top, room - one, height);
                } else {
                    first.setBounds(in.left, in.top, width, one);
                    if (!isAside()) {
                        second.setBounds(in.left, in.top + one + gap, width, room - one);
                    }
                }
            }
        });
        add(first);
        add(second);
    }

    /** How wide or high the first part is when both parts and the gap together have this length. */
    int firstSize(int length) {
        int room = Math.max(0, length - gap());
        if (isAside()) {
            return room;
        }
        if (snap > 0 && share != usualShare) {  // a dragged share may be anything down to nothing
            return snapped((int) Math.round(room * share), room);
        }
        int one = Math.max(firstMinimum(), Math.min((int) Math.round(room * share), room - secondMinimum()));
        return Math.min(one, room);
    }

    private int snapped(int one, int room) {
        int held = Math.max(0, Math.min(one, room - secondMinimum()));
        return held < Scaling.px(snap) ? 0 : held;
    }

    // the pixel numbers are as at 100%
    private int firstMinimum() { return Scaling.px(firstMinimum); }

    private int secondMinimum() { return Scaling.px(secondMinimum); }

    private int gap() { return Scaling.px(gap); }

    /** The first part can be dragged away completely: under this many pixels it becomes nothing. */
    FixedSplit coverable(int pixels) {
        snap = pixels;
        return this;
    }

    /**
     * The second part can leave: dragged a little beyond its minimum, it is handed to the caller, who puts it
     * elsewhere, and the first part gets all the room. It comes back when the divider is dragged up a little.
     * Needs coverable. Kept as share 1. move: true when it leaves, false after it is back here.
     */
    FixedSplit sideable(Consumer<Boolean> move) {
        aside = move;
        return this;
    }

    private boolean isAside() {
        return aside != null && share >= 1;
    }

    /** Moves the second part to where the share says it belongs. */
    private void place() {
        boolean gone = second.getParent() != this;
        if (isAside() && !gone) {
            aside.accept(true);
        } else if (!isAside() && gone) {
            add(second);
            aside.accept(false);
        }
    }

    /** The gap can be dragged and the share is kept under this name. A double click puts it back. */
    FixedSplit adjustable(ViewSizes sizes, String name) {
        adjustable = true;
        Double saved = sizes.divider(name);
        share = saved == null ? usualShare : saved;
        MouseAdapter drag = new MouseAdapter() {
            private int grabbed = -1;  // where in the gap
            private boolean moved;
            private int highest, lowest;  // where the mouse has been since the second part last moved

            @Override public void mousePressed(MouseEvent e) {
                grabbed = -1;
                if (e.getButton() != MouseEvent.BUTTON1 || !inGap(e)) {
                    return;
                }
                if (e.getClickCount() > 1) {
                    share = usualShare;
                    sizes.setDivider(name, null);
                    relayout();
                } else {
                    grabbed = along(e) - end(first);
                    highest = lowest = sideBySide ? first.getWidth() : first.getHeight();
                    moved = false;
                }
            }

            @Override public void mouseDragged(MouseEvent e) {
                Insets in = getInsets();
                int length = sideBySide ? getWidth() - in.left - in.right : getHeight() - in.top - in.bottom;
                int room = length - gap();
                if (grabbed < 0 || room < (snap > 0 ? secondMinimum() : firstMinimum() + secondMinimum()) || room <= 0) {
                    return;
                }
                int one = along(e) - grabbed - (sideBySide ? in.left : in.top);
                int limit = room - secondMinimum();
                highest = Math.min(highest, one);
                lowest = Math.max(lowest, one);
                boolean was = isAside();
                if (aside != null && (was ? one > limit && one > lowest - Scaling.px(RETURN) : one > Math.max(limit, highest) + Scaling.px(LEAVE))) {
                    share = 1;
                } else {
                    share = (snap > 0 ? snapped(one, room) : Math.max(firstMinimum(), Math.min(one, limit))) / (double) room;
                }
                if (isAside() != was) {
                    highest = lowest = one;
                }
                moved = true;
                relayout();
            }

            @Override public void mouseReleased(MouseEvent e) {
                if (grabbed >= 0 && moved) {
                    sizes.setDivider(name, share);
                }
                grabbed = -1;
                hover(inGap(e));
            }

            @Override public void mouseMoved(MouseEvent e) { hover(inGap(e)); }

            @Override public void mouseExited(MouseEvent e) {
                if (grabbed < 0) {
                    hover(false);
                }
            }
        };
        addMouseListener(drag);
        addMouseMotionListener(drag);
        place();
        return this;
    }

    private int along(MouseEvent e) { return sideBySide ? e.getX() : e.getY(); }

    private int end(Component c) { return sideBySide ? c.getX() + c.getWidth() : c.getY() + c.getHeight(); }

    private boolean inGap(MouseEvent e) {
        return along(e) >= end(first) && along(e) < end(first) + gap();
    }

    private void hover(boolean on) {
        if (on != over) {
            over = on;
            setCursor(on ? Cursor.getPredefinedCursor(sideBySide ? Cursor.E_RESIZE_CURSOR : Cursor.N_RESIZE_CURSOR) : null);
            repaint();
        }
    }

    private void relayout() {
        place();
        revalidate();
        doLayout();
        repaint();
    }

    /** A short bar in the middle of the gap, a little stronger under the pointer. */
    @Override protected void paintComponent(Graphics graphics) {
        super.paintComponent(graphics);
        if (!adjustable) {
            return;
        }
        Graphics2D g = (Graphics2D) graphics.create();
        g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
        g.setColor(Theme.mix(getBackground(), Theme.muted(), over ? 0.9 : 0.45));
        int middle = end(first) + gap() / 2, thick = Scaling.px(4), half = Scaling.px(22);
        if (sideBySide) {
            g.fillRoundRect(middle - thick / 2, getHeight() / 2 - half, thick, 2 * half, thick, thick);
        } else {
            g.fillRoundRect(getWidth() / 2 - half, middle - thick / 2, 2 * half, thick, thick, thick);
        }
        g.dispose();
    }
}
