package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.ChartStyle.Part;
import bond.ryurexflipper.gui.core.Indicators.Kind;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;

public final class ChartStyleTests {
    private static int failures;

    public static void main(String[] args) throws Exception {
        Path folder = Files.createTempDirectory("chart-style");
        Path file = folder.resolve("chart-style.json");

        ChartStyle memory = new ChartStyle();
        memory.colour(Part.SELL, 0x112233);
        memory.flush();
        check(!Files.exists(file) && memory.colour(Part.SELL) == 0x112233, "without a folder nothing is saved");

        ChartStyle one = new ChartStyle();
        one.open(folder);
        check(one.colour(Part.SELL) == null && one.volumeShare() == ChartStyle.USUAL_SHARE, "defaults without a file");
        int[] told = {0};
        Runnable listener = () -> told[0]++;
        one.onChange(listener);
        one.colour(Part.SELL, 0xff0000);
        one.colour(Part.DRAWING, 0x00ff00);
        one.volumeShare(0.3, true);
        check(told[0] == 3, "charts are told of every change");
        one.removeListener(listener);
        one.flush();
        ChartStyle two = new ChartStyle();
        two.open(folder);
        check(two.colour(Part.SELL) == 0xff0000 && two.colour(Part.DRAWING) == 0x00ff00 && two.colour(Part.BUY) == null, "colours read back");
        check(two.volumeShare() == 0.3, "the volume share is read back");
        check(!Files.exists(folder.resolve("chart-style.json.tmp")), "no temporary file stays");

        two.volumeShare(0.01, false);
        check(two.volumeShare() == ChartStyle.LEAST_SHARE, "not under 8%");
        two.volumeShare(0.9, false);
        check(two.volumeShare() == ChartStyle.MOST_SHARE, "not over 60%");
        two.volumeShare(Double.NaN, false);
        check(two.volumeShare() == ChartStyle.USUAL_SHARE, "no number is the default");

        two.resetColours();
        two.flush();
        ChartStyle three = new ChartStyle();
        three.open(folder);
        check(three.colour(Part.SELL) == null && three.colour(Part.DRAWING) == null, "reset is saved");

        Files.writeString(file, "{\"sell\": \"red\", \"buy\": 7, \"buy_volume\": \"#0000ff\", \"volumeShare\": 5}");
        three.open(folder);
        check(three.colour(Part.SELL) == null && three.colour(Part.BUY) == null && three.colour(Part.BUY_VOLUME) == 0x0000ff, "bad values are defaults");
        check(three.volumeShare() == ChartStyle.MOST_SHARE, "a share out of range is clamped");
        Files.writeString(file, "{\"sell\": ");
        three.open(folder);
        check(three.colour(Part.BUY_VOLUME) == null && three.volumeShare() == ChartStyle.USUAL_SHARE, "a damaged file gives defaults");

        // a file from before the indicators
        Files.writeString(file, "{\"sell\": \"#112233\", \"volumeShare\": 0.25}");
        three.open(folder);
        check(three.colour(Part.SELL) == 0x112233 && three.volumeShare() == 0.25, "an old file loads unchanged");
        check(three.shows(Kind.AVERAGE) && Arrays.stream(Kind.values()).filter(three::shows).count() == 3 && three.shows(Kind.LIVE) && three.shows(Kind.VOLUME), "only the average, the live price line and the volume by default");
        check(three.period(Kind.SMA) == 20 && three.period(Kind.VWAP) == 48 && three.period(Kind.SUPPORT) == 6 && three.period(Kind.RSI) == 14,
                "the website's periods");

        int before = three.version();
        three.show(Kind.AVERAGE, false);
        three.show(Kind.RSI, true);
        three.show(Kind.LIVE, false);
        three.show(Kind.VOLUME, false);
        three.period(Kind.SMA, 9999);
        three.period(Kind.EMA, -3);
        three.period(Kind.TREND, 9);
        three.colour(Part.AVERAGE, 0x010203);
        check(three.version() > before && three.period(Kind.SMA) == 500 && three.period(Kind.EMA) == 2 && three.period(Kind.TREND) == 0,
                "periods are clamped");
        three.flush();
        ChartStyle four = new ChartStyle();
        four.open(folder);
        check(!four.shows(Kind.AVERAGE) && !four.shows(Kind.LIVE) && !four.shows(Kind.VOLUME) && four.shows(Kind.RSI) && !four.shows(Kind.SMA), "indicators are read back");
        check(four.period(Kind.SMA) == 500 && four.period(Kind.EMA) == 2 && four.colour(Part.AVERAGE) == 0x010203, "and periods and colours");
        four.resetColours();
        check(four.shows(Kind.RSI) && four.period(Kind.SMA) == 500, "resetting colours keeps the indicators");
        four.resetIndicators();
        check(four.shows(Kind.AVERAGE) && !four.shows(Kind.RSI) && four.period(Kind.SMA) == 20, "reset indicators");

        four.flush();  // the reset must not be saved over the next file
        // a file from before the live price line, by someone who switched the average off
        Files.writeString(file, "{\"indicators\": {\"average\": false}}");
        four.open(folder);
        check(!four.shows(Kind.AVERAGE) && four.shows(Kind.LIVE) && four.shows(Kind.VOLUME), "the live price line and the volume are on in an older file");

        Files.writeString(file, "{\"indicators\": {\"average\": \"no\", \"rsi\": 1, \"ema\": true, \"other\": true},"
                + " \"periods\": {\"sma\": \"x\", \"ema\": 100000, \"rsi\": -5}}");
        four.open(folder);
        check(four.shows(Kind.AVERAGE) && !four.shows(Kind.RSI) && four.shows(Kind.EMA), "damaged ticks are defaults");
        check(four.period(Kind.SMA) == 20 && four.period(Kind.EMA) == 500 && four.period(Kind.RSI) == 14, "damaged periods are defaults");
        Files.writeString(file, "{\"indicators\": [], \"periods\": 5}");
        four.open(folder);
        check(four.shows(Kind.AVERAGE) && four.period(Kind.EMA) == 20, "a wrong shape gives defaults");

        // the chart time chosen last
        check(four.time() == ChartTime.H1, "1h by default");
        four.time(ChartTime.MONTHS_3);
        four.flush();
        ChartStyle five = new ChartStyle();
        five.open(folder);
        check(five.time() == ChartTime.MONTHS_3, "the time is read back");
        for (String bad : new String[] {"{\"time\": \"2 weeks\"}", "{\"time\": 7}", "{}", "{"}) {
            Files.writeString(file, bad);
            five.open(folder);
            check(five.time() == ChartTime.H1, "1h for " + bad);
        }

        System.out.println(failures == 0 ? "ChartStyle: all passed" : failures + " failed");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void check(boolean ok, String what) {
        if (!ok) {
            failures++;
            System.out.println("FAILED: " + what);
        }
    }
}
