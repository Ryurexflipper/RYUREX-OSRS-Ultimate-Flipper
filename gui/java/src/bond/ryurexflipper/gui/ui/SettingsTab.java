package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Account;
import bond.ryurexflipper.gui.core.AppFiles;
import bond.ryurexflipper.gui.core.Model;
import bond.ryurexflipper.gui.core.Model.ImportPreview;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.SiteTheme;
import bond.ryurexflipper.gui.core.Store;
import com.formdev.flatlaf.FlatClientProperties;
import java.awt.BorderLayout;
import java.awt.Desktop;
import java.awt.Dimension;
import java.awt.FlowLayout;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.awt.Rectangle;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;
import javax.swing.*;
import javax.swing.event.DocumentEvent;
import javax.swing.event.DocumentListener;

/** Looks, refreshing, blocked items, the import and where things are. */
final class SettingsTab extends JPanel implements Scrollable {
    private final App app;
    private final Runnable imported;
    private final JTextField search = new JTextField();
    private final DefaultListModel<Item> blocked = new DefaultListModel<>();
    private final JList<Item> list = new JList<>(blocked);
    private static final Map<String, String> THEMES = new LinkedHashMap<>();
    static {
        THEMES.put(Model.THEME_SITE, "Same as website");
        THEMES.put(Model.THEME_DARK, "Dark");
        THEMES.put(Model.THEME_LIGHT, "Light");
        SiteTheme.labels().forEach((mode, label) -> {
            if (!mode.equals("custom")) {  // its colours are on the website: "Same as website" shows them
                THEMES.put(mode, label);
            }
        });
    }
    private final JComboBox<String> theme = new JComboBox<>(THEMES.keySet().toArray(new String[0]));
    private final JButton syncTheme = new JButton("Sync now");
    private final JTextArea themeState = text("");
    /** 0: follows the window. */
    private final JComboBox<Integer> size = new JComboBox<>(sizes());
    private final JLabel sizeState = new JLabel();
    private boolean syncing;
    private final JSpinner interval = new JSpinner(new SpinnerNumberModel(60, 30, 3600, 10));
    private final JButton importButton = new JButton("Import from the Python app");
    private final JLabel blockedTitle = heading("Blocked items");
    private final JTextField server = new JTextField(Account.DEFAULT_SERVER, 24);
    private final JPasswordField key = new JPasswordField(24);
    private final JButton login = new JButton("Log in");
    private final JButton logout = new JButton("Log out");
    private final JTextArea accountState = text("Reading the account...");
    private final JTextArea historyState = text("");
    private final JCheckBox syncOn = new JCheckBox("Sync favorites, blocked items and alerts with my account");
    private final JButton syncRun = new JButton("Sync now");
    private final JButton syncReview = new JButton("Review changes...");
    private final JTextArea syncState = text("");
    private String shownServer = Account.DEFAULT_SERVER;
    private boolean loggingIn;
    private int row;

    SettingsTab(App app, Prices prices, SyncControl control, Runnable imported) {
        super(new GridBagLayout());
        this.app = app;
        this.imported = imported;
        setBorder(BorderFactory.createEmptyBorder(14, 6, 10, 6));

        theme.setMaximumRowCount(THEMES.size());
        theme.setRenderer(new DefaultListCellRenderer() {
            @Override public java.awt.Component getListCellRendererComponent(JList<?> l, Object value, int i, boolean sel, boolean focus) {
                return super.getListCellRendererComponent(l, THEMES.get(value), i, sel, focus);
            }
        });
        theme.addActionListener(e -> {
            if (!syncing) {
                app.update(d -> d.theme = (String) theme.getSelectedItem());
                app.showTheme();
                showThemeState();
            }
        });
        syncTheme.addActionListener(e -> {
            app.refreshAccount(error -> app.messages.post("Could not get the theme from the website: " + App.reason(error)));
            showThemeState();
        });
        line(heading("Appearance"), 0);
        line(flow(new JLabel("Theme"), theme, syncTheme), 0);
        line(themeState, 2);
        size.setMaximumRowCount(size.getItemCount());
        size.setRenderer(new DefaultListCellRenderer() {
            @Override public java.awt.Component getListCellRendererComponent(JList<?> l, Object value, int i, boolean sel, boolean focus) {
                String name = value instanceof Integer n && n > 0 ? n + "%" : "Automatic (follows the window)";
                return super.getListCellRendererComponent(l, name, i, sel, focus);
            }
        });
        size.addActionListener(e -> {
            if (!syncing) {
                app.update(d -> d.uiScale = (Integer) size.getSelectedItem());
                app.rescale();
            }
        });
        line(flow(new JLabel("Size of text and controls"), size, sizeState), 4);

        interval.addChangeListener(e -> {
            app.update(d -> d.refreshSeconds = ((Number) interval.getValue()).intValue());
            prices.stateChanged();
        });
        line(heading("Refresh"), 14);
        line(flow(new JLabel("Refresh prices every"), interval, new JLabel("seconds (30 or more)")), 0);

        login.addActionListener(e -> logIn());
        key.addActionListener(e -> logIn());
        logout.addActionListener(e -> logOut());
        line(heading("Account"), 14);
        line(text("Login is needed for \"Open in RuneLite plugin\", tracking and sync, not for prices or history."), 0);
        line(flow(new JLabel("Server"), server), 2);
        line(flow(new JLabel("API key"), key, login, logout), 0);
        line(accountState, 2);
        syncOn.addActionListener(e -> {
            if (syncOn.isSelected()) {
                syncOn.setSelected(false);  // only "Sync" in the preview switches it on
                control.preview();
            } else {
                control.switchOff();
            }
        });
        syncRun.addActionListener(e -> control.syncNow());
        syncReview.addActionListener(e -> control.preview());
        line(syncOn, 8);
        line(text("Alerts synced to the account also show up on the website and in the RuneLite plugin."
                + " Before it is switched on you see what would change."), 0);
        line(flow(syncRun, syncReview), 2);
        line(syncState, 2);
        Runnable showSync = () -> showSync(control.available(), control.on(), control.busy(), control.review(),
                control.status());
        control.onState(showSync);
        app.onAccount(showSync);
        showSync.run();

        line(heading("Discord"), 14);
        line(new DiscordSection(app, prices), 0);

        line(heading("Saved history"), 14);
        line(historyState, 0);
        app.history.onStatus(historyState::setText);
        app.onAccount(this::showAccount);

        search.putClientProperty(FlatClientProperties.PLACEHOLDER_TEXT, "Search blocked items");
        search.putClientProperty(FlatClientProperties.TEXT_FIELD_SHOW_CLEAR_BUTTON, true);
        search.setPreferredSize(new Dimension(280, 32));
        search.getDocument().addDocumentListener(new DocumentListener() {
            @Override public void insertUpdate(DocumentEvent e) { refresh(); }
            @Override public void removeUpdate(DocumentEvent e) { refresh(); }
            @Override public void changedUpdate(DocumentEvent e) { refresh(); }
        });
        JButton unblock = new JButton("Unblock");
        unblock.setEnabled(false);
        unblock.addActionListener(e -> unblock());
        list.addListSelectionListener(e -> unblock.setEnabled(!list.isSelectionEmpty()));
        list.getInputMap().put(KeyStroke.getKeyStroke("DELETE"), "unblock");
        list.getActionMap().put("unblock", new AbstractAction() {
            @Override public void actionPerformed(java.awt.event.ActionEvent e) { unblock(); }
        });
        list.setCellRenderer(new DefaultListCellRenderer() {
            @Override public java.awt.Component getListCellRendererComponent(JList<?> l, Object value, int i, boolean sel, boolean focus) {
                putClientProperty("html.disable", true);
                return super.getListCellRendererComponent(l, ((Item) value).name(), i, sel, focus);
            }
        });
        list.setVisibleRowCount(5);
        JScrollPane scroll = new JScrollPane(list);
        scroll.setPreferredSize(new Dimension(420, 130));
        line(blockedTitle, 14);
        line(flow(search, unblock), 0);
        line(scroll, 4);

        boolean python = Files.isRegularFile(AppFiles.pythonConfig());
        importButton.setEnabled(python);
        importButton.addActionListener(e -> importFromPython(false));
        line(heading("Python app"), 14);
        line(flow(importButton), 0);
        line(new JLabel(python ? "Adds favorites, blocked items, alerts and presets to what you have here. Nothing else is read."
                : "No settings of the Python app found."), 2);

        JButton logs = new JButton("Open log folder");
        logs.addActionListener(e -> app.background(() -> {
            Path folder = AppFiles.logs();
            Files.createDirectories(folder);
            Desktop.getDesktop().open(folder.toFile());
            return folder;
        }, ok -> {}, error -> app.messages.error("Could not open the log folder: " + App.reason(error))));
        line(heading("About"), 14);
        line(flow(logs), 0);
        line(new JLabel("Version " + Main.VERSION), 6);
        line(text("Settings are in " + AppFiles.config()), 2);

        GridBagConstraints rest = new GridBagConstraints();
        rest.gridy = row;
        rest.weighty = 1;
        add(new JPanel(), rest);
        app.onListsChanged(this::refresh);
        sync();
    }

    private void showAccount() {
        showThemeState();
        Account account = app.account();
        Account.State state = account == null ? null : account.state();
        boolean in = state != null && state.loggedIn();
        login.setEnabled(state != null && !loggingIn);
        logout.setEnabled(in && !loggingIn);
        if (state != null && !state.server().equals(shownServer)) {  // leaves alone what the user is typing
            shownServer = state.server();
            server.setText(shownServer);
        }
        accountState.setText(state == null ? "Reading the account..." : loggingIn ? "Checking the key..."
                : in ? describe(state) : "Not logged in");
    }

    void showSync(boolean available, boolean on, boolean busy, boolean review, String status) {
        syncOn.setEnabled(available && (on || !busy));
        syncOn.setSelected(on);
        syncRun.setVisible(on);
        syncRun.setEnabled(!busy);
        syncReview.setVisible(review);
        syncReview.setEnabled(!busy);
        syncState.setText(status);
    }

    private static String describe(Account.State state) {
        StringBuilder text = new StringBuilder("Logged in as " + state.label());
        if (!state.role().isEmpty()) {
            text.append("\nRole: ").append(state.role());
        }
        if (!state.osrsName().isEmpty()) {
            text.append("\nOSRS name: ").append(state.osrsName());
        }
        text.append("\nDiscord: ").append(state.discordVerified() ? "verified" : "not marked as verified on the website");
        if (!state.keySaved()) {
            text.append("\nThis run only: the key could not be encrypted, so it is not saved.");
        }
        return text.toString();
    }

    private void logIn() {
        Account account = app.account();
        char[] secret = key.getPassword();
        key.setText("");
        if (account == null || loggingIn || secret.length == 0) {
            Arrays.fill(secret, '\0');
            return;
        }
        String address = server.getText().trim();
        loggingIn = true;
        showAccount();
        app.quietly(() -> {
            try {
                return account.login(address, secret);
            } finally {
                Arrays.fill(secret, '\0');
            }
        }, state -> {
            loggingIn = false;
            app.accountChanged();
        }, error -> {
            loggingIn = false;
            showAccount();
            accountState.setText("Login failed: " + App.reason(error));
        });
    }

    private void logOut() {
        Account account = app.account();
        key.setText("");
        app.quietly(() -> {
            account.logout();
            return account;
        }, done -> app.accountChanged(), error -> {
            app.accountChanged();  // logged out all the same: only the file could not be changed
            accountState.setText("Logout failed: " + App.reason(error));
        });
    }

    private static Integer[] sizes() {
        List<Integer> all = new java.util.ArrayList<>(Model.UI_SCALES);
        all.add(0, 0);
        return all.toArray(new Integer[0]);
    }

    /** choice: as in the settings; percent: what is on screen. */
    void showSize(int choice, int percent) {
        boolean before = syncing;
        syncing = true;
        size.setSelectedItem(choice);
        syncing = before;
        sizeState.setText(choice == 0 ? "now " + percent + "%"
                : percent < choice ? "limited to " + percent + "% so that everything fits" : "");
    }

    void sync() {
        showSize(app.settings().uiScale(), Scaling.percent());
        showThemeState();
        interval.setValue(Math.max(30, Math.min(3600, app.settings().refreshSeconds())));
        refresh();
    }

    /** Which theme is chosen, and where the one of the website stands. */
    private void showThemeState() {
        Account account = app.account();
        SiteTheme site = account == null ? null : account.theme();
        boolean in = account != null && account.state().loggedIn();
        String choice = app.settings().theme();
        boolean follows = choice.equals(Model.THEME_SITE) || choice.equals(Model.THEME_NONE) && site != null && site.chosen();
        syncing = true;
        theme.setSelectedItem(follows ? Model.THEME_SITE : choice.equals(Model.THEME_NONE) ? Model.THEME_DARK : choice);
        syncing = false;
        syncTheme.setEnabled(in && !app.refreshing());
        String state = !in ? "Log in below to use the theme of your website account."
                : app.refreshing() ? "Asking the website..."
                : site == null ? "The theme on the website is not known yet."
                : site.chosen() ? "On the website: " + SiteTheme.labels().get(site.mode()) + "."
                : "No theme is saved in your website account.";
        themeState.setText(in ? state + " After changing it there, press Sync on the website." : state);
    }

    private void refresh() {
        String query = search.getText().trim().toLowerCase(Locale.ROOT);
        List<Item> all = app.settings().blocked();
        blocked.clear();
        all.stream().filter(i -> i.name().toLowerCase(Locale.ROOT).contains(query)).forEach(blocked::addElement);
        blockedTitle.setText("Blocked items (" + all.size() + ")");
    }

    private void unblock() {
        Set<Integer> ids = list.getSelectedValuesList().stream().map(Item::id).collect(Collectors.toSet());
        if (!ids.isEmpty()) {
            app.update(d -> d.blocked.removeIf(i -> ids.contains(i.id())));
            app.listsChanged();
        }
    }

    /** Shows what would come in and asks first. offer: the one question on the first start. */
    void importFromPython(boolean offer) {
        Path config = AppFiles.pythonConfig();
        importButton.setEnabled(false);
        app.background(() -> Store.previewImport(config), (ImportPreview p) -> {
            importButton.setEnabled(true);
            if (p.favorites() + p.blocked() + p.alerts() + p.presets() == 0) {
                if (!offer) {
                    app.messages.post("The Python app has nothing to import.");
                }
                return;
            }
            String text = (offer ? "Settings of the Python app were found. Bring them in?\n\n"
                    : "Import from the Python app? What is already here is not added twice.\n\n")
                    + p.favorites() + " favorites\n" + p.blocked() + " blocked items\n" + p.alerts() + " alerts\n" + p.presets() + " presets";
            if (JOptionPane.showConfirmDialog(SwingUtilities.getWindowAncestor(app.messages), text, "Import from the Python app",
                    JOptionPane.OK_CANCEL_OPTION) != JOptionPane.OK_OPTION) {
                return;
            }
            app.background(() -> {
                app.store.importFrom(config);
                return p;
            }, done -> {
                imported.run();
                app.listsChanged();
                app.messages.post("Imported from the Python app.");
            }, error -> app.messages.error("Import failed: " + App.reason(error)));
        }, error -> {
            importButton.setEnabled(true);
            app.messages.error("Could not read the Python app's settings: " + App.reason(error));
        });
    }

    private void line(JComponent component, int above) {
        GridBagConstraints c = new GridBagConstraints();
        c.gridy = row++;
        c.weightx = 1;
        c.anchor = GridBagConstraints.WEST;
        c.insets = new Insets(above, 8, 4, 8);
        if (component instanceof JTextArea || component instanceof DiscordSection) {
            c.fill = GridBagConstraints.HORIZONTAL;
        }
        add(component, c);
    }

    /** A line that wraps instead of being cut off. */
    private static JTextArea text(String content) {
        JTextArea area = new JTextArea(content);
        area.setEditable(false);
        area.setFocusable(false);
        area.setLineWrap(true);
        area.setWrapStyleWord(true);
        area.setOpaque(false);
        area.setBorder(BorderFactory.createEmptyBorder());
        return area;
    }

    private static JLabel heading(String text) {
        JLabel label = new JLabel(text);
        label.putClientProperty(FlatClientProperties.STYLE, "font: bold +4");
        return label;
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

    @Override public boolean getScrollableTracksViewportWidth() { return true; }
    @Override public boolean getScrollableTracksViewportHeight() {
        return getParent() != null && getParent().getHeight() >= getPreferredSize().height;
    }
    @Override public Dimension getPreferredScrollableViewportSize() { return getPreferredSize(); }
    @Override public int getScrollableUnitIncrement(Rectangle r, int orientation, int direction) { return 16; }
    @Override public int getScrollableBlockIncrement(Rectangle r, int orientation, int direction) { return r.height - 16; }
}
