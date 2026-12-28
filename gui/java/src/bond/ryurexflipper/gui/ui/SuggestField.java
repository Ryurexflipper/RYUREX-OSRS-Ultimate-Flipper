package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Model.Item;
import com.formdev.flatlaf.FlatClientProperties;
import java.awt.BorderLayout;
import java.awt.Dimension;
import java.awt.event.FocusAdapter;
import java.awt.event.FocusEvent;
import java.awt.event.KeyAdapter;
import java.awt.event.KeyEvent;
import java.awt.event.MouseAdapter;
import java.awt.event.MouseEvent;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.function.Consumer;
import java.util.function.Supplier;
import javax.swing.*;
import javax.swing.event.DocumentEvent;
import javax.swing.event.DocumentListener;

/** A text field that suggests items while typing. Arrows choose, Enter or a click takes one. */
final class SuggestField extends JTextField {
    private final Supplier<List<Item>> items;
    private final Consumer<Item> chosen;
    private final DefaultListModel<Item> matches = new DefaultListModel<>();
    private final JList<Item> list = new JList<>(matches);
    private JPopupMenu popup;
    private boolean filling;

    SuggestField(Supplier<List<Item>> items, Consumer<Item> chosen) {
        this.items = items;
        this.chosen = chosen;
        putClientProperty(FlatClientProperties.PLACEHOLDER_TEXT, "Type an item name");
        putClientProperty(FlatClientProperties.TEXT_FIELD_SHOW_CLEAR_BUTTON, true);
        setPreferredSize(new Dimension(280, 32));
        list.setFocusable(false);
        list.setCellRenderer(new DefaultListCellRenderer() {
            @Override public java.awt.Component getListCellRendererComponent(JList<?> l, Object value, int i, boolean sel, boolean focus) {
                putClientProperty("html.disable", true);
                return super.getListCellRendererComponent(l, ((Item) value).name(), i, sel, focus);
            }
        });
        list.addMouseListener(new MouseAdapter() {
            @Override public void mouseReleased(MouseEvent e) { take(); }
        });
        getDocument().addDocumentListener(new DocumentListener() {
            @Override public void insertUpdate(DocumentEvent e) { suggest(); }
            @Override public void removeUpdate(DocumentEvent e) { suggest(); }
            @Override public void changedUpdate(DocumentEvent e) { suggest(); }
        });
        addKeyListener(new KeyAdapter() {
            @Override public void keyPressed(KeyEvent e) {
                if (!open()) {
                    return;
                }
                int i = list.getSelectedIndex();
                switch (e.getKeyCode()) {
                    case KeyEvent.VK_DOWN -> list.setSelectedIndex(Math.min(matches.size() - 1, i + 1));
                    case KeyEvent.VK_UP -> list.setSelectedIndex(Math.max(0, i - 1));
                    case KeyEvent.VK_ENTER -> take();
                    case KeyEvent.VK_ESCAPE -> hidePopup();
                    default -> { return; }
                }
                e.consume();
            }
        });
        addFocusListener(new FocusAdapter() {
            @Override public void focusLost(FocusEvent e) { hidePopup(); }
        });
    }

    /** The item whose full name is typed, or null. */
    Item exact() {
        String text = getText().trim();
        return items.get().stream().filter(i -> i.name().equalsIgnoreCase(text)).findFirst().orElse(null);
    }

    /** The typed item, or the best suggestion for it. */
    Item best() {
        Item item = exact();
        List<Item> found = find();
        return item != null ? item : found.isEmpty() ? null : found.get(0);
    }

    private List<Item> find() {
        String query = getText().trim().toLowerCase(Locale.ROOT);
        if (query.isEmpty()) {
            return List.of();
        }
        return items.get().stream().filter(i -> i.name().toLowerCase(Locale.ROOT).contains(query))
                .sorted(Comparator.<Item, Boolean>comparing(i -> !i.name().toLowerCase(Locale.ROOT).startsWith(query))
                        .thenComparing(Item::name, String.CASE_INSENSITIVE_ORDER))
                .limit(8).toList();
    }

    private void suggest() {
        if (filling || !isShowing()) {
            return;
        }
        List<Item> found = find();
        hidePopup();
        matches.clear();
        found.forEach(matches::addElement);
        if (found.isEmpty()) {
            return;
        }
        list.setSelectedIndex(0);
        popup = new JPopupMenu();  // built each time, so it follows the theme
        popup.setFocusable(false);
        popup.setLayout(new BorderLayout());
        list.updateUI();
        list.setVisibleRowCount(found.size());
        popup.add(list);
        popup.setPopupSize(Math.max(getWidth(), 240), list.getPreferredSize().height + 8);
        popup.show(this, 0, getHeight());
    }

    private boolean open() {
        return popup != null && popup.isVisible();
    }

    private void hidePopup() {
        if (popup != null) {
            popup.setVisible(false);
        }
    }

    private void take() {
        Item item = list.getSelectedValue();
        if (item == null) {
            return;
        }
        hidePopup();
        filling = true;
        setText(item.name());
        filling = false;
        chosen.accept(item);
    }
}
