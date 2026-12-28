package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.HistoryCheck.End;
import bond.ryurexflipper.gui.core.HistoryCheck.Order;
import bond.ryurexflipper.gui.core.HistoryCheck.Report;
import bond.ryurexflipper.gui.core.HistoryCheck.Trade;
import bond.ryurexflipper.gui.core.HistoryCheck.Verdict;
import bond.ryurexflipper.gui.core.Model.Point;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Random;
import java.util.function.Predicate;

/** The replay of the history check. Run with main(); exits 1 when a check fails. No network. */
public final class HistoryCheckTests {
    private static final long H = 3600, START = 500_000;
    private static final String ITEM = "Abyssal whip";
    private static int checks, failed;

    private static void check(boolean ok, String what) {
        checks++;
        if (!ok) {
            failed++;
            System.out.println("FAIL " + what);
        }
    }

    /** Hour i with these prices; 240 units on each side, so 10% of one hour is 24. */
    private static Point hour(int i, long low, long high) {
        return new Point((START + i) * H, high, low, high > 0 ? 240 : 0, low > 0 ? 240 : 0);
    }

    /** The given hours as low/high pairs, one after the other. */
    private static List<Point> hours(long... prices) {
        List<Point> points = new ArrayList<>();
        for (int i = 0; i < prices.length / 2; i++) {
            points.add(hour(i, prices[2 * i], prices[2 * i + 1]));
        }
        return points;
    }

    /** Hour i with its own units traded at the low and at the high. */
    private static Point hour(int i, long low, long high, long atLow, long atHigh) {
        return new Point((START + i) * H, high, low, atHigh, atLow);
    }

    /** Hour 0 asks for 100 units at 1000 (sale at 1100); the given hours follow, hours not given have no margin. */
    private static List<Point> after(int length, Point... given) {
        List<Point> points = new ArrayList<>();
        points.add(hour(0, 1000, 1100, 1000, 1000));
        for (int i = 1; i < length; i++) {
            points.add(hour(i, 1001, 1001, 1000, 1000));
        }
        for (Point p : given) {
            points.set((int) (p.time() / H - START), p);
        }
        return points;
    }

    private static void parts() {
        // 30% of 50 and of 100 units at the low; the high of the first buying hour must not sell them.
        Report r = run(after(8, hour(1, 1000, 1100, 50, 0), hour(2, 1000, 1001, 100, 1000), hour(7, 1001, 1100, 0, 1000)));
        Trade t = r.trades().get(0);
        check(t.qty() == 45 && t.wanted() == 100 && t.boughtAt() == at(1) && t.soldAt() == at(7) && t.end() == End.TARGET
                && t.profit() == 45 * 78, "partial buy: " + t);
        check(r.boughtShare() == 0.45 && r.wanted() == 100 && r.bought() == 45 && r.filled() == 1, "share of the wanted units");
        check(r.percent() == 100.0 * t.profit() / (45 * 1000), "percent is result over cost");

        // 40% of 50 and 100 at the target, the other 40 at once when the hold of 12 hours ends.
        r = HistoryCheck.run(after(20, hour(1, 1000, 1001, 1000, 0), hour(2, 1001, 1100, 0, 50), hour(3, 1001, 1100, 0, 100),
                hour(13, 900, 901, 1000, 0)), ITEM, 1000, 0, 12);
        t = r.trades().get(0);
        check(t.qty() == 100 && t.atTarget() == 60 && t.end() == End.PART && t.sell() == 1020 && t.soldAt() == at(13)
                && t.profit() == 60 * 78 + 40 * (900 - 18 - 1000), "partial sale: " + t);
        check(r.partly() == 1 && r.targets() == 0 && r.timeouts() == 0, "counted as partly");

        // Only 40% of 50 units at the low each hour: 20 an hour, at that hour's price.
        r = HistoryCheck.run(after(20, hour(1, 1000, 1001, 1000, 0), hour(13, 900, 900, 50, 0), hour(14, 890, 890, 50, 0),
                hour(15, 880, 880, 50, 0), hour(16, 870, 870, 50, 0), hour(17, 860, 860, 50, 0)), ITEM, 1000, 0, 12);
        t = r.trades().get(0);
        long slow = 0;
        for (long low = 900; low >= 860; low -= 10) {
            slow += 20 * (low - low * 2 / 100 - 1000);
        }
        check(t.end() == End.TIMEOUT && t.soldAt() == at(17) && t.profit() == slow && t.sell() == 880, "slow dump: " + t);
        r = HistoryCheck.run(after(15, hour(1, 1000, 1001, 1000, 0), hour(13, 900, 900, 50, 0), hour(14, 890, 890, 50, 0)),
                ITEM, 1000, 0, 12);
        check(r.flips() == 0 && r.open() != null && r.open().end() == End.OPEN && r.open().qty() == 100, "dump not done: still held");

        // 0.3 of one unit an hour: nothing for three hours, one unit after six. 0.4 sells it in the third hour after.
        List<Point> thin = after(9);
        for (int i = 1; i < 8; i++) {
            thin.set(i, hour(i, i <= 6 ? 1000 : 1001, i >= 5 ? 1100 : 1001, 1, i >= 5 ? 1 : 1000));
        }
        t = run(thin).trades().get(0);
        check(t.qty() == 1 && t.boughtAt() == at(4) && t.soldAt() == at(7) && t.profit() == 78, "parts of a unit add up: " + t);
        check(run(after(9, hour(1, 1000, 1001, 10, 0), hour(2, 1001, 1100, 0, 1000))).trades().get(0).qty() == 3, "0.3 of 10 is 3");

        // Only units really bought use up the buy limit of 30: 12 in the last hour of the window leave 18.
        r = HistoryCheck.run(after(12, hour(6, 1000, 1001, 40, 0), hour(7, 1000, 1100, 0, 1000)), ITEM, 30, 0, 24);
        check(r.trades().get(0).qty() == 12 && r.orders().get(1).placedAt() == at(7) && r.orders().get(1).qty() == 18,
                "limit on real units: " + r.orders());
    }

    private static Report run(List<Point> points) { return HistoryCheck.run(points, ITEM, 1000, 0, 24); }

    private static long at(int i) { return (START + i) * H; }

    private static void fills() {
        // Hour 0 decides at 1000/1100. Its own low does not fill; the next hours never come down to it.
        Report r = run(hours(1000, 1100, 1001, 1001, 1001, 1001, 1001, 1001, 1001, 1001, 1001, 1001, 1001, 1001, 1001, 1001));
        check(r.orders().get(0).placedAt() == at(0) && r.filled() == 0 && r.placed() == 1 && r.total() == 0 && r.flips() == 0,
                "a price that never comes back: unfilled, no profit");
        check(Double.isNaN(r.average()) && r.boughtShare() == 0, "no flips, no average");
        r = run(hours(1000, 1100));
        check(r.placed() == 0 && r.filled() == 0 && r.orders().size() == 1 && r.open() == null, "no fill in the hour of the decision");
        // 6 hours is the window: hour 7 is too late.
        r = run(hours(1000, 1100, 1001, 1001, 1001, 1001, 1001, 1001, 1001, 1001, 1001, 1001, 1001, 1001, 1000, 1000));
        check(r.filled() == 0, "a low after the buy window does not fill");

        r = run(hours(1000, 1100, 1000, 1000, 1050, 1100));
        Trade t = r.trades().get(0);
        check(t.boughtAt() == at(1) && t.soldAt() == at(2) && t.buy() == 1000 && t.sell() == 1100 && t.end() == End.TARGET, "target sale");
        check(t.qty() == 24 && t.profit() == 24 * (1100 - 22 - 1000), "quantity 10% of a day's volume, tax on the sale");
        check(r.targets() == 1 && r.timeouts() == 0 && r.won() == 1 && r.hoursPerFlip() == 2, "facts of the flip");
        // The buy hour's own high must not sell.
        r = run(hours(1000, 1100, 1000, 1100));
        check(r.flips() == 0 && r.open() != null && r.open().end() == End.OPEN, "no sale in the hour of the buy");
        check(r.open().sell() == 1000 && r.open().profit() == 24 * (1000 - 20 - 1000) && r.total() == 0, "open position valued, not counted");
    }

    private static void timeout() {
        List<Point> points = new ArrayList<>(hours(1000, 1100, 1000, 1000));
        for (int i = 2; i < 30; i++) {
            points.add(hour(i, i == 25 ? 900 : 950, 990));
        }
        Report r = run(points);
        Trade t = r.trades().get(0);
        check(t.end() == End.TIMEOUT && t.soldAt() == at(25) && t.sell() == 900, "timeout at the low of the last hour");
        check(t.profit() == 24 * (900 - 18 - 1000) && r.worst() <= t.profit() && r.drop() >= -t.profit(), "timeout loses after tax");
        // No price at that hour: the next hour that has one.
        points.removeIf(p -> p.time() >= at(25) && p.time() < at(28));
        t = run(points).trades().get(0);
        check(t.end() == End.TIMEOUT && t.soldAt() == at(28) && t.sell() == 950, "timeout waits for the next price");
        // Missing hours do not move the buy window: hours 1 to 6 are gone, hour 7 is too late.
        r = run(List.of(hour(0, 1000, 1100), hour(7, 900, 900), hour(8, 1001, 1001)));
        check(r.filled() == 0 && r.spanHours() == 9 && r.hoursBoth() == 3, "missing hours count as time");
        check(run(List.of()).verdict() == Verdict.TOO_FEW && run(hours(0, 0, 0, 100)).placed() == 0, "no data");
        check(run(hours(0, 1100, 1000, 0)).orders().isEmpty(), "one side only: no decision");
    }

    private static void tax() {
        List<Point> points = hours(1000, 1100, 1000, 1000, 1000, 1100);
        check(HistoryCheck.run(points, "Lobster", 1000, 0, 24).trades().get(0).profit() == 24 * 100, "exempt item pays no tax");
        check(HistoryCheck.run(points, "Old school bond", 1000, 0, 24).orders().isEmpty(), "bond: 10% fee eats a 100 gp spread");
        Report r = HistoryCheck.run(hours(1000, 1200, 1000, 1000, 1000, 1200), "Old school bond", 1000, 0, 24);
        check(r.trades().get(0).profit() == 24 * (1200 - 120 - 1000), "bond fee on the sale");
        check(run(hours(1000, 1020, 1000, 1020)).orders().isEmpty(), "margin of 0 after tax: no buy");
    }

    private static void limits() {
        // Sold each time the next hour; the limit of 30 allows 24 and then 6, and new ones after 4 hours.
        List<Point> points = new ArrayList<>();
        for (int i = 0; i < 12; i++) {
            points.add(hour(i, 1000, 1100));
        }
        Report r = HistoryCheck.run(points, ITEM, 30, 0, 24);
        for (Trade t : r.trades()) {
            long in4 = r.trades().stream().filter(o -> o.boughtAt() <= t.boughtAt() && o.boughtAt() > t.boughtAt() - 4 * H)
                    .mapToLong(Trade::qty).sum();
            check(in4 <= 30, "4 hour buy limit at " + (t.boughtAt() / H - START) + ": " + in4);
        }
        check(r.trades().get(0).qty() == 24 && r.trades().get(1).qty() == 6 && r.trades().size() >= 4, "the rest of the limit, then again");
        check(HistoryCheck.run(points, ITEM, 1000, 5000, 24).trades().get(0).qty() == 5, "the bank limits the quantity");
        check(HistoryCheck.run(points, ITEM, 1000, 999, 24).orders().isEmpty(), "bank too small");
    }

    private static void verdicts() {
        List<Point> good = new ArrayList<>();
        for (int i = 0; i < 360; i++) {
            good.add(hour(i, 1000, 1100));
        }
        Report r = run(good);
        check(r.needed() == 15 && r.verdict() == Verdict.HELD_UP && r.average() > 0 && r.newest() > 0, "held up");
        check(run(good.subList(0, 30)).needed() == 10, "a short history needs 10");
        check(run(good.subList(0, 8)).verdict() == Verdict.TOO_FEW, "too few flips");
        // Bought at 1000, sold at once at 900 after 12 hours, over and over.
        List<Point> bad = new ArrayList<>(), turned = new ArrayList<>(good.subList(0, 250));
        for (int i = 0; i < 360; i += 15) {
            bad.add(hour(i, 1000, 1100));
            for (int k = 1; k < 15; k++) {
                bad.add(hour(i + k, k == 1 ? 1000 : 900, k == 1 ? 1000 : 900));
            }
        }
        r = HistoryCheck.run(bad, ITEM, 30, 0, 12);
        check(r.flips() >= 20 && r.verdict() == Verdict.LOST && r.won() == 0 && r.total() < 0 && r.drop() == -r.total(), "lost money");
        for (Point p : bad) {  // a long good start, then only the losing pattern
            turned.add(new Point(p.time() + 255 * H, p.high(), p.low(), p.sellVolume(), p.buyVolume()));
        }
        r = HistoryCheck.run(turned, ITEM, 100_000, 0, 12);
        check(r.average() > 0 && r.newest() <= 0 && r.verdict() == Verdict.MIXED, "mixed: " + r.average() + " " + r.newest());
    }

    /** A price that wanders without a direction, quoted 1 gp to each side: nothing to earn. */
    private static List<Point> walk(Random random, int length) {
        List<Point> points = new ArrayList<>();
        double mid = 1_000_000;
        for (int i = 0; i < length; i++) {
            mid *= 1 + random.nextGaussian() * 0.01;
            points.add(hour(i, Math.round(mid) - 1, Math.round(mid) + 1));
        }
        return points;
    }

    private static void noFreeMoney() {
        Random random = new Random(7);
        double walked = 0, shuffled = 0;
        int flips = 0, others = 0, orders = 0;
        for (int i = 0; i < 200; i++) {
            List<Point> points = walk(random, 360);
            // the same price on both sides: never a margin after tax
            List<Point> flat = points.stream().map(p -> new Point(p.time(), p.low(), p.low(), 240, 240)).toList();
            orders += HistoryCheck.run(flat, "Lobster", 1000, 0, 24).orders().size();
            for (Trade t : HistoryCheck.run(points, "Lobster", 1000, 0, 24).trades()) {
                walked += 100.0 * t.profit() / t.cost();
                flips++;
            }
            // the same hours in a random order: the levels stay, the order of events does not
            List<Point> mixed = new ArrayList<>(points);
            Collections.shuffle(mixed, random);
            List<Point> timed = new ArrayList<>();
            for (int k = 0; k < mixed.size(); k++) {
                timed.add(hour(k, mixed.get(k).low(), mixed.get(k).high()));
            }
            for (Trade t : HistoryCheck.run(timed, "Lobster", 1000, 0, 24).trades()) {
                shuffled += 100.0 * t.profit() / t.cost();
                others++;
            }
        }
        check(orders == 0, "zero spread: no buys");
        check(flips > 1000 && walked / flips < 0, "random walk: no profit, " + walked / flips + "%");
        // Shuffled hours keep pulling back to the middle, so buying low does pay there; no more than the wander itself.
        System.out.printf("random walk %.3f%% per flip (%d flips), its hours shuffled %.3f%% (%d)%n", walked / flips, flips, shuffled / others, others);
    }

    private static void noLookAhead() {
        Random random = new Random(3);
        for (int round = 0; round < 50; round++) {
            List<Point> points = new ArrayList<>();
            for (Point p : walk(random, 200)) {  // few units, so that buys and sales come in parts
                points.add(new Point(p.time(), p.high(), p.low(), random.nextInt(60), random.nextInt(60)));
            }
            int cut = 20 + random.nextInt(160);
            List<Point> other = new ArrayList<>(points.subList(0, cut + 1));
            for (int i = cut + 1; i < 200; i++) {
                other.add(hour(i, 500_000 + random.nextInt(1_000_000), 1_200_000 + random.nextInt(500_000)));
            }
            Report a = HistoryCheck.run(points, "Lobster", 30, 0, 12), b = HistoryCheck.run(other, "Lobster", 30, 0, 12);
            List<Order> early = a.orders().stream().filter(o -> o.placedAt() <= at(cut)).toList();
            check(early.equals(b.orders().stream().filter(o -> o.placedAt() <= at(cut)).toList()), "same decisions up to hour " + cut);
            // a flip is final once it is sold and nothing more can be bought for it
            Predicate<Trade> over = t -> t.soldAt() <= at(cut) && (t.qty() == t.wanted() || t.placedAt() + 6 * H <= at(cut));
            check(a.trades().stream().filter(over).toList().equals(b.trades().stream().filter(over).toList()),
                    "same flips up to hour " + cut);
        }
    }

    private static void facts() {
        Report r = run(hours(1000, 1100, 1000, 1000, 1100, 1210, 1100, 1210));
        check(r.hoursBoth() == 4 && r.marginShare() == 0.75 && r.unitsPerHour() == 240, "hours, margin share, units");
        check(r.margin() == (78 + 86) / 2.0 && r.trend() > 9 && r.swing() > 0, "median margin and trend");
    }

    private static void settings() throws IOException {
        Path folder = Files.createTempDirectory("analytics");
        check(AnalyticsSettings.load(folder).equals(AnalyticsSettings.USUAL), "no file: the usual");
        AnalyticsSettings.save(folder, new AnalyticsSettings(100, 48));
        check(AnalyticsSettings.load(folder).equals(new AnalyticsSettings(100, 48)), "saved and read back");
        Files.writeString(folder.resolve("analytics.json"), "{\"count\":7,\"hold\":");
        check(AnalyticsSettings.load(folder).equals(AnalyticsSettings.USUAL), "damaged file: the usual");
        Files.delete(folder.resolve("analytics.json"));
        Files.delete(folder);
    }

    public static void main(String[] args) throws IOException {
        fills();
        parts();
        timeout();
        tax();
        limits();
        verdicts();
        noFreeMoney();
        noLookAhead();
        facts();
        settings();
        System.out.println(checks + " checks, " + failed + " failed");
        if (failed > 0) {
            System.exit(1);
        }
    }
}
