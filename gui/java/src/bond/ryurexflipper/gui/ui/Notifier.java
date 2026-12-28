package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Log;
import java.awt.AWTException;
import java.awt.Color;
import java.awt.Font;
import java.awt.FontMetrics;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.SystemTray;
import java.awt.Toolkit;
import java.awt.TrayIcon;
import java.awt.image.BufferedImage;
import java.util.List;

/** Alert hits: a notice, a tray notification and one beep. Never a dialog. */
final class Notifier {
    private final App app;
    private TrayIcon tray;

    Notifier(App app) {
        this.app = app;
    }

    /** sound: something newly reached its price or volume, so beep and notify; otherwise only in the list of notices. */
    void alerts(List<String> hits, boolean sound) {
        if (hits.isEmpty()) {
            return;
        }
        for (int i = hits.size() - 1; i >= 0; i--) {
            if (sound) {
                app.messages.post(hits.get(i));
            } else {  // still true since an earlier load: no notice at every refresh
                app.messages.note(hits.get(i));
            }
        }
        if (app.testing || !sound) {
            return;
        }
        Toolkit.getDefaultToolkit().beep();
        if (!SystemTray.isSupported()) {
            return;
        }
        try {
            if (tray == null) {
                TrayIcon icon = new TrayIcon(icon(32), Main.TITLE);
                icon.setImageAutoSize(true);
                SystemTray.getSystemTray().add(icon);
                tray = icon;
            }
            tray.displayMessage("Alert", hits.size() == 1 ? hits.get(0) : hits.get(0) + " (and " + (hits.size() - 1) + " more)",
                    TrayIcon.MessageType.INFO);
        } catch (AWTException e) {
            Log.error("No tray notification", e);
        }
    }

    void close() {
        if (tray != null) {
            SystemTray.getSystemTray().remove(tray);
        }
    }

    static BufferedImage icon(int size) {
        BufferedImage image = new BufferedImage(size, size, BufferedImage.TYPE_INT_ARGB);
        Graphics2D g = image.createGraphics();
        g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
        g.setColor(new Color(0x257de0));
        g.fillRoundRect(0, 0, size, size, size / 3, size / 3);
        g.setColor(Color.WHITE);
        g.setFont(new Font(Font.SANS_SERIF, Font.BOLD, size * 2 / 3));
        FontMetrics fm = g.getFontMetrics();
        g.drawString("R", (size - fm.stringWidth("R")) / 2, (size - fm.getHeight()) / 2 + fm.getAscent());
        g.dispose();
        return image;
    }
}
