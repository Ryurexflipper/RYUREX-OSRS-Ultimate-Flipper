package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Account;
import bond.ryurexflipper.gui.core.AccountSync;
import bond.ryurexflipper.gui.core.AppFiles;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.PriceFeed;
import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.List;
import javax.swing.Timer;

/**
 * When the account sync runs: a few seconds after a list change, after start and login, and every 5 minutes. It only
 * runs while switched on. In test pictures there is no sync at all: nothing is read or written.
 */
final class SyncControl {
    private static final int SOON = 4_000, REGULAR = 5 * 60_000;
    private static final DateTimeFormatter CLOCK = DateTimeFormatter.ofPattern("d MMM HH:mm")
            .withZone(ZoneId.systemDefault());

    private final App app;
    private final Prices prices;
    private final AccountSync sync;  // null in test pictures
    private final Timer soon = new Timer(SOON, e -> auto());
    private final Timer regular = new Timer(REGULAR, e -> auto());
    private Runnable listener = () -> {};
    private String lists;
    private String problem = "";  // of a preview or of switching on
    private int session = -1;
    private boolean busy, review, pending;

    SyncControl(App app, Prices prices) {
        this.app = app;
        this.prices = prices;
        sync = app.testing ? null : new AccountSync(AppFiles.config(), app.store);
        if (sync == null) {
            return;
        }
        soon.setRepeats(false);
        regular.start();
        lists = lists();
        app.onListsChanged(() -> {
            String now = lists();
            if (!now.equals(lists)) {  // the price check reports the lists too, with nothing changed
                lists = now;
                soon.restart();
            }
        });
        app.onAccount(this::accountChanged);
        prices.onChange(arrived -> {
            if (arrived && pending) {  // the first run after start or login waits for the item names
                pending = false;
                auto();
            }
        });
    }

    void onState(Runnable listener) {
        this.listener = listener;
    }

    boolean available() {
        Account account = app.account();
        return sync != null && account != null && account.state().loggedIn();
    }

    boolean on() {
        return available() && sync.enabled();
    }

    boolean busy() {
        return busy;
    }

    /** True when a run stopped because it would remove a lot, or the lists changed after a preview. */
    boolean review() {
        return review && on();
    }

    String status() {
        if (!available()) {
            return "Log in to sync.";
        }
        if (busy) {
            return "Syncing...";
        }
        if (!problem.isEmpty()) {
            return problem;
        }
        if (!sync.enabled()) {
            return "Off.";
        }
        return sync.lastTime() == 0 ? "Not synced yet."
                : "Last sync " + CLOCK.format(Instant.ofEpochSecond(sync.lastTime())) + ": " + sync.lastText();
    }

    private void accountChanged() {
        Account account = app.account();
        if (account == null) {
            return;
        }
        sync.follow(account);
        if (account.session() != session) {
            session = account.session();
            problem = "";
            review = false;
            pending = prices.market() == null;
            soon.restart();
        }
        listener.run();
    }

    /** The lists as far as the account can see them. */
    private String lists() {
        var s = app.settings();
        StringBuilder text = new StringBuilder().append(s.favorites()).append(s.blocked());
        s.alerts().forEach(a -> text.append(a.id()).append(' ').append(a.buyBelow()).append(' ').append(a.sellAbove()).append(' ').append(a.spike()).append(';'));
        return text.toString();
    }

    private List<Item> items() {
        PriceFeed.Market market = prices.market();
        return market == null ? null : market.items();
    }

    private void auto() {
        if (!on() || !sync.due() || items() == null) {
            return;
        }
        if (busy) {
            soon.restart();
        } else {
            run(null);
        }
    }

    void syncNow() {
        if (on() && !busy) {
            if (items() == null) {
                problem = "The prices are not loaded yet; the item names are needed to sync.";
                listener.run();
            } else {
                run(null);
            }
        }
    }

    /** Reads both sides, shows what would happen and only then, when asked, does it. */
    void preview() {
        Account account = app.account();
        List<Item> items = items();
        if (!available() || busy || items == null) {
            problem = available() && items == null ? "The prices are not loaded yet; try again in a moment." : "";
            listener.run();
            return;
        }
        busy = true;
        problem = "";
        listener.run();
        app.quietly(() -> sync.preview(account, items), outcome -> {
            busy = false;
            if (outcome.plan() == null) {
                problem = outcome.text();
                listener.run();
                return;
            }
            listener.run();
            if (SyncDialog.confirm(app, outcome.plan()) && available() && !busy) {
                run(outcome.plan());
            }
        }, this::failed);
    }

    void switchOff() {
        if (sync != null) {
            sync.disable();
            soon.stop();
            problem = "";
            review = false;
            listener.run();
        }
    }

    private void run(AccountSync.Plan shown) {
        Account account = app.account();
        List<Item> items = items();
        if (items == null) {
            return;
        }
        busy = true;
        problem = "";
        listener.run();
        app.quietly(() -> sync.sync(account, items, shown), outcome -> {
            busy = false;
            if (outcome.type() == AccountSync.Type.CONFIRM && !review) {  // once, not every 5 minutes
                app.messages.post("The account sync is waiting for you: it would remove a lot. See Settings, Review changes.");
            }
            review = outcome.type() == AccountSync.Type.CONFIRM || outcome.type() == AccountSync.Type.CHANGED;
            // A run that never switched on has no status line of its own.
            problem = shown != null && !sync.enabled() || outcome.type() == AccountSync.Type.CHANGED ? outcome.text() : "";
            if (outcome.changedHere()) {
                lists = lists();  // what came from the account is not a change to send back
                app.listsChanged();
                prices.checkAlerts();
            }
            listener.run();
        }, this::failed);
    }

    private void failed(Throwable error) {
        busy = false;
        problem = "The sync failed: " + App.reason(error);
        listener.run();
    }
}
