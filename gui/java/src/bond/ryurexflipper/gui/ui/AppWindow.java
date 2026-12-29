package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Account;
import com.formdev.flatlaf.FlatClientProperties;
import java.awt.BorderLayout;
import java.awt.Color;
import java.awt.Dimension;
import java.awt.GraphicsEnvironment;
import java.awt.Rectangle;
import java.awt.event.ActionEvent;
import java.awt.event.ComponentAdapter;
import java.awt.event.ComponentEvent;
import java.awt.event.KeyEvent;
import java.awt.event.WindowAdapter;
import java.awt.event.WindowEvent;
import javax.swing.*;

/** The one window: the tabs, floating notices and the status line. */
final class AppWindow {
    final JFrame frame = new JFrame(Main.TITLE);
    final JTabbedPane tabs = new JTabbedPane();
    final FlippingTab flipping;
    final SlotAdvisorTab slots;
    final SettingsTab settings;
    final ScansTab scans;
    final TrackingTab tracking;
    final Prices prices;
    private final App app;
    private final Notifier notifier;
    private final JLabel status = new JLabel("Loading prices...") {
        @Override public Color getForeground() {  // follows a change of theme
            return statusBad ? Theme.bad() : UIManager.getColor("Label.foreground");
        }
    };
    private final JLabel countdown = new JLabel();
    private final JButton account = new JButton();
    private String roleColour = "";
    private final JLabel role = new JLabel() {
        @Override public Color getForeground() { return App.readable(roleColour); }  // follows a change of theme
    };
    private boolean statusBad;
    private Dimension normalSize;
    /** The factor that follows the window, in percent; used also to limit a fixed choice. */
    private int automatic = 100;
    private final javax.swing.Timer resized = new javax.swing.Timer(200, e -> {
        if (Scaling.dragging()) {
            ((javax.swing.Timer) e.getSource()).restart();
        } else {
            rescale();
        }
    });
    /** The chart opened from a row menu; null while its window is closed. */
    private ChartPane rowChart;

    AppWindow(App app, Runnable onExit) {
        this.app = app;
        notifier = new Notifier(app);
        prices = new Prices(app, notifier);
        flipping = new FlippingTab(app, prices, this::status);
        WatchlistTab watchlist = new WatchlistTab(app, prices);
        slots = new SlotAdvisorTab(app, prices);
        settings = new SettingsTab(app, prices, new SyncControl(app, prices), this::imported);
        scans = new ScansTab(app, prices, notifier);  // made here: its alerts run also when it is never opened
        app.onOpenChart(this::openChart);
        prices.onChange(arrived -> {
            if (rowChart != null && arrived) {
                rowChart.show(rowChart.item(), rowChart.itemName(), true);
            }
        });
        prices.onState(() -> {
            countdown.setText(prices.countdown());
            flipping.bar.loading(prices.loading());
        });

        JScrollPane settingsScroll = new JScrollPane(settings);
        settingsScroll.setBorder(BorderFactory.createEmptyBorder());
        tabs.addTab("Flipping", flipping);
        tabs.addTab("Watchlist", watchlist);
        tabs.addTab("Conversions", new ConversionsTab(app, prices));
        tabs.addTab("Slot Advisor", slots);
        tabs.addTab("Suggested slots", new SuggestedSlotsTab(app, prices));
        tabs.addTab("Scans", scans);
        tabs.addTab("Analytics", new AnalyticsTab(app, prices));
        tracking = new TrackingTab(app, prices);
        tabs.addTab("Tracking", tracking);
        tabs.addTab("Settings", settingsScroll);
        tabs.putClientProperty(FlatClientProperties.TABBED_PANE_TRAILING_COMPONENT, accountCorner());
        app.onAccount(this::showAccount);
        showAccount();
        tabs.setMnemonicAt(0, KeyEvent.VK_F);
        tabs.setMnemonicAt(1, KeyEvent.VK_W);
        tabs.setMnemonicAt(2, KeyEvent.VK_C);
        tabs.setMnemonicAt(3, KeyEvent.VK_A);
        tabs.setMnemonicAt(4, KeyEvent.VK_G);
        tabs.setMnemonicAt(5, KeyEvent.VK_D);
        tabs.setMnemonicAt(6, KeyEvent.VK_N);
        tabs.setMnemonicAt(7, KeyEvent.VK_T);
        tabs.setMnemonicAt(8, KeyEvent.VK_S);

        JPanel foot = new JPanel(new BorderLayout(12, 0));
        status.setMinimumSize(new Dimension(10, 10));
        status.putClientProperty("html.disable", true);
        foot.add(status);
        JPanel corner = new JPanel(new BorderLayout(10, 0));
        corner.add(app.messages.button, BorderLayout.WEST);
        corner.add(countdown);
        foot.add(corner, BorderLayout.EAST);
        JPanel root = new JPanel(new BorderLayout(0, 8));
        root.setBorder(BorderFactory.createEmptyBorder(8, 14, 10, 14));
        // The notices stay above the bar with limits, on the tabs that have one.
        root.add(app.messages.over(tabs, () -> switch (tabs.getSelectedIndex()) {
            case 0 -> flipping.bar.getHeight() + Scaling.px(18);
            case 2, 3, 4, 6 -> Scaling.px(50);  // the Scans tab has its bar at the top
            default -> Scaling.px(10);
        }));
        tabs.addChangeListener(e -> app.messages.getParent().revalidate());
        root.add(foot, BorderLayout.SOUTH);
        frame.setContentPane(root);
        frame.setIconImages(java.util.List.of(Notifier.icon(16), Notifier.icon(32), Notifier.icon(64)));
        place();

        frame.setDefaultCloseOperation(JFrame.DO_NOTHING_ON_CLOSE);
        frame.addWindowListener(new WindowAdapter() {
            @Override public void windowClosing(WindowEvent e) {
                save();
                notifier.close();
                onExit.run();
            }
        });
        frame.addWindowFocusListener(new WindowAdapter() {
            @Override public void windowGainedFocus(WindowEvent e) { app.windowFocused(); }
        });
        frame.addComponentListener(new ComponentAdapter() {
            @Override public void componentResized(ComponentEvent e) {
                if (frame.getExtendedState() == JFrame.NORMAL) {
                    normalSize = frame.getSize();
                }
                if (!app.testing) {  // test pictures give the size themselves
                    resized.restart();
                }
            }
        });
        resized.setRepeats(false);
        app.onRescale(this::rescale);
        key("F5", () -> prices.load(true));
        key("control F", () -> {
            tabs.setSelectedIndex(0);
            flipping.focusSearch();
        });
    }

    /** One window for the charts of the row menus; the next item takes its place. */
    private void openChart(int id, String name) {
        if (rowChart == null) {
            ChartPane pane = new ChartPane(app, prices);
            pane.near(frame);
            pane.onClosed(() -> {
                pane.release();
                rowChart = null;
            });
            rowChart = pane;
        }
        rowChart.show(id, name, false);
        rowChart.enlarge();
    }

    /** Who is logged in, on the line of the tabs. */
    private JComponent accountCorner() {
        account.putClientProperty("html.disable", true);
        role.putClientProperty("html.disable", true);
        account.putClientProperty(FlatClientProperties.BUTTON_TYPE, FlatClientProperties.BUTTON_TYPE_TOOLBAR_BUTTON);
        account.addActionListener(e -> tabs.setSelectedIndex(tabs.getTabCount() - 1));
        JPanel corner = new JPanel();
        corner.setOpaque(false);
        corner.setLayout(new BoxLayout(corner, BoxLayout.X_AXIS));
        corner.add(Box.createHorizontalGlue());
        corner.add(role);
        corner.add(Box.createHorizontalStrut(6));
        corner.add(account);
        return corner;
    }

    private void showAccount() {
        Account.State state = app.account() == null ? null : app.account().state();
        boolean in = state != null && state.loggedIn();
        String name = in ? state.label() : state == null ? "" : "Not logged in";
        int length = name.codePointCount(0, name.length());
        account.setText(length <= 24 ? name : name.substring(0, name.offsetByCodePoints(0, 23)) + "\u2026");
        account.setToolTipText(in ? "Logged in as " + name + ". Click for the account settings." : "Log in on the Settings tab");
        roleColour = in ? state.roleColour() : "";
        role.setText(in ? state.role() : "");
        tabs.revalidate();
    }

    /** After an import everything on screen may differ. */
    private void imported() {
        flipping.reload();
        settings.sync();
        prices.checkAlerts();
    }

    private void rescale() {
        rescale(frame.getWidth(), frame.getHeight());
    }

    /** The factor for a window of this size. */
    void rescale(int width, int height) {
        automatic = Scaling.automatic(automatic, width, height);
        int choice = app.settings().uiScale();
        Scaling.set(Scaling.effective(choice, automatic));
        settings.showSize(choice, Scaling.percent());
    }

    void open() {
        rescale();  // before it is shown, so nothing jumps
        frame.setVisible(true);
        SwingUtilities.invokeLater(() -> flipping.placeDivider(app.settings().dividerLocation()));
        prices.start();
    }

    private void place() {
        Rectangle screen = GraphicsEnvironment.getLocalGraphicsEnvironment().getMaximumWindowBounds();
        int width = app.settings().windowWidth() > 0 ? app.settings().windowWidth() : 1400;
        int height = app.settings().windowHeight() > 0 ? app.settings().windowHeight() : 860;
        // A screen at 150% scaling can be smaller than the saved size.
        width = Math.max(1000, Math.min(width, screen.width));
        height = Math.max(600, Math.min(height, screen.height));
        frame.setMinimumSize(new Dimension(1000, 600));
        frame.setSize(width, height);
        frame.setLocationRelativeTo(null);
        normalSize = frame.getSize();
    }

    private void save() {
        int divider = flipping.dividerLocation();
        app.update(d -> {
            d.windowWidth = normalSize.width;
            d.windowHeight = normalSize.height;
            d.dividerLocation = divider;
        });
    }

    private void status(String text, boolean bad) {
        statusBad = bad;
        status.setText(text);
        status.setToolTipText(text);
        status.repaint();
    }

    private void key(String stroke, Runnable action) {
        JComponent root = frame.getRootPane();
        root.getInputMap(JComponent.WHEN_IN_FOCUSED_WINDOW).put(KeyStroke.getKeyStroke(stroke), stroke);
        root.getActionMap().put(stroke, new AbstractAction() {
            @Override public void actionPerformed(ActionEvent e) { action.run(); }
        });
    }
}
