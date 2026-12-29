package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.ChartStyle.Part;
import com.google.gson.JsonObject;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.function.BooleanSupplier;

public final class ChartColourSyncTests {
    private static final String KEY_A = "test-key-aaaaaaaaaaaaaaaa", KEY_B = "test-key-bbbbbbbbbbbbbbbb";
    private static int failures;

    private static final Account.Vault PLAIN = new Account.Vault() {
        public byte[] protect(byte[] plain) {
            return plain.clone();
        }

        public byte[] unprotect(byte[] secret) {
            return secret.clone();
        }
    };

    /** A website with the colours of two accounts. */
    private static final class Site {
        final Map<String, JsonObject> colours = new LinkedHashMap<>();
        final List<String> puts = new CopyOnWriteArrayList<>(), paths = new CopyOnWriteArrayList<>();
        volatile boolean knows = true;
        volatile int putStatus = 200;
        volatile Runnable duringPut = () -> {};

        Site() {
            colours.put("a", new JsonObject());
            colours.put("b", new JsonObject());
        }

        synchronized String preferences(String who) {
            JsonObject o = new JsonObject();
            o.addProperty("status", "ok");
            o.add("account_settings", new JsonObject());
            if (knows) {
                o.add("chart_colors", colours.get(who).deepCopy());
            }
            return o.toString();
        }

        synchronized void merge(String who, JsonObject sent) {
            for (var e : sent.entrySet()) {
                if (e.getValue().isJsonNull()) {
                    colours.get(who).remove(e.getKey());
                } else {
                    colours.get(who).add(e.getKey(), e.getValue());
                }
            }
        }

        synchronized String colour(String who, String name) {
            return Json.text(colours.get(who), name, "");
        }

        synchronized void set(String who, String name, String value) {
            colours.get(who).addProperty(name, value);
        }
    }

    public static void main(String[] args) throws Exception {
        Path folder = Files.createTempDirectory("chart-colours");
        Log.init(folder.resolve("logs"));
        Site site = new Site();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", x -> {
            String sent = new String(x.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
            String path = x.getRequestURI().getPath(), method = x.getRequestMethod();
            String auth = String.valueOf(x.getRequestHeaders().getFirst("Authorization"));
            String who = auth.endsWith(KEY_A) || auth.endsWith("token-a") ? "a" : "b";
            site.paths.add(method + " " + path);
            int status = 200;
            String body = "{}";
            if (path.equals("/api/v1/auth/key-login")) {
                body = "{\"authenticated\":true,\"session_token\":\"token-" + who + "\",\"user_scope\":\"user:" + who
                        + "\",\"display_name\":\"" + who + "\"}";
            } else if (path.equals("/api/v1/sync/preferences") && method.equals("GET")) {
                body = site.preferences(who);
            } else if (path.equals("/api/v1/sync/preferences") && method.equals("PUT") && auth.startsWith("Bearer token-")) {
                site.puts.add(who + " " + sent);
                site.duringPut.run();
                status = site.putStatus;
                if (status == 200) {
                    site.merge(who, Json.object(Json.get(Json.object(Json.parse(sent)), "chart_colors")));
                    body = site.preferences(who);
                }
            }
            byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
            x.sendResponseHeaders(status, bytes.length);
            x.getResponseBody().write(bytes);
            x.close();
        });
        server.start();
        try {
            keys(folder.resolve("keys"));
            oldDefaults(folder.resolve("old"));
            merging(folder.resolve("merge"));
            account(folder.resolve("account"), site, "http://127.0.0.1:" + server.getAddress().getPort());
            Path log = folder.resolve("logs/java-gui.log");
            check(!Files.exists(log) || !Files.readString(log).contains("test-key")
                    && !Files.readString(log).contains("token-"), "secret in the log");
        } finally {
            server.stop(0);
            try (var files = Files.walk(folder)) {
                files.sorted(Comparator.reverseOrder()).forEach(p -> p.toFile().delete());
            }
        }
        System.out.println(failures == 0 ? "ChartColourSyncTests passed" : failures + " ChartColourSyncTests failed");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void check(boolean ok, String what) {
        if (!ok) {
            failures++;
            System.out.println("FAIL " + what);
        }
    }

    private static void keys(Path folder) {
        ChartStyle style = new ChartStyle();
        for (Part part : Part.values()) {
            style.colour(part, 0x010101 + part.ordinal());
        }
        style.bind("one");
        Map<String, Integer> send = style.pending("one");
        List<String> expected = List.of("buy", "sell", "live", "sma", "ema", "bollinger", "vwap", "rsi", "spread",
                "netUp", "netDown", "support", "resistance", "donchianUpper", "donchianLower", "supertrendUp",
                "supertrendDown");
        check(send.keySet().equals(new java.util.HashSet<>(expected)), "the 17 account keys: " + send.keySet());
        Map<String, Part> mapping = new LinkedHashMap<>();
        Part[] parts = {Part.BUY, Part.SELL, Part.LIVE, Part.SMA, Part.EMA, Part.BOLLINGER, Part.VWAP, Part.RSI,
            Part.SPREAD, Part.NET_UP, Part.NET_DOWN, Part.SUPPORT, Part.RESISTANCE, Part.DONCHIAN_HIGH,
            Part.DONCHIAN_LOW, Part.SUPERTREND_UP, Part.SUPERTREND_DOWN};
        for (int i = 0; i < parts.length; i++) {
            mapping.put(expected.get(i), parts[i]);
        }
        mapping.forEach((name, part) -> check(send.get(name) == style.colour(part).intValue(), "maps " + name));
        check(style.pending("two").isEmpty(), "nothing for another account");
    }

    private static void oldDefaults(Path folder) throws Exception {
        Files.createDirectories(folder);
        Path file = folder.resolve("chart-style.json");
        Files.writeString(file, "{\"buy\":\"#62b0ff\",\"sell\":\"#f7c948\",\"live\":\"#9ad67a\",\"sma\":\"#c084fc\"}");
        ChartStyle style = new ChartStyle();
        style.open(folder);
        check(style.colour(Part.BUY) == null && style.colour(Part.SELL) == null && style.colour(Part.LIVE) == null,
                "a saved old default is not a pick");
        check(style.colour(Part.SMA) == 0xc084fc, "other saved colours stay");
        style.colour(Part.BUY, 0x62b0ff);
        style.flush();
        ChartStyle again = new ChartStyle();
        again.open(folder);
        check(again.colour(Part.BUY) == 0x62b0ff, "the same colour picked now is a pick");
        again.bind("one");
        check(again.pending("one").get("buy") == 0x62b0ff, "a change before login is kept");
    }

    private static void merging(Path folder) throws Exception {
        Files.createDirectories(folder);
        Files.writeString(folder.resolve("chart-style.json"),
                "{\"sell\":\"#111111\",\"sma\":\"#222222\",\"average\":\"#333333\"}");
        ChartStyle style = new ChartStyle();
        style.open(folder);
        style.colour(Part.EMA, 0x444444);
        style.colour(Part.EMA, null);  // a reset before any login
        style.colour(Part.VWAP, 0x555555);
        style.bind("one");
        style.merge("one", Map.of("sell", 0xaaaaaa, "ema", 0xbbbbbb, "vwap", 0xcccccc, "rsi", 0xdddddd));
        check(style.colour(Part.SELL) == 0xaaaaaa, "the server's value beats an older pick");
        check(style.colour(Part.EMA) == 0xbbbbbb, "a reset before login removes nothing");
        check(style.colour(Part.VWAP) == 0x555555, "a pending colour stays");
        check(style.colour(Part.RSI) == 0xdddddd && style.colour(Part.AVERAGE) == 0x333333, "new and local colours");
        check(style.pending("one").equals(Map.of("sma", 0x222222, "vwap", 0x555555)),
                "an older pick the server lacks is sent: " + style.pending("one"));
        style.accepted("one", Map.of("sma", 0x222222, "vwap", 0x000000));
        check(style.pending("one").equals(Map.of("vwap", 0x555555)), "changed meanwhile stays pending");
        style.merge("one", Map.of());
        check(style.colour(Part.SELL) == null && style.colour(Part.SMA) == null && style.colour(Part.VWAP) == 0x555555,
                "no value on the server means the default");
        style.colour(Part.SPREAD, 0x123456);
        style.resetColours();
        check(style.pending("one").containsKey("spread") && style.pending("one").get("spread") == null
                && !style.pending("one").containsKey("average"), "a reset is pending");
        style.flush();
        ChartStyle read = new ChartStyle();
        read.open(folder);
        check(read.pending("one").equals(style.pending("one")), "pending changes are saved");
        read.bind("two");
        check(read.pending("two").isEmpty() && read.pending("one").isEmpty(), "dropped with another account");
        read.merge("one", Map.of("buy", 1));
        check(read.colour(Part.BUY) == null, "an answer of the earlier account is not used");
    }

    private static void account(Path folder, Site site, String address) throws Exception {
        ChartStyle style = new ChartStyle();
        style.open(folder);
        ChartColourSync sync = new ChartColourSync(style, 30);
        Account account = new Account(folder, PLAIN);

        // a server without the field
        site.knows = false;
        style.colour(Part.SELL, 0x111111);
        account.login(address, KEY_A.toCharArray());
        sync.follow(account);
        style.colour(Part.BUY, 0x222222);
        pause();
        check(site.puts.isEmpty(), "nothing is sent to a server without chart_colors");
        check(style.colour(Part.SELL) == 0x111111 && style.colour(Part.BUY) == 0x222222, "and nothing is reset");

        // the server learns it: read with the next refresh
        site.knows = true;
        site.set("a", "rsi", "#ABCDEF");
        account.refresh();
        sync.follow(account);
        check(style.colour(Part.RSI) == 0xabcdef, "colours are read");
        until(() -> site.colour("a", "buy").equals("#222222") && site.colour("a", "sell").equals("#111111"), "sent");
        String identity = address + " user:a";
        until(() -> style.pending(identity).isEmpty(), "accepted");
        check(site.puts.stream().allMatch(p -> Json.object(Json.parse(p.substring(2))).keySet()
                .equals(java.util.Set.of("chart_colors"))), "only chart_colors is sent: " + site.puts);
        check(!String.join("", site.puts).contains("rsi"), "only pending keys");
        check(site.paths.stream().filter("PUT /api/v1/sync/preferences"::equals).count() == site.puts.size()
                && site.paths.get(site.paths.size() - 1).equals("POST /api/v1/auth/logout"), "the session is closed");

        // a reset, debounced with a second change
        site.puts.clear();
        style.colour(Part.BUY, null);
        style.colour(Part.LIVE, 0x333333);
        until(() -> site.colour("a", "live").equals("#333333") && site.colour("a", "buy").isEmpty(), "reset sent");
        until(() -> style.pending(identity).isEmpty(), "reset accepted");
        check(site.puts.size() == 1 && site.puts.get(0).contains("\"buy\":null"), "one request: " + site.puts);

        // a failed send changes nothing and waits
        site.puts.clear();
        site.putStatus = 500;
        style.colour(Part.EMA, 0x444444);
        until(() -> site.puts.size() == 1, "tried");
        pause();
        check(site.puts.size() == 1 && style.colour(Part.EMA) == 0x444444 && style.pending(identity).containsKey("ema"),
                "kept, no polling");
        style.volumeShare(0.3, true);
        pause();
        check(site.puts.size() == 1, "other chart changes do not retry");
        site.putStatus = 200;
        account.refresh();
        sync.follow(account);
        until(() -> site.colour("a", "ema").equals("#444444"), "sent at the next read");
        until(() -> style.pending(identity).isEmpty(), "then accepted");

        // changed again while on the way
        site.puts.clear();
        site.duringPut = () -> {
            site.duringPut = () -> {};
            style.colour(Part.VWAP, 0x666666);
        };
        style.colour(Part.VWAP, 0x555555);
        until(() -> site.colour("a", "vwap").equals("#666666"), "the newer colour follows: " + site.puts);
        until(() -> style.pending(identity).isEmpty(), "and is accepted");

        // another account gets nothing of the first one
        site.putStatus = 500;
        style.colour(Part.SMA, 0x777777);
        pause();
        site.putStatus = 200;
        site.puts.clear();
        account.logout();
        sync.follow(account);
        style.colour(Part.SPREAD, 0x888888);
        pause();
        check(site.puts.isEmpty(), "nothing is sent when logged out");
        site.set("b", "buy", "#999999");
        account.login(address, KEY_B.toCharArray());
        sync.follow(account);
        pause();
        check(site.puts.isEmpty() && site.colour("b", "sma").isEmpty(), "pending changes stay with their account: " + site.puts);
        check(style.colour(Part.BUY) == 0x999999 && style.colour(Part.SMA) == null && style.colour(Part.EMA) == null,
                "the second account's colours");
        check(!Files.readString(folder.resolve("chart-style.json")).contains("test-key"), "no key in chart-style.json");
    }

    private static void pause() throws InterruptedException {
        Thread.sleep(400);
    }

    private static void until(BooleanSupplier done, String what) throws InterruptedException {
        for (int i = 0; i < 500 && !done.getAsBoolean(); i++) {
            Thread.sleep(10);
        }
        check(done.getAsBoolean(), what);
    }
}
