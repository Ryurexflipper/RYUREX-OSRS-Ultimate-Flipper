package bond.ryurexflipper.gui.ui;

/** Which part of the time axis is on screen. It never leaves the data and never gets smaller than a few points. */
final class TimeView {
    private double from, to, first, last, least = 1;
    private boolean filled;

    double from() { return from; }
    double to() { return to; }

    /** Everything is on screen. */
    boolean full() { return from <= first && to >= last; }

    /** Forgets the view: the next data is shown completely. */
    void clear() { filled = false; }

    /** New data. A zoomed view stays where it is, or moves along when it was at the newest prices. */
    void data(double first, double last, double least) {
        boolean all = !filled || full(), newest = to >= this.last;
        this.first = first;
        this.last = Math.max(first + 1, last);
        this.least = Math.min(Math.max(1, least), this.last - first);
        filled = true;
        if (all) {
            reset();
        } else {
            place(newest ? this.last - (to - from) : from, to - from);
        }
    }

    void reset() {
        from = first;
        to = last;
    }

    /** Below 1 zooms in, above 1 out. The moment at this part of the width (0 to 1) keeps its place. */
    void zoom(double factor, double at) {
        double span = Math.max(least, Math.min(last - first, (to - from) * factor));
        double fixed = from + (to - from) * Math.max(0, Math.min(1, at));
        place(fixed - span * Math.max(0, Math.min(1, at)), span);
    }

    /** Puts the left edge at this moment, as far as the data allows. */
    void move(double start) { place(start, to - from); }

    void copy(TimeView other) {
        from = other.from;
        to = other.to;
        first = other.first;
        last = other.last;
        least = other.least;
        filled = other.filled;
    }

    private void place(double start, double span) {
        double width = Math.max(least, Math.min(last - first, span));
        from = Math.max(first, Math.min(last - width, start));
        to = Math.min(last, from + width);
    }
}
