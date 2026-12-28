package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.AccountSync.Move;
import bond.ryurexflipper.gui.core.AccountSync.Outcome;
import bond.ryurexflipper.gui.core.AccountSync.Plan;
import bond.ryurexflipper.gui.core.AccountSync.Type;
import bond.ryurexflipper.gui.core.AccountSync.What;
import bond.ryurexflipper.gui.core.Model.Alert;
import bond.ryurexflipper.gui.core.Model.Item;
import bond.ryurexflipper.gui.core.Model.Settings;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Random;
import java.util.Set;
import java.util.TreeMap;
import java.util.TreeSet;

/** The three-way merge, and whole runs against a fake server on this computer. */
public final class AccountSyncTests {
    private static final String KEY = "test-key-0123456789abcdef", OTHER = "test-key-fedcba9876543210";
    private static final String BUY = "buy_below", SELL = "sell_above";
    private static int failures, checks, folders;
    private static Path base;

    private static final Account.Vault PLAIN = new Account.Vault() {
        public byte[] protect(byte[] plain) { return plain.clone(); }
        public byte[] unprotect(byte[] secret) { return secret.clone(); }
    };

    private static final List<Item> ITEMS = items(6000);

    private static List<Item> items(int count) {
        List<Item> all = new ArrayList<>();
        for (int i = 1; i <= count; i++) {
            all.add(new Item(i, name(i)));
        }
        return all;
    }

    private static String name(int id) {
        return "Item number " + id;
    }

    private static final class Row {
        final String name, kind;
        final long value, updated;
        final boolean deleted;

        Row(String name, String kind, long value, long updated, boolean deleted) {
            this.name = name;
            this.kind = kind;
            this.value = value;
            this.updated = updated;
            this.deleted = deleted;
        }
    }

    /** One account on the fake server, behaving as plugin_routes.py does. */
    private static final class Data {
        final List<String> favorites = new ArrayList<>();
        final Map<Integer, String> blocked = new LinkedHashMap<>();
        final Map<Integer, Row> alerts = new LinkedHashMap<>();
    }

    private static final class Fake implements AutoCloseable {
        final HttpServer server;
        final Map<String, Data> accounts = new LinkedHashMap<>();
        final List<String> calls = new ArrayList<>();  // without the logins
        final List<JsonObject> bodies = new ArrayList<>();
        String badPath, badBody;
        String failPath;
        int failStatus, failAfter;  // the request to failPath after this many fails
        Runnable during;  // runs once, before the answer to the first request for duringPath
        String duringPath;

        Fake() throws IOException {
            server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            server.createContext("/", this::answer);
            server.setExecutor(java.util.concurrent.Executors.newCachedThreadPool(r -> {
                Thread t = new Thread(r);
                t.setDaemon(true);
                return t;
            }));  // a request can make another one while it waits
            server.start();
        }

        String address() {
            return "http://127.0.0.1:" + server.getAddress().getPort();
        }

        Data data(String key) {
            return accounts.computeIfAbsent(key, k -> new Data());
        }

        long posts() {
            return calls.stream().filter(c -> c.startsWith("POST")).count();
        }

        private void answer(HttpExchange x) throws IOException {
            String path = x.getRequestURI().getPath();
            String sent = new String(x.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
            JsonObject body = Json.object(Json.parse(sent));
            int status = 200;
            String text;
            if (path.equals("/api/v1/auth/key-login")) {
                String key = Json.text(body, "api_key", "");
                text = "{\"authenticated\":true,\"user\":\"tester\",\"user_scope\":\"user:" + (key.equals(KEY) ? "one" : "two") + "\"}";
            } else {
                String key = x.getRequestHeaders().getFirst("Authorization").substring("Bearer ".length());
                calls.add(x.getRequestMethod() + " " + path);
                if (body != null) {
                    bodies.add(body);
                }
                if (path.equals(duringPath) && during != null) {
                    Runnable run = during;
                    during = null;
                    run.run();
                }
                if (path.equals(failPath) && x.getRequestMethod().equals("POST") && failAfter-- <= 0) {
                    status = failStatus;
                    text = "{\"detail\":\"no\"}";
                } else if (path.equals(failPath) && failAfter < 0 && x.getRequestMethod().equals("GET")) {
                    status = failStatus;
                    text = "{}";
                } else {
                    text = route(data(key), x.getRequestMethod(), path, body);
                    if (path.equals(badPath)) {
                        text = badBody;
                    }
                }
            }
            byte[] bytes = text.getBytes(StandardCharsets.UTF_8);
            x.sendResponseHeaders(status, bytes.length);
            x.getResponseBody().write(bytes);
            x.close();
        }

        private String route(Data d, String method, String path, JsonObject body) {
            JsonObject out = new JsonObject();
            out.addProperty("status", "ok");
            switch (path) {
                case "/api/v1/plugin/profile" -> {
                    JsonArray favorites = new JsonArray(), blocked = new JsonArray();
                    d.favorites.stream().limit(2000).forEach(favorites::add);
                    d.blocked.entrySet().stream().limit(5000).forEach(e -> {
                        JsonObject o = new JsonObject();
                        o.addProperty("id", e.getKey());
                        o.addProperty("name", e.getValue());
                        blocked.add(o);
                    });
                    out.add("favorites", favorites);
                    out.add("blocklist", blocked);
                }
                case "/api/v1/plugin/favorite" -> {
                    boolean add = Json.text(body, "action", "").equals("add_many");
                    JsonArray names = body.getAsJsonArray("names");
                    check(names.size() > 0 && names.size() <= 500, "favorite chunk " + names.size());
                    int done = 0;
                    for (JsonElement e : names) {
                        String n = e.getAsString();
                        if (add && d.favorites.stream().noneMatch(n::equalsIgnoreCase) && d.favorites.size() < 2000) {
                            d.favorites.add(n);
                            done++;
                        } else if (!add && d.favorites.removeIf(n::equalsIgnoreCase)) {
                            done++;
                        }
                    }
                    out.addProperty(add ? "added" : "removed", done);
                }
                case "/api/v1/plugin/blocklist" -> {
                    boolean add = Json.text(body, "action", "").equals("add_many");
                    JsonArray items = body.getAsJsonArray("items");
                    check(items.size() > 0 && items.size() <= 500, "blocklist chunk " + items.size());
                    int done = 0;
                    for (JsonElement e : items) {
                        int id = e.getAsJsonObject().get("id").getAsInt();
                        if (add && !d.blocked.containsKey(id) && d.blocked.size() < 5000) {
                            d.blocked.put(id, e.getAsJsonObject().get("name").getAsString());
                            done++;
                        } else if (!add && d.blocked.remove(id) != null) {
                            done++;
                        }
                    }
                    out.addProperty(add ? "added" : "removed", done);
                }
                case "/api/v1/plugin/lists" -> {
                    if (method.equals("POST")) {
                        check(body.getAsJsonArray("watch").isEmpty(), "nothing is sent for the watch list");
                        check(body.getAsJsonArray("alerts").size() <= 500, "alert chunk");
                        for (JsonElement e : body.getAsJsonArray("alerts")) {
                            JsonObject o = e.getAsJsonObject();
                            int id = o.get("id").getAsInt();
                            Row old = d.alerts.get(id);
                            long stamp = o.get("updated").getAsLong();
                            if (old == null || old.updated < stamp) {
                                d.alerts.put(id, new Row(o.get("name").getAsString(), o.get("kind").getAsString(),
                                        o.get("value").getAsLong(), stamp, o.get("deleted").getAsBoolean()));
                            }
                        }
                    }
                    JsonArray alerts = new JsonArray();
                    d.alerts.forEach((id, row) -> {
                        JsonObject o = new JsonObject();
                        o.addProperty("id", id);
                        o.addProperty("name", row.name);
                        o.addProperty("kind", row.kind);
                        o.addProperty("value", row.value);
                        o.addProperty("updated", row.updated);
                        o.addProperty("deleted", row.deleted);
                        alerts.add(o);
                    });
                    out.add("watch", new JsonArray());
                    out.add("alerts", alerts);
                }
                default -> check(false, "unexpected path " + path);
            }
            return out.toString();
        }

        @Override public void close() {
            server.stop(0);
        }
    }

    /** One computer: its folder, settings, login and sync. */
    private static final class Pc {
        final Path folder;
        final Fake fake;
        Store store;
        Account account;
        AccountSync sync;
        long now = 1_800_000_000L;

        Pc(Fake fake) throws IOException {
            this.fake = fake;
            folder = Files.createDirectories(base.resolve("pc" + folders++));
            store = new Store(folder);
            lists(Set.of(), Set.of(), List.of());
            account = new Account(folder, PLAIN);
            account.login(fake.address(), KEY.toCharArray());
            sync = new AccountSync(folder, store, () -> now);
        }

        void restart() {
            store.flush();
            store = new Store(folder);
            account = new Account(folder, PLAIN);
            sync = new AccountSync(folder, store, () -> now);
        }

        void lists(Set<Integer> favorites, Set<Integer> blocked, List<Alert> alerts) {
            store.update(s -> new Settings(s.world(), s.theme(), s.allColumns(), s.autoRefresh(), s.refreshSeconds(),
                    s.activePreset(), s.filters(), s.customPresets(), List.copyOf(favorites),
                    blocked.stream().map(i -> new Item(i, name(i))).toList(), alerts, s.windowWidth(), s.windowHeight(),
                    s.dividerLocation()));
            store.flush();
        }

        Set<Integer> favorites() {
            return new TreeSet<>(store.get().favorites());
        }

        Set<Integer> blocked() {
            Set<Integer> ids = new TreeSet<>();
            store.get().blocked().forEach(i -> ids.add(i.id()));
            return ids;
        }

        void favorite(Integer... ids) {
            lists(new LinkedHashSet<>(List.of(ids)), blocked(), store.get().alerts());
        }

        void alerts(Alert... alerts) {
            lists(favorites(), blocked(), List.of(alerts));
        }

        Data data() {
            return fake.data(KEY);
        }

        Plan preview() {
            Outcome o = sync.preview(account, ITEMS);
            check(o.type() == Type.DONE, "preview: " + o.text());
            return o.plan();
        }

        Outcome on() {
            return sync.sync(account, ITEMS, preview());
        }

        Outcome run() {
            now += 10;
            return sync.sync(account, ITEMS, null);
        }

        void good() {
            Outcome o = run();
            check(o.type() == Type.DONE, "run: " + o.type() + " " + o.text());
        }
    }

    private static Alert buy(int id, long price) {
        return new Alert(id, name(id), price, null, false, 0, false);
    }

    private static Alert sell(int id, long price) {
        return new Alert(id, name(id), null, price, false, 0, false);
    }

    private static Row row(String kind, long value, long updated) {
        return new Row("x", kind, value, updated, false);
    }

    private static void favoritesOf(Data d, Integer... ids) {
        d.favorites.clear();
        for (int id : ids) {
            d.favorites.add(name(id));
        }
    }

    private static Set<Integer> ids(List<String> names) {
        Set<Integer> out = new TreeSet<>();
        for (String n : names) {
            if (n.startsWith("Item number ")) {
                out.add(Integer.parseInt(n.substring(12)));
            }
        }
        return out;
    }

    private static List<Integer> range(int from, int to) {
        List<Integer> out = new ArrayList<>();
        for (int i = from; i <= to; i++) {
            out.add(i);
        }
        return out;
    }

    private static void check(boolean ok, String what) {
        checks++;
        if (!ok) {
            failures++;
            if (failures < 40) {
                System.out.println("FAIL " + what);
            }
        }
    }

    public static void main(String[] args) throws Exception {
        base = Files.createTempDirectory("sync-test");
        Log.init(base.resolve("logs"));
        try {
            mergeRules();
            switchedOff();
            firstSync();
            randomised();
            noBase();
            guard();
            unknownNames();
            alertRules();
            caps();
            chunks();
            failures();
            meanwhile();
            badAnswers();
        } finally {
            try (var files = Files.walk(base)) {
                files.sorted(Comparator.reverseOrder()).forEach(p -> p.toFile().delete());
            }
        }
        System.out.println("AccountSyncTests: " + checks + " checks, " + failures + " failed");
        System.exit(failures == 0 ? 0 : 1);
    }

    /** Every base, here and account value of one item against the rules written out case by case. */
    private static void mergeRules() {
        String[] values = {null, "A", "B"};
        for (String old : values) {
            for (String here : values) {
                for (String there : values) {
                    for (boolean unknown : new boolean[] {false, true}) {
                        Move expected;
                        if (Objects.equals(here, there)) {
                            expected = Move.NONE;
                        } else if (old == null) {  // union
                            expected = here == null ? Move.PULL : there == null ? Move.PUSH : Move.DIFFER;
                        } else if (here == null) {
                            expected = there.equals(old) ? Move.REMOVE_THERE : Move.PULL;
                        } else if (there == null) {
                            expected = !here.equals(old) ? Move.PUSH : unknown ? Move.NONE : Move.REMOVE_HERE;
                        } else {
                            expected = here.equals(old) ? Move.PULL : there.equals(old) ? Move.PUSH : Move.DIFFER;
                        }
                        Move got = AccountSync.merge(old, here, there, unknown);
                        check(got == expected, "merge " + old + " " + here + " " + there + " " + unknown + ": " + got);
                        check(old != null || got != Move.REMOVE_HERE && got != Move.REMOVE_THERE, "removal without base");
                    }
                }
            }
        }
    }

    private static void switchedOff() throws Exception {
        try (Fake fake = new Fake()) {
            Pc pc = new Pc(fake);
            pc.favorite(1);
            Outcome o = pc.run();
            pc.sync.follow(pc.account);
            check(o.type() == Type.SKIPPED && fake.calls.isEmpty() && !pc.sync.enabled(), "off: no request: " + fake.calls);
            check(!Files.exists(pc.folder.resolve(AccountSync.FILE)), "off: no state file");
            favoritesOf(pc.data(), 2);
            Plan plan = pc.preview();
            check(fake.calls.equals(List.of("GET /api/v1/plugin/profile", "GET /api/v1/plugin/lists")), "preview: " + fake.calls);
            check(!pc.sync.enabled() && pc.favorites().equals(Set.of(1)) && !Files.exists(pc.folder.resolve(AccountSync.FILE)),
                    "preview changes nothing");
            check(plan.count(What.FAVORITES, Move.PUSH) == 1 && plan.count(What.FAVORITES, Move.PULL) == 1, "preview counts");

            check(pc.on().type() == Type.DONE && pc.sync.enabled(), "switched on");
            pc.restart();
            check(pc.sync.enabled() && pc.sync.lastTime() > 0, "remembered");
            String saved = Files.readString(pc.folder.resolve(AccountSync.FILE));
            check(saved.contains("user:one") && !saved.contains("test-key") && !saved.contains("0123456789"), "no key saved");
            fake.calls.clear();
            pc.sync.disable();
            pc.favorite();
            check(pc.run().type() == Type.SKIPPED && fake.calls.isEmpty(), "unticked: no request");
            check(pc.data().favorites.size() == 2, "unticking changes nothing");

            pc.on();
            pc.account.logout();
            pc.sync.follow(pc.account);
            check(!pc.sync.enabled(), "logout switches off");
            pc.account.login(fake.address(), KEY.toCharArray());
            pc.sync.follow(pc.account);
            check(!pc.sync.enabled(), "and stays off");
            pc.on();
            pc.account.login(fake.address(), OTHER.toCharArray());
            pc.sync.follow(pc.account);
            check(!pc.sync.enabled(), "another account switches off");
        }
    }

    private static void firstSync() throws Exception {
        try (Fake fake = new Fake()) {
            Pc pc = new Pc(fake);
            pc.lists(Set.of(1, 2), Set.of(10), List.of(buy(20, 100), sell(21, 5)));
            favoritesOf(pc.data(), 2, 3);
            pc.data().blocked.put(11, name(11));
            pc.data().alerts.put(22, row(SELL, 70, 5));
            pc.data().alerts.put(21, new Row("x", SELL, 5, pc.now + 50, true));  // removed elsewhere, but no base
            pc.data().alerts.put(23, new Row("x", SELL, 5, 3, true));
            Plan plan = pc.preview();
            check(plan.count(Move.REMOVE_HERE) == 0 && plan.count(Move.REMOVE_THERE) == 0, "first sync never removes");
            check(pc.on().type() == Type.DONE, "first sync");
            check(pc.favorites().equals(Set.of(1, 2, 3)) && ids(pc.data().favorites).equals(Set.of(1, 2, 3)), "favorites union");
            check(pc.blocked().equals(Set.of(10, 11)) && pc.data().blocked.keySet().equals(Set.of(10, 11)), "blocked union");
            check(pc.store.get().alerts().size() == 3 && !pc.data().alerts.get(21).deleted, "alerts union");
            check(pc.data().alerts.get(21).updated == pc.now + 51, "stamp is above the server's: " + pc.data().alerts.get(21).updated);
            check(pc.data().alerts.get(20).updated == pc.now && pc.data().alerts.get(23).deleted, "stamp is now");
            fake.calls.clear();
            pc.good();
            check(fake.posts() == 0, "a second run writes nothing");

            // removals travel once there is a base
            pc.favorite(1, 3);
            pc.data().blocked.remove(10);
            pc.alerts(buy(20, 100), sell(22, 70));
            pc.good();
            check(ids(pc.data().favorites).equals(Set.of(1, 3)), "removed favorite travels");
            check(pc.blocked().equals(Set.of(11)), "removed block travels");
            check(pc.data().alerts.get(21).deleted && pc.data().alerts.get(21).updated == pc.now + 51 + 1 - 10
                    || pc.data().alerts.get(21).updated > pc.now, "tombstone newer than the row");
            // a tombstone received with a base removes here
            pc.data().alerts.put(22, new Row("x", SELL, 70, pc.now + 100, true));
            pc.good();
            check(pc.store.get().alerts().size() == 1 && pc.store.get().alerts().get(0).id() == 20, "tombstone removes");
            // once and hits stay local, a changed price on the server comes here
            pc.alerts(new Alert(20, name(20), 100L, null, true, 3, true));
            pc.data().alerts.put(20, row(BUY, 90, pc.now + 200));
            pc.good();
            Alert a = pc.store.get().alerts().get(0);
            check(a.buyBelow() == 90 && a.once() && a.hits() == 0 && !a.notified(), "changed price: " + a);
            // a row that vanished without a tombstone is left alone
            pc.data().alerts.remove(20);
            fake.calls.clear();
            pc.good();
            check(pc.store.get().alerts().size() == 1 && fake.posts() == 0, "a missing row removes nothing");
        }
    }

    /** Random changes on both sides of a synced pair, with requests failing now and then. */
    private static void randomised() throws Exception {
        try (Fake fake = new Fake()) {
            Pc pc = new Pc(fake);
            check(pc.on().type() == Type.DONE, "on");
            Random random = new Random(7);
            Set<Integer> oldFavorites = new TreeSet<>(), oldBlocked = new TreeSet<>();
            Map<Integer, String> oldAlerts = new TreeMap<>();
            Set<String> seen = new TreeSet<>();
            for (int round = 0; round < 150; round++) {
                Set<Integer> favorites = new TreeSet<>(), blocked = new TreeSet<>();
                Set<Integer> serverFavorites = new TreeSet<>(), serverBlocked = new TreeSet<>();
                List<Alert> alerts = new ArrayList<>();
                Map<Integer, String> here = new TreeMap<>(), there = new TreeMap<>();
                for (int id = 1; id <= 12; id++) {
                    if (random.nextBoolean() ? oldFavorites.contains(id) : random.nextBoolean()) favorites.add(id);
                    if (random.nextBoolean() ? oldFavorites.contains(id) : random.nextBoolean()) serverFavorites.add(id);
                    if (random.nextBoolean() ? oldBlocked.contains(id) : random.nextBoolean()) blocked.add(id);
                    if (random.nextBoolean() ? oldBlocked.contains(id) : random.nextBoolean()) serverBlocked.add(id);
                    String mine = random.nextBoolean() ? oldAlerts.get(id) : pick(random);
                    String theirs = random.nextBoolean() ? oldAlerts.get(id) : pick(random);
                    if (mine != null) {
                        here.put(id, mine);
                        alerts.add(buy(id, Long.parseLong(mine)));
                    }
                    if (theirs != null) there.put(id, theirs);
                    Row row = pc.data().alerts.get(id);
                    pc.now += 5;
                    if (theirs != null) {
                        pc.data().alerts.put(id, row(BUY, Long.parseLong(theirs), pc.now));
                    } else if (row != null) {
                        pc.data().alerts.put(id, new Row("x", BUY, row.value, pc.now, true));
                    }
                    seen.add("f" + oldFavorites.contains(id) + favorites.contains(id) + serverFavorites.contains(id));
                    seen.add("a" + oldAlerts.get(id) + " " + mine + " " + theirs);
                }
                pc.lists(favorites, blocked, alerts);
                favoritesOf(pc.data(), serverFavorites.toArray(new Integer[0]));
                pc.data().blocked.clear();
                serverBlocked.forEach(id -> pc.data().blocked.put(id, name(id)));

                if (random.nextInt(3) == 0) {
                    fake.failPath = List.of("/api/v1/plugin/favorite", "/api/v1/plugin/blocklist", "/api/v1/plugin/lists")
                            .get(random.nextInt(3));
                    fake.failStatus = 500;
                    fake.failAfter = random.nextInt(2);
                    Outcome o = pc.sync.sync(pc.account, ITEMS, pc.preview());
                    check(o.type() == Type.DONE || o.type() == Type.FAILED, "half: " + o.type());
                    fake.failPath = null;
                }
                Outcome o = pc.sync.sync(pc.account, ITEMS, pc.preview());
                check(o.type() == Type.DONE, "round " + round + ": " + o.text());

                Set<Integer> wantFavorites = new TreeSet<>(), wantBlocked = new TreeSet<>();
                Map<Integer, String> wantHere = new TreeMap<>(), wantThere = new TreeMap<>(), nextAlerts = new TreeMap<>();
                for (int id = 1; id <= 12; id++) {
                    if (keep(oldFavorites.contains(id), favorites.contains(id), serverFavorites.contains(id))) wantFavorites.add(id);
                    if (keep(oldBlocked.contains(id), blocked.contains(id), serverBlocked.contains(id))) wantBlocked.add(id);
                    String old = oldAlerts.get(id), mine = here.get(id), theirs = there.get(id);
                    String newHere = mine, newThere = theirs;
                    if (!Objects.equals(mine, theirs)) {
                        if (Objects.equals(mine, old)) newHere = theirs;
                        else if (Objects.equals(theirs, old)) newThere = mine;
                        else if (mine == null) newHere = theirs;
                        else if (theirs == null) newThere = mine;
                    }
                    if (newHere != null) wantHere.put(id, newHere);
                    if (newThere != null) wantThere.put(id, newThere);
                    String next = Objects.equals(newHere, newThere) ? newHere : old;
                    if (next != null) nextAlerts.put(id, next);
                }
                Map<Integer, String> gotHere = new TreeMap<>(), gotThere = new TreeMap<>();
                pc.store.get().alerts().forEach(a -> gotHere.put(a.id(), String.valueOf(a.buyBelow())));
                pc.data().alerts.forEach((id, r) -> {
                    if (!r.deleted) gotThere.put(id, String.valueOf(r.value));
                });
                check(pc.favorites().equals(wantFavorites) && ids(pc.data().favorites).equals(wantFavorites),
                        "round " + round + " favorites " + pc.favorites() + " " + ids(pc.data().favorites) + " want " + wantFavorites);
                check(pc.blocked().equals(wantBlocked) && pc.data().blocked.keySet().equals(wantBlocked), "round " + round + " blocked");
                check(gotHere.equals(wantHere) && gotThere.equals(wantThere),
                        "round " + round + " alerts " + gotHere + " " + gotThere + " want " + wantHere + " " + wantThere);
                oldFavorites = wantFavorites;
                oldBlocked = wantBlocked;
                oldAlerts = nextAlerts;
            }
            // 7 combinations of a yes/no list are possible here (with 8 of all), and all 27 of an alert
            check(seen.stream().filter(s -> s.startsWith("f")).count() == 8, "favorite combinations");
            check(seen.stream().filter(s -> s.startsWith("a")).count() == 27, "alert combinations " + seen.size());
        }
    }

    private static String pick(Random random) {
        return new String[] {null, "100", "200"}[random.nextInt(3)];
    }

    private static boolean keep(boolean old, boolean here, boolean there) {
        return here == there ? here : here == old ? there : here;
    }

    private static void noBase() throws Exception {
        try (Fake fake = new Fake()) {
            Pc pc = new Pc(fake);
            pc.favorite(1, 2);
            pc.on();
            // damaged state file: off, and switching on again is a union
            Files.writeString(pc.folder.resolve(AccountSync.FILE), "{\"account\":\"x\",\"enabled\":true");
            pc.favorite(1);
            pc.restart();
            check(!pc.sync.enabled(), "damaged state: off");
            Plan plan = pc.preview();
            check(plan.count(Move.REMOVE_HERE) + plan.count(Move.REMOVE_THERE) == 0 && plan.count(Move.PULL) == 1, "damaged: union");
            pc.on();
            check(pc.favorites().equals(Set.of(1, 2)), "nothing lost");
            // one wrong field spoils the whole base
            String saved = Files.readString(pc.folder.resolve(AccountSync.FILE));
            Files.writeString(pc.folder.resolve(AccountSync.FILE), saved.replace("\"blocked\":[]", "\"blocked\":5"));
            pc.restart();
            check(!pc.sync.enabled(), "half a state file is no state");
            pc.on();

            // lost or damaged settings: empty lists are not removals
            Files.delete(pc.folder.resolve("settings.json"));
            pc.store = new Store(pc.folder);
            pc.sync = new AccountSync(pc.folder, pc.store, () -> pc.now);
            pc.good();
            check(pc.favorites().equals(Set.of(1, 2)) && pc.data().favorites.size() == 2, "settings gone: union");
            Files.writeString(pc.folder.resolve("settings.json"), "{ broken");
            pc.store = new Store(pc.folder);
            pc.sync = new AccountSync(pc.folder, pc.store, () -> pc.now);
            pc.good();
            check(pc.favorites().equals(Set.of(1, 2)) && pc.data().favorites.size() == 2, "settings damaged: union");

            // another account has no base of this one
            pc.account.login(fake.address(), OTHER.toCharArray());
            pc.sync.follow(pc.account);
            favoritesOf(fake.data(OTHER), 9);
            pc.favorite(1);
            Plan other = pc.preview();
            check(other.count(Move.REMOVE_HERE) + other.count(Move.REMOVE_THERE) == 0, "other account: union");
            pc.on();
            check(pc.favorites().equals(Set.of(1, 9)) && ids(fake.data(OTHER).favorites).equals(Set.of(1, 9)), "union");
        }
    }

    private static void guard() throws Exception {
        try (Fake fake = new Fake()) {
            Pc pc = new Pc(fake);
            pc.lists(Set.of(), new LinkedHashSet<>(range(1, 30)), List.of());
            pc.on();
            pc.data().blocked.clear();
            fake.calls.clear();
            Outcome o = pc.run();
            check(o.type() == Type.CONFIRM && fake.posts() == 0 && pc.blocked().size() == 30, "guard: " + o.text());
            check(pc.run().type() == Type.CONFIRM, "stays until confirmed");
            Plan shown = pc.preview();
            check(shown.tooMany() && shown.count(Move.REMOVE_HERE) == 30, "preview of the guard");
            pc.data().favorites.add(name(50));
            check(pc.sync.sync(pc.account, ITEMS, shown).type() == Type.DONE, "more additions are fine");
            check(pc.blocked().isEmpty() && pc.favorites().equals(Set.of(50)), "confirmed");

            // more removals than the preview showed: ask again
            pc.lists(Set.of(50), new LinkedHashSet<>(range(1, 30)), List.of());
            pc.good();
            shown = pc.preview();
            pc.data().blocked.clear();
            fake.calls.clear();
            check(pc.sync.sync(pc.account, ITEMS, shown).type() == Type.CHANGED && fake.posts() == 0
                    && pc.blocked().size() == 30, "removals the preview did not show");

            // the same towards the account: 11 of 30, and 10 of 30
            pc.sync.sync(pc.account, ITEMS, pc.preview());
            pc.lists(Set.of(50), new LinkedHashSet<>(range(1, 30)), List.of());
            pc.good();
            pc.lists(Set.of(50), new LinkedHashSet<>(range(12, 30)), List.of());
            fake.calls.clear();
            check(pc.run().type() == Type.CONFIRM && fake.posts() == 0 && pc.data().blocked.size() == 30, "11 of 30");
            pc.lists(Set.of(50), new LinkedHashSet<>(range(11, 30)), List.of());
            pc.good();
            check(pc.data().blocked.size() == 20, "10 removals go through");
            // 11 of a big list is not a third
            pc.lists(Set.of(), new LinkedHashSet<>(range(1, 100)), List.of());
            pc.good();
            pc.lists(Set.of(), new LinkedHashSet<>(range(12, 100)), List.of());
            pc.good();
            check(pc.data().blocked.size() == 89, "11 of 100 goes through");
        }
        // a whole list, however short, is never emptied without asking; the last single item is
        for (boolean here : new boolean[] {true, false}) {
            try (Fake fake = new Fake()) {
                Pc pc = new Pc(fake);
                pc.lists(Set.of(1, 2), Set.of(7), List.of());
                pc.on();
                if (here) {
                    pc.data().favorites.clear();
                } else {
                    pc.lists(Set.of(), Set.of(7), List.of());
                }
                fake.calls.clear();
                check(pc.run().type() == Type.CONFIRM && fake.posts() == 0
                        && pc.favorites().size() + pc.data().favorites.size() == 2, "both of 2, here " + here);
                Plan shown = pc.preview();
                check(shown.tooMany() && pc.sync.sync(pc.account, ITEMS, shown).type() == Type.DONE
                        && pc.favorites().isEmpty() && pc.data().favorites.isEmpty(), "emptied after asking");
                if (here) {
                    pc.data().blocked.clear();
                } else {
                    pc.lists(Set.of(), Set.of(), List.of());
                }
                pc.good();
                check(pc.blocked().isEmpty() && pc.data().blocked.isEmpty(), "the only item goes without asking");
            }
        }
    }

    private static void unknownNames() throws Exception {
        try (Fake fake = new Fake()) {
            Pc pc = new Pc(fake);
            pc.data().favorites.add("A thing from the future");
            pc.data().favorites.add("ITEM NUMBER 3");
            pc.favorite(1, 999_999);  // an id without a name
            Plan plan = pc.preview();
            check(plan.unknownNames() == 1 && plan.count(Move.PUSH) == 1, "unknown: " + plan);
            pc.on();
            check(pc.data().favorites.equals(List.of("A thing from the future", "ITEM NUMBER 3", name(1))), "server: " + pc.data().favorites);
            check(pc.favorites().equals(Set.of(1, 3, 999_999)), "here: " + pc.favorites());
            pc.favorite(999_999);
            pc.good();
            check(pc.data().favorites.equals(List.of("A thing from the future")), "removed by the server's spelling");
            // with no item names at all nothing is removed
            pc.favorite(1, 999_999);
            pc.good();
            Outcome o = pc.sync.sync(pc.account, List.of(), null);
            check(o.type() == Type.DONE && pc.favorites().equals(Set.of(1, 999_999)) && pc.data().favorites.size() == 2, "no names");
        }
    }

    private static void alertRules() throws Exception {
        try (Fake fake = new Fake()) {
            Pc pc = new Pc(fake);
            Alert both = new Alert(1, name(1), 5L, 9L, false, 0, false);
            pc.alerts(both, buy(2, 50), buy(3, 1), sell(3, 2), sell(4, 40));
            pc.data().alerts.put(1, row(BUY, 7, 10));
            pc.data().alerts.put(4, row("margin_above", 1000, 10));
            pc.data().alerts.put(5, row("margin_above", 1000, 10));
            pc.data().alerts.put(6, row("something_new", 3, 10));
            Plan plan = pc.preview();
            check(plan.keptHere() == 4 && plan.changes().size() == 1, "kept here: " + plan);
            pc.on();
            check(pc.store.get().alerts().size() == 5 && pc.data().alerts.get(1).value == 7
                    && pc.data().alerts.get(4).kind.equals("margin_above") && pc.data().alerts.get(3) == null
                    && pc.data().alerts.get(2).value == 50, "both-price, two per item and margin stay as they are");
            pc.data().alerts.put(1, new Row("x", BUY, 7, pc.now + 1, true));
            pc.good();
            check(pc.store.get().alerts().size() == 5, "a tombstone does not remove a both-price alert");

            // volume alerts never reach the account, and do not keep a price alert of the same item from syncing
            Alert volume = new Alert(2, name(2), null, null, true, 0, false, 5.0);
            pc.alerts(buy(2, 55), volume);
            pc.good();
            check(pc.data().alerts.get(2).value == 55 && pc.store.get().alerts().contains(volume), "a price alert beside a volume alert");
            pc.data().alerts.put(2, new Row("x", BUY, 50, pc.now + 1, false));
            pc.good();
            check(pc.store.get().alerts().size() == 2 && pc.store.get().alerts().contains(volume)
                    && pc.store.get().alerts().stream().anyMatch(a -> Long.valueOf(50).equals(a.buyBelow())), "a pull leaves the volume alert");
            pc.alerts(new Alert(2, name(2), 50L, null, true, 0, false, 5.0));
            fake.calls.clear();
            pc.good();
            check(fake.posts() == 0 && pc.data().alerts.get(2).value == 50, "price and volume in one stays here");

            // a synced alert that gets a second price stays here; the server keeps what it had
            pc.alerts(new Alert(2, name(2), 50L, 60L, false, 0, false));
            fake.calls.clear();
            pc.good();
            check(fake.posts() == 0 && pc.data().alerts.get(2).value == 50, "second price");
            // the kind changes on one side
            pc.alerts(sell(2, 60));
            pc.good();
            check(pc.data().alerts.get(2).kind.equals(SELL) && pc.data().alerts.get(2).value == 60, "kind travels");
            // a once-alert removed here is a removal
            pc.alerts();
            pc.good();
            check(pc.data().alerts.get(2).deleted, "removal");
            // removed on one side, changed on the other: kept
            pc.alerts(buy(7, 10), buy(8, 10));
            pc.good();
            pc.alerts(buy(8, 11));
            pc.data().alerts.put(7, row(BUY, 12, pc.now + 5));
            pc.data().alerts.put(8, new Row("x", BUY, 10, pc.now + 5, true));
            pc.good();
            Map<Integer, Long> here = new TreeMap<>();
            pc.store.get().alerts().forEach(a -> here.put(a.id(), a.buyBelow()));
            check(here.equals(Map.of(7, 12L, 8, 11L)) && !pc.data().alerts.get(8).deleted
                    && pc.data().alerts.get(8).value == 11, "changed beats removed: " + here);
        }
    }

    private static void caps() throws Exception {
        try (Fake fake = new Fake()) {
            Pc pc = new Pc(fake);
            pc.lists(Set.of(1), Set.of(1), List.of());
            pc.on();
            favoritesOf(pc.data(), range(101, 2100).toArray(new Integer[0]));
            pc.data().blocked.clear();
            range(101, 5100).forEach(i -> pc.data().blocked.put(i, name(i)));
            Plan plan = pc.preview();
            check(plan.count(Move.REMOVE_HERE) == 0, "full lists: missing is not removed");
            Outcome o = pc.sync.sync(pc.account, ITEMS, plan);
            check(o.type() == Type.DONE && pc.favorites().contains(1) && pc.blocked().contains(1), "kept: " + o.text());
            // a full list takes no more: said, and not counted as synced
            Set<Integer> more = pc.favorites();
            more.add(2);
            pc.lists(more, pc.blocked(), List.of());
            o = pc.run();
            check(o.text().contains("did not take all favorites"), "full: " + o.text());
            o = pc.run();
            check(pc.favorites().contains(2) && !ids(pc.data().favorites).contains(2), "still only here");
        }
    }

    private static void chunks() throws Exception {
        try (Fake fake = new Fake()) {
            Pc pc = new Pc(fake);
            pc.lists(new LinkedHashSet<>(range(1, 1201)), new LinkedHashSet<>(range(1, 1001)),
                    range(1, 501).stream().map(i -> buy(i, i)).toList());
            Outcome o = pc.on();
            check(o.type() == Type.DONE && pc.data().favorites.size() == 1201 && pc.data().blocked.size() == 1001
                    && pc.data().alerts.size() == 501, "all sent: " + o.text());
            check(fake.posts() == 3 + 3 + 2, "chunks: " + fake.posts());

            // half way and then all
            pc.lists(new LinkedHashSet<>(range(1, 2)), new LinkedHashSet<>(range(1, 2)), List.of());
            Plan shown = pc.preview();
            fake.failPath = "/api/v1/plugin/blocklist";
            fake.failStatus = 503;
            fake.failAfter = 1;
            o = pc.sync.sync(pc.account, ITEMS, shown);
            check(o.type() == Type.FAILED && o.text().contains("paused") && pc.data().favorites.size() == 2
                    && pc.data().blocked.size() == 501, "half: " + o.text() + " " + pc.data().blocked.size());
            fake.failPath = null;
            // the part that failed is still a removal to do, not something to bring back
            o = pc.sync.sync(pc.account, ITEMS, pc.preview());
            check(o.type() == Type.DONE && pc.blocked().size() == 2 && pc.data().blocked.size() == 2
                    && pc.favorites().size() == 2 && pc.store.get().alerts().isEmpty()
                    && pc.data().alerts.values().stream().allMatch(r -> r.deleted), "then all: " + o.text());
        }
    }

    private static void failures() throws Exception {
        try (Fake fake = new Fake()) {
            Pc pc = new Pc(fake);
            pc.favorite(1);
            pc.on();
            String[][] cases = {{"401", "Log in again"}, {"403", "does not allow"}, {"429", "Too many"},
                {"503", "paused"}, {"500", "HTTP 500"}};
            fake.failPath = "/api/v1/plugin/profile";
            for (String[] c : cases) {
                fake.failStatus = Integer.parseInt(c[0]);
                fake.failAfter = -1;
                Outcome o = pc.run();
                check(o.type() == Type.FAILED && o.text().contains(c[1]) && !o.text().contains(KEY)
                        && pc.sync.lastText().equals(o.text()), c[0] + ": " + o.text());
            }
            check(!pc.sync.due(), "waits after failures");
            pc.now += 1801;
            check(pc.sync.due(), "but not for ever");
            fake.failPath = null;
            pc.good();
            check(pc.sync.due(), "a success ends the wait");

            pc.alerts(buy(2, 3));
            fake.failPath = "/api/v1/plugin/lists";
            fake.failStatus = 403;
            fake.failAfter = 0;
            Outcome o = pc.run();
            check(o.type() == Type.FAILED && o.text().contains("alert limit") && pc.store.get().alerts().size() == 1, "limit: " + o.text());
            fake.failPath = null;
            pc.good();
            check(pc.data().alerts.get(2).value == 3, "sent later");

            // a clock far ahead: the server refuses, nothing is taken as done
            pc.alerts(buy(2, 4));
            pc.data().alerts.put(2, row(BUY, 3, pc.now + 10_000));
            pc.good();
            pc.fake.close();
            o = pc.run();
            check(o.type() == Type.FAILED && o.text().contains("Could not reach"), "unreachable: " + o.text());
        }
    }

    private static void meanwhile() throws Exception {
        try (Fake fake = new Fake()) {
            Pc pc = new Pc(fake);
            pc.favorite(1, 2);
            pc.alerts(buy(5, 10));
            pc.on();
            // the user changes the lists while the run is busy
            pc.data().favorites.add(name(3));
            pc.data().alerts.put(5, row(BUY, 20, pc.now + 1));
            fake.duringPath = "/api/v1/plugin/lists";
            fake.during = () -> {
                pc.favorite(1, 4);
                pc.alerts(buy(5, 15));
            };
            pc.good();
            check(pc.favorites().equals(Set.of(1, 3, 4)), "local changes kept: " + pc.favorites());
            check(pc.store.get().alerts().get(0).buyBelow() == 15, "local alert kept");
            pc.good();
            check(ids(pc.data().favorites).equals(Set.of(1, 3, 4)), "and sent next time: " + pc.data().favorites);
            check(pc.data().alerts.get(5).value == 20 && pc.store.get().alerts().get(0).buyBelow() == 15, "both changed: both stay");

            // switched off during a run
            pc.favorite(1, 3, 4, 6);
            fake.duringPath = "/api/v1/plugin/lists";
            fake.during = pc.sync::disable;
            fake.calls.clear();
            check(pc.run().type() == Type.SKIPPED && fake.posts() == 0 && !pc.sync.enabled(), "switched off meanwhile");
            pc.on();

            // one run at a time
            Outcome[] second = new Outcome[1];
            fake.duringPath = "/api/v1/plugin/lists";
            fake.during = () -> second[0] = pc.sync.sync(pc.account, ITEMS, null);
            pc.good();
            check(second[0].type() == Type.SKIPPED, "one at a time");

            // another account during a run
            pc.favorite(1, 3, 4, 6, 7);
            String state = Files.readString(pc.folder.resolve(AccountSync.FILE));
            fake.duringPath = "/api/v1/plugin/lists";
            fake.during = () -> {
                try {
                    pc.account.login(fake.address(), OTHER.toCharArray());
                } catch (IOException e) {
                    throw new IllegalStateException(e);
                }
            };
            fake.calls.clear();
            Outcome o = pc.run();
            check(o.type() == Type.SKIPPED && fake.posts() == 0 && pc.favorites().size() == 5
                    && fake.data(OTHER).favorites.isEmpty(), "account changed: " + o.type() + " " + o.text());
            check(Files.readString(pc.folder.resolve(AccountSync.FILE)).equals(state), "state untouched");
        }
    }

    private static void badAnswers() throws Exception {
        try (Fake fake = new Fake()) {
            Pc pc = new Pc(fake);
            pc.favorite(1, 2);
            pc.alerts(buy(3, 4));
            pc.on();
            pc.favorite(1, 9);
            pc.data().favorites.add(name(8));
            String state = Files.readString(pc.folder.resolve(AccountSync.FILE));
            String good = "{\"id\":3,\"name\":\"x\",\"kind\":\"buy_below\",\"value\":4,\"updated\":5,\"deleted\":false}";
            String[][] bad = {
                {"profile", ""}, {"profile", "<html>"}, {"profile", "[]"}, {"profile", "{}"},
                {"profile", "{\"favorites\":[]}"}, {"profile", "{\"blocklist\":[]}"},
                {"profile", "{\"favorites\":null,\"blocklist\":[]}"}, {"profile", "{\"favorites\":[1],\"blocklist\":[]}"},
                {"profile", "{\"favorites\":[],\"blocklist\":[{\"name\":\"x\"}]}"},
                {"profile", "{\"favorites\":[],\"blocklist\":[{\"id\":\"3\",\"name\":\"x\"}]}"},
                {"profile", "{\"favorites\":[],\"blocklist\":[5]}"},
                {"lists", "{}"}, {"lists", "{\"alerts\":{}}"}, {"lists", "{\"alerts\":[{}]}"},
                {"lists", "{\"alerts\":[" + good.replace(",\"deleted\":false", "") + "]}"},
                {"lists", "{\"alerts\":[" + good.replace("\"value\":4", "\"value\":\"4\"") + "]}"},
                {"lists", "{\"alerts\":[" + good.replace("\"updated\":5", "\"updated\":1.5") + "]}"},
                {"lists", "{\"alerts\":[" + good + ",null]}"}};
            for (String[] b : bad) {
                fake.badPath = "/api/v1/plugin/" + b[0];
                fake.badBody = b[1];
                fake.calls.clear();
                Outcome o = pc.run();
                check(o.type() == Type.FAILED && o.text().contains("unusable") && fake.posts() == 0
                        && pc.favorites().equals(Set.of(1, 9)) && pc.store.get().alerts().size() == 1, "bad " + b[1] + " " + o.text());
                check(pc.sync.preview(pc.account, ITEMS).plan() == null, "no preview of " + b[1]);
            }
            String after = Files.readString(pc.folder.resolve(AccountSync.FILE));
            check(after.substring(after.indexOf("\"favorites\"")).equals(state.substring(state.indexOf("\"favorites\""))), "base untouched");

            // empty but well formed: valid, and held back by the guard when it is much
            fake.badPath = null;
            pc.lists(new LinkedHashSet<>(range(1, 20)), Set.of(), List.of(buy(3, 4)));
            pc.sync.sync(pc.account, ITEMS, pc.preview());
            fake.badPath = "/api/v1/plugin/profile";
            fake.badBody = "{\"favorites\":[],\"blocklist\":[]}";
            fake.calls.clear();
            check(pc.run().type() == Type.CONFIRM && fake.posts() == 0 && pc.favorites().size() == 20, "empty lists");
        }
    }
}
