package bond.ryurexflipper.gui.ui;

import java.awt.Component;
import java.awt.Container;
import java.awt.Dimension;
import java.awt.FlowLayout;
import java.awt.Insets;

/** A FlowLayout that asks for the height of all its lines, so nothing is cut off in a narrow window. */
final class WrapLayout extends FlowLayout {
    WrapLayout(int hgap, int vgap) {
        super(FlowLayout.LEFT, hgap, vgap);
    }

    @Override public Dimension preferredLayoutSize(Container target) {
        return size(target);
    }

    @Override public Dimension minimumLayoutSize(Container target) {
        return new Dimension(Scaling.px(50), size(target).height);
    }

    private Dimension size(Container target) {
        synchronized (target.getTreeLock()) {
            Container c = target;
            while (c.getWidth() == 0 && c.getParent() != null) {
                c = c.getParent();
            }
            int width = target.getWidth() > 0 ? target.getWidth() : c.getWidth() > 0 ? c.getWidth() : Integer.MAX_VALUE;
            Insets in = target.getInsets();
            int room = width - in.left - in.right - getHgap() * 2;
            int widest = 0, height = 0, lineWidth = 0, lineHeight = 0;
            for (Component m : target.getComponents()) {
                if (!m.isVisible()) {
                    continue;
                }
                Dimension d = m.getPreferredSize();
                if (lineWidth > 0 && lineWidth + d.width > room) {  // FlowLayout's own rule
                    widest = Math.max(widest, lineWidth);
                    height += lineHeight + getVgap();
                    lineWidth = 0;
                    lineHeight = 0;
                }
                lineWidth += (lineWidth > 0 ? getHgap() : 0) + d.width;
                lineHeight = Math.max(lineHeight, d.height);
            }
            return new Dimension(Math.max(widest, lineWidth) + in.left + in.right + getHgap() * 2,
                    height + lineHeight + in.top + in.bottom + getVgap() * 2);
        }
    }

    /** Asks for a new height after the width changed. */
    static void follow(javax.swing.JComponent panel) {
        panel.addComponentListener(new java.awt.event.ComponentAdapter() {
            private int width;
            @Override public void componentResized(java.awt.event.ComponentEvent e) {
                if (panel.getWidth() != width) {
                    width = panel.getWidth();
                    panel.revalidate();
                }
            }
        });
    }
}
