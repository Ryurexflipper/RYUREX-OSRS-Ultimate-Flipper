from __future__ import annotations

"""
Warm and maintain Stat Engine cache on a fixed interval.

Populates bulk cache keys (`mapping`, `latest`, `agg_1h`, `agg_24h`) and per-item 1h
timeseries parquet cache used by the Stat Engine.
"""

import argparse
import logging
import os
import signal
import sys
import time
from pathlib import Path
from typing import Any


logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
log = logging.getLogger("stat_engine_cache_warmer")


def _find_project_root() -> Path:
    start = Path(__file__).resolve().parent
    for candidate in (start, *start.parents):
        if (candidate / "app").is_dir() and (candidate / "config").is_dir() and (candidate / "data").is_dir():
            return candidate
    return Path(__file__).resolve().parents[1]


PROJECT_ROOT = _find_project_root()
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "app"))
sys.path.insert(0, str(PROJECT_ROOT / "app" / "backend"))


try:
    from app.backend.analysis_engine import run_full_scan
    from app.backend.timeseries_cache import CACHE_DIR, cache_status, get_or_fetch
    from app.backend.wiki_client import WikiClient
except Exception:
    from analysis_engine import run_full_scan  # type: ignore
    from timeseries_cache import CACHE_DIR, cache_status, get_or_fetch  # type: ignore
    from wiki_client import WikiClient  # type: ignore


_STOP = False


def _handle_stop(sig: int, frame: Any) -> None:
    global _STOP
    _STOP = True
    log.info("Stop signal received. Cache warmer shutting down...")


signal.signal(signal.SIGINT, _handle_stop)
signal.signal(signal.SIGTERM, _handle_stop)


def _env_float(name: str, default: float) -> float:
    try:
        return float(str(os.getenv(name, default)).strip())
    except Exception:
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(str(os.getenv(name, default)).strip())
    except Exception:
        return default


def _progress(msg: str) -> None:
    log.info(msg)


def warm_stat_engine_cache(*, capital: float, top_n: int) -> int:
    client = WikiClient()

    log.info("Loading mapping/latest/1h/24h aggregates into cache...")
    mapping_df = get_or_fetch("mapping", "mapping", client.get_mapping)
    latest_df = get_or_fetch("latest", "latest", client.get_latest)
    agg_df = get_or_fetch("agg_1h", "aggregate_1h", lambda: client.get_aggregate("1h"))
    agg_24h_df = get_or_fetch("agg_24h", "aggregate_24h", lambda: client.get_aggregate("24h"))

    if mapping_df is None or mapping_df.empty:
        raise RuntimeError("mapping dataset empty")
    if latest_df is None or latest_df.empty:
        raise RuntimeError("latest dataset empty")
    if agg_df is None or agg_df.empty:
        raise RuntimeError("agg_1h dataset empty")
    if agg_24h_df is None or agg_24h_df.empty:
        raise RuntimeError("agg_24h dataset empty")

    results = run_full_scan(
        capital=capital,
        mapping_df=mapping_df,
        latest_df=latest_df,
        agg_df=agg_df,
        wiki_client=client,
        top_n=top_n,
        blocked_ids=set(),
        progress_cb=_progress,
    )

    entries = cache_status()
    ts_entries = [entry for entry in entries if str(entry.get("key", "")).startswith("ts_")]
    fresh_entries = [entry for entry in entries if bool(entry.get("fresh"))]
    log.info(
        "Cache warm complete. results=%s | entries=%s | ts_entries=%s | fresh=%s | cache_dir=%s",
        len(results),
        len(entries),
        len(ts_entries),
        len(fresh_entries),
        CACHE_DIR,
    )
    return len(results)


def main() -> int:
    parser = argparse.ArgumentParser(description="Warm Stat Engine cache once or in a background loop.")
    parser.add_argument("--loop", action="store_true", help="Run forever on a fixed interval.")
    parser.add_argument("--interval-sec", type=int, default=_env_int("RYUREX_STAT_ENGINE_CACHE_INTERVAL_SEC", 1800))
    parser.add_argument("--capital", type=float, default=_env_float("RYUREX_STAT_ENGINE_CACHE_CAPITAL", 1_000_000_000.0))
    parser.add_argument("--top-n", type=int, default=_env_int("RYUREX_STAT_ENGINE_CACHE_TOP_N", 25))
    args = parser.parse_args()

    interval_sec = max(60, int(args.interval_sec))
    capital = float(args.capital)
    top_n = max(1, int(args.top_n))

    if not args.loop:
        warm_stat_engine_cache(capital=capital, top_n=top_n)
        return 0

    log.info(
        "Starting recurring Stat Engine cache warmer. interval=%ss | capital=%s | top_n=%s",
        interval_sec,
        capital,
        top_n,
    )
    while not _STOP:
        started_at = time.time()
        try:
            warm_stat_engine_cache(capital=capital, top_n=top_n)
        except Exception:
            log.exception("Stat Engine cache warm cycle failed")
        elapsed = time.time() - started_at
        sleep_for = max(5, interval_sec - int(elapsed))
        log.info("Sleeping %ss before next Stat Engine cache warm cycle...", sleep_for)
        for _ in range(sleep_for):
            if _STOP:
                break
            time.sleep(1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
