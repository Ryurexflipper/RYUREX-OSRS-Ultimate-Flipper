package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.Filters;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

public final class Presets {
    public static final String CUSTOM = "Custom";
    // the data ages the Python app offers; a loaded preset is moved to the nearest one
    private static final int[] AGES = {1, 5, 10, 30, 60, 240, 360, 720, 1440, 10080, 43200, 129600, 259200, 525600};

    private Presets() {}

    public static Filters defaults() {
        return new Filters(100_000_000, 0.10, 30, true, null, null, null, null, null, null, null, null, null, null,
                null, null, null, null);
    }

    public static Map<String, Filters> builtin() {
        Map<String, Filters> presets = new LinkedHashMap<>();
        JsonObject all = Json.object(Json.parse(read()));
        if (all == null) {
            Log.info("No built-in presets found");
        } else {
            for (Map.Entry<String, JsonElement> e : all.entrySet()) {
                if (e.getValue().isJsonObject()) {
                    presets.put(e.getKey(), fromPython(e.getValue().getAsJsonObject()));
                }
            }
        }
        return Collections.unmodifiableMap(presets);
    }

    private static String read() {
        try (InputStream in = Presets.class.getResourceAsStream("/builtin-presets.json")) {
            if (in != null) {
                return new String(in.readAllBytes(), StandardCharsets.UTF_8);
            }
            Path file = AppFiles.root().resolve("resources/builtin-presets.json");
            return Files.readString(file);
        } catch (IOException e) {
            Log.error("Built-in presets could not be read", e);
            return "";
        }
    }

    /** A preset in the Python app's shape, read the way load_preset and get_filters read it. Tax stays on. */
    static Filters fromPython(JsonObject p) {
        JsonElement volume = p.has("min_daily_vol") ? p.get("min_daily_vol") : p.get("min_vol");
        long age = p.has("max_data_age_min") ? Json.toLong(p.get("max_data_age_min"), 30) : 10;
        double aggressiveness = p.has("aggr") ? Json.toDouble(p.get("aggr"), 0.10) : 0.15;
        return new Filters(Math.max(0, p.has("bank") ? Json.toLong(p.get("bank"), 100_000_000) : 100_000_000),
                FlipScanner.clampAggressiveness(aggressiveness), nearestAge(Math.max(1, age)), true,
                limit(p.get("min_buy_price")), limit(p.get("max_buy_price")),
                limit(p.get("min_sell_price")), limit(p.get("max_sell_price")),
                limit(p.get("min_profit_unit")), limit(p.get("max_profit_unit")),
                limit(p.get("min_est_profit")), limit(p.get("max_est_profit")),
                decimal(p.get("min_roi")), decimal(p.get("max_roi")),
                limit(volume), limit(p.get("max_daily_vol")), limit(p.get("min_qty")), limit(p.get("max_qty")));
    }

    private static int nearestAge(long minutes) {
        int best = AGES[0];
        for (int age : AGES) {
            if (Math.abs(age - minutes) < Math.abs(best - minutes)) {
                best = age;
            }
        }
        return best;
    }

    private static boolean empty(JsonElement e) {
        return e == null || e.isJsonNull() || (e.isJsonPrimitive() && e.getAsString().isEmpty());
    }

    private static Long limit(JsonElement e) {
        return empty(e) ? null : Json.toLong(e, 0);
    }

    private static Double decimal(JsonElement e) {
        return empty(e) ? null : Json.toDouble(e, 0);
    }
}
