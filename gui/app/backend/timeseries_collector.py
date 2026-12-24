"""
timeseries_collector.py
Fetches 5-minute OSRS GE price timeseries for all items and stores
the most-recent snapshot in the flipper's price_snapshots table.

Ported and adapted from:
  Research to Use/OSRS-Market-Predictor-master/scripts/fetch_data.py
"""
from __future__ import annotations
import asyncio
import logging
import sqlite3

logger = logging.getLogger(__name__)

try:
    import aiohttp
    HAS_AIOHTTP = True
except ImportError:
    HAS_AIOHTTP = False

BASE_URL    = "https://prices.runescape.wiki/api/v1/osrs"   # main game; kept for older imports
try:
    from app.backend import hcw  # HCW: per-world feed and snapshot table live in one module
except ImportError:
    import hcw  # type: ignore

WORLD_FEEDS = hcw.FEEDS
HEADERS     = {"User-Agent": "RYUREXUltimateFlipper - TimeseriesCollector"}
MAX_RETRIES = 5
RETRY_DELAY = 2   # seconds; multiplied by attempt number


class TimeseriesCollector:
    """
    Collects 5-minute OSRS GE timeseries data and stores snapshots in
    the flipper's price_snapshots table (via the shared sqlite3 connection).
    """

    def __init__(self, conn: sqlite3.Connection, timestep: str = "5m", world: str = "main"):
        world = hcw.normalize_world(world)
        self.conn     = conn
        self.timestep = timestep
        self.world    = world
        self.base_url, self.table = WORLD_FEEDS[world]
        self._ensure_table()
        self._no_data: set = set()   # items with no API data — skip on future runs

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    async def fetch_all(self) -> int:
        """
        Fetch timeseries for every GE item and persist the latest snapshot.
        Returns the number of items that produced at least one data point.
        Uses asyncio.gather with a semaphore to bound concurrency at 20 concurrent requests.
        """
        if not HAS_AIOHTTP:
            logger.warning(
                "aiohttp is not installed — timeseries collection disabled. "
                "Run: pip install aiohttp"
            )
            return 0

        async with aiohttp.ClientSession() as session:
            mapping = await self._fetch_mapping(session)
            if not mapping:
                logger.error("TimeseriesCollector: mapping fetch returned empty list")
                return 0

            if self.world != "main":
                # HCW (v2 feed): the market is thin, v2 /timeseries bars are often one-sided (null high or low) and
                # takes `lookback`, not `timestep`. One bulk /latest call gives every traded item's last high/low,
                # which is all a snapshot needs - no per-item series requests.
                return await self._collect_from_latest(session, mapping)

            sem = asyncio.Semaphore(20)

            async def _bounded_fetch(item: dict) -> int:
                iid = item.get("id")
                name = item.get("name", f"ID {iid}")
                if iid in self._no_data:
                    return 0
                async with sem:
                    rows = await self._fetch_timeseries(session, iid, name)
                if rows:
                    self._save_snapshot(iid, name, rows)
                    return 1
                else:
                    self._no_data.add(iid)
                    return 0

            results = await asyncio.gather(*[_bounded_fetch(item) for item in mapping], return_exceptions=False)
            success = sum(results)

        logger.info("TimeseriesCollector[%s]: cycle done — %d items updated", self.world, success)
        return success

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _ensure_table(self) -> None:
        """Create the per-world snapshot table (the main one is created by the engine at startup)."""
        if not self.conn or self.table == "price_snapshots":
            return
        try:
            cur = self.conn.cursor()
            cur.execute(f"""CREATE TABLE IF NOT EXISTS {self.table} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL,
                item_name TEXT NOT NULL,
                buy_price INTEGER NOT NULL,
                sell_price INTEGER NOT NULL,
                margin INTEGER NOT NULL,
                buy_volume INTEGER DEFAULT 0,
                sell_volume INTEGER DEFAULT 0,
                total_volume INTEGER DEFAULT 0,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )""")
            cur.execute(f"CREATE INDEX IF NOT EXISTS idx_{self.table}_item_ts ON {self.table}(item_id, timestamp DESC)")
            self.conn.commit()
        except Exception as exc:
            logger.error("TimeseriesCollector: could not create %s: %s", self.table, exc)

    async def _collect_from_latest(self, session: "aiohttp.ClientSession", mapping: list) -> int:
        """Snapshot every item that has both a high and a low in /latest. Returns the number saved."""
        try:
            timeout = aiohttp.ClientTimeout(total=30)
            async with session.get(f"{self.base_url}/latest", headers=HEADERS, timeout=timeout) as r:
                if r.status != 200:
                    logger.error("TimeseriesCollector[%s]: latest HTTP %s", self.world, r.status)
                    return 0
                latest = (await r.json()).get("data", {})
        except Exception as exc:
            logger.error("TimeseriesCollector[%s]: latest error: %s", self.world, exc)
            return 0
        names = {m.get("id"): m.get("name") for m in mapping}
        saved = 0
        for key, v in latest.items():
            iid = int(key)
            hi, lo = int(v.get("high") or 0), int(v.get("low") or 0)
            if hi > 0 and lo > 0 and iid in names:
                self._save_snapshot(iid, names[iid] or f"ID {iid}", [(hi, lo)])
                saved += 1
        logger.info("TimeseriesCollector[%s]: cycle done - %d items updated", self.world, saved)
        return saved

    async def _fetch_mapping(self, session: "aiohttp.ClientSession") -> list:
        try:
            timeout = aiohttp.ClientTimeout(total=30)
            async with session.get(
                f"{self.base_url}/mapping", headers=HEADERS, timeout=timeout
            ) as r:
                if r.status == 200:
                    return await r.json()
        except Exception as exc:
            logger.error("TimeseriesCollector: mapping error: %s", exc)
        return []

    async def _fetch_timeseries(
        self,
        session: "aiohttp.ClientSession",
        item_id: int,
        item_name: str,
    ) -> list:
        """
        Returns a list of (high_price, low_price) tuples (one per candle),
        or an empty list if no data is available.
        """
        url = f"{self.base_url}/timeseries?timestep={self.timestep}&id={item_id}"

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                timeout = aiohttp.ClientTimeout(total=15)
                async with session.get(url, headers=HEADERS, timeout=timeout) as r:
                    if r.status == 200:
                        data = await r.json()
                        raw  = data.get("data", {})
                        if not raw:
                            return []
                        candles = raw.values() if isinstance(raw, dict) else raw
                        result  = []
                        for v in candles:
                            hi = int(v.get("avgHighPrice") or 0)
                            lo = int(v.get("avgLowPrice")  or 0)
                            if hi > 0 and lo > 0:
                                result.append((hi, lo))
                        return result
                    elif r.status == 429:
                        await asyncio.sleep(RETRY_DELAY * attempt)
                        continue
                    else:
                        # Non-retryable error status
                        return []
            except asyncio.TimeoutError:
                logger.debug(
                    "TimeseriesCollector: timeout %s attempt %d/%d",
                    item_name, attempt, MAX_RETRIES,
                )
            except Exception as exc:
                logger.debug("TimeseriesCollector: error %s: %s", item_name, exc)

            # Only sleep on retryable failure paths (timeout / exception)
            if attempt < MAX_RETRIES:
                await asyncio.sleep(RETRY_DELAY * attempt)

        logger.info(
            "TimeseriesCollector: no data for %s after %d retries",
            item_name, MAX_RETRIES,
        )
        return []

    def _save_snapshot(self, item_id: int, item_name: str, rows: list):
        """
        Persists only the *most-recent* (high, low) candle to price_snapshots.
        Old rows for this item are pruned to a rolling window of 500 entries.
        """
        if not self.conn or not rows:
            return
        try:
            high, low = rows[-1]   # latest candle only
            margin    = high - low
            cur       = self.conn.cursor()
            cur.execute(
                f"""INSERT INTO {self.table}
                   (item_id, item_name, buy_price, sell_price, margin,
                    buy_volume, sell_volume, total_volume)
                   VALUES (?, ?, ?, ?, ?, 0, 0, 0)""",
                (item_id, item_name, low, high, margin),
            )
            # Prune to rolling window of 500 rows per item
            cur.execute(
                f"""DELETE FROM {self.table}
                   WHERE item_id = ?
                     AND id NOT IN (
                         SELECT id FROM {self.table}
                         WHERE item_id = ?
                         ORDER BY id DESC
                         LIMIT 500
                     )""",
                (item_id, item_id),
            )
            self.conn.commit()
        except Exception as exc:
            logger.error(
                "TimeseriesCollector: DB write error for %s: %s", item_name, exc
            )
