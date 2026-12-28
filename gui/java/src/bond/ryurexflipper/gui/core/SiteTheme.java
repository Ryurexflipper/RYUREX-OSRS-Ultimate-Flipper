package bond.ryurexflipper.gui.core;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.LocalDate;
import java.time.Month;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * A theme of the website: its name and its colours as 0xRRGGBB, complete and checked. The palettes and the rules are
 * those of Navbar.tsx and christmasTheme.ts. chosen is false when the account has no theme saved, so that this is only
 * what the website shows by default.
 */
public record SiteTheme(String mode, Map<String, Integer> colours, boolean chosen) {
    private static final String FILE = "site-theme.json";
    private static final String[] KEYS = {"bg", "panel", "panel2", "hoverBg", "chartBg", "chartGrid", "chartAxis", "input",
        "text", "accent", "border", "muted", "ok", "bad"};
    private static final Map<String, String> LABELS = new LinkedHashMap<>();
    private static final Map<String, Map<String, Integer>> DEFAULTS = new LinkedHashMap<>();
    private static final Pattern HEX = Pattern.compile("#([0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})");
    private static final Pattern RGB = Pattern.compile(
            "rgba?\\(\\s*(\\d{1,3})\\s*,\\s*(\\d{1,3})\\s*,\\s*(\\d{1,3})\\s*(?:,\\s*(\\d{1,3}%|\\d?\\.\\d{1,6}|[01])\\s*)?\\)");

    static {
        add("day", "Day", 0xf4f7ff, 0xffffff, 0xe7eefc, 0xe7eefc, 0xf5f8ff, 0xc5d2eb, 0x4f6488, 0xf5f8ff, 0x1a2438, 0x2f78ff,
                0xc8d4ef, 0x5e6f8f, 0x2aa06f, 0xd35163);
        int[] night = {0x0f1115, 0x171a21, 0x1d2230, 0x1d2230, 0x0f1523, 0x26324a, 0x9fb1d6, 0x111726, 0xe6ecff, 0x4da3ff,
            0x2a3244, 0x9aa7c2, 0x26c281, 0xf26d7d};
        add("night", "Night", night);
        add("dracula", "Dracula", 0x282a36, 0x323443, 0x3a3d52, 0x3a3d52, 0x1e1f2b, 0x44475a, 0xbd93f9, 0x21222c, 0xf8f8f2,
                0xff79c6, 0x44475a, 0x6272a4, 0x50fa7b, 0xff5555);
        add("solarized", "Solarized", 0x002b36, 0x073642, 0x0d4451, 0x0d4451, 0x001f27, 0x13505c, 0x93a1a1, 0x073642, 0xfdf6e3,
                0x268bd2, 0x13505c, 0x657b83, 0x859900, 0xdc322f);
        add("osrsGold", "OSRS Gold", 0x0e0a04, 0x1a1408, 0x241c0c, 0x241c0c, 0x0b0803, 0x3a2e10, 0xc8a84b, 0x1a1408, 0xf0d080,
                0xc8a84b, 0x3a2e10, 0x7a6530, 0x5a9e3a, 0xb03030);
        add("midnightBlue", "Midnight", 0x0d1b2a, 0x132234, 0x1b2e44, 0x1b2e44, 0x091420, 0x1e3550, 0x90caf9, 0x132234, 0xe8f4ff,
                0x00b4d8, 0x1e3550, 0x5b7fa6, 0x00e5a0, 0xef476f);
        add("fourTwenty", "420 Mode", 0x0a1f0a, 0x0f2a0f, 0x153515, 0x153515, 0x061406, 0x1a3d1a, 0x39ff14, 0x0f2a0f, 0xccffcc,
                0x39ff14, 0x1a3d1a, 0x3d7a3d, 0x7fff00, 0xff4500);
        add("christmas", "Christmas", 0x0a1a15, 0x12291f, 0x18352a, 0x1d4033, 0x0d211a, 0x234236, 0xa9c2b5, 0x0f241c, 0xf3f7f2,
                0xf2c14e, 0x2a4a3e, 0xa9c2b5, 0x5fe0a0, 0xff8f86);
        add("custom", "Custom", night);  // only of use with the colours from the account
    }

    private static void add(String mode, String label, int... colours) {
        Map<String, Integer> palette = new LinkedHashMap<>();
        for (int i = 0; i < KEYS.length; i++) {
            palette.put(KEYS[i], colours[i]);
        }
        LABELS.put(mode, label);
        DEFAULTS.put(mode, Collections.unmodifiableMap(palette));
    }

    /** The website's themes: name in the settings and name to show, in the website's order. */
    public static Map<String, String> labels() {
        return Collections.unmodifiableMap(LABELS);
    }

    public static boolean known(String mode) {
        return LABELS.containsKey(mode);
    }

    /** A theme with the website's own colours. */
    public static SiteTheme builtin(String mode) {
        return new SiteTheme(mode, DEFAULTS.get(mode), true);
    }

    /** What the website shows to someone without a saved theme: Christmas from 1 December to 6 January, else Night. */
    public static SiteTheme usual(LocalDate day) {
        boolean christmas = day.getMonth() == Month.DECEMBER || day.getMonth() == Month.JANUARY && day.getDayOfMonth() <= 6;
        String mode = christmas ? "christmas" : "night";
        return new SiteTheme(mode, DEFAULTS.get(mode), false);
    }

    public int colour(String key) {
        return colours.get(key);
    }

    /** The account's theme_settings. Without a known mode the usual theme; a colour that cannot be read is the default one. */
    static SiteTheme from(JsonObject settings, LocalDate day) {
        String mode = Json.text(settings, "mode", "");
        if (!known(mode)) {
            return usual(day);
        }
        JsonObject own = Json.object(Json.get(Json.object(Json.get(settings, "palettes")), mode));
        Map<String, Integer> defaults = DEFAULTS.get(mode);
        Map<String, Integer> palette = new LinkedHashMap<>(defaults);
        palette.put("bg", parse(Json.text(own, "bg", ""), defaults.get("bg"), 0x000000));
        for (String key : KEYS) {
            if (!key.equals("bg")) {
                palette.put(key, parse(Json.text(own, key, ""), defaults.get(key), palette.get("bg")));
            }
        }
        return new SiteTheme(mode, Collections.unmodifiableMap(palette), true);
    }

    /** #rgb, #rgba, #rrggbb, #rrggbbaa, rgb() or rgba(); see-through colours are laid over the ground. */
    static int parse(String css, int fallback, int ground) {
        String text = css == null ? "" : css.strip();
        Matcher hex = HEX.matcher(text), rgb = RGB.matcher(text.toLowerCase(java.util.Locale.ROOT));
        int r, g, b;
        double alpha = 1;
        if (hex.matches()) {
            String digits = hex.group(1);
            if (digits.length() <= 4) {
                digits = digits.replaceAll("(.)", "$1$1");
            }
            r = Integer.parseInt(digits.substring(0, 2), 16);
            g = Integer.parseInt(digits.substring(2, 4), 16);
            b = Integer.parseInt(digits.substring(4, 6), 16);
            alpha = digits.length() == 8 ? Integer.parseInt(digits.substring(6), 16) / 255.0 : 1;
        } else if (rgb.matches()) {
            r = Integer.parseInt(rgb.group(1));
            g = Integer.parseInt(rgb.group(2));
            b = Integer.parseInt(rgb.group(3));
            String a = rgb.group(4);
            if (a != null) {
                alpha = a.endsWith("%") ? Integer.parseInt(a.substring(0, a.length() - 1)) / 100.0 : Double.parseDouble(a);
            }
            if (r > 255 || g > 255 || b > 255 || alpha > 1) {
                return fallback;
            }
        } else {
            return fallback;
        }
        return over(r, ground >> 16 & 255, alpha) << 16 | over(g, ground >> 8 & 255, alpha) << 8 | over(b, ground & 255, alpha);
    }

    private static int over(int top, int ground, double alpha) {
        return (int) Math.round(top * alpha + ground * (1 - alpha));
    }

    // ---- the copy on this computer, so that the next start needs no network

    /** The theme that was last received, or null. */
    public static SiteTheme saved(Path folder) {
        try {
            Path file = folder.resolve(FILE);
            return Files.exists(file) ? from(Json.object(Json.parse(Files.readString(file))), LocalDate.now()) : null;
        } catch (IOException e) {
            Log.info("The saved website theme could not be read.");
            return null;
        }
    }

    /** Null removes the copy. */
    static void save(Path folder, SiteTheme theme) {
        try {
            Path file = folder.resolve(FILE);
            if (theme == null) {
                Files.deleteIfExists(file);
                return;
            }
            JsonObject o = new JsonObject();
            if (theme.chosen) {
                JsonObject palette = new JsonObject(), palettes = new JsonObject();
                theme.colours.forEach((key, rgb) -> palette.addProperty(key, String.format("#%06x", rgb)));
                palettes.add(theme.mode, palette);
                o.addProperty("mode", theme.mode);
                o.add("palettes", palettes);
            }
            Files.createDirectories(folder);
            Path temp = folder.resolve(FILE + ".tmp");
            Files.writeString(temp, o.toString());
            Files.move(temp, file, StandardCopyOption.REPLACE_EXISTING);
        } catch (IOException e) {
            Log.info("The website theme could not be saved.");
        }
    }

    static JsonObject settingsIn(JsonElement preferences) {
        JsonObject o = Json.object(preferences), theme = Json.object(Json.get(o, "theme_settings"));
        return theme == null ? new JsonObject() : theme;
    }
}
