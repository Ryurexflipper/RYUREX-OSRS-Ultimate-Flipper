package bond.ryurexflipper.gui.core;

import com.google.gson.JsonElement;
import com.google.gson.JsonNull;
import com.google.gson.JsonObject;
import com.google.gson.JsonPrimitive;
import java.io.IOException;
import java.net.URI;
import java.net.URISyntaxException;
import java.net.http.HttpClient;
import java.net.http.HttpConnectTimeoutException;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.HttpTimeoutException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.Duration;
import java.time.LocalDate;
import java.util.Arrays;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Pattern;

/**
 * The login with an API key. The key is saved only encrypted and never appears in a log, a message or a URL;
 * exceptions of the HTTP client are not passed on for that reason.
 */
public final class Account {
    public static final String DEFAULT_SERVER = "https://ryurexflipper.bond";
    private static final String FILE = "account.json";
    private static final int NAME_LENGTH = 40;
    private static final Pattern COLOUR = Pattern.compile("#[0-9a-fA-F]{6}");
    /** Labels the server gives a key by itself, such as discord_1234: not names. */
    private static final Pattern RAW_LABEL = Pattern.compile("(?i)(user:.*|(user:)?discord[_:]\\d+)");
    private static final Duration LOGIN_TIME = Duration.ofSeconds(40), EXTRA_TIME = Duration.ofSeconds(8);

    /**
     * The name is empty when the server has none. The role colour is "#rrggbb" or empty. keySaved is false when the
     * key could not be encrypted, so that the login lasts for this run only.
     */
    public record State(boolean loggedIn, String name, String server, String role, String roleColour, String osrsName,
                        boolean discordVerified, boolean keySaved) {
        static State loggedOut(String server) {
            return new State(false, "", server, "", "", "", false, false);
        }

        /** What to call the user. */
        public String label() {
            return name.isEmpty() ? "your account" : name;
        }
    }

    /**
     * The chart colours of an account as read once, at the time asked (System.nanoTime). Null colours: the server does
     * not know them yet.
     */
    record ChartColours(String owner, long asked, Map<String, Integer> colours) {}

    /** What the server says about a key. Null means it could not be asked. */
    private record Profile(String loginName, JsonObject settings, String role, String roleColour, SiteTheme theme,
                           String accountId, ChartColours chartColours) {}

    /** The server refused the key itself. */
    private static final class Rejected extends IOException {
        Rejected() {
            super("The server did not accept this API key. Type !apikey in Discord for a fresh one.");
        }
    }

    /** Encryption for the key on disk. */
    interface Vault {
        byte[] protect(byte[] plain) throws IOException;
        byte[] unprotect(byte[] secret) throws IOException;
    }

    private final Path folder;
    private final Vault vault;
    private final HttpClient client = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10))
            .followRedirects(HttpClient.Redirect.NEVER).build();
    private char[] key;  // null when logged out; guarded by this, as is state
    private String secret;  // the same key as saved on disk, encrypted; null when it is not saved
    private volatile SiteTheme theme;
    private ChartColours chartColours;  // the last read that was not taken yet; guarded by this
    private volatile State state = State.loggedOut(DEFAULT_SERVER);
    private volatile String accountId = "";  // the server's name for the account, not a secret; "" when not known
    private volatile int session;  // counts logouts and other keys, so an answer for an earlier account can be dropped

    public Account(Path configFolder) {
        this(configFolder, new Dpapi());
    }

    Account(Path configFolder, Vault vault) {
        this.folder = configFolder;
        this.vault = vault;
        read();
        theme = state.loggedIn() ? SiteTheme.saved(configFolder) : null;
    }

    private void read() {
        try {
            Path file = folder.resolve(FILE);
            if (!Files.exists(file)) {
                return;
            }
            JsonObject o = Json.object(Json.parse(Files.readString(file)));
            String server = checkServer(Json.text(o, "server", ""));
            state = State.loggedOut(server);
            String saved = Json.text(o, "key", "");
            if (saved.isEmpty()) {
                return;
            }
            byte[] plain = vault.unprotect(Base64.getDecoder().decode(saved));
            try {
                var chars = StandardCharsets.UTF_8.decode(ByteBuffer.wrap(plain));
                char[] loaded = new char[chars.remaining()];
                chars.get(loaded);
                Arrays.fill(chars.array(), '\0');
                key = checkKey(loaded);
            } finally {
                Arrays.fill(plain, (byte) 0);
            }
            secret = saved;
            accountId = Json.text(o, "accountId", "");
            state = new State(true, clean(Json.text(o, "name", "")), server, clean(Json.text(o, "role", "")),
                    colour(Json.text(o, "roleColour", "")), clean(Json.text(o, "osrsName", "")),
                    Json.bool(o, "discordVerified", false), true);
        } catch (IOException | RuntimeException e) {
            Log.info("The saved login could not be read, so you are logged out: " + e.getClass().getSimpleName());
        }
    }

    public State state() {
        return state;
    }

    /** Changes with every logout and every login with another key or server. */
    public int session() {
        return session;
    }

    /** The server's name for the account; "" when it is not known. */
    public String accountId() {
        return accountId;
    }

    /** The theme on the website as last received; null when it is not known. */
    public SiteTheme theme() {
        return theme;
    }

    /** What could not be asked stays as it was. */
    private void keepTheme(SiteTheme received) {
        if (received != null && !received.equals(theme)) {
            theme = received;
            SiteTheme.save(folder, received);
        }
    }

    /** Checks the key at the server, then saves it. The array passed in is wiped. */
    public State login(String server, char[] key) throws IOException {
        char[] checked = null;
        try {
            String base = checkServer(server);
            checked = checkKey(key);
            Profile profile = ask(base, checked);
            synchronized (this) {
                keep(base, profile, checked);
                checked = null;  // now owned by this object
                return state;
            }
        } finally {
            Arrays.fill(key, '\0');
            if (checked != null) {
                Arrays.fill(checked, '\0');
            }
        }
    }

    /**
     * Asks the server again for the name and role that belong to the saved key. Without a connection everything stays as
     * it was. When the server refuses the key this fails, but the key stays saved: the refusal may be temporary.
     */
    public State refresh() throws IOException {
        char[] held, copy;
        String base;
        synchronized (this) {
            if (key == null) {
                return state;
            }
            held = key;
            copy = key.clone();
            base = state.server();
        }
        Profile profile;
        try {
            profile = ask(base, copy);
        } catch (Rejected e) {
            throw e;
        } catch (IOException e) {
            Log.info("The account name was not refreshed: the server could not be asked.");
            return state;
        } finally {
            Arrays.fill(copy, '\0');
        }
        synchronized (this) {
            if (key == held) {  // otherwise the user logged in or out in the meantime
                State now = describe(base, profile, state, state.keySaved());
                String id = profile.accountId.isEmpty() ? accountId : profile.accountId;
                if (!now.equals(state) || !id.equals(accountId)) {
                    write(now, secret, id);
                    accountId = id;
                    state = now;
                }
                keepTheme(profile.theme);
                keepColours(base, profile.chartColours, id);
            }
            return state;
        }
    }

    /** Logs in with the key. The website keeps the name and role elsewhere; not getting those does not fail the login. */
    private Profile ask(String base, char[] apiKey) throws IOException {
        String keyText = new String(apiKey);
        JsonObject body = new JsonObject();
        body.addProperty("api_key", keyText);
        HttpResponse<String> response = post(base, "/api/v1/auth/key-login", body, apiKey);
        int status = response.statusCode();
        if (status == 401 || status == 403) {
            throw new Rejected();
        }
        if (status == 429) {
            throw new IOException("Too many attempts. Wait a few minutes and try again.");
        }
        JsonObject answer = status == 200 ? Json.object(Json.parse(response.body())) : null;
        if (!Json.bool(answer, "authenticated", false)) {
            throw new IOException("Unexpected answer from " + base + " (HTTP " + status + "). Check the address.");
        }
        String token = Json.text(answer, "session_token", "");
        String scope = Json.text(answer, "user_scope", "").strip();
        String id = scope.length() > 100 || scope.contains(keyText) || !token.isEmpty() && scope.contains(token) ? "" : scope;
        // The website answers with display_name, the engine with user.
        String name = clean(Json.text(answer, "display_name", ""));
        name = name.isEmpty() ? clean(Json.text(answer, "user", "")) : name;
        name = RAW_LABEL.matcher(name).matches() ? "" : name;
        String role = clean(Json.text(answer, "role", ""));
        role = role.isEmpty() ? "" : role.substring(0, 1).toUpperCase(Locale.ROOT) + role.substring(1);
        if (token.isEmpty()) {
            return withoutSecrets(new Profile(name, new JsonObject(), role, "", null, id, null), keyText, null);
        }
        JsonObject settings = null;
        String colour = "";
        SiteTheme siteTheme = null;
        ChartColours colours = null;
        try {
            long asked = System.nanoTime();
            JsonObject preferences = getJson(base, "/api/v1/sync/preferences", token);
            colours = new ChartColours("", asked, chartColours(preferences));
            settings = Json.object(Json.get(preferences, "account_settings"));
            siteTheme = SiteTheme.from(SiteTheme.settingsIn(preferences), LocalDate.now());
            if (Json.bool(settings, "showInMembers", false)) {
                JsonObject listed = member(getJson(base, "/api/v1/public/active-members", null),
                        Json.text(settings, "displayName", ""));
                if (listed != null) {
                    role = clean(Json.text(listed, "name", ""));
                    colour = colour(Json.text(listed, "colour", ""));
                }
            }
        } catch (IOException e) {
            Log.info("The name or role on the website could not be read.");
            role = role.isEmpty() ? null : role;
        } finally {
            try {
                send(base, "/api/v1/auth/logout", token, HttpRequest.BodyPublishers.noBody(), EXTRA_TIME);
            } catch (IOException e) {
                Log.info("The website session was not closed; it expires by itself.");
            }
        }
        return withoutSecrets(new Profile(name, settings, role, colour, siteTheme, id, colours), keyText, token);
    }

    /** A server that echoes the key or the session token must not get them shown or saved. */
    private static Profile withoutSecrets(Profile p, String keyText, String token) {
        String all = p.loginName + "\n" + p.settings + "\n" + p.role;
        boolean leaks = all.contains(keyText) || token != null && all.contains(token);
        return leaks ? new Profile("", new JsonObject(), "", "", p.theme, p.accountId, p.chartColours) : p;
    }

    /** The role of the only listed member with this name; null when nobody or more than one has it. */
    private static JsonObject member(JsonObject answer, String displayName) {
        JsonElement members = Json.get(answer, "members");
        JsonObject found = null;
        if (members == null || !members.isJsonArray() || displayName.isBlank()) {
            return null;
        }
        for (JsonElement e : members.getAsJsonArray()) {
            JsonObject member = Json.object(e);
            if (Json.text(member, "displayName", "").strip().equals(displayName.strip())) {
                if (found != null) {
                    return null;
                }
                found = member;
            }
        }
        return Json.object(Json.get(found, "role"));
    }

    /** The new state. What could not be asked stays as it was before. */
    private static State describe(String server, Profile p, State before, boolean keySaved) {
        boolean known = p.settings != null;
        String osrs = known ? clean(Json.text(p.settings, "osrsUsername", "")) : before.osrsName();
        String name = known ? clean(Json.text(p.settings, "displayName", "")) : before.name();
        name = !name.isEmpty() ? name : !osrs.isEmpty() ? osrs : p.loginName;
        return new State(true, name, server, p.role != null ? p.role : before.role(),
                p.role != null ? p.roleColour : before.roleColour(), osrs,
                known ? Json.bool(p.settings, "discordVerified", false) : before.discordVerified(), keySaved);
    }

    /** One short line of plain text: no control characters or invisible marks that change the direction of the text. */
    private static String clean(String text) {
        StringBuilder out = new StringBuilder();
        text.strip().codePoints().filter(c -> !Character.isISOControl(c) && Character.getType(c) != Character.FORMAT
                && Character.getType(c) != Character.LINE_SEPARATOR
                && Character.getType(c) != Character.PARAGRAPH_SEPARATOR).limit(NAME_LENGTH).forEach(out::appendCodePoint);
        return out.toString().strip();
    }

    private static String colour(String text) {
        return COLOUR.matcher(text).matches() ? text : "";
    }

    private void keep(String server, Profile profile, char[] accepted) throws IOException {
        byte[] plain = new String(accepted).getBytes(StandardCharsets.UTF_8);
        String encrypted = null;
        try {
            encrypted = Base64.getEncoder().encodeToString(vault.protect(plain));
        } catch (IOException e) {
            Log.info("The API key is not saved: encryption is not available.");
        } finally {
            Arrays.fill(plain, (byte) 0);
        }
        // The same key again keeps its name when the website could not be read this time.
        boolean same = key != null && Arrays.equals(key, accepted) && server.equals(state.server());
        State now = describe(server, profile, same ? state : State.loggedOut(server), encrypted != null);
        String id = profile.accountId.isEmpty() && same ? accountId : profile.accountId;
        write(now, encrypted, id);
        accountId = id;
        if (!same) {
            session++;
            theme = null;  // of the account before this one
            chartColours = null;
            SiteTheme.save(folder, null);
        }
        keepTheme(profile.theme);
        keepColours(server, profile.chartColours, id);
        wipe();
        key = accepted;
        secret = encrypted;
        state = now;
    }

    public synchronized void logout() throws IOException {
        session++;
        wipe();
        theme = null;
        chartColours = null;
        SiteTheme.save(folder, null);
        state = State.loggedOut(state.server());
        accountId = "";
        if (Files.exists(folder.resolve(FILE))) {
            write(state, null, "");
        }
    }

    private void wipe() {
        secret = null;
        if (key != null) {
            Arrays.fill(key, '\0');
            key = null;
        }
    }

    private void write(State now, String encrypted, String id) throws IOException {
        JsonObject o = new JsonObject();
        o.addProperty("server", now.server());
        if (encrypted != null) {
            o.addProperty("name", now.name());
            o.addProperty("role", now.role());
            o.addProperty("roleColour", now.roleColour());
            o.addProperty("osrsName", now.osrsName());
            o.addProperty("discordVerified", now.discordVerified());
            o.addProperty("accountId", id);
            o.addProperty("key", encrypted);
        }
        try {
            Files.createDirectories(folder);
            Path temp = folder.resolve(FILE + ".tmp");
            Files.writeString(temp, o.toString());
            Files.move(temp, folder.resolve(FILE), StandardCopyOption.REPLACE_EXISTING);
        } catch (IOException e) {
            throw new IOException("The login could not be saved in " + folder + ".", e);
        }
    }

    public String openInPlugin(int itemId, String name) throws IOException {
        String base;
        char[] current;
        synchronized (this) {
            if (key == null) {
                throw new IOException("No API key. Log in with the same key the plugin uses.");
            }
            base = state.server();
            current = key.clone();
        }
        try {
            String item = name == null ? "" : name;
            JsonObject body = new JsonObject();
            body.addProperty("item_id", itemId);
            body.addProperty("name", item.substring(0, Math.min(item.length(), 120)));
            int status = post(base, "/api/v1/plugin/open-item", body, current).statusCode();
            if (status == 200) {
                return "Sent " + (item.isEmpty() ? itemId : item) + " to RuneLite. It opens in the plugin's Item tab"
                        + " within about 5 seconds while the Grand Exchange is open, or up to 30 seconds when it is"
                        + " closed.";
            }
            throw new IOException(switch (status) {
                case 401, 403 -> base + " rejected the API key. Use the same key as the plugin.";
                case 404 -> base + " has no open-item route yet (an older engine). Point Settings at your local"
                        + " engine http://127.0.0.1:3420.";
                case 429 -> "Too many attempts. Wait a few minutes and try again.";
                default -> "Could not send to RuneLite (HTTP " + status + ").";
            });
        } finally {
            Arrays.fill(current, '\0');
        }
    }

    /** Blocking: the Grand Exchange slots the plugin sent last, of the character that sent something most recently. */
    public SlotAdvisor.Feed slots() throws IOException {
        String base;
        char[] current;
        synchronized (this) {
            if (key == null) {
                throw new IOException("Log in on the Settings tab to read the slots of the plugin.");
            }
            base = state.server();
            current = key.clone();
        }
        try {
            HttpResponse<String> response = send(base, "/api/v1/plugin/slots", new String(current), null, EXTRA_TIME);
            int status = response.statusCode();
            if (status != 200) {
                throw new IOException(switch (status) {
                    case 401, 403 -> "The server rejected the API key. Use the same key as the plugin.";
                    case 404 -> "This server does not keep plugin slots (an older engine).";
                    case 429 -> "Too many requests. The slots are read again later.";
                    default -> "The slots could not be read (HTTP " + status + ").";
                });
            }
            JsonObject answer = Json.object(Json.parse(response.body()));
            if (Json.object(Json.get(answer, "lastOffers")) == null) {
                throw new IOException("The server sent an unusable answer about the slots.");
            }
            return SlotAdvisor.feed(answer);
        } finally {
            Arrays.fill(current, '\0');
        }
    }

    /** Server and account id together; "" when the account is not known. */
    static String identity(String server, String id) {
        return id.isEmpty() ? "" : server + " " + id;
    }

    private void keepColours(String server, ChartColours read, String id) {
        if (read != null && !id.isEmpty()) {
            chartColours = new ChartColours(identity(server, id), read.asked(), read.colours());
        }
    }

    /** The colours read last, once: an older answer must not undo what changed since. */
    synchronized ChartColours takeChartColours() {
        ChartColours read = chartColours;
        chartColours = null;
        return read;
    }

    /** The picked colours in a preferences answer; null when the answer has no chart_colors. */
    private static Map<String, Integer> chartColours(JsonObject preferences) {
        JsonObject saved = Json.object(Json.get(preferences, "chart_colors"));
        if (saved == null) {
            return null;
        }
        Map<String, Integer> colours = new LinkedHashMap<>();
        for (String name : saved.keySet()) {
            Integer rgb = ChartStyle.rgb(Json.text(saved, name, ""));
            if (rgb != null) {
                colours.put(name, rgb);
            }
        }
        return colours;
    }

    /**
     * Blocking: sends picked chart colours, and nothing else, to the account named owner; a null value removes one.
     * Returns the colours the server has now, or null when it does not keep them.
     */
    Map<String, Integer> sendChartColours(String owner, Map<String, Integer> send) throws IOException {
        try (Link link = open()) {
            if (!identity(link.base, link.id).equals(owner)) {
                throw new IOException("The login changed.");
            }
            String keyText = new String(link.held);
            JsonObject login = new JsonObject();
            login.addProperty("api_key", keyText);
            HttpResponse<String> answer = post(link.base, "/api/v1/auth/key-login", login, link.held);
            JsonObject session = answer.statusCode() == 200 ? Json.object(Json.parse(answer.body())) : null;
            String token = Json.text(session, "session_token", "");
            if (token.isEmpty()) {
                throw new IOException("Could not sign in to save the chart colours (HTTP " + answer.statusCode() + ").");
            }
            try {
                if (!Json.text(session, "user_scope", "").strip().equals(link.id) || !link.current()) {
                    throw new IOException("The login changed.");
                }
                JsonObject colours = new JsonObject();
                send.forEach((name, rgb) -> colours.add(name,
                        rgb == null ? JsonNull.INSTANCE : new JsonPrimitive(ChartStyle.hex(rgb))));
                JsonObject body = new JsonObject();
                body.add("chart_colors", colours);
                HttpResponse<String> response = send(link.base, "/api/v1/sync/preferences", token, "PUT",
                        HttpRequest.BodyPublishers.ofString(body.toString()), LOGIN_TIME);
                if (response.statusCode() != 200) {
                    throw new IOException("The chart colours were not saved (HTTP " + response.statusCode() + ").");
                }
                return chartColours(Json.object(Json.parse(response.body())));
            } finally {
                try {
                    send(link.base, "/api/v1/auth/logout", token, HttpRequest.BodyPublishers.noBody(), EXTRA_TIME);
                } catch (IOException e) {
                    Log.info("The website session was not closed; it expires by itself.");
                }
            }
        }
    }

    /** Blocking: a GET with the API key, to the server of this account only. Redirects are not followed. */
    HttpResponse<String> getWithKey(String path) throws IOException {
        String base;
        char[] current;
        synchronized (this) {
            if (key == null) {
                throw new IOException("Not logged in.");
            }
            base = state.server();
            current = key.clone();
        }
        try {
            return send(base, path, new String(current), null, EXTRA_TIME);
        } finally {
            Arrays.fill(current, '\0');
        }
    }

    /** Requests of one login. It stops working when the login changes, so nothing goes to another account. */
    final class Link implements AutoCloseable {
        private final String base, id;
        private final char[] held;
        private final int opened;

        private Link(String base, char[] held, String id, int opened) {
            this.base = base;
            this.held = held;
            this.id = id;
            this.opened = opened;
        }

        String server() {
            return base;
        }

        String accountId() {
            return id;
        }

        boolean current() {
            return opened == session;
        }

        /** Blocking. */
        HttpResponse<String> get(String path) throws IOException {
            return ask(path, null, EXTRA_TIME);
        }

        /** Blocking. */
        HttpResponse<String> post(String path, JsonObject body) throws IOException {
            return ask(path, HttpRequest.BodyPublishers.ofString(body.toString()), LOGIN_TIME);
        }

        private HttpResponse<String> ask(String path, HttpRequest.BodyPublisher body, Duration time) throws IOException {
            if (!current()) {
                throw new IOException("The login changed.");
            }
            return send(base, path, new String(held), body, time);
        }

        @Override public void close() {
            Arrays.fill(held, '\0');
        }
    }

    synchronized Link open() throws IOException {
        if (key == null) {
            throw new IOException("Log in first.");
        }
        return new Link(state.server(), key.clone(), accountId, session);
    }

    private HttpResponse<String> post(String base, String path, JsonObject body, char[] apiKey) throws IOException {
        return send(base, path, new String(apiKey), HttpRequest.BodyPublishers.ofString(body.toString()), LOGIN_TIME);
    }

    private JsonObject getJson(String base, String path, String bearer) throws IOException {
        HttpResponse<String> response = send(base, path, bearer, null, EXTRA_TIME);
        JsonObject answer = response.statusCode() == 200 ? Json.object(Json.parse(response.body())) : null;
        if (answer == null) {
            throw new IOException("No usable answer (HTTP " + response.statusCode() + ").");
        }
        return answer;
    }

    /** A null body is a GET; a null bearer sends no login. */
    private HttpResponse<String> send(String base, String path, String bearer, HttpRequest.BodyPublisher body,
                                      Duration time) throws IOException {
        return send(base, path, bearer, "POST", body, time);
    }

    /** The method is that of the body. */
    private HttpResponse<String> send(String base, String path, String bearer, String method,
                                      HttpRequest.BodyPublisher body, Duration time) throws IOException {
        try {
            HttpRequest.Builder request = HttpRequest.newBuilder(URI.create(base + path)).timeout(time)
                    .header("User-Agent", PriceFeed.USER_AGENT);
            if (bearer != null) {
                request.header("Authorization", "Bearer " + bearer);
            }
            if (body != null) {
                request.header("Content-Type", "application/json").method(method, body);
            }
            HttpRequest ready = request.build();
            try {
                return client.send(ready, HttpResponse.BodyHandlers.ofString());
            } catch (HttpTimeoutException e) {
                throw e;
            } catch (IOException e) {  // often a connection that was closed while idle: a new one works
                Log.info("Trying " + path + " again after " + cause(e, bearer));
                return client.send(ready, HttpResponse.BodyHandlers.ofString());
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IOException("The request was interrupted.");
        } catch (HttpConnectTimeoutException e) {
            Log.info(path + " failed: " + cause(e, bearer));
            throw new IOException("Could not reach the server (" + base + "). Check your internet connection.");
        } catch (HttpTimeoutException e) {
            Log.info(path + " failed: no answer within " + time.toSeconds() + " s");
            throw new IOException("The server (" + base + ") did not answer in time. Try again in a moment.");
        } catch (IOException | IllegalArgumentException e) {
            Log.info(path + " failed: " + cause(e, bearer));
            throw new IOException("Could not reach the server (" + base + "). Check your internet connection.");
        }
    }

    /** What went wrong, for the log. The text of an IllegalArgumentException is left out: it can repeat a header. */
    private static String cause(Exception e, String bearer) {
        StringBuilder text = new StringBuilder();
        for (Throwable t = e; t != null && text.length() < 300; t = t.getCause()) {
            text.append(text.isEmpty() ? "" : " < ").append(t.getClass().getSimpleName());
            if (t instanceof IOException && t.getMessage() != null) {
                text.append(": ").append(t.getMessage());
            }
        }
        return bearer == null || bearer.isEmpty() ? text.toString() : text.toString().replace(bearer, "[key]");
    }

    /** The address without a closing slash. Only https, so the key is not sent in the open, except to this computer. */
    static String checkServer(String server) throws IOException {
        String text = server == null ? "" : server.strip().replaceAll("/+$", "");
        if (text.isEmpty()) {
            return DEFAULT_SERVER;
        }
        try {
            URI uri = new URI(text);
            String host = uri.getHost();
            boolean local = "127.0.0.1".equals(host) || "localhost".equalsIgnoreCase(host);
            boolean secure = "https".equalsIgnoreCase(uri.getScheme())
                    || local && "http".equalsIgnoreCase(uri.getScheme());
            if (host != null && secure && uri.getUserInfo() == null && uri.getQuery() == null
                    && uri.getFragment() == null) {
                return text;
            }
        } catch (URISyntaxException e) {
            // answered below; the text is not repeated, it could be a key pasted in the wrong field
        }
        throw new IOException("The server address must start with https:// (http:// only for 127.0.0.1 or localhost).");
    }

    /** A copy without surrounding spaces. Other characters than these would break the request header. */
    private static char[] checkKey(char[] key) throws IOException {
        int from = 0, to = key.length;
        while (from < to && Character.isWhitespace(key[from])) {
            from++;
        }
        while (to > from && Character.isWhitespace(key[to - 1])) {
            to--;
        }
        if (from == to) {
            throw new IOException("API key required.");
        }
        for (int i = from; i < to; i++) {
            if (key[i] <= ' ' || key[i] > '~') {
                throw new IOException("That does not look like an API key.");
            }
        }
        return Arrays.copyOfRange(key, from, to);
    }
}
