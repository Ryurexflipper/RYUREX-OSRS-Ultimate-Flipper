package bond.ryurexflipper.gui.core;

import com.google.gson.GsonBuilder;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;

/** The two choices of the Analytics tab, in analytics.json. Anything missing or damaged is a default. */
public record AnalyticsSettings(int count, int hold) {
    public static final AnalyticsSettings USUAL = new AnalyticsSettings(50, HistoryCheck.DEFAULT_HOLD);

    private static Path file(Path folder) { return folder.resolve("analytics.json"); }

    public static AnalyticsSettings load(Path folder) {
        JsonObject saved = null;
        try {
            if (Files.exists(file(folder))) {
                saved = Json.object(Json.parse(Files.readString(file(folder), StandardCharsets.UTF_8)));
            }
        } catch (IOException e) {
            Log.error("The analytics settings could not be read", e);
        }
        long count = Json.toLong(Json.get(saved, "count"), USUAL.count);
        long hold = Json.toLong(Json.get(saved, "hold"), USUAL.hold);
        return new AnalyticsSettings(count == 25 || count == 100 ? (int) count : USUAL.count,
                hold == 12 || hold == 48 ? (int) hold : USUAL.hold);
    }

    /** Blocking. Written beside the old file first, so a crash cannot leave half a file. */
    public static synchronized void save(Path folder, AnalyticsSettings settings) throws IOException {
        Files.createDirectories(folder);
        Path fresh = file(folder).resolveSibling("analytics.json.new");
        Files.writeString(fresh, new GsonBuilder().setPrettyPrinting().create().toJson(settings), StandardCharsets.UTF_8);
        Files.move(fresh, file(folder), StandardCopyOption.REPLACE_EXISTING);
    }
}
