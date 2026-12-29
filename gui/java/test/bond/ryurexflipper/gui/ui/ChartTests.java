package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.ChartStyle;
import bond.ryurexflipper.gui.core.Drawings;
import bond.ryurexflipper.gui.core.Indicators.Kind;
import bond.ryurexflipper.gui.core.Model.Point;
import bond.ryurexflipper.gui.core.Model.World;
import bond.ryurexflipper.gui.ui.DrawingLayer.Tool;
import java.awt.Font;
import java.awt.event.InputEvent;
import java.awt.event.MouseEvent;
import java.awt.event.MouseWheelEvent;
import java.awt.image.BufferedImage;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import javax.swing.SwingUtilities;

public final class ChartTests {
    private static int failures;

    public static void main(String[] args) throws Exception {
        System.setProperty("java.awt.headless", "true");
        view();
        visible();
        measure();
        if (ItemIcons.class.getResource("/item-icons.bin") != null) {  // the public source comes without the pictures
            check(ItemIcons.load(4151, 22) != null, "a known item has a picture");
            check(ItemIcons.load(4151, 22).getWidth() == 22, "the picture has the size asked for");
        }
        check(ItemIcons.load(999_999_999, 22) == null, "an unknown item has none");
        check(ItemIcons.icon(999_999_999, 22).getIconWidth() == 22, "a missing picture keeps its space");
        SwingUtilities.invokeAndWait(ChartTests::mouse);
        SwingUtilities.invokeAndWait(ChartTests::volume);
        SwingUtilities.invokeAndWait(ChartTests::rightClick);
        SwingUtilities.invokeAndWait(ChartTests::colours);
        SwingUtilities.invokeAndWait(ChartTests::average);
        SwingUtilities.invokeAndWait(ChartTests::live);
        SwingUtilities.invokeAndWait(ChartTests::panes);
        SwingUtilities.invokeAndWait(ChartTests::gapsAndScale);
        SwingUtilities.invokeAndWait(ChartTests::spikes);
        SwingUtilities.invokeAndWait(ChartTests::readout);
        SwingUtilities.invokeAndWait(ChartTests::windows);
        System.out.println(failures == 0 ? "Chart: all passed" : failures + " failed");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void view() {
        TimeView v = new TimeView();
        v.data(1000, 2000, 50);
        check(v.full() && v.from() == 1000 && v.to() == 2000, "everything at first");
        v.zoom(0.5, 0.25);
        check(v.from() == 1125 && v.to() == 1625, "zoom keeps the moment under the pointer");
        v.move(-9000);
        check(v.from() == 1000 && v.to() == 1500, "not before the data");
        v.move(9000);
        check(v.from() == 1500 && v.to() == 2000, "not after the data");
        v.data(1100, 2100, 50);
        check(v.from() == 1600 && v.to() == 2100, "the newest prices stay in view");
        v.move(1200);
        v.data(1100, 2200, 50);
        check(v.from() == 1200 && v.to() == 1700, "a reload keeps the view");
        v.zoom(0.0001, 0.5);
        check(Math.abs(v.to() - v.from() - 50) < 1e-6, "a smallest view");
        v.zoom(1e9, 0.5);
        check(v.full(), "zooming out ends at everything");
    }

    private static void visible() {
        List<Point> p = points(100);
        PriceChart.Visible all = PriceChart.visible(p, p.get(0).time(), p.get(99).time());
        check(all.first() == 0 && all.last() == 99 && all.lowestBuy() == 1000 && all.highestSell() == 1149, "extremes of everything");
        PriceChart.Visible part = PriceChart.visible(p, p.get(20).time() - 10, p.get(30).time() + 10);
        check(part.first() == 19 && part.last() == 31, "one neighbour on each side");
        check(part.lowestBuy() == 1020 && part.highestSell() == 1080 && part.min() == 1020 && part.max() == 1080, "extremes on screen only");
        check(part.maxVolume() == 30, "volume on screen only");
        PriceChart.Visible none = PriceChart.visible(p, p.get(20).time() + 10, p.get(20).time() + 20);
        check(none.lowestBuy() == 1020 && none.highestSell() == 1071, "the neighbours when nothing lies between");
    }

    private static long[] fitted(List<Point> p) {
        double from = p.get(0).time(), to = p.get(p.size() - 1).time();
        return PriceChart.fitted(p, PriceChart.visible(p, from, to), from, to);
    }

    /** One point with other prices. */
    private static void price(List<Point> p, int at, long low, long high) {
        Point old = p.get(at);
        p.set(at, new Point(old.time(), high, low, old.buyVolume(), old.sellVolume()));
    }

    private static void spikes() {
        List<Point> p = new ArrayList<>(points(200));
        long[] usual = fitted(p);
        PriceChart.Visible on = PriceChart.visible(p, p.get(0).time(), p.get(199).time());
        check(usual[0] == on.min() && usual[1] == on.max(), "without spikes the scale holds everything");
        price(p, 90, p.get(90).low(), 50_000);
        price(p, 120, 1, p.get(120).high());
        long[] cut = fitted(p);
        check(cut[0] >= on.min() && cut[1] <= on.max(), "a high and a low spike do not count: " + Arrays.toString(cut));

        PriceChart c = new PriceChart(new DrawingBoard(null));
        c.setFont(new Font(Font.DIALOG, Font.PLAIN, 12));
        c.setSize(600, 360);
        c.showPoints(p);
        paint(c);
        check(c.shownPrices()[1] < 5_000, "the chart leaves the spike off: " + c.shownPrices()[1]);
        ChartStyle.shared().wholeSpikes(true);
        paint(c);
        check(c.shownPrices()[1] > 50_000, "the whole spike when asked for");
        ChartStyle.shared().wholeSpikes(false);

        List<Point> jump = new ArrayList<>(points(200));
        price(jump, 198, 40_000, 41_000);
        price(jump, 199, 40_100, 41_100);
        check(fitted(jump)[1] == 41_100, "a new price at the end stays on the scale");
        price(jump, 198, jump.get(197).low(), jump.get(197).high());
        check(fitted(jump)[1] < 5_000, "a single odd sale at the end does not count");
        List<Point> level = new ArrayList<>(points(200));
        for (int i = 80; i < 120; i++) {
            price(level, i, 40_000, 41_000);
        }
        check(fitted(level)[1] == 41_000, "a price that lasted is no spike");
        List<Point> few = new ArrayList<>(points(8));
        price(few, 3, 1000, 50_000);
        check(fitted(few)[1] == 50_000, "with few points everything counts");
    }

    private static void measure() {
        String[] m = DrawingLayer.measure(1000, 1100, 90 * 60, "Coal");
        check(m[0].equals("+100 gp in 1 h 30 min"), "difference and time: " + m[0]);
        check(m[1].equals("After tax +78 gp (+7.80%)"), "after 2% tax: " + m[1]);
        check(DrawingLayer.measure(1000, 1010, -60, "Coal")[1].startsWith("After tax -10 gp"), "a loss after tax");
        check(DrawingLayer.measure(1000, 1010, -60, "Lobster")[1].startsWith("After tax +10 gp"), "no tax on a lobster");
    }

    /** Real mouse events on a chart that is painted into a picture. */
    private static void mouse() {
        PriceChart c = new PriceChart(new DrawingBoard(null));
        c.setFont(new Font(Font.DIALOG, Font.PLAIN, 12));
        c.setSize(600, 360);
        c.showPoints(points(5000));
        paint(c);
        check(!c.zoomed(), "starts with everything");
        wheel(c, 300, -3);
        paint(c);
        check(c.zoomed(), "the wheel zooms in");
        drag(c, 300, 100, 400, 100);
        check(c.board().drawings().isEmpty() && c.zoomed(), "dragging moves without drawing");
        paint(c);

        for (Tool tool : new Tool[] {Tool.LINE, Tool.LEVEL, Tool.BOX}) {
            c.tool(tool);
            drag(c, 150, 80, 250, 140);
            check(c.tool() == Tool.MOVE, "back to moving after " + tool);
        }
        check(c.board().drawings().stream().map(Drawings.Drawing::kind).toList()
                .equals(List.of(Drawings.LINE, Drawings.LEVEL, Drawings.BOX)), "three drawings");
        c.tool(Tool.MEASURE);
        drag(c, 150, 80, 250, 140);
        check(c.board().drawings().size() == 3, "a measurement is not kept");
        Drawings.Drawing before = c.board().drawings().get(1);
        paint(c);
        drag(c, 400, 140, 400, 170);
        check(c.board().selected() == 1 && c.board().drawings().get(1).p1() < before.p1(), "a price line can be moved down");
        c.board().undo();
        check(c.board().drawings().get(1).equals(before), "undo a move");
        c.board().select(0);
        c.board().deleteSelected();
        check(c.board().drawings().size() == 2, "delete");
        c.board().clearAll();
        check(c.board().drawings().isEmpty(), "clear all");
        c.board().undo();
        c.board().undo();
        check(c.board().drawings().size() == 3, "undo twice");
        c.tool(Tool.LINE);
        c.getActionMap().get("ESCAPE").actionPerformed(null);
        check(c.tool() == Tool.MOVE, "Escape leaves drawing");
        c.resetView();
        check(!c.zoomed(), "reset shows everything");

        wheel(c, 300, -5);
        paint(c);
        long start = System.nanoTime();
        for (int i = 0; i < 50; i++) {
            c.moveView(i % 2 == 0 ? 0.01 : -0.01);
            paint(c);
        }
        long each = (System.nanoTime() - start) / 50_000_000;
        check(each < 60, "a step while moving takes " + each + " ms");
    }

    private static PriceChart chart() {
        PriceChart c = new PriceChart(new DrawingBoard(null));
        c.setFont(new Font(Font.DIALOG, Font.PLAIN, 12));
        c.setSize(600, 360);
        c.showPoints(points(500));
        paint(c);
        return c;
    }

    private static void volume() {
        ChartStyle style = ChartStyle.shared();
        check(PriceChart.volumeHeight(360, ChartStyle.USUAL_SHARE) == Math.round((360 - 68) / 6f), "a sixth, as before");
        check(PriceChart.volumeHeight(360, 0.99) == PriceChart.volumeHeight(360, 0.6), "at most 60%");
        check(360 - 68 - 26 - PriceChart.volumeHeight(360, 0.6) >= 80 && 230 - 68 - 26 - PriceChart.volumeHeight(230, 0.6) == 80,
                "the prices keep 80 pixels");

        PriceChart c = chart();
        int line = c.handle();
        check(line > 0, "there is a line to drag");
        wheel(c, 300, -3);
        paint(c);
        c.tool(Tool.LINE);
        drag(c, 300, line, 300, line - 40);
        paint(c);
        check(style.volumeShare() > 0.25 && c.handle() < line - 30, "dragging the line up gives the volume more room");
        check(c.board().drawings().isEmpty() && c.tool() == Tool.LINE, "the line comes before drawing");
        c.tool(Tool.MOVE);
        drag(c, 300, c.handle(), 300, 0);
        paint(c);
        check(style.volumeShare() <= ChartStyle.MOST_SHARE && c.handle() >= 46 + 80, "dragged to the top");
        drag(c, 300, c.handle(), 300, 900);
        paint(c);
        check(style.volumeShare() >= ChartStyle.LEAST_SHARE && style.volumeShare() < 0.1, "dragged to the bottom");
        click(c, 300, c.handle(), 2);
        check(style.volumeShare() == ChartStyle.USUAL_SHARE && c.zoomed(), "a double click on the line restores only the size");
        paint(c);
        int with = c.handle();
        style.show(Kind.VOLUME, false);
        paint(c);
        check(with > 0 && c.handle() < 0, "without volume there is no line to drag");
        style.show(Kind.VOLUME, true);
        paint(c);
        check(c.handle() == with, "and with volume it is back");
    }

    private static void rightClick() {
        PriceChart c = chart();
        for (Tool tool : new Tool[] {Tool.LINE, Tool.LEVEL}) {
            c.tool(tool);
            press(c, 150, 100, MouseEvent.BUTTON3);
            check(c.tool() == tool && c.board().drawings().isEmpty(), "a right click starts no " + tool);
        }
        c.tool(Tool.LINE);
        drag(c, 150, 100, 150, 100);  // the first of two clicks
        press(c, 250, 150, MouseEvent.BUTTON3);
        check(c.board().drawings().isEmpty() && c.tool() == Tool.LINE, "a right click does not finish a line");
        drag(c, 250, 150, 250, 150);
        check(c.board().drawings().size() == 1, "the second left click does");
        paint(c);
        c.board().select(-1);
        Drawings.Drawing made = c.board().drawings().get(0);
        check(names(c.menu(new java.awt.Point(200, 125))).equals(
                List.of("Indicators...", "Colours...", "Show whole period", "Show price spikes in full", "Colour of this drawing...", "Delete drawing")), "the menu of a drawing");
        check(c.board().selected() == 0 && c.board().drawings().equals(List.of(made)), "it selects and changes nothing");
        c.onLarger(() -> {});
        check(names(c.menu(new java.awt.Point(400, 60))).equals(List.of("Open larger chart", "Indicators...", "Colours...", "Show whole period", "Show price spikes in full")),
                "the menu beside a drawing");
    }

    private static void colours() {
        ChartStyle style = ChartStyle.shared();
        style.colour(ChartStyle.Part.SELL, 0xff00ff);
        style.colour(ChartStyle.Part.BUY, 0x00ff00);
        style.colour(ChartStyle.Part.SELL_VOLUME, 0x00ffff);
        style.colour(ChartStyle.Part.BUY_VOLUME, 0xff8800);
        style.colour(ChartStyle.Part.DRAWING, 0xff0000);
        PriceChart c = chart();
        BufferedImage image = image(c);
        check(count(image, 0xff00ff) > 100, "the sell line has the picked colour");
        check(count(image, 0x00ff00) > 100, "the buy line has the picked colour");
        check(count(image, 0x00ffff) > 100 && count(image, 0xff8800) > 100, "sell and buy volume have their picked colours");
        check(count(image, 0xff0000) == 0, "no drawing yet");
        c.tool(Tool.LEVEL);
        drag(c, 150, 150, 150, 150);
        check(c.board().drawings().get(0).color() == 0xff0000, "a new drawing has the default colour");
        check(count(image(c), 0xff0000) > 100, "and is painted with it");
        paint(c);
        drag(c, 300, 150, 300, 170);
        check(c.board().drawings().get(0).color() == 0xff0000, "moving keeps the colour");
        c.tool(Tool.BOX);
        drag(c, 100, 90, 200, 130);
        paint(c);
        drag(c, 200, 130, 240, 140);
        check(c.board().drawings().get(1).t2() > c.board().drawings().get(1).t1() && c.board().drawings().get(1).color() == 0xff0000,
                "dragging a corner keeps it");
        c.board().select(0);
        c.board().recolor(0x0000ff);
        check(c.board().drawings().get(0).color() == 0x0000ff, "a drawing of its own colour");
        c.board().undo();
        check(c.board().drawings().get(0).color() == 0xff0000, "undo the colour");
        style.resetColours();
        check(count(image(c), 0xff00ff) == 0, "reset repaints in the theme's colours");

        Drawings store;
        try {
            store = new Drawings(java.nio.file.Files.createTempDirectory("boards"));
        } catch (java.io.IOException e) {
            throw new java.io.UncheckedIOException(e);
        }
        DrawingBoard one = new DrawingBoard(store), two = new DrawingBoard(store);
        one.show(World.MAIN, 5);
        two.show(World.MAIN, 5);
        Drawings.Drawing line = new Drawings.Drawing(Drawings.LINE, 1_760_000_000L, 1, 1_760_000_900L, 2);
        one.add(line);
        check(two.drawings().equals(List.of(line)) && one.canUndo() && !two.canUndo(), "boards of one item follow each other");
        two.close();
        one.clearAll();
        check(two.drawings().equals(List.of(line)), "a closed board no longer follows");
    }

    private static void average() {
        ChartStyle style = ChartStyle.shared();
        style.resetIndicators();
        style.colour(ChartStyle.Part.AVERAGE, 0x00ff00);
        PriceChart c = chart();
        check(count(image(c), 0x00ff00) > 100, "the average line is there by default, in its picked colour");
        check(c.indicators().readout(-1).size() == 1 && c.indicators().readout(-1).get(0).startsWith("Average 1,524"),
                "its value above the chart: " + c.indicators().readout(-1));
        check(c.indicators().readout(0).get(0).startsWith("Average 1,025"), "and at the mouse: " + c.indicators().readout(0));
        check(c.indicators().readout(-1).get(0).contains("usual change 1 (") && c.indicators().readout(-1).get(0).contains("on screen +48."),
                "with its changes: " + c.indicators().readout(-1));
        style.show(Kind.AVERAGE, false);
        check(count(image(c), 0x00ff00) == 0 && c.indicators().readout(-1).isEmpty(), "and gone when off");
        style.resetColours();
        style.resetIndicators();

        List<Point> p = List.of(new Point(0, 110, 90, 0, 0), new Point(1, 112, 92, 0, 0), new Point(2, 116, 96, 0, 0),
                new Point(3, 220, 200, 0, 0), new Point(4, 221, 201, 0, 0));
        double[] mid = {100, 102, 106, 210, 211};
        ChartIndicators.Change all = ChartIndicators.changeOf(p, mid, new boolean[5], 0, 4);
        check(all.usual() == 3 && Math.abs(all.onScreen() - 111) < 1e-9, "median step and change on screen: " + all);
        ChartIndicators.Change broken = ChartIndicators.changeOf(p, mid, new boolean[] {false, false, false, true, false}, 0, 4);
        check(broken.usual() == 2, "no step across a gap: " + broken);
    }

    private static void live() {
        ChartStyle style = ChartStyle.shared();
        style.resetIndicators();
        style.show(Kind.AVERAGE, false);
        style.colour(ChartStyle.Part.LIVE, 0x00ff00);
        PriceChart c = chart();
        check(count(image(c), 0x00ff00) == 0, "no line without a live price");
        c.live(1_300);
        BufferedImage on = image(c);
        check(count(on, 0x00ff00) > 400, "a line and a label: " + count(on, 0x00ff00));
        PriceChart copy = new PriceChart(new DrawingBoard(null));
        copy.setFont(c.getFont());
        copy.setSize(c.getSize());
        copy.copy(c);
        check(count(image(copy), 0x00ff00) > 400, "also in the larger window");
        int[] row = {rowOf(on, c), 0};
        double[] middles = {100, 121, 200};
        check(PriceChart.close(middles, 0, 32) && PriceChart.close(middles, 1, 32) && !PriceChart.close(middles, 2, 32)
                && !PriceChart.close(new double[] {5}, 0, 32), "names stand beside labels that touch");
        c.live(1_400);
        row[1] = rowOf(image(c), c);
        check(row[1] >= 0 && row[1] < row[0], "a new price moves the line up: " + row[0] + " to " + row[1]);
        c.live(1_000_000);
        BufferedImage far = image(c);
        check(rowOf(far, c) < 0 && count(far, 0x00ff00) > 100, "far off the scale only the label is left");
        c.live(1_300);
        style.show(Kind.LIVE, false);
        check(count(image(c), 0x00ff00) == 0, "gone when off");
        style.show(Kind.LIVE, true);
        c.live(0);
        check(count(image(c), 0x00ff00) == 0, "gone when the price is not known");
        style.resetColours();
        style.resetIndicators();

        double[] same = {100, 100, 100}, apart = {10, 60, 90}, pair = {50, 55, 200};
        PriceChart.apart(same, 19);
        PriceChart.apart(apart, 19);
        PriceChart.apart(pair, 19);
        check(Arrays.equals(same, new double[] {81, 100, 119}), "equal labels spread evenly: " + Arrays.toString(same));
        check(Arrays.equals(apart, new double[] {10, 60, 90}), "labels with room stay: " + Arrays.toString(apart));
        check(Arrays.equals(pair, new double[] {43, 62, 200}), "only those that touch move: " + Arrays.toString(pair));
    }

    /** The height at which the green line crosses the plot, or -1. */
    private static int rowOf(BufferedImage image, PriceChart c) {
        for (int y = c.pricePlot().y; y < c.pricePlot().y + c.pricePlot().height; y++) {
            int green = 0;
            for (int x = c.pricePlot().x; x < c.pricePlot().x + c.pricePlot().width; x++) {
                int rgb = image.getRGB(x, y);
                green += (rgb >> 8 & 255) - Math.max(rgb >> 16 & 255, rgb & 255) > 60 ? 1 : 0;
            }
            if (green > c.pricePlot().width / 3) {
                return y;
            }
        }
        return -1;
    }

    private static void panes() {
        ChartStyle style = ChartStyle.shared();
        for (Kind kind : Kind.values()) {
            style.show(kind, true);
        }
        style.colour(ChartStyle.Part.RSI, 0xff00ff);
        style.colour(ChartStyle.Part.SPREAD, 0x00ffff);
        style.colour(ChartStyle.Part.NET_UP, 0x0000ff);
        PriceChart c = new PriceChart(new DrawingBoard(null));
        c.setFont(new Font(Font.DIALOG, Font.PLAIN, 12));
        c.setSize(900, 560);
        c.showPoints(waves(500));
        BufferedImage tall = image(c);
        check(count(tall, 0xff00ff) > 50 && count(tall, 0x00ffff) > 50 && count(tall, 0x0000ff) > 50, "three panes");
        c.setSize(900, 340);
        BufferedImage low = image(c);
        check(count(low, 0xff00ff) > 50 && count(low, 0x0000ff) == 0, "panes are hidden from the bottom up");
        c.setSize(900, 230);
        BufferedImage none = image(c);
        check(count(none, 0xff00ff) == 0 && count(none, 0x00ffff) == 0 && c.handle() > 0, "none in a very low chart");
        for (int height = 230; height <= 700; height += 7) {
            c.setSize(360 + height % 500, height);
            paint(c);
            java.awt.Rectangle plot = c.pricePlot();
            check(plot.height >= 80, "the prices keep 80 pixels at " + height + ": " + plot.height);
            check(c.handle() < 0 || c.handle() < height - 22, "the line above the volume stays on the chart");
        }
        c.setSize(900, 700);
        paint(c);
        int line = c.handle();
        check(line > c.pricePlot().y + c.pricePlot().height + 3 * ChartIndicators.PANE, "the volume line is below the panes");
        drag(c, 300, line, 300, line - 40);
        paint(c);
        check(c.handle() < line - 30 && style.volumeShare() > ChartStyle.USUAL_SHARE, "and still resizes the volume");
        drag(c, 300, c.handle(), 300, 0);
        paint(c);
        check(c.pricePlot().height >= 80 && c.handle() > 0, "never at the cost of the prices");
        style.volumeShare(ChartStyle.USUAL_SHARE, true);

        c.setSize(1370, 500);
        c.showPoints(points(5000));
        paint(c);
        wheel(c, 300, -2);
        paint(c);
        long start = System.nanoTime();
        for (int i = 0; i < 40; i++) {
            c.moveView(i % 2 == 0 ? 0.01 : -0.01);
            paint(c);
        }
        long each = (System.nanoTime() - start) / 40_000_000;
        System.out.println("A step while moving with every indicator on, 5,000 points: " + each + " ms");
        check(each < 100, "moving stays smooth: " + each + " ms");
        start = System.nanoTime();
        for (int i = 0; i < 40; i++) {
            c.dispatchEvent(new MouseEvent(c, MouseEvent.MOUSE_MOVED, 0, 0, 100 + i * 20, 100, 0, false));
            paint(c);
        }
        long hover = (System.nanoTime() - start) / 40_000_000;
        System.out.println("A mouse move with every indicator on, 5,000 points: " + hover + " ms");
        check(hover < 40, "the crosshair stays smooth: " + hover + " ms");
        style.resetColours();
        style.resetIndicators();
    }

    private static void gapsAndScale() {
        ChartStyle style = ChartStyle.shared();
        style.resetIndicators();
        style.colour(ChartStyle.Part.AVERAGE, 0x00ff00);
        style.colour(ChartStyle.Part.SMA, 0xff00ff);
        style.show(Kind.SMA, true);
        List<Point> p = new ArrayList<>();
        for (int i = 0; i < 100; i++) {
            long time = 1_760_000_000L + i * 300L + (i >= 50 ? 100_000 : 0);
            p.add(new Point(time, 1100 + i % 7, 1000 + i % 7, 1, 1));
        }
        PriceChart c = new PriceChart(new DrawingBoard(null));
        c.setFont(new Font(Font.DIALOG, Font.PLAIN, 12));
        c.setSize(900, 400);
        c.showPoints(p);
        BufferedImage image = image(c);
        // the middle of the hole in the data, well away from both sides
        int from = (int) Math.ceil(c.x(p.get(49).time())) + 8, to = (int) c.x(p.get(50).time()) - 8, across = 0;
        for (int x = from; x < to; x++) {
            for (int y = c.pricePlot().y; y < image.getHeight(); y++) {
                int rgb = image.getRGB(x, y) & 0xffffff;
                across += rgb == 0x00ff00 || rgb == 0xff00ff ? 1 : 0;
            }
        }
        check(to - from > 100 && across == 0, "no line across a gap: " + across);

        // an average of 500 points lags far behind a jump: the scale does not follow it further than a quarter
        p.clear();
        for (int i = 0; i < 200; i++) {
            long v = i < 150 ? 1000 : 2000 + i % 2 * 100;
            p.add(new Point(1_760_000_000L + i * 300L, v + 100, v, 1, 1));
        }
        style.show(Kind.SMA, false);
        style.show(Kind.AVERAGE, false);
        c.showPoints(p);
        wheel(c, 880, -5);
        paint(c);
        double[] plain = c.indicators().span(PriceChart.visible(p, p.get(160).time(), p.get(199).time()), p.get(160).time(),
                p.get(199).time(), 2000, 2200);
        check(plain[0] == 2000 && plain[1] == 2200, "the price lines decide the scale");
        style.show(Kind.SMA, true);
        style.period(Kind.SMA, 500);
        style.show(Kind.TREND, true);
        paint(c);
        double[] wide = c.indicators().span(PriceChart.visible(p, p.get(160).time(), p.get(199).time()), p.get(160).time(),
                p.get(199).time(), 2000, 2200);
        check(wide[0] == 1950 && wide[1] <= 2250, "overlays add at most a quarter: " + wide[0] + " to " + wide[1]);
        style.resetColours();
        style.resetIndicators();
    }

    private static void readout() {
        ChartStyle style = ChartStyle.shared();
        style.resetIndicators();
        PriceChart c = new PriceChart(new DrawingBoard(null));
        c.setFont(new Font(Font.DIALOG, Font.PLAIN, 12));
        List<Point> p = new ArrayList<>();
        for (int i = 0; i < 300; i++) {
            long v = 3_000_000 + (i % 9) * 12_000 + i * 200;
            p.add(new Point(1_760_000_000L + i * 300L, v + 20_000, v, 3, 3));
        }
        java.awt.FontMetrics fm = new BufferedImage(1, 1, BufferedImage.TYPE_INT_RGB).createGraphics()
                .getFontMetrics(new Font(Font.DIALOG, Font.PLAIN, 11));
        for (int width : new int[] {1370, 360, 300, 200}) {
            c.setSize(width, 360);
            c.showPoints(p);
            paint(c);
            List<String> lines = c.indicators().readout(150);
            check(lines.size() == 1 && fm.stringWidth(lines.get(0)) <= width - 16, "the average fits at " + width + ": " + lines);
            check(lines.get(0).contains("on screen") == (width >= 360), "the change on screen goes first: " + lines);
            check(lines.get(0).contains("usual change") == (width > 200), "then the usual change: " + lines);
        }
        for (Kind kind : Kind.values()) {
            style.show(kind, true);
        }
        for (int width : new int[] {1370, 700, 360, 240}) {
            c.setSize(width, 500);
            paint(c);
            for (int at : new int[] {-1, 0, 150, 299}) {
                List<String> lines = c.indicators().readout(at);
                check(lines.size() <= 2 && lines.stream().allMatch(line -> fm.stringWidth(line) <= width - 16),
                        "at most two lines that fit at " + width + ": " + lines);
            }
        }
        style.resetIndicators();
    }

    /** The larger window and every other chart follow a change, and nothing is saved without a folder. */
    private static void windows() {
        ChartStyle style = ChartStyle.shared();
        style.resetIndicators();
        PriceChart one = chart(), two = new PriceChart(new DrawingBoard(null));
        two.setFont(one.getFont());
        two.setSize(600, 360);
        one.itemName("Lobster");
        two.copy(one);
        style.show(Kind.NET_MARGIN, true);
        paint(one);
        paint(two);
        double net = one.indicators().values(ChartStyle.Part.NET_UP)[0];
        check(net == 50 && two.indicators().values(ChartStyle.Part.NET_UP)[0] == 50, "the copy knows the name: " + net);
        one.itemName("Abyssal whip");
        paint(one);
        check(one.indicators().values(ChartStyle.Part.NET_UP)[0] == 50 - 21, "another item, another tax");

        javax.swing.JPanel list = IndicatorPopup.panel();
        List<javax.swing.JCheckBox> boxes = new ArrayList<>();
        find(list, javax.swing.JCheckBox.class, boxes);
        check(boxes.size() == Kind.values().length + 1 && boxes.stream().allMatch(b -> b.getToolTipText() != null), "a box and a tip for each, and one for spikes");
        boxes.stream().filter(b -> b.getText().equals("EMA")).findFirst().orElseThrow().doClick();
        check(style.shows(Kind.EMA), "ticking shows it at once");
        List<javax.swing.JSpinner> spinners = new ArrayList<>();
        find(list, javax.swing.JSpinner.class, spinners);
        check(spinners.size() == 6, "a period where there is one");
        ((javax.swing.JSpinner.NumberEditor) spinners.get(1).getEditor()).getTextField().setText("33");
        check(style.period(Kind.EMA) == 33, "a typed period counts at once: " + style.period(Kind.EMA));
        List<javax.swing.JButton> buttons = new ArrayList<>();
        find(list, javax.swing.JButton.class, buttons);
        buttons.stream().filter(b -> "Reset".equals(b.getText())).findFirst().orElseThrow().doClick();
        check(!style.shows(Kind.EMA) && style.period(Kind.EMA) == 20 && boxes.stream().filter(javax.swing.JCheckBox::isSelected).count() == 3
                && (Integer) spinners.get(1).getValue() == 20, "reset");

        javax.swing.JPanel colours = ColourDialog.panel(new DrawingBoard(null), () -> {});
        buttons.clear();
        find(colours, javax.swing.JButton.class, buttons);
        check(buttons.stream().filter(b -> "Default".equals(b.getText())).count() == ChartStyle.Part.values().length, "a colour row for every part");
    }

    private static <T> void find(java.awt.Container in, Class<T> type, List<T> found) {
        for (java.awt.Component c : in.getComponents()) {
            if (type.isInstance(c)) {
                found.add(type.cast(c));
            } else if (c instanceof java.awt.Container inner) {
                find(inner, type, found);
            }
        }
    }

    private static List<String> names(javax.swing.JPopupMenu menu) {
        return Arrays.stream(menu.getComponents()).filter(javax.swing.JMenuItem.class::isInstance)
                .map(m -> ((javax.swing.JMenuItem) m).getText()).toList();
    }

    private static BufferedImage image(PriceChart c) {
        BufferedImage image = new BufferedImage(c.getWidth(), c.getHeight(), BufferedImage.TYPE_INT_RGB);
        c.paint(image.createGraphics());
        return image;
    }

    private static int count(BufferedImage image, int rgb) {
        int n = 0;
        for (int y = 0; y < image.getHeight(); y++) {
            for (int x = 0; x < image.getWidth(); x++) {
                n += (image.getRGB(x, y) & 0xffffff) == rgb ? 1 : 0;
            }
        }
        return n;
    }

    private static void press(PriceChart c, int x, int y, int button) {
        int down = InputEvent.getMaskForButton(button);
        c.dispatchEvent(new MouseEvent(c, MouseEvent.MOUSE_PRESSED, 0, down, x, y, 1, false, button));
        c.dispatchEvent(new MouseEvent(c, MouseEvent.MOUSE_RELEASED, 0, 0, x, y, 1, false, button));  // not a popup trigger: no menu without a screen
    }

    private static void click(PriceChart c, int x, int y, int times) {
        c.dispatchEvent(new MouseEvent(c, MouseEvent.MOUSE_CLICKED, 0, 0, x, y, times, false, MouseEvent.BUTTON1));
    }

    /** Prices that go up and down, so that the RSI is not a flat line. */
    private static List<Point> waves(int count) {
        List<Point> points = new ArrayList<>();
        for (int i = 0; i < count; i++) {
            long v = 3000 + Math.round(200 * Math.sin(i / 9.0)) + i % 7 * 12;
            points.add(new Point(1_760_000_000L + i * 300L, v + 90 + i % 5 * 10, v, 3 + i % 4, 2 + i % 3));
        }
        return points;
    }

    private static List<Point> points(int count) {
        List<Point> points = new ArrayList<>();
        for (int i = 0; i < count; i++) {
            points.add(new Point(1_760_000_000L + i * 300L, 1050 + i, 1000 + i, i - i / 3, i / 3));
        }
        return points;
    }

    private static void paint(PriceChart c) {
        c.paint(new BufferedImage(c.getWidth(), c.getHeight(), BufferedImage.TYPE_INT_RGB).createGraphics());
    }

    private static void wheel(PriceChart c, int x, int turns) {
        c.dispatchEvent(new MouseWheelEvent(c, MouseEvent.MOUSE_WHEEL, 0, 0, x, 100, 0, false, MouseWheelEvent.WHEEL_UNIT_SCROLL, 1, turns));
    }

    private static void drag(PriceChart c, int x1, int y1, int x2, int y2) {
        for (int[] s : Arrays.asList(new int[] {MouseEvent.MOUSE_PRESSED, x1, y1}, new int[] {MouseEvent.MOUSE_DRAGGED, x2, y2},
                new int[] {MouseEvent.MOUSE_RELEASED, x2, y2})) {
            c.dispatchEvent(new MouseEvent(c, s[0], 0, InputEvent.BUTTON1_DOWN_MASK, s[1], s[2], 1, false, MouseEvent.BUTTON1));
        }
    }

    private static void check(boolean ok, String what) {
        if (!ok) {
            failures++;
            System.out.println("FAILED: " + what);
        }
    }
}
