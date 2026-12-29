package bond.ryurexflipper.gui.ui;

import com.formdev.flatlaf.FlatClientProperties;
import java.awt.Dimension;
import javax.swing.Icon;
import javax.swing.JToggleButton;

/** A small toolbar toggle. A little wider than it asks for: with display scaling its text can be a fraction wider. */
final class TextToggle extends JToggleButton {
    TextToggle(String text, Icon icon) {
        super(text, icon);
        putClientProperty(FlatClientProperties.BUTTON_TYPE, FlatClientProperties.BUTTON_TYPE_TOOLBAR_BUTTON);
        putClientProperty(FlatClientProperties.STYLE, "font: -1; margin: 3,4,3,4");
    }

    @Override public Dimension getPreferredSize() {
        Dimension size = super.getPreferredSize();
        return new Dimension(size.width + Scaling.px(3), size.height);
    }
}
