"""
RYUREX Core Engine API (Headless HFT Bridge)

Phase 1 of transitioning to an Event-Driven, Zero-Latency Architecture.
This server exposes the RYUREX analytics engines via HTTP and WebSockets,
ready to receive nanosecond ZMQ/HTTP data from the RuneLite plugin
or broadcast intelligence down to the Discord bot environment.
"""

from contextlib import asynccontextmanager
import sys
import importlib
import os
import logging
import sqlite3
import hmac
import gzip
import json
import time
import hashlib
import secrets
import threading
import asyncio
import contextlib
import html
import re
import math
import ipaddress
from urllib.parse import urlparse
from collections import deque
from typing import Callable, Dict, Any, List, Optional, Tuple
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, BackgroundTasks, Request, Header, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response, FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
import uvicorn
import pandas as pd
from pydantic import BaseModel
from pathlib import Path
import requests
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

# Inject modules folder to path so we can hit RYUREX core logic headlessly
SRV_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(SRV_DIR)
APP_DIR = os.path.dirname(BACKEND_DIR)
PROJECT_ROOT = os.path.dirname(APP_DIR)
sys.path.insert(0, SRV_DIR)
sys.path.insert(0, BACKEND_DIR)
sys.path.insert(0, APP_DIR)
sys.path.insert(0, PROJECT_ROOT)
sys.path.insert(0, os.path.join(APP_DIR, "backend"))

from app.frontend.web_pages import render_item_index_page as _render_item_index_html
from app.frontend.item_page_minimal import render_item_page_minimal as _render_item_page_html
from app.backend.ge_tax import ge_tax
from app.backend import flip_sync as _flip_sync
from app.backend import potion_decant
from app.backend import sync_mode as _sync_mode

from app.backend.runtime_paths import DATA_ROOT_ENV, writable_root as _data_root

# Folder of data/ and config/. The same as PROJECT_ROOT, except in the all-in-one Windows version, where it is the
# desktop app's folder (RYUREX_APP_DATA_ROOT). Code and assets always come from PROJECT_ROOT / APP_DIR.
BASE_DIR = _data_root(PROJECT_ROOT)

try:
    from app.backend.srv import user_data as _user_data
    from app.backend.srv import key_hash as _key_hash
    from app.backend.srv import user_roles as _user_roles
    from app.backend.srv import tier_limits as _tier_limits
    from app.backend.srv.atomic_io import atomic_write_json
except ImportError:  # started as a plain script from this folder
    import user_data as _user_data  # type: ignore
    import key_hash as _key_hash  # type: ignore
    import user_roles as _user_roles  # type: ignore
    import tier_limits as _tier_limits  # type: ignore
    from atomic_io import atomic_write_json  # type: ignore

try:
    from app.auth_presence import resolve_discord_presence
except Exception:  # pragma: no cover - flat import layout used by some launchers
    from auth_presence import resolve_discord_presence  # type: ignore

try:
    try:
        from app.backend.wiki_client import WikiClient, normalize_world
        from app.backend.timeseries_cache import get_or_fetch
        from app.backend.analysis_engine import run_full_scan
        from app.backend.pairs import compute_pairs_for_item
        from app.backend.slot_advisor import analyze_offers as _analyze_offers
        from app.backend.slot_advisor import current_offers as _slot_current_offers
        from app.backend.slot_advisor import free_slots as _slot_free_slots
        from app.backend.snipe import compute_snipe_candidates as _compute_snipe_candidates
        from app.backend.conversion import compute_conversions as _compute_conversions_intel
        from app.backend.herb_craft import compute_herb_profits as _compute_herb_profits_intel
        from app.backend.herb_craft import compute_craft_profits as _compute_craft_profits_intel
    except Exception:
        WikiClient = importlib.import_module("wiki_client").WikiClient
        normalize_world = importlib.import_module("wiki_client").normalize_world
        get_or_fetch = importlib.import_module("timeseries_cache").get_or_fetch
        run_full_scan = importlib.import_module("analysis_engine").run_full_scan
        compute_pairs_for_item = importlib.import_module("pairs").compute_pairs_for_item
        _analyze_offers = importlib.import_module("slot_advisor").analyze_offers
        _slot_current_offers = importlib.import_module("slot_advisor").current_offers
        _slot_free_slots = importlib.import_module("slot_advisor").free_slots
        _compute_snipe_candidates = importlib.import_module("snipe").compute_snipe_candidates
        _compute_conversions_intel = importlib.import_module("conversion").compute_conversions
        _compute_herb_profits_intel = importlib.import_module("herb_craft").compute_herb_profits
        _compute_craft_profits_intel = importlib.import_module("herb_craft").compute_craft_profits
except ImportError as e:
    logging.error(f"Failed to import core RYUREX modules: {e}")
    _analyze_offers = None
    _slot_current_offers = None
    _slot_free_slots = None
    _compute_snipe_candidates = None
    _compute_conversions_intel = None
    _compute_herb_profits_intel = None
    _compute_craft_profits_intel = None


INTELLIGENCE_TREE_DATA = [
    {"name": "Yew",         "id_seed": 5315,  "id_sap": 5373,  "farming_level": 60},
    {"name": "Magic",       "id_seed": 5316,  "id_sap": 5374,  "farming_level": 75},
    {"name": "Palm",        "id_seed": 5289,  "id_sap": 5502,  "farming_level": 68},
    {"name": "Dragonfruit", "id_seed": 22877, "id_sap": 22866, "farming_level": 81},
    {"name": "Celastrus",   "id_seed": 22869, "id_sap": 22856, "farming_level": 85},
    {"name": "Redwood",     "id_seed": 22871, "id_sap": 22859, "farming_level": 90},
    {"name": "Rosewood",    "id_seed": 31551, "id_sap": 31508, "farming_level": 90},
]

INTELLIGENCE_POTIONS = [
    {"name": "Super restore", "id3": 3026, "id4": 3024},
    {"name": "Super energy", "id3": 3018, "id4": 3016},
    {"name": "Saradomin brew", "id3": 6687, "id4": 6685},
    {"name": "Prayer potion", "id3": 139, "id4": 2434},
    {"name": "Stamina potion", "id3": 12627, "id4": 12625},
    {"name": "Ranging potion", "id3": 169, "id4": 2444},
    {"name": "Super strength", "id3": 157, "id4": 2440},
    {"name": "Super defence", "id3": 163, "id4": 2442},
    {"name": "Super attack", "id3": 145, "id4": 2436},
]

INTELLIGENCE_HIDE_SECONDS = 14_400



# Simple Logging for API
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(message)s")
logger = logging.getLogger("RYUREX_API")

GE_TRACKER_ITEM_TAGS: Dict[str, List[str]] = {
    # ── Raids ────────────────────────────────────────────────────────────────
    "twisted bow": ["Raids", "Chambers of Xeric", "Ranged", "PvM"],
    "kodai wand": ["Raids", "Chambers of Xeric", "Magic", "PvM"],
    "elder maul": ["Raids", "Chambers of Xeric", "Melee", "PvM"],
    "twisted buckler": ["Raids", "Chambers of Xeric", "Ranged", "PvM"],
    "dragon hunter crossbow": ["Raids", "Chambers of Xeric", "Ranged", "PvM"],
    "scythe of vitur (uncharged)": ["Raids", "Theatre of Blood", "Melee", "PvM"],
    "scythe of vitur": ["Raids", "Theatre of Blood", "Melee", "PvM"],
    "sanguinesti staff (uncharged)": ["Raids", "Theatre of Blood", "Magic", "PvM"],
    "sanguinesti staff": ["Raids", "Theatre of Blood", "Magic", "PvM"],
    "ghrazi rapier": ["Raids", "Theatre of Blood", "Melee", "PvM"],
    "justiciar faceguard": ["Raids", "Theatre of Blood", "Melee", "PvM"],
    "justiciar chestguard": ["Raids", "Theatre of Blood", "Melee", "PvM"],
    "justiciar legguards": ["Raids", "Theatre of Blood", "Melee", "PvM"],
    "avernic defender": ["Raids", "Theatre of Blood", "Melee", "PvM"],
    "tumeken's shadow (uncharged)": ["Raids", "Tombs of Amascut", "Magic", "PvM"],
    "tumeken's shadow": ["Raids", "Tombs of Amascut", "Magic", "PvM"],
    "osmumten's fang": ["Raids", "Tombs of Amascut", "Melee", "PvM"],
    "masori mask": ["Raids", "Tombs of Amascut", "Ranged", "PvM"],
    "masori body": ["Raids", "Tombs of Amascut", "Ranged", "PvM"],
    "masori chaps": ["Raids", "Tombs of Amascut", "Ranged", "PvM"],
    "lightbearer": ["Raids", "Tombs of Amascut", "PvM"],
    "elidinis' ward": ["Raids", "Tombs of Amascut", "Magic", "PvM"],
    # ── God Wars Dungeon ─────────────────────────────────────────────────────
    "bandos chestplate": ["Boss", "God Wars Dungeon", "Melee"],
    "bandos tassets": ["Boss", "God Wars Dungeon", "Melee"],
    "bandos boots": ["Boss", "God Wars Dungeon", "Melee"],
    "armadyl chestplate": ["Boss", "God Wars Dungeon", "Ranged"],
    "armadyl chainskirt": ["Boss", "God Wars Dungeon", "Ranged"],
    "armadyl helmet": ["Boss", "God Wars Dungeon", "Ranged"],
    "armadyl crossbow": ["Boss", "God Wars Dungeon", "Ranged", "PvM"],
    "zamorakian spear": ["Boss", "God Wars Dungeon", "Melee"],
    "zamorakian hasta": ["Boss", "God Wars Dungeon", "Melee"],
    "staff of the dead": ["Boss", "God Wars Dungeon", "Magic"],
    "saradomin sword": ["Boss", "God Wars Dungeon", "Melee"],
    "saradomin's blessed sword": ["Boss", "God Wars Dungeon", "Melee"],
    "godsword shard 1": ["Boss", "God Wars Dungeon", "Skilling"],
    "godsword shard 2": ["Boss", "God Wars Dungeon", "Skilling"],
    "godsword shard 3": ["Boss", "God Wars Dungeon", "Skilling"],
    "armadyl godsword": ["Boss", "God Wars Dungeon", "Melee", "PvP"],
    "bandos godsword": ["Boss", "God Wars Dungeon", "Melee"],
    "saradomin godsword": ["Boss", "God Wars Dungeon", "Melee"],
    "zamorak godsword": ["Boss", "God Wars Dungeon", "Melee"],
    # ── Slayer / Boss drops ──────────────────────────────────────────────────
    "abyssal whip": ["Slayer", "Melee", "PvM"],
    "abyssal dagger": ["Slayer", "Melee", "PvM", "PvP"],
    "abyssal bludgeon": ["Slayer", "Melee", "PvM"],
    "abyssal tentacle": ["Slayer", "Melee", "PvM"],
    "kraken tentacle": ["Slayer", "Boss", "PvM"],
    "trident of the seas (full)": ["Slayer", "Magic", "PvM"],
    "trident of the swamp (full)": ["Slayer", "Magic", "PvM"],
    "occult necklace": ["Slayer", "Magic", "PvM"],
    "imbued heart": ["Slayer", "Magic", "PvM"],
    "smoke battlestaff": ["Slayer", "Magic"],
    "mystic smoke staff": ["Slayer", "Magic"],
    "dragon hunter lance": ["Slayer", "Melee", "PvM"],
    "lance": ["Slayer", "Melee", "PvM"],
    "hydra leather": ["Slayer", "Crafting", "PvM"],
    "hydra bones": ["Slayer", "Prayer", "PvM"],
    "basilisk jaw": ["Slayer", "PvM"],
    "cerberus crystal": ["Slayer", "Boss", "PvM"],
    "primordial crystal": ["Slayer", "Boss", "Melee"],
    "pegasian crystal": ["Slayer", "Boss", "Ranged"],
    "eternal crystal": ["Slayer", "Boss", "Magic"],
    "smouldering stone": ["Slayer", "Boss", "PvM"],
    "cockatrice egg": ["Slayer", "PvM"],
    "black mask": ["Slayer", "PvM"],
    "black mask (10)": ["Slayer", "PvM"],
    "slayer helmet": ["Slayer", "Melee", "PvM"],
    "slayer helmet (i)": ["Slayer", "Melee", "PvM"],
    # ── PvP / Wilderness ─────────────────────────────────────────────────────
    "dragon claws": ["PvP", "Melee", "PvM"],
    "statius's warhammer": ["PvP", "Melee"],
    "vestas longsword": ["PvP", "Melee"],
    "zuriels staff": ["PvP", "Magic"],
    "morrigan's javelin": ["PvP", "Ranged"],
    "toxic blowpipe": ["Slayer", "Ranged", "PvM", "PvP"],
    "tanzanite fang": ["Slayer", "Ranged", "PvM"],
    "magic fang": ["Slayer", "Magic", "PvM"],
    "serpentine helm": ["Slayer", "PvM"],
    "dragon pickaxe": ["Boss", "Mining", "PvM"],
    "dragon pickaxe (or)": ["Boss", "Mining", "PvM"],
    "dragon 2h sword": ["Boss", "Melee", "PvM"],
    "dragon axe": ["Boss", "Woodcutting", "PvM"],
    "dragon harpoon": ["Boss", "Fishing", "PvM"],
    # ── Herblore consumables ─────────────────────────────────────────────────
    "prayer potion(4)": ["Herblore", "Consumable", "PvM"],
    "prayer potion(3)": ["Herblore", "Consumable", "PvM"],
    "saradomin brew(4)": ["Herblore", "Consumable", "PvM"],
    "saradomin brew(3)": ["Herblore", "Consumable", "PvM"],
    "super restore(4)": ["Herblore", "Consumable", "PvM"],
    "super restore(3)": ["Herblore", "Consumable", "PvM"],
    "stamina potion(4)": ["Herblore", "Consumable", "Skilling"],
    "stamina potion(3)": ["Herblore", "Consumable", "Skilling"],
    "super combat potion(4)": ["Herblore", "Consumable", "PvM"],
    "divine super combat potion(4)": ["Herblore", "Consumable", "PvM"],
    "divine ranging potion(4)": ["Herblore", "Consumable", "PvM", "Ranged"],
    "extended super antifire(4)": ["Herblore", "Consumable", "PvM"],
    "antifire potion(4)": ["Herblore", "Consumable", "PvM"],
    "super antifire potion(4)": ["Herblore", "Consumable", "PvM"],
    "ranging potion(4)": ["Herblore", "Consumable", "PvM", "Ranged"],
    "super attack(4)": ["Herblore", "Consumable", "PvM"],
    "super strength(4)": ["Herblore", "Consumable", "PvM"],
    "super defence(4)": ["Herblore", "Consumable", "PvM"],
    "bastion potion(4)": ["Herblore", "Consumable", "PvM", "Ranged"],
    "battlemage potion(4)": ["Herblore", "Consumable", "PvM", "Magic"],
    "prayer mix(2)": ["Herblore", "Consumable", "Fishing"],
    # ── Runes ────────────────────────────────────────────────────────────────
    "blood rune": ["Runecraft", "Magic", "Consumable"],
    "death rune": ["Runecraft", "Magic", "Consumable"],
    "nature rune": ["Runecraft", "Magic", "High Alchemy"],
    "soul rune": ["Runecraft", "Magic", "Consumable"],
    "law rune": ["Runecraft", "Magic", "Consumable"],
    "chaos rune": ["Runecraft", "Magic", "Consumable"],
    "cosmic rune": ["Runecraft", "Magic", "Consumable"],
    "astral rune": ["Runecraft", "Magic", "Consumable"],
    "wrath rune": ["Runecraft", "Magic", "Consumable"],
    "fire rune": ["Runecraft", "Magic", "Consumable"],
    "air rune": ["Runecraft", "Magic", "Consumable"],
    "water rune": ["Runecraft", "Magic", "Consumable"],
    "earth rune": ["Runecraft", "Magic", "Consumable"],
    "mind rune": ["Runecraft", "Magic", "Consumable"],
    "body rune": ["Runecraft", "Magic", "Consumable"],
    "mist rune": ["Runecraft", "Magic", "Consumable"],
    "mud rune": ["Runecraft", "Magic", "Consumable"],
    "smoke rune": ["Runecraft", "Magic", "Consumable"],
    "steam rune": ["Runecraft", "Magic", "Consumable"],
    "lava rune": ["Runecraft", "Magic", "Consumable"],
    # ── Herbs (grimy + clean) ────────────────────────────────────────────────
    "grimy ranarr weed": ["Herblore", "Farming", "Herb"],
    "ranarr weed": ["Herblore", "Farming", "Herb"],
    "grimy snapdragon": ["Herblore", "Farming", "Herb"],
    "snapdragon": ["Herblore", "Farming", "Herb"],
    "grimy torstol": ["Herblore", "Farming", "Herb"],
    "torstol": ["Herblore", "Farming", "Herb"],
    "grimy lantadyme": ["Herblore", "Farming", "Herb"],
    "lantadyme": ["Herblore", "Farming", "Herb"],
    "lantadyme potion (unf)": ["Herblore", "Farming", "Herb"],
    "grimy kwuarm": ["Herblore", "Farming", "Herb"],
    "kwuarm": ["Herblore", "Farming", "Herb"],
    "grimy cadantine": ["Herblore", "Farming", "Herb"],
    "cadantine": ["Herblore", "Farming", "Herb"],
    "grimy dwarf weed": ["Herblore", "Farming", "Herb"],
    "dwarf weed": ["Herblore", "Farming", "Herb"],
    "grimy avantoe": ["Herblore", "Farming", "Herb"],
    "avantoe": ["Herblore", "Farming", "Herb"],
    "grimy toadflax": ["Herblore", "Farming", "Herb"],
    "toadflax": ["Herblore", "Farming", "Herb"],
    "grimy irit leaf": ["Herblore", "Farming", "Herb"],
    "irit leaf": ["Herblore", "Farming", "Herb"],
    "grimy harralander": ["Herblore", "Farming", "Herb"],
    "harralander": ["Herblore", "Farming", "Herb"],
    "grimy guam leaf": ["Herblore", "Farming", "Herb"],
    "guam leaf": ["Herblore", "Farming", "Herb"],
    "grimy marrentill": ["Herblore", "Farming", "Herb"],
    "marrentill": ["Herblore", "Farming", "Herb"],
    "grimy tarromin": ["Herblore", "Farming", "Herb"],
    "tarromin": ["Herblore", "Farming", "Herb"],
    "grimy spirit weed": ["Herblore", "Farming", "Herb"],
    "spirit weed": ["Herblore", "Farming", "Herb"],
    "grimy limpwurt root": ["Herblore", "Farming", "Herb"],
    "limpwurt root": ["Herblore", "Farming", "Herb"],
    # ── Farming seeds ────────────────────────────────────────────────────────
    "ranarr seed": ["Farming", "Herblore", "Seed"],
    "snapdragon seed": ["Farming", "Herblore", "Seed"],
    "torstol seed": ["Farming", "Herblore", "Seed"],
    "lantadyme seed": ["Farming", "Herblore", "Seed"],
    "kwuarm seed": ["Farming", "Herblore", "Seed"],
    "cadantine seed": ["Farming", "Herblore", "Seed"],
    "dwarf weed seed": ["Farming", "Herblore", "Seed"],
    "avantoe seed": ["Farming", "Herblore", "Seed"],
    "toadflax seed": ["Farming", "Herblore", "Seed"],
    "irit seed": ["Farming", "Herblore", "Seed"],
    "harralander seed": ["Farming", "Herblore", "Seed"],
    "guam seed": ["Farming", "Herblore", "Seed"],
    "marrentill seed": ["Farming", "Herblore", "Seed"],
    "tarromin seed": ["Farming", "Herblore", "Seed"],
    "spirit weed seed": ["Farming", "Herblore", "Seed"],
    "celastrus seed": ["Farming", "Seed"],
    "celastrus bark": ["Farming", "Fletching"],
    "dragonfruit tree seed": ["Farming", "Seed"],
    "palm tree seed": ["Farming", "Seed"],
    "magic seed": ["Farming", "Woodcutting", "Seed"],
    "yew seed": ["Farming", "Woodcutting", "Seed"],
    "maple seed": ["Farming", "Woodcutting", "Seed"],
    "willow seed": ["Farming", "Woodcutting", "Seed"],
    "acorn": ["Farming", "Woodcutting", "Seed"],
    "apple tree seed": ["Farming", "Seed"],
    "banana tree seed": ["Farming", "Seed"],
    "orange tree seed": ["Farming", "Seed"],
    "curry tree seed": ["Farming", "Seed"],
    "pineapple seed": ["Farming", "Seed"],
    "papaya tree seed": ["Farming", "Seed"],
    "white tree fruit": ["Farming"],
    "cactus seed": ["Farming", "Seed"],
    "belladonna seed": ["Farming", "Seed"],
    "mushroom spore": ["Farming", "Seed"],
    "seaweed spore": ["Farming", "Seed"],
    "potato seed": ["Farming", "Cooking", "Seed"],
    "onion seed": ["Farming", "Cooking", "Seed"],
    "cabbage seed": ["Farming", "Cooking", "Seed"],
    "tomato seed": ["Farming", "Cooking", "Seed"],
    "strawberry seed": ["Farming", "Cooking", "Seed"],
    "sweetcorn seed": ["Farming", "Cooking", "Seed"],
    "watermelon seed": ["Farming", "Cooking", "Seed"],
    "snape grass seed": ["Farming", "Seed"],
    "lychee seed": ["Farming", "Seed"],
    "hemp seed": ["Farming", "Crafting", "Seed"],
    "camphor seed": ["Farming", "Seed"],
    "quetzal feed": ["Farming", "Skilling"],
    # ── Saplings ─────────────────────────────────────────────────────────────
    "magic sapling": ["Farming", "Woodcutting", "Sapling"],
    "yew sapling": ["Farming", "Woodcutting", "Sapling"],
    "maple sapling": ["Farming", "Woodcutting", "Sapling"],
    "willow sapling": ["Farming", "Woodcutting", "Sapling"],
    "oak sapling": ["Farming", "Woodcutting", "Sapling"],
    "palm sapling": ["Farming", "Sapling"],
    "dragonfruit sapling": ["Farming", "Sapling"],
    "spirit sapling": ["Farming", "Sapling"],
    "calquat sapling": ["Farming", "Sapling"],
    "teak sapling": ["Farming", "Construction", "Sapling"],
    "mahogany sapling": ["Farming", "Construction", "Sapling"],
    # ── Mining / Ores ────────────────────────────────────────────────────────
    "runite ore": ["Mining", "Smithing", "Ore"],
    "adamantite ore": ["Mining", "Smithing", "Ore"],
    "mithril ore": ["Mining", "Smithing", "Ore"],
    "gold ore": ["Mining", "Smithing", "Ore"],
    "silver ore": ["Mining", "Crafting", "Ore"],
    "iron ore": ["Mining", "Smithing", "Ore"],
    "coal": ["Mining", "Smithing"],
    "amethyst": ["Mining", "Crafting", "Fletching"],
    "uncut diamond": ["Mining", "Crafting", "Gem"],
    "uncut ruby": ["Mining", "Crafting", "Gem"],
    "uncut emerald": ["Mining", "Crafting", "Gem"],
    "uncut sapphire": ["Mining", "Crafting", "Gem"],
    "uncut dragonstone": ["Mining", "Crafting", "Gem"],
    "uncut onyx": ["Mining", "Crafting", "Gem"],
    "uncut zenyte": ["Mining", "Crafting", "Gem"],
    "dragon nails": ["Slayer", "Mining", "PvM"],
    # ── Smithing / Bars ──────────────────────────────────────────────────────
    "runite bar": ["Smithing", "Bar"],
    "adamantite bar": ["Smithing", "Bar"],
    "mithril bar": ["Smithing", "Bar"],
    "gold bar": ["Smithing", "Crafting", "Bar"],
    "silver bar": ["Smithing", "Crafting", "Bar"],
    "iron bar": ["Smithing", "Bar"],
    "steel bar": ["Smithing", "Bar"],
    "bronze bar": ["Smithing", "Bar"],
    # ── Woodcutting / Logs ───────────────────────────────────────────────────
    "magic logs": ["Woodcutting", "Firemaking", "Fletching", "Logs"],
    "yew logs": ["Woodcutting", "Firemaking", "Fletching", "Logs"],
    "maple logs": ["Woodcutting", "Firemaking", "Fletching", "Logs"],
    "willow logs": ["Woodcutting", "Firemaking", "Fletching", "Logs"],
    "oak logs": ["Woodcutting", "Firemaking", "Fletching", "Logs"],
    "logs": ["Woodcutting", "Firemaking", "Fletching", "Logs"],
    "teak logs": ["Woodcutting", "Construction", "Logs"],
    "mahogany logs": ["Woodcutting", "Construction", "Logs"],
    "redwood logs": ["Woodcutting", "Firemaking", "Logs"],
    # ── Construction planks ──────────────────────────────────────────────────
    "mahogany plank": ["Construction", "Supply"],
    "teak plank": ["Construction", "Supply"],
    "oak plank": ["Construction", "Supply"],
    "plank": ["Construction", "Supply"],
    "large mahogany hull parts": ["Construction", "Supply"],
    # ── Prayer bones ─────────────────────────────────────────────────────────
    "dragon bones": ["Prayer", "PvM"],
    "superior dragon bones": ["Prayer", "PvM"],
    "frost dragon bones": ["Prayer", "PvM"],
    "hydra bones": ["Prayer", "Slayer", "PvM"],
    "dagannoth bones": ["Prayer", "Boss", "PvM"],
    "wyvern bones": ["Prayer", "Slayer", "PvM"],
    "lava dragon bones": ["Prayer", "PvM"],
    "babydragon bones": ["Prayer", "PvM"],
    "big bones": ["Prayer"],
    "curved bone": ["Prayer", "Construction"],
    "long bone": ["Prayer", "Construction"],
    "ourg bones": ["Prayer"],
    "monkey bones": ["Prayer"],
    "burnt page": ["Prayer", "Magic", "Boss"],
    # ── Fletching supplies ───────────────────────────────────────────────────
    "dragon arrowtips": ["Fletching", "Ranged"],
    "rune arrowtips": ["Fletching", "Ranged"],
    "adamant arrowtips": ["Fletching", "Ranged"],
    "mithril arrowtips": ["Fletching", "Ranged"],
    "broad arrowheads": ["Fletching", "Slayer", "Ranged"],
    "broad bolts": ["Fletching", "Slayer", "Ranged"],
    "onyx dragon bolts (e)": ["Fletching", "Ranged", "PvM"],
    "dragonstone dragon bolts (e)": ["Fletching", "Ranged", "PvM"],
    "ruby dragon bolts (e)": ["Fletching", "Ranged", "PvM"],
    "diamond dragon bolts (e)": ["Fletching", "Ranged", "PvM"],
    "dragonstone dragon bolts": ["Fletching", "Ranged"],
    "dragon arrow": ["Fletching", "Ranged"],
    "dragon arrow(p++)": ["Fletching", "Ranged"],
    "rune arrow": ["Fletching", "Ranged"],
    "adamant arrow": ["Fletching", "Ranged"],
    "mithril arrow": ["Fletching", "Ranged"],
    "dragon bolts": ["Fletching", "Ranged"],
    "dragon bolts (p++)": ["Fletching", "Ranged"],
    # ── Crafting / Dragonhide ────────────────────────────────────────────────
    "black dragonhide": ["Crafting", "Ranged", "Supply"],
    "black dragon leather": ["Crafting", "Ranged", "Supply"],
    "blue dragonhide": ["Crafting", "Ranged", "Supply"],
    "red dragonhide": ["Crafting", "Ranged", "Supply"],
    "green dragonhide": ["Crafting", "Ranged", "Supply"],
    "black d'hide body": ["Crafting", "Ranged"],
    "blue d'hide body": ["Crafting", "Ranged"],
    "red d'hide body": ["Crafting", "Ranged"],
    "green d'hide body": ["Crafting", "Ranged"],
    "diamond": ["Crafting", "Gem"],
    "ruby": ["Crafting", "Gem"],
    "emerald": ["Crafting", "Gem"],
    "sapphire": ["Crafting", "Gem"],
    "dragonstone": ["Crafting", "Gem"],
    "onyx": ["Crafting", "Gem"],
    "zenyte": ["Crafting", "Gem"],
    "amulet of torture": ["Crafting", "Slayer", "Melee"],
    "necklace of anguish": ["Crafting", "Slayer", "Ranged"],
    "tormented bracelet": ["Crafting", "Slayer", "Magic"],
    # ── Cooking / Food ───────────────────────────────────────────────────────
    "shark": ["Cooking", "Food", "Fishing"],
    "anglerfish": ["Cooking", "Food", "Fishing"],
    "dark crab": ["Cooking", "Food", "Fishing"],
    "manta ray": ["Cooking", "Food", "Fishing"],
    "sea turtle": ["Cooking", "Food", "Fishing"],
    "karambwan": ["Cooking", "Food", "Fishing"],
    "lobster": ["Cooking", "Food", "Fishing"],
    "swordfish": ["Cooking", "Food", "Fishing"],
    "monkfish": ["Cooking", "Food", "Fishing"],
    "tuna": ["Cooking", "Food", "Fishing"],
    "salmon": ["Cooking", "Food", "Fishing"],
    "cooked moonlight antelope": ["Cooking", "Food", "Hunter"],
    "purple sweets": ["Consumable", "Food"],
    "oranges(5)": ["Cooking", "Food", "Farming"],
    # ── Fishing ──────────────────────────────────────────────────────────────
    "raw shark": ["Fishing", "Cooking"],
    "raw anglerfish": ["Fishing", "Cooking"],
    "raw dark crab": ["Fishing", "Cooking"],
    "raw manta ray": ["Fishing", "Cooking"],
    "raw sea turtle": ["Fishing", "Cooking"],
    "raw karambwan": ["Fishing", "Cooking"],
    "raw lobster": ["Fishing", "Cooking"],
    "raw swordfish": ["Fishing", "Cooking"],
    "raw monkfish": ["Fishing", "Cooking"],
    "raw tuna": ["Fishing", "Cooking"],
    # ── Hunter ───────────────────────────────────────────────────────────────
    "chinchompa": ["Hunter"],
    "red chinchompa": ["Hunter", "Ranged"],
    "black chinchompa": ["Hunter", "Ranged"],
    "grey chinchompa": ["Hunter", "Ranged"],
    "mole claw": ["Hunter", "Boss", "PvM"],
    "mole skin": ["Hunter", "Boss", "PvM"],
    # ── Skilling misc ────────────────────────────────────────────────────────
    "bucket of sand": ["Crafting", "Skilling"],
    "molten glass": ["Crafting", "Firemaking", "Skilling"],
    "unpowered orb": ["Crafting", "Runecraft", "Skilling"],
    "battlestaff": ["Crafting", "Magic", "Skilling"],
    "bow string": ["Fletching", "Crafting"],
    "flax": ["Crafting", "Skilling"],
    "snakeskin": ["Crafting", "Slayer"],
    "tanned red dragonhide": ["Crafting"],
    "aldarium": ["Skilling", "Supply"],
    "elkhorn coral": ["Skilling", "Supply"],
    # ── Misc high-value / supply ─────────────────────────────────────────────
    "coins": ["Currency"],
    "ancient shard": ["Slayer", "PvM"],
    "dark totem base": ["Slayer", "PvM"],
    "dark totem middle": ["Slayer", "PvM"],
    "dark totem top": ["Slayer", "PvM"],
    "clue scroll (easy)": ["Clue", "PvM"],
    "clue scroll (medium)": ["Clue", "PvM"],
    "clue scroll (hard)": ["Clue", "PvM"],
    "clue scroll (elite)": ["Clue", "PvM"],
    "clue scroll (master)": ["Clue", "PvM"],
    "ensouled dragon head": ["Prayer", "Magic", "Slayer"],
    "ensouled giant head": ["Prayer", "Slayer"],
    "ensouled ogre head": ["Prayer", "Slayer"],
    "ensouled troll head": ["Prayer", "Slayer"],
}

# ── Keyword rule patterns (applied when no explicit tag entry found) ─────────
# Each entry: (pattern, tags_to_add)
# Patterns prefixed with "re:" are compiled as regexes; others are plain substrings.
_TAG_KEYWORD_RULES: List[tuple] = [
    # Herblore
    ("potion", ["Herblore", "Consumable"]),
    ("(unf)", ["Herblore"]),
    ("potion mix", ["Herblore", "Consumable"]),
    ("grimy ", ["Herblore", "Farming", "Herb"]),
    # Farming
    (" seed", ["Farming", "Seed"]),
    ("seed", ["Farming", "Seed"]),
    (" sapling", ["Farming", "Sapling"]),
    ("sapling", ["Farming", "Sapling"]),
    # Mining
    (" ore", ["Mining"]),
    # Smithing — word-boundary regex avoids matching "bark", "barrage", etc.
    ("re: bar\\b", ["Smithing", "Bar"]),
    # Woodcutting
    (" logs", ["Woodcutting", "Logs"]),
    ("logs", ["Woodcutting", "Logs"]),
    # Construction
    (" plank", ["Construction", "Supply"]),
    # Prayer
    (" bones", ["Prayer"]),
    ("bones", ["Prayer"]),
    # Runecraft / Magic — only tag as rune when the item IS a rune, not when
    # "rune" is used as a material adjective (e.g. "rune arrow", "rune pickaxe").
    # Match: "<word> rune" (e.g. "blood rune") or bare "rune" as the whole name.
    ("re:\\brune\\b(?!\\s+\\w)", ["Runecraft", "Magic"]),
    ("re:^rune$", ["Runecraft", "Magic"]),
    # Fletching / Ranged
    ("arrowtips", ["Fletching", "Ranged"]),
    (" arrow", ["Fletching", "Ranged"]),
    (" bolts", ["Fletching", "Ranged"]),
    # Crafting
    ("dragonhide", ["Crafting", "Ranged"]),
    ("d'hide", ["Crafting", "Ranged"]),
    # Fishing
    ("raw ", ["Fishing"]),
    # Hunter
    ("chinchompa", ["Hunter"]),
    # General consumable
    ("brew", ["Herblore", "Consumable"]),
    ("(4)", ["Consumable"]),
    ("(3)", ["Consumable"]),
    ("(2)", ["Consumable"]),
    ("(1)", ["Consumable"]),
]

# Pre-compile regex patterns once at import time
import re as _re
_TAG_KEYWORD_RULES_COMPILED: List[tuple] = []
for _pat, _tags in _TAG_KEYWORD_RULES:
    if _pat.startswith("re:"):
        _TAG_KEYWORD_RULES_COMPILED.append((_re.compile(_pat[3:].strip()), _tags))
    else:
        _TAG_KEYWORD_RULES_COMPILED.append((_pat, _tags))


def _derive_item_tags(item_name: str) -> List[str]:
    key = str(item_name or "").strip().lower()
    if not key:
        return []
    # 1. Explicit lookup (highest priority)
    tags: List[str] = list(GE_TRACKER_ITEM_TAGS.get(key, []))
    # 2. Keyword rules (only add tags not already present)
    for pat, rule_tags in _TAG_KEYWORD_RULES_COMPILED:
        hit = pat.search(key) if hasattr(pat, "search") else pat in key
        if hit:
            for t in rule_tags:
                if t not in tags:
                    tags.append(t)
    return sorted({tag for tag in tags if tag})


# The DISTINCT scan over price_snapshots (about 2 million rows) costs ~3 s and only finds items the Wiki mapping
# lacks, so it is run once an hour and shared; the mapping part is cheap and always fresh.
_SNAPSHOT_ITEM_NAMES_TTL_SEC = 3600
_snapshot_item_names_cache: Dict[str, Any] = {"ts": 0.0, "rows": []}
_snapshot_item_names_lock = threading.Lock()


def _snapshot_item_names() -> List[Any]:
    with _snapshot_item_names_lock:
        if time.time() - float(_snapshot_item_names_cache["ts"]) > _SNAPSHOT_ITEM_NAMES_TTL_SEC:
            _snapshot_item_names_cache["rows"] = _db_fetchall(
                "SELECT DISTINCT item_id, item_name FROM price_snapshots WHERE item_name IS NOT NULL AND item_name != '' LIMIT 2000"
            )
            _snapshot_item_names_cache["ts"] = time.time()
        return list(_snapshot_item_names_cache["rows"])


def _build_item_list() -> Dict[str, Any]:
    items: List[Dict[str, Any]] = []
    seen_ids: set = set()
    try:
        client = getattr(app.state, "wiki_client", None)
        if client:
            mapping_df = client.get_mapping()
            if mapping_df is not None and not mapping_df.empty:
                for iid, row in mapping_df.iterrows():
                    name = str(row.get("name", "") or "").strip()
                    if name:
                        items.append({"item_id": int(iid), "name": name, "tags": _derive_item_tags(name)})
                        seen_ids.add(int(iid))
    except Exception as exc:
        logger.warning("item-list wiki mapping failed: %s", exc)
    try:
        for iid, iname in _snapshot_item_names():
            if int(iid or 0) not in seen_ids and iname:
                name = str(iname)
                items.append({"item_id": int(iid or 0), "name": name, "tags": _derive_item_tags(name)})
    except Exception as exc:
        logger.warning("item-list snapshot fallback failed: %s", exc)
    items.sort(key=lambda r: r["name"])
    return {"count": len(items), "items": items}


_SQLITE_BUSY_TIMEOUT_MS = 15_000
_SQLITE_LOCK_RETRY_COUNT = 3
_SQLITE_LOCK_RETRY_SLEEP_SEC = 0.25


def _connect_sqlite_with_busy_timeout(db_path: str, timeout: float = 15.0) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, timeout=timeout)
    conn.execute(f"PRAGMA busy_timeout = {_SQLITE_BUSY_TIMEOUT_MS}")
    return conn


def _run_with_sqlite_lock_retry(operation, label: str):
    last_error: Optional[sqlite3.OperationalError] = None
    for attempt in range(_SQLITE_LOCK_RETRY_COUNT):
        try:
            return operation()
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc).lower():
                raise
            last_error = exc
            if attempt >= _SQLITE_LOCK_RETRY_COUNT - 1:
                break
            logger.warning("SQLite lock while reading %s (attempt %s/%s)", label, attempt + 1, _SQLITE_LOCK_RETRY_COUNT)
            time.sleep(_SQLITE_LOCK_RETRY_SLEEP_SEC)
    if last_error is not None:
        raise last_error
    raise sqlite3.OperationalError(f"SQLite operation failed for {label}")


class _UvicornAccessPathFilter(logging.Filter):
    def __init__(self, blocked_paths: List[str]):
        super().__init__()
        self._blocked_paths = tuple(str(p) for p in blocked_paths if str(p).strip())

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            return True

        return not any(path in message for path in self._blocked_paths)


_LOCAL_POLLING_ACCESS_PATHS = [
    "/health",
    "/api/v1/local/snapshot-sync/jobs/current",
    "/api/v1/local/dashboard-data",
    "/api/v1/local/client-status",
    "/api/v1/local/remote-status",
    "/api/v1/local/branding",
    "/api/v1/local/flip-tracker",
    "/api/v1/local/flip-tracker/sync-status",
]

logging.getLogger("uvicorn.access").addFilter(
    _UvicornAccessPathFilter(_LOCAL_POLLING_ACCESS_PATHS)
)


class _RedactSecretsFilter(logging.Filter):
    """Hide credentials that travel in a URL query string (websocket clients send ?api_key=...) before a log line is
    written, so container logs, docker log shipping and screenshots never contain a usable key."""

    _PATTERN = re.compile(r"(?i)\b(api[_-]?key|apikey|access[_-]?token|token|key)=([^&\s\"']+)")

    @classmethod
    def scrub(cls, text: str) -> str:
        return cls._PATTERN.sub(lambda m: f"{m.group(1)}=<redacted>", text)

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            if isinstance(record.msg, str):
                record.msg = self.scrub(record.msg)
            if isinstance(record.args, tuple):
                record.args = tuple(self.scrub(a) if isinstance(a, str) else a for a in record.args)
        except Exception:
            pass
        return True


# uvicorn writes the websocket handshake line through the error logger, HTTP lines through the access logger
for _log_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
    logging.getLogger(_log_name).addFilter(_RedactSecretsFilter())

# Core Memory & Broadcaster connections
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):

        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"Client connected. Active clients: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        try:
            self.active_connections.remove(websocket)
            logger.info(f"Client disconnected. Active clients: {len(self.active_connections)}")
        except ValueError:
            pass

    async def broadcast(self, message: str):
        stale_connections: List[WebSocket] = []
        for connection in list(self.active_connections):
            try:
                await connection.send_text(message)
            except Exception as exc:
                stale_connections.append(connection)
                logger.warning("Dropping stale websocket client during broadcast: %s", exc)
        for connection in stale_connections:
            self.disconnect(connection)

manager = ConnectionManager()

# --- Server Lifecycle ---
DB_PATH = os.path.join(BASE_DIR, "data", "ryurex_flipper.db")
CONFIG_PATH = os.path.join(BASE_DIR, "config", "ryurex_flipper_config.json")
SHARED_API_KEYS_PATH = os.path.join(BASE_DIR, "data", "api_access_keys.json")
BING_SITE_AUTH_PATH = os.path.join(PROJECT_ROOT, "BingSiteAuth.xml")

# Per-user paper trader sync files land here (never in the main DB)
PAPER_SYNC_DIR = os.path.join(BASE_DIR, "data", "paper_trader_sync")
os.makedirs(PAPER_SYNC_DIR, exist_ok=True)

# Local web config DB — persists blocklist/favorites for the local engine instance.
# Stored in data/ which IS volume-mounted in Docker (./data:/app/data).
# Avoids writing to /app/config/ which is not mounted and is ephemeral.
LOCAL_WEB_CONFIG_DB_PATH = os.path.join(BASE_DIR, "data", "local_web_config.db")

_RATE_LOCK = threading.Lock()
_RATE_BUCKETS: Dict[str, deque] = {}
_LOCALHOST_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})
_TRUSTED_PROXY_HOSTS = frozenset(
    _LOCALHOST_HOSTS
    | {"testclient"}
    | {
        token.strip().lower()
        for token in str(os.getenv("RYUREX_TRUSTED_PROXY_HOSTS", "")).split(",")
        if token.strip()
    }
)

_ALLOWED_LAYOUT_CHARTS = {"item-main"}
_ALLOWED_LAYOUT_TIMEFRAMES = {"1m", "1min", "5m", "5min", "1h", "1hr", "6h", "24h", "1d", "1wk", "1mo", "3mo", "5mo", "1y"}
_ALLOWED_LAYOUT_DRAWING_TYPES = {"trendline", "hline", "vline", "ray", "rect", "text", "fib-lite", "hband", "vwap-anchor", "pin"}
_ALLOWED_LAYOUT_DASH = {"solid", "dash", "dot"}
_ALLOWED_INDICATOR_KEYS = {"SMA", "EMA", "RSI", "MACD", "VWAP", "BOLLINGER", "ADAPTIVE_SUPERTREND", "ADAPTIVE_HMA_72S", "ILLIQ_168", "ROLL_EDGE_72", "CV_REGIME_168", "CUSTOM"}
_ALLOWED_INDICATOR_SOURCES = {"open", "high", "low", "close", "hl2", "hlc3", "ohlc4"}
_ALLOWED_INDICATOR_PANES = {"main", "sub1", "sub2", "sub3"}
_LAYOUT_NAME_RE = re.compile(r"[A-Za-z0-9 _\-.]{1,64}")
_DRAWING_ID_RE = re.compile(r"[A-Za-z0-9._:-]+")
_CUSTOM_FORMULA_RE = re.compile(r"^[A-Za-z0-9_+\-*/().,\s<>=%!&|^:]+$")
_MAX_LAYOUT_SYMBOL_LEN = 128
_MAX_LAYOUT_NAME_LEN = 64
_MAX_LAYOUT_DRAWINGS = 300
_MAX_LAYOUT_INDICATORS = 50
_MAX_LAYOUT_PAYLOAD_BYTES = 512 * 1024

_MAJOR_SEARCH_ENGINE_BOTS = (
    "Googlebot",
    "bingbot",
    "DuckDuckBot",
    "Slurp",
    "YandexBot",
    "Baiduspider",
)

_AI_BOT_BLOCKLIST = (
    "AddSearchBot",
    "AI2Bot",
    "Ai2Bot-Dolma",
    "aiHitBot",
    "Amazonbot",
    "anthropic-ai",
    "Applebot",
    "Applebot-Extended",
    "Awario",
    "bigsur.ai",
    "Brightbot 1.0",
    "Bytespider",
    "CCBot",
    "ChatGPT Agent",
    "ChatGPT-User",
    "Claude-SearchBot",
    "Claude-User",
    "Claude-Web",
    "ClaudeBot",
    "CloudVertexBot",
    "cohere-ai",
    "cohere-training-data-crawler",
    "Cotoyogi",
    "Crawlspace",
    "Datenbank Crawler",
    "Devin",
    "Diffbot",
    "DuckAssistBot",
    "Echobot Bot",
    "EchoboxBot",
    "FacebookBot",
    "facebookexternalhit",
    "Factset_spyderbot",
    "FirecrawlAgent",
    "FriendlyCrawler",
    "Gemini-Deep-Research",
    "Google-CloudVertexBot",
    "Google-Extended",
    "GoogleAgent-Mariner",
    "GoogleOther",
    "GoogleOther-Image",
    "GoogleOther-Video",
    "GPTBot",
    "iaskspider/2.0",
    "ICC-Crawler",
    "ImagesiftBot",
    "img2dataset",
    "ISSCyberRiskCrawler",
    "Kangaroo Bot",
    "LinerBot",
    "MyCentralAIScraperBot",
    "netEstate Imprint Crawler",
    "meta-externalagent",
    "Meta-ExternalAgent",
    "meta-externalfetcher",
    "Meta-ExternalFetcher",
    "MistralAI-User",
    "MistralAI-User/1.0",
    "NovaAct",
    "OAI-SearchBot",
    "omgili",
    "omgilibot",
    "OpenAI",
    "Operator",
    "PanguBot",
    "Panscient",
    "panscient.com",
    "Perplexity-User",
    "PerplexityBot",
    "PetalBot",
    "PhindBot",
    "Poseidon Research Crawler",
    "QualifiedBot",
    "QuillBot",
    "quillbot.com",
    "SBIntuitionsBot",
    "Scrapy",
    "SemrushBot",
    "SemrushBot-OCOB",
    "SemrushBot-SWA",
    "Sidetrade indexer bot",
    "Thinkbot",
    "TikTokSpider",
    "Timpibot",
    "VelenPublicWebCrawler",
    "WARDBot",
    "Webzio-Extended",
    "wpbot",
    "YaK",
    "YandexAdditional",
    "YandexAdditionalBot",
    "YouBot",
)

_SNAPSHOT_JOB_LOCK = threading.Lock()
_SNAPSHOT_JOB_STATE: Dict[str, Any] = {
    "job_id": None,
    "status": "idle",
    "mode": "tracked",
    "write_history": True,
    "started_at": 0,
    "updated_at": int(time.time()),
    "finished_at": 0,
    "progress_pct": 0,
    "stage": "idle",
    "targets_total": 0,
    "fetched_total": 0,
    "snapshots_upserted": 0,
    "history_appended": 0,
    "duration_ms": 0,
    "errors": [],
}
_SNAPSHOT_JOB_THREAD: Optional[threading.Thread] = None
_SNAPSHOT_JOB_CANCEL_EVENT: Optional[threading.Event] = None

_TRACKER_IMPORT_STATUS_LOCK = threading.Lock()
_TRACKER_IMPORT_STATUS: Dict[str, Any] = {
    "last_sync_ts": 0,
    "last_sync_status": "idle",
    "rows_changed": 0,
    "errors": [],
    "message": "No import yet",
}


def _tracker_import_status_get() -> Dict[str, Any]:
    with _TRACKER_IMPORT_STATUS_LOCK:
        state = dict(_TRACKER_IMPORT_STATUS)
    state["errors"] = list(state.get("errors") or [])
    return state


def _tracker_import_status_update(**kwargs: Any) -> Dict[str, Any]:
    with _TRACKER_IMPORT_STATUS_LOCK:
        _TRACKER_IMPORT_STATUS.update(kwargs)
        state = dict(_TRACKER_IMPORT_STATUS)
    state["errors"] = list(state.get("errors") or [])
    return state


def _snapshot_job_get_state() -> Dict[str, Any]:
    with _SNAPSHOT_JOB_LOCK:
        state = dict(_SNAPSHOT_JOB_STATE)
    state["errors"] = list(state.get("errors") or [])
    return state


def _snapshot_job_update(**kwargs: Any) -> Dict[str, Any]:
    with _SNAPSHOT_JOB_LOCK:
        _SNAPSHOT_JOB_STATE.update(kwargs)
        _SNAPSHOT_JOB_STATE["updated_at"] = int(time.time())
        state = dict(_SNAPSHOT_JOB_STATE)
    state["errors"] = list(state.get("errors") or [])
    return state

def init_db():
    """Initializes the database table for live RuneLite GE Offer updates."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS live_ge_offers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slot INTEGER,
                item_id INTEGER,
                price INTEGER,
                total_qty INTEGER,
                qty_sold INTEGER,
                spent INTEGER,
                state TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS live_account_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT,
                inventory_cash INTEGER,
                ge_cash_committed INTEGER,
                ge_cash_uncollected INTEGER,
                bank_value INTEGER,
                active_offers INTEGER,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS api_usage_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts INTEGER,
                key_id TEXT,
                endpoint TEXT,
                method TEXT,
                client_ip TEXT,
                outcome TEXT,
                detail TEXT
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS scan_baseline_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts INTEGER NOT NULL,
                source TEXT NOT NULL,
                scope TEXT DEFAULT 'stat-engine',
                top_n INTEGER DEFAULT 0,
                capital_gp INTEGER DEFAULT 0,
                metrics_json TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS flips (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER,
                name TEXT,
                buy INTEGER,
                sell INTEGER,
                profit_unit INTEGER,
                qty INTEGER,
                est_profit INTEGER,
                roi_pct REAL,
                vol_buy INTEGER,
                vol_sell INTEGER,
                timeframe TEXT,
                ts INTEGER,
                status TEXT DEFAULT 'open',
                notes TEXT DEFAULT ''
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS price_snapshots (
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
            )
        ''')
        try:
            cursor.execute("ALTER TABLE flips ADD COLUMN status TEXT DEFAULT 'open'")
        except sqlite3.OperationalError as exc:
            if 'duplicate column name' not in str(exc).lower():
                raise
        try:
            cursor.execute("ALTER TABLE flips ADD COLUMN notes TEXT DEFAULT ''")
        except sqlite3.OperationalError as exc:
            if 'duplicate column name' not in str(exc).lower():
                raise
        # ── Performance indexes ──
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ps_item_ts ON price_snapshots(item_id, timestamp DESC)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ps_item_name ON price_snapshots(item_name)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_flips_timeframe ON flips(timeframe, status)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_scan_metrics_ts ON scan_baseline_metrics(ts DESC)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_scan_metrics_source ON scan_baseline_metrics(source)")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_chart_layouts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_scope TEXT NOT NULL,
                chart TEXT NOT NULL,
                symbol TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                layout_name TEXT NOT NULL DEFAULT 'default',
                drawings_json TEXT NOT NULL DEFAULT '[]',
                indicators_json TEXT NOT NULL DEFAULT '[]',
                viewport_json TEXT NOT NULL DEFAULT '{}',
                autosave_rev INTEGER NOT NULL DEFAULT 0,
                updated_at INTEGER NOT NULL DEFAULT (strftime('%s','now')),
                UNIQUE (user_scope, chart, symbol, timeframe, layout_name)
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ucl_user ON user_chart_layouts(user_scope)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ucl_lookup ON user_chart_layouts(chart, symbol, timeframe)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ucl_updated ON user_chart_layouts(updated_at)")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_custom_indicators (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_scope TEXT NOT NULL,
                name TEXT NOT NULL,
                formula TEXT NOT NULL,
                defaults_json TEXT NOT NULL DEFAULT '{}',
                updated_at INTEGER NOT NULL DEFAULT (strftime('%s','now')),
                UNIQUE (user_scope, name)
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_uci_user ON user_custom_indicators(user_scope)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_uci_updated ON user_custom_indicators(updated_at)")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS item_notes (
                item_id    INTEGER NOT NULL,
                note_text  TEXT    NOT NULL DEFAULT '',
                updated_at INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (item_id)
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS alert_history (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id     INTEGER,
                item_name   TEXT,
                alert_type  TEXT,
                price       INTEGER,
                triggered_at INTEGER NOT NULL DEFAULT 0,
                note        TEXT DEFAULT ''
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_ah_item ON alert_history(item_id)")
        conn.commit()
    logger.info("Local SQLite Database synchronized for HFT ingestion.")


def _load_local_config() -> Dict[str, Any]:
    try:
        if os.path.exists(CONFIG_PATH):
            with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
                if isinstance(payload, dict):
                    return payload
    except Exception as exc:
        logger.warning("Failed reading local config: %s", exc)
    return {}


def _load_local_config_for_update() -> Dict[str, Any]:
    """Settings to change and save again. An unreadable file is an error here: saving over it would lose every other
    setting (the desktop app may be replacing the file at this moment)."""
    for attempt in range(5):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
            if isinstance(payload, dict):
                return payload
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            pass
        time.sleep(0.05)
    raise HTTPException(status_code=503, detail="The settings file cannot be read right now. Nothing was changed.")


def _load_shared_api_access_payload() -> Dict[str, Any]:
    try:
        if os.path.exists(SHARED_API_KEYS_PATH):
            with open(SHARED_API_KEYS_PATH, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
                if isinstance(payload, dict):
                    return payload
    except Exception as exc:
        logger.warning("Failed reading shared API access payload: %s", exc)
    return {}


def _register_api_key(raw_key: str, label: str = "user") -> bool:
    """Persist a new API key into SHARED_API_KEYS_PATH (data/api_access_keys.json).

    Called on first-time key-login so the supplied key becomes permanently valid.
    Only registers when the key is not already known.  Thread-safe via _RATE_LOCK.
    Returns True if the key was newly registered, False if it was already present.
    """
    if not raw_key or len(raw_key) < 16:
        return False
    try:
        os.makedirs(os.path.dirname(SHARED_API_KEYS_PATH), exist_ok=True)
        with _RATE_LOCK:
            existing: Dict[str, str] = {}
            if os.path.exists(SHARED_API_KEYS_PATH):
                # A registry we cannot parse must never be overwritten: that would drop every other key.
                # json.load raises on truncated or corrupt JSON, and the outer handler then refuses the write.
                with open(SHARED_API_KEYS_PATH, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if not isinstance(data, dict):
                    raise ValueError("api_access_keys.json is not a JSON object; refusing to overwrite it")
                if "api_access_keys" in data:
                    if not isinstance(data["api_access_keys"], dict):
                        raise ValueError("api_access_keys.json has a malformed api_access_keys; refusing to overwrite it")
                    existing = dict(data["api_access_keys"])
            # Already registered (as a hash or, before migration, as plain text) — nothing to do
            if any(_key_hash.matches(raw_key, stored) for stored in existing.values()):
                return False
            key_label = f"{label}:{_key_id(raw_key)}"
            existing[key_label] = _key_hash.hash_key(raw_key)  # never store the key itself
            payload = {"api_access_keys": existing, "api_access_enabled": True}
            atomic_write_json(SHARED_API_KEYS_PATH, payload, mode=0o600, indent=2)
            logger.info("Registered new API key label=%s key_id=%s", key_label, _key_id(raw_key))
            return True
    except Exception as exc:
        logger.warning("_register_api_key failed: %s", exc)
        return False


LOCAL_KEY_LABEL = "discord_localdev"


def _is_this_pc(direct_host: str) -> bool:
    """True for a caller on this PC: loopback, or (opt-in, Docker Desktop only) the bridge gateway that delivers
    traffic from the host to a container whose ports are published on the host loopback only."""
    if direct_host in _LOCALHOST_HOSTS:
        return True
    if not _parse_bool(os.getenv("RYUREX_TRUST_DOCKER_HOST", "0"), default=False):
        return False
    try:
        ip = ipaddress.ip_address(direct_host)
    except ValueError:
        return False
    return ip.is_private and not ip.is_loopback


def _edition_caller(ip: str) -> str:
    """In the Docker container of a Ryurexflipper edition Docker shows the browser and the app on this PC as its own
    gateway address. Treat them as 127.0.0.1, like the engine that runs without Docker does. Off everywhere else."""
    if os.getenv("RYUREX_EDITION_CONTAINER") == "1" and _is_this_pc(ip):
        return "127.0.0.1"
    return ip


def _register_local_key_hash(stored_hash: str) -> None:
    """Put the desktop app's local key (its hash only) into this engine's registry under LOCAL_KEY_LABEL.

    Replaces an older local key; every other entry is kept. A registry that cannot be parsed is never overwritten.
    """
    os.makedirs(os.path.dirname(SHARED_API_KEYS_PATH), exist_ok=True)
    with _RATE_LOCK:
        data: Dict[str, Any] = {}
        if os.path.exists(SHARED_API_KEYS_PATH):
            with open(SHARED_API_KEYS_PATH, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if not isinstance(data, dict) or not isinstance(data.get("api_access_keys", {}), dict):
                raise ValueError("api_access_keys.json is malformed; refusing to overwrite it")
        keys = dict(data.get("api_access_keys", {}))
        if keys.get(LOCAL_KEY_LABEL) == stored_hash:
            return
        keys[LOCAL_KEY_LABEL] = stored_hash
        data["api_access_keys"] = keys
        data["api_access_enabled"] = True
        atomic_write_json(SHARED_API_KEYS_PATH, data, mode=0o600, indent=2)
        logger.info("Registered the desktop app's local API key (label=%s)", LOCAL_KEY_LABEL)


def _ensure_scan_metrics_table() -> None:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS scan_baseline_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts INTEGER NOT NULL,
                source TEXT NOT NULL,
                scope TEXT DEFAULT 'stat-engine',
                top_n INTEGER DEFAULT 0,
                capital_gp INTEGER DEFAULT 0,
                metrics_json TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_scan_metrics_ts ON scan_baseline_metrics(ts DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_scan_metrics_source ON scan_baseline_metrics(source)")
        conn.commit()


def _remote_base_url_from_config() -> str:
    env_url = os.getenv("RYUREX_REMOTE_BASE_URL", "").strip()
    if env_url:
        return env_url.rstrip("/")
    config = _load_local_config()
    cfg_url = str(config.get("remote_site_url", "")).strip()
    return cfg_url.rstrip("/") if cfg_url else ""


def _parse_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    text = str(value).strip().lower()
    return text in {"1", "true", "yes", "on"}


def _api_access_settings() -> Dict[str, Any]:
    cfg = _load_local_config()
    shared_cfg = _load_shared_api_access_payload()

    enabled = _parse_bool(
        os.getenv("RYUREX_API_ACCESS_ENABLED", cfg.get("api_access_enabled", shared_cfg.get("api_access_enabled", False))),
        default=False,
    )
    allow_localhost_without_key = _parse_bool(
        os.getenv("RYUREX_API_ALLOW_LOCALHOST", cfg.get("api_access_allow_localhost", shared_cfg.get("api_access_allow_localhost", True))),
        default=True,
    )
    rpm = max(1, int(str(os.getenv("RYUREX_API_RATE_LIMIT_RPM", cfg.get("api_access_rate_limit_rpm", shared_cfg.get("api_access_rate_limit_rpm", 200))))))

    key_map: Dict[str, str] = {}

    cfg_keys = cfg.get("api_access_keys", {})
    if isinstance(cfg_keys, dict):
        for label, key in cfg_keys.items():
            key_str = str(key or "").strip()
            if key_str:
                key_map[key_str] = str(label or "key")

    shared_keys = shared_cfg.get("api_access_keys", {})
    if isinstance(shared_keys, dict):
        for label, key in shared_keys.items():
            key_str = str(key or "").strip()
            if key_str:
                key_map[key_str] = str(label or "key")

    env_keys = str(os.getenv("RYUREX_API_KEYS", "")).strip()
    if env_keys:
        for token in env_keys.split(","):
            raw = token.strip()
            if not raw:
                continue
            if ":" in raw:
                label, key = raw.split(":", 1)
                key_map[key.strip()] = label.strip() or "env"
            else:
                key_map[raw] = "env"

    if key_map:
        enabled = True

    # Key labels (as user scopes) that skip the per-minute limits, e.g. the owner's own key.
    unlimited_raw: list = []
    for src in (cfg.get("api_access_unlimited_labels"), shared_cfg.get("api_access_unlimited_labels")):
        if isinstance(src, (list, tuple)):
            unlimited_raw.extend(src)
    unlimited_raw.extend(str(os.getenv("RYUREX_API_UNLIMITED_LABELS", "")).split(","))
    unlimited = {_user_scope_from_label(str(x), "") for x in unlimited_raw if str(x or "").strip()}
    unlimited.discard("")
    unlimited.discard("unknown")

    return {
        "enabled": enabled,
        "allow_localhost_without_key": allow_localhost_without_key,
        "rate_limit_rpm": rpm,
        "keys": key_map,
        "unlimited_scopes": unlimited,
    }


def _key_id(raw_key: str) -> str:
    digest = hashlib.sha256(raw_key.encode("utf-8", errors="ignore")).hexdigest()
    return f"k_{digest[:12]}"


def _extract_bearer(authorization: str) -> str:
    auth = str(authorization or "").strip()
    if not auth:
        return ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


def _extract_forwarded_ip(raw_value: str, *, prefer_last: bool = False) -> str:
    text = str(raw_value or "").strip()
    if not text:
        return ""
    parts = [segment.strip() for segment in text.split(",") if segment.strip()]
    if not parts:
        return ""
    ordered = list(reversed(parts)) if prefer_last else parts
    for candidate in ordered:
        try:
            parsed = ipaddress.ip_address(candidate)
        except ValueError:
            continue
        return parsed.compressed
    return ""


def _request_is_from_trusted_proxy(remote_host: str) -> bool:
    return str(remote_host or "").strip().lower() in _TRUSTED_PROXY_HOSTS


def _request_origin_host(request: Request) -> str:
    for header_name in ("origin", "referer"):
        raw = str(request.headers.get(header_name, "") or "").strip()
        if not raw:
            continue
        try:
            parsed = urlparse(raw)
        except Exception:
            continue
        host = str(parsed.hostname or "").strip().lower()
        if host:
            return host
    return ""


def _require_local_browser_origin(request: Request) -> None:
    client_ip = _request_client_ip(request)
    if client_ip not in _LOCALHOST_HOSTS:
        raise HTTPException(status_code=403, detail="Local-only endpoint")

    origin_host = _request_origin_host(request)
    if origin_host and origin_host not in _LOCALHOST_HOSTS:
        raise HTTPException(status_code=403, detail="Untrusted local mutation origin")


def _validate_remote_sync_base(base_url: str) -> str:
    cleaned = str(base_url or "").strip().rstrip("/")
    if not cleaned:
        return ""
    parsed = urlparse(cleaned)
    scheme = str(parsed.scheme or "").lower()
    host = str(parsed.hostname or "").lower()
    if scheme == "https":
        return cleaned
    if scheme == "http" and host in _LOCALHOST_HOSTS:
        return cleaned
    raise HTTPException(status_code=400, detail="Sync base URL must use https:// for non-localhost endpoints")


def _request_client_ip(request: Request) -> str:
    direct_host = str(getattr(request.client, "host", "") or "").strip()
    if _request_is_from_trusted_proxy(direct_host):
        forwarded = _extract_forwarded_ip(
            request.headers.get("X-Forwarded-For", ""),
            prefer_last=False,
        )
        if forwarded:
            return _edition_caller(forwarded)
        real_ip = _extract_forwarded_ip(request.headers.get("X-Real-IP", ""), prefer_last=False)
        if real_ip:
            return _edition_caller(real_ip)
    return _edition_caller(direct_host)


def _websocket_client_ip(websocket: WebSocket) -> str:
    direct_host = str(getattr(getattr(websocket, "client", None), "host", "") or "").strip()
    if _request_is_from_trusted_proxy(direct_host):
        forwarded = _extract_forwarded_ip(
            websocket.headers.get("x-forwarded-for", ""),
            prefer_last=False,
        )
        if forwarded:
            return forwarded
        real_ip = _extract_forwarded_ip(websocket.headers.get("x-real-ip", ""), prefer_last=False)
        if real_ip:
            return real_ip
    return direct_host


def _public_origin(request: Request) -> tuple[str, str]:
    host_raw = str(request.headers.get("host") or "ryurexflipper.bond").strip()
    host = host_raw.split(",", 1)[0].strip().split(":", 1)[0].strip()
    if not host:
        host = "ryurexflipper.bond"

    forwarded_proto = str(request.headers.get("x-forwarded-proto") or "").split(",", 1)[0].strip().lower()
    if _request_is_from_trusted_proxy(str(getattr(request.client, "host", "") or "")) and forwarded_proto in {"http", "https"}:
        scheme = forwarded_proto
    else:
        scheme = str(request.url.scheme or "https").strip().lower() or "https"

    if host not in _LOCALHOST_HOSTS:
        scheme = "https"

    return scheme, host


def _resolve_supplied_key(explicit: str = "", x_api_key: str = "", authorization: str = "") -> str:
    return str(explicit or "").strip() or str(x_api_key or "").strip() or _extract_bearer(authorization)


def _match_key_label(supplied: str, key_map: Dict[str, str]) -> Optional[tuple[str, str]]:
    supplied_key = str(supplied or "").strip()
    if not supplied_key:
        return None
    # The registry holds hashes (or, until migrated, plain keys): `candidate` is whatever is stored, not necessarily the key.
    for raw_key, label in key_map.items():
        candidate = str(raw_key or "").strip()
        if not candidate:
            continue
        if _key_hash.matches(supplied_key, candidate):
            return str(label or "key"), candidate
    return None


def _authorize_api_key(
    supplied: str,
    client_ip: str,
    endpoint: str,
    method: str,
    *,
    allow_localhost_without_key: bool,
    require_configured_keys: bool,
) -> Dict[str, Any]:
    settings = _api_access_settings()
    key_map = settings["keys"]
    source_ip = str(client_ip or "")

    if require_configured_keys and not key_map:
        _log_api_usage("unauth", endpoint, method, source_ip, "denied", "no-configured-api-keys")
        raise HTTPException(status_code=503, detail="API access keys not configured")

    if not settings["enabled"] and not require_configured_keys:
        return {"key_id": "local-open", "mode": "disabled", "role": UserRole.OWNER, "rate_limit_rpm": settings["rate_limit_rpm"], "client_ip": source_ip}

    if allow_localhost_without_key and source_ip in _LOCALHOST_HOSTS and not require_configured_keys:
        return {"key_id": "local-bypass", "mode": "localhost", "role": UserRole.OWNER, "rate_limit_rpm": settings["rate_limit_rpm"], "client_ip": source_ip}

    supplied_key = str(supplied or "").strip()
    if not supplied_key:
        _log_api_usage("unauth", endpoint, method, source_ip, "denied", "missing-api-key")
        raise HTTPException(status_code=401, detail="API key required")

    matched = _match_key_label(supplied_key, key_map)
    if matched is None:
        # Guessing keys: after 20 wrong keys a minute from one address, answer 429 instead of 403.
        if not _rate_limit_check(f"badkey:{source_ip}", 20):
            _log_api_usage("unauth", endpoint, method, source_ip, "denied", "invalid-api-key-throttled")
            raise HTTPException(status_code=429, detail="Too many invalid keys, slow down", headers={"Retry-After": "60"})
        _log_api_usage("unauth", endpoint, method, source_ip, "denied", "invalid-api-key")
        raise HTTPException(status_code=403, detail="Invalid API key")

    label, matched_key = matched
    token_id = _key_hash.key_id(matched_key)
    user_scope = _user_scope_from_label(label, token_id)
    unlimited = user_scope in settings.get("unlimited_scopes", set())
    limits = _rate_limits_for(settings, user_scope)
    if not unlimited and not _rate_limit_check(token_id, limits["rpm"]):
        _log_api_usage(token_id, endpoint, method, source_ip, "denied", "rate-limit")
        raise HTTPException(status_code=429, detail="Rate limit exceeded")
    if not unlimited and _is_heavy_route(endpoint) and not _rate_limit_check(f"{token_id}:heavy", limits["heavy_rpm"]):
        _log_api_usage(token_id, endpoint, method, source_ip, "denied", "rate-limit-heavy")
        raise HTTPException(status_code=429, detail="Rate limit exceeded for heavy endpoint", headers={"Retry-After": "30"})

    return {
        "key_id": token_id,
        "label": label,
        "user_scope": user_scope,
        "role": _effective_role(label, user_scope),
        "mode": "key",
        "rate_limit_rpm": 0 if unlimited else limits["rpm"],
        "heavy_rate_limit_rpm": 0 if unlimited else limits["heavy_rpm"],
        "unlimited": unlimited,
        "client_ip": source_ip,
    }


def _display_identity(value: object) -> str:
    """Label shown in API responses. The engine's own server key (internal scope "owner") is shown as "VPS"."""
    text = str(value or "")
    return "VPS" if text.strip().lower() == "owner" else text

def _user_scope_from_label(label: str, fallback: str) -> str:
    raw = str(label or "").strip().lower()
    safe = re.sub(r"[^a-z0-9_-]+", "_", raw).strip("_")
    if safe:
        return safe
    return str(fallback or "unknown").strip() or "unknown"


# ---------------------------------------------------------------------------
# User role system
# ---------------------------------------------------------------------------
# Roles are derived from the API key label.  The owner sets labels via the
# Discord bot or the config file.  Labels matching any of the patterns below
# map to the corresponding role.  All others default to "regular".
#
# How to assign a role:
#   - In ryurex_flipper_config.json, set the key label to one of:
#     "owner", "moderator", "anonymous"
#   - Or prefix the label with the role name, e.g. "owner:alice" or "mod:bob"
# ---------------------------------------------------------------------------

class UserRole:
    ANONYMOUS  = "anonymous"
    REGULAR    = "regular"
    MODERATOR  = "moderator"
    OWNER      = "owner"

_ROLE_LABEL_PATTERNS: list[tuple[str, str]] = [
    ("owner",     UserRole.OWNER),
    ("admin",     UserRole.OWNER),
    ("mod",       UserRole.MODERATOR),
    ("moderator", UserRole.MODERATOR),
    ("anon",      UserRole.ANONYMOUS),
    ("anonymous", UserRole.ANONYMOUS),
    ("guest",     UserRole.ANONYMOUS),
]


def _role_from_label(label: str, mode: str) -> str:
    """Derive a UserRole from an API key label and auth mode."""
    if mode in ("localhost", "disabled"):
        return UserRole.OWNER
    if mode == "unauth":
        return UserRole.ANONYMOUS
    raw = str(label or "").strip().lower()
    for pattern, role in _ROLE_LABEL_PATTERNS:
        if raw == pattern or raw.startswith(f"{pattern}:") or raw.startswith(f"{pattern}_"):
            return role
    return UserRole.REGULAR


def _effective_role(label: str, user_scope: str) -> str:
    """Role for a key: the label rule first, then the role stored for the user's scope (Founder -> owner, Mod -> moderator).

    The stored role is looked up by scope, never by renaming the label, so the user's data scope does not change.
    A label that already grants owner/moderator keeps it; a stored role can only add permissions.
    """
    role = _role_from_label(label, "key")
    if role != UserRole.REGULAR:
        return role
    stored = _user_roles.get_role(user_scope)
    granted = _user_roles.permission_for_role(stored["name"]) if stored else ""
    if granted == "owner":
        return UserRole.OWNER
    if granted == "moderator":
        return UserRole.MODERATOR
    return role


# ── API rate limits ─────────────────────────────────────────────────────────
# Every key gets the same limit, whatever the Discord role.

# Routes that do real compute or call the OSRS Wiki synchronously inside the request. They get a second,
# separate bucket (token_id + ":heavy") with the same per-minute limit.
# Matched as path prefix (exact path or path + "/").
_HEAVY_ROUTE_PREFIXES: tuple[str, ...] = (
    "/api/v1/latest",                 # client.get_latest() straight to the Wiki, no cache
    "/api/v1/local/charts",           # get_timeseries() straight to the Wiki (long-range charts)
    "/api/v1/local/chart/pair",       # get_timeseries() / latest fetches straight to the Wiki
    "/api/v1/local/chart-validation",
    "/api/v1/local/gui/analytics",    # analytics + slot advisor + snipe: client.get_latest/aggregate, real compute
    "/api/v1/local/gui/slot-advisor",
    "/api/v1/local/gui/snipe",
    "/api/v1/local/dumps",
    "/api/v1/local/dip-scan",
    "/api/v1/local/market-intel",     # client.get_latest() straight to the Wiki
    "/api/v1/local/item-alerts/check",  # client.get_latest()/get_mapping() straight to the Wiki
    "/api/v1/plugin/item",            # get_timeseries() via _plugin_timeseries, uncached
    "/api/v1/plugin/picks",           # _plugin_picks: latest/aggregate fetch + scoring
    "/api/v1/plugin/scan",
    "/api/v1/plugin/intelligence",
)


def _is_heavy_route(path: str) -> bool:
    p = str(path or "").split("?", 1)[0].rstrip("/") or "/"
    return any(p == pre or p.startswith(pre + "/") for pre in _HEAVY_ROUTE_PREFIXES)


def _rate_limits_for(settings: Dict[str, Any], user_scope: str) -> Dict[str, Any]:
    """Limits for one user: {"rpm", "heavy_rpm"}. The same for everyone."""
    base = int(settings["rate_limit_rpm"])
    return {"rpm": base, "heavy_rpm": base}


def _rate_limit_check(bucket_id: str, rpm: int) -> bool:
    now = time.time()
    window_start = now - 60.0
    with _RATE_LOCK:
        bucket = _RATE_BUCKETS.setdefault(bucket_id, deque())
        while bucket and bucket[0] < window_start:
            bucket.popleft()
        if len(bucket) >= rpm:
            return False
        bucket.append(now)
        return True


def _anonymize_ip(value: str) -> str:
    """Shorten an IP address so it no longer points at one connection: IPv4 loses its last part, IPv6 keeps only the first
    48 bits. Anything that is not an IP address becomes empty."""
    try:
        addr = ipaddress.ip_address(str(value or "").strip())
    except ValueError:
        return ""
    if isinstance(addr, ipaddress.IPv4Address):
        return str(ipaddress.ip_address(int(addr) & 0xFFFFFF00))
    return str(ipaddress.IPv6Address(int(addr) & (((1 << 48) - 1) << 80)))


def _ip_for_usage_log(key_id: str, client_ip: str) -> str:
    """What may be written to the usage log. A request made with an account key is already tied to that account, so
    no address is stored with it: an IP next to an account (which may carry a game name) would identify a person.
    Requests with no valid key (failed logins, scans) keep only the shortened address, to spot abuse by network."""
    return _anonymize_ip(client_ip) if str(key_id or "") == "unauth" else ""


def anonymize_stored_usage_ips(db_path: Optional[str] = None) -> int:
    """One-off and idempotent: apply the rule above to rows written before it existed. Returns rows changed."""
    changed = 0
    with sqlite3.connect(db_path or DB_PATH) as conn:
        cur = conn.execute("UPDATE api_usage_logs SET client_ip = '' WHERE key_id != 'unauth' AND client_ip != ''")
        changed += max(0, cur.rowcount)
        rows = conn.execute("SELECT id, client_ip FROM api_usage_logs WHERE key_id = 'unauth' AND client_ip != ''").fetchall()
        for row_id, ip in rows:
            short = _anonymize_ip(ip)
            if short != ip:
                conn.execute("UPDATE api_usage_logs SET client_ip = ? WHERE id = ?", (short, row_id))
                changed += 1
        conn.commit()
    return changed


def _log_api_usage(
    key_id: str,
    endpoint: str,
    method: str,
    client_ip: str,
    outcome: str,
    detail: str = "",
) -> None:
    try:
        with sqlite3.connect(DB_PATH) as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO api_usage_logs (ts, key_id, endpoint, method, client_ip, outcome, detail)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(time.time()),
                    str(key_id or "unknown"),
                    str(endpoint or ""),
                    str(method or ""),
                    _ip_for_usage_log(key_id, client_ip),
                    str(outcome or ""),
                    str(detail or ""),
                ),
            )
            conn.commit()
    except Exception as exc:
        logger.warning("Failed to log api usage: %s", exc)


def _log_retention_days() -> int:
    """How long API usage logs (which hold client IPs) are kept. Default 30 days, minimum 1."""
    try:
        days = int(os.getenv("RYUREX_LOG_RETENTION_DAYS", "30"))
    except ValueError:
        days = 30
    return max(1, days)


def purge_old_api_usage_logs(days: Optional[int] = None, *, dry_run: bool = False, db_path: Optional[str] = None) -> int:
    """Delete api_usage_logs rows older than the retention window. Returns the number of rows deleted (or that would be, on a dry run)."""
    keep_days = _log_retention_days() if days is None else max(1, int(days))
    cutoff = int(time.time()) - keep_days * 86400
    with sqlite3.connect(db_path or DB_PATH) as conn:
        cur = conn.cursor()
        if dry_run:
            cur.execute("SELECT COUNT(*) FROM api_usage_logs WHERE ts < ?", (cutoff,))
            return int(cur.fetchone()[0])
        cur.execute("DELETE FROM api_usage_logs WHERE ts < ?", (cutoff,))
        conn.commit()
        return max(0, cur.rowcount)


async def _retention_loop(interval_sec: int = 86400) -> None:
    """Runs the retention purge once at startup and then daily."""
    while True:
        try:
            await asyncio.to_thread(anonymize_stored_usage_ips)
            removed = await asyncio.to_thread(purge_old_api_usage_logs)
            if removed:
                logger.info("Retention: removed %d api_usage_logs rows older than %d days", removed, _log_retention_days())
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Retention purge failed: %s", exc)
        await asyncio.sleep(interval_sec)


async def _require_api_access(
    request: Request,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
) -> Dict[str, Any]:
    settings = _api_access_settings()
    supplied = _resolve_supplied_key(x_api_key=x_api_key, authorization=authorization)
    client_ip = _request_client_ip(request)
    if str(request.method or "GET").upper() in {"POST", "PUT", "PATCH", "DELETE"} and client_ip in _LOCALHOST_HOSTS and not supplied:
        _require_local_browser_origin(request)
    return _authorize_api_key(
        supplied,
        client_ip,
        str(request.url.path),
        str(request.method),
        allow_localhost_without_key=bool(settings["allow_localhost_without_key"]),
        require_configured_keys=False,
    )


async def _require_strict_api_access(
    request: Request,
    explicit_key: str = "",
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
) -> Dict[str, Any]:
    return _authorize_api_key(
        _resolve_supplied_key(explicit=explicit_key, x_api_key=x_api_key, authorization=authorization),
        _request_client_ip(request),
        str(request.url.path),
        str(request.method),
        allow_localhost_without_key=False,
        require_configured_keys=True,
    )


def _operator_only(request: Request, api_ctx: Dict[str, Any]) -> Dict[str, Any]:
    """Refuse everyone but the owner. For the old routes that write to or read from tables shared by all users: a normal
    key may only reach data of its own scope. A localhost call without a key counts as owner (the desktop app)."""
    if api_ctx.get("role") != UserRole.OWNER:
        _log_api_usage(api_ctx.get("key_id", "unknown"), str(request.url.path), str(request.method),
                       api_ctx.get("client_ip", ""), "denied", "owner-only")
        raise HTTPException(status_code=403, detail="This endpoint is for the owner only")
    return api_ctx


async def _require_operator_access(request: Request, api_ctx: Dict[str, Any] = Depends(_require_api_access)) -> Dict[str, Any]:
    return _operator_only(request, api_ctx)


async def _require_websocket_access(websocket: WebSocket) -> Optional[Dict[str, Any]]:
    supplied = _resolve_supplied_key(
        explicit=str(websocket.query_params.get("api_key", "") or websocket.query_params.get("token", "")).strip(),
        x_api_key=websocket.headers.get("x-api-key", ""),
        authorization=websocket.headers.get("authorization", ""),
    )
    try:
        return _authorize_api_key(
            supplied,
            _websocket_client_ip(websocket),
            str(websocket.url.path),
            "WEBSOCKET",
            allow_localhost_without_key=False,
            require_configured_keys=True,
        )
    except HTTPException as exc:
        logger.warning("Denied websocket client ip=%s detail=%s", _websocket_client_ip(websocket), exc.detail)
        await websocket.close(code=1008, reason=str(exc.detail)[:120])
        return None


def _db_fetchone(query: str, params: tuple = ()) -> Any:
    try:
        with sqlite3.connect(DB_PATH) as conn:
            cur = conn.cursor()
            return cur.execute(query, params).fetchone()
    except Exception:
        return None


def _db_fetchall(query: str, params: tuple = ()) -> List[Any]:
    try:
        with sqlite3.connect(DB_PATH) as conn:
            cur = conn.cursor()
            return cur.execute(query, params).fetchall()
    except Exception:
        return []


def _table_columns(table_name: str) -> List[str]:
    try:
        with sqlite3.connect(DB_PATH) as conn:
            cur = conn.cursor()
            rows = cur.execute(f"PRAGMA table_info({table_name})").fetchall()
            return [str(r[1]) for r in rows if len(r) > 1]
    except Exception:
        return []


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        if value is None:
            return default
        if isinstance(value, bool):
            return int(value)
        return int(float(str(value).strip().replace(",", "")))
    except Exception:
        return default


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(str(value).strip().replace(",", ""))
    except Exception:
        return default


def _safe_finite_float(value: Any, default: float = 0.0) -> float:
    parsed = _safe_float(value, default)
    return parsed if math.isfinite(parsed) else default


def _normalize_snipe_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    normalized: List[Dict[str, Any]] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue

        item_id = _safe_int(row.get("iid"), 0)
        item_name = str(row.get("name") or "").strip()
        if item_id <= 0 or not item_name:
            continue

        limit_value = row.get("limit")
        last_trade_ts_value = row.get("last_trade_ts")
        hours_ago_value = row.get("hours_ago")

        normalized_row = dict(row)
        normalized_row.update({
            "iid": item_id,
            "name": item_name,
            "last_trade_ts": _safe_int(last_trade_ts_value, 0) if last_trade_ts_value is not None else None,
            "hours_ago": _safe_finite_float(hours_ago_value, 0.0) if hours_ago_value is not None else None,
            "mid": _safe_finite_float(row.get("mid"), 0.0),
            "high": _safe_finite_float(row.get("high"), 0.0),
            "low": _safe_finite_float(row.get("low"), 0.0),
            "vol_hr": _safe_finite_float(row.get("vol_hr"), 0.0),
            "spread_pct": _safe_finite_float(row.get("spread_pct"), 0.0),
            "limit": _safe_int(limit_value, 0) if limit_value is not None else None,
        })
        normalized.append(normalized_row)

    return normalized


def _normalize_analytics_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    normalized: List[Dict[str, Any]] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue

        item_id = _safe_int(row.get("item_id"), 0)
        item_name = str(row.get("item_name") or "").strip()
        if item_id <= 0 or not item_name:
            continue

        normalized_row = dict(row)
        normalized_row.update({
            "item_id": item_id,
            "item_name": item_name,
            "buy_limit": _safe_int(row.get("buy_limit"), 0),
            "n_trades": _safe_int(row.get("n_trades"), 0),
            "win_rate": _safe_finite_float(row.get("win_rate"), 0.0),
            "avg_pnl_pct": _safe_finite_float(row.get("avg_pnl_pct"), 0.0),
            "avg_hold_hours": _safe_finite_float(row.get("avg_hold_hours"), 0.0),
            "trades_per_24h": _safe_finite_float(row.get("trades_per_24h"), 0.0),
            "expected_gp_24h": _safe_finite_float(row.get("expected_gp_24h"), 0.0),
            "sharpe": _safe_finite_float(row.get("sharpe"), 0.0),
            "current_price": _safe_finite_float(row.get("current_price"), 0.0),
            "sell_target": _safe_finite_float(row.get("sell_target"), 0.0),
            "current_z": _safe_finite_float(row.get("current_z"), 0.0),
            "strategy": str(row.get("strategy") or "").strip(),
            "regime": str(row.get("regime") or "").strip(),
            "adf_pvalue": _safe_finite_float(row.get("adf_pvalue"), 0.0) if row.get("adf_pvalue") is not None else None,
            "trend_r2": _safe_finite_float(row.get("trend_r2"), 0.0) if row.get("trend_r2") is not None else None,
            "trend_slope_pct": _safe_finite_float(row.get("trend_slope_pct"), 0.0) if row.get("trend_slope_pct") is not None else None,
            "event_mode": str(row.get("event_mode") or "").strip() if row.get("event_mode") is not None else None,
            "event_mult": _safe_finite_float(row.get("event_mult"), 0.0) if row.get("event_mult") is not None else None,
        })
        normalized.append(normalized_row)

    return normalized


_ge_tax = ge_tax  # shared rule, see app/backend/ge_tax.py


def _humanize_market_age(ts_value: int) -> str:
    if ts_value <= 0:
        return "No data"
    delta = max(0, int(time.time()) - int(ts_value))
    if delta < 60:
        return f"{delta}s ago"
    if delta < 3600:
        return f"{delta // 60}m ago"
    if delta < 86400:
        return f"{delta // 3600}h ago"
    return f"{delta // 86400}d ago"


def _wiki_data(endpoint: str, world: str = "main") -> Any:
    """Market feeds (mapping, latest, 1h, 6h, 24h) for the scans.

    Always served from the shared cache (parquet, one fetch per TTL no matter how many visitors ask) and fetched
    through WikiClient, which spaces and retries its requests. Nothing here may call the Wiki directly: a public
    scan endpoint used to fetch four full feeds per visit.
    """
    if endpoint == "mapping":
        return _cached_mapping_payload(world)
    if endpoint == "latest":
        return _cached_latest_payload(world).get("data", {})
    if endpoint in ("1h", "6h", "24h"):
        return _cached_aggregate_payload(endpoint, world).get("data", {})
    raise ValueError(f"unsupported market feed: {endpoint}")


async def _wiki_data_async(endpoint: str, world: str = "main") -> Any:
    """Non-blocking wrapper — offloads the synchronous requests.get to a thread."""
    return await asyncio.to_thread(_wiki_data, endpoint, world)


def _wiki_cache_client(world: str = "main") -> WikiClient:
    world = normalize_world(world)
    if world != "main":
        return WikiClient(world)  # per-world singleton; the engine's own client stays main-only
    client = getattr(app.state, "wiki_client", None)
    if client is None:
        client = WikiClient()
        app.state.wiki_client = client
    return client


def _world_param(world: Optional[str]) -> str:
    """Validate a ?world= query value: 'main' (default) or 'hc'. Bad values become HTTP 400."""
    try:
        return normalize_world(world)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def _world_key(world: str, key: str) -> str:
    """Cache key per world. Main keeps its old keys, so existing parquet caches stay valid."""
    return key if world == "main" else f"{world}_{key}"


def _mapping_df_to_payload(df: pd.DataFrame) -> List[Dict[str, Any]]:
    if df.empty:
        return []
    payload_df = df.reset_index()
    index_name = df.index.name or "index"
    if index_name in payload_df.columns and index_name != "id":
        payload_df = payload_df.rename(columns={index_name: "id"})
    elif "index" in payload_df.columns and "id" not in payload_df.columns:
        payload_df = payload_df.rename(columns={"index": "id"})
    return json.loads(payload_df.to_json(orient="records"))


def _aggregate_df_to_payload(df: pd.DataFrame) -> Dict[str, Dict[str, Any]]:
    if df.empty:
        return {"data": {}}
    return {"data": json.loads(df.to_json(orient="index"))}


def _cached_mapping_payload(world: str = "main") -> List[Dict[str, Any]]:
    df = get_or_fetch(_world_key(world, "mapping"), "mapping", _wiki_cache_client(world).get_mapping)
    return _mapping_df_to_payload(df)


def _cached_latest_payload(world: str = "main") -> Dict[str, Dict[str, Any]]:
    df = get_or_fetch(_world_key(world, "latest"), "latest", _wiki_cache_client(world).get_latest)
    return _aggregate_df_to_payload(df)


def _cached_aggregate_payload(timestep: str, world: str = "main") -> Dict[str, Dict[str, Any]]:
    df = get_or_fetch(
        _world_key(world, f"agg_{timestep}"),
        f"aggregate_{timestep}",
        lambda: _wiki_cache_client(world).get_aggregate(timestep),
    )
    return _aggregate_df_to_payload(df)


def _cached_24h_payload(world: str = "main") -> Dict[str, Dict[str, Any]]:
    return _cached_aggregate_payload("24h", world)


def _dump_scan_payload(
    alpha: float,
    min_roi: float,
    min_daily_vol: int,
    max_age_hours: float,
    limit: int,
    world: str = "main",
) -> Dict[str, Any]:
    mapping_raw = _wiki_data("mapping", world)
    latest_raw = _wiki_data("latest", world)
    hourly_raw = _wiki_data("1h", world)
    daily_raw = _wiki_data("24h", world)
    mapping = mapping_raw if isinstance(mapping_raw, list) else []

    cfg = _load_local_config()
    blocklist_rows = cfg.get("blocklist", []) if isinstance(cfg, dict) else []
    blocked_ids: set[int] = set()
    blocked_names: set[str] = set()
    if isinstance(blocklist_rows, list):
        for row in blocklist_rows:
            if not isinstance(row, dict):
                continue
            item_id = _safe_int(row.get("id"), 0)
            if item_id > 0:
                blocked_ids.add(item_id)
            item_name = str(row.get("name", "") or "").strip().lower()
            if item_name:
                blocked_names.add(item_name)

    rows: List[Dict[str, Any]] = []
    for item in mapping:
        iid = _safe_int(item.get("id"), 0)
        name = str(item.get("name", f"Item {iid}") or f"Item {iid}").strip()
        if iid <= 0:
            continue
        if iid in blocked_ids or name.lower() in blocked_names:
            continue

        sid = str(iid)
        latest = latest_raw.get(sid, {}) if isinstance(latest_raw, dict) else {}
        hourly = hourly_raw.get(sid, {}) if isinstance(hourly_raw, dict) else {}
        daily = daily_raw.get(sid, {}) if isinstance(daily_raw, dict) else {}

        buy_now = _safe_int(latest.get("high") or 0)
        insta_sell = _safe_int(latest.get("low") or 0)
        hourly_high = _safe_int(hourly.get("avgHighPrice") or 0)
        if buy_now <= 0 or hourly_high <= 0:
            continue

        daily_low_vol = _safe_int(daily.get("lowPriceVolume") or 0)
        daily_high_vol = _safe_int(daily.get("highPriceVolume") or 0)
        daily_volume = daily_low_vol + daily_high_vol
        if daily_volume < min_daily_vol:
            continue

        high_time = _safe_int(latest.get("highTime") or 0)
        low_time = _safe_int(latest.get("lowTime") or 0)
        last_trade_ts = max(high_time, low_time)
        hours_ago = ((time.time() - last_trade_ts) / 3600.0) if last_trade_ts > 0 else 999.0
        hours_ago = max(0.0, hours_ago)
        if hours_ago > max_age_hours:
            continue

        if hourly_high <= (buy_now * alpha):
            continue

        predicted_sell = max(hourly_high, buy_now)
        profit_unit = predicted_sell - buy_now - _ge_tax(predicted_sell)
        if profit_unit <= 0:
            continue

        roi_pct = (profit_unit / buy_now * 100.0) if buy_now > 0 else 0.0
        if roi_pct < min_roi:
            continue

        ge_limit = _safe_int(item.get("limit"), 0)
        min_side_volume = min(daily_low_vol, daily_high_vol)
        slot_qty = min(ge_limit, min_side_volume) if ge_limit > 0 else min_side_volume
        if slot_qty <= 0:
            slot_qty = min_side_volume
        pot_profit_k = (profit_unit * slot_qty) / 1000.0 if slot_qty > 0 else 0.0

        discount_pct = ((hourly_high - buy_now) / hourly_high * 100.0) if hourly_high > 0 else 0.0
        dump_score = discount_pct * math.log10(max(daily_volume, 10))

        rows.append({
            "iid": iid,
            "name": name,
            "buy_now": buy_now,
            "sell_now": insta_sell,
            "hourly_high": hourly_high,
            "pred_sell": predicted_sell,
            "profit_unit": profit_unit,
            "pot_profit_k": round(pot_profit_k, 1),
            "est_profit_gp": int(max(0.0, profit_unit * max(0, slot_qty))),
            "buy_amount": int(max(0, slot_qty)),
            "roi_pct": round(roi_pct, 2),
            "discount_pct": round(discount_pct, 2),
            "dump_score": round(dump_score, 2),
            "hours_ago": round(hours_ago, 2),
            "daily_volume": int(max(0, daily_volume)),
            "limit": ge_limit,
            "last_trade_ts": int(last_trade_ts),
            "last_trade_text": _humanize_market_age(last_trade_ts),
        })

    rows.sort(key=lambda row: (-_safe_float(row.get("dump_score"), 0.0), -_safe_float(row.get("pot_profit_k"), 0.0)))
    limited_rows = rows[: max(1, min(limit, 200))]
    return {
        "summary": {
            "count": len(limited_rows),
            "alpha": alpha,
            "min_roi": min_roi,
            "min_daily_vol": min_daily_vol,
            "max_age_hours": max_age_hours,
            "source": "wiki-live",
        },
        "rows": limited_rows,
    }


# ---------------------------------------------------------------------------
# Per-user paper trader sync helpers
# ---------------------------------------------------------------------------

# Column whitelists — reject any column name not in these sets (nonsense filter)
_VALID_RUNS_COLS: frozenset = frozenset({
    "id", "label", "budget_start", "budget_current", "budget_reserved",
    "start_ts", "last_cycle_ts", "total_trades", "winning_trades",
    "total_profit", "avg_roi", "win_rate", "sharpe_approx", "roi_stddev",
    "cycle_count", "status",
})
_VALID_TRADES_COLS: frozenset = frozenset({
    "id", "run_id", "item_id", "item_name", "slot",
    "buy_price", "sell_price", "qty", "buy_limit",
    "budget_used", "tax",
    "pred_profit_unit", "pred_roi_pct", "pred_score",
    "confidence", "stability", "vol_daily",
    "market_high_entry", "market_low_entry",
    "spread_entry", "spread_pct_entry", "vol_ratio_entry", "mid_price_entry",
    "open_ts", "buy_filled_ts", "sell_queued_ts", "closed_ts",
    "est_buy_fill_secs", "est_sell_fill_secs", "actual_fill_secs",
    "actual_profit", "actual_roi_pct", "price_at_close", "price_delta_pct",
    "outcome", "exit_reason", "status",
})
_VALID_FLIP_COLS: frozenset = frozenset({
    "item_id", "name", "buy", "sell", "profit_unit", "qty",
    "est_profit", "roi_pct", "vol_buy", "vol_sell", "timeframe",
    "ts", "status", "notes",
})
_VALID_WEB_PROFILE_FILTER_KEYS: frozenset = frozenset({
    "minInstabuy", "maxInstabuy", "minInstasell", "maxInstasell",
    "minMargin", "maxMargin", "minProfit", "maxProfit",
    "minMarginVolume", "maxMarginVolume", "minVolume", "maxVolume",
    "minLimit", "maxLimit", "minHighTime", "maxHighTime",
    "minLowTime", "maxLowTime", "lpSearchInput",
})
_VALID_INTELLIGENCE_TABS: frozenset = frozenset({
    "potions-saplings", "sets-godswords", "crafting", "high-alch", "herblore",
})
_VALID_INTELLIGENCE_THRESHOLD_KEYS: frozenset = frozenset({
    "potions", "sets-godswords", "crafting", "high-alch", "herblore",
})
_MAX_PUSH_RUNS   = 1_000
_MAX_PUSH_TRADES = 10_000
_MAX_PUSH_FLIPS  = 10_000


from app.backend.srv import head_profile_bridge as _head_profile_bridge


def _user_db_path(key_id: str) -> str:
    """Stable file path for a user's personal paper trader sync DB."""
    safe = key_id.replace("/", "_").replace("\\", "_").replace(".", "_")
    return os.path.join(PAPER_SYNC_DIR, f"{safe}.db")


# ── Per-user key/value state ─────────────────────────────────────────────────
# Settings, favourites, alerts, presets and market-intel signals used to live in one shared config file, so
# every API key saw and overwrote the same data. A request made with a valid API key now reads and writes its
# own user DB. Local/desktop requests without a key (mode "localhost"/"disabled") keep using the config file.

_USER_CONFIG_KEYS = [
    "discord_price_alerts", "notify_potions", "potions_value", "notify_saplings", "saplings_value",
    "conversion_alert_cooldown", "min_profit", "min_roi", "bank_gp",
]


def _state_scope(api_ctx: Optional[Dict[str, Any]]) -> Optional[str]:
    """User scope for a keyed request, or None for the local/desktop owner (legacy config file)."""
    if isinstance(api_ctx, dict) and api_ctx.get("mode") == "key":
        scope = str(api_ctx.get("user_scope") or api_ctx.get("key_id") or "").strip()
        return scope or None
    return None


def _init_user_state_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS user_state ("
        "state_key TEXT PRIMARY KEY, value_json TEXT NOT NULL, updated_at INTEGER NOT NULL DEFAULT 0)"
    )


def _legacy_config_path() -> Path:
    return _data_root(Path(PROJECT_ROOT)) / "config" / "ryurex_flipper_config.json"


def _state_read(scope: Optional[str], key: str, default: Any) -> Any:
    if scope is None:
        try:
            path = _legacy_config_path()
            if path.exists():
                with open(path, encoding="utf-8") as fh:
                    cfg = json.load(fh)
                if isinstance(cfg, dict) and key in cfg:
                    return cfg[key]
        except Exception as exc:
            logger.warning("legacy state read failed for %s: %s", key, exc)
        return default
    db_path = _user_db_path(scope)
    if not os.path.exists(db_path):
        return default
    try:
        with sqlite3.connect(db_path, timeout=30.0) as conn:
            _init_user_state_table(conn)
            row = conn.execute("SELECT value_json FROM user_state WHERE state_key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else default
    except Exception as exc:
        logger.warning("user state read failed for %s/%s: %s", scope, key, exc)
        return default


def _state_write(scope: Optional[str], key: str, value: Any) -> None:
    if scope is None:
        path = _legacy_config_path()
        cfg: Dict[str, Any] = {}
        if path.exists():
            with open(path, encoding="utf-8") as fh:
                cfg = json.load(fh)
        cfg[key] = value
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(path, cfg, indent=2)
        return
    db_path = _user_db_path(scope)
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    with sqlite3.connect(db_path, timeout=30.0) as conn:
        _init_user_state_table(conn)
        conn.execute(
            "INSERT INTO user_state(state_key, value_json, updated_at) VALUES(?,?,?) "
            "ON CONFLICT(state_key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at",
            (key, json.dumps(value), int(time.time())),
        )


def _init_user_paper_tables(conn: sqlite3.Connection) -> None:
    """Create paper trader tables in a user's sync DB (idempotent)."""
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS paper_trader_runs (
        id                INTEGER PRIMARY KEY AUTOINCREMENT,
        client_id         INTEGER NOT NULL DEFAULT 0,
        label             TEXT    NOT NULL DEFAULT '',
        budget_start      INTEGER NOT NULL DEFAULT 0,
        budget_current    INTEGER NOT NULL DEFAULT 0,
        budget_reserved   INTEGER NOT NULL DEFAULT 0,
        start_ts          INTEGER NOT NULL DEFAULT 0,
        last_cycle_ts     INTEGER DEFAULT 0,
        total_trades      INTEGER DEFAULT 0,
        winning_trades    INTEGER DEFAULT 0,
        total_profit      INTEGER DEFAULT 0,
        avg_roi           REAL    DEFAULT 0.0,
        win_rate          REAL    DEFAULT 0.0,
        sharpe_approx     REAL    DEFAULT 0.0,
        roi_stddev        REAL    DEFAULT 0.0,
        cycle_count       INTEGER DEFAULT 0,
        status            TEXT    NOT NULL DEFAULT 'running',
        UNIQUE (client_id)
    )""")
    cur.execute("""
    CREATE TABLE IF NOT EXISTS paper_trades (
        id                  INTEGER PRIMARY KEY AUTOINCREMENT,
        client_id           INTEGER NOT NULL DEFAULT 0,
        run_client_id       INTEGER NOT NULL DEFAULT 0,
        item_id             INTEGER NOT NULL DEFAULT 0,
        item_name           TEXT    NOT NULL DEFAULT '',
        slot                INTEGER NOT NULL DEFAULT 0,
        buy_price           INTEGER NOT NULL DEFAULT 0,
        sell_price          INTEGER NOT NULL DEFAULT 0,
        qty                 INTEGER NOT NULL DEFAULT 0,
        buy_limit           INTEGER DEFAULT 0,
        budget_used         INTEGER NOT NULL DEFAULT 0,
        tax                 INTEGER NOT NULL DEFAULT 0,
        pred_profit_unit    INTEGER NOT NULL DEFAULT 0,
        pred_roi_pct        REAL    NOT NULL DEFAULT 0,
        pred_score          REAL    NOT NULL DEFAULT 0,
        confidence          REAL    NOT NULL DEFAULT 0,
        stability           REAL    NOT NULL DEFAULT 0,
        vol_daily           INTEGER NOT NULL DEFAULT 0,
        market_high_entry   INTEGER DEFAULT 0,
        market_low_entry    INTEGER DEFAULT 0,
        spread_entry        INTEGER DEFAULT 0,
        spread_pct_entry    REAL    DEFAULT 0.0,
        vol_ratio_entry     REAL    DEFAULT 0.0,
        mid_price_entry     REAL    DEFAULT 0.0,
        open_ts             INTEGER NOT NULL DEFAULT 0,
        buy_filled_ts       INTEGER DEFAULT 0,
        sell_queued_ts      INTEGER DEFAULT 0,
        closed_ts           INTEGER DEFAULT 0,
        est_buy_fill_secs   REAL    DEFAULT 0,
        est_sell_fill_secs  REAL    DEFAULT 0,
        actual_fill_secs    REAL    DEFAULT 0,
        actual_profit       INTEGER DEFAULT 0,
        actual_roi_pct      REAL    DEFAULT 0.0,
        price_at_close      INTEGER DEFAULT 0,
        price_delta_pct     REAL    DEFAULT 0.0,
        outcome             TEXT    DEFAULT '',
        exit_reason         TEXT    DEFAULT '',
        status              TEXT    NOT NULL DEFAULT 'open',
        UNIQUE (client_id)
    )""")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_usr_runs_client ON paper_trader_runs(client_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_usr_trades_run  ON paper_trades(run_client_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_usr_trades_item ON paper_trades(item_id)")
    conn.commit()


def _init_user_flip_tables(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS tracked_flips (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        source_id    INTEGER NOT NULL DEFAULT 0,
        item_id      INTEGER DEFAULT 0,
        name         TEXT    NOT NULL DEFAULT '',
        buy          INTEGER DEFAULT 0,
        sell         INTEGER DEFAULT 0,
        profit_unit  INTEGER DEFAULT 0,
        qty          INTEGER DEFAULT 0,
        est_profit   INTEGER DEFAULT 0,
        roi_pct      REAL    DEFAULT 0.0,
        vol_buy      INTEGER DEFAULT 0,
        vol_sell     INTEGER DEFAULT 0,
        timeframe    TEXT    DEFAULT '',
        ts           INTEGER DEFAULT 0,
        status       TEXT    DEFAULT 'open',
        notes        TEXT    DEFAULT '',
        synced_at    INTEGER DEFAULT (strftime('%s','now')),
        leaderboard_ok INTEGER NOT NULL DEFAULT 1,
        UNIQUE (source_id)
    )""")
    # databases made before the leaderboard check have no such column: add it (1 = counts for the leaderboard)
    if "leaderboard_ok" not in {str(r[1]) for r in cur.execute("PRAGMA table_info(tracked_flips)").fetchall()}:
        cur.execute("ALTER TABLE tracked_flips ADD COLUMN leaderboard_ok INTEGER NOT NULL DEFAULT 1")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_usr_flips_ts ON tracked_flips(ts)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_usr_flips_status ON tracked_flips(status)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_usr_flips_item ON tracked_flips(item_id)")
    conn.commit()


def _init_user_web_profile_tables(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS user_web_profile (
        profile_id      INTEGER PRIMARY KEY CHECK (profile_id = 1),
        favorites_json  TEXT    NOT NULL DEFAULT '[]',
        blocklist_json  TEXT    NOT NULL DEFAULT '[]',
        live_price_json TEXT    NOT NULL DEFAULT '{}',
        account_settings_json TEXT NOT NULL DEFAULT '{}',
        synced_at       INTEGER NOT NULL DEFAULT (strftime('%s','now'))
    )""")
    try:
        cols = {
            str(row[1])
            for row in cur.execute("PRAGMA table_info(user_web_profile)").fetchall()
            if len(row) > 1
        }
        if "blocklist_json" not in cols:
            cur.execute("ALTER TABLE user_web_profile ADD COLUMN blocklist_json TEXT NOT NULL DEFAULT '[]'")
        if "account_settings_json" not in cols:
            cur.execute("ALTER TABLE user_web_profile ADD COLUMN account_settings_json TEXT NOT NULL DEFAULT '{}'")
        if "theme_settings_json" not in cols:
            cur.execute("ALTER TABLE user_web_profile ADD COLUMN theme_settings_json TEXT NOT NULL DEFAULT '{}'")
        if "intelligence_state_json" not in cols:
            cur.execute("ALTER TABLE user_web_profile ADD COLUMN intelligence_state_json TEXT NOT NULL DEFAULT '{}'")
    except Exception as exc:
        logger.debug("user_web_profile migration skipped/failed: %s", exc)
    conn.commit()


def _sanitize_account_settings_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    display_name = str(payload.get("displayName", "") or "").strip()[:80]
    osrs_username = str(payload.get("osrsUsername", "") or "").strip()[:80]
    timezone = str(payload.get("timezone", "UTC") or "UTC").strip()[:64]
    profile_picture_url = str(payload.get("profilePictureUrl", "") or "").strip()[:512]
    member_since_ts = _safe_int(payload.get("memberSinceTs"), 0)
    discord_verified_at = _safe_int(payload.get("discordVerifiedAt"), 0)
    safe_payload: Dict[str, Any] = {
        "displayName": display_name,
        "osrsUsername": osrs_username,
        "timezone": timezone or "UTC",
        "profilePictureUrl": profile_picture_url,
        "twoFactorEnabled": bool(payload.get("twoFactorEnabled", False)),
        "liveProfileOnly": bool(payload.get("liveProfileOnly", True)),
        "liveTwoFactorOnly": bool(payload.get("liveTwoFactorOnly", True)),
        "discordVerified": bool(payload.get("discordVerified", False)),
        "discordVerifiedAt": max(0, discord_verified_at),
        "memberSinceTs": max(0, member_since_ts),
        # Opt-in: only users who switch this on appear on the public Members list and leaderboard.
        "showInMembers": bool(payload.get("showInMembers", False)),
    }
    if safe_payload["profilePictureUrl"]:
        parsed = urlparse(safe_payload["profilePictureUrl"])
        if parsed.scheme not in {"http", "https"}:
            safe_payload["profilePictureUrl"] = ""
    return safe_payload


def _sanitize_live_price_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    safe_payload: Dict[str, Any] = {}
    preset = str(payload.get("preset", "") or "").strip()[:64]
    if preset:
        safe_payload["preset"] = preset

    filters_raw = payload.get("filters", {})
    safe_filters: Dict[str, str] = {}
    if isinstance(filters_raw, dict):
        for key, value in filters_raw.items():
            key_str = str(key or "").strip()
            if key_str not in _VALID_WEB_PROFILE_FILTER_KEYS:
                continue
            value_str = str(value or "").strip()[:64]
            if value_str:
                safe_filters[key_str] = value_str
    if safe_filters:
        safe_payload["filters"] = safe_filters
    return safe_payload


def _sanitize_intelligence_state_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    safe_payload: Dict[str, Any] = {}
    active_tab = str(payload.get("activeTab", "") or "").strip()
    if active_tab in _VALID_INTELLIGENCE_TABS:
        safe_payload["activeTab"] = active_tab

    search = str(payload.get("search", "") or "").strip()[:128]
    if search:
        safe_payload["search"] = search

    overrides_raw = payload.get("thresholdOverrides", {})
    safe_overrides: Dict[str, Dict[str, float]] = {}
    if isinstance(overrides_raw, dict):
        for key, value in overrides_raw.items():
            key_str = str(key or "").strip()
            if key_str not in _VALID_INTELLIGENCE_THRESHOLD_KEYS or not isinstance(value, dict):
                continue
            safe_value: Dict[str, float] = {}
            for field in ("minProfit", "minRoi"):
                if field in value:
                    try:
                        safe_value[field] = float(value[field])
                    except (TypeError, ValueError):
                        continue
            if safe_value:
                safe_overrides[key_str] = safe_value
    if safe_overrides:
        safe_payload["thresholdOverrides"] = safe_overrides
    return safe_payload


def _sanitize_blocklist_payload(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    clean_rows: List[Dict[str, Any]] = []
    seen: set[int] = set()
    for row in list(rows or [])[:20000]:
        if not isinstance(row, dict):
            continue
        item_id = _safe_int(row.get("id"), 0)
        name = str(row.get("name", "") or "").strip()
        if item_id <= 0 or not name:
            continue
        if item_id in seen:
            continue
        seen.add(item_id)
        clean_rows.append({"id": item_id, "name": name})
    return clean_rows


def _upsert_user_web_profile(
    conn: sqlite3.Connection,
    favorites: Optional[List[str]],
    live_price: Optional[Dict[str, Any]],
    blocklist: Optional[List[Dict[str, Any]]],
    account_settings: Optional[Dict[str, Any]],
    theme_settings: Optional[Dict[str, Any]] = None,
    intelligence_state: Optional[Dict[str, Any]] = None,
) -> int:
    _init_user_web_profile_tables(conn)
    existing = conn.execute(
        "SELECT favorites_json, blocklist_json, live_price_json, account_settings_json, theme_settings_json, intelligence_state_json FROM user_web_profile WHERE profile_id = 1"
    ).fetchone()
    existing_favorites: List[str] = []
    existing_blocklist: List[Dict[str, Any]] = []
    existing_live_price: Dict[str, Any] = {}
    existing_account_settings: Dict[str, Any] = {}
    existing_theme_settings: Dict[str, Any] = {}
    existing_intelligence_state: Dict[str, Any] = {}
    if existing:
        try:
            existing_favorites = list(json.loads(str(existing[0] or "[]")))
        except Exception:
            existing_favorites = []
        try:
            existing_blocklist = list(json.loads(str(existing[1] or "[]")))
        except Exception:
            existing_blocklist = []
        try:
            existing_live_price = dict(json.loads(str(existing[2] or "{}")))
        except Exception:
            existing_live_price = {}
        try:
            existing_account_settings = dict(json.loads(str(existing[3] or "{}")))
        except Exception:
            existing_account_settings = {}
        try:
            existing_theme_settings = dict(json.loads(str(existing[4] or "{}")))
        except Exception:
            existing_theme_settings = {}
        try:
            existing_intelligence_state = dict(json.loads(str(existing[5] or "{}")))
        except Exception:
            existing_intelligence_state = {}

    favorites_input = favorites if favorites is not None else existing_favorites
    live_price_input = live_price if live_price is not None else existing_live_price
    blocklist_input = blocklist if blocklist is not None else existing_blocklist
    account_settings_input = account_settings if account_settings is not None else existing_account_settings
    theme_settings_input = theme_settings if theme_settings is not None else existing_theme_settings
    intelligence_state_input = intelligence_state if intelligence_state is not None else existing_intelligence_state

    clean_favorites: List[str] = []
    seen: set[str] = set()
    for raw in list(favorites_input or [])[:2000]:
        name = str(raw or "").strip()
        if not name:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        clean_favorites.append(name)

    safe_live_price = _sanitize_live_price_payload(dict(live_price_input or {}))
    safe_blocklist = _sanitize_blocklist_payload(list(blocklist_input or []))
    safe_account_settings = _sanitize_account_settings_payload(dict(account_settings_input or {}))
    safe_theme_settings = dict(theme_settings_input or {})
    safe_intelligence_state = _sanitize_intelligence_state_payload(dict(intelligence_state_input or {}))
    conn.execute(
        """
        INSERT OR REPLACE INTO user_web_profile (profile_id, favorites_json, blocklist_json, live_price_json, account_settings_json, theme_settings_json, intelligence_state_json, synced_at)
        VALUES (1, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            json.dumps(clean_favorites, ensure_ascii=False),
            json.dumps(safe_blocklist, ensure_ascii=False),
            json.dumps(safe_live_price, ensure_ascii=False),
            json.dumps(safe_account_settings, ensure_ascii=False),
            json.dumps(safe_theme_settings, ensure_ascii=False),
            json.dumps(safe_intelligence_state, ensure_ascii=False),
            int(time.time()),
        ),
    )
    conn.commit()
    return 1


def _read_user_web_profile(user_scope: str) -> Dict[str, Any]:
    head_db = _head_profile_bridge.head_db_path()
    if head_db:
        # Unified store: the website (head) profile is the single source of truth.
        try:
            return _head_profile_bridge.load_profile(_head_profile_bridge.engine_scope_to_head_scope(user_scope), head_db)
        except Exception as exc:
            logger.warning("read head web profile failed for %s: %s", user_scope, exc)
            return {"favorites": [], "blocklist": [], "live_price": {}, "account_settings": {}, "intelligence_state": {}, "synced_at": 0,
                    "read_error": True}  # writers must refuse: saving this would wipe the real lists
    db_path = _user_db_path(user_scope)
    if not os.path.exists(db_path):
        return {"favorites": [], "live_price": {}, "account_settings": {}, "intelligence_state": {}, "synced_at": 0}

    try:
        with sqlite3.connect(db_path, timeout=30.0) as conn:
            _init_user_web_profile_tables(conn)
            row = conn.execute(
                "SELECT favorites_json, blocklist_json, live_price_json, account_settings_json, theme_settings_json, intelligence_state_json, synced_at FROM user_web_profile WHERE profile_id = 1"
            ).fetchone()
    except Exception as exc:
        logger.warning("read user web profile failed for %s: %s", user_scope, exc)
        return {"favorites": [], "blocklist": [], "live_price": {}, "account_settings": {}, "intelligence_state": {}, "synced_at": 0,
                "read_error": True}

    if not row:
        return {"favorites": [], "blocklist": [], "live_price": {}, "account_settings": {}, "intelligence_state": {}, "synced_at": 0}

    try:
        favorites = json.loads(str(row[0] or "[]"))
    except Exception:
        favorites = []
    try:
        blocklist = json.loads(str(row[1] or "[]"))
    except Exception:
        blocklist = []
    try:
        live_price = json.loads(str(row[2] or "{}"))
    except Exception:
        live_price = {}
    try:
        account_settings = json.loads(str(row[3] or "{}"))
    except Exception:
        account_settings = {}
    try:
        theme_settings = json.loads(str(row[4] or "{}"))
    except Exception:
        theme_settings = {}
    try:
        intelligence_state = json.loads(str(row[5] or "{}"))
    except Exception:
        intelligence_state = {}

    clean_favorites = [str(name).strip() for name in favorites if str(name or "").strip()]
    clean_blocklist = _sanitize_blocklist_payload(list(blocklist if isinstance(blocklist, list) else []))
    safe_live_price = _sanitize_live_price_payload(live_price if isinstance(live_price, dict) else {})
    safe_account_settings = _sanitize_account_settings_payload(account_settings if isinstance(account_settings, dict) else {})
    safe_theme_settings = dict(theme_settings) if isinstance(theme_settings, dict) else {}
    safe_intelligence_state = _sanitize_intelligence_state_payload(intelligence_state if isinstance(intelligence_state, dict) else {})
    return {
        "favorites": clean_favorites,
        "blocklist": clean_blocklist,
        "live_price": safe_live_price,
        "account_settings": safe_account_settings,
        "theme_settings": safe_theme_settings,
        "intelligence_state": safe_intelligence_state,
        "synced_at": int(row[6] or 0),
    }


def _api_error_response(status_code: int, code: str, message: str, details: Optional[Dict[str, Any]] = None) -> JSONResponse:
    return JSONResponse(
        status_code=int(status_code),
        content={
            "success": False,
            "generated_at": int(time.time()),
            "error": {
                "code": str(code or "server_error"),
                "message": str(message or "Unexpected error"),
                "details": details,
            },
        },
    )


def _error_code_from_status(status_code: int) -> str:
    return {
        400: "bad_request",
        401: "unauthorized",
        403: "forbidden",
        404: "not_found",
        409: "conflict",
        413: "payload_too_large",
        429: "rate_limited",
        500: "server_error",
    }.get(int(status_code or 500), "server_error")


def _chart_request_id() -> str:
    return f"rq_{hashlib.sha1(str(time.time_ns()).encode('utf-8')).hexdigest()[:12]}"


def _canonical_timeframe(raw: str) -> str:
    value = str(raw or "").strip().lower()
    return {
        "1min": "1m",
        "1m": "1m",
        "5min": "5m",
        "5m": "5m",
        "1hr": "1h",
        "1h": "1h",
    }.get(value, value)


def _normalize_layout_lookup(chart: str, symbol: str, timeframe: str, layout_name: str = "default") -> tuple[str, str, str, str]:
    c = str(chart or "").strip().lower()
    s = str(symbol or "").strip()
    tf_raw = str(timeframe or "").strip().lower()
    t = _canonical_timeframe(tf_raw)
    n = str(layout_name or "default").strip() or "default"

    if c not in _ALLOWED_LAYOUT_CHARTS:
        raise HTTPException(status_code=400, detail="chart invalid")
    if tf_raw not in _ALLOWED_LAYOUT_TIMEFRAMES:
        raise HTTPException(status_code=400, detail="timeframe invalid")
    if not s or len(s) > _MAX_LAYOUT_SYMBOL_LEN:
        raise HTTPException(status_code=400, detail="symbol invalid")
    if not _LAYOUT_NAME_RE.fullmatch(n):
        raise HTTPException(status_code=400, detail="layout_name invalid")

    return c, s, t, n


def _json_load_or_default(raw: Any, fallback: Any) -> Any:
    try:
        parsed = json.loads(str(raw or ""))
    except Exception:
        return fallback
    if isinstance(fallback, list):
        return parsed if isinstance(parsed, list) else fallback
    if isinstance(fallback, dict):
        return parsed if isinstance(parsed, dict) else fallback
    return parsed


def _validate_layout_payload_size(drawings: List[Dict[str, Any]], indicators: List[Dict[str, Any]], viewport: Dict[str, Any]) -> None:
    serialized = json.dumps(
        {
            "drawings": list(drawings or []),
            "indicators": list(indicators or []),
            "viewport": dict(viewport or {}),
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    if len(serialized.encode("utf-8")) > _MAX_LAYOUT_PAYLOAD_BYTES:
        raise HTTPException(status_code=413, detail="layout payload too large")


def _validate_drawing(drawing: Dict[str, Any], symbol: str, timeframe: str) -> Dict[str, Any]:
    if not isinstance(drawing, dict):
        raise HTTPException(status_code=400, detail="drawing entry invalid")

    drawing_id = str(drawing.get("id", "") or "").strip()
    drawing_type = str(drawing.get("type", "") or "").strip().lower()
    drawing_symbol = str(drawing.get("symbol", "") or "").strip()
    drawing_timeframe = _canonical_timeframe(str(drawing.get("timeframe", "") or "").strip().lower())

    if not drawing_id or len(drawing_id) > 64 or not _DRAWING_ID_RE.fullmatch(drawing_id):
        raise HTTPException(status_code=400, detail="drawing.id invalid")
    if drawing_type not in _ALLOWED_LAYOUT_DRAWING_TYPES:
        raise HTTPException(status_code=400, detail="drawing.type invalid")
    if drawing_symbol != symbol:
        raise HTTPException(status_code=400, detail=f"drawing.symbol mismatch: {drawing_id}")
    if drawing_timeframe != timeframe:
        raise HTTPException(status_code=400, detail=f"drawing.timeframe mismatch: {drawing_id}")

    points = drawing.get("points", [])
    if not isinstance(points, list):
        raise HTTPException(status_code=400, detail=f"drawing.points invalid: {drawing_id}")

    required_two_points = {"trendline", "ray", "rect", "fib-lite"}
    required_one_point = {"hline", "vline", "text"}
    if drawing_type in required_two_points and len(points) < 2:
        raise HTTPException(status_code=400, detail=f"{drawing_type} requires at least 2 points")
    if drawing_type in required_one_point and len(points) < 1:
        raise HTTPException(status_code=400, detail=f"{drawing_type} requires at least 1 point")

    clean_points: List[Dict[str, Any]] = []
    for point in points:
        if not isinstance(point, dict):
            raise HTTPException(status_code=400, detail=f"drawing.points invalid: {drawing_id}")
        try:
            point_time = int(point.get("time", 0) or 0)
            point_price = float(point.get("price", 0) or 0)
        except Exception:
            raise HTTPException(status_code=400, detail=f"drawing.points invalid: {drawing_id}")
        if point_time < 1 or point_time > 4102444800:
            raise HTTPException(status_code=400, detail=f"drawing.point.time invalid: {drawing_id}")
        if point_price <= 0 or point_price > 1_000_000_000_000.0:
            raise HTTPException(status_code=400, detail=f"drawing.point.price invalid: {drawing_id}")
        clean_points.append({"time": point_time, "price": point_price})

    style = drawing.get("style", {})
    if not isinstance(style, dict):
        style = {}
    dash = str(style.get("dash", "solid") or "solid").strip().lower()
    width = int(style.get("width", 2) or 2)
    if dash not in _ALLOWED_LAYOUT_DASH:
        raise HTTPException(status_code=400, detail=f"drawing.style.dash invalid: {drawing_id}")
    if width < 1 or width > 12:
        raise HTTPException(status_code=400, detail=f"drawing.style.width invalid: {drawing_id}")

    return {
        "id": drawing_id,
        "type": drawing_type,
        "points": clean_points,
        "style": {
            "color": str(style.get("color", "#4da3ff") or "#4da3ff")[:16],
            "width": width,
            "dash": dash,
            "fill": str(style.get("fill", "transparent") or "transparent")[:32],
            "label": str(style.get("label", "") or "")[:80],
        },
        "locked": bool(drawing.get("locked", False)),
        "visible": bool(drawing.get("visible", True)),
        "symbol": drawing_symbol,
        "timeframe": drawing_timeframe,
    }


def _validate_indicator(indicator: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(indicator, dict):
        raise HTTPException(status_code=400, detail="indicator entry invalid")

    key = str(indicator.get("key", "") or "").strip().upper()
    source = str(indicator.get("source", "close") or "close").strip().lower()
    pane = str(indicator.get("pane", "main") or "main").strip().lower()
    custom_formula = str(indicator.get("custom_formula", "") or "").strip()

    if key not in _ALLOWED_INDICATOR_KEYS:
        raise HTTPException(status_code=400, detail="indicator.key invalid")
    if source not in _ALLOWED_INDICATOR_SOURCES:
        raise HTTPException(status_code=400, detail="indicator.source invalid")
    if pane not in _ALLOWED_INDICATOR_PANES:
        raise HTTPException(status_code=400, detail="indicator.pane invalid")
    if key == "CUSTOM":
        if not custom_formula:
            raise HTTPException(status_code=400, detail="custom indicator requires custom_formula")
        if len(custom_formula) > 400 or not _CUSTOM_FORMULA_RE.fullmatch(custom_formula):
            raise HTTPException(status_code=400, detail="custom_formula invalid")

    style = indicator.get("style", {})
    if not isinstance(style, dict):
        style = {}
    width = int(style.get("width", 2) or 2)
    if width < 1 or width > 12:
        raise HTTPException(status_code=400, detail="indicator.style.width invalid")

    params = indicator.get("params", {})
    if not isinstance(params, dict):
        params = {}

    return {
        "id": str(indicator.get("id", "") or "").strip()[:64],
        "key": key,
        "enabled": bool(indicator.get("enabled", True)),
        "source": source,
        "params": params,
        "style": {
            "color": str(style.get("color", "#f7c948") or "#f7c948")[:16],
            "width": width,
        },
        "pane": pane,
        "custom_formula": custom_formula[:400],
    }


def _validate_viewport(viewport: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(viewport, dict):
        raise HTTPException(status_code=400, detail="viewport invalid")

    time_range = viewport.get("time_range", {})
    price_range = viewport.get("price_range", {})

    if time_range:
        if not isinstance(time_range, dict):
            raise HTTPException(status_code=400, detail="viewport.time_range invalid")
        from_ts = int(time_range.get("from", 0) or 0)
        to_ts = int(time_range.get("to", 0) or 0)
        if from_ts <= 0 or to_ts <= 0 or from_ts >= to_ts:
            raise HTTPException(status_code=400, detail="viewport.time_range invalid")

    if price_range:
        if not isinstance(price_range, dict):
            raise HTTPException(status_code=400, detail="viewport.price_range invalid")
        min_price = float(price_range.get("min", 0) or 0)
        max_price = float(price_range.get("max", 0) or 0)
        if min_price <= 0 or max_price <= 0 or min_price >= max_price:
            raise HTTPException(status_code=400, detail="viewport.price_range invalid")

    return {
        "time_range": time_range if isinstance(time_range, dict) else {},
        "price_range": price_range if isinstance(price_range, dict) else {},
        "crosshair": bool(viewport.get("crosshair", True)),
        "active_tool": str(viewport.get("active_tool", "select") or "select")[:32],
        "show_volume": bool(viewport.get("show_volume", True)),
    }


def _validate_layout_upsert_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    chart, symbol, timeframe, layout_name = _normalize_layout_lookup(
        str(payload.get("chart", "") or ""),
        str(payload.get("symbol", "") or ""),
        str(payload.get("timeframe", "") or ""),
        str(payload.get("layout_name", "default") or "default"),
    )
    try:
        autosave_rev = int(payload.get("autosave_rev", 0) or 0)
    except Exception:
        autosave_rev = 0
    if autosave_rev < 0 or autosave_rev > 1_000_000_000:
        raise HTTPException(status_code=400, detail="autosave_rev invalid")

    drawings_raw = payload.get("drawings", [])
    indicators_raw = payload.get("indicators", [])
    viewport_raw = payload.get("viewport", {})
    if not isinstance(drawings_raw, list):
        raise HTTPException(status_code=400, detail="drawings invalid")
    if not isinstance(indicators_raw, list):
        raise HTTPException(status_code=400, detail="indicators invalid")

    if len(drawings_raw) > _MAX_LAYOUT_DRAWINGS:
        raise HTTPException(status_code=400, detail="too many drawings")
    if len(indicators_raw) > _MAX_LAYOUT_INDICATORS:
        raise HTTPException(status_code=400, detail="too many indicators")

    drawings = [_validate_drawing(d, symbol, timeframe) for d in drawings_raw]
    indicators = [_validate_indicator(i) for i in indicators_raw]
    viewport = _validate_viewport(viewport_raw if isinstance(viewport_raw, dict) else {})
    _validate_layout_payload_size(drawings, indicators, viewport)

    return {
        "chart": chart,
        "symbol": symbol,
        "timeframe": timeframe,
        "layout_name": layout_name,
        "drawings": drawings,
        "indicators": indicators,
        "viewport": viewport,
        "autosave_rev": autosave_rev,
        "conflict_request_id": str(payload.get("conflict_request_id", "") or "").strip()[:64],
    }


def _validate_custom_indicator_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    name = str(payload.get("name", "") or "").strip()
    formula = str(payload.get("formula", "") or "").strip()
    key = str(payload.get("key", "CUSTOM") or "CUSTOM").strip().upper()
    defaults = payload.get("defaults", {})
    if key != "CUSTOM":
        raise HTTPException(status_code=400, detail="key must be CUSTOM")
    if not name or len(name) > 64:
        raise HTTPException(status_code=400, detail="name invalid")
    lowered = formula.lower()
    blocked_tokens = ("import", "exec", "eval", "__", "os.", "sys.", "subprocess", "open(", "lambda")
    if not formula or len(formula) > 400 or not _CUSTOM_FORMULA_RE.fullmatch(formula):
        raise HTTPException(status_code=400, detail="formula invalid")
    if any(token in lowered for token in blocked_tokens):
        raise HTTPException(status_code=400, detail="formula contains blocked token")
    if not isinstance(defaults, dict):
        defaults = {}
    return {"key": "CUSTOM", "name": name, "formula": formula, "defaults": defaults}


def _init_user_chart_layout_tables(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS user_chart_layouts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_scope TEXT NOT NULL,
        chart TEXT NOT NULL,
        symbol TEXT NOT NULL,
        timeframe TEXT NOT NULL,
        layout_name TEXT NOT NULL DEFAULT 'default',
        drawings_json TEXT NOT NULL DEFAULT '[]',
        indicators_json TEXT NOT NULL DEFAULT '[]',
        viewport_json TEXT NOT NULL DEFAULT '{}',
        autosave_rev INTEGER NOT NULL DEFAULT 0,
        updated_at INTEGER NOT NULL DEFAULT (strftime('%s','now')),
        UNIQUE (user_scope, chart, symbol, timeframe, layout_name)
    )""")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_ucl_user ON user_chart_layouts(user_scope)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_ucl_lookup ON user_chart_layouts(chart, symbol, timeframe)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_ucl_updated ON user_chart_layouts(updated_at)")
    cur.execute("""
    CREATE TABLE IF NOT EXISTS user_custom_indicators (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_scope TEXT NOT NULL,
        name TEXT NOT NULL,
        formula TEXT NOT NULL,
        defaults_json TEXT NOT NULL DEFAULT '{}',
        updated_at INTEGER NOT NULL DEFAULT (strftime('%s','now')),
        UNIQUE (user_scope, name)
    )""")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_uci_user ON user_custom_indicators(user_scope)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_uci_updated ON user_custom_indicators(updated_at)")
    conn.commit()


def _layout_row_to_api(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "chart": str(row.get("chart", "") or ""),
        "symbol": str(row.get("symbol", "") or ""),
        "timeframe": str(row.get("timeframe", "") or ""),
        "layout_name": str(row.get("layout_name", "default") or "default"),
        "drawings": _json_load_or_default(row.get("drawings_json", "[]"), []),
        "indicators": _json_load_or_default(row.get("indicators_json", "[]"), []),
        "viewport": _json_load_or_default(row.get("viewport_json", "{}"), {}),
        "autosave_rev": int(row.get("autosave_rev", 0) or 0),
        "updated_at": int(row.get("updated_at", 0) or 0),
    }


def _builtin_indicator_registry() -> List[Dict[str, Any]]:
    return [
        {"key": "SMA", "name": "Simple Moving Average", "default_source": "close", "default_pane": "main", "params_schema": {"length": {"type": "int", "min": 1, "max": 1000, "default": 20}}},
        {"key": "EMA", "name": "Exponential Moving Average", "default_source": "close", "default_pane": "main", "params_schema": {"length": {"type": "int", "min": 1, "max": 1000, "default": 21}}},
        {"key": "RSI", "name": "Relative Strength Index", "default_source": "close", "default_pane": "sub1", "params_schema": {"length": {"type": "int", "min": 2, "max": 500, "default": 14}}},
        {"key": "MACD", "name": "Moving Average Convergence Divergence", "default_source": "close", "default_pane": "sub2", "params_schema": {"fast": {"type": "int", "min": 1, "max": 200, "default": 12}, "slow": {"type": "int", "min": 2, "max": 400, "default": 26}, "signal": {"type": "int", "min": 1, "max": 200, "default": 9}}},
        {"key": "VWAP", "name": "Volume Weighted Average Price", "default_source": "hlc3", "default_pane": "main", "params_schema": {}},
        {"key": "BOLLINGER", "name": "Bollinger Bands", "default_source": "close", "default_pane": "main", "params_schema": {"length": {"type": "int", "min": 2, "max": 500, "default": 20}, "mult": {"type": "float", "min": 0.1, "max": 10.0, "default": 2.0}}},
        {"key": "ADAPTIVE_SUPERTREND", "name": "Adaptive SuperTrend", "default_source": "hl2", "default_pane": "main", "params_schema": {"atr_length": {"type": "int", "min": 1, "max": 500, "default": 10}, "factor": {"type": "float", "min": 0.1, "max": 20.0, "default": 3.0}, "training_length": {"type": "int", "min": 10, "max": 1000, "default": 100}, "highvol": {"type": "float", "min": 0.01, "max": 0.99, "default": 0.75}, "midvol": {"type": "float", "min": 0.01, "max": 0.99, "default": 0.5}, "lowvol": {"type": "float", "min": 0.01, "max": 0.99, "default": 0.25}}},
        {"key": "ADAPTIVE_HMA_72S", "name": "72s Adaptive HMA+", "default_source": "close", "default_pane": "main", "params_schema": {"charger": {"type": "str", "default": "volatility"}, "min_length": {"type": "int", "min": 1, "max": 1000, "default": 172}, "max_length": {"type": "int", "min": 1, "max": 1000, "default": 233}, "adapt_pct": {"type": "float", "min": 0.0001, "max": 1.0, "default": 0.03141}, "flat": {"type": "int", "min": 1, "max": 180, "default": 17}, "show_minor": {"type": "bool", "default": True}, "minor_min": {"type": "int", "min": 1, "max": 1000, "default": 89}, "minor_max": {"type": "int", "min": 1, "max": 1000, "default": 121}, "show_zone": {"type": "bool", "default": False}, "mult": {"type": "float", "min": 0.1, "max": 20.0, "default": 2.7}, "show_signals": {"type": "bool", "default": True}}},
        {"key": "ILLIQ_168", "name": "ILLIQ 168", "default_source": "close", "default_pane": "main", "params_schema": {"length": {"type": "int", "min": 10, "max": 500, "default": 168}, "quantile": {"type": "float", "min": 0.5, "max": 0.99, "default": 0.75}, "marker_atr": {"type": "float", "min": 0.05, "max": 5.0, "default": 0.45}}},
        {"key": "ROLL_EDGE_72", "name": "Roll Edge 72", "default_source": "close", "default_pane": "main", "params_schema": {"length": {"type": "int", "min": 10, "max": 500, "default": 72}, "min_ratio": {"type": "float", "min": 0.1, "max": 20.0, "default": 2.0}, "marker_atr": {"type": "float", "min": 0.05, "max": 5.0, "default": 0.55}}},
        {"key": "CV_REGIME_168", "name": "CV Regime 168", "default_source": "close", "default_pane": "main", "params_schema": {"length": {"type": "int", "min": 10, "max": 500, "default": 168}, "cv_min": {"type": "float", "min": 0.01, "max": 2.0, "default": 0.15}, "cv_max": {"type": "float", "min": 0.01, "max": 3.0, "default": 0.6}, "marker_atr": {"type": "float", "min": 0.05, "max": 5.0, "default": 0.7}}},
        {"key": "CUSTOM", "name": "Custom Formula", "default_source": "close", "default_pane": "sub3", "params_schema": {}},
    ]


def _db_get_chart_layout(
    conn: sqlite3.Connection,
    user_scope: str,
    chart: str,
    symbol: str,
    timeframe: str,
    layout_name: str,
) -> Optional[Dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        """
        SELECT chart, symbol, timeframe, layout_name, drawings_json, indicators_json, viewport_json, autosave_rev, updated_at
        FROM user_chart_layouts
        WHERE user_scope=? AND chart=? AND symbol=? AND timeframe=? AND layout_name=?
        LIMIT 1
        """,
        (user_scope, chart, symbol, timeframe, layout_name),
    ).fetchone()
    if not row:
        return None
    return _layout_row_to_api(dict(row))


def _db_upsert_chart_layout(
    conn: sqlite3.Connection,
    user_scope: str,
    payload: Dict[str, Any],
    *,
    force: bool,
) -> Dict[str, Any]:
    request_id = _chart_request_id()
    existing = _db_get_chart_layout(
        conn,
        user_scope,
        payload["chart"],
        payload["symbol"],
        payload["timeframe"],
        payload["layout_name"],
    )
    existing_rev = int((existing or {}).get("autosave_rev", 0) or 0)
    incoming_rev = int(payload.get("autosave_rev", 0) or 0)

    if incoming_rev < existing_rev and not force:
        return {
            "conflict": True,
            "request_id": request_id,
            "client_autosave_rev": incoming_rev,
            "server_autosave_rev": existing_rev,
            "server_layout": existing,
        }

    if force and existing is not None and incoming_rev < existing_rev and not str(payload.get("conflict_request_id", "") or "").strip():
        raise HTTPException(status_code=400, detail="conflict_request_id required for force-save")

    applied_rev = incoming_rev if incoming_rev >= existing_rev else (existing_rev + 1)
    now_ts = int(time.time())
    conn.execute(
        """
        INSERT INTO user_chart_layouts (
            user_scope, chart, symbol, timeframe, layout_name,
            drawings_json, indicators_json, viewport_json, autosave_rev, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_scope, chart, symbol, timeframe, layout_name)
        DO UPDATE SET
            drawings_json=excluded.drawings_json,
            indicators_json=excluded.indicators_json,
            viewport_json=excluded.viewport_json,
            autosave_rev=excluded.autosave_rev,
            updated_at=excluded.updated_at
        """,
        (
            user_scope,
            payload["chart"],
            payload["symbol"],
            payload["timeframe"],
            payload["layout_name"],
            json.dumps(payload["drawings"], ensure_ascii=False, separators=(",", ":")),
            json.dumps(payload["indicators"], ensure_ascii=False, separators=(",", ":")),
            json.dumps(payload["viewport"], ensure_ascii=False, separators=(",", ":")),
            applied_rev,
            now_ts,
        ),
    )
    conn.commit()
    return {
        "conflict": False,
        "request_id": request_id,
        "updated_at": now_ts,
        "autosave_rev": applied_rev,
        "overwrite": bool(force and existing is not None and incoming_rev < existing_rev),
        "overwrote_autosave_rev": existing_rev if existing else 0,
    }


def _db_list_chart_layouts(conn: sqlite3.Connection, user_scope: str, chart: str, symbol: str, timeframe: str) -> List[Dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT layout_name, updated_at
        FROM user_chart_layouts
        WHERE user_scope=? AND chart=? AND symbol=? AND timeframe=?
        ORDER BY updated_at DESC, layout_name ASC
        """,
        (user_scope, chart, symbol, timeframe),
    ).fetchall()
    return [{"layout_name": str(row["layout_name"]), "updated_at": int(row["updated_at"] or 0)} for row in rows]


def _db_delete_chart_layout(
    conn: sqlite3.Connection,
    user_scope: str,
    chart: str,
    symbol: str,
    timeframe: str,
    layout_name: str,
) -> int:
    cur = conn.execute(
        """
        DELETE FROM user_chart_layouts
        WHERE user_scope=? AND chart=? AND symbol=? AND timeframe=? AND layout_name=?
        """,
        (user_scope, chart, symbol, timeframe, layout_name),
    )
    conn.commit()
    return int(cur.rowcount or 0)


def _db_upsert_custom_indicator(conn: sqlite3.Connection, user_scope: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    now_ts = int(time.time())
    conn.execute(
        """
        INSERT INTO user_custom_indicators (user_scope, name, formula, defaults_json, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(user_scope, name)
        DO UPDATE SET formula=excluded.formula, defaults_json=excluded.defaults_json, updated_at=excluded.updated_at
        """,
        (
            user_scope,
            payload["name"],
            payload["formula"],
            json.dumps(payload.get("defaults", {}), ensure_ascii=False, separators=(",", ":")),
            now_ts,
        ),
    )
    conn.commit()
    return {"key": "CUSTOM", "name": payload["name"], "formula": payload["formula"], "defaults": payload.get("defaults", {}), "updated_at": now_ts}


def _db_list_custom_indicators(conn: sqlite3.Connection, user_scope: str) -> List[Dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT name, formula, defaults_json, updated_at
        FROM user_custom_indicators
        WHERE user_scope=?
        ORDER BY updated_at DESC, name ASC
        """,
        (user_scope,),
    ).fetchall()
    out: List[Dict[str, Any]] = []
    for row in rows:
        out.append(
            {
                "key": "CUSTOM",
                "name": str(row["name"] or ""),
                "formula": str(row["formula"] or ""),
                "defaults": _json_load_or_default(row["defaults_json"], {}),
                "updated_at": int(row["updated_at"] or 0),
            }
        )
    return out


def _upsert_user_runs(conn: sqlite3.Connection, rows: List[Dict[str, Any]], src_cols: List[str]) -> int:
    """Insert/replace runs into a user's DB. 'id' from client becomes 'client_id'."""
    safe_cols = [c for c in src_cols if c in _VALID_RUNS_COLS]
    if not safe_cols:
        return 0
    inserted = 0
    cur = conn.cursor()
    for row in rows[:_MAX_PUSH_RUNS]:
        client_id = int(row.get("id") or 0)
        if client_id <= 0:
            continue
        vals = {c: row.get(c) for c in safe_cols if c != "id"}
        vals["client_id"] = client_id
        use_cols = list(vals.keys())
        placeholders = ", ".join(["?"] * len(use_cols))
        col_csv = ", ".join(use_cols)
        cur.execute(
            f"INSERT OR REPLACE INTO paper_trader_runs ({col_csv}) VALUES ({placeholders})",
            [vals[c] for c in use_cols],
        )
        inserted += 1
    conn.commit()
    return inserted


def _upsert_user_trades(conn: sqlite3.Connection, rows: List[Dict[str, Any]], src_cols: List[str]) -> int:
    """Insert/replace trades into a user's DB. 'id'→'client_id', 'run_id'→'run_client_id'."""
    safe_cols = [c for c in src_cols if c in _VALID_TRADES_COLS]
    if not safe_cols:
        return 0
    inserted = 0
    cur = conn.cursor()
    for row in rows[:_MAX_PUSH_TRADES]:
        client_id = int(row.get("id") or 0)
        if client_id <= 0:
            continue
        vals = {c: row.get(c) for c in safe_cols if c not in ("id", "run_id")}
        vals["client_id"] = client_id
        vals["run_client_id"] = int(row.get("run_id") or 0)
        use_cols = list(vals.keys())
        placeholders = ", ".join(["?"] * len(use_cols))
        col_csv = ", ".join(use_cols)
        cur.execute(
            f"INSERT OR REPLACE INTO paper_trades ({col_csv}) VALUES ({placeholders})",
            [vals[c] for c in use_cols],
        )
        inserted += 1
    conn.commit()
    return inserted


def _upsert_user_flips(conn: sqlite3.Connection, rows: List[Dict[str, Any]], src_cols: List[str]) -> int:
    safe_cols = [c for c in src_cols if c in _VALID_FLIP_COLS]
    if not safe_cols:
        return 0
    inserted = 0
    cur = conn.cursor()
    for row in rows[:_MAX_PUSH_FLIPS]:
        source_id = int(row.get("id") or row.get("source_id") or 0)
        if source_id <= 0:
            continue
        vals = {c: row.get(c) for c in safe_cols}
        vals["source_id"] = source_id
        vals["synced_at"] = int(time.time())
        use_cols = list(vals.keys())
        placeholders = ", ".join(["?"] * len(use_cols))
        col_csv = ", ".join(use_cols)
        # The app renumbers its imported flips every time it re-imports, so the same trade arrives again under a new
        # id. Identity is the trade itself: drop any older copy with other ids so each trade is stored once.
        if all(c in vals for c in ("item_id", "qty", "buy", "sell", "ts")) and int(vals.get("ts") or 0) > 0:
            cur.execute(
                "DELETE FROM tracked_flips WHERE item_id = ? AND qty = ? AND buy = ? AND sell = ? AND ts = ? "
                "AND COALESCE(timeframe, '') = COALESCE(?, '') AND source_id != ?",
                (vals["item_id"], vals["qty"], vals["buy"], vals["sell"], vals["ts"], vals.get("timeframe"), source_id),
            )
        cur.execute(
            f"INSERT OR REPLACE INTO tracked_flips ({col_csv}) VALUES ({placeholders})",
            [vals[c] for c in use_cols],
        )
        inserted += 1
    conn.commit()
    return inserted


def _read_user_paper_data(
    key_id: str,
    since_run_id: int = 0,
    since_trade_id: int = 0,
    limit_runs: int = 300,
    limit_trades: int = 3000,
) -> Dict[str, Any]:
    db_path = _user_db_path(key_id)
    if not os.path.exists(db_path):
        return {"runs": [], "trades": [], "total_runs": 0, "total_trades": 0}
    try:
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            runs  = [dict(r) for r in cur.execute(
                "SELECT * FROM paper_trader_runs WHERE client_id > ? ORDER BY client_id ASC LIMIT ?",
                (max(0, since_run_id), max(1, min(limit_runs, 5000))),
            ).fetchall()]
            trades = [dict(r) for r in cur.execute(
                "SELECT * FROM paper_trades WHERE client_id > ? ORDER BY client_id ASC LIMIT ?",
                (max(0, since_trade_id), max(1, min(limit_trades, 20000))),
            ).fetchall()]
            total_runs   = cur.execute("SELECT COUNT(*) FROM paper_trader_runs").fetchone()[0]
            total_trades = cur.execute("SELECT COUNT(*) FROM paper_trades").fetchone()[0]
        return {
            "runs": runs,
            "trades": trades,
            "total_runs": total_runs,
            "total_trades": total_trades,
        }
    except Exception as exc:
        logger.warning("Failed to read user paper DB %s: %s", db_path, exc)
        return {"runs": [], "trades": [], "total_runs": 0, "total_trades": 0, "error": str(exc)}


def _flip_tracker_query(conn: sqlite3.Connection, table_name: str, status_filter: str, limit: int,
                        world: str = "main") -> List[Dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    safe_limit = max(1, min(int(limit or 500), 5000))
    cols = {str(r[1]) for r in cur.execute(f"PRAGMA table_info({table_name})").fetchall()}
    source_expr = "source_id" if "source_id" in cols else "id"
    base_sql = (
        f"SELECT id, {source_expr} AS source_id, item_id, name, buy, sell, qty, profit_unit, est_profit, roi_pct, "
        f"vol_buy, vol_sell, timeframe, ts, status, notes FROM {table_name}"
    )
    where_parts = ["COALESCE(timeframe,'') != 'recipe'"]
    # HCW: Hardcore flips carry an (HCW) tag in their notes; each economy only ever sees its own
    where_parts.append("COALESCE(notes,'') LIKE '%(HCW)%'" if world == "hc" else "COALESCE(notes,'') NOT LIKE '%(HCW)%'")
    if status_filter == "open":
        where_parts.append("COALESCE(status,'open') = 'open'")
    elif status_filter == "closed":
        where_parts.append("status = 'closed'")
    sql = f"{base_sql} WHERE {' AND '.join(where_parts)} ORDER BY ts DESC, id DESC LIMIT ?"
    rows = [dict(r) for r in cur.execute(sql, (safe_limit,)).fetchall()]
    for row in rows:
        if "source_id" not in row or row.get("source_id") in (None, ""):
            row["source_id"] = int(row.get("id") or 0)
    return rows


def _flip_tracker_summary(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    total_profit = sum(int(r.get("est_profit") or 0) for r in rows)
    roi_vals = [float(r.get("roi_pct") or 0.0) for r in rows if r.get("roi_pct") is not None]
    open_count = sum(1 for r in rows if str(r.get("status") or "open").lower() == "open")
    closed_count = sum(1 for r in rows if str(r.get("status") or "").lower() == "closed")
    return {
        "count": len(rows),
        "open_count": open_count,
        "closed_count": closed_count,
        "total_profit": total_profit,
        "avg_roi": (sum(roi_vals) / len(roi_vals)) if roi_vals else 0.0,
    }


def _read_main_flip_tracker_data(status_filter: str, limit: int, world: str = "main") -> Dict[str, Any]:
    def _load() -> List[Dict[str, Any]]:
        with _connect_sqlite_with_busy_timeout(DB_PATH) as conn:
            return _flip_tracker_query(conn, "flips", status_filter, limit, world)

    rows = _run_with_sqlite_lock_retry(_load, "main flip tracker")
    return {"rows": rows, "summary": _flip_tracker_summary(rows), "source": "local-db"}


def _read_user_flip_tracker_data(user_scope: str, status_filter: str, limit: int, world: str = "main") -> Dict[str, Any]:
    db_path = _user_db_path(user_scope)
    if not os.path.exists(db_path):
        return {"rows": [], "summary": _flip_tracker_summary([]), "source": "user-sync-db"}

    def _load() -> List[Dict[str, Any]]:
        with _connect_sqlite_with_busy_timeout(db_path) as conn:
            _init_user_flip_tables(conn)
            return _flip_tracker_query(conn, "tracked_flips", status_filter, limit, world)

    rows = _dedupe_flip_rows(_run_with_sqlite_lock_retry(_load, f"user flip tracker {user_scope}"))
    return {"rows": rows, "summary": _flip_tracker_summary(rows), "source": "user-sync-db"}


def _dedupe_flip_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The desktop app's synced copy ('import' rows) and the plugin's own rows can hold the same flip.
    Keep one: an 'import' row is dropped when a non-import row has the same item, quantity and status within 15 minutes."""
    def key(r: Dict[str, Any]) -> Tuple[Any, Any, Any]:
        return (r.get("item_id"), r.get("qty"), r.get("status"))
    own: Dict[Tuple[Any, Any, Any], List[int]] = {}
    for r in rows:
        if str(r.get("timeframe") or "") != "import":
            own.setdefault(key(r), []).append(int(r.get("ts") or 0))
    out = []
    for r in rows:
        if str(r.get("timeframe") or "") == "import":
            ts = int(r.get("ts") or 0)
            if any(abs(ts - t) <= 900 for t in own.get(key(r), [])):
                continue
        out.append(r)
    return out


# ---------------------------------------------------------------------------
# Server-side (own fleet) paper sync payload — unchanged, reads from main DB
# ---------------------------------------------------------------------------

def _paper_sync_payload(
    since_run_id: int = 0,
    since_trade_id: int = 0,
    limit_runs: int = 300,
    limit_trades: int = 3000,
) -> Dict[str, Any]:
    runs_cols = _table_columns("paper_trader_runs")
    trades_cols = _table_columns("paper_trades")

    if not runs_cols or not trades_cols:
        return {
            "runs": [],
            "trades": [],
            "runs_columns": runs_cols,
            "trades_columns": trades_cols,
            "max_run_id": int(since_run_id or 0),
            "max_trade_id": int(since_trade_id or 0),
            "generated_at": int(time.time()),
        }

    runs_query = (
        f"SELECT {', '.join(runs_cols)} FROM paper_trader_runs "
        "WHERE id > ? ORDER BY id ASC LIMIT ?"
    )
    trades_query = (
        f"SELECT {', '.join(trades_cols)} FROM paper_trades "
        "WHERE id > ? ORDER BY id ASC LIMIT ?"
    )

    runs_rows = _db_fetchall(runs_query, (max(0, int(since_run_id or 0)), max(1, min(int(limit_runs or 300), 5000))))
    trades_rows = _db_fetchall(trades_query, (max(0, int(since_trade_id or 0)), max(1, min(int(limit_trades or 3000), 20000))))

    runs = [dict(zip(runs_cols, row)) for row in runs_rows]
    trades = [dict(zip(trades_cols, row)) for row in trades_rows]

    max_run_id = int(since_run_id or 0)
    max_trade_id = int(since_trade_id or 0)
    if runs:
        max_run_id = max(max_run_id, max(int(r.get("id") or 0) for r in runs))
    if trades:
        max_trade_id = max(max_trade_id, max(int(t.get("id") or 0) for t in trades))

    return {
        "runs": runs,
        "trades": trades,
        "runs_columns": runs_cols,
        "trades_columns": trades_cols,
        "max_run_id": max_run_id,
        "max_trade_id": max_trade_id,
        "generated_at": int(time.time()),
    }


# ---------------------------------------------------------------------------
# Local web paper-trader payload: local fleet DB only
# ---------------------------------------------------------------------------

# Rows from fleet DBs get ids shifted by (index + 1) * this offset so they can never
# collide with main-DB ids or with each other. Trades keep pointing to their run
# because run_id is shifted by the same offset.
LOCAL_FLEET_ID_OFFSET = 1_000_000_000


def _local_fleet_db_paths() -> List[str]:
    # Only the DB the fleet runner writes to; the stale gui/data copy is ignored.
    return [os.path.join(BASE_DIR, "data", "local_paper_fleet.db")]


def _read_fleet_db_rows(
    db_path: str, offset: int, since_run_id: int, since_trade_id: int,
    limit_runs: int, limit_trades: int,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    if not os.path.isfile(db_path):
        return [], []
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except Exception:
        return [], []
    try:
        def _cols(table: str) -> List[str]:
            return [str(r[1]) for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]

        runs_cols = _cols("paper_trader_runs")
        trades_cols = _cols("paper_trades")
        if not runs_cols or not trades_cols:
            return [], []
        run_floor = max(0, int(since_run_id) - offset)
        trade_floor = max(0, int(since_trade_id) - offset)
        runs = [
            dict(zip(runs_cols, r)) for r in conn.execute(
                f"SELECT {', '.join(runs_cols)} FROM paper_trader_runs WHERE id > ? ORDER BY id ASC LIMIT ?",
                (run_floor, limit_runs),
            ).fetchall()
        ]
        trades = [
            dict(zip(trades_cols, r)) for r in conn.execute(
                f"SELECT {', '.join(trades_cols)} FROM paper_trades WHERE id > ? ORDER BY id ASC LIMIT ?",
                (trade_floor, limit_trades),
            ).fetchall()
        ]
    except Exception:
        return [], []
    finally:
        conn.close()

    for run in runs:
        run["id"] = int(run.get("id") or 0) + offset
        run["source"] = "local_fleet"
        run.setdefault("budget_reserved", 0)
        for key in ("budget_start", "budget_current", "total_trades", "winning_trades", "total_profit", "cycle_count"):
            if run.get(key) is None:
                run[key] = 0
        if not run.get("status"):
            run["status"] = "running"
    for trade in trades:
        trade["id"] = int(trade.get("id") or 0) + offset
        trade["run_id"] = int(trade.get("run_id") or 0) + offset
        trade["source"] = "local_fleet"
        if trade.get("qty") is None:
            trade["qty"] = 0
        if not trade.get("status"):
            trade["status"] = "open"
        if trade.get("item_name") is None:
            trade["item_name"] = ""
    return runs, trades


def _local_paper_payload(
    since_run_id: int = 0,
    since_trade_id: int = 0,
    limit_runs: int = 300,
    limit_trades: int = 3000,
) -> Dict[str, Any]:
    """Local web payload: local fleet runs only (never the main DB's old VPS-bot runs).

    Only the local GUI route uses this; the VPS sync routes keep _paper_sync_payload.
    """
    lr = max(1, min(int(limit_runs or 300), 5000))
    lt = max(1, min(int(limit_trades or 3000), 20000))
    all_runs: List[Dict[str, Any]] = []
    all_trades: List[Dict[str, Any]] = []
    seen: set = set()
    for index, path in enumerate(_local_fleet_db_paths()):
        real = os.path.realpath(path)
        if real in seen:
            continue
        seen.add(real)
        offset = index * LOCAL_FLEET_ID_OFFSET  # first (only) DB keeps its own ids
        runs, trades = _read_fleet_db_rows(path, offset, since_run_id, since_trade_id, lr, lt)
        all_runs.extend(runs)
        all_trades.extend(trades)
    if any(t.get("status") not in ("closed", "cancelled", "buy_queued") for t in all_trades):
        try:
            from app.backend.paper_metrics import add_open_values
            df = _wiki_cache_client("main").get_latest()
            lows = {} if df is None or df.empty else {
                int(iid): {"low": v} for iid, v in df["low"].items() if v is not None and v == v}
            add_open_values(all_trades, lows)
        except Exception as exc:
            logger.warning("Paper trader: open positions not valued: %s", exc)
    return {
        "runs": all_runs,
        "trades": all_trades,
        "runs_columns": sorted({k for r in all_runs for k in r}),
        "trades_columns": sorted({k for t in all_trades for k in t}),
        "max_run_id": max([int(since_run_id or 0)] + [r["id"] for r in all_runs]),
        "max_trade_id": max([int(since_trade_id or 0)] + [t["id"] for t in all_trades]),
        "generated_at": int(time.time()),
    }


def _upsert_sync_rows(table_name: str, rows: List[Dict[str, Any]], columns: List[str]) -> int:
    if not rows or not columns:
        return 0
    safe_table = "paper_trader_runs" if table_name == "paper_trader_runs" else "paper_trades"
    existing = _table_columns(safe_table)
    use_cols = [c for c in columns if c in existing]
    if not use_cols:
        return 0

    placeholders = ", ".join(["?"] * len(use_cols))
    col_csv = ", ".join(use_cols)
    sql = f"INSERT OR REPLACE INTO {safe_table} ({col_csv}) VALUES ({placeholders})"
    payload = [tuple(row.get(c) for c in use_cols) for row in rows]

    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()
        cur.executemany(sql, payload)
        conn.commit()
    return len(payload)


def _safe_remote_health(url: str) -> Dict[str, Any]:
    if not url:
        return {
            "configured": False,
            "online": False,
            "url": "",
            "latency_ms": None,
            "checked_at": int(time.time()),
            "error": "remote url not configured",
        }

    health_url = f"{url}/health"
    start = time.perf_counter()
    try:
        response = requests.get(health_url, timeout=2.0)
        latency_ms = int((time.perf_counter() - start) * 1000)
        return {
            "configured": True,
            "online": response.ok,
            "url": url,
            "latency_ms": latency_ms,
            "checked_at": int(time.time()),
            "error": "" if response.ok else f"status={response.status_code}",
        }
    except Exception as exc:
        return {
            "configured": True,
            "online": False,
            "url": url,
            "latency_ms": None,
            "checked_at": int(time.time()),
            "error": str(exc),
        }


def _profit_split_summary() -> Dict[str, Any]:
    main_row = _db_fetchone(
        "SELECT COUNT(*), COALESCE(SUM(est_profit),0) FROM flips WHERE timeframe='import'"
    )
    leaderboard_row = _db_fetchone(
        "SELECT COUNT(*), COALESCE(SUM(est_profit),0) FROM flips "
        "WHERE timeframe NOT IN ('recipe','import','synced','runelite') AND status='closed'"
    )

    main_count = int(main_row[0]) if main_row else 0
    main_profit = int(main_row[1]) if main_row else 0
    leaderboard_count = int(leaderboard_row[0]) if leaderboard_row else 0
    leaderboard_profit = int(leaderboard_row[1]) if leaderboard_row else 0

    return {
        "main": {
            "source": "runelite_import",
            "count": main_count,
            "profit_gp": main_profit,
        },
        "leaderboard": {
            "source": "tracked_closed_flips",
            "count": leaderboard_count,
            "profit_gp": leaderboard_profit,
        },
    }


# ── Dashboard-data response cache (short TTL to avoid 10s query on every hit) ──
_DASHBOARD_CACHE: Dict[str, Any] = {}
_DASHBOARD_CACHE_TS: float = 0.0
_DASHBOARD_CACHE_TTL: float = 30.0  # seconds


def _local_dashboard_snapshot(limit: int = 30) -> Dict[str, Any]:
    global _DASHBOARD_CACHE, _DASHBOARD_CACHE_TS
    now = time.time()
    if (now - _DASHBOARD_CACHE_TS) < _DASHBOARD_CACHE_TTL and _DASHBOARD_CACHE:
        return _DASHBOARD_CACHE
    account = _db_fetchone(
        "SELECT inventory_cash, ge_cash_committed, ge_cash_uncollected, bank_value, active_offers, timestamp "
        "FROM live_account_metrics ORDER BY id DESC LIMIT 1"
    )
    offers = _db_fetchall(
        "SELECT slot, item_id, price, total_qty, qty_sold, state, timestamp "
        "FROM live_ge_offers ORDER BY id DESC LIMIT ?",
        (max(1, min(limit, 200)),),
    )

    account_payload = {
        "inventory_cash": int(account[0]) if account else 0,
        "ge_cash_committed": int(account[1]) if account else 0,
        "ge_cash_uncollected": int(account[2]) if account else 0,
        "bank_value": int(account[3]) if account else 0,
        "active_offers": int(account[4]) if account else 0,
        "updated_at": str(account[5]) if account else "",
    }

    offer_items: List[Dict[str, Any]] = []
    for row in offers:
        slot, item_id, price, total_qty, qty_sold, state, timestamp = row
        fill_pct = (float(qty_sold) / float(total_qty) * 100.0) if total_qty else 0.0
        offer_items.append({
            "slot": int(slot or 0),
            "item_id": int(item_id or 0),
            "price": int(price or 0),
            "total_qty": int(total_qty or 0),
            "qty_sold": int(qty_sold or 0),
            "fill_pct": round(fill_pct, 1),
            "state": str(state or "UNKNOWN"),
            "timestamp": str(timestamp or ""),
        })

    item_rows = _db_fetchall(
        """
        SELECT ps.item_id, ps.item_name,
               (SELECT COUNT(*) FROM price_snapshots p2 WHERE p2.item_id = ps.item_id) AS samples,
               ps.timestamp, ps.buy_price, ps.sell_price, ps.margin, ps.total_volume
        FROM price_snapshots ps
        INNER JOIN (
            SELECT item_id, MAX(timestamp) AS max_ts
            FROM price_snapshots
            WHERE item_name IS NOT NULL AND item_name != ''
            GROUP BY item_id
        ) latest ON ps.item_id = latest.item_id AND ps.timestamp = latest.max_ts
        ORDER BY ps.timestamp DESC
        LIMIT ?
        """,
        (max(1, min(limit, 500)),),
    )

    items_payload: List[Dict[str, Any]] = []
    for item_id, item_name, samples, last_ts, buy_price, sell_price, margin, total_volume in item_rows:
        clean_name = str(item_name or "").strip()
        if not clean_name:
            continue
        buy_i = int(buy_price or 0)
        sell_i = int(sell_price or 0)
        spread_i = int(margin if margin is not None else (buy_i - sell_i))
        roi_pct = round((float(spread_i) / float(sell_i) * 100.0), 2) if sell_i > 0 else 0.0
        items_payload.append({
            "item_id": int(item_id or 0),
            "item_name": clean_name,
            "samples": int(samples or 0),
            "last_ts": str(last_ts or ""),
            "buy": buy_i,
            "sell": sell_i,
            "spread": spread_i,
            "roi_pct": roi_pct,
            "total_volume": int(total_volume or 0),
        })

    result = {
        "mode": "offline-first",
        "db_path": DB_PATH,
        "account": account_payload,
        "offers": offer_items,
        "items": items_payload,
        "profit_split": _profit_split_summary(),
        "generated_at": int(time.time()),
    }
    _DASHBOARD_CACHE.clear()
    _DASHBOARD_CACHE.update(result)
    _DASHBOARD_CACHE_TS = time.time()
    return result


def _guest_dashboard_snapshot(payload: Dict[str, Any]) -> Dict[str, Any]:
    safe_payload = dict(payload or {})
    safe_payload["account"] = {
        "inventory_cash": 0,
        "ge_cash_committed": 0,
        "ge_cash_uncollected": 0,
        "bank_value": 0,
        "active_offers": 0,
        "updated_at": "",
    }
    safe_payload["offers"] = []
    safe_payload["profit_split"] = {
        "main": {
            "source": "runelite_import",
            "count": 0,
            "profit_gp": 0,
            "hidden": True,
        },
        "leaderboard": {
            "source": "tracked_closed_flips",
            "count": 0,
            "profit_gp": 0,
            "hidden": True,
        },
    }
    safe_payload["private_data_hidden"] = True
    return safe_payload


def _branding_payload() -> Dict[str, Any]:
    cfg = _load_local_config()

    def _get(key: str, default: str = "") -> str:
        return str(cfg.get(key, default) or "").strip()

    presence = resolve_discord_presence(
        cache_root=os.path.join(BASE_DIR, "data", "cache"),
        default_online=bool(cfg.get("discord_enabled", False)),
        default_auth="webhook",
        default_status_text="Discord: offline",
        logger=logger,
        log_level="debug",
    )
    discord_display_name = str(presence.get("discord_display_name", "") or "").strip()
    discord_connection_id = str(presence.get("discord_connection_id", "") or "").strip()
    discord_online = bool(presence.get("discord_online", False))
    discord_auth = str(presence.get("discord_auth", "webhook") or "webhook").strip() or "webhook"
    discord_status_text = str(presence.get("discord_status_text", "Discord: offline") or "Discord: offline")
    if not discord_display_name:
        discord_display_name = "Webhook"  # never derive this from the webhook address: its last part is a secret
    discord_display = f"{discord_display_name} {discord_connection_id}".strip()

    return {
        "brand_name": _get("brand_name", "RYUREX Ultimate Flipper"),
        "brand_tagline": _get("brand_tagline", "Offline-first local intelligence hub"),
        "banner_primary": _get("banner_primary", "/assets/ryurex_dragon_banner_v2.gif"),
        "banner_mobile": _get("banner_mobile", "/assets/ryurex_dragon_banner_v2.gif"),
        "banner_tablet": _get("banner_tablet", "/assets/ryurex_dragon_banner_v2.gif"),
        "banner_ultra": _get("banner_ultra", "/assets/ryurex_dragon_banner_v2.gif"),
        "banner_desktop": _get("banner_desktop", "/assets/ryurex_dragon_banner_v2.gif"),
        "logo": _get("brand_logo", "/assets/ryurex_mascot.png"),
        "github_icon": _get("github_icon", "https://github.githubassets.com/images/modules/logos_page/GitHub-Mark.png"),
        "discord_icon": _get("discord_icon", "https://assets-global.website-files.com/6257adef93867e50d84d30e2/636e0a6a49cf127bf92de1e2_icon_clyde_blurple_RGB.png"),
        "website_icon": _get("website_icon", _get("brand_logo", "/assets/ryurex_mascot.png")),
        "github_url": _get("github_url", ""),
        "discord_url": _get("discord_url", "https://discord.gg/kYqgq2uDvB"),
        "website_url": _get("website_url", _get("remote_site_url", "")),
        "guild_id": str(os.getenv("DISCORD_GUILD_ID") or ""),
        "discord_online": discord_online,
        "discord_name": discord_display,
        "discord_auth": discord_auth,
        "discord_connection_id": discord_connection_id,
        "discord_status_text": discord_status_text,
    }


def _local_chart_snapshot(limit: int = 180) -> Dict[str, Any]:
    capped_limit = max(30, min(limit, 720))
    account_rows = _db_fetchall(
        "SELECT timestamp, inventory_cash, ge_cash_committed, ge_cash_uncollected, bank_value "
        "FROM live_account_metrics ORDER BY id DESC LIMIT ?",
        (capped_limit,),
    )
    offer_rows = _db_fetchall(
        "SELECT timestamp, total_qty, qty_sold "
        "FROM live_ge_offers ORDER BY id DESC LIMIT ?",
        (capped_limit,),
    )

    account_series: List[Dict[str, Any]] = []
    for ts, inventory_cash, ge_cash_committed, ge_cash_uncollected, bank_value in reversed(account_rows):
        account_series.append({
            "timestamp": str(ts or ""),
            "inventory_cash": int(inventory_cash or 0),
            "ge_cash_committed": int(ge_cash_committed or 0),
            "ge_cash_uncollected": int(ge_cash_uncollected or 0),
            "bank_value": int(bank_value or 0),
        })

    offer_series: List[Dict[str, Any]] = []
    for ts, total_qty, qty_sold in reversed(offer_rows):
        total_qty_i = int(total_qty or 0)
        qty_sold_i = int(qty_sold or 0)
        fill_pct = (float(qty_sold_i) / float(total_qty_i) * 100.0) if total_qty_i else 0.0
        offer_series.append({
            "timestamp": str(ts or ""),
            "fill_pct": round(fill_pct, 2),
            "qty_sold": qty_sold_i,
            "total_qty": total_qty_i,
        })

    return {
        "account_series": account_series,
        "offer_fill_series": offer_series,
        "generated_at": int(time.time()),
    }


def _local_client_connection_status() -> Dict[str, Any]:
    stale_after_sec = max(30, int(str(os.getenv("RYUREX_CLIENT_STALE_SEC", "180"))))

    latest_metrics = _db_fetchone(
        "SELECT COALESCE(CAST(strftime('%s', timestamp) AS INTEGER), 0) "
        "FROM live_account_metrics ORDER BY id DESC LIMIT 1"
    )
    latest_offers = _db_fetchone(
        "SELECT COALESCE(CAST(strftime('%s', timestamp) AS INTEGER), 0) "
        "FROM live_ge_offers ORDER BY id DESC LIMIT 1"
    )

    metrics_ts = int(latest_metrics[0]) if latest_metrics else 0
    offers_ts = int(latest_offers[0]) if latest_offers else 0
    latest_ts = max(metrics_ts, offers_ts)
    now_ts = int(time.time())

    if metrics_ts > 0 and offers_ts > 0 and metrics_ts == offers_ts:
        heartbeat_source = "account+offers"
    elif latest_ts == metrics_ts and metrics_ts > 0:
        heartbeat_source = "account"
    elif latest_ts == offers_ts and offers_ts > 0:
        heartbeat_source = "offers"
    else:
        heartbeat_source = "none"

    if latest_ts <= 0:
        return {
            "connected": False,
            "status": "offline",
            "last_seen_ts": 0,
            "last_seen_sec": None,
            "last_seen_iso": "",
            "stale_after_sec": stale_after_sec,
            "heartbeat_source": heartbeat_source,
            "last_metrics_ts": metrics_ts,
            "last_offers_ts": offers_ts,
            "reason": "no-ingested-client-data",
            "checked_at": now_ts,
        }

    age_sec = max(0, now_ts - latest_ts)
    connected = age_sec <= stale_after_sec
    return {
        "connected": connected,
        "status": "online" if connected else "offline",
        "last_seen_ts": latest_ts,
        "last_seen_sec": age_sec,
        "last_seen_iso": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(latest_ts)),
        "stale_after_sec": stale_after_sec,
        "heartbeat_source": heartbeat_source,
        "last_metrics_ts": metrics_ts,
        "last_offers_ts": offers_ts,
        "reason": "fresh-ingestion" if connected else "stale-ingestion",
        "checked_at": now_ts,
    }

_PROVEN_CACHE: Dict[str, Any] = {}
_PROVEN_TTL_SEC = 600
_PROVEN_LIMIT = 30


_COMMUNITY_DB = os.path.join(BASE_DIR, "data", "community_flips.db")
_FLEET_DB = os.environ.get("RYUREX_FLEET_DB", "").strip() or os.path.join(BASE_DIR, "data", "vps_paper_fleet.db")
_COMMUNITY_REFRESH: Dict[str, float] = {"at": 0.0}


def _plugin_proven(source: str = "both") -> Dict[str, Any]:
    """Real verified user flips (anonymous) and simulated proven flips, kept apart (see srv/proven_provider.py).

    The community table is rebuilt from the users' sync DBs at most every ten minutes; the whole body is cached
    for ten minutes per source.
    """
    now = time.time()
    key = source if source in ("actual", "simulated", "both") else "both"
    cached = _PROVEN_CACHE.get(key)
    if cached and now - cached[0] < _PROVEN_TTL_SEC:
        return cached[1]
    from app.backend.srv import community_flips, proven_provider
    if now - _COMMUNITY_REFRESH["at"] >= _PROVEN_TTL_SEC:
        try:
            community_flips.refresh_community_flips(PAPER_SYNC_DIR, _COMMUNITY_DB)
        except Exception as exc:
            logger.warning("Community flips refresh failed: %s", exc)
        _COMMUNITY_REFRESH["at"] = now
    latest: Dict[int, Dict[str, int]] = {}
    try:
        df = _wiki_cache_client("main").get_latest()
        if df is not None and not df.empty:
            for iid, row in df.iterrows():
                lo, hi = row.get("low"), row.get("high")
                latest[int(iid)] = {"low": int(lo) if lo == lo and lo is not None else 0,
                                    "high": int(hi) if hi == hi and hi is not None else 0}
    except Exception as exc:
        logger.warning("Proven: latest prices unavailable: %s", exc)
    mapping: Dict[int, Dict[str, Any]] = {}
    try:
        mapping = {int(r["id"]): r for r in _cached_mapping_payload() if r.get("id") is not None}
    except Exception as exc:
        logger.warning("Proven: mapping unavailable: %s", exc)
    body = proven_provider.build_body(key, fleet_db=_FLEET_DB, community_db=_COMMUNITY_DB, latest=latest, mapping=mapping)
    _PROVEN_CACHE[key] = (now, body)
    return body


def _start_pick_scheduler():
    """Phase 0 evidence log (tasks/paper-engine-phase0-1-design.md). Off unless RYUREX_PICK_LOG=1."""
    if os.environ.get("RYUREX_PICK_LOG", "0") != "1":
        return None
    try:
        from pick_scheduler import PickScheduler  # same import style as the other backend modules
        build_market_rows = _plugin_routes.build_market_rows
        sched = PickScheduler(
            DB_PATH,
            stat_rows=_plugin_picks,
            market_rows=lambda: build_market_rows(
                _cached_mapping_payload() or [], (_cached_latest_payload() or {}).get("data", {}),
                (_cached_24h_payload() or {}).get("data", {}), tax=_ge_tax, window=None),
            build_picks=_plugin_routes.build_picks,
            interval=int(os.environ.get("RYUREX_PICK_LOG_INTERVAL", "900")),
        )
        sched.start()
        logger.info("Pick evidence log started (interval %ss)", sched.interval)
        return sched
    except Exception:
        logger.exception("Pick evidence log failed to start; engine continues without it")
        return None


def _start_paper_phase1():
    """Phase 1 paper engine (tasks/paper-engine-phase0-1-design.md s5). Off unless RYUREX_PAPER_PHASE1=1."""
    if os.environ.get("RYUREX_PAPER_PHASE1", "0") != "1":
        return None
    try:
        from paper_phase1 import PaperPhase1
        build_market_rows = _plugin_routes.build_market_rows
        eng = PaperPhase1(
            DB_PATH,
            market_rows=lambda: build_market_rows(
                _cached_mapping_payload() or [], (_cached_latest_payload() or {}).get("data", {}),
                (_cached_24h_payload() or {}).get("data", {}), tax=_ge_tax, window=None),
            interval=int(os.environ.get("RYUREX_PAPER_PHASE1_INTERVAL", "900")),
        )
        eng.start()
        logger.info("Paper phase1 started (interval %ss)", eng.interval)
        return eng
    except Exception:
        logger.exception("Paper phase1 failed to start; engine continues without it")
        return None


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Initialize DB, Caches, Modules
    logger.info("Initializing RYUREX Core Headless Engine...")
    from app.backend.srv.key_guard import require_real_api_keys

    require_real_api_keys()
    init_db()
    app.state.wiki_client = WikiClient()
    app.state.remote_base_url = _remote_base_url_from_config()
    app.state.remote_health_cache = _safe_remote_health(app.state.remote_base_url)
    retention_task = asyncio.create_task(_retention_loop())
    pick_scheduler = _start_pick_scheduler()
    paper_phase1 = _start_paper_phase1()
    yield
    # Shutdown: Clean up connections
    retention_task.cancel()
    if pick_scheduler is not None:
        pick_scheduler.stop()
    if paper_phase1 is not None:
        paper_phase1.stop()
    logger.info("Shutting down RYUREX Core Headless Engine...")

app = FastAPI(
    title="RYUREX Headless Engine",
    description="High Velocity Analysis Bridge for Discord & RuneLite",
    version="2.0.1-HFT",
    lifespan=lifespan,
    docs_url="/docs" if _parse_bool(os.getenv("RYUREX_ENABLE_API_DOCS", "0"), default=False) else None,
    redoc_url="/redoc" if _parse_bool(os.getenv("RYUREX_ENABLE_API_DOCS", "0"), default=False) else None,
    openapi_url="/openapi.json" if _parse_bool(os.getenv("RYUREX_ENABLE_API_DOCS", "0"), default=False) else None,
)

_cors_origins = [
    "http://127.0.0.1:3000",
    "http://localhost:3000",
    "http://127.0.0.1:3670",
    "http://localhost:3670",
    "http://127.0.0.1:3001",
    "http://localhost:3001",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/assets", StaticFiles(directory=os.path.join(APP_DIR, "assets")), name="assets")

# Offline-first local website dashboard
def get_osrs_dashboard_html() -> str:
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
    template_path = os.path.join(base_dir, 'app', 'frontend', 'templates', 'dashboard.html')
    if os.path.exists(template_path):
        with open(template_path, 'r', encoding='utf-8') as f:
            return f.read()
    return '<h1>Dashboard Template Not Found</h1>'

# --- Standard Rest Endpoints (For Discord Slash Commands & Sync Fetching) ---


_ITEM_CHART_TIMEFRAME_ALIASES = {
    "1min": "1m",
    "5min": "5m",
    "1hr": "1h",
    "1d": "24h",
    "3mo": "5mo",
}

_ITEM_CHART_TIMEFRAME_SPECS: Dict[str, Dict[str, Any]] = {
    "1m": {
        "source_timestep": "1m",
        "lookback": pd.Timedelta(hours=24),
        "window_label": "24h / 1m candles",
        "target_points": 1440,
    },
    "5m": {
        "source_timestep": "5m",
        "lookback": pd.Timedelta(hours=3),
        "window_label": "3h / 5m candles",
        "target_points": 36,
    },
    "1h": {
        "source_timestep": "1h",
        "lookback": pd.Timedelta(days=30),
        "window_label": "30d / 1h candles",
        "target_points": 720,
    },
    "6h": {
        "source_timestep": "5m",
        "lookback": pd.Timedelta(hours=6),
        "window_label": "6h / 5m candles",
        "target_points": 72,
    },
    "24h": {
        "source_timestep": "5m",
        "lookback": pd.Timedelta(days=1),
        "window_label": "24h / 5m candles",
        "target_points": 288,
    },
    # Everything the price feed holds for 5-minute candles (365 points, ~30h). The website's 5m / 15m charts
    # use this so scrolling back reaches the feed's real limit instead of stopping at 24h.
    "5m-max": {
        "source_timestep": "5m",
        "lookback": pd.Timedelta(hours=31),
        "window_label": "30h / 5m candles",
        "target_points": 365,
    },
    "1wk": {
        "source_timestep": "1h",
        "lookback": pd.Timedelta(days=7),
        "window_label": "7d / 1h candles",
        "target_points": 168,
    },
    "1mo": {
        "source_timestep": "24h",
        "lookback": pd.Timedelta(days=30),
        "window_label": "30d / 1d candles",
        "target_points": 30,
    },
    "5mo": {
        "source_timestep": "24h",
        "lookback": pd.Timedelta(days=120),
        "window_label": "4 months / 1d candles",
        "target_points": 120,
    },
    "1y": {
        "source_timestep": "24h",
        "lookback": pd.Timedelta(days=365),
        "window_label": "365d / 1d candles",
        "target_points": 365,
    },
}


def _safe_timestep(value: str) -> str:
    ts = str(value or "1h").strip().lower()
    canonical = _ITEM_CHART_TIMEFRAME_ALIASES.get(ts, ts)
    if canonical in _ITEM_CHART_TIMEFRAME_SPECS:
        return canonical
    return "1h"


def _item_chart_limit(ts_mapped: str, limit: int) -> int:
    spec = _ITEM_CHART_TIMEFRAME_SPECS.get(ts_mapped, {})
    target_points = int(spec.get("target_points", 180) or 180)
    requested = int(limit or 0)
    if requested > 0:
        return max(1, min(requested, target_points))
    return target_points


def _chart_frame_to_rows(ts_df: pd.DataFrame, ts_mapped: str, limit: int) -> List[Dict[str, int]]:
    if ts_df is None or ts_df.empty:
        return []

    rows: List[Dict[str, int]] = []
    capped = _item_chart_limit(ts_mapped, limit)
    frame = ts_df.tail(capped).reset_index()
    if "timestamp" not in frame.columns:
        first_col = str(frame.columns[0])
        frame = frame.rename(columns={first_col: "timestamp"})

    for _, row in frame.iterrows():
        ts_val = row.get("timestamp", None)
        if hasattr(ts_val, "timestamp"):
            ts_i = int(ts_val.timestamp())
        else:
            try:
                ts_i = int(float(ts_val or 0))
            except (TypeError, ValueError):
                ts_i = 0

        def _si(v: Any) -> int:
            try:
                f = float(v)
                return 0 if (f != f or math.isinf(f)) else int(f)
            except (TypeError, ValueError):
                return 0

        avg_high = _si(row.get("avgHighPrice", row.get("avg_high", 0)))
        avg_low = _si(row.get("avgLowPrice", row.get("avg_low", 0)))
        high_vol = _si(row.get("highPriceVolume", row.get("high_vol", 0)))
        low_vol = _si(row.get("lowPriceVolume", row.get("low_vol", 0)))

        if avg_high <= 0 < avg_low:
            avg_high = avg_low
        elif avg_low <= 0 < avg_high:
            avg_low = avg_high

        if avg_high <= 0 and avg_low <= 0:
            continue

        rows.append({
            "timestamp": ts_i,
            "avg_high": avg_high,
            "avg_low": avg_low,
            "high_vol": high_vol,
            "low_vol": low_vol,
        })
    return [row for row in rows if int(row.get("timestamp", 0) or 0) > 0]


def _normalize_item_chart_frame(ts_df: pd.DataFrame) -> pd.DataFrame:
    if ts_df is None or ts_df.empty:
        return pd.DataFrame()

    frame = ts_df.copy()
    if "timestamp" not in frame.columns:
        frame = frame.reset_index()
    if "timestamp" not in frame.columns and len(frame.columns):
        frame = frame.rename(columns={str(frame.columns[0]): "timestamp"})

    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True, errors="coerce")
    frame = frame.dropna(subset=["timestamp"]).sort_values("timestamp")
    if frame.empty:
        return pd.DataFrame()

    frame["timestamp"] = frame["timestamp"].dt.tz_convert(None)
    frame = frame.set_index("timestamp")
    return frame


def _apply_item_chart_spec(ts_df: pd.DataFrame, ts_mapped: str, limit: int) -> pd.DataFrame:
    spec = _ITEM_CHART_TIMEFRAME_SPECS.get(ts_mapped)
    if spec is None or ts_df is None or ts_df.empty:
        return pd.DataFrame()

    frame = _normalize_item_chart_frame(ts_df)
    if frame.empty:
        return frame

    end_ts = frame.index.max()
    lookback = spec.get("lookback")
    lookback_offset = spec.get("lookback_offset")
    if lookback is not None:
        start_ts = end_ts - lookback
        frame = frame.loc[frame.index >= start_ts]
    elif lookback_offset is not None:
        start_ts = end_ts - lookback_offset
        frame = frame.loc[frame.index >= start_ts]

    resample_rule = str(spec.get("resample_rule", "") or "").strip()
    if resample_rule:
        frame = frame.resample(resample_rule).agg({
            "avgHighPrice": "mean",
            "avgLowPrice": "mean",
            "highPriceVolume": "sum",
            "lowPriceVolume": "sum",
        }).dropna(how="all")

    return frame.tail(_item_chart_limit(ts_mapped, limit))


def _snapshot_chart_frame(item_id: int) -> pd.DataFrame:
    rows = _db_fetchall(
        "SELECT timestamp, buy_price, sell_price, buy_volume, sell_volume "
        "FROM price_snapshots WHERE item_id = ? ORDER BY timestamp DESC LIMIT ?",
        (item_id, 5000),
    )
    if not rows:
        return pd.DataFrame()

    snapshot_rows: List[Dict[str, Any]] = []
    for ts, buy_price, sell_price, buy_vol, sell_vol in reversed(rows):
        ts_raw = ts
        ts_stamp = pd.to_datetime(ts_raw, utc=True, errors="coerce")
        if pd.isna(ts_stamp):
            try:
                ts_stamp = pd.to_datetime(int(float(ts_raw or 0)), unit="s", utc=True, errors="coerce")
            except (TypeError, ValueError):
                ts_stamp = pd.NaT
        if pd.isna(ts_stamp):
            continue
        snapshot_rows.append({
            "timestamp": ts_stamp,
            "avgHighPrice": int(sell_price or 0),
            "avgLowPrice": int(buy_price or 0),
            "highPriceVolume": int(sell_vol or 0),
            "lowPriceVolume": int(buy_vol or 0),
        })

    return pd.DataFrame(snapshot_rows)


def _item_chart_spec_payload(ts_mapped: str, limit: int, returned_points: int = 0, requested_timestep: str = "") -> Dict[str, Any]:
    spec = _ITEM_CHART_TIMEFRAME_SPECS.get(ts_mapped, {})
    canonical = str(ts_mapped or "1h")
    requested = str(requested_timestep or canonical)
    return {
        "label": canonical,
        "requested": requested,
        "canonical": canonical,
        "source_timestep": str(spec.get("source_timestep", canonical) or canonical),
        "window_label": str(spec.get("window_label", canonical) or canonical),
        "target_points": _item_chart_limit(canonical, limit),
        "resolved_points": int(returned_points or 0),
        "returned_points": int(returned_points or 0),
    }


def _timeframe_step_seconds(value: str) -> int:
    normalized = str(value or "").strip().lower()
    mapping = {
        "1m": 60,
        "1min": 60,
        "5m": 300,
        "15m": 900,
        "30m": 1800,
        "1h": 3600,
        "24h": 86_400,
        "1d": 86_400,
        "w": 604_800,
        "1w": 604_800,
    }
    return int(mapping.get(normalized, 0) or 0)


def _chart_expected_step_seconds(ts_mapped: str) -> int:
    spec = _ITEM_CHART_TIMEFRAME_SPECS.get(str(ts_mapped or ""), {})
    resample_rule = str(spec.get("resample_rule", "") or "").strip().lower()
    if resample_rule in {"w", "1w"}:
        return 604_800
    source_timestep = str(spec.get("source_timestep", ts_mapped) or ts_mapped)
    return _timeframe_step_seconds(source_timestep) or _timeframe_step_seconds(ts_mapped)


def _validate_item_chart_series(
    item_series: List[Dict[str, Any]],
    ts_mapped: str,
    target_points: int = 0,
    min_points: int = 20,
) -> Dict[str, Any]:
    total_points = len(item_series or [])
    timestamps: List[int] = []
    valid_price_points = 0
    invalid_price_points = 0
    inverted_price_points = 0
    negative_volume_points = 0

    for row in item_series or []:
        ts_val = int(row.get("timestamp", 0) or 0)
        if ts_val > 0:
            timestamps.append(ts_val)

        low = int(row.get("avg_low", 0) or 0)
        high = int(row.get("avg_high", 0) or 0)
        high_vol = int(row.get("high_vol", 0) or 0)
        low_vol = int(row.get("low_vol", 0) or 0)

        if high_vol < 0 or low_vol < 0:
            negative_volume_points += 1
        if low > 0 and high > 0:
            valid_price_points += 1
            if low > high:
                inverted_price_points += 1
        else:
            invalid_price_points += 1

    descending_points = 0
    duplicate_timestamps = 0
    positive_deltas: List[int] = []
    for prev_ts, next_ts in zip(timestamps, timestamps[1:]):
        delta = next_ts - prev_ts
        if delta < 0:
            descending_points += 1
        elif delta == 0:
            duplicate_timestamps += 1
        else:
            positive_deltas.append(delta)

    expected_step = _chart_expected_step_seconds(ts_mapped)
    misaligned_gap_count = 0
    large_gap_count = 0
    if expected_step > 0:
        misaligned_gap_count = sum(1 for delta in positive_deltas if delta % expected_step != 0)
        large_gap_count = sum(1 for delta in positive_deltas if delta > (expected_step * 3))

    coverage_ratio = 0.0
    if target_points > 0:
        coverage_ratio = min(1.0, float(total_points) / float(target_points))
    valid_price_ratio = (float(valid_price_points) / float(total_points)) if total_points else 0.0

    issues: List[Dict[str, str]] = []

    def _issue(severity: str, code: str, detail: str) -> None:
        issues.append({
            "severity": severity,
            "code": code,
            "detail": detail,
        })

    if total_points <= 0:
        _issue("error", "no-data", "No chart points returned.")
    if duplicate_timestamps > 0:
        _issue("error", "duplicate-timestamps", f"Found {duplicate_timestamps} duplicate timestamp gaps.")
    if descending_points > 0:
        _issue("error", "out-of-order", f"Found {descending_points} descending timestamp gaps.")
    if inverted_price_points > 0:
        _issue("error", "inverted-price-band", f"Found {inverted_price_points} points where avg_low > avg_high.")
    if misaligned_gap_count > 0:
        _issue("error", "misaligned-cadence", f"Found {misaligned_gap_count} timestamp gaps off the expected cadence.")
    if negative_volume_points > 0:
        _issue("error", "negative-volume", f"Found {negative_volume_points} points with negative volume.")
    if total_points > 0 and valid_price_ratio < 0.5:
        _issue("error", "low-renderable-ratio", f"Only {valid_price_points}/{total_points} points have both buy/sell prices.")

    if total_points > 0 and total_points < min_points:
        _issue("warning", "low-point-count", f"Only {total_points} points returned (threshold {min_points}).")
    if total_points > 0 and invalid_price_points > 0 and valid_price_ratio < 0.9:
        _issue("warning", "partial-invalid-prices", f"{invalid_price_points}/{total_points} points have missing buy/sell prices.")
    if coverage_ratio > 0 and coverage_ratio < 0.5:
        _issue("warning", "low-coverage", f"Coverage is {coverage_ratio:.0%} of the target window.")
    if large_gap_count > 0:
        _issue("warning", "large-gaps", f"Found {large_gap_count} large gaps greater than 3x the expected cadence.")

    severity_rank = {"ok": 0, "warning": 1, "error": 2}
    status = "ok"
    for issue in issues:
        if severity_rank.get(issue["severity"], 0) > severity_rank[status]:
            status = issue["severity"]

    return {
        "status": status,
        "metrics": {
            "total_points": int(total_points),
            "valid_price_points": int(valid_price_points),
            "invalid_price_points": int(invalid_price_points),
            "inverted_price_points": int(inverted_price_points),
            "negative_volume_points": int(negative_volume_points),
            "duplicate_timestamps": int(duplicate_timestamps),
            "descending_points": int(descending_points),
            "misaligned_gap_count": int(misaligned_gap_count),
            "large_gap_count": int(large_gap_count),
            "expected_step_seconds": int(expected_step),
            "coverage_ratio": round(coverage_ratio, 4),
            "valid_price_ratio": round(valid_price_ratio, 4),
        },
        "issues": issues,
    }


def _ge_tracker_slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(name or "").lower()).strip("-")
    return slug or "item"


def _build_item_index_payload(limit: int = 500) -> Dict[str, Any]:
    capped = max(1, min(limit, 2500))
    snapshot_rows = _db_fetchall(
        "SELECT item_id, item_name, COUNT(*) AS samples, MAX(timestamp) AS last_ts "
        "FROM price_snapshots "
        "GROUP BY item_id, item_name"
    )
    snapshot_map: Dict[int, Dict[str, Any]] = {}
    for item_id, item_name, samples, last_ts in snapshot_rows:
        iid = int(item_id or 0)
        if iid <= 0:
            continue
        snapshot_map[iid] = {
            "item_id": iid,
            "name": str(item_name or "").strip(),
            "samples": int(samples or 0),
            "last_seen": str(last_ts or ""),
        }

    rows: List[Dict[str, Any]] = []
    mapping_total = 0
    client = getattr(app.state, "wiki_client", None)
    try:
        if client:
            mapping_df = client.get_mapping()
            latest_df = client.get_latest()
            mapping_total = int(len(mapping_df.index))
            for item_id, item in mapping_df.iterrows():
                iid = int(item_id)
                name = str(item.get("name", "") or "").strip()
                if not name:
                    continue
                latest_row = latest_df.loc[iid] if iid in latest_df.index else None
                def _si2(v):
                    import math as _m
                    try:
                        f = float(v)
                        return 0 if (f != f or _m.isinf(f)) else int(f)
                    except (TypeError, ValueError):
                        return 0
                _low  = latest_row.get("low",  0) if latest_row is not None else 0
                _high = latest_row.get("high", 0) if latest_row is not None else 0
                buy  = _si2(_low)
                sell = _si2(_high)
                snap = snapshot_map.get(iid, {})
                rows.append({
                    "item_id": iid,
                    "name": name,
                    "buy": buy,
                    "sell": sell,
                    "samples": int(snap.get("samples", 0) or 0),
                    "last_seen": str(snap.get("last_seen", "") or "—"),
                })
            rows.sort(key=lambda r: (int(r.get("sell", 0) or 0) - int(r.get("buy", 0) or 0), int(r.get("samples", 0) or 0)), reverse=True)
            rows = rows[:capped]
    except Exception as exc:
        logger.warning("Failed mapping/latest item index build, falling back to snapshots only: %s", exc)

    if not rows:
        fallback = list(snapshot_map.values())
        fallback.sort(key=lambda r: int(r.get("samples", 0) or 0), reverse=True)
        rows = [{
            "item_id": int(r.get("item_id", 0) or 0),
            "name": str(r.get("name", "") or ""),
            "buy": 0,
            "sell": 0,
            "samples": int(r.get("samples", 0) or 0),
            "last_seen": str(r.get("last_seen", "") or "—"),
        } for r in fallback[:capped]]

    summary = {
        "mapping_total": mapping_total,
        "snapshots_total": len(snapshot_map),
        "rendered_total": len(rows),
    }
    return {"rows": rows, "summary": summary}


@app.get("/item", response_class=HTMLResponse)
async def serve_item_index():
    payload = _build_item_index_payload(limit=500)
    return HTMLResponse(content=_render_item_index_html(payload.get("rows", []), payload.get("summary", {})), status_code=200)


@app.get("/item/", response_class=HTMLResponse)
async def serve_item_index_slash():
    payload = _build_item_index_payload(limit=500)
    return HTMLResponse(content=_render_item_index_html(payload.get("rows", []), payload.get("summary", {})), status_code=200)

@app.get("/item/{item_name}", response_class=HTMLResponse)
async def serve_item_page(item_name: str):
    """Serve interactive frontend item page with timeframe controls and links.
    Falls back to Wiki API /latest data when local price_snapshots are empty."""
    try:
        db_path = Path("data/ryurex_flipper.db")
        clean_item_name = str(item_name or "").strip()

        # ── 1. Try local price_snapshots ──
        df = pd.DataFrame()
        if db_path.exists():
            with sqlite3.connect(db_path) as conn:
                query = "SELECT * FROM price_snapshots WHERE item_name = ? COLLATE NOCASE ORDER BY timestamp ASC"
                df = pd.read_sql_query(query, conn, params=(clean_item_name,))
                if df.empty and clean_item_name.isdigit():
                    query_by_id = "SELECT * FROM price_snapshots WHERE item_id = ? ORDER BY timestamp ASC"
                    df = pd.read_sql_query(query_by_id, conn, params=(int(clean_item_name),))

        if not df.empty:
            df = df.sort_values("timestamp").copy()
            resolved_item_id = int(df["item_id"].iloc[-1]) if "item_id" in df.columns else 0
            resolved_item_name = str(df["item_name"].iloc[-1] if "item_name" in df.columns else clean_item_name).strip() or clean_item_name
            last_buy = int(df["buy_price"].iloc[-1]) if "buy_price" in df.columns else 0
            last_sell = int(df["sell_price"].iloc[-1]) if "sell_price" in df.columns else 0
            last_margin = max(0, last_sell - last_buy)
            last_volume = int(df["total_volume"].iloc[-1]) if "total_volume" in df.columns else 0
            sample_count = int(len(df))
        else:
            # ── 2. Fallback: resolve item via Wiki mapping + /latest ──
            resolved_item_id = 0
            resolved_item_name = clean_item_name
            last_buy = 0
            last_sell = 0
            last_margin = 0
            last_volume = 0
            sample_count = 0
            try:
                client = getattr(app.state, "wiki_client", None)
                if client:
                    mapping_df = client.get_mapping()
                    if mapping_df is not None and not mapping_df.empty:
                        # Find item by name (case-insensitive)
                        match = mapping_df[mapping_df["name"].str.lower() == clean_item_name.lower()]
                        if match.empty and clean_item_name.isdigit():
                            iid = int(clean_item_name)
                            if iid in mapping_df.index:
                                match = mapping_df.loc[[iid]]
                        if not match.empty:
                            resolved_item_id = int(match.index[0])
                            resolved_item_name = str(match.iloc[0].get("name", clean_item_name))
                    # Fetch latest price for this item
                    if resolved_item_id > 0:
                        latest = client.get_latest()
                        if latest is not None and resolved_item_id in latest.index:
                            row = latest.loc[resolved_item_id]
                            last_buy = int(row.get("low", 0) or 0)
                            last_sell = int(row.get("high", 0) or 0)
                            last_margin = max(0, last_sell - last_buy)
                            hv = int(row.get("highPriceVolume", 0) or 0)
                            lv = int(row.get("lowPriceVolume", 0) or 0)
                            last_volume = hv + lv
            except Exception as wiki_exc:
                logger.warning("item page wiki fallback failed for %s: %s", clean_item_name, wiki_exc)
            if resolved_item_id == 0:
                return HTMLResponse(
                    content=f"<h1>Item not found: {html.escape(clean_item_name)}</h1><p>No local snapshots and could not resolve via Wiki API.</p>",
                    status_code=404,
                )

        page_html = _render_item_page_html(
            item_id=resolved_item_id,
            item_name=resolved_item_name,
            sample_count=sample_count,
            last_buy=last_buy,
            last_sell=last_sell,
            last_margin=last_margin,
            last_volume=last_volume,
        )
        return HTMLResponse(content=page_html)
    except Exception as e:
        return HTMLResponse(content=f"<h1>Error rendering chart</h1><pre>{str(e)}</pre>", status_code=500)

@app.get("/live-prices", response_class=HTMLResponse)
async def serve_live_prices():
    try:
        # Runtime file lives in frontend; keep legacy srv path as fallback.
        candidates = [
            Path(APP_DIR) / "frontend" / "osrs_prices.html",
            Path(SRV_DIR) / "osrs_prices.html",
        ]
        path = next((p for p in candidates if p.exists()), None)
        if path is None:
            raise FileNotFoundError("osrs_prices.html not found in expected runtime paths")
        with open(path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read(), status_code=200)
    except Exception as e:
        return HTMLResponse(content=f"Error serving live prices: {str(e)}", status_code=500)


@app.head("/live-prices")
async def serve_live_prices_head():
    return Response(status_code=200)


@app.get("/favicon.ico")
async def favicon():
    """Serve mascot favicon when available and fall back to 204 if missing."""
    icon_path = os.path.join(APP_DIR, "assets", "ryurex_mascot.ico")
    if os.path.exists(icon_path):
        return FileResponse(icon_path, media_type="image/x-icon")
    return Response(status_code=204)


@app.get("/BingSiteAuth.xml")
async def bing_site_auth_xml():
    """Serve Bing webmaster XML verification file from project root."""
    if not os.path.exists(BING_SITE_AUTH_PATH):
        return Response(content="Bing verification file not found", media_type="text/plain; charset=utf-8", status_code=404)
    return FileResponse(BING_SITE_AUTH_PATH, media_type="application/xml")


@app.head("/BingSiteAuth.xml")
async def bing_site_auth_xml_head():
    if not os.path.exists(BING_SITE_AUTH_PATH):
        return Response(status_code=404)
    return Response(status_code=200, media_type="application/xml")


@app.get("/robots.txt", response_class=Response)
async def robots_txt(request: Request):
    """Serve robots policy: allow major search engines, block most AI crawlers."""
    scheme, host = _public_origin(request)
    sitemap_url = f"{scheme}://{host}/sitemap.xml"

    lines: List[str] = []

    for ua in _MAJOR_SEARCH_ENGINE_BOTS:
        lines.extend(
            [
                f"User-agent: {ua}",
                "Allow: /",
                "",
            ]
        )

    for ua in _AI_BOT_BLOCKLIST:
        lines.extend(
            [
                f"User-agent: {ua}",
                "Disallow: /",
                "",
            ]
        )

    lines.extend(
        [
            "User-agent: *",
            "Allow: /",
            "",
            f"Sitemap: {sitemap_url}",
            "",
        ]
    )

    body = "\n".join(lines)
    return Response(content=body, media_type="text/plain; charset=utf-8", status_code=200)


@app.head("/robots.txt")
async def robots_txt_head():
    return Response(status_code=200, media_type="text/plain; charset=utf-8")


@app.get("/sitemap.xml", response_class=Response)
async def sitemap_xml(request: Request):
    """Serve sitemap with canonical public routes only."""
    scheme, host = _public_origin(request)
    base = f"{scheme}://{host}"

    canonical_paths = [
        "/dashboard",
        "/live-prices",
        "/item",
        "/items",
        "/intelligence",
        "/tracking",
        "/about",
        "/terms",
        "/privacy",
        "/contact",
    ]
    now_date = time.strftime("%Y-%m-%d", time.gmtime())
    entries = []
    for path in canonical_paths:
        escaped_url = html.escape(f"{base}{path}", quote=True)
        entries.append(
            f"  <url>\n"
            f"    <loc>{escaped_url}</loc>\n"
            f"    <lastmod>{now_date}</lastmod>\n"
            f"  </url>"
        )

    entries_xml = "\n".join(entries)
    xml = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
        "<urlset xmlns=\"https://www.sitemaps.org/schemas/sitemap/0.9\">\n"
        f"{entries_xml}\n"
        "</urlset>\n"
    )
    return Response(content=xml, media_type="application/xml; charset=utf-8", status_code=200)


@app.head("/sitemap.xml")
async def sitemap_xml_head():
    return Response(status_code=200, media_type="application/xml; charset=utf-8")


def _dashboard_redirect_target(request: Request) -> str:
    host = str(getattr(request.url, "hostname", "") or "").strip().lower()
    if host in {"127.0.0.1", "localhost", "0.0.0.0"}:
        return "http://127.0.0.1:3670/dashboard"

    configured = str(os.getenv("RYUREX_PUBLIC_SITE_URL", "")).strip().rstrip("/")
    if configured:
        if configured.endswith("/dashboard"):
            return configured
        return f"{configured}/dashboard"

    return "https://ryurexflipper.bond/dashboard"


@app.get("/", response_class=HTMLResponse)
async def serve_osrs_dashboard(request: Request):
    """Legacy local dashboard endpoint: redirect to the new main website."""
    return RedirectResponse(url=_dashboard_redirect_target(request), status_code=307)


@app.head("/")
async def serve_osrs_dashboard_head(request: Request):
    """HEAD parity for legacy endpoint deprecation redirect."""
    return Response(status_code=307, headers={"Location": _dashboard_redirect_target(request)})


@app.get("/dashboard", response_class=HTMLResponse)
async def serve_dashboard_alias(request: Request):
    return RedirectResponse(url=_dashboard_redirect_target(request), status_code=307)


@app.head("/dashboard")
async def serve_dashboard_alias_head(request: Request):
    return Response(status_code=307, headers={"Location": _dashboard_redirect_target(request)})

@app.get("/health")
async def health_check():
    return {"status": "online", "mode": "headless", "engine": "RYUREX 2.0 HFT"}


def _price_refresh_status() -> Dict[str, Any]:
    """When the 1-minute collector last refreshed every item's price. Public, aggregate-only data."""
    from app.backend import price_1m_store
    return price_1m_store.read_status_from_path(DB_PATH)


@app.get("/api/v1/prices/refresh-status")
async def prices_refresh_status(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return await asyncio.to_thread(_price_refresh_status)

# These feeds are large (mapping 142 KB, latest 74 KB) and were downloaded again on every page load. Let the browser
# reuse a good answer briefly. Only successful answers are cacheable: a fallback after an upstream failure must not
# be remembered.
_OSRS_FEED_CACHE_CONTROL = {
    "mapping": "public, max-age=600, stale-while-revalidate=3600",
    "latest": "public, max-age=15, stale-while-revalidate=60",
    "24h": "public, max-age=60, stale-while-revalidate=300",
}


# Every page asks for these feeds. Building one means reading a file, converting it and compressing 400 to 900 KB, so the
# finished bytes are shared by all visitors for a few seconds. One request builds, the others wait for that result.
_OSRS_FEED_REUSE_SECONDS = {"mapping": 60.0, "latest": 5.0, "24h": 15.0}
_osrs_feed_bodies: Dict[Tuple[str, str], Tuple[float, bytes, bytes]] = {}
_osrs_feed_locks: Dict[Tuple[str, str], threading.Lock] = {(f, w): threading.Lock() for f in _OSRS_FEED_REUSE_SECONDS for w in ("main", "hc")}


def _osrs_feed_body(feed: str, world: str, build: Callable[[str], Any]) -> Tuple[bytes, bytes]:
    """(plain JSON, gzipped JSON) of a feed. Raises when it cannot be built; a failure is never kept."""
    key = (feed, world)
    with _osrs_feed_locks[key]:
        hit = _osrs_feed_bodies.get(key)
        if hit is None or time.monotonic() - hit[0] >= _OSRS_FEED_REUSE_SECONDS[feed]:
            plain = JSONResponse(jsonable_encoder(build(world))).body
            hit = (time.monotonic(), plain, gzip.compress(plain, compresslevel=6))
            _osrs_feed_bodies[key] = hit
        return hit[1], hit[2]


async def _osrs_feed_response(feed: str, request: Request, world: str, build: Callable[[str], Any]) -> Response:
    hit = _osrs_feed_bodies.get((feed, world))
    if hit is not None and time.monotonic() - hit[0] < _OSRS_FEED_REUSE_SECONDS[feed]:
        plain, packed = hit[1], hit[2]  # no worker thread needed
    else:
        plain, packed = await asyncio.to_thread(_osrs_feed_body, feed, world, build)
    headers = {"Cache-Control": _OSRS_FEED_CACHE_CONTROL[feed], "Vary": "Accept-Encoding"}
    if "gzip" in request.headers.get("accept-encoding", "").lower():
        return Response(packed, media_type="application/json", headers={**headers, "Content-Encoding": "gzip"})
    return Response(plain, media_type="application/json", headers=headers)


@app.get("/api/v1/proxy/osrs/mapping")
async def proxy_osrs_mapping(request: Request, world: str = "main"):
    world = _world_param(world)
    try:
        return await _osrs_feed_response("mapping", request, world, _cached_mapping_payload)
    except Exception as exc:
        logger.warning("proxy_osrs_mapping failed: %s", exc)
        return []

@app.get("/api/v1/proxy/osrs/latest")
async def proxy_osrs_latest(request: Request, world: str = "main"):
    world = _world_param(world)
    try:
        return await _osrs_feed_response("latest", request, world, _cached_latest_payload)
    except Exception as exc:
        logger.warning("proxy_osrs_latest failed: %s", exc)
        return {"error": "upstream request failed", "data": {}}

@app.get("/api/v1/proxy/osrs/24h")
async def proxy_osrs_24h(request: Request, world: str = "main"):
    world = _world_param(world)
    try:
        return await _osrs_feed_response("24h", request, world, _cached_24h_payload)
    except Exception as exc:
        logger.warning("proxy_osrs_24h failed: %s", exc)
        return {"error": "upstream request failed", "data": {}}

@app.get("/api/v1/local/dashboard-data")
async def local_dashboard_data(
    request: Request,
    limit: int = 30,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    payload = _local_dashboard_snapshot(limit=limit)
    client_ip = _request_client_ip(request)
    if client_ip in _LOCALHOST_HOSTS:
        return {"status": "ok", "authenticated": False, **payload}

    supplied = _resolve_supplied_key(x_api_key=x_api_key, authorization=authorization)
    if not supplied:
        return {"status": "ok", "authenticated": False, **_guest_dashboard_snapshot(payload)}

    try:
        api_ctx = _authorize_api_key(
            supplied,
            client_ip,
            "/api/v1/local/dashboard-data",
            "GET",
            allow_localhost_without_key=True,
            require_configured_keys=False,
        )
    except HTTPException:
        return {"status": "ok", "authenticated": False, **_guest_dashboard_snapshot(payload)}

    if api_ctx.get("mode") in {"disabled", "localhost"}:
        return {"status": "ok", "authenticated": False, **_guest_dashboard_snapshot(payload)}

    return {
        "status": "ok",
        "authenticated": True,
        "user": _display_identity(api_ctx.get("label", "")),
        "user_scope": _display_identity(api_ctx.get("user_scope", "")),
        **payload,
    }


@app.get("/api/v1/local/dumps")
async def local_dump_candidates(
    request: Request,
    alpha: float = 1.03,
    min_roi: float = 1.0,
    min_daily_vol: int = 20000,
    max_age_hours: float = 24.0,
    limit: int = 50,
    world: str = "main",
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    world = _world_param(world)
    client_ip = _request_client_ip(request)
    api_ctx: Optional[Dict[str, Any]] = None
    if client_ip not in _LOCALHOST_HOSTS:
        api_ctx = _authorize_api_key(
            _resolve_supplied_key(x_api_key=x_api_key, authorization=authorization),
            client_ip,
            "/api/v1/local/dumps",
            "GET",
            allow_localhost_without_key=True,
            require_configured_keys=False,
        )
        if api_ctx.get("mode") in {"disabled", "localhost"}:
            api_ctx = None

    try:
        payload = await asyncio.to_thread(
            _dump_scan_payload,
            alpha=max(1.0, _safe_float(alpha, 1.03)),
            min_roi=max(0.0, _safe_float(min_roi, 1.0)),
            min_daily_vol=max(1000, _safe_int(min_daily_vol, 20000)),
            max_age_hours=max(1.0, _safe_float(max_age_hours, 24.0)),
            limit=max(1, min(_safe_int(limit, 50), 200)),
            world=world,
        )
    except Exception as exc:
        logger.exception("local dump scan failed: %s", exc)
        raise HTTPException(status_code=502, detail=f"Dump scan failed: {exc}")

    if api_ctx is None:
        return {"status": "ok", "authenticated": False, **payload}
    return {
        "status": "ok",
        "authenticated": True,
        "user": _display_identity(api_ctx.get("label", "")),
        "user_scope": _display_identity(api_ctx.get("user_scope", "")),
        **payload,
    }


def _dip_scan_payload(
    alpha: float,
    min_roi: float,
    min_daily_vol: int,
    limit: int,
    world: str = "main",
) -> Dict[str, Any]:
    mapping_raw = _wiki_data("mapping", world)
    latest_raw = _wiki_data("latest", world)
    hourly_raw = _wiki_data("1h", world)
    day_raw = _wiki_data("24h", world)
    mapping = mapping_raw if isinstance(mapping_raw, list) else []
    latest = latest_raw if isinstance(latest_raw, dict) else {}
    hourly = hourly_raw if isinstance(hourly_raw, dict) else {}
    day = day_raw if isinstance(day_raw, dict) else {}

    cfg = _load_local_config()
    blocklist_rows = cfg.get("blocklist", []) if isinstance(cfg, dict) else []
    blocked_ids: set[int] = {
        _safe_int(r.get("id"), 0)
        for r in blocklist_rows
        if isinstance(r, dict) and _safe_int(r.get("id"), 0) > 0
    }

    rows: List[Dict[str, Any]] = []
    for item in mapping:
        iid = _safe_int(item.get("id"), 0)
        if iid <= 0 or iid in blocked_ids:
            continue
        ge_limit = _safe_int(item.get("limit"), 0)
        sid = str(iid)

        lat = latest.get(sid) or {}
        hrly = hourly.get(sid) or {}
        d_row = day.get(sid) or {}

        latest_low = _safe_int(lat.get("low"), 0)
        latest_high = _safe_int(lat.get("high"), 0)
        hourly_low = _safe_int(hrly.get("avgLowPrice"), 0)
        hourly_high = _safe_int(hrly.get("avgHighPrice"), 0)
        if latest_low <= 0 or hourly_low <= 0:
            continue

        dip_score = hourly_low / (latest_low * alpha)
        predicted_sell = max(hourly_high, hourly_low, latest_high)
        tax = _ge_tax(predicted_sell)
        profit_unit = predicted_sell - latest_low - tax
        if profit_unit <= 0:
            continue

        roi_pct = (profit_unit / latest_low * 100.0) if latest_low > 0 else 0.0
        if roi_pct < min_roi:
            continue

        min_vol_h = _safe_int(hrly.get("lowPriceVolume"), 0)
        day_low_vol = _safe_int(d_row.get("lowPriceVolume"), 0)
        day_high_vol = _safe_int(d_row.get("highPriceVolume"), 0)
        daily_volume = day_low_vol + day_high_vol
        if daily_volume <= 0:
            daily_volume = (
                _safe_int(hrly.get("lowPriceVolume"), 0)
                + _safe_int(hrly.get("highPriceVolume"), 0)
            ) * 24

        if min_daily_vol > 0 and daily_volume < min_daily_vol:
            continue

        slot_vol = min(ge_limit, min_vol_h) if ge_limit > 0 else min_vol_h
        pot_profit_k = (profit_unit * slot_vol) / 1000.0 if slot_vol > 0 else 0.0
        est_profit_gp = int(max(0.0, profit_unit * max(0, slot_vol)))
        good = hourly_low > (latest_low * alpha)

        high_time = _safe_int(lat.get("highTime"), 0)
        low_time = _safe_int(lat.get("lowTime"), 0)
        last_trade_ts = max(high_time, low_time)

        name = str(item.get("name", f"Item {iid}") or f"Item {iid}").strip()
        rows.append({
            "id": iid,
            "name": name,
            "latest_low": latest_low,
            "hourly_low": hourly_low,
            "pred_sell": predicted_sell,
            "profit_unit": profit_unit,
            "pot_profit_k": round(pot_profit_k, 1),
            "est_profit_gp": est_profit_gp,
            "buy_amount": max(0, slot_vol),
            "dip_score": round(dip_score, 4),
            "roi_pct": round(roi_pct, 2),
            "limit": ge_limit,
            "daily_volume": int(max(0, daily_volume)),
            "last_trade_ts": last_trade_ts,
            "good": good,
        })

    rows.sort(key=lambda x: (not x["good"], -x["pot_profit_k"]))
    return {"rows": rows[:limit], "count": len(rows), "scanned": len(mapping)}


@app.get("/api/v1/local/dip-scan")
async def local_dip_scan(
    alpha: float = 1.03,
    min_roi: float = 1.0,
    min_daily_vol: int = 20000,
    limit: int = 200,
    world: str = "main",
):
    world = _world_param(world)
    try:
        payload = await asyncio.to_thread(
            _dip_scan_payload,
            alpha=max(1.0, min(2.0, _safe_float(alpha, 1.03))),
            min_roi=max(0.0, _safe_float(min_roi, 1.0)),
            min_daily_vol=max(0, _safe_int(min_daily_vol, 20000)),
            limit=max(1, min(_safe_int(limit, 200), 1000)),
            world=world,
        )
        return {"status": "ok", **payload}
    except Exception as exc:
        logger.exception("dip-scan failed: %s", exc)
        raise HTTPException(status_code=502, detail=f"Dip scan failed: {exc}")


@app.get("/api/v1/local/flip-tracker")
async def local_flip_tracker_data(
    request: Request,
    status: str = "all",
    limit: int = 500,
    world: str = "main",
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    world = _world_param(world)
    status_filter = str(status or "all").strip().lower()
    if status_filter not in {"all", "open", "closed"}:
        status_filter = "all"
    client_ip = _request_client_ip(request)
    supplied = _resolve_supplied_key(x_api_key=x_api_key, authorization=authorization)
    if client_ip in _LOCALHOST_HOSTS:
        payload = _read_main_flip_tracker_data(status_filter, limit, world)
        return {"status": "ok", "authenticated": False, "can_manage": True, **payload}

    api_ctx = _authorize_api_key(
        supplied,
        client_ip,
        "/api/v1/local/flip-tracker",
        "GET",
        allow_localhost_without_key=True,
        require_configured_keys=False,
    )
    if api_ctx.get("mode") in {"disabled", "localhost"}:
        payload = {"rows": [], "summary": _flip_tracker_summary([]), "source": "user-sync-db"}
        return {"status": "ok", "authenticated": False, "can_manage": False, **payload}

    payload = _read_user_flip_tracker_data(str(api_ctx.get("user_scope", "unknown")), status_filter, limit, world)
    return {
        "status": "ok",
        "authenticated": True,
        "can_manage": True,
        "user": _display_identity(api_ctx.get("label", "")),
        "user_scope": _display_identity(api_ctx.get("user_scope", "")),
        **payload,
    }


class FlipTrackerManagePayload(BaseModel):
    action: str
    ids: List[int] = []
    status: str = ""


def _flip_tracker_manage_rows(
    conn: sqlite3.Connection,
    table_name: str,
    action: str,
    ids: List[int],
    status: str = "",
) -> int:
    cur = conn.cursor()
    safe_ids_set: set[int] = set()
    for value in ids:
        try:
            parsed = int(value)
        except Exception:
            continue
        if parsed > 0:
            safe_ids_set.add(parsed)
    safe_ids = sorted(safe_ids_set)
    placeholders = ",".join("?" for _ in safe_ids)
    safe_status = str(status or "").strip().lower()

    def _remember(where: str, params: Tuple[Any, ...] = ()) -> None:
        if table_name == "flips":  # the desktop app's own table: its syncs must not bring deleted flips back
            _flip_sync.remember_deleted(conn, where, params)

    if action == "toggle_status":
        if not safe_ids:
            return 0
        cur.execute(
            f"UPDATE {table_name} SET status = CASE WHEN COALESCE(status,'open') = 'open' THEN 'closed' ELSE 'open' END WHERE id IN ({placeholders})",
            tuple(safe_ids),
        )
        rows_changed = int(cur.rowcount or 0)
    elif action == "set_status":
        if safe_status not in {"open", "closed"}:
            raise HTTPException(status_code=400, detail="Invalid tracker status")
        if not safe_ids:
            return 0
        cur.execute(
            f"UPDATE {table_name} SET status = ? WHERE id IN ({placeholders})",
            (safe_status, *safe_ids),
        )
        rows_changed = int(cur.rowcount or 0)
    elif action == "delete":
        if not safe_ids:
            return 0
        _remember(f"id IN ({placeholders})", tuple(safe_ids))
        cur.execute(f"DELETE FROM {table_name} WHERE id IN ({placeholders})", tuple(safe_ids))
        rows_changed = int(cur.rowcount or 0)
    elif action == "delete_closed":
        _remember("COALESCE(status,'open') = 'closed'")
        cur.execute(
            f"DELETE FROM {table_name} WHERE COALESCE(timeframe,'') != 'recipe' AND COALESCE(status,'open') = 'closed'"
        )
        rows_changed = int(cur.rowcount or 0)
    elif action == "clear_all":
        _remember("1=1")
        cur.execute(f"DELETE FROM {table_name} WHERE COALESCE(timeframe,'') != 'recipe'")
        rows_changed = int(cur.rowcount or 0)
    else:
        raise HTTPException(status_code=400, detail="Unsupported tracker action")

    conn.commit()
    return rows_changed


@app.post("/api/v1/local/flip-tracker/manage")
async def local_flip_tracker_manage(
    request: Request,
    payload: FlipTrackerManagePayload,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    client_ip = _request_client_ip(request)
    action = str(payload.action or "").strip().lower()
    row_ids = list(payload.ids or [])
    target_status = str(payload.status or "").strip().lower()

    if client_ip in _LOCALHOST_HOSTS:
        _require_local_browser_origin(request)
        with sqlite3.connect(DB_PATH) as conn:
            rows_changed = _flip_tracker_manage_rows(conn, "flips", action, row_ids, target_status)
        result = _read_main_flip_tracker_data("all", 1000)
        return {
            "status": "ok",
            "authenticated": False,
            "can_manage": True,
            "rows_changed": rows_changed,
            **result,
        }

    supplied = _resolve_supplied_key(x_api_key=x_api_key, authorization=authorization)
    api_ctx = _authorize_api_key(
        supplied,
        client_ip,
        "/api/v1/local/flip-tracker/manage",
        "POST",
        allow_localhost_without_key=True,
        require_configured_keys=False,
    )
    if api_ctx.get("mode") in {"disabled", "localhost"}:
        raise HTTPException(status_code=403, detail="Tracker management requires API login")

    user_scope = str(api_ctx.get("user_scope", "unknown"))
    db_path = _user_db_path(user_scope)
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        _init_user_flip_tables(conn)
        rows_changed = _flip_tracker_manage_rows(conn, "tracked_flips", action, row_ids, target_status)
    result = _read_user_flip_tracker_data(user_scope, "all", 1000)
    return {
        "status": "ok",
        "authenticated": True,
        "can_manage": True,
        "rows_changed": rows_changed,
        "user": str(api_ctx.get("label", "")),
        "user_scope": user_scope,
        **result,
    }


def _head_auth_dirs() -> List[str]:
    """Where the local head keeps its auth files: next to gui/ when run loose, under apps/ryurex-v3/head in the
    container (gui/ is copied to /app there)."""
    dirs = []
    env_dir = os.getenv("RYUREX_HEAD_DIR", "").strip()
    if env_dir:
        dirs.append(os.path.join(env_dir, "auth"))
    dirs.append(os.path.join(PROJECT_ROOT, "..", "head", "auth"))
    dirs.append(os.path.join(PROJECT_ROOT, "apps", "ryurex-v3", "head", "auth"))
    return dirs


def _head_stored_api_key() -> str:
    """The key the user connected in the dashboard (kept by the local head), or "" when there is none."""
    for folder in _head_auth_dirs():
        try:
            with open(os.path.join(folder, "remote_api_key.txt"), "r", encoding="utf-8") as fh:
                key = fh.read().strip()
        except OSError:
            continue
        if key:
            return key
    return ""


def _head_base_url() -> str:
    """The base URL chosen in the website's VPS Settings (kept by the local head), or "" when unknown."""
    for folder in _head_auth_dirs():
        try:
            with open(os.path.join(folder, "remote.json"), "r", encoding="utf-8") as fh:
                remote = json.load(fh)
        except (OSError, ValueError):
            continue
        if not isinstance(remote, dict):
            continue
        choice = str(remote.get("base_url_choice") or "").strip().lower()
        if choice == "local":
            return "http://127.0.0.1:3420"
        if choice == "custom":
            return str(remote.get("base_url_custom") or "").strip().rstrip("/")
        return "https://ryurexflipper.bond"
    return ""


def _resolve_sync_credentials() -> Tuple[str, str]:
    """Key and base URL for pushing local data to the VPS.

    The desktop app's settings win. When they are empty (the engine runs in the container, where the desktop
    settings are not visible), the key and base URL the user connected in the website's VPS Settings are used.
    The old "Enable API Connection" switch is gone: a key plus a base URL means connected.
    """
    cfg = _load_local_config()
    sync_key = str(
        cfg.get("user_api_key", "")
        or os.getenv("USER_API_KEY", "")
        or os.getenv("RYUREX_API_KEY", "")
        or _head_stored_api_key()
        # All-in-one version: this is the key between the local services, which must never leave this PC.
        or ("" if os.getenv(DATA_ROOT_ENV) else os.getenv("RYUREX_API_KEYS", ""))
    ).strip()
    sync_base = str(
        cfg.get("remote_api_base_url", cfg.get("remote_site_url", ""))
        or os.getenv("REMOTE_SYNC_BASE_URL", "")
        or os.getenv("USER_REMOTE_BASE_URL", "")
        or os.getenv("RYUREX_REMOTE_BASE_URL", "")
        or _head_base_url()
    ).strip().rstrip("/")
    return sync_key, sync_base


def _heal_config_key(api_key: str) -> None:
    """Write a key that the VPS accepted back into the app settings (atomic; never raises)."""
    try:
        cfg = _load_local_config()
        if not cfg or cfg.get("user_api_key") == api_key:
            return
        cfg["user_api_key"] = api_key
        cfg["api_connection_enabled"] = True
        atomic_write_json(CONFIG_PATH, cfg, indent=2)
        logger.info("Restored the working VPS API key in the app settings")
    except Exception as exc:
        logger.warning("Could not restore the VPS API key in the app settings: %s", exc)


def _post_with_key_fallback(url: str, body: Dict[str, Any], primary_key: str, timeout: int = 45) -> "requests.Response":
    """POST to the VPS with the app's key; if the VPS rejects it, retry once with the key connected in the dashboard.

    The desktop app re-saves its settings from memory and can put a stale key back; the dashboard's key is the one
    the user last connected on purpose, so a rejection of the first must not stop the sync.
    """
    keys = [primary_key]
    alternate = _head_stored_api_key()
    if alternate and alternate != primary_key:
        keys.append(alternate)
    response = None
    for key in keys:
        response = requests.post(
            url,
            json=body,
            headers={"X-API-Key": key, "Authorization": f"Bearer {key}"},
            timeout=timeout,
        )
        if response.status_code not in (401, 403):
            if key != primary_key and response.status_code < 400:
                _heal_config_key(key)
            return response
    return response


def _require_sync_choice(sync_base: str, sync_key: str) -> None:
    """Stop a sync with the VPS while the desktop app still has to ask which data to keep (after a switch to VPS mode)."""
    cfg = _load_local_config()
    if not cfg.get("remote_base_mode"):
        return  # no desktop app settings here (the engine runs in a container)
    snapshot = _sync_mode.vps_list_sync.default_base_path(CONFIG_PATH)
    if _sync_mode.question_open(cfg, sync_base, sync_key, snapshot):
        raise HTTPException(status_code=409, detail="Nothing was sent. Press Sync in the desktop app and choose which data to keep first.")


@app.post("/api/v1/local/flip-tracker/sync")
async def local_flip_tracker_sync(request: Request):
    client_ip = _request_client_ip(request)
    if client_ip not in _LOCALHOST_HOSTS:
        _tracker_import_status_update(
            last_sync_ts=int(time.time()),
            last_sync_status="error",
            rows_changed=0,
            errors=["Local-only endpoint"],
            message="Import blocked: local-only endpoint",
        )
        raise HTTPException(status_code=403, detail="Local-only endpoint")
    _require_local_browser_origin(request)

    cfg = _load_local_config()
    sync_key, sync_base = _resolve_sync_credentials()
    sync_base = _validate_remote_sync_base(sync_base)
    if not sync_key or not sync_base:
        _tracker_import_status_update(
            last_sync_ts=int(time.time()),
            last_sync_status="error",
            rows_changed=0,
            errors=["API connection not configured in app settings"],
            message="Import failed: API connection not configured",
        )
        raise HTTPException(status_code=400, detail="API connection not configured in app settings")

    def _finish(ok: bool, changed: int, message: str) -> None:
        _tracker_import_status_update(
            last_sync_ts=int(time.time()),
            last_sync_status="ok" if ok else "error",
            rows_changed=changed,
            errors=[] if ok else [message],
            message=("Import complete: " if ok else "Import failed: ") + message,
        )

    if _sync_mode.remote_base.is_local_url(sync_base):
        _finish(True, 0, "Local mode, nothing to send")
        return {"status": "ok", "rows_upserted": 0, "rows_total": 0, "message": "Local mode: nothing is sent to the VPS"}
    _require_sync_choice(sync_base, sync_key)

    def _push(key: str) -> Dict[str, Any]:
        with contextlib.closing(sqlite3.connect(DB_PATH, timeout=30.0)) as conn:
            return _flip_sync.sync_flips(conn, base_url=sync_base, api_key=key, pull=False)

    try:
        result = await asyncio.to_thread(_push, sync_key)
        other_key = _head_stored_api_key()
        if result.get("http_status") in (401, 403) and other_key and other_key != sync_key:
            _require_sync_choice(sync_base, other_key)
            result = await asyncio.to_thread(_push, other_key)
    except HTTPException:
        raise
    except Exception as exc:
        result = {"status": "error", "detail": str(exc)}
    if result["status"] != "ok" or result.get("not_sent"):
        detail = "the VPS rejected this API key" if result.get("http_status") in (401, 403) else _flip_sync.summary(result)
        _finish(False, result.get("sent", 0), detail)
        raise HTTPException(status_code=502, detail=f"Remote sync failed: {detail}")
    _finish(True, result["sent"], f"{result['sent']} rows changed")
    return {"status": "ok", "rows_upserted": result["sent"], "rows_total": result["total"], "remote": sync_base}


@app.get("/api/v1/local/flip-tracker/sync-status")
async def local_flip_tracker_sync_status():
    payload = _tracker_import_status_get()
    return {
        "status": "ok",
        **payload,
    }


class WebConfigSyncPayload(BaseModel):
    favorites: Optional[List[str]] = None
    live_price: Optional[Dict[str, Any]] = None
    blocklist: Optional[List[Dict[str, Any]]] = None
    account_settings: Optional[Dict[str, Any]] = None
    theme_settings: Optional[Dict[str, Any]] = None


@app.get("/api/v1/local/runtime-auth-config")
async def local_runtime_auth_config(request: Request):
    """Local-only bootstrap payload for the web UI to reuse GUI remote auth settings."""
    client_ip = _request_client_ip(request)
    if client_ip not in _LOCALHOST_HOSTS:
        raise HTTPException(status_code=403, detail="Local-only endpoint")

    cfg = _load_local_config()
    sync_key, sync_base = _resolve_sync_credentials()
    sync_enabled = bool(sync_key and sync_base)

    safe_base = ""
    safe_enabled = bool(sync_enabled)
    if sync_base:
        try:
            safe_base = _validate_remote_sync_base(sync_base)
        except HTTPException as exc:
            safe_enabled = False
            logger.warning("runtime auth config rejected insecure sync base: %s", exc.detail)

    return {
        "status": "ok",
        "enabled": bool(safe_enabled),
        "remote_base_url": safe_base,
        "configured": bool(sync_key and safe_base and safe_enabled),
    }


class LocalKeyRegisterPayload(BaseModel):
    key_hash: str


@app.post("/api/v1/local/local-key/register")
async def local_key_register(request: Request, payload: LocalKeyRegisterPayload):
    """The desktop app registers its local API key here so the plugin and the local website can use it against this
    engine (also when the engine runs in Docker and cannot see the desktop app's files). Only the key's hash is
    sent. Callers on this PC only; forwarded headers are ignored on purpose."""
    direct_host = str(getattr(request.client, "host", "") or "").strip()
    if not _is_this_pc(direct_host) or request.headers.get("X-Forwarded-For"):
        raise HTTPException(status_code=403, detail="Local-only endpoint")
    stored_hash = str(payload.key_hash or "").strip()
    if not _key_hash.is_hashed(stored_hash):
        raise HTTPException(status_code=400, detail="key_hash must be a key hash, never the key itself")
    try:
        _register_local_key_hash(stored_hash)
    except Exception as exc:
        logger.warning("local key register failed: %s", exc)
        raise HTTPException(status_code=500, detail="Could not save the local key")
    return {"status": "ok", "label": LOCAL_KEY_LABEL}


@app.post("/api/v1/local/web-config/sync")
async def local_web_config_sync(request: Request, payload: WebConfigSyncPayload):
    client_ip = _request_client_ip(request)
    if client_ip not in _LOCALHOST_HOSTS:
        raise HTTPException(status_code=403, detail="Local-only endpoint")
    _require_local_browser_origin(request)

    cfg = _load_local_config()
    sync_key, sync_base = _resolve_sync_credentials()
    sync_base = _validate_remote_sync_base(sync_base)
    if not sync_key or not sync_base:
        raise HTTPException(status_code=400, detail="API connection not configured in app settings")
    _require_sync_choice(sync_base, sync_key)

    cfg_favorites = cfg.get("favorites", [])
    fallback_favorites: List[str] = []
    if isinstance(cfg_favorites, list):
        for item in cfg_favorites:
            if isinstance(item, dict):
                name = str(item.get("name", "") or "").strip()
            else:
                name = str(item or "").strip()
            if name:
                fallback_favorites.append(name)

    cfg_blocklist = cfg.get("blocklist", [])
    fallback_blocklist: List[Dict[str, Any]] = []
    if isinstance(cfg_blocklist, list):
        fallback_blocklist = _sanitize_blocklist_payload([row for row in cfg_blocklist if isinstance(row, dict)])

    sync_url = f"{sync_base}/api/v1/sync/web-config/push"
    headers = {"X-API-Key": sync_key, "Authorization": f"Bearer {sync_key}"}
    outbound = {
        "favorites": list(payload.favorites if payload.favorites is not None else fallback_favorites),
        "live_price": dict(payload.live_price if payload.live_price is not None else {}),
        "blocklist": list(payload.blocklist if payload.blocklist is not None else fallback_blocklist),
        "account_settings": dict(payload.account_settings if payload.account_settings is not None else {}),
        "theme_settings": dict(payload.theme_settings) if payload.theme_settings is not None else None,
    }
    try:
        response = requests.post(sync_url, json=outbound, headers=headers, timeout=30)
        response.raise_for_status()
        body = response.json() if response.content else {}
        return {
            "status": "ok",
            "remote": sync_base,
            **(body or {}),
        }
    except requests.HTTPError as exc:
        detail = exc.response.text[:400] if exc.response is not None else str(exc)
        raise HTTPException(status_code=502, detail=f"Remote config sync failed: {detail}")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Remote config sync failed: {exc}")


def _json_safe(value: Any) -> Any:
    """Plain-JSON copy of an analytics payload: NaN / inf become null, numpy scalars become Python numbers."""
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(v) for v in value]
    if isinstance(value, float):
        return value if value == value and value not in (float("inf"), float("-inf")) else None
    if value is None or isinstance(value, (str, int, bool)):
        return value
    item = getattr(value, "item", None)
    if callable(item):
        try:
            return _json_safe(item())
        except Exception:
            pass
    return str(value)


_gui_snapshot_job: Dict[str, Any] = {"running": False, "started_at": 0, "finished_at": 0, "results": {}, "pushed": 0}
_gui_snapshot_tasks: set = set()


async def _run_gui_snapshot_sync(sync_base: str, sync_key: str, client_ip: str) -> None:
    local_ctx: Dict[str, Any] = {"key_id": "gui-snapshot-sync", "client_ip": client_ip}
    producers = {
        "analytics": lambda: local_gui_analytics(capital=50_000_000, top_n=25, scan_all_items=False, api_ctx=local_ctx),
        "slot_advisor": lambda: local_gui_slot_advisor(character="", api_ctx=local_ctx),
    }
    results: Dict[str, str] = {}
    try:
        for kind, produce in producers.items():
            try:
                payload = _json_safe(await produce())
            except HTTPException as exc:
                # Nothing to share yet (no staged offers, wiki not ready): not a failure of the sync itself.
                results[kind] = f"skipped: {exc.detail}"
                continue
            except Exception as exc:
                results[kind] = f"error: {exc}"
                continue
            try:
                response = await asyncio.to_thread(
                    _post_with_key_fallback,
                    f"{sync_base}/api/v1/sync/gui-snapshot/push",
                    {"kind": kind, "payload": payload},
                    sync_key,
                    45,
                )
                if response.status_code == 404:
                    results[kind] = "error: the VPS has no snapshot route yet (the website needs the latest deploy)"
                elif response.status_code in (401, 403):
                    results[kind] = "error: the VPS rejected this API key"
                else:
                    response.raise_for_status()
                    results[kind] = "ok"
            except Exception as exc:
                results[kind] = f"error: {exc}"
    finally:
        _gui_snapshot_job.update(
            running=False,
            finished_at=int(time.time()),
            results=results,
            pushed=sum(1 for value in results.values() if value == "ok"),
        )


@app.post("/api/v1/local/gui-snapshot/sync")
async def local_gui_snapshot_sync(request: Request):
    """Start pushing this desktop client's analytics and slot-advisor results to the user's own space on the VPS.

    The analytics scan takes far longer than a proxied request may stay open, so this only validates and starts the
    job; poll ``GET /api/v1/local/gui-snapshot/sync-status`` for the outcome. Counterpart of the flip-tracker and
    web-config syncs: the website then shows the user's own tools output instead of the shared instance's.
    """
    client_ip = _request_client_ip(request)
    if client_ip not in _LOCALHOST_HOSTS:
        raise HTTPException(status_code=403, detail="Local-only endpoint")
    _require_local_browser_origin(request)

    cfg = _load_local_config()
    sync_key, sync_base = _resolve_sync_credentials()
    sync_base = _validate_remote_sync_base(sync_base)
    if not sync_key or not sync_base:
        raise HTTPException(status_code=400, detail="API connection not configured in app settings")
    _require_sync_choice(sync_base, sync_key)

    if _gui_snapshot_job["running"]:
        return {"status": "running", **_gui_snapshot_job}
    _gui_snapshot_job.update(running=True, started_at=int(time.time()), finished_at=0, results={}, pushed=0)
    task = asyncio.create_task(_run_gui_snapshot_sync(sync_base, sync_key, client_ip))
    _gui_snapshot_tasks.add(task)
    task.add_done_callback(_gui_snapshot_tasks.discard)
    return {"status": "started", **_gui_snapshot_job}


@app.get("/api/v1/local/gui-snapshot/sync-status")
async def local_gui_snapshot_sync_status(request: Request):
    if _request_client_ip(request) not in _LOCALHOST_HOSTS:
        raise HTTPException(status_code=403, detail="Local-only endpoint")
    return {"status": "running" if _gui_snapshot_job["running"] else "idle", **_gui_snapshot_job}


@app.get("/api/v1/local/live-price-presets")
async def local_live_price_presets():
    """
    Returns live-price filtering presets that can be pulled dynamically
    by the RuneLite plugin or frontend GUI environments to sync configurations.
    """
    return {
        "status": "success",
        "presets": {
            "hotVolume": {
                "label": "High Volume (Safe Flips)",
                "filters": {
                    "minVolume": 10000,
                    "maxInstabuy": 20000000,
                    "maxInstasell": 20000000,
                    "maxHighTime": 5,
                    "maxLowTime": 5
                }
            },
            "highMargin": {
                "label": "High Margin (Slow Flips)",
                "filters": {
                    "minVolume": 2000,
                    "minMargin": 2,
                    "maxInstabuy": 500000000,
                    "maxHighTime": 10,
                    "maxLowTime": 10
                }
            },
            "pennyFlips": {
                "label": "Penny Items (Bulk Sinks)",
                "filters": {
                    "maxInstabuy": 1000,
                    "minVolume": 50000,
                    "minMargin": 3,
                    "maxLowTime": 20,
                    "maxHighTime": 20
                }
            },
            "bigTickets": {
                "label": "Big Ticket Items",
                "filters": {
                    "minInstabuy": 5000000,
                    "minMargin": 1,
                    "minVolume": 100,
                    "maxHighTime": 60,
                    "maxLowTime": 60
                }
            }
        }
    }


def _one_minute_chart_rows(item_id: int, days: float = 30) -> List[Dict[str, int]]:
    """All 1-minute points for an item in the last `days` (0 = everything), merged with 5m wiki rows before them."""
    from app.backend import price_1m_store

    days = float(days or 0)
    start_ts = int(time.time() - days * 86_400) if days > 0 else 0
    with sqlite3.connect(Path(DB_PATH), timeout=5) as conn:
        minute_rows = price_1m_store.chart_rows(price_1m_store.read_points(conn, item_id, start_ts))
    coarse_rows: List[Dict[str, int]] = []
    client = getattr(app.state, "wiki_client", None)
    if client is not None:
        try:
            frame = _normalize_item_chart_frame(client.get_timeseries(item_id, timestep="5m"))
            if not frame.empty and start_ts:
                frame = frame.loc[frame.index >= pd.Timestamp(start_ts, unit="s")]
            coarse_rows = _chart_frame_to_rows(frame, "5m-max", 0)
        except Exception as exc:
            logger.warning("5m fallback for 1m chart failed for item %s: %s", item_id, exc)
    return price_1m_store.merge_with_fallback(minute_rows, coarse_rows)


# Chart windows built from our own 1-minute points (owner rule): the 4 month chart is exactly 120 days, the 1 year
# chart is all history (0), every other timeframe shows `days` (default 30). Each candle uses every minute inside it.
_OWN_WINDOW_DAYS = {"5mo": 120.0, "1y": 0.0}


def _own_window_start(ts_mapped: str, days: float, now: int) -> int:
    """Unix start of the window for a timeframe; 0 means all history."""
    span = _OWN_WINDOW_DAYS.get(ts_mapped, float(days) if days and days > 0 else 30.0)
    return int(now - span * 86_400) if span > 0 else 0


def _with_own_minute_candles(item_id: int, ts_mapped: str, item_series: List[Dict[str, int]], days: float = 30) -> List[Dict[str, int]]:
    """Replace wiki candles with candles built from our own 1-minute points where those exist (same window)."""
    from app.backend import price_1m_store

    spec = _ITEM_CHART_TIMEFRAME_SPECS.get(ts_mapped, {})
    bucket = _timeframe_step_seconds(str(spec.get("source_timestep", ts_mapped) or ts_mapped))
    if not bucket:
        return item_series
    now = int(time.time())
    start_ts = _own_window_start(ts_mapped, days, now)
    if start_ts and item_series:
        start_ts = min(start_ts, int(item_series[0]["timestamp"]))
    try:
        with sqlite3.connect(Path(DB_PATH), timeout=5) as conn:
            points = price_1m_store.read_points(conn, item_id, start_ts - start_ts % bucket)
    except sqlite3.Error as exc:
        logger.warning("own 1m candles unavailable for item %s: %s", item_id, exc)
        return item_series
    if not points:
        return item_series
    return price_1m_store.merge_buckets(price_1m_store.bucket_rows(points, bucket), item_series)


@app.get("/api/v1/local/charts")
async def local_charts(limit: int = 0, item_id: int = 0, item_name: str = "", timestep: str = "1h", world: str = "main", days: float = 30):
    world = _world_param(world)
    payload = _local_chart_snapshot(limit=limit)
    requested_timestep = str(timestep or "1h")
    payload["timestep"] = _safe_timestep(timestep)
    if world != "main":
        # HCW: no 1-minute history is kept for Hardcore, and its feed has coarser bars; use the closest the feed offers
        payload["world"] = world
        if payload["timestep"] == "1m":
            payload["timestep"] = "5m"
    item_series: List[Dict[str, int]] = []

    ts_mapped = payload["timestep"]
    payload["timeframe_spec"] = _item_chart_spec_payload(ts_mapped, limit, requested_timestep=requested_timestep)
    
    if item_id and item_id > 0:
        try:
            if ts_mapped == "1m":
                # Use the engine's canonical DB path — a parents[]-derived path
                # resolves wrongly inside the container (/data instead of /app/data).
                # Every stored 1-minute point (compressed archive plus hot table), no downsampling. `days`
                # sets the window (0 = all history); the 5m wiki series fills the time before the first
                # 1-minute point so the chart is one continuous series.
                item_series = _one_minute_chart_rows(item_id, days)
            else:
                client = getattr(app.state, "wiki_client", None) if world == "main" else _wiki_cache_client(world)
                if client:
                    spec = _ITEM_CHART_TIMEFRAME_SPECS.get(ts_mapped, _ITEM_CHART_TIMEFRAME_SPECS["1h"])
                    source_timestep = str(spec.get("source_timestep", ts_mapped) or ts_mapped)
                    query_ts = "1min" if source_timestep == "1m" else source_timestep

                    ts_df = client.get_timeseries(item_id, timestep=query_ts)
                    ts_df = _apply_item_chart_spec(ts_df, ts_mapped, limit)
                    item_series = _chart_frame_to_rows(ts_df, ts_mapped, limit)
                if world == "main":
                    # Own 1-minute data wins wherever it exists: candles rebuilt from it (OHLC + wiki volume)
                    item_series = _with_own_minute_candles(item_id, ts_mapped, item_series, days)
        except Exception as e:
            logger.error(f"Error fetching item charts: {e}")

        if not item_series and ts_mapped != "1m" and world == "main":  # snapshots are main-game only
            try:
                snapshot_df = _snapshot_chart_frame(item_id)
                snapshot_df = _apply_item_chart_spec(snapshot_df, ts_mapped, limit)
                item_series = _chart_frame_to_rows(snapshot_df, ts_mapped, limit)
            except Exception as exc:
                logger.warning("Local snapshot fallback failed for item %s: %s", item_id, exc)

        payload["item_series"] = item_series
        payload["timeframe_spec"] = _item_chart_spec_payload(ts_mapped, limit, len(item_series), requested_timestep=requested_timestep)
        payload["item_id"] = item_id
        if item_name:
            payload["item_name"] = item_name
        if item_series:
            valid_buys = [int(row.get("avg_low", 0) or 0) for row in item_series if int(row.get("avg_low", 0) or 0) > 0]
            valid_sells = [int(row.get("avg_high", 0) or 0) for row in item_series if int(row.get("avg_high", 0) or 0) > 0]
            valid_spreads = [
                max(0, int(row.get("avg_high", 0) or 0) - int(row.get("avg_low", 0) or 0))
                for row in item_series
                if int(row.get("avg_high", 0) or 0) > 0 and int(row.get("avg_low", 0) or 0) > 0
            ]
            valid_volumes = [
                int(row.get("high_vol", 0) or 0) + int(row.get("low_vol", 0) or 0)
                for row in item_series
                if (int(row.get("high_vol", 0) or 0) + int(row.get("low_vol", 0) or 0)) > 0
            ]
            payload["item_summary"] = {
                "buy": valid_buys[-1] if valid_buys else 0,
                "sell": valid_sells[-1] if valid_sells else 0,
                "spread": valid_spreads[-1] if valid_spreads else 0,
                "volume": valid_volumes[-1] if valid_volumes else 0,
            }
    return payload


@app.get("/api/v1/local/pairs")
async def api_local_pairs(item_id: int = 0, item_name: str = "", timestep: str = "1h", limit: int = 0, max_pairs: int = 4):
    client = getattr(app.state, "wiki_client", None)
    if client is None:
        return {
            "focus_item_id": int(item_id or 0),
            "focus_item_name": str(item_name or ""),
            "rows": [],
            "summary": {
                "candidate_count": 0,
                "tradeable_count": 0,
                "best_signal": "Pairs engine unavailable",
            },
            "error": "wiki client unavailable",
        }

    ts_mapped = _safe_timestep(timestep)
    pair_limit = _item_chart_limit(ts_mapped, limit)
    try:
        payload = compute_pairs_for_item(
            client=client,
            item_id=int(item_id or 0),
            item_name=str(item_name or ""),
            timestep=ts_mapped,
            limit=pair_limit,
            max_pairs=max_pairs,
        )
    except Exception as exc:
        logger.exception("pairs endpoint failed for item_id=%s item_name=%s timestep=%s", item_id, item_name, ts_mapped)
        return {
            "focus_item_id": int(item_id or 0),
            "focus_item_name": str(item_name or ""),
            "rows": [],
            "summary": {
                "candidate_count": 0,
                "tradeable_count": 0,
                "best_signal": "Pairs calculation failed",
            },
            "error": str(exc),
        }

    payload["timestep"] = ts_mapped
    payload["timeframe_spec"] = _item_chart_spec_payload(ts_mapped, pair_limit)
    return payload


@app.get("/api/v1/local/chart/pair")
async def api_local_chart_pair(
    focus_item_id: int,
    pair_item_id: int,
    focus_item_name: str = "",
    pair_item_name: str = "",
    timestep: str = "1h",
    limit: int = 0,
):
    ts_mapped = _safe_timestep(timestep)
    focus_payload = await local_charts(limit=limit, item_id=int(focus_item_id or 0), item_name=str(focus_item_name or ""), timestep=ts_mapped)
    pair_payload = await local_charts(limit=limit, item_id=int(pair_item_id or 0), item_name=str(pair_item_name or ""), timestep=ts_mapped)
    return {
        "success": True,
        "timestep": ts_mapped,
        "focus": {
            "item_id": int(focus_item_id or 0),
            "item_name": str(focus_item_name or ""),
            "item_series": focus_payload.get("item_series", []),
        },
        "pair": {
            "item_id": int(pair_item_id or 0),
            "item_name": str(pair_item_name or ""),
            "item_series": pair_payload.get("item_series", []),
        },
    }


def _snapshot_mapping_item_ids(limit: Optional[int] = None) -> List[int]:
    client = getattr(app.state, "wiki_client", None)
    if not client:
        return []

    try:
        mapping_df = client.get_mapping()
    except Exception as exc:
        logger.warning("snapshot_sync mapping lookup failed: %s", exc)
        return []

    if mapping_df is None or mapping_df.empty:
        return []

    targets: List[int] = []
    seen: set[int] = set()
    for idx in list(mapping_df.index):
        try:
            iid = int(idx)
        except Exception:
            continue
        if iid <= 0 or iid in seen:
            continue
        seen.add(iid)
        targets.append(iid)
        if limit is not None and len(targets) >= limit:
            break
    return targets


def _snapshot_sync_targets(mode: str, item_ids: List[int], max_items: int) -> List[int]:
    cap = max(1, min(int(max_items or 500), 50000))
    seen: set[int] = set()
    targets: List[int] = []

    if mode == "ids":
        for raw in list(item_ids or []):
            try:
                iid = int(raw)
            except Exception:
                continue
            if iid <= 0 or iid in seen:
                continue
            seen.add(iid)
            targets.append(iid)
            if len(targets) >= cap:
                break
        return targets

    rows = _db_fetchall(
        "SELECT item_id FROM price_snapshots WHERE item_id > 0 GROUP BY item_id ORDER BY MAX(id) DESC LIMIT ?",
        (cap,),
    )
    for row in rows:
        try:
            iid = int(row[0] or 0)
        except Exception:
            iid = 0
        if iid <= 0 or iid in seen:
            continue
        seen.add(iid)
        targets.append(iid)

    if mode == "tracked" and not targets:
        seeded_targets = _snapshot_mapping_item_ids(limit=None)
        if seeded_targets:
            logger.info(
                "snapshot_sync tracked mode found no local snapshots; seeding all %d mapped items once",
                len(seeded_targets),
            )
            return seeded_targets

    if mode == "all" and len(targets) < cap:
        for iid in _snapshot_mapping_item_ids(limit=cap):
            if iid <= 0 or iid in seen:
                continue
            seen.add(iid)
            targets.append(iid)
            if len(targets) >= cap:
                break

    return targets[:cap]


def _fetch_latest_for_targets(item_ids: List[int]) -> tuple[List[Dict[str, Any]], List[str]]:
    errors: List[str] = []
    if not item_ids:
        return [], errors

    client = getattr(app.state, "wiki_client", None)
    if not client:
        return [], ["wiki_client unavailable"]

    try:
        latest_df = client.get_latest()
    except Exception as exc:
        return [], [f"latest fetch failed: {exc}"]

    if latest_df is None or latest_df.empty:
        return [], ["latest feed empty"]

    name_map: Dict[int, str] = {}
    try:
        mapping_df = client.get_mapping()
        if mapping_df is not None and not mapping_df.empty:
            for idx, row in mapping_df.iterrows():
                try:
                    iid = int(idx)
                except Exception:
                    continue
                if iid not in item_ids:
                    continue
                name = str(row.get("name", "") or "").strip()
                if name:
                    name_map[iid] = name
    except Exception as exc:
        errors.append(f"mapping lookup failed: {exc}")

    rows: List[Dict[str, Any]] = []
    for iid in item_ids:
        try:
            if iid not in latest_df.index:
                continue
            latest_row = latest_df.loc[iid]
            low = int(float(latest_row.get("low", 0) or 0))
            high = int(float(latest_row.get("high", 0) or 0))
            if low <= 0 and high <= 0:
                continue
            low = max(0, low)
            high = max(0, high)
            rows.append({
                "item_id": iid,
                "item_name": name_map.get(iid, f"Item {iid}"),
                "buy_price": low,
                "sell_price": high,
                "margin": max(0, high - low),
                "buy_volume": 0,
                "sell_volume": 0,
                "total_volume": 0,
            })
        except Exception as exc:
            errors.append(f"item {iid} parse failed: {exc}")
    return rows, errors


def _upsert_price_snapshots(rows: List[Dict[str, Any]]) -> int:
    if not rows:
        return 0
    payload = [
        (
            int(r.get("item_id", 0) or 0),
            str(r.get("item_name", "") or ""),
            int(r.get("buy_price", 0) or 0),
            int(r.get("sell_price", 0) or 0),
            int(r.get("margin", 0) or 0),
            int(r.get("buy_volume", 0) or 0),
            int(r.get("sell_volume", 0) or 0),
            int(r.get("total_volume", 0) or 0),
        )
        for r in rows
        if int(r.get("item_id", 0) or 0) > 0
    ]
    if not payload:
        return 0
    with sqlite3.connect(DB_PATH) as conn:
        conn.executemany(
            """
            INSERT INTO price_snapshots
            (item_id, item_name, buy_price, sell_price, margin, buy_volume, sell_volume, total_volume)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            payload,
        )
        conn.commit()
    return len(payload)


def _append_price_history_rows(rows: List[Dict[str, Any]], timeframe: str = "latest") -> int:
    if not rows:
        return 0
    ts_now = int(time.time())
    payload = []
    for r in rows:
        iid = int(r.get("item_id", 0) or 0)
        if iid <= 0:
            continue
        low = int(r.get("buy_price", 0) or 0)
        high = int(r.get("sell_price", 0) or 0)
        payload.append(
            (
                iid,
                str(r.get("item_name", "") or ""),
                ts_now,
                low,
                high,
                low,
                high,
                int(r.get("buy_volume", 0) or 0),
                int(r.get("sell_volume", 0) or 0),
                str(timeframe or "latest"),
            )
        )
    if not payload:
        return 0
    with sqlite3.connect(DB_PATH) as conn:
        conn.executemany(
            """
            INSERT OR REPLACE INTO price_history
            (item_id, name, ts, low, high, avg_low, avg_high, low_volume, high_volume, timeframe)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            payload,
        )
        conn.commit()
    return len(payload)


def _run_snapshot_sync(
    mode: str,
    item_ids: List[int],
    max_items: int,
    write_history: bool,
    progress_cb=None,
    cancel_event: Optional[threading.Event] = None,
) -> Dict[str, Any]:
    started = time.time()

    def _emit(stage: str, progress_pct: int, **extra: Any) -> None:
        if callable(progress_cb):
            try:
                progress_cb(stage, int(max(0, min(progress_pct, 100))), extra)
            except Exception:
                logger.debug("snapshot sync progress callback failed", exc_info=True)

    def _is_cancelled() -> bool:
        return bool(cancel_event is not None and cancel_event.is_set())

    def _cancelled_payload(
        normalized_mode: str,
        targets_total: int,
        fetched_total: int,
        snapshots_upserted: int,
        history_appended: int,
        errors: List[str],
    ) -> Dict[str, Any]:
        return {
            "status": "cancelled",
            "mode": normalized_mode,
            "targets_total": int(targets_total),
            "fetched_total": int(fetched_total),
            "snapshots_upserted": int(snapshots_upserted),
            "history_appended": int(history_appended),
            "duration_ms": int((time.time() - started) * 1000),
            "errors": list(errors or []),
            "generated_at": int(time.time()),
        }

    normalized_mode = str(mode or "tracked").strip().lower()
    if normalized_mode not in {"tracked", "all", "ids"}:
        normalized_mode = "tracked"

    _emit("resolving_targets", 10, mode=normalized_mode)

    targets = _snapshot_sync_targets(normalized_mode, list(item_ids or []), int(max_items or 500))
    _emit("targets_ready", 25, targets_total=len(targets))

    if _is_cancelled():
        return _cancelled_payload(normalized_mode, len(targets), 0, 0, 0, ["cancelled by user"])

    _emit("fetching_latest", 45, targets_total=len(targets))
    fetched_rows, errors = _fetch_latest_for_targets(targets)

    if _is_cancelled():
        return _cancelled_payload(normalized_mode, len(targets), len(fetched_rows), 0, 0, errors + ["cancelled by user"])

    _emit("writing_snapshots", 75, fetched_total=len(fetched_rows))
    snapshots_upserted = _upsert_price_snapshots(fetched_rows)

    if _is_cancelled():
        return _cancelled_payload(normalized_mode, len(targets), len(fetched_rows), snapshots_upserted, 0, errors + ["cancelled by user"])

    _emit("writing_history", 90, snapshots_upserted=snapshots_upserted)
    history_appended = _append_price_history_rows(fetched_rows, timeframe="latest") if write_history else 0

    _emit("complete", 100, snapshots_upserted=snapshots_upserted, history_appended=history_appended)

    return {
        "status": "ok",
        "mode": normalized_mode,
        "targets_total": len(targets),
        "fetched_total": len(fetched_rows),
        "snapshots_upserted": int(snapshots_upserted),
        "history_appended": int(history_appended),
        "duration_ms": int((time.time() - started) * 1000),
        "errors": errors,
        "generated_at": int(time.time()),
    }


class SnapshotSyncPayload(BaseModel):
    mode: str = "tracked"
    item_ids: List[int] = []
    max_items: int = 500
    write_history: bool = True


def _snapshot_job_worker(_job_id: int, payload: Dict[str, Any], cancel_event: threading.Event) -> None:
    global _SNAPSHOT_JOB_THREAD, _SNAPSHOT_JOB_CANCEL_EVENT

    def _progress(stage: str, progress_pct: int, extra: Dict[str, Any]) -> None:
        update_payload = {
            "stage": str(stage),
            "progress_pct": int(progress_pct),
        }
        if isinstance(extra, dict):
            for k in ("targets_total", "fetched_total", "snapshots_upserted", "history_appended"):
                if k in extra:
                    try:
                        update_payload[k] = int(extra.get(k) or 0)
                    except (TypeError, ValueError):
                        pass
        _snapshot_job_update(**update_payload)

    try:
        result = _run_snapshot_sync(
            mode=str(payload.get("mode") or "tracked"),
            item_ids=list(payload.get("item_ids") or []),
            max_items=int(payload.get("max_items") or 500),
            write_history=bool(payload.get("write_history", True)),
            progress_cb=_progress,
            cancel_event=cancel_event,
        )
        _snapshot_job_update(
            status=str(result.get("status") or "ok"),
            progress_pct=100,
            stage="finished",
            finished_at=int(time.time()),
            targets_total=int(result.get("targets_total") or 0),
            fetched_total=int(result.get("fetched_total") or 0),
            snapshots_upserted=int(result.get("snapshots_upserted") or 0),
            history_appended=int(result.get("history_appended") or 0),
            duration_ms=int(result.get("duration_ms") or 0),
            errors=list(result.get("errors") or []),
        )
    except Exception as exc:
        logger.exception("snapshot sync background worker failed: %s", exc)
        _snapshot_job_update(
            status="error",
            stage="failed",
            finished_at=int(time.time()),
            errors=[str(exc)],
        )
    finally:
        with _SNAPSHOT_JOB_LOCK:
            _SNAPSHOT_JOB_THREAD = None
            _SNAPSHOT_JOB_CANCEL_EVENT = None


def _start_snapshot_sync_job(payload: SnapshotSyncPayload) -> Dict[str, Any]:
    global _SNAPSHOT_JOB_THREAD, _SNAPSHOT_JOB_CANCEL_EVENT

    with _SNAPSHOT_JOB_LOCK:
        running = _SNAPSHOT_JOB_THREAD is not None and _SNAPSHOT_JOB_THREAD.is_alive()
        if running:
            state = dict(_SNAPSHOT_JOB_STATE)
            state["errors"] = list(state.get("errors") or [])
            return {"status": "busy", "job": state}

        job_id = int(time.time() * 1000)
        _SNAPSHOT_JOB_STATE.update(
            {
                "job_id": job_id,
                "status": "running",
                "mode": str(payload.mode or "tracked").strip().lower() or "tracked",
                "write_history": bool(payload.write_history),
                "started_at": int(time.time()),
                "updated_at": int(time.time()),
                "finished_at": 0,
                "progress_pct": 0,
                "stage": "queued",
                "targets_total": 0,
                "fetched_total": 0,
                "snapshots_upserted": 0,
                "history_appended": 0,
                "duration_ms": 0,
                "errors": [],
            }
        )

        cancel_event = threading.Event()
        thread_payload = {
            "mode": str(payload.mode or "tracked"),
            "item_ids": list(payload.item_ids or []),
            "max_items": int(payload.max_items or 500),
            "write_history": bool(payload.write_history),
        }
        worker = threading.Thread(
            target=_snapshot_job_worker,
            args=(job_id, thread_payload, cancel_event),
            daemon=True,
            name=f"snapshot-sync-job-{job_id}",
        )
        _SNAPSHOT_JOB_CANCEL_EVENT = cancel_event
        _SNAPSHOT_JOB_THREAD = worker
        worker.start()

        state = dict(_SNAPSHOT_JOB_STATE)
        state["errors"] = []
        return {"status": "started", "job": state}


@app.get("/api/v1/local/snapshot-sync/capabilities")
async def local_snapshot_sync_capabilities():
    return {
        "modes": ["tracked", "all", "ids"],
        "max_items": 2000,
        "default_mode": "tracked",
        "default_write_history": True,
    }


@app.post("/api/v1/local/snapshot-sync")
async def local_snapshot_sync(request: Request, payload: SnapshotSyncPayload, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    try:
        return _run_snapshot_sync(
            mode=payload.mode,
            item_ids=list(payload.item_ids or []),
            max_items=int(payload.max_items or 500),
            write_history=bool(payload.write_history),
        )
    except Exception as exc:
        logger.exception("local snapshot sync failed: %s", exc)
        return {
            "status": "error",
            "mode": str(payload.mode or "tracked"),
            "targets_total": 0,
            "fetched_total": 0,
            "snapshots_upserted": 0,
            "history_appended": 0,
            "duration_ms": 0,
            "errors": [str(exc)],
            "generated_at": int(time.time()),
        }


@app.post("/api/v1/local/snapshot-sync/jobs")
async def local_snapshot_sync_start_job(request: Request, payload: SnapshotSyncPayload, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    return _start_snapshot_sync_job(payload)


@app.get("/api/v1/local/snapshot-sync/jobs/current")
async def local_snapshot_sync_current_job():
    return _snapshot_job_get_state()


@app.post("/api/v1/local/snapshot-sync/jobs/current/cancel")
async def local_snapshot_sync_cancel_job(request: Request, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    with _SNAPSHOT_JOB_LOCK:
        running = _SNAPSHOT_JOB_THREAD is not None and _SNAPSHOT_JOB_THREAD.is_alive()
        if not running or _SNAPSHOT_JOB_CANCEL_EVENT is None:
            state = dict(_SNAPSHOT_JOB_STATE)
            state["errors"] = list(state.get("errors") or [])
            return {"status": "idle", "job": state}
        _SNAPSHOT_JOB_CANCEL_EVENT.set()
        _SNAPSHOT_JOB_STATE["stage"] = "cancelling"
        _SNAPSHOT_JOB_STATE["updated_at"] = int(time.time())
        state = dict(_SNAPSHOT_JOB_STATE)
        state["errors"] = list(state.get("errors") or [])
    return {"status": "cancelling", "job": state}


@app.get("/api/v1/local/profit-split")
async def local_profit_split():
    return _profit_split_summary()


@app.get("/api/v1/local/offers")
async def local_offers(limit: int = 50):
    data = _local_dashboard_snapshot(limit=limit)
    return {
        "count": len(data.get("offers", [])),
        "offers": data.get("offers", []),
        "generated_at": data.get("generated_at"),
    }


@app.get("/api/v1/local/account/latest")
async def local_account_latest():
    data = _local_dashboard_snapshot(limit=1)
    return data.get("account", {})


@app.get("/api/v1/local/remote-status")
def local_remote_status():
    remote_base = getattr(app.state, "remote_base_url", "") or _remote_base_url_from_config()
    
    if not remote_base:
        remote_base = "http://127.0.0.1:3420"
    if "127.0.0.1:18000" in remote_base:
        remote_base = remote_base.replace("127.0.0.1:18000", "127.0.0.1:3420")
        
    status = _safe_remote_health(remote_base)
    app.state.remote_health_cache = status
    return status


@app.get("/api/v1/local/client-status")
async def local_client_status():
    return _local_client_connection_status()


@app.get("/api/v1/local/branding")
async def local_branding():
    return _branding_payload()


@app.get("/api/v1/local/api-access-status")
async def local_api_access_status():
    settings = _api_access_settings()
    return {
        "enabled": bool(settings["enabled"]),
        "allow_localhost_without_key": bool(settings["allow_localhost_without_key"]),
        "rate_limit_rpm": int(settings["rate_limit_rpm"]),
        "configured_key_count": len(settings["keys"]),
    }


@app.post("/api/v1/local/scan-metrics")
async def local_scan_metrics_ingest(request: Request, payload: Dict[str, Any], api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    try:
        _ensure_scan_metrics_table()
        metrics = payload.get("metrics")
        if not isinstance(metrics, dict) or not metrics:
            raise HTTPException(status_code=400, detail="metrics payload missing or invalid")

        ts = int(payload.get("ts") or time.time())
        source = str(payload.get("source") or "frontend").strip() or "frontend"
        scope = str(payload.get("scope") or "stat-engine").strip() or "stat-engine"
        top_n = int(payload.get("top_n") or 0)
        capital_gp = int(payload.get("capital_gp") or 0)

        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                """
                INSERT INTO scan_baseline_metrics (ts, source, scope, top_n, capital_gp, metrics_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    source,
                    scope,
                    top_n,
                    capital_gp,
                    json.dumps(metrics, ensure_ascii=False),
                ),
            )
            conn.commit()

        return {"ok": True, "ts": ts, "source": source, "scope": scope}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("local_scan_metrics_ingest failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"scan metrics ingest failed: {exc}")


@app.get("/api/v1/local/scan-metrics")
async def local_scan_metrics_latest(limit: int = 25, source: Optional[str] = None, scope: Optional[str] = None):
    _ensure_scan_metrics_table()
    limit = max(1, min(int(limit or 25), 200))
    where: list[str] = []
    params: list[Any] = []

    if source:
        where.append("source = ?")
        params.append(str(source).strip())
    if scope:
        where.append("scope = ?")
        params.append(str(scope).strip())

    sql = (
        "SELECT id, ts, source, scope, top_n, capital_gp, metrics_json, created_at "
        "FROM scan_baseline_metrics"
    )
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY ts DESC, id DESC LIMIT ?"
    params.append(limit)

    rows_out: list[Dict[str, Any]] = []
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql, params).fetchall()
        for row in rows:
            metrics_raw = row["metrics_json"] or "{}"
            try:
                metrics_payload = json.loads(metrics_raw)
            except Exception:
                metrics_payload = {"_raw": metrics_raw}
            rows_out.append(
                {
                    "id": int(row["id"]),
                    "ts": int(row["ts"] or 0),
                    "source": row["source"],
                    "scope": row["scope"],
                    "top_n": int(row["top_n"] or 0),
                    "capital_gp": int(row["capital_gp"] or 0),
                    "metrics": metrics_payload,
                    "created_at": row["created_at"],
                }
            )

    return {"count": len(rows_out), "rows": rows_out}

# Older unprefixed feed routes: same cached answers as /api/v1/proxy/osrs/*, so they can never reach the Wiki per call.
@app.get("/api/v1/proxy/mapping")
async def proxy_mapping(world: str = "main"):
    world = _world_param(world)
    try:
        return await asyncio.to_thread(_cached_mapping_payload, world)
    except Exception as e:
        logger.warning("proxy_mapping failed: %s", e)
        return {"error": "upstream request failed"}

@app.get("/api/v1/proxy/latest")
async def proxy_latest(world: str = "main"):
    world = _world_param(world)
    try:
        return await asyncio.to_thread(_cached_latest_payload, world)
    except Exception as e:
        logger.warning("proxy_latest failed: %s", e)
        return {"error": "upstream request failed"}

@app.get("/api/v1/proxy/24h")
async def proxy_24h(world: str = "main"):
    world = _world_param(world)
    try:
        return await asyncio.to_thread(_cached_24h_payload, world)
    except Exception as e:
        logger.warning("proxy_24h failed: %s", e)
        return {"error": "upstream request failed"}


# ── Favorites (web LP panel) ─────────────────────────────────────────────

@app.get("/api/v1/local/favorites")
async def get_favorites(api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    """Return the favorites list (item names). Per user for keyed requests."""
    try:
        scope = _state_scope(api_ctx)
        if scope and _head_profile_bridge.head_db_path():
            names = list(_read_user_web_profile(scope).get("favorites") or [])
            return {"favorites": names, "count": len(names)}
        favs = _state_read(scope, "favorites", [])
        if not isinstance(favs, list):
            favs = []
        names: List[str] = []
        for item in favs:
            if isinstance(item, dict):
                name = str(item.get("name", "") or "").strip()
            elif isinstance(item, str):
                name = item.strip()
            else:
                continue
            if name:
                names.append(name)
        return {"favorites": names, "count": len(names)}
    except Exception as exc:
        logger.warning("get_favorites failed: %s", exc)
    return {"favorites": [], "count": 0}


class FavoritesUpdatePayload(BaseModel):
    favorites: List[str] = []


class BlocklistRowPayload(BaseModel):
    id: int = 0
    name: str = ""


class BlocklistManagePayload(BaseModel):
    action: str = "sync_from_gui"
    id: int = 0
    name: str = ""
    rows: List[BlocklistRowPayload] = []


class IntelligenceHidePayload(BaseModel):
    category: str = ""
    key: str = ""
    action: str = "hide"
    duration_sec: int = INTELLIGENCE_HIDE_SECONDS


class DashboardPresetsPayload(BaseModel):
    presets: Dict[str, Dict[str, Any]] = {}


class ItemAlertPayload(BaseModel):
    id: str = ""
    item_id: int = 0
    item_name: str = ""
    min_profit_gp: int = 0
    min_margin_gp: int = 0
    enabled: bool = True


class ItemAlertsUpdatePayload(BaseModel):
    alerts: List[ItemAlertPayload] = []


class ConfigUpdatePayload(BaseModel):
    remote_api_base_url: Optional[str] = None
    api_connection_enabled: Optional[bool] = None
    collect_ts_enabled: Optional[bool] = None
    discord_enabled: Optional[bool] = None
    dump_alert_channel_id: Optional[str] = None
    discord_price_alerts: Optional[bool] = None
    notify_potions: Optional[bool] = None
    potions_value: Optional[int] = None
    notify_saplings: Optional[bool] = None
    saplings_value: Optional[int] = None
    conversion_alert_cooldown: Optional[int] = None
    min_profit: Optional[int] = None
    min_roi: Optional[float] = None
    bank_gp: Optional[int] = None


class MarketIntelSignalPayload(BaseModel):
    item_name: str = ""
    item_id: int = 0
    signal_type: str = ""
    direction: str = "long"
    confidence: str = "medium"
    entry_price: float = 0.0
    target_price: float = 0.0
    notes: str = ""


def _read_blocklist_rows_from_config() -> List[Dict[str, Any]]:
    """Read blocklist from the local web config SQLite DB (data/local_web_config.db).

    Falls back to the legacy flat config file for a one-time migration: if the DB
    has no rows yet but ryurex_flipper_config.json has a blocklist, those rows are
    imported into the DB automatically and returned.
    """
    try:
        with sqlite3.connect(LOCAL_WEB_CONFIG_DB_PATH, timeout=15.0) as conn:
            _init_user_web_profile_tables(conn)
            row = conn.execute(
                "SELECT blocklist_json FROM user_web_profile WHERE profile_id = 1"
            ).fetchone()
    except Exception as exc:
        logger.warning("_read_blocklist_rows_from_config DB read failed: %s", exc)
        return []

    if row and row[0]:
        try:
            raw = json.loads(str(row[0]))
            if isinstance(raw, list) and raw:
                return _sanitize_blocklist_payload(raw)
        except Exception:
            pass

    # DB is empty — attempt one-time migration from legacy config file
    legacy_rows: List[Dict[str, Any]] = []
    try:
        cfg_path = Path(CONFIG_PATH)
        if cfg_path.exists():
            with open(cfg_path, encoding="utf-8") as f:
                cfg = json.load(f)
            raw_legacy = cfg.get("blocklist", cfg.get("locklist", []))
            if isinstance(raw_legacy, list) and raw_legacy:
                legacy_rows = _sanitize_blocklist_payload(
                    [r for r in raw_legacy if isinstance(r, dict)]
                )
    except Exception as exc:
        logger.warning("_read_blocklist_rows_from_config legacy migration read failed: %s", exc)

    if legacy_rows:
        # Persist migrated rows into the DB so next read is fast
        try:
            _write_blocklist_rows_to_config(legacy_rows)
            logger.info("Migrated %d blocklist rows from legacy config into local_web_config.db", len(legacy_rows))
        except Exception as exc:
            logger.warning("_read_blocklist_rows_from_config migration write failed: %s", exc)

    return legacy_rows


def _write_blocklist_rows_to_config(rows: List[Dict[str, Any]]) -> None:
    """Persist blocklist to the local web config SQLite DB (data/local_web_config.db).

    The DB lives in the volume-mounted data/ directory and survives container restarts.
    """
    safe_rows = _sanitize_blocklist_payload(list(rows or []))
    with sqlite3.connect(LOCAL_WEB_CONFIG_DB_PATH, timeout=15.0) as conn:
        _init_user_web_profile_tables(conn)
        existing = conn.execute(
            "SELECT blocklist_json FROM user_web_profile WHERE profile_id = 1"
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE user_web_profile SET blocklist_json = ?, synced_at = ? WHERE profile_id = 1",
                (json.dumps(safe_rows, ensure_ascii=False), int(time.time())),
            )
        else:
            conn.execute(
                """
                INSERT INTO user_web_profile
                    (profile_id, favorites_json, blocklist_json, live_price_json,
                     account_settings_json, theme_settings_json, synced_at)
                VALUES (1, '[]', ?, '{}', '{}', '{}', ?)
                """,
                (json.dumps(safe_rows, ensure_ascii=False), int(time.time())),
            )
        conn.commit()


def _save_local_config(cfg: Dict[str, Any]) -> None:
    # Atomic: a failed save leaves the previous config intact instead of a truncated file.
    atomic_write_json(CONFIG_PATH, cfg, indent=2)


def _intelligence_lookup(raw: Dict[str, Any]) -> Dict[int, Dict[str, int]]:
    out: Dict[int, Dict[str, int]] = {}
    for sid, data in raw.items():
        try:
            iid = int(sid)
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        out[iid] = {
            "high": _safe_int(data.get("high") or data.get("avgHighPrice") or 0),
            "low": _safe_int(data.get("low") or data.get("avgLowPrice") or 0),
            "avgHighPrice": _safe_int(data.get("avgHighPrice") or 0),
            "avgLowPrice": _safe_int(data.get("avgLowPrice") or 0),
            "highPriceVolume": _safe_int(data.get("highPriceVolume") or 0),
            "lowPriceVolume": _safe_int(data.get("lowPriceVolume") or 0),
        }
    return out


# ---------------------------------------------------------------------------
# SE trend feed cache  (built by tools/build_se_trend_feed.py)
# ---------------------------------------------------------------------------
_SE_TREND_FEED_PATH = os.path.join(BASE_DIR, "data", "cache", "se_trend_feed.json")
_SE_TREND_FEED_TTL  = 1800          # seconds — reload if file is older than 30 min
_SE_TREND_CACHE: Dict[str, Any]  = {}
_SE_TREND_CACHE_TS: float        = 0.0
_SE_TREND_LOCK = threading.Lock()


def _load_se_trend_cache() -> Dict[str, Any]:
    """Return the SE trend feed items dict, refreshing from disk when stale."""
    global _SE_TREND_CACHE, _SE_TREND_CACHE_TS
    now = time.time()
    with _SE_TREND_LOCK:
        if now - _SE_TREND_CACHE_TS < _SE_TREND_FEED_TTL and _SE_TREND_CACHE:
            return _SE_TREND_CACHE
        try:
            if os.path.exists(_SE_TREND_FEED_PATH):
                with open(_SE_TREND_FEED_PATH, "r", encoding="utf-8") as fh:
                    payload = json.load(fh)
                items = payload.get("items", {}) if isinstance(payload, dict) else {}
                _SE_TREND_CACHE = items if isinstance(items, dict) else {}
                _SE_TREND_CACHE_TS = now
        except Exception as exc:
            logger.warning("Failed to load SE trend feed: %s", exc)
        return _SE_TREND_CACHE


def _trend_summary_from_raw(item_id: int, latest_raw: Dict[str, Any], hourly_raw: Dict[str, Any]) -> Dict[str, str]:
    if item_id <= 0:
        return {"label": "No Trend", "action": "No signal", "tone": "none", "changePct": "0.00", "latestMid": "0", "hourlyMid": "0", "latestLow": "0", "latestHigh": "0", "avgLow": "0", "avgHigh": "0"}

    # Check SE trend feed first (enriched with z-score/regime from parquet cache)
    try:
        se_cache = _load_se_trend_cache()
        se_entry = se_cache.get(str(item_id))
        if se_entry and isinstance(se_entry, dict) and se_entry.get("label") not in (None, "No Trend", ""):
            out: Dict[str, str] = {
                "label":      str(se_entry.get("label",    "No Trend")),
                "action":     str(se_entry.get("action",   "No signal")),
                "tone":       str(se_entry.get("tone",     "none")),
                "changePct":  str(se_entry.get("changePct", "0.00")),
                "latestMid":  str(se_entry.get("latestMid", "0")),
                "hourlyMid":  str(se_entry.get("hourlyMid", "0")),
                "latestLow":  str(se_entry.get("latestLow", "0")),
                "latestHigh": str(se_entry.get("latestHigh", "0")),
                "avgLow":     str(se_entry.get("avgLow",   "0")),
                "avgHigh":    str(se_entry.get("avgHigh",  "0")),
            }
            # Forward enrichment fields as strings so downstream is type-safe
            for key in ("zScore", "regime", "momentum", "cv", "barsUsed", "source"):
                v = se_entry.get(key)
                if v is not None:
                    out[key] = str(v)
            return out
    except Exception as exc:
        logger.debug("SE trend cache lookup failed for %s: %s", item_id, exc)

    latest = latest_raw.get(str(item_id), {}) if isinstance(latest_raw, dict) else {}
    hourly = hourly_raw.get(str(item_id), {}) if isinstance(hourly_raw, dict) else {}
    latest_low = _safe_int(latest.get("low"), 0)
    latest_high = _safe_int(latest.get("high"), 0)
    avg_low = _safe_int(hourly.get("avgLowPrice"), 0)
    avg_high = _safe_int(hourly.get("avgHighPrice"), 0)

    if latest_low <= 0 or latest_high <= 0 or avg_low <= 0 or avg_high <= 0:
        return {"label": "No Trend", "action": "No signal", "tone": "none", "changePct": "0.00", "latestMid": "0", "hourlyMid": "0", "latestLow": str(latest_low), "latestHigh": str(latest_high), "avgLow": str(avg_low), "avgHigh": str(avg_high)}

    latest_mid = (latest_low + latest_high) / 2.0
    hourly_mid = (avg_low + avg_high) / 2.0
    if hourly_mid <= 0:
        return {"label": "No Trend", "action": "No signal", "tone": "none", "changePct": "0.00", "latestMid": str(int(latest_mid)), "hourlyMid": "0", "latestLow": str(latest_low), "latestHigh": str(latest_high), "avgLow": str(avg_low), "avgHigh": str(avg_high)}

    change_pct = ((latest_mid - hourly_mid) / hourly_mid) * 100.0
    detail: Dict[str, str] = {
        "changePct": f"{change_pct:+.2f}",
        "latestMid": str(int(latest_mid)),
        "hourlyMid": str(int(hourly_mid)),
        "latestLow": str(latest_low),
        "latestHigh": str(latest_high),
        "avgLow": str(avg_low),
        "avgHigh": str(avg_high),
    }
    if change_pct >= 1.0:
        return {"label": "Bull", "action": "BUY side", "tone": "bull", **detail}
    if change_pct <= -1.0:
        return {"label": "Bear", "action": "SELL side / caution", "tone": "bear", **detail}
    return {"label": "Side", "action": "HOLD / neutral", "tone": "side", **detail}


def _load_intelligence_hidden_maps(cfg: Dict[str, Any]) -> Tuple[Dict[str, int], Dict[str, int], Dict[str, int]]:
    hidden_potions = cfg.get("hidden_potions", {}) if isinstance(cfg.get("hidden_potions"), dict) else {}
    hidden_trees = cfg.get("hidden_trees", {}) if isinstance(cfg.get("hidden_trees"), dict) else {}
    hidden_other = cfg.get("intelligence_hidden", {}) if isinstance(cfg.get("intelligence_hidden"), dict) else {}
    return hidden_potions, hidden_trees, hidden_other


def _clean_hidden_map(values: Dict[str, Any], now_ts: int) -> Dict[str, int]:
    cleaned: Dict[str, int] = {}
    for raw_key, raw_value in dict(values or {}).items():
        key = str(raw_key or "").strip()
        expiry = _safe_int(raw_value, 0)
        if key and expiry > now_ts:
            cleaned[key] = expiry
    return cleaned


def _set_intelligence_hidden_state(category: str, key: str, action: str, duration_sec: int) -> Dict[str, Any]:
    cfg = _load_local_config_for_update()
    now_ts = int(time.time())
    hidden_potions, hidden_trees, hidden_other = _load_intelligence_hidden_maps(cfg)
    hidden_potions = _clean_hidden_map(hidden_potions, now_ts)
    hidden_trees = _clean_hidden_map(hidden_trees, now_ts)
    hidden_other = _clean_hidden_map(hidden_other, now_ts)

    category_key = str(category or "").strip().lower()
    clean_key = str(key or "").strip()
    if not category_key or not clean_key:
        raise HTTPException(status_code=400, detail="category and key are required")

    target_map = hidden_other
    if category_key == "potions":
        target_map = hidden_potions
    elif category_key == "saplings":
        target_map = hidden_trees

    if str(action or "hide").strip().lower() == "hide":
        target_map[clean_key] = now_ts + max(60, _safe_int(duration_sec, INTELLIGENCE_HIDE_SECONDS))
    else:
        target_map.pop(clean_key, None)

    cfg["hidden_potions"] = hidden_potions
    cfg["hidden_trees"] = hidden_trees
    cfg["intelligence_hidden"] = hidden_other
    _save_local_config(cfg)
    return {
        "status": "ok",
        "category": category_key,
        "key": clean_key,
        "hidden_until": int(target_map.get(clean_key, 0)),
    }


def _is_hidden(hidden_map: Dict[str, int], key: str, now_ts: int) -> Tuple[bool, int]:
    expiry = _safe_int(hidden_map.get(key), 0)
    return expiry > now_ts, expiry


def _build_intelligence_potion_rows(
    mapping: List[Dict[str, Any]],
    latest_raw: Dict[str, Any],
    hourly_raw: Dict[str, Any],
    six_hour_raw: Dict[str, Any],
    day_raw: Dict[str, Any],
    hidden_map: Dict[str, int],
    now_ts: int,
    share: float = potion_decant.VOLUME_SHARE,
    *,
    mode: str = "potions",
) -> List[Dict[str, Any]]:
    """One row per potion that exists in all four doses. Decanting is free, so any dose can be bought and any dose
    sold: every (buy dose, sell dose) route is priced after per-item GE tax and sized to the buy limit and to a share
    of the 4 hour and the 24 hour volume.

    ``mode="potions"``: only the 3>4 route (buy 3 dose, sell 4 dose), one row per potion with a profitable 3>4 route.
    ``mode="decants"``: every other profitable cross-dose route (3>4 and same-dose excluded), one row per route."""
    rows: List[Dict[str, Any]] = []
    for family in potion_decant.find_potion_families(mapping):
        name = family["name"]
        snap = potion_decant.dose_snapshot(family, latest_raw, six_hour_raw, day_raw)
        routes = potion_decant.build_routes(snap, share=share)
        if mode == "decants":
            shown_routes = [
                r for r in routes
                if r["from"] != r["to"] and not (r["from"] == 3 and r["to"] == 4)
                and r["profitPerDose"] > 0 and r["plan4h"]["profitGp"] > 0
            ]
        else:
            shown_routes = [
                r for r in routes
                if r["from"] == 3 and r["to"] == 4 and r["profitPerDose"] > 0 and r["plan4h"]["profitGp"] > 0
            ][:1]
        single = potion_decant.best_single(routes)
        for shown in shown_routes:
            rows.append(_potion_route_row(name, shown, snap, routes, single, share, latest_raw, hourly_raw, hidden_map, now_ts, mode))
    return sorted(rows, key=lambda row: (_safe_int(row.get("hiddenUntil"), 0) > now_ts, _safe_int(row.get("profitGp"), 0)), reverse=True)


def _potion_route_row(name, shown, snap, routes, single, share, latest_raw, hourly_raw, hidden_map, now_ts, mode):
    p4, pday = shown["plan4h"], shown["planDay"]
    src, dst = snap[shown["from"]], snap[shown["to"]]
    hidden_key = name if mode == "potions" else f"{name} {shown['from']}>{shown['to']}"
    hidden, hidden_until = _is_hidden(hidden_map, hidden_key, now_ts)
    row = {
        "key": hidden_key,
        "category": "potions" if mode == "potions" else "decants",
        "name": name,
        "itemId": shown["sellItemId"],
        "buyItemId": shown["buyItemId"],
        "sellItemId": shown["sellItemId"],
        "buyPrice": shown["buyPrice"],
        "sellPrice": shown["sellPrice"],
        "buyLimit": src["buyLimit"],
        "buyDose": shown["from"],
        "sellDose": shown["to"],
        "profitable": True,
        "volumeSharePct": round(share * 100, 1),
        "profitPerUnit": shown["profitPerUnit"],
        "bestSingle": ({
            "from": single["from"], "to": single["to"], "buyPrice": single["buyPrice"], "sellPrice": single["sellPrice"],
            "profitPerUnit": single["profitPerUnit"], "taxPerItem": single["taxPerItem"], "buyItemId": single["buyItemId"],
            "sellItemId": single["sellItemId"],
        } if single else None),
        "costGp": p4["costGp"],
        "returnGp": p4["returnGp"],
        "taxGp": p4["taxGp"],
        "profitGp": p4["profitGp"],
        "roiPct": shown["roiPct"],
        "profitPerDose": shown["profitPerDose"],
        "taxPerItem": shown["taxPerItem"],
        "limitedBy": p4["limitedBy"],
        "unitsBuy4h": p4["unitsBuy"],
        "unitsSell4h": p4["unitsSell"],
        "profitDayGp": pday["profitGp"],
        "costDayGp": pday["costGp"],
        "unitsBuyDay": pday["unitsBuy"],
        "unitsSellDay": pday["unitsSell"],
        "limitedByDay": pday["limitedBy"],
        "buyVolume4h": src["buyVolume4h"],
        "sellVolume4h": dst["sellVolume4h"],
        "buyVolumeDay": src["buyVolumeDay"],
        "sellVolumeDay": dst["sellVolumeDay"],
        "doses": [snap[d] for d in potion_decant.DOSES],
        "routes": routes[:8],
        "trendBuy": _trend_summary_from_raw(shown["buyItemId"], latest_raw, hourly_raw),
        "trendSell": _trend_summary_from_raw(shown["sellItemId"], latest_raw, hourly_raw),
        "trend": _trend_summary_from_raw(shown["sellItemId"], latest_raw, hourly_raw),
        "hidden": hidden,
        "hiddenUntil": hidden_until,
        "actionText": "Show" if hidden else "X",
        "details": [
            potion_decant.route_text(shown),
            f"4h: buy {p4['unitsBuy']:,} x ({shown['from']}), sell {p4['unitsSell']:,} x ({shown['to']}) -> {p4['profitGp']:,} gp ({p4['limitedBy']})",
            f"Day: buy {pday['unitsBuy']:,} x ({shown['from']}), sell {pday['unitsSell']:,} x ({shown['to']}) -> {pday['profitGp']:,} gp ({pday['limitedBy']})",
        ],
    }
    if mode == "decants":
        row.update({
            "from": shown["from"], "to": shown["to"], "buy": shown["buyPrice"], "sell": shown["sellPrice"],
            "marginPerPotion": shown["profitPerUnit"], "profit4h": p4["profitGp"], "profitDay": pday["profitGp"],
        })
    return row


def _build_intelligence_sapling_rows(
    latest_raw: Dict[str, Any],
    hourly_raw: Dict[str, Any],
    six_hour_raw: Dict[str, Any],
    hidden_map: Dict[str, int],
    now_ts: int,
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for tree in INTELLIGENCE_TREE_DATA:
        name = str(tree.get("name", "")).strip()
        seed_id = _safe_int(tree.get("id_seed"), 0)
        sap_id = _safe_int(tree.get("id_sap"), 0)
        latest_seed = latest_raw.get(str(seed_id), {}) if isinstance(latest_raw, dict) else {}
        latest_sap = latest_raw.get(str(sap_id), {}) if isinstance(latest_raw, dict) else {}
        buy_price = _safe_int(latest_seed.get("low"), 0)
        sell_price = _safe_int(latest_sap.get("high"), 0)
        if not name or buy_price <= 0 or sell_price <= 0:
            continue

        cost_gp = buy_price * 200
        gross_return_gp = sell_price * 200
        tax_gp = int(math.ceil(gross_return_gp * 0.02))
        return_gp = gross_return_gp - tax_gp
        profit_gp = return_gp - cost_gp
        roi_pct = (profit_gp / cost_gp * 100.0) if cost_gp > 0 else 0.0
        seed_vol_6h = _safe_int(six_hour_raw.get(str(seed_id), {}).get("lowPriceVolume"), 0) + _safe_int(six_hour_raw.get(str(seed_id), {}).get("highPriceVolume"), 0)
        sap_vol_6h = _safe_int(six_hour_raw.get(str(sap_id), {}).get("lowPriceVolume"), 0) + _safe_int(six_hour_raw.get(str(sap_id), {}).get("highPriceVolume"), 0)
        trend_seed = _trend_summary_from_raw(seed_id, latest_raw, hourly_raw)
        trend_sap = _trend_summary_from_raw(sap_id, latest_raw, hourly_raw)
        hidden, hidden_until = _is_hidden(hidden_map, name, now_ts)
        rows.append({
            "key": name,
            "category": "saplings",
            "name": name,
            "farmingLevel": _safe_int(tree.get("farming_level"), 0),
            "itemId": sap_id,
            "buyItemId": seed_id,
            "sellItemId": sap_id,
            "buyPrice": buy_price,
            "sellPrice": sell_price,
            "costGp": cost_gp,
            "returnGp": return_gp,
            "taxGp": tax_gp,
            "profitGp": profit_gp,
            "roiPct": round(roi_pct, 2),
            "buyVolume4h": int(round(seed_vol_6h * (4.0 / 6.0))),
            "sellVolume4h": int(round(sap_vol_6h * (4.0 / 6.0))),
            "trendBuy": trend_seed,
            "trendSell": trend_sap,
            "trend": trend_sap,
            "hidden": hidden,
            "hiddenUntil": hidden_until,
            "actionText": "Show" if hidden else "X",
            "details": [f"Buy 200x seed @ {buy_price:,}", f"Sell 200x sapling @ {sell_price:,} -> {return_gp:,} net"],
        })
    return sorted(rows, key=lambda row: (_safe_int(row.get("hiddenUntil"), 0) > now_ts, _safe_int(row.get("profitGp"), 0)), reverse=True)


def _build_intelligence_conversion_rows(
    mapping: List[Dict[str, Any]],
    latest_raw: Dict[str, Any],
    hourly_raw: Dict[str, Any],
    hidden_other: Dict[str, int],
    blocked_ids: set[int],
    now_ts: int,
) -> List[Dict[str, Any]]:
    if _compute_conversions_intel is None:
        return []
    name_map = {int(item.get("id", 0)): str(item.get("name", "") or "").strip() for item in mapping if _safe_int(item.get("id"), 0) > 0}
    latest = _intelligence_lookup(latest_raw)
    hourly = _intelligence_lookup(hourly_raw)
    rows: List[Dict[str, Any]] = []
    limits = {int(item["id"]): _safe_int(item.get("limit"), 0) for item in mapping if _safe_int(item.get("id"), 0) > 0}
    for row in _compute_conversions_intel(latest, hourly, name_map, blocked_ids, limits):
        category = str(row.get("category") or "Sets")
        key = f"{category.lower()}::{str(row.get('name') or '').lower()}::{str(row.get('direction') or '').lower()}"
        trend = _trend_summary_from_raw(_safe_int(row.get("output_id"), 0), latest_raw, hourly_raw)
        hidden, hidden_until = _is_hidden(hidden_other, key, now_ts)
        rows.append({
            "key": key,
            "category": "sets-godswords",
            "type": category,
            "name": str(row.get("name") or "Conversion"),
            "direction": str(row.get("direction") or ""),
            "itemId": _safe_int(row.get("output_id"), 0),
            "buyPrice": _safe_int(row.get("buy_price"), 0),
            "sellPrice": _safe_int(row.get("sell_price"), 0),
            "sellPriceNet": _safe_int(row.get("sell_price_net"), 0),
            "volumePerHour": _safe_int(row.get("volume_h"), 0),
            "profitGp": _safe_int(row.get("profit_unit"), 0),
            "profitHrK": _safe_float(row.get("profit_hr_k"), 0.0),
            "roiPct": _safe_float(row.get("roi_pct"), 0.0),
            "trend": trend,
            "hidden": hidden,
            "hiddenUntil": hidden_until,
            "actionText": "Show" if hidden else "X",
            "buyLines": [str(line) for line in row.get("buy_lines", []) if line],
            "sellLines": [str(line) for line in row.get("sell_lines", []) if line],
            "componentLines": [str(line) for line in row.get("component_lines", []) if line],
        })
    return sorted(rows, key=lambda row: _safe_int(row.get("profitGp"), 0), reverse=True)


def _build_intelligence_alch_rows(
    mapping: List[Dict[str, Any]],
    latest_raw: Dict[str, Any],
    hourly_raw: Dict[str, Any],
    hidden_other: Dict[str, int],
    blocked_ids: set[int],
    now_ts: int,
) -> List[Dict[str, Any]]:
    nat_high = _safe_int(hourly_raw.get("561", {}).get("avgHighPrice") or latest_raw.get("561", {}).get("high") or 0)
    if nat_high <= 0:
        return []

    rows: List[Dict[str, Any]] = []
    for item in mapping:
        iid = _safe_int(item.get("id"), 0)
        if iid <= 0 or iid in blocked_ids:
            continue
        name = str(item.get("name", f"Item {iid}") or f"Item {iid}").strip()
        highalch = _safe_int(item.get("highalch"), 0)
        ge_limit = _safe_int(item.get("limit"), 0)
        if highalch <= 0:
            continue
        hourly = hourly_raw.get(str(iid), {}) if isinstance(hourly_raw, dict) else {}
        avg_high = _safe_int(hourly.get("avgHighPrice") or latest_raw.get(str(iid), {}).get("high") or 0)
        if avg_high <= 0:
            continue
        cost_per_alch = avg_high + nat_high
        profit_per_alch = highalch - cost_per_alch
        if profit_per_alch <= 0:
            continue
        roi_pct = (profit_per_alch / cost_per_alch * 100.0) if cost_per_alch > 0 else 0.0
        profit_hr_k = (profit_per_alch * 1200) / 1000.0
        min_vol = _safe_int(hourly.get("lowPriceVolume"), 0)
        slot_vol = min(ge_limit, min_vol) if ge_limit > 0 else min_vol
        key = f"alch::{iid}"
        trend = _trend_summary_from_raw(iid, latest_raw, hourly_raw)
        hidden, hidden_until = _is_hidden(hidden_other, key, now_ts)
        rows.append({
            "key": key,
            "category": "high-alch",
            "name": name,
            "itemId": iid,
            "marketBuy": avg_high,
            "highAlch": highalch,
            "natureRune": nat_high,
            "profitPerAlch": profit_per_alch,
            "profitHrK": round(profit_hr_k, 1),
            "potentialProfitK": round((profit_per_alch * slot_vol) / 1000.0, 1) if slot_vol > 0 else 0.0,
            "roiPct": round(roi_pct, 2),
            "geLimit": ge_limit,
            "trend": trend,
            "hidden": hidden,
            "hiddenUntil": hidden_until,
            "actionText": "Show" if hidden else "X",
        })
    return sorted(rows, key=lambda row: _safe_float(row.get("potentialProfitK"), 0.0), reverse=True)


def _build_intelligence_herb_rows(
    mapping: List[Dict[str, Any]],
    latest_raw: Dict[str, Any],
    hourly_raw: Dict[str, Any],
    hidden_other: Dict[str, int],
    blocked_ids: set[int],
    now_ts: int,
) -> List[Dict[str, Any]]:
    if _compute_herb_profits_intel is None:
        return []
    latest = _intelligence_lookup(latest_raw)
    hourly = _intelligence_lookup(hourly_raw)
    rows: List[Dict[str, Any]] = []
    for row in _compute_herb_profits_intel(mapping, latest, hourly, blocked_ids):
        item_id = _safe_int(row.get("output_id"), 0)
        key = f"herb::{item_id or str(row.get('name') or '').lower()}"
        trend = _trend_summary_from_raw(item_id, latest_raw, hourly_raw)
        hidden, hidden_until = _is_hidden(hidden_other, key, now_ts)
        rows.append({
            "key": key,
            "category": "herblore",
            "name": str(row.get("name") or "Herblore"),
            "itemId": item_id,
            "grimy": str(row.get("grimy") or ""),
            "secondary": str(row.get("secondary") or ""),
            "finished": str(row.get("finished") or ""),
            "grimyBuy": _safe_int(row.get("grimy_buy"), 0),
            "secondaryBuy": _safe_int(row.get("sec_buy"), 0),
            "finishedSell": _safe_int(row.get("fin_sell"), 0),
            "costGp": _safe_int(row.get("cost"), 0),
            "profitGp": int(round(_safe_float(row.get("profit_per_dose"), 0.0))),
            "profitPerDose": _safe_float(row.get("profit_per_dose"), 0.0),
            "profitHrK": _safe_float(row.get("profit_per_hr_k"), 0.0),
            "roiPct": _safe_float(row.get("roi_pct"), 0.0),
            "trend": trend,
            "hidden": hidden,
            "hiddenUntil": hidden_until,
            "actionText": "Show" if hidden else "X",
        })
    return sorted(rows, key=lambda row: _safe_float(row.get("profitHrK"), 0.0), reverse=True)


def _build_intelligence_craft_rows(
    mapping: List[Dict[str, Any]],
    latest_raw: Dict[str, Any],
    hourly_raw: Dict[str, Any],
    hidden_other: Dict[str, int],
    blocked_ids: set[int],
    now_ts: int,
) -> List[Dict[str, Any]]:
    if _compute_craft_profits_intel is None:
        return []
    latest = _intelligence_lookup(latest_raw)
    hourly = _intelligence_lookup(hourly_raw)
    rows: List[Dict[str, Any]] = []
    for row in _compute_craft_profits_intel(mapping, latest, hourly, blocked_ids):
        item_id = _safe_int(row.get("output_id"), 0)
        key = f"craft::{item_id or str(row.get('name') or '').lower()}"
        trend = _trend_summary_from_raw(item_id, latest_raw, hourly_raw)
        hidden, hidden_until = _is_hidden(hidden_other, key, now_ts)
        rows.append({
            "key": key,
            "category": "crafting",
            "name": str(row.get("name") or "Crafting"),
            "itemId": item_id,
            "output": str(row.get("output") or ""),
            "inputs": [str(value) for value in row.get("inputs", [])],
            "qtysIn": [_safe_int(value, 0) for value in row.get("qtys_in", [])],
            "inputPrices": [_safe_int(value, 0) for value in row.get("input_prices", [])],
            "qtyOut": _safe_int(row.get("qty_out"), 0),
            "costGp": _safe_int(row.get("cost"), 0),
            "revenueGp": _safe_int(row.get("revenue"), 0),
            "profitGp": _safe_int(row.get("profit"), 0),
            "profitHrK": _safe_float(row.get("profit_per_hr_k"), 0.0),
            "roiPct": _safe_float(row.get("roi_pct"), 0.0),
            "actionsPerHour": _safe_int(row.get("actions_per_hr"), 0),
            "trend": trend,
            "hidden": hidden,
            "hiddenUntil": hidden_until,
            "actionText": "Show" if hidden else "X",
        })
    return sorted(rows, key=lambda row: _safe_float(row.get("profitHrK"), 0.0), reverse=True)


def _build_intelligence_payload(world: str = "main", potion_share: float = potion_decant.VOLUME_SHARE) -> Dict[str, Any]:
    mapping_raw = _wiki_data("mapping", world)
    latest_raw = _wiki_data("latest", world)
    hourly_raw = _wiki_data("1h", world)
    six_hour_raw = _wiki_data("6h", world)
    day_raw = _wiki_data("24h", world)
    mapping = mapping_raw if isinstance(mapping_raw, list) else []
    config = _load_local_config()
    now_ts = int(time.time())

    hidden_potions, hidden_trees, hidden_other = _load_intelligence_hidden_maps(config)
    hidden_potions = _clean_hidden_map(hidden_potions, now_ts)
    hidden_trees = _clean_hidden_map(hidden_trees, now_ts)
    hidden_other = _clean_hidden_map(hidden_other, now_ts)

    blocklist_rows = _read_blocklist_rows_from_config()
    blocked_ids = {_safe_int(row.get("id"), 0) for row in blocklist_rows if isinstance(row, dict) and _safe_int(row.get("id"), 0) > 0}

    conversion_filters = config.get("conversion_filters", {}) if isinstance(config.get("conversion_filters"), dict) else {}
    return {
        "status": "ok",
        "generated_at": now_ts,
        "legend": {
            "bull": "Bull = BUY side",
            "bear": "Bear = SELL side / caution",
            "side": "Side = HOLD / neutral",
            "none": "No Trend = no momentum signal",
        },
        "defaults": {
            "potions": {"min_profit_gp": _safe_int(config.get("min_potion_profit"), 250_000), "min_roi": 0.0},
            "saplings": {"min_profit_gp": _safe_int(config.get("min_sapling_profit"), 400_000), "min_roi": 0.0},
            "sets-godswords": {
                "min_profit_gp": _safe_int(((conversion_filters.get("sets") or {}).get("min_profit_k")), 0) * 1000,
                "min_roi": _safe_float(((conversion_filters.get("sets") or {}).get("min_roi")), 0.0),
            },
            "crafting": {
                "min_profit_gp": _safe_int(((conversion_filters.get("craft") or {}).get("min_profit_k")), 0) * 1000,
                "min_roi": _safe_float(((conversion_filters.get("craft") or {}).get("min_roi")), 0.0),
            },
            "high-alch": {
                "min_profit_gp": _safe_int(((conversion_filters.get("alch") or {}).get("min_profit_k")), 0) * 1000,
                "min_roi": _safe_float(((conversion_filters.get("alch") or {}).get("min_roi")), 0.0),
            },
            "herblore": {
                "min_profit_gp": _safe_int(((conversion_filters.get("herb") or {}).get("min_profit_k")), 0) * 1000,
                "min_roi": _safe_float(((conversion_filters.get("herb") or {}).get("min_roi")), 0.0),
            },
        },
        "potions": _build_intelligence_potion_rows(mapping, latest_raw, hourly_raw, six_hour_raw, day_raw, hidden_potions, now_ts, potion_share),
        "decants": _build_intelligence_potion_rows(mapping, latest_raw, hourly_raw, six_hour_raw, day_raw, hidden_potions, now_ts, potion_share, mode="decants"),
        "saplings": _build_intelligence_sapling_rows(latest_raw, hourly_raw, six_hour_raw, hidden_trees, now_ts),
        "sets_godswords": _build_intelligence_conversion_rows(mapping, latest_raw, hourly_raw, hidden_other, blocked_ids, now_ts),
        "crafting": _build_intelligence_craft_rows(mapping, latest_raw, hourly_raw, hidden_other, blocked_ids, now_ts),
        "high_alch": _build_intelligence_alch_rows(mapping, latest_raw, hourly_raw, hidden_other, blocked_ids, now_ts),
        "herblore": _build_intelligence_herb_rows(mapping, latest_raw, hourly_raw, hidden_other, blocked_ids, now_ts),
    }


@app.get("/api/v1/local/blocklist")
async def get_blocklist():
    try:
        rows = await asyncio.to_thread(_read_blocklist_rows_from_config)
        return {"status": "ok", "count": len(rows), "rows": rows}
    except Exception as exc:
        logger.warning("get_blocklist failed: %s", exc)
        return {"status": "ok", "count": 0, "rows": []}


@app.post("/api/v1/local/blocklist/manage")
async def manage_blocklist(request: Request, payload: BlocklistManagePayload, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    try:
        action = str(payload.action or "").strip().lower()
        rows = await asyncio.to_thread(_read_blocklist_rows_from_config)

        if action in {"sync", "sync_from_gui", "refresh"}:
            return {"status": "ok", "count": len(rows), "rows": rows}

        if action == "add":
            item_id = _safe_int(payload.id, 0)
            item_name = str(payload.name or "").strip()
            if item_id <= 0 or not item_name:
                raise HTTPException(status_code=400, detail="Add requires id and name")
            key_name = item_name.lower()
            exists = any(
                _safe_int(row.get("id"), 0) == item_id
                or str(row.get("name", "") or "").strip().lower() == key_name
                for row in rows
            )
            if not exists:
                rows.append({"id": item_id, "name": item_name})

        elif action == "delete":
            item_id = _safe_int(payload.id, 0)
            item_name = str(payload.name or "").strip().lower()
            rows = [
                row for row in rows
                if not (
                    (item_id > 0 and _safe_int(row.get("id"), 0) == item_id)
                    or (item_name and str(row.get("name", "") or "").strip().lower() == item_name)
                )
            ]

        elif action == "replace":
            incoming: List[Dict[str, Any]] = []
            for row in list(payload.rows or []):
                item_id = _safe_int(row.id, 0)
                item_name = str(row.name or "").strip()
                if item_id > 0 and item_name:
                    incoming.append({"id": item_id, "name": item_name})
            rows = incoming

        elif action == "clear_all":
            rows = []

        else:
            raise HTTPException(status_code=400, detail="Unsupported blocklist action")

        await asyncio.to_thread(_write_blocklist_rows_to_config, rows)
        return {"status": "ok", "count": len(rows), "rows": rows}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("manage_blocklist failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Failed to manage blocklist: {exc}")


@app.get("/api/v1/local/intelligence")
async def get_local_intelligence(world: str = "main", share: float = 10.0):
    """share: the percent of the market's traded volume the potion estimates may plan to take (1 to 100)."""
    world = _world_param(world)
    try:
        return _build_intelligence_payload(world, max(0.01, min(1.0, float(share) / 100.0)))
    except Exception as exc:
        logger.exception("get_local_intelligence failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Failed to load intelligence: {exc}")


@app.get("/api/v1/local/se-trend-feed")
async def get_se_trend_feed():
    """Return the current SE trend feed cache (built by tools/build_se_trend_feed.py)."""
    try:
        items = _load_se_trend_cache()
        file_mtime = os.path.getmtime(_SE_TREND_FEED_PATH) if os.path.exists(_SE_TREND_FEED_PATH) else 0
        return {
            "status": "ok",
            "items": len(items),
            "file_age_sec": int(time.time() - file_mtime) if file_mtime else None,
            "cache_loaded_at": int(_SE_TREND_CACHE_TS) if _SE_TREND_CACHE_TS else None,
        }
    except Exception as exc:
        logger.exception("get_se_trend_feed failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/v1/local/se-trend-feed/reload")
async def reload_se_trend_feed(api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    """Force-reload the SE trend feed from disk (bypasses TTL)."""
    global _SE_TREND_CACHE_TS
    try:
        with _SE_TREND_LOCK:
            _SE_TREND_CACHE_TS = 0.0
        items = _load_se_trend_cache()
        return {"status": "ok", "items_loaded": len(items)}
    except Exception as exc:
        logger.exception("reload_se_trend_feed failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/v1/local/intelligence/hide")
async def set_local_intelligence_hidden(request: Request, payload: IntelligenceHidePayload, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    try:
        return _set_intelligence_hidden_state(payload.category, payload.key, payload.action, payload.duration_sec)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("set_local_intelligence_hidden failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Failed updating intelligence hide state: {exc}")


@app.get("/api/v1/local/dashboard-presets")
async def get_dashboard_presets(request: Request, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    try:
        presets = _state_read(_state_scope(api_ctx), "dashboard_presets", {})
        if not isinstance(presets, dict):
            presets = {}
        return {"status": "ok", "presets": presets}
    except Exception as exc:
        logger.warning("get_dashboard_presets failed: %s", exc)
        return {"status": "ok", "presets": {}}


@app.post("/api/v1/local/dashboard-presets")
async def set_dashboard_presets(request: Request, payload: DashboardPresetsPayload, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    try:
        safe_presets: Dict[str, Dict[str, Any]] = {}
        for raw_key, raw_val in dict(payload.presets or {}).items():
            key = str(raw_key or "").strip()[:80]
            if not key or not isinstance(raw_val, dict):
                continue
            label = str(raw_val.get("label", key) or key).strip()[:120]
            filters_raw = raw_val.get("filters", {})
            filters_safe: Dict[str, str] = {}
            if isinstance(filters_raw, dict):
                for fk, fv in filters_raw.items():
                    fk_str = str(fk or "").strip()[:64]
                    if not fk_str:
                        continue
                    fv_str = str(fv or "").strip()[:64]
                    if fv_str:
                        filters_safe[fk_str] = fv_str
            safe_presets[key] = {
                "label": label,
                "filters": filters_safe,
            }

        _state_write(_state_scope(api_ctx), "dashboard_presets", safe_presets)
        return {"status": "ok", "count": len(safe_presets), "presets": safe_presets}
    except Exception as exc:
        logger.exception("set_dashboard_presets failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Failed to save dashboard presets: {exc}")


_LOCAL_GAME_UPDATES: List[Dict[str, str]] = [
    {
        "title": "GE tax updated to 2%",
        "date": "2025-05-29",
        "description": "Grand Exchange tax tuning changed expected flip math across many medium-margin items.",
        "category": "Economy",
        "link": "https://oldschool.runescape.wiki/",
        "image_url": "",
        "guid": "local-ge-tax-2025-05-29",
        "source": "RYUREX Local Feed",
    },
    {
        "title": "Leagues V launch period",
        "date": "2025-11-19",
        "description": "League launches often distort supply, attention, and cross-mode demand. Treat baseline charts with caution.",
        "category": "Leagues",
        "link": "https://oldschool.runescape.wiki/",
        "image_url": "",
        "guid": "local-leagues-v-2025-11-19",
        "source": "RYUREX Local Feed",
    },
    {
        "title": "PvM balancing patch",
        "date": "2026-01-15",
        "description": "Boss reward and gear-balance changes can quickly rotate which items behave as momentum or mean-reversion candidates.",
        "category": "PvM",
        "link": "https://oldschool.runescape.wiki/",
        "image_url": "",
        "guid": "local-pvm-balance-2026-01-15",
        "source": "RYUREX Local Feed",
    },
    {
        "title": "Skilling update cycle",
        "date": "2026-03-05",
        "description": "Skilling patches can move bulk-consumable pricing, especially around herbs, saplings, and training supplies.",
        "category": "Skilling",
        "link": "https://oldschool.runescape.wiki/",
        "image_url": "",
        "guid": "local-skilling-cycle-2026-03-05",
        "source": "RYUREX Local Feed",
    },
]
_GAME_UPDATES_CACHE_TTL_SEC = 900
_GAME_UPDATES_CACHE: Dict[str, Any] = {"expires_at": 0.0, "payload": None}
_OSRS_NEWS_RSS_URL = "https://secure.runescape.com/m=news/a=97/latest_news.rss?oldschool=true"


def _strip_html(value: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", html.unescape(str(value or "")))
    return re.sub(r"\s+", " ", clean).strip()


def _normalize_game_update_entry(entry: Dict[str, Any]) -> Dict[str, str]:
    title = str(entry.get("title") or "").strip()
    date = str(entry.get("date") or "").strip()
    description = str(entry.get("description") or "").strip()
    category = str(entry.get("category") or "OSRS Update").strip() or "OSRS Update"
    link = str(entry.get("link") or "").strip()
    image_url = str(entry.get("image_url") or "").strip()
    guid = str(entry.get("guid") or "").strip() or hashlib.sha1(f"{title}|{link}|{date}".encode("utf-8")).hexdigest()
    source = str(entry.get("source") or "Old School RuneScape").strip() or "Old School RuneScape"
    return {
        "title": title,
        "date": date,
        "description": description,
        "category": category,
        "link": link,
        "image_url": image_url,
        "guid": guid,
        "source": source,
    }


def _fetch_osrs_game_updates(limit: int = 8) -> List[Dict[str, str]]:
    response = requests.get(_OSRS_NEWS_RSS_URL, timeout=8)
    response.raise_for_status()
    root = ET.fromstring(response.content)
    updates: List[Dict[str, str]] = []
    for item in root.findall("./channel/item")[: max(1, min(limit, 24))]:
        title = html.unescape(str(item.findtext("title") or "")).strip()
        link = str(item.findtext("link") or "").strip()
        description = _strip_html(str(item.findtext("description") or ""))
        category = html.unescape(str(item.findtext("category") or "OSRS Update")).strip() or "OSRS Update"
        guid = str(item.findtext("guid") or "").strip()
        pub_date_raw = str(item.findtext("pubDate") or "").strip()
        date_label = pub_date_raw
        if pub_date_raw:
            try:
                date_label = parsedate_to_datetime(pub_date_raw).strftime("%Y-%m-%d")
            except Exception:
                date_label = pub_date_raw
        enclosure = item.find("enclosure")
        image_url = str(enclosure.get("url") or "").strip() if enclosure is not None else ""
        if not title:
            continue
        updates.append(_normalize_game_update_entry({
            "title": title,
            "date": date_label,
            "description": description,
            "category": category,
            "link": link,
            "image_url": image_url,
            "guid": guid,
            "source": "Old School RuneScape",
        }))
    return updates


_OSRS_NEWS_ARCHIVE_URL = "https://secure.runescape.com/m=news/archive?oldschool=1"
_GAME_UPDATES_ARCHIVE_TTL_SEC = 3 * 3600
_GAME_UPDATES_ARCHIVE_MONTHS = 13
_GAME_UPDATES_ARCHIVE_CACHE: Dict[str, Any] = {"expires_at": 0.0, "updates": []}
_GAME_UPDATES_ARCHIVE_LOCK = threading.Lock()
_GAME_UPDATES_MAX_LIMIT = 400
_NEWS_ARTICLE_RE = re.compile(r"<article class='news-list-article'>(.*?)</article>", re.S)


def _news_link_key(link: str) -> str:
    """Link without query string / trailing slash, used to merge the RSS and archive copies of one article.

    The RSS feed links ``/m=news/a=97/<slug>`` while the archive page links ``/m=news/<slug>`` for the same article,
    so the ``a=<number>`` segment is dropped too; otherwise every article showed up twice.
    """
    base = str(link or "").split("?", 1)[0].rstrip("/").lower()
    return re.sub(r"/a=\d+(?=/)", "", base)


def _parse_osrs_archive_page(page_html: str) -> List[Dict[str, str]]:
    entries: List[Dict[str, str]] = []
    for block in _NEWS_ARTICLE_RE.findall(page_html):
        title_match = re.search(r"class='news-list-article__title-link' href='([^']*)'>(.*?)</a>", block, re.S)
        date_match = re.search(r"datetime='(\d{4}-\d{2}-\d{2})'", block)
        if not title_match or not date_match:
            continue
        link = html.unescape(title_match.group(1)).strip()
        category_match = re.search(r"class='news-list-article__category'>(.*?)</span>", block, re.S)
        image_match = re.search(r"<img class='news-list-article__figure-img' src='([^']*)'", block)
        summary_match = re.search(r"class='news-list-article__summary'>(.*?)</p>", block, re.S)
        summary = re.sub(r"<a [^>]*read-more[^>]*>.*?</a>", " ", summary_match.group(1), flags=re.S) if summary_match else ""
        summary = _strip_html(summary).replace("\ufffd", "").strip()
        entries.append(_normalize_game_update_entry({
            "title": _strip_html(title_match.group(2)),
            "date": date_match.group(1),
            "description": summary,
            "category": _strip_html(category_match.group(1)) if category_match else "OSRS Update",
            "link": link,
            "image_url": html.unescape(image_match.group(1)).strip() if image_match else "",
            "guid": link,
            "source": "Old School RuneScape",
        }))
    return entries


def _fetch_osrs_archive_month(year: int, month: int) -> List[Dict[str, str]]:
    """All news posts of one month from the official archive (10 per page, follows the Next link)."""
    entries: List[Dict[str, str]] = []
    for page in range(1, 6):
        url = f"{_OSRS_NEWS_ARCHIVE_URL}&year={year}&month={month}&page={page}"
        try:
            response = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0 (RYUREX news archive)"})
            if response.status_code == 404:
                break  # past the last page of this month
            response.raise_for_status()
        except Exception as exc:
            logger.warning("osrs news archive %s-%02d page %s failed: %s", year, month, page, exc)
            break
        page_html = response.content.decode("utf-8", errors="replace")
        entries.extend(_parse_osrs_archive_page(page_html))
        if "news-archive-next" not in page_html:
            break
    return entries


def _get_osrs_news_archive() -> List[Dict[str, str]]:
    """About 13 months of official OSRS news. Fetched month by month in parallel and cached for a few hours."""
    now = time.time()
    with _GAME_UPDATES_ARCHIVE_LOCK:
        if now < float(_GAME_UPDATES_ARCHIVE_CACHE.get("expires_at") or 0):
            return list(_GAME_UPDATES_ARCHIVE_CACHE.get("updates") or [])
        today = time.gmtime(now)
        months: List[Any] = []
        year, month = today.tm_year, today.tm_mon
        for _ in range(_GAME_UPDATES_ARCHIVE_MONTHS):
            months.append((year, month))
            month -= 1
            if month == 0:
                year, month = year - 1, 12
        merged: List[Dict[str, str]] = []
        try:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=5) as pool:
                for month_entries in pool.map(lambda ym: _fetch_osrs_archive_month(ym[0], ym[1]), months):
                    merged.extend(month_entries)
        except Exception as exc:
            logger.warning("osrs news archive fetch failed: %s", exc)
        if merged:
            _GAME_UPDATES_ARCHIVE_CACHE["updates"] = merged
            _GAME_UPDATES_ARCHIVE_CACHE["expires_at"] = now + _GAME_UPDATES_ARCHIVE_TTL_SEC
        else:
            # Keep serving the previous copy (if any) and retry soon.
            _GAME_UPDATES_ARCHIVE_CACHE["expires_at"] = now + 120
        return list(_GAME_UPDATES_ARCHIVE_CACHE.get("updates") or [])


def _merge_game_updates(primary: List[Dict[str, str]], extra: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """RSS entries first (richer text), archive entries fill the rest; newest first, one row per article."""
    seen: set = set()
    merged: List[Dict[str, str]] = []
    for entry in list(primary) + list(extra):
        key = _news_link_key(entry.get("link", "")) or f"{entry.get('title', '')}|{entry.get('date', '')}"
        if key in seen:
            continue
        seen.add(key)
        merged.append(entry)
    merged.sort(key=lambda e: str(e.get("date") or ""), reverse=True)
    return merged


def _get_local_game_updates_payload(limit: int = 8) -> Dict[str, Any]:
    safe_limit = max(1, min(int(limit or 8), _GAME_UPDATES_MAX_LIMIT))
    now = time.time()
    cached = _GAME_UPDATES_CACHE.get("payload")
    if cached and now < float(_GAME_UPDATES_CACHE.get("expires_at") or 0):
        return {
            **cached,
            "updates": list(cached.get("updates") or [])[:safe_limit],
        }

    updates = [_normalize_game_update_entry(entry) for entry in _LOCAL_GAME_UPDATES]
    fetched_live = False
    source = "RYUREX Local Feed"
    try:
        live_updates = _fetch_osrs_game_updates(limit=24)
        if live_updates:
            updates = live_updates
            fetched_live = True
            source = "Old School RuneScape RSS"
    except Exception as exc:
        logger.warning("local_game_updates rss fallback: %s", exc)

    # The RSS feed only carries the latest ~20 posts; the official archive adds roughly a year of older ones.
    try:
        archive = _get_osrs_news_archive()
        if archive:
            updates = _merge_game_updates(updates if fetched_live else [], archive)
            fetched_live = True
            source = "Old School RuneScape RSS + news archive"
    except Exception as exc:
        logger.warning("local_game_updates archive merge failed: %s", exc)

    payload = {
        "updates": updates[:_GAME_UPDATES_MAX_LIMIT],
        "updated_at": int(now),
        "fetched_live": fetched_live,
        "source": source,
    }
    _GAME_UPDATES_CACHE["payload"] = payload
    _GAME_UPDATES_CACHE["expires_at"] = now + _GAME_UPDATES_CACHE_TTL_SEC
    return {**payload, "updates": payload["updates"][:safe_limit]}


@app.get("/api/v1/local/game-updates")
async def local_game_updates(request: Request, limit: int = 8, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    payload = _get_local_game_updates_payload(limit=limit)
    return {"status": "ok", **payload}

@app.post("/api/v1/local/favorites")
async def set_favorites(request: Request, payload: FavoritesUpdatePayload, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    """Overwrite the favorites list in config from the web LP panel names list."""
    try:
        # Resolve names → ids where possible from wiki mapping
        name_to_id: Dict[str, int] = {}
        try:
            client = getattr(app.state, "wiki_client", None)
            if client:
                mapping_df = client.get_mapping()
                if mapping_df is not None and not mapping_df.empty:
                    for iid, row in mapping_df.iterrows():
                        n = str(row.get("name", "") or "").strip()
                        if n:
                            name_to_id[n.lower()] = int(iid)
        except Exception as exc:
            logger.debug("set_favorites name/id mapping fallback: %s", exc)
        fav_list = []
        for name in payload.favorites:
            name = str(name or "").strip()
            if not name:
                continue
            iid = name_to_id.get(name.lower(), 0)
            fav_list.append({"id": iid, "name": name})
        scope = _state_scope(api_ctx)
        if scope and _head_profile_bridge.head_db_path():
            _plugin_write_favorites(scope, [row["name"] for row in fav_list])
            return {"success": True, "count": len(fav_list)}
        _state_write(scope, "favorites", fav_list)
        return {"success": True, "count": len(fav_list)}
    except Exception as exc:
        logger.exception("set_favorites failed: %s", exc)
        return {"success": False, "error": str(exc)}


def _alerts_read(api_ctx: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Item alerts of this user. Keyed users read the head store (shared with web and plugin); the local owner keeps
    the legacy state file."""
    scope = _state_scope(api_ctx)
    head_db = _head_profile_bridge.head_db_path()
    if scope and head_db:
        return _head_profile_bridge.load_alerts(_head_profile_bridge.engine_scope_to_head_scope(scope), head_db)
    alerts = _state_read(scope, "item_alerts", [])
    return [a for a in alerts if isinstance(a, dict)] if isinstance(alerts, list) else []


def _alerts_write(api_ctx: Optional[Dict[str, Any]], alerts: List[Dict[str, Any]], origin: str) -> List[Dict[str, Any]]:
    scope = _state_scope(api_ctx)
    head_db = _head_profile_bridge.head_db_path()
    if scope and head_db:
        return _head_profile_bridge.save_alerts(_head_profile_bridge.engine_scope_to_head_scope(scope), head_db,
                                                alerts, origin=origin)
    _state_write(scope, "item_alerts", alerts)
    return alerts


def _alert_limit_context(api_ctx: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Role name and unlimited flag for the calling user. Owner and moderator are unlimited; so is the local
    open/bypass context (role owner). The role name is only shown."""
    ctx = api_ctx or {}
    role = str(ctx.get("role") or "")
    unlimited = role in (UserRole.OWNER, UserRole.MODERATOR) or bool(ctx.get("unlimited"))
    scope = str(ctx.get("user_scope") or "")
    stored = None
    if scope:
        try:
            stored = _user_roles.get_role(scope)
        except Exception as exc:
            logger.warning("alert limit role lookup failed for %s: %s", scope, exc)
    role_name = str(stored.get("name") if stored else "") or ""
    return {"unlimited": unlimited, "role_name": role_name}


def _alert_change_error(api_ctx: Optional[Dict[str, Any]], existing: List[Dict[str, Any]],
                        incoming: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    lim = _alert_limit_context(api_ctx)
    return _tier_limits.check_alert_change(unlimited=lim["unlimited"],
                                           existing=existing, incoming=incoming)


def _plugin_alert_gate(api_ctx: Dict[str, Any], before: List[Dict[str, Any]], after: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Called by the plugin lists route with the plugin's alive alerts before and after a merge. The other alerts of the
    user (web, desktop) are counted with them so every client shares one cap."""
    try:
        others = [a for a in _alerts_read(api_ctx) if not str(a.get("id") or "").startswith("plugin-")]
    except Exception as exc:
        logger.warning("plugin alert gate: read failed, not blocking: %s", exc)
        others = []
    return _alert_change_error(api_ctx, others + before, others + after)


_ALERT_OPS = {
    "<=": lambda a, b: a <= b, "<": lambda a, b: a < b,
    ">=": lambda a, b: a >= b, ">": lambda a, b: a > b,
}


def _alert_conditions_met(conditions: List[Dict[str, Any]], values: Dict[str, int]) -> bool:
    """All conditions must hold. Unknown fields or operators never trigger (fail quiet, not noisy)."""
    for cond in conditions:
        field = str(cond.get("field") or "").strip().lower()
        op = _ALERT_OPS.get(str(cond.get("op") or "").strip())
        if field not in values or op is None:
            return False
        try:
            target = float(cond.get("value") or 0)
        except Exception:
            return False
        if values[field] <= 0 or not op(values[field], target):
            return False
    return True


@app.get("/api/v1/local/item-alerts")
async def get_item_alerts(request: Request, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    try:
        return {"status": "ok", "alerts": _alerts_read(api_ctx)}
    except Exception as exc:
        # Never report an empty list on a read error: a client would save it back and wipe the alerts.
        logger.warning("get_item_alerts failed: %s", exc)
        raise HTTPException(status_code=503, detail="Alerts are temporarily unavailable")


@app.post("/api/v1/local/item-alerts")
async def set_item_alerts(request: Request, payload: ItemAlertsUpdatePayload, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    try:
        try:
            existing = _alerts_read(api_ctx)
        except Exception as exc:
            logger.warning("set_item_alerts: read failed, refusing to overwrite: %s", exc)
            raise HTTPException(status_code=503, detail="Alerts are temporarily unavailable")
        by_id = {str(a.get("id") or ""): a for a in existing}
        # Alerts the plugin owns (``plugin-<item>``) are kept; the plugin manages them through /api/v1/plugin/lists.
        safe_alerts: List[Dict[str, Any]] = [a for a in existing if str(a.get("id") or "").startswith("plugin-")]
        plugin_ids = {str(a.get("id")) for a in safe_alerts}
        for raw in list(payload.alerts or [])[:500]:
            item_name = str(raw.item_name or "").strip()
            if not item_name:
                continue
            alert_id = (str(raw.id or "").strip() or f"{item_name.lower().replace(' ', '-')}-{int(time.time())}")[:120]
            if alert_id in plugin_ids:
                continue
            merged = dict(by_id.get(alert_id) or {})       # keep fields this client does not know (conditions, hits)
            merged.update(
                {
                    "id": alert_id,
                    "item_id": int(raw.item_id or 0),
                    "item_name": item_name[:120],
                    "name": item_name[:120],
                    "min_profit_gp": max(0, int(raw.min_profit_gp or 0)),
                    "min_margin_gp": max(0, int(raw.min_margin_gp or 0)),
                    "enabled": bool(raw.enabled),
                    "updated_at": int(time.time()),
                }
            )
            safe_alerts.append(merged)

        limit_error = _alert_change_error(api_ctx, existing, safe_alerts)
        if limit_error:
            raise HTTPException(status_code=403, detail=limit_error)

        stored = _alerts_write(api_ctx, safe_alerts, "engine-item-alerts")
        return {"status": "ok", "count": len(stored), "alerts": stored}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("set_item_alerts failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Failed to save item alerts: {exc}")


@app.get("/api/v1/local/me/limits")
async def get_my_limits(request: Request, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    """What this user's Discord role allows: API rate, alert cap, usable alert condition fields."""
    lim = _alert_limit_context(api_ctx)
    unlimited = lim["unlimited"]
    try:
        used = len(_alerts_read(api_ctx))
    except Exception as exc:
        logger.warning("get_my_limits: alert count failed: %s", exc)
        used = 0
    fields = _tier_limits.allowed_fields(unlimited)
    return {
        "status": "ok",
        "tier": "unlimited" if unlimited else "verified",
        "role_name": lim["role_name"] or ("Owner" if unlimited else "Verified"),
        "label": "Unlimited" if unlimited else "Verified",
        "rpm": int(api_ctx.get("rate_limit_rpm") or 0),
        "heavy_rpm": int(api_ctx.get("heavy_rate_limit_rpm") or 0),
        "max_alerts": _tier_limits.max_alerts(unlimited),
        "alerts_used": used,
        "allowed_condition_fields": None if fields is None else list(fields),
    }


@app.get("/api/v1/local/item-alerts/check")
async def check_item_alerts(request: Request, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    try:
        alerts = _alerts_read(api_ctx)

        client = getattr(app.state, "wiki_client", None)
        if client is None:
            return {"status": "ok", "triggered": [], "alerts": alerts}

        latest_df = client.get_latest()
        mapping_df = client.get_mapping()
        if latest_df is None or latest_df.empty or mapping_df is None or mapping_df.empty:
            return {"status": "ok", "triggered": [], "alerts": alerts}

        name_index: Dict[str, int] = {}
        limit_index: Dict[int, int] = {}
        for iid, row in mapping_df.iterrows():
            item_name = str(row.get("name", "") or "").strip()
            if item_name:
                name_index[item_name.lower()] = int(iid)
            limit_index[int(iid)] = int(row.get("limit", 0) or 0)

        triggered: List[Dict[str, Any]] = []
        now_ts = int(time.time())
        for alert in alerts:
            if not isinstance(alert, dict) or not bool(alert.get("enabled", True)):
                continue
            item_name = str(alert.get("item_name", "") or alert.get("name", "") or "").strip()
            item_id = int(alert.get("item_id", 0) or 0)
            if item_id <= 0 and item_name:
                item_id = int(name_index.get(item_name.lower(), 0) or 0)
            if item_id <= 0 or item_id not in latest_df.index:
                continue

            latest_row = latest_df.loc[item_id]
            buy_price = int(latest_row.get("low", 0) or 0)
            sell_price = int(latest_row.get("high", 0) or 0)
            margin_gp = max(0, sell_price - buy_price)
            limit_gp = max(0, int(limit_index.get(item_id, 0) or 0))
            potential_profit = margin_gp * limit_gp

            conditions = [c for c in (alert.get("conditions") or []) if isinstance(c, dict)]
            if conditions:
                values = {"buy": buy_price, "sell": sell_price, "margin": margin_gp, "profit": potential_profit}
                if not _alert_conditions_met(conditions, values):
                    continue
            else:
                min_profit = int(alert.get("min_profit_gp", 0) or 0)
                min_margin = int(alert.get("min_margin_gp", 0) or 0)
                if potential_profit < min_profit or margin_gp < min_margin:
                    continue

            triggered.append(
                {
                    "id": str(alert.get("id", "") or ""),
                    "item_id": item_id,
                    "item_name": item_name,
                    "buy_price": buy_price,
                    "sell_price": sell_price,
                    "margin_gp": margin_gp,
                    "potential_profit": potential_profit,
                    "triggered_at": now_ts,
                }
            )

        return {"status": "ok", "triggered": triggered, "alerts": alerts}
    except Exception as exc:
        logger.exception("check_item_alerts failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Failed to check alerts: {exc}")


def _plugin_mirror_alerts(user_scope: str, alive: List[Dict[str, Any]]) -> None:
    """Make the plugin's live alerts part of the head alert list (ids ``plugin-<item>``), so web and GUI show and
    check them. Alerts from other clients are kept untouched."""
    head_db = _head_profile_bridge.head_db_path()
    if not head_db:
        return
    head_scope = _head_profile_bridge.engine_scope_to_head_scope(user_scope)
    current = _head_profile_bridge.load_alerts(head_scope, head_db)
    kept = [a for a in current if not str(a.get("id") or "").startswith("plugin-")]
    plugin_rows: List[Dict[str, Any]] = []
    for it in alive:
        cond = _PLUGIN_ALERT_CONDITION.get(str(it.get("kind") or ""))
        item_id = int(it.get("id") or 0)
        if cond is None or item_id <= 0:
            continue
        name = str(it.get("name") or "").strip() or f"Item {item_id}"
        plugin_rows.append({
            "id": f"plugin-{item_id}", "item_id": item_id, "item_name": name, "name": name,
            "conditions": [{"field": cond[0], "op": cond[1], "value": int(it.get("value") or 0)}],
            "enabled": True, "updated_at": int(it.get("updated") or 0),
        })
    old_plugin = [a for a in current if str(a.get("id") or "").startswith("plugin-")]
    if _alert_signature(old_plugin) == _alert_signature(plugin_rows):
        return
    _head_profile_bridge.save_alerts(head_scope, head_db, kept + plugin_rows, origin="engine-plugin-alerts")


_PLUGIN_ALERT_CONDITION = {"buy_below": ("buy", "<="), "sell_above": ("sell", ">="), "margin_above": ("margin", ">=")}


def _alert_signature(rows: List[Dict[str, Any]]) -> List[Any]:
    return sorted(
        (str(r.get("id")), json.dumps(r.get("conditions") or [], sort_keys=True), int(r.get("updated_at") or 0))
        for r in rows
    )


# ── App config read/write ────────────────────────────────────────────────────

_CONFIG_EXPOSED_KEYS = [
    "remote_api_base_url", "api_connection_enabled", "collect_ts_enabled",
    "discord_enabled", "dump_alert_channel_id", "discord_price_alerts",
    "notify_potions", "potions_value", "notify_saplings", "saplings_value",
    "conversion_alert_cooldown", "min_profit", "min_roi", "bank_gp",
]


@app.get("/api/v1/local/config")
async def get_local_config(request: Request, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    scope = _state_scope(api_ctx)
    if scope is not None:
        # Keyed request: only this user's own trading/alert settings, never the server's global config.
        mine = _state_read(scope, "user_config", {})
        mine = mine if isinstance(mine, dict) else {}
        return {"config": {k: mine[k] for k in _USER_CONFIG_KEYS if k in mine}}
    cfg = _load_local_config()
    return {"config": {k: cfg[k] for k in _CONFIG_EXPOSED_KEYS if k in cfg}}


@app.post("/api/v1/local/config")
async def save_local_config(request: Request, payload: ConfigUpdatePayload, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    try:
        scope = _state_scope(api_ctx)
        if scope is not None:
            mine = _state_read(scope, "user_config", {})
            mine = dict(mine) if isinstance(mine, dict) else {}
            mine.update({k: v for k, v in payload.model_dump().items() if v is not None and k in _USER_CONFIG_KEYS})
            _state_write(scope, "user_config", mine)
            return {"status": "ok", "config": {k: mine[k] for k in _USER_CONFIG_KEYS if k in mine}}
        cfg = _load_local_config_for_update()
        update = {k: v for k, v in payload.model_dump().items() if v is not None}
        cfg.update(update)
        _save_local_config(cfg)
        return {"status": "ok", "config": {k: cfg[k] for k in _CONFIG_EXPOSED_KEYS if k in cfg}}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("save_local_config failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Failed to save config: {exc}")


# ── Market intel signals ─────────────────────────────────────────────────────

def _load_market_intel_signals(scope: Optional[str] = None) -> List[Dict[str, Any]]:
    signals = _state_read(scope, "market_intel_signals", [])
    return signals if isinstance(signals, list) else []


def _save_market_intel_signals(signals: List[Dict[str, Any]], scope: Optional[str] = None) -> None:
    _state_write(scope, "market_intel_signals", signals)


@app.get("/api/v1/local/market-intel")
async def get_market_intel(request: Request, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    try:
        signals = _load_market_intel_signals(_state_scope(api_ctx))
        client = getattr(app.state, "wiki_client", None)
        price_index: Dict[int, int] = {}
        if client is not None:
            try:
                latest_df = client.get_latest()
                if latest_df is not None and not latest_df.empty:
                    for iid, row in latest_df.iterrows():
                        mid = (int(row.get("avgHighPrice") or 0) + int(row.get("avgLowPrice") or 0)) // 2
                        if mid > 0:
                            price_index[int(iid)] = mid
            except Exception:
                pass
        enriched = []
        for sig in signals:
            if not isinstance(sig, dict):
                continue
            item_id = int(sig.get("item_id") or 0)
            enriched.append({**sig, "current_price": price_index.get(item_id, 0)})
        return {"status": "ok", "signals": enriched}
    except Exception as exc:
        logger.warning("get_market_intel failed: %s", exc)
        return {"status": "ok", "signals": []}


@app.post("/api/v1/local/market-intel")
async def create_market_intel_signal(request: Request, payload: MarketIntelSignalPayload, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    try:
        scope = _state_scope(api_ctx)
        signals = _load_market_intel_signals(scope)
        next_id = max((int(s.get("id") or 0) for s in signals if isinstance(s, dict)), default=0) + 1
        now_ts = int(time.time())
        new_sig: Dict[str, Any] = {
            "id": next_id,
            "item_id": int(payload.item_id or 0),
            "item_name": str(payload.item_name or "").strip()[:120],
            "signal_type": str(payload.signal_type or "").strip()[:80],
            "direction": str(payload.direction or "long").strip()[:20],
            "confidence": str(payload.confidence or "medium").strip()[:20],
            "entry_price": float(payload.entry_price or 0),
            "current_price": 0,
            "target_price": float(payload.target_price or 0),
            "notes": str(payload.notes or "").strip()[:500],
            "created_at": now_ts,
            "updated_at": now_ts,
        }
        signals.append(new_sig)
        _save_market_intel_signals(signals, scope)
        return {"status": "ok", "signal": new_sig, "signals": signals}
    except Exception as exc:
        logger.exception("create_market_intel_signal failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Failed to create signal: {exc}")


@app.delete("/api/v1/local/market-intel/{signal_id}")
async def delete_market_intel_signal(signal_id: int, request: Request, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    try:
        scope = _state_scope(api_ctx)
        signals = _load_market_intel_signals(scope)
        signals = [s for s in signals if isinstance(s, dict) and int(s.get("id") or 0) != signal_id]
        _save_market_intel_signals(signals, scope)
        return {"status": "ok", "signals": signals}
    except Exception as exc:
        logger.exception("delete_market_intel_signal failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Failed to delete signal: {exc}")


@app.get("/api/v1/local/pnl-summary")
async def local_pnl_summary(request: Request, api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    try:
        rows = _db_fetchall(
            "SELECT status, COALESCE(SUM(est_profit),0) AS est_profit, COUNT(*) FROM flips GROUP BY status"
        )
        summary = {
            "open": {"count": 0, "profit_gp": 0},
            "closed": {"count": 0, "profit_gp": 0},
            "all": {"count": 0, "profit_gp": 0},
        }
        for status, est_profit, count in rows:
            key = str(status or "").strip().lower() or "open"
            if key not in summary:
                summary[key] = {"count": 0, "profit_gp": 0}
            summary[key]["count"] = int(count or 0)
            summary[key]["profit_gp"] = int(est_profit or 0)
            summary["all"]["count"] += int(count or 0)
            summary["all"]["profit_gp"] += int(est_profit or 0)
        return {"status": "ok", "summary": summary, "generated_at": int(time.time())}
    except Exception as exc:
        logger.exception("local_pnl_summary failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Failed to load pnl summary: {exc}")


# ── Item List (search autocomplete for item pages) ──────────────────────

@app.get("/api/v1/local/item-list")
async def local_item_list():
    """Returns a flat list of all known items (from wiki mapping + local snapshots) for search autocomplete."""
    return await asyncio.to_thread(_build_item_list)


@app.get("/api/v1/local/chart-validation")
async def local_chart_validation(
    item_id: int = 0,
    item_name: str = "",
    timeframes: str = "5m,1h,6h,24h,1wk,1mo,5mo,1y",
    limit_items: int = 250,
    status_filter: str = "warning,error",
):
    requested_timeframes = [
        _safe_timestep(part)
        for part in str(timeframes or "").split(",")
        if str(part or "").strip()
    ]
    if not requested_timeframes:
        requested_timeframes = ["5m", "1h", "6h", "24h", "1wk", "1mo", "5mo", "1y"]
    requested_timeframes = list(dict.fromkeys(requested_timeframes))

    requested_statuses = {
        str(part or "").strip().lower()
        for part in str(status_filter or "warning,error").split(",")
        if str(part or "").strip()
    }
    if not requested_statuses:
        requested_statuses = {"warning", "error"}

    items_payload = await local_item_list()
    all_items = items_payload.get("items", []) if isinstance(items_payload, dict) else []

    selected_items: List[Dict[str, Any]] = []
    if int(item_id or 0) > 0:
        selected_items = [item for item in all_items if int(item.get("item_id", 0) or 0) == int(item_id)]
    elif str(item_name or "").strip():
        needle = str(item_name or "").strip().lower()
        selected_items = [item for item in all_items if str(item.get("name", "") or "").strip().lower() == needle]
    else:
        selected_items = all_items[: max(1, min(int(limit_items or 250), 2000))]

    results: List[Dict[str, Any]] = []
    summary = {
        "items_scanned": 0,
        "timeframes_scanned": 0,
        "ok": 0,
        "warning": 0,
        "error": 0,
    }

    for item in selected_items:
        iid = int(item.get("item_id", 0) or 0)
        name = str(item.get("name", "") or "").strip()
        if iid <= 0 or not name:
            continue

        item_result = {
            "item_id": iid,
            "item_name": name,
            "timeframes": [],
        }

        for ts_mapped in requested_timeframes:
            payload = await local_charts(item_id=iid, item_name=name, timestep=ts_mapped)
            timeframe_spec = payload.get("timeframe_spec", {}) if isinstance(payload, dict) else {}
            item_series = payload.get("item_series", []) if isinstance(payload, dict) else []
            target_points = int(timeframe_spec.get("target_points", 0) or 0)
            validation = _validate_item_chart_series(item_series, ts_mapped, target_points=target_points)
            summary[validation["status"]] += 1
            summary["timeframes_scanned"] += 1
            if validation["status"] in requested_statuses:
                item_result["timeframes"].append({
                    "timeframe": ts_mapped,
                    "timeframe_spec": timeframe_spec,
                    "validation": validation,
                })

        summary["items_scanned"] += 1
        if item_result["timeframes"]:
            results.append(item_result)

    return {
        "count": len(results),
        "requested_timeframes": requested_timeframes,
        "status_filter": sorted(requested_statuses),
        "summary": summary,
        "results": results,
    }


# The analytics scan reads ~400 price series and scores them: 8-30 s of work that gives the same answer for a
# couple of minutes. Cache the result per parameter set, serve a slightly old one instantly while a fresh scan runs
# in the background, and let concurrent callers share one scan instead of each starting their own.
_ANALYTICS_FRESH_SEC = 120
_ANALYTICS_STALE_SEC = 30 * 60
_ANALYTICS_CACHE_MAX = 32
_analytics_cache: Dict[Tuple[Any, ...], Dict[str, Any]] = {}
_analytics_inflight: Dict[Tuple[Any, ...], "asyncio.Task[Dict[str, Any]]"] = {}


def _analytics_task_done(key: Tuple[Any, ...], task: "asyncio.Task[Dict[str, Any]]") -> None:
    _analytics_inflight.pop(key, None)
    if task.cancelled():
        return
    error = task.exception()  # retrieving it also marks it handled, so a failed background refresh is not logged twice
    if error is not None:
        logger.warning("analytics refresh failed: %s", error)
        return
    _analytics_cache[key] = {"at": time.time(), "value": task.result()}
    while len(_analytics_cache) > _ANALYTICS_CACHE_MAX:
        _analytics_cache.pop(min(_analytics_cache, key=lambda k: _analytics_cache[k]["at"]))


async def _analytics_cached(key: Tuple[Any, ...], compute: Any) -> Dict[str, Any]:
    now = time.time()
    entry = _analytics_cache.get(key)
    age = (now - entry["at"]) if entry else None
    if entry is not None and age is not None and age < _ANALYTICS_FRESH_SEC:
        return entry["value"]
    task = _analytics_inflight.get(key)
    if task is None:
        task = asyncio.create_task(compute())
        _analytics_inflight[key] = task
        task.add_done_callback(lambda finished, k=key: _analytics_task_done(k, finished))
    if entry is not None and age is not None and age < _ANALYTICS_STALE_SEC:
        return entry["value"]
    try:
        # shield: a caller that gives up (browser timeout) must not cancel the scan the others are waiting on
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        raise
    except Exception:
        if entry is not None:
            return entry["value"]  # the market data source hiccuped; an old answer beats a 500
        raise


@app.get("/api/v1/local/gui/analytics")
async def local_gui_analytics(
    capital: int = 50_000_000,
    top_n: int = 15,
    scan_all_items: bool = False,
    world: str = "main",
    api_ctx: Dict[str, Any] = Depends(_require_api_access),
):
    world = _world_param(world)
    try:
        client = getattr(app.state, "wiki_client", None) if world == "main" else _wiki_cache_client(world)
        if client is None:
            raise HTTPException(status_code=503, detail="Wiki client not initialized")

        blocklist_rows = _read_blocklist_rows_from_config()
        blocked_ids = {
            _safe_int(row.get("id"), 0)
            for row in blocklist_rows
            if isinstance(row, dict) and _safe_int(row.get("id"), 0) > 0
        }
        top_n = max(1, min(_safe_int(top_n, 15), 100))
        capital = max(1_000_000, _safe_int(capital, 50_000_000))
        scan_all = bool(scan_all_items)

        async def compute() -> Dict[str, Any]:
            mapping_df = await asyncio.to_thread(client.get_mapping)
            latest_df = await asyncio.to_thread(client.get_latest)
            agg_df = await asyncio.to_thread(client.get_aggregate, "1h")
            results = await asyncio.to_thread(
                run_full_scan,
                capital,
                mapping_df,
                latest_df,
                agg_df,
                client,
                top_n,
                blocked_ids,
                None,
                0 if scan_all else None,
                0 if scan_all else None,
            )
            clean_results = _normalize_analytics_rows(list(results or []))
            return {
                "status": "ok",
                "items": clean_results,
                "count": len(clean_results),
                "generated_at": int(time.time()),
            }

        cache_key = (capital, top_n, scan_all, tuple(sorted(blocked_ids))) + ((world,) if world != "main" else ())  # HCW: own cache entry
        payload = await _analytics_cached(cache_key, compute)
        _log_api_usage(
            api_ctx.get("key_id", "unknown"),
            "/api/v1/local/gui/analytics",
            "GET",
            api_ctx.get("client_ip", ""),
            "ok",
            f"rows={payload.get('count', 0)}",
        )
        return payload
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("local_gui_analytics failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Failed to load analytics: {exc}")


def _plugin_slot_feed(request: Optional[Request], api_ctx: Dict[str, Any], character: str) -> tuple[Optional[Dict[str, Any]], str]:
    """The Ryurex plugin's own slot picture, read straight from the account's store (no desktop app needed).

    Order: the caller's own account; then, only for a loopback request that did not come through a proxy (the
    single-user desktop/dev setup), the account that synced most recently. Never another user's data on a shared
    server. Returns (feed or None, source). None means the plugin has sent nothing; the caller then reads the
    plugin snapshot the desktop app staged, and nothing else.
    """
    try:
        from app.backend.srv import plugin_routes as _pr
    except ImportError:  # flat import layout
        _pr = importlib.import_module("plugin_routes")
    scope = str(api_ctx.get("user_scope") or api_ctx.get("key_id") or "").strip()
    feed = _pr.read_slot_feed(_user_db_path, scope, character)
    if feed is not None:
        return feed, "ryurex-plugin"
    if request is None:
        return None, "ryurex-plugin-staged"
    host = request.client.host if request.client else ""
    proxied = any(h in request.headers for h in ("x-forwarded-for", "x-real-ip", "forwarded", "x-forwarded-host"))
    if host in {"127.0.0.1", "::1", "localhost"} and not proxied:
        latest = _pr.latest_slot_scope(_user_db_path)
        if latest:
            feed = _pr.read_slot_feed(_user_db_path, latest, character)
            if feed is not None:
                return feed, "ryurex-plugin"
    return None, "ryurex-plugin-staged"


@app.get("/api/v1/local/gui/slot-advisor")
async def local_gui_slot_advisor(
    character: str = "",
    world: str = "main",
    api_ctx: Dict[str, Any] = Depends(_require_api_access),
    request: Request = None,  # type: ignore[assignment]  # injected by FastAPI; None when called directly (tests)
):
    try:
        if _slot_current_offers is None or _analyze_offers is None:
            raise HTTPException(status_code=503, detail="Slot advisor module unavailable")
        world = _world_param(world)
        client = getattr(app.state, "wiki_client", None) if world == "main" else _wiki_cache_client(world)
        if client is None:
            raise HTTPException(status_code=503, detail="Wiki client not initialized")

        character_name = str(character or "").strip() or None
        if world != "main" and character_name and not character_name.endswith("__hc"):
            character_name += "__hc"  # HCW: Hardcore slots are stored under "<account>__hc"
        feed, source = await asyncio.to_thread(_plugin_slot_feed, request, api_ctx, character_name or "")
        offers = await asyncio.to_thread(_slot_current_offers, character_name, feed)
        for offer in offers:  # the tax depends on the name
            if not offer["item_name"] or offer["item_name"] == f"item#{offer['item_id']}":
                offer["item_name"] = _plugin_item_name(offer["item_id"])
        latest_df = None
        for attempt in range(2):
            try:
                latest_df = await asyncio.to_thread(client.get_latest)
                break
            except Exception as wiki_exc:
                logger.warning("slot advisor wiki latest fetch failed (attempt %s/2): %s", attempt + 1, wiki_exc)
                if attempt == 0:
                    reset = getattr(client, "reset_session", None)
                    if callable(reset):
                        await asyncio.to_thread(reset)
        latest_payload = latest_df.to_dict(orient="index") if latest_df is not None and not latest_df.empty else {}
        latest_prices = {int(k): dict(v) for k, v in latest_payload.items()}
        actions = await asyncio.to_thread(_analyze_offers, offers, latest_prices)
        free_slots = await asyncio.to_thread(_slot_free_slots, character_name, feed) if _slot_free_slots is not None else 0
        action_rows = [vars(action) for action in actions]
        _log_api_usage(
            api_ctx.get("key_id", "unknown"),
            "/api/v1/local/gui/slot-advisor",
            "GET",
            api_ctx.get("client_ip", ""),
            "ok",
            f"rows={len(action_rows)}",
        )
        return {
            "status": "ok",
            "character": character_name or (feed or {}).get("accountName", "") or "",
            "source": source,
            "synced_at": int((feed or {}).get("saved_at", 0) or 0),
            "offers": _json_safe(action_rows),
            "count": len(action_rows),
            "free_slots": int(free_slots or 0),
            "generated_at": int(time.time()),
        }
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("local_gui_slot_advisor failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Failed to load slot advisor: {exc}")


@app.get("/api/v1/local/gui/snipe")
async def local_gui_snipe(
    min_price: int = 200_000,
    max_price: Optional[int] = None,
    max_vol_hr: float = 50.0,
    min_hours_ago: float = 0.0,
    top_n: int = 200,
    world: str = "main",
    api_ctx: Dict[str, Any] = Depends(_require_api_access),
):
    try:
        if _compute_snipe_candidates is None:
            raise HTTPException(status_code=503, detail="Snipe module unavailable")
        world = _world_param(world)
        client = getattr(app.state, "wiki_client", None) if world == "main" else _wiki_cache_client(world)
        if client is None:
            raise HTTPException(status_code=503, detail="Wiki client not initialized")

        mapping_df = await asyncio.to_thread(client.get_mapping)
        latest_df = await asyncio.to_thread(client.get_latest)
        agg_df = await asyncio.to_thread(client.get_aggregate, "6h")
        blocklist_rows = _read_blocklist_rows_from_config()
        blocked_ids = {
            _safe_int(row.get("id"), 0)
            for row in blocklist_rows
            if isinstance(row, dict) and _safe_int(row.get("id"), 0) > 0
        }

        mapping = mapping_df.reset_index().to_dict(orient="records") if mapping_df is not None and not mapping_df.empty else []
        latest = {int(k): dict(v) for k, v in (latest_df.to_dict(orient="index") if latest_df is not None and not latest_df.empty else {}).items()}
        agg6h = {int(k): dict(v) for k, v in (agg_df.to_dict(orient="index") if agg_df is not None and not agg_df.empty else {}).items()}
        rows = await asyncio.to_thread(
            _compute_snipe_candidates,
            mapping,
            latest,
            agg6h,
            max(1, _safe_int(min_price, 200_000)),
            _safe_int(max_price, 0) if max_price is not None else None,
            max(0.0, _safe_float(max_vol_hr, 50.0)),
            max(0.0, _safe_float(min_hours_ago, 0.0)),
            max(1, min(_safe_int(top_n, 200), 500)),
            blocked_ids,
        )
        normalized_rows = _normalize_snipe_rows(list(rows or []))
        _log_api_usage(
            api_ctx.get("key_id", "unknown"),
            "/api/v1/local/gui/snipe",
            "GET",
            api_ctx.get("client_ip", ""),
            "ok",
            f"rows={len(normalized_rows)}",
        )
        return {
            "status": "ok",
            "items": normalized_rows,
            "count": len(normalized_rows),
            "generated_at": int(time.time()),
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("local_gui_snipe failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Failed to load snipe candidates: {exc}")


@app.get("/api/v1/local/gui/paper-trader")
async def local_gui_paper_trader(
    since_run_id: int = 0,
    since_trade_id: int = 0,
    limit_runs: int = 300,
    limit_trades: int = 3000,
    api_ctx: Dict[str, Any] = Depends(_require_api_access),
):
    try:
        payload = _local_paper_payload(
            since_run_id=since_run_id,
            since_trade_id=since_trade_id,
            limit_runs=limit_runs,
            limit_trades=limit_trades,
        )
        _log_api_usage(
            api_ctx.get("key_id", "unknown"),
            "/api/v1/local/gui/paper-trader",
            "GET",
            api_ctx.get("client_ip", ""),
            "ok",
            f"runs={len(payload.get('runs', []))};trades={len(payload.get('trades', []))}",
        )
        return {"status": "ok", **payload}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("local_gui_paper_trader failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Failed to load paper trader data: {exc}")


# ── Item List (search autocomplete for item pages) ──────────────────────

@app.get("/api/v1/latest")
async def get_latest_prices(world: str = "main", api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    """Bypasses Tkinter completely, returns naked JSON dictionary directly from Wiki. ?world=main|hc."""
    client = _wiki_cache_client(_world_param(world))
    data = client.get_latest()
    if data is None or data.empty:
        _log_api_usage(api_ctx.get("key_id", "unknown"), "/api/v1/latest", "GET", api_ctx.get("client_ip", ""), "error", "wiki-empty")
        return {"error": "Failed to fetch latest prices"}
    
    # Convert DataFrame to records for JSON API
    # NaN is not valid JSON; HCW feeds have one-sided bars, so emit null instead.
    records = data.reset_index().astype(object).where(lambda x: x.notna(), None).to_dict(orient="records")
    _log_api_usage(api_ctx.get("key_id", "unknown"), "/api/v1/latest", "GET", api_ctx.get("client_ip", ""), "ok", f"rows={len(records)}")
    return {"count": len(records), "data": records[:100]} # Trim output just for preview


@app.get("/api/v1/sync/paper-trader")
async def sync_paper_trader_data(
    since_run_id: int = 0,
    since_trade_id: int = 0,
    limit_runs: int = 300,
    limit_trades: int = 3000,
    api_ctx: Dict[str, Any] = Depends(_require_api_access),
):
    payload = _paper_sync_payload(
        since_run_id=since_run_id,
        since_trade_id=since_trade_id,
        limit_runs=limit_runs,
        limit_trades=limit_trades,
    )
    _log_api_usage(
        api_ctx.get("key_id", "unknown"),
        "/api/v1/sync/paper-trader",
        "GET",
        api_ctx.get("client_ip", ""),
        "ok",
        f"runs={len(payload.get('runs', []))};trades={len(payload.get('trades', []))}",
    )
    return payload

# --- High Velocity Sinks (For the RuneLite Plugin to Write to) ---

class PluginTickPayload(BaseModel):
    # Depending on what step of migration we are on, this matches the Python->Discord logic
    # The Java plugin sends: { "type": "GE_OFFER_UPDATE", "data": "{\"slot\": 1, ...}", "token": "xxx"}
    type: str = "TICK_SYNC"
    data: Any = ""
    token: str = ""
    # Legacy fallbacks
    item_id: int = 0
    item_name: str = ""
    instant_buy: int = 0
    instant_sell: int = 0
    volume: int = 0
    timestamp: int = 0

class AuthPayload(BaseModel):
    token: str = ""
    api_key: str = ""
    pass

class PaperSyncPushPayload(BaseModel):
    runs: List[Dict[str, Any]] = []
    trades: List[Dict[str, Any]] = []
    runs_columns: List[str] = []
    trades_columns: List[str] = []


class FlipSyncPushPayload(BaseModel):
    rows: List[Dict[str, Any]] = []
    columns: List[str] = []


class UserWebConfigPushPayload(BaseModel):
    favorites: Optional[List[str]] = None
    live_price: Optional[Dict[str, Any]] = None
    blocklist: Optional[List[Dict[str, Any]]] = None
    account_settings: Optional[Dict[str, Any]] = None
    theme_settings: Optional[Dict[str, Any]] = None
    intelligence_state: Optional[Dict[str, Any]] = None


class ChartLayoutUpsertPayload(BaseModel):
    chart: str
    symbol: str
    timeframe: str
    layout_name: str = "default"
    drawings: List[Dict[str, Any]] = []
    indicators: List[Dict[str, Any]] = []
    viewport: Dict[str, Any] = {}
    autosave_rev: int = 0
    conflict_request_id: str = ""


class ChartLayoutDeletePayload(BaseModel):
    chart: str
    symbol: str
    timeframe: str
    layout_name: str = "default"


class CustomIndicatorPayload(BaseModel):
    key: str = "CUSTOM"
    name: str
    formula: str
    defaults: Dict[str, Any] = {}


class ChartLayoutSyncPushPayload(BaseModel):
    rows: List[ChartLayoutUpsertPayload] = []


def _pydantic_payload_to_dict(payload: BaseModel) -> Dict[str, Any]:
    model_dump = getattr(payload, "model_dump", None)
    if callable(model_dump):
        return model_dump()
    return payload.dict()


def _chart_layout_capability_payload(
    request: Request,
    x_api_key: str = "",
    authorization: str = "",
) -> Dict[str, Any]:
    client_ip = _request_client_ip(request)
    settings = _api_access_settings()
    base: Dict[str, Any] = {
        "success": True,
        "generated_at": int(time.time()),
        "authenticated": False,
        "storage_scope": "none",
        "user_scope": "",
        "key_id": "",
        "can_read": False,
        "can_write": False,
        "can_manage_custom_indicators": False,
        "requires_api_key": bool(settings["enabled"]),
        "can_prompt_login": bool(settings["keys"]),
        "message": "Layout persistence unavailable on this site.",
    }
    if client_ip in _LOCALHOST_HOSTS:
        base.update(
            {
                "storage_scope": "local",
                "user_scope": "local",
                "can_read": True,
                "can_write": True,
                "can_manage_custom_indicators": True,
                "requires_api_key": False,
                "can_prompt_login": False,
                "message": "Local layout persistence ready.",
            }
        )
        return base

    supplied = _resolve_supplied_key(x_api_key=x_api_key, authorization=authorization)
    if not supplied:
        if settings["enabled"]:
            base["message"] = "API login required for public layout persistence."
        return base

    try:
        api_ctx = _authorize_api_key(
            supplied,
            client_ip,
            "/api/v1/local/chart-layouts/capabilities",
            "GET",
            allow_localhost_without_key=True,
            require_configured_keys=False,
        )
    except HTTPException as exc:
        base["status_code"] = int(exc.status_code)
        base["error_code"] = _error_code_from_status(exc.status_code)
        base["message"] = str(exc.detail)
        return base

    if str(api_ctx.get("mode", "")) != "key":
        base["message"] = "Layout persistence unavailable on this site."
        return base

    user_scope = str(api_ctx.get("user_scope", api_ctx.get("key_id", "unknown")) or "unknown")
    base.update(
        {
            "authenticated": True,
            "storage_scope": "user",
            "user_scope": user_scope,
            "key_id": str(api_ctx.get("key_id", "")),
            "can_read": True,
            "can_write": True,
            "can_manage_custom_indicators": True,
            "requires_api_key": True,
            "can_prompt_login": True,
            "message": "Authenticated public layout persistence enabled.",
        }
    )
    if api_ctx.get("label"):
        base["user"] = str(api_ctx.get("label"))
    return base


def _require_chart_layout_access(
    request: Request,
    endpoint: str,
    method: str,
    x_api_key: str = "",
    authorization: str = "",
) -> Dict[str, Any]:
    client_ip = _request_client_ip(request)
    if client_ip in _LOCALHOST_HOSTS:
        if str(method or "").upper() in {"POST", "PUT", "PATCH", "DELETE"}:
            _require_local_browser_origin(request)
        return {
            "storage_scope": "local",
            "user_scope": "local",
            "db_path": DB_PATH,
            "authenticated": False,
            "client_ip": client_ip,
        }

    api_ctx = _authorize_api_key(
        _resolve_supplied_key(x_api_key=x_api_key, authorization=authorization),
        client_ip,
        endpoint,
        method,
        allow_localhost_without_key=True,
        require_configured_keys=False,
    )
    if str(api_ctx.get("mode", "")) != "key":
        raise HTTPException(status_code=403, detail="Layout persistence unavailable on this site.")

    user_scope = str(api_ctx.get("user_scope", api_ctx.get("key_id", "unknown")) or "unknown")
    return {
        "storage_scope": "user",
        "user_scope": user_scope,
        "db_path": _user_db_path(user_scope),
        "authenticated": True,
        "key_id": str(api_ctx.get("key_id", "")),
        "label": str(api_ctx.get("label", "")),
        "client_ip": client_ip,
    }


@app.get("/api/v1/local/chart-layouts/capabilities")
async def local_chart_layouts_capabilities(
    request: Request,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    try:
        return _chart_layout_capability_payload(request, x_api_key=x_api_key, authorization=authorization)
    except Exception as exc:
        logger.exception("chart layout capabilities failed: %s", exc)
        return _api_error_response(500, "server_error", "chart layout capability check failed", {"request_id": _chart_request_id()})


@app.post("/api/v1/local/chart-layouts/upsert")
async def local_chart_layouts_upsert(
    request: Request,
    payload: ChartLayoutUpsertPayload,
    force: bool = False,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    try:
        access_ctx = _require_chart_layout_access(
            request,
            "/api/v1/local/chart-layouts/upsert",
            "POST",
            x_api_key=x_api_key,
            authorization=authorization,
        )
        normalized = _validate_layout_upsert_payload(_pydantic_payload_to_dict(payload))
        with sqlite3.connect(str(access_ctx["db_path"]), timeout=30.0) as conn:
            _init_user_chart_layout_tables(conn)
            result = _db_upsert_chart_layout(conn, str(access_ctx["user_scope"]), normalized, force=bool(force))
        if result.get("conflict"):
            return JSONResponse(
                status_code=409,
                content={
                    "success": False,
                    "generated_at": int(time.time()),
                    "error": {
                        "code": "conflict",
                        "message": "stale autosave_rev",
                        "details": {
                            "request_id": result.get("request_id", ""),
                            "client_autosave_rev": int(result.get("client_autosave_rev", 0) or 0),
                            "server_autosave_rev": int(result.get("server_autosave_rev", 0) or 0),
                            "server_updated_at": int(((result.get("server_layout") or {}).get("updated_at", 0)) or 0),
                            "conflict_key": {
                                "user_scope": str(access_ctx["user_scope"]),
                                "chart": normalized["chart"],
                                "symbol": normalized["symbol"],
                                "timeframe": normalized["timeframe"],
                                "layout_name": normalized["layout_name"],
                            },
                        },
                    },
                    "server_layout": result.get("server_layout"),
                },
            )
        return {
            "success": True,
            "generated_at": int(time.time()),
            "updated_at": int(result.get("updated_at", 0) or 0),
            "autosave_rev": int(result.get("autosave_rev", 0) or 0),
            "overwrite": bool(result.get("overwrite", False)),
            "overwrote_autosave_rev": int(result.get("overwrote_autosave_rev", 0) or 0),
            "layout_key": {
                "chart": normalized["chart"],
                "symbol": normalized["symbol"],
                "timeframe": normalized["timeframe"],
                "layout_name": normalized["layout_name"],
            },
        }
    except HTTPException as exc:
        return _api_error_response(exc.status_code, _error_code_from_status(exc.status_code), str(exc.detail))
    except Exception as exc:
        logger.exception("local chart layout upsert failed: %s", exc)
        return _api_error_response(500, "server_error", "chart layout upsert failed", {"request_id": _chart_request_id()})


@app.get("/api/v1/local/chart-layouts/get")
async def local_chart_layouts_get(
    request: Request,
    chart: str,
    symbol: str,
    timeframe: str,
    layout_name: str = "default",
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    try:
        access_ctx = _require_chart_layout_access(
            request,
            "/api/v1/local/chart-layouts/get",
            "GET",
            x_api_key=x_api_key,
            authorization=authorization,
        )
        c, s, t, n = _normalize_layout_lookup(chart, symbol, timeframe, layout_name)
        with sqlite3.connect(str(access_ctx["db_path"]), timeout=30.0) as conn:
            _init_user_chart_layout_tables(conn)
            row = _db_get_chart_layout(conn, str(access_ctx["user_scope"]), c, s, t, n)
        return {
            "success": True,
            "generated_at": int(time.time()),
            "layout": row,
        }
    except HTTPException as exc:
        return _api_error_response(exc.status_code, _error_code_from_status(exc.status_code), str(exc.detail))
    except Exception as exc:
        logger.exception("local chart layout get failed: %s", exc)
        return _api_error_response(500, "server_error", "chart layout get failed", {"request_id": _chart_request_id()})


@app.get("/api/v1/local/chart-layouts/list")
async def local_chart_layouts_list(
    request: Request,
    chart: str,
    symbol: str,
    timeframe: str,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    try:
        access_ctx = _require_chart_layout_access(
            request,
            "/api/v1/local/chart-layouts/list",
            "GET",
            x_api_key=x_api_key,
            authorization=authorization,
        )
        c, s, t, _ = _normalize_layout_lookup(chart, symbol, timeframe, "default")
        with sqlite3.connect(str(access_ctx["db_path"]), timeout=30.0) as conn:
            _init_user_chart_layout_tables(conn)
            layouts = _db_list_chart_layouts(conn, str(access_ctx["user_scope"]), c, s, t)
        return {
            "success": True,
            "generated_at": int(time.time()),
            "layouts": layouts,
            "count": len(layouts),
        }
    except HTTPException as exc:
        return _api_error_response(exc.status_code, _error_code_from_status(exc.status_code), str(exc.detail))
    except Exception as exc:
        logger.exception("local chart layout list failed: %s", exc)
        return _api_error_response(500, "server_error", "chart layout list failed", {"request_id": _chart_request_id()})


@app.delete("/api/v1/local/chart-layouts/delete")
async def local_chart_layouts_delete(
    request: Request,
    payload: ChartLayoutDeletePayload,
    protect_default: bool = True,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    try:
        access_ctx = _require_chart_layout_access(
            request,
            "/api/v1/local/chart-layouts/delete",
            "DELETE",
            x_api_key=x_api_key,
            authorization=authorization,
        )
        c, s, t, n = _normalize_layout_lookup(payload.chart, payload.symbol, payload.timeframe, payload.layout_name)
        if protect_default and n == "default":
            return {
                "success": True,
                "generated_at": int(time.time()),
                "deleted_count": 0,
                "protected": True,
            }
        with sqlite3.connect(str(access_ctx["db_path"]), timeout=30.0) as conn:
            _init_user_chart_layout_tables(conn)
            deleted_count = _db_delete_chart_layout(conn, str(access_ctx["user_scope"]), c, s, t, n)
        return {
            "success": True,
            "generated_at": int(time.time()),
            "deleted_count": int(deleted_count),
            "protected": False,
        }
    except HTTPException as exc:
        return _api_error_response(exc.status_code, _error_code_from_status(exc.status_code), str(exc.detail))
    except Exception as exc:
        logger.exception("local chart layout delete failed: %s", exc)
        return _api_error_response(500, "server_error", "chart layout delete failed", {"request_id": _chart_request_id()})


def _ensure_item_notes_alert_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS item_notes (
            item_id    INTEGER NOT NULL,
            note_text  TEXT    NOT NULL DEFAULT '',
            updated_at INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (item_id)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS alert_history (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id     INTEGER,
            item_name   TEXT,
            alert_type  TEXT,
            price       INTEGER,
            triggered_at INTEGER NOT NULL DEFAULT 0,
            note        TEXT DEFAULT ''
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ah_item ON alert_history(item_id)")


def _note_alert_db_path_for_request(
    request: Request,
    endpoint: str,
    method: str,
    x_api_key: str = "",
    authorization: str = "",
) -> str:
    client_ip = _request_client_ip(request)
    if client_ip in _LOCALHOST_HOSTS:
        if str(method or "").upper() in {"POST", "PUT", "PATCH", "DELETE"}:
            _require_local_browser_origin(request)
        return str(DB_PATH)

    supplied = _resolve_supplied_key(x_api_key=x_api_key, authorization=authorization)
    api_ctx = _authorize_api_key(
        supplied,
        client_ip,
        endpoint,
        method,
        allow_localhost_without_key=True,
        require_configured_keys=False,
    )
    if api_ctx.get("mode") in {"disabled", "localhost"}:
        raise HTTPException(status_code=403, detail="API key required")

    user_scope = str(api_ctx.get("user_scope", "unknown"))
    db_path = _user_db_path(user_scope)
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    return str(db_path)


@app.get("/api/v1/local/items/{item_id}/note")
async def local_item_note_get(
    item_id: int,
    request: Request,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    try:
        db_path = _note_alert_db_path_for_request(
            request,
            "/api/v1/local/items/{item_id}/note",
            "GET",
            x_api_key=x_api_key,
            authorization=authorization,
        )
        with sqlite3.connect(db_path, timeout=10.0) as conn:
            _ensure_item_notes_alert_tables(conn)
            row = conn.execute("SELECT note_text, updated_at FROM item_notes WHERE item_id=?", (item_id,)).fetchone()
        if row:
            return {"success": True, "item_id": item_id, "note_text": row[0], "updated_at": row[1]}
        return {"success": True, "item_id": item_id, "note_text": "", "updated_at": 0}
    except HTTPException as exc:
        return _api_error_response(exc.status_code, _error_code_from_status(exc.status_code), str(exc.detail))
    except Exception as exc:
        logger.exception("item note get failed: %s", exc)
        return _api_error_response(500, "server_error", "note get failed")


@app.post("/api/v1/local/items/{item_id}/note")
async def local_item_note_post(
    item_id: int,
    request: Request,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    try:
        db_path = _note_alert_db_path_for_request(
            request,
            "/api/v1/local/items/{item_id}/note",
            "POST",
            x_api_key=x_api_key,
            authorization=authorization,
        )
        body = await request.json()
        note_text = str(body.get("note_text", ""))[:4000]
        now = int(time.time())
        with sqlite3.connect(db_path, timeout=10.0) as conn:
            _ensure_item_notes_alert_tables(conn)
            conn.execute(
                "INSERT INTO item_notes(item_id, note_text, updated_at) VALUES(?,?,?) "
                "ON CONFLICT(item_id) DO UPDATE SET note_text=excluded.note_text, updated_at=excluded.updated_at",
                (item_id, note_text, now),
            )
            conn.commit()
        return {"success": True, "item_id": item_id, "updated_at": now}
    except HTTPException as exc:
        return _api_error_response(exc.status_code, _error_code_from_status(exc.status_code), str(exc.detail))
    except Exception as exc:
        logger.exception("item note post failed: %s", exc)
        return _api_error_response(500, "server_error", "note save failed")


@app.get("/api/v1/local/alerts/history")
async def local_alert_history_get(
    request: Request,
    item_id: int = 0,
    limit: int = 50,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    try:
        db_path = _note_alert_db_path_for_request(
            request,
            "/api/v1/local/alerts/history",
            "GET",
            x_api_key=x_api_key,
            authorization=authorization,
        )
        with sqlite3.connect(db_path, timeout=10.0) as conn:
            _ensure_item_notes_alert_tables(conn)
            if item_id:
                rows = conn.execute(
                    "SELECT id, item_id, item_name, alert_type, price, triggered_at, note "
                    "FROM alert_history WHERE item_id=? ORDER BY triggered_at DESC LIMIT ?",
                    (item_id, max(1, min(limit, 200))),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, item_id, item_name, alert_type, price, triggered_at, note "
                    "FROM alert_history ORDER BY triggered_at DESC LIMIT ?",
                    (max(1, min(limit, 200)),),
                ).fetchall()
        return {"success": True, "items": [
            {"id": r[0], "item_id": r[1], "item_name": r[2], "alert_type": r[3],
             "price": r[4], "triggered_at": r[5], "note": r[6]}
            for r in rows
        ]}
    except HTTPException as exc:
        return _api_error_response(exc.status_code, _error_code_from_status(exc.status_code), str(exc.detail))
    except Exception as exc:
        logger.exception("alert history get failed: %s", exc)
        return _api_error_response(500, "server_error", "alert history get failed")


@app.post("/api/v1/local/alerts/history")
async def local_alert_history_post(
    request: Request,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    try:
        db_path = _note_alert_db_path_for_request(
            request,
            "/api/v1/local/alerts/history",
            "POST",
            x_api_key=x_api_key,
            authorization=authorization,
        )
        body = await request.json()
        item_id = int(body.get("item_id", 0))
        item_name = str(body.get("item_name", ""))[:120]
        alert_type = str(body.get("alert_type", "manual"))[:40]
        price = int(body.get("price", 0))
        note = str(body.get("note", ""))[:200]
        now = int(time.time())
        with sqlite3.connect(db_path, timeout=10.0) as conn:
            _ensure_item_notes_alert_tables(conn)
            conn.execute(
                "INSERT INTO alert_history(item_id, item_name, alert_type, price, triggered_at, note) "
                "VALUES(?,?,?,?,?,?)",
                (item_id, item_name, alert_type, price, now, note),
            )
            conn.commit()
        return {"success": True, "triggered_at": now}
    except HTTPException as exc:
        return _api_error_response(exc.status_code, _error_code_from_status(exc.status_code), str(exc.detail))
    except Exception as exc:
        logger.exception("alert history post failed: %s", exc)
        return _api_error_response(500, "server_error", "alert history log failed")


@app.get("/api/v1/local/indicator-registry")
async def local_indicator_registry_get(
    request: Request,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    try:
        access_ctx = _require_chart_layout_access(
            request,
            "/api/v1/local/indicator-registry",
            "GET",
            x_api_key=x_api_key,
            authorization=authorization,
        )
        with sqlite3.connect(str(access_ctx["db_path"]), timeout=30.0) as conn:
            _init_user_chart_layout_tables(conn)
            custom = _db_list_custom_indicators(conn, str(access_ctx["user_scope"]))
        return {
            "success": True,
            "generated_at": int(time.time()),
            "builtins": _builtin_indicator_registry(),
            "custom": custom,
        }
    except Exception as exc:
        logger.exception("local indicator registry read failed: %s", exc)
        return _api_error_response(500, "server_error", "indicator registry read failed", {"request_id": _chart_request_id()})


@app.post("/api/v1/local/indicator-registry/custom")
async def local_indicator_registry_custom_add(
    request: Request,
    payload: CustomIndicatorPayload,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    try:
        access_ctx = _require_chart_layout_access(
            request,
            "/api/v1/local/indicator-registry/custom",
            "POST",
            x_api_key=x_api_key,
            authorization=authorization,
        )
        clean = _validate_custom_indicator_payload(_pydantic_payload_to_dict(payload))
        with sqlite3.connect(str(access_ctx["db_path"]), timeout=30.0) as conn:
            _init_user_chart_layout_tables(conn)
            indicator = _db_upsert_custom_indicator(conn, str(access_ctx["user_scope"]), clean)
        return {
            "success": True,
            "generated_at": int(time.time()),
            "created": True,
            "indicator": indicator,
        }
    except HTTPException as exc:
        return _api_error_response(exc.status_code, _error_code_from_status(exc.status_code), str(exc.detail))
    except Exception as exc:
        logger.exception("local indicator registry upsert failed: %s", exc)
        return _api_error_response(500, "server_error", "indicator registry upsert failed", {"request_id": _chart_request_id()})


@app.post("/api/v1/sync/chart-layouts/push")
async def sync_chart_layouts_push(
    payload: ChartLayoutSyncPushPayload,
    api_ctx: Dict[str, Any] = Depends(_require_api_access),
):
    key_id = api_ctx.get("key_id", "unknown")
    user_scope = str(api_ctx.get("user_scope", key_id) or key_id)
    db_path = _user_db_path(user_scope)
    rows_upserted = 0
    try:
        with sqlite3.connect(db_path, timeout=30.0) as conn:
            _init_user_chart_layout_tables(conn)
            for row in list(payload.rows or []):
                normalized = _validate_layout_upsert_payload(_pydantic_payload_to_dict(row))
                result = _db_upsert_chart_layout(conn, user_scope, normalized, force=True)
                if not result.get("conflict"):
                    rows_upserted += 1
        _log_api_usage(key_id, "/api/v1/sync/chart-layouts/push", "POST", api_ctx.get("client_ip", ""), "ok", f"rows={rows_upserted}")
        return {
            "success": True,
            "generated_at": int(time.time()),
            "rows_upserted": int(rows_upserted),
            "user_scope": user_scope,
            "user_db": os.path.basename(db_path),
        }
    except HTTPException as exc:
        _log_api_usage(key_id, "/api/v1/sync/chart-layouts/push", "POST", api_ctx.get("client_ip", ""), "error", str(exc.detail))
        return _api_error_response(exc.status_code, _error_code_from_status(exc.status_code), str(exc.detail))
    except Exception as exc:
        _log_api_usage(key_id, "/api/v1/sync/chart-layouts/push", "POST", api_ctx.get("client_ip", ""), "error", str(exc))
        logger.exception("sync chart layouts push failed: %s", exc)
        return _api_error_response(500, "server_error", "chart layout sync push failed", {"request_id": _chart_request_id()})


@app.get("/api/v1/sync/chart-layouts/my")
async def sync_chart_layouts_my(
    chart: str,
    symbol: str,
    timeframe: str,
    api_ctx: Dict[str, Any] = Depends(_require_api_access),
):
    key_id = api_ctx.get("key_id", "unknown")
    user_scope = str(api_ctx.get("user_scope", key_id) or key_id)
    db_path = _user_db_path(user_scope)
    try:
        c, s, t, _ = _normalize_layout_lookup(chart, symbol, timeframe, "default")
        with sqlite3.connect(db_path, timeout=30.0) as conn:
            _init_user_chart_layout_tables(conn)
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT chart, symbol, timeframe, layout_name, drawings_json, indicators_json, viewport_json, autosave_rev, updated_at
                FROM user_chart_layouts
                WHERE user_scope=? AND chart=? AND symbol=? AND timeframe=?
                ORDER BY updated_at DESC, layout_name ASC
                """,
                (user_scope, c, s, t),
            ).fetchall()
            layouts = [_layout_row_to_api(dict(row)) for row in rows]
        _log_api_usage(key_id, "/api/v1/sync/chart-layouts/my", "GET", api_ctx.get("client_ip", ""), "ok", f"rows={len(layouts)}")
        return {
            "success": True,
            "generated_at": int(time.time()),
            "user_scope": user_scope,
            "layouts": layouts,
            "count": len(layouts),
        }
    except HTTPException as exc:
        _log_api_usage(key_id, "/api/v1/sync/chart-layouts/my", "GET", api_ctx.get("client_ip", ""), "error", str(exc.detail))
        return _api_error_response(exc.status_code, _error_code_from_status(exc.status_code), str(exc.detail))
    except Exception as exc:
        _log_api_usage(key_id, "/api/v1/sync/chart-layouts/my", "GET", api_ctx.get("client_ip", ""), "error", str(exc))
        logger.exception("sync chart layouts my failed: %s", exc)
        return _api_error_response(500, "server_error", "chart layout sync read failed", {"request_id": _chart_request_id()})

@app.post("/api/v1/auth")
async def authenticate_client(
    payload: AuthPayload,
    request: Request,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    """
    RuneLite plugin hits this POST route to handshake using the UUID generated by !auth in Discord.
    """
    explicit_key = str(payload.token or payload.api_key or "").strip()
    api_ctx = await _require_strict_api_access(request, explicit_key=explicit_key, x_api_key=x_api_key, authorization=authorization)
    logger.info("Authenticated RuneLite client key_id=%s ip=%s", api_ctx.get("key_id", "unknown"), api_ctx.get("client_ip", ""))
    return {
        "status": "success",
        "message": "RYUREX Client Linked",
        "user": str(api_ctx.get("label", "")),
        "user_scope": str(api_ctx.get("user_scope", api_ctx.get("key_id", "unknown"))),
    }


async def _resolve_key_login_context(request: Request, explicit_key: str) -> Dict[str, Any]:
    """Validate a raw API key and register it in SHARED_API_KEYS_PATH on first use.

    This is the single place that decides whether a presented key is valid —
    shared by the public key-login route (RuneLite/local GUI) and the
    localhost-only internal endpoint that head's public login calls into, so
    the registry lookup, rate limiting, and bootstrap fallback rules never
    have to be reimplemented by a caller.
    """
    api_ctx: Dict[str, Any] = {}
    try:
        api_ctx = await _require_strict_api_access(
            request,
            explicit_key=explicit_key,
            x_api_key=request.headers.get("x-api-key", ""),
            authorization=request.headers.get("authorization", ""),
        )
        # Key validated successfully against existing registry.
        # Register it in SHARED_API_KEYS_PATH if not already there (idempotent).
        if explicit_key and len(explicit_key) >= 16:
            await asyncio.to_thread(_register_api_key, explicit_key, "user")
    except HTTPException as exc:
        client_ip = _request_client_ip(request)
        cfg = _load_local_config()
        local_runtime_key = str(
            cfg.get("user_api_key", "")
            or os.getenv("USER_API_KEY", "")
            or os.getenv("RYUREX_API_KEY", "")
            or os.getenv("RYUREX_API_KEYS", "")
        ).strip()

        # Bootstrap path: no keys configured yet — register the supplied key on first use.
        # This lets anyone who reaches an empty registry mint a key, so it is OFF unless the operator
        # sets RYUREX_ALLOW_KEY_BOOTSTRAP=1 (first boot of a private local install only). Never set it on
        # the public VPS: keys there come from the Discord bot (_persist_discord_api_key). A bootstrapped
        # key gets the regular role, never owner; owner roles are assigned by label in the registry.
        if (
            exc.status_code == 503
            and _parse_bool(os.getenv("RYUREX_ALLOW_KEY_BOOTSTRAP"), default=False)
            and not _api_access_settings().get("keys")
            and explicit_key
            and len(explicit_key) >= 16
        ):
            await asyncio.to_thread(_register_api_key, explicit_key, "user")
            logger.warning("Bootstrapped first API key key_id=%s (RYUREX_ALLOW_KEY_BOOTSTRAP is on)", _key_id(explicit_key))
            api_ctx = {
                "label": f"user:{_key_id(explicit_key)}",
                "user_scope": f"user:{_key_id(explicit_key)}",
                "key_id": _key_id(explicit_key),
                "role": UserRole.REGULAR,
            }
        # Local fallback: if shared key registry is not configured, still allow local GUI/V1
        # bootstrap login using the configured runtime key from localhost.
        elif (
            exc.status_code == 503
            and client_ip in _LOCALHOST_HOSTS
            and explicit_key
            and local_runtime_key
            and secrets.compare_digest(explicit_key, local_runtime_key)
        ):
            api_ctx = {
                "label": "local-runtime",
                "user_scope": "local-runtime",
                "key_id": _key_id(local_runtime_key),
            }
        else:
            raise
    return api_ctx


@app.post("/api/v1/auth/key-login")
async def auth_key_login(
    request: Request,
    payload: Optional[AuthPayload] = None,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    """Public key-login used directly by the local GUI/Discord companion and
    the RuneLite plugin — NOT by the web app, which authenticates via head's
    ``/api/v1/auth/login`` (head calls into ``_resolve_key_login_context``
    below through ``/internal/v1/auth/validate-key`` for that path)."""
    explicit_key = str(((payload.token or payload.api_key) if payload else "") or "").strip()
    api_ctx = await _resolve_key_login_context(request, explicit_key)
    return {
        "status": "ok",
        "authenticated": True,
        "user": str(api_ctx.get("label", "")),
        "user_scope": str(api_ctx.get("user_scope", api_ctx.get("key_id", "unknown"))),
        "key_id": str(api_ctx.get("key_id", "unknown")),
        "role": str(api_ctx.get("role", UserRole.REGULAR)),
    }


_INTERNAL_SERVICE_TOKEN = str(os.getenv("RYUREX_HEAD_INTERNAL_TOKEN", "")).strip()


def _is_internal_caller(request: Request) -> bool:
    """Internal routes accept localhost, or head/bot on the private Docker network presenting the shared token.
    In Docker head runs in its own container, so its calls never come from 127.0.0.1."""
    if _request_client_ip(request) in _LOCALHOST_HOSTS:
        return True
    if not _INTERNAL_SERVICE_TOKEN:
        return False
    if request.headers.get("x-forwarded-for") or request.headers.get("x-real-ip"):
        return False  # came through the public proxy: never trusted, token or not
    presented = str(request.headers.get("x-ryurex-head-token") or "").strip()
    return bool(presented) and hmac.compare_digest(presented.encode("utf-8"), _INTERNAL_SERVICE_TOKEN.encode("utf-8"))


@app.post("/internal/v1/auth/validate-key")
async def internal_validate_key(request: Request, payload: AuthPayload):
    """Localhost-only key validation for head's public ``/api/v1/auth/login``.

    Not part of the public API surface — head is the only intended caller,
    and head/engine always run on the same host (see head/paths.py
    ``ENGINE_HOST``). Reuses ``_resolve_key_login_context`` so head does not
    need its own copy of the registry-lookup/rate-limit/bootstrap rules.
    """
    if not _is_internal_caller(request):
        raise HTTPException(status_code=403, detail="internal endpoint")
    explicit_key = str(payload.token or payload.api_key or "").strip()
    if not explicit_key:
        raise HTTPException(status_code=400, detail="api_key is required")
    api_ctx = await _resolve_key_login_context(request, explicit_key)
    return {
        "valid": True,
        "label": str(api_ctx.get("label", "")),
        "user_scope": str(api_ctx.get("user_scope", api_ctx.get("key_id", "unknown"))),
        "key_id": str(api_ctx.get("key_id", "unknown")),
        "role": str(api_ctx.get("role", UserRole.REGULAR)),
    }

@app.get("/api/v1/auth/me")
async def auth_me(
    request: Request,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    """Return the authenticated user's role and identity.  Used by the frontend
    to conditionally show/hide role-gated UI (member list, admin controls, etc.)."""
    try:
        api_ctx = await _require_api_access(request, x_api_key=x_api_key, authorization=authorization)
    except HTTPException:
        return {
            "authenticated": False,
            "role": UserRole.ANONYMOUS,
            "user": "",
            "user_scope": "anonymous",
            "key_id": "",
        }
    return {
        "authenticated": True,
        "role": str(api_ctx.get("role", UserRole.REGULAR)),
        "user": str(api_ctx.get("label", "")),
        "user_scope": str(api_ctx.get("user_scope", api_ctx.get("key_id", "unknown"))),
        "key_id": str(api_ctx.get("key_id", "unknown")),
    }

@app.get("/api/v1/sync/paper-trader/my")
async def sync_paper_trader_my(
    since_run_id: int = 0,
    since_trade_id: int = 0,
    limit_runs: int = 300,
    limit_trades: int = 3000,
    api_ctx: Dict[str, Any] = Depends(_require_api_access),
):
    """The caller's own pushed paper trader runs and trades (never the server fleet or other users)."""
    scope = _state_scope(api_ctx)
    if scope is None:
        raise HTTPException(status_code=403, detail="API key required")
    db_path = _user_db_path(scope)
    empty = {"status": "ok", "runs": [], "trades": [], "runs_columns": [], "trades_columns": [],
             "max_run_id": int(since_run_id or 0), "max_trade_id": int(since_trade_id or 0),
             "generated_at": int(time.time())}
    if not os.path.exists(db_path):
        return empty
    try:
        with sqlite3.connect(db_path, timeout=30.0) as conn:
            _init_user_paper_tables(conn)
            runs_cols = [str(r[1]) for r in conn.execute("PRAGMA table_info(paper_trader_runs)").fetchall()]
            trades_cols = [str(r[1]) for r in conn.execute("PRAGMA table_info(paper_trades)").fetchall()]
            runs_rows = conn.execute(
                f"SELECT {', '.join(runs_cols)} FROM paper_trader_runs WHERE id > ? ORDER BY id ASC LIMIT ?",
                (max(0, int(since_run_id or 0)), max(1, min(int(limit_runs or 300), 5000))),
            ).fetchall()
            trades_rows = conn.execute(
                f"SELECT {', '.join(trades_cols)} FROM paper_trades WHERE id > ? ORDER BY id ASC LIMIT ?",
                (max(0, int(since_trade_id or 0)), max(1, min(int(limit_trades or 3000), 20000))),
            ).fetchall()
        runs = [dict(zip(runs_cols, row)) for row in runs_rows]
        trades = [dict(zip(trades_cols, row)) for row in trades_rows]
        return {
            "status": "ok", "runs": runs, "trades": trades,
            "runs_columns": runs_cols, "trades_columns": trades_cols,
            "max_run_id": max([int(since_run_id or 0)] + [int(r.get("id") or 0) for r in runs]),
            "max_trade_id": max([int(since_trade_id or 0)] + [int(t.get("id") or 0) for t in trades]),
            "generated_at": int(time.time()),
        }
    except Exception as exc:
        logger.exception("sync_paper_trader_my failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Failed to load paper trader data: {exc}")


@app.post("/api/v1/sync/paper-trader/push")
async def sync_paper_trader_push(
    payload: PaperSyncPushPayload,
    api_ctx: Dict[str, Any] = Depends(_require_api_access),
):
    """Push local paper trader data to the server.
    Each authenticated user gets an isolated DB file under data/paper_trader_sync/.
    Server's own fleet data is never touched.
    """
    key_id = api_ctx.get("key_id", "unknown")
    user_scope = str(api_ctx.get("user_scope", key_id) or key_id)
    db_path = _user_db_path(user_scope)
    try:
        with sqlite3.connect(db_path, timeout=30.0) as conn:
            _init_user_paper_tables(conn)
            runs_added   = _upsert_user_runs(conn,   list(payload.runs or []),   list(payload.runs_columns or []))
            trades_added = _upsert_user_trades(conn, list(payload.trades or []), list(payload.trades_columns or []))
        _log_api_usage(
            key_id,
            "/api/v1/sync/paper-trader/push",
            "POST",
            api_ctx.get("client_ip", ""),
            "ok",
            f"runs={runs_added};trades={trades_added}",
        )
        return {
            "status": "ok",
            "user_db": os.path.basename(db_path),
            "runs_upserted": int(runs_added),
            "trades_upserted": int(trades_added),
            "generated_at": int(time.time()),
        }
    except Exception as exc:
        _log_api_usage(
            key_id,
            "/api/v1/sync/paper-trader/push",
            "POST",
            api_ctx.get("client_ip", ""),
            "error",
            str(exc),
        )
        raise HTTPException(status_code=500, detail=f"sync push failed: {exc}")


@app.post("/api/v1/sync/flips/push")
async def sync_flip_tracker_push(
    payload: FlipSyncPushPayload,
    api_ctx: Dict[str, Any] = Depends(_require_api_access),
):
    key_id = api_ctx.get("key_id", "unknown")
    user_scope = str(api_ctx.get("user_scope", key_id) or key_id)
    db_path = _user_db_path(user_scope)
    try:
        with sqlite3.connect(db_path, timeout=30.0) as conn:
            _init_user_flip_tables(conn)
            rows_added = _upsert_user_flips(conn, list(payload.rows or []), list(payload.columns or []))
        _log_api_usage(
            key_id,
            "/api/v1/sync/flips/push",
            "POST",
            api_ctx.get("client_ip", ""),
            "ok",
            f"rows={rows_added}",
        )
        return {
            "status": "ok",
            "user_db": os.path.basename(db_path),
            "rows_upserted": int(rows_added),
            "generated_at": int(time.time()),
        }
    except Exception as exc:
        _log_api_usage(
            key_id,
            "/api/v1/sync/flips/push",
            "POST",
            api_ctx.get("client_ip", ""),
            "error",
            str(exc),
        )
        raise HTTPException(status_code=500, detail=f"flip sync push failed: {exc}")


_GUI_SNAPSHOT_KINDS: frozenset = frozenset({"analytics", "slot_advisor"})
_MAX_GUI_SNAPSHOT_BYTES = 2_000_000


class GuiSnapshotPushPayload(BaseModel):
    kind: str
    payload: Dict[str, Any]


def _init_user_gui_snapshot_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS gui_snapshots (
            kind          TEXT PRIMARY KEY,
            payload_json  TEXT    NOT NULL DEFAULT '{}',
            generated_at  INTEGER NOT NULL DEFAULT 0,
            synced_at     INTEGER NOT NULL DEFAULT (strftime('%s','now'))
        )
        """
    )
    conn.commit()


def _read_user_gui_snapshot(user_scope: str, kind: str) -> Optional[Dict[str, Any]]:
    db_path = _user_db_path(user_scope)
    if not os.path.exists(db_path):
        return None
    try:
        with sqlite3.connect(db_path, timeout=30.0) as conn:
            _init_user_gui_snapshot_tables(conn)
            row = conn.execute(
                "SELECT payload_json, generated_at, synced_at FROM gui_snapshots WHERE kind = ?", (kind,)
            ).fetchone()
    except Exception as exc:
        logger.warning("Failed to read gui snapshot %s for %s: %s", kind, user_scope, exc)
        return None
    if not row:
        return None
    try:
        payload = json.loads(row[0] or "{}")
    except ValueError:
        return None
    return {"payload": payload, "generated_at": int(row[1] or 0), "synced_at": int(row[2] or 0)}


@app.post("/api/v1/sync/gui-snapshot/push")
async def sync_gui_snapshot_push(
    body: GuiSnapshotPushPayload,
    api_ctx: Dict[str, Any] = Depends(_require_api_access),
):
    """Store the calling user's own desktop-GUI analytics / slot-advisor result, so the website can show their data."""
    key_id = api_ctx.get("key_id", "unknown")
    user_scope = str(api_ctx.get("user_scope", key_id) or key_id)
    kind = str(body.kind or "").strip()
    if kind not in _GUI_SNAPSHOT_KINDS:
        raise HTTPException(status_code=400, detail=f"unknown snapshot kind '{kind}'")
    raw = json.dumps(body.payload, ensure_ascii=False, separators=(",", ":"))
    if len(raw.encode("utf-8")) > _MAX_GUI_SNAPSHOT_BYTES:
        raise HTTPException(status_code=413, detail="snapshot too large")
    generated_at = _safe_int(body.payload.get("generated_at"), int(time.time()))
    try:
        with sqlite3.connect(_user_db_path(user_scope), timeout=30.0) as conn:
            _init_user_gui_snapshot_tables(conn)
            conn.execute(
                "INSERT OR REPLACE INTO gui_snapshots (kind, payload_json, generated_at, synced_at) VALUES (?, ?, ?, ?)",
                (kind, raw, generated_at, int(time.time())),
            )
            conn.commit()
    except Exception as exc:
        _log_api_usage(key_id, "/api/v1/sync/gui-snapshot/push", "POST", api_ctx.get("client_ip", ""), "error", str(exc))
        raise HTTPException(status_code=500, detail=f"snapshot sync failed: {exc}")
    _log_api_usage(key_id, "/api/v1/sync/gui-snapshot/push", "POST", api_ctx.get("client_ip", ""), "ok", f"kind={kind}")
    return {"status": "ok", "kind": kind, "generated_at": generated_at}


@app.get("/api/v1/sync/gui-snapshot/my")
async def sync_gui_snapshot_my(
    kind: str,
    api_ctx: Dict[str, Any] = Depends(_require_api_access),
):
    key_id = api_ctx.get("key_id", "unknown")
    user_scope = str(api_ctx.get("user_scope", key_id) or key_id)
    safe_kind = str(kind or "").strip()
    if safe_kind not in _GUI_SNAPSHOT_KINDS:
        raise HTTPException(status_code=400, detail=f"unknown snapshot kind '{safe_kind}'")
    snapshot = _read_user_gui_snapshot(user_scope, safe_kind)
    if snapshot is None:
        return {"status": "ok", "available": False, "kind": safe_kind}
    return {"status": "ok", "available": True, "kind": safe_kind, **snapshot}


@app.post("/api/v1/sync/web-config/push")
async def sync_user_web_config_push(
    payload: UserWebConfigPushPayload,
    api_ctx: Dict[str, Any] = Depends(_require_api_access),
):
    key_id = api_ctx.get("key_id", "unknown")
    user_scope = str(api_ctx.get("user_scope", key_id) or key_id)
    db_path = _user_db_path(user_scope)
    head_db = _head_profile_bridge.head_db_path()
    try:
        if head_db:
            # Reads come from the head store, so the GUI's push must land there too (it used to go to the legacy
            # per-user table and was never seen again).
            _head_profile_bridge.upsert_lists(
                _head_profile_bridge.engine_scope_to_head_scope(user_scope), head_db,
                favorites=list(payload.favorites) if payload.favorites is not None else None,
                blocklist=list(payload.blocklist) if payload.blocklist is not None else None,
                origin="engine-gui-web-config-push",
                settings={
                    "live_price": dict(payload.live_price) if payload.live_price is not None else None,
                    "account_settings": dict(payload.account_settings) if payload.account_settings is not None else None,
                    "theme_settings": dict(payload.theme_settings) if payload.theme_settings is not None else None,
                    "intelligence_state": dict(payload.intelligence_state) if payload.intelligence_state is not None else None,
                },
            )
        else:
          with sqlite3.connect(db_path, timeout=30.0) as conn:
            _init_user_web_profile_tables(conn)
            _upsert_user_web_profile(
                conn,
                list(payload.favorites) if payload.favorites is not None else None,
                dict(payload.live_price) if payload.live_price is not None else None,
                list(payload.blocklist) if payload.blocklist is not None else None,
                dict(payload.account_settings) if payload.account_settings is not None else None,
                dict(payload.theme_settings) if payload.theme_settings is not None else None,
                dict(payload.intelligence_state) if payload.intelligence_state is not None else None,
            )
        profile_preview = _read_user_web_profile(user_scope)
        favorites_count = len(list(profile_preview.get("favorites", []) or []))
        blocklist_count = len(list(profile_preview.get("blocklist", []) or []))
        _log_api_usage(
            key_id,
            "/api/v1/sync/web-config/push",
            "POST",
            api_ctx.get("client_ip", ""),
            "ok",
            f"favorites={favorites_count};blocklist={blocklist_count}",
        )
        return {
            "status": "ok",
            "user_db": os.path.basename(db_path),
            "favorites_count": int(favorites_count),
            "blocklist_count": int(blocklist_count),
            "generated_at": int(time.time()),
        }
    except Exception as exc:
        _log_api_usage(
            key_id,
            "/api/v1/sync/web-config/push",
            "POST",
            api_ctx.get("client_ip", ""),
            "error",
            str(exc),
        )
        raise HTTPException(status_code=500, detail=f"web config sync push failed: {exc}")


@app.get("/api/v1/sync/web-config/my")
async def sync_user_web_config_my(
    api_ctx: Dict[str, Any] = Depends(_require_api_access),
):
    key_id = api_ctx.get("key_id", "unknown")
    user_scope = str(api_ctx.get("user_scope", key_id) or key_id)
    payload = _read_user_web_profile(user_scope)
    _log_api_usage(
        key_id,
        "/api/v1/sync/web-config/my",
        "GET",
        api_ctx.get("client_ip", ""),
        "ok",
        f"favorites={len(payload.get('favorites', []))};blocklist={len(payload.get('blocklist', []))}",
    )
    return {
        "status": "ok",
        "authenticated": True,
        "user": str(api_ctx.get("label", "")),
        "user_scope": user_scope,
        **payload,
    }


@app.get("/api/v1/sync/plugin-lists/my")
async def sync_plugin_lists_my(api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    """Watchlist and price alerts the RuneLite plugin keeps on this account, for the website's Alerts page (read-only)."""
    key_id = api_ctx.get("key_id", "unknown")
    user_scope = str(api_ctx.get("user_scope", key_id) or key_id)
    with sqlite3.connect(_user_db_path(user_scope), timeout=30.0) as conn:
        lists = _plugin_routes.read_lists(conn)
    return {
        "status": "ok",
        "watch": [r for r in lists["watch"] if not r["deleted"]],
        "alerts": [r for r in lists["alerts"] if not r["deleted"]],
    }


def _require_personal_account(api_ctx: Dict[str, Any]) -> None:
    """Export and erase only make sense for a real per-user key, never for the open or localhost modes."""
    if str(api_ctx.get("mode", "")) != "key":
        raise HTTPException(status_code=403, detail="This needs a personal API key")


@app.get("/api/v1/sync/me/export")
async def sync_me_export(api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    """Everything the engine holds about the calling user (GDPR access and portability)."""
    _require_personal_account(api_ctx)
    key_id = str(api_ctx.get("key_id", ""))
    user_scope = str(api_ctx.get("user_scope", key_id) or key_id)
    synced = await asyncio.to_thread(_user_data.export_sqlite, _user_db_path(user_scope))
    usage = await asyncio.to_thread(_user_data.export_usage_logs, DB_PATH, key_id)
    return {
        "status": "ok",
        "generated_at": int(time.time()),
        "account": {
            "label": str(api_ctx.get("label", "")),
            "user_scope": user_scope,
            "key_id": key_id,
            "role": str(api_ctx.get("role", "")),
        },
        "synced_data": synced,
        "api_usage_log": usage,
        "notes": (
            "The API key itself is not included. api_usage_log lists requests made with your key. No IP address is stored "
            "for those requests (rows written before 2026-11-01 were cleaned); rows are deleted automatically after 30 days."
        ),
    }


class EraseMyDataPayload(BaseModel):
    confirm: str = ""


@app.delete("/api/v1/sync/me")
async def sync_me_erase(
    payload: EraseMyDataPayload,
    api_ctx: Dict[str, Any] = Depends(_require_api_access),
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    """Delete everything the engine holds about the calling user, including their API key (GDPR erasure)."""
    _require_personal_account(api_ctx)
    if payload.confirm.strip() != _user_data.CONFIRM_PHRASE:
        raise HTTPException(status_code=400, detail=f'Send {{"confirm": "{_user_data.CONFIRM_PHRASE}"}} to confirm')
    if str(api_ctx.get("role", "")) == UserRole.OWNER:
        raise HTTPException(status_code=403, detail="Operator accounts cannot be erased through the API")
    key_id = str(api_ctx.get("key_id", ""))
    user_scope = str(api_ctx.get("user_scope", key_id) or key_id)
    label = str(api_ctx.get("label", ""))
    raw_key = _resolve_supplied_key(x_api_key=x_api_key, authorization=authorization)

    def _erase() -> Dict[str, Any]:
        with _RATE_LOCK:
            file_removed = _user_data.erase_sqlite_file(_user_db_path(user_scope))
            log_rows = _user_data.erase_usage_logs(DB_PATH, key_id)
            registries = _user_data.remove_api_key(raw_key, label, [CONFIG_PATH, SHARED_API_KEYS_PATH])
        return {"database_removed": file_removed, "usage_log_rows_removed": log_rows, "key_registries_changed": registries}

    report = await asyncio.to_thread(_erase)
    # No identifier is logged: only that an erasure happened.
    logger.info("User data erased: %s", report)
    return {"status": "erased", **report}


def _read_member_listing(db_path: str, scope: str = "") -> Tuple[str, bool]:
    """(display name, opted-in) for one user. Anything unreadable counts as not opted in.

    Account settings are saved in the head profile store when it is mounted, so that copy wins; the engine sync DB is
    only the fallback for installs without head (its copy can be stale, e.g. an old ``showInMembers: false``).
    """
    head_db = _head_profile_bridge.head_db_path() if scope else None
    if head_db:
        try:
            acct = _head_profile_bridge.load_profile(_head_profile_bridge.engine_scope_to_head_scope(scope), head_db).get("account_settings") or {}
            if isinstance(acct, dict) and acct:
                name = str(acct.get("displayName", "") or "").strip()
                return name, bool(acct.get("showInMembers", False)) and bool(name)
        except Exception:
            pass
    try:
        with sqlite3.connect(db_path, timeout=5.0) as conn:
            row = conn.execute(
                "SELECT account_settings_json FROM user_web_profile WHERE profile_id = 1"
            ).fetchone()
        if row and row[0]:
            acct = json.loads(str(row[0]))
            if isinstance(acct, dict):
                name = str(acct.get("displayName", "") or "").strip()
                return name, bool(acct.get("showInMembers", False)) and bool(name)
    except Exception:
        pass
    return "", False


@app.get("/api/v1/public/active-members")
async def public_active_members():
    """Public — no API key required.
    Lists the display names of users who switched on "Show me on the Members list" in their account settings.
    Used by the site footer and /members. Opt-in only; nothing that identifies the account (no scope, no Discord ID)
    is returned. Each entry carries the member's role (name, colour, position) for the badge and name colour.
    """
    members: list[dict] = []
    if os.path.isdir(PAPER_SYNC_DIR):
        roles = _user_roles.all_roles()
        for fname in os.listdir(PAPER_SYNC_DIR):
            if not fname.endswith(".db") or fname[:-3] == "owner":
                continue
            display_name, opted_in = _read_member_listing(os.path.join(PAPER_SYNC_DIR, fname), fname[:-3])
            if opted_in:
                # Everyone with a key is at least Verified; the role (name, colour, position) comes from Discord.
                role = roles.get(_user_roles.normalize_scope(fname[:-3])) or dict(_user_roles.VERIFIED_ROLE)
                members.append({"displayName": display_name, "role": role})
    # Highest role first, then by name (never by join time, so the order does not reveal when anyone joined).
    members.sort(key=lambda m: (-int(m["role"]["position"]), m["displayName"].casefold()))
    return {"status": "ok", "members": members, "count": len(members)}


@app.post("/api/v1/sink/tick")
async def ingest_memory_tick(
    payload: PluginTickPayload,
    _background_tasks: BackgroundTasks,
    request: Request,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    """
    RuneLite plugin flushes memory writes here.
    Supports either TICK_SYNC or GE_OFFER_UPDATE formats.
    """
    api_ctx = await _require_strict_api_access(request, explicit_key=payload.token, x_api_key=x_api_key, authorization=authorization)
    _operator_only(request, api_ctx)

    def _coerce_plugin_data(raw_data: Any) -> Dict[str, Any]:
        if isinstance(raw_data, dict):
            return raw_data
        if isinstance(raw_data, str):
            text = raw_data.strip()
            if not text:
                return {}
            parsed = json.loads(text)
            return parsed if isinstance(parsed, dict) else {}
        return {}

    # Quick parse to check what type of data the Plugin just sent
    try:
        # If the plugin is sending the new custom format with {"type", "data", "token"}
        if hasattr(payload, 'type'):
            msg_type = getattr(payload, 'type', '')
            raw_data = getattr(payload, 'data', '')
            
            if msg_type == "GE_OFFER_UPDATE":
                try:
                    offer_data = _coerce_plugin_data(raw_data)
                    
                    with sqlite3.connect(DB_PATH) as conn:
                        cursor = conn.cursor()
                        cursor.execute('''
                            INSERT INTO live_ge_offers 
                            (slot, item_id, price, total_qty, qty_sold, spent, state)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                        ''', (
                            offer_data.get('slot', 0),
                            offer_data.get('itemId', 0),
                            offer_data.get('price', 0),
                            offer_data.get('totalQty', 0),
                            offer_data.get('qtySold', 0),
                            offer_data.get('spent', 0),
                            offer_data.get('state', 'UNKNOWN')
                        ))
                        conn.commit()
                        
                    logger.info(f"Logged Live Trade [Item {offer_data.get('itemId')}]: {offer_data.get('qtySold')}/{offer_data.get('totalQty')} {offer_data.get('state')} @ {offer_data.get('price')}ea")
                    
                    # Stream it to Discord immediately
                    await manager.broadcast(f"TRADE_UPDATE: Item {offer_data.get('itemId')} {offer_data.get('state')} @ {offer_data.get('price')} GP")
                    _log_api_usage(api_ctx.get("key_id", "unknown"), "/api/v1/sink/tick", "POST", api_ctx.get("client_ip", ""), "ok", f"type={msg_type}")
                    return {"status": "Trade state secured", "latency": "sub-ms"}
                except (TypeError, ValueError, json.JSONDecodeError):
                    logger.error("Failed to parse GE_OFFER JSON")

            if msg_type == "ACCOUNT_METRICS":
                try:
                    metrics = _coerce_plugin_data(raw_data)

                    with sqlite3.connect(DB_PATH) as conn:
                        cursor = conn.cursor()
                        cursor.execute('''
                            INSERT INTO live_account_metrics
                            (source, inventory_cash, ge_cash_committed, ge_cash_uncollected, bank_value, active_offers)
                            VALUES (?, ?, ?, ?, ?, ?)
                        ''', (
                            metrics.get('source', 'UNKNOWN'),
                            metrics.get('inventoryCash', 0),
                            metrics.get('geCashCommitted', 0),
                            metrics.get('geCashUncollected', 0),
                            metrics.get('bankValue', 0),
                            metrics.get('activeOffers', 0),
                        ))
                        conn.commit()

                    await manager.broadcast(
                        "ACCOUNT_METRICS: inv={inv} ge={ge} ge_unclaimed={unclaimed} bank={bank} active={active}".format(
                            inv=metrics.get('inventoryCash', 0),
                            ge=metrics.get('geCashCommitted', 0),
                            unclaimed=metrics.get('geCashUncollected', 0),
                            bank=metrics.get('bankValue', 0),
                            active=metrics.get('activeOffers', 0),
                        )
                    )
                    _log_api_usage(api_ctx.get("key_id", "unknown"), "/api/v1/sink/tick", "POST", api_ctx.get("client_ip", ""), "ok", f"type={msg_type}")
                    return {"status": "Account metrics secured", "latency": "sub-ms"}
                except (TypeError, ValueError, json.JSONDecodeError):
                    logger.error("Failed to parse ACCOUNT_METRICS JSON")
            
            # Simple status broadcasts
            await manager.broadcast(f"PLUGIN_SYNC: {msg_type}")
            _log_api_usage(api_ctx.get("key_id", "unknown"), "/api/v1/sink/tick", "POST", api_ctx.get("client_ip", ""), "ok", f"type={msg_type}")
            return {"status": "ingested", "latency": "sub-ms"}
            
    except Exception as e:
        _log_api_usage(api_ctx.get("key_id", "unknown"), "/api/v1/sink/tick", "POST", api_ctx.get("client_ip", ""), "error", str(e))
        logger.error(f"Tick ingestion failed: {e}")

    # Fallback to older Tick formats
# --- WebSocket Hub (The Real-Time Hose for Discord & Local Overlays) ---

@app.websocket("/ws/stream")
async def websocket_endpoint(websocket: WebSocket):
    """
    Connect Discord bots or web dashboards here. They will receive instantaneous
    price updates and signal firing without polling.
    """
    api_ctx = await _require_websocket_access(websocket)
    if api_ctx is None:
        return
    await manager.connect(websocket)
    try:
        logger.info("Accepted websocket client key_id=%s ip=%s", api_ctx.get("key_id", "unknown"), api_ctx.get("client_ip", ""))
        while True:
            # We can also receive commands from Discord through here
            data = await websocket.receive_text()
            logger.info(f"WS Command Received: {data}")
            # Echo it back or process it
            await websocket.send_text(f"Processed Command: {data}")
            
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as exc:
        logger.warning("Websocket client error: %s", exc)
        manager.disconnect(websocket)


# --- RuneLite plugin API (/api/v1/plugin/*), see plugin_routes.py ---------------------------------
try:
    from app.backend.srv import plugin_routes as _plugin_routes
except ImportError:  # started as a plain script from this folder
    import plugin_routes as _plugin_routes  # type: ignore
_plugin_item_names: Dict[int, str] = {}
_plugin_item_names_at = 0.0


def _plugin_item_name(item_id: int) -> str:
    """Item name from the cached Wiki mapping (refreshed at most hourly); falls back to 'Item <id>'."""
    global _plugin_item_names_at
    if not _plugin_item_names or time.time() - _plugin_item_names_at > 3600:
        try:
            fresh = {int(r.get("id")): str(r.get("name") or "") for r in _cached_mapping_payload() if r.get("id") is not None}
            if fresh:
                _plugin_item_names.clear()
                _plugin_item_names.update(fresh)
                _plugin_item_names_at = time.time()
        except Exception as exc:
            logger.warning("Plugin item-name lookup unavailable: %s", exc)
    return _plugin_item_names.get(int(item_id)) or f"Item {item_id}"


def _plugin_timeseries(item_id: int, step: str, world: str = "main") -> List[Dict[str, Any]]:
    """Bars for one item as plain dicts (timestamp in unix seconds), oldest first."""
    df = _wiki_cache_client(world).get_timeseries(int(item_id), timestep=step)
    if df is None or df.empty:
        return []
    out = df.reset_index()
    out["timestamp"] = out["timestamp"].astype("int64") // 10**9
    return json.loads(out.to_json(orient="records"))


def _plugin_minute_points(item_id: int, start_ts: int) -> List[Any]:
    """Our own stored 1-minute points for an item since start_ts (same store the local charts use)."""
    from app.backend import price_1m_store

    with sqlite3.connect(Path(DB_PATH), timeout=5) as conn:
        return price_1m_store.read_points(conn, int(item_id), int(start_ts))


def _plugin_picks(capital: int, world: str = "main", members: str = "p2p") -> List[Dict[str, Any]]:
    """Stat Engine scored items for a given amount of gold (the same scoring the desktop Analytics tab uses)."""
    client = getattr(app.state, "wiki_client", None) if world == "main" else _wiki_cache_client(world)
    if client is None:
        return []
    blocked_ids = {
        _safe_int(row.get("id"), 0)
        for row in _read_blocklist_rows_from_config()
        if isinstance(row, dict) and _safe_int(row.get("id"), 0) > 0
    }
    results = run_full_scan(max(1_000_000, int(capital)), client.get_mapping(), client.get_latest(), client.get_aggregate("1h"),
                            client, 60, blocked_ids, None, None, None, members_mode=members)
    return _normalize_analytics_rows(list(results or []))


def _plugin_write_blocklist(user_scope: str, rows: List[Dict[str, Any]]) -> None:
    head_db = _head_profile_bridge.head_db_path()
    if head_db:
        _head_profile_bridge.upsert_lists(_head_profile_bridge.engine_scope_to_head_scope(user_scope), head_db,
                                          blocklist=rows, origin="engine-plugin-blocklist")
        return
    with sqlite3.connect(_user_db_path(user_scope), timeout=30.0) as conn:
        _upsert_user_web_profile(conn, None, None, rows, None)
        conn.commit()


def _plugin_write_favorites(user_scope: str, names: List[str]) -> None:
    head_db = _head_profile_bridge.head_db_path()
    if head_db:
        _head_profile_bridge.upsert_lists(_head_profile_bridge.engine_scope_to_head_scope(user_scope), head_db,
                                          favorites=names, origin="engine-plugin-favorites")
        return
    with sqlite3.connect(_user_db_path(user_scope), timeout=30.0) as conn:
        _upsert_user_web_profile(conn, names, None, None, None)
        conn.commit()


_plugin_routes.register(
    app,
    _require_strict_api_access,
    user_db_path=_user_db_path,
    init_flip_tables=_init_user_flip_tables,
    read_flips=_read_user_flip_tracker_data,
    name_lookup=_plugin_item_name,
    tax=_ge_tax,
    market_sources={"mapping": _cached_mapping_payload, "latest": _cached_latest_payload, "daily": _cached_24h_payload, "aggregate": _cached_aggregate_payload},
    intelligence=_build_intelligence_payload,
    rate_limit=_rate_limit_check,
    timeseries=_plugin_timeseries,
    minute_points=_plugin_minute_points,
    profile=_read_user_web_profile,
    profile_write_blocklist=_plugin_write_blocklist,
    profile_write_favorites=_plugin_write_favorites,
    alerts_mirror=_plugin_mirror_alerts,
    alerts_gate=_plugin_alert_gate,
    picks=_plugin_picks,
    proven=_plugin_proven,
    refresh_status=_price_refresh_status,
)

# --- Flip exchange with the desktop app, only in the Docker container of a Ryurexflipper edition ---
try:
    from app.backend.srv import container_routes as _container_routes
except ImportError:  # started as a plain script from this folder
    import container_routes as _container_routes  # type: ignore
if _container_routes.enabled():
    _container_routes.register(app, DB_PATH, _is_this_pc)


def _engine_scopes_for_head_scope(head_scope: str) -> List[str]:
    """Engine user scopes (lowercased key labels) that map to this head ``user_scope``; only those with a user DB."""
    text = str(head_scope or "").strip()
    cands: List[str] = []
    if text.startswith("user:discord:"):
        cands.append("discord_" + text[len("user:discord:"):])
    if text.startswith("user:"):
        cands.append(text[len("user:"):])
    cands.append(text)
    out: List[str] = []
    for c in cands:
        for v in (c, c.lower()):
            if v and v not in out and os.path.exists(_user_db_path(v)) \
                    and _head_profile_bridge.engine_scope_to_head_scope(v) == text:
                out.append(v)
    return out


class _InternalAlertDelete(BaseModel):
    head_scope: str
    item_id: int


@app.post("/internal/v1/plugin/alerts/delete")
async def internal_plugin_alert_delete(request: Request, payload: _InternalAlertDelete):
    """Localhost-only: head calls this when a website user deletes a plugin alert (head has the session, not the
    API key). Writes the tombstone in that user's own DB only, then refreshes the mirrored head rows."""
    if not _is_internal_caller(request):
        raise HTTPException(status_code=403, detail="internal endpoint")
    if payload.item_id <= 0 or payload.item_id > 1_000_000 or not payload.head_scope.strip():
        raise HTTPException(status_code=400, detail="bad request")
    removed = False
    for scope in _engine_scopes_for_head_scope(payload.head_scope):
        with sqlite3.connect(_user_db_path(scope), timeout=30.0) as conn:
            removed = _plugin_routes.delete_alert(conn, payload.item_id) or removed
            merged = _plugin_routes.read_lists(conn)
        try:
            _plugin_mirror_alerts(scope, [a for a in merged.get("alerts", []) if not a.get("deleted")])
        except Exception as exc:
            logger.warning("plugin alerts mirror failed: %s", exc)
    return {"status": "ok", "removed": removed}


def _limit_context_for_head_scope(head_scope: str) -> Dict[str, Any]:
    """Role name and unlimited flag for a website user (head scope such as ``user:discord:123``). Unlimited when any
    engine scope that maps to this head scope is staff."""
    scopes = _engine_scopes_for_head_scope(head_scope)
    text = str(head_scope or "").strip()
    if not scopes and text.startswith("user:discord:"):
        scopes = ["discord_" + text[len("user:discord:"):]]
    best = {"unlimited": False, "role_name": ""}
    for scope in scopes:
        try:
            stored = _user_roles.get_role(scope)
        except Exception as exc:
            logger.warning("limit role lookup failed for %s: %s", scope, exc)
            continue
        name = str(stored.get("name") if stored else "") or ""
        if _user_roles.permission_for_role(name) in ("owner", "moderator"):
            best["unlimited"] = True
        if name:
            best["role_name"] = name
    return best


class _InternalAlertCheck(BaseModel):
    head_scope: str
    existing: List[Dict[str, Any]] = []
    incoming: List[Dict[str, Any]] = []


@app.post("/internal/v1/alerts/check")
async def internal_alerts_check(request: Request, payload: _InternalAlertCheck):
    """Localhost-only: head asks whether a website alert save fits the user's Discord role (head has the session but
    no roles). Answers 200 {"ok": true} or 403 with the same error dict the engine routes use."""
    if not _is_internal_caller(request):
        raise HTTPException(status_code=403, detail="internal endpoint")
    lim = _limit_context_for_head_scope(payload.head_scope)
    err = _tier_limits.check_alert_change(unlimited=lim["unlimited"],
                                          existing=payload.existing, incoming=payload.incoming)
    if err:
        raise HTTPException(status_code=403, detail=err)
    return {"ok": True}


class _InternalLimitsRequest(BaseModel):
    head_scope: str
    alerts_used: int = 0


@app.post("/internal/v1/me/limits")
async def internal_me_limits(request: Request, payload: _InternalLimitsRequest):
    """Localhost-only: head asks for the limits of a website user so the alerts page can show them."""
    if not _is_internal_caller(request):
        raise HTTPException(status_code=403, detail="internal endpoint")
    lim = _limit_context_for_head_scope(payload.head_scope)
    unlimited = lim["unlimited"]
    fields = _tier_limits.allowed_fields(unlimited)
    return {
        "status": "ok",
        "tier": "unlimited" if unlimited else "verified",
        "role_name": lim["role_name"] or ("Owner" if unlimited else "Verified"),
        "label": "Unlimited" if unlimited else "Verified",
        "max_alerts": _tier_limits.max_alerts(unlimited),
        "alerts_used": max(0, int(payload.alerts_used)),
        "allowed_condition_fields": None if fields is None else list(fields),
    }


_OPP_CACHE: Dict[str, Any] = {"at": 0.0, "body": None}
_OPP_TTL_SEC = 120


def _opportunities_body() -> Dict[str, Any]:
    """Persistent alert signals merged per item (see srv/opportunities_provider.py). Missing files give an empty list."""
    now = time.time()
    if _OPP_CACHE["body"] is not None and now - _OPP_CACHE["at"] < _OPP_TTL_SEC:
        return _OPP_CACHE["body"]
    from app.backend.srv import opportunities_provider
    data_dir = os.path.join(BASE_DIR, "data")
    latest: Dict[int, Dict[str, int]] = {}
    mapping: Dict[int, Dict[str, Any]] = {}
    try:
        df = _wiki_cache_client("main").get_latest()
        if df is not None and not df.empty:
            for iid, row in df.iterrows():
                lo, hi = row.get("low"), row.get("high")
                latest[int(iid)] = {"low": int(lo) if lo == lo and lo is not None else 0,
                                    "high": int(hi) if hi == hi and hi is not None else 0}
        mapping = {int(r["id"]): r for r in _cached_mapping_payload() if r.get("id") is not None}
    except Exception as exc:
        logger.warning("Opportunities: live prices unavailable: %s", exc)
    body = opportunities_provider.build_body(
        fleet_db=_FLEET_DB,
        backtest_path=os.environ.get("RYUREX_ALERT_BACKTEST", "").strip() or os.path.join(data_dir, "alert_backtest.json"),
        feed_path=os.environ.get("RYUREX_CANDIDATE_FEED", "").strip() or os.path.join(data_dir, "candidate_feed.json"),
        latest=latest, mapping=mapping)
    _OPP_CACHE.update(at=now, body=body)
    return body


@app.get("/api/v1/opportunities")
async def api_opportunities(api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    """Read-only. Never 500: any failure gives an empty list."""
    try:
        return await asyncio.to_thread(_opportunities_body)
    except Exception as exc:
        logger.warning("opportunities failed: %s", exc)
        return {"status": "unavailable", "count": 0, "items": [], "generatedAt": int(time.time())}



@app.get("/api/v1/paper/phase1")
async def api_paper_phase1(api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    """Read-only latest Phase 1 paper report. Never 500."""
    try:
        from paper_phase1 import latest_report
        rep = await asyncio.to_thread(latest_report, DB_PATH)
        return rep if rep is not None else {"status": "unavailable"}
    except Exception as exc:
        logger.warning("paper phase1 report failed: %s", exc)
        return {"status": "unavailable"}


if __name__ == "__main__":
    uvicorn.run(
        "app.backend.srv.headless_api_backend:app",
        # Listens on this PC only. Set RYUREX_ENGINE_HOST=0.0.0.0 to let RuneLite on another PC in the home network connect.
        host=os.environ.get("RYUREX_ENGINE_HOST", "127.0.0.1").strip() or "127.0.0.1",
        port=3420,
        reload=False,
        access_log=False,
    )
class AddAlertRequest(BaseModel):
    item_name: str
    item_id: int = 0
    buy_alert: Optional[int] = None
    sell_alert: Optional[int] = None
    volume_spike: bool = False
    notify_once: bool = True

@app.post("/api/v1/add-alert")
def add_alert(req: AddAlertRequest, api_ctx: Dict[str, Any] = Depends(_require_operator_access)):
    """Write a full alert request from the web UI into the DB for the app to import."""
    import time as _time
    try:
        ts = int(_time.time())
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS web_alert_requests (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_name    TEXT,
                    item_id      INTEGER DEFAULT 0,
                    buy_alert    INTEGER,
                    sell_alert   INTEGER,
                    volume_spike INTEGER DEFAULT 0,
                    notify_once  INTEGER DEFAULT 1,
                    timestamp    INTEGER,
                    status       TEXT DEFAULT 'pending'
                )
            """)
            conn.execute(
                "INSERT INTO web_alert_requests (item_name, item_id, buy_alert, sell_alert, volume_spike, notify_once, timestamp) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (req.item_name, req.item_id, req.buy_alert, req.sell_alert, int(req.volume_spike), int(req.notify_once), ts),
            )
            conn.commit()
        logger.info("[add-alert] queued alert for '%s' buy=%s sell=%s vol=%s", req.item_name, req.buy_alert, req.sell_alert, req.volume_spike)
        _log_api_usage(api_ctx.get("key_id", "unknown"), "/api/v1/add-alert", "POST", api_ctx.get("client_ip", ""), "ok", req.item_name)
        return {"success": True}
    except Exception as e:
        logger.exception("add_alert error: %s", e)
        _log_api_usage(api_ctx.get("key_id", "unknown"), "/api/v1/add-alert", "POST", api_ctx.get("client_ip", ""), "error", str(e))
        return {"success": False, "error": str(e)}

@app.get("/api/v1/alerts/pending")
def get_pending_alerts(api_ctx: Dict[str, Any] = Depends(_require_operator_access)):
    """App polls this to retrieve unprocessed web_alert_requests rows."""
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS web_alert_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_name TEXT, item_id INTEGER DEFAULT 0,
                    buy_alert INTEGER, sell_alert INTEGER,
                    volume_spike INTEGER DEFAULT 0, notify_once INTEGER DEFAULT 1,
                    timestamp INTEGER, status TEXT DEFAULT 'pending'
                )
            """)
            cur = conn.execute(
                "SELECT id, item_name, item_id, buy_alert, sell_alert, volume_spike, notify_once, timestamp "
                "FROM web_alert_requests WHERE status = 'pending' ORDER BY timestamp ASC LIMIT 100"
            )
            rows = cur.fetchall()
        _log_api_usage(api_ctx.get("key_id", "unknown"), "/api/v1/alerts/pending", "GET", api_ctx.get("client_ip", ""), "ok", f"count={len(rows)}")
        return {
            "count": len(rows),
            "alerts": [
                {"id": r[0], "item_name": r[1], "item_id": r[2], "buy_alert": r[3],
                 "sell_alert": r[4], "volume_spike": bool(r[5]), "notify_once": bool(r[6]), "timestamp": r[7]}
                for r in rows
            ]
        }
    except Exception as e:
        logger.exception("get_pending_alerts error: %s", e)
        _log_api_usage(api_ctx.get("key_id", "unknown"), "/api/v1/alerts/pending", "GET", api_ctx.get("client_ip", ""), "error", str(e))
        return {"count": 0, "alerts": [], "error": str(e)}

class AlertRequest(BaseModel):
    item_name: str
    direction: str

@app.post("/api/v1/trigger-alert")
async def trigger_alert(
    req: AlertRequest,
    request: Request,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
):
    import time as _time
    import json as _json
    import urllib.request as _urlreq
    try:
        api_ctx = await _require_strict_api_access(request, x_api_key=x_api_key, authorization=authorization)
        _operator_only(request, api_ctx)
        ts = int(_time.time())
        # Write to shared local SQLite DB
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS web_alerts (
                    id        INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_name TEXT,
                    direction TEXT,
                    timestamp INTEGER,
                    status    TEXT DEFAULT 'pending'
                )
            """)
            conn.execute(
                "INSERT INTO web_alerts (item_name, direction, timestamp) VALUES (?, ?, ?)",
                (req.item_name, req.direction, ts),
            )
            conn.commit()

        # Fire Discord webhook immediately (best-effort) if configured
        try:
            cfg: dict = {}
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as _f:
                    cfg = _json.load(_f)
            except Exception as exc:
                logger.warning("web alert config read failed: %s", exc)
            webhook_url = str(cfg.get("discord_webhook_url", "") or "")
            if webhook_url and cfg.get("discord_enabled", False):
                d_emoji = "\U0001f7e2" if req.direction == "buy" else "\U0001f534"
                payload = _json.dumps({
                    "content": (
                        f"{d_emoji} **Web Alert** \u2014 **{req.item_name}** "
                        f"\u2022 `{req.direction.upper()}` signal "
                        f"\u2022 triggered from web UI"
                    )
                }).encode("utf-8")
                discord_req = _urlreq.Request(
                    webhook_url,
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                _urlreq.urlopen(discord_req, timeout=5)
        except Exception as _de:
            logger.warning("Web alert Discord fire failed: %s", _de)

        _log_api_usage(api_ctx.get("key_id", "unknown"), "/api/v1/trigger-alert", "POST", api_ctx.get("client_ip", ""), "ok", req.item_name)
        return {"success": True}
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("trigger_alert error: %s", e)
        if 'api_ctx' in locals():
            _log_api_usage(api_ctx.get("key_id", "unknown"), "/api/v1/trigger-alert", "POST", api_ctx.get("client_ip", ""), "error", str(e))
        return {"success": False, "error": str(e)}
