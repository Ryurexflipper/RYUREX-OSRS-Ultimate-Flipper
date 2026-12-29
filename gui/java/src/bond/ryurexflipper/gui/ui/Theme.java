package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Model;
import bond.ryurexflipper.gui.core.SiteTheme;
import com.formdev.flatlaf.FlatDarkLaf;
import com.formdev.flatlaf.FlatLaf;
import com.formdev.flatlaf.FlatLightLaf;
import java.awt.Color;
import java.time.LocalDate;
import java.util.HashMap;
import java.util.Map;
import java.util.Objects;
import javax.swing.UIManager;

/**
 * The colours of the window: the app's own Dark and Light, or a theme of the website. The buy and sell colours are the
 * ones all the apps share. In website themes, text that would be hard to read is moved towards white or black.
 */
final class Theme {
    private static final double TEXT = 4.5, LINE = 3;

    /** The website theme on screen, or null for Dark and Light. */
    private static SiteTheme site;
    private static String shown = "";
    /** The backgrounds of the website theme that text can be on. */
    private static Color[] grounds = {};

    private Theme() {}

    private static Color pick(int light, int dark) {
        return new Color(FlatLaf.isLafDark() ? dark : light);
    }

    private static Color of(String key) {
        return new Color(site.colour(key));
    }

    private static Color text(String key, int light, int dark) {
        return site == null ? pick(light, dark) : readable(of(key), TEXT, grounds);
    }

    private static Color plain(String key, int light, int dark) {
        return site == null ? pick(light, dark) : of(key);
    }

    static Color surface() { return plain("bg", 0xffffff, 0x191919); }
    static Color ink() { return text("text", 0x191919, 0xefefef); }
    static Color muted() { return text("muted", 0x666666, 0x9c9c9c); }
    static Color good() { return text("ok", 0x006c10, 0x53c556); }
    static Color bad() { return text("bad", 0xb42324, 0xf08080); }
    static Color chart() { return plain("chartBg", 0xffffff, 0x191919); }
    static Color chartText() { return text("chartAxis", 0x666666, 0x9c9c9c); }
    static Color grid() { return plain("chartGrid", 0xe7e7e7, 0x303030); }
    static Color axis() { return site == null ? pick(0xc2c2c2, 0x474747) : mix(of("chartGrid"), of("chartAxis"), 0.35); }
    // Buy is green and sell red in every app. Light: darker shades, which stay readable on white.
    static Color buy() { return line(pick(0x0a7d2c, 0x50fa7b)); }
    static Color sell() { return line(pick(0xc62828, 0xff5555)); }

    /** A colour of the website for an indicator line, darkened or lightened where it would be hard to see. */
    static Color indicator(int rgb) {
        return readable(new Color(rgb), LINE, chart());
    }

    private static Color line(Color color) {
        return site == null ? color : readable(color, LINE, chart());
    }

    /** This colour as text in the current theme. */
    static Color legible(Color color) {
        return site == null ? readable(color, TEXT, surface(), mix(surface(), ink(), 0.05)) : readable(color, TEXT, grounds);
    }

    /** Text on a filled label of this colour. */
    static Color on(Color fill) {
        Color dark = new Color(0x191919);
        if (site == null) {
            return FlatLaf.isLafDark() ? dark : Color.WHITE;
        }
        return onChosen(fill);
    }

    /** Text on a colour the user picked: dark or white, whichever reads better. */
    static Color onChosen(Color fill) {
        Color dark = new Color(0x191919);
        dark = contrast(dark, fill) >= TEXT ? dark : Color.BLACK;
        return contrast(dark, fill) >= contrast(Color.WHITE, fill) ? dark : Color.WHITE;
    }

    static Color mix(Color from, Color to, double amount) {
        double a = Math.max(0, Math.min(1, amount));
        return new Color((int) (from.getRed() + (to.getRed() - from.getRed()) * a),
                (int) (from.getGreen() + (to.getGreen() - from.getGreen()) * a),
                (int) (from.getBlue() + (to.getBlue() - from.getBlue()) * a));
    }

    /** The colour itself when it has this contrast on every ground, else moved towards white or black just far enough. */
    static Color readable(Color color, double least, Color... on) {
        if (worst(color, on) >= least) {
            return color;
        }
        Color end = worst(Color.WHITE, on) >= worst(Color.BLACK, on) ? Color.WHITE : Color.BLACK;
        for (int i = 1; i < 20; i++) {
            Color next = mix(color, end, i / 20.0);
            if (worst(next, on) >= least) {
                return next;
            }
        }
        return end;
    }

    private static double worst(Color color, Color... on) {
        double worst = 21;
        for (Color ground : on) {
            worst = Math.min(worst, contrast(color, ground));
        }
        return worst;
    }

    static double contrast(Color a, Color b) {
        double x = luminance(a) + 0.05, y = luminance(b) + 0.05;
        return Math.max(x, y) / Math.min(x, y);
    }

    private static double luminance(Color c) {
        double[] parts = {c.getRed() / 255.0, c.getGreen() / 255.0, c.getBlue() / 255.0};
        for (int i = 0; i < 3; i++) {
            parts[i] = parts[i] <= 0.04045 ? parts[i] / 12.92 : Math.pow((parts[i] + 0.055) / 1.055, 2.4);
        }
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2];
    }

    /** The website theme for a choice in the settings, or null for the app's own Dark and Light. */
    static SiteTheme resolve(String choice, SiteTheme fromAccount, LocalDate day) {
        if (choice.equals(Model.THEME_SITE)) {
            return fromAccount == null || !fromAccount.chosen() ? SiteTheme.usual(day) : fromAccount;
        }
        if (choice.equals(Model.THEME_NONE)) {  // never chosen here: only a theme really chosen on the website counts
            return fromAccount != null && fromAccount.chosen() ? fromAccount : null;
        }
        return SiteTheme.known(choice) ? SiteTheme.builtin(choice) : null;
    }

    /** Returns false when this theme is on already. Otherwise open windows need FlatLaf.updateUI(). */
    static boolean apply(String choice, SiteTheme fromAccount) {
        SiteTheme wanted = resolve(choice, fromAccount, LocalDate.now());
        String name = wanted == null ? (choice.equals(Model.THEME_LIGHT) ? "light" : "dark") : "site " + wanted.colours();
        if (Objects.equals(name, shown)) {
            return false;
        }
        shown = name;
        site = wanted;
        if (wanted == null) {
            boolean dark = !choice.equals(Model.THEME_LIGHT);
            String wrong = dark ? "#f08080" : "#b42324";
            setup(dark, Map.of("@accentColor", dark ? "#338ced" : "#257de0", "@background", dark ? "#191919" : "#ffffff",
                    "Component.error.borderColor", wrong, "Component.error.focusedBorderColor", wrong));
        } else {
            grounds = new Color[] {of("bg"), of("panel"), of("panel2"), of("hoverBg"), of("input"), of("chartBg")};
            setup(contrast(of("bg"), Color.WHITE) > contrast(of("bg"), Color.BLACK), siteDefaults());
        }
        return true;
    }

    /** The website palette in the names FlatLaf uses. */
    private static Map<String, String> siteDefaults() {
        Color background = of("bg"), panel = of("panel"), button = of("panel2"), hover = of("hoverBg"), input = of("input");
        Color accent = readable(of("accent"), LINE, background, panel);
        Color selected = mix(panel, of("accent"), 0.32);
        if (hover.equals(button)) {
            hover = mix(button, ink(), 0.08);
        }
        Map<String, String> d = new HashMap<>();
        d.put("@accentColor", hex(accent));
        d.put("@background", hex(background));
        d.put("@foreground", hex(ink()));
        d.put("@disabledForeground", hex(muted()));
        d.put("@componentBackground", hex(input));
        d.put("@buttonBackground", hex(button));
        d.put("@menuBackground", hex(panel));
        d.put("@selectionBackground", hex(selected));
        d.put("@selectionForeground", hex(readable(ink(), TEXT, selected)));
        d.put("Button.default.foreground", hex(onChosen(accent)));
        d.put("Component.borderColor", hex(of("border")));
        d.put("Component.error.borderColor", hex(bad()));
        d.put("Component.error.focusedBorderColor", hex(bad()));
        d.put("Button.borderColor", hex(of("border")));
        d.put("Button.hoverBackground", hex(hover));
        d.put("Button.selectedBackground", hex(selected));
        d.put("Button.selectedForeground", hex(readable(ink(), TEXT, selected)));
        d.put("ToggleButton.selectedBackground", hex(selected));
        d.put("ToggleButton.selectedForeground", hex(readable(ink(), TEXT, selected)));
        d.put("ToggleButton.toolbar.selectedBackground", hex(selected));
        d.put("Separator.foreground", hex(of("border")));
        d.put("PopupMenu.borderColor", hex(of("border")));
        d.put("Table.background", hex(panel));
        d.put("TableHeader.background", hex(button));
        d.put("TableHeader.bottomSeparatorColor", hex(of("border")));
        d.put("TabbedPane.selectedBackground", hex(button));
        return d;
    }

    private static String hex(Color c) {
        return String.format("#%06x", c.getRGB() & 0xffffff);
    }

    private static void setup(boolean dark, Map<String, String> defaults) {
        FlatLaf.setGlobalExtraDefaults(defaults);
        if (dark) {
            FlatDarkLaf.setup();
        } else {
            FlatLightLaf.setup();
        }
        UIManager.put("Component.arc", 8);
        UIManager.put("Button.arc", 8);
        UIManager.put("ScrollBar.width", 12);
        UIManager.put("ScrollBar.thumbArc", 999);
    }
}
