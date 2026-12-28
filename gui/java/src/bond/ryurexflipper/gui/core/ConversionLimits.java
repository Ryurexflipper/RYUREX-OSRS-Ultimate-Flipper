package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Conversions.Kind;
import bond.ryurexflipper.gui.core.Conversions.Limits;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.EnumMap;
import java.util.Map;

/** The limits of the Conversions tab, per kind, in conversion-limits.json. Anything missing or damaged is a default. */
public final class ConversionLimits {
    private ConversionLimits() {}

    private static Path file(Path folder) { return folder.resolve("conversion-limits.json"); }

    public static Map<Kind, Limits> load(Path folder) {
        JsonObject saved = null;
        try {
            if (Files.exists(file(folder))) {
                saved = Json.object(Json.parse(Files.readString(file(folder), StandardCharsets.UTF_8)));
            }
        } catch (IOException e) {
            Log.error("The conversion limits could not be read", e);
        }
        Map<Kind, Limits> limits = new EnumMap<>(Kind.class);
        for (Kind kind : Kind.values()) {
            JsonObject one = Json.object(Json.get(saved, kind.name()));
            Limits usual = Conversions.defaults(kind);
            limits.put(kind, new Limits(Json.toLong(Json.get(one, "minProfit"), usual.minProfit()),
                    number(one, "minRoi", usual.minRoi()), number(one, "minPerHour", usual.minPerHour()),
                    number(one, "maxAgeHours", usual.maxAgeHours())));
        }
        return limits;
    }

    private static double number(JsonObject from, String key, double usual) {
        double value = Json.toDouble(Json.get(from, key), usual);
        return Double.isFinite(value) && value >= 0 ? value : usual;
    }

    /** Blocking. Written beside the old file first, so a crash cannot leave half a file. */
    public static synchronized void save(Path folder, Map<Kind, Limits> limits) throws IOException {
        Files.createDirectories(folder);
        Path fresh = file(folder).resolveSibling("conversion-limits.json.new");
        Files.writeString(fresh, new GsonBuilder().setPrettyPrinting().create().toJson(limits), StandardCharsets.UTF_8);
        Files.move(fresh, file(folder), StandardCopyOption.REPLACE_EXISTING);
    }
}
