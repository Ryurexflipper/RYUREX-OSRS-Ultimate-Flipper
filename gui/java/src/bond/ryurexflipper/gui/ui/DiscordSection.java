package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Conversions;
import bond.ryurexflipper.gui.core.Conversions.Kind;
import bond.ryurexflipper.gui.core.Discord;
import bond.ryurexflipper.gui.core.Log;
import java.awt.FlowLayout;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.util.Arrays;
import java.util.EnumMap;
import java.util.Map;
import java.util.concurrent.Callable;
import java.util.stream.Collectors;
import javax.swing.*;

/**
 * The Discord part of the Settings tab, and the conversion alerts after each price load. In test pictures there is no
 * Discord: nothing is read, written or sent.
 */
final class DiscordSection extends JPanel {
    private static final Map<Kind, String> FAMILIES = new EnumMap<>(Map.of(Kind.POTIONS, "Potions",
            Kind.DECANTS, "Decants", Kind.SAPLINGS, "Saplings", Kind.SETS, "Sets and godswords",
            Kind.CRAFTING, "Crafting", Kind.ALCH, "High alch", Kind.HERBS, "Herbs, per hour"));
    private static final Map<Kind, String> TIPS = new EnumMap<>(Map.of(
            Kind.POTIONS, "Smallest profit in 4 hours", Kind.DECANTS, "Smallest profit in 4 hours",
            Kind.SAPLINGS, "Smallest profit per batch", Kind.SETS, "Smallest profit per set",
            Kind.CRAFTING, "Smallest profit per item", Kind.ALCH, "Smallest profit per cast",
            Kind.HERBS, "Smallest profit per hour"));

    private final App app;
    private final Discord discord;  // null in test pictures
    private final JCheckBox enabled = new JCheckBox("Send notifications to Discord");
    private final JPasswordField address = new JPasswordField(28);
    private final JButton save = new JButton("Save");
    private final JButton test = new JButton("Test");
    private final JButton remove = new JButton("Remove");
    private final JCheckBox priceAlerts = new JCheckBox("Price alerts", true);
    private final JSpinner cooldown = new JSpinner(new SpinnerNumberModel(Discord.USUAL_COOLDOWN,
            Discord.MIN_COOLDOWN, Discord.MAX_COOLDOWN, 5));
    private final Map<Kind, JCheckBox> ticks = new EnumMap<>(Kind.class);
    private final Map<Kind, JSpinner> minimums = new EnumMap<>(Kind.class);
    private final JTextArea status = note("No webhook is saved.");
    private boolean busy, syncing;
    private int row;

    DiscordSection(App app, Prices prices) {
        super(new GridBagLayout());
        this.app = app;
        discord = app.discord;

        line(note("Anyone with the webhook address can post in that channel, so it is kept encrypted on this computer."));
        line(enabled);
        line(flow(new JLabel("Webhook address"), address, save, test, remove));
        line(status);
        line(flow(priceAlerts, new JLabel("Send the same conversion again after"), cooldown, new JLabel("minutes")));
        line(new JLabel("Conversion alerts, from this profit in gp:"));
        JPanel families = new JPanel(new WrapLayout(0, 4));
        for (Kind kind : Kind.values()) {
            JCheckBox tick = new JCheckBox(FAMILIES.get(kind));
            JSpinner minimum = new JSpinner(new SpinnerNumberModel(Long.valueOf(0), Long.valueOf(0),
                    Long.valueOf(1_000_000_000), Long.valueOf(kind == Kind.ALCH ? 100 : 10_000)));
            JSpinner.NumberEditor editor = new JSpinner.NumberEditor(minimum, "#,##0");
            editor.getTextField().setColumns(8);
            minimum.setEditor(editor);
            tick.setToolTipText(TIPS.get(kind));
            minimum.setToolTipText(TIPS.get(kind));
            ticks.put(kind, tick);
            minimums.put(kind, minimum);
            JPanel pair = flow(tick, minimum);
            pair.setBorder(BorderFactory.createEmptyBorder(0, 0, 0, 24));
            families.add(pair);
            tick.addActionListener(e -> changed());
            minimum.addChangeListener(e -> changed());
        }
        WrapLayout.follow(families);
        line(families);

        enabled.addActionListener(e -> changed());
        priceAlerts.addActionListener(e -> changed());
        cooldown.addChangeListener(e -> changed());
        save.addActionListener(e -> save());
        address.addActionListener(e -> save());
        test.addActionListener(e -> test());
        remove.addActionListener(e -> run(() -> {
            discord.removeWebhook();
            return "";
        }));
        show("");
        if (discord != null) {
            discord.onStatus(() -> SwingUtilities.invokeLater(() -> {
                if (!busy) {
                    show("");
                }
            }));
            prices.onChange(arrived -> {
                if (arrived) {
                    conversions(prices);
                }
            });
        }
    }

    /** Works out the conversions in the background, only when something is to be sent. */
    private void conversions(Prices prices) {
        var market = prices.market();
        if (market == null || !discord.wantsConversions()) {
            return;
        }
        var blocked = app.settings().blocked().stream().map(i -> i.id()).collect(Collectors.toSet());
        app.background(() -> {
            Conversions.SixHours six = null;
            try {
                six = Conversions.SixHours.load(market.world());
            } catch (java.io.IOException e) {
                Log.info("Discord: no 6-hour volumes, so no potions or saplings this time.");
            }
            discord.conversions(market.world(), Conversions.compute(market, six, blocked));
            return true;
        }, done -> {}, error -> {});
    }

    private void changed() {
        if (syncing || discord == null) {
            return;
        }
        Map<Kind, Discord.Family> families = new EnumMap<>(Kind.class);
        for (Kind kind : Kind.values()) {
            families.put(kind, new Discord.Family(ticks.get(kind).isSelected(),
                    ((Number) minimums.get(kind).getValue()).longValue()));
        }
        discord.set(new Discord.Config(enabled.isSelected(), priceAlerts.isSelected(),
                ((Number) cooldown.getValue()).intValue(), families));
        app.quietly(() -> {
            discord.write();
            return true;
        }, done -> {}, error -> status.setText(App.reason(error)));
    }

    private void save() {
        char[] typed = address.getPassword();
        address.setText("");
        if (typed.length == 0) {
            show("Paste the webhook address first.");
            return;
        }
        run(() -> {
            discord.saveWebhook(typed);
            return "";
        });
    }

    /** An address that was just typed is saved first. */
    private void test() {
        char[] typed = address.getPassword();
        address.setText("");
        run(() -> {
            try {
                if (typed.length > 0) {
                    discord.saveWebhook(typed);
                }
                discord.test();
                return "";
            } finally {
                Arrays.fill(typed, '\0');
            }
        });
    }

    /** work returns a text for the status line, or "" for the usual one. */
    private void run(Callable<String> work) {
        if (discord == null || busy) {
            return;
        }
        busy = true;
        show("Working...");
        app.quietly(work, message -> {
            busy = false;
            show(message);
        }, error -> {
            busy = false;
            show(App.reason(error));
        });
    }

    private void show(String message) {
        boolean saved = discord != null && discord.hasWebhook();
        Discord.Config config = discord != null ? discord.config()
                : new Discord.Config(false, true, Discord.USUAL_COOLDOWN, Map.of());
        syncing = true;
        enabled.setSelected(config.enabled());
        priceAlerts.setSelected(config.priceAlerts());
        cooldown.setValue(config.cooldownMinutes());
        for (Kind kind : Kind.values()) {
            ticks.get(kind).setSelected(config.families().get(kind).on());
            minimums.get(kind).setValue(config.families().get(kind).minimum());
        }
        syncing = false;
        enabled.setEnabled(saved && !busy);
        save.setEnabled(!busy);
        test.setEnabled(!busy);
        remove.setEnabled(saved && !busy);
        status.setText(!message.isEmpty() ? message : discord == null ? "No webhook is saved." : discord.status());
    }

    private void line(JComponent component) {
        GridBagConstraints c = new GridBagConstraints();
        c.gridy = row++;
        c.weightx = 1;
        c.anchor = GridBagConstraints.WEST;
        c.fill = GridBagConstraints.HORIZONTAL;
        c.insets = new Insets(row == 1 ? 0 : 4, 0, 0, 0);
        add(component, c);
    }

    private static JTextArea note(String content) {
        JTextArea area = new JTextArea(content);
        area.setEditable(false);
        area.setFocusable(false);
        area.setLineWrap(true);
        area.setWrapStyleWord(true);
        area.setOpaque(false);
        area.setBorder(BorderFactory.createEmptyBorder());
        return area;
    }

    private static JPanel flow(JComponent... parts) {
        JPanel panel = new JPanel(new FlowLayout(FlowLayout.LEFT, 0, 0));
        for (int i = 0; i < parts.length; i++) {
            if (i > 0) {
                panel.add(Box.createHorizontalStrut(10));
            }
            panel.add(parts[i]);
        }
        return panel;
    }
}
