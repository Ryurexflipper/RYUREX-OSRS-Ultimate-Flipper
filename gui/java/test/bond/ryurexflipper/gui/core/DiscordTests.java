package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Conversions.Kind;
import bond.ryurexflipper.gui.core.Conversions.Row;
import bond.ryurexflipper.gui.core.Model.Alert;
import bond.ryurexflipper.gui.core.Model.Trend;
import bond.ryurexflipper.gui.core.Model.World;
import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicLong;

/** The webhook sender against a fake Discord on this computer. */
public final class DiscordTests {
    private static final String TOKEN = "SecretToken_abc-123";
    private static int failures, checks, folders;
    private static Path base;

    /** Turns the bytes around, so that plain text on disk would be noticed. */
    private static final Account.Vault FAKE = new Account.Vault() {
        public byte[] protect(byte[] plain) { return flip(plain); }
        public byte[] unprotect(byte[] secret) { return flip(secret); }

        private byte[] flip(byte[] in) {
            byte[] out = in.clone();
            for (int i = 0; i < out.length; i++) {
                out[i] ^= 0x5a;
            }
            return out;
        }
    };

    private record Answer(int status, String retryAfter, String body) {}

    private static final class Fake implements AutoCloseable {
        final HttpServer server;
        final List<JsonObject> bodies = new CopyOnWriteArrayList<>();
        final List<Answer> answers = new CopyOnWriteArrayList<>();  // used in turn; after that 204
        final CountDownLatch first = new CountDownLatch(1), release = new CountDownLatch(1);
        volatile boolean hold;  // the first request waits for release

        Fake() throws IOException {
            server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            server.createContext("/", this::answer);
            server.start();
        }

        String address() {
            return "http://127.0.0.1:" + server.getAddress().getPort() + "/api/webhooks/123456/" + TOKEN;
        }

        private void answer(HttpExchange x) throws IOException {
            bodies.add(Json.object(Json.parse(new String(x.getRequestBody().readAllBytes(), StandardCharsets.UTF_8))));
            if (hold) {
                hold = false;
                first.countDown();
                try {
                    release.await(5, TimeUnit.SECONDS);
                } catch (InterruptedException e) {
                    throw new IOException(e);
                }
            }
            Answer a = answers.isEmpty() ? new Answer(204, null, "") : answers.remove(0);
            if (a.retryAfter != null) {
                x.getResponseHeaders().add("Retry-After", a.retryAfter);
            }
            byte[] out = a.body.getBytes(StandardCharsets.UTF_8);
            x.sendResponseHeaders(a.status, out.length == 0 ? -1 : out.length);
            if (out.length > 0) {
                x.getResponseBody().write(out);
            }
            x.close();
        }

        /** The titles of the embeds, per message. */
        List<String> titles() {
            List<String> all = new ArrayList<>();
            for (JsonObject body : bodies) {
                body.getAsJsonArray("embeds").forEach(e -> all.add(e.getAsJsonObject().get("title").getAsString()));
            }
            return all;
        }

        @Override public void close() {
            release.countDown();
            server.stop(0);
        }
    }

    private static final AtomicLong NOW = new AtomicLong(1_000_000_000L);
    private static final List<Long> PAUSES = new CopyOnWriteArrayList<>();

    private static Path folder() {
        return base.resolve("run" + ++folders);
    }

    private static Discord discord(Path folder, Discord.Pause pause) {
        return new Discord(folder, FAKE, true, NOW::get, pause);
    }

    /** Switched on, with price alerts and every family at minimum 1000. */
    private static Discord ready(Path folder, Fake fake, Discord.Pause pause) throws Exception {
        Discord d = discord(folder, pause);
        d.saveWebhook(fake.address().toCharArray());
        d.set(config(true, Kind.values()));
        d.write();
        return d;
    }

    private static Discord ready(Fake fake) throws Exception {
        return ready(folder(), fake, PAUSES::add);
    }

    private static Discord.Config config(boolean enabled, Kind... on) {
        Map<Kind, Discord.Family> families = new java.util.EnumMap<>(Kind.class);
        for (Kind k : on) {
            families.put(k, new Discord.Family(true, 1000));
        }
        return new Discord.Config(enabled, true, 30, families);
    }

    private static Discord.Hit hit(int i) {
        return new Discord.Hit(new Alert(i, "Item " + i, 100L, null, false, 1, false), 90, 120);
    }

    private static List<Discord.Hit> hits(int count) {
        List<Discord.Hit> all = new ArrayList<>();
        for (int i = 1; i <= count; i++) {
            all.add(hit(i));
        }
        return all;
    }

    private static Row row(Kind kind, String name, long profit, double perHour, long age) {
        return new Row(kind, 1, name, name, "Buy parts, sell item", List.of(), List.of(), 5000, 5000 + profit, 10, profit,
                12.5, profit, perHour, 1, 1, 0, 8, "Buy limit", "", Trend.SIDEWAYS, age, List.of());
    }

    private static void idle(Discord d) throws InterruptedException {
        long end = System.currentTimeMillis() + 5000;
        while (!d.idle()) {
            if (System.currentTimeMillis() > end) {
                throw new AssertionError("the sender did not finish");
            }
            Thread.sleep(5);
        }
    }

    private static void check(boolean ok, String what) {
        checks++;
        if (!ok) {
            failures++;
            System.out.println("FAIL: " + what);
        }
    }

    private static boolean refused(Discord d, String address) {
        try {
            d.saveWebhook(address.toCharArray());
            return false;
        } catch (IOException e) {
            check(!e.getMessage().contains(TOKEN), "the refusal repeats the address");
            return true;
        }
    }

    private static void scanAlerts() throws Exception {
        var dip = new Scans.Alert(Scans.Kind.DIP, 1, "Cheap", 1000, 1200, 17_600, 17.6, 100 / 11.0);
        var bond = new Scans.Alert(Scans.Kind.DUMP, 13190, "Old school bond", 10_000_000, 12_000_000, 4_000_000, 8, 2.5);
        try (Fake fake = new Fake()) {
            Discord d = ready(fake);
            d.scanAlerts(World.MAIN, List.of(dip, bond));
            idle(d);
            check(fake.titles().equals(List.of("Cheap", "Old school bond")), "scan alert titles " + fake.titles());
            var embeds = fake.bodies.get(0).getAsJsonArray("embeds");
            JsonObject first = embeds.get(0).getAsJsonObject();
            List<String> fields = new ArrayList<>();
            first.getAsJsonArray("fields").forEach(f -> fields.add(f.getAsJsonObject().get("name").getAsString()
                    + "=" + f.getAsJsonObject().get("value").getAsString()));
            check(first.get("description").getAsString().equals("Dip alert") && fields.equals(List.of("Buy at=1,000 gp",
                    "Sell target=1,200 gp", "Under the hour average=9.09%", "Profit after tax on 100=17,600 gp",
                    "ROI=17.60%")), "scan alert fields " + fields);
            JsonObject second = embeds.get(1).getAsJsonObject();
            check(second.get("description").getAsString().equals("Dump alert")
                    && second.toString().contains("Profit after tax on 5"), "a bond pays its fee: " + second);
            d.set(config(false));
            d.scanAlerts(World.MAIN, List.of(dip));
            idle(d);
            check(fake.bodies.size() == 1, "off sends nothing");
        }
        Discord none = discord(folder(), PAUSES::add);
        none.scanAlerts(World.MAIN, List.of(dip));
        check(none.idle(), "no webhook, nothing waiting");
    }

    public static void main(String[] args) throws Exception {
        base = Files.createTempDirectory("discord-test");
        Path logs = base.resolve("logs");
        Log.init(logs);
        List<String> texts = new ArrayList<>();
        try {
            addresses();
            disk();
            combining(texts);
            limits();
            retries(texts);
            gone(texts);
            dropping();
            conversions();
            scanAlerts();
            newlyMet();
            String log = Files.exists(logs.resolve("java-gui.log")) ? Files.readString(logs.resolve("java-gui.log")) : "";
            check(log.contains("HTTP 404") && log.contains("were dropped"), "the log has the failures: " + log);
            check(!log.contains(TOKEN) && !log.contains("webhooks/"), "the log holds the address");
            check(texts.stream().noneMatch(t -> t.contains(TOKEN) || t.contains("webhooks/")), "a status holds the address");
        } finally {
            try (var all = Files.walk(base)) {
                all.sorted(Comparator.reverseOrder()).forEach(p -> p.toFile().delete());
            }
        }
        System.out.println("Discord: " + (checks - failures) + " of " + checks + " checks passed");
        if (failures > 0) {
            System.exit(1);
        }
    }

    private static void addresses() throws Exception {
        Discord real = new Discord(folder(), FAKE, false, NOW::get, PAUSES::add);
        String tail = "/api/webhooks/123456789/" + TOKEN;
        for (String good : List.of("https://discord.com" + tail, "https://discordapp.com" + tail,
                "https://canary.discord.com" + tail, "https://ptb.discord.com" + tail,
                "  https://discord.com/api/v10/webhooks/1/" + TOKEN + "  ")) {
            check(!refused(real, good), "a Discord address was refused");
        }
        for (String bad : List.of("http://discord.com" + tail, "https://discord.com.example.org" + tail,
                "https://example.org" + tail, "https://discord.com@example.org" + tail,
                "https://user@discord.com" + tail, "https://discord.com:8443" + tail,
                "https://discord.com/api/webhooks/abc/" + TOKEN, "https://discord.com/api/webhooks/123/",
                "https://discord.com/api/channels/123/" + TOKEN, "https://discord.com" + tail + "?wait=true",
                "https://discord.com" + tail + "/../x", "http://127.0.0.1:80" + tail, TOKEN, "", "https://dis cord.com")) {
            check(refused(real, bad), "accepted: " + bad.replace(TOKEN, "T"));
        }
    }

    private static void disk() throws Exception {
        Path folder = folder();
        Discord d = discord(folder, PAUSES::add);
        check(!d.config().enabled() && d.config().priceAlerts() && d.config().cooldownMinutes() == 30
                && d.config().families().values().stream().noneMatch(Discord.Family::on), "defaults");
        check(d.config().families().get(Kind.SAPLINGS).minimum() == 400_000
                && d.config().families().get(Kind.ALCH).minimum() == 400, "default minimums");
        d.set(config(true));
        check(!d.config().enabled(), "switched on without a webhook");
        String address = "https://discord.com/api/webhooks/42/" + TOKEN;
        char[] typed = address.toCharArray();
        d.saveWebhook(typed);
        check(typed[0] == '\0', "the typed address is not wiped");
        d.set(new Discord.Config(true, false, 1, Map.of(Kind.HERBS, new Discord.Family(true, 123))));
        d.write();
        String saved = Files.readString(folder.resolve("discord.json"));
        check(!saved.contains(TOKEN) && !saved.contains("webhooks") && saved.contains("\"webhook\""), "not encrypted");
        Discord again = discord(folder, PAUSES::add);
        check(again.hasWebhook() && again.config().equals(d.config()) && again.config().cooldownMinutes() == 5,
                "read back");
        check(!d.status().contains(TOKEN) && !d.config().toString().contains(TOKEN) && !d.toString().contains(TOKEN),
                "the address shows");
        d.removeWebhook();
        check(!d.config().enabled() && !discord(folder, PAUSES::add).hasWebhook(), "removed");
        for (String damaged : List.of("{", "[1]", "null", "{\"enabled\":true,\"webhook\":\"%%%\"}", "{\"enabled\":true}")) {
            Files.writeString(folder.resolve("discord.json"), damaged);
            Discord broken = discord(folder, PAUSES::add);
            check(!broken.config().enabled() && !broken.hasWebhook(), "damaged file is on: " + damaged);
        }
    }

    private static void combining(List<String> texts) throws Exception {
        try (Fake fake = new Fake()) {
            Discord d = ready(fake);
            d.priceAlerts(World.HC, hits(23));
            idle(d);
            check(fake.bodies.size() == 3 && fake.titles().size() == 23, "10 embeds a message: " + fake.bodies.size());
            JsonObject body = fake.bodies.get(0);
            check(body.getAsJsonObject("allowed_mentions").getAsJsonArray("parse").isEmpty(), "mentions");
            JsonObject embed = body.getAsJsonArray("embeds").get(0).getAsJsonObject();
            check(embed.get("url").getAsString().equals("https://ryurexflipper.bond/item/Item%201?world=hc"), "link");
            String fields = embed.getAsJsonArray("fields").toString();
            check(fields.contains("90 gp") && fields.contains("100 gp") && !fields.contains("120"), "prices: " + fields);
            texts.add(d.status());
            check(d.status().contains("Last message sent"), "status after sending");

            fake.bodies.clear();
            fake.hold = true;
            d.priceAlerts(World.MAIN, hits(1));
            check(fake.first.await(5, TimeUnit.SECONDS), "first request");
            d.priceAlerts(World.MAIN, hits(60));
            fake.release.countDown();
            idle(d);
            check(fake.titles().size() == 1 + Discord.QUEUE, "queue bound: " + fake.titles().size());
            check(fake.titles().get(1).equals("Item 11"), "the oldest are dropped: " + fake.titles().get(1));
            d.priceAlerts(World.MAIN, hits(1));  // writes the count to the log
            idle(d);

            fake.bodies.clear();
            d.set(new Discord.Config(true, false, 30, Map.of()));
            d.priceAlerts(World.MAIN, hits(1));
            idle(d);
            check(fake.bodies.isEmpty(), "price alerts off");

            fake.answers.add(new Answer(200, null, "{}"));
            check(d.test().equals("The test message was sent.") && fake.bodies.size() == 1, "test message");
        }
    }

    private static void limits() {
        String big = "x".repeat(9000);
        JsonObject embed = Discord.embed(big, null, big, List.<String[]>of(new String[] {big, big}));
        check(embed.get("title").getAsString().length() == 256, "title");
        check(embed.get("description").getAsString().length() == 4096, "description");
        check(Discord.length(embed) <= 6000, "message total: " + Discord.length(embed));
        JsonObject field = Discord.embed("t", null, "d", List.<String[]>of(new String[] {big, big}))
                .getAsJsonArray("fields").get(0).getAsJsonObject();
        check(field.get("name").getAsString().length() == 256 && field.get("value").getAsString().length() == 1024, "field");
        List<String[]> many = new ArrayList<>();
        for (int i = 0; i < 40; i++) {
            many.add(new String[] {"n", "v"});
        }
        check(Discord.embed("t", null, "d", many).getAsJsonArray("fields").size() == 25, "25 fields");
        String emoji = "a" + "\ud83d\ude00".repeat(200);
        String cut = Discord.embed(emoji, null, "", List.of()).get("title").getAsString();
        check(!Character.isHighSurrogate(cut.charAt(cut.length() - 4)), "half a character");
    }

    private static void retries(List<String> texts) throws Exception {
        try (Fake fake = new Fake()) {
            Discord d = ready(fake);
            PAUSES.clear();
            fake.answers.add(new Answer(429, "2", ""));
            fake.answers.add(new Answer(429, null, "{\"retry_after\":1.5}"));
            fake.answers.add(new Answer(429, "900", ""));
            d.priceAlerts(World.MAIN, hits(1));
            idle(d);
            check(PAUSES.equals(List.of(2000L, 1500L, 60_000L)), "429 waits: " + PAUSES);
            check(fake.bodies.size() == 4 && d.status().contains("Last message sent"), "429 then sent");

            fake.bodies.clear();
            PAUSES.clear();
            fake.answers.add(new Answer(500, null, ""));
            d.priceAlerts(World.MAIN, hits(1));
            idle(d);
            check(fake.bodies.size() == 2, "500 then sent");

            fake.bodies.clear();
            for (int i = 0; i < 5; i++) {
                fake.answers.add(new Answer(502, null, ""));
            }
            d.priceAlerts(World.MAIN, hits(1));
            idle(d);
            check(fake.bodies.size() == 3, "3 tries at most: " + fake.bodies.size());
            texts.add(d.status());
            check(d.status().contains("could not be reached"), d.status());

            fake.answers.clear();
            fake.bodies.clear();
            fake.answers.add(new Answer(400, null, ""));
            d.priceAlerts(World.MAIN, hits(1));
            idle(d);
            check(fake.bodies.size() == 1, "400 is not retried");

            fake.bodies.clear();
            fake.answers.add(new Answer(302, null, ""));
            d.priceAlerts(World.MAIN, hits(1));
            idle(d);
            check(fake.bodies.size() == 1, "a redirect is not followed");

            fake.close();  // nothing listens any more
            PAUSES.clear();
            d.priceAlerts(World.MAIN, hits(1));
            idle(d);
            check(PAUSES.size() == 2 && d.status().contains("could not be reached"), "no connection: " + PAUSES);
            texts.add(d.test());
        }
    }

    private static void gone(List<String> texts) throws Exception {
        for (int status : new int[] {401, 403, 404}) {
            try (Fake fake = new Fake()) {
                Discord d = ready(fake);
                fake.answers.add(new Answer(status, null, ""));
                d.priceAlerts(World.MAIN, hits(1));
                idle(d);
                texts.add(d.status());
                check(d.status().contains("Discord does not know this webhook any more"), d.status());
                d.priceAlerts(World.MAIN, hits(2));
                check(!d.wantsConversions(), "paused");
                idle(d);
                check(fake.bodies.size() == 1, status + " is retried or sending goes on: " + fake.bodies.size());
                if (status == 404) {
                    check(d.test().equals("The test message was sent."), "test after 404");
                } else {
                    d.saveWebhook(fake.address().toCharArray());
                }
                fake.bodies.clear();
                d.priceAlerts(World.MAIN, hits(1));
                idle(d);
                check(fake.bodies.size() == 1, "sends again after " + status);
            }
        }
    }

    private static void dropping() throws Exception {
        for (int way = 0; way < 2; way++) {
            try (Fake fake = new Fake()) {
                Discord[] d = new Discord[1];
                boolean change = way == 1;
                d[0] = ready(folder(), fake, millis -> {  // while it waits to retry
                    try {
                        if (change) {
                            d[0].saveWebhook(fake.address().toCharArray());
                        } else {
                            d[0].set(config(false));
                        }
                    } catch (IOException e) {
                        throw new AssertionError(e);
                    }
                });
                fake.answers.add(new Answer(429, "1", ""));
                d[0].priceAlerts(World.MAIN, hits(25));
                idle(d[0]);
                check(fake.bodies.size() == 1, (change ? "another webhook" : "switched off") + " keeps sending: "
                        + fake.bodies.size());
            }
        }
    }

    private static void conversions() throws Exception {
        try (Fake fake = new Fake()) {
            Discord d = ready(fake);
            List<Row> sets = new ArrayList<>();
            for (int i = 1; i <= 14; i++) {
                sets.add(row(Kind.SETS, "Set " + i, 1000 * i, 1, 60));
            }
            sets.add(row(Kind.SETS, "Too little", 999, 9999, 60));
            sets.add(row(Kind.SETS, "Too old", 900_000, 1, 25 * 3600));
            sets.add(row(Kind.SETS, "Nobody trades it", 9_000_000, 0.0001, 60));
            List<Row> herbs = List.of(row(Kind.HERBS, "Good herb", 10, 500, 60), row(Kind.HERBS, "Slow herb", 5000, 0.5, 60));
            Map<Kind, List<Row>> rows = Map.of(Kind.SETS, sets, Kind.HERBS, herbs);
            d.conversions(World.MAIN, rows);
            idle(d);
            List<String> titles = fake.titles();
            check(titles.size() == 10 && titles.get(0).equals("Good herb") && titles.get(1).equals("Set 14")
                    && titles.get(9).equals("Set 6"), "best ten: " + titles);
            String first = fake.bodies.get(0).toString();
            check(first.contains("14,000 gp") && first.contains("12.50%") && first.contains("Buy limit"), "fields: " + first);

            fake.bodies.clear();
            d.conversions(World.MAIN, rows);
            idle(d);
            check(fake.titles().equals(List.of("Set 5", "Set 4", "Set 3", "Set 2", "Set 1")), "the rest: " + fake.titles());

            fake.bodies.clear();
            NOW.addAndGet(29 * 60_000L);
            d.conversions(World.MAIN, rows);
            idle(d);
            check(fake.bodies.isEmpty(), "within the cooldown");
            NOW.addAndGet(60_000L);
            d.conversions(World.MAIN, rows);
            idle(d);
            check(fake.titles().size() == 10, "after the cooldown: " + fake.titles().size());

            // A message that did not arrive does not count.
            NOW.addAndGet(60 * 60_000L);
            fake.bodies.clear();
            fake.answers.add(new Answer(400, null, ""));
            Map<Kind, List<Row>> one = Map.of(Kind.SETS, List.of(sets.get(0)));
            d.conversions(World.MAIN, one);
            idle(d);
            d.conversions(World.MAIN, one);
            idle(d);
            check(fake.bodies.size() == 2, "sent again after a failure: " + fake.bodies.size());

            fake.bodies.clear();
            d.set(config(true, Kind.CRAFTING));
            d.conversions(World.HC, rows);
            d.set(config(true));
            check(!d.wantsConversions(), "no family ticked");
            d.conversions(World.HC, rows);
            idle(d);
            check(fake.bodies.isEmpty(), "unticked family");
        }
    }

    private static void newlyMet() {
        List<Alert> before = List.of(new Alert(1, "A", 100L, null, false, 0, false),
                new Alert(2, "B", null, 200L, false, 4, false), new Alert(3, "C", 100L, null, true, 2, true),
                new Alert(4, "D", 100L, null, false, 0, false));
        List<Alert> after = List.of(new Alert(1, "A", 100L, null, false, 1, false),
                new Alert(2, "B", null, 200L, false, 5, false), new Alert(3, "C", 100L, null, true, 3, true),
                before.get(3));
        List<Alert> first = Discord.newlyMet(before, after, Set.of());
        check(first.equals(List.of(after.get(0), after.get(1))), "first check: " + first);
        List<Alert> later = Discord.newlyMet(before, after, Set.of(before.get(1).key()));
        check(later.equals(List.of(after.get(0))), "already true: " + later);
    }
}
