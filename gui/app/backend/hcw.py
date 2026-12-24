"""Hardcore Worlds (HCW) switchboard: the one place that knows which economies exist.

Hardcore Worlds have their own Grand Exchange, so their prices, snapshots and trades are kept apart from the main
game everywhere. Everything HCW-specific in the Python engine reads its settings from here.

TO SWITCH HCW OFF (worlds ended, or paused): set the environment variable RYUREX_HCW=0 and restart. The engine then
treats "hc" as an unknown world (HTTP 400), the collectors skip it and no Hardcore feed is ever called.
See docs/14-hardcore-worlds.md. The places that use it are tagged "HCW:" in the code.
"""
from __future__ import annotations

import os

ENABLED: bool = os.getenv("RYUREX_HCW", "1").strip() != "0"

MAIN = "main"
HARDCORE = "hc"

# world -> (wiki base URL, snapshot table). Main keeps its existing v1 feed and table, unchanged.
FEEDS = {
    MAIN: ("https://prices.runescape.wiki/api/v1/osrs", "price_snapshots"),
    HARDCORE: ("https://prices.runescape.wiki/api/v2/osrs-hc", "price_snapshots_hc"),
}

# Hardcore trades are stored under "<account>__hc" so they never mix with main-game buys, limits or flips.
ACCOUNT_SUFFIX = "__hc"


def worlds() -> tuple:
    """Worlds that are switched on."""
    return tuple(w for w in FEEDS if w == MAIN or ENABLED)


def normalize_world(world: "str | None") -> str:
    """Map user input (None, 'osrs', 'hcw', 'hardcore', ...) to 'main' or 'hc'. Unknown or switched-off values raise."""
    w = (world or MAIN).strip().lower()
    if w in ("main", "osrs", "default", ""):
        return MAIN
    if w in ("hc", "hcw", "hardcore", "osrs-hc"):
        if not ENABLED:
            raise ValueError("Hardcore Worlds support is switched off (RYUREX_HCW=0)")
        return HARDCORE
    raise ValueError(f"Unknown world {world!r}: expected one of {worlds()}")


def feed_base(world: str) -> str:
    return FEEDS[normalize_world(world)][0].rstrip("/")


def snapshot_table(world: str) -> str:
    return FEEDS[normalize_world(world)][1]


def cache_key(world: str, key: str) -> str:
    """Cache/file key per world; main keeps its plain key so existing caches stay valid."""
    return key if normalize_world(world) == MAIN else f"{HARDCORE}_{key}"
