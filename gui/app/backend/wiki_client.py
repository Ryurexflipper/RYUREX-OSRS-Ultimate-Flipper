# modules/wiki_client.py
"""
Typed OSRS Wiki Prices API client.
Adapted from Research to Use/osrs_trader-main/data/api.py

Singleton session with connection pooling and polite 1 req/s rate limiting.
All public methods return pd.DataFrame with item_id as integer index.
"""
from __future__ import annotations
import logging
import os
import threading
import time

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger(__name__)

try:
    from app.backend import hcw  # HCW: the single place that knows the worlds
except ImportError:  # flat import layout used by some launchers
    import hcw  # type: ignore

WORLD_BASES = {w: hcw.FEEDS[w][0] for w in hcw.FEEDS}
BASE = WORLD_BASES["main"]  # kept for older imports
WORLDS = hcw.worlds()
normalize_world = hcw.normalize_world

USER_AGENT = "RYUREXUltimateFlipper-StatEngine/2.0"
REQUEST_TIMEOUT = 20
# HCW: v2 /timeseries wants `lookback` (24h | 7d | 30d verified live; 1d and 1w are rejected), not `timestep`.
_V2_LOOKBACK = {"5m": "24h", "1h": "7d", "6h": "30d", "24h": "30d"}


def _min_request_interval() -> float:
    """Seconds between request starts. ~2 per second by default; RYUREX_WIKI_MIN_INTERVAL overrides it."""
    try:
        return max(0.05, float(os.getenv("RYUREX_WIKI_MIN_INTERVAL", "0.5")))
    except ValueError:
        return 0.5


class _RateState:
    """Request-slot bookkeeping shared by every world, so main + HCW together stay at the polite rate."""

    def __init__(self) -> None:
        self.next_slot = 0.0       # bulk lane (background scans)
        self.next_slot_live = 0.0  # interactive lane (a page the user is waiting for)
        self.lock = threading.Lock()


_RATE = _RateState()


class WikiClient:
    """Thread-safe wiki API wrapper. One instance per world ("main" or "hc"), reused (singleton per world).

    ``WikiClient()`` is the main game, exactly as before. ``WikiClient("hc")`` is the Hardcore Worlds economy.
    """

    _instances: "dict[str, WikiClient]" = {}
    _instances_lock = threading.Lock()

    def __new__(cls, world: str = "main") -> "WikiClient":
        w = normalize_world(world)
        with cls._instances_lock:
            obj = cls._instances.get(w)
            if obj is None:
                obj = super().__new__(cls)
                obj.world = w
                obj.base = os.getenv(f"RYUREX_WIKI_BASE_{w.upper()}", hcw.feed_base(w)).rstrip("/")
                obj._init_session()
                cls._instances[w] = obj
        return obj

    def _init_session(self) -> None:
        # Guard: do not re-initialise if already set up — would reset _last_call and
        # break rate-limiting for any in-flight request on the shared singleton.
        if getattr(self, "session", None) is not None:
            return
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})
        # The Wiki (or a hop in front of it) closes idle connections now and then: "Remote end closed connection
        # without response" used to surface as a 500 on the analytics page. Retry idempotent GETs a couple of times
        # on a fresh connection, and back off when it asks us to slow down.
        retry = Retry(
            total=3,
            connect=3,
            read=2,
            backoff_factor=0.4,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset({"GET"}),
            respect_retry_after_header=True,
        )
        adapter = HTTPAdapter(pool_connections=4, pool_maxsize=30, max_retries=retry)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)
        self._mapping_cache: tuple[float, "pd.DataFrame"] | None = None
        self._min_interval: float = _min_request_interval()

    def reset_session(self) -> None:
        """Force re-initialisation of the HTTP session (e.g. after connection errors)."""
        with type(self)._instances_lock:
            type(self)._instances.pop(self.world, None)
        if getattr(self, "session", None) is not None:
            try:
                self.session.close()
            except Exception:
                pass
        self.session = None  # type: ignore
        self._init_session()

    # ── Internal ──────────────────────────────────────────────────────────────

    def _wait_for_slot(self, bulk: bool = False) -> None:
        """Politeness limit: requests START at most every ``_min_interval`` seconds, across all threads.

        The lock only hands out start times. It used to be held for the whole request, which made every Wiki call in
        the engine strictly one at a time: a cold analytics scan (~400 series) then blocked chart and price fetches
        queued behind it, and the engine felt slow while it ran.
        """
        # Two lanes: a page the user waits for (item page, charts, search) must not queue behind a 400-series
        # background scan, which used to add ~6 s to every item page while the Stat Engine ran. Live requests go
        # to the front, and push the bulk lane back by one interval so the total stays near the polite rate.
        with _RATE.lock:
            now = time.monotonic()
            if bulk:
                start = max(now, _RATE.next_slot)
                _RATE.next_slot = start + self._min_interval
            else:
                start = max(now, _RATE.next_slot_live)
                _RATE.next_slot_live = start + self._min_interval
                _RATE.next_slot = max(_RATE.next_slot, start + self._min_interval)
        delay = start - now
        if delay > 0:
            time.sleep(delay)

    def _get(self, endpoint: str, params: dict | None = None, bulk: bool = False) -> dict:
        self._wait_for_slot(bulk=bulk)
        url = f"{self.base}/{endpoint}"
        resp = self.session.get(url, params=params, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        return resp.json()

    # ── Public API ────────────────────────────────────────────────────────────

    def get_mapping(self) -> pd.DataFrame:
        """Item metadata from /mapping. Indexed by item_id (int). Kept for 10 minutes: it hardly ever changes."""
        cached = self._mapping_cache
        if cached is not None and time.monotonic() - cached[0] < 600:
            return cached[1].copy()
        data = self._get("mapping")
        df = pd.DataFrame(data).set_index("id")
        df.index = df.index.astype(int)
        self._mapping_cache = (time.monotonic(), df)
        return df.copy()

    def get_latest(self) -> pd.DataFrame:
        """Current insta-buy/sell prices. Indexed by item_id (int)."""
        data = self._get("latest")["data"]
        df = pd.DataFrame.from_dict(data, orient="index")
        df.index = df.index.astype(int)
        return df

    def get_aggregate(self, timestep: str = "1h") -> pd.DataFrame:
        """Aggregated OHLC-like data for all items. Indexed by item_id (int).

        Raises
        ------
        ValueError
            If *timestep* is not one of ``'5m'``, ``'1h'``, ``'6h'``, or ``'24h'``.
        """
        if timestep not in ("5m", "1h", "6h", "24h"):
            raise ValueError(f"Invalid timestep {timestep!r}: must be '5m', '1h', '6h', or '24h'")
        data = self._get(timestep)["data"]
        df = pd.DataFrame.from_dict(data, orient="index")
        df.index = df.index.astype(int)
        return df

    def get_timeseries(self, item_id: int, timestep: str = "1h", bulk: bool = False) -> pd.DataFrame:
        """Historical bar data for a single item. UTC datetime index. ``bulk=True`` for background scans."""
        if self.world == "main":
            params = {"id": item_id, "timestep": timestep}
        else:
            # v2 feed: `lookback` instead of `timestep`; bar spacing is chosen by the server (thin market).
            params = {"id": item_id, "lookback": _V2_LOOKBACK.get(timestep, "7d")}
        data = self._get("timeseries", params=params, bulk=bulk)
        bars = data.get("data", [])
        if not bars:
            return pd.DataFrame()
        df = pd.DataFrame(bars)
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="s", utc=True)
        df = df.set_index("timestamp").sort_index()
        return df
