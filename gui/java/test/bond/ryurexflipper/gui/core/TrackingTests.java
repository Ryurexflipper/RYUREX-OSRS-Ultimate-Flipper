package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.World;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;

/** The statistics against the cases of trackingStats.test.ts, damaged rows, and the read from a fake server. */
public final class TrackingTests {
    private static final String GOOD = "test-key-0123456789abcdef";
    private static final long NOW = 1_800_000_000L, DAY = Tracking.DAY;
    private static int failures;

    private static final Account.Vault PLAIN = new Account.Vault() {
        public byte[] protect(byte[] plain) { return plain.clone(); }
        public byte[] unprotect(byte[] secret) { return secret.clone(); }
    };

    public static void main(String[] args) throws Exception {
        statistics();
        damaged();
        reading();
        System.out.println(failures == 0 ? "TrackingTests passed" : failures + " TrackingTests failed");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void check(boolean ok, String what) {
        if (!ok) {
            failures++;
            System.out.println("FAIL " + what);
        }
    }

    private static String row(int item, String name, long buy, long sell, long qty, long unit, long profit, long time) {
        return "{\"item_id\":" + item + ",\"name\":\"" + name + "\",\"buy\":" + buy + ",\"sell\":" + sell + ",\"qty\":" + qty
                + ",\"profit_unit\":" + unit + ",\"est_profit\":" + profit + ",\"ts\":" + time + ",\"status\":\"closed\"}";
    }

    private static void statistics() throws IOException {
        List<Tracking.Flip> flips = Tracking.parse("{\"rows\":[" + row(1, "Whip", 1000, 1200, 10, 176, 1760, NOW - 100) + ","
                + row(1, "Whip", 1000, 900, 5, -118, -590, NOW - 2 * DAY) + ","
                + row(2, "Rune", 50, 80, 100, 28, 2800, NOW - 40 * DAY) + "]}", 2000).flips();
        Tracking.Stats s = Tracking.stats(flips, NOW);
        check(s.flips() == 3 && s.profit() == 1760 - 590 + 2800 && s.wins() == 2, "totals: " + s);
        check(Math.round(s.winRate()) == 67, "win rate");
        check(s.spent() == 20_000, "spent");
        check(s.taxPaid() == (1200 - 1000 - 176) * 10 + (900 - 1000 + 118) * 5 + (80 - 50 - 28) * 100, "tax: " + s.taxPaid());
        check(s.best().name().equals("Rune") && s.worst().profit() == -590, "best and worst");
        check(s.avgProfit() == Math.round(3970 / 3.0) && Math.abs(s.roi() - 3970 * 100 / 20_000.0) < 1e-9, "average and ROI");
        check(s.items().stream().map(Tracking.ItemStat::name).toList().equals(List.of("Rune", "Whip"))
                && s.items().get(1).flips() == 2, "items by profit: " + s.items());
        check(s.daily().size() > 40 && s.daily().get(s.daily().size() - 1).cumulative() == s.profit(), "daily running total");

        Tracking.Stats none = Tracking.stats(List.of(), NOW);
        check(none.flips() == 0 && none.winRate() == 0 && none.daily().isEmpty() && none.best() == null
                && none.avgProfit() == 0 && none.roi() == 0, "no rows: " + none);
        check(Tracking.profitSince(flips, NOW, DAY) == 1760, "today");
        check(Tracking.profitSince(flips, NOW, 7 * DAY) == 1760 - 590, "7 days");

        // days before the 120 day window still count toward the running total
        List<Tracking.Flip> old = Tracking.parse("{\"rows\":[" + row(1, "a", 1, 2, 1, 1, 7, NOW - 500 * DAY) + ","
                + row(1, "a", 1, 2, 1, 1, 3, NOW) + "]}", 2000).flips();
        List<Tracking.Day> daily = Tracking.stats(old, NOW).daily();
        check(daily.size() == 120 && daily.get(0).cumulative() == 7 && daily.get(119).cumulative() == 10, "window");
    }

    private static void damaged() throws IOException {
        Tracking.Result r = Tracking.parse("{\"rows\":[null, 5, \"x\", [], {}, {\"item_id\":4151,\"buy\":\"abc\",\"buy_price\":\"12\","
                + "\"qty\":null,\"est_profit\":{},\"ts\":\"\",\"created_at\":99,\"status\":null},"
                + "{\"item_name\":\"  \\u0000Rune \",\"margin_gp\":4,\"sell_price\":9,\"est_profit\":1e999,\"status\":\"CLOSED\"}]}", 2000);
        check(r.flips().size() == 3 && !r.cut(), "only objects are rows: " + r);
        check(r.flips().get(0).name().equals("Unknown item") && r.flips().get(0).open() && r.flips().get(0).profit() == 0, "empty row");
        Tracking.Flip second = r.flips().get(1), third = r.flips().get(2);
        check(second.name().equals("Item 4151") && second.buy() == 12 && second.time() == 99 && second.profit() == 0, "fallbacks: " + second);
        check(third.name().equals("Rune") && third.profitUnit() == 4 && third.sell() == 9 && third.profit() == 0 && !third.open(), "names: " + third);
        Tracking.stats(r.flips(), NOW);
        check(Tracking.parse("{\"rows\":[{},{}]}", 2).cut(), "the limit cuts");
        for (String bad : new String[] {"", "<html>", "[]", "{}", "{\"rows\":5}", "{\"status\":\"empty\"}"}) {
            try {
                Tracking.parse(bad, 2000);
                check(false, "accepted: " + bad);
            } catch (IOException e) {
                check(e.getMessage().contains("unusable"), "message for " + bad);
            }
        }
    }

    private static void reading() throws Exception {
        Path folder = Files.createTempDirectory("tracking-test");
        Log.init(folder.resolve("logs"));
        List<String> calls = new ArrayList<>();
        int[] status = {200};
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", x -> {
            boolean login = x.getRequestURI().getPath().equals("/api/v1/auth/key-login");
            if (!login) {
                calls.add(x.getRequestMethod() + " " + x.getRequestURI() + " " + x.getRequestHeaders().getFirst("Authorization"));
            }
            x.getRequestBody().readAllBytes();
            byte[] bytes = (login ? "{\"authenticated\":true,\"user\":\"tester\"}"
                    : "{\"status\":\"ok\",\"rows\":[" + row(2, "Rune", 1, 2, 1, 1, 1, NOW) + "]}").getBytes(StandardCharsets.UTF_8);
            x.sendResponseHeaders(login ? 200 : status[0], bytes.length);
            x.getResponseBody().write(bytes);
            x.close();
        });
        server.start();
        try {
            Account account = new Account(folder, PLAIN);
            fails(account, World.MAIN, "Not logged in");
            check(calls.isEmpty(), "nothing is asked without a key");
            int before = account.session();
            String address = "http://127.0.0.1:" + server.getAddress().getPort();
            account.login(address, GOOD.toCharArray());
            int in = account.session();
            check(in != before, "a login is another session");
            account.login(address, GOOD.toCharArray());
            check(account.session() == in, "the same key again is not");

            check(Tracking.load(account, World.MAIN).flips().size() == 1, "one flip");
            Tracking.load(account, World.HC);
            check(calls.equals(List.of("GET /api/v1/plugin/tracking?status=all&limit=2000&world=main Bearer " + GOOD,
                    "GET /api/v1/plugin/tracking?status=all&limit=2000&world=hc Bearer " + GOOD)), "calls: " + calls.size());
            status[0] = 401;
            try {
                Tracking.load(account, World.MAIN);
                check(false, "401 accepted");
            } catch (Tracking.Refused e) {
                check(!e.getMessage().contains(GOOD), "no key in the message");
            }
            status[0] = 307;
            fails(account, World.MAIN, "HTTP 307");
            status[0] = 400;
            fails(account, World.HC, "switched off");
            server.stop(0);
            fails(account, World.MAIN, "Could not reach");
            account.logout();
            check(account.session() != in, "a logout is another session");
        } finally {
            server.stop(0);
            try (var files = Files.walk(folder)) {
                files.sorted(Comparator.reverseOrder()).forEach(p -> p.toFile().delete());
            }
        }
    }

    private static void fails(Account account, World world, String part) {
        try {
            Tracking.load(account, world);
            check(false, "expected a failure: " + part);
        } catch (IOException e) {
            check(e.getMessage().contains(part) && !e.getMessage().contains(GOOD), "message: " + e.getMessage());
        }
    }
}
