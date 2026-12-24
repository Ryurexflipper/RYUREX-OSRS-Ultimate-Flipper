"""1-minute archiver: polls the OSRS Wiki /latest endpoint (one bulk call for every item) every 60 seconds.

Only items whose high/low/lowTime/highTime changed since the last poll are written. Nothing is ever deleted:
once a day, hot rows older than the hot window (RYUREX_1M_HOT_DAYS, default 7) are compacted losslessly
into per-item-per-day compressed blobs (see app/backend/price_1m_store.py).
"""
import asyncio
import logging
import sqlite3
import sys
import time
from pathlib import Path

import httpx

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("1m_collector")

BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent.parent
GUI_DIR = Path(__file__).resolve().parents[4]
if str(GUI_DIR) not in sys.path:
    sys.path.insert(0, str(GUI_DIR))
DB_FILE = BASE_DIR / "data" / "ryurex_flipper.db"

from app.backend import price_1m_store as store  # noqa: E402

try:
    from app.backend.wiki_client import USER_AGENT
except Exception:  # pragma: no cover - keep the archiver running even if the client import fails
    USER_AGENT = "RYUREXUltimateFlipper-StatEngine/2.0"

LATEST_URL = "https://prices.runescape.wiki/api/v1/osrs/latest"
COMPACT_EVERY = 60  # polls (~1 hour); compaction only moves whole days, so most runs are no-ops


def insert_rows(conn: sqlite3.Connection, rows) -> None:
    conn.executemany(
        "INSERT INTO price_history_1m (item_id, ts, low, high, lowTime, highTime) VALUES (?,?,?,?,?,?)", rows
    )
    conn.commit()


def _record_failure() -> None:
    try:
        with sqlite3.connect(DB_FILE, timeout=30) as conn:
            store.record_status(conn, ok=False)
    except Exception as exc:  # status is best effort; never stop the collector
        logger.debug("could not record failed poll: %s", exc)


async def fetch_and_store_1m_data():
    logger.info(f"Starting 1-minute collector daemon. DB Path: {DB_FILE}")
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_FILE, timeout=30) as conn:
        store.ensure_schema(conn)
        last_state = store.load_last_state(conn, int(time.time()) - 2 * store.DAY)

    counter = COMPACT_EVERY - 1  # compact soon after start
    async with httpx.AsyncClient(timeout=30, headers={"User-Agent": USER_AGENT}) as client:
        while True:
            start_time = time.time()
            try:
                res = await client.get(LATEST_URL)
                if res.status_code == 200:
                    rows = store.changed_points(res.json().get("data", {}), last_state, int(time.time()))
                    with sqlite3.connect(DB_FILE, timeout=30) as conn:
                        if rows:
                            insert_rows(conn, rows)
                        store.record_status(conn, ok=True, written=len(rows))
                    logger.debug("Stored %d changed 1m points", len(rows))
                else:
                    logger.warning("/latest returned HTTP %s", res.status_code)
                    _record_failure()
            except Exception as e:
                logger.error(f"1-Min Poll task failed: {e}")
                _record_failure()

            counter += 1
            if counter >= COMPACT_EVERY:
                counter = 0
                try:
                    conn = sqlite3.connect(DB_FILE, timeout=60)
                    try:
                        moved = store.compact(conn)
                    finally:
                        conn.close()
                    if moved:
                        logger.info("Compacted %d item-days of 1m data into the archive", moved)
                except Exception as e:
                    logger.error(f"Compaction failed (will retry next hour): {e}")

            await asyncio.sleep(max(0.0, 60.0 - (time.time() - start_time)))


if __name__ == "__main__":
    try:
        asyncio.run(fetch_and_store_1m_data())
    except KeyboardInterrupt:
        logger.info("1m collector stopped by user.")
