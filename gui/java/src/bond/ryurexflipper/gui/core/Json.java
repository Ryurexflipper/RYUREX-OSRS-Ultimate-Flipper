package bond.ryurexflipper.gui.core;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.util.regex.Pattern;

/** Forgiving reads of JSON values, with the same results as safe_int and safe_float in flipper_utils.py. */
final class Json {
    // Java's own number parsing also takes "1d" and hex, which Python does not
    private static final Pattern NUMBER = Pattern.compile("[+-]?(\\d+(\\.\\d*)?|\\.\\d+)([eE][+-]?\\d+)?");

    private Json() {}

    /** The value as parsed JSON, or null when the text is not JSON (an HTML error page, for example). */
    static JsonElement parse(String text) {
        try {
            return JsonParser.parseString(text);
        } catch (RuntimeException | StackOverflowError e) {
            return null;
        }
    }

    static JsonObject object(JsonElement e) {
        return e != null && e.isJsonObject() ? e.getAsJsonObject() : null;
    }

    static JsonElement get(JsonObject o, String key) {
        return o == null ? null : o.get(key);
    }

    /** Python truthiness: null, false, 0, "", [] and {} are false. */
    static boolean truthy(JsonElement e) {
        if (e == null || e.isJsonNull()) {
            return false;
        }
        if (e.isJsonObject()) {
            return !e.getAsJsonObject().isEmpty();
        }
        if (e.isJsonArray()) {
            return !e.getAsJsonArray().isEmpty();
        }
        var p = e.getAsJsonPrimitive();
        if (p.isBoolean()) {
            return p.getAsBoolean();
        }
        return p.isNumber() ? Double.parseDouble(p.getAsString()) != 0 : !p.getAsString().isEmpty();
    }

    static long toLong(JsonElement e, long fallback) {
        if (e == null || !e.isJsonPrimitive() || e.getAsJsonPrimitive().isBoolean()) {
            return fallback;
        }
        String s = e.getAsString().replace(",", "").strip().toLowerCase();
        double scale = s.endsWith("b") ? 1e9 : s.endsWith("m") ? 1e6 : s.endsWith("k") ? 1e3 : 1;
        if (scale != 1) {
            s = s.substring(0, s.length() - 1).strip();
        }
        if (!NUMBER.matcher(s).matches()) {
            return fallback;
        }
        double value = Double.parseDouble(s) * scale;
        return Double.isFinite(value) ? (long) value : fallback;
    }

    static double toDouble(JsonElement e, double fallback) {
        if (e == null || !e.isJsonPrimitive()) {
            return fallback;
        }
        var p = e.getAsJsonPrimitive();
        if (p.isBoolean()) {
            return p.getAsBoolean() ? 1 : 0;
        }
        String s = p.getAsString().strip();
        return NUMBER.matcher(s).matches() ? Double.parseDouble(s) : fallback;
    }

    static long num(JsonObject o, String key) {
        return toLong(get(o, key), 0);
    }

    static String text(JsonObject o, String key, String fallback) {
        JsonElement e = get(o, key);
        return e != null && e.isJsonPrimitive() ? e.getAsString() : fallback;
    }

    static boolean bool(JsonObject o, String key, boolean fallback) {
        JsonElement e = get(o, key);
        return e == null || e.isJsonNull() ? fallback : truthy(e);
    }
}
