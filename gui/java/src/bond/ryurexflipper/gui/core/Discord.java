package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Conversions.Kind;
import bond.ryurexflipper.gui.core.Conversions.Part;
import bond.ryurexflipper.gui.core.Conversions.Row;
import bond.ryurexflipper.gui.core.Model.Alert;
import bond.ryurexflipper.gui.core.Model.World;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.net.URI;
import java.net.URISyntaxException;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.Duration;
import java.time.LocalTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Comparator;
import java.util.Deque;
import java.util.EnumMap;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.function.LongSupplier;
import java.util.regex.Pattern;

/**
 * Notifications to a Discord webhook: the settings in discord.json and the sending. Whoever has the webhook address can
 * post in the channel, so it is saved only encrypted and never appears in a log, a message or an exception; exceptions
 * of the HTTP client are not passed on for that reason.
 */
public final class Discord {
    /** A conversion family: whether it is sent, and from which profit in gp. */
    public record Family(boolean on, long minimum) {}

    /** Everything that is set, except the webhook address. */
    public record Config(boolean enabled, boolean priceAlerts, int cooldownMinutes, Map<Kind, Family> families) {
        public Config {
            cooldownMinutes = Math.max(MIN_COOLDOWN, Math.min(cooldownMinutes, MAX_COOLDOWN));
            Map<Kind, Family> all = new EnumMap<>(Kind.class);
            for (Kind kind : Kind.values()) {
                all.put(kind, families.getOrDefault(kind, usual(kind)));
            }
            families = java.util.Collections.unmodifiableMap(all);
        }
    }

    /**
     * An alert that was just reached, with the prices at that moment. spike: what to say about the volume when that
     * is reached, else empty.
     */
    public record Hit(Alert alert, long low, long high, String spike) {
        public Hit(Alert alert, long low, long high) {
            this(alert, low, high, "");
        }
    }

    interface Pause {
        void pause(long millis) throws InterruptedException;
    }

    public static final int MIN_COOLDOWN = 5, MAX_COOLDOWN = 24 * 60, USUAL_COOLDOWN = 30;
    static final int QUEUE = 50, EMBEDS = 10, ROWS = 10, FIELDS = 25;
    static final int TITLE = 256, DESCRIPTION = 4096, FIELD_NAME = 256, FIELD_VALUE = 1024, MESSAGE = 6000;
    private static final int TRIES = 3, LIMITED_TRIES = 5;
    private static final long MAX_WAIT = 60_000;
    private static final String FILE = "discord.json";
    private static final Set<String> HOSTS = Set.of("discord.com", "discordapp.com", "canary.discord.com", "ptb.discord.com");
    private static final Pattern PATH = Pattern.compile("/api(/v\\d+)?/webhooks/\\d+/[A-Za-z0-9_-]+");
    private static final DateTimeFormatter CLOCK = DateTimeFormatter.ofPattern("HH:mm");
    private static final String GONE_TEXT = "Discord does not know this webhook any more. Save a new address, or press Test.";

    private enum Outcome { SENT, GONE, UNREACHABLE, REFUSED, UNREADABLE, DROPPED }

    /** One waiting embed. key is the conversion row it is about, or null. */
    private record Notice(JsonObject embed, String key) {}

    private final Path folder;
    private final Account.Vault vault;
    private final boolean local;  // tests send to 127.0.0.1
    private final LongSupplier clock;
    private final Pause pause;
    private final HttpClient client = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10))
            .followRedirects(HttpClient.Redirect.NEVER).build();
    // Guarded by this, all of it.
    private final Deque<Notice> queue = new ArrayDeque<>();
    private final Map<String, Long> sent = new HashMap<>();  // conversion rows and when
    private Config config = new Config(false, true, USUAL_COOLDOWN, Map.of());
    private String webhook;  // encrypted; null when none is saved
    private String note = "";
    private boolean paused, sending;
    private int generation, dropped;  // generation counts switching off and other webhooks
    private Thread worker;
    private volatile Runnable listener = () -> {};

    public Discord(Path configFolder) {
        this(configFolder, new Dpapi(), false, System::currentTimeMillis, Thread::sleep);
    }

    Discord(Path configFolder, Account.Vault vault, boolean local, LongSupplier clock, Pause pause) {
        this.folder = configFolder;
        this.vault = vault;
        this.local = local;
        this.clock = clock;
        this.pause = pause;
        read();
    }

    private static Family usual(Kind kind) {
        return new Family(false, switch (kind) {
            case SAPLINGS -> 400_000;
            case ALCH -> 400;
            case POTIONS, DECANTS, SETS, CRAFTING, HERBS -> 200_000;
        });
    }

    /** The profit a row is judged by. For herbs one potion earns little, so it is the profit per hour. */
    private static long figure(Row row) {
        return row.kind() == Kind.HERBS ? Math.round(row.perHour() * 1000) : row.profit();
    }

    /** False when so little is traded that it would earn nothing: the profit is then only on paper. */
    private static boolean traded(Row row) {
        return switch (row.kind()) {
            case POTIONS, DECANTS -> true;  // their profit already counts only what is traded
            case SAPLINGS -> row.volumeIn() > 0 && row.volumeOut() > 0;
            case SETS, CRAFTING, HERBS, ALCH -> Math.round(row.perHour() * 1000) > 0;
        };
    }

    private void read() {
        try {
            Path file = folder.resolve(FILE);
            if (!Files.exists(file)) {
                return;
            }
            JsonObject o = Json.object(Json.parse(Files.readString(file)));
            if (o == null) {
                Log.info("The Discord settings are damaged, so Discord is off.");
                return;
            }
            String saved = Json.text(o, "webhook", "");
            if (!saved.isEmpty()) {
                Base64.getDecoder().decode(saved);
                webhook = saved;
            }
            Map<Kind, Family> families = new EnumMap<>(Kind.class);
            JsonObject all = Json.object(Json.get(o, "families"));
            for (Kind kind : Kind.values()) {
                JsonObject one = Json.object(Json.get(all, kind.name()));
                families.put(kind, new Family(Json.bool(one, "on", false),
                        Math.max(0, Json.toLong(Json.get(one, "minimum"), usual(kind).minimum()))));
            }
            config = new Config(webhook != null && Json.bool(o, "enabled", false), Json.bool(o, "priceAlerts", true),
                    (int) Math.min(MAX_COOLDOWN, Json.toLong(Json.get(o, "cooldownMinutes"), USUAL_COOLDOWN)), families);
        } catch (IOException | RuntimeException e) {
            webhook = null;
            Log.info("The Discord settings could not be read, so Discord is off: " + e.getClass().getSimpleName());
        }
    }

    /** Blocking. Written beside the old file first, so a crash cannot leave half a file. */
    public synchronized void write() throws IOException {
        JsonObject o = new JsonObject();
        o.addProperty("enabled", config.enabled());
        if (webhook != null) {
            o.addProperty("webhook", webhook);
        }
        o.addProperty("priceAlerts", config.priceAlerts());
        o.addProperty("cooldownMinutes", config.cooldownMinutes());
        JsonObject families = new JsonObject();
        config.families().forEach((kind, family) -> {
            JsonObject one = new JsonObject();
            one.addProperty("on", family.on());
            one.addProperty("minimum", family.minimum());
            families.add(kind.name(), one);
        });
        o.add("families", families);
        try {
            Files.createDirectories(folder);
            Path temp = folder.resolve(FILE + ".tmp");
            Files.writeString(temp, new GsonBuilder().setPrettyPrinting().create().toJson(o));
            Files.move(temp, folder.resolve(FILE), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
        } catch (IOException e) {
            throw new IOException("The Discord settings could not be saved in " + folder + ".", e);
        }
    }

    public synchronized Config config() {
        return config;
    }

    public synchronized boolean hasWebhook() {
        return webhook != null;
    }

    public synchronized String status() {
        if (webhook == null) {
            return "No webhook is saved.";
        }
        return note.isEmpty() ? "A webhook is saved." : "A webhook is saved. " + note;
    }

    /** Called from any thread when the status changed. */
    public void onStatus(Runnable changed) {
        listener = changed;
    }

    /** Takes effect at once; write() saves it. It cannot be on without a webhook. */
    public synchronized void set(Config wanted) {
        Config next = webhook != null || !wanted.enabled() ? wanted
                : new Config(false, wanted.priceAlerts(), wanted.cooldownMinutes(), wanted.families());
        if (config.enabled() && !next.enabled()) {
            drop();
        }
        config = next;
    }

    /** Blocking. Checks, encrypts and saves the address. The array passed in is wiped. */
    public void saveWebhook(char[] address) throws IOException {
        byte[] plain = null;
        try {
            plain = check(new String(address).strip()).toString().getBytes(StandardCharsets.UTF_8);
            String encrypted = Base64.getEncoder().encodeToString(vault.protect(plain));
            synchronized (this) {
                drop();
                webhook = encrypted;
                paused = false;
                note = "";
                write();
            }
        } finally {
            Arrays.fill(address, '\0');
            if (plain != null) {
                Arrays.fill(plain, (byte) 0);
            }
        }
    }

    /** Blocking. */
    public synchronized void removeWebhook() throws IOException {
        drop();
        webhook = null;
        paused = false;
        note = "";
        config = new Config(false, config.priceAlerts(), config.cooldownMinutes(), config.families());
        write();
    }

    /** Only Discord itself over https. The text is never repeated in the exception. */
    private URI check(String text) throws IOException {
        try {
            URI uri = new URI(text);
            String host = uri.getHost() == null ? "" : uri.getHost().toLowerCase(Locale.ROOT);
            boolean discord = "https".equalsIgnoreCase(uri.getScheme()) && HOSTS.contains(host)
                    && (uri.getPort() == -1 || uri.getPort() == 443);
            boolean test = local && "http".equals(uri.getScheme()) && host.equals("127.0.0.1");
            if ((discord || test) && uri.getRawUserInfo() == null && uri.getRawQuery() == null
                    && uri.getRawFragment() == null && PATH.matcher(uri.getRawPath()).matches()) {
                return uri;
            }
        } catch (URISyntaxException e) {
            // answered below
        }
        throw new IOException("That is not a Discord webhook address. It starts with https://discord.com/api/webhooks/.");
    }

    /** Blocking: sends one test message and says how it went. */
    public String test() {
        String saved;
        int mine;
        synchronized (this) {
            saved = webhook;
            mine = generation;
        }
        if (saved == null) {
            return "No webhook is saved.";
        }
        Outcome outcome = deliver(saved, mine, List.of(new Notice(embed("Test message", null,
                "RYUREX Ultimate Flipper can post in this channel.", List.of()), null)));
        String result = switch (outcome) {
            case SENT -> "The test message was sent.";
            case GONE -> GONE_TEXT;
            case UNREACHABLE -> "Discord could not be reached. Try again in a moment.";
            case REFUSED -> "Discord refused the test message.";
            case UNREADABLE -> "The saved webhook cannot be read. Save it again.";
            case DROPPED -> "The test was stopped.";
        };
        synchronized (this) {
            if (mine == generation) {
                if (outcome == Outcome.SENT) {
                    paused = false;
                } else if (outcome == Outcome.GONE) {
                    paused = true;
                    clearQueue();
                }
                note = result;
            }
        }
        listener.run();
        return result;
    }

    // ---- what is sent ----

    private boolean active() {
        return config.enabled() && webhook != null && !paused;
    }

    /**
     * Of the checked alerts, those that reached their price now and did not at the check before. before and after are
     * the same alerts around the check; met holds the keys of those met before.
     */
    public static List<Alert> newlyMet(List<Alert> before, List<Alert> after, Set<List<Object>> met) {
        List<Alert> found = new ArrayList<>();
        for (int i = 0; i < after.size(); i++) {
            Alert a = after.get(i), was = before.get(i);
            if (a.hits() > was.hits() && !(was.once() && was.notified())
                    && !met.contains(a.key())) {
                found.add(a);
            }
        }
        return found;
    }

    public synchronized void priceAlerts(World world, List<Hit> hits) {
        if (!active() || !config.priceAlerts()) {
            return;
        }
        List<Notice> notices = new ArrayList<>();
        for (Hit hit : hits) {
            Alert a = hit.alert();
            List<String[]> fields = new ArrayList<>();
            if (a.buyBelow() != null && hit.low() > 0 && hit.low() <= a.buyBelow()) {
                fields.add(field("Current buy price", gp(hit.low())));
                fields.add(field("Alert at or below", gp(a.buyBelow())));
            }
            if (a.sellAbove() != null && hit.high() > 0 && hit.high() >= a.sellAbove()) {
                fields.add(field("Current sell price", gp(hit.high())));
                fields.add(field("Alert at or above", gp(a.sellAbove())));
            }
            String title = fields.isEmpty() ? "Volume alert" : "Price alert";
            if (!hit.spike().isEmpty()) {
                fields.add(field("Traded in the latest full hour", hit.spike()));
            }
            notices.add(new Notice(embed(a.name(), AppFiles.itemUrl(a.name(), world), title, fields), null));
        }
        offer(notices);
    }

    /** New dips and dumps, when Discord is on. Which ones is decided by the limits of the scans, not here. */
    public synchronized void scanAlerts(World world, List<Scans.Alert> alerts) {
        if (!active()) {
            return;
        }
        List<Notice> notices = new ArrayList<>();
        for (Scans.Alert a : alerts) {
            // the alert carries the whole profit; the units follow from the profit on one
            long each = a.sellTarget() - a.buy() - GeTax.resaleCost(a.sellTarget(), a.name());
            List<String[]> fields = new ArrayList<>();
            fields.add(field("Buy at", gp(a.buy())));
            fields.add(field("Sell target", gp(a.sellTarget())));
            fields.add(field("Under the hour average", String.format(Locale.US, "%.2f%%", a.drop())));
            fields.add(field("Profit after tax on " + String.format(Locale.US, "%,d", each > 0 ? a.total() / each : 0),
                    gp(a.total())));
            fields.add(field("ROI", String.format(Locale.US, "%.2f%%", a.roi())));
            notices.add(new Notice(embed(a.name(), AppFiles.itemUrl(a.name(), world),
                    a.kind() == Scans.Kind.DIP ? "Dip alert" : "Dump alert", fields), null));
        }
        offer(notices);
    }

    public synchronized boolean wantsConversions() {
        return active() && config.families().values().stream().anyMatch(Family::on);
    }

    /** The best rows of the ticked families that reach their minimum and were not sent within the cooldown. */
    public synchronized void conversions(World world, Map<Kind, List<Row>> rows) {
        if (!active()) {
            return;
        }
        long now = clock.getAsLong(), cooldown = config.cooldownMinutes() * 60_000L;
        sent.values().removeIf(at -> now - at >= cooldown);
        List<Row> found = new ArrayList<>();
        config.families().forEach((kind, family) -> {
            if (family.on()) {
                rows.getOrDefault(kind, List.of()).stream()
                        .filter(r -> r.profit() > 0 && traded(r) && figure(r) >= family.minimum()
                                && Conversions.freshEnough(r, Conversions.defaults(kind))
                                && !sent.containsKey(world + "/" + r.key()))
                        .forEach(found::add);
            }
        });
        found.sort(Comparator.comparingLong(Discord::figure).reversed());
        List<Notice> notices = new ArrayList<>();
        for (Row r : found.subList(0, Math.min(ROWS, found.size()))) {
            sent.put(world + "/" + r.key(), now);
            notices.add(new Notice(conversion(world, r), world + "/" + r.key()));
        }
        offer(notices);
    }

    private static JsonObject conversion(World world, Row r) {
        boolean potions = r.kind() == Kind.POTIONS || r.kind() == Kind.DECANTS;
        // A set that is taken apart is about the set, not about its first piece.
        String item = r.kind() == Kind.SETS && r.buys().size() == 1 ? r.buys().get(0).name() : r.itemName();
        StringBuilder text = new StringBuilder(potions ? "Buy " + r.action().replace(" to ", ", decant, sell ") : r.action());
        r.buys().forEach(p -> text.append("\nBuy ").append(part(p)));
        r.sells().forEach(p -> text.append(r.kind() == Kind.ALCH ? "\nCast " : "\nSell ").append(part(p)));
        List<String[]> fields = new ArrayList<>();
        fields.add(field(potions ? "Profit in 4 hours" : r.kind() == Kind.SAPLINGS ? "Profit per batch" : "Profit",
                gp(r.profit())));
        fields.add(field("ROI", String.format(Locale.US, "%.2f%%", r.roi())));
        fields.add(field("Cost", gp(r.cost())));
        fields.add(field("Return", gp(r.revenue())));
        if (potions) {
            fields.add(field("Profit per day", gp(r.dayProfit())));
        } else if (r.kind() != Kind.SAPLINGS) {
            fields.add(field("Profit per hour", gp(Math.round(r.perHour() * 1000))));
        }
        if (r.limit() > 0) {
            fields.add(field("Buy limit", String.format(Locale.US, "%,d", r.limit())));
        }
        if (!r.limitedBy().isEmpty()) {
            fields.add(field("Limited by", r.limitedBy() + (r.limitedItem().isEmpty() ? "" : ": " + r.limitedItem())));
        }
        if (!r.warnings().isEmpty()) {
            fields.add(new String[] {"Warnings", String.join("\n", r.warnings())});
        }
        return embed(r.name(), AppFiles.itemUrl(item, world), text.toString(), fields);
    }

    private static String part(Part p) {
        return String.format(Locale.US, "%,d x %s at %,d gp", p.quantity(), p.name(), p.price());
    }

    private static String gp(long amount) {
        return String.format(Locale.US, "%,d gp", amount);
    }

    private static String[] field(String name, String value) {
        return new String[] {name, value};
    }

    /** Cut to Discord's limits, also the one on all text of a message together. */
    static JsonObject embed(String title, String url, String description, List<String[]> fields) {
        JsonObject o = new JsonObject();
        String head = cut(title, TITLE), body = cut(description, DESCRIPTION);
        o.addProperty("title", head);
        if (url != null) {
            o.addProperty("url", url);
        }
        o.addProperty("description", body);
        int length = head.length() + body.length();
        JsonArray list = new JsonArray();
        for (String[] f : fields) {
            String name = cut(f[0], FIELD_NAME), value = cut(f[1], FIELD_VALUE);
            if (list.size() == FIELDS || length + name.length() + value.length() > MESSAGE) {
                break;
            }
            length += name.length() + value.length();
            JsonObject one = new JsonObject();
            one.addProperty("name", name);
            one.addProperty("value", value);
            one.addProperty("inline", !value.contains("\n"));
            list.add(one);
        }
        if (!list.isEmpty()) {
            o.add("fields", list);
        }
        return o;
    }

    private static String cut(String text, int most) {
        if (text.length() <= most) {
            return text;
        }
        int end = most - 3;
        if (Character.isHighSurrogate(text.charAt(end - 1))) {
            end--;
        }
        return text.substring(0, end) + "...";
    }

    /** How much of a message's limit an embed takes. */
    static int length(JsonObject embed) {
        int length = Json.text(embed, "title", "").length() + Json.text(embed, "description", "").length();
        if (embed.get("fields") instanceof JsonArray fields) {
            for (JsonElement f : fields) {
                length += Json.text(Json.object(f), "name", "").length() + Json.text(Json.object(f), "value", "").length();
            }
        }
        return length;
    }

    // ---- sending ----

    private void offer(List<Notice> notices) {
        if (notices.isEmpty()) {
            return;
        }
        for (Notice notice : notices) {
            queue.add(notice);
            if (queue.size() > QUEUE) {
                forget(queue.remove());
                dropped++;
            }
        }
        if (worker == null) {
            worker = new Thread(this::work, "discord");
            worker.setDaemon(true);
            worker.start();
        }
        notifyAll();
    }

    private void forget(Notice notice) {
        if (notice.key() != null) {
            sent.remove(notice.key());
        }
    }

    private void clearQueue() {
        queue.forEach(this::forget);
        queue.clear();
    }

    /** What is waiting, or being retried, is not sent any more. */
    private void drop() {
        generation++;
        clearQueue();
        sent.clear();
    }

    synchronized boolean idle() {
        return queue.isEmpty() && !sending;
    }

    private void work() {
        while (true) {
            List<Notice> batch = new ArrayList<>();
            String saved;
            int mine, lost;
            synchronized (this) {
                while (queue.isEmpty()) {
                    try {
                        wait();
                    } catch (InterruptedException e) {
                        return;
                    }
                }
                int length = 0;
                while (!queue.isEmpty() && batch.size() < EMBEDS
                        && (batch.isEmpty() || length + length(queue.peek().embed()) <= MESSAGE)) {
                    length += length(queue.peek().embed());
                    batch.add(queue.remove());
                }
                saved = webhook;
                mine = generation;
                lost = dropped;
                dropped = 0;
                sending = true;
            }
            if (lost > 0) {
                Log.info("Discord: too many notices were waiting, " + lost + " were dropped.");
            }
            Outcome outcome = Outcome.UNREACHABLE;
            try {
                outcome = deliver(saved, mine, batch);
            } catch (RuntimeException e) {  // only the kind of error: its text could hold the address
                Log.info("Discord: sending failed: " + e.getClass().getSimpleName());
            } finally {
                synchronized (this) {
                    sending = false;
                    if (mine == generation) {
                        finished(outcome, batch);
                    }
                }
            }
            listener.run();
        }
    }

    private void finished(Outcome outcome, List<Notice> batch) {
        if (outcome == Outcome.SENT) {
            note = "Last message sent at " + LocalTime.now().format(CLOCK) + ".";
            return;
        }
        batch.forEach(this::forget);
        note = switch (outcome) {
            case GONE -> GONE_TEXT;
            case UNREACHABLE -> "Discord could not be reached, so a message was not sent.";
            case REFUSED -> "Discord refused a message.";
            case UNREADABLE -> "The saved webhook cannot be read. Save it again.";
            case SENT, DROPPED -> note;
        };
        if (outcome == Outcome.GONE) {
            paused = true;
            clearQueue();
        }
    }

    private synchronized boolean current(int mine) {
        return mine == generation;
    }

    /** Blocking, with the retries. */
    private Outcome deliver(String saved, int mine, List<Notice> batch) {
        HttpRequest request;
        try {
            byte[] plain = vault.unprotect(Base64.getDecoder().decode(saved));
            URI address = check(new String(plain, StandardCharsets.UTF_8));
            Arrays.fill(plain, (byte) 0);
            JsonArray embeds = new JsonArray();
            batch.forEach(n -> embeds.add(n.embed()));
            JsonObject mentions = new JsonObject();
            mentions.add("parse", new JsonArray());
            JsonObject body = new JsonObject();
            body.add("embeds", embeds);
            body.add("allowed_mentions", mentions);
            request = HttpRequest.newBuilder(address).timeout(Duration.ofSeconds(15))
                    .header("User-Agent", PriceFeed.USER_AGENT).header("Content-Type", "application/json")
                    .POST(HttpRequest.BodyPublishers.ofString(body.toString())).build();
        } catch (IOException | RuntimeException e) {
            Log.info("Discord: the saved webhook cannot be read: " + e.getClass().getSimpleName());
            return Outcome.UNREADABLE;
        }
        int failures = 0, limited = 0;
        try {
            while (current(mine)) {
                long wait;
                try {
                    HttpResponse<String> answer = client.send(request, HttpResponse.BodyHandlers.ofString());
                    int status = answer.statusCode();
                    if (status == 200 || status == 204) {
                        return Outcome.SENT;
                    }
                    Log.info("Discord answered HTTP " + status + ".");
                    if (status == 401 || status == 403 || status == 404) {
                        return Outcome.GONE;
                    }
                    if (status == 429) {
                        if (++limited >= LIMITED_TRIES) {
                            return Outcome.UNREACHABLE;
                        }
                        wait = retryAfter(answer);
                    } else if (status >= 500) {
                        if (++failures >= TRIES) {
                            return Outcome.UNREACHABLE;
                        }
                        wait = 2000L * failures;
                    } else {
                        return Outcome.REFUSED;
                    }
                } catch (IOException e) {
                    Log.info("Discord could not be reached: " + e.getClass().getSimpleName());
                    if (++failures >= TRIES) {
                        return Outcome.UNREACHABLE;
                    }
                    wait = 2000L * failures;
                }
                pause.pause(wait);
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
        return Outcome.DROPPED;
    }

    /** In milliseconds, at most a minute. Discord gives seconds, in a header or in the body. */
    private static long retryAfter(HttpResponse<String> answer) {
        double seconds = answer.headers().firstValue("Retry-After").map(text -> {
            try {
                return Double.parseDouble(text.strip());
            } catch (NumberFormatException e) {
                return -1.0;
            }
        }).orElse(-1.0);
        if (!(seconds >= 0)) {
            seconds = Json.toDouble(Json.get(Json.object(Json.parse(answer.body())), "retry_after"), 1);
        }
        return Math.max(0, Math.min(MAX_WAIT, (long) Math.ceil(seconds * 1000)));
    }
}
