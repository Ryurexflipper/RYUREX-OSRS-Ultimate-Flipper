package bond.ryurexflipper.gui.ui;

import com.formdev.flatlaf.ui.FlatNativeWindowsLibrary;
import java.awt.AWTEvent;
import java.awt.Toolkit;
import java.awt.Window;
import java.awt.event.WindowEvent;
import javax.swing.JDialog;

/**
 * Windows fades a closing window out, and by then it has its own light title bar back: a light bar flashes over a dark
 * theme. Without the fade there is nothing to see. Dialogs open and close at once; other windows only close at once.
 */
final class ClosingFlash {
    private static final int TRANSITIONS_OFF = 3;  // DWMWA_TRANSITIONS_FORCEDISABLED

    private ClosingFlash() {}

    static void prevent() {
        Toolkit.getDefaultToolkit().addAWTEventListener(ClosingFlash::watch, AWTEvent.WINDOW_EVENT_MASK);
    }

    private static void watch(AWTEvent event) {
        if (event.getID() == WindowEvent.WINDOW_CLOSING
                || event.getID() == WindowEvent.WINDOW_OPENED && event.getSource() instanceof JDialog) {
            off((Window) event.getSource());
        }
    }

    /** False where Windows or its library is not there; then everything stays as it was. */
    static boolean off(Window window) {
        try {
            return FlatNativeWindowsLibrary.isLoaded() && window.isDisplayable()
                    && FlatNativeWindowsLibrary.dwmSetWindowAttributeBOOL(FlatNativeWindowsLibrary.getHWND(window), TRANSITIONS_OFF, true);
        } catch (RuntimeException | LinkageError e) {
            return false;
        }
    }
}
