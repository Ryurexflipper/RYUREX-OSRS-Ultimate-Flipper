package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.Alert;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.Model.Settings;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.net.http.HttpResponse;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.LongSupplier;

/**
 * Keeps favorites, blocked items and price alerts the same here and in the account. Off until switched on after a
 * preview. A change on one side since the last sync (the base, saved in account-sync.json) is applied to the other;
 * without a base for this account nothing is removed anywhere. The plugin's watchlist is not touched.
 */
public final class AccountSync {
    static final String FILE = "account-sync.json";
    static final int CHUNK = 500, FAVORITES_CAP = 2000, BLOCKED_CAP = 5000;
    private static final String PROFILE = "/api/v1/plugin/profile", LISTS = "/api/v1/plugin/lists",
            FAVORITE = "/api/v1/plugin/favorite", BLOCKLIST = "/api/v1/plugin/blocklist";
    private static final String BUY = "buy_below", SELL = "sell_above";

    public enum What { FAVORITES, BLOCKED, ALERTS }

    /** What to do with one item. DIFFER: two different alerts and no way to tell which is meant, so both stay. */
    public enum Move { NONE, PUSH, PULL, REMOVE_HERE, REMOVE_THERE, DIFFER }

    /** An alert as the account can hold it: one kind with one price. */
    public record Price(String kind, long value) {}

    public record Change(What what, int id, String name, Move move, Price here, Price there) {
        boolean removes() {
            return move == Move.REMOVE_HERE || move == Move.REMOVE_THERE;
        }
    }

    /**
     * What a run would do. keptHere: alerts the account cannot hold. unknownNames: account favorites this computer has
     * no item for. tooMany: so much would be removed that it has to be confirmed. account: whose lists these are.
     */
    public record Plan(List<Change> changes, int keptHere, int unknownNames, boolean tooMany, String account) {
        public long count(What what, Move move) {
            return changes.stream().filter(c -> c.what() == what && c.move() == move).count();
        }

        public long count(Move move) {
            return changes.stream().filter(c -> c.move() == move).count();
        }

        /** True when this plan removes nothing that the other one did not show. */
        boolean removesOnly(Plan shown) {
            Set<String> seen = new HashSet<>();
            shown.changes.stream().filter(Change::removes).forEach(c -> seen.add(c.what() + " " + c.id() + " " + c.move()));
            return changes.stream().filter(Change::removes)
                    .allMatch(c -> seen.contains(c.what() + " " + c.id() + " " + c.move()));
        }
    }

    /**
     * DONE and FAILED are what they say; a failed run may have done part of the work. CONFIRM: too much would be
     * removed, nothing was done. CHANGED: the lists are not as previewed any more, nothing was done. SKIPPED: off,
     * already running, or the account changed.
     */
    public enum Type { DONE, FAILED, CONFIRM, CHANGED, SKIPPED }

    public record Outcome(Type type, String text, Plan plan, boolean changedHere) {}

    // ---- the merge, without any reading or writing

    /**
     * Three-way merge of one item; null is "not on the list". base null also stands for "never synced". missingUnknown:
     * the account's list does not show the item, but that does not prove it was removed there.
     */
    static <T> Move merge(T base, T here, T there, boolean missingUnknown) {
        if (Objects.equals(here, there)) {
            return Move.NONE;
        }
        if (base == null) {
            return here == null ? Move.PULL : there == null ? Move.PUSH : Move.DIFFER;
        }
        if (base.equals(here)) {
            return there != null ? Move.PULL : missingUnknown ? Move.NONE : Move.REMOVE_HERE;
        }
        if (base.equals(there)) {
            return here == null ? Move.REMOVE_THERE : Move.PUSH;
        }
        // both changed: removed on one side and changed on the other is kept
        return here == null ? Move.PULL : there == null ? Move.PUSH : Move.DIFFER;
    }

    /** What both sides had after the last sync. Favorites with the name the account uses for them. */
    record Base(Map<Integer, String> favorites, Set<Integer> blocked, Map<Integer, Price> alerts) {
        static Base none() {
            return new Base(new LinkedHashMap<>(), new LinkedHashSet<>(), new LinkedHashMap<>());
        }
    }

    /** One alert row of the account, a removed one too. */
    record Row(int id, String name, String kind, long value, long updated, boolean deleted) {
        /** Null when removed or of a kind this app does not have. */
        Price price() {
            return !deleted && (kind.equals(BUY) || kind.equals(SELL)) && value > 0 ? new Price(kind, value) : null;
        }

        boolean foreign() {
            return !deleted && price() == null;
        }
    }

    record Server(List<String> favorites, Map<Integer, String> blocked, boolean blockedFull, Map<Integer, Row> alerts) {}

    /** Item names and ids of the loaded prices. A name that two items share stands for neither. */
    static final class Names {
        private final Map<Integer, String> byId = new HashMap<>();
        private final Map<String, Integer> byName = new HashMap<>();

        Names(List<Item> items) {
            Set<String> shared = new HashSet<>();
            for (Item item : items) {
                byId.put(item.id(), item.name());
                Integer other = byName.put(lower(item.name()), item.id());
                if (other != null && other != item.id()) {
                    shared.add(lower(item.name()));
                }
            }
            shared.forEach(byName::remove);
        }

        Integer id(String name) {
            return byName.get(lower(name));
        }

        String name(int id) {
            return byId.get(id);
        }
    }

    private static String lower(String name) {
        return name.strip().toLowerCase(Locale.ROOT);
    }

    /** The plan and what is needed to carry it out. */
    record Work(Plan plan, Map<Integer, List<String>> favoriteNames, Set<Integer> localOnlyFavorites,
                Set<Integer> excludedAlerts) {}

    /** Null for an alert the account cannot hold. */
    private static Price price(Alert a) {
        if (a.spike() != null || (a.buyBelow() == null) == (a.sellAbove() == null)) {
            return null;
        }
        return a.buyBelow() != null ? new Price(BUY, a.buyBelow()) : new Price(SELL, a.sellAbove());
    }

    /** Without the alerts on volume only: those stay on this computer, beside a price alert of the same item. */
    private static Map<Integer, List<Alert>> byItem(List<Alert> alerts) {
        Map<Integer, List<Alert>> out = new LinkedHashMap<>();
        alerts.stream().filter(a -> !a.volumeOnly()).forEach(a -> out.computeIfAbsent(a.id(), id -> new ArrayList<>()).add(a));
        return out;
    }

    static Work plan(Settings here, Server there, Base base, Names names, String account) {
        List<Change> changes = new ArrayList<>();

        // favorites: ids here, names there
        Map<String, Integer> known = new HashMap<>();  // names of the last sync, so a renamed item is still found
        base.favorites().forEach((id, name) -> known.put(lower(name), id));
        Map<Integer, List<String>> remote = new LinkedHashMap<>();
        int unknown = 0;
        for (String name : there.favorites()) {
            Integer id = known.containsKey(lower(name)) ? known.get(lower(name)) : names.id(name);
            if (id == null) {
                unknown++;
            } else {
                remote.computeIfAbsent(id, x -> new ArrayList<>()).add(name);
            }
        }
        boolean favoritesFull = there.favorites().size() >= FAVORITES_CAP;
        Set<Integer> mine = new LinkedHashSet<>(here.favorites());
        Set<Integer> localOnly = new HashSet<>();
        for (int id : union(mine, remote.keySet(), base.favorites().keySet())) {
            String name = remote.containsKey(id) ? remote.get(id).get(0)
                    : base.favorites().containsKey(id) ? base.favorites().get(id) : names.name(id);
            if (!remote.containsKey(id) && !base.favorites().containsKey(id)
                    && (name == null || !Objects.equals(names.id(name), id))) {
                localOnly.add(id);  // no name to send it by
                continue;
            }
            Move move = merge(base.favorites().containsKey(id) ? Boolean.TRUE : null, mine.contains(id) ? Boolean.TRUE : null,
                    remote.containsKey(id) ? Boolean.TRUE : null, favoritesFull);
            if (move != Move.NONE) {
                String shown = names.name(id) != null ? names.name(id) : name;
                changes.add(new Change(What.FAVORITES, id, shown, move, null, null));
            }
        }

        // blocked items
        Map<Integer, String> blocked = new LinkedHashMap<>();
        here.blocked().forEach(i -> blocked.put(i.id(), i.name()));
        for (int id : union(blocked.keySet(), there.blocked().keySet(), base.blocked())) {
            Move move = merge(base.blocked().contains(id) ? Boolean.TRUE : null, blocked.containsKey(id) ? Boolean.TRUE : null,
                    there.blocked().containsKey(id) ? Boolean.TRUE : null, there.blockedFull());
            if (move != Move.NONE) {
                String name = names.name(id) != null ? names.name(id)
                        : blocked.getOrDefault(id, there.blocked().get(id));
                changes.add(new Change(What.BLOCKED, id, name == null || name.isEmpty() ? "Item " + id : name, move,
                        null, null));
            }
        }

        // alerts: one per item in the account
        Map<Integer, List<Alert>> alerts = byItem(here.alerts());
        Set<Integer> excluded = new HashSet<>();
        int kept = (int) here.alerts().stream().filter(Alert::volumeOnly).count();
        for (int id : union(alerts.keySet(), there.alerts().keySet(), base.alerts().keySet())) {
            List<Alert> local = alerts.getOrDefault(id, List.of());
            Row row = there.alerts().get(id);
            Price price = local.size() == 1 ? price(local.get(0)) : null;
            if (local.size() > 1 || local.size() == 1 && price == null || row != null && row.foreign()) {
                excluded.add(id);
                kept += local.size();
                continue;
            }
            Price remotePrice = row == null ? null : row.price();
            // a row that is gone without a tombstone was trimmed or lost: neither remove nor send it again
            Move move = merge(base.alerts().get(id), price, remotePrice, row == null);
            if (move != Move.NONE) {
                String name = !local.isEmpty() ? local.get(0).name() : names.name(id) != null ? names.name(id)
                        : row == null || row.name().isEmpty() ? "Item " + id : row.name();
                changes.add(new Change(What.ALERTS, id, name, move, price, remotePrice));
            }
        }

        int alive = (int) there.alerts().values().stream().filter(r -> !r.deleted()).count();
        boolean tooMany = tooMany(changes, new int[] {mine.size(), blocked.size(), here.alerts().size()},
                new int[] {there.favorites().size(), there.blocked().size(), alive});
        return new Work(new Plan(List.copyOf(changes), kept, unknown, tooMany, account), remote, localOnly, excluded);
    }

    /**
     * True when a list of two or more on one side would lose everything (the server also answers with empty lists when
     * it could not read them), or with more than 10 removals in all, when one would lose more than a third.
     */
    private static boolean tooMany(List<Change> changes, int[] here, int[] there) {
        boolean many = changes.stream().filter(Change::removes).count() > 10;
        for (What what : What.values()) {
            long fromHere = changes.stream().filter(c -> c.what() == what && c.move() == Move.REMOVE_HERE).count();
            long fromThere = changes.stream().filter(c -> c.what() == what && c.move() == Move.REMOVE_THERE).count();
            if (loses(fromHere, here[what.ordinal()], many) || loses(fromThere, there[what.ordinal()], many)) {
                return true;
            }
        }
        return false;
    }

    private static boolean loses(long removed, int size, boolean many) {
        return removed >= 2 && removed >= size || many && removed * 3 > size;
    }

    @SafeVarargs
    private static Set<Integer> union(Set<Integer>... sets) {
        Set<Integer> all = new LinkedHashSet<>();
        for (Set<Integer> set : sets) {
            all.addAll(set);
        }
        return all;
    }

    // ---- what is saved

    private final Path folder;
    private final Store store;
    private final LongSupplier clock;  // Unix seconds
    private final AtomicBoolean running = new AtomicBoolean();
    private String account = "";  // server and account id the switch and the base belong to
    private boolean enabled;
    private Base base = Base.none();
    private long lastTime;
    private String lastText = "";
    private int generation;  // counts switching off, so a run that is under way stops
    private int failures;
    private long notBefore;

    public AccountSync(Path configFolder, Store store) {
        this(configFolder, store, () -> System.currentTimeMillis() / 1000);
    }

    AccountSync(Path configFolder, Store store, LongSupplier clock) {
        this.folder = configFolder;
        this.store = store;
        this.clock = clock;
        read();
        // Lists that started empty because the settings are gone or damaged must not count as removals.
        if (store.startedEmpty()) {
            forgetBase();
        }
    }

    public synchronized boolean enabled() {
        return enabled;
    }

    /** When the last run that changed the status was; 0 when there was none. */
    public synchronized long lastTime() {
        return lastTime;
    }

    public synchronized String lastText() {
        return lastText;
    }

    /** False while waiting after a failure: automatic runs are left out then. */
    public synchronized boolean due() {
        return clock.getAsLong() >= notBefore;
    }

    /** Switches off. Changes nothing on either side. */
    public synchronized void disable() {
        generation++;
        failures = 0;
        notBefore = 0;
        if (enabled) {
            enabled = false;
            save();
        }
    }

    /** Call after the account was read, a login or a logout: another account or none switches the sync off. */
    public synchronized void follow(Account login) {
        if (enabled && !(login.state().loggedIn() && account.equals(identity(login.state().server(), login.accountId())))) {
            disable();
        }
    }

    synchronized void forgetBase() {
        if (!account.isEmpty()) {
            base = Base.none();
            save();
        }
    }

    private static String identity(String server, String id) {
        return id.isEmpty() ? "" : server + " " + id;
    }

    private void read() {
        try {
            Path file = folder.resolve(FILE);
            if (!Files.exists(file)) {
                return;
            }
            JsonObject o = need(Json.object(Json.parse(Files.readString(file))));
            Base read = Base.none();
            for (JsonElement e : array(o, "favorites")) {
                JsonObject f = need(Json.object(e));
                read.favorites().put((int) whole(f, "id"), string(f, "name"));
            }
            for (JsonElement e : array(o, "blocked")) {
                read.blocked().add(Math.toIntExact(e.getAsLong()));
            }
            for (JsonElement e : array(o, "alerts")) {
                JsonObject a = need(Json.object(e));
                read.alerts().put((int) whole(a, "id"), new Price(string(a, "kind"), whole(a, "value")));
            }
            String owner = string(o, "account");
            boolean on = bool(o, "enabled");
            base = read;
            account = owner;
            enabled = on && !owner.isEmpty();
            lastTime = Json.toLong(o.get("lastTime"), 0);
            lastText = Json.text(o, "lastText", "");
        } catch (IOException | RuntimeException e) {
            Log.info("The sync state could not be read, so syncing is off: " + e.getClass().getSimpleName());
        }
    }

    /** False when it could not be written; the old file is removed then, because a stale base is worse than none. */
    private synchronized boolean save() {
        JsonObject o = new JsonObject();
        o.addProperty("account", account);
        o.addProperty("enabled", enabled);
        o.addProperty("lastTime", lastTime);
        o.addProperty("lastText", lastText);
        JsonArray favorites = new JsonArray(), blocked = new JsonArray(), alerts = new JsonArray();
        base.favorites().forEach((id, name) -> favorites.add(item(id, name)));
        base.blocked().forEach(blocked::add);
        base.alerts().forEach((id, price) -> {
            JsonObject a = new JsonObject();
            a.addProperty("id", id);
            a.addProperty("kind", price.kind());
            a.addProperty("value", price.value());
            alerts.add(a);
        });
        o.add("favorites", favorites);
        o.add("blocked", blocked);
        o.add("alerts", alerts);
        Path file = folder.resolve(FILE), temp = folder.resolve(FILE + ".tmp");
        try {
            Files.createDirectories(folder);
            Files.writeString(temp, o.toString());
            try {
                Files.move(temp, file, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            } catch (AtomicMoveNotSupportedException e) {
                Files.move(temp, file, StandardCopyOption.REPLACE_EXISTING);
            }
            return true;
        } catch (IOException e) {
            Log.error("The sync state could not be saved", e);
            try {
                Files.deleteIfExists(file);
            } catch (IOException again) {
                Log.error("The old sync state could not be removed", again);
            }
            return false;
        }
    }

    private static JsonObject item(int id, String name) {
        JsonObject o = new JsonObject();
        o.addProperty("id", id);
        o.addProperty("name", name);
        return o;
    }

    // ---- reading answers strictly: anything missing or of another type makes the whole answer unusable

    private static final class Unusable extends IOException {
        Unusable() {
            super("The server sent an unusable answer, so nothing was changed.");
        }
    }

    private static JsonObject need(JsonObject o) throws IOException {
        if (o == null) {
            throw new Unusable();
        }
        return o;
    }

    private static JsonArray array(JsonObject o, String key) throws IOException {
        JsonElement e = o.get(key);
        if (e == null || !e.isJsonArray()) {
            throw new Unusable();
        }
        return e.getAsJsonArray();
    }

    private static String string(JsonObject o, String key) throws IOException {
        JsonElement e = o.get(key);
        if (e == null || !e.isJsonPrimitive() || !e.getAsJsonPrimitive().isString()) {
            throw new Unusable();
        }
        return e.getAsString();
    }

    private static boolean bool(JsonObject o, String key) throws IOException {
        JsonElement e = o.get(key);
        if (e == null || !e.isJsonPrimitive() || !e.getAsJsonPrimitive().isBoolean()) {
            throw new Unusable();
        }
        return e.getAsBoolean();
    }

    private static long whole(JsonObject o, String key) throws IOException {
        JsonElement e = o.get(key);
        if (e == null || !e.isJsonPrimitive() || !e.getAsJsonPrimitive().isNumber()) {
            throw new Unusable();
        }
        try {
            return e.getAsBigDecimal().longValueExact();
        } catch (ArithmeticException | NumberFormatException wrong) {
            throw new Unusable();
        }
    }

    private static int id(JsonObject o) throws IOException {
        long id = whole(o, "id");
        if (id > Integer.MAX_VALUE) {
            throw new Unusable();
        }
        return (int) Math.max(0, id);
    }

    private static Server readProfile(String profile, Map<Integer, Row> alerts) throws IOException {
        JsonObject o = need(Json.object(Json.parse(profile)));
        List<String> favorites = new ArrayList<>();
        for (JsonElement e : array(o, "favorites")) {
            if (!e.isJsonPrimitive() || !e.getAsJsonPrimitive().isString()) {
                throw new Unusable();
            }
            if (!e.getAsString().isBlank()) {
                favorites.add(e.getAsString());
            }
        }
        JsonArray rows = array(o, "blocklist");
        Map<Integer, String> blocked = new LinkedHashMap<>();
        for (JsonElement e : rows) {
            JsonObject row = need(Json.object(e));
            int id = id(row);
            String name = string(row, "name");
            if (id > 0) {
                blocked.put(id, name);
            }
        }
        return new Server(favorites, blocked, rows.size() >= BLOCKED_CAP, alerts);
    }

    static Map<Integer, Row> readAlerts(String body) throws IOException {
        Map<Integer, Row> out = new LinkedHashMap<>();
        for (JsonElement e : array(need(Json.object(Json.parse(body))), "alerts")) {
            JsonObject row = need(Json.object(e));
            int id = id(row);
            if (id <= 0) {
                throw new Unusable();
            }
            out.put(id, new Row(id, string(row, "name"), string(row, "kind"), whole(row, "value"),
                    whole(row, "updated"), bool(row, "deleted")));
        }
        return out;
    }

    // ---- a run

    /** Thrown when the account changed or the sync was switched off: drop everything. */
    private static final class Dropped extends IOException {
        Dropped() {
            super("Stopped: the account or the setting changed during the sync.");
        }
    }

    private static final String NOT_SAVED = "The lists could not be saved on this computer, so the account was not changed.";

    /** Blocking. Only reads: what switching on, or confirming, would do. */
    public Outcome preview(Account login, List<Item> items) {
        if (!running.compareAndSet(false, true)) {
            return skipped("A sync is running. Try again in a moment.");
        }
        try (Account.Link link = open(login)) {
            Work work = work(link, read(link), items);
            return new Outcome(Type.DONE, "", work.plan(), false);
        } catch (IOException e) {
            return new Outcome(Type.FAILED, e.getMessage(), null, false);
        } finally {
            running.set(false);
        }
    }

    /**
     * Blocking. shown null: an ordinary run, only while switched on. Otherwise the preview the user agreed to: this
     * switches the sync on, unless the lists now would lose something the preview did not show.
     */
    public Outcome sync(Account login, List<Item> items, Plan shown) {
        if (!running.compareAndSet(false, true)) {
            return skipped("A sync is running.");
        }
        try {
            int mine;
            synchronized (this) {
                if (shown == null && !enabled) {
                    return skipped("");
                }
                mine = generation;
            }
            return run(login, items, shown, mine);
        } finally {
            running.set(false);
        }
    }

    private static Outcome skipped(String text) {
        return new Outcome(Type.SKIPPED, text, null, false);
    }

    private static Account.Link open(Account login) throws IOException {
        if (login.state().loggedIn() && login.accountId().isEmpty()) {
            login.refresh();  // a login saved by an older version does not know which account it is
        }
        Account.Link link = login.open();
        if (link.accountId().isEmpty()) {
            link.close();
            throw new IOException("It is not known which account this is. Check the connection and try again,"
                    + " or log out and in.");
        }
        return link;
    }

    private synchronized Base baseFor(String owner) {
        return account.equals(owner) ? base : Base.none();
    }

    private static Server read(Account.Link link) throws IOException {
        String profile = body(link.get(PROFILE), false);
        String lists = body(link.get(LISTS), false);
        return readProfile(profile, readAlerts(lists));
    }

    private Work work(Account.Link link, Server server, List<Item> items) {
        String owner = identity(link.server(), link.accountId());
        return plan(store.get(), server, baseFor(owner), new Names(items), owner);
    }

    private static String body(HttpResponse<String> response, boolean alertWrite) throws IOException {
        int status = response.statusCode();
        if (status == 200) {
            return response.body();
        }
        throw new IOException(switch (status) {
            case 401 -> "The server did not accept your API key. Log in again.";
            case 403 -> alertWrite ? "The alert limit of your account is reached, so the alerts were not sent."
                    : "The server does not allow this API key to sync. Log in again.";
            case 404 -> "This server has no account lists (an older engine).";
            case 429 -> "Too many requests. The sync is tried again later.";
            case 503 -> "Syncing is paused by the server. It is tried again later.";
            default -> "The sync failed (HTTP " + status + ").";
        });
    }

    /** The two sides as this run knows them, for the new base. */
    private static final class Sides {
        final Set<Integer> favoritesHere = new LinkedHashSet<>(), blockedHere = new LinkedHashSet<>();
        final Map<Integer, Price> alertsHere = new LinkedHashMap<>();
        final Map<Integer, List<String>> favoritesThere = new LinkedHashMap<>();
        final Set<Integer> blockedThere = new LinkedHashSet<>();
        final Map<Integer, Price> alertsThere = new LinkedHashMap<>();
    }

    private Outcome run(Account login, List<Item> items, Plan shown, int mine) {
        boolean changedHere = false;
        try (Account.Link link = open(login)) {
            Server server = read(link);
            String owner = identity(link.server(), link.accountId());
            Settings snapshot = store.get();
            Base old = baseFor(owner);
            Work work = plan(snapshot, server, old, new Names(items), owner);
            Plan plan = work.plan();
            if (shown == null && plan.tooMany()) {
                String text = "Nothing was done: " + (plan.count(Move.REMOVE_HERE) + plan.count(Move.REMOVE_THERE))
                        + " items would be removed. Review the changes to confirm.";
                return finish(mine, Type.CONFIRM, text, plan, false);
            }
            if (shown != null && !(shown.account().equals(owner) && plan.removesOnly(shown))) {
                return new Outcome(Type.CHANGED, "The lists changed after the preview, so nothing was done.", plan, false);
            }
            synchronized (this) {
                check(link, mine);
                if (!account.equals(owner)) {
                    base = Base.none();
                    account = owner;
                    lastTime = 0;
                    lastText = "";
                }
                enabled = true;
                if (!save()) {
                    enabled = false;
                    throw new IOException("The sync setting could not be saved, so nothing was done.");
                }
            }

            Sides sides = new Sides();
            sides.favoritesHere.addAll(snapshot.favorites());
            snapshot.blocked().forEach(i -> sides.blockedHere.add(i.id()));
            byItem(snapshot.alerts()).forEach((id, list) -> {
                if (list.size() == 1 && price(list.get(0)) != null) {
                    sides.alertsHere.put(id, price(list.get(0)));
                }
            });
            work.favoriteNames().forEach((id, names) -> sides.favoritesThere.put(id, new ArrayList<>(names)));
            sides.blockedThere.addAll(server.blocked().keySet());
            server.alerts().values().forEach(r -> {
                if (r.price() != null) {
                    sides.alertsThere.put(r.id(), r.price());
                }
            });

            check(link, mine);
            changedHere = applyHere(plan, sides);
            if (!store.flush()) {
                return finish(mine, Type.FAILED, NOT_SAVED, plan, changedHere);
            }

            List<String> notes = new ArrayList<>();
            IOException failed = null;
            try {
                sendFavorites(link, mine, plan, work, sides, notes);
                sendBlocked(link, mine, plan, sides, notes);
                sendAlerts(link, mine, plan, server, sides, notes);
            } catch (Dropped e) {
                throw e;
            } catch (IOException e) {
                failed = e;
            }
            check(link, mine);
            boolean saved;
            synchronized (this) {
                base = newBase(old, work, sides);
                saved = save();
            }
            if (failed != null) {
                return finish(mine, Type.FAILED, failed.getMessage(), plan, changedHere);
            }
            if (!saved) {
                return finish(mine, Type.FAILED, "The sync state could not be saved.", plan, changedHere);
            }
            return finish(mine, Type.DONE, summary(plan, notes), plan, changedHere);
        } catch (Dropped e) {
            return new Outcome(Type.SKIPPED, e.getMessage(), null, changedHere);
        } catch (IOException e) {
            return finish(mine, Type.FAILED, e.getMessage(), null, changedHere);
        } catch (RuntimeException e) {
            Log.info("The sync stopped: " + e.getClass().getSimpleName());
            return finish(mine, Type.FAILED, "The sync failed. Details are in the log.", null, changedHere);
        }
    }

    private synchronized void check(Account.Link link, int mine) throws Dropped {
        if (generation != mine || !link.current()) {
            throw new Dropped();
        }
    }

    /** Remembers the result for the status line and waits longer after every failure. */
    private synchronized Outcome finish(int mine, Type type, String text, Plan plan, boolean changedHere) {
        if (generation == mine) {
            failures = type == Type.FAILED ? Math.min(failures + 1, 10) : 0;
            notBefore = failures == 0 ? 0 : clock.getAsLong() + Math.min(1800, 60L << (failures - 1));
            lastTime = clock.getAsLong();
            lastText = text;
            if (!account.isEmpty()) {
                save();
            }
        }
        return new Outcome(type, text, plan, changedHere);
    }

    private static String summary(Plan plan, List<String> notes) {
        StringBuilder text = new StringBuilder();
        long sent = plan.count(Move.PUSH), got = plan.count(Move.PULL);
        long there = plan.count(Move.REMOVE_THERE), here = plan.count(Move.REMOVE_HERE);
        if (sent + got + there + here == 0) {
            text.append("Nothing to change.");
        } else {
            text.append("Sent ").append(sent).append(" to the account, brought ").append(got)
                    .append(" to this computer, removed ").append(there).append(" from the account and ").append(here)
                    .append(" here.");
        }
        if (plan.count(Move.DIFFER) > 0) {
            text.append(" Alerts that differ and were left as they are: ").append(plan.count(Move.DIFFER)).append('.');
        }
        if (plan.keptHere() > 0) {
            text.append(" Alerts that stay on this computer: ").append(plan.keptHere()).append('.');
        }
        notes.forEach(n -> text.append(' ').append(n));
        return text.toString();
    }

    /**
     * Applies the changes for this computer to the settings as they are now. An item the user changed since the run
     * started is left alone. What was done is also noted in sides.
     */
    private boolean applyHere(Plan plan, Sides sides) {
        List<Change> mine = plan.changes().stream()
                .filter(c -> c.move() == Move.PULL || c.move() == Move.REMOVE_HERE).toList();
        if (mine.isEmpty()) {
            return false;
        }
        store.update(s -> {
            Set<Integer> favorites = new LinkedHashSet<>(s.favorites());
            Map<Integer, Item> blocked = new LinkedHashMap<>();
            s.blocked().forEach(i -> blocked.put(i.id(), i));
            List<Alert> alerts = new ArrayList<>(s.alerts());
            for (Change c : mine) {
                boolean add = c.move() == Move.PULL;
                if (c.what() == What.FAVORITES) {
                    if (add) {
                        favorites.add(c.id());
                        sides.favoritesHere.add(c.id());
                    } else {
                        favorites.remove(c.id());
                        sides.favoritesHere.remove(c.id());
                    }
                } else if (c.what() == What.BLOCKED) {
                    if (add) {
                        blocked.putIfAbsent(c.id(), new Item(c.id(), c.name()));
                        sides.blockedHere.add(c.id());
                    } else {
                        blocked.remove(c.id());
                        sides.blockedHere.remove(c.id());
                    }
                } else {
                    applyAlert(alerts, c, sides);
                }
            }
            return new Settings(s.world(), s.theme(), s.allColumns(), s.autoRefresh(), s.refreshSeconds(),
                    s.activePreset(), s.filters(), s.customPresets(), List.copyOf(favorites),
                    List.copyOf(blocked.values()), alerts, s.windowWidth(), s.windowHeight(), s.dividerLocation(),
                    s.uiScale());
        });
        return true;
    }

    private static void applyAlert(List<Alert> alerts, Change c, Sides sides) {
        List<Alert> now = alerts.stream().filter(a -> a.id() == c.id() && !a.volumeOnly()).toList();
        boolean untouched = c.here() == null ? now.isEmpty() : now.size() == 1 && c.here().equals(price(now.get(0)));
        if (!untouched) {
            return;
        }
        if (c.move() == Move.REMOVE_HERE) {
            alerts.remove(now.get(0));
            sides.alertsHere.remove(c.id());
            return;
        }
        boolean buy = c.there().kind().equals(BUY);
        Alert updated = new Alert(c.id(), c.name(), buy ? c.there().value() : null, buy ? null : c.there().value(),
                !now.isEmpty() && now.get(0).once(), 0, false);
        if (now.isEmpty()) {
            alerts.add(updated);
        } else {
            alerts.set(alerts.indexOf(now.get(0)), updated);
        }
        sides.alertsHere.put(c.id(), c.there());
    }

    private static <T> List<List<T>> chunks(List<T> all) {
        List<List<T>> out = new ArrayList<>();
        for (int i = 0; i < all.size(); i += CHUNK) {
            out.add(all.subList(i, Math.min(all.size(), i + CHUNK)));
        }
        return out;
    }

    /** One add_many or remove_many request. True when the server says it did all of it. */
    private boolean change(Account.Link link, int mine, String path, boolean add, String key, JsonArray entries)
            throws IOException {
        check(link, mine);
        JsonObject body = new JsonObject();
        body.addProperty("action", add ? "add_many" : "remove_many");
        body.add(key, entries);
        JsonObject answer = need(Json.object(Json.parse(body(link.post(path, body), false))));
        long done = whole(answer, add ? "added" : "removed");
        return !add || done >= entries.size();  // a full list takes only part
    }

    private void sendFavorites(Account.Link link, int mine, Plan plan, Work work, Sides sides, List<String> notes)
            throws IOException {
        for (boolean add : new boolean[] {false, true}) {
            List<Map.Entry<Integer, String>> names = new ArrayList<>();
            for (Change c : plan.changes()) {
                if (c.what() != What.FAVORITES || c.move() != (add ? Move.PUSH : Move.REMOVE_THERE)) {
                    continue;
                }
                if (add) {
                    names.add(Map.entry(c.id(), c.name()));
                } else {
                    work.favoriteNames().get(c.id()).forEach(n -> names.add(Map.entry(c.id(), n)));
                }
            }
            for (List<Map.Entry<Integer, String>> chunk : chunks(names)) {
                JsonArray entries = new JsonArray();
                chunk.forEach(e -> entries.add(e.getValue()));
                if (!change(link, mine, FAVORITE, add, "names", entries)) {
                    notes.add("The account did not take all favorites; it may be full.");
                    continue;
                }
                for (Map.Entry<Integer, String> e : chunk) {
                    if (add) {
                        sides.favoritesThere.computeIfAbsent(e.getKey(), x -> new ArrayList<>()).add(e.getValue());
                    } else {
                        List<String> left = sides.favoritesThere.get(e.getKey());
                        if (left != null) {
                            left.remove(e.getValue());
                            if (left.isEmpty()) {
                                sides.favoritesThere.remove(e.getKey());
                            }
                        }
                    }
                }
            }
        }
    }

    private void sendBlocked(Account.Link link, int mine, Plan plan, Sides sides, List<String> notes)
            throws IOException {
        for (boolean add : new boolean[] {false, true}) {
            List<Change> changes = plan.changes().stream().filter(
                    c -> c.what() == What.BLOCKED && c.move() == (add ? Move.PUSH : Move.REMOVE_THERE)).toList();
            for (List<Change> chunk : chunks(changes)) {
                JsonArray entries = new JsonArray();
                chunk.forEach(c -> entries.add(item(c.id(), cut(c.name()))));
                if (!change(link, mine, BLOCKLIST, add, "items", entries)) {
                    notes.add("The account did not take all blocked items; it may be full.");
                    continue;
                }
                chunk.forEach(c -> {
                    if (add) {
                        sides.blockedThere.add(c.id());
                    } else {
                        sides.blockedThere.remove(c.id());
                    }
                });
            }
        }
    }

    private static String cut(String name) {
        return name.length() <= 120 ? name : name.substring(0, 120);
    }

    /** Removals go first: they must not be held back when the alert limit refuses new ones. */
    private void sendAlerts(Account.Link link, int mine, Plan plan, Server server, Sides sides, List<String> notes)
            throws IOException {
        int refused = 0;
        for (boolean add : new boolean[] {false, true}) {
            List<Change> changes = plan.changes().stream().filter(
                    c -> c.what() == What.ALERTS && c.move() == (add ? Move.PUSH : Move.REMOVE_THERE)).toList();
            for (List<Change> chunk : chunks(changes)) {
                check(link, mine);
                JsonArray rows = new JsonArray();
                for (Change c : chunk) {
                    Row row = server.alerts().get(c.id());
                    Price price = add ? c.here() : c.there();
                    JsonObject o = item(c.id(), cut(c.name()));
                    o.addProperty("kind", price.kind());
                    o.addProperty("value", price.value());
                    o.addProperty("updated", Math.max(clock.getAsLong(), row == null ? 0 : row.updated() + 1));
                    o.addProperty("deleted", !add);
                    rows.add(o);
                }
                JsonObject body = new JsonObject();
                body.add("watch", new JsonArray());
                body.add("alerts", rows);
                Map<Integer, Row> after = readAlerts(body(link.post(LISTS, body), true));
                for (Change c : chunk) {
                    Row row = after.get(c.id());
                    Price price = row == null ? null : row.price();
                    if (price == null) {
                        sides.alertsThere.remove(c.id());
                    } else {
                        sides.alertsThere.put(c.id(), price);
                    }
                    if (add ? !c.here().equals(price) : price != null) {
                        refused++;
                    }
                }
            }
        }
        if (refused > 0) {
            notes.add("The account did not take " + refused + " alert changes; check the clock of this computer.");
        }
    }

    /** Where both sides agree that is the new base; where they do not, the old entry stays and the next run sees why. */
    private static Base newBase(Base old, Work work, Sides sides) {
        Base next = new Base(new LinkedHashMap<>(old.favorites()), new LinkedHashSet<>(old.blocked()),
                new LinkedHashMap<>(old.alerts()));
        for (int id : union(old.favorites().keySet(), sides.favoritesHere, sides.favoritesThere.keySet())) {
            if (work.localOnlyFavorites().contains(id)) {
                continue;
            }
            boolean here = sides.favoritesHere.contains(id), there = sides.favoritesThere.containsKey(id);
            if (here && there) {
                next.favorites().put(id, sides.favoritesThere.get(id).get(0));
            } else if (!here && !there) {
                next.favorites().remove(id);
            }
        }
        for (int id : union(old.blocked(), sides.blockedHere, sides.blockedThere)) {
            boolean here = sides.blockedHere.contains(id), there = sides.blockedThere.contains(id);
            if (here && there) {
                next.blocked().add(id);
            } else if (!here && !there) {
                next.blocked().remove(id);
            }
        }
        for (int id : union(old.alerts().keySet(), sides.alertsHere.keySet(), sides.alertsThere.keySet())) {
            Price here = sides.alertsHere.get(id), there = sides.alertsThere.get(id);
            if (!work.excludedAlerts().contains(id) && Objects.equals(here, there)) {
                if (here == null) {
                    next.alerts().remove(id);
                } else {
                    next.alerts().put(id, here);
                }
            }
        }
        return next;
    }
}
