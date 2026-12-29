package bond.ryurexflipper.gui.ui;

import com.formdev.flatlaf.FlatClientProperties;
import java.awt.AlphaComposite;
import java.awt.BasicStroke;
import java.awt.BorderLayout;
import java.awt.Component;
import java.awt.Dimension;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.geom.RoundRectangle2D;
import java.time.LocalTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import java.util.function.IntSupplier;
import javax.swing.BorderFactory;
import javax.swing.JButton;
import javax.swing.JComponent;
import javax.swing.JPanel;
import javax.swing.JPopupMenu;
import javax.swing.JScrollPane;
import javax.swing.JTextArea;
import javax.swing.Timer;

/**
 * Small notices that float over the bottom right corner and go away by themselves; errors stay until they are closed.
 * What was missed can be read back with the button in the status line. Swing thread only.
 */
final class MessageBar extends JPanel {
    private static final int SHOWN = 3, KEPT = 50, WIDTH = 340, GAP = 8, TEXT_LINES = 5, TICK = 50;
    private static final int LIFE = 8000, ACTION_LIFE = 20_000, FADE = 400;
    private static final DateTimeFormatter CLOCK = DateTimeFormatter.ofPattern("HH:mm");

    private record Kept(String time, String text, boolean error) {}

    /** "Notices (2)" for the status line: the number is what came in since the list was last opened. */
    final JButton button = new JButton("Notices");
    private final List<Kept> kept = new ArrayList<>();  // newest first
    private final List<Card> cards = new ArrayList<>();  // newest first
    private final JButton more = new JButton();
    private final Timer timer = new Timer(TICK, e -> tick());
    private int unread;

    MessageBar() {
        super(null);
        setOpaque(false);
        setVisible(false);
        more.addActionListener(e -> showList(more));
        button.putClientProperty(FlatClientProperties.BUTTON_TYPE, FlatClientProperties.BUTTON_TYPE_TOOLBAR_BUTTON);
        button.setFocusable(false);
        button.setToolTipText("Recent notices");
        button.addActionListener(e -> showList(button));
        button.setEnabled(false);
    }

    /** A notice that hides by itself. */
    void post(String message) { add(message, false, true); }

    /** A notice with one button, such as Undo. It stays longer; the button closes it. */
    void post(String message, String action, Runnable run) {
        add(message, false, false);
        Card card = new Card(message, false);
        card.left = ACTION_LIFE;
        card.offer(action, run);
        unread = Math.min(kept.size(), unread + 1);
        label();
        show(card);
    }

    /** Something went wrong: stays until it is closed. */
    void error(String message) { add(message, true, true); }

    /** Only for the list behind the button, nothing pops up. */
    void note(String message) { add(message, false, false); }

    private void add(String message, boolean error, boolean show) {
        if (message == null || message.isBlank()) {
            return;
        }
        boolean known = kept.removeIf(k -> k.text.equals(message));
        kept.add(0, new Kept(LocalTime.now().format(CLOCK), message, error));
        while (kept.size() > KEPT) {
            kept.remove(kept.size() - 1);
        }
        if (show || !known) {
            unread = Math.min(kept.size(), unread + (known ? 0 : 1));
        }
        label();
        if (show) {
            cards.removeIf(c -> c.action == null && c.text.equals(message));
            show(new Card(message, error));
        }
    }

    /** Whether a kept notice holds this text. */
    boolean said(String part) {
        return kept.stream().anyMatch(k -> k.text.contains(part));
    }

    private void show(Card card) {
        Scaling.apply(card);
        cards.add(0, card);
        rebuild();
        timer.start();
    }

    private void label() {
        button.setText(unread > 0 ? "Notices (" + unread + ")" : "Notices");
        button.setEnabled(!kept.isEmpty());
    }

    private void tick() {
        if (isShowing() && getMousePosition(true) != null) {  // someone is reading
            cards.forEach(c -> c.fade(1));
            return;
        }
        boolean gone = false;
        for (Card c : List.copyOf(cards)) {
            if (!c.error) {
                c.left -= TICK;
                c.fade(Math.min(1, c.left / (float) FADE));
                gone |= c.left <= 0 && cards.remove(c);
            }
        }
        if (gone) {
            rebuild();
        }
        if (cards.stream().allMatch(c -> c.error)) {
            timer.stop();
        }
    }

    private void close(Card card) {
        cards.remove(card);
        rebuild();
    }

    private void rebuild() {
        removeAll();
        cards.stream().limit(SHOWN).forEach(this::add);
        if (cards.size() > SHOWN) {
            more.setText("+" + (cards.size() - SHOWN) + " more");
            add(more);
        }
        setVisible(!cards.isEmpty());
        if (getParent() != null) {
            getParent().revalidate();
            getParent().repaint();
        }
    }

    @Override public Dimension getPreferredSize() {
        int height = -Scaling.px(GAP);
        for (Component c : getComponents()) {
            height += c.getPreferredSize().height + Scaling.px(GAP);
        }
        return new Dimension(Scaling.px(WIDTH), Math.max(0, height));
    }

    /** The newest at the bottom, closest to the corner. */
    @Override public void doLayout() {
        int y = getHeight();
        for (Component c : getComponents()) {
            Dimension size = c.getPreferredSize();
            y -= size.height;
            int width = c == more ? size.width : getWidth();
            c.setBounds(getWidth() - width, y, width, size.height);
            y -= Scaling.px(GAP);
        }
    }

    /** The content with the notices floating over it, this far above its lower edge. They never move the content. */
    JComponent over(JComponent content, IntSupplier above) {
        JPanel pane = new JPanel(null) {
            @Override public boolean isOptimizedDrawingEnabled() { return false; }  // the two overlap
            @Override public Dimension getPreferredSize() { return content.getPreferredSize(); }
            @Override public Dimension getMinimumSize() { return content.getMinimumSize(); }
            @Override public void doLayout() {
                content.setBounds(0, 0, getWidth(), getHeight());
                Dimension size = MessageBar.this.getPreferredSize();
                int width = Math.min(size.width, getWidth());
                int height = Math.min(size.height, getHeight());
                MessageBar.this.setBounds(getWidth() - width - Scaling.px(6), Math.max(0, getHeight() - above.getAsInt() - height), width, height);
            }
        };
        pane.add(this);  // first is on top
        pane.add(content);
        return pane;
    }

    private void showList(Component from) {
        unread = 0;
        label();
        JPopupMenu popup = new JPopupMenu();
        JTextArea text = area(String.join("\n\n", kept.stream()
                .map(k -> k.time + "  " + (k.error ? "Error: " : "") + k.text).toList()));
        text.setFocusable(true);
        text.setSize(Scaling.px(400), 10);
        text.setCaretPosition(0);
        JScrollPane scroll = new JScrollPane(text);
        scroll.setBorder(BorderFactory.createEmptyBorder(6, 10, 6, 4));
        scroll.setPreferredSize(new Dimension(430, Math.min(320, Scaling.unpx(text.getPreferredSize().height) + 20)));
        JButton clear = new JButton("Clear list");
        clear.addActionListener(e -> {
            kept.clear();
            cards.clear();
            unread = 0;
            label();
            rebuild();
            popup.setVisible(false);
        });
        JPanel foot = new JPanel(new BorderLayout());
        foot.setOpaque(false);
        foot.setBorder(BorderFactory.createEmptyBorder(4, 8, 4, 8));
        foot.add(clear, BorderLayout.EAST);
        JPanel panel = new JPanel(new BorderLayout());
        panel.add(scroll);
        panel.add(foot, BorderLayout.SOUTH);
        Scaling.apply(panel);
        popup.add(panel);
        Dimension size = popup.getPreferredSize();
        popup.show(from, from.getWidth() - size.width, -size.height - 4);
    }

    private static JTextArea area(String text) {
        JTextArea area = new JTextArea(text);
        area.setEditable(false);
        area.setFocusable(false);
        area.setLineWrap(true);
        area.setWrapStyleWord(true);
        area.setOpaque(false);
        area.setBorder(BorderFactory.createEmptyBorder());
        area.putClientProperty(FlatClientProperties.STYLE, "font: $Label.font");
        return area;
    }

    /** One notice. */
    private final class Card extends JPanel {
        private final String text;
        private final boolean error;
        private final JTextArea area;
        private final JPanel middle = new JPanel(new BorderLayout(0, 4));
        private JButton action;
        private int left = LIFE;
        private float alpha = 1;

        Card(String text, boolean error) {
            super(new BorderLayout(6, 0));
            this.text = text;
            this.error = error;
            setOpaque(false);
            setBorder(BorderFactory.createEmptyBorder(8, 16, 9, 6));
            area = area(text);
            area.setToolTipText(null);
            middle.setOpaque(false);
            middle.setBorder(BorderFactory.createEmptyBorder(3, 0, 0, 0));
            middle.add(area);
            JButton close = new JButton();
            close.putClientProperty(FlatClientProperties.STYLE_CLASS, "close");
            close.putClientProperty(FlatClientProperties.BUTTON_TYPE, FlatClientProperties.BUTTON_TYPE_TOOLBAR_BUTTON);
            close.setIcon(new com.formdev.flatlaf.icons.FlatTabbedPaneCloseIcon());
            close.setFocusable(false);
            close.setToolTipText("Close");
            close.addActionListener(e -> MessageBar.this.close(this));
            JPanel side = new JPanel(new BorderLayout());
            side.setOpaque(false);
            side.add(close, BorderLayout.NORTH);
            add(middle);
            add(side, BorderLayout.EAST);
        }

        void offer(String name, Runnable run) {
            action = new JButton(name);
            action.addActionListener(e -> {
                MessageBar.this.close(this);
                run.run();
            });
            JPanel line = new JPanel(new BorderLayout());
            line.setOpaque(false);
            line.add(action, BorderLayout.WEST);
            middle.add(line, BorderLayout.SOUTH);
        }

        @Override public Dimension getPreferredSize() {
            area.setSize(Scaling.px(MessageBar.WIDTH - 64), Short.MAX_VALUE);  // a bare WIDTH here is ImageObserver's
            int line = area.getFontMetrics(area.getFont()).getHeight();
            int full = area.getPreferredSize().height;
            int height = Math.min(full, TEXT_LINES * line);
            setToolTipText(full > height ? text : null);  // the rest is in the list too
            int below = action == null ? 0 : action.getPreferredSize().height + Scaling.px(4);
            return new Dimension(Scaling.px(MessageBar.WIDTH), Math.max(height + Scaling.px(22), Scaling.px(40)) + below);
        }

        void fade(float to) {
            float wanted = Math.max(0, Math.min(1, to));
            if (wanted != alpha) {
                alpha = wanted;
                repaint();
            }
        }

        @Override public void paint(Graphics graphics) {
            Graphics2D g = (Graphics2D) graphics.create();
            if (alpha < 1) {
                g.setComposite(AlphaComposite.SrcOver.derive(alpha));
            }
            super.paint(g);
            g.dispose();
        }

        @Override protected void paintComponent(Graphics graphics) {
            Graphics2D g = (Graphics2D) graphics.create();
            g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
            g.setRenderingHint(RenderingHints.KEY_STROKE_CONTROL, RenderingHints.VALUE_STROKE_PURE);
            RoundRectangle2D box = new RoundRectangle2D.Double(0.5, 0.5, getWidth() - 1, getHeight() - 1, Scaling.px(12), Scaling.px(12));
            g.setColor(Theme.mix(Theme.surface(), Theme.ink(), 0.07));
            g.fill(box);
            g.setColor(Theme.axis());
            g.setStroke(new BasicStroke(1));
            g.draw(box);
            g.setColor(error ? Theme.bad() : Theme.buy());
            g.fill(new RoundRectangle2D.Double(Scaling.px(6), Scaling.px(9), Scaling.px(3), getHeight() - Scaling.px(18), 3, 3));
            g.dispose();
        }
    }
}
