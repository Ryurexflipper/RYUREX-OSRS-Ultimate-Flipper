package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.ChartStyle;
import bond.ryurexflipper.gui.core.Indicators;
import bond.ryurexflipper.gui.core.Indicators.Kind;
import java.awt.BorderLayout;
import java.awt.Component;
import java.awt.GraphicsConfiguration;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.awt.Point;
import java.awt.Rectangle;
import java.awt.Toolkit;
import java.awt.event.WindowAdapter;
import java.awt.event.WindowEvent;
import java.util.ArrayList;
import java.util.List;
import javax.swing.*;
import javax.swing.text.NumberFormatter;

/** The list of indicators with their check boxes. It stays open while ticking; a click elsewhere closes it. */
final class IndicatorPopup {
    private static final Kind[][] GROUPS = {
        {Kind.AVERAGE, Kind.LIVE, Kind.SUPERTREND, Kind.TREND, Kind.DONCHIAN},
        {Kind.SMA, Kind.EMA, Kind.BOLLINGER, Kind.VWAP, Kind.SUPPORT},
        {Kind.VOLUME, Kind.RSI, Kind.SPREAD, Kind.NET_MARGIN}};
    private static final String[] TITLES = {"On the chart", "Indicators", "Below the prices"};
    private static long closedAt;

    private IndicatorPopup() {}

    /** Under the mouse. A window of its own, so that the period fields can be typed in. */
    static void show(Component near) {
        if (System.currentTimeMillis() - closedAt < 200) {
            return;  // the click on the button that just closed it
        }
        JDialog popup = new JDialog(SwingUtilities.getWindowAncestor(near));
        popup.setTitle("Indicators");
        popup.setUndecorated(true);
        JPanel content = panel();
        content.setBorder(BorderFactory.createCompoundBorder(BorderFactory.createLineBorder(Theme.axis()), content.getBorder()));
        popup.setContentPane(content);
        popup.getRootPane().registerKeyboardAction(e -> popup.dispose(), KeyStroke.getKeyStroke("ESCAPE"),
                JComponent.WHEN_IN_FOCUSED_WINDOW);
        popup.addWindowListener(new WindowAdapter() {
            @Override public void windowDeactivated(WindowEvent e) {
                closedAt = System.currentTimeMillis();
                popup.dispose();
            }
        });
        Scaling.apply(content);
        popup.pack();
        java.awt.PointerInfo pointer = java.awt.MouseInfo.getPointerInfo();
        Point at = pointer == null ? near.getLocationOnScreen() : pointer.getLocation();
        GraphicsConfiguration screen = near.getGraphicsConfiguration();
        Rectangle room = screen.getBounds();
        Insets bars = Toolkit.getDefaultToolkit().getScreenInsets(screen);
        popup.setLocation(Math.max(room.x, Math.min(at.x, room.x + room.width - bars.right - popup.getWidth())),
                Math.max(room.y, Math.min(at.y + 8, room.y + room.height - bars.bottom - popup.getHeight())));
        popup.setVisible(true);
    }

    static JPanel panel() {
        ChartStyle style = ChartStyle.shared();
        JPanel rows = new JPanel(new GridBagLayout());
        List<Runnable> again = new ArrayList<>();
        int y = 0;
        for (int group = 0; group < GROUPS.length; group++) {
            JLabel title = new JLabel(TITLES[group]);
            title.setForeground(Theme.muted());
            rows.add(title, new GridBagConstraints(0, y++, 2, 1, 0, 0, GridBagConstraints.WEST, GridBagConstraints.NONE,
                    new Insets(group == 0 ? 0 : 8, 0, 2, 0), 0, 0));
            for (Kind kind : GROUPS[group]) {
                add(rows, y++, style, kind, again);
            }
        }
        JCheckBox whole = new JCheckBox("Show price spikes in full", style.wholeSpikes());
        whole.setToolTipText("Off: a rare extreme price gets an arrow at the edge, so that it does not flatten the rest of the line");
        whole.addActionListener(e -> style.wholeSpikes(whole.isSelected()));
        rows.add(whole, new GridBagConstraints(0, y, 2, 1, 1, 0, GridBagConstraints.WEST, GridBagConstraints.NONE,
                new Insets(8, 0, 0, 0), 0, 0));
        JButton reset = new JButton("Reset");
        reset.setToolTipText("Only the average, the live price line and the volume, with the usual periods");
        reset.addActionListener(e -> {
            style.resetIndicators();
            again.forEach(Runnable::run);
        });
        JPanel foot = new JPanel(new BorderLayout());
        foot.add(reset, BorderLayout.WEST);
        JPanel panel = new JPanel(new BorderLayout(0, 10));
        panel.setBorder(BorderFactory.createEmptyBorder(10, 12, 10, 12));
        panel.add(rows);
        panel.add(foot, BorderLayout.SOUTH);
        return panel;
    }

    private static void add(JPanel rows, int y, ChartStyle style, Kind kind, List<Runnable> again) {
        JCheckBox box = new JCheckBox(kind.label, style.shows(kind));
        box.setToolTipText(kind.tip);
        rows.add(box, new GridBagConstraints(0, y, 1, 1, 1, 0, GridBagConstraints.WEST, GridBagConstraints.NONE,
                new Insets(0, 0, 0, 12), 0, 0));
        JSpinner period = kind.period == 0 ? null : new JSpinner(new SpinnerNumberModel(style.period(kind),
                Indicators.LEAST_PERIOD, Indicators.MOST_PERIOD, 1));
        if (period != null) {
            JSpinner.NumberEditor editor = new JSpinner.NumberEditor(period, "0");
            // a typed period counts at once, also when a click elsewhere closes the list
            ((NumberFormatter) editor.getTextField().getFormatter()).setCommitsOnValidEdit(true);
            period.setEditor(editor);
            period.setToolTipText("Number of points, " + Indicators.LEAST_PERIOD + " to " + Indicators.MOST_PERIOD);
            period.getAccessibleContext().setAccessibleName(kind.label + " period");
            period.setEnabled(box.isSelected());
            period.addChangeListener(e -> {
                if ((Integer) period.getValue() != style.period(kind)) {
                    style.period(kind, (Integer) period.getValue());
                }
            });
            rows.add(period, new GridBagConstraints(1, y, 1, 1, 0, 0, GridBagConstraints.EAST, GridBagConstraints.NONE,
                    new Insets(1, 0, 1, 0), 0, 0));
        }
        box.addActionListener(e -> {
            style.show(kind, box.isSelected());
            if (period != null) {
                period.setEnabled(box.isSelected());
            }
        });
        again.add(() -> {
            box.setSelected(style.shows(kind));
            if (period != null) {
                period.setValue(style.period(kind));
                period.setEnabled(box.isSelected());
            }
        });
    }
}
