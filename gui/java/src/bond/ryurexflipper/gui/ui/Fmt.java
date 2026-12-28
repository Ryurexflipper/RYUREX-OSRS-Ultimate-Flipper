package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Model.Trend;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.Locale;

/** How numbers and times are written, and read back from what the owner types. */
final class Fmt {
    private Fmt() {}

    private static final DateTimeFormatter CLOCK = DateTimeFormatter.ofPattern("HH:mm:ss", Locale.ENGLISH);

    static String gp(long v) {
        return String.format(Locale.US, "%,d", v);
    }

    /** At most this many digits: 12,345 stays whole, 12,345,678 becomes 12.35M with four digits. */
    static String brief(long v, int digits) {
        long size = Math.abs(v);
        if (size < (digits > 3 ? 100_000 : 10_000)) {
            return gp(v);
        }
        BigDecimal n = new BigDecimal(v).round(new java.math.MathContext(digits, RoundingMode.HALF_UP));
        size = n.abs().longValue();
        int power = size >= 1_000_000_000_000L ? 12 : size >= 1_000_000_000 ? 9 : size >= 1_000_000 ? 6 : 3;
        String text = n.scaleByPowerOfTen(-power).stripTrailingZeros().toPlainString();
        return text + (power == 12 ? "T" : power == 9 ? "B" : power == 6 ? "M" : "K");
    }

    static String briefRoi(double v) {
        return Math.abs(v) >= 10_000 ? brief(Math.round(v), 3) + "%"
                : String.format(Locale.US, Math.abs(v) >= 100 ? "%.0f%%" : "%.1f%%", v);
    }

    /** A market price: 0 means there is none. */
    static String price(long v) {
        return v == 0 ? "-" : gp(v);
    }

    static String roi(double v) {
        return String.format(Locale.US, "%.2f%%", v);
    }

    static String clock(long seconds) {
        return CLOCK.format(Instant.ofEpochSecond(seconds).atZone(ZoneId.systemDefault()));
    }

    static String ago(long seconds) {
        if (seconds <= 0) {
            return "-";
        }
        long s = Math.max(0, System.currentTimeMillis() / 1000 - seconds);
        return s < 60 ? s + " s ago" : s < 3600 ? s / 60 + " min ago" : s < 86_400 ? s / 3600 + " h ago" : s / 86_400 + " d ago";
    }

    static String trend(Trend t) {
        return switch (t) {
            case UP -> "▲ Up";
            case DOWN -> "▼ Down";
            case SIDEWAYS -> "Steady";
            case NONE -> "-";
        };
    }

    /** The trend in one character, for narrow columns. */
    static String trendMark(Trend t) {
        return switch (t) {
            case UP -> "▲";
            case DOWN -> "▼";
            case SIDEWAYS -> "=";
            case NONE -> "-";
        };
    }

    /** For sorting: rising first. */
    static int rank(Trend t) {
        return switch (t) {
            case UP -> 3;
            case SIDEWAYS -> 2;
            case DOWN -> 1;
            case NONE -> 0;
        };
    }

    /** A number of times, without needless decimals. */
    static String times(double value) {
        return BigDecimal.valueOf(value).setScale(2, RoundingMode.HALF_UP).stripTrailingZeros().toPlainString();
    }

    /**
     * "1500", "1,500", "500k", "1.5m" or "2b". Blank gives null.
     *
     * @throws NumberFormatException when it is something else or below zero
     */
    static Long amount(String text) {
        String s = text.trim().replace(",", "").replace(" ", "").toLowerCase(Locale.ROOT);
        if (s.isEmpty()) {
            return null;
        }
        int zeros = s.endsWith("k") ? 3 : s.endsWith("m") ? 6 : s.endsWith("b") ? 9 : 0;
        BigDecimal value = new BigDecimal(zeros == 0 ? s : s.substring(0, s.length() - 1)).scaleByPowerOfTen(zeros);
        if (value.signum() < 0 || value.compareTo(BigDecimal.valueOf(1_000_000_000_000_000L)) > 0) {
            throw new NumberFormatException(text);
        }
        return value.setScale(0, RoundingMode.HALF_UP).longValue();
    }
}
