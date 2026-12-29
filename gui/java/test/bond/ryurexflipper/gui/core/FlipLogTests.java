package bond.ryurexflipper.gui.core;

import bond.ryurexflipper.gui.core.FlipLog.Entry;
import bond.ryurexflipper.gui.core.FlipLog.Imported;
import bond.ryurexflipper.gui.core.FlipLog.Input;
import bond.ryurexflipper.gui.core.Model.World;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.List;
import java.util.stream.Stream;

public final class FlipLogTests {
    private static int failures;
    private static final long T = 1_760_000_000L;

    public static void main(String[] args) throws Exception {
        rules();
        changes();
        failedWrite();
        unreadable();
        damaged();
        python();
        plugin();
        twins();
        partialFills();
        deletedAndRestored();
        threads();
        System.out.println(failures == 0 ? "FlipLog: all passed" : failures + " failed");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static Path temp() throws IOException {
        return Files.createTempDirectory("fliplog");
    }

    private static Input input(int id, String name, long buy, long sell, long qty, long time) {
        return new Input(id, name, buy, sell, qty, time, "");
    }

    private static void rules() {
        check(input(1, "Shark", 100, 0, 1, T).problem().isEmpty(), "a good open flip");
        check(input(1, "Shark", Integer.MAX_VALUE, Integer.MAX_VALUE, Integer.MAX_VALUE, T).problem().isEmpty(), "largest");
        long now = System.currentTimeMillis() / 1000;
        check(input(1, "Shark", 1, 0, 1, now + 3600).problem().isEmpty(), "an hour ahead is fine");
        for (Input bad : List.of(input(1, " ", 1, 1, 1, T), input(1, null, 1, 1, 1, T), input(1, "a", 0, 1, 1, T),
                input(1, "a", 1, 1, 0, T), input(1, "a", 1, -1, 1, T), input(1, "a", 2_147_483_648L, 1, 1, T),
                input(1, "a", 1, 2_147_483_648L, 1, T), input(1, "a", 1, 1, 2_147_483_648L, T), input(1, "a", 1, 1, 1, 0),
                input(1, "a", 1, 1, 1, now + 2 * 86_400),
                new Input(1, "a", 1, 1, 1, T, "x".repeat(FlipLog.MAX_NOTE + 1)))) {
            check(!bad.problem().isEmpty(), "refused: " + bad);
        }
        check(FlipLog.profitUnit("Shark", 100, 200) == 96, "2% tax");
        check(FlipLog.profitUnit("Lobster", 100, 200) == 100, "tax-exempt item");
        check(FlipLog.profitUnit("Old school bond", 5_000_000, 8_000_000) == 2_200_000, "bond pays 10%");
        check(FlipLog.profitUnit("Shark", 100, 0) == 0, "open has no profit");
    }

    private static void changes() throws Exception {
        Path folder = temp().resolve("new");
        FlipLog log = new FlipLog(folder);
        check(!Files.exists(folder), "the constructor writes nothing");
        check(log.startupWarning().isEmpty() && log.entries(World.MAIN).isEmpty(), "empty at first");
        Entry a = log.add(World.MAIN, input(385, "Shark", 100, 200, 10, T));
        Entry b = log.add(World.MAIN, input(379, "Lobster", 100, 0, 5, T));
        Entry hc = log.add(World.HC, new Input(385, "Shark", 100, 150, 1, T + 5, " note "));
        check(a.profit() == 960 && a.source().equals(FlipLog.MANUAL) && b.open() && hc.notes().equals("note"), "added");
        List<Entry> main = log.entries(World.MAIN);
        check(main.equals(List.of(b, a)), "equal times: the later one first");
        check(log.entries(World.HC).equals(List.of(hc)), "Main and HC apart");
        try {
            main.clear();
            check(false, "the snapshot cannot be changed");
        } catch (UnsupportedOperationException expected) {
        }
        check(Files.exists(folder.resolve("flips.json.bak")), "a backup is kept");
        check(new FlipLog(folder).entries(World.MAIN).equals(main), "read back");
        try {
            log.add(World.MAIN, input(1, "", 1, 1, 1, T));
            check(false, "a bad input is refused");
        } catch (IOException expected) {
        }
        check(log.edit(999, input(1, "a", 1, 1, 1, T)) == null, "editing a flip that is gone");

        // a stored profit from another tax rate
        String text = Files.readString(folder.resolve("flips.json")).replace("\"profitUnit\": 96", "\"profitUnit\": 98");
        Files.writeString(folder.resolve("flips.json"), text);
        log = new FlipLog(folder);
        Entry kept = log.edit(a.id(), new Input(385, "Shark", 100, 200, 20, T + 1, "n"));
        check(kept.profitUnit() == 98 && kept.qty() == 20, "note, date and quantity keep the profit");
        check(log.edit(a.id(), input(385, "Shark", 101, 200, 20, T)).profitUnit() == 95, "a new price works it out again");
        check(noTemps(folder), "no temporary files are left");
    }

    private static void failedWrite() throws Exception {
        Path folder = temp();
        FlipLog log = new FlipLog(folder);
        Entry a = log.add(World.MAIN, input(385, "Shark", 100, 200, 10, T));
        Files.createDirectories(folder.resolve("flips.json.bak").resolve("in the way"));
        String before = Files.readString(folder.resolve("flips.json"));
        check(fails(() -> log.add(World.MAIN, input(1, "a", 1, 2, 1, T))), "add reports the failure");
        check(fails(() -> log.remove(List.of(a.id()))), "remove reports the failure");
        check(fails(() -> log.edit(a.id(), input(385, "Shark", 100, 300, 10, T))), "edit reports the failure");
        check(log.entries(World.MAIN).equals(List.of(a)), "memory as before");
        check(Files.readString(folder.resolve("flips.json")).equals(before), "file as before");
        check(noTemps(folder), "no temporary files are left after a failure");
    }

    private static void unreadable() throws Exception {
        Path folder = temp();
        Path inside = Files.createDirectories(folder.resolve("flips.json").resolve("x"));  // a folder cannot be read
        FlipLog log = new FlipLog(folder);
        check(!log.startupWarning().isEmpty(), "an unreadable file is mentioned");
        check(fails(() -> log.add(World.MAIN, input(1, "a", 1, 2, 1, T))), "no add");
        check(fails(() -> log.remove(List.of(1L))), "no remove");
        check(fails(() -> log.restore(List.of())), "no restore");
        check(fails(() -> log.importPlugin(pluginLog(row("a", 1, 1, 1, 2, T)), id -> null)), "no import");
        check(Files.isDirectory(inside), "not overwritten");
    }

    private static void damaged() throws Exception {
        Path folder = temp();
        Path file = folder.resolve("flips.json");
        FlipLog log = new FlipLog(folder);
        Entry a = log.add(World.MAIN, input(385, "Shark", 100, 200, 10, T));
        log.add(World.MAIN, input(379, "Lobster", 100, 200, 10, T + 1));
        String good = Files.readString(file);
        String backup = Files.readString(folder.resolve("flips.json.bak"));

        String cut = good.substring(0, good.lastIndexOf("\"Lobster\""));
        Files.writeString(file, cut);
        FlipLog half = new FlipLog(folder);
        check(half.entries(World.MAIN).equals(List.of(a)), "a cut file keeps the whole flips");
        check(half.startupWarning().contains("flips.json.damaged-"), "the copy is named");
        check(aside(folder) == 1 && Files.readString(file).equals(cut), "set aside, not rewritten");
        half.add(World.MAIN, input(1, "a", 1, 2, 1, T));
        check(Files.readString(folder.resolve("flips.json.bak")).equals(backup), "a damaged file is no backup");

        Files.writeString(file, good.replace("\"qty\": 10", "\"qty\": -1"));
        check(new FlipLog(folder).entries(World.MAIN).isEmpty() && aside(folder) == 2, "unusable entries are damage");
        Files.writeString(file, good.replace("\"version\": 1", "\"version\": 2"));
        FlipLog newer = new FlipLog(folder);
        check(newer.entries(World.MAIN).size() == 2 && newer.startupWarning().contains("newer") && aside(folder) == 3,
                "a newer file");
        Files.write(file, new byte[] {0, (byte) 0xff, 3});
        check(new FlipLog(folder).entries(World.MAIN).isEmpty() && aside(folder) == 4, "rubbish");
        Files.writeString(file, "");
        check(!new FlipLog(folder).startupWarning().isEmpty(), "an empty file is damage");
    }

    private static Path database(String... rows) throws Exception {
        Path file = temp().resolve("flips.db");
        try (Connection db = DriverManager.getConnection("jdbc:sqlite:" + file); Statement s = db.createStatement()) {
            s.execute("CREATE TABLE flips (id INTEGER PRIMARY KEY, item_id INTEGER, name TEXT, buy INTEGER, sell INTEGER,"
                    + " profit_unit INTEGER, qty INTEGER, est_profit INTEGER, roi_pct REAL, timeframe TEXT, ts INTEGER,"
                    + " status TEXT, notes TEXT)");
            for (String r : rows) {
                s.execute("INSERT INTO flips (item_id,name,buy,sell,profit_unit,qty,timeframe,ts,status,notes) VALUES (" + r + ")");
            }
        }
        return file;
    }

    private static void python() throws Exception {
        Path db = database(
                "0,'Shark',100,200,97,10,'manual'," + T + ",'open','good (HCW)'",
                "0,'Lobster',100,200,100,10,'manual'," + T + ",'open',NULL",
                "385,'Shark',100,0,0,5,'slot_advisor'," + (T + 9000) + ",'open','(HCW)'",
                "385,'Shark',100,200,96,3,'import'," + (T + 20000) + ",'closed',''",
                "385,'Shark',100,200,96,3,'import'," + (T + 20000) + ",'closed',''",
                "1,'Potion',100,200,96,3,'recipe'," + T + ",'closed',''",
                "385,'Shark',0,200,96,3,'manual'," + T + ",'closed',''",
                "385,'Shark',100,200,96,NULL,'manual'," + T + ",'closed',''",
                "385,'Shark',100,200,96,3,'manual',0,'closed',''");
        byte[] before = Files.readAllBytes(db);
        Path folder = temp();
        FlipLog log = new FlipLog(folder);
        Imported first = log.importPython(db);
        check(first.added() == 4 && first.known() == 0, "added: " + first);
        check(first.note().contains("1 recipe") && first.note().contains("3 rows"), "what was left out: " + first.note());
        List<Entry> hc = log.entries(World.HC);
        check(hc.size() == 2 && hc.get(1).notes().equals("good") && hc.get(0).notes().isEmpty(), "HC by the tag");
        check(!hc.get(1).open() && hc.get(1).profitUnit() == 97, "open status with a sell price is sold, profit kept");
        check(hc.get(0).open() && hc.get(0).profitUnit() == 0, "no sell price is open");
        check(log.entries(World.MAIN).size() == 2 && log.entries(World.MAIN).get(0).source().equals(FlipLog.PYTHON), "main");
        String saved = Files.readString(folder.resolve("flips.json"));
        Imported again = log.importPython(db);
        check(again.added() == 0 && again.known() == 4, "twice adds nothing: " + again);
        check(Files.readString(folder.resolve("flips.json")).equals(saved), "nothing new, nothing written");
        check(java.util.Arrays.equals(before, Files.readAllBytes(db)), "the database is not changed");
        check(!Files.exists(folder.resolve("flips.json.bak")), "one import is one save");
        check(fails(() -> log.importPython(db.resolveSibling("none.db"))), "missing database");
        check(!Files.exists(db.resolveSibling("none.db")), "and it is not created");
        Path other = temp().resolve("other.db");
        try (Connection c = DriverManager.getConnection("jdbc:sqlite:" + other); Statement s = c.createStatement()) {
            s.execute("CREATE TABLE something (a)");
        }
        check(fails(() -> log.importPython(other)), "missing table");
    }

    private static String row(String account, int item, long qty, long buy, long sell, long ts) {
        return "{" + (account.isEmpty() ? "" : "\"account\":\"" + account + "\",") + "\"itemId\":" + item + ",\"qty\":" + qty
                + ",\"buy\":" + buy + ",\"sell\":" + sell + ",\"ts\":" + ts + "}";
    }

    private static Path pluginLog(String... rows) throws IOException {
        Path folder = temp();
        Files.writeString(folder.resolve("flips-1.json"), "[" + String.join(",", rows) + "]");
        return folder;
    }

    private static void plugin() throws Exception {
        Path folder = pluginLog(row("abc", 385, 10, 100, 200, T), row("abc__hc", 385, 10, 100, 200, T),
                row("", 385, 99, 100, 200, T + 50_000), row("abc", 379, 1, 100, 200, T + 90_000),
                row("abc", 4151, 0, 100, 200, T), "7");
        Files.writeString(folder.resolve("flips.json"), "[" + row("abc", 385, 10, 100, 200, T) + "]");
        Files.writeString(folder.resolve("flips-accounts.json"), "not json");
        Files.writeString(folder.resolve("flips-dev.json"), "[" + row("dev", 2, 1, 1, 2, T) + "]");
        FlipLog log = new FlipLog(temp());
        Imported first = log.importPlugin(folder, id -> id == 385 ? "Shark" : null);
        check(first.added() == 3 && first.known() == 0, "plugin added: " + first);
        check(first.note().contains("1 row"), "unusable counted: " + first.note());
        check(log.entries(World.HC).size() == 1 && log.entries(World.MAIN).size() == 2, "account ending in __hc is HC");
        check(log.entries(World.MAIN).get(0).name().equals("Item 379"), "unknown name");
        check(log.entries(World.MAIN).get(1).profitUnit() == 96, "profit after tax");
        check(log.importPlugin(folder, id -> "Shark").added() == 0, "twice adds nothing");
        Files.writeString(folder.resolve("flips-2.json"), "[" + row("x", 5, 1, 1, 2, T));
        FlipLog empty = new FlipLog(temp());
        check(fails(() -> empty.importPlugin(folder, id -> null)) && empty.entries(World.MAIN).isEmpty(),
                "a broken file adds nothing");
        check(fails(() -> empty.importPlugin(temp().resolve("none"), id -> null)), "no log");
    }

    private static void twins() throws Exception {
        FlipLog log = new FlipLog(temp());
        log.importPlugin(pluginLog(row("a", 385, 10, 100, 200, T)), id -> "Shark");
        Path later = pluginLog(row("a", 385, 10, 101, 199, T + 600), row("a", 385, 10, 102, 198, T + 800));
        Imported r = log.importPlugin(later, id -> "Shark");
        check(r.added() == 1 && r.known() == 1, "a stored trade pairs once, the source's own never: " + r);
        r = log.importPlugin(later, id -> "Shark");
        check(r.added() == 0 && r.known() == 2, "again: " + r);
        r = log.importPlugin(pluginLog(row("a", 385, 10, 100, 200, T), row("a", 385, 10, 103, 200, T - 200)), id -> "Shark");
        check(r.added() == 1 && r.known() == 1, "the equal one takes its partner first: " + r);
        r = log.importPlugin(pluginLog(row("a", 385, 11, 100, 200, T), row("a", 385, 10, 100, 200, T + 5000),
                row("a__hc", 385, 10, 100, 200, T)), id -> "Shark");
        check(r.added() == 3, "other quantity, too late, other world: " + r);

        FlipLog hand = new FlipLog(temp());
        Entry typed = hand.add(World.MAIN, input(0, "shark", 100, 200, 10, T + 300));
        Path one = pluginLog(row("a", 385, 10, 100, 200, T));
        check(hand.importPlugin(one, id -> "Shark").added() == 0, "typed by hand and imported is one trade");
        hand.remove(List.of(typed.id()));
        check(hand.importPlugin(one, id -> "Shark").added() == 0, "and stays deleted");
        FlipLog open = new FlipLog(temp());
        open.add(World.MAIN, input(385, "Shark", 100, 0, 10, T + 300));
        check(open.importPlugin(one, id -> "Shark").added() == 1, "an open flip is no twin of a finished one");
        FlipLog names = new FlipLog(temp());
        names.importPython(database("0,'Shark',100,200,96,10,'manual'," + T + ",'open',''"));
        check(names.importPython(database("0,'Trout',100,200,96,10,'manual'," + (T + 60) + ",'open',''")).added() == 1,
                "without ids the name tells items apart");
    }

    private static void partialFills() throws Exception {
        Path folder = pluginLog(row("a", 385, 10, 100, 200, T), row("a", 385, 20, 100, 200, T + 1700),
                row("a", 385, 30, 100, 200, T + 3400), row("a", 379, 1, 100, 200, T + 10),
                row("a", 385, 5, 100, 200, T + 6000), row("a", 385, 5, 100, 201, T + 3500),
                row("a__hc", 385, 10, 100, 200, T));
        FlipLog log = new FlipLog(temp());
        Imported r = log.importPlugin(folder, id -> "Item");
        check(r.added() == 5, "three fills become one: " + r);
        Entry big = log.entries(World.MAIN).stream().filter(e -> e.qty() == 60).findFirst().orElse(null);
        check(big != null && big.time() == T + 3400 && big.trades().size() == 3 && big.profitUnit() == 96, "merged: " + big);
        r = log.importPlugin(folder, id -> "Item");
        check(r.added() == 0 && r.known() == 7, "every fill is known: " + r);
        FlipLog notes = new FlipLog(temp());
        r = notes.importPython(database("385,'Shark',100,200,96,1,'import'," + T + ",'closed','a'",
                "385,'Shark',100,200,96,1,'import'," + (T + 1) + ",'closed','b'",
                "385,'Shark',100,200,98,1,'import'," + (T + 2) + ",'closed','a'"));
        check(r.added() == 3, "other note or profit stays apart: " + r);
    }

    private static void deletedAndRestored() throws Exception {
        Path folder = temp();
        FlipLog log = new FlipLog(folder);
        Path source = pluginLog(row("a", 385, 10, 100, 200, T), row("a", 385, 20, 100, 200, T + 60));
        log.importPlugin(source, id -> "Shark");
        Entry merged = log.entries(World.MAIN).get(0);
        Entry edited = log.edit(merged.id(), input(385, "Shark", 90, 200, 7, T + 9999));
        check(edited.trades().equals(merged.trades()) && log.importPlugin(source, id -> "Shark").added() == 0,
                "an edited import is not imported again");
        List<Entry> removed = log.remove(List.of(merged.id(), 999L));
        check(removed.equals(List.of(edited)) && log.entries(World.MAIN).isEmpty(), "removed");
        log = new FlipLog(folder);
        Imported r = log.importPlugin(source, id -> "Shark");
        check(r.added() == 0 && r.known() == 2, "deleted stays deleted: " + r);
        check(log.importPlugin(pluginLog(row("a", 385, 10, 99, 200, T + 30)), id -> "Shark").added() == 0,
                "also a near copy of a deleted trade");
        log.restore(removed);
        log.restore(removed);
        check(log.entries(World.MAIN).equals(removed), "restored once, as it was");
        check(log.importPlugin(source, id -> "Shark").added() == 0, "restore then import does not double");
        check(!Files.readString(folder.resolve("flips.json")).contains("\"deleted\": [\n    \""), "nothing left as deleted");
        Entry next = log.add(World.MAIN, input(1, "a", 1, 2, 1, T));
        check(next.id() > merged.id(), "ids are not used again");
    }

    private static void threads() throws Exception {
        Path folder = temp();
        FlipLog log = new FlipLog(folder);
        List<Thread> threads = new ArrayList<>();
        boolean[] failed = {false};
        for (int n = 0; n < 4; n++) {
            threads.add(new Thread(() -> {
                try {
                    for (int i = 0; i < 10; i++) {
                        log.add(World.MAIN, input(1, "a", 1, 2, 1, T));
                        log.entries(World.MAIN);
                    }
                } catch (IOException | RuntimeException e) {
                    failed[0] = true;
                }
            }));
        }
        threads.forEach(Thread::start);
        for (Thread t : threads) {
            t.join();
        }
        check(!failed[0] && log.entries(World.MAIN).size() == 40, "all added");
        check(new FlipLog(folder).entries(World.MAIN).stream().map(Entry::id).distinct().count() == 40, "all saved");
    }

    private interface Change {
        void run() throws Exception;
    }

    private static boolean fails(Change change) throws Exception {
        try {
            change.run();
            return false;
        } catch (IOException e) {
            return e.getMessage() != null && !e.getMessage().isEmpty();
        }
    }

    private static long aside(Path folder) throws IOException {
        try (Stream<Path> files = Files.list(folder)) {
            return files.filter(f -> f.getFileName().toString().startsWith("flips.json.damaged-")).count();
        }
    }

    private static boolean noTemps(Path folder) throws IOException {
        try (Stream<Path> files = Files.list(folder)) {
            return files.noneMatch(f -> f.getFileName().toString().endsWith(".tmp"));
        }
    }

    private static void check(boolean ok, String what) {
        if (!ok) {
            failures++;
            System.out.println("FAILED: " + what);
        }
    }
}
