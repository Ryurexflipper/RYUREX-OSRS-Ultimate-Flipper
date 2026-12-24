"""
Headless Timeseries Worker Setup
Runs the infinite fetching thread for 5m GE prices independent of the GUI.
"""
import os
import sys
import logging
import asyncio
import time
import sqlite3
import threading
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
log = logging.getLogger("ts_worker")

# Setup project root path dynamically
def _find_project_root() -> Path:
    start = Path(__file__).resolve().parent
    for candidate in (start, *start.parents):
        if (candidate / "app").is_dir() and (candidate / "data").is_dir() and (candidate / "config").is_dir():
            return candidate
    return Path(__file__).resolve().parents[2]


PROJECT_ROOT = _find_project_root()
BASE_DIR = str(PROJECT_ROOT)
sys.path.insert(0, os.path.join(BASE_DIR, "app", "backend"))
sys.path.insert(0, os.path.join(BASE_DIR, "app"))

import hcw
from timeseries_collector import TimeseriesCollector
from predictor import run_all_predictions

DB_FILE = os.path.join(BASE_DIR, "data", "ryurex_flipper.db")

def run_loop():
    log.info(f"Connecting to database: {DB_FILE}")
    conn = sqlite3.connect(DB_FILE, isolation_level=None)
    conn.execute("PRAGMA journal_mode=WAL")
    collector = TimeseriesCollector(conn)
    # Hardcore Worlds economy: own feed + own table. RYUREX_COLLECT_HCW=0 switches it off.
    hc_collector = TimeseriesCollector(conn, world="hc") if hcw.ENABLED and os.getenv("RYUREX_COLLECT_HCW", "1") != "0" else None
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    running = True
    while running:
        try:
            log.info("Starting Timeseries Collector cycle (fetch_all)...")
            count = loop.run_until_complete(collector.fetch_all())
            log.info(f"TS collector: {count} items updated. Running predictor...")
            if hc_collector is not None:
                try:
                    hc_count = loop.run_until_complete(hc_collector.fetch_all())
                    log.info(f"TS collector (HCW): {hc_count} items updated.")
                except Exception:
                    log.exception("HCW collection failed (main game unaffected):")
            
            # Compute RSI and SMA trends 
            updated = run_all_predictions(conn)
            log.info(f"Predictor: {updated} momentum signals refreshed successfully. Sleeping 300s...")

        except Exception as e:
            log.exception("Error in timeseries worker cycle:")
        
        # Staggered sleep to respect SIGINT efficiently
        for _ in range(300):
            time.sleep(1)

if __name__ == "__main__":
    run_loop()