package bond.ryurexflipper.gui.core;

import java.io.PrintWriter;
import java.io.StringWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;

/** logs/java-gui.log with one older copy. Logging never throws. */
public final class Log {
    static final long MAX_BYTES = 5 * 1024 * 1024;
    private static final DateTimeFormatter STAMP = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss");
    private static Path file;

    private Log() {}

    public static synchronized void init(Path folder) {
        try {
            Files.createDirectories(folder);
            file = folder.resolve("java-gui.log");
        } catch (Exception e) {
            file = null;
        }
    }

    public static void info(String m) {
        write("INFO ", m, null);
    }

    public static void error(String m, Throwable t) {
        write("ERROR", m, t);
    }

    private static synchronized void write(String level, String message, Throwable t) {
        try {
            if (file == null) {
                return;
            }
            StringWriter text = new StringWriter();
            text.write(LocalDateTime.now().format(STAMP) + " " + level + " " + message + System.lineSeparator());
            if (t != null) {
                t.printStackTrace(new PrintWriter(text, true));
            }
            if (Files.exists(file) && Files.size(file) >= MAX_BYTES) {
                Files.move(file, file.resolveSibling("java-gui.log.1"), StandardCopyOption.REPLACE_EXISTING);
            }
            Files.writeString(file, text.toString(), StandardCharsets.UTF_8, StandardOpenOption.CREATE,
                    StandardOpenOption.APPEND);
        } catch (Exception ignored) {
            // a full disk or a locked file must not stop the app
        }
    }
}
