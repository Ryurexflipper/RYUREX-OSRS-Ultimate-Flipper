package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Model.Point;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;

/**
 * Puts the wiki's traded volumes on prices that come without them: those of the server and the saved ones.
 * The total of each wiki period stays exact, only its place within the period is not known.
 */
final class Volumes {
    /** What the wiki sent, and the seconds each of its periods lasts. A wiki time is the start of the period. */
    record Source(List<Point> points, long seconds) {}

    private Volumes() {}

    /**
     * The volume of each period spread evenly over the points in it. Finest source first; a coarser one is used for the
     * time before. A period in which the points have a hole becomes a point without prices. Points must be oldest first.
     */
    static List<Point> spread(List<Point> points, List<Source> sources) {
        List<Point> result = new ArrayList<>(points);
        if (points.isEmpty()) {
            return result;
        }
        long first = points.get(0).time(), last = points.get(points.size() - 1).time(), before = Long.MAX_VALUE;
        List<Source> used = sources.stream().filter(s -> !s.points.isEmpty()).toList();
        for (int s = 0; s < used.size(); s++) {
            Source source = used.get(s);
            long start = source.points.get(0).time();
            if (s + 1 < used.size()) {  // from a whole period of the next source on, so nothing counts twice
                long next = used.get(s + 1).seconds;
                start = (start + next - 1) / next * next;
            }
            int at = 0;
            for (Point period : source.points) {
                long from = period.time(), to = from + source.seconds;
                if (from < start || to > before || to <= first || from > last) {
                    continue;
                }
                while (at < points.size() && points.get(at).time() < from) {
                    at++;
                }
                int end = at;
                while (end < points.size() && points.get(end).time() < to) {
                    end++;
                }
                if (at == end && period.volume() > 0 && from > first) {
                    result.add(new Point(from, 0, 0, period.sellVolume(), period.buyVolume()));
                }
                for (int i = at, n = end - at; i < end; i++) {
                    result.set(i, with(points.get(i), share(period.sellVolume(), i - at, n), share(period.buyVolume(), i - at, n)));
                }
                at = end;
            }
            before = Math.min(before, start);
        }
        result.sort(Comparator.comparingLong(Point::time));
        return Collections.unmodifiableList(result);
    }

    /** The volume of each period on its first point: for points at all kinds of distances, where shares would mislead. */
    static List<Point> perPeriod(List<Point> points, Source source) {
        List<Point> result = new ArrayList<>(points);
        int at = 0;
        for (Point period : source.points) {
            while (at < points.size() && points.get(at).time() < period.time()) {
                at++;
            }
            for (int i = at; at < points.size() && points.get(at).time() < period.time() + source.seconds; at++) {
                result.set(at, with(points.get(at), at == i ? period.sellVolume() : 0, at == i ? period.buyVolume() : 0));
            }
        }
        return Collections.unmodifiableList(result);
    }

    /** Part i of n of a volume; all parts together are exactly the volume. */
    private static long share(long volume, long i, long n) {
        return volume * (i + 1) / n - volume * i / n;
    }

    private static Point with(Point p, long sold, long bought) {
        return new Point(p.time(), p.high(), p.low(), sold, bought);
    }
}
