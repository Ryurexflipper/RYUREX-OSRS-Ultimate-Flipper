package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.FlipLog;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.PriceFeed;
import com.formdev.flatlaf.FlatClientProperties;
import java.awt.Color;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.time.format.ResolverStyle;
import java.util.List;
import java.util.Locale;
import javax.swing.*;
import javax.swing.event.AncestorEvent;
import javax.swing.event.AncestorListener;
import javax.swing.event.DocumentEvent;
import javax.swing.event.DocumentListener;

/** The fields of the Add, Edit and Mark as sold dialogs for one flip of the own log. */
final class FlipForm extends JPanel {
    private static final DateTimeFormatter SHOWN = DateTimeFormatter.ofPattern("uuuu-MM-dd HH:mm", Locale.ROOT);
    private static final DateTimeFormatter TYPED = DateTimeFormatter.ofPattern("uuuu-M-d H:mm", Locale.ROOT)
            .withResolverStyle(ResolverStyle.STRICT);

    private final List<Item> items;
    private final TrackingTab.OwnLog log;
    /** Null for a new flip. */
    private final FlipLog.Entry old;
    final SuggestField item;
    final JTextField buy = new JTextField(12), sell = new JTextField(12), qty = new JTextField(12), time = new JTextField(12),
            notes = new JTextField(12);
    final JLabel result = line(Theme::ink), problem = line(Theme::bad);
    private final String filledTime;
    private final long filledSeconds;
    private JTextField focus;

    FlipForm(PriceFeed.Market market, TrackingTab.OwnLog log, FlipLog.Entry old, boolean sold) {
        super(new GridBagLayout());
        this.log = log;
        this.old = old;
        items = market == null ? List.of() : market.items();
        item = new SuggestField(() -> items, chosen -> {});
        filledSeconds = old == null || sold || old.time() <= 0 ? System.currentTimeMillis() / 1000 : old.time();
        filledTime = SHOWN.format(Instant.ofEpochSecond(filledSeconds).atZone(ZoneId.systemDefault()));
        item.setPreferredSize(null);  // as high as the other fields
        time.setText(filledTime);
        if (old != null) {
            item.setText(old.name());
            buy.setText(Fmt.gp(old.buy()));
            qty.setText(Fmt.gp(old.qty()));
            notes.setText(old.notes());
            long high = sold && market != null && old.itemId() > 0 ? market.high(old.itemId()) : 0;
            long price = sold ? high : old.sell();
            sell.setText(price > 0 ? Fmt.gp(price) : "");
        }
        sell.putClientProperty(FlatClientProperties.PLACEHOLDER_TEXT, "not sold yet");
        sell.setToolTipText("Leave empty while it is not sold");
        qty.setToolTipText("A number, or 500k / 1.5m");
        time.setToolTipText("Your local time, as yyyy-MM-dd HH:mm: of the sale, or of the purchase while not sold");
        notes.setToolTipText("At most " + FlipLog.MAX_NOTE + " characters");

        row(0, "Item", item, null, null);
        row(2, "Buy price (gp, or 500k / 1.5m)", buy, "Sell price (empty: not sold yet)", sell);
        row(4, "Quantity", qty, "Date and time", time);
        row(6, "Note", notes, null, null);
        // fixed width: an open dialog does not grow when the line gets longer
        result.setPreferredSize(new java.awt.Dimension(420, Scaling.unpx(result.getPreferredSize().height)));
        add(result, at(0, 8, 2));
        add(problem, at(0, 9, 2));

        DocumentListener changed = new DocumentListener() {
            @Override public void insertUpdate(DocumentEvent e) { preview(); }
            @Override public void removeUpdate(DocumentEvent e) { preview(); }
            @Override public void changedUpdate(DocumentEvent e) {}
        };
        for (JTextField f : new JTextField[] {item, buy, sell, qty}) {
            f.getDocument().addDocumentListener(changed);
        }
        focus = sold ? sell : item;
        addAncestorListener(new AncestorListener() {  // each time the dialog opens
            @Override public void ancestorAdded(AncestorEvent e) {
                SwingUtilities.invokeLater(() -> {
                    focus.requestFocusInWindow();
                    focus.selectAll();
                });
            }
            @Override public void ancestorRemoved(AncestorEvent e) {}
            @Override public void ancestorMoved(AncestorEvent e) {}
        });
        preview();
    }

    private static JLabel line(java.util.function.Supplier<Color> ink) {
        JLabel label = new JLabel(" ") {
            @Override public Color getForeground() { return ink.get(); }
        };
        label.putClientProperty("html.disable", true);
        return label;
    }

    private static GridBagConstraints at(int x, int y, int width) {
        GridBagConstraints at = new GridBagConstraints();
        at.gridx = x;
        at.gridy = y;
        at.gridwidth = width;
        at.weightx = 1;
        at.fill = GridBagConstraints.HORIZONTAL;
        at.anchor = GridBagConstraints.WEST;
        at.insets = new Insets(2, x == 0 ? 0 : 10, 2, 0);
        return at;
    }

    /** Labels on one line, their fields under them. */
    private void row(int y, String first, JTextField field, String second, JTextField other) {
        JLabel label = new JLabel(first);
        label.setLabelFor(field);
        add(label, at(0, y, second == null ? 2 : 1));
        add(field, at(0, y + 1, second == null ? 2 : 1));
        if (second != null) {
            JLabel next = new JLabel(second);
            next.setLabelFor(other);
            add(next, at(1, y, 1));
            add(other, at(1, y + 1, 1));
        }
    }

    /** The item of the typed name; 0 when it is not known. */
    private Item chosen() {
        String name = item.getText().trim();
        if (old != null && name.equals(old.name())) {
            return new Item(old.itemId(), name);
        }
        Item known = item.exact();
        return known != null ? known : new Item(0, name);
    }

    /** What the figures of the flip would be. */
    private void preview() {
        String text = " ";
        try {
            Long b = Fmt.amount(buy.getText()), s = Fmt.amount(sell.getText()), q = quantity();
            String name = chosen().name();
            if (s == null || s == 0) {
                text = "Not sold yet";
            } else if (b != null && b > 0) {
                boolean same = old != null && !old.open() && name.equals(old.name()) && b == old.buy() && s == old.sell();
                long unit = same ? old.profitUnit() : log.profitUnit(name, b, s);
                text = "After tax: " + TrackingTab.signed(unit) + " each"
                        + (q == null ? "" : ", " + TrackingTab.signed(Math.multiplyExact(unit, q)) + " in total")
                        + ", ROI " + Fmt.roi(unit * 100.0 / b);
            }
        } catch (NumberFormatException | ArithmeticException e) {
            text = " ";
        }
        result.setText(text);
        result.setToolTipText(text.isBlank() ? null : text);
    }

    /** Null while the quantity is empty or not a number: the figures of one piece are still shown. */
    private Long quantity() {
        try {
            return Fmt.amount(qty.getText());
        } catch (NumberFormatException e) {
            return null;
        }
    }

    /** What was filled in, or null: then the sentence under the fields says what is wrong and the field is outlined. */
    FlipLog.Input check() {
        for (JTextField f : new JTextField[] {item, buy, sell, qty, time, notes}) {
            f.putClientProperty(FlatClientProperties.OUTLINE, null);
        }
        problem.setText(" ");
        Item of = chosen();
        if (of.name().isEmpty()) {
            return wrong(item, "Fill in the item.");
        }
        Long b, s, q;
        try {
            b = Fmt.amount(buy.getText());
        } catch (NumberFormatException e) {
            return wrong(buy, "The buy price is not a number.");
        }
        if (b == null) {
            return wrong(buy, "Fill in the buy price.");
        }
        try {
            s = Fmt.amount(sell.getText());
        } catch (NumberFormatException e) {
            return wrong(sell, "The sell price is not a number.");
        }
        try {
            q = Fmt.amount(qty.getText());
        } catch (NumberFormatException e) {
            return wrong(qty, "The quantity is not a number.");
        }
        if (q == null || q == 0) {
            return wrong(qty, "Fill in the quantity.");
        }
        long seconds = filledSeconds;  // untouched: keep the seconds
        String typed = time.getText().trim();
        if (!typed.equals(filledTime)) {
            try {
                seconds = LocalDateTime.parse(typed, TYPED).atZone(ZoneId.systemDefault()).toEpochSecond();
            } catch (DateTimeParseException e) {
                return wrong(time, "Write the date and time as yyyy-MM-dd HH:mm.");
            }
        }
        String note = notes.getText().trim();
        if (note.length() > FlipLog.MAX_NOTE) {
            return wrong(notes, "A note can be at most " + FlipLog.MAX_NOTE + " characters.");
        }
        FlipLog.Input input = new FlipLog.Input(of.id(), of.name(), b, s == null ? 0 : s, q, seconds, note);
        String refused = log.problem(input);
        return refused.isEmpty() ? input : wrong(named(refused), refused);
    }

    /** The field a sentence of the log is about, or null. */
    private JTextField named(String sentence) {
        String text = sentence.toLowerCase(Locale.ROOT);
        return text.contains("buy") ? buy : text.contains("sell") ? sell : text.contains("quantity") ? qty
                : text.contains("date") || text.contains("time") ? time : text.contains("note") ? notes
                : text.contains("item") || text.contains("name") ? item : null;
    }

    private FlipLog.Input wrong(JTextField field, String sentence) {
        problem.setText(sentence);
        if (field != null) {
            field.putClientProperty(FlatClientProperties.OUTLINE, "error");
            focus = field;
        }
        return null;
    }
}
