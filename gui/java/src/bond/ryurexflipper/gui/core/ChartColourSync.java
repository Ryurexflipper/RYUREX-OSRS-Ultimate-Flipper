package bond.ryurexflipper.gui.core;

import java.io.IOException;
import java.util.HashMap;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;

/**
 * Keeps the picked chart colours the same here and in the account. They are read with the login and each refresh of it;
 * colours changed here are sent a few seconds after the last change, only while logged in and only to a server that
 * has shown it keeps them. Nothing else is sent. A failure changes nothing and waits for the next read or change.
 */
public final class ChartColourSync {
    private final ChartStyle style;
    private final long delay;  // milliseconds
    private final ScheduledExecutorService worker = Executors.newSingleThreadScheduledExecutor(r -> {
        Thread t = new Thread(r, "chart-colour-sync");
        t.setDaemon(true);
        return t;
    });
    private Account account;
    private String knows = "";  // the account whose server answered with chart colours
    private Long sent;  // when colours were accepted last (System.nanoTime)
    private int edits;
    private ScheduledFuture<?> next;

    public ChartColourSync(ChartStyle style) {
        this(style, 3_000);
    }

    ChartColourSync(ChartStyle style, long delayMillis) {
        this.style = style;
        this.delay = delayMillis;
        style.onChange(this::changed);
    }

    /** Call after every login, logout and refresh of the account. */
    public synchronized void follow(Account login) {
        account = login;
        Account.State state = login.state();
        String owner = state.loggedIn() ? Account.identity(state.server(), login.accountId()) : "";
        Account.ChartColours read = login.takeChartColours();
        if (owner.isEmpty()) {
            knows = "";
            return;
        }
        style.bind(owner);
        // An answer asked for before the last send may not have it yet.
        if (read != null && read.owner().equals(owner) && (sent == null || read.asked() - sent > 0)) {
            knows = read.colours() == null ? "" : owner;
            if (read.colours() != null) {
                style.merge(owner, read.colours());
            }
        }
        soon();
    }

    /** Charts also report changes that are not about colours. */
    private synchronized void changed() {
        if (style.edits() != edits) {
            soon();
        }
    }

    private synchronized void soon() {
        edits = style.edits();
        if (next != null) {
            next.cancel(false);
        }
        next = worker.schedule(this::send, delay, TimeUnit.MILLISECONDS);
    }

    private void send() {
        Account login;
        String owner;
        synchronized (this) {
            login = account;
            owner = knows;
        }
        if (login == null || owner.isEmpty() || !login.state().loggedIn()) {
            return;
        }
        Map<String, Integer> pending = style.pending(owner);
        if (pending.isEmpty()) {
            return;
        }
        try {
            Map<String, Integer> there = login.sendChartColours(owner, pending);
            if (there == null) {
                return;
            }
            Map<String, Integer> done = new HashMap<>(pending);
            done.entrySet().removeIf(e -> !Objects.equals(there.get(e.getKey()), e.getValue()));
            synchronized (this) {
                sent = System.nanoTime();
                style.accepted(owner, done);
            }
        } catch (IOException | RuntimeException e) {
            Log.info("The chart colours were not sent to the account: " + e.getClass().getSimpleName());
        }
    }
}
