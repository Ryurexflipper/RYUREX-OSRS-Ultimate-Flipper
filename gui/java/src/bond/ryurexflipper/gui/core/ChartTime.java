package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.Point;
import bond.ryurexflipper.gui.core.Model.World;
import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.List;
import java.util.Locale;

/** The chart times: first the size of one point, then how long a period. */
public enum ChartTime {
    M1("1m", "One point per minute, the last 24 hours. Volume is known per 5 minutes and spread evenly"),
    M15("15m", "One point per 15 minutes, the last 7 days. Volume older than 30 hours is known per hour and spread evenly"),
    M30("30m", "One point per 30 minutes, as far back as the server has (about 15 days). Volume older than 30 hours is known per hour and spread evenly"),
    H1("1h", "One point per hour, about 15 days (Hardcore: 7 days)", "1h", 0, 0),
    H4("4h", "One point per 4 hours, about 15 days (Hardcore: 7 days)", "1h", 4 * 3600, 0),
    WEEK("1 week", "The last 7 days, one point per hour", "1h", 0, 7),
    MONTH("1 month", "The last 30 days, one point per 6 hours", "6h", 0, 30),
    MONTHS_3("3 months", "The last 91 days, one point per 6 hours (Hardcore: at most 30 days)", "6h", 0, 91),
    MONTHS_6("6 months", "The last 182 days, one point per day (Hardcore: at most 30 days)", "24h", 0, 182),
    YEAR("1 year", "The last 365 days, one point per day (Hardcore: at most 30 days)", "24h", 0, 365),
    ALL("All time", "Everything saved on this computer, with the server's and the wiki's prices. Volume is per day");

    private static final long DAY = 24 * 3600;
    private static final DateTimeFormatter DATE = DateTimeFormatter.ofPattern("d MMM yyyy", Locale.ENGLISH);

    public final String label, tip;
    /** The wiki series it comes from; null when it comes from elsewhere. */
    public final String series;
    private final long resample;  // seconds, 0: the series as it is
    public final int days;  // 0: everything that arrives

    ChartTime(String label, String tip) {
        this(label, tip, null, 0, 0);
    }

    ChartTime(String label, String tip, String series, long resample, int days) {
        this.label = label;
        this.tip = tip;
        this.series = series;
        this.resample = resample;
        this.days = days;
    }

    /** The first of the times that are a period, not a point size. */
    public static final ChartTime FIRST_PERIOD = WEEK;

    /** What to draw from the wiki series of this time. now: in seconds. */
    public History.Saved shape(World world, List<Point> wiki, long now) {
        List<Point> points = resample > 0 ? History.resample(wiki, resample) : wiki;
        if (days > 0) {
            points = points.stream().filter(p -> p.time() >= now - days * DAY).toList();
        }
        String note = "";
        // the Hardcore feed stops at 30 days for the longer series
        if (world == World.HC && days > 30 && !points.isEmpty()) {
            note = "Hardcore prices only go back to "
                    + DATE.format(Instant.ofEpochSecond(points.get(0).time()).atZone(ZoneId.systemDefault())) + ".";
        }
        return new History.Saved(points, note);
    }
}
