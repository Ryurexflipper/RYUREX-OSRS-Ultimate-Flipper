package bond.ryurexflipper.gui.core;

import com.google.gson.GsonBuilder;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;

/**
 * The limits of the Scans tab, in scans.json. Drops and ROI are in percent, prices in gp; a snipeMaxPrice of 0 is no limit.
 * Alerts are off until the user ticks them. Anything missing or damaged is a default.
 */
public record ScanSettings(double dipDrop, double dipRoi, double dumpDrop, double dumpRoi, long dumpVolume, double dumpHours,
                           long snipeMinPrice, long snipeMaxPrice, double snipeVolume, double snipeHours,
                           boolean dipAlerts, boolean dumpAlerts, long alertMinimum) {
    public static final ScanSettings USUAL = new ScanSettings(2, 1, 3, 1, 20_000, 24, 200_000, 0, 50, 0, false, false, 300_000);

    private static final long PRICE_CAP = 2_147_483_647L;

    /** Also holds what the window sets to sane ranges. The least volume and age are those of the Python app. */
    public ScanSettings {
        dipDrop = clamp(dipDrop, 0, 100, 2);
        dipRoi = clamp(dipRoi, 0, 1000, 1);
        dumpDrop = clamp(dumpDrop, 0, 100, 3);
        dumpRoi = clamp(dumpRoi, 0, 1000, 1);
        dumpVolume = clamp(dumpVolume, 1000, 1_000_000_000);
        dumpHours = clamp(dumpHours, 1, 720, 24);
        snipeMinPrice = clamp(snipeMinPrice, 0, PRICE_CAP);
        snipeMaxPrice = clamp(snipeMaxPrice, 0, PRICE_CAP);
        snipeVolume = clamp(snipeVolume, 0, 1_000_000, 50);
        snipeHours = clamp(snipeHours, 0, 720, 0);
        alertMinimum = clamp(alertMinimum, 0, 1_000_000_000_000L);
    }

    private static long clamp(long value, long least, long most) {
        return Math.max(least, Math.min(value, most));
    }

    private static double clamp(double value, double least, double most, double usual) {
        return Double.isNaN(value) ? usual : Math.max(least, Math.min(value, most));
    }

    private static Path file(Path folder) { return folder.resolve("scans.json"); }

    public static ScanSettings load(Path folder) {
        JsonObject saved = null;
        try {
            if (Files.exists(file(folder))) {
                saved = Json.object(Json.parse(Files.readString(file(folder), StandardCharsets.UTF_8)));
            }
        } catch (IOException e) {
            Log.error("The scan settings could not be read", e);
        }
        ScanSettings u = USUAL;
        return new ScanSettings(number(saved, "dipDrop", u.dipDrop), number(saved, "dipRoi", u.dipRoi),
                number(saved, "dumpDrop", u.dumpDrop), number(saved, "dumpRoi", u.dumpRoi),
                whole(saved, "dumpVolume", u.dumpVolume), number(saved, "dumpHours", u.dumpHours),
                whole(saved, "snipeMinPrice", u.snipeMinPrice), whole(saved, "snipeMaxPrice", u.snipeMaxPrice),
                number(saved, "snipeVolume", u.snipeVolume), number(saved, "snipeHours", u.snipeHours),
                Json.bool(saved, "dipAlerts", u.dipAlerts), Json.bool(saved, "dumpAlerts", u.dumpAlerts),
                whole(saved, "alertMinimum", u.alertMinimum));
    }

    private static double number(JsonObject saved, String key, double usual) {
        return Json.toDouble(Json.get(saved, key), usual);
    }

    private static long whole(JsonObject saved, String key, long usual) {
        return Json.toLong(Json.get(saved, key), usual);
    }

    /** Blocking. Written beside the old file first, so a crash cannot leave half a file. */
    public static synchronized void save(Path folder, ScanSettings settings) throws IOException {
        Files.createDirectories(folder);
        Path fresh = file(folder).resolveSibling("scans.json.new");
        Files.writeString(fresh, new GsonBuilder().setPrettyPrinting().create().toJson(settings), StandardCharsets.UTF_8);
        Files.move(fresh, file(folder), StandardCopyOption.REPLACE_EXISTING);
    }
}
