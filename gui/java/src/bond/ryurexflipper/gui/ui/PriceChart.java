package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.ChartStyle;
import bond.ryurexflipper.gui.core.Indicators;
import bond.ryurexflipper.gui.core.Model.Point;
import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.Cursor;
import java.awt.Dimension;
import java.awt.FontMetrics;
import java.awt.Graphics;
import java.awt.GradientPaint;
import java.awt.Graphics2D;
import java.awt.Rectangle;
import java.awt.RenderingHints;
import java.awt.event.ActionEvent;
import java.awt.event.MouseAdapter;
import java.awt.event.MouseEvent;
import java.awt.event.MouseWheelEvent;
import java.awt.geom.Ellipse2D;
import java.awt.geom.Line2D;
import java.awt.geom.Path2D;
import java.awt.geom.Rectangle2D;
import java.awt.geom.RoundRectangle2D;
import java.awt.image.BufferedImage;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.function.ToLongFunction;
import javax.swing.AbstractAction;
import javax.swing.JCheckBoxMenuItem;
import javax.swing.JColorChooser;
import javax.swing.JComponent;
import javax.swing.JPopupMenu;
import javax.swing.KeyStroke;
import javax.swing.SwingUtilities;

/**
 * Buy and sell price lines as on the website: prices on the right, dashed lines at the lowest buy and the highest sell,
 * and the prices of the moment under the mouse (or the latest) above. Traded volume is below, when there is any.
 * The indicators that are on are drawn over the prices and in panes between prices and volume.
 * The lines are drawn once into an image, so moving the mouse stays smooth with thousands of points.
 * Drag to move through time, turn the wheel to zoom; prices, lines and volume follow what is on screen.
 * A rare extreme price does not flatten the rest: it falls off the scale and gets a small arrow at the edge.
 * Drag the line above the volume to give it more or less room.
 */
final class PriceChart extends JComponent {
    // pixels at the factor of now, see sizes()
    private static int LEFT, TOP, BOTTOM, GAP, LABEL;
    private static final long DAY = 86_400;
    /** The line that can be dragged: this far below the prices, caught this far above and below it. */
    private static int HANDLE, CATCH, LEAST_PRICES, LEAST_VOLUME;

    static {
        sizes();
        Scaling.onChange(PriceChart::sizes);
    }

    private static void sizes() {
        LEFT = Scaling.px(8);
        TOP = Scaling.px(46);
        BOTTOM = Scaling.px(22);
        GAP = Scaling.px(26);
        LABEL = Scaling.px(18);
        HANDLE = Scaling.px(5);
        CATCH = Scaling.px(3);
        LEAST_PRICES = Scaling.px(80);
        LEAST_VOLUME = Scaling.px(12);
    }
    /** Minutes between two times on the axis when a day or two at most is on screen. */
    private static final int[] MINUTES = {1, 2, 5, 10, 15, 30, 60, 120, 240, 360, 720, 1440};
    /** Days between two dates on the time axis. */
    private static final int[] DAYS = {1, 2, 3, 7, 14, 30, 61, 91, 182, 365, 730};
    /** A break in the line: this many times the usual step around it, and at least half an hour. */
    private static final int GAP_STEPS = 6, GAP_SECONDS = 1800, AROUND = 8;

    /**
     * Where the last drawing put things; the crosshair needs the same numbers. top: where the prices begin;
     * stackBottom: below the last pane, where the line above the volume is.
     */
    private record Scale(double from, double to, int top, int priceBottom, int panes, int stackBottom, int volumeBottom) {}

    /** The points on screen, and the outer prices among them. 0 or Long.MAX_VALUE: no such price. */
    record Visible(int first, int last, long min, long max, long lowestBuy, long highestSell, long maxVolume) {}

    private List<Point> points = List.of();
    /** Everything loaded, also points without a price: the indicators are worked out over these, as on the website. */
    private List<Point> loaded = List.of();
    /** gapBefore[i]: data is missing between points i-1 and i. */
    private boolean[] gapBefore = new boolean[0];
    private String message = "Select an item";
    /** The price of this moment, or 0 when it is not known. */
    private long live;
    private boolean withYear;
    private int hover = -1;
    private int mouseAt = -1;
    private BufferedImage picture;
    private String pictureOf = "";
    private Scale scale;
    private final TimeView view = new TimeView();
    private final DrawingBoard board;
    private final DrawingLayer layer;
    private final List<Runnable> listeners = new ArrayList<>();
    private final Runnable boardListener = this::changed;
    private final ChartStyle style = ChartStyle.shared();
    private final Runnable styleListener = this::repaint;
    private final ChartIndicators extra = new ChartIndicators(style);
    /** Opens the larger window; null in that window itself. */
    private Runnable larger;
    /** While the volume is resized: how far below the line the mouse took it. */
    private int grabbed = Integer.MIN_VALUE;
    /** While the chart is dragged: where the mouse went down and what was at the left edge then. */
    private double dragX = Double.NaN, dragFrom;
    /** Room on the right for the prices. */
    private int axis = 64;

    PriceChart() {
        this(new DrawingBoard(null));
    }

    PriceChart(DrawingBoard board) {
        this.board = board;
        layer = new DrawingLayer(new DrawingLayer.Plane() {
            @Override public double x(double time) { return PriceChart.this.x(time); }
            @Override public double y(double price) { return scale == null ? 0 : PriceChart.this.y(price); }
            @Override public long time(double x) {
                return Math.round(view.from() + (x - LEFT) / Math.max(1, getWidth() - LEFT - axis) * (view.to() - view.from()));
            }
            @Override public double price(double y) {
                return scale == null ? 1 : Math.max(1, scale.from + (scale.priceBottom - y) / Math.max(1, scale.priceBottom - scale.top) * (scale.to - scale.from));
            }
            @Override public Rectangle plot() {
                int top = scale == null ? TOP : scale.top;
                return new Rectangle(LEFT, top, Math.max(1, getWidth() - LEFT - axis), scale == null ? 1 : Math.max(1, scale.priceBottom - top));
            }
            @Override public String itemName() { return extra.name(); }
        }, board, this::changed);
        board.onChange(boardListener);
        setPreferredSize(new Dimension(420, 320));
        setMinimumSize(new Dimension(200, 230));
        setFocusable(true);
        MouseAdapter mouse = new MouseAdapter() {
            @Override public void mousePressed(MouseEvent e) { press(e); popup(e); }
            @Override public void mouseDragged(MouseEvent e) { drag(e); }
            @Override public void mouseReleased(MouseEvent e) { release(e); popup(e); }
            @Override public void mouseMoved(MouseEvent e) {
                if (layer.unfinished()) {
                    layer.drag(inside(e.getPoint()));
                }
                point(e.getPoint());
                setHover(e.getX());
            }
            @Override public void mouseExited(MouseEvent e) { mouseAt = -1; hover = -1; repaint(); }
            @Override public void mouseClicked(MouseEvent e) {
                if (e.getClickCount() != 2 || e.getButton() != MouseEvent.BUTTON1) {
                    return;
                }
                if (onHandle(e.getPoint())) {
                    style.volumeShare(ChartStyle.USUAL_SHARE, true);
                } else if (!layer.unfinished() && !layer.over(e.getPoint())) {
                    resetView();
                }
            }
            @Override public void mouseWheelMoved(MouseWheelEvent e) { wheel(e); }
        };
        addMouseListener(mouse);
        addMouseMotionListener(mouse);
        addMouseWheelListener(mouse);  // also keeps the wheel from scrolling the panel around the chart
        bind("DELETE", board::deleteSelected);
        bind("BACK_SPACE", board::deleteSelected);
        bind("control Z", board::undo);
        bind("ESCAPE", layer::escape);
        bind("LEFT", () -> moveView(-0.15));
        bind("RIGHT", () -> moveView(0.15));
        for (String key : new String[] {"PLUS", "EQUALS", "ADD"}) {
            bind(key, () -> zoom(1 / 1.4, 0.5));
        }
        bind("MINUS", () -> zoom(1.4, 0.5));
        bind("SUBTRACT", () -> zoom(1.4, 0.5));
        bind("HOME", this::resetView);
    }

    private void bind(String key, Runnable action) {
        getInputMap(WHEN_FOCUSED).put(KeyStroke.getKeyStroke(key), key);
        getActionMap().put(key, new AbstractAction() {
            @Override public void actionPerformed(ActionEvent e) { action.run(); }
        });
    }

    // ---- moving, zooming and drawing ----

    DrawingBoard board() { return board; }
    Runnable boardListener() { return boardListener; }
    DrawingLayer.Tool tool() { return layer.tool(); }
    boolean hasData() { return points.size() >= 2; }
    boolean zoomed() { return hasData() && !view.full(); }
    ChartIndicators indicators() { return extra; }
    /** Where the prices are drawn, for tests. */
    Rectangle pricePlot() { return new Rectangle(LEFT, scale.top, Math.max(1, getWidth() - LEFT - axis), scale.priceBottom - scale.top); }
    /** The item's name, for the tax on its net margin. */
    void itemName(String name) {
        extra.name(name);
        picture = null;
        repaint();
    }
    /** The price of this moment, for the dashed line; 0: none. */
    void live(long price) {
        if (live != price) {
            live = price;
            picture = null;
            repaint();
        }
    }

    void onLarger(Runnable open) { larger = open; }

    void chooseColours() {
        ColourDialog.show(this, board);
    }

    @Override public void addNotify() {
        super.addNotify();
        style.onChange(styleListener);
    }

    @Override public void removeNotify() {  // also when its window closes
        style.removeListener(styleListener);
        super.removeNotify();
    }

    /** Called when the tool, the view or a drawing changed. */
    void onState(Runnable listener) { listeners.add(listener); }

    void tool(DrawingLayer.Tool tool) {
        layer.tool(tool);
        setCursor(Cursor.getPredefinedCursor(tool == DrawingLayer.Tool.MOVE ? Cursor.DEFAULT_CURSOR : Cursor.CROSSHAIR_CURSOR));
    }

    void resetView() {
        if (hasData()) {
            view.reset();
            viewChanged();
        }
    }

    void zoom(double factor, double at) {
        if (hasData()) {
            view.zoom(factor, at);
            viewChanged();
        }
    }

    /** To the right by this part of what is on screen. */
    void moveView(double part) {
        if (hasData()) {
            view.move(view.from() + part * (view.to() - view.from()));
            viewChanged();
        }
    }

    private void viewChanged() {
        picture = null;
        if (mouseAt >= 0) {
            setHover(mouseAt);
        }
        changed();
    }

    private void changed() {
        repaint();
        listeners.forEach(Runnable::run);
    }

    void chooseIndicators() {
        IndicatorPopup.show(this);
    }

    /** The same data and view as another chart, for the larger window. */
    void copy(PriceChart other) {
        itemName(other.extra.name());
        live(other.live);
        if (other.points.isEmpty()) {
            showMessage(other.message);
        } else {
            showPoints(other.loaded);
            view.copy(other.view);
            viewChanged();
        }
    }

    /** The nearest spot among the prices. */
    private java.awt.Point inside(java.awt.Point p) {
        int bottom = scale == null ? getHeight() : scale.priceBottom;
        int top = scale == null ? TOP : scale.top;
        return new java.awt.Point(Math.max(LEFT, Math.min(getWidth() - axis, p.x)), Math.max(top, Math.min(bottom, p.y)));
    }

    private boolean onPrices(java.awt.Point p) {
        return scale != null && inside(p).equals(p);
    }

    private void press(MouseEvent e) {
        requestFocusInWindow();
        if (e.getButton() != MouseEvent.BUTTON1 || scale == null) {
            return;
        }
        if (onHandle(e.getPoint())) {
            grabbed = e.getY() - handle();
            return;
        }
        if (onPrices(e.getPoint()) && layer.press(e.getPoint())) {
            return;
        }
        if (layer.tool() == DrawingLayer.Tool.MOVE && e.getX() <= getWidth() - axis) {
            dragX = e.getX();
            dragFrom = view.from();
        }
    }

    private void drag(MouseEvent e) {
        if (!SwingUtilities.isLeftMouseButton(e) || scale == null) {
            return;
        }
        if (grabbed != Integer.MIN_VALUE) {
            int usable = Math.max(1, getHeight() - scale.top - BOTTOM);
            int wanted = scale.volumeBottom - GAP - (e.getY() - grabbed - HANDLE);
            style.volumeShare((double) volumeHeight(getHeight(), (double) wanted / usable, scale.top, scale.panes) / usable, false);
            repaint();
        } else if (Double.isNaN(dragX)) {
            layer.drag(inside(e.getPoint()));
            setHover(e.getX());
        } else if (!view.full()) {
            setCursor(Cursor.getPredefinedCursor(Cursor.MOVE_CURSOR));
            view.move(dragFrom - (e.getX() - dragX) / Math.max(1, getWidth() - LEFT - axis) * (view.to() - view.from()));
            mouseAt = e.getX();
            viewChanged();
        }
    }

    private void release(MouseEvent e) {
        if (e.getButton() == MouseEvent.BUTTON1) {
            if (grabbed != Integer.MIN_VALUE) {
                grabbed = Integer.MIN_VALUE;
                style.volumeShare(style.volumeShare(), true);
            } else if (Double.isNaN(dragX)) {
                layer.release(inside(e.getPoint()));
            }
            dragX = Double.NaN;
            point(e.getPoint());
        }
    }

    private void popup(MouseEvent e) {
        boolean busy = (e.getModifiersEx() & MouseEvent.BUTTON1_DOWN_MASK) != 0;
        if (e.isPopupTrigger() && !busy && e.getButton() != MouseEvent.BUTTON1) {
            menu(e.getPoint()).show(this, e.getX(), e.getY());
        }
    }

    /** The menu of a right click here; a drawing under the mouse is selected first. */
    JPopupMenu menu(java.awt.Point at) {
        JPopupMenu menu = new JPopupMenu();
        if (larger != null) {
            App.menuItem(menu, "Open larger chart", larger);
        }
        App.menuItem(menu, "Indicators...", this::chooseIndicators);
        App.menuItem(menu, "Colours...", this::chooseColours);
        App.menuItem(menu, "Show whole period", this::resetView).setEnabled(zoomed());
        JCheckBoxMenuItem whole = new JCheckBoxMenuItem("Show price spikes in full", style.wholeSpikes());
        whole.addActionListener(e -> style.wholeSpikes(whole.isSelected()));
        menu.add(whole);
        int on = onPrices(at) && !layer.unfinished() ? layer.drawingAt(at) : -1;
        if (on >= 0) {
            board.select(on);
            menu.addSeparator();
            App.menuItem(menu, "Colour of this drawing...", () -> {
                Integer now = board.drawings().size() > on ? board.drawings().get(on).color() : null;
                Color picked = JColorChooser.showDialog(this, "Colour of this drawing", now == null ? DrawingLayer.color() : new Color(now));
                if (picked != null) {
                    board.select(on);
                    board.recolor(picked.getRGB() & 0xffffff);
                }
            });
            App.menuItem(menu, "Delete drawing", () -> {
                board.select(on);
                board.deleteSelected();
            });
        }
        return menu;
    }

    /** The volume's height: the chosen part of the room, but the prices keep theirs. */
    static int volumeHeight(int height, double share) {
        return volumeHeight(height, share, TOP, 0);
    }

    private static int volumeHeight(int height, double share, int top, int panes) {
        int usable = height - top - BOTTOM;
        int wanted = (int) Math.round(usable * ChartStyle.clamp(share));
        return Math.max(LEAST_VOLUME, Math.min(wanted, usable - GAP - LEAST_PRICES - panes * ChartIndicators.PANE));
    }

    /** The height of the line between prices and volume, or -1 without volume. */
    int handle() {
        return scale == null || scale.volumeBottom == scale.stackBottom ? -1 : scale.stackBottom + HANDLE;
    }

    private boolean onHandle(java.awt.Point at) {
        int y = handle();
        return y >= 0 && Math.abs(at.y - y) <= CATCH && at.x >= LEFT && at.x <= getWidth() - axis;
    }

    private void wheel(MouseWheelEvent e) {
        if (!hasData() || !Double.isNaN(dragX) || grabbed != Integer.MIN_VALUE) {
            return;
        }
        double turns = Math.max(-5, Math.min(5, e.getPreciseWheelRotation()));
        if (e.isShiftDown()) {  // sideways on a touchpad
            moveView(turns * 0.1);
        } else {
            zoom(Math.pow(1.2, turns), (e.getX() - LEFT) / (double) Math.max(1, getWidth() - LEFT - axis));
        }
    }

    /** The cursor tells what a press would do here. */
    private void point(java.awt.Point at) {
        if (onHandle(at)) {
            setCursor(Cursor.getPredefinedCursor(Cursor.N_RESIZE_CURSOR));
            return;
        }
        boolean on = onPrices(at);
        setCursor(Cursor.getPredefinedCursor(on && layer.tool() != DrawingLayer.Tool.MOVE ? Cursor.CROSSHAIR_CURSOR
                : on && layer.over(at) ? Cursor.HAND_CURSOR : Cursor.DEFAULT_CURSOR));
    }

    void showMessage(String text) {
        points = List.of();
        loaded = List.of();
        extra.data(loaded, points, new boolean[0]);
        message = text;
        view.clear();
        layer.drop();
        dragX = Double.NaN;
        grabbed = Integer.MIN_VALUE;
        hover = -1;
        mouseAt = -1;
        picture = null;
        changed();
    }

    void showPoints(List<Point> data) {
        loaded = Indicators.clean(data);
        points = loaded.stream().filter(p -> p.high() > 0 || p.low() > 0).toList();
        message = points.size() < 2 ? "Not enough trades in this period" : "";
        gapBefore = gaps(points);
        extra.data(loaded, points, gapBefore);
        if (points.size() >= 2) {
            long first = points.get(0).time(), last = points.get(points.size() - 1).time();
            withYear = last - first > 365 * 86_400L || year(first) != year(last);
            view.data(first, last, 8.0 * Math.max(60, median(points, 1, points.size() - 1)));
        }
        picture = null;
        hover = -1;
        if (mouseAt >= 0) {
            setHover(mouseAt);  // a reload keeps the crosshair where the mouse is
        }
        changed();
    }

    /**
     * Saved history mixes daily, hourly and minute prices, so "the usual step" is taken from the neighbours:
     * a jump is a gap only when it is long compared with the steps both before and after it.
     */
    static boolean[] gaps(List<Point> p) {
        boolean[] gap = new boolean[p.size()];
        for (int i = 1; i < p.size(); i++) {
            long step = p.get(i).time() - p.get(i - 1).time();
            if (step > GAP_SECONDS) {
                long usual = Math.max(median(p, i - AROUND, i - 1), median(p, i + 1, i + AROUND));
                gap[i] = step > Math.max(GAP_SECONDS, usual * GAP_STEPS);
            }
        }
        return gap;
    }

    /** The middle step among those ending at points from..to, or 0 when there are none. */
    private static long median(List<Point> p, int from, int to) {
        int a = Math.max(1, from), b = Math.min(p.size() - 1, to);
        if (a > b) {
            return 0;
        }
        long[] steps = new long[b - a + 1];
        for (int i = a; i <= b; i++) {
            steps[i - a] = p.get(i).time() - p.get(i - 1).time();
        }
        Arrays.sort(steps);
        return steps[steps.length / 2];
    }

    private void setHover(int mouseX) {
        mouseAt = mouseX;
        hover = -1;
        if (points.size() >= 2) {
            Visible on = visible(points, view.from(), view.to());
            int low = on.first, high = on.last;
            while (high - low > 1) {
                int middle = (low + high) / 2;
                if (x(points.get(middle)) < mouseX) {
                    low = middle;
                } else {
                    high = middle;
                }
            }
            hover = mouseX - x(points.get(low)) < x(points.get(high)) - mouseX ? low : high;
            if (points.get(hover).time() < view.from() || points.get(hover).time() > view.to()) {
                hover = -1;  // nothing was traded in the part on screen
            }
        }
        repaint();
    }

    /**
     * What lies between two moments. first and last are the points at or just outside the edges, so that lines run on
     * to the edge; the prices are of the points inside, or of those neighbours when nothing was traded in between.
     */
    static Visible visible(List<Point> points, double from, double to) {
        int first = 0, last = points.size() - 1;
        for (int low = 0, high = last; low <= high;) {  // the last point at or before the left edge
            int middle = (low + high) / 2;
            if (points.get(middle).time() <= from) {
                first = middle;
                low = middle + 1;
            } else {
                high = middle - 1;
            }
        }
        for (int low = first, high = last; low <= high;) {  // the first point at or after the right edge
            int middle = (low + high) / 2;
            if (points.get(middle).time() >= to) {
                last = middle;
                high = middle - 1;
            } else {
                low = middle + 1;
            }
        }
        for (boolean all : new boolean[] {false, true}) {
            long min = Long.MAX_VALUE, max = 0, volume = 0, lowestBuy = Long.MAX_VALUE, highestSell = 0;
            for (int i = first; i <= last; i++) {
                Point p = points.get(i);
                if (all || p.time() >= from && p.time() <= to) {
                    if (p.low() > 0) {
                        min = Math.min(min, p.low());
                        max = Math.max(max, p.low());
                        lowestBuy = Math.min(lowestBuy, p.low());
                    }
                    if (p.high() > 0) {
                        min = Math.min(min, p.high());
                        max = Math.max(max, p.high());
                        highestSell = Math.max(highestSell, p.high());
                    }
                    volume = Math.max(volume, p.volume());
                }
            }
            if (max > 0) {
                return new Visible(first, last, min, max, lowestBuy, highestSell, volume);
            }
        }
        return new Visible(first, last, 1, 1, Long.MAX_VALUE, 0, 0);
    }

    /**
     * The lowest and highest price the scale needs. One odd sale far away would flatten everything else, so prices
     * are left out when they are few (2% on each side) and far beyond the others, and only when that at least
     * doubles the size of the rest. Two in a row at the end of a line are no accident but a new price, and stay.
     */
    static long[] fitted(List<Point> points, Visible on, double from, double to) {
        long[] all = new long[2 * (on.last - on.first + 1)];
        long[][] ends = new long[2][2];  // the last two prices of the buy and of the sell line
        int count = 0;
        for (int i = on.first; i <= on.last; i++) {
            Point p = points.get(i);
            if (p.time() < from || p.time() > to) {
                continue;
            }
            for (int side = 0; side < 2; side++) {
                long price = side == 0 ? p.low() : p.high();
                if (price > 0) {
                    all[count++] = price;
                    ends[side][0] = ends[side][1];
                    ends[side][1] = price;
                }
            }
        }
        long[] whole = {on.min, on.max};
        if (count < 20) {
            return whole;  // too few to say what is usual
        }
        Arrays.sort(all, 0, count);
        int few = Math.max(2, count / 50);
        double low = all[few], high = all[count - 1 - few];
        double far = 1.5 * Math.max(high - low, all[count / 2] * 0.01);
        long min = Long.MAX_VALUE, max = 0;
        for (int i = 0; i < count; i++) {
            if (all[i] >= low - far && all[i] <= high + far) {
                min = Math.min(min, all[i]);
                max = Math.max(max, all[i]);
            }
        }
        for (long[] end : ends) {
            if (end[0] > 0 && (Math.min(end[0], end[1]) > high + far || Math.max(end[0], end[1]) < low - far)) {
                min = Math.min(min, Math.min(end[0], end[1]));
                max = Math.max(max, Math.max(end[0], end[1]));
            }
        }
        return on.max - on.min >= 2 * Math.max(max - min, 1) ? new long[] {min, max} : whole;
    }

    /** The outer prices of the scale in the last drawing, for tests. */
    double[] shownPrices() { return new double[] {scale.from, scale.to}; }

    private double x(Point p) {
        return x((double) p.time());
    }

    double x(double time) {
        return LEFT + (time - view.from()) / Math.max(1, view.to() - view.from()) * (getWidth() - LEFT - axis);
    }

    @Override protected void paintComponent(Graphics graphics) {
        Graphics2D g = (Graphics2D) graphics.create();
        double pixels = Math.max(1, g.getTransform().getScaleX());  // sharp at 150% scaling too
        String wanted = getWidth() + "x" + getHeight() + "@" + pixels + Theme.chart() + Theme.grid()
                + buy() + sell() + style.version() + " " + Scaling.percent();
        if (picture == null || !wanted.equals(pictureOf)) {
            picture = new BufferedImage(Math.max(1, (int) Math.ceil(getWidth() * pixels)),
                    Math.max(1, (int) Math.ceil(getHeight() * pixels)), BufferedImage.TYPE_INT_RGB);
            pictureOf = wanted;
            Graphics2D into = picture.createGraphics();
            into.scale(pixels, pixels);
            prepare(into);
            paintData(into);
            into.dispose();
        }
        Graphics2D image = (Graphics2D) g.create();
        image.scale(1 / pixels, 1 / pixels);
        image.drawImage(picture, 0, 0, null);
        image.dispose();
        if (scale != null) {
            prepare(g);
            layer.paint(g);
            boolean hovering = hover >= 0 && hover < points.size() && Double.isNaN(dragX);
            Point p = points.get(hovering ? hover : points.size() - 1);
            paintReadout(g, g.getFontMetrics(), p, hovering);
            extra.paintReadout(g, LEFT, Scaling.px(32) + ChartIndicators.ROW, hovering ? hover : -1);
            extra.paintPaneTitles(g, LEFT, scale.priceBottom, scale.panes, hovering ? hover : -1);
            if (hovering) {
                paintHover(g, p);
            }
        }
        g.dispose();
    }

    private void prepare(Graphics2D g) {
        g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
        g.setRenderingHint(RenderingHints.KEY_STROKE_CONTROL, RenderingHints.VALUE_STROKE_PURE);
        g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING, RenderingHints.VALUE_TEXT_ANTIALIAS_ON);
        g.setFont(getFont().deriveFont(getFont().getSize2D() - 1f));
    }

    private void paintData(Graphics2D g) {
        g.setColor(Theme.chart());
        g.fillRect(0, 0, getWidth(), getHeight());
        FontMetrics fm = g.getFontMetrics();
        scale = null;
        if (points.size() < 2) {
            g.setColor(Theme.chartText());
            g.drawString(message, (getWidth() - fm.stringWidth(message)) / 2, getHeight() / 2);
            return;
        }
        extra.calculate();
        Visible on = visible(points, view.from(), view.to());
        long[] fitted = style.wholeSpikes() ? new long[] {on.min, on.max} : fitted(points, on, view.from(), view.to());
        long min = fitted[0], max = fitted[1], maxVolume = style.shows(Indicators.Kind.VOLUME) ? on.maxVolume : 0, lowestBuy = on.lowestBuy, highestSell = on.highestSell;
        int top = TOP + ChartIndicators.ROW * extra.layout(fm, getWidth() - 2 * LEFT, on, view.from(), view.to());
        int volumeBottom = getHeight() - BOTTOM;
        // panes that would leave the prices too little are left out, from the bottom up
        int fit = (volumeBottom - top - (maxVolume == 0 ? 0 : GAP + LEAST_VOLUME) - LEAST_PRICES) / ChartIndicators.PANE;
        int panes = Math.max(0, Math.min(extra.panes(), fit));
        int volumeHeight = maxVolume == 0 ? 0 : volumeHeight(getHeight(), style.volumeShare(), top, panes);
        int volumeTop = volumeBottom - volumeHeight;
        int stackBottom = maxVolume == 0 ? volumeBottom : volumeTop - GAP;
        int priceBottom = stackBottom - panes * ChartIndicators.PANE;

        // room above and below the prices for the names of the two dashed lines
        double plot = Math.max(1, priceBottom - top), room = Math.min(LABEL + Scaling.px(4), plot / 4);
        double[] span = extra.span(on, view.from(), view.to(), min, max);
        boolean showLive = live > 0 && style.shows(Indicators.Kind.LIVE);
        double reach = (max - min) * 0.25;
        if (showLive && live >= min - reach && live <= max + reach) {  // further away it would flatten the price lines
            span[0] = Math.min(span[0], live);
            span[1] = Math.max(span[1], live);
        }
        double perPixel = Math.max(1, span[1] - span[0]) / Math.max(1, plot - 2 * room);
        double from = (span[0] + span[1]) / 2 - plot / 2 * perPixel, to = from + plot * perPixel;
        scale = new Scale(from, to, top, priceBottom, panes, stackBottom, volumeBottom);
        double step = niceStep((to - from) / Math.max(1, Math.min(5, plot / Scaling.px(34))));

        String buyText = lowestBuy == Long.MAX_VALUE ? "" : exact(lowestBuy, step);
        String sellText = highestSell == 0 ? "" : exact(highestSell, step);
        String liveText = showLive ? exact(live, step) : "";
        axis = Math.max(Scaling.px(48), Math.max(fm.stringWidth(liveText), Math.max(fm.stringWidth(buyText), fm.stringWidth(sellText))) + Scaling.px(16));
        double first = Math.ceil(from / step) * step;
        for (double v = first; v <= to; v += step) {
            axis = Math.max(axis, fm.stringWidth(shortGp((long) v, step)) + Scaling.px(16));
        }
        if (panes > 0) {
            axis = Math.max(axis, extra.axisWidth(fm, on, view.from(), view.to()));
        }
        int right = getWidth() - axis;
        // The labels on the axis from the top down, and the middle of each. Labels that would touch move apart.
        List<Label> labels = new ArrayList<>();
        if (!sellText.isEmpty()) {
            labels.add(new Label(highestSell, sellText, highestSell > to ? "highest sell, off the scale" : "highest sell", ChartStyle.Part.SELL));
        }
        if (!buyText.isEmpty()) {
            labels.add(new Label(lowestBuy, buyText, lowestBuy < from ? "lowest buy, off the scale" : "lowest buy", ChartStyle.Part.BUY));
        }
        if (showLive) {
            int place = (!sellText.isEmpty() && highestSell >= live ? 1 : 0) + (!buyText.isEmpty() && lowestBuy > live ? 1 : 0);
            labels.add(place, new Label(live, liveText, live > to ? "live, higher" : live < from ? "live, lower" : "live",
                    ChartStyle.Part.LIVE));
        }
        double[] middles = labels.stream().mapToDouble(l -> Math.max(scale.top, Math.min(scale.priceBottom, y((double) l.price)))).toArray();
        apart(middles, LABEL + Scaling.px(1));
        for (double v = first; v <= to; v += step) {
            double y = y(v);
            g.setColor(Theme.grid());
            g.draw(new Line2D.Double(LEFT, y, right, y));
            if (Arrays.stream(middles).noneMatch(middle -> Math.abs(y - middle) < LABEL)) {
                g.setColor(Theme.chartText());
                g.drawString(shortGp((long) v, step), right + Scaling.px(8), (float) y + fm.getAscent() / 2f - 1);
            }
        }
        paintTimes(g, fm, right);

        if (maxVolume > 0) {
            paintVolumeTitle(g, fm, right, volumeTop - Scaling.px(6), maxVolume);
        }
        double barWidth = Math.max(1, Math.min(Scaling.px(10), (right - LEFT) / Math.max(1, (view.to() - view.from()) / volumeStep(on)) - 1));
        if (maxVolume > 0) {
            g.setColor(Theme.grid());
            g.draw(new Line2D.Double(LEFT, stackBottom + HANDLE, right, stackBottom + HANDLE));
            g.setColor(Theme.axis());
            g.fill(new RoundRectangle2D.Double((LEFT + right) / 2.0 - Scaling.px(14), stackBottom + HANDLE - Scaling.px(1.5f), Scaling.px(28), Scaling.px(3f), 3, 3));
        }
        for (int i = on.first; i <= on.last && maxVolume > 0; i++) {
            Point p = points.get(i);
            if (p.time() >= view.from() && p.time() <= view.to()) {
                // one bar for everything traded: buy volume at the bottom, sell volume on top of it
                double bought = (double) p.buyVolume() / maxVolume * volumeHeight, all = (double) p.volume() / maxVolume * volumeHeight;
                double at = Math.min(right - barWidth, Math.max(LEFT, x(p) - barWidth / 2));
                g.setColor(buyVolume(style));
                g.fill(new Rectangle2D.Double(at, volumeBottom - bought, barWidth, bought));
                g.setColor(sellVolume(style));
                g.fill(new Rectangle2D.Double(at, volumeBottom - all, barWidth, all - bought));
            }
        }
        g.setColor(Theme.axis());
        g.draw(new Line2D.Double(LEFT, volumeBottom, right, volumeBottom));

        Graphics2D lines = (Graphics2D) g.create();
        lines.clipRect(LEFT - 2, top - 2, right - LEFT + 4, priceBottom - top + 4);
        line(lines, Point::high, sell(), on);
        line(lines, Point::low, buy(), on);
        extra.paintLines(lines, this, on, this::y);
        lines.dispose();
        paintSpikes(g, on, Point::high, sell());
        paintSpikes(g, on, Point::low, buy());
        extra.paintZones(g, LEFT, right, top, priceBottom, this::y);
        extra.paintPanes(g, this, on, view.from(), view.to(), LEFT, right, priceBottom, panes);
        if (panes == 0 && extra.panes() > 0) {
            g.setColor(Theme.chartText());
            g.drawString("Hidden, chart too low: " + extra.hidden(0), LEFT + Scaling.px(4), priceBottom - Scaling.px(4));
        }
        for (int i = 0; i < middles.length; i++) {
            Label label = labels.get(i);
            priceLabel(g, fm, right, label, middles[i], close(middles, i, LABEL * 1.6) ? middles[i] + fm.getAscent() / 2.0 - 1 : titleY(fm, label));
        }
    }

    /** The usual time between two bars on screen, in seconds. */
    private double volumeStep(Visible on) {
        long[] steps = new long[on.last - on.first + 1];
        int count = 0;
        long before = -1;
        for (int i = on.first; i <= on.last; i++) {
            if (points.get(i).volume() > 0) {
                if (before >= 0) {
                    steps[count++] = points.get(i).time() - before;
                }
                before = points.get(i).time();
            }
        }
        Arrays.sort(steps, 0, count);
        return count == 0 ? Math.max(1, (view.to() - view.from()) / steps.length) : Math.max(1, steps[count / 4]);  // quiet items skip many
    }

    /** A price with a dashed line and a label on the axis. */
    private record Label(long price, String text, String title, ChartStyle.Part part) {}

    /** Moves the middles, given from the top down, as little as possible so that each is this far below the one before. */
    static void apart(double[] middles, double least) {
        double[] mean = new double[middles.length];  // of each group of touching labels, counted without the distances
        int[] size = new int[middles.length];
        int groups = 0;
        for (int i = 0; i < middles.length; i++) {
            mean[groups] = middles[i] - i * least;
            size[groups++] = 1;
            for (; groups > 1 && mean[groups - 1] < mean[groups - 2]; groups--) {
                int both = size[groups - 2] + size[groups - 1];
                mean[groups - 2] = (mean[groups - 2] * size[groups - 2] + mean[groups - 1] * size[groups - 1]) / both;
                size[groups - 2] = both;
            }
        }
        for (int group = 0, i = 0; group < groups; group++) {
            for (int end = i + size[group]; i < end; i++) {
                middles[i] = mean[group] + i * least;
            }
        }
    }

    /** Whether the label has another one this near: then its name stands right beside it, or it would seem to belong to the other. */
    static boolean close(double[] middles, int i, double near) {
        return i > 0 && middles[i] - middles[i - 1] < near || i < middles.length - 1 && middles[i + 1] - middles[i] < near;
    }

    /** The baseline of a label's name: on the side of its line where no prices are. */
    private double titleY(FontMetrics fm, Label label) {
        double y = y(label.price);
        return switch (label.part) {
            case SELL -> label.price > scale.to ? scale.top + fm.getAscent() : y - Scaling.px(6);
            case BUY -> label.price < scale.from ? scale.priceBottom - Scaling.px(4) : y + fm.getAscent() + Scaling.px(3);
            default -> Math.max(scale.top + fm.getAscent(), Math.min(scale.priceBottom - Scaling.px(4), y - Scaling.px(5)));
        };
    }

    /** A dashed line at one price, its name beside it, and the price itself on the axis. No line for a price off the scale. */
    private void priceLabel(Graphics2D g, FontMetrics fm, int right, Label label, double labelY, double titleY) {
        double y = y(label.price);
        Color color = ChartIndicators.colour(style, label.part);
        String title = label.title, text = label.text;
        g.setColor(color);
        if (y >= scale.top && y <= scale.priceBottom) {
            g.setStroke(new BasicStroke(1f, BasicStroke.CAP_BUTT, BasicStroke.JOIN_MITER, 10f, new float[] {5f, 4f}, 0f));
            g.draw(new Line2D.Double(LEFT, y, right, y));
            g.setStroke(new BasicStroke(1f));
        }
        g.fill(new RoundRectangle2D.Double(right + 1, labelY - LABEL / 2.0, axis - 2, LABEL, Scaling.px(6), Scaling.px(6)));
        boolean picked = label.part == ChartStyle.Part.LIVE || style.colour(ChartStyle.Part.SELL) != null || style.colour(ChartStyle.Part.BUY) != null;
        g.setColor(picked ? Theme.onChosen(color) : Theme.on(color));
        g.drawString(text, right + Scaling.px(8), (float) labelY + fm.getAscent() / 2f - 1);
        g.setColor(Theme.ink());
        g.drawString(title, right - Scaling.px(6) - fm.stringWidth(title), (float) titleY);
    }

    /** A small arrow at the edge above or below which a price fell off the scale. */
    private void paintSpikes(Graphics2D g, Visible on, ToLongFunction<Point> side, Color color) {
        double lastUp = -100, lastDown = -100;
        g.setColor(color);
        for (int i = on.first; i <= on.last; i++) {
            Point p = points.get(i);
            long price = side.applyAsLong(p);
            boolean up = price > scale.to, down = price > 0 && price < scale.from;
            double x = x(p);
            if (!up && !down || p.time() < view.from() || p.time() > view.to() || x - (up ? lastUp : lastDown) < Scaling.px(9)) {
                continue;  // arrows that would touch become one
            }
            double tip = up ? scale.top + 1 : scale.priceBottom - 1, base = up ? tip + Scaling.px(7) : tip - Scaling.px(7);
            Path2D arrow = new Path2D.Double();
            arrow.moveTo(x, tip);
            arrow.lineTo(x - Scaling.px(4.5f), base);
            arrow.lineTo(x + Scaling.px(4.5f), base);
            arrow.closePath();
            g.fill(arrow);
            if (up) {
                lastUp = x;
            } else {
                lastDown = x;
            }
        }
    }

    /** Whole hours for a day or two, midnights for anything longer. */
    private void paintTimes(Graphics2D g, FontMetrics fm, int right) {
        long first = Math.round(view.from()), last = Math.round(view.to());
        ZoneId zone = ZoneId.systemDefault();
        boolean hours = last - first <= 2 * DAY;
        DateTimeFormatter format = format(hours ? "HH:mm" : withYear ? "d MMM yyyy" : "d MMM");
        double most = Math.max(1, (right - LEFT) / (fm.stringWidth(time(last, format)) + (double) Scaling.px(28)));
        LocalDate day = Instant.ofEpochSecond(first).atZone(zone).toLocalDate();
        g.setColor(Theme.chartText());
        if (hours) {
            int i = 0;
            while (i < MINUTES.length - 1 && (last - first) / 60.0 / MINUTES[i] > most) {
                i++;
            }
            for (long t = day.atStartOfDay(zone).toEpochSecond(), step = MINUTES[i] * 60L; t <= last; t += step) {
                boolean midnight = Instant.ofEpochSecond(t).atZone(zone).toLocalTime().toSecondOfDay() == 0;
                timeLabel(g, fm, right, first, last, t, midnight ? format("d MMM") : format);
            }
        } else {
            int i = 0;
            while (i < DAYS.length - 1 && (last - first) / (double) DAY / DAYS[i] > most) {
                i++;
            }
            for (long t; (t = day.atStartOfDay(zone).toEpochSecond()) <= last; day = day.plusDays(DAYS[i])) {
                timeLabel(g, fm, right, first, last, t, format);
            }
        }
    }

    private void timeLabel(Graphics2D g, FontMetrics fm, int right, long first, long last, long t, DateTimeFormatter format) {
        String label = time(t, format);
        double width = fm.stringWidth(label), x = LEFT + (double) (t - first) / Math.max(1, last - first) * (right - LEFT);
        if (t >= first && x - width / 2 >= 0 && x + width / 2 <= right + axis / 2.0) {
            g.drawString(label, (float) (x - width / 2), getHeight() - Scaling.px(6));
        }
    }

    /**
     * One side of the prices, broken where data is missing. Points that share a pixel column are reduced to the
     * first, lowest, highest and last, which looks the same and draws much faster.
     */
    private void line(Graphics2D g, ToLongFunction<Point> side, Color color, Visible on) {
        Path2D path = new Path2D.Double(), area = new Path2D.Double();
        g.setColor(color);
        boolean broken = true;
        double column = -1, lastX = 0, startX = 0;
        long low = 0, high = 0, last = 0;
        int inSegment = 0;
        for (int i = on.first, stop = on.last + 1; i <= stop; i++) {
            boolean end = i == stop || gapBefore[i];
            long v = i == stop ? 0 : side.applyAsLong(points.get(i));
            double px = i == stop ? 0 : Math.floor(x(points.get(i)));
            if (column >= 0 && (end || v > 0 && px != column)) {
                path.lineTo(lastX, y(low));
                path.lineTo(lastX, y(high));
                path.lineTo(lastX, y(last));
                area.lineTo(lastX, y(last));
                column = -1;
            }
            if (end) {
                if (inSegment == 1) {  // a lone price has no line: show it as a dot
                    double dot = Scaling.px(2f);
                    g.fill(new Ellipse2D.Double(lastX - dot, y(last) - dot, 2 * dot, 2 * dot));
                }
                if (inSegment > 0) {
                    area.lineTo(lastX, scale.priceBottom);
                    area.lineTo(startX, scale.priceBottom);
                    area.closePath();
                }
                broken = true;
                inSegment = 0;
            }
            if (v <= 0) {
                continue;
            }
            inSegment++;
            if (px != column) {
                lastX = x(points.get(i));
                if (broken) {
                    path.moveTo(lastX, y(v));
                    area.moveTo(lastX, y(v));
                    startX = lastX;
                    broken = false;
                } else {
                    path.lineTo(lastX, y(v));
                    area.lineTo(lastX, y(v));
                }
                column = px;
                low = high = v;
            } else {
                low = Math.min(low, v);
                high = Math.max(high, v);
            }
            last = v;
        }
        g.setPaint(new GradientPaint(0, scale.top, new Color(color.getRed(), color.getGreen(), color.getBlue(), 38), 0,
                scale.priceBottom, new Color(color.getRed(), color.getGreen(), color.getBlue(), 0)));
        g.fill(area);
        g.setColor(color);
        g.setStroke(new BasicStroke(1.6f, BasicStroke.CAP_ROUND, BasicStroke.JOIN_ROUND));
        g.draw(path);
    }

    private double y(double value) {
        return scale.priceBottom - (value - scale.from) / (scale.to - scale.from) * (scale.priceBottom - scale.top);
    }

    /** Two lines above the chart: which colour is what with its price, then the moment and the volume. */
    private void paintReadout(Graphics2D g, FontMetrics fm, Point p, boolean hovering) {
        String sell = "Sell (high)  ", buy = "Buy (low)  ";
        String sellPrice = p.high() > 0 ? Fmt.gp(p.high()) : "no trades", buyPrice = p.low() > 0 ? Fmt.gp(p.low()) : "no trades";
        if (LEFT + 2 * Scaling.px(22) + Scaling.px(18) + fm.stringWidth(sell + buy + sellPrice + buyPrice) > getWidth()) {
            sell = "Sell  ";
            buy = "Buy  ";
        }
        int next = legend(g, fm, LEFT, sell, sellPrice, sell());
        legend(g, fm, next + Scaling.px(18), buy, buyPrice, buy());
        g.setColor(Theme.chartText());
        String when = time(p.time(), format(withYear ? "d MMM yyyy HH:mm" : "d MMM HH:mm"));
        String text = (hovering ? "" : "Latest, ") + when;
        if (p.volume() > 0 && style.shows(Indicators.Kind.VOLUME)) {
            String split = text + "   Sell volume " + Fmt.gp(p.sellVolume()) + "   Buy volume " + Fmt.gp(p.buyVolume());
            text = LEFT + fm.stringWidth(split) <= getWidth() ? split
                    : text + "   Sold " + shortGp(p.sellVolume(), 0) + "   Bought " + shortGp(p.buyVolume(), 0);
        }
        g.drawString(text, LEFT, Scaling.px(32));
    }

    /** What the bars are, with their two colours when there is room. */
    private void paintVolumeTitle(Graphics2D g, FontMetrics fm, int right, int y, long most) {
        String title = "Volume traded, highest " + shortGp(most, 0), sell = "Sell", buy = "Buy";
        g.setColor(Theme.chartText());
        g.drawString(title, LEFT, y);
        int x = right - fm.stringWidth(sell + buy) - 2 * Scaling.px(14) - Scaling.px(12);
        if (x < LEFT + fm.stringWidth(title) + Scaling.px(12)) {
            return;
        }
        for (boolean sold : new boolean[] {true, false}) {
            g.setColor(sold ? sellVolume(style) : buyVolume(style));
            g.fill(new Rectangle2D.Double(x, y - Scaling.px(8), Scaling.px(9), Scaling.px(9)));
            g.setColor(Theme.chartText());
            g.drawString(sold ? sell : buy, x + Scaling.px(14), y);
            x += Scaling.px(14) + fm.stringWidth(sell) + Scaling.px(12);
        }
    }

    private int legend(Graphics2D g, FontMetrics fm, int x, String text, String price, Color color) {
        g.setColor(color);
        g.setStroke(new BasicStroke(2f, BasicStroke.CAP_ROUND, BasicStroke.JOIN_ROUND));
        int middle = Scaling.px(10), words = x + Scaling.px(22);
        g.draw(new Line2D.Double(x + 1, middle, x + Scaling.px(15), middle));
        g.setColor(Theme.chartText());
        g.drawString(text, words, middle + fm.getAscent() / 2 - 1);
        g.setColor(Theme.ink());
        g.drawString(price, words + fm.stringWidth(text), middle + fm.getAscent() / 2 - 1);
        return words + fm.stringWidth(text + price);
    }

    private void paintHover(Graphics2D g, Point p) {
        double px = x(p);
        g.setStroke(new BasicStroke(1f));
        g.setColor(Theme.axis());
        g.draw(new Line2D.Double(px, scale.top, px, scale.volumeBottom));
        dot(g, px, p.high(), sell());
        dot(g, px, p.low(), buy());
        extra.paintDot(g, px, hover, scale.top, scale.priceBottom, this::y);
    }

    private void dot(Graphics2D g, double px, long value, Color color) {
        if (value <= 0) {
            return;
        }
        double py = y(value);
        g.setColor(Theme.chart());
        double out = Scaling.px(6f), in = Scaling.px(4f);
        g.fill(new Ellipse2D.Double(px - out, py - out, 2 * out, 2 * out));
        g.setColor(color);
        g.fill(new Ellipse2D.Double(px - in, py - in, 2 * in, 2 * in));
    }

    private Color sell() { return chosen(ChartStyle.Part.SELL, Theme.sell()); }
    private Color buy() { return chosen(ChartStyle.Part.BUY, Theme.buy()); }
    /** Without a colour of their own the bars have that of their price line, a little softer. */
    static Color sellVolume(ChartStyle style) {
        return chosen(style, ChartStyle.Part.SELL_VOLUME, Theme.mix(Theme.chart(), chosen(style, ChartStyle.Part.SELL, Theme.sell()), 0.8));
    }

    static Color buyVolume(ChartStyle style) {
        return chosen(style, ChartStyle.Part.BUY_VOLUME, Theme.mix(Theme.chart(), chosen(style, ChartStyle.Part.BUY, Theme.buy()), 0.8));
    }

    private Color chosen(ChartStyle.Part part, Color usual) { return chosen(style, part, usual); }

    /** The picked colour exactly as picked, else the theme's. */
    static Color chosen(ChartStyle style, ChartStyle.Part part, Color usual) {
        Integer rgb = style.colour(part);
        return rgb == null ? usual : new Color(rgb);
    }

    private static double niceStep(double raw) {
        double r = Math.max(1, raw);
        double power = Math.pow(10, Math.floor(Math.log10(r)));
        double n = r / power;
        return Math.max(1, (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * power);
    }

    /** In full where that fits, else short but finer than the axis. */
    private static String exact(long price, double step) {
        return price < 10_000_000 ? Fmt.gp(price) : shortGp(price, step / 100);
    }

    private static DateTimeFormatter format(String pattern) {
        return DateTimeFormatter.ofPattern(pattern, Locale.ENGLISH);
    }

    private static String time(long seconds, DateTimeFormatter format) {
        return format.format(Instant.ofEpochSecond(seconds).atZone(ZoneId.systemDefault()));
    }

    private static int year(long seconds) {
        return Instant.ofEpochSecond(seconds).atZone(ZoneId.systemDefault()).getYear();
    }

    /** 1,234,000 as 1.234M: just enough decimals that neighbouring axis labels differ. */
    static String shortGp(long v, double step) {
        double unit = Math.abs(v) >= 1_000_000 ? 1e6 : Math.abs(v) >= 10_000 ? 1e3 : 1;
        int decimals = unit == 1 ? 0 : step <= 0 ? 1 : (int) Math.max(0, Math.min(3, Math.ceil(-Math.log10(step / unit) - 1e-9)));
        return String.format(Locale.US, "%,." + decimals + "f", v / unit) + (unit == 1e6 ? "M" : unit == 1e3 ? "K" : "");
    }
}
