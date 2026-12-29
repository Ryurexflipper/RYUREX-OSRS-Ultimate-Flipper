package bond.ryurexflipper.gui.ui;

import com.formdev.flatlaf.FlatLaf;
import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.Component;
import java.awt.Font;
import java.awt.FontMetrics;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.geom.RoundRectangle2D;
import javax.swing.Icon;

/** A quality grade in a coloured box, in the colours of the website's trade quality badge. */
record Grade(String letter) implements Icon {
    private static final int WIDTH = 24, HEIGHT = 20;

    static Color color(String grade) {
        boolean dark = FlatLaf.isLafDark();  // the light theme needs deeper shades to stay readable
        return Theme.legible(new Color(switch (grade) {
            case "S" -> dark ? 0xd7b900 : 0x7a6800;
            case "A" -> dark ? 0x00d26e : 0x00753d;
            case "B" -> dark ? 0x4da3ff : 0x1762b5;
            case "C" -> dark ? 0xf08c1a : 0xa45300;
            case "D" -> dark ? 0xff5c7a : 0xb8213f;
            default -> dark ? 0xa0a0a0 : 0x606060;
        }));
    }

    @Override public int getIconWidth() { return Scaling.px(WIDTH); }
    @Override public int getIconHeight() { return Scaling.px(HEIGHT); }

    @Override public void paintIcon(Component c, Graphics graphics, int x, int y) {
        Graphics2D g = (Graphics2D) graphics.create();
        g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
        g.setRenderingHint(RenderingHints.KEY_STROKE_CONTROL, RenderingHints.VALUE_STROKE_PURE);
        g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING, RenderingHints.VALUE_TEXT_ANTIALIAS_ON);
        Color color = color(letter);
        int width = getIconWidth(), height = getIconHeight();
        var box = new RoundRectangle2D.Double(x + 0.5, y + 0.5, width - 1, height - 1, Scaling.px(7), Scaling.px(7));
        g.setColor(Theme.mix(Theme.surface(), color, 0.14));  // its own ground, so a selected row does not swallow it
        g.fill(box);
        g.setColor(color);
        g.setStroke(new BasicStroke(1f));
        g.draw(box);
        g.setFont(c.getFont().deriveFont(Font.BOLD, Scaling.px(12f)));
        FontMetrics fm = g.getFontMetrics();
        g.drawString(letter, x + (width - fm.stringWidth(letter)) / 2f, y + (height - fm.getHeight()) / 2f + fm.getAscent());
        g.dispose();
    }
}
