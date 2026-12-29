package bond.ryurexflipper.gui.core;

import java.util.Arrays;
import java.util.List;
import java.util.Map;

/** The data the window and the price logic share. Money is in gp, ROI in percent, times are Unix seconds. */
public final class Model {
    private Model() {}

    public enum World { MAIN, HC }

    public enum Trend { UP, DOWN, SIDEWAYS, NONE }

    /** Limits of a scan. A null limit is not applied. bank 0 means not filled in: nothing is hidden for its price. */
    public record Filters(long bank, double aggressiveness, int maxAgeMinutes, boolean useTax,
                          Long minBuy, Long maxBuy, Long minSell, Long maxSell, Long minProfitUnit, Long maxProfitUnit,
                          Long minEstProfit, Long maxEstProfit, Double minRoi, Double maxRoi,
                          Long minDailyVolume, Long maxDailyVolume, Long minQty, Long maxQty) {}

    /** One row of the Flipping table. */
    public record Flip(int id, String name, long buy, long sell, long afterTax, long profitUnit, long limit, long qty,
                       long estProfit, double roi, long volumeBuy, long volumeSell, int qualityScore, String grade,
                       String sellTime, Trend trend, long highTime, long lowTime, double score) {
        public long profitAtLimit() { return profitUnit * limit; }
        public long gpForLimit() { return buy * limit; }
        public long lastTrade() { return Math.max(highTime, lowTime); }
    }

    /** One favorite with its raw market prices. Profit is after tax. */
    public record Favorite(int id, String name, long buy, long sell, long profit, double roi, long volume, long lastTrade,
                           Trend trend) {}

    /**
     * A price or volume alert. A null price is not watched. spike: reached when the volume of the latest full hour is this many
     * times the usual; null: the volume is not watched.
     */
    public record Alert(int id, String name, Long buyBelow, Long sellAbove, boolean once, int hits, boolean notified, Double spike) {
        public static final double USUAL_SPIKE = 5, LEAST_SPIKE = 1.5, MOST_SPIKE = 1000;

        /** An alert on the price only. */
        public Alert(int id, String name, Long buyBelow, Long sellAbove, boolean once, int hits, boolean notified) {
            this(id, name, buyBelow, sellAbove, once, hits, notified, null);
        }

        /** What it watches. Two alerts with the same key are the same alert. */
        public List<Object> key() { return Arrays.asList(id, buyBelow, sellAbove, spike); }

        public Alert withHits(int count, boolean told) {
            return new Alert(id, name, buyBelow, sellAbove, once, count, told, spike);
        }

        public boolean volumeOnly() { return spike != null && buyBelow == null && sellAbove == null; }
    }

    public record Item(int id, String name) {}

    /**
     * One step of an item's history. A price is 0 when nothing traded on that side. The volumes are named as in the
     * tables: sellVolume traded at the high price, buyVolume at the low one.
     */
    public record Point(long time, long high, long low, long sellVolume, long buyVolume) {
        public long volume() { return sellVolume + buyVolume; }
    }

    public record ScanResult(List<Flip> flips, boolean relaxed, int damagedRows) {}

    public record AlertCheck(List<Alert> alerts, List<String> messages) {}

    /** What an import from the Python app would bring in. */
    public record ImportPreview(int favorites, int blocked, int alerts, int presets) {}

    /** Choices for the theme besides the names in SiteTheme.labels(). NONE: never chosen. */
    public static final String THEME_NONE = "", THEME_SITE = "site", THEME_DARK = "dark", THEME_LIGHT = "light";

    /** Everything that is saved. Immutable: change it through Store.update. */
    public record Settings(World world, String theme, boolean allColumns, boolean autoRefresh, int refreshSeconds,
                           String activePreset, Filters filters, Map<String, Filters> customPresets,
                           List<Integer> favorites, List<Item> blocked, List<Alert> alerts,
                           int windowWidth, int windowHeight, int dividerLocation, int uiScale) {
        /** With the size of text and controls on automatic. */
        public Settings(World world, String theme, boolean allColumns, boolean autoRefresh, int refreshSeconds,
                        String activePreset, Filters filters, Map<String, Filters> customPresets, List<Integer> favorites,
                        List<Item> blocked, List<Alert> alerts, int windowWidth, int windowHeight, int dividerLocation) {
            this(world, theme, allColumns, autoRefresh, refreshSeconds, activePreset, filters, customPresets, favorites,
                    blocked, alerts, windowWidth, windowHeight, dividerLocation, 0);
        }
    }

    /** The fixed choices for the size of text and controls, in percent. 0 in the settings: follows the window. */
    public static final List<Integer> UI_SCALES = List.of(85, 90, 100, 110, 125, 150);
}
