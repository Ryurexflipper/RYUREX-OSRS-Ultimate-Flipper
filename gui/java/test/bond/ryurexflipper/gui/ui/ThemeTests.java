package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.SiteTheme;
import java.awt.Color;
import java.time.LocalDate;
import javax.swing.UIManager;

public final class ThemeTests {
    private static int failures;

    public static void main(String[] args) {
        System.setProperty("java.awt.headless", "true");
        check(Theme.contrast(Color.BLACK, Color.WHITE) > 20.9, "black on white");
        Color fine = new Color(0xe6ecff), dim = new Color(0x7a6530), ground = new Color(0x1a1408);
        check(Theme.readable(fine, 4.5, ground).equals(fine), "a readable colour stays");
        check(Theme.readable(dim, 4.5, ground) != dim && Theme.contrast(Theme.readable(dim, 4.5, ground), ground) >= 4.5, "a dim one changes");
        LocalDate summer = LocalDate.of(2026, 7, 1);
        SiteTheme dracula = SiteTheme.builtin("dracula"), none = SiteTheme.usual(summer);
        check(Theme.resolve("", null, summer) == null && Theme.resolve("", none, summer) == null, "never chosen: the app's own");
        check(Theme.resolve("", dracula, summer) == dracula && Theme.resolve("site", dracula, summer) == dracula, "follows the website");
        check(Theme.resolve("dark", dracula, summer) == null && Theme.resolve("light", dracula, summer) == null, "a choice wins");
        check(Theme.resolve("day", dracula, summer).mode().equals("day"), "a named theme");
        check(Theme.resolve("site", none, LocalDate.of(2026, 12, 27)).mode().equals("christmas"), "the season of today");

        for (String mode : SiteTheme.labels().keySet()) {
            Theme.apply(mode, null);
            check(com.formdev.flatlaf.FlatLaf.isLafDark() != mode.equals("day"), "dark or light: " + mode);
            for (Color ink : new Color[] {Theme.ink(), Theme.muted(), Theme.good(), Theme.bad(), Theme.chartText(), Grade.color("S"), Grade.color("D")}) {
                for (Color on : new Color[] {Theme.surface(), Theme.chart(), UIManager.getColor("Table.background"),
                        UIManager.getColor("Button.background"), UIManager.getColor("TextField.background")}) {
                    check(Theme.contrast(ink, on) >= 4.5, mode + ": " + ink + " on " + on);
                }
            }
            for (String part : new String[] {"Table.selection", "List.selection"}) {
                check(Theme.contrast(UIManager.getColor(part + "Foreground"), UIManager.getColor(part + "Background")) >= 4.5, mode + " " + part);
            }
            check(Theme.contrast(Theme.on(Theme.sell()), Theme.sell()) >= 4.5 && Theme.contrast(Theme.on(Theme.buy()), Theme.buy()) >= 4.5, "labels " + mode);
        }
        Theme.apply("dark", null);
        check(Theme.surface().equals(new Color(0x191919)) && Theme.muted().equals(new Color(0x9c9c9c))
                && Grade.color("S").equals(new Color(0xd7b900)), "Dark as before");
        check(UIManager.getColor("Panel.background").getRGB() == 0xff191919, "nothing of a website theme stays behind");
        check(!Theme.apply("dark", null) && Theme.apply("light", null), "only a real change counts");
        System.out.println(failures == 0 ? "ThemeTests passed" : failures + " ThemeTests failed");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void check(boolean ok, String what) {
        if (!ok) {
            failures++;
            System.out.println("FAIL " + what);
        }
    }
}
