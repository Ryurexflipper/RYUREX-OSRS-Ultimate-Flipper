package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.Settings;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDate;
import java.util.Comparator;

public final class SiteThemeTests {
    private static final LocalDate SUMMER = LocalDate.of(2026, 7, 1);
    private static int failures;

    public static void main(String[] args) throws Exception {
        colours();
        themes();
        Path folder = Files.createTempDirectory("theme-test");
        Log.init(folder.resolve("logs"));
        try {
            files(folder.resolve("a"));
            oldSettings(folder);
        } finally {
            try (var all = Files.walk(folder)) {
                all.sorted(Comparator.reverseOrder()).forEach(p -> p.toFile().delete());
            }
        }
        System.out.println(failures == 0 ? "SiteThemeTests passed" : failures + " SiteThemeTests failed");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void check(boolean ok, String what) {
        if (!ok) {
            failures++;
            System.out.println("FAIL " + what);
        }
    }

    private static void colours() {
        Object[][] good = {{"#abc", 0xaabbcc}, {"#A1B2C3", 0xa1b2c3}, {" #a1b2c3 ", 0xa1b2c3}, {"#ffffff80", 0x808080},
            {"#fff8", 0x888888}, {"rgb(1, 2, 3)", 0x010203}, {"rgba(255,255,255,0.5)", 0x808080}, {"RGBA(255,0,0,.5)", 0x800000},
            {"rgba(255,0,0,50%)", 0x800000}, {"rgba(9,9,9,0)", 0}};
        for (Object[] c : good) {
            int got = SiteTheme.parse((String) c[0], -1, 0);
            check(got == (Integer) c[1], c[0] + " gave " + Integer.toHexString(got));
        }
        for (String bad : new String[] {null, "", "red", "#12", "#12345", "#gggggg", "rgb(256,0,0)", "rgba(1,2,3,2)", "rgba(1,2,3,150%)",
                "rgb(1,2)", "#fff;}", "var(--bg)", "url(x)", "0.75rem"}) {
            check(SiteTheme.parse(bad, -1, 0) == -1, "accepted " + bad);
        }
    }

    private static SiteTheme read(String json) {
        return SiteTheme.from(SiteTheme.settingsIn(Json.parse(json)), SUMMER);
    }

    private static void themes() {
        SiteTheme own = read("{\"theme_settings\":{\"mode\":\"custom\",\"palettes\":{\"custom\":{\"bg\":\"#102030\",\"text\":\"nonsense\","
                + "\"accent\":7,\"navBg\":\"#fff\"},\"night\":{\"panel\":\"#ffffff\"}}}}");
        check(own.chosen() && own.mode().equals("custom") && own.colour("bg") == 0x102030, "own colour");
        check(own.colour("text") == 0xe6ecff && own.colour("accent") == 0x4da3ff && own.colour("panel") == 0x171a21, "defaults for the rest");
        check(read("{\"theme_settings\":{\"mode\":\"dracula\",\"palettes\":[]}}").equals(SiteTheme.builtin("dracula")), "no palettes");
        for (String odd : new String[] {"{}", "[]", "nonsense", "{\"theme_settings\":null}", "{\"theme_settings\":{\"mode\":\"neon\"}}",
                "{\"theme_settings\":{\"mode\":{}}}"}) {
            SiteTheme t = read(odd);
            check(!t.chosen() && t.mode().equals("night"), "no known theme: " + odd);
        }
        String[] days = {"2026-11-30 night", "2026-12-01 christmas", "2026-12-31 christmas", "2027-01-06 christmas", "2027-01-07 night"};
        for (String day : days) {
            check(SiteTheme.usual(LocalDate.parse(day.substring(0, 10))).mode().equals(day.substring(11)), "season " + day);
        }
        SiteTheme.labels().keySet().forEach(m -> check(SiteTheme.builtin(m).colours().size() == 14, "complete " + m));
    }

    private static void files(Path folder) throws IOException {
        check(SiteTheme.saved(folder) == null, "nothing saved");
        JsonObject o = new JsonObject();
        o.addProperty("mode", "day");
        SiteTheme day = SiteTheme.from(o, SUMMER);
        SiteTheme.save(folder, day);
        check(day.equals(SiteTheme.saved(folder)), "read back");
        SiteTheme.save(folder, SiteTheme.usual(SUMMER));
        check(!SiteTheme.saved(folder).chosen(), "no choice is read back as no choice");
        Files.writeString(folder.resolve("site-theme.json"), "{ damaged");
        check(!SiteTheme.saved(folder).chosen(), "damaged file");
        SiteTheme.save(folder, null);
        check(SiteTheme.saved(folder) == null, "removed");
    }

    private static void oldSettings(Path folder) throws IOException {
        String[][] cases = {{"{\"dark\":true,\"refreshSeconds\":90}", ""}, {"{\"dark\":false,\"refreshSeconds\":90}", "light"},
            {"{\"refreshSeconds\":90}", ""}, {"{\"theme\":\"osrsGold\",\"dark\":false,\"refreshSeconds\":90}", "osrsGold"},
            {"{\"theme\":\"dark\",\"refreshSeconds\":90}", "dark"}, {"{\"theme\":\"neon\",\"refreshSeconds\":90}", ""}};
        for (String[] c : cases) {
            Files.writeString(folder.resolve("settings.json"), c[0]);
            Settings s = new Store(folder).get();
            check(s.theme().equals(c[1]) && s.refreshSeconds() == 90, c[0] + " gave " + s.theme());
        }
    }
}
