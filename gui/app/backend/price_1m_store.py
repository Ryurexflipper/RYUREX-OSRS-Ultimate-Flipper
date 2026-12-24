"""
price_1m_store.py
Lossless storage for the 1-minute OSRS Wiki /latest series.

Layout
  price_history_1m          hot table, one row per item per changed poll (recent HOT_DAYS only)
  price_history_1m_archive  cold table, one compressed blob per (item_id, UTC day), kept forever

Nothing is ever deleted: compaction moves hot rows older than the hot window into the archive blob for
that item and day, in one transaction (write the merged blob, then delete the hot rows it now holds).
Re-running it, or interrupting it half way, is safe: a day is merged by timestamp, so rows already in
the blob are not doubled.

Blob format (version 1): b"\x01" + zlib( varint(n) + five column streams ), each column zigzag
delta-encoded as varints: ts, low, high, lowTime, highTime (missing values stored as 0).
"""
from __future__ import annotations

import os
import sqlite3
import time
import zlib
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

HOT_TABLE = "price_history_1m"
ARCHIVE_TABLE = "price_history_1m_archive"
META_TABLE = "price_1m_meta"
REFRESH_INTERVAL = 60
DAY = 86_400
HOT_DAYS = max(1, int(os.environ.get("RYUREX_1M_HOT_DAYS", "7") or 7))
BLOB_VERSION = 1

# (ts, low, high, lowTime, highTime)
Point = Tuple[int, int, int, int, int]


# ---------------------------------------------------------------- schema

def ensure_schema(conn: sqlite3.Connection) -> None:
    c = conn.cursor()
    c.execute(f"""CREATE TABLE IF NOT EXISTS {HOT_TABLE} (
                    item_id INTEGER, name TEXT, ts INTEGER,
                    low INTEGER, high INTEGER)""")
    # lowTime/highTime: when the wiki says the last trade happened. Nullable, so old rows stay valid.
    cols = {row[1] for row in c.execute(f"PRAGMA table_info({HOT_TABLE})")}
    for col in ("lowTime", "highTime"):
        if col not in cols:
            c.execute(f"ALTER TABLE {HOT_TABLE} ADD COLUMN {col} INTEGER")
    c.execute(f"CREATE INDEX IF NOT EXISTS idx_price_1m_item_ts ON {HOT_TABLE}(item_id, ts)")
    c.execute(f"CREATE INDEX IF NOT EXISTS idx_price_1m_ts ON {HOT_TABLE}(ts)")
    c.execute(f"""CREATE TABLE IF NOT EXISTS {ARCHIVE_TABLE} (
                    item_id INTEGER NOT NULL,
                    day INTEGER NOT NULL,
                    n INTEGER NOT NULL,
                    first_ts INTEGER NOT NULL,
                    last_ts INTEGER NOT NULL,
                    data BLOB NOT NULL,
                    PRIMARY KEY (item_id, day)) WITHOUT ROWID""")
    c.execute(f"""CREATE TABLE IF NOT EXISTS {META_TABLE} (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    last_ts INTEGER, attempt_ts INTEGER, interval_sec INTEGER,
                    written INTEGER, ok INTEGER)""")
    conn.commit()


# ---------------------------------------------------------------- refresh status (one row, public data only)

def record_status(conn: sqlite3.Connection, *, ok: bool, written: int = 0, ts: Optional[int] = None,
                  interval: int = REFRESH_INTERVAL) -> None:
    """Record one collector poll. ``last_ts`` only moves on success; ``attempt_ts`` always moves."""
    now = int(ts if ts is not None else time.time())
    conn.execute(
        f"""INSERT INTO {META_TABLE} (id, last_ts, attempt_ts, interval_sec, written, ok)
            VALUES (1, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
              last_ts = CASE WHEN excluded.ok = 1 THEN excluded.last_ts ELSE {META_TABLE}.last_ts END,
              attempt_ts = excluded.attempt_ts, interval_sec = excluded.interval_sec,
              written = CASE WHEN excluded.ok = 1 THEN excluded.written ELSE {META_TABLE}.written END,
              ok = excluded.ok""",
        (now if ok else None, now, int(interval), int(written), 1 if ok else 0),
    )
    conn.commit()


def read_status(conn: sqlite3.Connection, now: Optional[float] = None) -> Dict[str, object]:
    """{lastTs, intervalSec, nextTs, written, ok}; all null/false before the collector has ever run."""
    now = int(now if now is not None else time.time())
    row = None
    try:
        row = conn.execute(
            f"SELECT last_ts, interval_sec, written, ok FROM {META_TABLE} WHERE id = 1").fetchone()
    except sqlite3.Error:
        row = None
    if not row or row[0] is None:
        return {"lastTs": None, "intervalSec": REFRESH_INTERVAL, "nextTs": None, "written": 0, "ok": False, "now": now}
    last_ts, interval, written, ok = int(row[0]), int(row[1] or REFRESH_INTERVAL), int(row[2] or 0), bool(row[3])
    return {"lastTs": last_ts, "intervalSec": interval, "nextTs": last_ts + interval,
            "written": written, "ok": ok, "now": now}


def read_status_from_path(db_path: str, now: Optional[float] = None) -> Dict[str, object]:
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=2)
    except sqlite3.Error:
        return read_status(sqlite3.connect(":memory:"), now)
    try:
        return read_status(conn, now)
    finally:
        conn.close()


# ---------------------------------------------------------------- dedupe

def changed_points(latest: Dict[str, dict], last_state: Dict[int, tuple], ts: int) -> List[tuple]:
    """Rows to insert for one /latest poll: only items whose high/low/lowTime/highTime changed.

    Updates ``last_state`` in place. Returns (item_id, ts, low, high, lowTime, highTime) tuples."""
    out = []
    for str_id, m in (latest or {}).items():
        try:
            iid = int(str_id)
        except (TypeError, ValueError):
            continue
        state = (m.get("low"), m.get("high"), m.get("lowTime"), m.get("highTime"))
        if state[0] is None and state[1] is None:
            continue
        if last_state.get(iid) == state:
            continue
        last_state[iid] = state
        out.append((iid, int(ts), int(state[0] or 0), int(state[1] or 0), state[2], state[3]))
    return out


def load_last_state(conn: sqlite3.Connection, since_ts: int) -> Dict[int, tuple]:
    """Seed the dedupe state from the newest hot row per item (so a restart does not rewrite every item)."""
    state: Dict[int, tuple] = {}
    try:
        rows = conn.execute(
            f"SELECT item_id, low, high, lowTime, highTime, MAX(ts) FROM {HOT_TABLE} WHERE ts >= ? GROUP BY item_id",
            (int(since_ts),),
        ).fetchall()
    except sqlite3.Error:
        return state
    for iid, low, high, lt, ht, _ in rows:
        state[int(iid)] = (low, high, lt, ht)
    return state


# ---------------------------------------------------------------- codec

def _zz(v: int) -> int:
    return (v << 1) ^ (v >> 63) if v < 0 else v << 1


def _unzz(v: int) -> int:
    return (v >> 1) ^ -(v & 1)


def _put_varint(buf: bytearray, v: int) -> None:
    while v >= 0x80:
        buf.append((v & 0x7F) | 0x80)
        v >>= 7
    buf.append(v)


def _get_varint(data: bytes, pos: int) -> Tuple[int, int]:
    result = shift = 0
    while True:
        b = data[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, pos
        shift += 7


def encode_points(points: Sequence[Sequence[Optional[int]]]) -> bytes:
    """Lossless: points sorted by ts, each (ts, low, high, lowTime, highTime); None stored as 0."""
    pts = sorted(((int(p[0]),) + tuple(int(x or 0) for x in p[1:5]) for p in points), key=lambda p: p[0])
    raw = bytearray()
    _put_varint(raw, len(pts))
    for col in range(5):
        prev = 0
        for p in pts:
            v = p[col]
            _put_varint(raw, _zz(v - prev))
            prev = v
    return bytes([BLOB_VERSION]) + zlib.compress(bytes(raw), 9)


def decode_points(blob: bytes) -> List[Point]:
    if not blob:
        return []
    if blob[0] != BLOB_VERSION:
        raise ValueError(f"unknown 1m blob version {blob[0]}")
    data = zlib.decompress(blob[1:])
    n, pos = _get_varint(data, 0)
    cols: List[List[int]] = []
    for _ in range(5):
        prev = 0
        col = []
        for _ in range(n):
            d, pos = _get_varint(data, pos)
            prev += _unzz(d)
            col.append(prev)
        cols.append(col)
    return list(zip(*cols)) if n else []


# ---------------------------------------------------------------- compaction

def compact(conn: sqlite3.Connection, now: Optional[float] = None, hot_days: int = HOT_DAYS,
            max_groups: int = 0) -> int:
    """Move hot rows from whole UTC days older than the hot window into the archive.

    One transaction per (item, day): merged blob written, then those hot rows deleted. Returns groups moved."""
    now = int(now if now is not None else time.time())
    cutoff = (now // DAY - hot_days) * DAY  # start of the oldest day that stays hot
    groups = conn.execute(
        f"SELECT DISTINCT item_id, ts / {DAY} FROM {HOT_TABLE} WHERE ts < ?", (cutoff,)
    ).fetchall()
    conn.commit()  # close any implicit transaction so BEGIN below is ours
    moved = 0
    for item_id, day in groups:
        lo, hi = day * DAY, (day + 1) * DAY
        try:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute(
                f"SELECT ts, low, high, lowTime, highTime FROM {HOT_TABLE} WHERE item_id=? AND ts>=? AND ts<? ORDER BY ts",
                (item_id, lo, hi),
            ).fetchall()
            old = conn.execute(
                f"SELECT data FROM {ARCHIVE_TABLE} WHERE item_id=? AND day=?", (item_id, day)
            ).fetchone()
            merged: Dict[int, tuple] = {p[0]: p for p in (decode_points(old[0]) if old else [])}
            for r in rows:
                merged[int(r[0])] = r
            pts = [merged[k] for k in sorted(merged)]
            if pts:
                conn.execute(
                    f"INSERT OR REPLACE INTO {ARCHIVE_TABLE} (item_id, day, n, first_ts, last_ts, data) VALUES (?,?,?,?,?,?)",
                    (item_id, day, len(pts), int(pts[0][0]), int(pts[-1][0]), encode_points(pts)),
                )
            conn.execute(f"DELETE FROM {HOT_TABLE} WHERE item_id=? AND ts>=? AND ts<?", (item_id, lo, hi))
            conn.execute("COMMIT")
            moved += 1
        except Exception:
            conn.execute("ROLLBACK")
            raise
        if max_groups and moved >= max_groups:
            break
    return moved


# ---------------------------------------------------------------- reads

def read_points(conn: sqlite3.Connection, item_id: int, start_ts: int = 0, end_ts: int = 0) -> List[Point]:
    """Every stored 1-minute point for an item in [start_ts, end_ts] (0 = open), archive plus hot, sorted, deduped."""
    end_ts = int(end_ts or 2**62)
    start_ts = int(start_ts or 0)
    merged: Dict[int, Point] = {}
    try:
        for (blob,) in conn.execute(
            f"SELECT data FROM {ARCHIVE_TABLE} WHERE item_id=? AND last_ts>=? AND first_ts<=? ORDER BY day",
            (int(item_id), start_ts, end_ts),
        ):
            for p in decode_points(blob):
                if start_ts <= p[0] <= end_ts:
                    merged[p[0]] = p
    except sqlite3.OperationalError:
        pass  # no archive table yet
    try:
        hot = conn.execute(
            f"SELECT ts, low, high, lowTime, highTime FROM {HOT_TABLE} WHERE item_id=? AND ts>=? AND ts<=? ORDER BY ts",
            (int(item_id), start_ts, end_ts),
        )
    except sqlite3.OperationalError as exc:
        if "no such table" not in str(exc):
            raise
        hot = ()  # the 1-minute collector has never run on this PC
    for r in hot:
        merged[int(r[0])] = (int(r[0]), int(r[1] or 0), int(r[2] or 0), int(r[3] or 0), int(r[4] or 0))
    return [merged[k] for k in sorted(merged)]


def chart_rows(points: Iterable[Sequence[int]]) -> List[Dict[str, int]]:
    """1-minute points in the chart row shape used by /api/v1/local/charts (no volume in /latest)."""
    out = []
    for p in points:
        low, high = int(p[1] or 0), int(p[2] or 0)
        if high <= 0 < low:
            high = low
        elif low <= 0 < high:
            low = high
        if high <= 0 and low <= 0:
            continue
        out.append({"timestamp": int(p[0]), "avg_high": high, "avg_low": low, "high_vol": 0, "low_vol": 0})
    return out


def merge_with_fallback(minute_rows: List[Dict[str, int]], coarse_rows: List[Dict[str, int]]) -> List[Dict[str, int]]:
    """One series: coarse (5m wiki) rows only before the first 1-minute point, then every 1-minute point."""
    if not minute_rows:
        return sorted(coarse_rows, key=lambda r: r["timestamp"])
    first = min(r["timestamp"] for r in minute_rows)
    seen: Dict[int, Dict[str, int]] = {r["timestamp"]: r for r in coarse_rows if r["timestamp"] < first}
    for r in minute_rows:
        seen[r["timestamp"]] = r
    return [seen[k] for k in sorted(seen)]


def bucket_rows(points: Iterable[Sequence[int]], bucket_sec: int) -> List[Dict[str, int]]:
    """Candles of `bucket_sec` built from 1-minute points (epoch-aligned, like the wiki's buckets).

    avg_low / avg_high are the mean of the minute values in the bucket (buy = low side, sell = high side);
    buy_open/buy_high/buy_low/buy_close and sell_* carry the OHLC. Volume is 0 here (/latest has none);
    merge_buckets copies the wiki's volume for the same bucket when it has one."""
    bucket_sec = max(60, int(bucket_sec))
    buckets: Dict[int, Dict[str, list]] = {}
    for p in points:
        ts, low, high = int(p[0]), int(p[1] or 0), int(p[2] or 0)
        b = buckets.setdefault(ts - ts % bucket_sec, {"low": [], "high": []})
        if low > 0:
            b["low"].append(low)
        if high > 0:
            b["high"].append(high)
    out = []
    for start in sorted(buckets):
        lows, highs = buckets[start]["low"] or buckets[start]["high"], buckets[start]["high"] or buckets[start]["low"]
        if not lows:
            continue
        out.append({
            "timestamp": start,
            "avg_low": round(sum(lows) / len(lows)),
            "avg_high": round(sum(highs) / len(highs)),
            "buy_open": lows[0], "buy_high": max(lows), "buy_low": min(lows), "buy_close": lows[-1],
            "sell_open": highs[0], "sell_high": max(highs), "sell_low": min(highs), "sell_close": highs[-1],
            "high_vol": 0, "low_vol": 0,
            "points": len(lows),
            "source": "1m",
        })
    return out


def merge_buckets(derived: List[Dict[str, int]], coarse: List[Dict[str, int]]) -> List[Dict[str, int]]:
    """Derived (own 1m) candles win where they exist; wiki candles fill the rest. Wiki volume is kept."""
    by_ts: Dict[int, Dict[str, int]] = {int(r["timestamp"]): dict(r) for r in coarse}
    for r in derived:
        ts = int(r["timestamp"])
        wiki = by_ts.get(ts)
        row = dict(r)
        if wiki:
            row["high_vol"] = int(wiki.get("high_vol", 0) or 0)
            row["low_vol"] = int(wiki.get("low_vol", 0) or 0)
        by_ts[ts] = row
    return [by_ts[k] for k in sorted(by_ts)]
