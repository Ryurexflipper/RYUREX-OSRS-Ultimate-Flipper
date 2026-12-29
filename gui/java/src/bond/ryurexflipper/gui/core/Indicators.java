package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.Point;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.List;
import java.util.TreeMap;

/**
 * The chart indicators, worked out as on the website (web/src/features/items/chart: overlays.ts, indicators.ts,
 * seriesPlan.ts and toSeriesData.ts). Every result has one value for each point given; NaN means no value there.
 * A price of 0 means nothing traded. Give the points oldest first, one per time: see clean.
 */
public final class Indicators {
    private Indicators() {}

    /** What can be shown. period: the usual one, 0 when there is none to choose. */
    public enum Kind {
        AVERAGE("Average line", 0, "The middle of the buy and the sell price at each moment"),
        LIVE("Live price line", 0, "A dashed line midway between the buy and the sell price of this moment"),
        VOLUME("Volume traded", 0, "Bars under the prices: how many items were sold and bought"),
        SUPERTREND("Adaptive supertrend", 0, "A line under the price while it rises and above it while it falls, wider when prices jump more"),
        TREND("Trend lines", 0, "The straight line that fits the buy prices best, and the one for the sell prices"),
        DONCHIAN("Donchian channels", 0, "The highest sell price and the lowest buy price of the last 20 points"),
        SMA("SMA", 20, "Simple moving average: the average price of the last points"),
        EMA("EMA", 20, "Exponential moving average: an average in which new prices count more"),
        BOLLINGER("Bollinger Bands", 20, "The average price with a band above and below that is wider when the price jumps more"),
        VWAP("VWAP", 48, "The average price of the last points, weighted by how many items were traded"),
        SUPPORT("Support and resistance", 6, "Prices where the market turned more than once. The number is how many points to look left and right"),
        RSI("RSI", 14, "Above 70 the price rose fast lately, under 30 it fell fast"),
        SPREAD("Spread %", 0, "How far the sell price is above the buy price, before tax"),
        NET_MARGIN("Net margin", 0, "What is left per item after tax when you buy at the buy price and sell at the sell price");

        public final String label, tip;
        public final int period;

        Kind(String label, int period, String tip) {
            this.label = label;
            this.period = period;
            this.tip = tip;
        }

        /** Drawn in a pane of its own below the prices. */
        public boolean pane() { return ordinal() >= RSI.ordinal(); }
    }

    public static final int LEAST_PERIOD = 2, MOST_PERIOD = 500, DONCHIAN_PERIOD = 20;

    public static int clampPeriod(long period) {
        return (int) Math.max(LEAST_PERIOD, Math.min(MOST_PERIOD, period));
    }

    public record Bands(double[] upper, double[] middle, double[] lower) {}

    public record Channel(double[] upper, double[] lower) {}

    /** start[i]: a new stretch of the line begins at i. */
    public record Supertrend(double[] up, double[] down, boolean[] start) {}

    public record Zone(double price, int touches, boolean resistance) {}

    /** Oldest first and one point per time, the last one given. */
    public static List<Point> clean(List<Point> points) {
        TreeMap<Long, Point> byTime = new TreeMap<>();
        for (Point p : points) {
            if (p.time() > 0) {
                byTime.put(p.time(), p);
            }
        }
        return new ArrayList<>(byTime.values());
    }

    private static double mid(Point p) {
        return p.low() > 0 && p.high() > 0 ? (p.low() + (double) p.high()) / 2 : 0;
    }

    private static double[] none(int n) {
        double[] out = new double[n];
        Arrays.fill(out, Double.NaN);
        return out;
    }

    /** The average line. */
    public static double[] average(List<Point> points) {
        double[] out = none(points.size());
        for (int i = 0; i < out.length; i++) {
            double m = mid(points.get(i));
            if (m > 0) {
                out[i] = m;
            }
        }
        return out;
    }

    /** A window may have gaps; it counts once 60% of it has a price. */
    private static int least(int period) {
        return Math.max(2, (int) Math.ceil(period * 0.6));
    }

    /** Mean and standard deviation times k of the priced averages in each window. */
    private static Bands rolling(List<Point> points, int period, double k) {
        int n = points.size(), need = least(period);
        double[] mids = new double[n], upper = none(n), middle = none(n), lower = none(n), values = new double[Math.max(1, period)];
        for (int i = 0; i < n; i++) {
            mids[i] = mid(points.get(i));
        }
        for (int i = 0; i < n; i++) {
            int count = 0;
            double sum = 0;
            for (int j = Math.max(0, i - period + 1); j <= i; j++) {
                if (mids[j] > 0) {
                    values[count++] = mids[j];
                    sum += mids[j];
                }
            }
            if (count < need || !(mids[i] > 0)) {
                continue;
            }
            double mean = sum / count, squares = 0;
            for (int j = 0; j < count; j++) {
                squares += (values[j] - mean) * (values[j] - mean);
            }
            double sd = Math.sqrt(squares / count);
            middle[i] = mean;
            upper[i] = mean + k * sd;
            lower[i] = Math.max(0.01, mean - k * sd);
        }
        return new Bands(upper, middle, lower);
    }

    public static double[] sma(List<Point> points, int period) {
        return rolling(points, period, 0).middle;
    }

    public static Bands bollinger(List<Point> points, int period) {
        return rolling(points, period, 2);
    }

    public static double[] ema(List<Point> points, int period) {
        double alpha = 2.0 / (period + 1), previous = Double.NaN;
        double[] out = none(points.size());
        for (int i = 0; i < out.length; i++) {
            double m = mid(points.get(i));
            if (m > 0) {
                previous = Double.isNaN(previous) ? m : alpha * m + (1 - alpha) * previous;
                out[i] = previous;
            }
        }
        return out;
    }

    /** Buy and sell volume at their own prices, over the last window points. */
    public static double[] vwap(List<Point> points, int window) {
        double[] out = none(points.size());
        for (int i = 0; i < out.length; i++) {
            double value = 0, volume = 0;
            for (int j = Math.max(0, i - window + 1); j <= i; j++) {
                Point p = points.get(j);
                if (p.low() > 0 && p.buyVolume() > 0) {
                    value += (double) p.low() * p.buyVolume();
                    volume += p.buyVolume();
                }
                if (p.high() > 0 && p.sellVolume() > 0) {
                    value += (double) p.high() * p.sellVolume();
                    volume += p.sellVolume();
                }
            }
            if (volume > 0) {
                out[i] = value / volume;
            }
        }
        return out;
    }

    public static Channel donchian(List<Point> points, int period) {
        double[] upper = none(points.size()), lower = none(points.size());
        for (int i = 0; i < upper.length; i++) {
            long high = 0, low = Long.MAX_VALUE;
            for (int j = Math.max(0, i - period + 1); j <= i; j++) {
                Point p = points.get(j);
                high = Math.max(high, p.high());
                if (p.low() > 0) {
                    low = Math.min(low, p.low());
                }
            }
            if (high > 0 && low < Long.MAX_VALUE) {
                upper[i] = high;
                lower[i] = low;
            }
        }
        return new Channel(upper, lower);
    }

    /**
     * ATR 10, factor 3; after 100 points the ATR is the nearest of three groups (k-means) of the last 100.
     * The website builds lists for the groups; adding up in the same order gives the same numbers, only faster.
     */
    public static Supertrend supertrend(List<Point> points) {
        int n = points.size();
        double[] up = none(n), down = none(n);
        boolean[] start = new boolean[n];
        if (n < 5) {
            return new Supertrend(up, down, start);
        }
        final int length = 10, training = 100, iterations = 24;
        final double factor = 3;
        double[] close = new double[n], atr = new double[n];
        double total = 0;
        for (int i = 0; i < n; i++) {
            Point p = points.get(i);
            close[i] = mid(p);
            double range = 0;
            if (p.high() > 0 && p.low() > 0) {
                double before = i > 0 ? close[i - 1] : close[i];
                range = Math.max(p.high() - p.low(), Math.max(Math.abs(p.high() - before), Math.abs(p.low() - before)));
            }
            if (i < length) {
                total += range;
                atr[i] = i == length - 1 ? total / length : 0;
            } else {
                atr[i] = (atr[i - 1] * (length - 1) + range) / length;
            }
        }
        double[] assigned = new double[n], window = new double[training], sorted = new double[training];
        for (int i = 0; i < n; i++) {
            assigned[i] = atr[i] > 0 ? atr[i] : 0;
            if (i < training - 1 || !(atr[i] > 0)) {
                continue;
            }
            int count = 0;
            for (int j = i - training + 1; j <= i; j++) {
                if (atr[j] > 0) {
                    window[count++] = atr[j];
                }
            }
            if (count >= Math.max(8, training * 6 / 10)) {
                assigned[i] = nearestGroup(window, sorted, count, atr[i], iterations);
            }
        }

        int run = 0, first = 0;  // 1: the running stretch is up, -1: down, 0: none
        double previousLower = Double.NaN, previousUpper = Double.NaN, previousLine = Double.NaN;
        for (int i = 0; i < n; i++) {
            Point p = points.get(i);
            double c = close[i], a = assigned[i];
            if (!(p.high() > 0) || !(p.low() > 0) || !(c > 0) || !(a > 0)) {
                lone(up, down, start, run, first, i);
                run = 0;
                continue;
            }
            double middle = (p.high() + (double) p.low()) / 2, upper = middle + factor * a, lower = middle - factor * a;
            double before = i > 0 && close[i - 1] > 0 ? close[i - 1] : c;
            if (!Double.isNaN(previousLower) && !(lower > previousLower || before < previousLower)) {
                lower = previousLower;
            }
            if (!Double.isNaN(previousUpper) && !(upper < previousUpper || before > previousUpper)) {
                upper = previousUpper;
            }
            double atrBefore = i > 0 ? assigned[i - 1] > 0 ? assigned[i - 1] : atr[i - 1] : 0;
            int direction;
            if (!(atrBefore > 0) || Double.isNaN(previousLine)) {
                direction = 1;
            } else if (previousLine == previousUpper) {
                direction = c > upper ? -1 : 1;
            } else {
                direction = c < lower ? 1 : -1;
            }
            double line = direction == -1 ? lower : upper;
            int side = c > line ? 1 : c < line ? -1 : 0;
            if (side != run) {
                lone(up, down, start, run, first, i);
                run = side;
                first = i;
                if (side != 0) {
                    start[i] = true;
                }
            }
            if (side != 0) {
                (side > 0 ? up : down)[i] = line;
            }
            previousLower = lower;
            previousUpper = upper;
            previousLine = line;
        }
        lone(up, down, start, run, first, n);
        return new Supertrend(up, down, start);
    }

    /** A stretch of one point is not drawn. */
    private static void lone(double[] up, double[] down, boolean[] start, int run, int first, int end) {
        if (run != 0 && end - first < 2) {
            (run > 0 ? up : down)[first] = Double.NaN;
            start[first] = false;
        }
    }

    /** Splits the values into three groups around their own means and returns the mean nearest to now. */
    private static double nearestGroup(double[] values, double[] sorted, int count, double now, int iterations) {
        System.arraycopy(values, 0, sorted, 0, count);
        Arrays.sort(sorted, 0, count);
        double low = sorted[(int) Math.floor((count - 1) * 0.25)], middle = sorted[(int) Math.floor((count - 1) * 0.5)],
                high = sorted[(int) Math.floor((count - 1) * 0.75)];
        for (int step = 0; step < iterations; step++) {
            double highSum = 0, middleSum = 0, lowSum = 0;
            int highs = 0, middles = 0, lows = 0;
            for (int i = 0; i < count; i++) {
                double v = values[i], toHigh = Math.abs(v - high), toMiddle = Math.abs(v - middle), toLow = Math.abs(v - low);
                if (toMiddle < toHigh && !(toLow < toMiddle)) {
                    middleSum += v;
                    middles++;
                } else if (toLow < Math.min(toHigh, toMiddle)) {
                    lowSum += v;
                    lows++;
                } else {
                    highSum += v;
                    highs++;
                }
            }
            double nextHigh = highs > 0 ? highSum / highs : high, nextMiddle = middles > 0 ? middleSum / middles : middle,
                    nextLow = lows > 0 ? lowSum / lows : low;
            boolean stable = Math.abs(nextHigh - high) < 1e-7 && Math.abs(nextMiddle - middle) < 1e-7 && Math.abs(nextLow - low) < 1e-7;
            high = nextHigh;
            middle = nextMiddle;
            low = nextLow;
            if (stable) {
                break;
            }
        }
        double[] means = {high, middle, low};
        Arrays.sort(means);
        double best = means[2];
        for (int i = 1; i >= 0; i--) {  // from high to low: the first of two equally near ones wins
            if (Math.abs(now - means[i]) < Math.abs(now - best)) {
                best = means[i];
            }
        }
        return best;
    }

    /** The straight line that fits the buy (sell false) or sell prices best, over everything. */
    public static double[] trend(List<Point> points, boolean sell) {
        int n = points.size(), count = 0;
        double xs = 0, ys = 0;
        double[] out = none(n);
        for (int i = 0; i < n; i++) {
            long v = sell ? points.get(i).high() : points.get(i).low();
            if (v > 0) {
                count++;
                xs += i;
                ys += v;
            }
        }
        if (count < 2) {
            return out;
        }
        double mx = xs / count, my = ys / count, num = 0, den = 0;
        for (int i = 0; i < n; i++) {
            long v = sell ? points.get(i).high() : points.get(i).low();
            if (v > 0) {
                num += (i - mx) * (v - my);
                den += (i - mx) * (i - mx);
            }
        }
        double slope = den == 0 ? 0 : num / den;
        for (int i = 0; i < n; i++) {
            double v = my + slope * (i - mx);
            if (v > 0) {
                out[i] = v;
            }
        }
        return out;
    }

    /** Wilder's RSI of the average price; points without one are skipped. */
    public static double[] rsi(List<Point> points, int period) {
        double[] out = none(points.size()), m = new double[points.size()];
        int[] at = new int[points.size()];
        int n = 0;
        for (int i = 0; i < points.size(); i++) {
            double v = mid(points.get(i));
            if (v > 0) {
                m[n] = v;
                at[n++] = i;
            }
        }
        if (n <= period) {
            return out;
        }
        double gain = 0, loss = 0;
        for (int i = 1; i <= period; i++) {
            double d = m[i] - m[i - 1];
            if (d >= 0) {
                gain += d;
            } else {
                loss -= d;
            }
        }
        gain /= period;
        loss /= period;
        out[at[period]] = strength(gain, loss);
        for (int i = period + 1; i < n; i++) {
            double d = m[i] - m[i - 1];
            gain = (gain * (period - 1) + Math.max(d, 0)) / period;
            loss = (loss * (period - 1) + Math.max(-d, 0)) / period;
            out[at[i]] = strength(gain, loss);
        }
        return out;
    }

    private static double strength(double gain, double loss) {
        return loss == 0 ? gain == 0 ? 50 : 100 : 100 - 100 / (1 + gain / loss);
    }

    public static double[] spread(List<Point> points) {
        double[] out = none(points.size());
        for (int i = 0; i < out.length; i++) {
            Point p = points.get(i);
            if (p.low() > 0 && p.high() > 0) {
                out[i] = (double) (p.high() - p.low()) / p.low() * 100;
            }
        }
        return out;
    }

    /**
     * Profit per item. Unlike the website, which always takes the 2% tax, an exempt item pays none and a bond pays its
     * conversion fee, once the name is known.
     */
    public static double[] netMargin(List<Point> points, String name) {
        double[] out = none(points.size());
        for (int i = 0; i < out.length; i++) {
            Point p = points.get(i);
            if (p.low() > 0 && p.high() > 0) {
                out[i] = p.high() - GeTax.resaleCost(p.high(), name) - p.low();
            }
        }
        return out;
    }

    /** Highest sell or lowest buy among k points on both sides. sign 1: highest, -1: lowest. */
    private static boolean turn(long[] values, int i, int k, int sign) {
        if (!(values[i] > 0)) {
            return false;
        }
        for (int j = Math.max(0, i - k); j <= Math.min(values.length - 1, i + k); j++) {
            if (j != i && values[j] > 0 && Long.compare(values[j], values[i]) == sign) {
                return false;
            }
        }
        return true;
    }

    /** At most four prices where the market turned, within half a percent of each other, cheapest first. */
    public static List<Zone> supportResistance(List<Point> points, int k) {
        int n = points.size();
        if (n < k * 2 + 1) {
            return List.of();
        }
        long[] highs = new long[n], lows = new long[n];
        for (int i = 0; i < n; i++) {
            highs[i] = points.get(i).high();
            lows[i] = points.get(i).low();
        }
        List<long[]> found = new ArrayList<>();  // price, index
        for (int i = k; i < n - k; i++) {
            if (turn(highs, i, k, 1)) {
                found.add(new long[] {highs[i], i});
            }
            if (turn(lows, i, k, -1)) {
                found.add(new long[] {lows[i], i});
            }
        }
        found.sort(Comparator.comparingLong(level -> level[0]));
        List<double[]> groups = new ArrayList<>();  // sum, count, last index
        for (long[] level : found) {
            double[] current = groups.isEmpty() ? null : groups.get(groups.size() - 1);
            if (current != null && level[0] <= current[0] / current[1] * (1 + 0.5 / 100)) {
                current[0] += level[0];
                current[1]++;
                current[2] = Math.max(current[2], level[1]);
            } else {
                groups.add(new double[] {level[0], 1, level[1]});
            }
        }
        double now = 0;
        for (int i = n - 1; i >= 0 && !(now > 0); i--) {
            now = mid(points.get(i));
        }
        double last = now;
        groups.sort(Comparator.comparingDouble((double[] g) -> g[1] * 2 + g[2] / n).reversed());
        return groups.stream().limit(4).map(g -> new Zone(g[0] / g[1], (int) g[1], g[0] / g[1] >= last))
                .sorted(Comparator.comparingDouble(Zone::price)).toList();
    }
}
