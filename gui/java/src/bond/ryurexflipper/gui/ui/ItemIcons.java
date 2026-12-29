package bond.ryurexflipper.gui.ui;

import bond.ryurexflipper.gui.core.Log;
import java.awt.Component;
import java.awt.Container;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;
import java.util.WeakHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import javax.imageio.ImageIO;
import javax.swing.CellRendererPane;
import javax.swing.Icon;
import javax.swing.SwingUtilities;

/**
 * Item pictures from one packed resource (made by tools-java/pack_icons.py). They are read and decoded in the
 * background when they are first painted; until then, and for an item without a picture, the space stays empty.
 */
final class ItemIcons {
    private static final int MAX_CACHED = 1500;

    private record Key(int item, int pixels) {}
    private record Place(int offset, int length) {}

    private static final ExecutorService WORKER = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "item-icons");
        t.setDaemon(true);
        t.setPriority(Thread.MIN_PRIORITY);
        return t;
    });
    // Used on the Swing thread only.
    private static final Map<Key, BufferedImage> CACHE = new LinkedHashMap<>(256, 0.75f, true) {
        @Override protected boolean removeEldestEntry(Map.Entry<Key, BufferedImage> eldest) { return size() > MAX_CACHED; }
    };
    private static final Set<Key> ASKED = new HashSet<>();
    private static final Set<Integer> MISSING = new HashSet<>();
    private static final Set<Component> WAITING = Collections.newSetFromMap(new WeakHashMap<>());
    // Used by the worker only.
    private static byte[] pack;
    private static Map<Integer, Place> index = Map.of();

    private ItemIcons() {}

    /** The picture of this item in a square of this size. Cheap to call: nothing is loaded before it is painted. */
    static Icon icon(int itemId, int size) {
        return new Picture(itemId, size);
    }

    private record Picture(int item, int size) implements Icon {
        // size is as at 100%
        @Override public int getIconWidth() { return Scaling.px(size); }
        @Override public int getIconHeight() { return Scaling.px(size); }

        @Override public void paintIcon(Component c, Graphics graphics, int x, int y) {
            Graphics2D g = (Graphics2D) graphics;
            int side = getIconWidth();
            int pixels = (int) Math.ceil(side * Math.max(1, g.getTransform().getScaleX()));
            BufferedImage image = find(new Key(item, pixels), c);
            if (image != null) {
                g.drawImage(image, x, y, side, side, null);
            }
        }
    }

    private static BufferedImage find(Key key, Component on) {
        if (key.item <= 0 || MISSING.contains(key.item)) {
            return null;
        }
        BufferedImage image = CACHE.get(key);
        if (image == null) {
            if (on != null) {
                WAITING.add(owner(on));
            }
            if (ASKED.add(key)) {
                WORKER.execute(() -> {
                    BufferedImage made = load(key.item, key.pixels);
                    SwingUtilities.invokeLater(() -> arrived(key, made));
                });
            }
        }
        return image;
    }

    /** A table cell is only a stamp: the table itself has to be painted again. */
    private static Component owner(Component c) {
        Container parent = c.getParent();
        return parent instanceof CellRendererPane && parent.getParent() != null ? parent.getParent() : c;
    }

    private static void arrived(Key key, BufferedImage image) {
        ASKED.remove(key);
        if (image == null) {
            MISSING.add(key.item);
        } else {
            CACHE.put(key, image);
        }
        WAITING.forEach(Component::repaint);  // Swing joins these into one painting
        if (ASKED.isEmpty()) {
            WAITING.clear();
        }
    }

    /** Null when there is no usable picture. Only the worker calls this, and the tests. */
    static synchronized BufferedImage load(int item, int pixels) {
        try {
            if (pack == null) {
                open();
            }
            Place place = index.get(item);
            BufferedImage full = place == null ? null
                    : ImageIO.read(new ByteArrayInputStream(pack, place.offset, place.length));
            if (full == null) {
                return null;
            }
            double scale = Math.min((double) pixels / full.getWidth(), (double) pixels / full.getHeight());
            int w = Math.max(1, (int) Math.round(full.getWidth() * scale)), h = Math.max(1, (int) Math.round(full.getHeight() * scale));
            BufferedImage fitted = new BufferedImage(pixels, pixels, BufferedImage.TYPE_INT_ARGB_PRE);
            Graphics2D g = fitted.createGraphics();
            g.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BILINEAR);
            g.drawImage(full, (pixels - w) / 2, (pixels - h) / 2, w, h, null);
            g.dispose();
            return fitted;
        } catch (Exception e) {
            return null;  // one damaged picture is not worth a message
        }
    }

    private static void open() {
        pack = new byte[0];
        try (InputStream in = ItemIcons.class.getResourceAsStream("/item-icons.bin")) {
            if (in == null) {
                Log.info("There are no item pictures in this build.");
                return;
            }
            byte[] all = in.readAllBytes();
            index = index(all);
            pack = all;
        } catch (Exception e) {
            Log.error("The item pictures could not be read", e);
        }
    }

    private static Map<Integer, Place> index(byte[] all) {
        ByteBuffer b = ByteBuffer.wrap(all);
        if (b.getInt() != 0x52494331) {
            throw new IllegalArgumentException("not a picture pack");
        }
        int count = b.getInt(), at = 8 + count * 8;
        Map<Integer, Place> places = new HashMap<>(count * 2);
        for (int i = 0; i < count; i++) {
            int id = b.getInt(), length = b.getInt();
            if (length <= 0 || at + length > all.length) {
                throw new IllegalArgumentException("damaged picture pack");
            }
            places.put(id, new Place(at, length));
            at += length;
        }
        return places;
    }
}
