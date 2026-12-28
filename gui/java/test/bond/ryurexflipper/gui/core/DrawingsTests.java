package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.Drawings.Drawing;
import bond.ryurexflipper.gui.core.Model.World;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

public final class DrawingsTests {
    private static int failures;

    public static void main(String[] args) throws Exception {
        Path folder = Files.createTempDirectory("drawings");
        Path file = folder.resolve("drawings.json");
        Drawing line = new Drawing(Drawings.LINE, 1_760_000_000L, 100.5, 1_760_050_000L, 120);
        Drawing level = new Drawing(Drawings.LEVEL, 1_760_000_000L, 99, 1_760_000_000L, 99);

        Drawings one = ready(folder);
        check(one.get(World.MAIN, 4151).isEmpty(), "nothing at first");
        one.set(World.MAIN, 4151, List.of(line, level));
        one.set(World.HC, 4151, List.of(level));
        one.flush();
        Drawings two = ready(folder);
        check(two.get(World.MAIN, 4151).equals(List.of(line, level)), "read back");
        check(two.get(World.HC, 4151).equals(List.of(level)), "each game has its own");
        check(two.get(World.MAIN, 2).isEmpty(), "each item has its own");
        two.set(World.HC, 4151, List.of());
        two.flush();
        check(!Files.readString(file).contains("hc:"), "a cleared item leaves the file");

        two.set(World.MAIN, 2, Collections.nCopies(Drawings.MAX_PER_ITEM + 50, line));
        check(two.get(World.MAIN, 2).size() == Drawings.MAX_PER_ITEM, "no more than fit for one item");
        two.set(World.MAIN, 3, List.of(new Drawing("other", 1, 1, 1, 1), new Drawing(Drawings.LINE, 1, Double.NaN, 1, 1)));
        check(two.get(World.MAIN, 3).isEmpty(), "impossible drawings are dropped");
        for (int i = 10; i < 10 + Drawings.MAX_ITEMS; i++) {
            two.set(World.MAIN, i, List.of(level));
        }
        check(two.get(World.MAIN, 4151).isEmpty() && !two.get(World.MAIN, 10).isEmpty(), "the oldest items go first");

        two.flush();  // or its delayed writing would come after the damage below
        colours(folder.resolve("colours"));
        two.flush();
        Files.writeString(file, "{\"items\": {\"main:4151\": [");
        Drawings three = ready(folder);
        check(three.get(World.MAIN, 4151).isEmpty(), "a damaged file gives nothing");
        check(aside(folder) == 1, "a damaged file is set aside");
        three.set(World.MAIN, 5, List.of(line));
        three.flush();
        check(ready(folder).get(World.MAIN, 5).equals(List.of(line)), "saving works again after damage");

        Files.writeString(file, " ".repeat((int) Drawings.MAX_BYTES + 1));
        Thread.sleep(1100);  // the name of the copy has the time in seconds
        check(ready(folder).get(World.MAIN, 5).isEmpty() && aside(folder) == 2, "a file that is too large is set aside");

        System.out.println(failures == 0 ? "Drawings: all passed" : failures + " failed");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void colours(Path folder) throws Exception {
        Drawing plain = new Drawing(Drawings.LINE, 1_760_000_000L, 100, 1_760_050_000L, 120);
        Drawing red = plain.withColor(0xff0000);
        Drawings one = ready(folder);
        int[] told = {0};
        one.onChange((world, item) -> told[0]++);
        one.set(World.MAIN, 1, List.of(plain, red));
        one.flush();
        check(told[0] == 1, "boards are told of a change");
        check(Files.readString(folder.resolve("drawings.json")).contains("\"color\":\"#ff0000\""), "the colour is saved");
        check(ready(folder).get(World.MAIN, 1).equals(List.of(plain, red)), "the colour is read back, none stays none");
        Files.writeString(folder.resolve("drawings.json"), "{\"version\":1,\"items\":{\"main:1\":[{\"kind\":\"line\",\"t1\":1760000000,"
                + "\"p1\":100,\"t2\":1760050000,\"p2\":120}],\"main:2\":[{\"kind\":\"line\",\"t1\":1760000000,\"p1\":100,\"t2\":1760050000,"
                + "\"p2\":120,\"color\":\"purple\"}]}}");
        Drawings old = ready(folder);
        check(old.get(World.MAIN, 1).equals(List.of(plain)), "a file without colours loads");
        check(old.get(World.MAIN, 2).equals(List.of(plain)), "a damaged colour is the usual one");
    }

    private static Drawings ready(Path folder) throws Exception {
        Drawings d = new Drawings(folder);
        CountDownLatch done = new CountDownLatch(1);
        d.whenReady(done::countDown);
        check(done.await(10, TimeUnit.SECONDS), "the file is read");
        return d;
    }

    private static long aside(Path folder) throws Exception {
        try (var files = Files.list(folder)) {
            return files.filter(f -> f.getFileName().toString().contains(".damaged-")).count();
        }
    }

    private static void check(boolean ok, String what) {
        if (!ok) {
            failures++;
            System.out.println("FAILED: " + what);
        }
    }
}
