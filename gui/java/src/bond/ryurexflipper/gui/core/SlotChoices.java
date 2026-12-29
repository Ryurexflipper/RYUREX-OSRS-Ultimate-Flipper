package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.SuggestedSlots.Risk;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonObject;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.List;

/**
 * What was picked on the Suggested slots tab, in suggested-slots.json. Anything missing or damaged is a default.
 * bank: 0 follows the bank of the Flipping tab.
 */
public record SlotChoices(long bank, int hours, boolean members, Risk risk) {
    /** The longest times to pick from; the last one means any. */
    public static final List<Integer> HOURS = List.of(4, 8, 12, 24, 48, 1_000_000);
    public static final SlotChoices USUAL = new SlotChoices(0, 12, true, Risk.NORMAL);

    private static Path file(Path folder) { return folder.resolve("suggested-slots.json"); }

    public static SlotChoices load(Path folder) {
        JsonObject saved = null;
        try {
            if (Files.exists(file(folder))) {
                saved = Json.object(Json.parse(Files.readString(file(folder), StandardCharsets.UTF_8)));
            }
        } catch (IOException e) {
            Log.error("The choices for the suggested slots could not be read", e);
        }
        long hours = Json.toLong(Json.get(saved, "hours"), USUAL.hours);
        Risk risk = USUAL.risk;
        for (Risk one : Risk.values()) {
            if (one.name().equals(Json.text(saved, "risk", ""))) {
                risk = one;
            }
        }
        return new SlotChoices(Math.max(0, Json.toLong(Json.get(saved, "bank"), 0)),
                hours > 0 && hours <= 1_000_000 && HOURS.contains((int) hours) ? (int) hours : USUAL.hours,
                Json.bool(saved, "members", true), risk);
    }

    /** Blocking. Written beside the old file first, so a crash cannot leave half a file. */
    public static synchronized void save(Path folder, SlotChoices choices) throws IOException {
        Files.createDirectories(folder);
        Path fresh = file(folder).resolveSibling("suggested-slots.json.new");
        Files.writeString(fresh, new GsonBuilder().setPrettyPrinting().create().toJson(choices), StandardCharsets.UTF_8);
        Files.move(fresh, file(folder), StandardCopyOption.REPLACE_EXISTING);
    }
}
