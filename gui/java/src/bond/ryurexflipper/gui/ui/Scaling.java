package bond.ryurexflipper.gui.ui;

import com.formdev.flatlaf.FlatLaf;
import com.formdev.flatlaf.util.UIScale;
import java.awt.AWTEvent;
import java.awt.BorderLayout;
import java.awt.Component;
import java.awt.Container;
import java.awt.Dimension;
import java.awt.FlowLayout;
import java.awt.Font;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.GridLayout;
import java.awt.Insets;
import java.awt.LayoutManager;
import java.awt.Point;
import java.awt.Toolkit;
import java.awt.Window;
import java.awt.event.ContainerEvent;
import java.awt.event.InputEvent;
import java.awt.event.MouseEvent;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.UnaryOperator;
import javax.swing.JTextArea;
import javax.swing.*;
import javax.swing.border.Border;
import javax.swing.border.CompoundBorder;
import javax.swing.border.EmptyBorder;
import javax.swing.plaf.UIResource;
import javax.swing.text.DefaultCaret;
import javax.swing.text.JTextComponent;

/**
 * The size of text and controls. FlatLaf's zoom takes care of its fonts and its own insets; this class takes care of the
 * app's own pixel numbers. The rule: code writes every size as at 100%. Painted code and layouts ask px() each time.
 * Values set once on a component are found by apply(), which remembers the 100% number, so rounding never adds up.
 * Swing thread only.
 */
final class Scaling {
    /** The window size that is 100%. */
    private static final int WIDTH = 1400, HEIGHT = 860;
    private static final int LEAST = 85, MOST = 150, STEP = 5;
    /** How far the exact value must be from the factor on screen before it changes. */
    private static final double HYSTERESIS = 3.5;
    private static final String KEY = "ryurex.scaling";

    private static int percent = 100;
    private static boolean changed;  // never true: nothing is touched and everything is as it was built
    private static boolean mouseDown;
    private static final List<Runnable> listeners = new ArrayList<>();
    private static final Set<Component> added = new LinkedHashSet<>();

    static {
        Toolkit.getDefaultToolkit().addAWTEventListener(Scaling::watch, AWTEvent.CONTAINER_EVENT_MASK | AWTEvent.MOUSE_EVENT_MASK);
    }

    private Scaling() {}

    /** What one component had at 100% and what it was given, per kind of value; and the factor it was last given. */
    private static final class State {
        final Map<String, Object[]> values = new HashMap<>();
        Font applied;
        int fontStyle;
        float fontDelta;
        boolean font;
        int percent = 100;
    }

    static int percent() { return percent; }

    static float factor() { return percent / 100f; }

    /** This many pixels at the factor of now. */
    static int px(int n) {
        int result = (int) Math.round(Math.abs(n) * (percent / 100.0));
        return n < 0 ? -result : result;
    }

    static float px(float n) { return n * factor(); }

    /** Back from real pixels to the number at 100%, for a size that was measured. */
    static int unpx(int n) { return (int) Math.round(n * 100.0 / percent); }

    /** The factor in percent for a window of this size, given the one on screen. */
    static int automatic(int current, int width, int height) {
        double exact = Math.max(LEAST, Math.min(MOST, Math.min(width * 100.0 / WIDTH, height * 100.0 / HEIGHT)));
        return Math.abs(exact - current) <= HYSTERESIS ? current : (int) Math.round(exact / STEP) * STEP;
    }

    /** A fixed choice never gets so large that the window no longer holds everything. 0: automatic. */
    static int effective(int choice, int automatic) {
        return choice == 0 ? automatic : Math.min(choice, Math.max(automatic, 100));
    }

    /** True while a mouse button is held in one of the windows. */
    static boolean dragging() { return mouseDown; }

    /** For code that keeps sizes of its own. */
    static void onChange(Runnable listener) {
        listeners.add(listener);
    }

    /** Changes the factor of every window. */
    static void set(int to) {
        if (to == percent) {
            return;
        }
        double ratio = to / (double) percent;
        keepingPlaces(ratio, () -> change(to));
    }

    private static void change(int to) {
        percent = to;
        changed = true;
        UIScale.setZoomFactor(factor());
        FlatLaf.updateUI();
        listeners.forEach(Runnable::run);
        for (Window window : Window.getWindows()) {
            apply(window);
            stale(window);
            window.validate();
            window.repaint();
        }
    }

    /** Runs a change of the look, such as another theme, without pages moving under the reader. */
    static void keepingPlaces(Runnable change) {
        keepingPlaces(1, change);
    }

    private static void keepingPlaces(double ratio, Runnable change) {
        List<Runnable> places = new ArrayList<>();
        for (Window window : Window.getWindows()) {
            keepPlaces(window, ratio, places);
        }
        change.run();
        places.forEach(Runnable::run);
        // once more after the new carets have had their say: they scroll the page to their own field
        SwingUtilities.invokeLater(() -> places.forEach(Runnable::run));
    }

    /** Layouts remember sizes until told otherwise, also those of hidden parts. */
    private static void stale(Component c) {
        if (c instanceof Container container) {
            for (Component child : container.getComponents()) {
                stale(child);
            }
        }
        c.invalidate();
    }

    /** Scrolled views stay at the same row, or at the same spot of their content. */
    private static void keepPlaces(Component c, double ratio, List<Runnable> places) {
        if (c instanceof JViewport port && port.getView() != null) {
            Point at = port.getViewPosition();
            Component view = port.getView();
            double row = view instanceof JTable table ? at.y / (double) table.getRowHeight() : -1;
            places.add(() -> {  // also a view at its top: it must stay there
                int y = row >= 0 ? (int) Math.round(row * ((JTable) view).getRowHeight()) : (int) Math.round(at.y * ratio);
                port.doLayout();
                view.validate();
                int most = Math.max(0, view.getHeight() - port.getExtentSize().height);
                port.setViewPosition(new Point((int) Math.round(at.x * ratio), Math.min(y, most)));
            });
        }
        if (c instanceof Container container) {
            for (Component child : container.getComponents()) {
                keepPlaces(child, ratio, places);
            }
        }
    }

    /** Gives this component and everything in it the sizes of the factor of now. Harmless to repeat. */
    static void apply(Component c) {
        if (c instanceof JComponent own) {
            own(own);
        }
        if (c instanceof RootPaneContainer window) {
            apply(window.getContentPane());
        } else if (c instanceof JRootPane root) {
            apply(root.getContentPane());
        } else if (c instanceof JTabbedPane tabs) {
            for (int i = 0; i < tabs.getTabCount(); i++) {
                if (tabs.getComponentAt(i) != null) {
                    apply(tabs.getComponentAt(i));
                }
            }
            if (tabs.getClientProperty("JTabbedPane.trailingComponent") instanceof Component trailing) {
                apply(trailing);
            }
        } else if (c instanceof JScrollPane scroll) {
            if (scroll.getViewport().getView() != null) {
                apply(scroll.getViewport().getView());
            }
        } else if (c instanceof JOptionPane pane) {
            if (pane.getMessage() instanceof Component message) {
                apply(message);
            }
        } else if (c instanceof Container container && !closed(c)) {
            for (Component child : container.getComponents()) {
                apply(child);
            }
        }
    }

    /** What the look and feel builds inside these is its own business. */
    private static boolean closed(Component c) {
        return c instanceof JComboBox || c instanceof JSpinner || c instanceof JScrollBar || c instanceof javax.swing.table.JTableHeader
                || c instanceof JTextComponent || c instanceof AbstractButton || c instanceof JLabel || c instanceof JTable
                || c instanceof JList || c instanceof CellRendererPane || c instanceof JColorChooser || c instanceof JFileChooser;
    }

    private static State state(JComponent c) {
        State state = (State) c.getClientProperty(KEY);
        if (state == null) {
            state = new State();
            c.putClientProperty(KEY, state);
        }
        return state;
    }

    /** The value at the factor of now. A value that is not the one given last time is a new 100% value. */
    @SuppressWarnings("unchecked")
    private static <T> T scaled(State state, String kind, T now, UnaryOperator<T> at) {
        Object[] kept = state.values.get(kind);
        T base = kept != null && now.equals(kept[1]) ? (T) kept[0] : now;
        T result = at.apply(base);
        state.values.put(kind, new Object[] {base, result});
        return result;
    }

    /**
     * As scaled, but width and height each on their own: a text field with columns works out its width itself and
     * takes only the height that was set.
     */
    private static Dimension scaled(State state, String kind, Dimension now) {
        Object[] kept = state.values.get(kind);
        Dimension base = new Dimension(now);
        if (kept != null) {
            Dimension was = (Dimension) kept[0], given = (Dimension) kept[1];
            base.width = now.width == given.width ? was.width : now.width;
            base.height = now.height == given.height ? was.height : now.height;
        }
        Dimension result = size(base);
        state.values.put(kind, new Object[] {base, result});
        return result;
    }

    private static int length(int n) {
        return n >= Short.MAX_VALUE ? n : px(n);  // "as large as you like" stays that
    }

    private static Dimension size(Dimension d) {
        return new Dimension(length(d.width), length(d.height));
    }

    private static Insets insets(Insets i) {
        return new Insets(px(i.top), px(i.left), px(i.bottom), px(i.right));
    }

    /** Only the empty borders of the app; those of the look and feel scale by themselves. */
    private static Border border(Border border) {
        if (border != null && border.getClass() == EmptyBorder.class) {
            Insets i = insets(((EmptyBorder) border).getBorderInsets());
            return new EmptyBorder(i);
        }
        if (border != null && border.getClass() == CompoundBorder.class) {
            CompoundBorder both = (CompoundBorder) border;
            return new CompoundBorder(border(both.getOutsideBorder()), border(both.getInsideBorder()));
        }
        return border;
    }

    private static void own(JComponent c) {
        State state = state(c);
        state.percent = percent;
        if (!c.isPreferredSizeSet()) {
            state.values.remove("preferred");
        } else if (!(c.getPreferredSize() instanceof UIResource)) {
            c.setPreferredSize(scaled(state, "preferred", c.getPreferredSize()));
        }
        if (!c.isMinimumSizeSet()) {
            state.values.remove("minimum");
        } else if (!(c.getMinimumSize() instanceof UIResource)) {
            c.setMinimumSize(scaled(state, "minimum", c.getMinimumSize()));
        }
        if (!c.isMaximumSizeSet()) {
            state.values.remove("maximum");
        } else if (!(c.getMaximumSize() instanceof UIResource)) {
            c.setMaximumSize(scaled(state, "maximum", c.getMaximumSize()));
        }
        Border border = c.getBorder();
        if (border != null && !(border instanceof UIResource)
                && (border.getClass() == EmptyBorder.class || border.getClass() == CompoundBorder.class)) {
            c.setBorder(scaled(state, "border", border, Scaling::border));
        }
        // a change brings a new caret, and a new text must not scroll the panel down to itself
        if (c instanceof JTextArea area && !area.isEditable() && area.getCaret() instanceof DefaultCaret caret) {
            caret.setUpdatePolicy(DefaultCaret.NEVER_UPDATE);
        }
        gaps(c, state);
        constraints(c, state);
        if (c instanceof DataTable<?> table) {
            table.setRowHeight(scaled(state, "row", table.getRowHeight(), Scaling::px));
        }
        if (c instanceof JLabel label && label.getIconTextGap() != 4) {  // 4: the usual one
            label.setIconTextGap(scaled(state, "icon", label.getIconTextGap(), Scaling::px));
        }
        if (state.font) {
            font(c, state);
        }
    }

    private static void gaps(JComponent c, State state) {
        LayoutManager layout = c.getLayout();
        if (layout instanceof BorderLayout l) {
            List<Integer> g = gaps(state, l.getHgap(), l.getVgap());
            l.setHgap(g.get(0));
            l.setVgap(g.get(1));
        } else if (layout instanceof FlowLayout l) {
            List<Integer> g = gaps(state, l.getHgap(), l.getVgap());
            l.setHgap(g.get(0));
            l.setVgap(g.get(1));
        } else if (layout instanceof GridLayout l) {
            List<Integer> g = gaps(state, l.getHgap(), l.getVgap());
            l.setHgap(g.get(0));
            l.setVgap(g.get(1));
        }
    }

    private static List<Integer> gaps(State state, int horizontal, int vertical) {
        return scaled(state, "gaps", List.of(horizontal, vertical), g -> List.of(px(g.get(0)), px(g.get(1))));
    }

    private static void constraints(JComponent c, State state) {
        if (c.getParent() != null && c.getParent().getLayout() instanceof GridBagLayout layout) {
            GridBagConstraints at = layout.getConstraints(c);
            at.insets = scaled(state, "insets", at.insets, Scaling::insets);
            List<Integer> pad = scaled(state, "pad", List.of(at.ipadx, at.ipady), p -> List.of(px(p.get(0)), px(p.get(1))));
            at.ipadx = pad.get(0);
            at.ipady = pad.get(1);
            layout.setConstraints(c, at);
        }
    }

    /** A preferred size that is set again later: width and height are as at 100%. */
    static void preferred(JComponent c, int width, int height) {
        State state = state(c);
        Dimension base = new Dimension(width, height), now = size(base);
        state.values.put("preferred", new Object[] {base, now});
        c.setPreferredSize(now);
    }

    /** The same for the minimum size. */
    static void minimum(JComponent c, int width, int height) {
        State state = state(c);
        Dimension base = new Dimension(width, height), now = size(base);
        state.values.put("minimum", new Object[] {base, now});
        c.setMinimumSize(now);
    }

    /** The preferred and minimum size as at 100%. */
    static Dimension basePreferred(JComponent c) {
        return base(c, "preferred", c.getPreferredSize());
    }

    static Dimension baseMinimum(JComponent c) {
        return base(c, "minimum", c.getMinimumSize());
    }

    private static Dimension base(JComponent c, String kind, Dimension now) {
        State state = (State) c.getClientProperty(KEY);
        Object[] kept = state == null ? null : state.values.get(kind);
        return kept != null && now.equals(kept[1]) ? (Dimension) kept[0] : now;
    }

    /** The text font in this style, delta points larger than usual, and it stays so at every factor. */
    static void font(JComponent c, int style, float delta) {
        State state = state(c);
        state.font = true;
        state.fontStyle = style;
        state.fontDelta = delta;
        font(c, state);
    }

    private static void font(JComponent c, State state) {
        Font usual = UIManager.getFont("Label.font");
        Font wanted = usual.deriveFont(state.fontStyle, usual.getSize2D() + px(state.fontDelta));
        if (!wanted.equals(state.applied)) {
            state.applied = wanted;
            c.setFont(wanted);
        }
    }

    /** Notes the mouse buttons, and gives views that are built or put back later their sizes. */
    private static void watch(AWTEvent event) {
        if (event instanceof MouseEvent mouse) {
            if (mouse.getID() == MouseEvent.MOUSE_PRESSED) {
                mouseDown = true;
            } else if (mouse.getID() == MouseEvent.MOUSE_RELEASED) {
                mouseDown = (mouse.getModifiersEx() & (InputEvent.BUTTON1_DOWN_MASK | InputEvent.BUTTON3_DOWN_MASK)) != 0
                        && mouse.getButton() != MouseEvent.BUTTON1;
            }
            return;
        }
        if (!changed || event.getID() != ContainerEvent.COMPONENT_ADDED) {
            return;
        }
        ContainerEvent e = (ContainerEvent) event;
        if (!(e.getChild() instanceof JComponent child) || child instanceof UIResource || inside(e.getContainer())) {
            return;
        }
        if (SwingUtilities.getWindowAncestor(e.getContainer()) instanceof JDialog) {
            arrived(child);  // before it is packed: later its content would no longer fit
        }
        if (added.isEmpty()) {
            SwingUtilities.invokeLater(Scaling::arrived);  // after whoever adds it has finished building it
        }
        added.add(child);
    }

    private static boolean inside(Component c) {
        for (Component at = c; at != null; at = at.getParent()) {
            if (closed(at) || at instanceof JOptionPane) {
                return true;
            }
        }
        return false;
    }

    private static void arrived() {
        List<Component> now = List.copyOf(added);
        added.clear();
        for (Component c : now) {
            if (c.getParent() == null || inside(c.getParent())) {  // Java builds its own dialogs from loose parts
                continue;
            }
            arrived((JComponent) c);
        }
    }

    private static void arrived(JComponent c) {
        State state = (State) c.getClientProperty(KEY);
        if (state != null && state.percent != percent) {  // it was away during a change
            SwingUtilities.updateComponentTreeUI(c);
        }
        apply(c);
        c.revalidate();
    }
}
