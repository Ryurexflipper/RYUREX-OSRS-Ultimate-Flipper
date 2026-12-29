package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Account;
import bond.ryurexflipper.gui.core.AppFiles;
import bond.ryurexflipper.gui.core.ChartColourSync;
import bond.ryurexflipper.gui.core.ChartStyle;
import bond.ryurexflipper.gui.core.Discord;
import bond.ryurexflipper.gui.core.Log;
import bond.ryurexflipper.gui.core.Model;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.Model.Settings;
import bond.ryurexflipper.gui.core.Store;
import bond.ryurexflipper.gui.core.ViewSizes;
import com.formdev.flatlaf.FlatLaf;
import java.awt.Color;
import java.awt.Desktop;
import java.awt.Toolkit;
import java.awt.datatransfer.StringSelection;
import java.net.URI;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.BiConsumer;
import java.util.function.Consumer;
import javax.swing.JMenuItem;
import javax.swing.JPopupMenu;
import javax.swing.SwingUtilities;

/** What the tabs share: settings, worker threads, messages and the actions on an item. Swing thread only. */
final class App {
    final Store store;
    /** Test pictures: nothing is saved, no dialogs, no sounds. */
    final boolean testing;
    /** Column widths and dividers set by hand. */
    final ViewSizes sizes;
    final MessageBar messages = new MessageBar();
    final HistoryKeeper history = new HistoryKeeper();
    /** Null in test pictures. */
    final Discord discord;
    private final List<Runnable> accountListeners = new ArrayList<>();
    private static final long FOCUS_NANOS = 5 * 60 * 1_000_000_000L;
    private Account account;
    private boolean refreshing;
    private long lastRefresh = System.nanoTime() - FOCUS_NANOS;
    private final List<Runnable> listListeners = new ArrayList<>();
    private Settings unsaved;
    private BiConsumer<Integer, String> chartOpener = (id, name) -> {};
    private final ExecutorService worker = Executors.newFixedThreadPool(4, r -> {
        Thread t = new Thread(r, "ui-worker");
        t.setDaemon(true);
        return t;
    });

    App(Store store, boolean testing) {
        this.store = store;
        this.testing = testing;
        sizes = testing ? new ViewSizes() : new ViewSizes(AppFiles.config());
        unsaved = testing ? store.get() : null;
        discord = testing ? null : new Discord(AppFiles.config());
        if (!testing) {
            ChartStyle.shared().open(AppFiles.config());
            ChartColourSync colours = new ChartColourSync(ChartStyle.shared());
            onAccount(() -> colours.follow(account));
        }
    }

    private Runnable rescaler = () -> {};

    /** The window decides the size of text and controls: from its own size and the choice in the settings. */
    void rescale() { rescaler.run(); }

    void onRescale(Runnable action) { rescaler = action; }

    /** The large chart of this item, in a window of its own. */
    void openChart(int id, String name) {
        chartOpener.accept(id, name);
    }

    void onOpenChart(BiConsumer<Integer, String> opener) {
        chartOpener = opener;
    }

    /** Reads the saved login in the background: decrypting the key can take a moment. */
    void loadAccount() {
        quietly(() -> new Account(AppFiles.config()), loaded -> {
            account = loaded;
            accountChanged();
            if (!testing && loaded.state().loggedIn()) {  // the name, role or theme may have changed on the website
                refreshAccount(error -> messages.error(
                        "Could not check the saved login: " + reason(error) + " The saved key is kept."));
            }
        }, error -> messages.error("Could not read the saved login: " + reason(error)));
    }

    /** Asks the website again; one request at a time. */
    void refreshAccount(Consumer<Throwable> failed) {
        if (account == null || !account.state().loggedIn() || refreshing) {
            return;
        }
        refreshing = true;
        lastRefresh = System.nanoTime();
        quietly(account::refresh, state -> {
            refreshing = false;
            accountChanged();
        }, error -> {
            refreshing = false;
            accountChanged();
            failed.accept(error);
        });
    }

    boolean refreshing() {
        return refreshing;
    }

    /** The window came back to the front: the theme may have been changed on the website in the meantime. */
    void windowFocused() {
        String choice = settings().theme();
        boolean follows = choice.equals(Model.THEME_SITE) || choice.equals(Model.THEME_NONE);
        if (!testing && follows && System.nanoTime() - lastRefresh > FOCUS_NANOS) {
            refreshAccount(error -> Log.info("The website theme was not refreshed."));
        }
    }

    /** Shows the chosen theme when it differs from the one on screen. */
    void showTheme() {
        if (Theme.apply(settings().theme(), account == null ? null : account.theme())) {
            Scaling.keepingPlaces(FlatLaf::updateUI);
        }
    }

    /** Null until it has been read. */
    Account account() {
        return account;
    }

    void onAccount(Runnable listener) {
        accountListeners.add(listener);
    }

    /** Call this after a login or logout. */
    void accountChanged() {
        showTheme();
        accountListeners.forEach(Runnable::run);
    }

    /** A "#rrggbb" from the server, moved towards the text colour until it is readable on this theme; or muted. */
    static Color readable(String hex) {
        if (hex == null || !hex.matches("#[0-9a-fA-F]{6}")) {
            return Theme.muted();
        }
        Color wanted = Color.decode(hex);
        Color result = wanted;
        for (double mix = 0.1; Theme.contrast(result, Theme.surface()) < 4.5 && mix <= 1; mix += 0.1) {
            result = Theme.mix(wanted, Theme.ink(), mix);
        }
        return result;
    }

    void openInPlugin(int id, String name) {
        Account current = account;
        if (current == null || !current.state().loggedIn()) {
            messages.post("To open items in the RuneLite plugin, log in first: Settings tab, Account.");
            return;
        }
        quietly(() -> current.openInPlugin(id, name), messages::post,
                e -> messages.error("Could not open in the plugin: " + reason(e)));
    }

    Settings settings() {
        return testing ? unsaved : store.get();
    }

    void update(Consumer<Draft> edit) {
        if (testing) {
            unsaved = Draft.change(unsaved, edit);
        } else {
            store.update(s -> Draft.change(s, edit));
        }
    }

    /** Called when favorites, blocked items or alerts changed. */
    void onListsChanged(Runnable listener) {
        listListeners.add(listener);
    }

    void listsChanged() {
        listListeners.forEach(Runnable::run);
    }

    <T> void background(Callable<T> work, Consumer<T> done, Consumer<Throwable> failed) {
        run(work, done, failed, true);
    }

    /** As background, but a failure is not written to the log: for work that handles the API key. */
    <T> void quietly(Callable<T> work, Consumer<T> done, Consumer<Throwable> failed) {
        run(work, done, failed, false);
    }

    private <T> void run(Callable<T> work, Consumer<T> done, Consumer<Throwable> failed, boolean log) {
        worker.execute(() -> {
            try {
                T result = work.call();
                SwingUtilities.invokeLater(() -> done.accept(result));
            } catch (Throwable e) {
                if (log) {
                    Log.error("Background work failed", e);
                }
                SwingUtilities.invokeLater(() -> failed.accept(e));
            }
        });
    }

    static String reason(Throwable e) {
        return e.getMessage() == null || e.getMessage().isBlank() ? e.getClass().getSimpleName() : e.getMessage();
    }

    void openSite(String name) {
        String url = AppFiles.itemUrl(name, settings().world());
        background(() -> {
            if (!url.startsWith("https://")) {
                throw new IllegalArgumentException("not an https address: " + url);
            }
            Desktop.getDesktop().browse(URI.create(url));
            return url;
        }, ok -> {}, e -> messages.error("Could not open the browser: " + reason(e)));
    }

    void copy(String text) {
        try {
            Toolkit.getDefaultToolkit().getSystemClipboard().setContents(new StringSelection(text), null);
        } catch (IllegalStateException e) {  // another program holds the clipboard
            messages.post("Could not copy: the clipboard is busy");
        }
    }

    boolean watched(int id) {
        return settings().favorites().contains(id);
    }

    void watch(int id, boolean on) {
        update(d -> {
            d.favorites.remove(Integer.valueOf(id));
            if (on) {
                d.favorites.add(id);
            }
        });
        listsChanged();
    }

    void block(Item item) {
        update(d -> {
            if (d.blocked.stream().noneMatch(b -> b.id() == item.id())) {
                d.blocked.add(item);
            }
        });
        messages.post("Blocked " + item.name() + ". Unblock it on the Settings tab.");
        listsChanged();
    }

    static JMenuItem menuItem(JPopupMenu menu, String text, Runnable action) {
        JMenuItem item = menu.add(text);
        item.addActionListener(e -> action.run());
        return item;
    }
}
