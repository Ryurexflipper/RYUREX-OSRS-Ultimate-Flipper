package bond.ryurexflipper.gui.core;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import org.sqlite.SQLiteConfig;

/**
 * Copies the Python app's price snapshots into the archive. The sources are only read, in short steps: the Python app
 * may be running and cannot write while a read is busy. Damaged parts of a file are skipped, never repaired.
 * In the snapshot tables buy_price is the wiki's low, sell_price its high and timestamp is UTC. Volumes are always 0.
 */
final class HistoryImport {
    private static final int SPAN = 50_000;
    private static final int SMALLEST_SPAN = 100;
    private static final int CORRUPT = 11, NOT_A_DATABASE = 26;
    private static final String[] TABLES = {"price_snapshots", "price_snapshots_hc"};  // index = World.ordinal()

    /** A snapshot: id in the source, item, Unix time, low, high. */
    private record Row(long id, long item, long time, long low, long high) {}

    private final Connection archive;
    private final Set<Path> unreadable = new LinkedHashSet<>(), damaged = new LinkedHashSet<>();
    private long added;

    private HistoryImport(Connection archive) {
        this.archive = archive;
    }

    /** problems is empty or sentences that start with a space. */
    record Result(long added, String problems) {}

    /** SQLException is only thrown for trouble with the archive itself. */
    static Result run(Connection archive, List<Path> sources) throws SQLException {
        HistoryImport run = new HistoryImport(archive);
        for (Path source : sources) {
            for (int world = 0; world < TABLES.length; world++) {
                run.copy(source.toAbsolutePath(), world);
            }
        }
        String status = "";
        if (!run.damaged.isEmpty()) {
            status += " Damaged parts of " + files(run.damaged.size()) + " were skipped.";
        }
        if (!run.unreadable.isEmpty()) {
            status += " " + files(run.unreadable.size()) + " could not be read this time.";
        }
        return new Result(run.added, status);
    }

    private static String files(int n) {
        return n + (n == 1 ? " database file" : " database files");
    }

    /** What was read of one table of one file. size and mtime are -1 while that is not finished. */
    private record Progress(long size, long mtime, long lastId, long lastTime) {}

    private void copy(Path file, int world) throws SQLException {
        String table = TABLES[world];
        long size, mtime;
        try {
            if (!Files.isRegularFile(file)) {
                return;
            }
            size = Files.size(file);
            mtime = Files.getLastModifiedTime(file).toMillis();
        } catch (IOException e) {
            unreadable.add(file);
            return;
        }
        Progress seen = progress(file, table);
        if (seen.size == size && seen.mtime == mtime) {
            return;
        }
        SQLiteConfig config = new SQLiteConfig();
        config.setReadOnly(true);
        config.setBusyTimeout(2000);
        try (Connection source = open(config, file)) {
            Long max = maxId(source, file, table);
            if (max == null) {
                return;
            }
            long lastId = seen.lastId, lastTime = seen.lastTime;
            if (replaced(source, table, max, lastId, lastTime)) {
                lastId = 0;
                lastTime = 0;
            }
            for (long from = lastId + 1; from <= max; from += SPAN) {
                List<Row> rows = new ArrayList<>();
                read(source, file, table, from, Math.min(from + SPAN, max + 1), rows);
                if (!rows.isEmpty()) {
                    Row last = rows.get(rows.size() - 1);
                    lastId = last.id;
                    lastTime = last.time;
                    store(world, rows, file, table, new Progress(-1, -1, lastId, lastTime));
                }
            }
            save(file, table, new Progress(size, mtime, lastId, lastTime));
        } catch (SourceException e) {
            Log.error("Could not read " + table + " of " + file.getFileName(), e.getCause());
            unreadable.add(file);
        }
    }

    /** Trouble with a source, to tell it apart from trouble with the archive. */
    @SuppressWarnings("serial")
    private static final class SourceException extends RuntimeException {
        SourceException(SQLException cause) {
            super(cause);
        }
    }

    private Connection open(SQLiteConfig config, Path file) {
        try {
            return config.createConnection("jdbc:sqlite:" + file);
        } catch (SQLException e) {
            throw new SourceException(e);
        }
    }

    private static boolean isDamage(SQLException e) {
        int code = e.getErrorCode() & 0xff;
        return code == CORRUPT || code == NOT_A_DATABASE;
    }

    /** The highest id, or null when there is nothing to read. */
    private Long maxId(Connection source, Path file, String table) {
        try {
            try (PreparedStatement q = source.prepareStatement(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?")) {
                q.setString(1, table);
                try (ResultSet r = q.executeQuery()) {
                    if (!r.next()) {
                        return null;
                    }
                }
            }
            try {
                return number(source, "SELECT max(id) FROM " + table);
            } catch (SQLException e) {
                if (!isDamage(e)) {
                    throw e;
                }
                damaged.add(file);
                return number(source, "SELECT seq FROM sqlite_sequence WHERE name = '" + table + "'");
            }
        } catch (SQLException e) {
            if (!isDamage(e)) {
                throw new SourceException(e);
            }
            Log.error("Damaged: " + file.getFileName(), e);
            damaged.add(file);
            return null;
        }
    }

    private static Long number(Connection db, String sql) throws SQLException {
        try (var s = db.createStatement(); ResultSet r = s.executeQuery(sql)) {
            if (!r.next()) {
                return null;
            }
            long n = r.getLong(1);
            return r.wasNull() ? null : n;
        }
    }

    /** True when the file is no longer the one read before (the Python app started a new one), so ids began again. */
    private static boolean replaced(Connection source, String table, long max, long lastId, long lastTime) {
        if (max < lastId) {
            return true;
        }
        try {
            Long time = number(source,
                    "SELECT CAST(strftime('%s', timestamp) AS INTEGER) FROM " + table + " WHERE id = " + lastId);
            return time != null && time != lastTime;
        } catch (SQLException e) {
            if (isDamage(e)) {
                return false;
            }
            throw new SourceException(e);
        }
    }

    /** Adds the usable rows with from &lt;= id &lt; to. A damaged range is halved until the damage is small. */
    private void read(Connection source, Path file, String table, long from, long to, List<Row> into) {
        int before = into.size();
        try (PreparedStatement q = source.prepareStatement("SELECT id, item_id, buy_price, sell_price,"
                + " CAST(strftime('%s', timestamp) AS INTEGER) FROM " + table
                + " WHERE id >= ? AND id < ? ORDER BY id")) {
            q.setLong(1, from);
            q.setLong(2, to);
            try (ResultSet r = q.executeQuery()) {
                while (r.next()) {
                    long id = r.getLong(1), item = r.getLong(2);
                    long low = r.getLong(3);
                    boolean missing = r.wasNull();
                    long high = r.getLong(4);
                    missing |= r.wasNull();
                    long time = r.getLong(5);
                    if (!missing && item > 0 && time > 0 && low >= 0 && high >= 0 && (low > 0 || high > 0)) {
                        into.add(new Row(id, item, time, low, high));
                    }
                }
            }
        } catch (SQLException e) {
            if (!isDamage(e)) {
                throw new SourceException(e);
            }
            damaged.add(file);
            into.subList(before, into.size()).clear();
            if (to - from > SMALLEST_SPAN) {
                long middle = (from + to) / 2;
                read(source, file, table, from, middle, into);
                read(source, file, table, middle, to, into);
            }
        }
    }

    /** The rows and how far we are, in one transaction, so closing the app halfway loses nothing. */
    private void store(int world, List<Row> rows, Path file, String table, Progress progress) throws SQLException {
        Row[] sorted = rows.toArray(Row[]::new);
        Arrays.sort(sorted, Comparator.comparingLong(Row::item).thenComparingLong(Row::time));  // faster to insert
        archive.setAutoCommit(false);
        try (PreparedStatement insert = archive.prepareStatement("INSERT OR IGNORE INTO price VALUES (?,?,?,?,?)")) {
            for (Row row : sorted) {
                insert.setInt(1, world);
                insert.setLong(2, row.item);
                insert.setLong(3, row.time);
                insert.setLong(4, row.low);
                insert.setLong(5, row.high);
                insert.addBatch();
            }
            long count = 0;
            for (int n : insert.executeBatch()) {
                count += Math.max(n, 0);
            }
            save(file, table, progress);
            archive.commit();
            added += count;
        } catch (SQLException e) {
            archive.rollback();
            throw e;
        } finally {
            archive.setAutoCommit(true);
        }
    }

    private Progress progress(Path file, String table) throws SQLException {
        try (PreparedStatement q = archive.prepareStatement(
                "SELECT size, mtime, last_id, last_time FROM source WHERE path = ? AND name = ?")) {
            q.setString(1, file.toString());
            q.setString(2, table);
            try (ResultSet r = q.executeQuery()) {
                return r.next() ? new Progress(r.getLong(1), r.getLong(2), r.getLong(3), r.getLong(4))
                        : new Progress(-1, -1, 0, 0);
            }
        }
    }

    private void save(Path file, String table, Progress p) throws SQLException {
        try (PreparedStatement s = archive.prepareStatement("INSERT OR REPLACE INTO source VALUES (?,?,?,?,?,?)")) {
            s.setString(1, file.toString());
            s.setString(2, table);
            s.setLong(3, p.size);
            s.setLong(4, p.mtime);
            s.setLong(5, p.lastId);
            s.setLong(6, p.lastTime);
            s.executeUpdate();
        }
    }
}
