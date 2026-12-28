package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.Point;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Random;

/** The indicators against what the website's TypeScript gave for the same points, see test/tools. */
public final class IndicatorsTests {
    private static int failures, compared;

    public static void main(String[] args) throws Exception {
        website();
        small();
        speed();
        System.out.println(failures == 0 ? "Indicators: all passed (" + compared + " values as on the website)" : failures + " failed");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void website() throws Exception {
        JsonObject file = JsonParser.parseString(Files.readString(Path.of("test", "indicators-fixture.json"), StandardCharsets.UTF_8))
                .getAsJsonObject();
        List<Point> points = new ArrayList<>();
        for (JsonElement e : file.getAsJsonArray("points")) {
            JsonArray a = e.getAsJsonArray();
            points.add(new Point(a.get(0).getAsLong(), a.get(1).getAsLong(), a.get(2).getAsLong(), a.get(3).getAsLong(), a.get(4).getAsLong()));
        }
        check(points.size() > 400, "enough sample points");
        JsonObject series = file.getAsJsonObject("series");

        same(series, "average", Indicators.average(points));
        same(series, "spread", Indicators.spread(points));
        same(series, "net", Indicators.netMargin(points, null));
        for (int n : new int[] {2, 20, 57, 500}) {
            same(series, "sma" + n, Indicators.sma(points, n));
            same(series, "ema" + n, Indicators.ema(points, n));
            Indicators.Bands b = Indicators.bollinger(points, n);
            same(series, "bbUp" + n, b.upper());
            same(series, "bbMid" + n, b.middle());
            same(series, "bbLow" + n, b.lower());
            same(series, "vwap" + n, Indicators.vwap(points, n));
        }
        for (int n : new int[] {2, 14, 40}) {
            same(series, "rsi" + n, Indicators.rsi(points, n));
        }
        Indicators.Channel channel = Indicators.donchian(points, Indicators.DONCHIAN_PERIOD);
        same(series, "donchianUp", channel.upper());
        same(series, "donchianLow", channel.lower());
        same(series, "trendSell", Indicators.trend(points, true));
        same(series, "trendBuy", Indicators.trend(points, false));
        Indicators.Supertrend st = Indicators.supertrend(points);
        same(series, "stUp", st.up());
        same(series, "stDown", st.down());
        List<Integer> starts = new ArrayList<>();
        for (int i = 0; i < st.start().length; i++) {
            if (st.start()[i]) {
                starts.add(i);
            }
        }
        List<Integer> expected = new ArrayList<>();
        file.getAsJsonArray("stStarts").forEach(e -> expected.add(e.getAsInt()));
        check(starts.equals(expected), "supertrend stretches begin where the website's do");

        for (var k : file.getAsJsonObject("zones").entrySet()) {
            List<Indicators.Zone> zones = Indicators.supportResistance(points, Integer.parseInt(k.getKey()));
            JsonArray site = k.getValue().getAsJsonArray();
            boolean ok = zones.size() == site.size();
            for (int i = 0; ok && i < zones.size(); i++) {
                JsonObject z = site.get(i).getAsJsonObject();
                ok = zones.get(i).price() == z.get("price").getAsDouble() && zones.get(i).touches() == z.get("touches").getAsInt()
                        && zones.get(i).resistance() == z.get("kind").getAsString().equals("resistance");
                compared++;
            }
            check(ok, "support and resistance, " + k.getKey() + " points");
        }
    }

    private static void same(JsonObject series, String name, double[] mine) {
        JsonArray site = series.getAsJsonArray(name);
        if (site.size() != mine.length) {
            check(false, name + ": length");
            return;
        }
        for (int i = 0; i < mine.length; i++) {
            boolean none = site.get(i).isJsonNull();
            double theirs = none ? Double.NaN : site.get(i).getAsDouble();
            if (none != Double.isNaN(mine[i]) || !none && Math.abs(theirs - mine[i]) > 1e-9 * Math.max(1, Math.abs(theirs))) {
                check(false, name + " at " + i + ": " + mine[i] + ", website " + theirs);
                return;
            }
            compared += none ? 0 : 1;
        }
    }

    private static void small() {
        List<Point> one = List.of(new Point(1, 1000, 900, 1, 1));
        check(Indicators.netMargin(one, null)[0] == 80 && Indicators.netMargin(one, "Abyssal whip")[0] == 80, "2% tax");
        check(Indicators.netMargin(one, "Lobster")[0] == 100, "an exempt item pays no tax");
        check(Indicators.netMargin(one, "Old school bond")[0] == 0, "a bond pays its conversion fee");
        check(Indicators.supertrend(one).up().length == 1 && Indicators.supportResistance(one, 6).isEmpty(), "too few points");
        check(Indicators.sma(List.of(), 20).length == 0 && Indicators.rsi(List.of(), 14).length == 0, "no points");
        check(Indicators.clampPeriod(-4) == 2 && Indicators.clampPeriod(1L << 40) == 500 && Indicators.clampPeriod(21) == 21, "period limits");
        List<Point> mixed = List.of(new Point(20, 1, 1, 0, 0), new Point(10, 2, 2, 0, 0), new Point(20, 3, 3, 0, 0), new Point(0, 4, 4, 0, 0));
        check(Indicators.clean(mixed).equals(List.of(mixed.get(1), mixed.get(2))), "oldest first, one per time, the last one given");
    }

    /** About a day of 1-minute points and more: Donchian and supertrend together stay well under 100 ms. */
    private static void speed() {
        Random random = new Random(7);
        List<Point> points = new ArrayList<>();
        long price = 3_000_000;
        for (int i = 0; i < 5000; i++) {
            price += random.nextInt(20_001) - 10_000;
            points.add(new Point(1_760_000_000L + i * 60L, price + random.nextInt(40_000), price, 5, 5));
        }
        long best = Long.MAX_VALUE, first = 0;
        for (int round = 0; round < 5; round++) {
            long start = System.nanoTime();
            Indicators.donchian(points, Indicators.DONCHIAN_PERIOD);
            Indicators.supertrend(points);
            long took = System.nanoTime() - start;
            first = round == 0 ? took : first;
            best = Math.min(best, took);
        }
        System.out.println("Donchian and supertrend over 5,000 points: first " + first / 1_000_000 + " ms, then " + best / 1_000_000 + " ms");
        check(first < 100_000_000, "fast enough");
        long start = System.nanoTime();
        for (int n : new int[] {500}) {
            Indicators.sma(points, n);
            Indicators.ema(points, n);
            Indicators.bollinger(points, n);
            Indicators.vwap(points, n);
            Indicators.rsi(points, n);
            Indicators.supportResistance(points, n);
        }
        System.out.println("The other indicators at period 500 over 5,000 points: " + (System.nanoTime() - start) / 1_000_000 + " ms");
    }

    private static void check(boolean ok, String what) {
        if (!ok) {
            failures++;
            System.out.println("FAILED: " + what);
        }
    }
}
