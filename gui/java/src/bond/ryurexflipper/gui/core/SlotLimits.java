package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.SlotAdvisor.Limits;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;

/** The limits of the Slot Advisor tab, in slot-limits.json. Anything missing or damaged is a default. */
public final class SlotLimits {
    private SlotLimits() {}

    private static Path file(Path folder) { return folder.resolve("slot-limits.json"); }

    public static Limits load(Path folder) {
        JsonObject saved = null;
        try {
            if (Files.exists(file(folder))) {
                saved = Json.object(Json.parse(Files.readString(file(folder), StandardCharsets.UTF_8)));
            }
        } catch (IOException e) {
            Log.error("The Slot Advisor limits could not be read", e);
        }
        Limits usual = Limits.DEFAULT;
        return new Limits(number(saved, "adjust", 1, usual.adjust()), number(saved, "cancel", 1, usual.cancel()),
                number(saved, "staleSeconds", 240 * 3600, usual.staleSeconds()));
    }

    private static double number(JsonObject from, String key, double most, double usual) {
        double value = Json.toDouble(Json.get(from, key), usual);
        return value >= 0 && value <= most ? value : usual;
    }

    /** Blocking. Written beside the old file first, so a crash cannot leave half a file. */
    public static synchronized void save(Path folder, Limits limits) throws IOException {
        Files.createDirectories(folder);
        Path fresh = file(folder).resolveSibling("slot-limits.json.new");
        Files.writeString(fresh, new GsonBuilder().setPrettyPrinting().create().toJson(limits), StandardCharsets.UTF_8);
        Files.move(fresh, file(folder), StandardCopyOption.REPLACE_EXISTING);
    }
}
