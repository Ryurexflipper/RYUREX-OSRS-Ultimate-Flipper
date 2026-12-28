package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.History;
import bond.ryurexflipper.gui.core.Log;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.function.Consumer;
import javax.swing.SwingUtilities;

/** The saved price history, and its update every half hour (sooner while catching up) on a thread of its own. */
final class HistoryKeeper {
    private History history;
    private Consumer<String> listener = status -> {};

    /** Opened on first use. Never call this on the Swing thread. */
    synchronized History get() throws Exception {
        if (history == null) {
            history = History.open();
        }
        return history;
    }

    /** Gets the status sentence, on the Swing thread. */
    void onStatus(Consumer<String> status) {
        listener = status;
        listener.accept("Not updated yet.");
    }

    /** A daemon thread, so closing the window never waits for an update. */
    void start() {
        ScheduledExecutorService timer = Executors.newSingleThreadScheduledExecutor(r -> {
            Thread t = new Thread(r, "history");
            t.setDaemon(true);
            t.setPriority(Thread.MIN_PRIORITY);
            return t;
        });
        timer.execute(() -> run(timer));
    }

    private void run(ScheduledExecutorService timer) {
        boolean behind = update();
        timer.schedule(() -> run(timer), behind ? 5 : 30, TimeUnit.MINUTES);
    }

    /** True when there is more to catch up. */
    private boolean update() {
        say("Updating...");
        try {
            say(get().update());
            return get().catchingUp();
        } catch (Throwable e) {  // an escaping error would end the schedule
            Log.error("History update failed", e);
            say("Update failed: " + App.reason(e));
            return false;
        }
    }

    private void say(String status) {
        SwingUtilities.invokeLater(() -> listener.accept(status));
    }
}
