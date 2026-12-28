package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.World;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

public final class AppFiles {
    private AppFiles() {}

    /** The folder that holds config and logs. */
    public static Path root() {
        String home = System.getProperty("ryurex.home");
        if (home != null && !home.isBlank()) {
            return Path.of(home).toAbsolutePath().normalize();
        }
        Path program = program();
        Path working = Path.of("").toAbsolutePath();
        for (Path start : new Path[] {program, working}) {
            for (Path p = start; p != null; p = p.getParent()) {
                if (Files.isDirectory(p.resolve("resources")) && Files.isDirectory(p.resolve("src"))) {
                    return p;
                }
            }
        }
        return program != null ? program : working;
    }

    /** The folder of the exe (set by jpackage), or of the running jar or class folder. */
    private static Path program() {
        try {
            String exe = System.getProperty("jpackage.app-path");
            Path running = exe != null ? Path.of(exe)
                    : Path.of(AppFiles.class.getProtectionDomain().getCodeSource().getLocation().toURI());
            return running.toAbsolutePath().getParent();
        } catch (Exception e) {
            return null;
        }
    }

    public static Path config() {
        return root().resolve("config");
    }

    public static Path logs() {
        return root().resolve("logs");
    }

    /** The settings file of the Python app, next to this app's folder. It may not exist. */
    public static Path pythonConfig() {
        return root().resolve("../config/ryurex_flipper_config.json").normalize();
    }

    public static String itemUrl(String name, World world) {
        String base = "https://ryurexflipper.bond/item";
        String n = name == null ? "" : name.strip();
        if (n.isEmpty()) {
            return base;
        }
        String quoted = URLEncoder.encode(n, StandardCharsets.UTF_8)
                .replace("+", "%20").replace("*", "%2A").replace("%7E", "~").replace("%2F", "/");
        return base + "/" + quoted + (world == World.HC ? "?world=hc" : "");
    }
}
