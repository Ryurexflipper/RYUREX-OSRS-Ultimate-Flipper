# modules/timeseries_cache.py
"""
Parquet file cache with JSON manifest for OSRS Wiki timeseries data.
Adapted from Research to Use/osrs_trader-main/data/cache.py

Usage:
    from app.backend.timeseries_cache import get_or_fetch
    df = get_or_fetch("ts_12345_1h", "timeseries_1h", lambda: client.get_timeseries(12345))

Cache lives at <project_root>/cache/
TTL classes: timeseries_1h (4h), mapping (24h), latest (60s), aggregate_1h (5m), aggregate_24h (15m)
"""
from __future__ import annotations
import json
import logging
import os
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pandas as pd

log = logging.getLogger(__name__)

# Cache directory: two levels up from modules/ → <project_root>/cache/
_MODULE_DIR  = Path(__file__).parent
_PROJECT_ROOT = _MODULE_DIR.parent
try:
    from app.backend.runtime_paths import writable_root as _writable_root
except ImportError:
    from runtime_paths import writable_root as _writable_root
_PROJECT_ROOT = _writable_root(_PROJECT_ROOT)  # next to the exe when frozen
CACHE_DIR    = _PROJECT_ROOT / "cache"
CACHE_DIR.mkdir(exist_ok=True)
MANIFEST_PATH = CACHE_DIR / "manifest.json"

_manifest_lock = threading.Lock()

# Per-key fetch locks prevent TOCTOU races: if two threads both see a stale entry
# they would both call fetch_fn() and do redundant API requests.  Holding the
# per-key lock serialises the check-and-fetch unit so only the first thread fetches;
# the second waits, then finds fresh data in the cache and returns immediately.
_fetch_locks: dict[str, threading.Lock] = {}
_fetch_locks_mutex = threading.Lock()  # protects the _fetch_locks dict itself


def _get_fetch_lock(key: str) -> threading.Lock:
    with _fetch_locks_mutex:
        if key not in _fetch_locks:
            _fetch_locks[key] = threading.Lock()
        return _fetch_locks[key]

# Time-to-live in seconds per key type
CACHE_TTL: dict[str, int] = {
    "timeseries_1h": 4 * 3600,   # 4 hours — 1h bars rarely back-filled
    "mapping":       24 * 3600,  # 24 hours — item metadata stable
    "latest":        60,          # 60 seconds — insta prices
    "aggregate_5m":  60,          # 1 minute — 5m averages move quickly
    "aggregate_1h":  5 * 60,     # 5 minutes — aggregate snapshots
    "aggregate_6h":  15 * 60,    # 15 minutes — 6h aggregates
    "aggregate_24h": 15 * 60,    # 15 minutes — daily aggregates
}


# ── Internal helpers ──────────────────────────────────────────────────────────

# The manifest used to be re-read from disk for every key checked and rewritten in full (indented) for every save.
# A scan checks ~400 keys, so that was hundreds of JSON parses plus hundreds of rewrites per scan, and the rewrites
# raced with each other (and with other processes sharing the folder) on Windows: "Access is denied" on the rename
# meant nothing was ever cached there. Keep a parsed copy and only re-read when the file really changed.
_manifest_state: dict = {"stamp": None, "data": {}}
_REPLACE_ATTEMPTS = 8


def _manifest_stamp() -> tuple[int, int] | None:
    try:
        stat = MANIFEST_PATH.stat()
    except OSError:
        return None
    return (stat.st_mtime_ns, stat.st_size)


def _read_manifest_unlocked() -> dict:
    stamp = _manifest_stamp()
    if stamp is None:
        _manifest_state.update(stamp=None, data={})
        return _manifest_state["data"]
    if stamp == _manifest_state["stamp"]:
        return _manifest_state["data"]
    try:
        data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("manifest is not an object")
    except Exception as exc:
        log.warning("Corrupt cache manifest — resetting: %s", exc)
        data = {}
    _manifest_state.update(stamp=stamp, data=data)
    return data


def _load_manifest() -> dict:
    """Parsed manifest. Treat as read-only: use _update_manifest_entry / _save_manifest to change it."""
    with _manifest_lock:
        return _read_manifest_unlocked()


def _save_manifest(manifest: dict) -> None:
    with _manifest_lock:
        _write_manifest_unlocked(manifest)


def _write_manifest_unlocked(manifest: dict) -> None:
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=CACHE_DIR,
        prefix="manifest.",
        suffix=".tmp",
        delete=False,
    ) as temp_file:
        json.dump(manifest, temp_file, separators=(",", ":"))
        temp_path = temp_file.name
    for attempt in range(_REPLACE_ATTEMPTS):
        try:
            os.replace(temp_path, MANIFEST_PATH)
            break
        except PermissionError:
            # Windows refuses the rename while another thread, process or scanner has the target open.
            if attempt == _REPLACE_ATTEMPTS - 1:
                try:
                    os.unlink(temp_path)
                except OSError:
                    pass
                raise
            time.sleep(0.02 * (attempt + 1))
    _manifest_state.update(stamp=_manifest_stamp(), data=manifest)


def _update_manifest_entry(key: str, entry: dict) -> None:
    with _manifest_lock:
        manifest = dict(_read_manifest_unlocked())
        manifest[key] = entry
        _write_manifest_unlocked(manifest)


def _parquet_path(key: str) -> Path:
    safe = key.replace("/", "_").replace(" ", "_")
    return CACHE_DIR / f"{safe}.parquet"


def _is_fresh(key: str, ttl_key: str) -> bool:
    entry = _load_manifest().get(key)
    if not entry:
        return False
    ttl = CACHE_TTL.get(ttl_key, 3600)
    return (time.time() - entry["saved_at"]) < ttl


# ── Public interface ──────────────────────────────────────────────────────────

def load_df(key: str, ttl_key: str) -> pd.DataFrame | None:
    """Return cached DataFrame if fresh, else None."""
    if not _is_fresh(key, ttl_key):
        return None
    path = _parquet_path(key)
    if not path.exists():
        return None
    try:
        return pd.read_parquet(path)
    except Exception as exc:
        log.warning("Failed to read parquet %s: %s", path, exc)
        return None


def save_df(key: str, df: pd.DataFrame, ttl_key: str = "timeseries_1h") -> None:
    """Save DataFrame as Parquet and update manifest."""
    if df.empty:
        return
    path = _parquet_path(key)
    try:
        df.to_parquet(path)
        _update_manifest_entry(key, {
            "saved_at":   time.time(),
            "ttl_key":    ttl_key,
            "rows":       len(df),
            "size_bytes": path.stat().st_size,
        })
        log.debug("Cache saved: %s (%d rows)", key, len(df))
    except Exception as exc:
        log.warning("Failed to save parquet %s: %s", path, exc)


def get_or_fetch(
    key: str,
    ttl_key: str,
    fetch_fn: Callable[[], pd.DataFrame],
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Load from cache if fresh; otherwise fetch, cache, and return.

    Falls back to stale cached data if the fetch fails, so the app keeps
    working even during transient network outages.

    A per-key lock prevents the TOCTOU race where two concurrent callers both
    detect a stale entry and duplicate the fetch.
    """
    with _get_fetch_lock(key):
        if not force_refresh:
            cached = load_df(key, ttl_key)
            if cached is not None:
                return cached

        log.info("Fetching fresh data: %s", key)
        df = None
        try:
            df = fetch_fn()
        except Exception as exc:
            log.warning("Fetch failed for %s (%s); trying stale cache", key, exc)

        if df is not None and not df.empty:
            save_df(key, df, ttl_key)
            return df

        # Fallback: return stale data rather than nothing
        path = _parquet_path(key)
        if path.exists():
            try:
                log.warning("Using stale cache for %s", key)
                return pd.read_parquet(path)
            except Exception as exc:
                log.warning("Failed reading stale cache for %s: %s", key, exc)
        return pd.DataFrame()


def cache_status() -> list[dict]:
    """Return list of dicts describing every cached entry (age, freshness, size)."""
    manifest = _load_manifest()
    now = time.time()
    rows = []
    for key, entry in manifest.items():
        age_s = now - entry.get("saved_at", 0)
        ttl   = CACHE_TTL.get(entry.get("ttl_key", ""), 3600)
        rows.append({
            "key":         key,
            "age_minutes": round(age_s / 60, 1),
            "ttl_minutes": round(ttl   / 60, 1),
            "fresh":       age_s < ttl,
            "rows":        entry.get("rows", "?"),
        })
    return rows
