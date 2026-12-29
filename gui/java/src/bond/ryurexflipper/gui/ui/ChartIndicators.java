package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.ChartStyle;
import bond.ryurexflipper.gui.core.ChartStyle.Part;
import bond.ryurexflipper.gui.core.Indicators;
import bond.ryurexflipper.gui.core.Indicators.Kind;
import bond.ryurexflipper.gui.core.Model.Point;
import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.FontMetrics;
import java.awt.Graphics2D;
import java.awt.geom.Ellipse2D;
import java.awt.geom.Line2D;
import java.awt.geom.Path2D;
import java.awt.geom.Rectangle2D;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.function.DoubleUnaryOperator;

/**
 * The indicators of one chart: worked out once for its points and settings, then drawn over the prices, in panes
 * below them and in the lines of text above the chart.
 */
final class ChartIndicators {
    /** The height of a line of text above the chart, and of one pane. */
    static int ROW, PANE;  // pixels at the factor of now, see sizes()
    private static int BETWEEN;
    private static final int TEXT_ROWS = 2;

    static {
        sizes();
        Scaling.onChange(ChartIndicators::sizes);
    }

    private static void sizes() {
        ROW = Scaling.px(15);
        PANE = Scaling.px(60);
        BETWEEN = Scaling.px(14);
    }
    private static final float[] DASHED = {5f, 4f}, DOTTED = {1.5f, 3.5f};

    /** A line over the prices. breaks: the line also stops at missing values, not only where data is missing. */
    private record Curve(Part part, double[] values, boolean[] breaks, float width, float[] dash) {}

    private record Pane(Kind kind, String title, double[] values) {}

    /** One part of the text above the chart. either: the parts are two sides of one line, only one has a value. */
    private record Segment(String label, String brief, Part[] parts, double[][] values, boolean either) {}

    /** variant: which of the average's figures follow it, see after. */
    private record Slot(Segment segment, int x, int row, int width, String label, boolean brief, int variant) {}

    /** How much the average changes, over the part on screen. NaN: nothing to say. */
    record Change(double usual, double usualPercent, double onScreen) {}

    private final ChartStyle style;
    private List<Point> raw = List.of(), shown = List.of();
    private int[] kept = new int[0];
    private boolean[] gap = new boolean[0];
    private String name = "", done;
    private final List<Curve> curves = new ArrayList<>();
    private final List<Pane> panes = new ArrayList<>();
    private final List<Segment> segments = new ArrayList<>();
    private List<Indicators.Zone> zones = List.of();
    private double[] average;
    private final List<Slot> slots = new ArrayList<>();
    private int rows, more, moreX;
    private Change change = new Change(Double.NaN, Double.NaN, Double.NaN);

    ChartIndicators(ChartStyle style) {
        this.style = style;
    }

    /** all: every loaded point, cleaned. onChart: those with a price, which the chart shows. */
    void data(List<Point> all, List<Point> onChart, boolean[] gaps) {
        raw = all;
        shown = onChart;
        gap = gaps;
        kept = new int[onChart.size()];
        for (int i = 0, at = 0; i < all.size() && at < kept.length; i++) {
            if (all.get(i).high() > 0 || all.get(i).low() > 0) {
                kept[at++] = i;
            }
        }
        done = null;
    }

    /** The item's name, for its tax. */
    void name(String item) {
        if (!name.equals(item)) {
            name = item;
            done = null;
        }
    }

    String name() { return name; }

    /** Works everything out again when the points or the settings changed. */
    void calculate() {
        StringBuilder wanted = new StringBuilder();
        for (Kind kind : Kind.values()) {
            if (style.shows(kind)) {
                wanted.append(kind).append(style.period(kind)).append(' ');
            }
        }
        if (wanted.toString().equals(done)) {
            return;
        }
        done = wanted.toString();
        curves.clear();
        panes.clear();
        segments.clear();
        zones = List.of();
        average = null;
        if (shown.size() < 2) {
            return;
        }
        if (style.shows(Kind.AVERAGE)) {
            average = pick(Indicators.average(raw));
            segments.add(new Segment("Average ", "Avg ", new Part[] {Part.AVERAGE}, new double[][] {average}, false));
        }
        if (style.shows(Kind.SMA)) {
            int n = style.period(Kind.SMA);
            overlay("SMA " + n + " ", "SMA ", Part.SMA, pick(Indicators.sma(raw, n)), 1.4f, null);
        }
        if (style.shows(Kind.EMA)) {
            int n = style.period(Kind.EMA);
            overlay("EMA " + n + " ", "EMA ", Part.EMA, pick(Indicators.ema(raw, n)), 1.4f, null);
        }
        if (style.shows(Kind.BOLLINGER)) {
            Indicators.Bands b = Indicators.bollinger(raw, style.period(Kind.BOLLINGER));
            double[] upper = pick(b.upper()), middle = pick(b.middle()), lower = pick(b.lower());
            curves.add(new Curve(Part.BOLLINGER, upper, null, 1f, DASHED));
            curves.add(new Curve(Part.BOLLINGER, middle, null, 1f, null));
            curves.add(new Curve(Part.BOLLINGER, lower, null, 1f, DASHED));
            segments.add(new Segment("Bollinger ", "BB ", new Part[] {Part.BOLLINGER}, new double[][] {upper, middle, lower}, false));
        }
        if (style.shows(Kind.VWAP)) {
            int n = style.period(Kind.VWAP);
            overlay("VWAP " + n + " ", "VWAP ", Part.VWAP, pick(Indicators.vwap(raw, n)), 1.4f, null);
        }
        if (style.shows(Kind.DONCHIAN)) {
            Indicators.Channel c = Indicators.donchian(raw, Indicators.DONCHIAN_PERIOD);
            overlay("Donchian high ", "DC high ", Part.DONCHIAN_HIGH, pick(c.upper()), 1f, DASHED);
            overlay("Donchian low ", "DC low ", Part.DONCHIAN_LOW, pick(c.lower()), 1f, DASHED);
        }
        if (style.shows(Kind.TREND)) {
            overlay("Sell trend ", "Sell tr. ", Part.TREND_SELL, pick(Indicators.trend(raw, true)), 1f, DOTTED);
            overlay("Buy trend ", "Buy tr. ", Part.TREND_BUY, pick(Indicators.trend(raw, false)), 1f, DOTTED);
        }
        if (style.shows(Kind.SUPERTREND)) {
            Indicators.Supertrend s = Indicators.supertrend(raw);
            double[] up = pick(s.up()), down = pick(s.down());
            boolean[] start = new boolean[kept.length];
            for (int i = 0; i < kept.length; i++) {
                start[i] = s.start()[kept[i]];
            }
            curves.add(new Curve(Part.SUPERTREND_UP, up, start, 1.4f, null));
            curves.add(new Curve(Part.SUPERTREND_DOWN, down, start, 1.4f, null));
            segments.add(new Segment("Supertrend ", "ST ", new Part[] {Part.SUPERTREND_UP, Part.SUPERTREND_DOWN},
                    new double[][] {up, down}, true));
        }
        if (style.shows(Kind.SUPPORT)) {
            zones = Indicators.supportResistance(raw, style.period(Kind.SUPPORT));
        }
        if (average != null) {  // on top of the other lines
            curves.add(new Curve(Part.AVERAGE, average, null, 1f, null));
        }
        if (style.shows(Kind.RSI)) {
            int n = style.period(Kind.RSI);
            panes.add(new Pane(Kind.RSI, "RSI " + n, pick(Indicators.rsi(raw, n))));
        }
        if (style.shows(Kind.SPREAD)) {
            panes.add(new Pane(Kind.SPREAD, "Spread %", pick(Indicators.spread(raw))));
        }
        if (style.shows(Kind.NET_MARGIN)) {
            panes.add(new Pane(Kind.NET_MARGIN, "Net margin", pick(Indicators.netMargin(raw, name.isEmpty() ? null : name))));
        }
    }

    private void overlay(String label, String brief, Part part, double[] values, float width, float[] dash) {
        curves.add(new Curve(part, values, null, width, dash));
        segments.add(new Segment(label, brief, new Part[] {part}, new double[][] {values}, false));
    }

    private double[] pick(double[] all) {
        double[] out = new double[kept.length];
        for (int i = 0; i < out.length; i++) {
            out[i] = all[kept[i]];
        }
        return out;
    }

    /** The values of an indicator at the chart's points, for tests. */
    double[] values(Part part) {
        return curves.stream().filter(c -> c.part == part).map(Curve::values).findFirst().orElseGet(() ->
                panes.stream().filter(p -> paneColour(p.kind) == part).map(Pane::values).findFirst().orElse(null));
    }

    // ---- the price scale ----

    /** The lowest and highest price of the scale: the price lines decide, overlays may add a quarter on each side. */
    double[] span(PriceChart.Visible on, double from, double to, double min, double max) {
        double lowest = min, highest = max;
        for (int i = on.first(); i <= on.last() && i < shown.size(); i++) {
            if (shown.get(i).time() < from || shown.get(i).time() > to) {
                continue;
            }
            for (Curve c : curves) {
                if (!Double.isNaN(c.values[i])) {
                    lowest = Math.min(lowest, c.values[i]);
                    highest = Math.max(highest, c.values[i]);
                }
            }
        }
        for (Indicators.Zone z : zones) {
            lowest = Math.min(lowest, z.price());
            highest = Math.max(highest, z.price());
        }
        double room = (max - min) * 0.25;
        return new double[] {Math.max(lowest, min - room), Math.min(highest, max + room)};
    }

    // ---- lines over the prices ----

    void paintLines(Graphics2D g, PriceChart chart, PriceChart.Visible on, DoubleUnaryOperator y) {
        for (Curve c : curves) {
            g.setColor(colour(style, c.part));
            path(g, chart, on, y, c.values, c.breaks, c.width, c.dash);
        }
    }

    /**
     * One line, broken where data is missing, reduced to the first, lowest, highest and last value of each pixel
     * column like the price lines. A stretch of one point is a dot.
     */
    private void path(Graphics2D g, PriceChart chart, PriceChart.Visible on, DoubleUnaryOperator y, double[] values,
                      boolean[] breaks, float width, float[] dash) {
        Path2D path = new Path2D.Double();
        double column = -1, lastX = 0, low = 0, high = 0, last = 0;
        int count = 0;
        for (int i = on.first(), stop = on.last() + 1; i <= stop; i++) {
            boolean end = i == stop || gap[i] || breaks != null && (breaks[i] || Double.isNaN(values[i]));
            double v = i == stop ? Double.NaN : values[i];
            double px = i == stop ? 0 : Math.floor(chart.x(shown.get(i).time()));
            if (column >= 0 && (end || !Double.isNaN(v) && px != column)) {
                path.lineTo(lastX, y.applyAsDouble(low));
                path.lineTo(lastX, y.applyAsDouble(high));
                path.lineTo(lastX, y.applyAsDouble(last));
                column = -1;
            }
            if (end) {
                if (count == 1) {
                    g.fill(new Ellipse2D.Double(lastX - 1.5, y.applyAsDouble(last) - 1.5, 3, 3));
                }
                count = 0;
            }
            if (Double.isNaN(v)) {
                continue;
            }
            if (px != column) {
                lastX = chart.x(shown.get(i).time());
                if (count == 0) {
                    path.moveTo(lastX, y.applyAsDouble(v));
                } else {
                    path.lineTo(lastX, y.applyAsDouble(v));
                }
                column = px;
                low = high = v;
            } else {
                low = Math.min(low, v);
                high = Math.max(high, v);
            }
            count++;
            last = v;
        }
        g.setStroke(dash == null ? new BasicStroke(width, BasicStroke.CAP_ROUND, BasicStroke.JOIN_ROUND)
                : new BasicStroke(width, BasicStroke.CAP_BUTT, BasicStroke.JOIN_ROUND, 10f, dash, 0f));
        g.draw(path);
        g.setStroke(new BasicStroke(1f));
    }

    /** Support and resistance: dashed lines, named S or R with the number of turns. */
    void paintZones(Graphics2D g, int left, int right, int top, int bottom, DoubleUnaryOperator y) {
        FontMetrics fm = g.getFontMetrics();
        double named = Double.MAX_VALUE;
        for (Indicators.Zone z : zones) {  // cheapest first, so from the bottom up
            double at = y.applyAsDouble(z.price());
            if (at < top || at > bottom) {
                continue;
            }
            Part part = z.resistance() ? Part.RESISTANCE : Part.SUPPORT;
            g.setColor(colour(style, part));
            g.setStroke(new BasicStroke(1f, BasicStroke.CAP_BUTT, BasicStroke.JOIN_MITER, 10f, DASHED, 0f));
            g.draw(new Line2D.Double(left, at, right, at));
            g.setStroke(new BasicStroke(1f));
            String text = (z.resistance() ? "R" : "S") + z.touches() + "  " + Fmt.gp(Math.round(z.price()));
            if (named - at >= fm.getHeight()) {
                Color ground = Theme.chart();  // on the chart's own colour, so the lines behind do not disturb
                g.setColor(new Color(ground.getRed(), ground.getGreen(), ground.getBlue(), 215));
                g.fill(new Rectangle2D.Double(left + Scaling.px(2), at - fm.getHeight() - 1, fm.stringWidth(text) + Scaling.px(4), fm.getHeight()));
                g.setColor(textColour(part));
                g.drawString(text, left + Scaling.px(4), (float) at - Scaling.px(3));
                named = at;
            }
        }
    }

    // ---- panes ----

    /** How many panes are wanted. */
    int panes() { return panes.size(); }

    private static Part paneColour(Kind kind) {
        return kind == Kind.RSI ? Part.RSI : kind == Kind.SPREAD ? Part.SPREAD : Part.NET_UP;
    }

    /** Lowest and highest of a pane over what is on screen. */
    private double[] range(Pane pane, PriceChart.Visible on, double from, double to) {
        if (pane.kind == Kind.RSI) {
            return new double[] {0, 100};
        }
        double low = Double.MAX_VALUE, high = -Double.MAX_VALUE;
        for (int i = on.first(); i <= on.last(); i++) {
            double v = pane.values[i];
            if (!Double.isNaN(v) && shown.get(i).time() >= from && shown.get(i).time() <= to) {
                low = Math.min(low, v);
                high = Math.max(high, v);
            }
        }
        if (low > high) {
            return new double[] {0, 1};
        }
        if (pane.kind == Kind.NET_MARGIN) {
            low = Math.min(0, low);
            high = Math.max(0, high);
        }
        return high > low ? new double[] {low, high} : new double[] {low - 1, high + 1};
    }

    private static String paneText(Kind kind, double v) {
        if (Double.isNaN(v)) {
            return "none";
        }
        if (kind == Kind.NET_MARGIN) {
            return (v > 0 ? "+" : "") + Fmt.gp(Math.round(v));
        }
        return String.format(Locale.US, kind == Kind.RSI ? "%.1f" : "%.2f%%", v);
    }

    private static String axisText(Kind kind, double v) {
        return kind == Kind.NET_MARGIN ? PriceChart.shortGp(Math.round(v), Math.abs(v) / 100) :
                String.format(Locale.US, kind == Kind.RSI ? "%.0f" : "%.1f%%", v);
    }

    /** The room the pane labels need on the right. */
    int axisWidth(FontMetrics fm, PriceChart.Visible on, double from, double to) {
        int width = 0;
        for (Pane pane : panes) {
            for (double v : range(pane, on, from, to)) {
                width = Math.max(width, fm.stringWidth(axisText(pane.kind, v)) + Scaling.px(16));
            }
        }
        return width;
    }

    /** The first count panes, one below the other from top. */
    void paintPanes(Graphics2D g, PriceChart chart, PriceChart.Visible on, double from, double to, int left, int right,
                    int top, int count) {
        FontMetrics fm = g.getFontMetrics();
        for (int p = 0; p < count; p++) {
            Pane pane = panes.get(p);
            int y = top + p * PANE, above = y + Scaling.px(16), below = y + PANE - Scaling.px(4);
            double[] range = range(pane, on, from, to);
            DoubleUnaryOperator at = v -> below - (v - range[0]) / (range[1] - range[0]) * (below - above);
            g.setColor(Theme.grid());
            g.draw(new Line2D.Double(left, y + 1, right, y + 1));
            List<Double> marks = pane.kind == Kind.RSI ? List.of(70.0, 30.0)
                    : range[0] < 0 && range[1] >= 0 ? List.of(range[1], range[0], 0.0) : List.of(range[1], range[0]);
            List<Double> named = new ArrayList<>();
            for (double v : marks) {
                double py = at.applyAsDouble(v);
                if (pane.kind == Kind.RSI || v == 0) {
                    g.setColor(Theme.grid());
                    g.draw(new Line2D.Double(left, py, right, py));
                }
                if (named.stream().allMatch(other -> Math.abs(other - py) >= Scaling.px(12))) {
                    g.setColor(Theme.chartText());
                    g.drawString(axisText(pane.kind, v), right + Scaling.px(8), (float) py + fm.getAscent() / 2f - 1);
                    named.add(py);
                }
            }
            Graphics2D inside = (Graphics2D) g.create();
            inside.clipRect(left - 2, above - 2, right - left + 4, below - above + 4);
            if (pane.kind == Kind.NET_MARGIN) {
                bars(inside, chart, on, pane.values, at, left, right);
            } else {
                inside.setColor(colour(style, paneColour(pane.kind)));
                path(inside, chart, on, at, pane.values, null, 1.4f, null);
            }
            inside.dispose();
        }
    }

    /** Green above zero and red below. Points that share a pixel column give one bar each way. */
    private void bars(Graphics2D g, PriceChart chart, PriceChart.Visible on, double[] values, DoubleUnaryOperator y,
                      int left, int right) {
        double width = Math.max(1, Math.min(Scaling.px(10), (double) (right - left) / Math.max(1, on.last() - on.first() + 1) - 1));
        double column = Double.NaN, x = 0, up = 0, down = 0, zero = y.applyAsDouble(0);
        for (int i = on.first(), stop = on.last() + 1; i <= stop; i++) {
            double px = i == stop ? Double.NaN : Math.floor(chart.x(shown.get(i).time()));
            if (i == stop || px != column) {
                if (up > 0) {
                    g.setColor(colour(style, Part.NET_UP));
                    g.fill(new Rectangle2D.Double(x, y.applyAsDouble(up), width, zero - y.applyAsDouble(up)));
                }
                if (down < 0) {
                    g.setColor(colour(style, Part.NET_DOWN));
                    g.fill(new Rectangle2D.Double(x, zero, width, y.applyAsDouble(down) - zero));
                }
                if (i == stop) {
                    break;
                }
                column = px;
                x = chart.x(shown.get(i).time()) - width / 2;
                up = down = 0;
            }
            if (!Double.isNaN(values[i])) {
                up = Math.max(up, values[i]);
                down = Math.min(down, values[i]);
            }
        }
    }

    /** The name and the value of each pane, at the point under the mouse or else the latest there is. */
    void paintPaneTitles(Graphics2D g, int left, int top, int count, int hover) {
        for (int p = 0; p < count; p++) {
            Pane pane = panes.get(p);
            String title = paneTitle(p, count, hover);
            g.setColor(Theme.chartText());
            g.drawString(title, left, top + p * PANE + Scaling.px(13));
            String value = paneText(pane.kind, pane.values[hover >= 0 ? hover : latest(pane.values)]);
            g.setColor(textColour(pane.kind == Kind.NET_MARGIN && value.startsWith("-") ? Part.NET_DOWN : paneColour(pane.kind)));
            g.drawString(value, left + g.getFontMetrics().stringWidth(title + "  "), top + p * PANE + Scaling.px(13));
        }
    }

    /** The last visible pane also says which panes there was no room for. */
    private String paneTitle(int pane, int count, int hover) {
        return pane < count - 1 || count == panes.size() ? panes.get(pane).title
                : panes.get(pane).title + " (hidden, chart too low: " + hidden(count) + ")";
    }

    String hidden(int count) {
        return String.join(", ", panes.subList(count, panes.size()).stream().map(p -> p.kind.label).toList());
    }

    // ---- the text above the chart ----

    Change change() { return change; }

    /** The median change between neighbouring averages on screen, and the change from the first to the last. */
    static Change changeOf(List<Point> points, double[] average, boolean[] gaps, double from, double to) {
        double[] steps = new double[average.length], percents = new double[average.length];
        int count = 0;
        double first = Double.NaN, before = Double.NaN, last = Double.NaN;
        for (int i = 0; i < average.length; i++) {
            if (gaps[i]) {
                before = Double.NaN;
            }
            long time = points.get(i).time();
            double v = average[i];
            if (Double.isNaN(v) || time < from || time > to) {
                continue;
            }
            if (!Double.isNaN(before)) {
                steps[count] = Math.abs(v - before);
                percents[count++] = Math.abs(v - before) / before * 100;
            }
            first = Double.isNaN(first) ? v : first;
            before = last = v;
        }
        return new Change(median(steps, count), median(percents, count), (last - first) / first * 100);
    }

    private static double median(double[] values, int count) {
        if (count == 0) {
            return Double.NaN;
        }
        double[] sorted = Arrays.copyOf(values, count);
        Arrays.sort(sorted);
        return (sorted[(count - 1) / 2] + sorted[count / 2]) / 2;
    }

    /** What follows the average: 0 both parts, 1 without the change on screen, 2 nothing. */
    private String after(int variant) {
        StringBuilder text = new StringBuilder();
        if (variant < 2 && !Double.isNaN(change.usual)) {
            text.append("   usual change ").append(number(change.usual, false)).append(" (")
                    .append(String.format(Locale.US, change.usualPercent < 0.1 ? "%.2f%%" : "%.1f%%", change.usualPercent)).append(')');
        }
        if (variant < 1 && !Double.isNaN(change.onScreen)) {
            text.append(String.format(Locale.US, "   on screen %+.1f%%", change.onScreen));
        }
        return text.toString();
    }

    /** Cheap items keep a half or a tenth: an average of 137.5 is not 138. */
    private static String number(double v, boolean brief) {
        if (Math.abs(v) < 1000 && v != Math.rint(v)) {
            return String.format(Locale.US, "%.1f", v);
        }
        long gp = Math.round(v);
        return brief ? PriceChart.shortGp(gp, Math.abs(gp) / 1000.0) : Fmt.gp(gp);
    }

    private static String value(Segment s, int i, boolean brief) {
        if (s.either) {
            for (double[] values : s.values) {
                if (!Double.isNaN(values[i])) {
                    return number(values[i], brief);
                }
            }
            return "none";
        }
        StringBuilder text = new StringBuilder();
        for (double[] values : s.values) {
            text.append(text.isEmpty() ? "" : " / ").append(Double.isNaN(values[i]) ? "none" : number(values[i], brief));
        }
        return text.toString();
    }

    /** As wide as the value can get on screen, so that the text stays put while the mouse moves. */
    private static int reserve(FontMetrics fm, Segment s, PriceChart.Visible on, boolean brief) {
        double[] most = new double[s.values.length];
        for (int k = 0; k < most.length; k++) {
            for (int i = on.first(); i <= on.last(); i++) {
                if (s.values[k][i] > most[k]) {
                    most[k] = s.values[k][i];
                }
            }
        }
        for (int k = 0; k < most.length; k++) {
            most[k] = most[k] < 1000 ? Math.floor(most[k]) + 0.5 : most[k];  // room for a tenth
        }
        if (s.either) {
            return Math.max(fm.stringWidth(number(Math.max(most[0], most[1]), brief)), fm.stringWidth("none"));
        }
        StringBuilder text = new StringBuilder();
        for (double v : most) {
            text.append(text.isEmpty() ? "" : " / ").append(number(v, brief));
        }
        return Math.max(fm.stringWidth(text.toString()), fm.stringWidth("none"));
    }

    /**
     * Places the text for a chart this wide and returns the number of lines, at most two. When it does not fit, the
     * average first drops the change on screen, then the texts get short, then the usual change goes.
     */
    int layout(FontMetrics fm, int width, PriceChart.Visible on, double from, double to) {
        slots.clear();
        rows = 0;
        more = 0;
        if (shown.size() < 2 || segments.isEmpty()) {
            return 0;
        }
        change = average == null ? new Change(Double.NaN, Double.NaN, Double.NaN) : changeOf(shown, average, gap, from, to);
        int[][] tries = {{0, 0}, {0, 1}, {1, 0}, {1, 1}, {1, 2}};
        for (int[] t : tries) {
            if (place(fm, width, on, t[0] == 1, t[1], false)) {
                return rows;
            }
        }
        place(fm, width, on, true, 2, true);
        return rows;
    }

    private boolean place(FontMetrics fm, int width, PriceChart.Visible on, boolean brief, int variant, boolean partly) {
        slots.clear();
        int x = 0, row = 0;
        for (int n = 0; n < segments.size(); n++) {
            Segment s = segments.get(n);
            boolean isAverage = s.parts[0] == Part.AVERAGE;
            String label = brief ? s.brief : s.label;
            if (isAverage && variant < 2) {
                label = s.label;  // there is room for the word when its figures are shown
            }
            String tail = isAverage ? after(variant) : "";
            int w = fm.stringWidth(label) + reserve(fm, s, on, brief) + fm.stringWidth(tail);
            if (x > 0 && x + BETWEEN + w > width) {
                row++;
                x = 0;
            } else if (x > 0) {
                x += BETWEEN;
            }
            if (row >= TEXT_ROWS || w > width) {
                if (!partly) {
                    return false;
                }
                more = segments.size() - n;
                moreX = width - fm.stringWidth("+" + more + " more");
                // make room for the count
                while (!slots.isEmpty() && slots.get(slots.size() - 1).row == TEXT_ROWS - 1
                        && slots.get(slots.size() - 1).x + slots.get(slots.size() - 1).width > moreX - BETWEEN) {
                    slots.remove(slots.size() - 1);
                    more++;
                    moreX = width - fm.stringWidth("+" + more + " more");
                }
                break;
            }
            slots.add(new Slot(s, x, row, w, label, brief, variant));
            x += w;
        }
        rows = more > 0 ? TEXT_ROWS : slots.isEmpty() ? 0 : slots.get(slots.size() - 1).row + 1;
        return true;
    }

    /** The texts above the chart as they are now, one line each. */
    List<String> readout(int hover) {
        List<String> lines = new ArrayList<>();
        for (Slot slot : slots) {
            while (lines.size() <= slot.row) {
                lines.add("");
            }
            lines.set(slot.row, (lines.get(slot.row).isEmpty() ? "" : lines.get(slot.row) + "   ") + text(slot, hover));
        }
        return lines;
    }

    private String text(Slot slot, int hover) {
        Segment s = slot.segment;
        int i = hover;
        if (i < 0) {  // the latest there is
            i = latest(s.values[0]);
            if (s.either) {
                i = Math.max(i, latest(s.values[1]));
            }
        }
        return slot.label + value(s, i, slot.brief) + (s.parts[0] == Part.AVERAGE ? after(slot.variant) : "");
    }

    private static int latest(double[] values) {
        for (int i = values.length - 1; i >= 0; i--) {
            if (!Double.isNaN(values[i])) {
                return i;
            }
        }
        return values.length - 1;
    }

    /** x, and the baseline of the first line. */
    void paintReadout(Graphics2D g, int left, int y, int hover) {
        for (Slot slot : slots) {
            Segment s = slot.segment;
            Part part = s.parts[0];
            if (s.either && hover >= 0 && !Double.isNaN(s.values[1][hover])
                    || s.either && hover < 0 && latest(s.values[1]) > latest(s.values[0])) {
                part = s.parts[1];
            }
            g.setColor(textColour(part));
            g.drawString(text(slot, hover), left + slot.x, y + slot.row * ROW);
        }
        if (more > 0) {
            g.setColor(Theme.chartText());
            g.drawString("+" + more + " more", left + moreX, y + (TEXT_ROWS - 1) * ROW);
        }
    }

    /** A dot on the average line at the point under the mouse. */
    void paintDot(Graphics2D g, double px, int hover, int top, int bottom, DoubleUnaryOperator y) {
        if (average == null || Double.isNaN(average[hover])) {
            return;
        }
        double py = y.applyAsDouble(average[hover]);
        if (py >= top && py <= bottom) {
            g.setColor(colour(style, Part.AVERAGE));
            g.fill(new Ellipse2D.Double(px - Scaling.px(3f), py - Scaling.px(3f), Scaling.px(6f), Scaling.px(6f)));
        }
    }

    // ---- colours ----

    private Color textColour(Part part) {
        return style.colour(part) != null ? colour(style, part) : Theme.legible(colour(style, part));
    }

    /** The picked colour exactly as picked, else the website's, darkened where it would be hard to see. */
    static Color colour(ChartStyle style, Part part) {
        Integer rgb = style.colour(part);
        if (rgb != null) {
            return new Color(rgb);
        }
        return switch (part) {
            case SELL, TREND_SELL -> PriceChart.chosen(style, Part.SELL, Theme.sell());
            case BUY, TREND_BUY -> PriceChart.chosen(style, Part.BUY, Theme.buy());
            case SELL_VOLUME -> PriceChart.sellVolume(style);
            case BUY_VOLUME -> PriceChart.buyVolume(style);
            case DRAWING -> DrawingLayer.color();
            case AVERAGE -> Theme.indicator(0xc8ccd4);
            case LIVE -> Theme.indicator(0x62b0ff);
            case SMA -> Theme.indicator(0xc084fc);
            case EMA -> Theme.indicator(0x22d3ee);
            case BOLLINGER -> Theme.indicator(0xf472b6);
            case VWAP -> Theme.indicator(0xa3e635);
            case DONCHIAN_HIGH -> Theme.indicator(0x8e9bff);
            case DONCHIAN_LOW -> Theme.indicator(0xff9f6e);
            case SUPERTREND_UP -> Theme.indicator(0x00ffbb);
            case SUPERTREND_DOWN, RESISTANCE, NET_DOWN -> Theme.indicator(0xff4d5f);
            case SUPPORT -> Theme.indicator(0x00d68f);
            case RSI -> Theme.indicator(0xfacc15);
            case SPREAD -> Theme.indicator(0x38bdf8);
            case NET_UP -> Theme.indicator(0x4ade80);
        };
    }
}
