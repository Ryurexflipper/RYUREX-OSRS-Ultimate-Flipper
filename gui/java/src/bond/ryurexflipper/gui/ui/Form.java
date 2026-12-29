package bond.ryurexflipper.gui.ui;

import java.awt.Dimension;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.util.Arrays;
import javax.swing.JComponent;
import javax.swing.JLabel;
import javax.swing.JPanel;

/** The content of a small dialog: labels with their fields right under them, all of the same width. */
final class Form extends JPanel {
    private int rows;

    /** longest: texts that may appear later, which the dialog must have the width for from the start. */
    Form(String... longest) {
        super(new GridBagLayout());
        add(new JPanel() {
            @Override public Dimension getPreferredSize() {
                var metrics = Form.this.getFontMetrics(Form.this.getFont());
                return new Dimension(Arrays.stream(longest).mapToInt(metrics::stringWidth).max().orElse(0) + Scaling.px(6), 0);
            }
            @Override public Dimension getMinimumSize() { return getPreferredSize(); }
        }, at(0));
    }

    /** A label and its field. */
    void field(String text, JComponent field) {
        JLabel label = new JLabel(text);
        label.setLabelFor(field);
        add(label, at(rows == 0 ? 0 : 8));
        if (field instanceof SuggestField) {
            field.setPreferredSize(null);  // as high as the other fields
        }
        add(field, at(3));
    }

    void line(JComponent line) {
        add(line, at(6));
    }

    private GridBagConstraints at(int above) {
        return new GridBagConstraints(0, rows++, 1, 1, 1, 0, GridBagConstraints.WEST, GridBagConstraints.HORIZONTAL,
                new Insets(above, 0, 0, 0), 0, 0);
    }
}
