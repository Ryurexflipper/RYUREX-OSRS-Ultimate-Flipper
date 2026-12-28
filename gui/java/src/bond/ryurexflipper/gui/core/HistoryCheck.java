package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.Point;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * Replays one item's hourly average prices as if the owner had flipped it, one flip at a time, without looking ahead.
 *
 * At the end of hour t, when both sides traded in that hour and the margin after tax is above 0, a buy is placed at
 * that hour's low price, and the sell price is fixed at that hour's high price.
 *
 * Offers fill in parts, by volume. In each of the next BUY_WINDOW hours whose average low is at or below the buy price
 * we get at most TakeTime.BUY_SHARE of the units traded at the low. Units can be sold from the hour after they were
 * bought: in each hour whose average high reaches the target we sell at most TakeTime.SELL_SHARE of the units traded
 * at the high. Both shares are assumptions about the competition; prices cannot show our place in the queue. Parts of
 * a unit are carried to the next hour, only whole units count. What the buy window brought is the flip; nothing is
 * "not filled". The longest hold runs from the first unit bought. After it the rest is sold at once at each hour's low,
 * again at most SELL_SHARE of the units traded at the low per hour, until it is gone. What is left when the data ends
 * is valued at the last low price and that flip is not counted. An hourly average is stricter than single trades: a
 * price that was only touched for a moment does not count.
 *
 * Quantity wanted: the smallest of what is left of the 4 hour buy limit (counting units really bought), 10% of the
 * units traded on the quieter side in the 24 hours up to the decision, and what the bank can pay (a bank of 0 means
 * not filled in).
 *
 * Verdict: TOO_FEW under MIN_FLIPS closed flips, or under MIN_FLIPS_SHORT when the history covers less than 10 days
 * (Hardcore has one week). Both numbers come from live data of 28 December 2026, 60 items: with a hold of 24 hours two
 * weeks of the main game gave a median of 18 closed flips (40 items under 20, 8 under 15), one week of Hardcore a
 * median of 9. HELD_UP when all closed flips together made money and the newest 30% of them did too; LOST
 * when all together made nothing or lost; else MIXED.
 */
public final class HistoryCheck {
    public static final int BUY_WINDOW = 6, DEFAULT_HOLD = 24, MIN_FLIPS = 15, MIN_FLIPS_SHORT = 10;
    private static final int SHORT_HOURS = 240;
    private static final long HOUR = 3600;
    private static final int MOST_HOURS = 2000, LIMIT_HOURS = 4;

    public enum Verdict { HELD_UP, MIXED, LOST, TOO_FEW }

    /** TARGET: every unit sold at the target. PART: some did, the rest was sold at once. TIMEOUT: none did. */
    public enum End { TARGET, PART, TIMEOUT, OPEN }

    /** A buy as it was decided; qty is the quantity wanted. Times are the start of the hour, in Unix seconds. */
    public record Order(long placedAt, long buy, long target, long qty) {}

    /**
     * A buy that brought units, and how they were sold. qty units of the wanted ones were bought, atTarget of them sold
     * at the target; sell is the average price received. boughtAt is the first unit, soldAt the last. profit is for all
     * units together, after tax.
     */
    public record Trade(long placedAt, long boughtAt, long soldAt, long buy, long sell, long qty, long wanted,
                        long atTarget, long profit, End end) {
        public long cost() { return buy * qty; }
        public long hours() { return (soldAt - placedAt) / HOUR; }
    }

    /**
     * The facts of the period and the results of the replay. A share or average without anything to count is NaN.
     * marginShare, won and boughtShare() are 0 to 1; marginPercent, swing, trend, percent are in percent. placed counts
     * the buys that brought units or were cancelled, filled those that brought units; wanted and bought are units, over
     * the buys whose buy window is over. trades are the closed flips, open the one left at the end or null. average and
     * newest are gp per closed flip (all, and the newest 30%); percent is total result divided by total cost. targets,
     * partly and timeouts count closed flips by their End. needed is the number of closed flips the verdict asks for.
     */
    public record Report(int spanHours, int hoursBoth, double marginShare, double margin, double marginPercent,
                         double swing, double trend, double unitsPerHour, List<Order> orders, int placed, int filled,
                         long wanted, long bought, List<Trade> trades, Trade open, double won, double average, double percent, double newest,
                         long total, double hoursPerFlip, int targets, int partly, int timeouts, long worst, long drop,
                         int needed, Verdict verdict) {
        public int flips() { return trades.size(); }
        public double boughtShare() { return wanted == 0 ? Double.NaN : (double) bought / wanted; }
    }

    private HistoryCheck() {}

    /** Pure: the same prices and choices give the same report. */
    public static Report run(List<Point> points, String name, long limit, long bank, int maxHold) {
        Point[] at = byHour(points);
        int n = at.length;
        long first = n == 0 ? 0 : at[0].time() / HOUR;

        // ---- the facts of the period
        double[] margins = new double[n], percents = new double[n], moves = new double[n], mids = new double[n], units = new double[n];
        int both = 0, positive = 0, moved = 0;
        for (int i = 0; i < n; i++) {
            Point p = at[i];
            units[i] = p == null ? 0 : Math.min(p.sellVolume(), p.buyVolume());
            mids[i] = Double.NaN;
            if (!traded(p)) {
                continue;
            }
            long margin = margin(p.low(), p.high(), name);
            margins[both] = margin;
            percents[both++] = 100.0 * margin / p.low();
            positive += margin > 0 ? 1 : 0;
            mids[i] = (p.low() + p.high()) / 2.0;
            if (i > 0 && !Double.isNaN(mids[i - 1])) {  // only from one hour to the very next
                // Swing: the median size of the change of the middle price in an hour. A median ignores single spikes.
                moves[moved++] = 100 * Math.abs(mids[i] / mids[i - 1] - 1);
            }
        }
        double early = median(mids, 0, n / 4), late = median(mids, n - n / 4, n);

        // ---- the replay
        List<Order> orders = new ArrayList<>();
        List<Trade> trades = new ArrayList<>();
        Trade open = null;
        List<long[]> purchases = new ArrayList<>();  // hour and units, for the 4 hour limit
        int placed = 0, filled = 0;
        long wantedUnits = 0, boughtUnits = 0;
        for (int t = 0; t < n; ) {
            Point now = at[t];
            if (!traded(now) || margin(now.low(), now.high(), name) <= 0) {
                t++;
                continue;
            }
            long wanted = quantity(at, t, now.low(), limit, bank, purchases);
            if (wanted < 1) {
                t++;
                continue;
            }
            long buy = now.low(), target = now.high(), placedAt = (first + t) * HOUR;
            orders.add(new Order(placedAt, buy, target, wanted));

            long got = 0, held = 0, atTarget = 0, paid = 0, received = 0;  // paid: what came in before tax
            double buyRoom = 0, sellRoom = 0, dumpRoom = 0;  // our share of the volume, with the parts of a unit
            int end = t + BUY_WINDOW, start = -1, h = t + 1;
            boolean done = false;
            for (; h < n; h++) {
                Point p = at[h];
                if (p != null && held > 0) {  // only units bought in an earlier hour
                    if (h <= start + maxHold && p.high() >= target) {
                        sellRoom += TakeTime.SELL_SHARE * p.sellVolume();
                        long k = Math.min(held, whole(sellRoom));
                        sellRoom -= whole(sellRoom);
                        held -= k;
                        atTarget += k;
                        received += k * target;
                        paid += k * (target - GeTax.resaleCost(target, name));
                    }
                    if (held > 0 && h >= start + maxHold && p.low() > 0) {
                        dumpRoom += TakeTime.SELL_SHARE * p.buyVolume();
                        long k = Math.min(held, whole(dumpRoom));
                        dumpRoom -= whole(dumpRoom);
                        held -= k;
                        received += k * p.low();
                        paid += k * (p.low() - GeTax.resaleCost(p.low(), name));
                    }
                }
                if (h <= end && got < wanted && p != null && p.low() > 0 && p.low() <= buy) {
                    buyRoom += TakeTime.BUY_SHARE * p.buyVolume();
                    long k = Math.min(wanted - got, whole(buyRoom));
                    buyRoom -= whole(buyRoom);
                    if (k > 0) {
                        start = start < 0 ? h : start;
                        got += k;
                        held += k;
                        purchases.add(new long[] {h, k});
                    }
                }
                if (held == 0 && (got == wanted || h >= end)) {
                    done = true;
                    break;
                }
            }
            if (got == 0 && !done) {
                break;  // still waiting when the data ends
            }
            if (done || got == wanted || n - 1 >= end) {
                wantedUnits += wanted;
                boughtUnits += got;
            }
            placed++;
            if (got == 0) {
                t = end;  // cancelled at the end of that hour, where a new decision can be made
                continue;
            }
            filled++;
            if (!done) {
                int last = n - 1;
                while (at[last] == null || at[last].low() <= 0) {
                    last--;  // stops at a buy hour at the latest
                }
                long low = at[last].low();
                received += held * low;
                paid += held * (low - GeTax.resaleCost(low, name));
                open = new Trade(placedAt, (first + start) * HOUR, (first + n - 1) * HOUR, buy, Math.round((double) received / got),
                        got, wanted, atTarget, paid - got * buy, End.OPEN);
                break;
            }
            End how = atTarget == got ? End.TARGET : atTarget > 0 ? End.PART : End.TIMEOUT;
            trades.add(new Trade(placedAt, (first + start) * HOUR, (first + h) * HOUR, buy, Math.round((double) received / got),
                    got, wanted, atTarget, paid - got * buy, how));
            t = h;
        }

        // ---- the results
        int closed = trades.size(), newestCount = (3 * closed + 9) / 10, won = 0, targets = 0, partly = 0;
        long total = 0, worst = 0, peak = 0, drop = 0;
        long cost = 0, newest = 0;
        double[] hours = new double[closed];
        for (int i = 0; i < closed; i++) {
            Trade trade = trades.get(i);
            won += trade.profit() > 0 ? 1 : 0;
            targets += trade.end() == End.TARGET ? 1 : 0;
            partly += trade.end() == End.PART ? 1 : 0;
            worst = i == 0 ? trade.profit() : Math.min(worst, trade.profit());
            total += trade.profit();
            peak = Math.max(peak, total);
            drop = Math.max(drop, peak - total);
            cost += trade.cost();
            newest += i >= closed - newestCount ? trade.profit() : 0;
            hours[i] = trade.hours();
        }
        double average = closed == 0 ? Double.NaN : (double) total / closed;
        int needed = n < SHORT_HOURS ? MIN_FLIPS_SHORT : MIN_FLIPS;
        Verdict verdict = closed < needed ? Verdict.TOO_FEW : total <= 0 ? Verdict.LOST
                : newest > 0 ? Verdict.HELD_UP : Verdict.MIXED;
        return new Report(n, both, both == 0 ? Double.NaN : (double) positive / both, median(margins, 0, both),
                median(percents, 0, both), median(moves, 0, moved), 100 * (late / early - 1), median(units, 0, n),
                List.copyOf(orders), placed, filled, wantedUnits, boughtUnits, List.copyOf(trades), open,
                closed == 0 ? Double.NaN : (double) won / closed, average, closed == 0 ? Double.NaN : 100.0 * total / cost,
                closed == 0 ? Double.NaN : (double) newest / newestCount, total, median(hours, 0, closed), targets, partly,
                closed - targets - partly, worst, drop, needed, verdict);
    }

    /** One place per hour from the first to the last; null where the feed has nothing. */
    private static Point[] byHour(List<Point> points) {
        long first = Long.MAX_VALUE, last = Long.MIN_VALUE;
        for (Point p : points) {
            first = Math.min(first, p.time() / HOUR);
            last = Math.max(last, p.time() / HOUR);
        }
        if (points.isEmpty()) {
            return new Point[0];
        }
        first = Math.max(first, last - MOST_HOURS + 1);
        Point[] at = new Point[(int) (last - first + 1)];
        for (Point p : points) {
            if (p.time() / HOUR >= first) {
                at[(int) (p.time() / HOUR - first)] = p;
            }
        }
        int from = 0;  // the first place must be filled: it gives the time
        while (at[from] == null) {
            from++;
        }
        return Arrays.copyOfRange(at, from, at.length);
    }

    private static boolean traded(Point p) { return p != null && p.low() > 0 && p.high() > 0; }

    private static long margin(long buy, long sell, String name) { return sell - GeTax.resaleCost(sell, name) - buy; }

    private static long quantity(Point[] at, int t, long price, long limit, long bank, List<long[]> bought) {
        long sold = 0, taken = 0, left = limit;
        for (int i = Math.max(0, t - 23); i <= t; i++) {
            if (at[i] != null) {
                sold += at[i].sellVolume();
                taken += at[i].buyVolume();
            }
        }
        for (long[] buy : bought) {
            if (buy[0] >= t + 1 - LIMIT_HOURS) {  // still inside the limit when the new buy could fill
                left -= buy[1];
            }
        }
        long qty = Math.min(left, Math.min(sold, taken) / 10);
        return bank > 0 ? Math.min(qty, bank / price) : qty;
    }

    /** The whole units in this much room; a hair is added so that 0.3 of 10 units is 3. */
    private static long whole(double room) { return (long) (room + 1e-9); }

    /** The median of the numbers in this part, without the NaN ones; NaN when there are none. */
    private static double median(double[] values, int from, int to) {
        double[] sorted = Arrays.stream(values, from, to).filter(v -> !Double.isNaN(v)).sorted().toArray();
        int n = sorted.length;
        return n == 0 ? Double.NaN : (sorted[(n - 1) / 2] + sorted[n / 2]) / 2;
    }
}
