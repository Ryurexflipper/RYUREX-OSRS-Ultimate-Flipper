package bond.ryurexflipper.gui.core;

import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;

public final class AccountTests {
    private static final String GOOD = "test-key-0123456789abcdef";
    private static final String OTHER = "test-key-fedcba9876543210";
    private static int failures;
    private static final List<String> messages = new ArrayList<>();

    /** Stands in for Windows where only the file handling is tested. */
    private static final Account.Vault REVERSE = new Account.Vault() {
        public byte[] protect(byte[] plain) {
            byte[] out = new byte[plain.length];
            for (int i = 0; i < plain.length; i++) {
                out[i] = (byte) (plain[plain.length - 1 - i] ^ 0x55);
            }
            return out;
        }

        public byte[] unprotect(byte[] secret) {
            return protect(secret);
        }
    };

    private static final Account.Vault NONE = new Account.Vault() {
        public byte[] protect(byte[] plain) throws IOException {
            throw new IOException("none");
        }

        public byte[] unprotect(byte[] secret) throws IOException {
            throw new IOException("none");
        }
    };

    public static void main(String[] args) throws Exception {
        Path folder = Files.createTempDirectory("account-test");
        Log.init(folder.resolve("logs"));
        List<String> redirected = new ArrayList<>();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", x -> {
            String auth = String.valueOf(x.getRequestHeaders().getFirst("Authorization"));
            String sent = new String(x.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
            String path = x.getRequestURI().getPath();
            int status = 200;
            String body = "{\"authenticated\":true,\"user\":\"tester\"}";
            if (path.startsWith("/limited")) {
                status = 429;
            } else if (path.startsWith("/garbage")) {
                body = "<html>hello</html>";
            } else if (path.startsWith("/moved")) {
                status = 307;
                x.getResponseHeaders().add("Location", "/elsewhere");
            } else if (path.startsWith("/elsewhere")) {
                redirected.add(auth);
            } else if (!auth.equals("Bearer " + GOOD) && !auth.equals("Bearer " + OTHER)) {
                status = 403;
                body = "{\"detail\":\"bad\"}";
            } else if (path.equals("/api/v1/auth/key-login") && !sent.contains("\"api_key\":\"test-key-")) {
                status = 400;
            } else if (path.equals("/api/v1/plugin/open-item")) {
                body = "{\"queued\":true}";
                status = sent.equals("{\"item_id\":4151,\"name\":\"Abyssal whip\"}") ? 200 : 404;
            }
            byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
            x.sendResponseHeaders(status, bytes.length);
            x.getResponseBody().write(bytes);
            x.close();
        });
        server.start();
        String address = "http://127.0.0.1:" + server.getAddress().getPort();
        try {
            logins(folder.resolve("a"), address);
            check(redirected.isEmpty(), "the key is not sent after a redirect");
            encryption(folder.resolve("b"), address);
            memoryOnly(folder.resolve("c"), address);
            addresses();
            website(folder.resolve("d"));
            for (String message : messages) {
                check(!message.contains("test-key") && !message.contains(TOKEN), "secret in a message: " + message);
            }
            Path log = folder.resolve("logs/java-gui.log");
            check(!Files.exists(log) || !Files.readString(log).contains("test-key")
                    && !Files.readString(log).contains(TOKEN), "secret in the log");
        } finally {
            server.stop(0);
            try (var files = Files.walk(folder)) {
                files.sorted(Comparator.reverseOrder()).forEach(p -> p.toFile().delete());
            }
        }
        System.out.println(failures == 0 ? "AccountTests passed" : failures + " AccountTests failed");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void check(boolean ok, String what) {
        if (!ok) {
            failures++;
            System.out.println("FAIL " + what);
        }
    }

    private interface Call {
        void run() throws IOException;
    }

    private static void fails(Call call, String part) {
        try {
            call.run();
            check(false, "expected a failure: " + part);
        } catch (IOException e) {
            messages.add(e.toString());
            check(e.getMessage().contains(part), "message '" + e.getMessage() + "' lacks " + part);
            check(e.getCause() == null || !e.getCause().toString().contains("test-key"), "key in a cause");
        }
    }

    private static void logins(Path config, String address) throws Exception {
        Account account = new Account(config, REVERSE);
        check(!account.state().loggedIn() && account.state().server().equals(Account.DEFAULT_SERVER), "start");
        fails(() -> account.openInPlugin(1, "x"), "No API key");

        char[] typed = ("  " + GOOD + " \n").toCharArray();
        Account.State state = account.login(address + "/", typed);
        check(state.equals(new Account.State(true, "tester", address, "", "", "", false, true)), "login: " + state);
        check(new String(typed).chars().allMatch(c -> c == 0), "the typed key is wiped");
        String file = Files.readString(config.resolve("account.json"));
        check(!file.contains(GOOD), "plain key in account.json");
        check(new Account(config, REVERSE).state().equals(state), "read back");

        fails(() -> account.login(address, "test-key-wrong-000000".toCharArray()), "did not accept");
        fails(() -> account.login(address + "/limited", OTHER.toCharArray()), "Too many attempts");
        fails(() -> account.login(address + "/garbage", OTHER.toCharArray()), "Unexpected answer");
        fails(() -> account.login(address + "/moved", OTHER.toCharArray()), "Unexpected answer");
        fails(() -> account.login("http://127.0.0.1:1", OTHER.toCharArray()), "Could not reach");
        fails(() -> account.login(address, "  ".toCharArray()), "required");
        fails(() -> account.login(address, "test-key\nX: y".toCharArray()), "does not look like");
        check(account.state().equals(state), "a failed login keeps the working one");
        check(Files.readString(config.resolve("account.json")).equals(file), "and the saved key");

        check(account.openInPlugin(4151, "Abyssal whip").startsWith("Sent Abyssal whip"), "plugin");
        fails(() -> account.openInPlugin(2, "Cannonball"), "no open-item route");

        account.logout();
        check(!account.state().loggedIn() && account.state().server().equals(address), "logged out");
        check(!Files.readString(config.resolve("account.json")).contains("\"key\""), "key removed");
        check(!new Account(config, REVERSE).state().loggedIn(), "still logged out");

        for (String damaged : new String[] {"", "{", "[1]", "{\"server\":\"http://example.com\",\"key\":\"AAAA\"}",
                "{\"server\":\"https://x.test\",\"key\":\"%%%\"}", "{\"key\":\"VVVV\"}"}) {
            Files.writeString(config.resolve("account.json"), damaged);
            check(!new Account(config, REVERSE).state().loggedIn(), "damaged file: " + damaged);
        }
    }

    /** With the real Windows encryption; elsewhere there is none to test. */
    private static void encryption(Path config, String address) throws Exception {
        if (!System.getProperty("os.name").startsWith("Windows")) {
            System.out.println("Skipped: Windows encryption");
            return;
        }
        Dpapi dpapi = new Dpapi();
        byte[] plain = GOOD.getBytes(StandardCharsets.US_ASCII);
        byte[] secret = dpapi.protect(plain);
        check(!new String(secret, StandardCharsets.ISO_8859_1).contains(GOOD), "encrypted");
        check(java.util.Arrays.equals(plain, dpapi.unprotect(secret)), "round trip");
        new Account(config).login(address, GOOD.toCharArray());
        check(!Files.readString(config.resolve("account.json")).contains(GOOD), "plain key in account.json");
        Account again = new Account(config);
        check(again.state().loggedIn(), "read back with DPAPI");
        check(again.openInPlugin(4151, "Abyssal whip").startsWith("Sent"), "the decrypted key works");
        secret[secret.length / 2] ^= 1;  // as unreadable as a key of another Windows user
        Files.writeString(config.resolve("account.json"), "{\"server\":\"" + address + "\",\"key\":\""
                + java.util.Base64.getEncoder().encodeToString(secret) + "\"}");
        check(!new Account(config).state().loggedIn(), "undecryptable key: logged out");
    }

    private static void memoryOnly(Path config, String address) throws Exception {
        Account account = new Account(config, NONE);
        Account.State state = account.login(address, GOOD.toCharArray());
        check(state.loggedIn() && !state.keySaved(), "memory only: " + state);
        String file = Files.readString(config.resolve("account.json"));
        check(!file.contains(GOOD) && !file.contains("\"key\""), "nothing saved: " + file);
        check(account.openInPlugin(4151, "Abyssal whip").startsWith("Sent"), "usable this run");
    }

    /** The answers of the website, which can be changed per test. */
    private static final class Site {
        String login = "{\"status\":\"ok\",\"authenticated\":true,\"session_token\":\"" + TOKEN
                + "\",\"user_scope\":\"user:discord:7\",\"display_name\":\"\",\"is_operator\":false}";
        String settings = "{\"displayName\":\" Ryu \",\"osrsUsername\":\"Zezima\",\"discordVerified\":true,\"showInMembers\":true}";
        String members = "[{\"displayName\":\"Ryu\",\"role\":{\"name\":\"Founder\",\"colour\":\"#f5b301\",\"position\":9}},"
                + "{\"displayName\":\"Bob\",\"role\":{\"name\":\"Verified\",\"colour\":\"#9b59b6\",\"position\":1}}]";
        String theme = "{\"mode\":\"dracula\",\"palettes\":{\"dracula\":{\"bg\":\"#111111\"}}}";
        int loginStatus = 200, settingsStatus = 200, membersStatus = 200, logouts;
        final List<String> wrong = new ArrayList<>();

        void answer(com.sun.net.httpserver.HttpExchange x) throws IOException {
            String auth = x.getRequestHeaders().getFirst("Authorization");
            String call = x.getRequestMethod() + " " + x.getRequestURI();
            String wanted = "Bearer " + TOKEN, body = "{}";
            int status = 200;
            switch (call) {
                case "POST /api/v1/auth/key-login" -> {
                    wanted = "Bearer " + GOOD;
                    status = loginStatus;
                    body = login;
                }
                case "GET /api/v1/sync/preferences" -> {
                    status = settingsStatus;
                    body = "{\"account_settings\":" + settings + ",\"theme_settings\":" + theme + "}";
                }
                case "GET /api/v1/public/active-members" -> {
                    wanted = null;
                    status = membersStatus;
                    body = "{\"members\":" + members + "}";
                }
                case "POST /api/v1/auth/logout" -> logouts++;
                default -> wrong.add(call);
            }
            if (!java.util.Objects.equals(auth, wanted)) {
                wrong.add("login sent with " + call);
            }
            x.getRequestBody().readAllBytes();
            byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
            x.sendResponseHeaders(status, bytes.length);
            x.getResponseBody().write(bytes);
            x.close();
        }
    }

    private static final String TOKEN = "session-token-abcdef0123456789";

    private static void website(Path config) throws Exception {
        Site site = new Site();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", site::answer);
        server.start();
        String address = "http://127.0.0.1:" + server.getAddress().getPort();
        Path file = config.resolve("account.json");
        try {
            Account account = new Account(config, REVERSE);
            Account.State founder = new Account.State(true, "Ryu", address, "Founder", "#f5b301", "Zezima", true, true);
            check(account.login(address, GOOD.toCharArray()).equals(founder), "website login: " + account.state());
            check(site.logouts == 1, "the session is closed");
            SiteTheme dracula = account.theme();
            check(dracula.mode().equals("dracula") && dracula.colour("bg") == 0x111111, "the website theme");
            check(dracula.equals(new Account(config, REVERSE).theme()), "the theme is read back");
            check(new Account(config, REVERSE).state().equals(founder), "name and role are read back");

            site.settingsStatus = 500;
            check(account.refresh().equals(founder), "no preferences: the old name stays");
            check(account.theme().equals(dracula), "no preferences: the old theme stays");
            check(site.logouts == 2, "the session is closed after a failure too");
            Account other = new Account(config.resolve("other"), REVERSE);
            check(other.login(address, GOOD.toCharArray()).loggedIn(), "no preferences: still logged in");
            check(other.state().label().equals("your account") && other.state().role().isEmpty(), "and without a name");
            site.settingsStatus = 200;

            site.membersStatus = 500;
            check(account.refresh().equals(founder), "no member list: the old role stays");
            site.membersStatus = 200;
            String members = site.members;
            site.members = members.replace("Bob", "Ryu");
            check(account.refresh().role().isEmpty(), "two members with one name: no role");
            site.members = members.replace("#f5b301", "red;}").replace("Founder", "<html>Mod");
            check(account.refresh().role().equals("<html>Mod") && account.state().roleColour().isEmpty(), "bad colour");
            site.members = members;
            site.settings = site.settings.replace("\"showInMembers\":true", "\"showInMembers\":false");
            check(account.refresh().role().isEmpty() && account.state().name().equals("Ryu"), "not on the member list");

            site.settings = "{\"displayName\":\"\",\"osrsUsername\":\"Zezima\"}";
            check(account.refresh().name().equals("Zezima") && !account.state().discordVerified(), "the OSRS name is next");
            site.settings = "{\"displayName\":\"a\\u202eb\\n" + "x".repeat(200) + "\"}";
            check(account.refresh().name().equals("ab" + "x".repeat(38)), "long and odd name: " + account.state().name());
            site.settings = "{\"displayName\":\"" + TOKEN + "\",\"osrsUsername\":\"" + GOOD + "\"}";
            check(account.refresh().name().isEmpty(), "secrets are not a name");

            // an engine: no session, its own field names
            int before = site.logouts;
            site.login = "{\"authenticated\":true,\"user\":\"discord_123456\",\"role\":\"owner\"}";
            check(account.refresh().label().equals("your account") && account.state().role().equals("Owner"), "engine");
            check(site.logouts == before, "no session to close");
            site.login = site.login.replace("discord_123456", "Alice");
            check(account.refresh().name().equals("Alice"), "engine with a name");

            // files of version 0.2.0 have no role; the name is filled in at the start
            String saved = Files.readString(file).replaceAll("\"(role|roleColour|osrsName|name)\":\"[^\"]*\",", "")
                    .replace("\"discordVerified\":false,", "\"name\":\"\",");
            Files.writeString(file, saved);
            Account old = new Account(config, REVERSE);
            check(old.state().equals(new Account.State(true, "", address, "", "", "", false, true)), "old file: " + old.state());
            check(old.refresh().name().equals("Alice"), "an old file gets its name");
            check(new Account(config, REVERSE).state().name().equals("Alice"), "and keeps it");
            check(Files.readString(file).contains("\"key\""), "the key is still saved");

            site.loginStatus = 401;
            String kept = Files.readString(file);
            fails(old::refresh, "did not accept");
            check(old.state().loggedIn() && Files.readString(file).equals(kept), "a refused key stays saved");
            check(old.theme() != null, "a refused key keeps the theme");
            check(site.wrong.isEmpty(), "requests: " + site.wrong);
            server.stop(0);
            check(old.refresh().name().equals("Alice") && Files.readString(file).equals(kept), "no connection: nothing changes");
            check(new Account(config.resolve("empty"), REVERSE).refresh().equals(
                    Account.State.loggedOut(Account.DEFAULT_SERVER)), "nothing to refresh when logged out");
            other.logout();
            check(other.theme() == null && SiteTheme.saved(config.resolve("other")) == null, "logged out: no website theme");
            for (Path p : new Path[] {file, config.resolve("other/account.json")}) {
                String text = Files.readString(p);
                check(!text.contains(GOOD) && !text.contains(TOKEN), "secret in " + p);
            }
        } finally {
            server.stop(0);
        }
    }

    private static void addresses() throws IOException {
        check(Account.checkServer("https://a.example/").equals("https://a.example"), "https");
        check(Account.checkServer("http://localhost:3420").equals("http://localhost:3420"), "localhost");
        for (String bad : new String[] {"http://a.example", "ftp://localhost", "a.example", GOOD,
                "https://u:p@a.example", "https://a.example?k=1", "http://127.0.0.1.evil.example"}) {
            fails(() -> Account.checkServer(bad), "https://");
        }
    }
}
