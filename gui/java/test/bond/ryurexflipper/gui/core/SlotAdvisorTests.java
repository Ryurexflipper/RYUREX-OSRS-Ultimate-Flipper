package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.SlotAdvisor.Action;
import bond.ryurexflipper.gui.core.SlotAdvisor.Advice;
import bond.ryurexflipper.gui.core.SlotAdvisor.Feed;
import bond.ryurexflipper.gui.core.SlotAdvisor.Limits;
import bond.ryurexflipper.gui.core.SlotAdvisor.Offer;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;

public final class SlotAdvisorTests {
    private static final String KEY = "test-key-0123456789abcdef";
    private static final double NOW = 1_800_000_000;
    private static int checks, failures;

    public static void main(String[] args) throws Exception {
        rules();
        tax();
        fixes();
        Path folder = Files.createTempDirectory("slots-test");
        Log.init(folder.resolve("logs"));
        try {
            byHand(folder.resolve("config/slots.json"));
            server(folder);
        } finally {
            try (var files = Files.walk(folder)) {
                files.sorted(Comparator.reverseOrder()).forEach(p -> p.toFile().delete());
            }
        }
        System.out.println("SlotAdvisorTests: " + checks + " checks, " + failures + " failed");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void check(boolean ok, String what) {
        checks++;
        if (!ok) {
            failures++;
            System.out.println("FAIL " + what);
        }
    }

    private static Offer offer(boolean buying, String status, long price, double hours) {
        return new Offer(0, 4151, "Abyssal whip", buying, status, price, 2, 10, NOW - hours * 3600);
    }

    private static void is(Offer o, long high, long low, Action action, Long suggested, Long impact) {
        Advice a = SlotAdvisor.advise(o, high, low, Limits.DEFAULT, NOW);
        check(a.action() == action && java.util.Objects.equals(a.suggested(), suggested)
                && java.util.Objects.equals(a.impact(), impact), action + " expected: " + a);
    }

    private static void rules() {
        is(offer(true, "BUYING", 1000, 0), 1100, 1010, Action.OK, null, null);  // exactly 1% is still fine
        is(offer(true, "BUYING", 1000, 9), 1100, 1011, Action.RAISE_BID, 1012L, -96L);
        is(offer(true, "BUYING", 1000, 1), 1300, 1200, Action.RAISE_BID, 1201L, -1608L);
        is(offer(true, "BUYING", 1000, 3), 1300, 1200, Action.ABORT, 1201L, -1608L);
        is(offer(true, "BUYING", 1000, 0), 1300, 0, Action.NO_DATA, null, null);
        is(offer(true, "BUYING", 0, 0), 1300, 1200, Action.NO_PRICE, null, null);
        is(offer(false, "SELLING", 1000, 0), 1000, 900, Action.OK, null, null);
        is(offer(false, "SELLING", 1040, 9), 1000, 900, Action.LOWER_ASK, 999L, (999 - 19 - 1040 + 20) * 8L);
        is(offer(false, "SELLING", 1200, 9), 1000, 900, Action.ABORT, 999L, (999 - 19 - 1200 + 24) * 8L);
        is(offer(false, "SELLING", 1200, 9), 0, 0, Action.NO_DATA, null, null);
        is(offer(true, "BOUGHT", 900, 0), 1000, 900, Action.SELL_NOW, 999L, 160L);  // net of 999 is 980
        is(offer(true, "BOUGHT", 0, 0), 1000, 900, Action.SELL_NOW, 999L, null);
        is(offer(true, "BOUGHT", 900, 0), 0, 900, Action.NO_DATA, null, null);
        is(offer(false, "SOLD", 900, 0), 0, 0, Action.COMPLETE, null, null);
        Limits patient = new Limits(0.25, 0.5, 3600);
        check(SlotAdvisor.advise(offer(true, "BUYING", 1000, 3), 1300, 1200, patient, NOW).action() == Action.OK, "own limits");
        check(SlotAdvisor.advise(offer(true, "BUYING", 100_000, 3), 0, 99_999, Limits.DEFAULT, NOW).detail()
                .equals("Bid 100,000 vs market lo 99,999 (-0.0%)"), "Python's minus zero");
    }

    private static Advice advise(String name, boolean buying, String status, long price, long filled, long total,
                                 long high, long low, double hours) {
        return SlotAdvisor.advise(new Offer(0, 1, name, buying, status, price, filled, total, NOW - hours * 3600), high, low,
                Limits.DEFAULT, NOW);
    }

    private static void tax() {
        check(GeTax.tax(49, "Coal") == 0 && GeTax.tax(50, "Coal") == 1 && GeTax.tax(1, null) == 0, "tax minimum");
        check(GeTax.tax(250_000_000, "Coal") == 5_000_000 && GeTax.tax(2_000_000_000, null) == 5_000_000, "tax cap");
        check(GeTax.tax(1000, " LOBSTER ") == 0 && GeTax.tax(1000, "Raw lobster") == 20, "exempt by name");
        check(GeTax.tax(9_000_000, "Old school bond") == 0 && GeTax.resaleCost(9_000_000, "Old school bond") == 900_000, "bond");
        check(GeTax.resaleCost(1000, "Coal") == 20 && GeTax.resaleCost(1000, "Lobster") == 0, "resale of other items");
        for (long paid : new long[] {1, 49, 50, 51, 1000, 244_999_999, 245_000_000, 2_000_000_000L}) {
            for (String name : new String[] {"Coal", "Lobster", "Old school bond"}) {
                long at = SlotAdvisor.breakEven(paid, name);
                check(at - GeTax.resaleCost(at, name) >= paid && (at == 1 || at - 1 - GeTax.resaleCost(at - 1, name) < paid),
                        "break-even " + paid + " " + name + ": " + at);
            }
        }
    }

    private static void fixes() {
        // 1. at a loss, exactly break-even, zero margin
        Advice a = advise("Coal", true, "BOUGHT", 1000, 10, 10, 1000, 900, 0);
        check(a.action() == Action.HOLD_LOSS && a.suggested() == null && a.impact() == -200
                && a.detail().contains("Break-even sell price: 1,020") && a.detail().contains("high 1,000"), "loss: " + a);
        a = advise("Coal", true, "BOUGHT", 980, 10, 10, 1000, 900, 0);
        check(a.action() == Action.SELL_NOW && a.impact() == 0 && a.detail().contains("margin +0 (+0.0%)"), "break-even: " + a);
        check(advise("Coal", true, "BOUGHT", 981, 10, 10, 1000, 900, 0).action() == Action.HOLD_LOSS, "1 gp short");
        check(advise("Coal", true, "BOUGHT", 1000, 0, 10, 1000, 0, 0).impact() == 0, "nothing filled");
        // 2. offers far off in the costly direction
        a = advise("Coal", true, "BUYING", 1011, 0, 10, 1000, 900, 9);
        check(a.action() == Action.LOWER_BID && a.suggested() == 1000 && a.impact() == null, "bid far above: " + a);
        check(advise("Coal", true, "BUYING", 1010, 0, 10, 1000, 1000, 0).action() == Action.OK, "bid 1% above");
        check(advise("Coal", true, "BUYING", 1011, 0, 10, 1000, 0, 0).action() == Action.LOWER_BID, "no low, bid above");
        a = advise("Coal", false, "SELLING", 890, 0, 10, 1000, 900, 9);
        check(a.action() == Action.RAISE_ASK && a.suggested() == 900 && a.impact() == null, "ask far below: " + a);
        check(advise("Coal", false, "SELLING", 891, 0, 10, 1000, 900, 0).action() == Action.OK, "ask 1% below");
        check(advise("Coal", false, "SELLING", 890, 0, 10, 0, 900, 0).action() == Action.RAISE_ASK, "no high, ask below");
        check(advise("Coal", false, "SELLING", 890, 0, 10, 1000, 0, 0).action() == Action.OK, "no low");
        check(advise("Coal", true, "BUYING", 2000, 0, 10, 0, 900, 0).action() == Action.OK, "no high");
        // 3. tax by name
        a = advise("Lobster", true, "BOUGHT", 990, 10, 10, 1000, 900, 0);
        check(a.action() == Action.SELL_NOW && a.impact() == 90 && a.detail().contains("no tax"), "exempt: " + a);
        a = advise("Old school bond", true, "BOUGHT", 9_000_000, 1, 1, 9_500_001, 9_000_000, 0);
        check(a.action() == Action.HOLD_LOSS && a.impact() == -450_000 && a.detail().contains("bond fee"), "bond bought: " + a);
        a = advise("Old school bond", false, "SELLING", 1100, 0, 10, 1000, 900, 0);
        check(a.impact() == (999 - 1100) * 10L, "bond listed pays no tax and no fee: " + a);
        a = advise("Coal", true, "BOUGHT", 1, 1, 1, 300_000_001, 1, 0);
        check(a.impact() == 300_000_000L - 5_000_000 - 1, "tax cap: " + a);
        // 4. cancelled offers keep their slot
        a = advise("Coal", true, "CANCELLED_BUY", 100, 3, 10, 0, 0, 0);
        check(a.action() == Action.COLLECT_CANCELLED && a.suggested() == null && a.detail().contains("3 of 10 bought"), "cancelled buy: " + a);
        a = advise("Coal", false, "CANCELLED_SELL", 0, 0, 10, 100, 90, 0);
        check(a.action() == Action.COLLECT_CANCELLED && a.detail().contains("sell"), "cancelled sell: " + a);
        // 5. price 1
        a = advise("Coal", true, "BOUGHT", 1, 5, 5, 1, 1, 0);
        check(a.action() == Action.SELL_NOW && a.suggested() == 1 && a.impact() == 0, "price 1: " + a);
        a = advise("Coal", false, "SELLING", 3, 0, 5, 1, 1, 0);
        check(a.action() == Action.LOWER_ASK && a.suggested() == 1, "ask never below 1: " + a);
        // 6. the wording of an old offer, and nothing left to fill
        a = advise("Coal", true, "BUYING", 1000, 10, 10, 1300, 1200, 3);
        check(a.action() == Action.ABORT && a.detail().startsWith("No change for 3.0 h") && a.impact() == 0, "old: " + a);
    }

    private static void byHand(Path file) throws IOException {
        check(SlotAdvisor.load(file).isEmpty(), "no file yet");
        List<Offer> offers = List.of(offer(true, "BUYING", 1000, 1),
                new Offer(7, 2, "Cannonball \"x\"", false, "SELLING", 5, 0, 11_000, 0));
        SlotAdvisor.save(file, offers);
        check(SlotAdvisor.load(file).equals(offers), "saved and read back: " + SlotAdvisor.load(file));
        check(SlotAdvisor.free(offers) == 6, "free slots");
        for (String damaged : new String[] {"", "{", "{}", "[1,null,{}]", "[{\"slot\":9,\"id\":2,\"st\":\"SOLD\"}]",
                "[{\"slot\":1,\"id\":2,\"st\":\"CANCELLED_BUY\"}]"}) {
            Files.writeString(file, damaged);
            check(SlotAdvisor.load(file).isEmpty(), "damaged file: " + damaged);
        }
    }

    private static void server(Path folder) throws Exception {
        int[] status = {200};
        String[] body = {""};
        List<String> methods = new ArrayList<>(), messages = new ArrayList<>();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", x -> {
            x.getRequestBody().readAllBytes();
            boolean slots = x.getRequestURI().getPath().equals("/api/v1/plugin/slots");
            boolean known = ("Bearer " + KEY).equals(x.getRequestHeaders().getFirst("Authorization"));
            if (slots) {
                methods.add(x.getRequestMethod() + known);
            }
            byte[] bytes = (slots ? body[0] : "{\"authenticated\":true,\"user\":\"tester\"}").getBytes(StandardCharsets.UTF_8);
            x.sendResponseHeaders(slots ? status[0] : 200, bytes.length == 0 ? -1 : bytes.length);
            x.getResponseBody().write(bytes);
            x.close();
        });
        server.start();
        try {
            Account account = new Account(folder.resolve("account"), new Account.Vault() {
                public byte[] protect(byte[] plain) throws IOException { throw new IOException("none"); }
                public byte[] unprotect(byte[] secret) throws IOException { throw new IOException("none"); }
            });
            fails(account, "Log in", messages);
            account.login("http://127.0.0.1:" + server.getAddress().getPort(), KEY.toCharArray());

            body[0] = "{\"status\":\"ok\",\"accountName\":\"Zezima__hc\",\"saved_at\":1800000000,\"trades\":[],\"lastOffers\":{"
                    + "\"3\":{\"id\":2,\"st\":\"SELLING\",\"b\":false,\"p\":200,\"cQIT\":5,\"tQIT\":10,\"t\":1799990000,"
                    + "\"tradeStartedAt\":1799990000,\"name\":\"Cannonball\"},"
                    + "\"0\":{\"id\":4151,\"st\":\"BUYING\",\"b\":true,\"p\":700000,\"cQIT\":0,\"tQIT\":1,\"tradeStartedAt\":0,\"name\":\"\"},"
                    + "\"1\":{\"id\":4,\"st\":\"CANCELLED_BUY\",\"b\":true,\"p\":1,\"name\":\"Coal\"},\"x\":{\"st\":\"BUYING\"},\"5\":7,\"6\":null}}";
            Feed feed = account.slots();
            check(feed.hardcore() && feed.character().equals("Zezima") && feed.savedAt() == 1_800_000_000, "whose slots: " + feed);
            check(feed.offers().equals(List.of(new Offer(0, 4151, "", true, "BUYING", 700_000, 0, 1, 0),
                    new Offer(1, 4, "Coal", true, "CANCELLED_BUY", 1, 0, 0, 0),
                    new Offer(3, 2, "Cannonball", false, "SELLING", 200, 5, 10, 1_799_990_000))), "offers: " + feed.offers());
            body[0] = "{\"status\":\"ok\",\"accountName\":\"\",\"lastOffers\":{},\"saved_at\":0}";
            check(account.slots().equals(new Feed("", 0, List.of())), "nothing sent yet");

            for (String damaged : new String[] {"", "<html>hello</html>", "[]", "{}", "{\"lastOffers\":[]}"}) {
                body[0] = damaged;
                fails(account, "unusable answer", messages);
            }
            body[0] = "{\"detail\":\"" + KEY + "\"}";
            String[] parts = {"rejected", "older engine", "Too many", "HTTP 500"};
            int[] codes = {401, 404, 429, 500};
            for (int i = 0; i < codes.length; i++) {
                status[0] = codes[i];
                fails(account, parts[i], messages);
            }
            check(account.state().loggedIn(), "a refused request keeps the login");
            server.stop(0);
            fails(account, "Could not reach", messages);
        } finally {
            server.stop(0);
        }
        check(methods.stream().allMatch("GETtrue"::equals), "only GET, with the key in the header: " + methods);
        check(messages.stream().noneMatch(m -> m.contains(KEY)), "key in a message");
        Path log = folder.resolve("logs/java-gui.log");
        check(!Files.exists(log) || !Files.readString(log).contains(KEY), "key in the log");
    }

    private static void fails(Account account, String part, List<String> messages) {
        try {
            account.slots();
            check(false, "expected a failure: " + part);
        } catch (IOException e) {
            messages.add(e + " " + e.getCause());
            check(e.getMessage().contains(part), "message '" + e.getMessage() + "' lacks " + part);
        }
    }
}
