package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Discord;
import bond.ryurexflipper.gui.core.FlipScanner;
import bond.ryurexflipper.gui.core.Model.Alert;
import bond.ryurexflipper.gui.core.Model.AlertCheck;
import bond.ryurexflipper.gui.core.Model.World;
import bond.ryurexflipper.gui.core.PriceFeed;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.function.Consumer;
import javax.swing.Timer;

/** The prices on screen: loading, the countdown to the next load and the alert check after each one. */
final class Prices {
    private final App app;
    private final Notifier notifier;
    private final PriceFeed feed = new PriceFeed();
    private final List<Consumer<Boolean>> listeners = new ArrayList<>();
    private final Timer clock = new Timer(1000, e -> tick());
    private PriceFeed.Market market;
    private String error = "";
    private boolean loading;
    private int number, secondsLeft;
    private Runnable stateListener = () -> {};
    private Set<List<Object>> met = new HashSet<>();

    Prices(App app, Notifier notifier) {
        this.app = app;
        this.notifier = notifier;
    }

    PriceFeed feed() { return feed; }
    PriceFeed.Market market() { return market; }
    boolean loading() { return loading; }
    /** Why the last load failed, or "". */
    String error() { return error; }

    /** The listener gets true when new prices arrived, false when they were cleared or could not be loaded. */
    void onChange(Consumer<Boolean> listener) {
        listeners.add(listener);
    }

    void onState(Runnable listener) {
        stateListener = listener;
    }

    void start() {
        load(false);
        clock.start();
    }

    /** Downloads new prices. What is on screen stays until they are in. */
    void load(boolean force) {
        if (!loading) {
            request(force);
        }
    }

    void switchWorld(World world) {
        if (world == app.settings().world()) {
            return;
        }
        app.update(d -> d.world = world);
        market = null;  // the other game's prices would be wrong
        met = new HashSet<>();
        error = "";
        listeners.forEach(l -> l.accept(false));
        request(false);  // overtakes a load that is still running
    }

    private void request(boolean force) {
        int mine = ++number;
        World world = app.settings().world();
        loading = true;
        stateListener.run();
        app.background(() -> feed.load(world, force), loaded -> {
            if (mine != number) {
                return;
            }
            finish();
            market = loaded;
            error = "";
            checkAlerts();
            listeners.forEach(l -> l.accept(true));
        }, failure -> {
            if (mine != number) {
                return;
            }
            finish();
            error = App.reason(failure);
            listeners.forEach(l -> l.accept(false));
        });
    }

    private void finish() {
        loading = false;
        secondsLeft = Math.max(30, app.settings().refreshSeconds());
        stateListener.run();
    }

    private void tick() {
        if (loading || !app.settings().autoRefresh()) {
            return;
        }
        secondsLeft = Math.min(secondsLeft, Math.max(30, app.settings().refreshSeconds()));
        if (--secondsLeft <= 0) {
            load(false);
        } else {
            stateListener.run();
        }
    }

    String countdown() {
        if (loading) {
            return "Refreshing...";
        }
        return app.settings().autoRefresh() ? "Next refresh in " + Math.max(0, secondsLeft) + " s" : "Auto-refresh off";
    }

    void stateChanged() {
        stateListener.run();
    }

    void checkAlerts() {
        if (market == null || app.settings().alerts().isEmpty()) {
            return;
        }
        List<String> hits = new ArrayList<>();
        Set<List<Object>> now = new HashSet<>();
        List<Discord.Hit> reached = new ArrayList<>();  // newly, for Discord
        app.update(d -> {
            AlertCheck check = FlipScanner.checkAlerts(market, d.alerts);
            for (int i = 0; i < check.alerts().size(); i++) {
                Alert a = check.alerts().get(i);
                if (a.hits() > d.alerts.get(i).hits()) {
                    now.add(a.key());
                }
            }
            for (Alert a : Discord.newlyMet(d.alerts, check.alerts(), met)) {
                reached.add(new Discord.Hit(a, market.low(a.id()), market.high(a.id()), !FlipScanner.spiked(market, a) ? ""
                        : Fmt.gp(market.hourVolume(a.id())) + ", usually " + Fmt.gp(Math.round(market.usualHourVolume(a.id())))));
            }
            d.alerts = new ArrayList<>(check.alerts());
            hits.addAll(check.messages());
        });
        // A repeating alert stays true for many loads: sound only when it starts.
        boolean started = !met.containsAll(now);
        met = now;
        app.listsChanged();
        notifier.alerts(hits, started);
        if (app.discord != null && !reached.isEmpty()) {
            app.discord.priceAlerts(market.world(), reached);
        }
    }
}
