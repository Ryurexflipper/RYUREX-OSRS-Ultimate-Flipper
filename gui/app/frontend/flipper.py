#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RYUREX Ultimate Flipper - FINAL GOD-TIER (NO PYGAME - FULLY WORKING)
All features + Favorites search + winsound notification + clean & complete
"""
from __future__ import annotations
import csv
import importlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
import atexit
import faulthandler
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, colorchooser, simpledialog
import webbrowser
import datetime as dt
from datetime import datetime
from typing import Any, Callable, Dict, List, Tuple, Optional, Set, Union
import requests
import requests_cache
import sqlite3
from contextlib import closing
import logging
from io import BytesIO
from PIL import Image, ImageTk, ImageDraw
import plotly.graph_objects as go
import plotly.io as pio
pio.renderers.default = 'browser'
import numpy as np
import pandas as pd
import asyncio
import threading
from queue import Queue, Empty
from urllib.parse import quote

_FRONTEND_DIR = os.path.dirname(os.path.abspath(__file__))
_APP_DIR = os.path.dirname(_FRONTEND_DIR)
_BACKEND_DIR = os.path.join(_APP_DIR, "backend")
_GUI_ROOT = os.path.dirname(_APP_DIR)
_V3_ROOT = os.path.dirname(_GUI_ROOT)
for _path in (_BACKEND_DIR, _FRONTEND_DIR, _APP_DIR, _GUI_ROOT, _V3_ROOT):
    if getattr(sys, "frozen", False) and _path == _V3_ROOT:
        continue  # frozen: _V3_ROOT would be the temp folder's parent
    if _path not in sys.path:
        sys.path.insert(0, _path)

try:
    import winsound
    HAS_WINSOUND = True
except ImportError:
    HAS_WINSOUND = False

try:
    import aiohttp as _aiohttp_check  # noqa: F401
    HAS_AIOHTTP = True
except ImportError:
    HAS_AIOHTTP = False

try:
    from app.auth_presence import resolve_discord_presence
except Exception:
    resolve_discord_presence = None  # type: ignore

# Predictor / stat-engine modules (backend/ dir)
# Note: _BACKEND_DIR and _FRONTEND_DIR are both added to sys.path; _MODULES_DIR
# was a duplicate alias for _BACKEND_DIR and has been removed.
try:
    if _BACKEND_DIR not in sys.path:
        sys.path.insert(0, _BACKEND_DIR)
    if _FRONTEND_DIR not in sys.path:
        sys.path.insert(0, _FRONTEND_DIR)
    try:
        from app.backend.timeseries_collector import TimeseriesCollector
        from app.backend.predictor import run_all_predictions
    except Exception:
        TimeseriesCollector = importlib.import_module("timeseries_collector").TimeseriesCollector
        run_all_predictions = importlib.import_module("predictor").run_all_predictions
    HAS_PREDICTOR = True
except Exception as _pred_err:
    HAS_PREDICTOR = False
    TimeseriesCollector = None   # type: ignore
    run_all_predictions = None   # type: ignore
    logging.warning("Predictor modules not loaded: %s", _pred_err)

try:  # HCW: master switch for Hardcore Worlds (RYUREX_HCW=0 turns it off everywhere)
    from app.backend import hcw as _hcw
except Exception:  # pragma: no cover - flat import layout
    import hcw as _hcw  # type: ignore

try:
    try:
        from app.backend.analysis_engine import run_full_scan as _run_full_scan
        from app.backend.wiki_client import WikiClient as _WikiClient
        from app.backend.timeseries_cache import get_or_fetch as _ts_get_or_fetch
    except Exception:
        _run_full_scan = importlib.import_module("analysis_engine").run_full_scan
        _WikiClient = importlib.import_module("wiki_client").WikiClient
        _ts_get_or_fetch = importlib.import_module("timeseries_cache").get_or_fetch
    HAS_STAT_ENGINE = True
except Exception as _se_err:
    HAS_STAT_ENGINE = False
    _run_full_scan  = None  # type: ignore
    _WikiClient     = None  # type: ignore
    _ts_get_or_fetch = None  # type: ignore
    logging.warning("Stat-engine modules not loaded: %s", _se_err)

try:
    try:
        from app.backend.slot_advisor import list_characters as _fu_list_characters
        from app.backend.slot_advisor import current_offers as _fu_current_offers
        from app.backend.slot_advisor import analyze_offers as _fu_analyze_offers
        from app.backend.slot_advisor import free_slots as _fu_free_slots
    except Exception:
        _slot_advisor_mod = importlib.import_module("slot_advisor")
        _fu_list_characters = _slot_advisor_mod.list_characters
        _fu_current_offers = _slot_advisor_mod.current_offers
        _fu_analyze_offers = _slot_advisor_mod.analyze_offers
        _fu_free_slots = _slot_advisor_mod.free_slots
    HAS_SLOT_ADVISOR = True
except Exception as _sa_err:
    HAS_SLOT_ADVISOR = False
    _fu_list_characters = lambda: []  # type: ignore
    _fu_current_offers  = lambda *a, **k: []  # type: ignore
    _fu_analyze_offers  = lambda *a, **k: []  # type: ignore
    _fu_free_slots      = lambda *a, **k: 0   # type: ignore
    logging.warning("slot_advisor module not loaded: %s", _sa_err)

try:
    try:
        from app.backend.snipe import compute_snipe_candidates as _compute_snipe_candidates
    except Exception:
        _compute_snipe_candidates = importlib.import_module("snipe").compute_snipe_candidates
    HAS_SNIPE = True
except Exception as _sn_err:
    HAS_SNIPE = False
    _compute_snipe_candidates = None  # type: ignore
    logging.warning("snipe module not loaded: %s", _sn_err)

try:
    try:
        from app.backend.conversion import compute_conversions as _compute_conversions_fn
    except Exception:
        _compute_conversions_fn = importlib.import_module("conversion").compute_conversions
    HAS_CONVERSION = True
except Exception as _conv_err:
    HAS_CONVERSION = False
    _compute_conversions_fn = None  # type: ignore
    logging.warning("conversion module not loaded: %s", _conv_err)

try:
    try:
        from app.backend.herb_craft import compute_herb_profits as _compute_herb_profits_fn
        from app.backend.herb_craft import compute_craft_profits as _compute_craft_profits_fn
    except Exception:
        _herb_craft_mod = importlib.import_module("herb_craft")
        _compute_herb_profits_fn = _herb_craft_mod.compute_herb_profits
        _compute_craft_profits_fn = _herb_craft_mod.compute_craft_profits
    HAS_HERB_CRAFT = True
except Exception as _hc_err:
    HAS_HERB_CRAFT = False
    _compute_herb_profits_fn  = None  # type: ignore
    _compute_craft_profits_fn = None  # type: ignore
    logging.warning("herb_craft module not loaded: %s", _hc_err)

try:
    from app import local_stack
except ImportError:
    import local_stack
from app.backend.srv.atomic_io import atomic_write_json, keep_outside_changes

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from app.backend.runtime_paths import writable_root as _writable_root, bundle_root as _bundle_root, edition_root
except ImportError:
    from runtime_paths import writable_root as _writable_root, bundle_root as _bundle_root, edition_root
_ASSETS_DIR = os.path.join(_bundle_root(BASE_DIR), "assets")  # read-only bundled icons
if edition_root() and not getattr(sys, "frozen", False):
    _ASSETS_DIR = os.path.join(_APP_DIR, "assets")  # Python edition: the icons are beside the program files
BASE_DIR = _writable_root(BASE_DIR)  # both editions: data, config and logs live in the edition's folder
# BASE_DIR = apps/ryurex-v3/gui (dirname x3 from gui/app/frontend/flipper.py)
# V3_ROOT  = apps/ryurex-v3     (one level up from gui/)
V3_ROOT = os.path.dirname(BASE_DIR)
WEB_ROOT = os.path.join(V3_ROOT, "web")
DATA_DIR = os.path.join(BASE_DIR, "data")
CACHE_DIR = os.path.join(DATA_DIR, "cache")
CONFIG_DIR = os.path.join(BASE_DIR, "config")
LOGS_DIR = os.environ.get("RYUREX_LOG_DIR") or os.path.join(BASE_DIR if edition_root() else V3_ROOT, "logs")
for d in [DATA_DIR, CACHE_DIR, CONFIG_DIR, LOGS_DIR]:
    os.makedirs(d, exist_ok=True)

BASE = "https://prices.runescape.wiki/api/v1/osrs"
CONFIG_FILE = os.path.join(CONFIG_DIR, "ryurex_flipper_config.json")
DB_FILE = os.path.join(DATA_DIR, "ryurex_flipper.db")
FLIPPING_PANEL_DEFAULT_WIDTH = 280
FLIP_RESULTS_FIXED_N = 500
ANALYTICS_AUTO_LATEST_SEC = 60
ANALYTICS_AUTO_5M_SEC = 300
ANALYTICS_AUTO_1H_SEC = 3600

# Set True locally when debugging flip-row rejection reasons.
# Guarded here so the per-item List[str] allocation and f-string
# formatting in _build_flip_row are skipped entirely in production.
_DEBUG_FLIP: bool = False


def _kill_processes_on_local_port(port: int) -> None:
    target = str(int(port))
    pid_values: set[int] = set()

    if sys.platform == "win32":
        result = subprocess.run(
            ["netstat", "-a", "-n", "-o"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        for raw_line in (result.stdout or "").splitlines():
            line = raw_line.strip()
            if not line or ":" not in line:
                continue
            parts = line.split()
            if len(parts) < 5:
                continue
            local_addr = parts[1]
            pid_token = parts[-1]
            if not local_addr.endswith(f":{target}"):
                continue
            if pid_token.isdigit():
                pid_values.add(int(pid_token))
        for pid in sorted(pid_values):
            subprocess.run(
                ["taskkill", "/F", "/PID", str(pid)],
                capture_output=True,
                timeout=10,
            )
        return

    result = subprocess.run(
        ["lsof", "-ti", f":{target}"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    for raw_pid in (result.stdout or "").splitlines():
        pid_text = raw_pid.strip()
        if pid_text.isdigit():
            subprocess.run(["kill", "-9", pid_text], capture_output=True, timeout=10)


def _wait_http_ready(url: str, timeout_sec: float = 15.0, interval_sec: float = 0.5) -> bool:
    deadline = time.time() + max(1.0, float(timeout_sec))
    while time.time() < deadline:
        try:
            response = requests.get(url, timeout=1.0)
            if response.status_code == 200:
                return True
        except Exception:
            pass
        time.sleep(max(0.1, float(interval_sec)))
    return False


def _http_ok(url: str, timeout_sec: float = 1.0) -> bool:
    """Single quick health probe (no waiting). Never answered from the app's web cache."""
    from app.backend.container_sync import local_call
    return local_call(url, timeout=timeout_sec)[0] == 200


def _resolve_local_python_command(*roots: str) -> List[str]:
    candidates: List[str] = []
    for root in roots:
        if not root:
            continue
        candidates.extend([
            os.path.join(root, ".venv", "Scripts", "python.exe"),
            os.path.join(root, "venv", "Scripts", "python.exe"),
            os.path.join(root, ".venv", "bin", "python"),
            os.path.join(root, "venv", "bin", "python"),
        ])
    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            return [candidate]

    exe_name = os.path.basename(sys.executable or "").lower()
    if sys.executable and os.path.exists(sys.executable) and exe_name.startswith("python"):
        return [sys.executable]

    python3_cmd = shutil.which("python3")
    if python3_cmd:
        return [python3_cmd]

    python_cmd = shutil.which("python")
    if python_cmd:
        return [python_cmd]

    if sys.platform == "win32":
        return ["py", "-3.10"]

    return [sys.executable]


def _process_alive(proc: Any) -> bool:
    return proc is not None and proc.poll() is None


def _stop_process_tree(proc: Any, timeout_sec: float = 10.0) -> None:
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            capture_output=True,
            timeout=timeout_sec,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    else:
        proc.terminate()
    proc.wait(timeout=timeout_sec)


def _resolve_discord_status() -> Tuple[str, str]:
    if resolve_discord_presence is None:
        return "Not Authorized", "#ff5c7a"
    presence = resolve_discord_presence(
        cache_root=os.path.join(DATA_DIR, "cache"),
        default_online=False,
        default_auth="webhook",
        default_status_text="Discord: offline",
        logger=logging.getLogger("RYUREX"),
        log_level="debug",
    )
    status_text = str(presence.get("discord_status_text", "Discord: offline") or "Discord: offline")
    if status_text.startswith("Discord: "):
        status_text = status_text[len("Discord: "):]
    if status_text.startswith("Authorized"):
        return status_text, "#2ecc71"
    if status_text == "Expired":
        return status_text, "#ffb020"
    if status_text == "Unauthorized":
        return status_text, "#ff5c7a"
    return "Not Authorized", "#ff5c7a"

def _roll_log(name: str, max_bytes: int = 5_000_000) -> None:
    """Move a log that has grown too large aside, keeping one older copy."""
    path = os.path.join(LOGS_DIR, name)
    try:
        if os.path.getsize(path) > max_bytes:
            os.replace(path, path + ".1")
    except OSError:
        pass  # no log yet, or another program has it open: try again next start


for _log_name in ("flipper.log", "crash.log", "fatal.log"):
    _roll_log(_log_name)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    filename=os.path.join(LOGS_DIR, "flipper.log"),
    filemode="a"
)

CRASH_LOG_FILE = os.path.join(LOGS_DIR, "crash.log")
FATAL_LOG_FILE = os.path.join(LOGS_DIR, "fatal.log")

_FAULT_HANDLER_STREAM = None
try:
    _FAULT_HANDLER_STREAM = open(FATAL_LOG_FILE, "a", encoding="utf-8")
    _FAULT_HANDLER_STREAM.write(
        f"\n{'='*80}\nFAULTHANDLER ATTACHED at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n{'='*80}\n"
    )
    _FAULT_HANDLER_STREAM.flush()
    faulthandler.enable(file=_FAULT_HANDLER_STREAM, all_threads=True)
except Exception as _fh_err:
    logging.getLogger("RYUREX").warning("Failed to enable faulthandler: %s", _fh_err)


@atexit.register
def _close_fault_stream() -> None:
    try:
        if _FAULT_HANDLER_STREAM:
            _FAULT_HANDLER_STREAM.flush()
            _FAULT_HANDLER_STREAM.close()
    except Exception as _close_err:
        logging.getLogger("RYUREX").debug("Failed closing faulthandler stream: %s", _close_err)

_console_handler = logging.StreamHandler(sys.stderr)
_console_handler.setLevel(logging.DEBUG)
_console_handler.setFormatter(logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))
logging.getLogger("RYUREX").addHandler(_console_handler)
logging.getLogger("RYUREX").setLevel(logging.DEBUG)


def _write_crash(exc_type, exc_value, exc_tb) -> None:
    """Write a full traceback to crash.log and stderr, then re-raise."""
    import traceback as _tb
    lines = _tb.format_exception(exc_type, exc_value, exc_tb)
    msg = "".join(lines)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    header = f"\n{'='*80}\nCRASH at {timestamp}\n{'='*80}\n"
    _roll_log("crash.log")  # an error that keeps repeating must not fill the disk
    try:
        with open(CRASH_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(header + msg)
    except OSError as e:
        print(f"Failed to write crash log file: {e}", file=sys.stderr, flush=True)
    print(header + msg, file=sys.stderr, flush=True)
    # Also push to the root logger so it lands in flipper.log
    logging.getLogger("RYUREX").critical("Unhandled exception:\n%s", msg)


def _excepthook(exc_type, exc_value, exc_tb):
    """Global sys.excepthook — catches anything that escapes all try/excepts."""
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_tb)
        return
    _write_crash(exc_type, exc_value, exc_tb)


sys.excepthook = _excepthook


def _threading_excepthook(args: threading.ExceptHookArgs) -> None:
    """Catch unhandled exceptions from ALL daemon/background threads."""
    if args.exc_type is SystemExit:
        return
    _write_crash(args.exc_type, args.exc_value, args.exc_traceback)
    logging.getLogger("RYUREX").critical(
        "Unhandled exception in thread '%s': %s",
        getattr(args.thread, 'name', '?'),
        args.exc_value,
    )


threading.excepthook = _threading_excepthook

TREE_DATA = [
    {"name": "Yew", "id_seed": 5315, "id_sap": 5373},
    {"name": "Magic", "id_seed": 5316, "id_sap": 5374},
    {"name": "Palm", "id_seed": 5289, "id_sap": 5502},
    {"name": "Dragonfruit", "id_seed": 22877, "id_sap": 22866},
    {"name": "Celastrus", "id_seed": 22869, "id_sap": 22856},
    {"name": "Redwood", "id_seed": 22871, "id_sap": 22859},
    {"name": "Rosewood", "id_seed": 31551, "id_sap": 31508},
]

POTIONS = [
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

try:
    from app.backend import potion_decant as _potion_decant
except Exception:  # pragma: no cover - the desktop app still starts without the decant model
    _potion_decant = None

try:
    requests_cache.install_cache(os.path.join(DATA_DIR, "api_cache"), expire_after=300)
except Exception as e:
    logging.warning(f"Failed to install request cache: {e}")

try:
    from app.frontend.flipper_utils import (
        ge_tax,
        resale_cost,
        choose_prices,
        extract_timeseries_df,
        extract_latest_df,
        safe_int,
        safe_float,
        make_slug,
        humanize_time,
        calculate_price_stability,
        calculate_confidence,
        trade_quality as _trade_quality,
        calculate_recommended_qty,
        estimate_sell_time,
        live_trend,
        roll_spread,
    )
    from app.backend.flipper_api_notifier import get_json, DiscordNotifier
    from app.backend.flipper_api_notifier import set_world as _notifier_set_world  # HCW: price feed per economy
    from app.backend.flipper_archive_stats import (
        archive_latest_snapshot as _archive_latest_snapshot,
        archive_timeseries as _archive_timeseries,
        get_price_history as _get_price_history,
        compute_price_summary as _compute_price_summary,
        get_db_stats as _get_db_stats,
        analytics_archive_latest as _analytics_archive_latest,
        analytics_archive_timeseries_dialog as _analytics_archive_timeseries_dialog,
        analytics_query_item_history as _analytics_query_item_history,
    )
    from app.frontend.flipper_tabs_flipping_favorites import apply_flipping_favorites_overrides
    from app.backend import chart_colours as _chart_colours
    from app.frontend.flipper_tabs_alerter_settings import apply_alerter_settings_overrides, set_runtime_flags as _set_alerter_settings_runtime_flags
    from app.frontend.flipper_tabs_analytics_dip import apply_analytics_dip_overrides, set_runtime_flags as _set_analytics_dip_runtime_flags
    from app.frontend.flipper_tab_slot_advisor import apply_slot_advisor_overrides, set_runtime_flags as _set_slot_advisor_runtime_flags
    from app.frontend.flipper_tabs_snipe_conversion import apply_snipe_conversion_overrides, set_runtime_flags as _set_snipe_conversion_runtime_flags
    from app.frontend.flipper_tab_market_intel import apply_market_intel_overrides
    from app.frontend.flipper_tab_potions_tracker import apply_potions_tracker_overrides
    from app.frontend.flipper_container import apply_container_methods, docker_edition
    from app.frontend.flipper_tab_runelite_dashboard import setup_runelite_dashboard
except Exception:
    _flipper_utils_mod = importlib.import_module("flipper_utils")
    ge_tax = _flipper_utils_mod.ge_tax
    resale_cost = _flipper_utils_mod.resale_cost
    choose_prices = _flipper_utils_mod.choose_prices
    extract_timeseries_df = _flipper_utils_mod.extract_timeseries_df
    extract_latest_df = _flipper_utils_mod.extract_latest_df
    safe_int = _flipper_utils_mod.safe_int
    safe_float = _flipper_utils_mod.safe_float
    make_slug = _flipper_utils_mod.make_slug
    humanize_time = _flipper_utils_mod.humanize_time
    calculate_price_stability = _flipper_utils_mod.calculate_price_stability
    calculate_confidence = _flipper_utils_mod.calculate_confidence
    calculate_recommended_qty = _flipper_utils_mod.calculate_recommended_qty
    estimate_sell_time = _flipper_utils_mod.estimate_sell_time
    live_trend = _flipper_utils_mod.live_trend
    roll_spread = _flipper_utils_mod.roll_spread

    _api_notifier_mod = importlib.import_module("flipper_api_notifier")
    get_json = _api_notifier_mod.get_json
    DiscordNotifier = _api_notifier_mod.DiscordNotifier
    _notifier_set_world = _api_notifier_mod.set_world  # HCW: price feed per economy

    _archive_stats_mod = importlib.import_module("flipper_archive_stats")
    _archive_latest_snapshot = _archive_stats_mod.archive_latest_snapshot
    _archive_timeseries = _archive_stats_mod.archive_timeseries
    _get_price_history = _archive_stats_mod.get_price_history
    _compute_price_summary = _archive_stats_mod.compute_price_summary
    _get_db_stats = _archive_stats_mod.get_db_stats
    _analytics_archive_latest = _archive_stats_mod.analytics_archive_latest
    _analytics_archive_timeseries_dialog = _archive_stats_mod.analytics_archive_timeseries_dialog
    _analytics_query_item_history = _archive_stats_mod.analytics_query_item_history

    apply_flipping_favorites_overrides = importlib.import_module("flipper_tabs_flipping_favorites").apply_flipping_favorites_overrides
    _alerter_mod = importlib.import_module("flipper_tabs_alerter_settings")
    apply_alerter_settings_overrides = _alerter_mod.apply_alerter_settings_overrides
    _set_alerter_settings_runtime_flags = _alerter_mod.set_runtime_flags
    _analytics_dip_mod = importlib.import_module("flipper_tabs_analytics_dip")
    apply_analytics_dip_overrides = _analytics_dip_mod.apply_analytics_dip_overrides
    _set_analytics_dip_runtime_flags = _analytics_dip_mod.set_runtime_flags
    _slot_advisor_frontend_mod = importlib.import_module("flipper_tab_slot_advisor")
    apply_slot_advisor_overrides = _slot_advisor_frontend_mod.apply_slot_advisor_overrides
    _set_slot_advisor_runtime_flags = _slot_advisor_frontend_mod.set_runtime_flags
    _snipe_conversion_mod = importlib.import_module("flipper_tabs_snipe_conversion")
    apply_snipe_conversion_overrides = _snipe_conversion_mod.apply_snipe_conversion_overrides
    _set_snipe_conversion_runtime_flags = _snipe_conversion_mod.set_runtime_flags
    apply_market_intel_overrides = importlib.import_module("flipper_tab_market_intel").apply_market_intel_overrides
    apply_potions_tracker_overrides = importlib.import_module("flipper_tab_potions_tracker").apply_potions_tracker_overrides
    _container_mod = importlib.import_module("flipper_container")
    apply_container_methods, docker_edition = _container_mod.apply_container_methods, _container_mod.docker_edition
    setup_runelite_dashboard = importlib.import_module("flipper_tab_runelite_dashboard").setup_runelite_dashboard
    _chart_colours = importlib.import_module("chart_colours")

def _remote_base_mode_from_config(cfg) -> str:
    """vps / local / custom for the desktop config (older configs only have a URL)."""
    try:
        from app.backend.remote_base import mode_from_config
    except ImportError:
        from remote_base import mode_from_config  # type: ignore
    return mode_from_config(cfg if isinstance(cfg, dict) else {})


class UltimateFlipper:
    # Set to False to re-enable all tab auto-refresh timers
    _AUTO_REFRESH_DISABLED: bool = True

    def init_tracker_db(self):
        """Initialize the tracker database (stub)."""
        # Implement actual DB logic as needed
        pass

    def open_tracker_modal(self, item_id, item_name):
        """Open a modal dialog to track an item (add to favorites or tracker DB)."""
        modal = tk.Toplevel(self.root)
        modal.title(f"Track Item: {item_name}")
        modal.geometry("350x180")
        modal.transient(self.root)
        modal.grab_set()
        ttk.Label(modal, text=f"Track item: {item_name}", font=("Segoe UI", 12, "bold")).pack(pady=10)
        ttk.Label(modal, text=f"Item ID: {item_id}").pack(pady=2)
        notes_label = ttk.Label(modal, text="Notes (optional):")
        notes_label.pack(pady=(10,2))
        notes_entry = ttk.Entry(modal, width=35)
        notes_entry.pack(pady=2)
        def save():
            notes = notes_entry.get()
            # self.favorites is a list of {"id": int, "name": str} dicts —
            # check by ID, not direct list membership.
            if hasattr(self, "favorites") and item_id not in {f["id"] for f in self.favorites if isinstance(f, dict)}:
                self.favorites.append({"id": item_id, "name": item_name})
                if hasattr(self, "refresh_favorites"):
                    self.refresh_favorites()
            # Optionally, add to tracker DB here
            messagebox.showinfo("Tracked", f"{item_name} is now tracked!\nNotes: {notes}")
            modal.destroy()
        ttk.Button(modal, text="Track Item", command=save).pack(pady=10)
        ttk.Button(modal, text="Cancel", command=modal.destroy).pack()
    def load_filter_values(self):
        """Restore saved filter entry widgets from config on startup / after import."""
        try:
            # Simple text entries: read value from self.config and push into widget
            _entry_map = {
                "n":       ("n_entry",       str(FLIP_RESULTS_FIXED_N)),
                "aggr":    ("aggr_entry",     "0.10"),
                "min_vol": ("min_vol_entry",  "20000"),
            }
            for _key, (_attr, _default) in _entry_map.items():
                if hasattr(self, _attr):
                    try:
                        _val = str(self.config.get(_key, _default)).strip()
                        _w = getattr(self, _attr)
                        _w.delete(0, tk.END)
                        _w.insert(0, _val or _default)
                    except Exception as _entry_exc:
                        self.logger.debug("Failed restoring filter '%s': %s", _key, _entry_exc)

            # Bank: stored as raw GP in config, displayed in M (integer) in the widget
            if hasattr(self, "bank_entry"):
                try:
                    _gp = safe_int(self.config.get("bank", "1000000000"), 1_000_000_000)
                    _mills = max(0, _gp // 1_000_000)
                    self.bank_entry.delete(0, tk.END)
                    self.bank_entry.insert(0, str(_mills))
                except Exception as _bank_exc:
                    self.logger.debug("Failed restoring bank widget value: %s", _bank_exc)

            # Data-age: stored as minutes in config, rendered as a preset label
            if hasattr(self, "data_age_preset_var") and hasattr(self, "_data_age_label_from_minutes"):
                try:
                    _age_min = safe_int(self.config.get("max_data_age_min", 30), 30)
                    self.data_age_preset_var.set(self._data_age_label_from_minutes(_age_min))
                    if hasattr(self, "_refresh_data_age_button_states"):
                        self._refresh_data_age_button_states()
                except Exception as _age_exc:
                    self.logger.debug("Failed restoring data-age preset: %s", _age_exc)
        except Exception:
            self.logger.debug("load_filter_values failed", exc_info=True)

    def _load_remote_api_base_from_env(self) -> str:
        try:
            from dotenv import load_dotenv
            load_dotenv(override=False)
        except Exception:
            return ""

        for key in ("REMOTE_SYNC_BASE_URL", "USER_REMOTE_BASE_URL", "RYUREX_REMOTE_BASE_URL"):
            value = str(os.getenv(key, "")).strip().strip('"').strip("'")
            if value:
                return value.rstrip("/")
        return ""

    # (Removed duplicate __init__ and moved notification settings into the main __init__)
    def __init__(self, api_process=None):
        self._api_process = api_process
        self._head_process = None
        self._web_process = None
        self._local_stack_autostart_started = False
        self._proc_lock = threading.Lock()  # guards the three local service processes
        self._service_job = local_stack.ServiceJob()  # Windows ends the services when this app ends, even in a crash
        self._closing = False
        self._local_dash_busy = False
        self._local_start_error = ""
        self._config_file_lock = threading.Lock()
        self._config_seen: Dict[str, Any] = {}  # the settings as this app last read or wrote them
        self.root = tk.Tk()
        try:
            self.root.report_callback_exception = self._tk_report_callback_exception
        except Exception:
            logging.getLogger("RYUREX").exception("Failed to install Tk callback exception hook")
        self.root.title("RYUREX Ultimate Flipper - FINAL")
        self._maximize_root_window()
        # Tabs auto-refresh on selection via <<NotebookTabChanged>> — no startup flood.
        # Logging — basicConfig already called at module scope; this second call
        # is a no-op (root logger already has handlers) so it is removed.
        self.logger = logging.getLogger("RYUREX")
        self.logger.info("Starting UltimateFlipper")

        # DB initialization
        self._db_lock = threading.Lock()  # guards self.conn against concurrent bg-thread access
        self.init_db()
        self._web_alert_poll_job: Optional[str] = None
        self.root.after(5000, self._poll_web_alerts)
        # Liveness / shutdown coordination flags (checked by background threads)
        self._db_alive: bool = True       # set False in cleanup() before conn.close()
        self._app_running: bool = True    # set False in cleanup() to stop watchdog
        # Set favicon priority: Local favicon ICO (Windows) > Local app icon PNG > Network PNG > Fallback R logo
        try:
            icon_img = None
            local_ico_path = os.path.join(_ASSETS_DIR, "favicon.ico")
            local_icon_path = os.path.join(_ASSETS_DIR, "icon-192.png")

            if os.name == "nt" and os.path.exists(local_ico_path):
                try:
                    self.root.iconbitmap(default=local_ico_path)
                except Exception:
                    self.logger.debug("iconbitmap(.ico) failed; continuing with iconphoto fallback.", exc_info=True)
            
            if os.path.exists(local_icon_path):
                icon_img = Image.open(local_icon_path)
                icon_img.load()
            else:
                try:
                    resp = requests.get("https://i.imgur.com/Cyo66VU.png", timeout=8)
                    resp.raise_for_status()
                    icon_img = Image.open(BytesIO(resp.content))
                    icon_img.load()
                except Exception:
                    icon_img = Image.new("RGBA", (32, 32), "#1e1e1e")
                    drw = ImageDraw.Draw(icon_img)
                    drw.rounded_rectangle((2, 2, 30, 30), radius=6, fill="#004c99")
                    drw.text((11, 7), "R", fill="#ffffff")

            self._app_icon_photo = ImageTk.PhotoImage(icon_img)
            self.root.iconphoto(True, self._app_icon_photo)
        except Exception:
            self.logger.debug("Icon setup skipped on this platform.", exc_info=True)

        self.default_colors = {
            # ── V1 web night palette (aligned to globals.css) ──────────────────
            "background":    "#0f1115",   # --color-bg
            "foreground":    "#e6ecff",   # --color-text
            "secondary_fg":  "#9fb1d6",   # --color-muted
            "button_bg":     "#171a21",   # --color-panel
            "active_bg":     "#1d2230",   # --color-panel2
            "tree_bg":       "#171a21",   # --color-panel
            "heading_bg":    "#1d2230",   # --color-panel2
            "selected":      "#1a3a5c",   # accent-tinted selection
            "tab_bg":        "#171a21",   # --color-panel
            "selected_tab":  "#112240",   # accent-tinted dark tab
            "tab_fg":        "#9fb1d6",   # --color-muted
            "time_fg":       "#9fb1d6",   # --color-muted
        }
        self.config = self.load_config()
        # New notification settings (must be set before any UI setup)
        self.notify_potions = self.config.get("notify_potions", self.config.get("notify_potions_saplings", False))
        self.potions_value = self.config.get("potions_value", self.config.get("potions_saplings_value", 200000))
        self.notify_saplings = self.config.get("notify_saplings", self.config.get("notify_profit_call", False))
        self.saplings_value = self.config.get("saplings_value", self.config.get("profit_call_value", 400000))
        self.notify_sets = self.config.get("notify_sets", self.config.get("notify_sets_godswords", False))
        self.sets_value = self.config.get("sets_value", self.config.get("sets_godswords_value", 200000))
        self.notify_godswords = self.config.get("notify_godswords", self.config.get("notify_sets_godswords", False))
        self.godswords_value = self.config.get("godswords_value", self.config.get("sets_godswords_value", 200000))
        self.notify_crafting = self.config.get("notify_crafting", False)
        self.crafting_value = self.config.get("crafting_value", 200000)
        self.notify_herb = self.config.get("notify_herb", False)
        self.herb_value = self.config.get("herb_value", 200000)
        self.notify_high_alch = self.config.get("notify_high_alch", False)
        legacy_high_alch_value = safe_int(self.config.get("high_alch_value", 400), 400)
        if legacy_high_alch_value > 10000:
            legacy_high_alch_value = max(1, legacy_high_alch_value // 1000)
        self.high_alch_value = legacy_high_alch_value
        self.conversion_alert_cooldown = self.config.get(
            "conversion_alert_cooldown",
            self.config.get("profit_call_cooldown", self.config.get("potions_saplings_cooldown", 30)),
        )
        self.colors = self.config.get("colors", self.default_colors.copy())
        self.blocklist = self.config.get("blocklist", [])
        raw_alerts = self.config.get("alerts", [])
        self.alerts = [
            self._normalize_standard_alert(alert)
            for alert in raw_alerts
            if isinstance(alert, dict)
        ]
        _raw_favs = self.config.get("favorites", [])
        self.favorites = [
            (f["id"] if isinstance(f, dict) else int(f))
            for f in _raw_favs
            if (isinstance(f, dict) and "id" in f) or (not isinstance(f, dict))
        ]
        self.hidden_potions = self.config.get("hidden_potions", {})
        self.hidden_trees = self.config.get("hidden_trees", {})
        self.min_potion_profit = self.config.get("min_potion_profit", 250000)
        self.potion_share_pct = int(self.config.get("potion_share_pct", 10) or 10)
        self.min_sapling_profit = self.config.get("min_sapling_profit", 400000)
        # For notification cooldowns
        self.last_potions_saplings_notification = 0
        self.last_profit_call_notification = 0
        self.notification_sound = self.config.get("notification_sound", "")
        self.volume_spike_multiplier = self.config.get("volume_spike_multiplier", 5.0)
        self.discord_webhook_url = self.config.get("discord_webhook_url", "")
        self.discord_enabled = self.config.get("discord_enabled", False)
        self.discord_price_alerts = self.config.get("discord_price_alerts", True)
        self.dump_alert_channel_id = str(self.config.get("dump_alert_channel_id", "")).strip()
        self.api_connection_enabled = bool(self.config.get("api_connection_enabled", False))
        # RuneLite data comes from the Ryurex plugin only
        self.runelite_source = "ryurex"  # the Ryurex plugin is the only RuneLite data source
        self.user_api_key = str(self.config.get("user_api_key", "")).strip()
        self.remote_api_base_url = str(
            self.config.get("remote_api_base_url", self.config.get("remote_site_url", ""))
        ).strip().rstrip("/")
        if not self.remote_api_base_url:
            self.remote_api_base_url = self._load_remote_api_base_from_env()
        self.remote_base_mode = _remote_base_mode_from_config(self.config)
        self.item_link_target = self._normalize_item_link_target(
            self.config.get("item_link_target", "live-web")
        )
        cfg_fleet_path = str(self.config.get("local_fleet_script_path", "")).strip()
        self.local_fleet_script_path = self._resolve_local_fleet_script_path(cfg_fleet_path) or self._default_local_fleet_script_path()
        # Removed: discord_flip_completed, discord_profit_milestones, discord_milestone_value

        # Initialize Discord notifier
        self.discord_notifier = DiscordNotifier(webhook_url=self.discord_webhook_url)
        if self.discord_enabled and self.discord_webhook_url:
            self.discord_notifier.start()
            self.logger.info("Discord webhook notifications enabled")

        # Timeseries collector state
        self.collect_ts_enabled = self.config.get("collect_ts_enabled", False)
        self._ts_running    = False
        self._ts_collector  = None
        # Game economy shown by the price-driven tabs: "main" or "hc" (Hardcore Worlds, separate GE)
        # HCW: on/off setting (Settings tab) + the last chosen economy, both remembered between runs
        self.hcw_enabled    = bool(self.config.get("hcw_enabled", True)) and _hcw.ENABLED
        self.world          = "hc" if (self.hcw_enabled and self.config.get("world") == "hc") else "main"
        _notifier_set_world(self.world)  # every get_json() price call now reads this economy
        # Stat-engine score cache {results, timestamp}
        self._se_cache      = []
        self._se_cache_ts   = 0.0
        self._se_cache_key: Optional[Tuple[Any, ...]] = None
        self._discord_alert_last_sent: Dict[str, float] = {}
        self._discord_alert_lock = threading.Lock()
        self._signal_alert_lock = threading.Lock()
        self._snipe_recent_seen: Dict[int, float] = {}
        self._snipe_recent_lock = threading.Lock()
        if HAS_PREDICTOR and self.collect_ts_enabled:
            self._start_ts_collector()

        self.mapping = self.fetch_mapping()
        self.item_name_map = {item["id"]: item["name"] for item in self.mapping if "id" in item}
        self.item_map = {item["id"]: item for item in self.mapping if "id" in item}

        self.timestep_var = tk.StringVar(value="6h")
        self.search_var = tk.StringVar()
        self.fav_search_var = tk.StringVar()
        self.fav_add_search_var = tk.StringVar()
        self.alert_search_var = tk.StringVar()
        self.preset_var = tk.StringVar(value=self.config.get("active_preset", "Custom"))
        self.preset_filters: Dict[str, Any] = self.config.get("preset_filters", {})
        self.custom_presets: Dict[str, Dict[str, Any]] = self.config.get("custom_presets", {})
        self.data_age_preset_var = tk.StringVar(
            value=self._data_age_label_from_minutes(safe_int(self.config.get("max_data_age_min", 30), 30))
        )

        self.all_results = []
        self.filtered_results = []
        self.column_filters = {}
        self.fav_column_filters = {}
        self.url_map = {}
        self.sort_keys = []
        self.fav_all_results = []
        self.fav_filtered_results = []
        self.compact_tabs_mode_var = tk.BooleanVar(value=bool(self.config.get("compact_tabs_mode", False)))
        self._focus_tabs_enabled = False  # kept for future reuse; currently disabled by request

        # --- Settings Toplevel (hidden until button clicked) ---
        self._settings_win = tk.Toplevel(self.root)
        self._settings_win.title("\u2699  RYUREX Flipper \u2014 Settings")
        self._settings_win.geometry("980x750")
        self._settings_win.resizable(True, True)
        self._settings_win.protocol("WM_DELETE_WINDOW", self._settings_win.withdraw)
        self._settings_win.withdraw()
        # settings_frame points to the Toplevel so setup_settings_tab() builds inside it
        self.settings_frame = self._settings_win

        # Bottom bar (packed BEFORE notebook so it stays anchored at bottom)
        self.buymeacoffee_url = str(self.config.get("buymeacoffee_url", "https://buymeacoffee.com/ryurex"))
        self.buymeacoffee_label = ttk.Label(self.root, text="☕ Buy me a coffee", cursor="hand2")
        self.buymeacoffee_label.pack(side="bottom", pady=(0, 0))
        self.buymeacoffee_label.bind("<Button-1>", self.open_buymeacoffee)

        _status_colors = self.colors if isinstance(self.colors, dict) else {}
        status_bg = _status_colors.get("background", "#0f1115")
        base_fg = _status_colors.get("foreground", "#e6ecff")

        self.status_line = tk.Frame(self.root, bg=status_bg)
        self.status_line.pack(side="bottom", fill="x", pady=(0, 0))
        self.status_line_center = tk.Frame(self.status_line, bg=status_bg)
        self.status_line_center.pack(anchor="center")

        self.lbl_status_client = tk.Label(
            self.status_line_center,
            text="Client: Checking",
            fg=base_fg,
            bg=status_bg,
            font=("Segoe UI", 9, "bold"),
        )
        # Not shown: "Client" was judged from old RuneLite character files and read "Stale" while the plugin was
        # connected. The "RuneLite Plugin" label next to it is the real link status. Kept so other code still works.
        # self.lbl_status_client.pack(side="left", padx=(0, 12))
        self.lbl_status_remote = tk.Label(
            self.status_line_center,
            text="Remote: Checking",
            fg=base_fg,
            bg=status_bg,
            font=("Segoe UI", 9, "bold"),
        )
        self.lbl_status_remote.pack(side="left", padx=(0, 12))
        self.lbl_status_localweb = tk.Label(
            self.status_line_center,
            text="Local Web: Checking...",
            fg=base_fg,
            bg=status_bg,
            font=("Segoe UI", 9, "bold"),
        )
        self.lbl_status_localweb.pack(side="left")
        self.lbl_status_dashboard = tk.Label(
            self.status_line_center,
            text="Dashboard: Checking...",
            fg=base_fg,
            bg=status_bg,
            font=("Segoe UI", 9, "bold"),
        )
        # Not shown: it checked the same local web app as "Local Web" (merged into that label).
        self.lbl_status_plugin = tk.Label(
            self.status_line_center,
            text="Ryurex Plugin: Checking...",
            fg=base_fg,
            bg=status_bg,
            font=("Segoe UI", 9, "bold"),
        )
        self.lbl_status_plugin.pack(side="left", padx=(12, 0))
        self.lbl_status_refresh = tk.Label(
            self.status_line_center,
            text="",
            fg=base_fg,
            bg=status_bg,
            font=("Segoe UI", 9, "bold"),
        )
        self.lbl_status_refresh.pack(side="left", padx=(12, 0))
        self._price_refresh = {"lastTs": None, "intervalSec": 60, "fetched": 0.0, "busy": False}
        self.root.after(1500, self._price_refresh_tick)

        self.time_label = ttk.Label(self.root, font=("Segoe UI", 9))
        self.time_label.pack(side="bottom", pady=(0, 2))
        self._bottom_bar = ttk.Frame(self.root)
        self._bottom_bar.pack(fill="x", side="bottom", padx=10, pady=(0, 2))
        # Game mode bar: a normal full-width bar directly above the button row, on every tab, never over a tab's content
        self.world_mode_strip = tk.Label(self.root, text="", font=("Segoe UI", 9, "bold"), pady=2)
        self.world_mode_strip.pack(fill="x", side="bottom", padx=10, pady=(0, 2))

        ttk.Button(
            self._bottom_bar, text="Info",
            width=5, command=self.show_flipping_trend_legend
        ).pack(side="left")
        ttk.Button(
            self._bottom_bar, text="↔",
            width=2, command=self._reset_flipping_panel_width
        ).pack(side="left", padx=(4, 0))
        ttk.Button(
            self._bottom_bar, text="ryurexflipper.bond",
            command=self.open_dashboard_site
        ).pack(side="left", padx=(8, 0))
        self._local_dash_btn = ttk.Button(
            self._bottom_bar, text="Local Dashboard",
            command=self.open_local_dashboard_site
        )
        self._local_dash_btn.pack(side="left", padx=(6, 0))
        self._build_server_mode_switch(self._bottom_bar)
        ttk.Button(
            self._bottom_bar, text="\u2699  Settings",
            command=self.open_settings_window
        ).pack(side="right")
        ttk.Button(
            self._bottom_bar, text="⟳ Sync",
            command=self._sync_all
        ).pack(side="right", padx=(0, 4))
        ttk.Button(
            self._bottom_bar, text="Flip Tracker",
            command=self.open_flip_tracker_window
        ).pack(side="right", padx=(0, 14))
        # OSRS | HCW switch (same idea as the ge-tracker toggle): picks which economy the price tabs use
        self.world_var = tk.StringVar(value=self.world)
        _world_box = ttk.Frame(self._bottom_bar)
        self._world_box = _world_box
        if self.hcw_enabled:
            _world_box.place(relx=0.5, rely=0.5, anchor="center")  # middle of the bottom bar
        self._world_btns = {}
        for _val, _txt in (("main", "OSRS"), ("hc", "HCW")):
            _b = tk.Label(_world_box, text=f" {_txt} ", font=("Segoe UI", 9, "bold"), cursor="hand2", padx=6, pady=2)
            _b.pack(side="left", padx=(0, 2))
            _b.bind("<Button-1>", lambda _e, v=_val: self._on_world_click(v))
            self._world_btns[_val] = _b
        self._paint_world_ui()
        self.world_banner_lbl = ttk.Label(self._bottom_bar, text="")  # kept for older code; the mode strip replaces it
        if self._focus_tabs_enabled:
            ttk.Checkbutton(
                self._bottom_bar,
                text="Focus Tabs",
                variable=self.compact_tabs_mode_var,
                command=self.toggle_compact_tabs_mode,
            ).pack(side="right", padx=(0, 8))

        self._tabs_row = ttk.Frame(self.root)
        self._tabs_row.pack(fill="both", expand=True, padx=10, pady=(10, 4))
        self.notebook = ttk.Notebook(self._tabs_row)
        self.notebook.pack(side="left", fill="both", expand=True)

        self.fav_alert_frame = ttk.Frame(self.notebook)
        self.fav_alert_notebook = ttk.Notebook(self.fav_alert_frame)
        self.fav_alert_notebook.pack(fill="both", expand=True)

        self.analytics_hub_frame = ttk.Frame(self.notebook)
        self.analytics_hub_notebook = ttk.Notebook(self.analytics_hub_frame)
        self.analytics_hub_notebook.pack(fill="both", expand=True)

        self.flipping_frame = ttk.Frame(self.notebook)
        self.potions_saplings_frame = ttk.Frame(self.notebook)
        self.favorites_frame = ttk.Frame(self.fav_alert_notebook)
        self.alerter_frame = ttk.Frame(self.fav_alert_notebook)
        self.analytics_frame = ttk.Frame(self.analytics_hub_notebook)
        self.dip_frame = ttk.Frame(self.analytics_hub_notebook)
        self.dump_frame = ttk.Frame(self.analytics_hub_notebook)
        self.slot_advisor_frame = ttk.Frame(self.notebook)
        self.snipe_frame = ttk.Frame(self.analytics_hub_notebook)
        self.conversion_frame = ttk.Frame(self.notebook)
        self.runelite_dashboard_frame = ttk.Frame(self.notebook)
        self.market_intel_frame = ttk.Frame(self.analytics_hub_notebook)

        self.fav_alert_notebook.add(self.favorites_frame, text="Favorites")
        self.fav_alert_notebook.add(self.alerter_frame, text="Alerts")
        self.analytics_hub_notebook.add(self.analytics_frame, text="Analytics")
        self.analytics_hub_notebook.add(self.dip_frame, text="Dip Alert")
        self.analytics_hub_notebook.add(self.dump_frame, text="Dumps")
        self.analytics_hub_notebook.add(self.snipe_frame, text="Snipe Candidates")
        self.analytics_hub_notebook.add(self.market_intel_frame, text="Market Intel")

        self._flip_tracker_win = tk.Toplevel(self.root)
        self._flip_tracker_win.title("\U0001F4CA  RYUREX Flipper \u2014 Flip Tracker")
        self._flip_tracker_win.geometry("1200x760")
        self._flip_tracker_win.resizable(True, True)
        self._flip_tracker_win.protocol("WM_DELETE_WINDOW", self._flip_tracker_win.withdraw)
        self._flip_tracker_win.withdraw()
        self.flip_tracker_frame = ttk.Frame(self._flip_tracker_win)
        self.flip_tracker_frame.pack(fill="both", expand=True)

        self.notebook.add(self.flipping_frame, text="Flipping")
        self.notebook.add(self.fav_alert_frame, text="Watchlist & Alerts")
        self.notebook.add(self.analytics_hub_frame, text="Analytics")
        self.notebook.add(self.slot_advisor_frame, text="GE Slot Advisor")
        self.notebook.add(self.conversion_frame, text="Conversions")
        self.notebook.add(self.runelite_dashboard_frame, text="Tracking Dashboard")

        self._tab_labels: Dict[str, str] = {
            str(self.flipping_frame): "Flipping",
            str(self.fav_alert_frame): "Watchlist & Alerts",
            str(self.analytics_hub_frame): "Analytics",
            str(self.slot_advisor_frame): "GE Slot Advisor",
            str(self.conversion_frame): "Conversions",
            str(self.runelite_dashboard_frame): "Tracking Dashboard",
        }

        # Weighted signal vars for Analytics tab scorer
        self.signal_w0 = tk.DoubleVar(value=0.94)  # profit weight
        self.signal_w1 = tk.DoubleVar(value=0.03)  # percent_sold weight
        self.signal_w2 = tk.DoubleVar(value=0.01)  # ROI weight
        self.signal_w3 = tk.DoubleVar(value=0.02)  # minVol weight
        # Dip sensitivity alpha threshold
        self.dip_alpha = tk.DoubleVar(value=1.02)
        self.dump_alpha = tk.DoubleVar(value=safe_float(self.config.get("dump_alpha", 1.03), 1.03))
        self.dump_min_roi = tk.DoubleVar(value=safe_float(self.config.get("dump_min_roi", 1.0), 1.0))
        self.dump_min_daily_vol = tk.IntVar(value=max(1000, safe_int(self.config.get("dump_min_daily_vol", 20000), 20000)))
        self.dump_max_age_hours = tk.DoubleVar(value=max(1.0, safe_float(self.config.get("dump_max_age_hours", 24.0), 24.0)))
        self.unified_w_dip = tk.DoubleVar(value=safe_float(self.config.get("unified_w_dip", 0.35), 0.35))
        self.unified_w_snipe = tk.DoubleVar(value=safe_float(self.config.get("unified_w_snipe", 0.25), 0.25))
        self.unified_w_mi = tk.DoubleVar(value=safe_float(self.config.get("unified_w_mi", 0.20), 0.20))
        self.signal_alert_min_score = tk.DoubleVar(value=safe_float(self.config.get("signal_alert_min_score", 0.72), 0.72))
        self.signal_alert_cooldown_min = tk.IntVar(value=max(5, safe_int(self.config.get("signal_alert_cooldown_min", 30), 30)))
        self.signal_alert_flip_enabled = tk.BooleanVar(value=bool(self.config.get("signal_alert_flip_enabled", True)))
        self.signal_alert_snipe_enabled = tk.BooleanVar(value=bool(self.config.get("signal_alert_snipe_enabled", True)))
        self.signal_alert_dump_enabled = tk.BooleanVar(value=bool(self.config.get("signal_alert_dump_enabled", True)))
        self.signal_alert_dip_enabled = tk.BooleanVar(value=bool(self.config.get("signal_alert_dip_enabled", True)))
        self.dip_discord_min_stars = tk.IntVar(value=max(1, min(3, safe_int(self.config.get("dip_discord_min_stars", 1), 1))))
        self._signal_alert_last_sent: Dict[str, float] = {}
        self.unified_fav_n = tk.IntVar(value=8)
        self.unified_alert_n = tk.IntVar(value=8)
        self._unified_cache: List[Dict[str, Any]] = []
        self._unified_cache_ts: float = 0.0
        self.slot_pred_auto_var = tk.BooleanVar(value=bool(self.config.get("slot_pred_auto", True)))
        self.slot_pred_auto_tf_var = tk.StringVar(value=str(self.config.get("slot_pred_auto_tf", "1h")))
        self.slot_pred_auto_interval_sec = tk.IntVar(value=max(30, safe_int(self.config.get("slot_pred_auto_interval_sec", 300), 300)))
        self.slot_pred_alert_tf_var = tk.StringVar(value=str(self.config.get("slot_pred_alert_tf", "1h")))
        self.slot_pred_alert_dir_var = tk.StringVar(value=str(self.config.get("slot_pred_alert_dir", "Above")))
        self.slot_pred_alert_target_var = tk.StringVar(value=str(self.config.get("slot_pred_alert_target", "0")))
        self.slot_pred_alert_cooldown_min = tk.IntVar(value=max(1, safe_int(self.config.get("slot_pred_alert_cooldown_min", 15), 15)))
        self._slot_pred_auto_job = None
        self.slot_price_alerts: List[Dict[str, Any]] = list(self.config.get("slot_price_alerts", []))
        # which alerts the account already has, kept across restarts so an alert deleted while the app was closed
        # is still removed from the account at the next sync
        self._alerts_sent: Dict[int, Tuple[str, int]] = {}
        for _k, _v in dict(self.config.get("alerts_sent", {}) or {}).items():
            try:
                self._alerts_sent[int(_k)] = (str(_v[0]), int(_v[1]))
            except (TypeError, ValueError, IndexError):
                continue
        self._slot_pred_results_by_item: Dict[int, Dict[str, Any]] = {}
        self._slot_pred_results_by_name: Dict[str, Dict[str, Any]] = {}
        # Analytics stat-engine controls
        self.analytics_mode = tk.StringVar(
            value=str(self.config.get("analytics_mode", "Fast Heuristic"))
        )
        self.analytics_capital = tk.IntVar(
            value=max(1, safe_int(self.config.get("analytics_capital_m", 100), 100))
        )
        self.analytics_scan_all_var = tk.BooleanVar(
            value=bool(self.config.get("analytics_scan_all_items", False))
        )
        self.event_mode_enabled_var = tk.BooleanVar(
            value=bool(self.config.get("event_mode_enabled", False))
        )
        self.event_window_hours_var = tk.DoubleVar(
            value=max(1.0, min(168.0, safe_float(self.config.get("event_window_hours", 24.0), 24.0)))
        )
        self.event_decay_strength_var = tk.DoubleVar(
            value=max(0.0, min(1.0, safe_float(self.config.get("event_decay_strength", 0.30), 0.30)))
        )
        self._se_last_metrics: Dict[str, Any] = {}
        self.analytics_auto_label_var = tk.StringVar(value="Auto (5m)")

        self.apply_styles()
        self.update_time()
        self.root.after(1000, self._monitor_connections_loop)
        # Track which tab setup phases completed successfully so save_config can
        # skip widget reads for partially-initialised tabs (and fall back to
        # self.config values instead of potentially wrong widget state).
        self._initialized_tabs: set = set()
        # Used in _monitor_connections_loop to suppress checks while minimised.
        self._conn_monitor_last_check_ts: float = 0.0

        _SETUP_STEPS = [
            ("flipping_tab",          self.setup_flipping_tab),
            ("potions_saplings_tab",   self.setup_potions_saplings_tab),
            ("favorites_tab",          self.setup_favorites_tab),
            ("alerter_tab",            self.setup_alerter_tab),
            ("settings_tab",           self.setup_settings_tab),
            ("analytics_tab",          self.setup_analytics_tab),
            ("dip_tab",                self.setup_dip_tab),
            ("dump_tab",               self.setup_dump_tab),
            ("slot_advisor_tab",       self.setup_slot_advisor_tab),
            ("flip_tracker_tab",       self.setup_flip_tracker_tab),
            ("snipe_tab",              self.setup_snipe_tab),
            ("conversion_tab",         self.setup_conversion_tab),
            ("market_intel_tab",       self.setup_market_intel_tab),
            ("runelite_dashboard_tab", lambda: setup_runelite_dashboard(self)),
        ]
        for _step_name, _step_fn in _SETUP_STEPS:
            self.logger.info("[INIT] Starting setup phase: %s", _step_name)
            try:
                _step_fn()
                self._initialized_tabs.add(_step_name)
                self.logger.info("[INIT] Completed setup phase: %s", _step_name)
            except Exception as _setup_exc:
                import traceback as _tb
                _tb_str = _tb.format_exc()
                self.logger.critical(
                    "[INIT] FATAL — setup phase '%s' raised an exception.\n%s",
                    _step_name, _tb_str
                )
                _write_crash(type(_setup_exc), _setup_exc, _setup_exc.__traceback__)
                # Insert a visible placeholder label in the frame so the tab
                # is not just blank and the user sees which phase failed.
                try:
                    _frame_attr = _step_name.replace("setup_", "") if "_tab" in _step_name else _step_name
                    _frame = getattr(self, _frame_attr + "_frame", None) or getattr(
                        self, _step_name.replace("setup_", "").replace("_tab", "_frame"), None
                    )
                    if _frame is not None:
                        tk.Label(
                            _frame,
                            text=f"\u26a0 Tab failed to load: {_step_name}\n\nSee logs/crash.log for details.",
                            fg="#ff5c7a", bg="#0f1115", wraplength=600,
                            font=("Segoe UI", 11)
                        ).pack(expand=True, pady=40)
                except Exception:
                    self.logger.exception("Failed to render startup error placeholder for %s", _step_name)

        # Rebuild CSV cache on startup if files are missing or stale (>6 h)
        self.root.after(700, self._startup_cache_check)

        # ── Tab-driven auto-refresh ───────────────────────────────────────
        # Tabs only refresh when they are the visible/selected tab.
        # Binding fires once at startup for the default (Flipping) tab,
        # and again whenever the user switches tabs.
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)
        self.notebook.bind("<<NotebookTabChanged>>", self._on_conversion_tab_selected, add="+")
        self.fav_alert_notebook.bind("<<NotebookTabChanged>>", self._on_fav_alert_subtab_changed)
        self.analytics_hub_notebook.bind("<<NotebookTabChanged>>", self._on_analytics_hub_subtab_changed)
        if self._focus_tabs_enabled:
            self.root.after(250, self._apply_compact_tabs_mode)
        self.root.after(800, self._on_tab_changed)  # initial load for tab 0 (Flipping)

        geom = self.config.get("geometry")
        if geom:
            try:
                self.root.geometry(geom)
            except Exception as e:
                self.logger.warning("Invalid saved window geometry '%s': %s", geom, e)

        # Load saved filter values into widgets
        self.load_filter_values()
        # Start crash/health watchdog (daemon thread — logs every 10s, writes crash.log on anomaly)
        self._start_watchdog()
        try:
            try:
                from app.frontend import update_notice
            except Exception:  # flat import layout
                import update_notice  # type: ignore
            update_notice.schedule(self.root, lambda: self.config, before=self.world_mode_strip)
        except Exception:
            self.logger.exception("Could not start the update check")

    def _start_db_flush(self) -> None:
        def _flush() -> None:
            try:
                # same lock every other database user takes: a commit while a background thread is mid-statement on
                # this shared connection is what produces "not an error" and can damage the file
                if self._db_lock.acquire(timeout=0.5):
                    try:
                        if self.conn.in_transaction:
                            self.conn.commit()
                    finally:
                        self._db_lock.release()
            except sqlite3.Error as exc:
                # a statement is still open on the shared connection; the next tick tries again
                self.logger.debug("Periodic database commit skipped: %s", exc)
            except Exception:
                self.logger.debug("Periodic database commit skipped", exc_info=True)
            try:
                self.root.after(1000, _flush)
            except Exception:
                pass

        self.root.after(1000, _flush)

    def init_db(self):
        try:
            self.conn = sqlite3.connect(DB_FILE, check_same_thread=False, timeout=30.0)
            # Several places write without committing, and this one shared connection then keeps the database write
            # lock for as long as the app runs, so the engine's usage log (same file) waited its full 5 s timeout on
            # every request and the whole site felt slow. Committing every second releases that lock quickly.
            self._start_db_flush()
            cur = self.conn.cursor()
            cur.execute("""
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
                ts INTEGER
            )
            """)
            # Historical price archive table
            cur.execute("""
            CREATE TABLE IF NOT EXISTS price_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL,
                name TEXT,
                ts INTEGER NOT NULL,
                low INTEGER,
                high INTEGER,
                avg_low INTEGER,
                avg_high INTEGER,
                low_volume INTEGER,
                high_volume INTEGER,
                timeframe TEXT,
                UNIQUE(item_id, ts, timeframe)
            )
            """)
            # helpful indexes for queries
            cur.execute("CREATE INDEX IF NOT EXISTS idx_ph_item_ts ON price_history(item_id, ts)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_flips_item_ts ON flips(item_id, ts)")
            # Timeseries / predictor tables
            cur.execute("""
            CREATE TABLE IF NOT EXISTS price_snapshots (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id      INTEGER NOT NULL,
                item_name    TEXT    NOT NULL,
                buy_price    INTEGER NOT NULL,
                sell_price   INTEGER NOT NULL,
                margin       INTEGER NOT NULL,
                buy_volume   INTEGER DEFAULT 0,
                sell_volume  INTEGER DEFAULT 0,
                total_volume INTEGER DEFAULT 0,
                timestamp    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )""")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_ps_item ON price_snapshots(item_id)")
            cur.execute("""
            CREATE TABLE IF NOT EXISTS momentum_data (
                id                    INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id               INTEGER NOT NULL UNIQUE,
                item_name             TEXT    NOT NULL,
                rsi_14                REAL,
                price_change_percent  REAL,
                volume_change_percent REAL,
                trend                 TEXT,
                bull_run              INTEGER DEFAULT 0,
                bear_run              INTEGER DEFAULT 0,
                last_updated          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )""")
            # Market intelligence signals table
            cur.execute("""
            CREATE TABLE IF NOT EXISTS investment_signals (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id      INTEGER NOT NULL,
                item_name    TEXT    NOT NULL,
                signal_type  TEXT    NOT NULL,
                direction    TEXT    NOT NULL DEFAULT 'UP',
                confidence   TEXT    NOT NULL DEFAULT 'MEDIUM',
                entry_price  INTEGER DEFAULT 0,
                current_price INTEGER DEFAULT 0,
                target_price INTEGER DEFAULT 0,
                notes        TEXT    DEFAULT '',
                created_at   INTEGER DEFAULT (strftime('%s','now')),
                updated_at   INTEGER DEFAULT (strftime('%s','now'))
            )""")
            # Migrate: add status column to flips if it doesn't exist yet
            try:
                cur.execute("ALTER TABLE flips ADD COLUMN status TEXT DEFAULT 'open'")
            except Exception as e:
                if "duplicate column name" not in str(e).lower():
                    self.logger.warning("Could not add flips.status column during migration: %s", e)
            # Migrate: add notes column to flips if it doesn't exist yet
            try:
                cur.execute("ALTER TABLE flips ADD COLUMN notes TEXT DEFAULT ''")
            except Exception as e:
                if "duplicate column name" not in str(e).lower():
                    self.logger.warning("Could not add flips.notes column during migration: %s", e)
            # Migration tracking table — every one-time data mutation lives here
            # so it never accidentally re-runs on subsequent startups.
            cur.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                migration_id  TEXT PRIMARY KEY,
                applied_at    INTEGER DEFAULT (strftime('%s','now'))
            )""")
            # One-time cleanup: remove auto-inserted scanner results (timeframe='24h')
            # that polluted the Flip Tracker. Only user-created entries are real.
            # Guarded by schema_migrations so expanding the valid-timeframe list
            # in future will not silently delete legitimate data on restart.
            if cur.execute(
                "SELECT 1 FROM schema_migrations WHERE migration_id = 'cleanup_scanner_flips'"
            ).fetchone() is None:
                cur.execute(
                    "DELETE FROM flips WHERE timeframe NOT IN ('manual', 'import', 'recipe', 'slot_advisor')"
                )
                cur.execute(
                    "INSERT INTO schema_migrations (migration_id) VALUES ('cleanup_scanner_flips')"
                )
            # Web alerts table (written by headless API, polled by GUI for Discord sync)
            cur.execute("""
            CREATE TABLE IF NOT EXISTS web_alerts (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                item_name TEXT,
                direction TEXT,
                timestamp INTEGER,
                status    TEXT DEFAULT 'pending'
            )""")
            cur.execute("""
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
            )""")
            self.conn.commit()
            self.logger.info("DB initialized at %s", DB_FILE)
        except Exception as e:
            self.logger.exception("Failed to init DB: %s", e)
            self.conn = None

    # -----------------------
    # Web-alert poller (syncs alerts posted via the web UI / VPS into Discord)
    # -----------------------
    def _poll_web_alerts(self) -> None:
        """Spawn a background thread every 30 s to read/process pending web_alerts rows.

        The DB reads and Discord dispatches run off the main thread so a slow or
        locked DB cannot freeze the UI.  _db_lock serialises access to self.conn.
        """
        _INTERVAL_MS = 30_000

        def _worker() -> None:
            try:
                if not self._db_alive or self.conn is None:
                    return
                with self._db_lock:
                    cur = self.conn.cursor()
                    rows = cur.execute(
                        "SELECT id, item_name, direction FROM web_alerts WHERE status = 'pending' ORDER BY timestamp ASC LIMIT 20"
                    ).fetchall()
                if rows:
                    ids_to_mark: List[int] = []
                    for row_id, item_name, direction in rows:
                        ids_to_mark.append(row_id)
                        try:
                            if self.discord_enabled and self.discord_webhook_url:
                                d_emoji = "\U0001f7e2" if str(direction).lower() == "buy" else "\U0001f534"
                                color = 0x00CC44 if str(direction).lower() == "buy" else 0xFF4444
                                if hasattr(self, "discord_notifier") and self.discord_notifier:
                                    self.discord_notifier.send_custom_message(
                                        title=f"{d_emoji} Web Alert \u2014 {item_name}",
                                        description=f"Direction: `{str(direction).upper()}` \u2014 triggered from web UI",
                                        color=color,
                                        fields=[],
                                    )
                        except Exception as _de:
                            self.logger.warning("web_alert Discord dispatch failed: %s", _de)
                    try:
                        with self._db_lock:
                            cur2 = self.conn.cursor()
                            cur2.executemany(
                                "UPDATE web_alerts SET status = 'processed' WHERE id = ?",
                                [(i,) for i in ids_to_mark],
                            )
                            self.conn.commit()
                        self.logger.info("[web_alerts] processed %d alert(s): %s", len(ids_to_mark), [r[1] for r in rows])
                    except Exception as _ue:
                        self.logger.warning("web_alert mark-processed failed: %s", _ue)
            except Exception as e:
                self.logger.exception("_poll_web_alerts error: %s", e)

        threading.Thread(target=_worker, daemon=True, name="WebAlertPoller").start()
        if self._app_running:
            self._web_alert_poll_job = self.root.after(_INTERVAL_MS, self._poll_web_alerts)

    # -----------------------
    # Price archive & queries
    # -----------------------
    def archive_latest_snapshot(self) -> int:
        return _archive_latest_snapshot(self)

    def archive_timeseries(self, item_id: int, timeframe: str = "6h") -> int:
        return _archive_timeseries(self, item_id, timeframe)

    def get_price_history(self, item_id: int, since_ts: int = 0, timeframe: str | None = None) -> List[Dict[str, Any]]:
        return _get_price_history(self, item_id, since_ts, timeframe)

    def compute_price_summary(self, item_id: int, lookback_hours: int = 24) -> Dict[str, Any]:
        return _compute_price_summary(self, item_id, lookback_hours)

    def get_db_stats(self) -> Dict[str, Any]:
        return _get_db_stats(self)

    # Convenience dialog/UI hooks
    def analytics_archive_latest(self):
        return _analytics_archive_latest(self)

    def analytics_archive_timeseries_dialog(self):
        return _analytics_archive_timeseries_dialog(self)

    def analytics_query_item_history(self):
        return _analytics_query_item_history(self)

    def setup_analytics_tab(self):
        """Analytics: Flip Predictor with GE-limit potential profit scoring."""
        frm = self.analytics_frame

        # ── Toolbar ───────────────────────────────────────────────────────
        toolbar = ttk.Frame(frm)
        toolbar.pack(fill="x", padx=10, pady=(8, 4))

        self.analytics_refresh_btn = ttk.Button(
            toolbar, text="Refresh Predictions", command=self.run_analytics_refresh
        )
        self.analytics_refresh_btn.pack(side="left", padx=4)

        ttk.Label(toolbar, text="  Timeframe:").pack(side="left")
        self.analytics_timeframe = tk.StringVar(
            value=str(self.config.get("analytics_timeframe", "5m"))
        )
        self.analytics_tf_cb = ttk.Combobox(
            toolbar, textvariable=self.analytics_timeframe,
            values=["Latest (real-time)", "5m", "1h"],
            state="readonly", width=14
        )
        self.analytics_tf_cb.pack(side="left", padx=4)
        self.analytics_tf_cb.bind("<<ComboboxSelected>>", self._analytics_on_controls_changed)

        ttk.Label(toolbar, text="  Top N:").pack(side="left")
        self.analytics_top_n = tk.IntVar(value=max(10, safe_int(self.config.get("analytics_top_n", 50), 50)))
        ttk.Spinbox(toolbar, from_=10, to=500, increment=10,
                    textvariable=self.analytics_top_n, width=5).pack(side="left", padx=4)

        ttk.Label(toolbar, text="  Min volume:").pack(side="left")
        self.analytics_min_vol = tk.IntVar(value=max(0, safe_int(self.config.get("analytics_min_vol", 5), 5)))
        ttk.Spinbox(toolbar, from_=0, to=9999, increment=5,
                    textvariable=self.analytics_min_vol, width=6).pack(side="left", padx=4)

        self.analytics_status_lbl = ttk.Label(toolbar, text="")
        self.analytics_status_lbl.pack(side="left", padx=12)

        ttk.Button(toolbar, text="Update Cache",
                   command=self.trigger_cache_update_ui).pack(side="left", padx=4)

        ttk.Label(toolbar, text="  Mode:").pack(side="left")
        self.analytics_mode_cb = ttk.Combobox(
            toolbar, textvariable=self.analytics_mode,
            values=["Fast Heuristic", "Stat Engine (timeseries)"],
            state="readonly", width=20
        )
        self.analytics_mode_cb.pack(side="left", padx=4)
        self.analytics_mode_cb.bind("<<ComboboxSelected>>", self._analytics_on_controls_changed)

        ttk.Label(toolbar, text="  Capital (M gp):").pack(side="left")
        ttk.Spinbox(toolbar, from_=1, to=10000, increment=10,
                    textvariable=self.analytics_capital, width=6).pack(side="left", padx=4)

        self.analytics_scan_all_chk = ttk.Checkbutton(
            toolbar,
            text="Scan all items",
            variable=self.analytics_scan_all_var,
            command=self._analytics_on_controls_changed,
        )
        self.analytics_scan_all_chk.pack(side="left", padx=4)

        if not HAS_STAT_ENGINE:
            ttk.Label(toolbar, text="  ⚠ statsmodels/pyarrow missing").pack(side="left", padx=4)

        ttk.Separator(toolbar, orient="vertical").pack(side="left", fill="y", padx=6)
        self.analytics_auto_var = tk.BooleanVar(value=bool(self.config.get("analytics_auto_enabled", True)))
        self.analytics_auto_chk = ttk.Checkbutton(
            toolbar,
            textvariable=self.analytics_auto_label_var,
            variable=self.analytics_auto_var,
            command=lambda: self._analytics_auto_toggle(persist=True),
        )
        self.analytics_auto_chk.pack(side="left", padx=4)

        # ── Signal weight sliders ─────────────────────────────────────────
        weight_frame = ttk.LabelFrame(frm, text="Signal Weights  (Profit · Sell % · ROI · Volume)")
        weight_frame.pack(fill="x", padx=10, pady=(0, 4))
        for _wlabel, _wvar in [("Profit", self.signal_w0), ("Sell %", self.signal_w1),
                               ("ROI",    self.signal_w2), ("Volume", self.signal_w3)]:
            _wf = ttk.Frame(weight_frame)
            _wf.pack(side="left", expand=True, fill="x", padx=8, pady=2)
            ttk.Label(_wf, text=_wlabel).pack()
            _lv = tk.StringVar(value=f"{_wvar.get():.2f}")
            _wvar.trace_add("write", lambda *_, v=_wvar, lv=_lv: lv.set(f"{v.get():.2f}"))
            ttk.Scale(_wf, from_=0.0, to=1.0, orient="horizontal",
                      variable=_wvar, length=120).pack()
            ttk.Label(_wf, textvariable=_lv).pack()

        unified_weight_frame = ttk.LabelFrame(frm, text="Unified Blend Weights  (Dip · Snipe · Market Intel)")
        unified_weight_frame.pack(fill="x", padx=10, pady=(0, 4))
        for _wlabel, _wvar in [
            ("Dip", self.unified_w_dip),
            ("Snipe", self.unified_w_snipe),
            ("Market Intel", self.unified_w_mi),
        ]:
            _wf = ttk.Frame(unified_weight_frame)
            _wf.pack(side="left", expand=True, fill="x", padx=8, pady=2)
            ttk.Label(_wf, text=_wlabel).pack()
            _lv = tk.StringVar(value=f"{_wvar.get():.2f}")
            _wvar.trace_add("write", lambda *_, v=_wvar, lv=_lv: lv.set(f"{v.get():.2f}"))
            ttk.Scale(_wf, from_=0.0, to=1.0, orient="horizontal",
                      variable=_wvar, length=140).pack()
            ttk.Label(_wf, textvariable=_lv).pack()

        # ── Predictor treeview ────────────────────────────────────────────
        pred_cols = ("Item", "Buy Avg", "Sell (recv.)", "Margin (after tax)",
                 "GE Limit", "Pot. Profit (k)", "% Sold", "Min Vol",
                 "ROI %", "Trend", "Signal", "Confidence", "Score")
        tree_frm = ttk.Frame(frm)
        tree_frm.pack(fill="both", expand=True, padx=10, pady=(8, 6))

        pv = ttk.Scrollbar(tree_frm, orient="vertical")
        ph = ttk.Scrollbar(tree_frm, orient="horizontal")
        self.an_pred_tree = ttk.Treeview(
            tree_frm, columns=pred_cols, show="headings",
            yscrollcommand=pv.set, xscrollcommand=ph.set
        )
        pv.config(command=self.an_pred_tree.yview)
        ph.config(command=self.an_pred_tree.xview)

        pred_col_w = {
            "Item": 155, "Buy Avg": 85, "Sell (recv.)": 90,
            "Margin (after tax)": 110, "GE Limit": 70, "Pot. Profit (k)": 100,
            "% Sold": 70, "Min Vol": 70, "ROI %": 65, "Trend": 100, "Signal": 70, "Confidence": 80, "Score": 80,
        }
        for col in pred_cols:
            self.an_pred_tree.heading(
                col, text=col,
                command=lambda _c=col: self._an_pred_sort(_c)
            )
            self.an_pred_tree.column(col, width=pred_col_w.get(col, 80), anchor="center")

        self.an_pred_tree.grid(row=0, column=0, sticky="nsew")
        pv.grid(row=0, column=1, sticky="ns")
        ph.grid(row=1, column=0, sticky="ew")
        tree_frm.rowconfigure(0, weight=1)
        tree_frm.columnconfigure(0, weight=1)

        # Only two tiers — no grey
        self.an_pred_tree.tag_configure("s_high", foreground="#a6e3a1")
        self.an_pred_tree.tag_configure("s_med",  foreground="#f9e2af")
        self.an_pred_tree.tag_configure("trend_bull", foreground=self._TREND_TAG_COLORS["trend_bull"])
        self.an_pred_tree.tag_configure("trend_bear", foreground=self._TREND_TAG_COLORS["trend_bear"])
        self.an_pred_tree.tag_configure("trend_side", foreground=self._TREND_TAG_COLORS["trend_side"])
        self.an_pred_tree.tag_configure("trend_none", foreground=self._TREND_TAG_COLORS["trend_none"])

        # Right-click context menu
        self._an_ctx_menu = tk.Menu(self.an_pred_tree, tearoff=0)
        self._style_menu(self._an_ctx_menu)
        self._an_ctx_menu.add_command(label="Open Item Page",
                                      command=self._an_open_ge_tracker)
        self._an_ctx_menu.add_command(label="Open on ryurexflipper.bond",
                                      command=self._an_open_live_site)
        self._an_ctx_menu.add_command(label="Open in Local Dashboard",
                                      command=self._an_open_local_dashboard)
        self._an_ctx_menu.add_command(label="Open in RuneLite plugin (faster with GE open)",
                                      command=self._an_send_to_plugin)
        self._an_ctx_menu.add_command(label="View Chart",
                                      command=self._an_view_chart)
        self._an_ctx_menu.add_command(label="Add to Market Intel…",
                          command=self._an_add_selected_to_market_intel)
        self._an_ctx_menu.add_separator()
        self._an_ctx_menu.add_command(label="Block this item",
                                      command=self._an_block_selected)
        self._an_block_menu_index = self._an_ctx_menu.index("end")
        self.an_pred_tree.bind("<Button-3>", self._an_show_ctx_menu)
        self.an_pred_tree.bind("<Button-1>", self._an_left_click)

        self._an_pred_sort_col = None
        self._an_pred_sort_asc = True
        self._analytics_auto_job: Optional[str] = None
        self._analytics_scan_inflight = False
        self._analytics_update_control_state()

    # ──────────────────────────────────────────────────────────────────────
    # Analytics helpers
    # ──────────────────────────────────────────────────────────────────────
    def _analytics_is_stat_mode(self) -> bool:
        return str(self.analytics_mode.get() if hasattr(self, "analytics_mode") else "") == "Stat Engine (timeseries)"

    def _analytics_refresh_interval_seconds(self) -> int:
        if self._analytics_is_stat_mode():
            if bool(self.analytics_scan_all_var.get()) if hasattr(self, "analytics_scan_all_var") else False:
                return ANALYTICS_AUTO_1H_SEC
            return ANALYTICS_AUTO_5M_SEC
        tf = str(self.analytics_timeframe.get()) if hasattr(self, "analytics_timeframe") else "5m"
        if tf == "Latest (real-time)":
            return ANALYTICS_AUTO_LATEST_SEC
        if tf == "1h":
            return ANALYTICS_AUTO_1H_SEC
        return ANALYTICS_AUTO_5M_SEC

    def _analytics_auto_label_text(self) -> str:
        if self._analytics_is_stat_mode():
            if bool(self.analytics_scan_all_var.get()) if hasattr(self, "analytics_scan_all_var") else False:
                return "Auto (1h charts / all items)"
            return "Auto (5m / 1h charts)"
        tf = str(self.analytics_timeframe.get()) if hasattr(self, "analytics_timeframe") else "5m"
        if tf == "Latest (real-time)":
            return "Auto (1m latest)"
        return f"Auto ({tf})"

    def _analytics_scan_scope_text(self) -> str:
        if self._analytics_is_stat_mode():
            return "all tradeable items" if bool(self.analytics_scan_all_var.get()) else "top ranked universe"
        tf = str(self.analytics_timeframe.get()) if hasattr(self, "analytics_timeframe") else "5m"
        return f"{tf} chart universe"

    def _analytics_update_control_state(self) -> None:
        is_stat = self._analytics_is_stat_mode()
        if hasattr(self, "analytics_tf_cb"):
            self.analytics_tf_cb.configure(state="disabled" if is_stat else "readonly")
        if hasattr(self, "analytics_scan_all_chk"):
            self.analytics_scan_all_chk.configure(state="normal" if is_stat else "disabled")
        if hasattr(self, "analytics_auto_label_var"):
            self.analytics_auto_label_var.set(self._analytics_auto_label_text())

    def _analytics_on_controls_changed(self, _event=None) -> None:
        self._analytics_update_control_state()
        if self.analytics_auto_var.get() if hasattr(self, "analytics_auto_var") else False:
            self._analytics_auto_toggle()
        try:
            self.save_config()
        except Exception:
            self.logger.exception("Failed to persist analytics controls")

    def run_analytics_refresh(self):
        """Kick off background prediction fetch — dispatches on current mode."""
        if self._analytics_scan_inflight:
            self.analytics_status_lbl.config(text="Analytics scan already running…")
            return

        self.analytics_status_lbl.config(text="Fetching live prices…")
        self.analytics_refresh_btn.config(state="disabled")
        mode = self.analytics_mode.get() if hasattr(self, "analytics_mode") else "Fast Heuristic"
        self._analytics_scan_inflight = True
        if mode == "Stat Engine (timeseries)" and HAS_STAT_ENGINE:
            try:
                capital_gp = (safe_int(self.analytics_capital.get(), 100) if hasattr(self, "analytics_capital") else 100) * 1_000_000
            except Exception:
                capital_gp = 100 * 1_000_000
            try:
                top_n = safe_int(self.analytics_top_n.get(), 200)
            except Exception:
                top_n = 200
            threading.Thread(
                target=self._analytics_stat_engine_scan,
                args=(capital_gp, top_n),
                daemon=True,
            ).start()
        else:
            try:
                tf = str(self.analytics_timeframe.get())
            except Exception:
                tf = "5m"
            try:
                min_vol = safe_int(self.analytics_min_vol.get(), 0)
            except Exception:
                min_vol = 0
            try:
                top_n = safe_int(self.analytics_top_n.get(), 200)
            except Exception:
                top_n = 200
            try:
                weights = (
                    safe_float(self.signal_w0.get(), 0.94),
                    safe_float(self.signal_w1.get(), 0.03),
                    safe_float(self.signal_w2.get(), 0.01),
                    safe_float(self.signal_w3.get(), 0.02),
                )
            except Exception:
                weights = (0.94, 0.03, 0.01, 0.02)
            threading.Thread(
                target=self._analytics_compute_predictions,
                args=(tf, min_vol, top_n, weights),
                daemon=True,
            ).start()

    def _analytics_auto_toggle(self, persist: bool = False):
        self._analytics_update_control_state()
        if getattr(self, "_analytics_auto_job", None):
            self.root.after_cancel(self._analytics_auto_job)
            self._analytics_auto_job = None
        if self.analytics_auto_var.get():
            self.run_analytics_refresh()
            self._analytics_auto_job = self.root.after(
                self._analytics_refresh_interval_seconds() * 1000,
                self._analytics_auto_tick,
            )
        if persist:
            self.save_config()

    def _analytics_auto_tick(self):
        if self.analytics_auto_var.get():
            self.run_analytics_refresh()
            self._analytics_auto_job = self.root.after(
                self._analytics_refresh_interval_seconds() * 1000,
                self._analytics_auto_tick,
            )

    def _analytics_select_avg_data(self, tf: str, ua: str, latest_data: Dict[str, Any]) -> Tuple[Dict[str, Any], str]:
        if tf == "1h":
            return get_json("1h", ua).get("data", {}), "1h"
        if tf == "Latest (real-time)":
            return latest_data, "latest"
        return get_json("5m", ua).get("data", {}), "5m"

    def _analytics_score_item(
        self,
        item: Dict[str, Any],
        latest_data: Dict[str, Any],
        avg_data: Dict[str, Any],
        one_hour_data: Dict[str, Any],
        min_vol: int,
        blocked_ids: set,
    ) -> Optional[Dict[str, Any]]:
        iid = item.get("id")
        name = item.get("name", f"Item {iid}")
        if not iid:
            return None
        if iid in blocked_ids:
            return None

        sid = str(iid)
        lat = latest_data.get(sid, {})
        avg = avg_data.get(sid, {})

        buy_avg = safe_int(avg.get("avgLowPrice") or lat.get("low") or 0)
        sell_avg = safe_int(avg.get("avgHighPrice") or lat.get("high") or 0)
        if buy_avg <= 0 or sell_avg <= 0:
            return None

        spread = sell_avg - buy_avg
        if spread <= 0:
            return None

        tax = resale_cost(sell_avg, name)
        margin = spread - tax
        eff_sell = sell_avg - tax
        if margin <= 0:
            return None

        vol_low = safe_int(avg.get("lowPriceVolume") or 0)
        vol_high = safe_int(avg.get("highPriceVolume") or 0)
        volume = vol_low + vol_high
        if volume < min_vol:
            return None

        inst_buy = safe_int(lat.get("low") or 0)
        inst_sell = safe_int(lat.get("high") or 0)
        inst_spread = inst_sell - inst_buy if inst_sell > inst_buy else 0
        if inst_spread > 0 and spread > 0:
            ratio = min(inst_spread, spread) / max(inst_spread, spread)
        else:
            ratio = 0.5

        ge_limit = safe_int(item.get("limit", 0))
        min_vol_i = min(vol_low, vol_high)
        slot_vol = min(ge_limit, min_vol_i) if ge_limit > 0 else min_vol_i
        pot_profit_k = (margin * slot_vol) / 1000 if slot_vol > 0 else margin / 1000
        roi_pct = (margin / buy_avg * 100) if buy_avg > 0 else 0.0
        pct_sold = (vol_low / (vol_low + vol_high) * 100) if (vol_low + vol_high) > 0 else 0.0

        price_penalty = 1.0 / (1.0 + buy_avg / 1_000_000)
        score = margin * volume * ratio * price_penalty
        confidence = calculate_confidence(volume, sell_avg, buy_avg)
        trend = self._trend_from_raw(safe_int(iid, 0), latest_data, one_hour_data)

        return {
            "iid": iid,
            "name": name,
            "buy_avg": buy_avg,
            "sell_avg": sell_avg,
            "eff_sell": eff_sell,
            "spread": spread,
            "margin": margin,
            "ge_limit": ge_limit,
            "pot_profit_k": pot_profit_k,
            "min_vol": min_vol_i,
            "volume": volume,
            "pct_sold": pct_sold,
            "roi_pct": roi_pct,
            "trend": trend,
            "consistency": ratio,
            "confidence": confidence,
            "score": score,
        }

    def _analytics_rank_weighted_results(
        self,
        results: List[Dict[str, Any]],
        top_n: int,
        weights: Tuple[float, float, float, float],
    ) -> List[Dict[str, Any]]:
        df_r = pd.DataFrame(results)

        def _norm(col):
            lo, hi = df_r[col].min(), df_r[col].max()
            return (df_r[col] - lo) / (hi - lo) if hi > lo else pd.Series([0.0] * len(df_r), index=df_r.index)

        df_r["norm_profit"] = _norm("pot_profit_k")
        df_r["norm_sold"] = _norm("pct_sold")
        df_r["norm_roi"] = _norm("roi_pct")
        df_r["norm_vol"] = _norm("min_vol")
        w0, w1, w2, w3 = weights
        df_r["signal"] = (
            w0 * df_r["norm_profit"] + w1 * df_r["norm_sold"] + w2 * df_r["norm_roi"] + w3 * df_r["norm_vol"]
        )
        df_r["good"] = (
            (df_r["pot_profit_k"] >= 100)
            & (df_r["signal"] >= 0.5)
            & (df_r["roi_pct"] >= 3)
        )
        df_r = df_r.sort_values(by=["good", "signal"], ascending=[False, False])
        return df_r.to_dict("records")[:top_n]

    def _analytics_compute_predictions(
        self,
        tf: str,
        min_vol: int,
        top_n: int,
        weights: Tuple[float, float, float, float],
    ):
        """Background: fetch API data for the selected timeframe, score items, push results to UI."""
        try:
            ua  = "RYUREXUltimateFlipper - Analytics"

            # Always fetch latest for insta-price consistency check
            latest_data = get_json("latest", ua).get("data", {})
            one_hour_data = get_json("1h", ua).get("data", {})

            avg_data, tf_label = self._analytics_select_avg_data(tf, ua, latest_data)

            # Build blocked id set from the shared blocklist
            blocked_ids = {b["id"] for b in self.blocklist}

            results = []

            for item in self.mapping:
                try:
                    scored = self._analytics_score_item(item, latest_data, avg_data, one_hour_data, min_vol, blocked_ids)
                    if scored:
                        results.append(scored)
                except Exception:
                    continue

            if not results:
                self.root.after(0, lambda: self._analytics_populate_predictions([], tf_label))
                return

            results = self._analytics_rank_weighted_results(results, top_n, weights)

            self.root.after(0, lambda: self._analytics_populate_predictions(results, tf_label))
        except Exception as e:
            self.logger.exception("Prediction compute error: %s", e)
            self.root.after(0, lambda: self.analytics_status_lbl.config(text=f"Error: {e}"))
            self.root.after(0, lambda: setattr(self, "_analytics_scan_inflight", False))
            self.root.after(0, lambda: self.analytics_refresh_btn.config(state="normal"))

    def _analytics_prediction_row_tag(self, row: Dict[str, Any]) -> Tuple[str, str]:
        sig = row.get("signal", 0.0)
        signal_tag = "s_high" if (row.get("good") or sig >= 0.7) else "s_med"
        trend = str(row.get("trend", "")).lower()
        trend_tag = "trend_bull" if "bull" in trend else "trend_bear" if "bear" in trend else "trend_side" if "side" in trend else "trend_none"
        return signal_tag, trend_tag

    def _analytics_prediction_row_values(self, row: Dict[str, Any]) -> Tuple[str, ...]:
        sig = row.get("signal", 0.0)
        return (
            row["name"],
            f"{row['buy_avg']:,}",
            f"{row['eff_sell']:,}",
            f"{row['margin']:,}",
            f"{row['ge_limit']:,}" if row["ge_limit"] else "—",
            f"{row.get('pot_profit_k', 0):.1f}",
            f"{row.get('pct_sold', 0):.1f}",
            f"{row.get('min_vol', 0):,}",
            f"{row.get('roi_pct', 0):.2f}",
            row.get("trend", "🟡 Sideways"),
            f"{sig:.3f}",
            f"{row.get('confidence', 0):.2f}",
            f"{int(row['score']):,}",
        )

    def _analytics_populate_predictions(self, results: list, tf_label: str = "5m"):
        """Populate the Flip Predictor treeview with scored results."""
        self.an_pred_tree.delete(*self.an_pred_tree.get_children())
        if not results:
            self.analytics_status_lbl.config(text="No results (try lowering Min volume or changing timeframe)")
            self._analytics_scan_inflight = False
            self.analytics_refresh_btn.config(state="normal")
            return

        for r in results:
            self.an_pred_tree.insert("", "end",
                iid=str(r["iid"]),
                values=self._analytics_prediction_row_values(r),
                tags=self._analytics_prediction_row_tag(r)
            )

        self.analytics_status_lbl.config(
            text=f"Showing {len(results)} items  │  timeframe: {tf_label}  │  scope: {self._analytics_scan_scope_text()}  │  "
                 f"updated {datetime.now().strftime('%H:%M:%S')}")
        self._analytics_scan_inflight = False
        self.analytics_refresh_btn.config(state="normal")

    def _analytics_populate_profit(self):
        pass  # removed — profit tracking lives in the Flip Tracker tab

    def _an_pred_sort_toggle_state(self, col: str) -> None:
        if self._an_pred_sort_col == col:
            self._an_pred_sort_asc = not self._an_pred_sort_asc
        else:
            self._an_pred_sort_col = col
            self._an_pred_sort_asc = True

    def _an_pred_sort_key(self, value: str) -> Tuple[int, Any]:
        cleaned = value.replace(",", "").replace("%", "").replace("—", "")
        try:
            return 0, float(cleaned)
        except ValueError:
            return 1, cleaned.lower()

    def _an_pred_sort(self, col: str):
        """Sort Flip Predictor treeview by column (type-safe)."""
        items = [(self.an_pred_tree.set(k, col), k)
                 for k in self.an_pred_tree.get_children("")]
        self._an_pred_sort_toggle_state(col)
        items.sort(key=lambda x: self._an_pred_sort_key(x[0]), reverse=not self._an_pred_sort_asc)
        for idx, (_, k) in enumerate(items):
            self.an_pred_tree.move(k, "", idx)

    def _an_open_ge_tracker_for_row(self, row_id: str) -> None:
        name = self.an_pred_tree.set(row_id, "Item")
        webbrowser.open(self._item_page_url(item_name=name))

    def _an_left_click(self, event):
        """Col-1 left-click opens the item page for that item."""
        col = self.an_pred_tree.identify_column(event.x)
        row = self.an_pred_tree.identify_row(event.y)
        if not row or col != "#1":
            return
        try:
            self._an_open_ge_tracker_for_row(row)
        except Exception as e:
            self.logger.exception("Failed to open item page from analytics row click: %s", e)

    def _an_open_ge_tracker(self):
        sel = self.an_pred_tree.selection()
        if not sel:
            return
        try:
            self._an_open_ge_tracker_for_row(sel[0])
        except Exception as e:
            self.logger.exception("Failed to open item page from analytics context menu: %s", e)

    def _an_open_local_dashboard(self) -> None:
        """Open the selected item on the dashboard served from this PC (follows the OSRS | HCW mode)."""
        sel = self.an_pred_tree.selection()
        if not sel:
            return
        try:
            name = self.an_pred_tree.set(sel[0], "Item")
            webbrowser.open(self._item_page_url(item_name=name, target="local-web"))
        except Exception as e:
            self.logger.exception("Failed to open local dashboard item page: %s", e)

    def _an_open_live_site(self) -> None:
        """Open the selected item on the public site, ryurexflipper.bond (follows the OSRS | HCW mode)."""
        sel = self.an_pred_tree.selection()
        if not sel:
            return
        try:
            name = self.an_pred_tree.set(sel[0], "Item")
            webbrowser.open(self._item_page_url(item_name=name, target="live-web"))
        except Exception as e:
            self.logger.exception("Failed to open ryurexflipper.bond item page: %s", e)

    def _price_refresh_fetch(self) -> None:
        """Background thread: read the engine's 1-minute refresh status (public route, no key)."""
        state = self._price_refresh
        try:
            import requests
            base = self._plugin_link_target()[0]
            r = requests.get(f"{base}/api/v1/prices/refresh-status", timeout=4)
            if r.status_code == 200:
                data = r.json()
                state["lastTs"] = data.get("lastTs")
                state["intervalSec"] = int(data.get("intervalSec") or 60)
        except Exception as exc:
            self.logger.debug("Price refresh status unavailable: %s", exc)
        finally:
            state["busy"] = False

    @staticmethod
    def _price_refresh_text(last_ts, interval: int, now: float) -> str:
        """'Prices updated HH:MM:SS | next 0:37', or a stale notice when the last refresh is over 3 minutes old."""
        if not last_ts:
            return ""
        clock = time.strftime("%H:%M:%S", time.localtime(last_ts))
        if now - last_ts > 180:
            return f"Prices stale | updated {clock}"
        left = int(last_ts + interval - now)
        nxt = f"{left // 60}:{left % 60:02d}" if left > 0 else "now"
        return f"Prices updated {clock} | next {nxt}"

    def _price_refresh_tick(self) -> None:
        """Runs every second on the Tk loop; re-syncs from the engine once a minute."""
        try:
            state = self._price_refresh
            now = time.time()
            if not state["busy"] and now - state["fetched"] >= 60:
                state["busy"] = True
                state["fetched"] = now
                threading.Thread(target=self._price_refresh_fetch, daemon=True).start()
            self.lbl_status_refresh.config(text=self._price_refresh_text(state["lastTs"], state["intervalSec"], now))
        except Exception as exc:
            self.logger.debug("Price refresh tick failed: %s", exc)
        try:
            self.root.after(1000, self._price_refresh_tick)
        except Exception:
            pass

    def _plugin_link_target(self) -> Tuple[str, str]:
        """(base url, api key) used to reach the plugin through the engine.

        Reads what is typed in Settings right now (it counts even before it is saved or "Enable API Connection" is on).
        On a local engine with no key typed, falls back to the key made in Settings > Local API key.
        """
        base = str(getattr(self, "remote_api_base_url", "") or "").strip()
        key = str(getattr(self, "user_api_key", "") or "").strip()
        try:
            if hasattr(self, "api_base_url_entry"):
                base = self.api_base_url_entry.get().strip() or base
            if hasattr(self, "api_key_entry"):
                key = self.api_key_entry.get().strip() or key
        except Exception:
            pass
        base = (base or "http://127.0.0.1:3420").rstrip("/")
        if not key and self._is_local_url(base):
            from app.backend import local_api_key
            key = local_api_key.read_key()
        return base, key

    def send_item_to_plugin(self, item_id: int, item_name: str = "") -> None:
        """Ask the Ryurex RuneLite plugin to open this item in its Item tab (goes through the engine the plugin syncs with)."""
        base, key = self._plugin_link_target()
        if not key:
            messagebox.showinfo("Open in RuneLite plugin",
                                "No API key. Type the same key the plugin uses in Settings > API Key (for a local engine: Settings > Local API key).")
            return

        def _send() -> None:
            try:
                import requests
                r = requests.post(
                    base + "/api/v1/plugin/open-item",
                    json={"item_id": int(item_id), "name": str(item_name or "")[:120]},
                    headers={"Authorization": f"Bearer {key}", "User-Agent": "RyurexFlipperGUI/1.0"},
                    timeout=8.0,
                )
                if r.status_code == 200:
                    ok, msg = True, f"Sent {item_name or item_id} to RuneLite. It opens in the plugin's Item tab within about 5 seconds while the Grand Exchange is open, or up to 30 seconds when it is closed."
                elif r.status_code in (401, 403):
                    ok, msg = False, f"{base} rejected the API key. Use the same key as the plugin."
                elif r.status_code == 404:
                    ok, msg = False, f"{base} has no open-item route yet (an older engine). Point Settings at your local engine http://127.0.0.1:3420."
                else:
                    ok, msg = False, f"Could not send to RuneLite (HTTP {r.status_code})."
            except Exception as exc:  # network, bad URL
                ok, msg = False, f"Could not reach {base}: {type(exc).__name__}"
            self.logger.info("open-in-plugin: %s", msg)
            self.root.after(0, lambda: messagebox.showinfo("Open in RuneLite plugin", msg) if not ok else None)

        threading.Thread(target=_send, daemon=True).start()

    def _an_send_to_plugin(self) -> None:
        sel = self.an_pred_tree.selection()
        if sel:
            self.send_item_to_plugin(int(sel[0]), self.an_pred_tree.set(sel[0], "Item"))

    def _an_view_chart(self):
        sel = self.an_pred_tree.selection()
        if not sel:
            return
        try:
            iid = int(sel[0])
            threading.Thread(target=self.show_margin_chart, args=(iid,), daemon=True).start()
        except Exception as e:
            self.logger.exception("Failed to open analytics chart view: %s", e)

    def _an_is_blocked_item(self, item_id: int) -> bool:
        return any(blocked["id"] == item_id for blocked in self.blocklist)

    def _an_ctx_menu_configure_block_action(self, item_id: int) -> None:
        already_blocked = self._an_is_blocked_item(item_id)
        self._an_ctx_menu.entryconfig(
            self._an_block_menu_index,
            label="Unblock this item" if already_blocked else "Block this item",
            command=self._an_unblock_selected if already_blocked else self._an_block_selected,
        )

    def _an_add_selected_to_market_intel(self) -> None:
        sel = self.an_pred_tree.selection()
        if not sel:
            return
        row_id = str(sel[0])
        item_name = self.an_pred_tree.set(row_id, "Item")
        self._open_market_intel_add_dialog(safe_int(row_id, 0), item_name)

    def _an_block_row(self, row_id: str) -> None:
        item_id = int(row_id)
        item_name = self.an_pred_tree.set(row_id, "Item")
        if not self._an_is_blocked_item(item_id):
            self.blocklist.append({"name": item_name, "id": item_id})
        self.an_pred_tree.delete(row_id)

    def _an_unblock_row(self, row_id: str) -> None:
        item_id = int(row_id)
        self.blocklist = [blocked for blocked in self.blocklist if blocked["id"] != item_id]

    def _an_show_ctx_menu(self, event):
        """Show right-click context menu on the predictor tree."""
        row = self.an_pred_tree.identify_row(event.y)
        if not row:
            return
        self.an_pred_tree.selection_set(row)
        self._an_ctx_menu_configure_block_action(int(row))
        self._an_ctx_menu.tk_popup(event.x_root, event.y_root)

    def _an_block_selected(self):
        """Add selected predictor item to the shared blocklist and remove it from the tree."""
        sel = self.an_pred_tree.selection()
        if not sel:
            return
        for row in sel:
            try:
                self._an_block_row(row)
            except Exception:
                continue
        self.save_config()

    def _an_unblock_selected(self):
        """Remove selected predictor item from the shared blocklist."""
        sel = self.an_pred_tree.selection()
        if not sel:
            return
        for row in sel:
            try:
                self._an_unblock_row(row)
            except Exception:
                continue
        self.save_config()

    def _build_ge_export_rows(self, ge_data: Dict[str, Any]) -> List[List[Any]]:
        rows: List[List[Any]] = []
        for item in self.mapping:
            item_id = item.get("id")
            name = item.get("name")
            if item_id is None or name is None:
                continue
            ge = ge_data.get(str(item_id), {})
            rows.append([
                item_id,
                name,
                ge.get("low", ""),
                ge.get("high", ""),
                ge.get("avgLowPrice", ""),
                ge.get("avgHighPrice", ""),
                ge.get("lowPriceVolume", ""),
                ge.get("highPriceVolume", ""),
            ])
        return rows

    def _write_ge_export_csv(self, path: str, headers: List[str], rows: List[List[Any]]) -> None:
        with open(path, "w", newline="", encoding="utf-8") as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(headers)
            writer.writerows(rows)

    def _group_runelite_transactions(self, data: List[Dict[str, Any]]) -> Dict[int, Dict[str, Any]]:
        item_transactions: Dict[int, Dict[str, Any]] = {}
        for transaction in data:
            try:
                iid = safe_int(transaction.get("itemId", 0))
                if iid <= 0:
                    continue

                is_buy = transaction.get("buy", False)
                qty = safe_int(transaction.get("quantity", 1))
                price = safe_int(transaction.get("price", 0))

                if price <= 0:
                    continue

                if iid not in item_transactions:
                    item_transactions[iid] = {
                        "name": self.item_name_map.get(iid, f"Item {iid}"),
                        "buys": [],
                        "sells": [],
                    }

                if is_buy:
                    item_transactions[iid]["buys"].append({"price": price, "qty": qty})
                else:
                    item_transactions[iid]["sells"].append({"price": price, "qty": qty})
            except Exception:
                continue
        return item_transactions

    def _build_import_flip_rows(self, item_transactions: Dict[int, Dict[str, Any]], ts: int) -> List[Tuple[Any, ...]]:
        to_insert: List[Tuple[Any, ...]] = []
        for iid, transactions in item_transactions.items():
            try:
                buys = transactions["buys"]
                sells = transactions["sells"]
                name = transactions["name"]

                if not buys or not sells:
                    continue

                avg_buy = int(sum(b["price"] * b["qty"] for b in buys) / sum(b["qty"] for b in buys))
                total_buy_qty = sum(b["qty"] for b in buys)
                avg_sell = int(sum(s["price"] * s["qty"] for s in sells) / sum(s["qty"] for s in sells))
                total_sell_qty = sum(s["qty"] for s in sells)

                if avg_buy <= 0 or avg_sell <= 0:
                    continue

                qty = min(total_buy_qty, total_sell_qty)
                tax = resale_cost(avg_sell, data.get("name"))
                profit_unit = avg_sell - tax - avg_buy
                est_profit = profit_unit * qty
                roi = (est_profit / (avg_buy * qty)) * 100 if avg_buy * qty > 0 else 0.0

                to_insert.append((
                    iid,
                    name,
                    avg_buy,
                    avg_sell,
                    profit_unit,
                    qty,
                    est_profit,
                    roi,
                    0,
                    0,
                    "import",
                    ts,
                    "closed",
                    "",
                ))
            except Exception:
                continue
        return to_insert

    def _build_import_recipe_rows(self, item_transactions: Dict[int, Dict[str, Any]], ts: int) -> List[Tuple[Any, ...]]:
        recipe_map: Dict[int, Tuple[int, str]] = {}
        for potion in POTIONS:
            recipe_map[potion["id3"]] = (potion["id4"], f"{potion['name']} (3)→(4)")
        for tree in TREE_DATA:
            recipe_map[tree["id_seed"]] = (tree["id_sap"], f"{tree['name']} seed→sapling")

        recipe_insert: List[Tuple[Any, ...]] = []
        for buy_id, (sell_id, label) in recipe_map.items():
            try:
                buy_data = item_transactions.get(buy_id, {})
                sell_data = item_transactions.get(sell_id, {})
                buys = buy_data.get("buys", [])
                sells = sell_data.get("sells", [])
                if not buys or not sells:
                    continue

                avg_buy = int(sum(b["price"] * b["qty"] for b in buys) / sum(b["qty"] for b in buys))
                avg_sell = int(sum(s["price"] * s["qty"] for s in sells) / sum(s["qty"] for s in sells))
                qty = min(sum(b["qty"] for b in buys), sum(s["qty"] for s in sells))
                if avg_buy <= 0 or avg_sell <= 0 or qty <= 0:
                    continue

                tax = ge_tax(avg_sell, sell_data.get("name"))
                profit_unit = avg_sell - tax - avg_buy
                est_profit = profit_unit * qty
                roi = (est_profit / (avg_buy * qty) * 100) if avg_buy * qty > 0 else 0.0
                buy_name = self.item_name_map.get(buy_id, f"Item {buy_id}")
                sell_name = self.item_name_map.get(sell_id, f"Item {sell_id}")
                recipe_insert.append((
                    sell_id,
                    label,
                    avg_buy,
                    avg_sell,
                    profit_unit,
                    qty,
                    est_profit,
                    roi,
                    0,
                    0,
                    "recipe",
                    ts,
                    "closed",
                    f"buy={buy_name};sell={sell_name}",
                ))
            except Exception:
                continue

        return recipe_insert

    def _persist_import_rows(self, to_insert: List[Tuple[Any, ...]], recipe_insert: List[Tuple[Any, ...]]) -> None:
        if not getattr(self, "conn", None):
            return
        cur = self.conn.cursor()
        if to_insert:
            cur.executemany(
                """INSERT INTO flips (item_id,name,buy,sell,profit_unit,qty,est_profit,roi_pct,vol_buy,vol_sell,timeframe,ts,status,notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                to_insert,
            )
        if recipe_insert:
            cur.execute("DELETE FROM flips WHERE timeframe='recipe'")
            cur.executemany(
                """INSERT INTO flips (item_id,name,buy,sell,profit_unit,qty,est_profit,roi_pct,vol_buy,vol_sell,timeframe,ts,status,notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                recipe_insert,
            )
        self.conn.commit()

    def _refresh_trackers_after_import(self) -> None:
        if hasattr(self, "load_flip_tracker"):
            self.load_flip_tracker()
        if hasattr(self, "load_recipe_tracker"):
            self.load_recipe_tracker()

    def _maybe_clear_existing_import_rows(self) -> None:
        if not getattr(self, "conn", None):
            return
        existing = self.conn.cursor().execute(
            "SELECT COUNT(*) FROM flips WHERE timeframe='import'"
        ).fetchone()[0]
        if existing > 0:
            if messagebox.askyesno(
                "Replace Existing Imports?",
                f"There are {existing} previously imported entries in the Flip Tracker.\n\n"
                "Replace them with the new import?\n"
                "(Choose 'No' to add the new entries on top of the existing ones.)"
            ):
                self.conn.cursor().execute("DELETE FROM flips WHERE timeframe='import'")
                self.conn.commit()

    def _load_runelite_json_data(self, path: str) -> Any:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _show_runelite_import_success(self, to_insert_count: int, recipe_count: int) -> None:
        messagebox.showinfo(
            "Import Complete",
            f"Imported {to_insert_count} flip(s) and {recipe_count} recipe(s) from RuneLite JSON.",
        )

    def export_all_ge_items_csv(self):
        """Export all GE-tradable items (itemid, name, GE data) as CSV."""
        # Prompt for file location
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files", "*.csv"), ("All files", "*.*")], title="Export All GE Items as CSV")
        if not path:
            return
        # Fetch latest GE data
        ua = "UltimateFlipper/1.0 (by RYUREX)"
        ge_data = get_json("latest", ua).get("data", {})
        # Prepare header
        headers = ["item_id", "name", "low", "high", "avgLowPrice", "avgHighPrice", "lowPriceVolume", "highPriceVolume"]
        rows = self._build_ge_export_rows(ge_data)
        try:
            self._write_ge_export_csv(path, headers, rows)
            messagebox.showinfo("Export Complete", f"Exported {len(rows)} items to:\n{path}")
        except Exception as e:
            messagebox.showerror("Export Error", f"Failed to write CSV: {e}")

    def import_runelite_json(self):
        """Import Runelite GE JSON export file containing transaction data."""
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json"), ("All", "*.*")])
        if not path:
            return

        self._maybe_clear_existing_import_rows()
        data = self._load_runelite_json_data(path)
        ts = int(time.time())

        if not isinstance(data, list):
            messagebox.showerror("Import Error", "Expected a JSON array of transactions.")
            return

        item_transactions = self._group_runelite_transactions(data)
        to_insert = self._build_import_flip_rows(item_transactions, ts)
        recipe_insert = self._build_import_recipe_rows(item_transactions, ts)

        try:
            self._persist_import_rows(to_insert, recipe_insert)
            self.logger.info("Imported %d flips, %d recipes from Runelite JSON",
                             len(to_insert), len(recipe_insert))
            self._show_runelite_import_success(len(to_insert), len(recipe_insert))
            self._refresh_trackers_after_import()
        except Exception as e:
            self.logger.exception("Failed to import flips: %s", e)
            messagebox.showerror("Import Error", f"Failed to save imported flips: {e}")

    @staticmethod
    def fetch_mapping() -> list[Dict[str, Any]]:
        try:
            ua = "RYUREXUltimateFlipper - Mapping"
            return get_json("mapping", ua)
        except Exception:
            messagebox.showerror("Error", "Failed to fetch item mapping.")
            return []

    def load_config(self) -> dict:
        try:
            if os.path.exists(CONFIG_FILE):
                cfg = self._read_config_file(CONFIG_FILE)
                self._config_seen = json.loads(json.dumps(cfg))
                cfg = self._migrate_colors(cfg)
                return cfg
        except Exception as e:
            self.logger.exception("Failed to load config; using defaults: %s", e)
            self._keep_damaged_config(CONFIG_FILE)
        return {}

    @staticmethod
    def _read_config_file(path: str, attempts: int = 5) -> dict:
        """Read the settings, trying again while another program has the file open for a moment."""
        for attempt in range(attempts):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                break
            except OSError:
                if attempt == attempts - 1:
                    raise
                time.sleep(0.1)
        if not isinstance(cfg, dict):
            raise ValueError("settings file does not hold a settings object")
        return cfg

    def _keep_damaged_config(self, path: str) -> None:
        """The next save writes default settings over the file, so keep a copy to recover favorites and presets from."""
        try:
            copy = f"{path}.damaged-{time.strftime('%Y%m%d-%H%M%S')}"
            shutil.copy2(path, copy)
            self.logger.error("Settings could not be read. A copy was kept at %s", copy)
        except OSError as e:
            self.logger.error("Could not keep a copy of the unreadable settings: %s", e)

    # V1 web-palette trend tag colors — single source of truth for all treeviews.
    _TREND_TAG_COLORS: Dict[str, str] = {
        "trend_bull": "#8ff0b8",  # --color-ok   (green)
        "trend_bear": "#ff9a9a",  # --color-bad  (red)
        "trend_side": "#ffe485",  # --color-warn (yellow)
        "trend_none": "#9fb1d6",  # --color-muted
    }

    # Map: old default value → new default value, keyed by color name.
    # Only values that exactly match the OLD default are replaced.
    # User-customised colors (anything else) are left untouched.
    _OLD_COLOR_DEFAULTS: Dict[str, str] = {
        "background":   "#1e1e1e",
        "foreground":   "#ffffff",
        "secondary_fg": "#dddddd",
        "button_bg":    "#2d2d2d",
        "active_bg":    "#3a3a3a",
        "tree_bg":      "#2d2d2d",
        "heading_bg":   "#252525",
        "selected":     "#004c99",
        "tab_bg":       "#2d2d2d",
        "selected_tab": "#004c99",
        "tab_fg":       "#ffffff",
        "time_fg":      "#aaaaaa",
    }

    def _migrate_colors(self, cfg: dict) -> dict:
        """Replace any saved color that still holds an old default with the new default.

        Colors the user has actually customised (i.e. value ≠ old default) are preserved.
        """
        saved = cfg.get("colors")
        if not isinstance(saved, dict):
            return cfg
        migrated = dict(saved)
        changed = False
        for key, old_val in self._OLD_COLOR_DEFAULTS.items():
            if migrated.get(key, "").lower() == old_val.lower():
                new_val = self.default_colors.get(key)
                if new_val and new_val.lower() != old_val.lower():
                    migrated[key] = new_val
                    changed = True
        if changed:
            cfg = dict(cfg)
            cfg["colors"] = migrated
            self.logger.info("Migrated %d saved color(s) to V1 web palette.", sum(
                1 for k, v in self._OLD_COLOR_DEFAULTS.items()
                if saved.get(k, "").lower() == v.lower()
                and self.default_colors.get(k, "").lower() != v.lower()
            ))
        return cfg

    def _collect_filter_entry_config(self) -> Dict[str, Any]:
        return {
            "bank": str(safe_int(self.config.get("bank", 100_000_000), 100_000_000)),
            "aggr": self._get_core_filter_text("aggr", "0.15"),
            "max_data_age_min": self._get_core_filter_text("max_data_age_min", "10"),
            "n": FLIP_RESULTS_FIXED_N,
        }

    def _collect_filter_toggle_config(self) -> Dict[str, Any]:
        return {}

    def _write_config_file(self, config: Dict[str, Any]) -> None:
        """Save the settings in one step, keeping what the local engine or website changed in the file meanwhile.

        The three lists stay the app's own: the website stores them in another form, and the list sync joins them.
        """
        ours = json.loads(json.dumps(config))
        with self._config_file_lock:
            merged = ours
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    on_disk = json.load(f)
                if isinstance(on_disk, dict):
                    merged = keep_outside_changes(
                        ours, self._config_seen, on_disk, skip=("favorites", "blocklist", "alerts"))
            except (OSError, ValueError):
                pass  # no settings file yet, or a damaged one: write ours
            atomic_write_json(CONFIG_FILE, merged, indent=2)
            self._config_seen = ours

    def save_config(self):
        try:
            config = dict(self.config) if isinstance(getattr(self, "config", None), dict) else {}
            # _settings_ok: True only once settings_tab completed full initialization.
            # When False, widget reads for settings-tab keys fall back to self.config values
            # so a partially-initialised Settings tab cannot silently reset saved settings.
            # Pattern for future widget reads:
            #   "key": widget.get() if (_settings_ok and hasattr(self, "widget")) else self.config.get("key", default)
            _settings_ok: bool = "settings_tab" in getattr(self, "_initialized_tabs", set())
            config.update({
                "blocklist": self.blocklist,
                "alerts": self.alerts,
                "favorites": self.favorites,
                "hidden_potions": self.hidden_potions,
                "hidden_trees": self.hidden_trees,
                "min_potion_profit": self.min_potion_profit,
                "potion_share_pct": self.potion_share_pct,
                "min_sapling_profit": self.min_sapling_profit,
                "notification_sound": self.notification_sound,
                "volume_spike_multiplier": self.volume_spike_multiplier,
                "colors": self.colors,
                "geometry": self.root.winfo_geometry(),
                "discord_enabled": self.discord_enabled_var.get() if (_settings_ok and hasattr(self, "discord_enabled_var")) else self.config.get("discord_enabled", self.discord_enabled),
                "discord_webhook_url": self.webhook_url_entry.get().strip() if (_settings_ok and hasattr(self, "webhook_url_entry")) else self.config.get("discord_webhook_url", self.discord_webhook_url),
                "runelite_source": self.runelite_source,
                "api_connection_enabled": bool(self._derive_api_connection_enabled()) if (_settings_ok and hasattr(self, "api_key_entry")) else bool(self.config.get("api_connection_enabled", self.api_connection_enabled)),
                "remote_base_mode": str(getattr(self, "remote_base_mode", "") or "vps"),
                "user_api_key": self.api_key_entry.get().strip() if (_settings_ok and hasattr(self, "api_key_entry")) else str(self.config.get("user_api_key", self.user_api_key)).strip(),
                "remote_api_base_url": str(self.remote_api_base_url or "").strip().rstrip("/"),  # not text that is still being typed
                "item_link_target": self._normalize_item_link_target(self.item_link_target_var.get()) if (_settings_ok and hasattr(self, "item_link_target_var")) else self._normalize_item_link_target(self.config.get("item_link_target", self.item_link_target)),
                "local_fleet_script_path": self._resolve_local_fleet_script_path(
                    self.local_fleet_path_entry.get().strip() if (_settings_ok and hasattr(self, "local_fleet_path_entry")) else self.local_fleet_script_path
                ) or (self.local_fleet_path_entry.get().strip() if (_settings_ok and hasattr(self, "local_fleet_path_entry")) else self.local_fleet_script_path),
                "discord_price_alerts": self.discord_price_alerts_var.get() if (_settings_ok and hasattr(self, "discord_price_alerts_var")) else self.config.get("discord_price_alerts", self.discord_price_alerts),
                # Notification settings
                "notify_potions": self.notify_potions_var.get() if hasattr(self, "notify_potions_var") else self.notify_potions,
                "potions_value": (safe_int(self.potions_value_entry.get()) * 1000) if hasattr(self, "potions_value_entry") else self.potions_value,
                "notify_saplings": self.notify_saplings_var.get() if hasattr(self, "notify_saplings_var") else self.notify_saplings,
                "saplings_value": (safe_int(self.saplings_value_entry.get()) * 1000) if hasattr(self, "saplings_value_entry") else self.saplings_value,
                "notify_sets": self.notify_sets_var.get() if hasattr(self, "notify_sets_var") else self.notify_sets,
                "sets_value": (safe_int(self.sets_value_entry.get()) * 1000) if hasattr(self, "sets_value_entry") else self.sets_value,
                "notify_godswords": self.notify_godswords_var.get() if hasattr(self, "notify_godswords_var") else self.notify_godswords,
                "godswords_value": (safe_int(self.godswords_value_entry.get()) * 1000) if hasattr(self, "godswords_value_entry") else self.godswords_value,
                "notify_crafting": self.notify_crafting_var.get() if hasattr(self, "notify_crafting_var") else self.notify_crafting,
                "crafting_value": (safe_int(self.crafting_value_entry.get()) * 1000) if hasattr(self, "crafting_value_entry") else self.crafting_value,
                "notify_herb": self.notify_herb_var.get() if hasattr(self, "notify_herb_var") else self.notify_herb,
                "herb_value": (safe_int(self.herb_value_entry.get()) * 1000) if hasattr(self, "herb_value_entry") else self.herb_value,
                "notify_high_alch": self.notify_high_alch_var.get() if hasattr(self, "notify_high_alch_var") else self.notify_high_alch,
                "high_alch_value": safe_int(self.high_alch_value_entry.get()) if hasattr(self, "high_alch_value_entry") else self.high_alch_value,
                "conversion_alert_cooldown": safe_int(self.conversion_alert_cooldown_entry.get()) if hasattr(self, "conversion_alert_cooldown_entry") else self.conversion_alert_cooldown,
                "notify_potions_saplings": self.notify_potions_var.get() if hasattr(self, "notify_potions_var") else self.notify_potions,
                "potions_saplings_value": (safe_int(self.potions_value_entry.get()) * 1000) if hasattr(self, "potions_value_entry") else self.potions_value,
                "potions_saplings_cooldown": safe_int(self.conversion_alert_cooldown_entry.get()) if hasattr(self, "conversion_alert_cooldown_entry") else self.conversion_alert_cooldown,
                "notify_profit_call": self.notify_saplings_var.get() if hasattr(self, "notify_saplings_var") else self.notify_saplings,
                "profit_call_value": (safe_int(self.saplings_value_entry.get()) * 1000) if hasattr(self, "saplings_value_entry") else self.saplings_value,
                "profit_call_cooldown": safe_int(self.conversion_alert_cooldown_entry.get()) if hasattr(self, "conversion_alert_cooldown_entry") else self.conversion_alert_cooldown,
                "notify_sets_godswords": (self.notify_sets_var.get() or self.notify_godswords_var.get()) if hasattr(self, "notify_sets_var") and hasattr(self, "notify_godswords_var") else (self.notify_sets or self.notify_godswords),
                "sets_godswords_value": max(
                    (safe_int(self.sets_value_entry.get()) * 1000) if hasattr(self, "sets_value_entry") else self.sets_value,
                    (safe_int(self.godswords_value_entry.get()) * 1000) if hasattr(self, "godswords_value_entry") else self.godswords_value,
                ),
                "unified_w_dip": safe_float(self.unified_w_dip.get(), 0.35) if hasattr(self, "unified_w_dip") else 0.35,
                "unified_w_snipe": safe_float(self.unified_w_snipe.get(), 0.25) if hasattr(self, "unified_w_snipe") else 0.25,
                "unified_w_mi": safe_float(self.unified_w_mi.get(), 0.20) if hasattr(self, "unified_w_mi") else 0.20,
                "signal_alert_min_score": safe_float(self.signal_alert_min_score.get(), 0.72) if hasattr(self, "signal_alert_min_score") else 0.72,
                "signal_alert_cooldown_min": safe_int(self.signal_alert_cooldown_min.get(), 30) if hasattr(self, "signal_alert_cooldown_min") else 30,
                "signal_alert_flip_enabled": bool(self.signal_alert_flip_enabled.get()) if hasattr(self, "signal_alert_flip_enabled") else True,
                "signal_alert_snipe_enabled": bool(self.signal_alert_snipe_enabled.get()) if hasattr(self, "signal_alert_snipe_enabled") else True,
                "signal_alert_dump_enabled": bool(self.signal_alert_dump_enabled.get()) if hasattr(self, "signal_alert_dump_enabled") else True,
                "signal_alert_dip_enabled": bool(self.signal_alert_dip_enabled.get()) if hasattr(self, "signal_alert_dip_enabled") else True,
                "analytics_mode": self.analytics_mode.get() if hasattr(self, "analytics_mode") else str(self.config.get("analytics_mode", "Fast Heuristic")),
                "analytics_capital_m": max(1, safe_int(self.analytics_capital.get(), 100)) if hasattr(self, "analytics_capital") else safe_int(self.config.get("analytics_capital_m", 100), 100),
                "analytics_scan_all_items": bool(self.analytics_scan_all_var.get()) if hasattr(self, "analytics_scan_all_var") else bool(self.config.get("analytics_scan_all_items", False)),
                "event_mode_enabled": bool(self.event_mode_enabled_var.get()) if hasattr(self, "event_mode_enabled_var") else bool(self.config.get("event_mode_enabled", False)),
                "event_window_hours": max(1.0, min(168.0, safe_float(self.event_window_hours_var.get(), 24.0))) if hasattr(self, "event_window_hours_var") else max(1.0, min(168.0, safe_float(self.config.get("event_window_hours", 24.0), 24.0))),
                "event_decay_strength": max(0.0, min(1.0, safe_float(self.event_decay_strength_var.get(), 0.30))) if hasattr(self, "event_decay_strength_var") else max(0.0, min(1.0, safe_float(self.config.get("event_decay_strength", 0.30), 0.30))),
                "analytics_timeframe": self.analytics_timeframe.get() if hasattr(self, "analytics_timeframe") else str(self.config.get("analytics_timeframe", "5m")),
                "analytics_top_n": max(10, safe_int(self.analytics_top_n.get(), 50)) if hasattr(self, "analytics_top_n") else max(10, safe_int(self.config.get("analytics_top_n", 50), 50)),
                "analytics_min_vol": max(0, safe_int(self.analytics_min_vol.get(), 5)) if hasattr(self, "analytics_min_vol") else max(0, safe_int(self.config.get("analytics_min_vol", 5), 5)),
                "analytics_auto_enabled": bool(self.analytics_auto_var.get()) if hasattr(self, "analytics_auto_var") else bool(self.config.get("analytics_auto_enabled", True)),
                "dip_discord_min_stars": max(1, min(3, safe_int(self.dip_discord_min_stars.get(), 1))) if hasattr(self, "dip_discord_min_stars") else 1,
                "dump_alert_channel_id": self.dump_alert_channel_entry.get().strip() if (_settings_ok and hasattr(self, "dump_alert_channel_entry")) else str(getattr(self, "dump_alert_channel_id", "") or "").strip(),
                "dump_alpha": safe_float(self.dump_alpha.get(), 1.03) if hasattr(self, "dump_alpha") else 1.03,
                "dump_min_roi": safe_float(self.dump_min_roi.get(), 1.0) if hasattr(self, "dump_min_roi") else 1.0,
                "dump_min_daily_vol": max(1000, safe_int(self.dump_min_daily_vol.get(), 20000)) if hasattr(self, "dump_min_daily_vol") else 20000,
                "dump_max_age_hours": max(1.0, safe_float(self.dump_max_age_hours.get(), 24.0)) if hasattr(self, "dump_max_age_hours") else 24.0,
                "buymeacoffee_url": self.buymeacoffee_url if hasattr(self, "buymeacoffee_url") else "https://buymeacoffee.com/ryurex",
                "compact_tabs_mode": bool(self.compact_tabs_mode_var.get()) if hasattr(self, "compact_tabs_mode_var") else True,
                "slot_pred_auto": bool(self.slot_pred_auto_var.get()) if hasattr(self, "slot_pred_auto_var") else True,
                "slot_pred_auto_tf": self.slot_pred_auto_tf_var.get() if hasattr(self, "slot_pred_auto_tf_var") else "1h",
                "slot_pred_auto_interval_sec": safe_int(self.slot_pred_auto_interval_sec.get(), 300) if hasattr(self, "slot_pred_auto_interval_sec") else 300,
                "slot_pred_alert_tf": self.slot_pred_alert_tf_var.get() if hasattr(self, "slot_pred_alert_tf_var") else "1h",
                "slot_pred_alert_dir": self.slot_pred_alert_dir_var.get() if hasattr(self, "slot_pred_alert_dir_var") else "Above",
                "slot_pred_alert_target": self.slot_pred_alert_target_var.get() if hasattr(self, "slot_pred_alert_target_var") else "0",
                "slot_pred_alert_cooldown_min": safe_int(self.slot_pred_alert_cooldown_min.get(), 15) if hasattr(self, "slot_pred_alert_cooldown_min") else 15,
                "slot_price_alerts": self.slot_price_alerts if hasattr(self, "slot_price_alerts") else [],
                "conversion_filters": {
                    key: {
                        "min_profit_k": max(0, safe_int(getattr(filters.get("min_profit_k"), "get", lambda: 0)(), 0)),
                        "min_roi": max(0.0, safe_float(getattr(filters.get("min_roi"), "get", lambda: 0.0)(), 0.0)),
                        "min_profit_hr_k": max(0.0, safe_float(getattr(filters.get("min_profit_hr_k"), "get", lambda: 0.0)(), 0.0)),
                    }
                    for key, filters in getattr(self, "_conv_filters", {}).items()
                } if hasattr(self, "_conv_filters") else dict(self.config.get("conversion_filters", {})),
            })

            panel_width = safe_int(self.config.get("flipping_filters_width", FLIPPING_PANEL_DEFAULT_WIDTH), FLIPPING_PANEL_DEFAULT_WIDTH)
            if hasattr(self, "flipping_paned"):
                try:
                    panel_width = int(self.flipping_paned.sashpos(0))
                except Exception as _sash_exc:
                    self.logger.debug("Failed reading flipping sash position: %s", _sash_exc)
            if hasattr(self, "flipping_panel_width_entry"):
                try:
                    entered_width = safe_int(self.flipping_panel_width_entry.get(), panel_width)
                    panel_width = self._clamp_flipping_panel_width(entered_width)
                except Exception as _entry_exc:
                    self.logger.debug("Failed reading flipping panel width entry: %s", _entry_exc)
            else:
                panel_width = self._clamp_flipping_panel_width(panel_width)
            config["flipping_filters_width"] = panel_width
            if hasattr(self, "flipping_paned"):
                try:
                    self.flipping_paned.sashpos(0, panel_width)
                except Exception as _sash_set_exc:
                    self.logger.debug("Failed applying flipping sash position: %s", _sash_set_exc)

            config.update(self._collect_filter_entry_config())

            # use_tax_var fully removed
            config["use_tax"] = self.config.get("use_tax", True)
            config["hcw_enabled"] = bool(getattr(self, "hcw_enabled", True))
            config["world"] = getattr(self, "world", "main")
            config["collect_ts_enabled"] = (
                self.collect_ts_var.get() if hasattr(self, "collect_ts_var") else self.collect_ts_enabled
            )
            config["alerts_sent"] = {str(k): [v[0], v[1]] for k, v in dict(getattr(self, "_alerts_sent", {}) or {}).items()}
            config["active_preset"] = self.preset_var.get() if hasattr(self, "preset_var") else "Custom"
            config["preset_filters"] = self.preset_filters if hasattr(self, "preset_filters") else {}
            config["custom_presets"] = self.custom_presets if hasattr(self, "custom_presets") else {}

            config.update(self._collect_filter_toggle_config())

            self._write_config_file(config)
            self.local_fleet_script_path = str(config.get("local_fleet_script_path", self.local_fleet_script_path)).strip() or self.local_fleet_script_path
            self.api_connection_enabled = bool(config.get("api_connection_enabled", self.api_connection_enabled))
            self.runelite_source = "ryurex"
            self.user_api_key = str(config.get("user_api_key", self.user_api_key)).strip()
            self.remote_api_base_url = str(config.get("remote_api_base_url", self.remote_api_base_url)).strip().rstrip("/")
            self.item_link_target = self._normalize_item_link_target(config.get("item_link_target", self.item_link_target))
            self.dump_alert_channel_id = str(config.get("dump_alert_channel_id", self.dump_alert_channel_id)).strip()
            self.config = config
        except Exception as e:
            self.logger.exception("Failed to save config: %s", e)

    # ── Dark-theme helpers for plain-tk widgets ────────────────────────────────

    def _style_listbox(self, lb: tk.Listbox) -> None:
        """Apply dark palette to a plain tk.Listbox."""
        c = self.colors
        lb.configure(
            bg=c.get("button_bg", "#171a21"),
            fg=c.get("foreground", "#e6ecff"),
            selectbackground=c.get("selected", "#1a3a5c"),
            selectforeground=c.get("foreground", "#e6ecff"),
            activestyle="none",
            relief="flat",
            borderwidth=1,
            highlightthickness=1,
            highlightbackground="#2a3244",
            highlightcolor="#4da3ff",
        )

    def _style_text(self, txt: tk.Text) -> None:
        """Apply dark palette to a plain tk.Text widget."""
        c = self.colors
        txt.configure(
            bg=c.get("tree_bg", "#171a21"),
            fg=c.get("foreground", "#e6ecff"),
            insertbackground=c.get("foreground", "#e6ecff"),
            selectbackground=c.get("selected", "#1a3a5c"),
            selectforeground=c.get("foreground", "#e6ecff"),
            relief="flat",
            borderwidth=1,
            highlightthickness=1,
            highlightbackground="#2a3244",
            highlightcolor="#4da3ff",
        )

    def _style_menu(self, menu: tk.Menu) -> None:
        """Apply dark palette to a plain tk.Menu (context/popup menu)."""
        c = self.colors
        menu.configure(
            bg=c.get("button_bg", "#171a21"),
            fg=c.get("foreground", "#e6ecff"),
            activebackground=c.get("selected", "#1a3a5c"),
            activeforeground=c.get("foreground", "#e6ecff"),
            relief="flat",
            borderwidth=1,
            tearoff=False,
        )

    def _apply_trend_tags(self, tree) -> None:
        """Apply V1-palette trend foreground tags to a ttk.Treeview."""
        for tag, color in self._TREND_TAG_COLORS.items():
            tree.tag_configure(tag, foreground=color)

    def apply_styles(self):
        s = ttk.Style()
        s.theme_use("default")
        c = self.colors

        # ── PIL-based rounded button images ───────────────────────────────────
        # Always rebuild so colour theme changes take effect immediately.
        self._style_imgs = {}

        RADIUS = 8
        BTN_H  = 28
        BTN_W  = RADIUS * 2 + 8  # wide enough for a 9-slice centre tile

        def _hex_to_rgb(hex_color: str) -> tuple:
            hex_color = hex_color.lstrip("#")
            return (int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16))

        def _hex_to_rgba(hex_color: str) -> tuple:
            r, g, b = _hex_to_rgb(hex_color)
            return (r, g, b, 255)

        def _lighten(hex_color: str, amount: int = 20) -> str:
            r, g, b = _hex_to_rgb(hex_color)
            return "#{:02x}{:02x}{:02x}".format(
                min(255, r + amount), min(255, g + amount), min(255, b + amount))

        _corner_bg = c["background"]

        def _rr_photo(fill: str, outline: str | None = None, w: int = BTN_W,
                      h: int = BTN_H, r: int = RADIUS,
                      corner_bg: str = _corner_bg) -> ImageTk.PhotoImage:
            """Rounded-rectangle button image.  Corners are filled with *corner_bg*
            (the parent frame colour) so they never show white on hover."""
            key = f"{fill}_{outline}_{w}_{h}_{r}_{corner_bg}"
            if key in self._style_imgs:
                return self._style_imgs[key]
            # Use plain RGB — no alpha channel so tkinter never shows white corners.
            img = Image.new("RGB", (w, h), _hex_to_rgb(corner_bg))
            drw = ImageDraw.Draw(img)
            drw.rounded_rectangle(
                [0, 0, w - 1, h - 1], radius=r,
                fill=_hex_to_rgb(fill),
                outline=_hex_to_rgb(outline) if outline else None,
                width=1 if outline else 0,
            )
            ph = ImageTk.PhotoImage(img)
            self._style_imgs[key] = ph
            return ph

        _bg   = c["button_bg"]
        _act  = c["active_bg"]
        _sel  = c["selected"]
        _dis  = "#0f1115"
        _bord = "#2a3244"          # --color-border (web V1)
        _bord_act = "#3a4a66"      # scrollbar thumb / hover border

        _btn_n = _rr_photo(_bg,  _bord)
        _btn_a = _rr_photo(_act, _bord_act)
        _btn_p = _rr_photo(_sel, _lighten(_sel, 20))
        _btn_d = _rr_photo(_dis, "#333333")

        if hasattr(s, "element_delete"):
            try:
                s.element_delete("RyuBtn.btn")
            except Exception:
                self.logger.debug("Style element cleanup skipped.", exc_info=True)
        try:
            s.element_create(
                "RyuBtn.btn", "image", _btn_n,
                ("active",   _btn_a),
                ("pressed",  _btn_p),
                ("disabled", _btn_d),
                border=RADIUS, sticky="nsew",
            )
            s.layout("TButton", [(
                "RyuBtn.btn", {"sticky": "nsew", "children": [(
                    "Button.padding", {"sticky": "nsew", "children": [
                        ("Button.label", {"sticky": "nsew"})
                    ]}
                )]}
            )])
        except Exception:
            self.logger.debug("Custom ttk button style creation unavailable on this platform.", exc_info=True)

        s.configure("TButton",
            foreground=c["foreground"],
            font=("Segoe UI", 9),
            padding=[10, 5],
            relief="flat",
            borderwidth=0,
            anchor="center",
        )
        s.map("TButton",
            foreground=[("disabled", "#555555")],
        )

        # ── Global / Frame / Label ─────────────────────────────────────────────
        s.configure(".",
            background=c["background"],
            foreground=c["foreground"],
            font=("Segoe UI", 9),
        )
        s.configure("TFrame", background=c["background"])
        s.configure("TLabel",
            background=c["background"],
            foreground=c["secondary_fg"],
            font=("Segoe UI", 9),
        )
        s.configure("TCheckbutton",
            background=c["background"],
            foreground=c["secondary_fg"],
            font=("Segoe UI", 9),
        )
        s.map("TCheckbutton",
            background=[("active", c["button_bg"])],
            foreground=[("active", c["foreground"])],
        )

        # ── Entry / Combobox / Spinbox ─────────────────────────────────────────
        s.configure("TEntry",
            fieldbackground=c["button_bg"],
            foreground=c["foreground"],
            insertcolor=c["foreground"],
            selectbackground=c["selected"],
            selectforeground=c["foreground"],
            focuscolor="#4da3ff",
            relief="flat",
            borderwidth=1,
            padding=[4, 3],
        )
        # Without this map, read-only and disabled fields fall back to the light system colour.
        s.map("TEntry",
            fieldbackground=[("disabled", c["button_bg"]), ("readonly", c["button_bg"])],
            foreground=[("disabled", c["secondary_fg"]), ("readonly", c["foreground"])],
        )
        s.configure("TCombobox",
            fieldbackground=c["button_bg"],
            foreground=c["foreground"],
            selectbackground=c["selected"],
            selectforeground=c["foreground"],
            arrowcolor=c["foreground"],
            focuscolor="#4da3ff",
            relief="flat",
            borderwidth=1,
            padding=[3, 3],
        )
        s.map("TCombobox",
            fieldbackground=[("readonly", c["button_bg"])],
            selectbackground=[("readonly", c["selected"])],
        )
        s.configure("TSpinbox",
            fieldbackground=c["button_bg"],
            foreground=c["foreground"],
            insertcolor=c["foreground"],
            arrowcolor=c["foreground"],
            selectbackground=c["selected"],
            selectforeground=c["foreground"],
            focuscolor="#4da3ff",
            relief="flat",
            borderwidth=1,
            padding=[3, 2],
        )

        # ── Treeview ───────────────────────────────────────────────────────────
        s.configure("Treeview",
            background=c["tree_bg"],
            foreground=c["foreground"],
            fieldbackground=c["tree_bg"],
            rowheight=26,
            relief="flat",
            borderwidth=0,
            font=("Segoe UI", 9),
        )
        s.configure("Treeview.Heading",
            background=c["heading_bg"],
            foreground=c["foreground"],
            relief="flat",
            borderwidth=0,
            font=("Segoe UI", 9, "bold"),
            padding=[4, 4],
        )
        s.map("Treeview",
            background=[("selected", c["selected"])],
            foreground=[("selected", c["foreground"])],
        )
        s.map("Treeview.Heading",
            background=[("active", _lighten(c["heading_bg"], 10))],
        )

        # ── Notebook ───────────────────────────────────────────────────────────
        # tabmargins=[left, top, right, bottom]
        s.configure("TNotebook",
            background=c["background"],
            borderwidth=0,
            tabmargins=[2, 2, 2, 0],
        )
        s.configure("TNotebook.Tab",
            background=c["tab_bg"],
            foreground=c["tab_fg"],
            padding=[14, 5, 14, 5],
            font=("Segoe UI", 9),
            relief="flat",
            borderwidth=0,
        )
        s.map("TNotebook.Tab",
            background=[("selected", c["selected_tab"]), ("active", _lighten(c["tab_bg"], 14))],
            foreground=[("selected", c["foreground"]), ("active", c["foreground"])],
            # No 'expand' — it causes black-stripe paint artefacts on click.
        )

        # ── LabelFrame ─────────────────────────────────────────────────────────
        s.configure("TLabelframe",
            background=c["background"],
            bordercolor="#2a3244",   # --color-border
            relief="flat",
            borderwidth=1,
        )
        s.configure("TLabelframe.Label",
            background=c["background"],
            foreground="#4da3ff",    # --color-accent
            font=("Segoe UI", 9, "bold"),
        )

        # ── Scrollbar ──────────────────────────────────────────────────────────
        s.configure("TScrollbar",
            background=_bord_act,       # #3a4a66 — thumb
            troughcolor="#2a3244",       # --color-border — trough
            arrowcolor=c["secondary_fg"],
            relief="flat",
            borderwidth=0,
            width=10,
        )
        s.map("TScrollbar",
            background=[("active", "#4a5a7a"), ("pressed", "#4da3ff")],
        )

        # ── Radiobutton / Scale ────────────────────────────────────────────────
        s.configure("TRadiobutton",
            background=c["background"],
            foreground=c["secondary_fg"],
            font=("Segoe UI", 9),
        )
        s.map("TRadiobutton",
            background=[("active", c["button_bg"])],
            foreground=[("active", c["foreground"])],
        )
        s.configure("TScale",
            background=c["background"],
            troughcolor=c["button_bg"],
            sliderrelief="flat",
        )

        # ── Separator ─────────────────────────────────────────────────────────
        s.configure("TSeparator", background="#2a3244")  # --color-border

        # ── Root window ───────────────────────────────────────────────────────
        self.root.configure(bg=c["background"])
        self.time_label.config(background=c["background"], foreground=c["time_fg"])
        if hasattr(self, "buymeacoffee_label"):
            self.buymeacoffee_label.config(background=c["background"], foreground=c["secondary_fg"])

        # ── Status bar labels ─────────────────────────────────────────────────
        for _lbl in ("lbl_status_client", "lbl_status_remote",
                     "lbl_status_localweb", "lbl_status_dashboard", "lbl_status_weblink"):
            if hasattr(self, _lbl):
                getattr(self, _lbl).config(bg=c["background"])
        if hasattr(self, "status_line"):
            self.status_line.configure(bg=c["background"])
        if hasattr(self, "status_line_center"):
            self.status_line_center.configure(bg=c["background"])

        # ── Settings window background ────────────────────────────────────────
        if hasattr(self, "_settings_win"):
            self._settings_win.configure(bg=c["background"])

        # ── Win11 dark title bar via DWM ──────────────────────────────────────
        try:
            import ctypes
            DWMWA_DARK = 20
            _set = ctypes.windll.dwmapi.DwmSetWindowAttribute
            _dark = ctypes.byref(ctypes.c_int(1))
            _sz   = ctypes.sizeof(ctypes.c_int)
            for _hwnd_source in [self.root, self._settings_win]:
                _hwnd = ctypes.windll.user32.GetParent(_hwnd_source.winfo_id())
                if not _hwnd:
                    _hwnd = _hwnd_source.winfo_id()
                _set(_hwnd, DWMWA_DARK, _dark, _sz)
        except Exception:
            self.logger.debug("Could not enable Win11 dark title bar attributes.", exc_info=True)

    def update_time(self):
        now = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.time_label.config(text=f"Current time: {now}")
        self.time_job = self.root.after(1000, self.update_time)

    def _monitor_connections_loop(self):
        # Skip HTTP + file-read work when the app is minimised.
        try:
            if self.root.state() == "iconic":
                self._connection_monitor_job = self.root.after(15_000, self._monitor_connections_loop)
                return
        except Exception as _state_exc:
            self.logger.debug("Connection monitor state check failed: %s", _state_exc)
        # Throttle: guard against accidental back-to-back calls (startup, tab changes).
        _now = time.time()
        if _now - getattr(self, "_conn_monitor_last_check_ts", 0.0) < 13:
            self._connection_monitor_job = self.root.after(15_000, self._monitor_connections_loop)
            return
        self._conn_monitor_last_check_ts = _now
        # One check at a time: a slow remote (two 6 s calls plus a retry) can outlast the 15 s cadence, and
        # overlapping threads would race each other writing the status labels.
        if getattr(self, "_conn_monitor_busy", False):
            self._connection_monitor_job = self.root.after(15_000, self._monitor_connections_loop)
            return
        self._conn_monitor_busy = True

        def _check():
            client_status = "Unknown"
            remote_status = "Offline"
            discord_status = "Missing"
            localweb_status = "Offline"
            dashboard_status = "Offline"
            client_color = "#ff5c7a"
            remote_color = "#ff5c7a"
            discord_color = "#ff5c7a"
            localweb_color = "#ff5c7a"
            dashboard_color = "#ff5c7a"

            # 1. Local Web Check
            try:
                import requests
                r = requests.get("http://127.0.0.1:3670/health", timeout=2)
                if r.status_code == 200:
                    localweb_status = "Online"
                    localweb_color = "#2ecc71"
            except Exception as _health_exc:
                self.logger.debug("Local web health probe failed: %s", _health_exc)

            # 1b. Local dashboard frontend check (served from the v3 web app)
            try:
                import requests
                # HEAD: only the status matters, no need to pull the whole page every 15 s
                dashboard_resp = requests.head("http://127.0.0.1:3670/dashboard", timeout=2, allow_redirects=True)
                if dashboard_resp.status_code == 200:
                    dashboard_status = "Online"
                    dashboard_color = "#2ecc71"
                elif localweb_status == "Online":
                    # the web server is up but its dashboard page is not: show that instead of a plain "Online"
                    localweb_status, localweb_color = "Degraded (dashboard page failing)", "#ffb020"
            except Exception as _dashboard_exc:
                self.logger.debug("Local dashboard probe failed: %s", _dashboard_exc)

            # 1c. Explicit GUI<->web link check — REMOVED (redundant when Discord+VPS are authorized)

            # 2. Client Check
            try:
                from app.backend.slot_advisor import find_character_files
                files = find_character_files()
                if files:
                    latest = max(os.path.getmtime(f) for f in files)
                    age_min = (time.time() - latest) / 60.0
                    if age_min < 5:
                        client_status = "Online"
                        client_color = "#2ecc71"
                    elif age_min < 60:
                        client_status = "Idle"
                        client_color = "#ffb020"
                    else:
                        client_status = "Stale"
                        client_color = "#ff5c7a"
                else:
                    client_status = "Not Found"
                    client_color = "#ff5c7a"
            except Exception:
                client_status = "Error"
                client_color = "#ff5c7a"

            # 2. Remote Check — with 2-attempt retry to reduce false-negatives from SSH tunnel hiccups
            try:
                import requests
                from dotenv import load_dotenv
                load_dotenv(override=True)
                remote_base = os.getenv("RYUREX_REMOTE_BASE_URL", "").strip().strip('"').strip("'")
                # the live site the user connected in settings wins over the .env default
                _live_base = str(getattr(self, "remote_api_base_url", "")).strip().rstrip("/")
                _live_key = str(getattr(self, "user_api_key", "")).strip()
                _live_on = bool(getattr(self, "api_connection_enabled", False)) and _live_base.startswith("https://") and bool(_live_key)
                if _live_on:
                    remote_base = _live_base
                elif self.remote_base_mode == "local":
                    remote_base = ""  # Local mode never contacts another server
                if not remote_base:
                    remote_base = "http://127.0.0.1:3420"
                if "127.0.0.1:18000" in remote_base:
                    remote_base = remote_base.replace("127.0.0.1:18000", "127.0.0.1:3420")

                health_url = remote_base.rstrip("/") + "/health"
                _last_exc: Optional[Exception] = None
                for _attempt in range(2):
                    try:
                        resp = requests.get(health_url, timeout=6.0)
                        if resp.status_code == 200:
                            # three modes: Connected to VPS / Local only (no VPS) / OFF (unreachable)
                            if _live_on:
                                _key_ok = self._check_remote_key(_live_base, _live_key)
                                if _key_ok:
                                    remote_status, remote_color = "Connected to VPS", "#2ecc71"
                                elif _key_ok is False:
                                    remote_status, remote_color = "API key rejected", "#ff5c7a"
                                else:
                                    remote_status, remote_color = "VPS online, key not checked", "#ffb020"
                            else:
                                remote_status, remote_color = "Local only (no VPS)", "#4da3ff"
                        else:
                            remote_status = f"OFF (HTTP {resp.status_code})"
                            remote_color = "#ff5c7a"
                        _last_exc = None
                        break
                    except Exception as _e:
                        _last_exc = _e
                        if _attempt == 0:
                            time.sleep(1.5)
                if _last_exc is not None:
                    raise _last_exc
            except Exception as e:
                if getattr(self, "_app_running", True):
                    self.logger.error(f"Remote check failed: {e}")
                remote_status = "OFF (unreachable)"
                remote_color = "#ff5c7a"

            # 3. Discord Status
            try:
                discord_status, discord_color = _resolve_discord_status()
            except Exception:
                discord_status = "Error"
                discord_color = "#ff5c7a"

            if client_status == "Online" and remote_status == "Connected to VPS":
                client_status = "Online+Synced"

            # 4. RuneLite plugin: has any plugin client called the engine in the last couple of minutes?
            plugin_status, plugin_color = "Unknown", "#ffb020"
            try:
                import requests
                if _live_on:
                    # the plugin talks to the live site with the same key, so ask the live site about this account only
                    _lr = requests.get(
                        _live_base + "/api/v1/plugin/link",
                        headers={"Authorization": f"Bearer {_live_key}", "User-Agent": "RyurexFlipperGUI/1.0"},
                        timeout=6.0,
                    )
                    if _lr.status_code == 200:
                        _ld = _lr.json()
                        _age = _ld.get("last_seen_age_s")
                        if _ld.get("connected"):
                            plugin_status, plugin_color = "Connected", "#2ecc71"
                        elif _age is None:
                            plugin_status, plugin_color = "Not connected", "#ff5c7a"
                        else:
                            plugin_status, plugin_color = f"Idle ({int(_age) // 60}m ago)", "#ffb020"
                    elif _lr.status_code in (401, 403):
                        plugin_status, plugin_color = "Key rejected", "#ff5c7a"
                    else:
                        plugin_status, plugin_color = f"Server error {_lr.status_code}", "#ffb020"
                    _pr = None
                else:
                    _pr = requests.get("http://127.0.0.1:3420/api/v1/local/plugin-status", timeout=3.0)
                if _pr is not None and _pr.status_code == 200:
                    _pd = _pr.json()
                    if _pd.get("connected"):
                        _n = int(_pd.get("clients") or 1)
                        plugin_status = "Connected" if _n == 1 else f"Connected ({_n})"
                        plugin_color = "#2ecc71"
                    else:
                        _age = _pd.get("last_seen_age_s")
                        plugin_status = "Not connected" if _age is None else f"Idle ({int(_age) // 60}m ago)"
                        plugin_color = "#ff5c7a" if _age is None else "#ffb020"
            except Exception:
                plugin_status, plugin_color = "Engine offline", "#ff5c7a"
            if _live_on and plugin_status != "Connected":
                try:
                    # the plugin has its own server setting: does it call the engine on this PC instead?
                    _pr = requests.get("http://127.0.0.1:3420/api/v1/local/plugin-status", timeout=3.0)
                    if _pr.status_code == 200 and _pr.json().get("connected"):
                        plugin_status, plugin_color = "uses the Local server - change it in the plugin's settings", "#ffb020"
                except Exception:
                    pass  # the local engine is not running

            # 5. Live Grand Exchange slots from the Ryurex plugin -> the slot advisor's input folder.
            #    The plugin sends them to the account on the live site; the local advisor, GUI and dashboard read files,
            #    so each cycle the newest picture is written where the advisor already looks.
            if _live_on and getattr(self, "runelite_source", "ryurex") == "ryurex":
                try:
                    import requests
                    from app.backend.slot_advisor import stage_flipping_snapshot
                    _sr = requests.get(
                        _live_base + "/api/v1/plugin/slots",
                        headers={"Authorization": f"Bearer {_live_key}", "User-Agent": "RyurexFlipperGUI/1.0"},
                        timeout=6.0,
                    )
                    if _sr.status_code == 200:
                        _sd = _sr.json()
                        _sd.pop("status", None)
                        _sd.setdefault("accountName", "Ryurex plugin")
                        stage_flipping_snapshot(_sd, filename="ryurex-plugin-live.json")
                except Exception as _slot_exc:
                    self.logger.debug("Live slot feed failed: %s", _slot_exc)

            # 6. Price alerts both ways with your account (the plugin sees them too), about once a minute.
            if _live_on and self._account_lists_allowed(_live_base, _live_key) and time.time() - getattr(self, "_account_lists_at", 0.0) > 60:
                self._account_lists_at = time.time()
                try:
                    import requests
                    _body, _after = self._account_lists_body()
                    _lr = requests.post(
                        _live_base + "/api/v1/plugin/lists",
                        json=_body,
                        headers={"Authorization": f"Bearer {_live_key}", "User-Agent": "RyurexFlipperGUI/1.0"},
                        timeout=6.0,
                    )
                    if _lr.status_code == 200:
                        _ld = _lr.json()
                        _sent = getattr(self, "_alerts_sent", None)
                        if _sent is None:
                            _sent = self._alerts_sent = {}
                        for _iid, _sig in _after.items():
                            if _sig is None:
                                _sent.pop(_iid, None)
                            else:
                                _sent[_iid] = _sig
                        self.root.after(0, lambda d=_ld, c=bool(_after): self._after_account_sync(d, c))
                except Exception as _list_exc:
                    self.logger.debug("Account lists pull failed: %s", _list_exc)

            # Update Labels
            self.root.after(0, lambda: self.lbl_status_plugin.config(text=f"Ryurex Plugin: {plugin_status}", fg=plugin_color))
            self.root.after(0, lambda: self.lbl_status_client.config(text=f"Client: {client_status}", fg=client_color))
            self.root.after(0, lambda: self.lbl_status_remote.config(text=f"Remote: {remote_status}", fg=remote_color))
            self.root.after(0, lambda: self.lbl_status_localweb.config(text=f"Local Web: {localweb_status}", fg=localweb_color))
            # (the separate "Dashboard" label was dropped: Local Web already covers the same web app, see above)

        def _check_once():
            try:
                _check()
            finally:
                self._conn_monitor_busy = False

        threading.Thread(target=_check_once, daemon=True).start()
        self._connection_monitor_job = self.root.after(15000, self._monitor_connections_loop)

    def _check_remote_key(self, base: str, key: str):
        """Is the key valid on the server? Asked again after 10 minutes, or 1 minute after a no or an unclear answer."""
        now = time.time()
        checked = getattr(self, "_key_check", None)
        if checked and checked[0] == (base, key) and now - checked[2] < (600 if checked[1] else 60):
            return checked[1]
        from app.backend.remote_base import check_api_key
        result = check_api_key(base, key)
        self._key_check = ((base, key), result, now)
        self.root.after(0, self._refresh_api_connection_controls)
        return result

    def open_buymeacoffee(self, _event=None) -> None:
        try:
            webbrowser.open(self.buymeacoffee_url)
        except Exception:
            self.logger.exception("Failed opening BuyMeACoffee link")

    def _is_local_url(self, url: str) -> bool:
        value = str(url or "").strip().lower()
        return (not value) or ("127.0.0.1" in value) or ("localhost" in value)

    def _normalize_item_link_target(self, target: Any) -> str:
        # Item links always open the public site (never localhost or ge-tracker); old saved values map here too.
        return "live-web"

    def _current_item_link_target(self) -> str:
        settings_ready = "settings_tab" in getattr(self, "_initialized_tabs", set())
        if settings_ready and hasattr(self, "item_link_target_var"):
            return self._normalize_item_link_target(self.item_link_target_var.get())
        if hasattr(self, "item_link_target"):
            return self._normalize_item_link_target(self.item_link_target)
        return self._normalize_item_link_target(self.config.get("item_link_target", "live-web"))

    def _dashboard_base_url(self, prefer_remote: bool = False) -> str:
        remote_base = str(getattr(self, "remote_api_base_url", "") or "").strip().rstrip("/")
        if prefer_remote:
            if self.api_connection_enabled and remote_base and not self._is_local_url(remote_base):
                return remote_base
            # Safety: if API connection is disabled, force local dashboard URLs.
            return "http://127.0.0.1:3670"
        return "http://127.0.0.1:3670"

    def _item_page_url(
        self,
        item_name: str = "",
        item_id: Optional[int] = None,
        prefer_remote: bool = False,
        target: Optional[str] = None,
    ) -> str:
        resolved_name = str(item_name or "").strip()
        if not resolved_name and item_id:
            resolved_name = str(self.item_name_map.get(safe_int(item_id, 0), "")).strip()
        # Default and "live-web": the public site. Only an explicit "local-web" (the "Open in Local Dashboard"
        # buttons) opens the dashboard served from this PC.
        if str(target or "").strip().lower() == "local-web":
            base_url = self._dashboard_base_url()
        else:
            base_url = "https://ryurexflipper.bond"
        if not resolved_name:
            return f"{base_url}/item"
        safe_name = quote(resolved_name)
        suffix = "?world=hc" if getattr(self, "world", "main") == "hc" else ""  # open the same economy on the site
        return f"{base_url}/item/{safe_name}{suffix}"

    def _flip_tracker_dashboard_url(self) -> str:
        return f"{self._dashboard_base_url()}/dashboard#tracking"

    _LOCAL_ENGINE_HEALTH = "http://127.0.0.1:3420/health"
    _LOCAL_HEAD_HEALTH = "http://127.0.0.1:3069/health"
    _LOCAL_WEB_HEALTH = "http://127.0.0.1:3670/health"

    # service: (name shown to the user, attribute that holds our own process, health check)
    _LOCAL_SERVICES = {
        "engine": ("local engine", "_api_process", _LOCAL_ENGINE_HEALTH),
        "head": ("head API", "_head_process", _LOCAL_HEAD_HEALTH),
        "web": ("local website", "_web_process", _LOCAL_WEB_HEALTH),
    }

    def _start_service_process(
        self, name: str, command: List[str], cwd: str, env: Optional[Dict[str, str]] = None, own_log: bool = False
    ) -> bool:
        """Start one local service without a window. own_log: the service writes its log file itself."""
        label, attr, _ = self._LOCAL_SERVICES[name]
        try:
            with self._proc_lock:
                if self._closing:
                    return False
                if _process_alive(getattr(self, attr)):
                    return True
                with open(os.devnull, "ab") if own_log else local_stack.open_service_log(LOGS_DIR, name) as out:
                    proc = subprocess.Popen(
                        command,
                        cwd=cwd,
                        env=env,
                        stdin=subprocess.DEVNULL,
                        stdout=out,
                        stderr=subprocess.STDOUT,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                setattr(self, attr, proc)
                self._service_job.add(proc)
        except Exception:
            self.logger.exception("Failed starting the %s", label)
            return False
        return True

    def _spawn_bundled_service(self, name: str) -> bool:
        """Start a service from the services folder of a complete edition."""
        if name not in local_stack.included_services(BASE_DIR, V3_ROOT, True):
            return False  # the one-file .exe has no local services
        try:
            command, cwd = local_stack.service_command(name, BASE_DIR, sys.executable)
            env = local_stack.service_env(name, BASE_DIR, CONFIG_DIR, LOGS_DIR)
        except OSError:
            self.logger.exception("Could not prepare the start of the %s", self._LOCAL_SERVICES[name][0])
            return False
        return self._start_service_process(name, command, cwd, env, own_log=name != "web")

    def _spawn_local_engine(self) -> bool:
        if edition_root():
            return self._spawn_bundled_service("engine")
        api_script = os.path.join(BASE_DIR, "app", "backend", "srv", "headless_api_backend.py")
        if not os.path.exists(api_script):
            self.logger.error("Local engine script missing: %s", api_script)
            return False
        command = _resolve_local_python_command(V3_ROOT, BASE_DIR) + [api_script]
        return self._start_service_process("engine", command, BASE_DIR)

    def _spawn_local_head(self) -> bool:
        if edition_root():
            return self._spawn_bundled_service("head")
        command = _resolve_local_python_command(V3_ROOT, BASE_DIR) + [
            "-m", "uvicorn", "head.api.app:app", "--host", "127.0.0.1", "--port", "3069"]
        return self._start_service_process("head", command, V3_ROOT)

    def _spawn_local_web(self) -> bool:
        if edition_root():
            return self._spawn_bundled_service("web")
        if not os.path.isdir(WEB_ROOT):
            self.logger.error("Web Next.js project folder missing: %s", WEB_ROOT)
            return False
        if sys.platform == "win32":
            # no quoted path in here: Popen escapes the quotes in a way cmd.exe cannot read
            command = ["cmd.exe", "/c", "npm", "run", "dev", "--", "--hostname", "127.0.0.1", "--port", "3670"]
        else:
            npm_cmd = shutil.which("npm")
            if not npm_cmd:
                self.logger.error("npm is not available in PATH for local dashboard startup")
                return False
            command = [npm_cmd, "run", "dev", "--", "--hostname", "127.0.0.1", "--port", "3670"]
        return self._start_service_process("web", command, WEB_ROOT)

    def _ensure_local_web_server(self) -> bool:
        """Local engine (:3420). Reuses one that is already up (e.g. Docker); starts it otherwise."""
        if _http_ok(self._LOCAL_ENGINE_HEALTH):
            return True
        if not self._spawn_local_engine():
            return False
        return _wait_http_ready(self._LOCAL_ENGINE_HEALTH, timeout_sec=30.0)

    def _ensure_head_api_server(self) -> bool:
        if _http_ok(self._LOCAL_HEAD_HEALTH):
            return True
        if not self._spawn_local_head():
            return False
        return _wait_http_ready(self._LOCAL_HEAD_HEALTH, timeout_sec=30.0)

    def _ensure_local_dashboard_server(
        self,
        on_status: Optional[Callable[[str], None]] = None,
        timeout_sec: float = 120.0,
    ) -> bool:
        """Make sure engine, head API and local website are up.

        Anything already answering its health check (own process, Docker, another launcher) is left
        alone; only the missing pieces are started, all at once, then polled until ready. On failure the reason
        for the user is in _local_start_error.
        """
        def say(msg: str) -> None:
            self.logger.info(msg)
            if on_status:
                try:
                    on_status(msg)
                except Exception:
                    pass

        def fail(msg: str) -> bool:
            self.logger.error(msg)
            self._local_start_error = msg
            return False

        self._local_start_error = ""
        spawn = {"engine": self._spawn_local_engine, "head": self._spawn_local_head, "web": self._spawn_local_web}
        pending = [name for name, (_, _, url) in self._LOCAL_SERVICES.items() if not _http_ok(url)]
        for name in pending:
            label, attr, _ = self._LOCAL_SERVICES[name]
            port = local_stack.PORTS[name]
            if not _process_alive(getattr(self, attr)) and local_stack.port_in_use(port):
                return fail(f"Port {port} is already in use by another program, so the {label} cannot start.\n"
                            "Close that program, then press Local Dashboard again.")
        for name in pending:
            label = self._LOCAL_SERVICES[name][0]
            say(f"Starting {label}...")
            if not spawn[name]():
                return fail(f"The {label} could not be started. Details are in the log:\n"
                            f"{os.path.join(LOGS_DIR, 'flipper.log')}")

        deadline = time.time() + max(1.0, float(timeout_sec))
        while True:
            pending = [name for name in pending if not _http_ok(self._LOCAL_SERVICES[name][2])]
            if not pending:
                return True
            if self._closing:
                return False
            for name in pending:
                label, attr, _ = self._LOCAL_SERVICES[name]
                if not _process_alive(getattr(self, attr)):
                    return fail(f"The {label} stopped while it was starting. Details are in the log:\n"
                                f"{local_stack.service_log_path(LOGS_DIR, name)}")
            names = ", ".join(self._LOCAL_SERVICES[name][0] for name in pending)
            if time.time() >= deadline:
                say(f"Timed out waiting for: {names}")
                return fail(f"Not ready after {int(timeout_sec)} seconds: {names}.\n"
                            f"Details are in the logs in:\n{LOGS_DIR}")
            say(f"Waiting for {names}...")
            time.sleep(0.5)

    def start_local_companion_services(self) -> None:
        """At app start: only the head API, and only when this copy includes it."""
        if self._local_stack_autostart_started:
            return
        self._local_stack_autostart_started = True

        def _worker() -> None:
            frozen = getattr(sys, "frozen", False)
            if "head" not in local_stack.included_services(BASE_DIR, V3_ROOT, frozen):
                self.logger.info("Local services are not included in this version; nothing to start")
                return
            if _http_ok(self._LOCAL_HEAD_HEALTH):
                return
            if local_stack.port_in_use(local_stack.PORTS["head"]):
                self.logger.warning("Head API not started: port %s is in use", local_stack.PORTS["head"])
                return
            if not self._spawn_local_head():
                self.logger.warning("Head API failed to start")

        threading.Thread(target=_worker, daemon=True, name="LocalStackStarter").start()

    def _set_local_start_status(self, msg: str) -> None:
        """Show a short startup message in the GUI (safe from worker threads)."""
        try:
            btn = getattr(self, "_local_dash_btn", None)
            if btn is not None:
                self.root.after(0, lambda b=btn, m=msg: b.configure(text=m[:28]))
        except Exception:
            pass

    def _show_dashboard_error(self, message: str) -> None:
        self.root.after(0, lambda: messagebox.showerror("Local Dashboard", message))

    def _show_choice_dialog(
        self,
        title: str,
        message: str,
        choices: List[Tuple[str, str]],
        done: Callable[[Optional[str]], None],
    ) -> None:
        """Modal dialog with custom button labels (Tk thread). Closing the window reports None."""
        dlg = tk.Toplevel(self.root)
        dlg.title(title)
        dlg.configure(bg=self.colors["background"])
        dlg.resizable(False, False)
        dlg.transient(self.root)

        def _choose(value: Optional[str]) -> None:
            dlg.destroy()
            done(value)

        ttk.Label(dlg, text=message, wraplength=460, justify="left").pack(padx=16, pady=(16, 12))
        row = ttk.Frame(dlg)
        row.pack(padx=16, pady=(0, 16))
        for value, label in choices:
            ttk.Button(row, text=label, command=lambda v=value: _choose(v)).pack(side="left", padx=4)
        dlg.protocol("WM_DELETE_WINDOW", lambda: _choose(None))
        dlg.grab_set()

    def _ask_user(self, title: str, message: str, choices: List[Tuple[str, str]]) -> Optional[str]:
        """Ask from a worker thread; the dialog itself runs on the Tk thread."""
        answered = threading.Event()
        answer: List[Optional[str]] = [None]

        def _done(value: Optional[str]) -> None:
            answer[0] = value
            answered.set()

        def _show() -> None:
            try:
                self._show_choice_dialog(title, message, choices, _done)
            except Exception:
                self.logger.exception("Failed showing the %s dialog", title)
                answered.set()

        self.root.after(0, _show)
        answered.wait()
        return answer[0]

    def _stop_own_services(self) -> List[str]:
        """Stop the services this app started, so a container can use their ports. Returns the stopped ones."""
        stopped = []
        with self._proc_lock:
            for name, (label, attr, _) in self._LOCAL_SERVICES.items():
                proc = getattr(self, attr)
                if not _process_alive(proc):
                    continue
                try:
                    _stop_process_tree(proc)
                except Exception:
                    self.logger.exception("Failed stopping the %s before starting the container", label)
                    continue
                setattr(self, attr, None)
                stopped.append(name)
        return stopped

    def _open_container_dashboard(self, cli: str, container: local_stack.Container) -> None:
        stopped: List[str] = []
        opened = False
        try:
            port = container.web_port
            if not container.running:
                stopped = self._stop_own_services()
                self._set_local_start_status("Starting container...")
                started, err = local_stack.start_container(cli, container.container_id)
                if not started:
                    self.logger.error("docker start failed: %s", err)
                    self._show_dashboard_error(
                        "Docker could not start the Ryurexflipper container.\n"
                        "A port it needs (3420, 3069 or 3670) may be in use by another program. "
                        "Details are in the log."
                    )
                    return
                port = local_stack.container_web_port(cli, container.container_id)
            if not port:
                self.logger.error("No published website port for container %s", container.container_id)
                self._show_dashboard_error("Docker did not report a website port for the Ryurexflipper container.")
                return
            base = f"http://127.0.0.1:{port}"
            self._set_local_start_status("Waiting for website...")
            deadline = time.time() + 180.0
            while not _http_ok(f"{base}/health"):
                if self._closing:
                    return
                if time.time() >= deadline:
                    self.logger.error("Container website did not answer at %s/health", base)
                    self._show_dashboard_error(
                        "The Ryurexflipper container did not become ready in time.\n"
                        "Check its logs in Docker Desktop. A port it needs may also be in use."
                    )
                    return
                time.sleep(1.0)
            webbrowser.open(f"{base}/dashboard")
            opened = True
        finally:
            if not opened:
                spawn = {"engine": self._spawn_local_engine, "head": self._spawn_local_head,
                         "web": self._spawn_local_web}
                for name in stopped:
                    spawn[name]()

    def _start_docker_desktop(self, cli: str) -> bool:
        exe = local_stack.find_docker_desktop(cli)
        if not exe:
            self._show_dashboard_error("Docker Desktop was not found. Start Docker yourself, then try again.")
            return False
        try:
            subprocess.Popen([exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            self.logger.exception("Failed starting Docker Desktop")
            self._show_dashboard_error("Docker Desktop could not be started. Start it yourself, then try again.")
            return False
        self._set_local_start_status("Waiting for Docker...")
        deadline = time.time() + 120.0
        while not local_stack.daemon_running(cli):
            if self._closing:
                return False
            if time.time() >= deadline:
                self._show_dashboard_error("Docker did not start in time. Wait until it is running, then try again.")
                return False
            time.sleep(2.0)
        return True

    def _run_local_dashboard(self) -> None:
        edition = docker_edition()
        if edition:  # a complete edition: on this PC itself or in its own container (flipper_container.py)
            self._run_edition_dashboard(edition)
            return
        url = "http://127.0.0.1:3670/dashboard"
        frozen = getattr(sys, "frozen", False)
        included = local_stack.included_services(BASE_DIR, V3_ROOT, frozen) >= local_stack.ALL_SERVICES
        web_up = _http_ok(self._LOCAL_WEB_HEALTH)
        cli = None if web_up else local_stack.find_docker_cli()
        daemon_up = bool(cli) and local_stack.daemon_running(cli)
        container = local_stack.find_container(cli) if daemon_up else None
        step = local_stack.decide_step(web_up, bool(cli), daemon_up, container is not None, included,
                                       container is not None and container.running)

        local_choice = [("source", "Start locally")] if included else []

        if step in ("ask_start_docker", "ask_start_container"):
            if step == "ask_start_container":
                text = "Docker is running, but the Ryurexflipper container is stopped. "
            else:
                text = "Docker is installed but not running. "
            text += ("How do you want to open Ryurexflipper on this PC?" if included
                     else "Start Docker to open Ryurexflipper on this PC?")
            choice = self._ask_user(
                "Local Dashboard",
                text,
                local_choice + [("start", "Start with Docker"), ("site", "Open ryurexflipper.bond"),
                                ("cancel", "Cancel")],
            )
            if choice == "site":
                webbrowser.open(local_stack.SITE_URL)
                return
            if choice == "start" and step == "ask_start_docker":
                if not self._start_docker_desktop(cli):
                    return
                container = local_stack.find_container(cli)
                if container is None:
                    choice = self._ask_user(
                        "Local Dashboard",
                        "Docker is running, but there is no Ryurexflipper container on this PC yet.",
                        local_choice + [("self", "Run it yourself"), ("cancel", "Cancel")],
                    )
                    if choice == "self":
                        webbrowser.open(local_stack.RUN_IT_YOURSELF_URL)
            if choice not in ("start", "source"):
                return
            step = "source" if choice == "source" else "container"

        if step == "container":
            self._open_container_dashboard(cli, container)
        elif step == "not_included":
            choice = self._ask_user(
                "Local Dashboard",
                "The local services are not included in this version of Ryurexflipper.",
                [("site", "Open ryurexflipper.bond"), ("self", "Run it yourself"), ("close", "Close")],
            )
            if choice == "site":
                webbrowser.open(local_stack.SITE_URL)
            elif choice == "self":
                webbrowser.open(local_stack.RUN_IT_YOURSELF_URL)
        else:  # "source", or "open": also starts a missing engine or head when they are included
            if included and not self._ensure_local_dashboard_server(on_status=self._set_local_start_status):
                if not self._closing:
                    self._show_dashboard_error(self._local_start_error)
                return
            webbrowser.open(url)

    def _local_dashboard_worker(self) -> None:
        try:
            self._run_local_dashboard()
        except Exception as exc:
            self.logger.exception("Failed opening Local Dashboard: %s", exc)
            self._show_dashboard_error(f"Failed opening Local Dashboard:\n{exc}")
        finally:
            self._local_dash_busy = False
            self._set_local_start_status("Local Dashboard")

    def open_dashboard_site(self) -> None:
        try:
            webbrowser.open("https://ryurexflipper.bond/")
        except Exception as exc:
            self.logger.exception("Failed opening website URL: %s", exc)
            self.root.after(
                0,
                lambda e=exc: messagebox.showerror("Website", f"Failed opening URL:\n{e}"),
            )

    def open_local_dashboard_site(self) -> None:
        if self._local_dash_busy:
            return
        self._local_dash_busy = True
        threading.Thread(target=self._local_dashboard_worker, daemon=True).start()

    def _maximize_root_window(self) -> None:
        try:
            if sys.platform == "win32":
                self.root.state("zoomed")
                return
        except Exception:
            self.logger.debug("Windows zoomed state failed; trying fallback maximize logic", exc_info=True)

        for maximize_attempt in (
            lambda: self.root.wm_attributes("-zoomed", True),
            lambda: self.root.attributes("-zoomed", True),
        ):
            try:
                maximize_attempt()
                return
            except Exception:
                continue

        try:
            self.root.state("normal")
            self.root.update_idletasks()
            width = max(self.root.winfo_screenwidth() - 40, 1200)
            height = max(self.root.winfo_screenheight() - 80, 800)
            self.root.geometry(f"{width}x{height}+0+0")
        except Exception:
            self.logger.debug("Fallback maximize logic failed; continuing with default window size", exc_info=True)

    def play_notification(self):
        if self.notification_sound and os.path.exists(self.notification_sound) and self.notification_sound.lower().endswith(".wav"):
            if HAS_WINSOUND:
                try:
                    # winsound is a C call — safe from any thread
                    winsound.PlaySound(self.notification_sound, winsound.SND_ASYNC)
                    return
                except Exception as e:
                    self.logger.warning("Failed to play notification sound '%s': %s", self.notification_sound, e)
        # root.bell() MUST run on the main thread — use after(0, ...) as a safe dispatch
        self.root.after(0, self.root.bell)

    def setup_flipping_tab(self):
        main = ttk.Frame(self.flipping_frame)
        main.pack(fill="both", expand=True, padx=10, pady=10)

        self.flipping_paned = ttk.Panedwindow(main, orient="horizontal")
        self.flipping_paned.pack(fill="both", expand=True)

        left = ttk.LabelFrame(self.flipping_paned, text="Filters", padding=(10, 8, 10, 8))
        right = ttk.LabelFrame(self.flipping_paned, text="Results")
        self.flipping_filters_frame = left
        self.flipping_results_frame = right
        self.flipping_paned.add(left, weight=1)
        self.flipping_paned.add(right, weight=4)

        def _init_flipping_sash() -> None:
            try:
                requested = safe_int(self.config.get("flipping_filters_width", FLIPPING_PANEL_DEFAULT_WIDTH), FLIPPING_PANEL_DEFAULT_WIDTH)
                requested = self._clamp_flipping_panel_width(requested)
                self.flipping_paned.sashpos(0, requested)
            except Exception:
                self.logger.debug("Failed to initialize flipping pane sash", exc_info=True)

        self.root.after(0, _init_flipping_sash)

        search_frame = ttk.Frame(right)
        search_frame.pack(fill="x", padx=8, pady=5)
        ttk.Label(search_frame, text="Search:").pack(side="left", padx=(0,5))
        self.search_entry = ttk.Entry(search_frame, textvariable=self.search_var, width=50)
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(0,8))
        self.search_var.trace_add("write", lambda *_: self.apply_all_filters())

        self.filter_label = ttk.Label(right, text="", foreground="#2ecc71")
        self.filter_label.pack(pady=2)

        lifecycle_frame = ttk.Frame(right)
        lifecycle_frame.pack(fill="x", padx=8, pady=(0, 4))
        self.offer_lifecycle_var = tk.StringVar(value="Lifecycle: loading…")
        self.offer_lifecycle_lbl = ttk.Label(lifecycle_frame, textvariable=self.offer_lifecycle_var, anchor="w")
        self.offer_lifecycle_lbl.pack(side="left", fill="x", expand=True)
        ttk.Button(
            lifecycle_frame,
            text="Refresh Lifecycle",
            width=13,
            command=self._refresh_offer_lifecycle_strip,
        ).pack(side="right", padx=(8, 0))

        tree_cont = ttk.Frame(right)
        tree_cont.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tree_cont, show="headings")
        self.tree.pack(side="left", fill="both", expand=True)
        v = ttk.Scrollbar(tree_cont, orient="vertical", command=self.tree.yview)
        v.pack(side="right", fill="y")
        h = ttk.Scrollbar(right, orient="horizontal", command=self.tree.xview)
        h.pack(side="bottom", fill="x")
        self.tree.configure(yscrollcommand=v.set, xscrollcommand=h.set)

        self.tree.bind("<Button-1>", self.on_tree_click)
        self.tree.bind("<ButtonRelease-1>", self.handle_sort_click)
        self.tree.bind("<Button-3>", self.show_flipping_menu)

        row = 0
        side_pad = 16

        preset_row = ttk.Frame(left)
        preset_row.grid(row=row, column=0, columnspan=3, pady=(8, 10), sticky="")

        preset_inner = ttk.Frame(preset_row)
        preset_inner.pack(anchor="center")

        ttk.Label(preset_inner, text="Preset:").pack(side="left", padx=(0, 6))
        self.preset_combo = ttk.Combobox(preset_inner, textvariable=self.preset_var,
                         values=self._preset_choices(),
                         state="readonly", width=17)
        self.preset_combo.pack(side="left")
        row += 1

        ttk.Button(left, text="Load Preset", command=self.load_preset).grid(row=row, column=0, columnspan=3, padx=side_pad, pady=(24,8), sticky="ew")
        row += 1
        ttk.Button(left, text="Save Preset", command=self.save_preset).grid(row=row, column=0, columnspan=3, padx=side_pad, pady=(0,8), sticky="ew")
        row += 1
        ttk.Button(left, text="Delete Preset", command=self.delete_preset).grid(row=row, column=0, columnspan=3, padx=side_pad, pady=(0,8), sticky="ew")
        row += 1
        ttk.Button(left, text="Edit Preset Filters", command=self.open_preset_filter_window).grid(row=row, column=0, columnspan=3, padx=side_pad, pady=(0,8), sticky="ew")
        row += 1

        age_block = ttk.Frame(left)
        age_block.grid(row=row, column=0, columnspan=3, padx=side_pad, pady=(4, 10), sticky="ew")

        ttk.Label(age_block, text="Data Age", anchor="center", justify="center").pack(anchor="center", pady=(0, 2))
        ttk.Label(age_block, text="Pick a time window", anchor="center", justify="center").pack(anchor="center", pady=(0, 4))

        age_center = ttk.Frame(age_block)
        age_center.pack(anchor="center")

        self._data_age_buttons: Dict[str, ttk.Button] = {}
        age_layout: List[str] = [
            "1min", "5min", "1h",
            "6h", "24h", "1wk",
            "1mo", "3mo", "1y",
        ]
        for idx, label in enumerate(age_layout):
            btn = ttk.Button(
                age_center,
                text=label,
                width=5,
                padding=(2, 1),
                command=lambda l=label: self._set_data_age_preset(l),
            )
            btn.grid(row=idx // 3, column=idx % 3, padx=2, pady=2, sticky="ew")
            self._data_age_buttons[label] = btn

        for col in range(3):
            age_center.grid_columnconfigure(col, weight=1, uniform="agebtn")

        self.data_age_selected_lbl = ttk.Label(age_block, text="")
        self.data_age_selected_lbl.pack(anchor="center", pady=(4, 0))
        self._refresh_data_age_button_states()

        profit_block = ttk.Frame(left)
        profit_block.grid(row=row + 1, column=0, columnspan=3, padx=side_pad, pady=(2, 8), sticky="ew")
        ttk.Label(profit_block, text="Min Profit (After Tax, K)").pack(anchor="center")
        profit_inner = ttk.Frame(profit_block)
        profit_inner.pack(anchor="center", pady=(2, 0))
        self.min_est_profit_var = tk.StringVar(value="")
        self.min_est_profit_entry = ttk.Entry(profit_inner, textvariable=self.min_est_profit_var, width=10)
        self.min_est_profit_entry.pack(side="left", padx=(0, 4))
        ttk.Button(profit_inner, text="Apply", width=6, command=self._apply_min_est_profit_from_panel).pack(side="left")
        self.min_est_profit_entry.bind("<Return>", lambda _e: self._apply_min_est_profit_from_panel())
        self.min_est_profit_entry.bind("<FocusOut>", lambda _e: self._sync_min_est_profit_panel_from_preset())
        self._sync_min_est_profit_panel_from_preset()

        left.grid_rowconfigure(2000, weight=1)
        bottom_actions = ttk.Frame(left)
        bottom_actions.grid(row=3000, column=0, columnspan=3, sticky="sew", padx=side_pad, pady=(10, 6))
        ttk.Button(bottom_actions, text="Run Flip Finder", command=self.run_finder).pack(fill="x", pady=(0, 6))
        ttk.Button(bottom_actions, text="Clear All Filters", command=self.clear_all_filters).pack(fill="x", pady=(0, 6))
        ttk.Button(bottom_actions, text="Export to CSV", command=self.export_csv).pack(fill="x", pady=(0, 8))

        auto_outer = ttk.Frame(bottom_actions)
        auto_outer.pack(fill="x", pady=(0, 8))
        auto_inner = ttk.Frame(auto_outer)
        auto_inner.pack(anchor="center")
        self.flipping_filters_auto_frame = auto_inner
        self.auto_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(auto_inner, text="Auto-refresh every", variable=self.auto_var, command=self.toggle_auto).pack(side="left")
        self.interval_entry = ttk.Entry(auto_inner, width=6)
        self.interval_entry.pack(side="left", padx=(5, 0))
        self.interval_entry.insert(0, "60")
        ttk.Label(auto_inner, text="seconds").pack(side="left", padx=(5, 0))

        left.grid_columnconfigure(0, weight=1)
        left.grid_columnconfigure(1, weight=0)
        left.grid_columnconfigure(2, weight=0)
        self._update_preset_state_label()

        def _configure_width_cap() -> None:
            try:
                required_width = 0
                if hasattr(self, "flipping_filters_frame"):
                    self.flipping_filters_frame.update_idletasks()
                    required_width = safe_int(self.flipping_filters_frame.winfo_reqwidth(), 0)
                if required_width <= 0 and hasattr(self, "flipping_filters_auto_frame"):
                    self.flipping_filters_auto_frame.update_idletasks()
                    required_width = safe_int(self.flipping_filters_auto_frame.winfo_reqwidth(), 0)
                self.flipping_filters_max_width = max(220, required_width + 10)
                self._enforce_flipping_panel_width()
            except Exception:
                self.logger.debug("Failed to configure flipping panel width cap", exc_info=True)

        self.flipping_paned.bind("<Configure>", self._enforce_flipping_panel_width, add="+")
        self.flipping_paned.bind("<ButtonPress-1>", self._on_flipping_paned_press, add="+")
        self.flipping_paned.bind("<B1-Motion>", self._on_flipping_paned_drag, add="+")
        self.flipping_paned.bind("<ButtonRelease-1>", self._on_flipping_paned_release, add="+")
        self.root.after(0, _configure_width_cap)
        self.root.after(0, self._refresh_offer_lifecycle_strip)

    def _flipping_panel_width_limits(self) -> Tuple[int, int]:
        min_width = 220
        max_width = safe_int(getattr(self, "flipping_filters_max_width", 0), 0)
        if max_width <= 0 and hasattr(self, "flipping_filters_frame"):
            try:
                self.flipping_filters_frame.update_idletasks()
                max_width = safe_int(self.flipping_filters_frame.winfo_reqwidth(), 0) + 10
            except Exception:
                max_width = 0
        if max_width <= 0 and hasattr(self, "flipping_filters_auto_frame"):
            try:
                self.flipping_filters_auto_frame.update_idletasks()
                auto_width = safe_int(self.flipping_filters_auto_frame.winfo_reqwidth(), 0)
                max_width = auto_width + 24
            except Exception:
                max_width = FLIPPING_PANEL_DEFAULT_WIDTH
        max_width = max(min_width, max_width)
        return min_width, max_width

    def _clamp_flipping_panel_width(self, requested: int) -> int:
        min_width, max_width = self._flipping_panel_width_limits()
        return max(min_width, min(safe_int(requested, min_width), max_width))

    def _is_flipping_sash_hit(self, x: int) -> bool:
        if not hasattr(self, "flipping_paned"):
            return False
        try:
            sash_x = safe_int(self.flipping_paned.sashpos(0), 0)
            return abs(safe_int(x, 0) - sash_x) <= 12
        except Exception:
            return False

    def _on_flipping_paned_press(self, event):
        try:
            self._flipping_sash_drag_locked = self._is_flipping_sash_hit(event.x)
            if self._flipping_sash_drag_locked:
                self._enforce_flipping_panel_width()
                return "break"
        except Exception:
            self.logger.debug("Failed flipping pane press handler", exc_info=True)
        return None

    def _on_flipping_paned_drag(self, _event):
        if getattr(self, "_flipping_sash_drag_locked", False):
            self._enforce_flipping_panel_width()
            return "break"
        return None

    def _on_flipping_paned_release(self, _event):
        if getattr(self, "_flipping_sash_drag_locked", False):
            self._flipping_sash_drag_locked = False
            self._enforce_flipping_panel_width()
            return "break"
        return None

    def _enforce_flipping_panel_width(self, *_args) -> None:
        if not hasattr(self, "flipping_paned"):
            return
        try:
            target = self._clamp_flipping_panel_width(
                safe_int(self.config.get("flipping_filters_width", FLIPPING_PANEL_DEFAULT_WIDTH), FLIPPING_PANEL_DEFAULT_WIDTH)
            )
            current = safe_int(self.flipping_paned.sashpos(0), target)
            if current != target:
                self.flipping_paned.sashpos(0, target)
        except Exception:
            self.logger.debug("Failed to enforce flipping panel width", exc_info=True)

    def _reset_flipping_panel_width(self) -> None:
        if not hasattr(self, "flipping_paned"):
            return
        try:
            default_width = self._clamp_flipping_panel_width(FLIPPING_PANEL_DEFAULT_WIDTH)
            self.flipping_paned.sashpos(0, default_width)
            if hasattr(self, "config") and isinstance(self.config, dict):
                self.config["flipping_filters_width"] = default_width
            if hasattr(self, "flipping_panel_width_entry"):
                self.flipping_panel_width_entry.delete(0, tk.END)
                self.flipping_panel_width_entry.insert(0, str(default_width))
            self.save_config()
        except Exception:
            self.logger.exception("Failed to reset flipping panel width")

    def _update_preset_state_label(self) -> None:
        if not hasattr(self, "flipping_results_frame"):
            return
        preset_name = self.preset_var.get() if hasattr(self, "preset_var") else "Custom"
        active_filters = getattr(self, "preset_filters", {}) or {}
        has_active = any(v is not None and str(v) != "" for v in active_filters.values()) if isinstance(active_filters, dict) else False
        if not has_active:
            self.flipping_results_frame.config(text="Results")
            return
        pretty = {
            "min_buy_price": "Min Buy",
            "max_buy_price": "Max Buy",
            "min_sell_price": "Min Sell",
            "max_sell_price": "Max Sell",
            "min_profit_unit": "Min PPU (K)",
            "max_profit_unit": "Max PPU (K)",
            "min_est_profit": "Min Profit (After Tax, K)",
            "max_est_profit": "Max Profit (After Tax, K)",
            "min_roi": "Min ROI",
            "max_roi": "Max ROI",
            "min_daily_vol": "Min Daily Vol",
            "max_daily_vol": "Max Daily Vol",
            "min_qty": "Min Qty",
            "max_qty": "Max Qty",
        }
        def _fmt_summary_value(key: str, value: Any) -> str:
            if key in {"min_profit_unit", "max_profit_unit", "min_est_profit", "max_est_profit"}:
                return str(max(0, safe_int(value, 0) // 1000))
            return str(value)

        summary_bits = [
            f"{pretty.get(k, k)}={_fmt_summary_value(k, v)}"
            for k, v in active_filters.items()
            if v is not None
        ]
        summary = ", ".join(summary_bits[:3])
        if len(summary_bits) > 3:
            summary += ", ..."
        suffix = f"Preset: {preset_name} (auto-filtering)"
        if summary:
            suffix += f" [{summary}]"
        self.flipping_results_frame.config(text=f"Results — {suffix}")

    def get_col_name(self, col):
        col_map = {
            "#1": "item", "#2": "buy", "#3": "inv_adj", "#4": "sell", "#5": "net_sell", "#6": "ppu",
            "#7": "limit", "#8": "gp", "#9": "profit_after_tax", "#10": "roi", "#11": "bvol", "#12": "svol",
            "#13": "quality", "#14": "time_sell", "#15": "trend", "#16": "block",
        }
        return col_map.get(col, None)

    def show_flipping_menu(self, event):
        item = self.tree.identify_row(event.y)
        if not item: return
        values = self.tree.item(item, "values")
        name = values[0].split(" (ID ")[0]
        item_id = int(values[0].split(" (ID ")[1][:-1])
        col = self.tree.identify_column(event.x)
        col_name = self.get_col_name(col)
        menu = tk.Menu(self.root, tearoff=0)
        self._style_menu(menu)
        if col_name and col_name != "block":
            menu.add_command(label=f"Filter {col_name.capitalize()}", command=lambda c=col_name: self.open_filter_dialog(c))
        menu.add_separator()
        if item_id not in self.favorites:
            menu.add_command(label="Add to Favorites", command=lambda: self.add_to_favorites(item_id, name))
        if item_id not in [b["id"] for b in self.blocklist]:
            menu.add_command(label="Block Item", command=lambda: self.block_item(item_id, name))
        menu.add_command(label="Clear All Filters", command=self.clear_all_filters)
        menu.add_separator()
        menu.add_command(label="Open on ryurexflipper.bond",
            command=lambda: webbrowser.open(self._item_page_url(item_name=name, item_id=item_id, target="live-web")))
        menu.add_command(label="Open in Local Dashboard",
            command=lambda: webbrowser.open(self._item_page_url(item_name=name, item_id=item_id, target="local-web")))
        menu.add_command(label="Open in RuneLite plugin (faster with GE open)",
            command=lambda: self.send_item_to_plugin(item_id, name))
        menu.add_command(label="View Price Forecast",
            command=lambda: self.show_price_forecast(item_id, name))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _show_trend_details(self, item_id: int, name: str) -> None:
        """Trend details for one item: the same window as the price forecast."""
        self._open_price_insight_window(item_id, name)

    def _insight_price_chart(self, parent, item_id: int, name: str, *, bg: str, fg: str, muted: str,
                             card_bg: str, accent: str) -> None:
        """Price history inside the item window: high/low lines and volume bars, 5m / 1h / 24h, hover for values.

        Data comes from the local engine's /api/v1/local/charts, the same feed the website chart uses.
        """
        frame = tk.Frame(parent, bg=bg, padx=18)
        frame.pack(fill="x", pady=(0, 6))
        bar = tk.Frame(frame, bg=bg)
        bar.pack(fill="x", pady=(0, 4))
        tk.Label(bar, text="Price history", bg=bg, fg=fg, font=("Segoe UI", 10, "bold")).pack(side="left")
        _chart_colours.refresh_for(self)
        high_label = tk.Label(bar, text="High", bg=bg, fg=_chart_colours.colour("sell"), font=("Segoe UI", 9, "bold"))
        high_label.pack(side="left", padx=(14, 3))
        low_label = tk.Label(bar, text="Low", bg=bg, fg=_chart_colours.colour("buy"), font=("Segoe UI", 9, "bold"))
        low_label.pack(side="left", padx=(0, 3))

        canvas = tk.Canvas(frame, width=680, height=290, bg="#111827", highlightthickness=0)
        canvas.pack(fill="x")
        status = tk.Label(frame, text="Loading chart...", bg=bg, fg=muted, font=("Segoe UI", 9), anchor="w")
        status.pack(fill="x", pady=(4, 0))

        state: Dict[str, Any] = {"tf": "1h", "result": None, "seq": 0}
        buttons: Dict[str, tk.Button] = {}

        def _style_buttons() -> None:
            for key, btn in buttons.items():
                btn.config(bg=accent if key == state["tf"] else card_bg,
                           fg=fg if key == state["tf"] else muted)

        def _fetch(seq: int, tf: str) -> None:
            try:
                resp = requests.get(
                    "http://127.0.0.1:3420/api/v1/local/charts",
                    params={"item_id": item_id, "item_name": name, "timestep": tf,
                            "world": getattr(self, "world", "main")},
                    timeout=20,
                )
                resp.raise_for_status()
                series = (resp.json() or {}).get("item_series") or []
                state["result"] = (seq, series, None)
            except Exception as exc:  # noqa: BLE001 - shown to the user as text
                state["result"] = (seq, [], str(exc))

        def _poll(seq: int) -> None:
            try:
                if not canvas.winfo_exists():
                    return
            except tk.TclError:
                return
            result = state.get("result")
            if result and result[0] == seq:
                state["result"] = None
                high_label.config(fg=_chart_colours.colour("sell"))  # the account's colours may have arrived
                low_label.config(fg=_chart_colours.colour("buy"))
                self._draw_insight_series(canvas, status, result[1], result[2], muted=muted)
                return
            if result and result[0] != seq:
                state["result"] = None
            canvas.after(120, lambda: _poll(seq))

        def _load() -> None:
            state["seq"] += 1
            seq = state["seq"]
            status.config(text="Loading chart...")
            threading.Thread(target=_fetch, args=(seq, state["tf"]), daemon=True).start()
            _poll(seq)

        def _select(tf: str) -> None:
            state["tf"] = tf
            _style_buttons()
            _load()

        for tf in ("5m", "1h", "24h"):
            btn = tk.Button(bar, text=tf, relief="flat", padx=10, pady=2, font=("Segoe UI", 9, "bold"),
                            command=lambda t=tf: _select(t))
            btn.pack(side="right", padx=(4, 0))
            buttons[tf] = btn
        _style_buttons()
        _load()

    def _draw_insight_series(self, canvas: tk.Canvas, status: tk.Label, series: list, err: Optional[str],
                             *, muted: str) -> None:
        canvas.delete("all")
        if err:
            status.config(text=f"Chart unavailable: {err}")
            return
        pts = [p for p in series if isinstance(p, dict) and (p.get("avg_high") or p.get("avg_low"))]
        pts.sort(key=lambda p: safe_int(p.get("timestamp", 0), 0))
        if not pts:
            status.config(text="No price history for this item in this timeframe yet.")
            return

        w = int(canvas.cget("width"))
        h = int(canvas.cget("height"))
        pad_l, pad_r, pad_t, pad_b, vol_h = 64, 12, 12, 24, 54
        plot_h = h - pad_t - pad_b - vol_h
        x0 = safe_int(pts[0]["timestamp"], 0)
        x1 = safe_int(pts[-1]["timestamp"], 0)
        span = float(max(1, x1 - x0))
        prices = [safe_float(p.get("avg_high"), 0) for p in pts if p.get("avg_high")]
        prices += [safe_float(p.get("avg_low"), 0) for p in pts if p.get("avg_low")]
        ymin, ymax = min(prices), max(prices)
        if ymax <= ymin:
            ymax = ymin + 1.0
        vols = [safe_float(p.get("high_vol"), 0) + safe_float(p.get("low_vol"), 0) for p in pts]
        vmax = max(vols) or 1.0
        plot_w = w - pad_l - pad_r

        def X(t: float) -> float:
            return pad_l + (t - x0) / span * plot_w

        def Y(v: float) -> float:
            return pad_t + (1 - (v - ymin) / (ymax - ymin)) * plot_h

        base = h - pad_b
        for i in range(5):
            v = ymin + (ymax - ymin) * i / 4
            y = Y(v)
            canvas.create_line(pad_l, y, w - pad_r, y, fill="#1f2937")
            canvas.create_text(pad_l - 6, y, text=f"{int(v):,}", anchor="e", fill=muted, font=("Segoe UI", 8))

        bar_w = max(1.0, plot_w / max(1, len(pts)) * 0.7)
        for p, vol in zip(pts, vols):
            x = X(safe_int(p["timestamp"], 0))
            top = base - (vol / vmax) * (vol_h - 4)
            canvas.create_rectangle(x - bar_w / 2, top, x + bar_w / 2, base, fill="#334155", outline="")

        def _line(key: str, color: str) -> List[Tuple[float, float]]:
            pts_xy = [(X(safe_int(p["timestamp"], 0)), Y(safe_float(p.get(key), 0)))
                      for p in pts if p.get(key)]
            if len(pts_xy) > 1:
                flat = [c for xy in pts_xy for c in xy]
                canvas.create_line(*flat, fill=color, width=2, smooth=True)
            return pts_xy

        _line("avg_high", _chart_colours.colour("sell"))
        _line("avg_low", _chart_colours.colour("buy"))

        fmt = "%d %b %H:%M"
        canvas.create_text(pad_l, h - 6, text=time.strftime(fmt, time.localtime(x0)), anchor="w",
                           fill=muted, font=("Segoe UI", 8))
        canvas.create_text(w - pad_r, h - 6, text=time.strftime(fmt, time.localtime(x1)), anchor="e",
                           fill=muted, font=("Segoe UI", 8))

        cross = canvas.create_line(0, pad_t, 0, base, fill="#64748b", dash=(3, 3), state="hidden")
        tip = canvas.create_text(pad_l + 6, pad_t + 4, text="", anchor="nw", fill="#e6ecff",
                                 font=("Segoe UI", 9, "bold"), state="hidden")

        def _on_move(event: tk.Event) -> None:
            if event.x < pad_l or event.x > w - pad_r:
                canvas.itemconfigure(cross, state="hidden")
                canvas.itemconfigure(tip, state="hidden")
                return
            p = min(pts, key=lambda q: abs(X(safe_int(q["timestamp"], 0)) - event.x))
            x = X(safe_int(p["timestamp"], 0))
            canvas.coords(cross, x, pad_t, x, base)
            canvas.itemconfigure(cross, state="normal")
            text = (f"{time.strftime('%d %b %H:%M', time.localtime(safe_int(p['timestamp'], 0)))}   "
                    f"High {safe_int(p.get('avg_high'), 0):,}   Low {safe_int(p.get('avg_low'), 0):,}   "
                    f"Vol {safe_int(p.get('high_vol'), 0) + safe_int(p.get('low_vol'), 0):,}")
            canvas.itemconfigure(tip, text=text, state="normal")

        canvas.bind("<Motion>", _on_move)
        canvas.bind("<Leave>", lambda _e: (canvas.itemconfigure(cross, state="hidden"),
                                           canvas.itemconfigure(tip, state="hidden")))
        status.config(text=f"{len(pts)} points  ·  hover the chart for values")

    def _open_price_insight_window(self, item_id: int, name: str) -> None:
        """Native item window: trend, prices, volume and signals, with open-on-site and local-dashboard buttons."""
        row = next((r for r in (getattr(self, "all_results", []) or []) if r.get("id") == item_id), None)
        c = self.colors
        bg = c.get("background", "#0f1115")
        card_bg = c.get("button_bg", "#171a21")
        fg = c.get("foreground", "#e6ecff")
        muted = "#9aa5ce"
        accent = c.get("selected", "#1a3a5c")
        good, bad, flat = "#22c55e", "#ff5c7a", "#e6ecff"
        world_label = "Hardcore Worlds" if getattr(self, "world", "main") == "hc" else "OSRS main"

        win = tk.Toplevel(self.root)
        win.title(f"Item insight - {name}")
        win.configure(bg=bg)
        win.transient(self.root)
        win.resizable(False, False)

        def card(parent, label, value, color=fg):
            box = tk.Frame(parent, bg=card_bg, padx=12, pady=8)
            tk.Label(box, text=label.upper(), bg=card_bg, fg=muted, font=("Segoe UI", 8, "bold")).pack(anchor="w")
            tk.Label(box, text=value, bg=card_bg, fg=color, font=("Segoe UI", 12, "bold")).pack(anchor="w")
            return box

        head = tk.Frame(win, bg=bg, padx=18, pady=14)
        head.pack(fill="x")
        tk.Label(head, text=name, bg=bg, fg=fg, font=("Segoe UI", 16, "bold")).pack(anchor="w")
        tk.Label(head, text=f"ID {item_id}  ·  {world_label}", bg=bg, fg=muted, font=("Segoe UI", 9)).pack(anchor="w")

        self._insight_price_chart(win, item_id, name, bg=bg, fg=fg, muted=muted, card_bg=card_bg, accent=accent)

        if not row:
            tk.Label(
                win, bg=bg, fg=muted, padx=18, pady=10, justify="left", wraplength=460,
                text="No trend data for this item in the current results.",
            ).pack(fill="x")
        else:
            trend = str(row.get("trend", "") or "-")
            trend_color = good if trend == "bullish" else bad if trend == "bearish" else flat
            rsi = safe_float(row.get("rsi", 0), 0)
            quality = f"{row.get('quality', '-')} ({safe_int(row.get('quality_score', 0), 0)}/100)"

            grid1 = tk.Frame(win, bg=bg, padx=18)
            grid1.pack(fill="x", pady=(0, 6))
            card(grid1, "Trend", trend, trend_color).pack(side="left", padx=(0, 6), fill="x", expand=True)
            card(grid1, "RSI-14", f"{rsi:.0f}").pack(side="left", padx=6, fill="x", expand=True)
            card(grid1, "Quality", quality).pack(side="left", padx=(6, 0), fill="x", expand=True)

            grid2 = tk.Frame(win, bg=bg, padx=18)
            grid2.pack(fill="x", pady=(0, 6))
            roi = safe_float(row.get("roi_pct", 0), 0)
            card(grid2, "Buy", f"{safe_int(row.get('buy', 0), 0):,}").pack(side="left", padx=(0, 6), fill="x", expand=True)
            card(grid2, "Sell", f"{safe_int(row.get('sell', 0), 0):,}").pack(side="left", padx=6, fill="x", expand=True)
            card(grid2, "After tax", f"{safe_int(row.get('net_sell', 0), 0):,}").pack(side="left", padx=6, fill="x", expand=True)
            card(grid2, "ROI", f"{roi:.2f}%", good if roi > 0 else bad).pack(side="left", padx=(6, 0), fill="x", expand=True)

            grid3 = tk.Frame(win, bg=bg, padx=18)
            grid3.pack(fill="x", pady=(0, 6))
            card(grid3, "Profit / unit", f"{safe_int(row.get('profit_unit', 0), 0):,}").pack(side="left", padx=(0, 6), fill="x", expand=True)
            card(grid3, "Bought / day", f"{safe_int(row.get('vol_buy', 0), 0):,}").pack(side="left", padx=6, fill="x", expand=True)
            card(grid3, "Sold / day", f"{safe_int(row.get('vol_sell', 0), 0):,}").pack(side="left", padx=6, fill="x", expand=True)
            card(grid3, "Buy limit", f"{safe_int(row.get('limit', 0), 0):,}").pack(side="left", padx=(6, 0), fill="x", expand=True)

            signals = self._build_explainability_chips(row) or "-"
            tk.Label(
                win, bg=bg, fg=muted, padx=18, pady=6, justify="left", wraplength=460, anchor="w",
                text=f"Signals: {signals}   ·   Time to sell: {row.get('sell_time', '?')}",
            ).pack(fill="x")

        buttons = tk.Frame(win, bg=bg, padx=18, pady=14)
        buttons.pack(fill="x")

        def _open(target: str) -> None:
            try:
                webbrowser.open(self._item_page_url(item_name=name, item_id=item_id, target=target))
            except Exception:
                self.logger.exception("Failed to open item page (%s)", target)

        tk.Button(buttons, text="Open on ryurexflipper.bond", bg=accent, fg=fg, activebackground=accent,
                  activeforeground=fg, relief="flat", padx=12, pady=6,
                  command=lambda: _open("live-web")).pack(side="left")
        tk.Button(buttons, text="Open in Local Dashboard", bg=card_bg, fg=fg, activebackground=card_bg,
                  activeforeground=fg, relief="flat", padx=12, pady=6,
                  command=lambda: _open("local-web")).pack(side="left", padx=(8, 0))
        tk.Button(buttons, text="Close", bg=card_bg, fg=muted, activebackground=card_bg,
                  activeforeground=fg, relief="flat", padx=12, pady=6,
                  command=win.destroy).pack(side="right")

    def on_tree_click(self, event):
        try:
            col = self.tree.identify_column(event.x)
            item = self.tree.identify_row(event.y)
            if not item: return
            if col == "#1" and item in self.url_map:
                webbrowser.open(self.url_map[item])
            elif col == "#16":  # Block column
                values = self.tree.item(item, "values")
                name = values[0].split(" (ID ")[0]
                item_id = int(values[0].split(" (ID ")[1][:-1])
                self.block_item(item_id, name)
        except Exception as e:
            self.logger.exception("Error in on_tree_click: %s", e)

    def _preset_calibration_stats(self) -> Dict[str, Any]:
        defaults: Dict[str, Any] = {
            "vol_q10": 1_000,
            "vol_q25": 6_000,
            "vol_q50": 15_000,
            "vol_q65": 30_000,
            "vol_q75": 40_000,
            "ppu_q35": 2_000,
            "ppu_q45": 5_000,
            "ppu_q55": 20_000,
            "ppu_q65": 40_000,
            "ppu_q80": 120_000,
            "ppu_q85": 180_000,
            "ppu_q90": 350_000,
            "roi_q30": 1.0,
            "roi_q40": 1.5,
            "roi_q55": 2.5,
            "roi_q70": 4.0,
            "roi_q90": 8.0,
            "buy_q80": 5_000_000,
            "buy_q90": 10_000_000,
            "gp_need_q70": 100_000_000,
            "gp_need_q85": 500_000_000,
            "gp_need_q95": 1_000_000_000,
        }
        try:
            if not getattr(self, "conn", None):
                return defaults
            cur = self.conn.cursor()
            rows = cur.execute(
                """
                SELECT buy, profit_unit, roi_pct, vol_buy, vol_sell, qty
                FROM flips
                WHERE buy > 0 AND profit_unit IS NOT NULL AND roi_pct IS NOT NULL
                """ + self._flip_world_sql() + """
                """
            ).fetchall()
            if not rows or len(rows) < 30:
                return defaults

            buys: List[float] = []
            ppu: List[float] = []
            roi: List[float] = []
            vol: List[float] = []
            gp_need: List[float] = []

            for b, p, r, vb, vs, q in rows:
                buy_i = safe_int(b, 0)
                ppu_i = safe_int(p, 0)
                roi_f = safe_float(r, 0.0)
                vb_i = safe_int(vb, 0)
                vs_i = safe_int(vs, 0)
                q_i = max(1, safe_int(q, 1))
                side_vol = min(x for x in (vb_i, vs_i) if x > 0) if (vb_i > 0 and vs_i > 0) else max(vb_i, vs_i)
                if buy_i <= 0 or ppu_i <= 0:
                    continue
                buys.append(float(buy_i))
                ppu.append(float(ppu_i))
                roi.append(float(max(0.0, roi_f)))
                if side_vol > 0:
                    vol.append(float(side_vol))
                gp_need.append(float(buy_i * q_i))

            if len(ppu) < 20 or len(roi) < 20:
                return defaults

            def q(arr: List[float], pct: float, fallback: float) -> float:
                if not arr:
                    return fallback
                return float(np.percentile(np.array(arr, dtype=float), pct))

            out = defaults.copy()
            out.update({
                "vol_q10": max(100.0, q(vol, 10, defaults["vol_q10"])),
                "vol_q25": max(300.0, q(vol, 25, defaults["vol_q25"])),
                "vol_q50": max(500.0, q(vol, 50, defaults["vol_q50"])),
                "vol_q65": max(750.0, q(vol, 65, defaults["vol_q65"])),
                "vol_q75": max(1000.0, q(vol, 75, defaults["vol_q75"])),
                "ppu_q35": max(1.0, q(ppu, 35, defaults["ppu_q35"])),
                "ppu_q45": max(1.0, q(ppu, 45, defaults["ppu_q45"])),
                "ppu_q55": max(1.0, q(ppu, 55, defaults["ppu_q55"])),
                "ppu_q65": max(1.0, q(ppu, 65, defaults["ppu_q65"])),
                "ppu_q80": max(1.0, q(ppu, 80, defaults["ppu_q80"])),
                "ppu_q85": max(1.0, q(ppu, 85, defaults["ppu_q85"])),
                "ppu_q90": max(1.0, q(ppu, 90, defaults["ppu_q90"])),
                "roi_q30": max(0.2, q(roi, 30, defaults["roi_q30"])),
                "roi_q40": max(0.3, q(roi, 40, defaults["roi_q40"])),
                "roi_q55": max(0.5, q(roi, 55, defaults["roi_q55"])),
                "roi_q70": max(1.0, q(roi, 70, defaults["roi_q70"])),
                "roi_q90": max(1.5, q(roi, 90, defaults["roi_q90"])),
                "buy_q80": max(1_000.0, q(buys, 80, defaults["buy_q80"])),
                "buy_q90": max(1_000.0, q(buys, 90, defaults["buy_q90"])),
                "gp_need_q70": max(10_000_000.0, q(gp_need, 70, defaults["gp_need_q70"])),
                "gp_need_q85": max(20_000_000.0, q(gp_need, 85, defaults["gp_need_q85"])),
                "gp_need_q95": max(50_000_000.0, q(gp_need, 95, defaults["gp_need_q95"])),
            })

            def _clip_i(value: float, lo: int, hi: int) -> int:
                return int(max(lo, min(hi, int(round(value)))))

            def _clip_f(value: float, lo: float, hi: float) -> float:
                return float(max(lo, min(hi, value)))

            # Guardrails: keep calibrated thresholds actionable even with skewed/imported history.
            out["vol_q10"] = _clip_i(out["vol_q10"], 100, 15_000)
            out["vol_q25"] = _clip_i(out["vol_q25"], 300, 30_000)
            out["vol_q50"] = _clip_i(out["vol_q50"], 500, 50_000)
            out["vol_q65"] = _clip_i(out["vol_q65"], 750, 70_000)
            out["vol_q75"] = _clip_i(out["vol_q75"], 1_000, 90_000)

            out["ppu_q35"] = _clip_i(out["ppu_q35"], 500, 8_000)
            out["ppu_q45"] = _clip_i(out["ppu_q45"], 1_000, 15_000)
            out["ppu_q55"] = _clip_i(out["ppu_q55"], 2_500, 30_000)
            out["ppu_q65"] = _clip_i(out["ppu_q65"], 5_000, 55_000)
            out["ppu_q80"] = _clip_i(out["ppu_q80"], 15_000, 120_000)
            out["ppu_q85"] = _clip_i(out["ppu_q85"], 25_000, 180_000)
            out["ppu_q90"] = _clip_i(out["ppu_q90"], 40_000, 260_000)

            out["roi_q30"] = _clip_f(out["roi_q30"], 0.8, 2.0)
            out["roi_q40"] = _clip_f(out["roi_q40"], 1.0, 3.0)
            out["roi_q55"] = _clip_f(out["roi_q55"], 1.5, 4.0)
            out["roi_q70"] = _clip_f(out["roi_q70"], 2.0, 6.0)
            out["roi_q90"] = _clip_f(out["roi_q90"], 3.0, 10.0)

            return out
        except Exception:
            self.logger.exception("Failed preset calibration from DB")
            return defaults

    def _builtin_presets(self) -> Dict[str, Dict[str, Any]]:
        s = self._preset_calibration_stats()
        bank_safe = int(min(max(50_000_000, s["gp_need_q70"] * 1.2), 300_000_000))
        bank_mid = int(min(max(100_000_000, s["gp_need_q85"] * 1.2), 700_000_000))
        bank_big = int(min(max(200_000_000, s["gp_need_q95"] * 1.5), 2_000_000_000))

        safe_vol = max(20, int(min(s["vol_q25"], 1_500)))
        mid_vol = max(10, int(min(s["vol_q10"], 800)))
        low_vol = max(5, int(min(max(1, s["vol_q10"] // 2), 400)))

        ppu_light = max(20, int(min(s["ppu_q35"], 400)))
        ppu_normal = max(60, int(min(s["ppu_q45"], 900)))
        ppu_mid = max(150, int(min(s["ppu_q55"], 2_000)))
        ppu_high = max(600, int(min(s["ppu_q80"], 7_500)))
        ppu_premium = max(2_000, int(min(s["ppu_q85"], 20_000)))
        ppu_big = max(3_500, int(min(s["ppu_q90"], 32_000)))

        roi_low = round(max(0.2, min(float(s["roi_q30"]), 0.8)), 2)
        roi_mid = round(max(0.3, min(float(s["roi_q40"]), 1.0)), 2)
        roi_med = round(max(0.5, min(float(s["roi_q55"]), 1.4)), 2)
        roi_high = round(max(0.8, min(float(s["roi_q70"]), 2.0)), 2)
        roi_agg = round(max(1.2, min(float(s["roi_q90"]), 3.2)), 2)

        presets: Dict[str, Dict[str, Any]] = {
            "Safe High-Vol": {
                "bank": str(bank_safe),
                "n": str(FLIP_RESULTS_FIXED_N),
                "aggr": "0.08",
                "min_daily_vol": int(safe_vol),
                "max_data_age_min": "30",
                "use_tax": True,
                "min_roi": roi_low,
                "min_profit_unit": ppu_light,
            },
            "Quick Flips (Low Risk)": {
                "bank": str(max(50_000_000, int(bank_safe * 0.8))),
                "n": str(FLIP_RESULTS_FIXED_N),
                "aggr": "0.07",
                "min_daily_vol": int(safe_vol),
                "max_data_age_min": "30",
                "use_tax": True,
                "min_roi": roi_mid,
                "min_profit_unit": ppu_normal,
            },
            "Mid-Range Profit": {
                "bank": str(bank_mid),
                "n": str(FLIP_RESULTS_FIXED_N),
                "aggr": "0.12",
                "min_daily_vol": int(mid_vol),
                "max_data_age_min": "30",
                "use_tax": True,
                "min_profit_unit": ppu_mid,
                "min_roi": roi_med,
            },
            "Overnight (Slow Safe)": {
                "bank": str(max(bank_mid, 200_000_000)),
                "n": str(FLIP_RESULTS_FIXED_N),
                "aggr": "0.20",
                "min_daily_vol": int(low_vol),
                "max_data_age_min": "60",
                "use_tax": True,
                "min_profit_unit": ppu_normal,
                "min_roi": roi_mid,
            },
            "High Margin Flips": {
                "bank": str(bank_mid),
                "n": str(FLIP_RESULTS_FIXED_N),
                "aggr": "0.18",
                "min_daily_vol": int(low_vol),
                "max_data_age_min": "30",
                "use_tax": True,
                "min_profit_unit": ppu_high,
                "min_roi": roi_high,
            },
            "Premium Items (5M+)": {
                "bank": str(max(500_000_000, bank_big)),
                "n": str(FLIP_RESULTS_FIXED_N),
                "aggr": "0.12",
                "min_daily_vol": int(max(80, low_vol // 2)),
                "max_data_age_min": "60",
                "use_tax": True,
                "min_buy_price": max(5_000_000, int(s["buy_q80"])),
                "min_profit_unit": ppu_premium,
                "min_roi": roi_med,
            },
            "Tax Free (Low Margin)": {
                "bank": str(bank_safe),
                "n": str(FLIP_RESULTS_FIXED_N),
                "aggr": "0.05",
                "min_daily_vol": int(safe_vol),
                "max_data_age_min": "30",
                "use_tax": False,
                "max_buy_price": 49,
                "min_profit_unit": 1,
            },
            "Aggressive High ROI": {
                "bank": str(bank_mid),
                "n": str(FLIP_RESULTS_FIXED_N),
                "aggr": "0.25",
                "min_daily_vol": int(low_vol),
                "max_data_age_min": "30",
                "use_tax": True,
                "min_roi": roi_agg,
                "min_profit_unit": ppu_mid,
            },
            "Big Value Items (10M+)": {
                "bank": str(max(1_000_000_000, bank_big)),
                "n": str(FLIP_RESULTS_FIXED_N),
                "aggr": "0.12",
                "min_daily_vol": int(max(60, low_vol // 2)),
                "max_data_age_min": "60",
                "use_tax": True,
                "min_buy_price": max(10_000_000, int(s["buy_q90"])),
                "min_profit_unit": ppu_big,
                "min_roi": roi_med,
            },
            "All Items (Explore)": {
                "bank": str(bank_mid),
                "n": str(FLIP_RESULTS_FIXED_N),
                "aggr": "0.15",
                "min_daily_vol": int(max(50, low_vol // 2)),
                "max_data_age_min": "60",
                "use_tax": True,
            },
        }

        return presets

    def _data_age_button_options(self) -> List[Tuple[str, int]]:
        return [
            ("1m", 1),
            ("1min", 1),
            ("5min", 5),
            ("10m", 10),
            ("30m", 30),
            ("1hr", 60),
            ("1h", 60),
            ("4hr", 240),
            ("6h", 360),
            ("12hr", 720),
            ("1d", 1440),
            ("24h", 1440),
            ("1w", 10080),
            ("1wk", 10080),
            ("1mo", 43200),
            ("3mo", 129600),
            ("6mo", 259200),
            ("1y", 525600),
        ]

    def _data_age_minutes_from_label(self, label: str) -> int:
        options = {k: v for k, v in self._data_age_button_options()}
        return int(options.get(str(label), 30))

    def _data_age_label_from_minutes(self, minutes: int) -> str:
        options = self._data_age_button_options()
        if not options:
            return "30m"
        val = max(1, safe_int(minutes, 30))
        return min(options, key=lambda kv: abs(kv[1] - val))[0]

    def _on_data_age_button_selected(self) -> None:
        try:
            self._refresh_data_age_button_states()
            self.save_config()
            self.run_finder()
        except Exception:
            self.logger.exception("Failed applying data-age quick filter")

    def _set_data_age_preset(self, label: str) -> None:
        try:
            if hasattr(self, "data_age_preset_var"):
                self.data_age_preset_var.set(label)
            self._on_data_age_button_selected()
        except Exception:
            self.logger.exception("Failed selecting data-age preset")

    def _refresh_data_age_button_states(self) -> None:
        try:
            selected = self.data_age_preset_var.get() if hasattr(self, "data_age_preset_var") else ""
            for label, btn in getattr(self, "_data_age_buttons", {}).items():
                btn.configure(text=f"[{label}]" if label == selected else label)
            if hasattr(self, "data_age_selected_lbl"):
                self.data_age_selected_lbl.configure(text=f"Selected: {selected}")
        except Exception:
            self.logger.debug("Failed updating data-age button state", exc_info=True)

    def _sync_min_est_profit_panel_from_preset(self) -> None:
        try:
            value = (getattr(self, "preset_filters", {}) or {}).get("min_est_profit")
            text = "" if value is None else str(max(0, safe_int(value, 0) // 1000))
            if hasattr(self, "min_est_profit_var"):
                self.min_est_profit_var.set(text)
        except Exception:
            self.logger.debug("Failed syncing min_est_profit panel", exc_info=True)

    def _apply_min_est_profit_from_panel(self) -> None:
        try:
            if not hasattr(self, "preset_filters") or not isinstance(self.preset_filters, dict):
                self.preset_filters = {}
            raw = self.min_est_profit_var.get().strip() if hasattr(self, "min_est_profit_var") else ""
            if raw:
                self.preset_filters["min_est_profit"] = max(0, safe_int(raw, 0)) * 1000
            else:
                self.preset_filters.pop("min_est_profit", None)
            self._sync_min_est_profit_panel_from_preset()
            self._update_preset_state_label()
            self.save_config()
            self.run_finder()
        except Exception:
            self.logger.exception("Failed applying min_est_profit panel value")

    def _preset_choices(self) -> List[str]:
        builtins = list(self._builtin_presets().keys())
        custom = sorted([k for k in self.custom_presets.keys() if k not in builtins])
        return builtins + custom + ["Custom"]

    def _refresh_preset_choices(self) -> None:
        if hasattr(self, "preset_combo"):
            self.preset_combo["values"] = self._preset_choices()

    def _get_core_filter_text(self, key: str, default: str) -> str:
        if key == "bank":
            gp = safe_int(self.config.get("bank", default), safe_int(default, 100_000_000))
            return f"{max(0, gp) / 1_000_000:.6f}".rstrip("0").rstrip(".")  # 0.5 for 500K, not 0
        if key == "max_data_age_min":
            label = self.data_age_preset_var.get() if hasattr(self, "data_age_preset_var") else "30m"
            return str(self._data_age_minutes_from_label(label))

        entry_map = {
            "bank": "bank_entry",
            "n": "n_entry",
            "aggr": "aggr_entry",
            "min_vol": "min_vol_entry",
            "max_data_age_min": "max_age_entry",
        }
        attr = entry_map.get(key)
        if attr and hasattr(self, attr):
            try:
                return str(getattr(self, attr).get()).strip() or str(default)
            except Exception:
                return str(default)
        return str(self.config.get(key, default))

    def _set_core_filter_text(self, key: str, value: str) -> None:
        text = str(value)
        if key == "bank":
            raw = text.strip().lower()
            if any(ch.isalpha() for ch in raw):
                gp = safe_int(raw, 100_000_000)
            else:
                mills = safe_float(raw, 100.0)
                gp = int(max(0.0, mills) * 1_000_000)
            self.config[key] = str(gp)
            return
        if key == "max_data_age_min":
            self.config[key] = safe_int(text, 30)
            if hasattr(self, "data_age_preset_var"):
                self.data_age_preset_var.set(self._data_age_label_from_minutes(safe_int(text, 30)))
            self._refresh_data_age_button_states()
            return

        self.config[key] = text
        entry_map = {
            "bank": "bank_entry",
            "n": "n_entry",
            "aggr": "aggr_entry",
            "min_vol": "min_vol_entry",
            "max_data_age_min": "max_age_entry",
        }
        attr = entry_map.get(key)
        if attr and hasattr(self, attr):
            try:
                widget = getattr(self, attr)
                widget.delete(0, tk.END)
                widget.insert(0, text)
            except Exception as _widget_exc:
                self.logger.debug("Failed applying preset field '%s': %s", key, _widget_exc)

    def open_preset_filter_window(self) -> None:
        try:
            win = tk.Toplevel(self.root)
            win.title("Edit Filters & Preset")
            win.transient(self.root)
            win.grab_set()
            wrap = ttk.Frame(win, padding=10)
            wrap.pack(fill="both", expand=True)

            ttk.Label(wrap, text="Core Flip Finder Settings", font=("Segoe UI", 9, "bold")).grid(
                row=0, column=0, columnspan=3, sticky="w", pady=(0, 6)
            )

            core_fields = [
                ("Bank (M GP)", "bank", "100"),
                ("Aggressiveness", "aggr", "0.15"),
            ]
            core_entries: Dict[str, ttk.Entry] = {}
            line = 1
            for label, key, default in core_fields:
                ttk.Label(wrap, text=f"{label}:").grid(row=line, column=0, sticky="w", padx=(0, 8), pady=2)
                e = ttk.Entry(wrap, width=14)
                e.grid(row=line, column=1, columnspan=2, sticky="w", pady=2)
                e.insert(0, self._get_core_filter_text(key, default))
                core_entries[key] = e
                line += 1

            ttk.Separator(wrap, orient="horizontal").grid(row=line, column=0, columnspan=3, sticky="ew", pady=(8, 8))
            line += 1

            ttk.Label(wrap, text="Optional Preset Min/Max Filters (blank = disabled)", font=("Segoe UI", 9, "bold")).grid(
                row=line, column=0, columnspan=3, sticky="w", pady=(0, 6)
            )
            line += 1
            ttk.Label(wrap, text="Min").grid(row=line, column=1, sticky="w")
            ttk.Label(wrap, text="Max").grid(row=line, column=2, sticky="w")
            line += 1

            rows = [
                ("Buy Price", "min_buy_price", "max_buy_price", False, 1),
                ("Sell Price", "min_sell_price", "max_sell_price", False, 1),
                ("Profit / Unit (K)", "min_profit_unit", "max_profit_unit", False, 1000),
                ("Profit (After Tax) (K)", "min_est_profit", "max_est_profit", False, 1000),
                ("ROI %", "min_roi", "max_roi", True, 1),
                ("Daily Volume", "min_daily_vol", "max_daily_vol", False, 1),
                ("Quantity", "min_qty", "max_qty", False, 1),
            ]

            entries: Dict[str, ttk.Entry] = {}
            active = getattr(self, "preset_filters", {}) or {}
            for label, min_key, max_key, _is_float, scale in rows:
                ttk.Label(wrap, text=f"{label}:").grid(row=line, column=0, sticky="w", padx=(0, 8), pady=2)
                min_e = ttk.Entry(wrap, width=12)
                min_e.grid(row=line, column=1, sticky="w", pady=2)
                max_e = ttk.Entry(wrap, width=12)
                max_e.grid(row=line, column=2, sticky="w", pady=2)
                min_val = active.get(min_key)
                max_val = active.get(max_key)
                if min_val is not None:
                    min_display = safe_int(min_val, 0) // scale if scale > 1 else min_val
                    min_e.insert(0, str(min_display))
                if max_val is not None:
                    max_display = safe_int(max_val, 0) // scale if scale > 1 else max_val
                    max_e.insert(0, str(max_display))
                entries[min_key] = min_e
                entries[max_key] = max_e
                line += 1

            btns = ttk.Frame(wrap)
            btns.grid(row=line, column=0, columnspan=3, sticky="e", pady=(10, 0))

            def _apply() -> None:
                for key, _entry in core_entries.items():
                    self._set_core_filter_text(key, _entry.get().strip())
                updated: Dict[str, Any] = {}
                for _label, min_key, max_key, is_float, scale in rows:
                    min_text = entries[min_key].get().strip()
                    max_text = entries[max_key].get().strip()
                    if is_float:
                        updated[min_key] = safe_float(min_text) if min_text else None
                        updated[max_key] = safe_float(max_text) if max_text else None
                    else:
                        updated[min_key] = (safe_int(min_text) * scale) if min_text else None
                        updated[max_key] = (safe_int(max_text) * scale) if max_text else None
                self.preset_filters = updated
                self._sync_min_est_profit_panel_from_preset()
                self._update_preset_state_label()
                self.save_config()
                self.run_finder()
                win.destroy()

            def _clear() -> None:
                for e in entries.values():
                    e.delete(0, tk.END)

            ttk.Button(btns, text="Apply", command=_apply).pack(side="right", padx=(6, 0))
            ttk.Button(btns, text="Clear", command=_clear).pack(side="right")
            ttk.Button(btns, text="Cancel", command=win.destroy).pack(side="right", padx=(0, 6))
        except Exception:
            self.logger.exception("Failed to open preset filter window")

    def save_preset(self) -> None:
        try:
            name = simpledialog.askstring("Save Preset", "Preset name:", parent=self.root)
            if not name:
                return
            preset_name = name.strip()
            if not preset_name:
                return
            if preset_name == "Custom":
                messagebox.showwarning("Preset", "'Custom' is reserved. Choose a different name.")
                return

            builtin = self._builtin_presets()
            if preset_name in builtin:
                messagebox.showwarning("Preset", "This name is reserved by a built-in preset.")
                return

            if preset_name in self.custom_presets:
                overwrite = messagebox.askyesno("Preset Exists", f"Overwrite preset '{preset_name}'?")
                if not overwrite:
                    return

            data = {
                "bank": str(safe_int(self.config.get("bank", 100_000_000), 100_000_000)),
                "n": str(FLIP_RESULTS_FIXED_N),
                "aggr": self._get_core_filter_text("aggr", "0.15"),
                "max_data_age_min": self._get_core_filter_text("max_data_age_min", "10"),
                "use_tax": self.config.get("use_tax", True),
            }
            for key in [
                "min_buy_price", "max_buy_price", "min_sell_price", "max_sell_price",
                "min_profit_unit", "max_profit_unit", "min_roi", "max_roi",
                "min_est_profit", "max_est_profit",
                "min_daily_vol", "max_daily_vol", "min_qty", "max_qty",
            ]:
                value = (self.preset_filters or {}).get(key)
                if value is not None:
                    data[key] = value

            self.custom_presets[preset_name] = data
            self.preset_var.set(preset_name)
            self._refresh_preset_choices()
            self.save_config()
            self._update_preset_state_label()
            messagebox.showinfo("Preset Saved", f"Saved preset '{preset_name}'.")
        except Exception:
            self.logger.exception("Failed to save custom preset")

    def delete_preset(self) -> None:
        try:
            preset_name = self.preset_var.get().strip() if hasattr(self, "preset_var") else ""
            if not preset_name or preset_name == "Custom":
                messagebox.showinfo("Delete Preset", "Select a custom preset to delete.")
                return
            if preset_name in self._builtin_presets():
                messagebox.showwarning("Delete Preset", "Built-in presets cannot be deleted.")
                return
            if preset_name not in self.custom_presets:
                messagebox.showinfo("Delete Preset", f"Preset '{preset_name}' was not found.")
                return

            if not messagebox.askyesno("Delete Preset", f"Delete preset '{preset_name}'?"):
                return

            del self.custom_presets[preset_name]
            self.preset_var.set("Custom")
            self.preset_filters = {}
            self._sync_min_est_profit_panel_from_preset()
            self._refresh_preset_choices()
            self._update_preset_state_label()
            self.save_config()
            self.run_finder()
            messagebox.showinfo("Delete Preset", f"Deleted preset '{preset_name}'.")
        except Exception:
            self.logger.exception("Failed to delete preset")

    def load_preset(self):
        p = self.preset_var.get()
        presets = {**self._builtin_presets(), **self.custom_presets}

        if p == "Custom":
            self.preset_filters = {}
            self._sync_min_est_profit_panel_from_preset()
            self._update_preset_state_label()
            self.run_finder()
            return

        if p not in presets:
            return

        data = presets[p]

        # Apply basic settings
        self._set_core_filter_text("bank", str(safe_int(data.get("bank", "100000000"), 100_000_000) / 1_000_000))
        self._set_core_filter_text("aggr", data.get("aggr", "0.15"))
        self._set_core_filter_text("max_data_age_min", data.get("max_data_age_min", "10"))

        # use_tax_var fully removed

        # Hidden preset filters: auto-applied in get_filters().
        self.preset_filters = {
            "min_buy_price": data.get("min_buy_price"),
            "max_buy_price": data.get("max_buy_price"),
            "min_sell_price": data.get("min_sell_price"),
            "max_sell_price": data.get("max_sell_price"),
            "min_profit_unit": data.get("min_profit_unit"),
            "max_profit_unit": data.get("max_profit_unit"),
            "min_est_profit": data.get("min_est_profit"),
            "max_est_profit": data.get("max_est_profit"),
            "min_roi": data.get("min_roi"),
            "max_roi": data.get("max_roi"),
            "min_daily_vol": data.get("min_daily_vol", data.get("min_vol")),
            "max_daily_vol": data.get("max_daily_vol"),
            "min_qty": data.get("min_qty"),
            "max_qty": data.get("max_qty"),
        }
        self._sync_min_est_profit_panel_from_preset()
        self._update_preset_state_label()
        self.run_finder()

    def show_flipping_trend_legend(self) -> None:
        """Info window: game modes, how to read prices, filters, status line and tabs (text lives in flipper_help.py)."""
        try:
            try:
                from app.frontend.flipper_help import HELP_SECTIONS
            except Exception:  # flat import layout
                from flipper_help import HELP_SECTIONS  # type: ignore
            existing = getattr(self, "_help_win", None)
            if existing is not None and existing.winfo_exists():
                existing.lift()
                existing.focus_force()
                return
            bg = self.colors.get("background", "#0f1115")
            fg = self.colors.get("foreground", "#e5e9f0")
            win = tk.Toplevel(self.root)
            self._help_win = win
            win.title("Ryurex Flipper: Info")
            win.geometry("760x640")
            win.configure(bg=bg)
            top = ttk.Frame(win, padding=(12, 10, 12, 4))
            top.pack(fill="x")
            ttk.Label(top, text="Guide", font=("Segoe UI", 11, "bold")).pack(side="left")
            mode = "HARDCORE WORLDS (HCW)" if getattr(self, "world", "main") == "hc" else "OSRS main game"
            ttk.Label(top, text=f"Current mode: {mode}").pack(side="right")
            body = ttk.Frame(win, padding=(12, 0, 12, 8))
            body.pack(fill="both", expand=True)
            text = tk.Text(body, wrap="word", bg=bg, fg=fg, relief="flat", padx=8, pady=6,
                           font=("Segoe UI", 10), spacing1=2, spacing3=2, cursor="arrow")
            scroll = ttk.Scrollbar(body, orient="vertical", command=text.yview)
            text.configure(yscrollcommand=scroll.set)
            scroll.pack(side="right", fill="y")
            text.pack(side="left", fill="both", expand=True)
            text.tag_configure("title", font=("Segoe UI", 12, "bold"), foreground="#4da3ff", spacing1=12, spacing3=4)
            text.tag_configure("h", font=("Segoe UI", 10, "bold"), foreground="#8be9fd", spacing1=6)
            text.tag_configure("b", lmargin1=18, lmargin2=34)
            text.tag_configure("p", lmargin1=4, lmargin2=4)
            for title, items in HELP_SECTIONS:
                text.insert("end", title + "\n", "title")
                for kind, line in items:
                    if kind == "b":
                        text.insert("end", "\u2022  " + line + "\n", "b")
                    else:
                        text.insert("end", line + "\n", kind)
            text.configure(state="disabled")
            bottom = ttk.Frame(win, padding=(12, 0, 12, 10))
            bottom.pack(fill="x")
            ttk.Button(bottom, text="Close", command=win.destroy).pack(side="right")
            self._add_update_check(win, bottom)
        except Exception:
            self.logger.exception("Failed to open info window")

    def _add_update_check(self, win: Any, parent: Any) -> None:
        """Version number, a "Check for updates" button and the switch for the check at app start."""
        try:
            from app import version_check
            from app.frontend import update_notice
        except Exception:  # flat import layout
            import version_check  # type: ignore
            import update_notice  # type: ignore
        status = ttk.Label(parent, text=f"Version {version_check.APP_VERSION}")
        status.pack(side="left")
        results: list = []

        def show() -> None:
            if not win.winfo_exists():
                return
            if not results:
                win.after(150, show)
                return
            status.config(text=f"Version {version_check.APP_VERSION}. {results[0].message}")
            button.config(text="Open releases page", state="normal", command=lambda: webbrowser.open(version_check.RELEASES_URL))

        def start() -> None:
            button.config(state="disabled", text="Checking...")
            threading.Thread(target=lambda: results.append(version_check.check_for_update()), daemon=True).start()
            win.after(150, show)

        button = ttk.Button(parent, text="Check for updates", command=start)
        button.pack(side="left", padx=(12, 0))

        def save_choice() -> None:
            self.config[update_notice.CONFIG_KEY] = bool(at_start.get())
            self.save_config()

        at_start = tk.BooleanVar(master=win, value=update_notice.enabled(self.config))
        row = ttk.Frame(win, padding=(12, 0, 12, 10))
        row.pack(fill="x")
        box = ttk.Checkbutton(row, text="Check for updates when the app starts", variable=at_start, command=save_choice)
        box.var = at_start  # keep a reference, or Tk forgets the value
        box.pack(side="left")

    def open_filter_dialog(self, col: str):
        if col == "item":
            label_min = "Min Length:"
            label_max = "Max Length:"
        else:
            label_min = "Min:"
            label_max = "Max:"
        dialog = tk.Toplevel(self.root)
        dialog.title(f"Filter {col.capitalize()}")
        ttk.Label(dialog, text=label_min).pack(padx=10, pady=5)
        min_entry = ttk.Entry(dialog)
        min_entry.pack()
        ttk.Label(dialog, text=label_max).pack(padx=10, pady=5)
        max_entry = ttk.Entry(dialog)
        max_entry.pack()
        if col in self.column_filters:
            min_val, max_val = self.column_filters[col]
            if min_val is not None:
                min_entry.insert(0, str(min_val))
            if max_val is not None:
                max_entry.insert(0, str(max_val))
        def apply():
            min_val = safe_float(min_entry.get()) if col == "roi" else safe_int(min_entry.get()) if min_entry.get().strip() else None
            max_val = safe_float(max_entry.get()) if col == "roi" else safe_int(max_entry.get()) if max_entry.get().strip() else None
            if min_val is None and max_val is None:
                self.column_filters.pop(col, None)
            else:
                self.column_filters[col] = (min_val, max_val)
            self.update_filter_label()
            self.apply_all_filters()
            dialog.destroy()
        ttk.Button(dialog, text="Apply", command=apply).pack(pady=5)
        ttk.Button(dialog, text="Clear", command=lambda: (self.column_filters.pop(col, None), self.update_filter_label(), self.apply_all_filters(), dialog.destroy())).pack(pady=5)

    def clear_all_filters(self):
        self.column_filters = {}
        self.search_var.set("")
        preset_filters = getattr(self, "preset_filters", {}) or {}
        has_active = any(v is not None and str(v) != "" for v in preset_filters.values()) if isinstance(preset_filters, dict) else False
        if has_active:
            self.preset_filters = {}
            if hasattr(self, "preset_var"):
                self.preset_var.set("Custom")
            self._sync_min_est_profit_panel_from_preset()
            self._update_preset_state_label()
            self.run_finder()
            return
        self.update_filter_label()
        self.apply_all_filters()

    def update_filter_label(self):
        count = len(self.column_filters)
        self.filter_label.config(text=f"Active Filters: {count}" if count else "")

    def _apply_base_result_filters(self) -> List[Dict[str, Any]]:
        blocked_ids = {b["id"] for b in self.blocklist}
        results = [r for r in self.all_results if r.get("id") not in blocked_ids]
        query = self.search_var.get().strip().lower()
        if query:
            results = [r for r in results if query in r["name"].lower()]
        return results

    def _apply_single_column_filter(
        self,
        results: List[Dict[str, Any]],
        col: str,
        min_val: Optional[float],
        max_val: Optional[float],
    ) -> List[Dict[str, Any]]:
        if col == "item":
            if min_val is not None:
                results = [r for r in results if len(r["name"]) >= min_val]
            if max_val is not None:
                results = [r for r in results if len(r["name"]) <= max_val]
            return results
        if col == "buy":
            return [r for r in results if (min_val is None or r.get("buy", 0) >= min_val) and (max_val is None or r.get("buy", 0) <= max_val)]
        if col == "sell":
            return [r for r in results if (min_val is None or r.get("sell", 0) >= min_val) and (max_val is None or r.get("sell", 0) <= max_val)]
        if col == "ppu":
            return [r for r in results if (min_val is None or r.get("profit_unit", 0) >= min_val) and (max_val is None or r.get("profit_unit", 0) <= max_val)]
        if col in ("qty", "limit"):
            key = "limit" if col == "limit" else "qty"
            return [r for r in results if (min_val is None or r.get(key, 0) >= min_val) and (max_val is None or r.get(key, 0) <= max_val)]
        if col == "gp":
            return [r for r in results if (min_val is None or (r.get("buy", 0) * r.get("qty", 0)) >= min_val) and (max_val is None or (r.get("buy", 0) * r.get("qty", 0)) <= max_val)]
        if col == "est":
            return [r for r in results if (min_val is None or r.get("est_profit", 0) >= min_val) and (max_val is None or r.get("est_profit", 0) <= max_val)]
        if col == "roi":
            return [r for r in results if (min_val is None or r.get("roi_pct", 0) >= min_val) and (max_val is None or r.get("roi_pct", 0) <= max_val)]
        if col == "bvol":
            return [r for r in results if (min_val is None or r.get("vol_buy", 0) >= min_val) and (max_val is None or r.get("vol_buy", 0) <= max_val)]
        if col == "svol":
            return [r for r in results if (min_val is None or r.get("vol_sell", 0) >= min_val) and (max_val is None or r.get("vol_sell", 0) <= max_val)]
        return results

    def apply_all_filters(self):
        try:
            results = self._apply_base_result_filters()
            for col, (min_val, max_val) in self.column_filters.items():
                results = self._apply_single_column_filter(results, col, min_val, max_val)
            self.filtered_results = results
            self.display_results(results)
        except Exception as e:
            self.logger.exception("Error in apply_all_filters: %s", e)

    def _flip_sort_value(self, row: Dict[str, Any], col_name: str) -> Any:
        try:
            if col_name == "item":
                return row.get("name", "").lower()
            if col_name == "buy":
                return row.get("buy", 0) or 0
            if col_name == "inv_adj":
                return row.get("inventory_adjustment_gp", 0.0) or 0.0
            if col_name == "sell":
                return row.get("sell", 0) or 0
            if col_name == "ppu":
                return row.get("profit_unit", 0) or 0
            if col_name == "qty":
                return row.get("qty", 0) or 0
            if col_name == "gp":
                return (row.get("buy", 0) or 0) * (row.get("limit", 0) or row.get("qty", 0) or 0)
            if col_name == "est":
                return row.get("est_profit", 0) or 0
            if col_name == "roi":
                return row.get("roi_pct", 0) or 0
            if col_name == "bvol":
                return row.get("vol_buy", 0) or 0
            if col_name == "svol":
                return row.get("vol_sell", 0) or 0
            if col_name == "confidence":
                return row.get("confidence", 0.0) or 0.0
            if col_name == "quality":
                return row.get("quality_score", 0) or 0
            if col_name == "net_sell":
                return row.get("net_sell", 0) or 0
            if col_name == "limit":
                return row.get("limit", 0) or 0
            if col_name == "time_sell":
                return row.get("sell_time", "") or ""
            if col_name == "profit_after_tax":
                return (row.get("profit_unit", 0) or 0) * (row.get("limit", 0) or row.get("qty", 0) or 0)
            return 0
        except TypeError:
            return 0

    def handle_sort_click(self, event):
        try:
            col = self.tree.identify_column(event.x)
            if col and self.tree.identify_region(event.x, event.y) == "heading":
                col_name = self.get_col_name(col)
                if not col_name: return
                reverse = getattr(self, f"{col_name}_reverse", False)
                reverse = not reverse
                setattr(self, f"{col_name}_reverse", reverse)
                self.filtered_results.sort(
                    key=lambda row: self._flip_sort_value(row, col_name),
                    reverse=reverse,
                )
                self.display_results(self.filtered_results)
        except Exception as e:
            self.logger.exception("Error in handle_sort_click: %s", e)

    def toggle_auto(self):
        if self.auto_var.get():
            self.auto_refresh()
        else:
            if hasattr(self, "auto_job"):
                self.root.after_cancel(self.auto_job)

    def auto_refresh(self):
        if not self.auto_var.get(): return
        try:
            interval = max(30, int(self.interval_entry.get() or "60")) * 1000
        except Exception:
            interval = 60000
        self.run_finder()
        self.auto_job = self.root.after(interval, self.auto_refresh)

    def run_finder(self):
        try:
            # save_config() was previously called here on every run_finder() invocation.
            # With auto-refresh every 60s that caused unnecessary disk writes.
            # Config is now saved only on explicit user-initiated filter changes.
            filters = self.get_filters()
            self.tree.delete(*self.tree.get_children())
            top, _ = self.calculate_flips(filters)
            preset_name = self.preset_var.get().strip() if hasattr(self, "preset_var") else "Custom"

            min_target = max(20, min(120, safe_int(filters.get("n", 100), 100)))
            if preset_name not in ("", "Custom") and len(top) < min_target:
                top = self._run_multi_variant_core_scan(filters, top)

            if not top:
                relaxed_filters, did_relax = self._relax_preset_filters_for_retry(filters)
                if did_relax:
                    top, _ = self.calculate_flips(relaxed_filters)
                    if top and hasattr(self, "preset_state_label"):
                        self.preset_state_label.config(text=f"{self.preset_var.get()} (auto-relaxed)")
            self.all_results = top
            self.apply_all_filters()
            self._refresh_offer_lifecycle_strip()
        except Exception as e:
            messagebox.showerror("Error", f"Failed: {e}")

    def _run_multi_variant_core_scan(self, base_filters: Dict[str, Any], seed_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        variants = self._build_core_variant_filters_for_retry(base_filters)
        if not variants:
            return seed_rows

        merged: Dict[int, Dict[str, Any]] = {}
        for row in seed_rows:
            item_id = safe_int(row.get("id"), 0)
            if item_id > 0:
                merged[item_id] = row

        target_n = max(200, safe_int(base_filters.get("n", 200), 200))
        for vf in variants:
            rows, _ = self.calculate_flips(vf)
            for row in rows:
                item_id = safe_int(row.get("id"), 0)
                if item_id <= 0:
                    continue
                prev = merged.get(item_id)
                if not prev:
                    merged[item_id] = row
                    continue
                prev_score = safe_float(prev.get("score", 0.0), 0.0)
                row_score = safe_float(row.get("score", 0.0), 0.0)
                prev_profit = safe_int(prev.get("est_profit", 0), 0)
                row_profit = safe_int(row.get("est_profit", 0), 0)
                if (row_score, row_profit) > (prev_score, prev_profit):
                    merged[item_id] = row

            if len(merged) >= target_n:
                break

        merged_rows = list(merged.values())
        merged_rows.sort(
            key=lambda row: (
                safe_float(row.get("score", 0.0), 0.0),
                safe_int(row.get("est_profit", 0), 0),
                safe_float(row.get("roi_pct", 0.0), 0.0),
            ),
            reverse=True,
        )
        return merged_rows[:target_n]

    def _build_core_variant_filters_for_retry(self, base_filters: Dict[str, Any]) -> List[Dict[str, Any]]:
        try:
            preset_name = self.preset_var.get().strip() if hasattr(self, "preset_var") else "Custom"
        except Exception:
            preset_name = "Custom"

        if preset_name in ("", "Custom") or not isinstance(base_filters, dict):
            return []

        base_n = max(50, safe_int(base_filters.get("n", 100), 100))
        base_aggr = max(0.0, min(0.5, safe_float(base_filters.get("aggr", 0.10), 0.10)))
        base_min_vol = max(0, safe_int(base_filters.get("min_vol_24h", 0), 0))
        base_age = max(5, safe_int(base_filters.get("max_data_age_min", 10), 10))

        variant_profiles: List[Tuple[float, int, float, float]] = [
            (0.70, max(base_age, 20), 0.03, 1.20),
            (0.45, max(base_age, 40), 0.07, 1.50),
            (0.25, max(base_age, 60), 0.11, 2.00),
        ]

        variants: List[Dict[str, Any]] = []
        for vol_scale, age_min, aggr_delta, n_scale in variant_profiles:
            vf = dict(base_filters)
            vf["min_vol_24h"] = int(base_min_vol * vol_scale)
            vf["max_data_age_min"] = int(age_min)
            vf["aggr"] = round(max(0.0, min(0.5, base_aggr + aggr_delta)), 3)
            vf["n"] = int(max(base_n, min(400, int(base_n * n_scale))))
            variants.append(vf)
        return variants

    def _relax_preset_filters_for_retry(self, filters: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
        try:
            preset_name = getattr(self, "preset_var", None).get() if hasattr(self, "preset_var") else "Custom"
        except Exception:
            preset_name = "Custom"

        if not isinstance(filters, dict):
            return filters, False
        if preset_name in ("", "Custom"):
            return filters, False

        active = getattr(self, "preset_filters", {}) or {}
        has_active = any(v is not None and str(v) != "" for v in active.values()) if isinstance(active, dict) else False
        if not has_active:
            return filters, False

        relaxed = dict(filters)
        changed = False

        min_profit_unit = relaxed.get("min_profit_unit")
        if min_profit_unit is not None:
            relaxed["min_profit_unit"] = max(0, int(min_profit_unit * 0.4))
            changed = True

        min_est_profit = relaxed.get("min_est_profit")
        if min_est_profit is not None:
            relaxed["min_est_profit"] = max(0, int(min_est_profit * 0.5))
            changed = True

        min_roi = relaxed.get("min_roi")
        if min_roi is not None:
            relaxed["min_roi"] = max(0.0, float(min_roi) * 0.5)
            changed = True

        min_daily_vol = relaxed.get("min_daily_vol")
        if min_daily_vol is not None:
            relaxed["min_daily_vol"] = max(0, int(min_daily_vol * 0.5))
            changed = True

        min_vol_24h = relaxed.get("min_vol_24h")
        if min_vol_24h is not None:
            relaxed["min_vol_24h"] = max(0, int(min_vol_24h * 0.5))
            changed = True

        max_data_age_min = relaxed.get("max_data_age_min")
        if max_data_age_min is not None and int(max_data_age_min) < 30:
            relaxed["max_data_age_min"] = 30
            changed = True

        return relaxed, changed

    def get_filters(self) -> dict:
        # More permissive defaults
        f = {
            "bank": safe_int(self.config.get("bank", 100_000_000), 100_000_000),  # in gp; the filter text is in millions
            "n": FLIP_RESULTS_FIXED_N,
            "aggr": max(0.0, min(0.5, safe_float(self._get_core_filter_text("aggr", "0.10"), 0.10))),
            "min_vol_24h": 0,
            "use_tax": self.config.get("use_tax", True),
            "max_data_age_min": safe_int(self._get_core_filter_text("max_data_age_min", "30"), 30),
            # members_only: True by default (F2P players can set to False in config)
            "members_only": bool(self.config.get("members_only", True)),
        }
        preset_filters = getattr(self, "preset_filters", {}) or {}
        for k in [
            "min_buy_price", "max_buy_price", "min_sell_price", "max_sell_price",
            "min_profit_unit", "max_profit_unit", "min_roi", "max_roi",
            "min_est_profit", "max_est_profit",
            "min_daily_vol", "max_daily_vol", "min_qty", "max_qty",
        ]:
            v = preset_filters.get(k)
            if v is None or v == "":
                f[k] = None
            elif k in ("min_roi", "max_roi"):
                f[k] = safe_float(v)
            else:
                f[k] = safe_int(v)
        # est_enable and related fields removed
        return f

    def _fetch_flip_market_data(self, ua: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any], Dict[str, Any]]:
        mapping = get_json("mapping", ua)
        latest = get_json("latest", ua).get("data", {})
        try:
            daily = get_json("24h", ua).get("data", {})
        except Exception:
            daily = get_json("5m", ua).get("data", {})
        return mapping, latest, daily

    def _get_momentum_adjustment(self, item_id: int) -> Tuple[str, float, float]:
        trend_label: str = ""
        rsi_14: float = -1.0
        multiplier: float = 1.0
        try:
            # momentum_data holds main-game prices only, and is old when the collector has been off
            if self.conn and getattr(self, "world", "main") == "main":
                _mcur = self.conn.cursor()
                _mcur.execute(
                    "SELECT trend, rsi_14 FROM momentum_data WHERE item_id = ? AND last_updated >= datetime('now', '-1 day')",
                    (item_id,),
                )
                _mom = _mcur.fetchone()
                if _mom:
                    trend_label = _mom[0] or ""
                    rsi_14 = float(_mom[1]) if _mom[1] is not None else -1.0
                    _mult = 1.25 if trend_label == "bullish" else 0.75 if trend_label == "bearish" else 1.0
                    _penalty = 0.9 if rsi_14 > 70 else 1.0
                    multiplier = _mult * _penalty
        except Exception:
            self.logger.debug("Momentum multiplier unavailable for item %s", item_id, exc_info=True)
        return trend_label, rsi_14, multiplier

    def _get_open_flip_inventory(self, item_id: int, now_ts: int) -> Tuple[int, float]:
        open_qty = 0
        remaining_hours = 0.0
        if not self.conn or item_id <= 0:
            return open_qty, remaining_hours
        try:
            cur = self.conn.cursor()
            cur.execute(
                """
                SELECT qty, ts
                FROM flips
                WHERE item_id = ?
                  AND COALESCE(status, 'open') = 'open'
                  AND COALESCE(timeframe, '') != 'recipe'
                """ + self._flip_world_sql(),
                (item_id,),
            )
            rows = cur.fetchall() or []
            if not rows:
                return 0, 0.0
            recent_ts: List[int] = []
            for qty_raw, ts_raw in rows:
                qty_i = max(0, safe_int(qty_raw, 0))
                if qty_i <= 0:
                    continue
                open_qty += qty_i
                ts_i = safe_int(ts_raw, 0)
                if ts_i > 0 and (now_ts - ts_i) < 14_400:
                    recent_ts.append(ts_i)
            if open_qty <= 0:
                return 0, 0.0
            if recent_ts:
                oldest_recent = min(recent_ts)
                remaining_hours = max(0.0, 4.0 - ((now_ts - oldest_recent) / 3600.0))
            else:
                remaining_hours = 4.0
        except Exception:
            self.logger.debug("Open flip inventory lookup unavailable for item %s", item_id, exc_info=True)
        return open_qty, remaining_hours

    def _estimate_item_price_variance(
        self,
        item_id: int,
        latest_row: Dict[str, Any],
        daily_row: Dict[str, Any],
    ) -> float:
        mids: List[float] = []
        if self.conn and item_id > 0:
            try:
                cur = self.conn.cursor()
                cur.execute(
                    """
                    SELECT avg_low, avg_high, low, high
                    FROM price_history
                    WHERE item_id = ? AND timeframe IN ('1h', '6h', '24h')
                    ORDER BY ts DESC
                    LIMIT 168
                    """,
                    (item_id,),
                )
                rows = cur.fetchall() or []
                for avg_low, avg_high, low, high in rows:
                    low_v = safe_float(avg_low if avg_low is not None else low, 0.0)
                    high_v = safe_float(avg_high if avg_high is not None else high, 0.0)
                    if low_v > 0 and high_v > 0:
                        mids.append((low_v + high_v) / 2.0)
                if len(mids) < 20:
                    cur.execute(
                        """
                        SELECT buy_price, sell_price
                        FROM price_snapshots
                        WHERE item_id = ?
                        ORDER BY id DESC
                        LIMIT 168
                        """,
                        (item_id,),
                    )
                    snap_rows = cur.fetchall() or []
                    for buy_price, sell_price in snap_rows:
                        low_v = safe_float(buy_price, 0.0)
                        high_v = safe_float(sell_price, 0.0)
                        if low_v > 0 and high_v > 0:
                            mids.append((low_v + high_v) / 2.0)
            except Exception:
                self.logger.debug("Variance history lookup unavailable for item %s", item_id, exc_info=True)

        if len(mids) < 8:
            current_low = safe_float(latest_row.get("low"), 0.0)
            current_high = safe_float(latest_row.get("high"), 0.0)
            avg_low = safe_float(daily_row.get("avgLowPrice") or daily_row.get("low"), 0.0)
            avg_high = safe_float(daily_row.get("avgHighPrice") or daily_row.get("high"), 0.0)
            if current_low > 0 and current_high > 0:
                mids.append((current_low + current_high) / 2.0)
            if avg_low > 0 and avg_high > 0:
                mids.append((avg_low + avg_high) / 2.0)

        if len(mids) < 2:
            return 0.0

        mean_mid = sum(mids) / len(mids)
        if mean_mid <= 0:
            return 0.0
        variance = sum((value - mean_mid) ** 2 for value in mids) / max(1, len(mids) - 1)
        return max(0.0, variance)

    def _inventory_adjusted_buy_price(
        self,
        item_id: int,
        base_buy: int,
        high: int,
        low: int,
        limit: int,
        latest_row: Dict[str, Any],
        daily_row: Dict[str, Any],
        now_ts: int,
    ) -> Tuple[int, int, float]:
        if item_id <= 0 or base_buy <= 0 or high <= 0 or low <= 0 or limit <= 0:
            return base_buy, 0, 0.0
        inventory_qty, remaining_hours = self._get_open_flip_inventory(item_id, now_ts)
        if inventory_qty <= 0:
            return base_buy, 0, 0.0
        variance = self._estimate_item_price_variance(item_id, latest_row, daily_row)
        if variance <= 0:
            return base_buy, inventory_qty, 0.0
        mid_price = (high + low) / 2.0
        if mid_price <= 0:
            return base_buy, inventory_qty, 0.0
        inventory_load = min(1.0, inventory_qty / max(1.0, float(limit)))
        gamma = 4.0
        sigma2_gp = variance / mid_price
        adjustment_gp = max(0.0, inventory_load * gamma * sigma2_gp * max(remaining_hours, 1.0))
        adjusted_buy = max(1, int(math.floor(min(base_buy, mid_price - adjustment_gp))))
        return adjusted_buy, inventory_qty, adjustment_gp

    def _passes_flip_price_profit_filters(
        self,
        f: Dict[str, Any],
        buy: int,
        sell: int,
        profit: int,
        roi: float,
        est_profit: int,
    ) -> bool:
        if f.get("min_buy_price") is not None and buy < f.get("min_buy_price"):
            return False
        if f.get("max_buy_price") is not None and buy > f.get("max_buy_price"):
            return False
        if f.get("min_sell_price") is not None and sell < f.get("min_sell_price"):
            return False
        if f.get("max_sell_price") is not None and sell > f.get("max_sell_price"):
            return False
        if f.get("min_profit_unit") is not None and profit < f.get("min_profit_unit"):
            return False
        if f.get("max_profit_unit") is not None and profit > f.get("max_profit_unit"):
            return False
        if f.get("min_roi") is not None and roi < f.get("min_roi"):
            return False
        if f.get("max_roi") is not None and roi > f.get("max_roi"):
            return False
        if f.get("min_est_profit") is not None and est_profit < f.get("min_est_profit"):
            return False
        if f.get("max_est_profit") is not None and est_profit > f.get("max_est_profit"):
            return False
        return True

    def _build_flip_row(
        self,
        item: Dict[str, Any],
        latest_row: Dict[str, Any],
        daily_row: Dict[str, Any],
        f: Dict[str, Any],
        now_ts: int,
    ) -> Optional[Dict[str, Any]]:
        # debug_reasons is only populated when _DEBUG_FLIP is True.
        # In production (_DEBUG_FLIP=False) we skip all string allocations entirely.
        if _DEBUG_FLIP:
            debug_reasons: List[str] = []
        iid = item["id"]
        limit = safe_int(item.get("limit", 0))
        if limit <= 0:
            if _DEBUG_FLIP: debug_reasons.append("limit <= 0")  # noqa: E701
            return None

        high = safe_int(latest_row.get("high"))
        low = safe_int(latest_row.get("low"))
        if not (high > 0 and low > 0 and high > low):
            if _DEBUG_FLIP: debug_reasons.append(f"bad prices: high={high}, low={low}")  # noqa: E701
            return None

        max_age_sec = f.get("max_data_age_min", 10) * 60
        low_time = safe_int(latest_row.get("lowTime", 0))
        high_time = safe_int(latest_row.get("highTime", 0))
        if max_age_sec > 0 and low_time and high_time:
            if (now_ts - low_time) > max_age_sec or (now_ts - high_time) > max_age_sec:
                if _DEBUG_FLIP: debug_reasons.append("stale data")  # noqa: E701
                return None

        buy, sell = choose_prices(low, high, f["aggr"])
        buy, inventory_qty, inventory_adjustment_gp = self._inventory_adjusted_buy_price(
            iid, buy, high, low, limit, latest_row, daily_row, now_ts
        )
        if sell <= buy:
            if _DEBUG_FLIP: debug_reasons.append(f"sell <= buy: {sell} <= {buy}")  # noqa: E701
            return None

        tax = resale_cost(sell, item.get("name")) if f["use_tax"] else 0
        profit = sell - buy - tax
        if profit <= 0:
            if _DEBUG_FLIP: debug_reasons.append(f"profit <= 0: {profit}")  # noqa: E701
            return None

        vol_buy = safe_int(daily_row.get("lowPriceVolume") or daily_row.get("volume", 0))
        vol_sell = safe_int(daily_row.get("highPriceVolume") or daily_row.get("volume", 0))
        vol = min(vol_buy, vol_sell) if vol_buy and vol_sell else 0
        if vol < f["min_vol_24h"]:
            if _DEBUG_FLIP: debug_reasons.append(f"vol < min_vol_24h: {vol} < {f['min_vol_24h']}")  # noqa: E701
            return None

        stability = calculate_price_stability(high, low)
        confidence = calculate_confidence(vol, high, low)
        qty = calculate_recommended_qty(vol, limit, buy, f["bank"])
        sell_time = estimate_sell_time(vol, qty, stability, limit)

        if f.get("min_daily_vol") is not None and vol < f["min_daily_vol"]:
            if _DEBUG_FLIP: debug_reasons.append(f"vol < min_daily_vol: {vol} < {f['min_daily_vol']}")  # noqa: E701
            return None
        if f.get("max_daily_vol") is not None and vol > f["max_daily_vol"]:
            if _DEBUG_FLIP: debug_reasons.append(f"vol > max_daily_vol: {vol} > {f['max_daily_vol']}")  # noqa: E701
            return None
        if f.get("min_qty") is not None and qty < f["min_qty"]:
            if _DEBUG_FLIP: debug_reasons.append(f"qty < min_qty: {qty} < {f['min_qty']}")  # noqa: E701
            return None
        if f.get("max_qty") is not None and qty > f["max_qty"]:
            if _DEBUG_FLIP: debug_reasons.append(f"qty > max_qty: {qty} > {f['max_qty']}")  # noqa: E701
            return None
        if qty <= 0:
            if _DEBUG_FLIP: debug_reasons.append(f"qty <= 0: {qty}")  # noqa: E701
            return None

        est_profit = profit * qty
        roi = (est_profit / (buy * qty)) * 100 if buy * qty > 0 else 0
        if not self._passes_flip_price_profit_filters(f, buy, sell, profit, roi, est_profit):
            return None
        # Quality grade (S-D), same scoring as the website and the plugin: volume, ROI, profit at the buy limit, freshness
        _age_min = max(0.0, (now_ts - max(safe_int(high_time, 0), safe_int(low_time, 0))) / 60.0) if (high_time or low_time) else 9999.0
        _q = _trade_quality(vol_buy + vol_sell, roi, profit * max(limit, 1), _age_min)

        score = profit * qty * (1 + min(1, roi / 20))
        trend_label, rsi_14, momentum_multiplier = self._get_momentum_adjustment(iid)
        score *= momentum_multiplier

        return {
            "name": item["name"],
            "id": iid,
            "buy": buy,
            "sell": sell,
            "profit_unit": profit,
            "qty": qty,
            "limit": limit,
            "gp_needed": buy * qty,
            "est_profit": est_profit,
            "roi_pct": roi,
            "vol_buy": vol_buy,
            "vol_sell": vol_sell,
            "score": score,
            "confidence": confidence,
            "quality": _q["grade"],
            "quality_score": _q["score"],
            "net_sell": sell - tax,
            "stability": stability,
            "sell_time": sell_time,
            "high_time": high_time,
            "low_time": low_time,
            "trend": trend_label,
            "rsi": rsi_14,
            "inventory_qty": inventory_qty,
            "inventory_adjustment_gp": inventory_adjustment_gp,
            "url": self._item_page_url(item_name=str(item.get("name", "")), item_id=safe_int(item.get("id"), 0)),
            # debug only populated when _DEBUG_FLIP=True; omitted in production
            **({"debug": debug_reasons} if _DEBUG_FLIP else {}),
        }

    def _fill_missing_trends(self, rows: List[Dict[str, Any]], latest: Dict[str, Any], ua: str) -> None:
        """Give rows without a history-based trend the live one. Display only: it never changes the score."""
        missing = [r for r in rows if not r.get("trend")]
        if not missing:
            return
        try:
            hourly = get_json("1h", ua).get("data", {}) or {}
            for r in missing:
                key = str(r["id"])
                r["trend"] = live_trend(latest.get(key) or {}, hourly.get(key) or {})
        except Exception:
            self.logger.debug("Live trend unavailable", exc_info=True)

    def calculate_flips(self, f: dict):
        ua = "RYUREXUltimateFlipper - Ryurex"
        mapping, latest, daily = self._fetch_flip_market_data(ua)
        blocked = {b["id"] for b in self.blocklist}
        rows: List[Dict[str, Any]] = []
        now_ts = int(time.time())
        _members_only: bool = f.get("members_only", bool(self.config.get("members_only", True)))
        for item in mapping:
            if _members_only and not item.get("members", False):
                continue
            iid = item["id"]
            if iid in blocked:
                continue
            l = latest.get(str(iid))
            if not l:
                continue
            d = daily.get(str(iid), {})
            row = self._build_flip_row(item, l, d, f, now_ts)
            if row:
                rows.append(row)
        # Sort by multiple criteria: prioritize high total profit, then high ROI, then high per-unit profit
        # This prevents small cheap items from dominating the list
        rows.sort(key=lambda x: (x["est_profit"], x["roi_pct"], x["profit_unit"]), reverse=True)
        top_rows = rows[:f["n"]]  # FLIP_RESULTS_FIXED_N=500; the dead max(...,200) wrapper removed
        self._fill_missing_trends(top_rows, latest, ua)
        return top_rows, "24h"

    def record_flips(self, flips: list, timeframe: str):
        """Deprecated: no-op. Previously auto-inserted scanner results into the flips table,
        which polluted the Flip Tracker with junk data. Flip Tracker now only contains
        manually added entries and RuneLite imports."""
        pass

    # ── Timeseries collection background thread ───────────────────────────────
    def _start_ts_collector(self):
        if not HAS_PREDICTOR:
            self.logger.warning("Predictor modules not available — collector disabled")
            return
        if self._ts_running:
            return
        self._ts_running   = True
        self._ts_collector = TimeseriesCollector(self.conn)
        # Hardcore Worlds economy (own feed + table); RYUREX_COLLECT_HCW=0 switches it off
        self._ts_collector_hc = (TimeseriesCollector(self.conn, world="hc")
                                 if _hcw.ENABLED and os.getenv("RYUREX_COLLECT_HCW", "1") != "0" else None)
        threading.Thread(target=self._ts_worker, daemon=True, name="TSCollector").start()
        self.logger.info("Timeseries collector thread started (interval=300s)")

    def _stop_ts_collector(self):
        self._ts_running = False

    def _ts_worker(self):
        """Fetch 5m timeseries for all items, run predictions, sleep 5 min, repeat."""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            while self._ts_running:
                try:
                    count = loop.run_until_complete(self._ts_collector.fetch_all())
                    self.logger.info("TS collector: %d items updated", count)
                    hc = getattr(self, "_ts_collector_hc", None)
                    if hc is not None:
                        try:
                            self.logger.info("TS collector (HCW): %d items updated", loop.run_until_complete(hc.fetch_all()))
                        except Exception as exc:
                            self.logger.warning("HCW collection failed (main game unaffected): %s", exc)
                    if run_all_predictions and self.conn:
                        updated = run_all_predictions(self.conn)
                        self.logger.info("Predictor: %d momentum signals refreshed", updated)
                except Exception:
                    self.logger.exception("Error in timeseries worker cycle")
                for _ in range(300):
                    if not self._ts_running:
                        break
                    time.sleep(1)
        finally:
            loop.close()

    def toggle_ts_collector(self):
        """Toggle timeseries collection on/off from the Settings tab."""
        try:
            enabled = self.collect_ts_var.get()
            self.collect_ts_enabled = enabled
            if enabled:
                self._start_ts_collector()
            else:
                self._stop_ts_collector()
        except Exception:
            self.logger.exception("Error toggling TS collector")

    # ── Price forecast (right-click) ───────────────────────────────────────────
    def _apply_ryurex_plot_theme(self, fig: go.Figure, title: str, height: int = 700) -> None:
        c = self.colors if isinstance(getattr(self, "colors", None), dict) else {}
        paper_bg = c.get("background", "#0f1115")
        plot_bg = c.get("active_bg", "#1d2230")
        fg = c.get("foreground", "#e6ecff")
        accent = c.get("accent", "#4da6ff")

        fig.update_layout(
            title={"text": title, "x": 0.02, "xanchor": "left"},
            template="plotly_dark",
            plot_bgcolor=plot_bg,
            paper_bgcolor=paper_bg,
            font={"family": "Segoe UI", "size": 13, "color": fg},
            legend={
                "orientation": "h",
                "yanchor": "bottom",
                "y": 1.02,
                "xanchor": "right",
                "x": 1.0,
                "bgcolor": "rgba(0,0,0,0.0)",
            },
            hovermode="x unified",
            hoverlabel={"bgcolor": "#111111", "font": {"color": fg}},
            margin={"l": 60, "r": 35, "t": 70, "b": 55},
            height=height,
        )
        fig.update_xaxes(
            showgrid=True,
            gridcolor="rgba(255,255,255,0.10)",
            zeroline=False,
            showline=True,
            linecolor="rgba(255,255,255,0.25)",
            tickfont={"color": fg},
            title_font={"color": accent},
        )
        fig.update_yaxes(
            showgrid=True,
            gridcolor="rgba(255,255,255,0.10)",
            zeroline=False,
            showline=True,
            linecolor="rgba(255,255,255,0.25)",
            tickfont={"color": fg},
            title_font={"color": accent},
        )

    def _open_local_dashboard_charts(self, item_id: Optional[int] = None, item_name: str = "") -> None:
        try:
            url = self._item_page_url(item_name=item_name, item_id=item_id)
            if url.endswith("/item"):
                self.logger.warning("No item name available for charts popup.")
                return
            webbrowser.open(url)
        except Exception:
            self.logger.exception("Failed opening item chart in web dashboard.")

    def show_price_forecast(self, item_id: int, item_name: str):
        """Price forecast: the native item window (trend, prices, signals) with open-on-site and local-dashboard buttons."""
        self._open_price_insight_window(item_id, item_name)

    def _project_root_dir(self) -> str:
        return os.path.dirname(BASE_DIR)

    def _local_fleet_script_candidates(self, configured_path: str = "") -> List[str]:
        project_root = self._project_root_dir()
        candidates: List[str] = []
        if configured_path:
            raw = configured_path.strip().strip('"')
            if raw:
                candidates.append(raw)
                if not os.path.isabs(raw):
                    candidates.append(os.path.join(project_root, raw))
                    candidates.append(os.path.join(BASE_DIR, raw))
        candidates.extend([
            os.path.join(BASE_DIR, "app", "backend", "local_paper_fleet.py"),
            os.path.join(BASE_DIR, "backend", "local_paper_fleet.py"),
            os.path.join(project_root, "app", "backend", "local_paper_fleet.py"),
            os.path.join(BASE_DIR, "dev", "tools", "backend", "run_paper_trader_fleet.py"),
            os.path.join(project_root, "app", "dev", "tools", "backend", "run_paper_trader_fleet.py"),
            os.path.join(project_root, "tools", "run_paper_trader_fleet.py"),
            os.path.join(BASE_DIR, "tools", "backend", "srv", "run_paper_trader_fleet.py"),
        ])
        return [os.path.normpath(c) for c in candidates if c]

    def _resolve_local_fleet_script_path(self, configured_path: str = "") -> Optional[str]:
        for candidate in self._local_fleet_script_candidates(configured_path):
            if os.path.isfile(candidate):
                return candidate
        return None

    def _default_local_fleet_script_path(self) -> str:
        return os.path.join(BASE_DIR, "app", "backend", "local_paper_fleet.py")

    def _post_scan_metrics_snapshot(self, metrics: Dict[str, Any], capital_gp: int, top_n: int, scope_key: str) -> None:
        if not isinstance(metrics, dict) or not metrics:
            return
        try:
            payload = {
                "ts": int(time.time()),
                "source": "flipper-gui",
                "scope": f"stat-engine:{scope_key}",
                "top_n": safe_int(top_n, 0),
                "capital_gp": safe_int(capital_gp, 0),
                "metrics": metrics,
            }
            response = requests.post(
                "http://127.0.0.1:3420/api/v1/local/scan-metrics",
                json=payload,
                timeout=8,
            )
            if response.status_code >= 400:
                self.logger.warning(
                    "Scan metrics post failed: status=%s body=%s",
                    response.status_code,
                    (response.text or "")[:300],
                )
        except Exception:
            self.logger.exception("Failed posting stat-engine scan metrics snapshot")

    # ── Game economy (OSRS | Hardcore Worlds) ───────────────────────────────────
    def set_world(self, world: str) -> None:
        """Switch the economy the price tabs use. Hardcore Worlds have their own GE, so cached scans are dropped."""
        world = "hc" if str(world).strip().lower() in ("hc", "hcw", "hardcore") else "main"
        if world == self.world:
            return
        self.world = world
        _notifier_set_world(world)  # HCW: the Flipping tab, Dip/Dump, Snipe, Conversions... all fetch through get_json
        self._se_cache = []
        self._se_cache_key = None
        if hasattr(self, "world_var"):
            self.world_var.set(world)
        if hasattr(self, "world_banner_lbl"):
            self.world_banner_lbl.config(text=self._world_banner_text(world))
        self._paint_world_ui()
        self.logger.info("Game economy set to %s", world)
        try:
            self.save_config()  # remember the choice
        except Exception:
            self.logger.debug("could not save world choice", exc_info=True)

    # HCW colours: blue = main game, red = Hardcore (same as the website)
    _WORLD_COLORS = {"main": ("#2563eb", "#ffffff"), "hc": ("#dc2626", "#ffffff")}
    _WORLD_IDLE = ("#3a3d52", "#9aa5ce")

    def _on_world_click(self, value: str) -> None:
        """Click on an OSRS / HCW button."""
        if not getattr(self, "hcw_enabled", True) and value == "hc":
            return
        self.world_var.set(value)
        self._on_world_toggle()

    def _paint_world_ui(self) -> None:
        """Colour the OSRS|HCW buttons, the bottom mode strip and the window title for the current mode."""
        world = getattr(self, "world", "main")
        for val, btn in getattr(self, "_world_btns", {}).items():
            bg, fg = self._WORLD_COLORS[val] if val == world else self._WORLD_IDLE
            btn.config(bg=bg, fg=fg)
        strip = getattr(self, "world_mode_strip", None)
        if strip is not None:
            if getattr(self, "hcw_enabled", True) and world == "hc":
                strip.config(text="MODE: HARDCORE WORLDS (HCW)  |  prices, flips and stats are the separate Hardcore economy",
                             bg=self._WORLD_COLORS["hc"][0], fg="#ffffff")
            else:
                strip.config(text="MODE: OSRS main game", bg="#1f2937", fg="#9aa5ce")
        try:
            base = str(self.root.title()).split("  [")[0]
            self.root.title(base + ("  [HCW]" if getattr(self, "hcw_enabled", True) and world == "hc" else ""))
        except Exception:
            pass

    @staticmethod
    def _world_banner_text(world: str) -> str:
        return ("Hardcore Worlds: separate economy and separate flip stats, thin market"
                if world == "hc" else "")

    def set_hcw_enabled(self, enabled: bool) -> None:
        """HCW: Settings switch. Off hides the OSRS|HCW buttons and puts the GUI back on the main game."""
        self.hcw_enabled = bool(enabled) and _hcw.ENABLED
        if not self.hcw_enabled:
            self.set_world("main")
        self._paint_world_ui()
        box = getattr(self, "_world_box", None)
        if box is not None:
            if self.hcw_enabled:
                box.place(relx=0.5, rely=0.5, anchor="center")
            else:
                box.place_forget()
        try:
            self.save_config()
        except Exception:
            self.logger.debug("could not save hcw setting", exc_info=True)

    def _on_hcw_enabled_toggle(self) -> None:
        self.set_hcw_enabled(bool(self.hcw_enabled_var.get()))

    HCW_NOTE_TAG = "(HCW)"

    def _flip_world_sql(self) -> str:
        """HCW: SQL fragment (starts with AND) that keeps only the current economy's rows in the flips table.
        Hardcore rows are the ones whose notes carry the (HCW) tag, so main-game stats never include them."""
        if getattr(self, "world", "main") == "hc":
            return "AND COALESCE(notes,'') LIKE '%(HCW)%'"
        return "AND COALESCE(notes,'') NOT LIKE '%(HCW)%'"

    def _world_note(self, note: str = "") -> str:
        """HCW: tag a new flip's note when the GUI is in Hardcore mode."""
        note = str(note or "")
        if getattr(self, "world", "main") == "hc" and self.HCW_NOTE_TAG not in note:
            return (self.HCW_NOTE_TAG + " " + note).strip()
        return note

    def _on_world_toggle(self) -> None:
        self.set_world(self.world_var.get())
        try:
            self.root.after(0, self._reload_world_views)
        except Exception:
            pass

    def _reload_world_views(self) -> None:
        """HCW: flips and stats are kept per economy, so re-read everything that shows them."""
        for name in ("load_flip_tracker",):
            fn = getattr(self, name, None)
            if callable(fn):
                try:
                    fn()
                except Exception:
                    self.logger.debug("%s after world change failed", name, exc_info=True)
        # Every tab shows prices of the old economy until it reloads. Drop the Flipping list, then re-run the same
        # activation the tab gets when you open it: the visible tab refreshes now, every other tab refreshes the
        # moment you select it (each fetches fresh prices on activation), so none can show the old economy.
        try:
            self.all_results = []
            self.tree.delete(*self.tree.get_children())
        except Exception:
            self.logger.debug("clearing flipping list failed", exc_info=True)
        try:
            self._on_tab_changed()
            self._on_conversion_tab_selected()
        except Exception:
            self.logger.debug("tab refresh after world change failed", exc_info=True)
        self._analytics_refresh_after_world_change()

    def _analytics_refresh_after_world_change(self) -> None:
        """Re-run the Stat Engine view if the Analytics tab has a refresh hook; harmless when it does not."""
        fn = getattr(self, "run_analytics_refresh", None)
        if callable(fn):
            try:
                fn()
            except Exception:
                self.logger.debug("analytics refresh after world change failed", exc_info=True)

    # ── Stat-engine analytics scan ─────────────────────────────────────────────
    def _analytics_stat_engine_scan(self, capital_gp: int, top_n: int):
        """Background: regime-aware stat-engine scan; populates Analytics treeview."""
        try:
            import time as _time
            blocked_ids = {safe_int(b.get("id"), 0) for b in self.blocklist if safe_int(b.get("id"), 0) > 0}
            blocked_sig = hash(tuple(sorted(blocked_ids)))
            scan_all_items = bool(self.analytics_scan_all_var.get()) if hasattr(self, "analytics_scan_all_var") else False
            scope_key = "all" if scan_all_items else "ranked"
            world = getattr(self, "world", "main")
            cache_key = (safe_int(capital_gp, 0), safe_int(top_n, 0), blocked_sig, scope_key, world)
            cache_ttl_sec = self._analytics_refresh_interval_seconds()
            # Use cached result if recent and same request scope
            if (
                self._se_cache
                and self._se_cache_key == cache_key
                and (_time.time() - self._se_cache_ts) < cache_ttl_sec
            ):
                self.root.after(0, lambda: self._analytics_populate_stat_results(
                    self._se_cache, cached=True))
                return

            self.root.after(0, lambda: self.analytics_status_lbl.config(
                text=f"Stat Engine: fetching mapping + 1h aggregate prices ({self._analytics_scan_scope_text()})..."))

            client     = _WikiClient(world)
            _pfx       = "" if world == "main" else f"{world}_"   # separate cache files per economy
            mapping_df = _ts_get_or_fetch(_pfx + "mapping", "mapping",      client.get_mapping)
            latest_df  = _ts_get_or_fetch(_pfx + "latest",  "latest",       client.get_latest)
            agg_df     = _ts_get_or_fetch(_pfx + "agg_1h",  "aggregate_1h", lambda: client.get_aggregate("1h"))

            def _prog(msg: str):
                self.root.after(0, lambda m=msg: self.analytics_status_lbl.config(text=m))

            def _metrics_cb(scan_metrics: Dict[str, Any]):
                self._se_last_metrics = dict(scan_metrics)

            event_cfg = {
                "enabled": bool(self.event_mode_enabled_var.get()) if hasattr(self, "event_mode_enabled_var") else False,
                "window_hours": max(1.0, min(168.0, safe_float(self.event_window_hours_var.get(), 24.0))) if hasattr(self, "event_window_hours_var") else 24.0,
                "decay_strength": max(0.0, min(1.0, safe_float(self.event_decay_strength_var.get(), 0.30))) if hasattr(self, "event_decay_strength_var") else 0.30,
            }

            results = _run_full_scan(
                capital     = capital_gp,
                mapping_df  = mapping_df,
                latest_df   = latest_df,
                agg_df      = agg_df,
                wiki_client = client,
                top_n       = top_n,
                blocked_ids = blocked_ids,
                progress_cb = _prog,
                prefilter_limit = 0 if scan_all_items else None,
                timeseries_limit = 0 if scan_all_items else None,
                event_cfg = event_cfg,
                metrics_cb = _metrics_cb,
            )

            if self._se_last_metrics:
                self._post_scan_metrics_snapshot(self._se_last_metrics, capital_gp, top_n, scope_key)

            self._se_cache    = results
            self._se_cache_ts = _time.time()
            self._se_cache_key = cache_key
            self.root.after(0, lambda: self._analytics_populate_stat_results(results))

        except Exception as exc:
            self.logger.exception("Stat engine scan error: %s", exc)
            self.root.after(0, lambda: self.analytics_status_lbl.config(text=f"Stat Engine Error: {exc}"))
            self.root.after(0, lambda: setattr(self, "_analytics_scan_inflight", False))
            self.root.after(0, lambda: self.analytics_refresh_btn.config(state="normal"))

    def _analytics_populate_stat_results(self, results: list, cached: bool = False):
        """Populate Analytics treeview with stat-engine regime+strategy results."""
        se_cols = (
            "Item", "Strategy", "Regime", "Exp GP/day",
            "Win Rate", "Sharpe", "Avg Hold (h)", "n Trades",
            "Buy Price", "Sell Target", "Z-Score",
        )
        # Reconfigure treeview columns for stat-engine view
        self.an_pred_tree.delete(*self.an_pred_tree.get_children())
        if list(self.an_pred_tree["columns"]) != list(se_cols):
            self.an_pred_tree["columns"] = se_cols
            se_widths = {
                "Item": 160, "Strategy": 90, "Regime": 100,
                "Exp GP/day": 100, "Win Rate": 75, "Sharpe": 70,
                "Avg Hold (h)": 85, "n Trades": 70,
                "Buy Price": 90, "Sell Target": 90, "Z-Score": 75,
            }
            for col in se_cols:
                self.an_pred_tree.heading(col, text=col,
                    command=lambda _c=col: self._an_pred_sort(_c))
                self.an_pred_tree.column(col, width=se_widths.get(col, 85), anchor="center")
            self.an_pred_tree.tag_configure("mr",   foreground="#cba6f7")
            self.an_pred_tree.tag_configure("flip", foreground="#89dceb")

        if not results:
            self.analytics_status_lbl.config(text="Stat Engine: no profitable items found.")
            self._analytics_scan_inflight = False
            self.analytics_refresh_btn.config(state="normal")
            return

        for r in results:
            strategy = r.get("strategy", "flip")
            tag = "mr" if strategy == "mean_revert" else "flip"
            z   = r.get("current_z", float("nan"))
            self.an_pred_tree.insert("", "end", values=(
                r.get("item_name", ""),
                strategy,
                r.get("regime", "—"),
                f"{r.get('expected_gp_24h', 0):,.0f}",
                f"{r.get('win_rate', 0):.1%}",
                f"{r.get('sharpe', 0):.2f}",
                f"{r.get('avg_hold_hours', 0):.1f}",
                str(r.get("n_trades", 0)),
                f"{r.get('current_price', 0):,}",
                f"{r.get('sell_target', 0):,}",
                f"{z:.2f}" if z == z else "—",   # nan check
            ), tags=(tag,))

        cache_note = "  (cached)" if cached else ""
        metrics_note = ""
        if self._se_last_metrics:
            loaded = safe_int(self._se_last_metrics.get("timeseries_loaded", 0), 0)
            requested = safe_int(self._se_last_metrics.get("timeseries_requested", 0), 0)
            metrics_note = f"  │  ts:{loaded}/{requested}"
        event_note = "  │  event:on" if (hasattr(self, "event_mode_enabled_var") and bool(self.event_mode_enabled_var.get())) else ""
        self.analytics_status_lbl.config(
            text=(
                f"Stat Engine: {len(results)} items  │  chart: 1h  │  scope: {self._analytics_scan_scope_text()}  │  "
                f"updated {datetime.now().strftime('%H:%M:%S')}{cache_note}{metrics_note}{event_note}"
            ))
        self._analytics_scan_inflight = False
        self.analytics_refresh_btn.config(state="normal")

    def _ensure_flipping_tree_columns(self) -> None:
        cols = (
            "item", "buy", "inv_adj", "sell", "net_sell", "ppu", "limit", "gp", "profit_after_tax", "roi",
            "bvol", "svol", "quality", "time_sell", "trend", "block",
        )
        if self.tree["columns"] != cols:
            self.tree["columns"] = cols
            headers = {
                "item": "Item", "buy": "Buy (GE price)", "inv_adj": "Inv Adj", "sell": "Sell (GE price)",
                "net_sell": "Sell after tax", "ppu": "Profit/unit (after tax)", "limit": "Buy Limit",
                "gp": "GP for limit", "profit_after_tax": "Profit at limit (after tax)", "roi": "ROI %",
                "bvol": "Daily Buy Vol", "svol": "Daily Sell Vol",
                "quality": "Quality", "time_sell": "Time to Sell",
                "trend": "Trend", "block": "",
            }
            widths = {
                "item": 300, "buy": 100, "inv_adj": 130, "sell": 100, "net_sell": 100, "ppu": 130, "limit": 80, "gp": 110,
                "profit_after_tax": 150, "roi": 70, "bvol": 95, "svol": 95,
                "quality": 75, "time_sell": 95,
                "trend": 110, "block": 70,
            }
            for col in cols:
                self.tree.heading(col, text=headers.get(col, col))
                self.tree.column(col, width=widths.get(col, 80), anchor="center")

    def _compact_duration(self, total_seconds: int) -> str:
        seconds = max(0, safe_int(total_seconds, 0))
        hours, rem = divmod(seconds, 3600)
        minutes, _ = divmod(rem, 60)
        if hours > 0:
            return f"{hours}h {minutes:02d}m"
        return f"{minutes}m"

    def _refresh_offer_lifecycle_strip(self) -> None:
        if not hasattr(self, "offer_lifecycle_var"):
            return
        try:
            if not HAS_SLOT_ADVISOR:
                self.offer_lifecycle_var.set("Lifecycle: Slot advisor module unavailable")
                return

            character: Optional[str] = None
            if hasattr(self, "slot_char_var"):
                selected = (self.slot_char_var.get() or "").strip()
                if selected and selected.lower() != "auto":
                    character = selected

            offers = _fu_current_offers(character)
            total_slots = 8
            occupied = len(offers)
            free = max(0, total_slots - occupied)

            if not offers:
                self.offer_lifecycle_var.set(f"Lifecycle: 0/{total_slots} active ({free} free)")
                return

            now_ts = time.time()
            active_statuses = {"BUYING", "SELLING"}

            fill_samples: List[float] = []
            stale_count = 0
            oldest_age = 0
            stale_threshold_seconds = 30 * 60

            for offer in offers:
                status = str(offer.get("status", "")).upper()

                qty_total = safe_int(offer.get("qty_total", 0), 0)
                pct_filled = safe_float(offer.get("pct_filled", 0.0), 0.0)
                if qty_total > 0 and status in active_statuses:
                    fill_samples.append(max(0.0, min(1.0, pct_filled)) * 100.0)

                started_at = safe_float(offer.get("started_at", 0.0), 0.0)
                age_seconds = max(0, int(now_ts - started_at)) if started_at > 0 else 0
                oldest_age = max(oldest_age, age_seconds)

                if status in active_statuses and age_seconds >= stale_threshold_seconds:
                    stale_count += 1

            avg_fill = (sum(fill_samples) / len(fill_samples)) if fill_samples else 0.0
            self.offer_lifecycle_var.set(
                f"Lifecycle: {occupied}/{total_slots} active ({free} free)  |  Avg fill {avg_fill:.0f}%  |  Stale {stale_count}  |  Oldest {self._compact_duration(oldest_age)}"
            )
        except FileNotFoundError:
            # No GE slot data from the RuneLite plugin yet: normal on a fresh install, not an error.
            self.offer_lifecycle_var.set("Lifecycle: no GE slot data yet (turn on 'Send my GE offers' in the RuneLite plugin)")
            return
        except Exception:
            self.logger.exception("Failed to refresh offer lifecycle strip")
            self.offer_lifecycle_var.set("Lifecycle: unavailable")

    def _build_explainability_chips(self, row: Dict[str, Any]) -> str:
        chips: List[str] = []

        confidence = safe_float(row.get("confidence", 0.0), 0.0)
        if confidence >= 0.75:
            chips.append("SAFE")
        elif confidence >= 0.55:
            chips.append("BALANCED")
        else:
            chips.append("RISKY")

        vol_buy = safe_int(row.get("vol_buy", 0), 0)
        vol_sell = safe_int(row.get("vol_sell", 0), 0)
        side_vol = min(vol_buy, vol_sell) if (vol_buy > 0 and vol_sell > 0) else max(vol_buy, vol_sell)
        if side_vol >= 50_000:
            chips.append("FAST")
        elif side_vol >= 20_000:
            chips.append("LIQUID")
        else:
            chips.append("THIN")

        roi_pct = safe_float(row.get("roi_pct", 0.0), 0.0)
        if roi_pct >= 8.0:
            chips.append("HIGH_ROI")
        elif roi_pct >= 4.0:
            chips.append("ROI")

        trend = str(row.get("trend", "")).lower()
        if trend == "bullish":
            chips.append("BULL")
        elif trend == "bearish":
            chips.append("BEAR")

        return " ".join(f"[{chip}]" for chip in chips[:4])

    def _format_flipping_tree_row(self, row: Dict[str, Any]) -> Tuple[Any, ...]:
        limit = max(0, safe_int(row.get("limit", 0), 0))
        # profit per unit after the 2% tax, times the full buy limit: what one full limit earns
        profit_after_tax = safe_int(row.get("profit_unit", 0), 0) * (limit or max(0, safe_int(row.get("qty", 0), 0)))
        inventory_qty = max(0, safe_int(row.get("inventory_qty", 0), 0))
        inventory_adjustment_gp = max(0, int(round(safe_float(row.get("inventory_adjustment_gp", 0.0), 0.0))))
        inventory_display = "—"
        if inventory_qty > 0 or inventory_adjustment_gp > 0:
            inventory_display = f"-{inventory_adjustment_gp:,} | {inventory_qty:,}"
        trend_text = {
            "bullish": "🟢 Bull (Buy)",
            "bearish": "🔴 Bear (Sell)",
            "sideways": "🟡 Side",
        }.get((row.get("trend", "") or "").lower(), "⚪ None")
        # Trend stays short; the explainability chips are in the right-click menu ("Trend details")
        trend_display = trend_text
        gp_for_limit = safe_int(row.get("buy", 0), 0) * (limit or max(0, safe_int(row.get("qty", 0), 0)))
        quality = str(row.get("quality", "") or "-")
        return (
            f"{row.get('name', 'Unknown')} (ID {row.get('id', 0)})",
            f"{row.get('buy', 0):,}",
            inventory_display,
            f"{row.get('sell', 0):,}",
            f"{safe_int(row.get('net_sell', row.get('sell', 0)), 0):,}",
            f"{row.get('profit_unit', 0):,}",
            f"{limit:,}" if limit else "-",
            f"{gp_for_limit:,}",
            f"{profit_after_tax:,}",
            f"{row.get('roi_pct', 0):.2f}%",
            f"{row.get('vol_buy', 0):,}",
            f"{row.get('vol_sell', 0):,}",
            f"{quality} ({safe_int(row.get('quality_score', 0), 0)})" if quality != "-" else "-",
            row.get('sell_time', '?'),
            trend_display,
            "Block",
        )

    def display_results(self, top):
        try:
            self.tree.delete(*self.tree.get_children())
            if not top:
                return
            self._ensure_flipping_tree_columns()
            self.tree.tag_configure("trend_bull", foreground=self._TREND_TAG_COLORS["trend_bull"])
            self.tree.tag_configure("trend_bear", foreground=self._TREND_TAG_COLORS["trend_bear"])
            self.tree.tag_configure("trend_side", foreground=self._TREND_TAG_COLORS["trend_side"])
            self.tree.tag_configure("trend_none", foreground=self._TREND_TAG_COLORS["trend_none"])
            self.url_map = {}
            for r in top:
                try:
                    trend = (r.get("trend", "") or "").lower()
                    tag = "trend_bull" if trend == "bullish" else "trend_bear" if trend == "bearish" else "trend_side" if trend == "sideways" else "trend_none"
                    iid = self.tree.insert("", "end", values=self._format_flipping_tree_row(r), tags=(tag,))
                    self.url_map[iid] = r.get("url", "")
                except Exception as e:
                    self.logger.exception("Failed to display result row: %s", e)
                    continue
        except Exception as e:
            self.logger.exception("Error in display_results: %s", e)

    
    def export_csv(self):
        try:
            if not self.filtered_results:
                messagebox.showinfo("No Data", "No results to export.")
                return
            path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
            if not path:
                return
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["Item","ID","Buy","Inv Adj GP","Inv Held Qty","Sell","P/Unit","Qty","Limit","GP Needed","Est Profit","ROI %","Buy Vol","Sell Vol","Link"])
                for r in self.filtered_results:
                    w.writerow([
                        r.get("name", ""),
                        r.get("id", 0),
                        r.get("buy", 0),
                        int(round(safe_float(r.get("inventory_adjustment_gp", 0.0), 0.0))),
                        safe_int(r.get("inventory_qty", 0), 0),
                        r.get("sell", 0),
                        r.get("profit_unit", 0),
                        r.get("qty", 0),
                        r.get("limit", 0),
                        r.get("gp_needed", 0),
                        r.get("est_profit", 0),
                        f"{r.get('roi_pct', 0):.2f}",
                        r.get("vol_buy", 0),
                        r.get("vol_sell", 0),
                        r.get("url", "")
                    ])
            messagebox.showinfo("Success", f"Exported {len(self.filtered_results)} rows to CSV.")
        except Exception as e:
            self.logger.exception("Error in export_csv: %s", e)
            messagebox.showerror("Error", f"Failed to export CSV: {e}")

    def setup_potions_saplings_tab(self):
        container = ttk.Frame(self.potions_saplings_frame)
        container.pack(fill="both", expand=True, padx=20, pady=20)

        potions_cont = ttk.LabelFrame(container, text="Potions")
        potions_cont.pack(fill="x", pady=(0, 20))
        potions_top = ttk.Frame(potions_cont)
        potions_top.pack(fill="x", pady=(14, 28), anchor="w")

        potions_left = ttk.Frame(potions_top)
        potions_left.pack(side="left", padx=(24, 0), anchor="w")
        ttk.Button(potions_left, text="Run Potions Check", command=self.run_potions).pack(side="left", padx=(0, 10))
        ttk.Label(potions_left, text="Min Profit:").pack(side="left", padx=(8, 5))
        self.min_profit_entry = ttk.Entry(potions_left, width=12)
        self.min_profit_entry.pack(side="left")
        self.min_profit_entry.insert(0, str(self.min_potion_profit))
        self.min_profit_entry.bind("<Return>", lambda *_: self.update_min_potion_profit())
        self.min_profit_entry.bind("<FocusOut>", lambda *_: self.update_min_potion_profit())
        ttk.Label(potions_left, text="Volume share %:").pack(side="left", padx=(14, 5))
        self.potion_share_box = ttk.Combobox(potions_left, width=5, state="readonly", values=("5", "10", "20", "30", "50"))
        self.potion_share_box.set(str(int(getattr(self, "potion_share_pct", 10))))
        self.potion_share_box.pack(side="left")
        self.potion_share_box.bind("<<ComboboxSelected>>", lambda *_: self.update_potion_share())

        potions_right = ttk.Frame(potions_top)
        potions_right.pack(side="right", padx=(0, 24), anchor="e")
        self.refresh_label_potions = ttk.Label(potions_right, text="Last refreshed: Never", anchor="e")
        self.refresh_label_potions.pack(side="right")

        potions_auto = ttk.Frame(potions_right)
        potions_auto.pack(side="right", padx=(16, 0))
        self.auto_potions = tk.BooleanVar(value=True)
        ttk.Checkbutton(potions_auto, text="Auto-refresh every", variable=self.auto_potions, command=self.toggle_potions_auto).pack(side="left")
        self.interval_potions = ttk.Entry(potions_auto, width=6)
        self.interval_potions.pack(side="left", padx=5)
        self.interval_potions.insert(0, "60")
        ttk.Label(potions_auto, text="seconds").pack(side="left")

        self.potions_tree = ttk.Treeview(potions_cont, show="headings", height=10)
        self.potions_tree.pack(fill="x")
        self.potions_tree.bind("<Button-1>", self.on_potions_click)

        saplings_cont = ttk.LabelFrame(container, text="Seed to Saplings")
        saplings_cont.pack(fill="x")
        saplings_top = ttk.Frame(saplings_cont)
        saplings_top.pack(fill="x", pady=(14, 28), anchor="w")

        saplings_left = ttk.Frame(saplings_top)
        saplings_left.pack(side="left", padx=(24, 0), anchor="w")
        ttk.Button(saplings_left, text="Run Seed to Saplings Check", command=self.run_sapling).pack(side="left", padx=(0, 10))
        ttk.Label(saplings_left, text="Min Profit:").pack(side="left", padx=(8, 5))
        self.min_sapling_profit_entry = ttk.Entry(saplings_left, width=12)
        self.min_sapling_profit_entry.pack(side="left")
        self.min_sapling_profit_entry.insert(0, str(self.min_sapling_profit))
        self.min_sapling_profit_entry.bind("<Return>", lambda *_: self.update_min_sapling_profit())
        self.min_sapling_profit_entry.bind("<FocusOut>", lambda *_: self.update_min_sapling_profit())

        saplings_right = ttk.Frame(saplings_top)
        saplings_right.pack(side="right", padx=(0, 24), anchor="e")
        self.refresh_label_sapling = ttk.Label(saplings_right, text="Last refreshed: Never", anchor="e")
        self.refresh_label_sapling.pack(side="right")

        saplings_auto = ttk.Frame(saplings_right)
        saplings_auto.pack(side="right", padx=(16, 0))
        self.auto_sapling = tk.BooleanVar(value=True)
        ttk.Checkbutton(saplings_auto, text="Auto-refresh every", variable=self.auto_sapling, command=self.toggle_sapling_auto).pack(side="left")
        self.interval_sapling = ttk.Entry(saplings_auto, width=6)
        self.interval_sapling.pack(side="left", padx=5)
        self.interval_sapling.insert(0, "60")
        ttk.Label(saplings_auto, text="seconds").pack(side="left")

        self.sapling_tree = ttk.Treeview(saplings_cont, show="headings", height=8)
        self.sapling_tree.pack(fill="x")
        self.sapling_tree.bind("<Button-1>", self.on_sapling_click)

    def update_potion_share(self):
        try:
            self.potion_share_pct = max(1, min(100, int(self.potion_share_box.get())))
        except Exception:
            self.potion_share_pct = 10
        self.run_potions()

    def update_min_potion_profit(self):
        try:
            val = safe_int(self.min_profit_entry.get(), 250000)
            self.min_potion_profit = max(0, val)
            self.min_profit_entry.delete(0, tk.END)
            self.min_profit_entry.insert(0, str(self.min_potion_profit))
        except Exception:
            self.min_profit_entry.delete(0, tk.END)
            self.min_profit_entry.insert(0, str(self.min_potion_profit))

    def update_min_sapling_profit(self):
        try:
            val = safe_int(self.min_sapling_profit_entry.get(), 400000)
            self.min_sapling_profit = max(0, val)
            self.min_sapling_profit_entry.delete(0, tk.END)
            self.min_sapling_profit_entry.insert(0, str(self.min_sapling_profit))
        except Exception:
            self.min_sapling_profit_entry.delete(0, tk.END)
            self.min_sapling_profit_entry.insert(0, str(self.min_sapling_profit))

    def on_potions_click(self, event):
        try:
            col = self.potions_tree.identify_column(event.x)
            item = self.potions_tree.identify_row(event.y)
            if not item: return
            values = self.potions_tree.item(item, "values")
            potion_name = values[0]
            action = values[10]
            # Find the potion dict to get the correct item name
            p = next((p for p in POTIONS if p["name"] == potion_name), None)
            # the Route column ("(3) > (4)") says which doses to buy and sell; older rows had no route and meant (3) > (4)
            doses = [d for d in str(values[11]) if d in "1234"] if len(values) > 11 else []
            buy_dose, sell_dose = (doses + ["3", "4"])[:2] if len(doses) < 2 else doses[:2]
            if col == "#4":
                webbrowser.open(self._item_page_url(item_name=f"{potion_name}-{buy_dose}"))
            elif col == "#5":
                webbrowser.open(self._item_page_url(item_name=f"{potion_name}-{sell_dose}"))
            elif col == "#11":
                now = time.time()
                if action == "X":
                    self.hidden_potions[potion_name] = now + 14400  # 4 hours
                elif action.startswith("Show"):
                    if potion_name in self.hidden_potions:
                        del self.hidden_potions[potion_name]
                self.run_potions()
        except Exception as e:
            self.logger.exception("Error in on_potions_click: %s", e)

    def _setup_potions_tree_columns(self) -> None:
        cols = ("potion", "profit_after_tax", "roi", "buy3", "sell4", "cost", "return", "vol3", "vol4", "trend", "action", "route", "margin", "profit_day")
        headers = ["Potion", "Profit 4h (After Tax)", "ROI %", "Buy", "Sell", "Cost", "Return", "Vol buy 4h", "Vol sell 4h", "Trend", "Action", "Route", "Margin / flip", "Profit day"]
        widths = [170, 130, 70, 90, 90, 110, 110, 100, 100, 110, 90, 90, 100, 120]
        self.potions_tree["columns"] = cols
        for col, header, width in zip(cols, headers, widths):
            self.potions_tree.heading(col, text=header)
            self.potions_tree.column(col, width=width, anchor="center")
        self.potions_tree.tag_configure("trend_bull", foreground=self._TREND_TAG_COLORS["trend_bull"])
        self.potions_tree.tag_configure("trend_bear", foreground=self._TREND_TAG_COLORS["trend_bear"])
        self.potions_tree.tag_configure("trend_side", foreground=self._TREND_TAG_COLORS["trend_side"])

    def _build_potion_rows(
        self,
        latest: Dict[str, Any],
        one_hour: Dict[str, Any],
        six_hour: Dict[str, Any],
        now_ts: float,
    ) -> Tuple[List[Tuple[Any, ...]], List[Tuple[Any, ...]]]:
        active_rows: List[Tuple[Any, ...]] = []
        hidden_rows: List[Tuple[Any, ...]] = []
        if _potion_decant is not None and getattr(self, "mapping", None):
            families = _potion_decant.find_potion_families(self.mapping)
            day = get_json("24h", "RYUREXUltimateFlipper - Potions").get("data", {})
            share = max(1, min(100, int(getattr(self, "potion_share_pct", 10)))) / 100.0
            blocked = {b["id"] for b in getattr(self, "blocklist", [])}
            for fam in families:
                name = fam["name"]
                if blocked & {fam["ids"][3], fam["ids"][4]}:
                    continue
                routes = _potion_decant.build_routes(_potion_decant.dose_snapshot(fam, latest, six_hour, day), share=share)
                # Potions & Saplings is the proven 3>4 flip only (buy 3 dose, sell 4 dose); other routes live in Potion Decant.
                best = next((r for r in routes if r["from"] == 3 and r["to"] == 4), None)
                if best is None or not (best["profitPerDose"] > 0 and best["plan4h"]["profitGp"] > 0):
                    continue  # only potions whose 3>4 route makes a profit are listed
                single = best
                item_id = fam["ids"][best["to"]]
                plan = best["plan4h"]
                profit = safe_int(plan["profitGp"])
                cost = safe_int(plan.get("costGp"))
                ret = safe_int(plan.get("returnGp"))
                roi = profit / cost * 100 if cost else 0
                trend_text, _trend_tag = self._compute_trend_label(item_id, latest, one_hour)
                route = f"({best['from']}) > ({best['to']})"
                margin = safe_int(single["profitPerUnit"])
                day_profit = safe_int(best["planDay"]["profitGp"])
                tail = (route, margin, day_profit)
                if name in self.hidden_potions and self.hidden_potions[name] > now_ts:
                    expiry_str = dt.datetime.fromtimestamp(self.hidden_potions[name]).strftime("%H:%M:%S")
                    hidden_rows.append((name, profit, roi, best["buyPrice"], best["sellPrice"], cost, ret, plan["unitsBuy"], plan["unitsSell"], trend_text, f"Show (until {expiry_str})") + tail)
                elif profit >= self.min_potion_profit:
                    active_rows.append((name, profit, roi, best["buyPrice"], best["sellPrice"], cost, ret, plan["unitsBuy"], plan["unitsSell"], trend_text, "X") + tail)
            return active_rows, hidden_rows
        for potion in POTIONS:
            name = potion["name"]
            item_id = safe_int(potion.get("id4"), 0)
            l3 = latest.get(str(potion["id3"]))
            l4 = latest.get(str(potion["id4"]))
            if not l3 or not l4:
                continue
            buy = safe_int(l3.get("low"))
            sell = safe_int(l4.get("high"))
            if buy <= 0 or sell <= 0:
                continue
            cost = buy * 2000
            ret = sell * 1500
            tax = math.ceil(ret * 0.02)
            profit_after_tax = ret - tax - cost
            roi = profit_after_tax / cost * 100 if cost else 0
            vol3_6h = safe_int(six_hour.get(str(potion["id3"]), {}).get("lowPriceVolume", 0)) + safe_int(six_hour.get(str(potion["id3"]), {}).get("highPriceVolume", 0))
            vol4_6h = safe_int(six_hour.get(str(potion["id4"]), {}).get("lowPriceVolume", 0)) + safe_int(six_hour.get(str(potion["id4"]), {}).get("highPriceVolume", 0))
            vol3_4h = int(round(vol3_6h * (4.0 / 6.0)))
            vol4_4h = int(round(vol4_6h * (4.0 / 6.0)))

            trend_text, _trend_tag = self._compute_trend_label(item_id, latest, one_hour)
            if name in self.hidden_potions and self.hidden_potions[name] > now_ts:
                expiry_str = dt.datetime.fromtimestamp(self.hidden_potions[name]).strftime("%H:%M:%S")
                hidden_rows.append((name, profit_after_tax, roi, buy, sell, cost, ret - tax, vol3_4h, vol4_4h, trend_text, f"Show (until {expiry_str})"))
            elif profit_after_tax >= self.min_potion_profit:
                active_rows.append((name, profit_after_tax, roi, buy, sell, cost, ret - tax, vol3_4h, vol4_4h, trend_text, "X"))
        return active_rows, hidden_rows

    def _build_decant_rows(
        self,
        latest: Dict[str, Any],
        six_hour: Dict[str, Any],
        day: Dict[str, Any],
    ) -> List[Tuple[Any, ...]]:
        """Potion Decant view: every profitable cross-dose route except 3>4 (that one lives in Potions & Saplings).

        One row per route: (potion, route, buy, sell, margin per potion, profit 4h, profit day, roi %, limited by)."""
        rows: List[Tuple[Any, ...]] = []
        if _potion_decant is None or not getattr(self, "mapping", None):
            return rows
        share = max(1, min(100, int(getattr(self, "potion_share_pct", 10)))) / 100.0
        blocked = {b["id"] for b in getattr(self, "blocklist", [])}
        for fam in _potion_decant.find_potion_families(self.mapping):
            routes = _potion_decant.build_routes(_potion_decant.dose_snapshot(fam, latest, six_hour, day), share=share)
            for r in routes:
                if r["from"] == r["to"] or (r["from"] == 3 and r["to"] == 4):
                    continue
                if blocked & {r["buyItemId"], r["sellItemId"]}:
                    continue
                if not (r["profitPerDose"] > 0 and r["plan4h"]["profitGp"] > 0):
                    continue
                rows.append((
                    fam["name"], f"({r['from']}) > ({r['to']})", safe_int(r["buyPrice"]), safe_int(r["sellPrice"]),
                    safe_int(r["profitPerUnit"]), safe_int(r["plan4h"]["profitGp"]), safe_int(r["planDay"]["profitGp"]),
                    float(r["roiPct"]), str(r["plan4h"].get("limitedBy") or ""),
                ))
        rows.sort(key=lambda x: x[5], reverse=True)
        return rows

    def _send_potion_notifications(self, active_rows: List[Tuple[Any, ...]]) -> None:
        if not (self._discord_setting_enabled("notify_potions_var", "notify_potions") and self.discord_enabled and self.discord_webhook_url):
            return
        now_ts = time.time()
        cooldown = self._conversion_alert_cooldown_seconds()
        value_threshold = self._discord_threshold_value("potions_value_entry", "potions_value", 200000)
        if not hasattr(self, "last_potions_notifications"):
            self.last_potions_notifications = {}

        for row in active_rows:
            name = row[0]
            profit = row[1]
            buy = row[3]
            sell = row[4]
            cost = row[5]
            ret = row[6]
            vol3_4h = row[7]
            vol4_4h = row[8]
            cooldown_key = f"potions:{str(name).lower()}"
            signature_key = f"potions-sig:{str(name).lower()}:{safe_int(profit, 0)}:{safe_int(buy, 0)}:{safe_int(sell, 0)}"
            if profit >= value_threshold and self._discord_alert_try_acquire(cooldown_key, cooldown, now_ts):
                if not self._discord_alert_try_acquire(signature_key, 900, now_ts):
                    continue
                potion = next((p for p in POTIONS if p["name"] == name), None)
                ge_link_3 = self._item_page_url(item_name=f"{name}-3", target="live-web") if potion else ''
                ge_link_4 = self._item_page_url(item_name=f"{name}-4", target="live-web") if potion else ''
                title = f"🧪 Potion Alert: {name}"
                description = f"[GE (3)]({ge_link_3}) | [GE (4)]({ge_link_4})"
                color = 0x00FF00
                fields = [
                    {"name": "Volume (3, 4h)", "value": f"`{vol3_4h:,}` | Limit: 2,000", "inline": True},
                    {"name": "Volume (4, 4h)", "value": f"`{vol4_4h:,}` | Limit: 2,000", "inline": True},
                    {"name": "Max profit", "value": f"`{profit:,} gp`", "inline": True},
                    {"name": "Insta Buy (3)", "value": f"`{buy:,}`", "inline": True},
                    {"name": "Insta Sell (4)", "value": f"`{sell:,}`", "inline": True},
                    {"name": "Cost", "value": f"`{cost:,}`", "inline": True},
                    {"name": "Return", "value": f"`{ret:,}`", "inline": True},
                    {"name": ":clock1: Time", "value": f"`{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`", "inline": False},
                ]
                thumbnail_url = self._item_icon_url(safe_int(potion.get("id4"), 0)) if potion else ""
                self.discord_notifier.send_custom_message(title, description, color, fields, thumbnail_url=thumbnail_url, url=ge_link_4)
                self.last_potions_notifications[name] = now_ts

    def _render_potion_rows(self, active_rows: List[Tuple[Any, ...]], hidden_rows: List[Tuple[Any, ...]]) -> None:
        active_rows.sort(key=lambda x: x[1], reverse=True)
        hidden_rows.sort(key=lambda x: x[1], reverse=True)
        for row in active_rows + hidden_rows:
            trend_tag = "trend_side"
            if "Bull" in str(row[9]):
                trend_tag = "trend_bull"
            elif "Bear" in str(row[9]):
                trend_tag = "trend_bear"
            tags = [trend_tag]
            if "Show" in str(row[10]):
                tags.append("hidden")
            self.potions_tree.insert(
                "",
                "end",
                values=(
                    row[0], f"{row[1]:,}", f"{row[2]:.2f}%", f"{row[3]:,}", f"{row[4]:,}",
                    f"{row[5]:,}", f"{row[6]:,}", f"{row[7]:,}", f"{row[8]:,}", row[9], row[10],
                    *((row[11], f"{row[12]:,}", f"{row[13]:,}") if len(row) > 11 else ("", "", "")),
                ),
                tags=tuple(tags),
            )
        self.potions_tree.tag_configure("hidden", foreground="#888888")

    def run_potions(self):
        now_ts = time.time()
        self.potions_tree.delete(*self.potions_tree.get_children())
        self._setup_potions_tree_columns()
        ua = "RYUREXUltimateFlipper - Potions"
        latest = get_json("latest", ua).get("data", {})
        one_hour = get_json("1h", ua).get("data", {})
        six_hour = get_json("6h", ua).get("data", {})
        active_rows, hidden_rows = self._build_potion_rows(latest, one_hour, six_hour, now_ts)
        self._send_potion_notifications(active_rows)
        self._render_potion_rows(active_rows, hidden_rows)
        self.refresh_label_potions.config(text=f"Last refreshed: {dt.datetime.now().strftime('%H:%M:%S')}")

    def on_sapling_click(self, event):
        try:
            col = self.sapling_tree.identify_column(event.x)
            item = self.sapling_tree.identify_row(event.y)
            if not item: return
            values = self.sapling_tree.item(item, "values")
            tree_name = values[0]
            action = values[10]
            t = next((tt for tt in TREE_DATA if tt["name"] == tree_name), None)
            if col == "#4" and t:
                # Buy Seed: always use mapped name + " seed" if not already present
                base_seed = self.item_name_map.get(t["id_seed"], f"{tree_name} seed")
                if not base_seed.lower().endswith("seed"):
                    base_seed += " seed"
                webbrowser.open(self._item_page_url(item_name=base_seed, item_id=safe_int(t.get("id_seed"), 0)))
            elif col == "#5" and t:
                # Sell Sapling: always use mapped name + " sapling" if not already present
                base_sap = self.item_name_map.get(t["id_sap"], f"{tree_name} sapling")
                if not base_sap.lower().endswith("sapling"):
                    base_sap += " sapling"
                webbrowser.open(self._item_page_url(item_name=base_sap, item_id=safe_int(t.get("id_sap"), 0)))
            elif col == "#11":
                now = time.time()
                if action == "X":
                    self.hidden_trees[tree_name] = now + 14400
                elif action.startswith("Show"):
                    if tree_name in self.hidden_trees:
                        del self.hidden_trees[tree_name]
                self.run_sapling()
        except Exception as e:
            self.logger.exception("Error in on_sapling_click: %s", e)

    def _setup_sapling_tree_columns(self) -> None:
        cols = ("tree", "profit_after_tax", "roi", "seed", "sap", "cost", "return", "vol_seed", "vol_sap", "trend", "action")
        headers = ["Tree", "Profit (After Tax)", "ROI %", "Buy Seed", "Sell Sap", "Cost", "Return", "Vol Seed (4h)", "Vol Sap (4h)", "Trend", "Action"]
        widths = [120, 130, 70, 90, 90, 110, 110, 100, 100, 110, 90]
        self.sapling_tree["columns"] = cols
        for col, header, width in zip(cols, headers, widths):
            self.sapling_tree.heading(col, text=header)
            self.sapling_tree.column(col, width=width, anchor="center")
        self.sapling_tree.tag_configure("trend_bull", foreground=self._TREND_TAG_COLORS["trend_bull"])
        self.sapling_tree.tag_configure("trend_bear", foreground=self._TREND_TAG_COLORS["trend_bear"])
        self.sapling_tree.tag_configure("trend_side", foreground=self._TREND_TAG_COLORS["trend_side"])

    def _build_sapling_rows(
        self,
        latest: Dict[str, Any],
        one_hour: Dict[str, Any],
        six_hour: Dict[str, Any],
        now_ts: float,
    ) -> Tuple[List[Tuple[Any, ...]], List[Tuple[Any, ...]]]:
        active_rows: List[Tuple[Any, ...]] = []
        hidden_rows: List[Tuple[Any, ...]] = []
        blocked = {b["id"] for b in getattr(self, "blocklist", [])}
        plant_pot = 5354  # a sapling is a seed planted in a filled plant pot, so the pot is bought too

        def price(item_id: int, side: str, average: str) -> int:
            return safe_int((latest.get(str(item_id)) or {}).get(side)
                            or (one_hour.get(str(item_id)) or {}).get(average) or 0)

        pot = price(plant_pot, "low", "avgLowPrice")
        for tree in TREE_DATA:
            item_id = safe_int(tree.get("id_sap"), 0)
            if blocked & {tree["id_seed"], item_id, plant_pot}:
                continue
            buy = price(tree["id_seed"], "low", "avgLowPrice")
            sell = price(item_id, "high", "avgHighPrice")
            if buy <= 0 or sell <= 0 or pot <= 0:
                continue
            cost = (buy + pot) * 200
            ret = sell * 200
            tax = ge_tax(sell) * 200
            profit_after_tax = ret - tax - cost
            roi = profit_after_tax / cost * 100 if cost else 0
            vol_seed_6h = safe_int(six_hour.get(str(tree["id_seed"]), {}).get("lowPriceVolume", 0)) + safe_int(six_hour.get(str(tree["id_seed"]), {}).get("highPriceVolume", 0))
            vol_sap_6h = safe_int(six_hour.get(str(tree["id_sap"]), {}).get("lowPriceVolume", 0)) + safe_int(six_hour.get(str(tree["id_sap"]), {}).get("highPriceVolume", 0))
            vol_seed_4h = int(round(vol_seed_6h * (4.0 / 6.0)))
            vol_sap_4h = int(round(vol_sap_6h * (4.0 / 6.0)))

            trend_text, _trend_tag = self._compute_trend_label(item_id, latest, one_hour)
            if tree["name"] in self.hidden_trees and self.hidden_trees[tree["name"]] > now_ts:
                expiry_str = dt.datetime.fromtimestamp(self.hidden_trees[tree["name"]]).strftime("%H:%M:%S")
                hidden_rows.append((tree["name"], profit_after_tax, roi, buy, sell, cost, ret - tax, vol_seed_4h, vol_sap_4h, trend_text, f"Show (until {expiry_str})"))
            elif profit_after_tax >= self.min_sapling_profit:
                active_rows.append((tree["name"], profit_after_tax, roi, buy, sell, cost, ret - tax, vol_seed_4h, vol_sap_4h, trend_text, "X"))
        return active_rows, hidden_rows

    def _send_sapling_notifications(self, active_rows: List[Tuple[Any, ...]]) -> None:
        if not (self._discord_setting_enabled("notify_saplings_var", "notify_saplings") and self.discord_enabled and self.discord_webhook_url):
            return
        now_ts = time.time()
        cooldown = self._conversion_alert_cooldown_seconds()
        value_threshold = self._discord_threshold_value("saplings_value_entry", "saplings_value", 400000)
        if not hasattr(self, "last_tree_notifications"):
            self.last_tree_notifications = {}

        for row in active_rows:
            name = row[0]
            profit = row[1]
            buy = row[3]
            sell = row[4]
            cost = row[5]
            ret = row[6]
            vol_seed_4h = row[7]
            vol_sap_4h = row[8]
            cooldown_key = f"saplings:{str(name).lower()}"
            signature_key = f"saplings-sig:{str(name).lower()}:{safe_int(profit, 0)}:{safe_int(buy, 0)}:{safe_int(sell, 0)}"
            if profit >= value_threshold and self._discord_alert_try_acquire(cooldown_key, cooldown, now_ts):
                if not self._discord_alert_try_acquire(signature_key, 900, now_ts):
                    continue
                tree = next((tree for tree in TREE_DATA if tree["name"] == name), None)
                ge_link_seed = self._item_page_url(item_name=self.item_name_map.get(tree["id_seed"], name + " seed"), item_id=safe_int(tree.get("id_seed"), 0), target="live-web") if tree else ''
                ge_link_sap = self._item_page_url(item_name=self.item_name_map.get(tree["id_sap"], name + " sapling"), item_id=safe_int(tree.get("id_sap"), 0), target="live-web") if tree else ''
                title = f"🌳 Tree Alert: {name}"
                description = f"[GE (Seed)]({ge_link_seed}) | [GE (Sapling)]({ge_link_sap})"
                color = 0xFF9900
                fields = [
                    {"name": "Volume (Seed, 4h)", "value": f"`{vol_seed_4h:,}` | Limit: 200", "inline": True},
                    {"name": "Volume (Sapling, 4h)", "value": f"`{vol_sap_4h:,}` | Limit: 200", "inline": True},
                    {"name": "Max profit", "value": f"`{profit:,} gp`", "inline": True},
                    {"name": "Insta Buy (Seed)", "value": f"`{buy:,}`", "inline": True},
                    {"name": "Insta Sell (Sapling)", "value": f"`{sell:,}`", "inline": True},
                    {"name": "Cost", "value": f"`{cost:,}`", "inline": True},
                    {"name": "Return", "value": f"`{ret:,}`", "inline": True},
                    {"name": ":clock1: Time", "value": f"`{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`", "inline": False},
                ]
                thumbnail_url = self._item_icon_url(safe_int(tree.get("id_sap"), 0)) if tree else ""
                self.discord_notifier.send_custom_message(title, description, color, fields, thumbnail_url=thumbnail_url, url=ge_link_sap)
                self.last_tree_notifications[name] = now_ts

    def _render_sapling_rows(self, active_rows: List[Tuple[Any, ...]], hidden_rows: List[Tuple[Any, ...]]) -> None:
        active_rows.sort(key=lambda x: x[1], reverse=True)
        hidden_rows.sort(key=lambda x: x[1], reverse=True)
        for row in active_rows + hidden_rows:
            trend_tag = "trend_side"
            if "Bull" in str(row[9]):
                trend_tag = "trend_bull"
            elif "Bear" in str(row[9]):
                trend_tag = "trend_bear"
            tags = [trend_tag]
            if "Show" in str(row[10]):
                tags.append("hidden")
            self.sapling_tree.insert(
                "",
                "end",
                values=(
                    row[0], f"{row[1]:,}", f"{row[2]:.2f}%", f"{row[3]:,}", f"{row[4]:,}",
                    f"{row[5]:,}", f"{row[6]:,}", f"{row[7]:,}", f"{row[8]:,}", row[9], row[10],
                ),
                tags=tuple(tags),
            )
        self.sapling_tree.tag_configure("hidden", foreground="#888888")

    def _compute_trend_label(
        self,
        item_id: int,
        latest_data: Dict[str, Any],
        one_hour_data: Dict[str, Any],
    ) -> Tuple[str, str]:
        latest = latest_data.get(str(item_id), {})
        one_hour = one_hour_data.get(str(item_id), {})
        latest_low = safe_int(latest.get("low"), 0)
        latest_high = safe_int(latest.get("high"), 0)
        avg_low = safe_int(one_hour.get("avgLowPrice"), 0)
        avg_high = safe_int(one_hour.get("avgHighPrice"), 0)
        if latest_low <= 0 or latest_high <= 0 or avg_low <= 0 or avg_high <= 0:
            return "🟡 Sideways", "trend_side"

        latest_mid = (latest_low + latest_high) / 2
        avg_mid = (avg_low + avg_high) / 2
        if avg_mid <= 0:
            return "🟡 Sideways", "trend_side"

        change_pct = ((latest_mid - avg_mid) / avg_mid) * 100
        if change_pct >= 1.0:
            return "🟢 Bullish", "trend_bull"
        if change_pct <= -1.0:
            return "🔴 Bearish", "trend_bear"
        return "🟡 Sideways", "trend_side"

    def _trend_tag_from_text(self, trend_value: Any) -> str:
        trend = str(trend_value or "").lower()
        if "bull" in trend:
            return "trend_bull"
        if "bear" in trend:
            return "trend_bear"
        if "side" in trend:
            return "trend_side"
        return "trend_none"

    def _configure_trend_tags(self, tree: ttk.Treeview) -> None:
        self._apply_trend_tags(tree)

    def run_sapling(self):
        now_ts = time.time()
        self.sapling_tree.delete(*self.sapling_tree.get_children())
        self._setup_sapling_tree_columns()
        ua = "RYUREXUltimateFlipper - Saplings"
        latest = get_json("latest", ua).get("data", {})
        one_hour = get_json("1h", ua).get("data", {})
        six_hour = get_json("6h", ua).get("data", {})
        active_rows, hidden_rows = self._build_sapling_rows(latest, one_hour, six_hour, now_ts)
        self._send_sapling_notifications(active_rows)
        self._render_sapling_rows(active_rows, hidden_rows)
        self.refresh_label_sapling.config(text=f"Last refreshed: {dt.datetime.now().strftime('%H:%M:%S')}")

    def toggle_potions_auto(self):
        if self.auto_potions.get():
            self.auto_refresh_potions()
        else:
            if hasattr(self, "job_potions"):
                self.root.after_cancel(self.job_potions)

    def auto_refresh_potions(self):
        if not self.auto_potions.get(): return
        self.run_potions()
        try:
            sec = max(30, int(self.interval_potions.get() or "60"))
        except Exception:
            sec = 60
        self.job_potions = self.root.after(sec * 1000, self.auto_refresh_potions)

    def toggle_sapling_auto(self):
        if self.auto_sapling.get():
            self.auto_refresh_sapling()
        else:
            if hasattr(self, "job_sapling"):
                self.root.after_cancel(self.job_sapling)

    def auto_refresh_sapling(self):
        if not self.auto_sapling.get(): return
        self.run_sapling()
        try:
            sec = max(30, int(self.interval_sapling.get() or "60"))
        except Exception:
            sec = 60
        self.job_sapling = self.root.after(sec * 1000, self.auto_refresh_sapling)

    def _normalize_list(self, values: List[float]) -> List[float]:
        if not values:
            return []
        lo = min(values)
        hi = max(values)
        if hi <= lo:
            return [0.0 for _ in values]
        return [(v - lo) / (hi - lo) for v in values]

    def _mi_confidence_weight(self, confidence: str) -> float:
        conf = (confidence or "").strip().upper()
        if conf == "HIGH":
            return 1.0
        if conf == "MEDIUM":
            return 0.6
        if conf == "LOW":
            return 0.3
        return 0.2

    def _build_market_intel_bias_map(self) -> Dict[int, float]:
        bias_map: Dict[int, float] = {}
        if not getattr(self, "conn", None):
            return bias_map
        try:
            cur = self.conn.cursor()
            cur.execute(
                """
                    SELECT item_id, direction, confidence, entry_price, current_price, target_price
                    FROM investment_signals
                """
            )
            rows = cur.fetchall()
            for item_id, direction, confidence, entry_price, current_price, target_price in rows:
                if not item_id:
                    continue
                weight = self._mi_confidence_weight(str(confidence))
                direction_s = str(direction or "").upper()
                entry = safe_int(entry_price, 0)
                current = safe_int(current_price, 0)
                target = safe_int(target_price, 0)

                progress = 0.0
                if direction_s == "UP" and entry > 0 and target > entry and current > 0:
                    progress = (current - entry) / max(1, target - entry)
                elif direction_s == "DOWN" and entry > 0 and target > 0 and target < entry and current > 0:
                    progress = (entry - current) / max(1, entry - target)
                progress = max(0.0, min(1.5, progress))

                headroom = max(0.0, 1.0 - min(progress, 1.0))
                signed_bias = weight * headroom
                if direction_s == "DOWN":
                    signed_bias = -signed_bias
                bias_map[item_id] = bias_map.get(item_id, 0.0) + signed_bias

            for iid in list(bias_map.keys()):
                bias_map[iid] = max(-2.0, min(2.0, bias_map[iid]))
        except Exception:
            self.logger.exception("Failed to build Market Intel bias map")
        return bias_map

    def _compute_unified_opportunities(self, top_n: int = 100) -> List[Dict[str, Any]]:
        ua = "RYUREXUltimateFlipper - UnifiedSignals"
        latest_raw = get_json("latest", ua).get("data", {})
        one_hour_raw = get_json("1h", ua).get("data", {})
        six_hour_raw = get_json("6h", ua).get("data", {})
        day_raw = get_json("24h", ua).get("data", {})

        blocked = {b["id"] for b in self.blocklist}
        mi_bias_map = self._build_market_intel_bias_map()
        now_ts = int(time.time())
        alpha = safe_float(self.dip_alpha.get(), 1.02) if hasattr(self, "dip_alpha") else 1.02
        min_daily_volume = max(1000, safe_int(self.config.get("min_vol", "20000"), 20000))

        rows: List[Dict[str, Any]] = []
        for item in self.mapping:
            try:
                iid = safe_int(item.get("id"), 0)
                if iid <= 0 or iid in blocked:
                    continue

                sid = str(iid)
                latest = latest_raw.get(sid, {})
                one_h = one_hour_raw.get(sid, {})
                six_h = six_hour_raw.get(sid, {})
                day = day_raw.get(sid, {})

                low = safe_int(latest.get("low") or 0)
                high = safe_int(latest.get("high") or 0)
                if low <= 0 or high <= 0:
                    continue

                margin = high - low - resale_cost(high, item.get("name"))
                if margin <= 0:
                    continue

                low_vol_24 = safe_int(day.get("lowPriceVolume") or 0)
                high_vol_24 = safe_int(day.get("highPriceVolume") or 0)
                daily_volume = low_vol_24 + high_vol_24
                if daily_volume <= 0:
                    low_vol_6 = safe_int(six_h.get("lowPriceVolume") or 0)
                    high_vol_6 = safe_int(six_h.get("highPriceVolume") or 0)
                    daily_volume = (low_vol_6 + high_vol_6) * 4
                    low_vol_24 = max(low_vol_24, low_vol_6 * 4)
                    high_vol_24 = max(high_vol_24, high_vol_6 * 4)
                if daily_volume < min_daily_volume:
                    continue

                ge_limit = safe_int(item.get("limit"), 0)
                min_side_volume = min(low_vol_24, high_vol_24)
                slot_qty = min(ge_limit, min_side_volume) if ge_limit > 0 else min_side_volume
                if slot_qty <= 0:
                    slot_qty = min_side_volume

                pot_profit_k = (margin * slot_qty) / 1000.0 if slot_qty > 0 else 0.0
                roi_pct = (margin / low * 100.0) if low > 0 else 0.0
                pct_sold = (low_vol_24 / max(1, daily_volume) * 100.0)

                hourly_low = safe_int(one_h.get("avgLowPrice") or 0)
                hourly_high = safe_int(one_h.get("avgHighPrice") or 0)
                dip_strength = 0.0
                dump_strength = 0.0
                if hourly_low > 0 and low > 0:
                    dip_strength = max(0.0, (hourly_low / max(1.0, low * alpha)) - 1.0)
                if hourly_high > 0 and high > 0:
                    dump_strength = max(0.0, (hourly_high - high) / hourly_high)

                high_time = safe_int(latest.get("highTime") or 0)
                low_time = safe_int(latest.get("lowTime") or 0)
                last_trade_ts = max(high_time, low_time)
                hours_ago = ((now_ts - last_trade_ts) / 3600.0) if last_trade_ts > 0 else 999.0
                hours_ago = max(0.0, hours_ago)

                rows.append({
                    "iid": iid,
                    "name": item.get("name", f"Item {iid}"),
                    "buy_now": low,
                    "sell_now": high,
                    "margin": margin,
                    "roi_pct": roi_pct,
                    "pot_profit_k": pot_profit_k,
                    "pct_sold": pct_sold,
                    "daily_volume": daily_volume,
                    "hours_ago": hours_ago,
                    "dip_strength": dip_strength,
                    "dump_strength": dump_strength,
                    "mi_bias": mi_bias_map.get(iid, 0.0),
                    "ge_limit": ge_limit,
                })
            except Exception:
                continue

        if not rows:
            return []

        n_profit = self._normalize_list([float(r["pot_profit_k"]) for r in rows])
        n_sold = self._normalize_list([float(r["pct_sold"]) for r in rows])
        n_roi = self._normalize_list([float(r["roi_pct"]) for r in rows])
        n_vol = self._normalize_list([float(r["daily_volume"]) for r in rows])
        n_dip = self._normalize_list([float(r["dip_strength"]) for r in rows])
        n_dump = self._normalize_list([float(r["dump_strength"]) for r in rows])
        n_stale = self._normalize_list([float(r["hours_ago"]) for r in rows])
        n_mi = self._normalize_list([float(r["mi_bias"]) for r in rows])

        w0 = safe_float(self.signal_w0.get(), 0.94)
        w1 = safe_float(self.signal_w1.get(), 0.03)
        w2 = safe_float(self.signal_w2.get(), 0.01)
        w3 = safe_float(self.signal_w3.get(), 0.02)
        uw_dip = max(0.0, safe_float(self.unified_w_dip.get(), 0.35))
        uw_snipe = max(0.0, safe_float(self.unified_w_snipe.get(), 0.25))
        uw_mi = max(0.0, safe_float(self.unified_w_mi.get(), 0.20))
        analytics_weight = 1.0
        unified_total_weight = analytics_weight + uw_dip + uw_snipe + uw_mi

        for i, row in enumerate(rows):
            analytics_signal = (w0 * n_profit[i]) + (w1 * n_sold[i]) + (w2 * n_roi[i]) + (w3 * n_vol[i])
            dip_dump_signal = max(n_dip[i], n_dump[i])
            unified_score = (
                (analytics_weight * analytics_signal)
                + (uw_dip * dip_dump_signal)
                + (uw_snipe * n_stale[i])
                + (uw_mi * n_mi[i])
            ) / max(1e-9, unified_total_weight)
            row["analytics_signal"] = analytics_signal
            row["unified_score"] = unified_score
            row["suggest_buy_alert"] = max(1, int(row["buy_now"] * 0.98))
            row["suggest_sell_alert"] = int(row["sell_now"] * 1.02)

        rows.sort(key=lambda r: r.get("unified_score", 0.0), reverse=True)
        return rows[:max(1, top_n)]

    def _get_unified_opportunities(self, top_n: int = 100, force_refresh: bool = False) -> List[Dict[str, Any]]:
        now = time.time()
        cache_fresh = (now - self._unified_cache_ts) < 180
        if (not force_refresh) and cache_fresh and self._unified_cache:
            return self._unified_cache[:max(1, top_n)]
        rows = self._compute_unified_opportunities(top_n=max(top_n, 100))
        self._unified_cache = rows
        self._unified_cache_ts = now
        return rows[:max(1, top_n)]

    def run_add_unified_favorites(self):
        target_n = max(1, safe_int(self.unified_fav_n.get(), 8))

        def _bg() -> None:
            try:
                rows = self._get_unified_opportunities(top_n=max(40, target_n * 4), force_refresh=True)
                self.root.after(0, lambda r=rows: self._apply_unified_favorites(r, target_n))
            except Exception as e:
                self.logger.exception("Failed to add unified favorites: %s", e)
                self.root.after(0, lambda m=str(e): messagebox.showerror("Favorites", f"Failed to add top picks: {m}"))

        threading.Thread(target=_bg, daemon=True).start()

    def _apply_unified_favorites(self, rows: List[Dict[str, Any]], target_n: int) -> None:
        added_names: List[str] = []
        for row in rows:
            iid = safe_int(row.get("iid"), 0)
            if iid <= 0 or iid in self.favorites:
                continue
            self.favorites.append(iid)
            added_names.append(str(row.get("name", f"Item {iid}")))
            if len(added_names) >= target_n:
                break

        self.refresh_favorites()
        self.save_config()
        if not added_names:
            messagebox.showinfo("Favorites", "No new top picks were available (already in favorites or filtered out).")
            return
        preview = ", ".join(added_names[:5])
        extra = f" (+{len(added_names) - 5} more)" if len(added_names) > 5 else ""
        messagebox.showinfo("Favorites", f"Added {len(added_names)} top pick(s): {preview}{extra}")

    def run_seed_unified_alerts(self):
        target_n = max(1, safe_int(self.unified_alert_n.get(), 8))

        def _bg() -> None:
            try:
                rows = self._get_unified_opportunities(top_n=max(40, target_n * 4), force_refresh=True)
                self.root.after(0, lambda r=rows: self._apply_unified_alerts(r, target_n))
            except Exception as e:
                self.logger.exception("Failed to seed unified alerts: %s", e)
                self.root.after(0, lambda m=str(e): messagebox.showerror("Alerter", f"Failed to seed alerts: {m}"))

        threading.Thread(target=_bg, daemon=True).start()

    def _apply_unified_alerts(self, rows: List[Dict[str, Any]], target_n: int) -> None:
        existing_ids = {safe_int(a.get("id"), 0) for a in self.alerts}
        added = 0
        for row in rows:
            iid = safe_int(row.get("iid"), 0)
            if iid <= 0 or iid in existing_ids:
                continue

            buy_alert = safe_int(row.get("suggest_buy_alert"), 0)
            sell_alert = safe_int(row.get("suggest_sell_alert"), 0)
            if buy_alert <= 0 and sell_alert <= 0:
                continue

            self.alerts.append({
                "id": iid,
                "name": str(row.get("name", f"Item {iid}")),
                "buy_alert": buy_alert if buy_alert > 0 else None,
                "sell_alert": sell_alert if sell_alert > 0 else None,
                "volume_spike": False,
                "notify_once": True,
                "hits": 0,
                "notified": False,
            })
            existing_ids.add(iid)
            added += 1
            if added >= target_n:
                break

        self.display_alerts()
        self.save_config()
        if added == 0:
            messagebox.showinfo("Alerter", "No new alerts were added (existing alerts already cover top picks).")
            return
        messagebox.showinfo("Alerter", f"Added {added} alert(s) from combined signals.")

    def _item_icon_url(self, item_id: int) -> str:
        if item_id <= 0:
            return ""
        return f"https://ryurexflipper.bond/icons/item/{item_id}.png"

    def _signal_alert_key(self, kind: str, item_id: int) -> str:
        return f"{kind}:{item_id}"

    def _signal_alert_cooldown_seconds(self) -> int:
        return max(300, safe_int(self.signal_alert_cooldown_min.get(), 30) * 60)

    def _signal_alert_allowed(self, key: str, now_ts: float) -> bool:
        with self._signal_alert_lock:
            last_ts = self._signal_alert_last_sent.get(key, 0.0)
            return (now_ts - last_ts) >= self._signal_alert_cooldown_seconds()

    def _record_signal_alert_sent(self, key: str, now_ts: float) -> None:
        with self._signal_alert_lock:
            self._signal_alert_last_sent[key] = now_ts

    def _signal_alert_try_acquire(self, key: str, now_ts: float) -> bool:
        cooldown = self._signal_alert_cooldown_seconds()
        with self._signal_alert_lock:
            last_ts = self._signal_alert_last_sent.get(key, 0.0)
            if (now_ts - last_ts) < cooldown:
                return False
            self._signal_alert_last_sent[key] = now_ts
            return True

    def _discord_alert_try_acquire(self, key: str, cooldown_sec: int, now_ts: Optional[float] = None) -> bool:
        ts = now_ts if now_ts is not None else time.time()
        with self._discord_alert_lock:
            last_ts = safe_float(self._discord_alert_last_sent.get(key, 0.0), 0.0)
            if (ts - last_ts) < max(1, cooldown_sec):
                return False
            self._discord_alert_last_sent[key] = ts
            return True

    def _discord_setting_enabled(self, var_attr: str, value_attr: str, default: bool = False) -> bool:
        if hasattr(self, var_attr):
            try:
                return bool(getattr(self, var_attr).get())
            except Exception as _discord_flag_exc:
                self.logger.debug("Failed reading Discord setting '%s': %s", var_attr, _discord_flag_exc)
        return bool(getattr(self, value_attr, default))

    def _discord_threshold_value(self, entry_attr: str, value_attr: str, default: int, *, multiplier: int = 1000) -> int:
        fallback = safe_int(getattr(self, value_attr, default), default)
        if hasattr(self, entry_attr):
            widget = getattr(self, entry_attr)
            raw_default = fallback if multiplier == 1 else max(0, fallback // multiplier)
            raw_value = safe_int(widget.get(), raw_default)
            if multiplier == 1:
                return max(0, raw_value)
            return max(0, raw_value * multiplier)
        return max(0, fallback)

    def _conversion_alert_cooldown_seconds(self) -> int:
        cooldown_min = safe_int(getattr(self, "conversion_alert_cooldown", 30), 30)
        if hasattr(self, "conversion_alert_cooldown_entry"):
            cooldown_min = safe_int(self.conversion_alert_cooldown_entry.get(), cooldown_min)
        return max(300, cooldown_min * 60)

    def _send_unified_discord_alert(self, kind: str, row: Dict[str, Any]) -> None:
        if not (self.discord_enabled and self.discord_webhook_url):
            return
        item_id = safe_int(row.get("iid"), 0)
        item_name = str(row.get("name", f"Item {item_id}"))
        ge_url = self._item_page_url(item_name=item_name, item_id=item_id, prefer_remote=True)

        kind_upper = kind.upper()
        title = f"🔔 {kind_upper} Alert — {item_name}"
        color = 0x00C853
        mention_content = ""
        fields = []
        if kind_upper == "DUMP":
            color = 0xFF7043
            title = f"📉 Dump Alert: {item_name}"
            dump_channel_id = str(getattr(self, "dump_alert_channel_id", "") or "").strip()
            if dump_channel_id.isdigit():
                mention_content = f"<#{dump_channel_id}>"
            buy_now = safe_int(row.get("buy_now"), 0)
            sell_now = safe_int(row.get("sell_now"), 0)
            if sell_now <= 0:
                sell_now = safe_int(row.get("pred_sell"), 0)
            buy_amount = safe_int(row.get("buy_amount"), 0)
            est_profit = safe_int(row.get("est_profit_gp"), 0)
            cost_gp = max(0, buy_now * max(0, buy_amount))
            ret_gp = max(0, cost_gp + est_profit)
            trend_text = "🟢 Bullish" if safe_float(row.get("roi_pct"), 0.0) >= 3.0 else "🟡 Neutral"
            fields = [
                {"name": "GE", "value": item_name, "inline": True},
                {"name": "Volume (24h)", "value": f"`{safe_int(row.get('daily_volume'), 0):,}` | Limit: `{safe_int(row.get('limit'), 0):,}`", "inline": True},
                {"name": "Max profit", "value": f"`{est_profit:,} gp`", "inline": True},
                {"name": "ROI", "value": f"`{safe_float(row.get('roi_pct'), 0.0):.2f}%`", "inline": True},
                {"name": "Insta Buy", "value": f"`{buy_now:,}`", "inline": True},
                {"name": "Insta Sell", "value": f"`{sell_now:,}`", "inline": True},
                {"name": "Cost", "value": f"`{cost_gp:,}`", "inline": True},
                {"name": "Return", "value": f"`{ret_gp:,}`", "inline": True},
                {"name": ":clock1: Time", "value": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "inline": False},
                {"name": "Trend", "value": trend_text, "inline": True},
            ]
        elif kind_upper == "SNIPE":
            color = 0x29B6F6
        else:
            fields = [
                {"name": "Unified Score", "value": f"{safe_float(row.get('unified_score'), 0.0):.3f}", "inline": True},
                {"name": "ROI %", "value": f"{safe_float(row.get('roi_pct'), 0.0):.2f}%", "inline": True},
                {"name": "Potential Profit", "value": f"{safe_float(row.get('pot_profit_k'), 0.0):,.1f}k gp", "inline": True},
                {"name": "Buy / Sell", "value": f"{safe_int(row.get('buy_now'), 0):,} / {safe_int(row.get('sell_now'), 0):,}", "inline": True},
                {"name": "Daily Volume", "value": f"{safe_int(row.get('daily_volume'), 0):,}", "inline": True},
                {"name": "Stale (hours)", "value": f"{safe_float(row.get('hours_ago'), 0.0):.1f}", "inline": True},
                {"name": "Signal Mix", "value": f"A:{safe_float(row.get('analytics_signal'), 0.0):.2f}  D:{safe_float(row.get('dip_strength'), 0.0):.2f}  Dump:{safe_float(row.get('dump_strength'), 0.0):.2f}", "inline": False},
            ]

        self.discord_notifier.send_custom_message(
            title=title,
            description=f"[Open Item Page]({ge_url})",
            color=color,
            fields=fields,
            thumbnail_url=self._item_icon_url(item_id),
            url=ge_url,
            content=mention_content,
        )

    def _classify_unified_signal_alerts(self, rows: List[Dict[str, Any]]) -> List[Tuple[str, Dict[str, Any]]]:
        min_score = safe_float(self.signal_alert_min_score.get(), 0.72)
        out: List[Tuple[str, Dict[str, Any]]] = []
        for row in rows:
            score = safe_float(row.get("unified_score"), 0.0)
            if score < min_score:
                continue

            if self.signal_alert_flip_enabled.get():
                if safe_float(row.get("analytics_signal"), 0.0) >= 0.65 and safe_float(row.get("roi_pct"), 0.0) >= 3.0:
                    out.append(("flip", row))
            if self.signal_alert_snipe_enabled.get():
                if safe_float(row.get("hours_ago"), 0.0) >= 6.0 and safe_float(row.get("roi_pct"), 0.0) >= 2.0:
                    out.append(("snipe", row))
            if self.signal_alert_dump_enabled.get():
                if safe_float(row.get("dump_strength"), 0.0) >= 0.03 and safe_float(row.get("mi_bias"), 0.0) < 0.0:
                    out.append(("dump", row))
        return out

    def _run_unified_signal_alert_scan(self) -> int:
        try:
            rows = self._get_unified_opportunities(top_n=40, force_refresh=False)
            raw_candidates = self._classify_unified_signal_alerts(rows)
            if not raw_candidates:
                return 0

            priority = {"dump": 3, "snipe": 2, "flip": 1}
            candidates_by_item: Dict[int, Tuple[str, Dict[str, Any]]] = {}
            for kind, row in raw_candidates:
                item_id = safe_int(row.get("iid"), 0)
                if item_id <= 0:
                    continue
                current = candidates_by_item.get(item_id)
                if current is None or priority.get(kind, 0) > priority.get(current[0], 0):
                    candidates_by_item[item_id] = (kind, row)

            candidates = list(candidates_by_item.values())
            if not candidates:
                return 0

            now_ts = time.time()
            sent = 0
            for kind, row in candidates:
                item_id = safe_int(row.get("iid"), 0)
                key = self._signal_alert_key(kind, item_id)
                if item_id <= 0 or not self._signal_alert_try_acquire(key, now_ts):
                    continue
                sig_parts = (
                    kind,
                    item_id,
                    round(safe_float(row.get("unified_score"), 0.0), 3),
                    round(safe_float(row.get("roi_pct"), 0.0), 2),
                    round(safe_float(row.get("hours_ago"), 0.0), 1),
                )
                sig_key = f"unified-sig:{'|'.join(map(str, sig_parts))}"
                if not self._discord_alert_try_acquire(sig_key, 900, now_ts):
                    continue
                self._send_unified_discord_alert(kind, row)
                sent += 1

            if sent > 0:
                self.play_notification()
            return sent
        except Exception:
            self.logger.exception("Unified signal alert scan failed")
            return 0

    def setup_favorites_tab(self):
        container = ttk.Frame(self.favorites_frame)
        container.pack(fill="both", expand=True, padx=20, pady=20)
        top = ttk.Frame(container)
        top.pack(fill="x", pady=(0,10))
        ttk.Button(top, text="Refresh Favorites", command=self.refresh_favorites).pack(side="left", padx=5)
        ttk.Label(top, text="Top Picks:").pack(side="left", padx=(14, 4))
        ttk.Spinbox(top, from_=1, to=50, increment=1,
                    textvariable=self.unified_fav_n, width=4).pack(side="left")
        ttk.Button(top, text="Add Top Picks", command=self.run_add_unified_favorites).pack(side="left", padx=5)
        auto_frame = ttk.Frame(top)
        auto_frame.pack(side="left", padx=20)
        self.auto_fav = tk.BooleanVar(value=True)
        ttk.Checkbutton(auto_frame, text="Auto-refresh every", variable=self.auto_fav, command=self.toggle_fav_auto).pack(side="left")
        self.interval_fav = ttk.Entry(auto_frame, width=6)
        self.interval_fav.pack(side="left", padx=5)
        self.interval_fav.insert(0, "60")
        ttk.Label(auto_frame, text="seconds").pack(side="left")

        timestep_frame = ttk.Frame(top)
        timestep_frame.pack(side="left", padx=20)
        ttk.Label(timestep_frame, text="Chart Timestep:").pack(side="left")
        self.timestep_combo = ttk.Combobox(timestep_frame, textvariable=self.timestep_var,
                                         values=["5m", "1h", "6h", "24h", "1wk", "1mo", "3mo", "1y"], state="readonly", width=8)
        self.timestep_combo.pack(side="left", padx=5)
        self.timestep_var.set("6h")

        add_search_frame = ttk.Frame(container)
        add_search_frame.pack(fill="x", pady=(10,5))
        ttk.Label(add_search_frame, text="Search to Add:").pack(side="left")
        ttk.Entry(add_search_frame, textvariable=self.fav_add_search_var, width=50).pack(side="left", fill="x", expand=True, padx=5)
        self.fav_add_search_var.trace_add("write", self.update_fav_add_list)
        self.fav_add_listbox = tk.Listbox(container, height=8, bg=self.colors["button_bg"], fg=self.colors["foreground"])
        self._style_listbox(self.fav_add_listbox)
        self.fav_add_listbox.pack(fill="x", pady=(0,10))
        self.fav_add_listbox.bind("<Double-1>", self.add_from_fav_list)

        search_fav_frame = ttk.Frame(container)
        search_fav_frame.pack(fill="x", pady=(0,5))
        ttk.Label(search_fav_frame, text="Search Favorites:").pack(side="left")
        self.fav_search_entry = ttk.Entry(search_fav_frame, textvariable=self.fav_search_var, width=50)
        self.fav_search_entry.pack(side="left", fill="x", expand=True, padx=5)
        self.fav_search_var.trace_add("write", self.apply_fav_filters)

        self.fav_tree = ttk.Treeview(container, show="headings", height=20)
        self.fav_tree.pack(fill="both", expand=True)
        cols = ("item","buy","sell","profit_after_tax","roi","vol","last_traded","trend","chart","remove")
        self.fav_tree["columns"] = cols
        headers = ["Item","Buy","Sell","Profit (After Tax)","ROI %","Volume","Last Traded","Trend","Chart","Remove"]
        widths = [280,100,100,120,80,100,110,100,80,80]
        for i, (col, h, w) in enumerate(zip(cols, headers, widths)):
            self.fav_tree.heading(col, text=h)
            self.fav_tree.column(col, width=w, anchor="center" if col != "item" else "w")

        # Add filter buttons for each column (except chart/remove) — below the tree with top margin
        filter_frame = ttk.Frame(container)
        filter_frame.pack(fill="x", pady=(10, 5))
        fav_filter_cols = ["item", "buy", "sell", "profit_after_tax", "roi", "vol"]
        for col in fav_filter_cols:
            btn = ttk.Button(filter_frame, text=f"Filter {col.replace('_after_tax','').capitalize()}",
                             command=lambda c=col: self.open_fav_filter_dialog(c))
            btn.pack(side="left", padx=2)
        ttk.Button(filter_frame, text="Clear All Filters",
                   command=self.clear_fav_filters).pack(side="right", padx=2)

        # Enable sorting by clicking column headers
        self.fav_tree.bind("<Button-1>", self.on_fav_heading_click)

        self.fav_filter_label = ttk.Label(container, text="", foreground="#2ecc71")
        self.fav_filter_label.pack(pady=2)
        self.fav_tree.bind("<Button-1>", self.on_fav_click)
        self.fav_tree.bind("<ButtonRelease-1>", self.on_fav_heading_click)
        self.fav_tree.bind("<Button-3>", self.show_fav_menu)

        self.refresh_favorites()

    def update_fav_add_list(self, *_):
        query = self.fav_add_search_var.get().lower()
        self.fav_add_listbox.delete(0, tk.END)
        for item in self.mapping:
            item_id = item["id"]
            name = item["name"]
            if query in name.lower() and item_id not in self.favorites:
                self.fav_add_listbox.insert(tk.END, f'{name} (ID: {item_id})')

    def add_from_fav_list(self, event):
        sel = self.fav_add_listbox.curselection()
        if not sel: return
        text = self.fav_add_listbox.get(sel[0])
        name = text.split(" (ID: ")[0]
        item_id = int(text.split(" (ID: ")[1][:-1])
        self.add_to_favorites(item_id, name)

    def on_fav_heading_click(self, event):
        region = self.fav_tree.identify_region(event.x, event.y)
        if region != "heading": return
        col = self.fav_tree.identify_column(event.x)
        col_map = {
            "#1": "name", "#2": "buy", "#3": "sell", "#4": "profit", "#5": "roi", "#6": "vol", "#8": "trend"
        }
        sort_key = col_map.get(col)
        if not sort_key:
            return
        reverse = getattr(self, f"fav_{sort_key}_reverse", False)
        def sort_value(r):
            if sort_key == "name":
                v = r.get(sort_key, "")
                return v.lower() if isinstance(v, str) else str(v)
            else:
                v = r.get(sort_key, 0)
                try:
                    return float(v)
                except Exception:
                    return 0
        self.fav_all_results.sort(key=sort_value, reverse=not reverse)
        self.apply_fav_filters()
        setattr(self, f"fav_{sort_key}_reverse", not reverse)

    def show_fav_menu(self, event):
        item = self.fav_tree.identify_row(event.y)
        if not item: return
        col = self.fav_tree.identify_column(event.x)
        col_name = self.get_fav_col_name(col)
        menu = tk.Menu(self.root, tearoff=0)
        self._style_menu(menu)
        if col_name:
            menu.add_command(label=f"Filter {col_name.capitalize()}", command=lambda c=col_name: self.open_fav_filter_dialog(c))
        menu.add_separator()
        item_id = self._fav_row_item_id(item)
        values = self.fav_tree.item(item, "values")
        item_name = str(values[0]) if values else ""
        menu.add_command(label="Open in RuneLite plugin (faster with GE open)", command=lambda i=item_id, n=item_name: self.send_item_to_plugin(i, n))
        menu.add_command(label="View Chart", command=lambda i=item_id: threading.Thread(target=self.show_margin_chart, args=(i,), daemon=True).start())
        menu.add_command(label="Add to Market Intel…", command=lambda i=item_id, n=item_name: self._open_market_intel_add_dialog(i, n))
        menu.add_command(label="Remove", command=lambda: self.remove_fav(item))
        menu.add_command(label="Clear All Filters", command=self.clear_fav_filters)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def get_fav_col_name(self, col):
        col_map = {
            "#1": "item", "#2": "buy", "#3": "sell", "#4": "profit_after_tax", "#5": "roi", "#6": "vol", "#8": "trend",
        }
        return col_map.get(col, None)

    def open_fav_filter_dialog(self, col: str):
        if col == "item":
            label_min = "Min Length:"
            label_max = "Max Length:"
        else:
            label_min = "Min:"
            label_max = "Max:"
        dialog = tk.Toplevel(self.root)
        dialog.title(f"Filter {col.capitalize()}")
        ttk.Label(dialog, text=label_min).pack(padx=10, pady=5)
        min_entry = ttk.Entry(dialog)
        min_entry.pack()
        ttk.Label(dialog, text=label_max).pack(padx=10, pady=5)
        max_entry = ttk.Entry(dialog)
        max_entry.pack()
        if col in self.fav_column_filters:
            min_val, max_val = self.fav_column_filters[col]
            if min_val is not None:
                min_entry.insert(0, str(min_val))
            if max_val is not None:
                max_entry.insert(0, str(max_val))
        def apply():
            min_val = safe_float(min_entry.get()) if col == "roi" else safe_int(min_entry.get()) if min_entry.get().strip() else None
            max_val = safe_float(max_entry.get()) if col == "roi" else safe_int(max_entry.get()) if max_entry.get().strip() else None
            if min_val is None and max_val is None:
                self.fav_column_filters.pop(col, None)
            else:
                self.fav_column_filters[col] = (min_val, max_val)
            self.update_fav_filter_label()
            self.apply_fav_filters()
            dialog.destroy()
        ttk.Button(dialog, text="Apply", command=apply).pack(pady=5)
        ttk.Button(dialog, text="Clear", command=lambda: (self.fav_column_filters.pop(col, None), self.update_filter_label(), self.apply_fav_filters(), dialog.destroy())).pack(pady=5)

    def clear_fav_filters(self):
        self.fav_column_filters = {}
        self.fav_search_var.set("")
        self.update_fav_filter_label()
        self.apply_fav_filters()

    def update_fav_filter_label(self):
        count = len(self.fav_column_filters)
        self.fav_filter_label.config(text=f"Active Filters: {count}" if count else "")

    def _apply_fav_search_filter(self, results: List[Dict[str, Any]], query: str) -> List[Dict[str, Any]]:
        if not query:
            return results
        q = query.lower()
        return [r for r in results if q in r["name"].lower()]

    def _apply_fav_column_filter(
        self,
        results: List[Dict[str, Any]],
        col: str,
        min_val: Optional[Union[int, float]],
        max_val: Optional[Union[int, float]],
    ) -> List[Dict[str, Any]]:
        if col == "item":
            if min_val is not None:
                results = [r for r in results if len(r["name"]) >= min_val]
            if max_val is not None:
                results = [r for r in results if len(r["name"]) <= max_val]
            return results
        if col == "buy":
            return [
                r for r in results
                if (min_val is None or r["buy"] >= min_val)
                and (max_val is None or r["buy"] <= max_val)
            ]
        if col == "sell":
            return [
                r for r in results
                if (min_val is None or r["sell"] >= min_val)
                and (max_val is None or r["sell"] <= max_val)
            ]
        if col == "profit_after_tax":
            return [
                r for r in results
                if (min_val is None or r["profit"] >= min_val)
                and (max_val is None or r["profit"] <= max_val)
            ]
        if col == "roi":
            return [
                r for r in results
                if (min_val is None or r["roi"] >= min_val)
                and (max_val is None or r["roi"] <= max_val)
            ]
        if col == "vol":
            return [
                r for r in results
                if (min_val is None or r["vol"] >= min_val)
                and (max_val is None or r["vol"] <= max_val)
            ]
        return results

    def apply_fav_filters(self, *_):
        if not hasattr(self, "fav_all_results"):
            self.refresh_favorites()
            return
        results = self.fav_all_results[:]
        results = self._apply_fav_search_filter(results, self.fav_search_var.get())
        for col, (min_val, max_val) in self.fav_column_filters.items():
            results = self._apply_fav_column_filter(results, col, min_val, max_val)
        self.fav_filtered_results = results
        self.display_fav_results(results)

    def display_fav_results(self, results):
        self.fav_tree.delete(*self.fav_tree.get_children())
        self._configure_trend_tags(self.fav_tree)
        for r in results:
            trend_tag = self._trend_tag_from_text(r.get("trend", ""))
            self.fav_tree.insert(
                "",
                "end",
                values=self._format_fav_tree_row(r),
                tags=(str(r['id']), trend_tag),
            )

    def _format_fav_tree_row(self, row: Dict[str, Any]) -> Tuple[str, str, str, str, str, str, str, str, str, str]:
        last_traded = humanize_time(row.get("high_time", 0))
        return (
            row["name"],
            f"{row['buy']:,}",
            f"{row['sell']:,}",
            f"{row['profit']:,}",
            f"{row['roi']:.2f}%",
            f"{row['vol']:,}",
            last_traded,
            row.get("trend", "🟡 Sideways"),
            "Chart",
            "Remove",
        )

    def remove_fav(self, iid):
        item_id = int(self.fav_tree.item(iid, "tags")[0])
        self.favorites.remove(item_id)
        self.refresh_favorites()

    def _fetch_favorites_market_data(self, ua: str) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
        latest = get_json("latest", ua).get("data", {})
        one_hour = get_json("1h", ua).get("data", {})
        try:
            daily = get_json("24h", ua).get("data", {})
        except Exception:
            daily = get_json("5m", ua).get("data", {})
        return latest, one_hour, daily

    def _build_favorite_result_row(
        self,
        item_id: int,
        latest: Dict[str, Any],
        one_hour: Dict[str, Any],
        daily: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        name = self.item_name_map.get(item_id, f"Unknown ({item_id})")
        data = latest.get(str(item_id))
        if not data:
            return None
        low = safe_int(data.get("low"))
        high = safe_int(data.get("high"))
        high_time = safe_int(data.get("highTime", 0))
        if low <= 0 or high <= 0:
            return None
        profit = high - low - resale_cost(high, name)
        roi = profit / low * 100
        vol_high = safe_int(daily.get(str(item_id), {}).get("highPriceVolume", 0))
        vol_low = safe_int(daily.get(str(item_id), {}).get("lowPriceVolume", 0))
        vol = vol_high + vol_low
        return {
            "id": item_id,
            "name": name,
            "buy": low,
            "sell": high,
            "profit": profit,
            "roi": roi,
            "vol": vol,
            "high_time": high_time,
            "trend": self._trend_from_raw(item_id, latest, one_hour),
        }

    def refresh_favorites(self):
        self.fav_all_results = []
        if not self.favorites:
            self.apply_fav_filters()
            return
        ua = "RYUREXUltimateFlipper - Favorites"
        latest, one_hour, daily = self._fetch_favorites_market_data(ua)
        for item_id in self.favorites:
            row = self._build_favorite_result_row(item_id, latest, one_hour, daily)
            if row:
                self.fav_all_results.append(row)
        self.apply_fav_filters()

    def add_to_favorites(self, item_id: int, name: str):
        if item_id not in self.favorites:
            self.favorites.append(item_id)
            messagebox.showinfo("Favorites", f"{name} added to favorites!")
            self.refresh_favorites()

    def _fav_row_item_id(self, item: str) -> int:
        return int(self.fav_tree.item(item, "tags")[0])

    def _handle_fav_click_action(self, col: str, item: str, item_id: int) -> None:
        if col == "#1":
            name = self.fav_tree.item(item, "values")[0]
            url = self._item_page_url(item_name=str(name), item_id=item_id)
            webbrowser.open(url)
        elif col == "#9":
            self.show_margin_chart(item_id)
        elif col == "#10":
            self.favorites.remove(item_id)
            self.refresh_favorites()

    def on_fav_click(self, event):
        try:
            col = self.fav_tree.identify_column(event.x)
            item = self.fav_tree.identify_row(event.y)
            if not item:
                return
            item_id = self._fav_row_item_id(item)
            self._handle_fav_click_action(col, item, item_id)
        except Exception as e:
            self.logger.exception("Error in on_fav_click: %s", e)

    def toggle_fav_auto(self):
        if self.auto_fav.get():
            self.auto_refresh_fav()
        else:
            if hasattr(self, "job_fav"):
                self.root.after_cancel(self.job_fav)

    def auto_refresh_fav(self):
        if not self.auto_fav.get(): return
        self.refresh_favorites()
        try:
            sec = max(30, int(self.interval_fav.get() or "60"))
        except Exception:
            sec = 60
        self.job_fav = self.root.after(sec * 1000, self.auto_refresh_fav)

    def setup_alerter_tab(self):
        container = ttk.Frame(self.alerter_frame)
        container.pack(fill="both", expand=True, padx=20, pady=20)
        top = ttk.Frame(container)
        top.pack(fill="x", pady=(0,10))
        ttk.Label(top, text="Search Item:").pack(side="left")
        self.alert_search_entry = ttk.Entry(top, textvariable=self.alert_search_var, width=50)
        self.alert_search_entry.pack(side="left", fill="x", expand=True, padx=5)
        self.alert_search_var.trace_add("write", self.update_item_list)
        ttk.Label(top, text="Top Alerts:").pack(side="left", padx=(14, 4))
        ttk.Spinbox(top, from_=1, to=50, increment=1,
                textvariable=self.unified_alert_n, width=4).pack(side="left")
        ttk.Button(top, text="Seed from Combined", command=self.run_seed_unified_alerts).pack(side="left", padx=5)

        timestep_frame = ttk.Frame(top)
        timestep_frame.pack(side="left", padx=30)
        ttk.Label(timestep_frame, text="Chart Timestep:").pack(side="left")
        self.alerter_timestep_combo = ttk.Combobox(timestep_frame, textvariable=self.timestep_var,
                                                  values=["5m", "1h", "6h", "24h", "1wk", "1mo", "3mo", "1y"], state="readonly", width=8)
        self.alerter_timestep_combo.pack(side="left", padx=5)

        self.item_listbox = tk.Listbox(container, height=10, width=60, bg=self.colors["button_bg"], fg=self.colors["foreground"])
        self._style_listbox(self.item_listbox)
        self.item_listbox.pack(fill="x", pady=10)
        self.item_listbox.bind("<<ListboxSelect>>", self.on_item_select)

        price_frame = ttk.Frame(container)
        price_frame.pack(fill="x", pady=5)
        self.current_buy_label = ttk.Label(price_frame, text="Current Buy: N/A")
        self.current_buy_label.pack(side="left", padx=10)
        self.current_sell_label = ttk.Label(price_frame, text="Current Sell: N/A")
        self.current_sell_label.pack(side="left", padx=10)

        alert_set = ttk.Frame(container)
        alert_set.pack(fill="x", pady=10)
        ttk.Label(alert_set, text="Buy Alert (<=):").pack(side="left")
        self.buy_alert_entry = ttk.Entry(alert_set, width=15)
        self.buy_alert_entry.pack(side="left", padx=5)
        ttk.Label(alert_set, text="Sell Alert (>=):").pack(side="left", padx=5)
        self.sell_alert_entry = ttk.Entry(alert_set, width=15)
        self.sell_alert_entry.pack(side="left", padx=5)
        self.volume_spike_var = tk.BooleanVar()
        ttk.Checkbutton(alert_set, text="Volume Spike Alert", variable=self.volume_spike_var).pack(side="left", padx=10)
        self.notify_once_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(alert_set, text="Notify only once", variable=self.notify_once_var).pack(side="left", padx=10)
        ttk.Button(alert_set, text="Add Alert", command=self.add_alert).pack(side="left", padx=10)
        ttk.Button(alert_set, text="⟳ Sync Alerts from DB", command=self._sync_alerts_from_db).pack(side="left", padx=6)
        ttk.Label(alert_set, text="Spike Multiplier:").pack(side="left", padx=(20,5))
        self.spike_multiplier_entry = ttk.Entry(alert_set, width=8)
        self.spike_multiplier_entry.pack(side="left")
        self.spike_multiplier_entry.insert(0, str(self.volume_spike_multiplier))
        self.spike_multiplier_entry.bind("<Return>", lambda *_: self.update_spike_multiplier())

        signal_set = ttk.Frame(container)
        signal_set.pack(fill="x", pady=6)
        ttk.Label(signal_set, text="Signal Alerts:").pack(side="left")
        ttk.Checkbutton(signal_set, text="Flip", variable=self.signal_alert_flip_enabled).pack(side="left", padx=4)
        ttk.Checkbutton(signal_set, text="Snipe", variable=self.signal_alert_snipe_enabled).pack(side="left", padx=4)
        ttk.Checkbutton(signal_set, text="Dump", variable=self.signal_alert_dump_enabled).pack(side="left", padx=4)
        ttk.Checkbutton(signal_set, text="Dip (Discord)", variable=self.signal_alert_dip_enabled).pack(side="left", padx=4)
        ttk.Label(signal_set, text="Min ★:").pack(side="left", padx=(6, 3))
        ttk.Spinbox(signal_set, from_=1, to=3, increment=1,
            textvariable=self.dip_discord_min_stars, width=3).pack(side="left")
        ttk.Label(signal_set, text="Min Score:").pack(side="left", padx=(10, 3))
        ttk.Spinbox(signal_set, from_=0.50, to=1.00, increment=0.01,
                textvariable=self.signal_alert_min_score, width=6, format="%.2f").pack(side="left")
        ttk.Label(signal_set, text="Cooldown (min):").pack(side="left", padx=(10, 3))
        ttk.Spinbox(signal_set, from_=5, to=240, increment=5,
                textvariable=self.signal_alert_cooldown_min, width=5).pack(side="left")
        ttk.Button(signal_set, text="Scan Signal Alerts", command=self._start_alert_check_thread).pack(side="left", padx=10)

        auto_frame = ttk.Frame(container)
        auto_frame.pack(fill="x", pady=5)
        self.auto_alert_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(auto_frame, text="Auto-check every", variable=self.auto_alert_var, command=self.toggle_alert_auto).pack(side="left")
        self.interval_alert = ttk.Entry(auto_frame, width=6)
        self.interval_alert.pack(side="left", padx=5)
        self.interval_alert.insert(0, "60")
        ttk.Label(auto_frame, text="seconds").pack(side="left")
        self.refresh_label_alerter = ttk.Label(auto_frame, text="Last checked: Never")
        self.refresh_label_alerter.pack(side="right")

        self.alerts_tree = ttk.Treeview(container, show="headings", height=15)
        self.alerts_tree.pack(fill="both", expand=True, pady=(10,0))
        cols = ("item", "conditions", "hits", "chart", "actions")
        headers = ["Item", "Conditions", "Hits", "Chart", "Actions"]
        widths = [300, 300, 80, 80, 100]
        self.alerts_tree["columns"] = cols
        for i, col in enumerate(cols):
            self.alerts_tree.heading(col, text=headers[i])
            self.alerts_tree.column(col, width=widths[i], anchor="center" if i > 0 else "w")
        self.alerts_tree.bind("<Button-1>", self.on_alerts_tree_click)

        self.display_alerts()

    def update_item_list(self, *_):
        query = self.alert_search_var.get().lower()
        blocked_ids = {b["id"] for b in self.blocklist}
        self.item_listbox.delete(0, tk.END)
        for item in self.mapping:
            if item.get("id") in blocked_ids:
                continue
            if query in item["name"].lower():
                self.item_listbox.insert(tk.END, f'{item["name"]} (ID: {item["id"]})')

    def _parse_alert_listbox_item(self, text: str) -> Tuple[str, int]:
        name, id_str = text.split(" (ID: ")
        return name, int(id_str[:-1])

    def _fetch_selected_item_latest(self, item_id: int) -> Optional[Dict[str, Any]]:
        ua = "RYUREXUltimateFlipper - ItemPrice"
        latest = get_json("latest", ua).get("data", {})
        return latest.get(str(item_id))

    def _set_selected_price_labels(self, data: Optional[Dict[str, Any]]) -> None:
        if data:
            low = safe_int(data.get("low"))
            high = safe_int(data.get("high"))
            self.current_buy_label.config(text=f"Current Buy (low): {low:,}")
            self.current_sell_label.config(text=f"Current Sell (high): {high:,}")
        else:
            self.current_buy_label.config(text="Current Buy: N/A")
            self.current_sell_label.config(text="Current Sell: N/A")

    def on_item_select(self, event):
        sel = self.item_listbox.curselection()
        if not sel:
            return
        text = self.item_listbox.get(sel[0])
        name, item_id = self._parse_alert_listbox_item(text)
        self.selected_id = item_id
        self.selected_name = name
        try:
            data = self._fetch_selected_item_latest(self.selected_id)
            self._set_selected_price_labels(data)
        except Exception:
            messagebox.showerror("Error", "Failed to fetch price.")

    def update_spike_multiplier(self):
        try:
            val = safe_float(self.spike_multiplier_entry.get(), 5.0)
            self.volume_spike_multiplier = max(1.0, val)
            self.spike_multiplier_entry.delete(0, tk.END)
            self.spike_multiplier_entry.insert(0, str(self.volume_spike_multiplier))
        except Exception:
            self.logger.warning("Invalid spike multiplier input; keeping previous value.", exc_info=True)

    def _build_alert_conditions(self) -> Tuple[int, int, bool]:
        buy_alert = safe_int(self.buy_alert_entry.get() or "0")
        sell_alert = safe_int(self.sell_alert_entry.get() or "0")
        volume_spike = self.volume_spike_var.get()
        return buy_alert, sell_alert, volume_spike

    def _validate_new_alert_conditions(self, buy_alert: int, sell_alert: int, volume_spike: bool) -> bool:
        if buy_alert == 0 and sell_alert == 0 and not volume_spike:
            messagebox.showwarning("Warning", "Set at least one alert condition.")
            return False
        if not hasattr(self, "selected_id"):
            messagebox.showwarning("Warning", "Select an item first.")
            return False
        for alert in self.alerts:
            if alert["id"] == self.selected_id:
                messagebox.showwarning("Warning", "Alert for this item already exists.")
                return False
        return True

    def _build_alert_record(self, buy_alert: int, sell_alert: int, volume_spike: bool) -> Dict[str, Any]:
        return {
            "id": self.selected_id,
            "name": self.selected_name,
            "buy_alert": buy_alert if buy_alert != 0 else None,
            "sell_alert": sell_alert if sell_alert != 0 else None,
            "volume_spike": volume_spike,
            "notify_once": self.notify_once_var.get(),
            "hits": 0,
            "notified": False,
        }

    def _normalize_standard_alert(self, alert: Dict[str, Any]) -> Dict[str, Any]:
        item_id = safe_int(alert.get("id"), 0)
        item_name = str(alert.get("name", "Unknown")).strip() or "Unknown"

        buy_raw = alert.get("buy_alert")
        sell_raw = alert.get("sell_alert")
        buy_alert = safe_int(buy_raw, 0) if buy_raw is not None else None
        sell_alert = safe_int(sell_raw, 0) if sell_raw is not None else None
        if buy_alert == 0:
            buy_alert = None
        if sell_alert == 0:
            sell_alert = None

        return {
            "id": item_id,
            "name": item_name,
            "buy_alert": buy_alert,
            "sell_alert": sell_alert,
            "volume_spike": bool(alert.get("volume_spike", False)),
            "notify_once": bool(alert.get("notify_once", True)),
            "hits": safe_int(alert.get("hits", 0), 0),
            "notified": bool(alert.get("notified", False)),
            # set on alerts that came from your Ryurex account (plugin / website): only those follow its removals
            "from_account": bool(alert.get("from_account", False)),
        }

    @staticmethod
    def _single_alert(alert: Dict[str, Any]) -> Optional[Tuple[str, int]]:
        """(kind, value) for an alert with exactly one price condition: the shape the account stores. Else None."""
        buy, sell = alert.get("buy_alert"), alert.get("sell_alert")
        if buy and not sell:
            return "buy_below", int(buy)
        if sell and not buy:
            return "sell_above", int(sell)
        return None                                       # both conditions, or volume only: stays in this app

    def _account_lists_body(self) -> Tuple[Dict[str, Any], Dict[int, Optional[Tuple[str, int]]]]:
        """What to send to the account: alerts changed here since the last send, and removals. Plus what to remember."""
        sent = getattr(self, "_alerts_sent", None)
        if sent is None:
            sent = self._alerts_sent = {}
        now = int(time.time())
        rows: List[Dict[str, Any]] = []
        after: Dict[int, Optional[Tuple[str, int]]] = {}
        seen = set()
        for a in list(self.alerts):
            iid = safe_int(a.get("id"), 0)
            single = self._single_alert(a)
            if iid <= 0 or single is None:
                continue
            seen.add(iid)
            if sent.get(iid) != single:
                rows.append({"id": iid, "name": str(a.get("name", ""))[:120], "kind": single[0], "value": single[1], "updated": now})
                after[iid] = single
        for iid in list(sent):
            if iid not in seen:
                rows.append({"id": iid, "deleted": True, "updated": now})
                after[iid] = None
        return {"alerts": rows}, after

    def _account_lists_allowed(self, base: str, key: str) -> bool:
        """May the alerts be synced with this server now? Not in Local mode, during a sync, or before the user chose which data to keep."""
        from app.backend import sync_mode, vps_list_sync
        if self._sync_busy() or base != str(self.remote_api_base_url or "").strip().rstrip("/"):
            return False
        return not sync_mode.question_open(self.config, base, key, vps_list_sync.default_base_path(CONFIG_FILE))

    def _after_account_sync(self, lists: Dict[str, Any], sent_changed: bool) -> None:
        """Take the account's answer, and remember what was sent so a restart does not forget it. Tk thread."""
        changed = self._apply_account_lists(lists)
        if sent_changed and not changed:               # a change already saves the config itself
            try:
                self.save_config()
            except Exception as exc:
                self.logger.debug("Could not save alert sync state: %s", exc)

    def _apply_account_lists(self, lists: Dict[str, Any]) -> int:
        """Bring the plugin's alerts (from the live account) into this app. Runs on the Tk thread.

        A buy-below alert sets the item's buy alert and a sell-above alert its sell alert; an alert you already made
        here for the item is left as it is. An alert that came from the account is dropped when it was removed there.
        Returns how many alerts changed.
        """
        changed = 0
        by_id = {safe_int(a.get("id"), 0): a for a in self.alerts}
        for row in lists.get("alerts", []) if isinstance(lists, dict) else []:
            iid = safe_int(row.get("id"), 0) if isinstance(row, dict) else 0
            if iid <= 0:
                continue
            mine = by_id.get(iid)
            if row.get("deleted"):
                sent_before = getattr(self, "_alerts_sent", {}) or {}
                # Also drop an alert made here that was already sent up; otherwise the next sync would re-push it.
                if mine is not None and (mine.get("from_account") or iid in sent_before):
                    self.alerts.remove(mine)
                    changed += 1
                getattr(self, "_alerts_sent", {}).pop(iid, None)
                continue
            kind, value = str(row.get("kind", "")), safe_int(row.get("value"), 0)
            field = {"buy_below": "buy_alert", "sell_above": "sell_alert"}.get(kind)
            if field is None or value <= 0:
                continue                                  # margin alerts have no counterpart here
            sent = getattr(self, "_alerts_sent", None)
            if sent is None:
                sent = self._alerts_sent = {}
            if mine is None:
                self.alerts.append(self._normalize_standard_alert({
                    "id": iid, "name": row.get("name") or f"Item {iid}", field: value, "from_account": True,
                }))
                sent[iid] = (kind, value)
                changed += 1
            elif mine.get("from_account") and (mine.get(field) != value or self._single_alert(mine) != (kind, value)):
                mine["buy_alert"] = value if field == "buy_alert" else None
                mine["sell_alert"] = value if field == "sell_alert" else None
                mine["notified"] = False
                sent[iid] = (kind, value)
                changed += 1
        if changed:
            self.display_alerts()
            try:
                self.save_config()
            except Exception as exc:
                self.logger.debug("Could not save alerts after account sync: %s", exc)
        return changed

    def _reset_alert_form_inputs(self) -> None:
        self.buy_alert_entry.delete(0, tk.END)
        self.sell_alert_entry.delete(0, tk.END)
        self.volume_spike_var.set(False)

    def _sync_alerts_from_db(self) -> None:
        """Read pending web_alert_requests rows, import them, mark processed, show summary."""
        try:
            if not self._db_alive or self.conn is None:
                messagebox.showwarning("Sync Alerts", "Database not available.")
                return
            cur = self.conn.cursor()
            # Ensure table exists (may not if app was started before the API created it)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS web_alert_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_name TEXT, item_id INTEGER DEFAULT 0,
                    buy_alert INTEGER, sell_alert INTEGER,
                    volume_spike INTEGER DEFAULT 0, notify_once INTEGER DEFAULT 1,
                    timestamp INTEGER, status TEXT DEFAULT 'pending'
                )""")
            cur.execute(
                "SELECT id, item_name, item_id, buy_alert, sell_alert, volume_spike, notify_once "
                "FROM web_alert_requests WHERE status = 'pending' ORDER BY timestamp ASC LIMIT 200"
            )
            rows = cur.fetchall()
            if not rows:
                messagebox.showinfo("Sync Alerts", "No pending alerts in database.")
                return

            imported: List[str] = []
            skipped:  List[str] = []
            ids_done: List[int] = []

            existing_ids = {a["id"] for a in self.alerts}

            for row_id, item_name, item_id, buy_alert, sell_alert, volume_spike, notify_once in rows:
                ids_done.append(row_id)
                # Skip if an alert for this item already exists in the app
                if item_id and item_id in existing_ids:
                    skipped.append(f"{item_name} (already exists)")
                    continue
                # If item_id is 0, try to resolve from mapping
                resolved_id = item_id or 0
                resolved_name = str(item_name or "").strip()
                if resolved_id == 0:
                    for m in self.mapping:
                        if m.get("name", "").strip().lower() == resolved_name.lower():
                            resolved_id = int(m.get("id", 0) or 0)
                            break
                if resolved_id == 0:
                    skipped.append(f"{resolved_name} (item ID not found)")
                    continue
                if resolved_id in existing_ids:
                    skipped.append(f"{resolved_name} (already exists)")
                    continue

                buy_val  = int(buy_alert)  if buy_alert  is not None else None
                sell_val = int(sell_alert) if sell_alert is not None else None
                vol_spike = bool(volume_spike)
                if buy_val == 0:   buy_val  = None
                if sell_val == 0:  sell_val = None

                alert = {
                    "id":           resolved_id,
                    "name":         resolved_name,
                    "buy_alert":    buy_val,
                    "sell_alert":   sell_val,
                    "volume_spike": vol_spike,
                    "notify_once":  bool(notify_once),
                    "hits":         0,
                    "notified":     False,
                }
                self.alerts.append(alert)
                existing_ids.add(resolved_id)

                cond_parts: List[str] = []
                if buy_val  is not None: cond_parts.append(f"Buy≤{buy_val:,}")
                if sell_val is not None: cond_parts.append(f"Sell≥{sell_val:,}")
                if vol_spike:             cond_parts.append("VolumeSpike")
                imported.append(f"{resolved_name} [{', '.join(cond_parts) or 'no conditions'}]")

            # Mark all as processed
            if ids_done:
                placeholders = ",".join("?" for _ in ids_done)
                cur.execute(
                    f"UPDATE web_alert_requests SET status = 'processed' WHERE id IN ({placeholders})",
                    ids_done,
                )
                self.conn.commit()

            self.save_config()
            self.display_alerts()

            lines: List[str] = []
            if imported:
                lines.append(f"✔ Imported {len(imported)} alert(s):")
                for s in imported:
                    lines.append(f"  • {s}")
            if skipped:
                lines.append(f"\n⚠ Skipped {len(skipped)}:")
                for s in skipped:
                    lines.append(f"  – {s}")
            if not imported and not skipped:
                lines.append("Nothing to import.")

            messagebox.showinfo("Sync Alerts from DB", "\n".join(lines))
            self.logger.info("[sync_alerts_from_db] imported=%d skipped=%d", len(imported), len(skipped))

        except Exception as e:
            self.logger.exception("_sync_alerts_from_db error: %s", e)
            messagebox.showerror("Sync Alerts", f"Error: {e}")

    def _sync_to_vps_changes(self) -> None:
        """Send paper trader results, favorites and the blocklist to the server over HTTPS."""
        import threading
        import os

        if self.remote_base_mode == "local" or self._remote_sync_waits():
            messagebox.showinfo("Sync to Server", "Nothing was sent. Switch to VPS mode and choose which data to keep first.")
            return

        # Prefer GUI-configured API key/URL when API connection is enabled
        _cfg_key    = str(getattr(self, "user_api_key", "")).strip()
        _cfg_base   = str(getattr(self, "remote_api_base_url", "")).strip().rstrip("/")
        _cfg_on     = bool(getattr(self, "api_connection_enabled", False))
        _SYNC_BASE  = (
            (_cfg_base if (_cfg_on and _cfg_base) else "")
            or str(
                os.getenv("REMOTE_SYNC_BASE_URL", "")
                or os.getenv("USER_REMOTE_BASE_URL", "")
                or os.getenv("RYUREX_REMOTE_BASE_URL", "")
            ).strip().rstrip("/")
        )
        _SYNC_KEY   = (
            (_cfg_key if (_cfg_on and _cfg_key) else "")
            or str(os.getenv("USER_API_KEY", "") or os.getenv("RYUREX_API_KEY", "")).strip()
        )

        def _do_sync():
            import requests
            import sqlite3
            import os

            sync_base = _SYNC_BASE
            sync_key = _SYNC_KEY

            if sync_base and sync_key:
                if not sync_base.startswith("https://"):
                    if not ("127.0.0.1" in sync_base or "localhost" in sync_base):
                        self.root.after(
                            0,
                            lambda: messagebox.showwarning(
                                "Sync to Server",
                                "User sync requires HTTPS for non-localhost REMOTE_SYNC_BASE_URL.\n"
                                "Set an https:// endpoint and try again.",
                            ),
                        )
                        return

                local_db = os.path.join(str(BASE_DIR), "data", "ryurex_flipper.db")
                if not os.path.isfile(local_db):
                    self.root.after(0, lambda: messagebox.showwarning("Sync to Server", "Local DB not found."))
                    return

                def _table_columns(conn: sqlite3.Connection, table_name: str) -> List[str]:
                    cur = conn.cursor()
                    cur.execute(f"PRAGMA table_info({table_name})")
                    return [str(r[1]) for r in cur.fetchall()]

                def _read_rows(conn: sqlite3.Connection, table_name: str, columns: List[str], limit: int) -> List[Dict[str, Any]]:
                    if not columns:
                        return []
                    cur = conn.cursor()
                    cur.execute(
                        f"SELECT {', '.join(columns)} FROM {table_name} ORDER BY id DESC LIMIT ?",
                        (max(1, int(limit)),),
                    )
                    rows = [dict(zip(columns, row)) for row in cur.fetchall()]
                    rows.reverse()
                    return rows

                try:
                    with sqlite3.connect(local_db) as conn:
                        run_cols = _table_columns(conn, "paper_trader_runs")
                        trade_cols = _table_columns(conn, "paper_trades")
                        runs = _read_rows(conn, "paper_trader_runs", run_cols, 500)
                        trades = _read_rows(conn, "paper_trades", trade_cols, 10000)

                    if not runs and not trades:
                        self.root.after(0, lambda: messagebox.showinfo("Sync to Server", "Nothing to sync."))
                        return

                    sync_url = f"{sync_base}/api/v1/sync/paper-trader/push"
                    headers = {
                        "X-API-Key": sync_key,
                        "Authorization": f"Bearer {sync_key}",
                    }
                    payload = {
                        "runs": runs,
                        "trades": trades,
                        "runs_columns": run_cols,
                        "trades_columns": trade_cols,
                    }
                    response = requests.post(sync_url, json=payload, headers=headers, timeout=40)
                    response.raise_for_status()
                    body = response.json() if response.content else {}
                    runs_up = int((body or {}).get("runs_upserted", len(runs)) or 0)
                    trades_up = int((body or {}).get("trades_upserted", len(trades)) or 0)

                    favorite_names: List[str] = []
                    for fav in list(getattr(self, "favorites", []) or []):
                        if isinstance(fav, dict):
                            name = str(fav.get("name", "") or "").strip()
                        else:
                            name = str(fav or "").strip()
                        if name:
                            favorite_names.append(name)

                    blocklist_rows = self._normalized_blocklist_rows(getattr(self, "blocklist", []))
                    web_sync_url = f"{sync_base}/api/v1/sync/web-config/push"
                    web_payload = {
                        "favorites": favorite_names,
                        "blocklist": blocklist_rows,
                    }
                    web_response = requests.post(web_sync_url, json=web_payload, headers=headers, timeout=30)
                    web_response.raise_for_status()
                    web_body = web_response.json() if web_response.content else {}
                    blocklist_up = int((web_body or {}).get("blocklist_count", len(blocklist_rows)) or 0)
                    self.root.after(
                        0,
                        lambda b=blocklist_up: messagebox.showinfo(
                            "Sync to Server",
                            "✅ HTTPS user sync complete.\n"
                            f"Runs upserted: {runs_up}\n"
                            f"Trades upserted: {trades_up}\n"
                            f"Blocklist synced: {b}",
                        ),
                    )
                    return
                except Exception as exc:
                    self.root.after(
                        0,
                        lambda e=exc: messagebox.showwarning(
                            "Sync to Server",
                            f"HTTPS sync failed ({e}).",
                        ),
                    )
                return

            self.root.after(
                0,
                lambda: messagebox.showwarning(
                    "Sync to Server",
                    "Nothing was sent. Enter your API key in Settings > API connection first.",
                ),
            )

        t = threading.Thread(target=_do_sync, daemon=True)
        t.start()
        messagebox.showinfo("Sync to Server", "Starting sync in background...")

    def add_alert(self):
        buy_alert, sell_alert, volume_spike = self._build_alert_conditions()
        if not self._validate_new_alert_conditions(buy_alert, sell_alert, volume_spike):
            return
        alert = self._build_alert_record(buy_alert, sell_alert, volume_spike)
        self.alerts.append(alert)
        self.display_alerts()
        self._reset_alert_form_inputs()

    def _alert_conditions_text(self, alert: Dict[str, Any]) -> str:
        conditions: List[str] = []
        buy_alert = alert.get("buy_alert")
        sell_alert = alert.get("sell_alert")
        if buy_alert is not None:
            conditions.append(f"Buy<={safe_int(buy_alert, 0):,}")
        if sell_alert is not None:
            conditions.append(f"Sell>={safe_int(sell_alert, 0):,}")
        if alert.get("volume_spike"):
            conditions.append("Volume Spike")
        return " | ".join(conditions) if conditions else "None"

    def _format_alert_tree_row(self, alert: Dict[str, Any]) -> Tuple[str, str, int, str, str]:
        item_name = str(alert.get("name", "Unknown")).strip() or "Unknown"
        item_id = safe_int(alert.get("id"), 0)
        hits = safe_int(alert.get("hits", 0), 0)
        return (
            f"{item_name} (ID: {item_id})",
            self._alert_conditions_text(alert),
            hits,
            "Chart",
            "Remove / Reset",
        )

    def _format_slot_alert_tree_row(self, alert: Dict[str, Any]) -> Tuple[str, str, int, str, str]:
        item_name = str(alert.get("item_name", "Unknown"))
        item_id = safe_int(alert.get("item_id"), 0)
        timeframe = str(alert.get("timeframe", "1h"))
        direction = str(alert.get("direction", "Above"))
        target = safe_int(alert.get("target"), 0)
        hits = safe_int(alert.get("hits", 0), 0)
        cond = f"SlotPred {timeframe}: {direction} {target:,}"
        return (
            f"{item_name} (ID: {item_id})",
            cond,
            hits,
            "Chart",
            "Remove / Reset",
        )

    def display_alerts(self):
        self.alerts_tree.delete(*self.alerts_tree.get_children())
        for idx, alert in enumerate(self.alerts):
            self.alerts_tree.insert(
                "",
                "end",
                values=self._format_alert_tree_row(alert),
                tags=(str(safe_int(alert.get("id"), 0)), f"std:{idx}"),
            )
        for idx, alert in enumerate(self.slot_price_alerts):
            self.alerts_tree.insert(
                "",
                "end",
                values=self._format_slot_alert_tree_row(alert),
                tags=(str(safe_int(alert.get("item_id"), 0)), f"slot:{idx}"),
            )

    def _alert_tree_row_item_id(self, item: str) -> int:
        return int(self.alerts_tree.item(item, "tags")[0])

    def _alert_tree_open_item(self, values: Tuple[Any, ...]) -> None:
        if not values:
            return
        raw_name = str(values[0]).split(" (ID:")[0].strip()
        webbrowser.open(self._item_page_url(item_name=raw_name))

    def _alert_tree_show_actions_menu(self, event: tk.Event, item: str) -> None:
        menu = tk.Menu(self.root, tearoff=0)
        self._style_menu(menu)
        menu.add_command(label="Remove", command=lambda: self.remove_alert(item))
        menu.add_command(label="Reset Hits & Notified", command=lambda: self.reset_alert(item))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _handle_alert_tree_click(self, col: str, item: str, item_id: int, values: Tuple[Any, ...], event: tk.Event) -> None:
        if col == "#1":
            self._alert_tree_open_item(values)
        elif col == "#4":
            threading.Thread(target=self.show_margin_chart, args=(item_id,), daemon=True).start()
        elif col == "#5":
            self._alert_tree_show_actions_menu(event, item)

    def on_alerts_tree_click(self, event):
        try:
            col = self.alerts_tree.identify_column(event.x)
            item = self.alerts_tree.identify_row(event.y)
            if not item:
                return
            item_id = self._alert_tree_row_item_id(item)
            values = tuple(self.alerts_tree.item(item, "values"))
            self._handle_alert_tree_click(col, item, item_id, values, event)
        except Exception as e:
            self.logger.exception("Error in on_alerts_tree_click: %s", e)

    def _alert_row_index(self, iid: str) -> int:
        return self.alerts_tree.index(iid)

    def _alert_tree_source_index(self, iid: str) -> Tuple[str, int]:
        tags = self.alerts_tree.item(iid, "tags")
        for tag in tags:
            if isinstance(tag, str) and tag.startswith("std:"):
                return "std", safe_int(tag.split(":", 1)[1], -1)
            if isinstance(tag, str) and tag.startswith("slot:"):
                return "slot", safe_int(tag.split(":", 1)[1], -1)
        return "std", self._alert_row_index(iid)

    def remove_alert(self, iid):
        source, index = self._alert_tree_source_index(iid)
        if source == "slot":
            if 0 <= index < len(self.slot_price_alerts):
                del self.slot_price_alerts[index]
        else:
            if 0 <= index < len(self.alerts):
                del self.alerts[index]
        self.display_alerts()

    def reset_alert(self, iid):
        source, index = self._alert_tree_source_index(iid)
        if source == "slot":
            if 0 <= index < len(self.slot_price_alerts):
                self.slot_price_alerts[index]["hits"] = 0
                self.slot_price_alerts[index]["last_ts"] = 0.0
        else:
            if 0 <= index < len(self.alerts):
                self.alerts[index]["hits"] = 0
                self.alerts[index]["notified"] = False
        self.display_alerts()

    def _fetch_alerts_market_data(self, ua: str) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
        """Newest prices, and the volumes of a day and of the latest full hour. Volumes only when an alert needs them."""
        latest = get_json("latest", ua).get("data", {})
        if not any(a.get("volume_spike") for a in list(self.alerts)):
            return latest, {}, {}
        return latest, get_json("24h", ua).get("data") or {}, self._newest_full_hour(ua)

    def _newest_full_hour(self, ua: str) -> Dict[str, Any]:
        """Volumes of the hour that just ended. The feed's plain 1h answer runs an hour behind, so the hour itself is
        asked for. Until the feed has it, the hour before is used."""
        world, start = getattr(self, "world", "main"), int(time.time()) // 3600 * 3600 - 3600
        kept_world, kept_start, kept = getattr(self, "_alert_hour", ("", 0, {}))
        if kept_world == world and kept_start == start:
            return kept
        hour = get_json(f"1h?timestamp={start}", ua).get("data") or {}
        if hour:
            self._alert_hour = (world, start, hour)
            return hour
        return kept if kept_world == world and kept_start == start - 3600 else get_json("1h", ua).get("data") or {}

    def _evaluate_single_alert(
        self,
        alert: Dict[str, Any],
        latest: Dict[str, Any],
        daily: Dict[str, Any],
        hour: Dict[str, Any],
    ) -> Optional[Tuple[str, str]]:
        item_id = alert["id"]
        data = latest.get(str(item_id))
        if not data:
            return None

        low = safe_int(data.get("low"))
        high = safe_int(data.get("high"))
        traded = lambda table: sum(safe_int((table.get(str(item_id)) or {}).get(k), 0) for k in ("highPriceVolume", "lowPriceVolume"))
        volume, usual = traded(hour), max(1.0, traded(daily) / 24)  # the usual hour is a 24th of a day
        hit = False
        msg_parts: List[str] = []

        if alert.get("volume_spike", False) and daily and volume >= usual * self.volume_spike_multiplier:
            hit = True
            msg_parts.append(f"Volume spike: {volume:,} traded in the latest full hour, {volume / usual:.1f} times the usual {round(usual):,}")
        if alert["buy_alert"] is not None and low > 0 and low <= alert["buy_alert"]:
            hit = True
            msg_parts.append(f"Buy <= {alert['buy_alert']:,} (now {low:,})")
        if alert["sell_alert"] is not None and high > 0 and high >= alert["sell_alert"]:
            hit = True
            msg_parts.append(f"Sell >= {alert['sell_alert']:,} (now {high:,})")

        if not hit:
            return None

        alert["hits"] += 1
        if not alert.get("notified", False) or not alert["notify_once"]:
            if alert["notify_once"]:
                alert["notified"] = True
            return alert["name"], "\n".join(msg_parts)
        return None

    def _apply_alerts_ui_update(self, ts: str, notifications: List[Tuple[str, str]], signal_alert_count: int) -> None:
        try:
            self.display_alerts()
            extra = f" | signals: {signal_alert_count}" if signal_alert_count > 0 else ""
            self.refresh_label_alerter.config(text=f"Last checked: {ts}{extra}")
            for name, msg in notifications:
                self.play_notification()
                messagebox.showinfo("Price Alert", f"Alert triggered for {name}!\n{msg}")
        except Exception as err:
            self.logger.exception("Alerts UI update error: %s", err)

    def run_alerts_check(self):
        """Background worker: fetch prices, evaluate alert conditions, post UI updates to main thread."""
        try:
            ua = "RYUREXUltimateFlipper - Alerts"
            latest, daily, hour = self._fetch_alerts_market_data(ua)

            notifications: list[tuple[str, str]] = []  # (name, message)
            for alert in list(self.alerts):  # snapshot to avoid mutation during iteration
                try:
                    note = self._evaluate_single_alert(alert, latest, daily, hour)
                    if note:
                        notifications.append(note)
                except Exception:
                    continue

            signal_alert_count = self._run_unified_signal_alert_scan()

            ts = dt.datetime.now().strftime("%H:%M:%S")
            self.root.after(0, lambda: self._apply_alerts_ui_update(ts, notifications, signal_alert_count))
        except Exception as e:
            self.logger.exception("Error in run_alerts_check: %s", e)
            self.root.after(0, lambda: self.refresh_label_alerter.config(
                text=f"Check failed: {dt.datetime.now().strftime('%H:%M:%S')}"))

    def _cancel_alert_job(self) -> None:
        if hasattr(self, "job_alert"):
            self.root.after_cancel(self.job_alert)

    def _alert_refresh_interval_seconds(self) -> int:
        try:
            return max(30, int(self.interval_alert.get() or "60"))
        except Exception:
            return 60

    def _start_alert_check_thread(self) -> None:
        threading.Thread(target=self.run_alerts_check, daemon=True).start()

    def _schedule_next_alert_refresh(self, sec: int) -> None:
        self.job_alert = self.root.after(sec * 1000, self.auto_refresh_alerts)

    def toggle_alert_auto(self):
        if self.auto_alert_var.get():
            self.auto_refresh_alerts()
        else:
            self._cancel_alert_job()

    def auto_refresh_alerts(self):
        if not self.auto_alert_var.get():
            return
        self._start_alert_check_thread()
        sec = self._alert_refresh_interval_seconds()
        self._schedule_next_alert_refresh(sec)

    def open_settings_window(self):
        """Show the floating Settings window (re-opens if hidden via X)."""
        if hasattr(self, "flipping_panel_width_entry"):
            try:
                width = safe_int(self.config.get("flipping_filters_width", FLIPPING_PANEL_DEFAULT_WIDTH), FLIPPING_PANEL_DEFAULT_WIDTH)
                if hasattr(self, "flipping_paned"):
                    width = safe_int(self.flipping_paned.sashpos(0), width)
                width = self._clamp_flipping_panel_width(width)
                self.flipping_panel_width_entry.delete(0, tk.END)
                self.flipping_panel_width_entry.insert(0, str(width))
            except Exception:
                self.logger.debug("Failed to sync settings panel width field", exc_info=True)
        self._settings_win.deiconify()
        self._settings_win.lift()
        self._settings_win.focus_set()

    def open_flip_tracker_window(self) -> None:
        """Show the floating Flip Tracker window (re-opens if hidden via X)."""
        self._flip_tracker_win.deiconify()
        self._flip_tracker_win.lift()
        self._flip_tracker_win.focus_set()
        try:
            self.load_flip_tracker()
        except Exception:
            self.logger.exception("Failed to refresh Flip Tracker popup")

    def _build_local_api_key_box(self, parent) -> None:
        """Settings > General: make a key for the engine on this PC and show the connector URL for the plugin."""
        from app.backend import local_api_key

        box = ttk.LabelFrame(parent, text=" RuneLite plugin - local API key (this PC only) ")
        box.pack(fill="x", padx=10, pady=6)

        def _copy(text: str) -> None:
            if not text:
                return
            try:
                self.root.clipboard_clear()
                self.root.clipboard_append(text)
            except Exception:
                pass

        key_row = ttk.Frame(box)
        key_row.pack(fill="x", padx=10, pady=(8, 4))
        ttk.Label(key_row, text="Key:", width=14).pack(side="left")
        self.local_api_key_var = tk.StringVar(value=local_api_key.read_key())
        ttk.Entry(key_row, textvariable=self.local_api_key_var, width=64, state="readonly").pack(
            side="left", fill="x", expand=True, padx=6)
        ttk.Button(key_row, text="Copy", command=lambda: _copy(self.local_api_key_var.get())).pack(side="left")

        url_row = ttk.Frame(box)
        url_row.pack(fill="x", padx=10, pady=(2, 4))
        ttk.Label(url_row, text="Connector URL:", width=14).pack(side="left")
        urls = local_api_key.connector_urls()
        self.local_connector_url_var = tk.StringVar(value=urls[0])
        ttk.Combobox(url_row, textvariable=self.local_connector_url_var, values=urls, width=40, state="readonly").pack(
            side="left", padx=6)
        ttk.Button(url_row, text="Copy", command=lambda: _copy(self.local_connector_url_var.get())).pack(side="left")

        btn_row = ttk.Frame(box)
        btn_row.pack(fill="x", padx=10, pady=(2, 4))
        status = ttk.Label(btn_row, text="")

        def _make() -> None:
            if self.local_api_key_var.get() and not messagebox.askyesno(
                    "Local API key", "Make a new key? The old key stops working; paste the new one into the plugin."):
                return
            try:
                new_key = local_api_key.make_key()
                self.local_api_key_var.set(new_key)
                registered = local_api_key.register_with_engine(new_key)
                status.configure(text="New key made. Copy it into the RuneLite plugin." if registered else
                                 "New key made. The local engine is not running; start it and the key is sent on the next app start.")
            except Exception as exc:
                status.configure(text=f"Could not make a key: {exc}")

        _existing_key = self.local_api_key_var.get()
        if _existing_key:
            # A new or rebuilt Docker engine does not know the key yet: hand it over in the background.
            threading.Thread(target=local_api_key.register_with_engine, args=(_existing_key,), daemon=True).start()

        ttk.Button(btn_row, text="Make local API key", command=_make).pack(side="left", padx=(0, 8))
        status.pack(side="left")

        ttk.Label(
            box,
            text="For the plugin with Server target Local: paste the Connector URL and this key into the Ryurex plugin "
                 "config. Not your VPS key. RuneLite on another PC: pick the LAN address (engine started with "
                 "RYUREX_ENGINE_HOST=0.0.0.0).",
            wraplength=520, justify="left",
        ).pack(anchor="w", padx=10, pady=(2, 8))

    def setup_settings_tab(self):
        bg = self.colors.get("background", "#0f1115")

        def _make_tab(nb: ttk.Notebook, label: str):
            """Return a scrollable content frame inside a new notebook tab."""
            outer = ttk.Frame(nb)
            nb.add(outer, text=label)
            canvas = tk.Canvas(outer, highlightthickness=0, bg=bg)
            vsb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
            canvas.configure(yscrollcommand=vsb.set)
            vsb.pack(side="right", fill="y")
            canvas.pack(side="left", fill="both", expand=True)
            content = ttk.Frame(canvas)
            cwin = canvas.create_window((0, 0), window=content, anchor="nw")
            content.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
            canvas.bind("<Configure>", lambda e: canvas.itemconfig(cwin, width=e.width))
            canvas.bind("<Enter>", lambda e: canvas.bind_all(
                "<MouseWheel>", lambda ev: canvas.yview_scroll(int(-1 * (ev.delta / 120)), "units")))
            canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))
            return content

        # ── Top-level notebook ────────────────────────────────────────────────
        nb = ttk.Notebook(self.settings_frame)
        nb.pack(fill="both", expand=True)

        # ── Tab 1: General ────────────────────────────────────────────────────
        gen = _make_tab(nb, "General")

        api_frame = ttk.LabelFrame(gen, text=" API Connection (VPS, Local or Custom) ")
        api_frame.pack(fill="x", padx=10, pady=(12, 6))

        api_url_row = ttk.Frame(api_frame)
        api_url_row.pack(fill="x", padx=10, pady=(8, 4))
        self._build_api_base_url_selector(api_url_row)

        api_key_row = ttk.Frame(api_frame)
        api_key_row.pack(fill="x", padx=10, pady=(2, 4))
        ttk.Label(api_key_row, text="API Key:").pack(side="left")
        self.api_key_entry = ttk.Entry(api_key_row, width=72, show="*")
        self.api_key_entry.pack(side="left", fill="x", expand=True, padx=6)
        self.api_key_entry.insert(0, self.user_api_key)

        self.api_connection_status_label = ttk.Label(api_frame, text="")
        self.api_connection_status_label.pack(anchor="w", padx=10, pady=(2, 8))
        self._derive_api_connection_enabled()
        self._refresh_api_connection_controls()

        self._build_list_sync_frame(gen, padx=10, pady=6)

        self._build_local_api_key_box(gen)

        rl_frame = ttk.LabelFrame(gen, text=" RuneLite data source ")
        rl_frame.pack(fill="x", padx=10, pady=6)
        ttk.Label(
            rl_frame,
            text="The Tracking Dashboard, GE Slot Advisor and RuneLite sync read what the Ryurex RuneLite plugin sends to "
                 "your account. No other RuneLite plugin's files are read. In the plugin, turn on 'Send my GE offers'.",
            wraplength=520, justify="left",
        ).pack(anchor="w", padx=10, pady=(6, 8))

        item_link_frame = ttk.LabelFrame(gen, text=" Item Page Links ")
        item_link_frame.pack(fill="x", padx=10, pady=6)
        item_link_row = ttk.Frame(item_link_frame)
        item_link_row.pack(fill="x", padx=10, pady=(8, 4))
        ttk.Label(item_link_row, text="Open items with:").pack(side="left")
        self.item_link_target_var = tk.StringVar(value=self._current_item_link_target())
        item_link_combo = ttk.Combobox(
            item_link_row,
            textvariable=self.item_link_target_var,
            values=("live-web",),
            state="readonly",
            width=16,
        )
        item_link_combo.pack(side="left", padx=6)
        item_link_combo.bind(
            "<<ComboboxSelected>>",
            lambda _event: setattr(self, "item_link_target", self._normalize_item_link_target(self.item_link_target_var.get())),
        )
        ttk.Label(
            item_link_frame,
            text=(
                "Item links open https://ryurexflipper.bond/item/{item name}"
            ),
            justify="left",
            wraplength=760,
        ).pack(fill="x", padx=10, pady=(0, 8))

        sound_frame = ttk.LabelFrame(gen, text=" Notification Sound (.wav only on Windows)")
        sound_frame.pack(fill="x", padx=10, pady=6)
        ttk.Label(sound_frame, text="Sound File:").pack(side="left", padx=10)
        self.sound_entry = ttk.Entry(sound_frame, width=60)
        self.sound_entry.pack(side="left", padx=5, fill="x", expand=True)
        self.sound_entry.insert(0, self.notification_sound)
        ttk.Button(sound_frame, text="Browse", command=self.choose_sound).pack(side="left", padx=5)
        ttk.Button(sound_frame, text="Test", command=self.play_notification).pack(side="left", padx=5)

        ts_frame = ttk.LabelFrame(gen, text=" Timeseries Predictor (Historical Data) ")
        ts_frame.pack(fill="x", padx=10, pady=6)
        ts_inner = ttk.Frame(ts_frame)
        ts_inner.pack(fill="x", padx=10, pady=8)
        self.collect_ts_var = tk.BooleanVar(value=self.collect_ts_enabled)
        ttk.Checkbutton(
            ts_inner,
            text="Collect Historical Data  (5-min OSRS GE timeseries — background thread, updates every 5 min)",
            variable=self.collect_ts_var,
            command=self.toggle_ts_collector,
        ).pack(side="left")
        if not HAS_PREDICTOR:
            ttk.Label(ts_inner,
                text="  ⚠  aiohttp not installed — run:  pip install aiohttp").pack(side="left", padx=10)

        hcw_frame = ttk.LabelFrame(gen, text=" Hardcore Worlds (HCW) ")
        hcw_frame.pack(fill="x", padx=10, pady=6)
        hcw_inner = ttk.Frame(hcw_frame)
        hcw_inner.pack(fill="x", padx=10, pady=8)
        self.hcw_enabled_var = tk.BooleanVar(value=self.hcw_enabled)
        ttk.Checkbutton(
            hcw_inner,
            text="Hardcore Worlds support  (OSRS | HCW switch in the bottom bar; HCW prices and flip stats are kept apart from the main game)",
            variable=self.hcw_enabled_var,
            command=self._on_hcw_enabled_toggle,
            state=("normal" if _hcw.ENABLED else "disabled"),
        ).pack(side="left")

        fleet_frame = ttk.LabelFrame(gen, text=" Local Fleet Launcher ")
        fleet_frame.pack(fill="x", padx=10, pady=6)
        fleet_inner = ttk.Frame(fleet_frame)
        fleet_inner.pack(fill="x", padx=10, pady=8)
        ttk.Label(fleet_inner, text="Run local fleet script:").pack(side="left")
        self.local_fleet_path_entry = ttk.Entry(fleet_inner, width=80)
        self.local_fleet_path_entry.pack(side="left", padx=6, fill="x", expand=True)
        self.local_fleet_path_entry.insert(0, str(self.local_fleet_script_path))
        ttk.Button(fleet_inner, text="Browse", command=self.choose_local_fleet_script).pack(side="left", padx=(0, 4))

        btns = ttk.Frame(gen)
        btns.pack(pady=16)
        ttk.Button(btns, text="Save Config", command=self.save_config).pack(side="left", padx=10)
        ttk.Button(btns, text="Export Config", command=self.export_config).pack(side="left", padx=10)
        ttk.Button(btns, text="Import Config", command=self.import_config).pack(side="left", padx=10)
        ttk.Button(btns, text="Close", command=self._settings_win.withdraw).pack(side="left", padx=10)

        # ── Tab 2: Notifications ──────────────────────────────────────────────
        notif = _make_tab(nb, "Notifications")

        discord_frame = ttk.LabelFrame(notif, text=" Discord Notifications ")
        discord_frame.pack(fill="x", padx=10, pady=(12, 6))

        self.discord_enabled_var = tk.BooleanVar(value=self.discord_enabled)
        ttk.Checkbutton(discord_frame, text="Enable Discord Notifications", variable=self.discord_enabled_var,
                        command=self.toggle_discord_enabled).pack(anchor="w", padx=10, pady=5)

        webhook_frame = ttk.Frame(discord_frame)
        webhook_frame.pack(fill="x", padx=10, pady=5)
        ttk.Label(webhook_frame, text="Webhook URL:").pack(side="left")
        self.webhook_url_entry = ttk.Entry(webhook_frame, width=70, show="*")
        self.webhook_url_entry.pack(side="left", fill="x", expand=True, padx=5)
        self.webhook_url_entry.insert(0, self.discord_webhook_url)
        self.discord_test_button = ttk.Button(webhook_frame, text="Test", command=self.test_discord_webhook)
        self.discord_test_button.pack(side="left", padx=2)
        ttk.Button(webhook_frame, text="Clear", command=lambda: self.webhook_url_entry.delete(0, tk.END)).pack(side="left", padx=2)
        self.discord_test_status_label = ttk.Label(discord_frame, text="Webhook test status: idle")
        self.discord_test_status_label.pack(fill="x", padx=10, pady=(0, 6))

        dump_channel_frame = ttk.Frame(discord_frame)
        dump_channel_frame.pack(fill="x", padx=10, pady=(0, 6))
        ttk.Label(dump_channel_frame, text="Dump Alert Channel ID:").pack(side="left")
        self.dump_alert_channel_entry = ttk.Entry(dump_channel_frame, width=30)
        self.dump_alert_channel_entry.pack(side="left", padx=6)
        self.dump_alert_channel_entry.insert(0, self.dump_alert_channel_id)
        ttk.Label(dump_channel_frame, text="Used for Discord dump-alert mentions.").pack(side="left", padx=6)

        notif_frame = ttk.Frame(discord_frame)
        notif_frame.pack(fill="x", padx=10, pady=5)
        self.discord_price_alerts_var = tk.BooleanVar(value=self.discord_price_alerts)
        ttk.Checkbutton(notif_frame, text="Price Alerts", variable=self.discord_price_alerts_var).pack(side="left", padx=5)

        self.notify_potions_var = tk.BooleanVar(value=self.notify_potions)
        ttk.Checkbutton(notif_frame, text="Potions", variable=self.notify_potions_var).pack(side="left", padx=5)
        ttk.Label(notif_frame, text="K:").pack(side="left")
        self.potions_value_entry = ttk.Entry(notif_frame, width=6)
        self.potions_value_entry.pack(side="left", padx=2)
        self.potions_value_entry.insert(0, str(max(0, safe_int(self.potions_value, 200000) // 1000)))

        self.notify_saplings_var = tk.BooleanVar(value=self.notify_saplings)
        ttk.Checkbutton(notif_frame, text="Saplings", variable=self.notify_saplings_var).pack(side="left", padx=5)
        ttk.Label(notif_frame, text="K:").pack(side="left")
        self.saplings_value_entry = ttk.Entry(notif_frame, width=6)
        self.saplings_value_entry.pack(side="left", padx=2)
        self.saplings_value_entry.insert(0, str(max(0, safe_int(self.saplings_value, 400000) // 1000)))
        ttk.Label(notif_frame, text="Cooldown (min):").pack(side="left")
        self.conversion_alert_cooldown_entry = ttk.Entry(notif_frame, width=4)
        self.conversion_alert_cooldown_entry.pack(side="left", padx=2)
        self.conversion_alert_cooldown_entry.insert(0, str(self.conversion_alert_cooldown))

        conv_notif_frame = ttk.Frame(discord_frame)
        conv_notif_frame.pack(fill="x", padx=10, pady=(2, 6))
        ttk.Label(conv_notif_frame, text="Conversion alerts:").pack(side="left", padx=(0, 6))

        self.notify_sets_var = tk.BooleanVar(value=self.notify_sets)
        ttk.Checkbutton(conv_notif_frame, text="Sets", variable=self.notify_sets_var).pack(side="left", padx=4)
        ttk.Label(conv_notif_frame, text="K:").pack(side="left")
        self.sets_value_entry = ttk.Entry(conv_notif_frame, width=5)
        self.sets_value_entry.pack(side="left", padx=(0, 8))
        self.sets_value_entry.insert(0, str(max(0, safe_int(self.sets_value, 200000) // 1000)))

        self.notify_godswords_var = tk.BooleanVar(value=self.notify_godswords)
        ttk.Checkbutton(conv_notif_frame, text="Godswords", variable=self.notify_godswords_var).pack(side="left", padx=4)
        ttk.Label(conv_notif_frame, text="K:").pack(side="left")
        self.godswords_value_entry = ttk.Entry(conv_notif_frame, width=5)
        self.godswords_value_entry.pack(side="left", padx=(0, 8))
        self.godswords_value_entry.insert(0, str(max(0, safe_int(self.godswords_value, 200000) // 1000)))

        self.notify_crafting_var = tk.BooleanVar(value=self.notify_crafting)
        ttk.Checkbutton(conv_notif_frame, text="Crafting", variable=self.notify_crafting_var).pack(side="left", padx=4)
        ttk.Label(conv_notif_frame, text="K:").pack(side="left")
        self.crafting_value_entry = ttk.Entry(conv_notif_frame, width=5)
        self.crafting_value_entry.pack(side="left", padx=(0, 8))
        self.crafting_value_entry.insert(0, str(max(0, safe_int(self.crafting_value, 200000) // 1000)))

        self.notify_herb_var = tk.BooleanVar(value=self.notify_herb)
        ttk.Checkbutton(conv_notif_frame, text="Herb", variable=self.notify_herb_var).pack(side="left", padx=4)
        ttk.Label(conv_notif_frame, text="K:").pack(side="left")
        self.herb_value_entry = ttk.Entry(conv_notif_frame, width=5)
        self.herb_value_entry.pack(side="left", padx=(0, 8))
        self.herb_value_entry.insert(0, str(max(0, safe_int(self.herb_value, 200000) // 1000)))

        self.notify_high_alch_var = tk.BooleanVar(value=self.notify_high_alch)
        ttk.Checkbutton(conv_notif_frame, text="High Alch", variable=self.notify_high_alch_var).pack(side="left", padx=4)
        ttk.Label(conv_notif_frame, text="GP:").pack(side="left")
        self.high_alch_value_entry = ttk.Entry(conv_notif_frame, width=5)
        self.high_alch_value_entry.pack(side="left", padx=(0, 8))
        self.high_alch_value_entry.insert(0, str(max(0, safe_int(self.high_alch_value, 400))))

        # ── Tab 3: Theme ──────────────────────────────────────────────────────
        theme = _make_tab(nb, "Theme")

        col = ttk.LabelFrame(theme, text=" Theme Colors ")
        col.pack(fill="x", padx=10, pady=(12, 6))
        inner = ttk.Frame(col)
        inner.pack(padx=10, pady=10)
        row = 0
        for key in self.colors:
            if row % 5 == 0 and row > 0:
                inner = ttk.Frame(col)
                inner.pack(padx=10, pady=2)
            f = ttk.Frame(inner)
            f.pack(side="left", padx=10)
            ttk.Label(f, text=key.replace("_", " ").title() + ":", width=16, anchor="w").pack(side="left")
            lbl = ttk.Label(f, text=" ", background=self.colors[key])
            lbl.pack(side="left", padx=5)
            ttk.Button(f, text="Change", command=lambda k=key, l=lbl: self.choose_color(k, l)).pack(side="left")
            row += 1

        # ── Tab 4: Blocklist ──────────────────────────────────────────────────
        blklist = _make_tab(nb, "Blocklist")

        blk = ttk.LabelFrame(blklist, text=" Blocked Items ")
        blk.pack(fill="both", expand=True, padx=10, pady=(12, 6))
        self.block_tree = ttk.Treeview(blk, columns=("name", "id", "action"), show="headings", height=18)
        self.block_tree.heading("name", text="Name")
        self.block_tree.column("name", width=400)
        self.block_tree.heading("id", text="ID")
        self.block_tree.column("id", width=100, anchor="center")
        self.block_tree.heading("action", text="")
        self.block_tree.column("action", width=100, anchor="center")
        self.block_tree.pack(side="left", fill="both", expand=True)
        v = ttk.Scrollbar(blk, orient="vertical", command=self.block_tree.yview)
        v.pack(side="right", fill="y")
        self.block_tree.configure(yscrollcommand=v.set)
        self.block_tree.bind("<Button-1>", self.on_block_tree_click)
        self.display_blocklist()

        blocklist_buttons = ttk.Frame(blklist)
        blocklist_buttons.pack(fill="x", padx=16, pady=(6, 2))
        ttk.Button(blocklist_buttons, text="Import Blocklist", command=self.import_blocklist).pack(side="left", padx=(0, 8))
        ttk.Button(blocklist_buttons, text="Export Blocklist", command=self.export_blocklist).pack(side="left", padx=(0, 8))
        ttk.Button(blocklist_buttons, text="Clear Blocklist", command=self.clear_blocklist).pack(side="left", padx=(0, 8))
        ttk.Button(blocklist_buttons, text="Sync to VPS", command=lambda: self.run_vps_list_sync("push", ["blocklist"])).pack(side="left", padx=(0, 8))
        ttk.Button(blocklist_buttons, text="Get from VPS", command=lambda: self.run_vps_list_sync("pull", ["blocklist"])).pack(side="left")


    def choose_sound(self):
        path = filedialog.askopenfilename(filetypes=[("Audio Files", "*.wav *.mp3 *.ogg")])
        if path:
            self.notification_sound = path
            self.sound_entry.delete(0, tk.END)
            self.sound_entry.insert(0, path)

    def choose_local_fleet_script(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("Python Files", "*.py")])
        if path and hasattr(self, "local_fleet_path_entry"):
            resolved = self._resolve_local_fleet_script_path(path) or os.path.normpath(path)
            self.local_fleet_path_entry.delete(0, tk.END)
            self.local_fleet_path_entry.insert(0, resolved)
            self.local_fleet_script_path = resolved

    def toggle_discord_enabled(self):
        """Toggle Discord notifications on/off and restart the notifier."""
        try:
            enabled = self.discord_enabled_var.get()
            webhook_url = self.webhook_url_entry.get().strip()
            
            if enabled and not webhook_url:
                messagebox.showwarning("Discord Configuration", "Please enter a webhook URL before enabling Discord notifications.")
                self.discord_enabled_var.set(False)
                return
            
            self.discord_enabled = enabled
            
            # Stop existing notifier
            if hasattr(self, 'discord_notifier'):
                self.discord_notifier.stop()
            
            # Create and start new notifier if enabled
            if enabled and webhook_url:
                self.discord_webhook_url = webhook_url
                self.discord_notifier = DiscordNotifier(webhook_url=webhook_url)
                self.discord_notifier.start()
                messagebox.showinfo("Discord", "Discord notifications enabled and started.")
                self.logger.info("Discord notifications enabled with webhook")
            else:
                messagebox.showinfo("Discord", "Discord notifications disabled.")
                self.logger.info("Discord notifications disabled")
        except Exception as e:
            self.logger.exception("Error toggling Discord: %s", e)
            messagebox.showerror("Error", f"Failed to enable Discord notifications: {e}")
            self.discord_enabled_var.set(False)

    def test_discord_webhook(self):
        """Test the Discord webhook URL."""
        webhook_url = ""
        try:
            webhook_url = self.webhook_url_entry.get().strip()
            if not webhook_url:
                if hasattr(self, "discord_test_status_label"):
                    self.discord_test_status_label.config(text="Webhook test status: missing URL")
                messagebox.showwarning("Discord Test", "Please enter a webhook URL.")
                return

            masked_tail = webhook_url.rsplit("/", 1)[-1][-8:] if "/" in webhook_url else webhook_url[-8:]
            if hasattr(self, "discord_test_status_label"):
                self.discord_test_status_label.config(text="Webhook test status: sending test request...")
            if hasattr(self, "discord_test_button"):
                self.discord_test_button.config(state="disabled")

            payload = {
                "embeds": [{
                    "title": "🧪 Test Notification",
                    "description": "Discord webhook is working correctly!",
                    "color": 0x0099FF,
                    "fields": [
                        {"name": "Status", "value": "✅ Connected", "inline": True},
                        {"name": "Timestamp", "value": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "inline": False}
                    ]
                }]
            }

            self.logger.info("Discord webhook test started (tail=%s)", masked_tail)

            def _worker() -> None:
                try:
                    response = requests.post(webhook_url, json=payload, timeout=10)
                    status_code = int(response.status_code)
                    body = (response.text or "").strip()
                    self.root.after(0, lambda: self._finish_discord_webhook_test(
                        ok=status_code in [200, 204],
                        status_code=status_code,
                        detail=body,
                        webhook_tail=masked_tail,
                    ))
                except requests.Timeout:
                    self.root.after(0, lambda: self._finish_discord_webhook_test(
                        ok=False,
                        status_code=None,
                        detail="Connection timeout. Please check the URL.",
                        webhook_tail=masked_tail,
                    ))
                except requests.RequestException as e:
                    self.root.after(0, lambda: self._finish_discord_webhook_test(
                        ok=False,
                        status_code=None,
                        detail=str(e),
                        webhook_tail=masked_tail,
                    ))
                except Exception as e:
                    self.logger.exception("Discord webhook test error: %s", e)
                    self.root.after(0, lambda: self._finish_discord_webhook_test(
                        ok=False,
                        status_code=None,
                        detail=str(e),
                        webhook_tail=masked_tail,
                    ))

            threading.Thread(target=_worker, daemon=True).start()
        except Exception as e:
            if hasattr(self, "discord_test_status_label"):
                self.discord_test_status_label.config(text=f"Webhook test status: error — {e}")
            if hasattr(self, "discord_test_button"):
                self.discord_test_button.config(state="normal")
            messagebox.showerror("Discord Test", f"❌ Error: {e}")
            self.logger.exception("Discord webhook test error: %s", e)

    def _finish_discord_webhook_test(self, ok: bool, status_code: Optional[int], detail: str, webhook_tail: str) -> None:
        if hasattr(self, "discord_test_button"):
            self.discord_test_button.config(state="normal")
        if ok:
            if hasattr(self, "discord_test_status_label"):
                self.discord_test_status_label.config(
                    text=f"Webhook test status: success (HTTP {status_code}) • tail {webhook_tail}"
                )
            messagebox.showinfo("Discord Test", "✅ Webhook test successful! Message sent to Discord.")
            self.logger.info("Discord webhook test successful (status=%s, tail=%s)", status_code, webhook_tail)
            return

        short_detail = (detail or "").strip()
        if len(short_detail) > 300:
            short_detail = short_detail[:300] + "..."
        if hasattr(self, "discord_test_status_label"):
            status_text = f"Webhook test status: failed"
            if status_code is not None:
                status_text += f" (HTTP {status_code})"
            if short_detail:
                status_text += f" — {short_detail}"
            self.discord_test_status_label.config(text=status_text)
        if status_code is not None:
            messagebox.showerror("Discord Test", f"❌ Failed: HTTP {status_code}\n{short_detail}")
            self.logger.error("Discord webhook test failed: status=%s tail=%s detail=%s", status_code, webhook_tail, short_detail)
        else:
            messagebox.showerror("Discord Test", f"❌ Connection error: {short_detail}")
            self.logger.error("Discord webhook test error: tail=%s detail=%s", webhook_tail, short_detail)

    def choose_color(self, key: str, label: ttk.Label):
        color = colorchooser.askcolor(self.colors[key])[1]
        if color:
            self.colors[key] = color
            label.config(background=color)
            self.apply_styles()

    def _is_block_action_click(self, col: str, item: str) -> bool:
        return bool(item) and col == "#3"

    def _block_tree_item_id(self, item: str) -> int:
        return int(self.block_tree.item(item, "values")[1])

    def _remove_from_blocklist(self, item_id: int) -> None:
        self.blocklist = [b for b in self.blocklist if b["id"] != item_id]

    def _format_blocklist_row(self, blocked_item: Dict[str, Any]) -> Tuple[str, int, str]:
        return blocked_item["name"], blocked_item["id"], "Unblock"

    def _is_item_blocked(self, item_id: int) -> bool:
        return any(blocked["id"] == item_id for blocked in self.blocklist)

    def on_block_tree_click(self, event):
        try:
            col = self.block_tree.identify_column(event.x)
            item = self.block_tree.identify_row(event.y)
            if self._is_block_action_click(col, item):
                item_id = self._block_tree_item_id(item)
                self._remove_from_blocklist(item_id)
                self.display_blocklist()
        except Exception as e:
            self.logger.exception("Error in on_block_tree_click: %s", e)
            if hasattr(self, "all_results"):
                self.run_finder()

    def display_blocklist(self):
        if not (hasattr(self, "block_tree") and self.block_tree.winfo_exists()):
            return
        self.block_tree.delete(*self.block_tree.get_children())
        for blocked_item in self.blocklist:
            self.block_tree.insert("", "end", values=self._format_blocklist_row(blocked_item))

    def block_item(self, item_id: int, name: str):
        if not self._is_item_blocked(item_id):
            self.blocklist.append({"name": name, "id": item_id})
            self.display_blocklist()
            self.apply_all_filters()

    def _config_file_dialog_types(self) -> List[Tuple[str, str]]:
        return [("JSON", "*.json")]

    def _choose_export_config_path(self) -> str:
        return filedialog.asksaveasfilename(defaultextension=".json", filetypes=self._config_file_dialog_types())

    def _choose_import_config_path(self) -> str:
        return filedialog.askopenfilename(filetypes=self._config_file_dialog_types())

    def _write_json_file(self, path: str, payload: Dict[str, Any]) -> None:
        with open(path, "w") as f:
            json.dump(payload, f, indent=2)

    def _read_json_file(self, path: str) -> Any:
        with open(path, "r") as f:
            return json.load(f)

    def _normalized_blocklist_rows(self, payload: Any) -> List[Dict[str, Any]]:
        rows: Any = payload
        if isinstance(payload, dict):
            if isinstance(payload.get("blocklist"), list):
                rows = payload.get("blocklist")
            elif isinstance(payload.get("rows"), list):
                rows = payload.get("rows")

        if not isinstance(rows, list):
            return []

        normalized: List[Dict[str, Any]] = []
        seen_ids: Set[int] = set()
        seen_names: Set[str] = set()
        for row in rows:
            if not isinstance(row, dict):
                continue
            item_id = safe_int(row.get("id"), 0)
            item_name = str(row.get("name") or "").strip()
            if item_id <= 0 or not item_name:
                continue
            name_key = item_name.lower()
            if item_id in seen_ids or name_key in seen_names:
                continue
            normalized.append({"id": item_id, "name": item_name})
            seen_ids.add(item_id)
            seen_names.add(name_key)
        return normalized

    def _refresh_blocklist_from_api(self) -> None:
        """Pull the latest blocklist from the local API and apply it.

        Silently skips on any network/parse error — flat-file config is already
        loaded at startup so the app always has a valid (possibly stale) blocklist.
        """
        try:
            import urllib.request
            import json as _json
            url = "http://127.0.0.1:3420/api/v1/local/blocklist"
            req = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=3) as resp:
                payload = _json.loads(resp.read().decode())
            rows = self._normalized_blocklist_rows(payload)
            if not rows:
                return
            self.blocklist = rows
            self.save_config()
            if hasattr(self, "blocklist_tree"):
                self.display_blocklist()
            self.apply_all_filters()
        except Exception:
            pass  # silent fallback — flat-file blocklist remains active

    def _apply_imported_config_state(self, imported: Dict[str, Any]) -> None:
        self.config = imported
        if imported.get("remote_api_base_url"):
            self.remote_base_mode = _remote_base_mode_from_config(imported)
            self.remote_api_base_url = str(imported["remote_api_base_url"]).strip().rstrip("/")
        self.config["vps_sync_answered"] = ""  # imported lists: ask again before anything goes to the VPS
        self.blocklist = imported.get("blocklist", [])
        self.alerts = imported.get("alerts", [])
        self.favorites = imported.get("favorites", [])
        self.hidden_potions = imported.get("hidden_potions", {})
        self.min_potion_profit = imported.get("min_potion_profit", 250000)
        self.notification_sound = imported.get("notification_sound", "")
        self.volume_spike_multiplier = imported.get("volume_spike_multiplier", 5.0)
        self.colors = imported.get("colors", self.default_colors.copy())

    def _sync_imported_config_widgets(self) -> None:
        if hasattr(self, "min_profit_entry"):
            self.min_profit_entry.delete(0, tk.END)
            self.min_profit_entry.insert(0, str(self.min_potion_profit))
        if hasattr(self, "sound_entry"):
            self.sound_entry.delete(0, tk.END)
            self.sound_entry.insert(0, self.notification_sound)
        if hasattr(self, "spike_multiplier_entry"):
            self.spike_multiplier_entry.delete(0, tk.END)
            self.spike_multiplier_entry.insert(0, str(self.volume_spike_multiplier))

    def export_config(self):
        path = self._choose_export_config_path()
        if not path:
            return
        self.save_config()
        self._write_json_file(path, self.config)
        messagebox.showinfo("Success", "Config exported!")

    def _blocklist_dialog_types(self) -> List[Tuple[str, str]]:
        return [("CSV", "*.csv"), ("JSON", "*.json")]

    def _list_io_name_helpers(self) -> Tuple[Any, Any]:
        """(name_of, id_of) over the loaded item list, for CSV/JSON list import and export."""
        item_map = getattr(self, "item_map", {}) or {}
        by_name: Dict[str, int] = {}
        for iid, item in item_map.items():
            key = str((item or {}).get("name") or "").strip().lower()
            if key:
                by_name.setdefault(key, safe_int(iid, 0))
        name_of = lambda iid: str((item_map.get(iid) or {}).get("name") or "")  # noqa: E731
        id_of = lambda name: by_name.get(str(name or "").strip().lower(), 0)  # noqa: E731
        return name_of, id_of

    def _read_list_import_file(self, path: str) -> Tuple[List[Dict[str, Any]], int]:
        """``{id, name}`` rows and a skipped count from a CSV (item_id,name) or JSON list file; names are filled in when missing."""
        from app.backend.vps_list_sync import list_from_text
        name_of, id_of = self._list_io_name_helpers()
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            text = f.read()
        rows, skipped = list_from_text(text, path.lower().endswith(".json"), id_of)
        for row in rows:
            if not row.get("name"):
                row["name"] = name_of(row["id"]) or f"Item {row['id']}"
        return rows, skipped

    def _list_status(self, scope: str, text: str) -> None:
        label = getattr(self, "vps_sync_status_label", None)
        if label is not None:
            try:
                label.configure(text=text)
            except Exception:
                pass

    def _sync_list_after_edit(self, scope: str) -> str:
        """Sync one list with the server in use after a local import, so the website follows; returns a status sentence."""
        if self._remote_sync_waits():
            return "Not synced with the VPS yet: press Sync and choose which data to keep first."
        self.run_vps_list_sync("merge", [scope], quiet=True)
        return f"Syncing with {'the local website' if self.remote_base_mode == 'local' else 'your VPS account'} in the background."

    def export_blocklist(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=self._blocklist_dialog_types())
        if not path:
            return
        rows = self._normalized_blocklist_rows(self.blocklist)
        if path.lower().endswith(".json"):
            self._write_json_file(path, {"blocklist": rows})
        else:
            from app.backend.vps_list_sync import blocklist_to_csv
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(blocklist_to_csv(rows))
        messagebox.showinfo("Blocklist Export", f"Exported {len(rows)} blocked items.")

    def import_blocklist(self):
        """Always merges into the current blocklist; items already blocked are skipped and counted."""
        from app.backend.vps_list_sync import merge_list_rows
        path = filedialog.askopenfilename(filetypes=self._blocklist_dialog_types())
        if not path:
            return
        try:
            rows, skipped = self._read_list_import_file(path)
        except Exception as exc:
            messagebox.showerror("Blocklist Import", f"Could not read the file: {exc}")
            return
        if not rows:
            messagebox.showwarning(
                "Blocklist Import",
                "No valid rows found. Expected a CSV with item_id,name columns, a JSON list of "
                "{id,name} objects, or {'blocklist': [...]}.",
            )
            return
        merged, added, dupes = merge_list_rows(self._normalized_blocklist_rows(self.blocklist), rows)
        self.blocklist = self._normalized_blocklist_rows(merged)
        self.display_blocklist()
        self.apply_all_filters()
        self.save_config()
        msg = f"Added {added}, skipped {dupes} duplicates. Total: {len(self.blocklist)}."
        if skipped:
            msg += f"\n{skipped} rows skipped (no valid item)."
        msg += "\n" + self._sync_list_after_edit("blocklist")
        messagebox.showinfo("Blocklist Import", msg)

    def clear_blocklist(self):
        if not self.blocklist:
            return
        if not messagebox.askyesno("Clear blocklist", f"Remove all {len(self.blocklist)} blocked items?\n\nSync to the VPS afterwards to remove them there too."):
            return
        self.blocklist = []
        self.display_blocklist()
        self.apply_all_filters()
        self.save_config()

    def export_favorites(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=self._blocklist_dialog_types())
        if not path:
            return
        from app.backend.vps_list_sync import favorites_rows, favorites_to_csv
        name_of, _id_of = self._list_io_name_helpers()
        if path.lower().endswith(".json"):
            self._write_json_file(path, {"favorites": favorites_rows(self.favorites, name_of)})
        else:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(favorites_to_csv(self.favorites, name_of))
        messagebox.showinfo("Favorites Export", f"Exported {len(self.favorites)} favorites.")

    def import_favorites(self):
        """Always merges: favorites not yet in the list are added, existing ones are skipped."""
        path = filedialog.askopenfilename(filetypes=self._blocklist_dialog_types())
        if not path:
            return
        try:
            rows, skipped = self._read_list_import_file(path)
        except Exception as exc:
            messagebox.showerror("Favorites Import", f"Could not read the file: {exc}")
            return
        if not rows:
            messagebox.showwarning("Favorites Import", "No valid rows found. Expected a CSV with item_id,name columns or a JSON list.")
            return
        have = {safe_int(f.get("id") if isinstance(f, dict) else f, 0) for f in self.favorites}
        added = dupes = unknown = 0
        item_map = getattr(self, "item_map", {}) or {}
        for row in rows:
            iid = safe_int(row["id"], 0)
            if iid in have:
                dupes += 1
            elif item_map and iid not in item_map:
                unknown += 1
            else:
                have.add(iid)
                self.favorites.append(iid)
                added += 1
        self.save_config()
        try:
            self.refresh_favorites()
        except Exception as exc:
            self.logger.debug("refresh_favorites after import failed: %s", exc)
        msg = f"Added {added}, skipped {dupes} duplicates. Total: {len(self.favorites)}."
        if skipped or unknown:
            msg += f"\n{skipped + unknown} rows skipped (no valid item)."
        msg += "\n" + self._sync_list_after_edit("favorites")
        messagebox.showinfo("Favorites Import", msg)

    def import_config(self):
        path = self._choose_import_config_path()
        if not path:
            return
        imported = self._read_json_file(path)
        self._apply_imported_config_state(imported)
        self.apply_styles()
        self.display_blocklist()
        self.display_alerts()
        self._sync_imported_config_widgets()
        self.load_filter_values()
        self.refresh_favorites()
        messagebox.showinfo("Success", "Config imported! Restart recommended.")

    def _build_margin_chart_series(
        self,
        points: List[Dict[str, Any]],
        ma_period: int,
    ) -> Tuple[
        List[dt.datetime],
        List[Optional[int]],
        List[Optional[int]],
        List[Optional[int]],
        List[int],
        List[Optional[float]],
        List[Optional[float]],
        List[Optional[float]],
    ]:
        timestamps: List[dt.datetime] = []
        low_prices: List[Optional[int]] = []
        high_prices: List[Optional[int]] = []
        margins: List[Optional[int]] = []
        volumes: List[int] = []
        ma_low: List[Optional[float]] = []
        ma_high: List[Optional[float]] = []
        ma_volume: List[Optional[float]] = []

        for i, point in enumerate(points[-168:]):
            if point.get("timestamp"):
                timestamps.append(dt.datetime.fromtimestamp(point["timestamp"]))
            low = safe_int(point.get("avgLowPrice", 0))
            high = safe_int(point.get("avgHighPrice", 0))
            vol_high = safe_int(point.get("highPriceVolume", 0))
            vol_low = safe_int(point.get("lowPriceVolume", 0))
            low_prices.append(low if low > 0 else None)
            high_prices.append(high if high > 0 else None)
            margins.append(high - low if high > 0 and low > 0 else None)
            volumes.append(vol_high + vol_low)

            if i >= ma_period - 1:
                slice_low = low_prices[i - ma_period + 1:i + 1]
                non_none_low = [value for value in slice_low if value is not None]
                ma_low.append((sum(non_none_low) / len(non_none_low)) if non_none_low else None)

                slice_high = high_prices[i - ma_period + 1:i + 1]
                non_none_high = [value for value in slice_high if value is not None]
                ma_high.append((sum(non_none_high) / len(non_none_high)) if non_none_high else None)

                slice_volume = volumes[i - ma_period + 1:i + 1]
                ma_volume.append(sum(slice_volume) / ma_period)
            else:
                ma_low.append(None)
                ma_high.append(None)
                ma_volume.append(None)

        return timestamps, low_prices, high_prices, margins, volumes, ma_low, ma_high, ma_volume

    def _compute_volume_trend(self, volumes: List[int]) -> List[Optional[float]]:
        if not volumes:
            return []
        x = np.arange(len(volumes))
        y = np.array(volumes)
        mask = ~np.isnan(y)
        if np.sum(mask) >= 2:
            slope, intercept = np.polyfit(x[mask], y[mask], 1)
            trend = slope * x + intercept
            return trend.tolist()
        return [None] * len(volumes)

    def show_margin_chart(self, item_id: int):
        name = str(self.item_name_map.get(item_id, "") or "").strip()
        self._open_local_dashboard_charts(item_id=item_id, item_name=name)

    def _set_tab_visible(self, frame: tk.Widget, visible: bool) -> None:
        frame_id = str(frame)
        label = self._tab_labels.get(frame_id, "Tab")
        try:
            state = str(self.notebook.tab(frame_id, "state"))
        except Exception:
            try:
                self.notebook.add(frame, text=label)
                state = "normal"
            except Exception:
                return

        if visible:
            if state == "hidden":
                try:
                    self.notebook.tab(frame_id, state="normal")
                    self.notebook.tab(frame_id, text=label)
                except Exception:
                    self.notebook.add(frame, text=label)
        else:
            if state != "hidden":
                self.notebook.tab(frame_id, state="hidden")

    def _apply_compact_tabs_mode(self) -> None:
        if not getattr(self, "_focus_tabs_enabled", False):
            return
        compact = bool(self.compact_tabs_mode_var.get()) if hasattr(self, "compact_tabs_mode_var") else False
        core_frames = {
            str(self.flipping_frame),
            str(self.fav_alert_frame),
            str(self.analytics_hub_frame),
            str(self.slot_advisor_frame),
        }
        all_frames = [
            self.flipping_frame,
            self.fav_alert_frame,
            self.analytics_hub_frame,
            self.slot_advisor_frame,
            self.conversion_frame,
        ]
        for frame in all_frames:
            should_show = True if not compact else (str(frame) in core_frames)
            self._set_tab_visible(frame, should_show)

        selected = self._selected_notebook_tab()
        if compact and selected and selected not in core_frames:
            self.notebook.select(self.flipping_frame)

    def toggle_compact_tabs_mode(self) -> None:
        if not getattr(self, "_focus_tabs_enabled", False):
            return
        self._apply_compact_tabs_mode()
        self.save_config()
        self._on_tab_changed()

    # ──────────────────────────────────────────────────────────────────────
    # Tab-driven auto-refresh
    # ──────────────────────────────────────────────────────────────────────
    def _auto_refresh_job_attrs(self) -> List[str]:
        return [
            "job_potions", "job_sapling", "job_fav", "job_alert",
            "_analytics_auto_job", "_dip_auto_job", "_dump_auto_job",
            "_slot_auto_job", "_snipe_auto_job", "_conv_auto_job",
            "_mi_auto_job", "_slot_pred_auto_job", "_web_alert_poll_job",
        ]

    def _cancel_auto_refresh_job(self, attr: str) -> None:
        job = getattr(self, attr, None)
        if not job:
            return
        try:
            self.root.after_cancel(job)
        except Exception:
            self.logger.debug("Auto-refresh job already cancelled/invalid: %s", attr, exc_info=True)
        setattr(self, attr, None)

    def _stop_all_auto_refresh(self):
        """Cancel every pending auto-refresh job across all tabs."""
        for attr in self._auto_refresh_job_attrs():
            self._cancel_auto_refresh_job(attr)

    def _selected_notebook_tab(self) -> Optional[str]:
        try:
            return str(self.notebook.select())
        except Exception:
            return None

    def _tab_activation_map(self) -> Dict[str, Callable[[], None]]:
        return {
            str(self.flipping_frame): self._flip_tab_activate,
            str(self.fav_alert_frame): self._fav_alert_tab_activate,
            str(self.analytics_hub_frame): self._analytics_hub_tab_activate,
            str(self.slot_advisor_frame): self._slot_tab_activate,
            str(self.conversion_frame): self._conv_auto_toggle,
            str(self.runelite_dashboard_frame): lambda: getattr(self, "runelite_dashboard_refresh", lambda: None)(),
        }

    def _fav_alert_tab_activate(self) -> None:
        try:
            selected_inner = str(self.fav_alert_notebook.select())
        except Exception:
            selected_inner = str(self.favorites_frame)

        if selected_inner == str(self.alerter_frame):
            self.toggle_alert_auto()
        else:
            self.toggle_fav_auto()

    def _on_fav_alert_subtab_changed(self, _event=None) -> None:
        selected = self._selected_notebook_tab()
        if selected == str(self.fav_alert_frame):
            self._on_tab_changed()

    def _analytics_hub_tab_activate(self) -> None:
        try:
            selected_inner = str(self.analytics_hub_notebook.select())
        except Exception:
            selected_inner = str(self.analytics_frame)

        if selected_inner == str(self.dip_frame):
            self._dip_auto_toggle()
        elif selected_inner == str(self.dump_frame):
            self._dump_auto_toggle()
        elif selected_inner == str(self.snipe_frame):
            self._snipe_auto_toggle()
        elif selected_inner == str(self.market_intel_frame):
            self._mi_auto_toggle()
        else:
            self._analytics_auto_toggle()

    def _on_analytics_hub_subtab_changed(self, _event=None) -> None:
        selected = self._selected_notebook_tab()
        if selected == str(self.analytics_hub_frame):
            self._on_tab_changed()

    def _on_tab_changed(self, _event=None):
        """Called when the user switches notebook tabs (or on initial load).
        Stops ALL auto-refreshes, then starts only the newly visible tab's refresh.
        """
        self._stop_all_auto_refresh()
        # Global kill-switch: when _AUTO_REFRESH_DISABLED is True all tab auto-refresh
        # is suppressed. Flip the class flag to False to re-enable.
        if self._AUTO_REFRESH_DISABLED:
            self._cancel_auto_refresh_job("auto_job")
            if getattr(self, "auto_var", None) and self.auto_var.get() and self._selected_notebook_tab() == str(self.flipping_frame):
                self.auto_refresh()  # the user switched it on: go on when they come back to the Flipping tab
            return
        selected = self._selected_notebook_tab()
        if not selected:
            return

        fn = self._tab_activation_map().get(selected)
        if fn:
            fn()

    def _on_conversion_tab_selected(self, _event=None) -> None:
        """Auto-run Conversion scan whenever the Conversion tab is opened."""
        try:
            selected = str(self.notebook.select())
            conv_tab = str(self.conversion_frame)
        except Exception:
            return
        if selected != conv_tab:
            return
        now = time.time()
        last = getattr(self, "_conv_last_auto_trigger_ts", 0.0)
        if now - last < 1.5:
            return
        self._conv_last_auto_trigger_ts = now
        try:
            self.root.after(10, self.run_conversion_scan)
        except Exception:
            self.logger.exception("Failed to auto-run conversion scan on tab select")

    def _flip_tab_activate(self):
        """Trigger a single Flipping scan when the tab is opened."""
        self.run_finder()

    def _potions_tab_activate(self):
        """Start both Potions and SeedSaplings auto-refresh when that tab is opened."""
        self.toggle_potions_auto()
        self.toggle_sapling_auto()

    def _slot_tab_activate(self):
        """Start GE slot scan auto-refresh and predictor auto-refresh for the slot tab."""
        self._slot_auto_toggle()
        self._slot_pred_auto_toggle()

    def _start_watchdog(self) -> None:
        """Spawn a lightweight daemon thread that logs app health every 10 s.
        Writes to crash.log if an unexpected condition is detected.
        Stops cleanly when self._app_running becomes False.
        """
        import traceback as _tb

        def _watchdog_loop():
            baseline = threading.active_count()
            self.logger.info("[WATCHDOG] Started — baseline thread count: %d", baseline)
            while self._app_running:
                try:
                    active = threading.active_count()
                    db_ok  = self._db_alive
                    self.logger.debug(
                        "[WATCHDOG] threads=%d  db_alive=%s", active, db_ok
                    )
                    # If thread count drops well below baseline a daemon crashed silently
                    if active < max(2, baseline - 3):
                        msg = (
                            f"[WATCHDOG] WARNING: thread count dropped to {active} "
                            f"(baseline {baseline}). Possible silent crash."
                        )
                        self.logger.warning(msg)
                        try:
                            with open(CRASH_LOG_FILE, "a", encoding="utf-8") as _f:
                                _f.write(f"\n{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
                        except OSError as e:
                            self.logger.warning("Watchdog failed to append crash log: %s", e)
                except Exception as _wde:
                    self.logger.warning("[WATCHDOG] loop error: %s", _wde)
                time.sleep(300)
            self.logger.info("[WATCHDOG] Normal shutdown — exiting watchdog.")
            try:
                with open(CRASH_LOG_FILE, "a", encoding="utf-8") as _f:
                    _f.write(
                        f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} "
                        "[WATCHDOG] Normal shutdown.\n"
                    )
            except OSError as e:
                self.logger.warning("Watchdog failed to append normal shutdown log: %s", e)

        t = threading.Thread(target=_watchdog_loop, daemon=True, name="Watchdog")
        t.start()

    def cleanup(self):
        """Cancel all running timers and cleanup resources before closing."""
        with self._proc_lock:
            self._closing = True  # an in-flight worker must not start another service
        for label, attr, _ in self._LOCAL_SERVICES.values():
            proc = getattr(self, attr, None)
            if not proc:
                continue
            self.logger.info("Stopping the %s...", label)
            try:
                _stop_process_tree(proc)
            except Exception as stop_err:
                self.logger.warning("Error stopping the %s: %s", label, stop_err)

        try:
            # Signal background threads to stop before we close anything
            self._app_running = False
            # Stop timeseries collector FIRST — it holds a long-lived reference to self.conn
            self._ts_running = False
            # Tell all background DB users not to start new transactions
            self._db_alive = False
            # Avoid blocking the Tk main thread during shutdown.
            if threading.current_thread() is not threading.main_thread():
                # Give any in-flight DB writes a moment to complete when not on UI thread.
                time.sleep(1.2)
            else:
                self.logger.debug("Skipping blocking shutdown wait on UI thread.")
            # Cancel all auto-refresh timers
            for job_attr in [
                "time_job", "auto_job",
                "job_potions", "job_sapling", "job_fav", "job_alert",
                "_analytics_auto_job", "_dip_auto_job", "_dump_auto_job",
                "_slot_auto_job", "_snipe_auto_job", "_conv_auto_job",
                "_mi_auto_job", "_slot_pred_auto_job", "_web_alert_poll_job",
                "_connection_monitor_job"
            ]:
                if hasattr(self, job_attr):
                    try:
                        job_id = getattr(self, job_attr)
                        if job_id:
                            self.root.after_cancel(job_id)
                    except Exception:
                        self.logger.debug("Cleanup: timer cancel skipped for %s", job_attr, exc_info=True)
            # Close discord notifier if running
            if hasattr(self, "discord_notifier"):
                try:
                    self.discord_notifier.stop()
                except Exception:
                    self.logger.debug("Cleanup: discord notifier stop failed", exc_info=True)
            # Keep requests_cache installed during shutdown. Uninstalling here can
            # race in-flight API requests from background workers and destabilize
            # teardown on Windows.
            # Close database connection if open
            if hasattr(self, "conn") and self.conn:
                try:
                    self.conn.close()
                except Exception:
                    self.logger.debug("Cleanup: DB close skipped", exc_info=True)
            self.logger.info("Application cleanup completed")
        except Exception as e:
            self.logger.exception("Error during cleanup: %s", e)

    def _flip_tracker_rows_for_status(self, status_filter: str) -> List[Tuple[Any, ...]]:
        cur = self.conn.cursor()
        if status_filter == "Open":
            return cur.execute(
                "SELECT id,name,status,buy,sell,qty,profit_unit,est_profit,roi_pct,notes,ts "
                "FROM flips WHERE COALESCE(status,'open')='open' AND timeframe!='recipe' " + self._flip_world_sql() + " ORDER BY ts DESC"
            ).fetchall()
        if status_filter == "Closed":
            return cur.execute(
                "SELECT id,name,status,buy,sell,qty,profit_unit,est_profit,roi_pct,notes,ts "
                "FROM flips WHERE status='closed' AND timeframe!='recipe' " + self._flip_world_sql() + " ORDER BY ts DESC"
            ).fetchall()
        return cur.execute(
            "SELECT id,name,status,buy,sell,qty,profit_unit,est_profit,roi_pct,notes,ts "
            "FROM flips WHERE timeframe!='recipe' " + self._flip_world_sql() + " ORDER BY ts DESC"
        ).fetchall()

    def _format_flip_tracker_row(self, row: Tuple[Any, ...]) -> Tuple[str, Tuple[str, ...], Optional[float], Optional[float]]:
        rid, name, status, buy, sell, qty, ppu, est, roi, notes, ts = row
        status = status or "open"
        date_str = datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M") if ts else ""
        buy_str = f"{buy:,}" if buy else "-"
        sell_str = f"{sell:,}" if sell else "-"
        ppu_str = f"{ppu:,}" if ppu else "-"
        est_str = f"{est:,}" if est else "-"
        roi_str = f"{roi:.1f}%" if roi is not None else "-"
        qty_str = f"{qty:,}" if qty else "-"
        notes_str = notes or ""

        tag = "open" if status == "open" else "closed"
        if est is not None and est > 0:
            tag = "profit"
        elif est is not None and est < 0:
            tag = "loss"

        values = (
            name,
            status.capitalize(),
            buy_str,
            sell_str,
            qty_str,
            ppu_str,
            est_str,
            roi_str,
            notes_str,
            date_str,
        )
        return str(rid), values, est, roi

    def _recipe_tracker_rows(self) -> List[Tuple[Any, ...]]:
        cur = self.conn.cursor()
        return cur.execute(
            "SELECT id,name,buy,sell,qty,profit_unit,est_profit,roi_pct,notes,ts "
            "FROM flips WHERE timeframe='recipe' ORDER BY est_profit DESC"
        ).fetchall()

    def _recipe_items_from_notes(self, notes: Optional[str]) -> Tuple[str, str]:
        buy_item = ""
        sell_item = ""
        for part in (notes or "").split(";"):
            if part.startswith("buy="):
                buy_item = part[4:]
            elif part.startswith("sell="):
                sell_item = part[5:]
        return buy_item, sell_item

    def _format_recipe_tracker_row(self, row: Tuple[Any, ...]) -> Tuple[str, Tuple[Any, ...], Optional[float]]:
        rid, name, buy, sell, qty, ppu, est, roi, notes, ts = row
        buy_item, sell_item = self._recipe_items_from_notes(notes)
        date_str = datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M") if ts else ""
        tag = "recipe_profit" if (est or 0) >= 0 else "recipe_loss"
        values = (
            name,
            buy_item,
            sell_item,
            f"{buy:,}" if buy else "-",
            f"{sell:,}" if sell else "-",
            f"{qty:,}" if qty else "-",
            f"{ppu:,}" if ppu else "-",
            f"{est:,}" if est else "-",
            f"{roi:.1f}%" if roi is not None else "-",
            date_str,
        )
        return str(rid), values, est, tag

    def _main_profit_summary_from_runelite(self) -> Tuple[int, int]:
        """(flip count, total profit) from the Ryurex plugin's own flip log."""
        try:
            rows, _note = self._ryurex_plugin_flip_rows()
            return len(rows), sum(safe_int(row[6], 0) for row in rows)
        except Exception:
            self.logger.debug("Failed to compute main RuneLite profit summary", exc_info=True)
            return 0, 0

    def _leaderboard_profit_summary_from_tracker(self) -> Tuple[int, int]:
        if not getattr(self, "conn", None):
            return 0, 0
        try:
            cur = self.conn.cursor()
            rows = cur.execute(
                "SELECT COUNT(*), COALESCE(SUM(est_profit),0) "
                "FROM flips WHERE timeframe NOT IN ('recipe','import','synced','runelite') AND status='closed' " + self._flip_world_sql()
            ).fetchone()
            return safe_int(rows[0], 0), safe_int(rows[1], 0)
        except Exception:
            self.logger.debug("Failed to compute leaderboard tracker summary", exc_info=True)
            return 0, 0

    def _refresh_profit_split_labels(self) -> None:
        try:
            if not hasattr(self, "ft_main_profit_lbl") or not hasattr(self, "ft_leaderboard_profit_lbl"):
                return
            main_count, main_profit = self._main_profit_summary_from_runelite()
            lb_count, lb_profit = self._leaderboard_profit_summary_from_tracker()
            self.ft_main_profit_lbl.config(text=f"Main (RuneLite): {main_profit:,} gp ({main_count} flips)")
            self.ft_leaderboard_profit_lbl.config(text=f"Leaderboard (Tracked): {lb_profit:,} gp ({lb_count} closed)")
        except Exception:
            self.logger.exception("Failed refreshing profit split labels")

    def load_flip_tracker(self):
        """Load/refresh flips (non-recipe) from the DB into the tracker treeview."""
        if not getattr(self, "conn", None):
            return
        try:
            filt = getattr(self, "ft_filter_var", None)
            status_filter = filt.get() if filt else "All"
            from app.backend.flip_grouping import group_partial_fills
            rows, self._ft_group_ids = group_partial_fills(self._flip_tracker_rows_for_status(status_filter))

            self.ft_tree.delete(*self.ft_tree.get_children())

            total_profit = 0
            roi_list = []
            for row in rows:
                rid, values, est, roi = self._format_flip_tracker_row(row)
                tag = "open"
                if est is not None and est > 0:
                    tag = "profit"
                elif est is not None and est < 0:
                    tag = "loss"
                elif str(values[1]).lower() == "closed":
                    tag = "closed"

                self.ft_tree.insert("", "end", iid=rid, values=values, tags=(tag,))
                if est:
                    total_profit += est
                if roi is not None:
                    roi_list.append(roi)

            avg_roi = sum(roi_list) / len(roi_list) if roi_list else 0.0
            self.ft_total_lbl.config(text=f"Flips: {len(rows)}")
            self.ft_profit_lbl.config(text=f"Total Profit: {total_profit:,} gp")
            self.ft_avg_roi_lbl.config(text=f"Avg ROI: {avg_roi:.2f}%")
            self._refresh_profit_split_labels()

        except Exception as e:
            self.logger.exception("load_flip_tracker error: %s", e)

        # Also refresh the Recipes table below
        self.load_recipe_tracker()

    def load_recipe_tracker(self):
        """Load/refresh recipe entries (timeframe='recipe') into the recipe treeview."""
        if not getattr(self, "conn", None) or not hasattr(self, "ft_recipe_tree"):
            return
        try:
            rows = self._recipe_tracker_rows()

            self.ft_recipe_tree.delete(*self.ft_recipe_tree.get_children())

            total_profit = 0
            for row in rows:
                rid, values, est, tag = self._format_recipe_tracker_row(row)
                self.ft_recipe_tree.insert("", "end", iid=rid, values=values, tags=(tag,))
                if est:
                    total_profit += est

            self.ft_recipe_total_lbl.config(
                text=f"Recipes: {len(rows)}  |  Total Profit: {total_profit:,} gp"
            )
        except Exception as e:
            self.logger.exception("load_recipe_tracker error: %s", e)

    def _recipe_sort(self, col: str):
        """Sort the recipe treeview by column."""
        items = [(self.ft_recipe_tree.set(k, col), k)
                 for k in self.ft_recipe_tree.get_children("")]
        if self._recipe_sort_col == col:
            self._recipe_sort_asc = not self._recipe_sort_asc
        else:
            self._recipe_sort_col = col
            self._recipe_sort_asc = True
        def _key(x):
            v = x[0]
            try:
                return float(v.replace(",", "").replace("%", "").replace("-", "0"))
            except Exception:
                return v.lower()
        items.sort(key=_key, reverse=not self._recipe_sort_asc)
        for idx, (_, k) in enumerate(items):
            self.ft_recipe_tree.move(k, "", idx)

    def _tracker_import(self):
        """Import RuneLite GE JSON then refresh tracker."""
        self.import_runelite_json()
        self.load_flip_tracker()

    def _runelite_recipe_map(self) -> Dict[int, Tuple[int, str]]:
        recipe_map: Dict[int, Tuple[int, str]] = {}
        for potion in POTIONS:
            recipe_map[potion["id3"]] = (potion["id4"], f"{potion['name']} (3)→(4)")
        for tree in TREE_DATA:
            recipe_map[tree["id_seed"]] = (tree["id_sap"], f"{tree['name']} seed→sapling")
        return recipe_map

    def _show_runelite_sync_success(self, path, file_ts: int, flip_count: int, recipe_count: int) -> None:
        self.logger.info(
            "RuneLite sync: %d flips, %d recipes from %s",
            flip_count, recipe_count, path.name
        )
        messagebox.showinfo(
            "RuneLite Sync Complete",
            f"Character:  {path.stem}\n"
            f"File updated:  {datetime.fromtimestamp(file_ts).strftime('%Y-%m-%d %H:%M')}\n\n"
            f"Flips synced:    {flip_count}\n"
            f"Recipes synced:  {recipe_count}"
        )

    def _live_connection(self):
        """(base url, api key) of the live Ryurex site when the API connection is switched on, else None."""
        base = str(getattr(self, "remote_api_base_url", "")).strip().rstrip("/")
        key = str(getattr(self, "user_api_key", "")).strip()
        if bool(getattr(self, "api_connection_enabled", False)) and base.startswith("https://") and key:
            return base, key
        return None

    def _ryurex_plugin_flip_rows(self) -> Tuple[List[Tuple[Any, ...]], str]:
        """Finished flips from the Ryurex RuneLite plugin's own log (plugin-data/ryurex-flipper/flips.json), as flip rows.

        Returns (rows, note); rows is empty when the plugin has no log yet.
        Profit is worked out here after the 2% GE tax, the same way the other import does it.
        """
        import pathlib
        folder = pathlib.Path.home() / ".runelite" / "plugin-data" / "ryurex-flipper"
        # One file per account (flips-<id>.json) since the plugin went per-account; flips.json is the older single log.
        files = sorted(folder.glob("flips-*.json")) + [folder / "flips.json"]
        flips: List[Any] = []
        found = False
        for path in files:
            if path.name == "flips-accounts.json" or not path.exists():
                continue
            found = True
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception as exc:
                return [], f"Could not read the Ryurex plugin log {path.name}: {exc}"
            if isinstance(data, list):
                flips.extend(data)
        if not found:
            return [], f"The Ryurex plugin has no flip log yet ({folder})."
        names: Dict[int, str] = {}
        try:
            for m in get_json("mapping", "RYUREXUltimateFlipper - Mapping") or []:
                names[int(m.get("id"))] = str(m.get("name") or "")
        except Exception as exc:
            self.logger.debug("Item names unavailable for plugin import: %s", exc)
        rows: List[Tuple[Any, ...]] = []
        for f in flips if isinstance(flips, list) else []:
            if not isinstance(f, dict) or not f.get("account"):
                continue                    # the developer simulator writes flips with no account: not real trades
            try:
                iid, qty = int(f["itemId"]), int(f["qty"])
                buy, sell, ts = int(f["buy"]), int(f["sell"]), int(f["ts"])
            except (KeyError, TypeError, ValueError):
                continue
            if iid <= 0 or qty <= 0 or buy <= 0 or sell <= 0:
                continue
            ppu = sell - resale_cost(sell, names.get(iid)) - buy
            est = ppu * qty
            roi = (ppu / buy * 100.0) if buy > 0 else 0.0
            rows.append((iid, names.get(iid) or f"Item {iid}", buy, sell, ppu, qty, est, roi, 0, 0, "import", ts, "closed",
                         self.HCW_NOTE_TAG if str(f.get("account", "")).endswith("__hc") else ""))
        return rows, ""

    def _persist_ryurex_plugin_rows(self, rows: List[Tuple[Any, ...]]) -> None:
        """Replace the imported flips only; rows from other sources are left alone. Flips you deleted stay deleted, and a
        trade that was already added from the VPS is not added again."""
        from app.backend import flip_sync
        rows = flip_sync.rows_to_import(self.conn, rows)
        cur = self.conn.cursor()
        cur.execute("DELETE FROM flips WHERE timeframe='import'")
        if rows:
            cur.executemany(
                "INSERT INTO flips (item_id,name,buy,sell,profit_unit,qty,est_profit,"
                "roi_pct,vol_buy,vol_sell,timeframe,ts,status,notes) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                rows,
            )
        self.conn.commit()

    def sync_from_runelite(self):
        """Pull your finished flips from the Ryurex RuneLite plugin's own flip log.

        The plugin is the only source: no other RuneLite plugin's files are read."""
        rows, note = self._ryurex_plugin_flip_rows()
        if rows and getattr(self, "conn", None):
            try:
                self._persist_ryurex_plugin_rows(rows)
                self.load_flip_tracker()
                messagebox.showinfo("RuneLite Sync Complete",
                                    f"Source:  Ryurex RuneLite plugin\n\nFlips synced:  {len(rows)}")
                self._sync_after_runelite_import()
            except Exception as exc:
                self.logger.exception("Ryurex plugin sync DB error: %s", exc)
                messagebox.showerror("RuneLite Sync", f"Database error:\n{exc}")
            return
        messagebox.showinfo(
            "RuneLite Sync",
            (note or "The Ryurex plugin has not recorded any finished flips yet.") + "\n\n"
            "Finish a buy and a sell in the Grand Exchange with the Ryurex Flipper plugin running, then sync again.",
        )

    def _sync_all(self) -> None:
        """Comprehensive sync triggered by the main ⟳ Sync button.

        Runs ALL sync operations in a background thread and shows a single
        summary dialog listing every component that was synced.
        """
        def _bg() -> None:
            summary: List[str] = []

            # 1. Ryurex RuneLite plugin flips → flips DB
            try:
                rl_result = self._sync_runelite_silent()
                summary.append(rl_result)
            except Exception as exc:
                self.logger.warning("Sync-all: RuneLite import failed: %s", exc)
                summary.append(f"⬜ RuneLite:  error ({exc})")

            # 2. Web alerts from DB (posted via /api/v1/add-alert web UI)
            try:
                alert_result = self._import_pending_web_alerts_silent()
                summary.append(alert_result if alert_result else "⬜ Web Alerts:  none pending")
            except Exception as exc:
                self.logger.warning("Sync-all: alert import failed: %s", exc)
                summary.append(f"⬜ Web Alerts:  error ({exc})")

            # 3. LP web favorites → merge into app favorites
            try:
                fav_result = self._import_lp_favorites_from_config_silent()
                summary.append(fav_result if fav_result else "⬜ Favorites:  up to date")
            except Exception as exc:
                self.logger.warning("Sync-all: favorites import failed: %s", exc)
                summary.append(f"⬜ Favorites:  error ({exc})")

            # 3b. Lists, presets and filters both ways with the local website or the VPS account; with the VPS also flips.
            #     When the user still has to choose which data to keep, the question opens here.
            name = "Local website" if self.remote_base_mode == "local" else "VPS"
            done_evt = threading.Event()
            box: Dict[str, Any] = {}

            def _lists_done(lines, ok):
                box["lines"], box["ok"] = lines, ok
                done_evt.set()

            self.root.after(0, lambda: self.run_vps_list_sync("merge", quiet=True, ask=True, on_done=_lists_done))
            while not done_evt.wait(180) and self._sync_busy():
                pass  # the question is open, or a large sync is running
            if done_evt.is_set():
                summary.append(("✅ " if box.get("ok") else "⬜ ") + f"{name}:  " + "; ".join(box.get("lines", [])))
            else:
                summary.append(f"⬜ {name}:  timed out")

            # 3c. The Docker container of this edition, when it runs
            try:
                lines = self._sync_container()
                if lines:
                    summary.append("✅ Docker:  " + "; ".join(lines))
            except Exception as exc:
                self.logger.warning("Sync-all: container sync failed: %s", exc)
                summary.append(f"⬜ Docker:  error ({exc})")

            # 4. Fleet results refresh (Market Intel)
            try:
                self.root.after(0, self._mi_fleet_refresh)
                summary.append("✅ Fleet results:  refreshed")
            except Exception as exc:
                self.logger.warning("Sync-all: fleet refresh failed: %s", exc)
                summary.append(f"⬜ Fleet results:  error ({exc})")

            # 5. Local API health
            try:
                import requests as _req
                r = _req.get("http://127.0.0.1:3420/health", timeout=2)
                if r.status_code == 200:
                    summary.append("✅ Local API:  online")
                else:
                    summary.append(f"⬜ Local API:  status {r.status_code}")
            except Exception:
                summary.append("⬜ Local API:  offline")

            msg = "\n".join(summary)
            self.root.after(0, lambda m=msg: messagebox.showinfo(
                "Sync Complete", f"Sync results:\n\n{m}"
            ))

        threading.Thread(target=_bg, daemon=True).start()

    def _sync_runelite_silent(self) -> str:
        """RuneLite sync without interactive dialogs, from the Ryurex plugin only. Returns a summary line."""
        rows, _note = self._ryurex_plugin_flip_rows()
        if not rows:
            return "⬜ RuneLite:  no flips yet from the Ryurex plugin"
        if not getattr(self, "conn", None):
            return "⬜ RuneLite:  database unavailable"
        try:
            self._persist_ryurex_plugin_rows(rows)
            self.root.after(0, self.load_flip_tracker)
            return f"✅ RuneLite:  {len(rows)} flips (Ryurex plugin)"
        except Exception as e:
            return f"⬜ RuneLite:  DB error ({e})"

    def _sync_after_runelite_import(self) -> None:
        """Background post-sync: pull web alerts, sync LP favorites → app favorites, refresh fleet results."""
        def _bg() -> None:
            results: List[str] = []

            # 1. Web alerts from DB (posted via /api/v1/add-alert web UI)
            try:
                alert_result = self._import_pending_web_alerts_silent()
                if alert_result:
                    results.append(alert_result)
            except Exception as exc:
                self.logger.warning("Post-sync alert import failed: %s", exc)

            # 2. LP web favorites → merge into app favorites
            try:
                fav_result = self._import_lp_favorites_from_config_silent()
                if fav_result:
                    results.append(fav_result)
            except Exception as exc:
                self.logger.warning("Post-sync favorites import failed: %s", exc)

            # 3. Fleet results refresh (Market Intel)
            try:
                self.root.after(0, self._mi_fleet_refresh)
            except Exception as exc:
                self.logger.warning("Post-sync fleet refresh failed: %s", exc)

            if results:
                msg = "\n".join(results)
                self.root.after(0, lambda m=msg: messagebox.showinfo("Sync Complete", f"Additional sync:\n{m}"))

        threading.Thread(target=_bg, daemon=True).start()

    def _import_pending_web_alerts_silent(self) -> str:
        """Import pending web_alert_requests rows into self.alerts without showing dialogs. Returns summary string."""
        try:
            if not self._db_alive or self.conn is None:
                return ""
            cur = self.conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS web_alert_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_name TEXT, item_id INTEGER DEFAULT 0,
                    buy_alert INTEGER, sell_alert INTEGER,
                    volume_spike INTEGER DEFAULT 0, notify_once INTEGER DEFAULT 1,
                    timestamp INTEGER,
                    status TEXT DEFAULT 'pending'
                )""")
            cols = {str(row[1]).lower() for row in cur.execute("PRAGMA table_info(web_alert_requests)").fetchall()}
            order_col = "created_at" if "created_at" in cols else ("timestamp" if "timestamp" in cols else "id")
            cur.execute(
                "SELECT id, item_name, item_id, buy_alert, sell_alert FROM web_alert_requests "
                f"WHERE status = 'pending' ORDER BY {order_col} ASC LIMIT 200"
            )
            rows = cur.fetchall()
            if not rows:
                return ""
            existing_ids: Set[int] = set()
            for entry in self.alerts:
                if isinstance(entry, dict):
                    existing_ids.add(safe_int(entry.get("id"), 0))
                else:
                    existing_ids.add(safe_int(entry, 0))
            imported: List[str] = []
            ids_done: List[int] = []
            for row_id, item_name, item_id, buy_alert, sell_alert in rows:
                ids_done.append(row_id)
                iid = int(item_id or 0)
                if iid and iid in existing_ids:
                    continue
                entry: Dict[str, Any] = {"id": iid, "name": str(item_name or ""), "active": True}
                if buy_alert:
                    entry["buy_alert"] = int(buy_alert)
                if sell_alert:
                    entry["sell_alert"] = int(sell_alert)
                self.alerts.append(entry)
                existing_ids.add(iid)
                imported.append(str(item_name or f"Item {iid}"))
            if ids_done:
                cur.executemany(
                    "UPDATE web_alert_requests SET status='imported' WHERE id=?",
                    [(i,) for i in ids_done],
                )
                self.conn.commit()
            self.root.after(0, self.save_config)
            if imported:
                return f"Alerts imported: {', '.join(imported[:5])}{'…' if len(imported) > 5 else ''}"
        except Exception as exc:
            self.logger.exception("_import_pending_web_alerts_silent: %s", exc)
        return ""

    def _import_lp_favorites_from_config_silent(self) -> str:
        """Read favorites from ryurex_flipper_config.json (web LP synced names) and merge into app favorites."""
        try:
            cfg_path = os.path.join(BASE_DIR, "config", "ryurex_flipper_config.json")
            if not os.path.exists(cfg_path):
                return ""
            with open(cfg_path, encoding="utf-8") as f:
                import json as _json
                cfg = _json.load(f)
            web_favs = cfg.get("favorites", [])
            if not web_favs:
                return ""
            existing_ids: Set[int] = set()
            for entry in self.favorites:
                if isinstance(entry, dict):
                    existing_ids.add(safe_int(entry.get("id"), 0))
                else:
                    existing_ids.add(safe_int(entry, 0))
            added_names: List[str] = []
            for entry in web_favs:
                if isinstance(entry, dict):
                    iid = safe_int(entry.get("id"), 0)
                    name = str(entry.get("name", "") or "")
                else:
                    iid = safe_int(entry, 0)
                    name = f"Item {iid}" if iid > 0 else ""
                if iid > 0 and iid not in existing_ids:
                    self.favorites.append(iid)
                    existing_ids.add(iid)
                    added_names.append(name or f"Item {iid}")
            if added_names:
                self.root.after(0, self.save_config)
                return f"Favorites synced from web: {', '.join(added_names[:5])}{'…' if len(added_names) > 5 else ''}"
        except Exception as exc:
            self.logger.exception("_import_lp_favorites_from_config_silent: %s", exc)
        return ""

    def _manual_flip_metrics(self, buy: int, sell: int, qty: int, name: str = "") -> Tuple[int, int, float, int]:
        ppu = sell - buy if sell and buy else 0
        tax = resale_cost(sell, name) if sell else 0
        ppu_net = ppu - tax if sell else ppu
        est = ppu_net * qty
        roi = (est / (buy * qty) * 100) if buy and qty else 0.0
        ts = int(time.time())
        return ppu_net, est, roi, ts

    def _insert_manual_flip_row(
        self,
        name: str,
        buy: int,
        sell: int,
        qty: int,
        notes: str,
        ppu_net: int,
        est: int,
        roi: float,
        ts: int,
    ) -> None:
        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO flips (item_id,name,buy,sell,profit_unit,qty,est_profit,roi_pct,"
            "vol_buy,vol_sell,timeframe,ts,status,notes) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (0, name, buy, sell, ppu_net, qty, est, roi, 0, 0, "manual", ts, "open", self._world_note(notes))
        )
        self.conn.commit()

    def flip_tracker_add_manual(self):
        """Open a dialog to manually add a flip entry."""
        dlg = tk.Toplevel(self.root)
        dlg.title("Add Flip Manually")
        dlg.grab_set()
        dlg.resizable(False, False)
        dlg.configure(bg=self.colors["background"])

        fields = [
            ("Item Name",    "name",  ""),
            ("Buy Price",    "buy",   ""),
            ("Sell Price",   "sell",  ""),
            ("Quantity",     "qty",   "1"),
            ("Notes",        "notes", ""),
        ]
        entries = {}
        for i, (label, key, default) in enumerate(fields):
            ttk.Label(dlg, text=label).grid(row=i, column=0, padx=12, pady=5, sticky="e")
            var = tk.StringVar(value=default)
            e = ttk.Entry(dlg, textvariable=var, width=22)
            e.grid(row=i, column=1, padx=12, pady=5)
            entries[key] = var

        def _save():
            try:
                name  = entries["name"].get().strip()
                buy   = safe_int(entries["buy"].get())
                sell  = safe_int(entries["sell"].get())
                qty   = safe_int(entries["qty"].get()) or 1
                notes = entries["notes"].get().strip()
            except Exception:
                messagebox.showerror("Invalid input", "Please check your values.", parent=dlg)
                return
            if not name:
                messagebox.showerror("Missing", "Item name is required.", parent=dlg)
                return

            ppu_net, est, roi, ts = self._manual_flip_metrics(buy, sell, qty, name)

            if not getattr(self, "conn", None):
                messagebox.showerror("DB Error", "Database not available.", parent=dlg)
                return
            try:
                self._insert_manual_flip_row(name, buy, sell, qty, notes, ppu_net, est, roi, ts)
                self.load_flip_tracker()
                dlg.destroy()
            except Exception as ex:
                messagebox.showerror("DB Error", str(ex), parent=dlg)

        btn_row = len(fields)
        ttk.Button(dlg, text="Save",   command=_save).grid(row=btn_row, column=0, pady=10, padx=5)
        ttk.Button(dlg, text="Cancel", command=dlg.destroy).grid(row=btn_row, column=1, pady=10, padx=5)

    def _selected_flip_tracker_ids(self) -> List[int]:
        """Selected flip ids; a grouped row stands for every partial fill in it."""
        groups = getattr(self, "_ft_group_ids", {}) or {}
        ids: List[int] = []
        for iid in self.ft_tree.selection():
            ids.extend(groups.get(str(iid), [int(iid)]))
        return ids

    def _require_flip_tracker_selection(self, ids: List[int], message: str) -> bool:
        if ids:
            return True
        messagebox.showinfo("No selection", message)
        return False

    def _toggle_flip_status_rows(self, ids: List[int]) -> None:
        cur = self.conn.cursor()
        for flip_id in ids:
            row = cur.execute("SELECT status FROM flips WHERE id=?", (flip_id,)).fetchone()
            if row:
                new_status = "closed" if (row[0] or "open") == "open" else "open"
                cur.execute("UPDATE flips SET status=? WHERE id=?", (new_status, flip_id))
        self.conn.commit()

    # Flips come back from the plugin's log and from the VPS on every sync, so deleting only the table row is not enough.
    # Deleted flips are remembered by their numbers, and every sync leaves them out.
    def _remember_deleted_flips(self, where: str = "1=1", params: Tuple[Any, ...] = ()) -> None:
        from app.backend import flip_sync
        flip_sync.remember_deleted(self.conn, where, params)

    def _delete_flip_rows(self, ids: List[int]) -> None:
        cur = self.conn.cursor()
        for flip_id in ids:
            self._remember_deleted_flips("id=?", (flip_id,))
            cur.execute("DELETE FROM flips WHERE id=?", (flip_id,))
        self.conn.commit()

    def _confirm_delete_selected_flips(self, count: int) -> bool:
        return messagebox.askyesno(
            "Delete",
            f"Delete {count} flip(s)? This cannot be undone.",
        )

    def _clear_all_flips_rows(self) -> None:
        cur = self.conn.cursor()
        self._remember_deleted_flips()
        cur.execute("DELETE FROM flips")
        self.conn.commit()

    def _ft_sort_key(self, value: str) -> Tuple[int, Any]:
        try:
            return 0, float(value.replace(",", "").replace("%", ""))
        except Exception:
            return 1, value.lower()

    def _selected_flip_tracker_iid(self) -> Optional[str]:
        sel = self.ft_tree.selection()
        if not sel:
            return None
        return sel[0]

    def _prompt_flip_note(self, current: str) -> Optional[str]:
        return simpledialog.askstring(
            "Edit Notes",
            "Enter notes for this flip:",
            initialvalue=current,
            parent=self.root,
        )

    def _update_flip_note(self, iid: str, new_note: str) -> None:
        cur = self.conn.cursor()
        cur.execute("UPDATE flips SET notes=? WHERE id=?", (new_note, int(iid)))
        self.conn.commit()
        self.ft_tree.set(iid, "Notes", new_note)

    def flip_tracker_toggle_status(self):
        """Toggle the status of selected flips between open and closed."""
        ids = self._selected_flip_tracker_ids()
        if not self._require_flip_tracker_selection(ids, "Select one or more flips first."):
            return
        if not getattr(self, "conn", None):
            return
        self._toggle_flip_status_rows(ids)
        self.load_flip_tracker()

    def flip_tracker_delete_selected(self):
        """Delete the selected flip entries after confirmation."""
        ids = self._selected_flip_tracker_ids()
        if not self._require_flip_tracker_selection(ids, "Select one or more flips first."):
            return
        if not self._confirm_delete_selected_flips(len(ids)):
            return
        if not getattr(self, "conn", None):
            return
        self._delete_flip_rows(ids)
        self.load_flip_tracker()

    def flip_tracker_clear_all(self):
        """Delete every flip entry from the database after confirmation."""
        if not messagebox.askyesno(
            "Clear All Flips",
            "This will permanently delete ALL flip entries.\nAre you sure?"
        ):
            return
        if not getattr(self, "conn", None):
            return
        try:
            self._clear_all_flips_rows()
            self.load_flip_tracker()
        except Exception as e:
            self.logger.exception("flip_tracker_clear_all error: %s", e)
            messagebox.showerror("Error", f"Failed to clear flips: {e}")

    def sync_flip_tracker_to_vps(self) -> None:
        """Combine the flips in the app with the flips of the VPS account, then open the tracking page."""
        from app.backend import flip_sync, remote_base
        base, key = self._sync_target()
        if remote_base.is_local_url(base):
            messagebox.showinfo("Tracker Sync", "The app is in Local mode, so nothing is sent. Switch to VPS mode first.")
            return
        if self._sync_busy():
            messagebox.showinfo("Tracker Sync", "A sync is still running. Try again when it is done.")
            return
        if self._remote_sync_waits():
            self._ask_sync_choice(self.remote_base_mode, base)
            return
        self._sync_jobs = getattr(self, "_sync_jobs", 0) + 1

        def _worker() -> None:
            result = self._sync_flips(base, key)
            self.root.after(0, lambda: _show(result))

        def _show(result: Dict[str, Any]) -> None:
            self._sync_jobs -= 1
            text = flip_sync.summary(result, remote_base.target_name(base))
            if result.get("status") != "ok":
                messagebox.showerror("Tracker Sync", text)
                return
            messagebox.showinfo("Tracker Sync", f"{text}\n\nOpening the tracking page...")
            webbrowser.open(self._flip_tracker_dashboard_url())

        threading.Thread(target=_worker, daemon=True).start()

    def _ft_sort(self, col: str):
        """Sort the tracker treeview by column."""
        items = [(self.ft_tree.set(k, col), k)
                 for k in self.ft_tree.get_children("")]
        if self._ft_sort_col == col:
            self._ft_sort_asc = not self._ft_sort_asc
        else:
            self._ft_sort_col = col
            self._ft_sort_asc = True

        items.sort(key=lambda x: self._ft_sort_key(x[0]), reverse=not self._ft_sort_asc)
        for idx, (_, k) in enumerate(items):
            self.ft_tree.move(k, "", idx)

    def _ft_edit_notes(self, event):
        """Double-click on a row to edit its notes."""
        iid = self._selected_flip_tracker_iid()
        if not iid:
            return
        current = self.ft_tree.set(iid, "Notes")
        new_note = self._prompt_flip_note(current)
        if new_note is None:
            return
        if not getattr(self, "conn", None):
            return
        self._update_flip_note(iid, new_note)

    # ══════════════════════════════════════════════════════════════════════
    # DUMPS TAB
    # ══════════════════════════════════════════════════════════════════════
    def setup_dump_tab(self):
        """Dumps: high-volume items trading below the 1h average high price."""
        frm = self.dump_frame
        self._dump_result_by_iid: Dict[int, Dict[str, Any]] = {}
        self._dump_selected_item_id: Optional[int] = None

        toolbar = ttk.Frame(frm)
        toolbar.pack(fill="x", padx=10, pady=(8, 4))

        self.dump_scan_btn = ttk.Button(toolbar, text="Scan Dumps", command=self.run_dump_scan)
        self.dump_scan_btn.pack(side="left", padx=4)

        self.dump_auto_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(toolbar, text="Auto (5m)", variable=self.dump_auto_var,
                        command=self._dump_auto_toggle).pack(side="left", padx=4)

        ttk.Label(toolbar, text="  Dump Sensitivity (alpha):").pack(side="left")
        self._dump_alpha_lbl = ttk.Label(toolbar, text=f"{self.dump_alpha.get():.3f}")
        self._dump_alpha_lbl.pack(side="left", padx=2)

        def _update_dump_alpha(v):
            self._dump_alpha_lbl.config(text=f"{float(v):.3f}")

        ttk.Scale(toolbar, from_=1.00, to=1.15, orient="horizontal",
                  variable=self.dump_alpha, length=160,
                  command=_update_dump_alpha).pack(side="left", padx=4)

        ttk.Label(toolbar, text="  Min ROI %:").pack(side="left")
        ttk.Spinbox(toolbar, from_=0.0, to=50.0, increment=0.5,
                    textvariable=self.dump_min_roi, width=5, format="%.1f").pack(side="left", padx=4)

        ttk.Label(toolbar, text="  Min Daily Vol:").pack(side="left")
        ttk.Spinbox(toolbar, from_=1000, to=50000000, increment=1000,
                    textvariable=self.dump_min_daily_vol, width=8).pack(side="left", padx=4)

        ttk.Label(toolbar, text="  Max Age (h):").pack(side="left")
        ttk.Spinbox(toolbar, from_=1.0, to=168.0, increment=1.0,
                    textvariable=self.dump_max_age_hours, width=5, format="%.1f").pack(side="left", padx=4)

        self.dump_status_lbl = ttk.Label(toolbar, text="Click 'Scan Dumps' to fetch live data.")
        self.dump_status_lbl.pack(side="left", padx=12)
        self._dump_auto_job: Optional[str] = None
        self._dump_scan_inflight = False

        dump_cols = (
            "Item", "Buy Now", "1h Avg High", "Discount %", "Profit/Unit",
            "Pot. Profit (k)", "ROI %", "Daily Vol", "Last Trade", "Score"
        )
        tree_frm = ttk.Frame(frm)
        tree_frm.pack(fill="both", expand=True, padx=10, pady=(8, 6))

        pv = ttk.Scrollbar(tree_frm, orient="vertical")
        ph = ttk.Scrollbar(tree_frm, orient="horizontal")
        self.dump_tree = ttk.Treeview(
            tree_frm, columns=dump_cols, show="headings",
            yscrollcommand=pv.set, xscrollcommand=ph.set
        )
        pv.config(command=self.dump_tree.yview)
        ph.config(command=self.dump_tree.xview)

        dump_col_w = {
            "Item": 160, "Buy Now": 90, "1h Avg High": 95, "Discount %": 85,
            "Profit/Unit": 95, "Pot. Profit (k)": 105, "ROI %": 70,
            "Daily Vol": 90, "Last Trade": 90, "Score": 80,
        }
        for col in dump_cols:
            self.dump_tree.heading(col, text=col, command=lambda _c=col: self._dump_sort(_c))
            self.dump_tree.column(col, width=dump_col_w.get(col, 80), anchor="center")

        self.dump_tree.grid(row=0, column=0, sticky="nsew")
        pv.grid(row=0, column=1, sticky="ns")
        ph.grid(row=1, column=0, sticky="ew")
        tree_frm.rowconfigure(0, weight=1)
        tree_frm.columnconfigure(0, weight=1)

        self.dump_tree.tag_configure("flagged", foreground="#f9e2af")
        self.dump_tree.tag_configure("unflagged", foreground="#cdd6f4")
        self._dump_sort_col = None
        self._dump_sort_asc = True
        self.dump_tree.bind("<Button-1>", self._dump_left_click)
        self.dump_tree.bind("<Button-3>", self._dump_right_click)

    def run_dump_scan(self):
        if self._dump_scan_inflight:
            self.dump_status_lbl.config(text="Dump scan already running…")
            return

        try:
            alpha = max(1.0, safe_float(self.dump_alpha.get(), 1.03))
        except Exception:
            alpha = 1.03
        try:
            min_roi = max(0.0, safe_float(self.dump_min_roi.get(), 1.0))
        except Exception:
            min_roi = 1.0
        try:
            min_daily_vol = max(1000, safe_int(self.dump_min_daily_vol.get(), 20000))
        except Exception:
            min_daily_vol = 20000
        try:
            max_age_hours = max(1.0, safe_float(self.dump_max_age_hours.get(), 24.0))
        except Exception:
            max_age_hours = 24.0

        self._dump_scan_inflight = True
        self.dump_status_lbl.config(text="Fetching live data…")
        self.dump_scan_btn.config(state="disabled")
        threading.Thread(
            target=self._compute_dump_report,
            args=(alpha, min_roi, min_daily_vol, max_age_hours),
            daemon=True,
        ).start()

    def _cancel_dump_auto_job(self) -> None:
        if getattr(self, "_dump_auto_job", None):
            self.root.after_cancel(self._dump_auto_job)
            self._dump_auto_job = None

    def _schedule_dump_auto_tick(self) -> None:
        self._dump_auto_job = self.root.after(300_000, self._dump_auto_tick)

    def _dump_auto_toggle(self):
        self._cancel_dump_auto_job()
        if self.dump_auto_var.get():
            self.run_dump_scan()
            self._schedule_dump_auto_tick()

    def _dump_auto_tick(self):
        if self.dump_auto_var.get():
            self.run_dump_scan()
            self._schedule_dump_auto_tick()

    def _compute_single_dump_row(
        self,
        item: Dict[str, Any],
        latest_raw: Dict[str, Any],
        hourly_raw: Dict[str, Any],
        day_raw: Dict[str, Any],
        blocked: Set[int],
        alpha: float,
        min_roi: float,
        min_daily_vol: int,
        max_age_hours: float,
    ) -> Optional[Dict[str, Any]]:
        iid = safe_int(item.get("id"), 0)
        name = item.get("name", f"Item {iid}")
        if iid <= 0 or iid in blocked:
            return None

        sid = str(iid)
        latest = latest_raw.get(sid, {})
        hourly = hourly_raw.get(sid, {})
        day = day_raw.get(sid, {})

        buy_now = safe_int(latest.get("high") or 0)
        insta_sell = safe_int(latest.get("low") or 0)
        hourly_high = safe_int(hourly.get("avgHighPrice") or 0)
        if buy_now <= 0 or hourly_high <= 0:
            return None

        daily_low_vol = safe_int(day.get("lowPriceVolume") or 0)
        daily_high_vol = safe_int(day.get("highPriceVolume") or 0)
        daily_volume = daily_low_vol + daily_high_vol
        if daily_volume < min_daily_vol:
            return None

        high_time = safe_int(latest.get("highTime") or 0)
        low_time = safe_int(latest.get("lowTime") or 0)
        last_trade_ts = max(high_time, low_time)
        hours_ago = ((time.time() - last_trade_ts) / 3600.0) if last_trade_ts > 0 else 999.0
        hours_ago = max(0.0, hours_ago)
        if hours_ago > max_age_hours:
            return None

        if hourly_high <= (buy_now * alpha):
            return None

        predicted_sell = max(hourly_high, buy_now)
        profit_unit = predicted_sell - buy_now - resale_cost(predicted_sell, name)
        if profit_unit <= 0:
            return None

        roi_pct = (profit_unit / buy_now * 100.0) if buy_now > 0 else 0.0
        if roi_pct < min_roi:
            return None

        ge_limit = safe_int(item.get("limit"), 0)
        min_side_volume = min(daily_low_vol, daily_high_vol)
        slot_qty = min(ge_limit, min_side_volume) if ge_limit > 0 else min_side_volume
        if slot_qty <= 0:
            slot_qty = min_side_volume
        pot_profit_k = (profit_unit * slot_qty) / 1000.0 if slot_qty > 0 else 0.0

        discount_pct = ((hourly_high - buy_now) / hourly_high * 100.0) if hourly_high > 0 else 0.0
        dump_score = discount_pct * math.log10(max(daily_volume, 10))

        return {
            "iid": iid,
            "name": name,
            "buy_now": buy_now,
            "sell_now": insta_sell,
            "hourly_high": hourly_high,
            "pred_sell": predicted_sell,
            "profit_unit": profit_unit,
            "pot_profit_k": pot_profit_k,
            "est_profit_gp": int(max(0.0, profit_unit * max(0, slot_qty))),
            "buy_amount": int(max(0, slot_qty)),
            "roi_pct": roi_pct,
            "discount_pct": discount_pct,
            "dump_score": dump_score,
            "hours_ago": hours_ago,
            "daily_volume": int(max(0, daily_volume)),
            "limit": ge_limit,
            "dump_strength": max(0.0, (hourly_high - buy_now) / hourly_high) if hourly_high > 0 else 0.0,
            "mi_bias": 0.0,
            "analytics_signal": 0.0,
            "unified_score": min(1.0, max(0.0, dump_score / 100.0)),
            "good": True,
            "last_trade_text": humanize_time(last_trade_ts) if last_trade_ts > 0 else "No data",
        }

    def _dump_sort_results(self, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return sorted(results, key=lambda row: (-safe_float(row.get("dump_score"), 0.0), -safe_float(row.get("pot_profit_k"), 0.0)))

    def _format_dump_tree_row(self, row: Dict[str, Any]) -> Tuple[str, str, str, str, str, str, str, str, str, str]:
        return (
            row["name"],
            f"{safe_int(row.get('buy_now'), 0):,}",
            f"{safe_int(row.get('hourly_high'), 0):,}",
            f"{safe_float(row.get('discount_pct'), 0.0):.2f}",
            f"{safe_int(row.get('profit_unit'), 0):,}",
            f"{safe_float(row.get('pot_profit_k'), 0.0):.1f}",
            f"{safe_float(row.get('roi_pct'), 0.0):.2f}",
            f"{safe_int(row.get('daily_volume'), 0):,}",
            str(row.get("last_trade_text", "No data")),
            f"{safe_float(row.get('dump_score'), 0.0):.2f}",
        )

    def _dump_sort_key(self, value: str) -> Any:
        v = value.replace(",", "")
        try:
            return float(v)
        except Exception:
            return v.lower()

    def _compute_dump_report(self, alpha: float, min_roi: float, min_daily_vol: int, max_age_hours: float):
        try:
            ua = "RYUREXUltimateFlipper - DumpScanner"
            latest_raw, hourly_raw, day_raw = self._fetch_dip_market_data(ua)
            blocked = {safe_int(b.get("id"), 0) for b in self.blocklist if isinstance(b, dict)}

            results: List[Dict[str, Any]] = []
            for item in self.mapping:
                try:
                    row = self._compute_single_dump_row(
                        item, latest_raw, hourly_raw, day_raw, blocked,
                        alpha, min_roi, min_daily_vol, max_age_hours,
                    )
                    if row:
                        results.append(row)
                except Exception:
                    continue

            results = self._dump_sort_results(results)
            self._send_dump_discord_alerts(results)
            self.root.after(0, lambda: self._dump_populate(results, alpha, min_daily_vol))
        except Exception as e:
            self.logger.exception("Dump scan error: %s", e)
            self.root.after(0, lambda: self.dump_status_lbl.config(text=f"Error: {e}"))
            self.root.after(0, lambda: setattr(self, "_dump_scan_inflight", False))
            self.root.after(0, lambda: self.dump_scan_btn.config(state="normal"))

    def _dump_populate(self, results: List[Dict[str, Any]], alpha: float, min_daily_vol: int):
        self.dump_tree.delete(*self.dump_tree.get_children())
        self._dump_result_by_iid = {}
        self._dump_selected_item_id = None
        if not results:
            self.dump_status_lbl.config(text="No dumps detected (try lowering alpha, Min ROI, or volume floor).")
            self._dump_scan_inflight = False
            self.dump_scan_btn.config(state="normal")
            return

        self.dump_status_lbl.config(
            text=f"{len(results)} dump candidates  —  alpha={alpha:.3f}  —  min vol={min_daily_vol:,}"
        )
        for row in results:
            self.dump_tree.insert("", "end", values=self._format_dump_tree_row(row), tags=("flagged", str(row["iid"])))
            self._dump_result_by_iid[safe_int(row.get("iid"), 0)] = row
        self._dump_scan_inflight = False
        self.dump_scan_btn.config(state="normal")

    def _send_dump_discord_alerts(self, results: List[Dict[str, Any]]) -> None:
        if not (self.discord_enabled and self.discord_webhook_url):
            return
        if not self.signal_alert_dump_enabled.get():
            return

        now_ts = time.time()
        sent = 0
        seen_item_ids: Set[int] = set()

        for row in results[:5]:
            item_id = safe_int(row.get("iid"), 0)
            if item_id <= 0 or item_id in seen_item_ids:
                continue
            seen_item_ids.add(item_id)

            daily_volume = safe_int(row.get("daily_volume"), 0)
            est_profit_gp = safe_int(row.get("est_profit_gp"), 0)
            if daily_volume < 20_000 or est_profit_gp < 300_000:
                continue

            discount_pct = safe_float(row.get("discount_pct"), 0.0)
            if discount_pct < max(0.0, (safe_float(self.dump_alpha.get(), 1.03) - 1.0) * 100.0):
                continue

            key = self._signal_alert_key("dump", item_id)
            if not self._signal_alert_try_acquire(key, now_ts):
                continue

            sig_key = (
                f"dump-tab:{item_id}:"
                f"{round(discount_pct, 2)}:"
                f"{safe_int(row.get('est_profit_gp'), 0)}:"
                f"{safe_int(row.get('buy_now'), 0)}"
            )
            if not self._discord_alert_try_acquire(sig_key, 900, now_ts):
                continue

            self._send_unified_discord_alert("dump", row)
            sent += 1

        if sent > 0:
            self.logger.info("Dump Discord alerts sent: %d", sent)

    def _dump_left_click(self, event):
        col = self.dump_tree.identify_column(event.x)
        row = self.dump_tree.identify_row(event.y)
        if not row or col != "#1":
            return
        try:
            name = self.dump_tree.item(row, "values")[0]
            webbrowser.open(self._item_page_url(item_name=str(name)))
        except Exception as e:
            self.logger.exception("Failed to open item page from dump row click: %s", e)

    def _dump_right_click(self, event):
        row_id = self.dump_tree.identify_row(event.y)
        if not row_id:
            return
        self.dump_tree.selection_set(row_id)
        values = self.dump_tree.item(row_id, "values")
        item_id: Optional[int] = None
        for tag in self.dump_tree.item(row_id, "tags"):
            try:
                item_id = int(tag)
                break
            except ValueError:
                continue
        item_name = str(values[0]) if values else ""
        menu = tk.Menu(self.root, tearoff=0)
        self._style_menu(menu)
        menu.add_command(
            label="Open Item Page",
            command=lambda n=item_name, i=item_id: webbrowser.open(self._item_page_url(item_name=n, item_id=i))
        )
        menu.add_command(
            label="Open on ryurexflipper.bond",
            command=lambda n=item_name, i=item_id: webbrowser.open(self._item_page_url(item_name=n, item_id=i, target="live-web"))
        )
        menu.add_command(
            label="Open in Local Dashboard",
            command=lambda n=item_name, i=item_id: webbrowser.open(self._item_page_url(item_name=n, item_id=i, target="local-web"))
        )
        if item_id:
            menu.add_command(
                label="Open in RuneLite plugin (faster with GE open)",
                command=lambda n=item_name, i=item_id: self.send_item_to_plugin(i, n)
            )
            menu.add_command(
                label="View Chart",
                command=lambda i=item_id: threading.Thread(
                    target=self.show_margin_chart, args=(i,), daemon=True).start()
            )
        menu.tk_popup(event.x_root, event.y_root)

    def _dump_sort(self, col: str):
        items = [(self.dump_tree.set(k, col), k) for k in self.dump_tree.get_children("")]
        if self._dump_sort_col == col:
            self._dump_sort_asc = not self._dump_sort_asc
        else:
            self._dump_sort_col = col
            self._dump_sort_asc = True
        items.sort(key=lambda x: self._dump_sort_key(x[0]), reverse=not self._dump_sort_asc)
        for idx, (_, k) in enumerate(items):
            self.dump_tree.move(k, "", idx)

    # ══════════════════════════════════════════════════════════════════════
    # DIP ALERT TAB
    # ══════════════════════════════════════════════════════════════════════
    def setup_dip_tab(self):
        """Dip Alert: items where the instant buy price is below the hourly average."""
        frm = self.dip_frame
        self._dip_result_by_iid: Dict[int, Dict[str, Any]] = {}
        self._dip_selected_item_id: Optional[int] = None

        toolbar = ttk.Frame(frm)
        toolbar.pack(fill="x", padx=10, pady=(8, 4))

        self.dip_scan_btn = ttk.Button(toolbar, text="Scan Dips", command=self.run_dip_scan)
        self.dip_scan_btn.pack(side="left", padx=4)

        self.dip_auto_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(toolbar, text="Auto (5m)", variable=self.dip_auto_var,
                        command=self._dip_auto_toggle).pack(side="left", padx=4)

        ttk.Label(toolbar, text="  Dip Sensitivity (alpha):").pack(side="left")
        self._dip_alpha_lbl = ttk.Label(toolbar, text=f"{self.dip_alpha.get():.3f}")
        self._dip_alpha_lbl.pack(side="left", padx=2)

        def _update_alpha(v):
            self._dip_alpha_lbl.config(text=f"{float(v):.3f}")

        ttk.Scale(toolbar, from_=1.00, to=1.10, orient="horizontal",
                  variable=self.dip_alpha, length=160,
                  command=_update_alpha).pack(side="left", padx=4)

        ttk.Label(toolbar, text="  Min ROI %:").pack(side="left")
        self.dip_min_roi = tk.DoubleVar(value=1.0)
        ttk.Spinbox(toolbar, from_=0.0, to=50.0, increment=0.5,
                    textvariable=self.dip_min_roi, width=5, format="%.1f").pack(side="left", padx=4)

        self.dip_status_lbl = ttk.Label(toolbar, text="Click 'Scan Dips' to fetch live data.")
        self.dip_status_lbl.pack(side="left", padx=12)
        self._dip_auto_job: Optional[str] = None

        dip_cols = ("Item", "Buy Now", "1h Avg Low", "Profit/Unit", "Pot. Profit (k)",
                "Dip Score", "ROI %", "GE Limit", "Stars")
        tree_frm = ttk.Frame(frm)
        tree_frm.pack(fill="both", expand=True, padx=10, pady=(8, 6))

        pv = ttk.Scrollbar(tree_frm, orient="vertical")
        ph = ttk.Scrollbar(tree_frm, orient="horizontal")
        self.dip_tree = ttk.Treeview(
            tree_frm, columns=dip_cols, show="headings",
            yscrollcommand=pv.set, xscrollcommand=ph.set
        )
        pv.config(command=self.dip_tree.yview)
        ph.config(command=self.dip_tree.xview)

        dip_col_w = {
            "Item": 155, "Buy Now": 90, "1h Avg Low": 90, "Profit/Unit": 90,
            "Pot. Profit (k)": 105, "Dip Score": 85, "ROI %": 65, "GE Limit": 70, "Stars": 70,
        }
        for col in dip_cols:
            self.dip_tree.heading(col, text=col, command=lambda _c=col: self._dip_sort(_c))
            self.dip_tree.column(col, width=dip_col_w.get(col, 80), anchor="center")

        self.dip_tree.grid(row=0, column=0, sticky="nsew")
        pv.grid(row=0, column=1, sticky="ns")
        ph.grid(row=1, column=0, sticky="ew")
        tree_frm.rowconfigure(0, weight=1)
        tree_frm.columnconfigure(0, weight=1)

        self.dip_tree.tag_configure("flagged",   foreground="#a6e3a1")
        self.dip_tree.tag_configure("unflagged", foreground="#cdd6f4")
        self._dip_sort_col = None
        self._dip_sort_asc = True
        self._dip_scan_inflight = False
        self.dip_tree.bind("<Button-1>", self._dip_left_click)
        self.dip_tree.bind("<Button-3>", self._dip_right_click)

    def run_dip_scan(self):
        if self._dip_scan_inflight:
            self.dip_status_lbl.config(text="Dip scan already running…")
            return

        try:
            alpha = safe_float(self.dip_alpha.get(), 1.02)
        except Exception:
            alpha = 1.02
        try:
            min_roi = safe_float(self.dip_min_roi.get(), 0.0)
        except Exception:
            min_roi = 0.0

        self._dip_scan_inflight = True
        self.dip_status_lbl.config(text="Fetching live data…")
        self.dip_scan_btn.config(state="disabled")
        threading.Thread(
            target=self._compute_dip_report,
            args=(alpha, min_roi),
            daemon=True,
        ).start()

    def _cancel_dip_auto_job(self) -> None:
        if getattr(self, "_dip_auto_job", None):
            self.root.after_cancel(self._dip_auto_job)
            self._dip_auto_job = None

    def _schedule_dip_auto_tick(self) -> None:
        self._dip_auto_job = self.root.after(300_000, self._dip_auto_tick)

    def _dip_auto_toggle(self):
        self._cancel_dip_auto_job()
        if self.dip_auto_var.get():
            self.run_dip_scan()
            self._schedule_dip_auto_tick()

    def _dip_auto_tick(self):
        if self.dip_auto_var.get():
            self.run_dip_scan()
            self._schedule_dip_auto_tick()

    def _fetch_dip_market_data(self, ua: str) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
        latest_raw = get_json("latest", ua).get("data", {})
        hourly_raw = get_json("1h", ua).get("data", {})
        day_raw = get_json("24h", ua).get("data", {})
        return latest_raw, hourly_raw, day_raw

    def _compute_single_dip_row(
        self,
        item: Dict[str, Any],
        latest_raw: Dict[str, Any],
        hourly_raw: Dict[str, Any],
        day_raw: Dict[str, Any],
        blocked: set[int],
        alpha: float,
        min_roi: float,
    ) -> Optional[Dict[str, Any]]:
        iid = item.get("id")
        name = item.get("name", f"Item {iid}")
        limit = safe_int(item.get("limit", 0))
        if not iid or iid in blocked:
            return None

        sid = str(iid)
        lat = latest_raw.get(sid, {})
        hrly = hourly_raw.get(sid, {})
        day = day_raw.get(sid, {})
        latest_low = safe_int(lat.get("low") or 0)
        latest_high = safe_int(lat.get("high") or 0)
        hourly_low = safe_int(hrly.get("avgLowPrice") or 0)
        hourly_high = safe_int(hrly.get("avgHighPrice") or 0)
        if latest_low <= 0 or hourly_low <= 0:
            return None

        dip_score = hourly_low / (latest_low * alpha)
        predicted_sell = max(hourly_high, hourly_low, latest_high)
        low_tax = resale_cost(predicted_sell, name)
        profit_per_unit = predicted_sell - latest_low - low_tax
        if profit_per_unit <= 0:
            return None

        roi_pct = (profit_per_unit / latest_low * 100) if latest_low > 0 else 0.0
        if roi_pct < min_roi:
            return None

        min_vol_d = safe_int(hrly.get("lowPriceVolume") or 0)
        day_low_vol = safe_int(day.get("lowPriceVolume") or 0)
        day_high_vol = safe_int(day.get("highPriceVolume") or 0)
        daily_volume = day_low_vol + day_high_vol
        if daily_volume <= 0:
            daily_volume = max(0, safe_int(hrly.get("lowPriceVolume") or 0) + safe_int(hrly.get("highPriceVolume") or 0)) * 24
        slot_vol = min(limit, min_vol_d) if limit > 0 else min_vol_d
        pot_profit = (profit_per_unit * slot_vol) / 1000 if slot_vol > 0 else 0.0
        good = hourly_low > (latest_low * alpha)
        high_time = safe_int(lat.get("highTime") or 0)
        low_time = safe_int(lat.get("lowTime") or 0)
        last_trade_ts = max(high_time, low_time)
        return {
            "iid": iid,
            "name": name,
            "latest_low": latest_low,
            "hourly_low": hourly_low,
            "pred_sell": predicted_sell,
            "profit_unit": profit_per_unit,
            "pot_profit_k": pot_profit,
            "est_profit_gp": int(max(0.0, profit_per_unit * max(0, slot_vol))),
            "buy_amount": int(max(0, slot_vol)),
            "dip_score": dip_score,
            "roi_pct": roi_pct,
            "limit": limit,
            "daily_volume": int(max(0, daily_volume)),
            "dump_time_ts": int(last_trade_ts),
            "good": good,
        }

    def _dip_sort_results(self, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return sorted(results, key=lambda x: (not x["good"], -x["pot_profit_k"]))

    def _format_dip_tree_row(self, row: Dict[str, Any]) -> Tuple[str, str, str, str, str, str, str, str, str]:
        return (
            row["name"],
            f"{row['latest_low']:,}",
            f"{row['hourly_low']:,}",
            f"{row['profit_unit']:,}",
            f"{row['pot_profit_k']:.1f}",
            f"{row['dip_score']:.3f}",
            f"{row['roi_pct']:.2f}",
            f"{row['limit']:,}" if row["limit"] else "—",
            self._dip_star_rating(safe_int(row.get("est_profit_gp", 0), 0)),
        )

    def _dip_sort_key(self, value: str) -> Any:
        v = value.replace(",", "").replace("⭐", "")
        try:
            return float(v)
        except Exception:
            return v.lower()

    def _dip_row_name(self, row: str) -> str:
        return self.dip_tree.item(row, "values")[0]

    def _dip_row_item_id(self, row_id: str) -> Optional[int]:
        for tag in self.dip_tree.item(row_id, "tags"):
            try:
                return int(tag)
            except ValueError:
                continue
        return None

    def _compute_dip_report(self, alpha: float, min_roi: float):
        """Background: fetch latest + 1h, compute dip scores."""
        try:
            ua = "RYUREXUltimateFlipper - DipAlert"
            latest_raw, hourly_raw, day_raw = self._fetch_dip_market_data(ua)
            blocked = {b["id"] for b in self.blocklist}

            results = []
            for item in self.mapping:
                try:
                    row = self._compute_single_dip_row(item, latest_raw, hourly_raw, day_raw, blocked, alpha, min_roi)
                    if row:
                        results.append(row)
                except Exception:
                    continue

            results = self._dip_sort_results(results)
            self._send_dip_discord_alerts(results)
            self.root.after(0, lambda: self._dip_populate(results, alpha))
        except Exception as e:
            self.logger.exception("Dip scan error: %s", e)
            self.root.after(0, lambda: self.dip_status_lbl.config(text=f"Error: {e}"))
            self.root.after(0, lambda: setattr(self, "_dip_scan_inflight", False))
            self.root.after(0, lambda: self.dip_scan_btn.config(state="normal"))

    def _dip_populate(self, results: list, alpha: float):
        self.dip_tree.delete(*self.dip_tree.get_children())
        self._dip_result_by_iid = {}
        self._dip_selected_item_id = None
        if not results:
            self.dip_status_lbl.config(text="No dips detected (try lowering alpha or Min ROI).")
            self._dip_scan_inflight = False
            self.dip_scan_btn.config(state="normal")
            return
        flagged = sum(1 for r in results if r["good"])
        self.dip_status_lbl.config(
            text=f"{len(results)} items  —  {flagged} flagged as dips  (alpha={alpha:.3f})"
        )
        for r in results:
            tag = "flagged" if r["good"] else "unflagged"
            self.dip_tree.insert("", "end", values=self._format_dip_tree_row(r), tags=(tag, str(r["iid"])))
            self._dip_result_by_iid[safe_int(r.get("iid"), 0)] = r
        self._dip_scan_inflight = False
        self.dip_scan_btn.config(state="normal")

    def _dip_star_rating(self, est_profit_gp: int) -> str:
        if est_profit_gp >= 2_000_000:
            stars = 3
        elif est_profit_gp >= 500_000:
            stars = 2
        elif est_profit_gp >= 200_000:
            stars = 1
        else:
            stars = 0
        if stars <= 0:
            return "—"
        return "⭐" * stars

    def _dip_star_count(self, est_profit_gp: int) -> int:
        if est_profit_gp >= 2_000_000:
            return 3
        if est_profit_gp >= 500_000:
            return 2
        if est_profit_gp >= 200_000:
            return 1
        return 0

    def _send_dip_discord_alerts(self, results: List[Dict[str, Any]]) -> None:
        if not (self.discord_enabled and self.discord_webhook_url):
            return
        if not self.signal_alert_dip_enabled.get():
            return

        min_stars = max(1, min(3, safe_int(self.dip_discord_min_stars.get(), 1)))
        now_ts = time.time()
        sent = 0
        seen_item_ids: set[int] = set()

        for row in results:
            item_id = safe_int(row.get("iid"), 0)
            if item_id <= 0:
                continue
            if item_id in seen_item_ids:
                continue
            seen_item_ids.add(item_id)

            stars = self._dip_star_count(safe_int(row.get("est_profit_gp", 0), 0))
            if stars < min_stars:
                continue

            key = self._signal_alert_key("dip", item_id)
            if not self._signal_alert_try_acquire(key, now_ts):
                continue
            sig_key = (
                f"dip-sig:{item_id}:"
                f"{round(safe_float(row.get('roi_pct'), 0.0), 2)}:"
                f"{safe_int(row.get('est_profit_gp'), 0)}:"
                f"{safe_int(row.get('pred_sell'), 0)}"
            )
            if not self._discord_alert_try_acquire(sig_key, 900, now_ts):
                continue

            item_name = str(row.get("name", f"Item {item_id}"))
            ge_url = self._item_page_url(item_name=item_name, item_id=item_id, prefer_remote=True)
            fields = [
                {"name": "Stars", "value": "⭐" * stars, "inline": True},
                {"name": "ROI %", "value": f"{safe_float(row.get('roi_pct'), 0.0):.2f}%", "inline": True},
                {"name": "Est. Profit", "value": f"{safe_int(row.get('est_profit_gp'), 0):,} gp", "inline": True},
                {"name": "Buy Now", "value": f"{safe_int(row.get('latest_low'), 0):,}", "inline": True},
                {"name": "Target Sell", "value": f"{safe_int(row.get('pred_sell'), 0):,}", "inline": True},
                {"name": "Dip Score", "value": f"{safe_float(row.get('dip_score'), 0.0):.3f}", "inline": True},
            ]
            self.discord_notifier.send_custom_message(
                title=f"📉 Dip Alert ({'⭐' * stars}) — {item_name}",
                description=f"[Open Item Page]({ge_url})",
                color=0xFFB300,
                fields=fields,
                thumbnail_url=self._item_icon_url(item_id),
                url=ge_url,
            )
            sent += 1

        if sent > 0:
            self.logger.info("Dip Discord alerts sent: %d", sent)

    def _dip_left_click(self, event):
        """Col-1 left-click opens the item page."""
        col = self.dip_tree.identify_column(event.x)
        row = self.dip_tree.identify_row(event.y)
        if not row or col != "#1":
            return
        try:
            name = self._dip_row_name(row)
            webbrowser.open(self._item_page_url(item_name=name, item_id=self._dip_row_item_id(row)))
        except Exception as e:
            self.logger.exception("Failed to open item page from dip row click: %s", e)

    def _dip_right_click(self, event):
        row_id = self.dip_tree.identify_row(event.y)
        if not row_id:
            return
        self.dip_tree.selection_set(row_id)
        item_id: Optional[int] = None
        name = ""
        vals = self.dip_tree.item(row_id)["values"]
        if vals:
            name = str(vals[0])
        item_id = self._dip_row_item_id(row_id)
        menu = tk.Menu(self.root, tearoff=0)
        self._style_menu(menu)
        if item_id:
            menu.add_command(
                label="Open Item Page",
                command=lambda n=name, i=item_id: webbrowser.open(self._item_page_url(item_name=n, item_id=i)))
            menu.add_command(
                label="Open on ryurexflipper.bond",
                command=lambda n=name, i=item_id: webbrowser.open(self._item_page_url(item_name=n, item_id=i, target="live-web")))
            menu.add_command(
                label="Open in Local Dashboard",
                command=lambda n=name, i=item_id: webbrowser.open(self._item_page_url(item_name=n, item_id=i, target="local-web")))
            menu.add_command(
                label="View Chart",
                command=lambda i=item_id: threading.Thread(
                    target=self.show_margin_chart, args=(i,), daemon=True).start())
        menu.tk_popup(event.x_root, event.y_root)

    def _dip_sort(self, col: str):
        items = [(self.dip_tree.set(k, col), k) for k in self.dip_tree.get_children("")]
        if self._dip_sort_col == col:
            self._dip_sort_asc = not self._dip_sort_asc
        else:
            self._dip_sort_col = col
            self._dip_sort_asc = True
        items.sort(key=lambda x: self._dip_sort_key(x[0]), reverse=not self._dip_sort_asc)
        for idx, (_, k) in enumerate(items):
            self.dip_tree.move(k, "", idx)

    def _cache_csv_path(self, endpoint: str) -> str:
        return os.path.join(CACHE_DIR, f"time_series_{endpoint}.csv")

    def _update_timeseries_cache_endpoint(self, endpoint: str, ua: str, ts_now: int) -> Optional[int]:
        raw = get_json(endpoint, ua)
        if not raw:
            return None
        data = raw.get("data", {})
        ts = raw.get("timestamp", ts_now)
        df = extract_timeseries_df(data, timestamp=ts)
        if df.empty:
            return None
        path = self._cache_csv_path(endpoint)
        df.to_csv(path, index=False)
        self.logger.info("Cache updated: %s — %d rows", endpoint, len(df))
        return len(df)

    def _update_latest_cache(self, ua: str) -> Optional[int]:
        raw = get_json("latest", ua)
        data = raw.get("data", {})
        df = extract_latest_df(data)
        if df.empty:
            return None
        path = self._cache_csv_path("latest")
        df.to_csv(path, index=False)
        self.logger.info("Cache updated: latest — %d rows", len(df))
        return len(df)

    def _update_mapping_cache(self) -> Optional[int]:
        if not self.mapping:
            return None
        map_df = pd.DataFrame(self.mapping)
        for col in ["lowalch", "highalch", "limit", "members"]:
            if col not in map_df.columns:
                map_df[col] = None
        path = os.path.join(CACHE_DIR, "item_mapping.csv")
        map_df.to_csv(path, index=False)
        return len(map_df)

    def _cache_is_stale_or_missing(self, endpoint: str, now: float, stale_seconds: int) -> bool:
        path = self._cache_csv_path(endpoint)
        return (not os.path.exists(path)) or ((now - os.path.getmtime(path)) > stale_seconds)

    # ══════════════════════════════════════════════════════════════════════
    # CSV TIME-SERIES CACHE
    # ══════════════════════════════════════════════════════════════════════
    def update_data_cache(self) -> dict:
        """Fetch 5m/1h/24h/latest/mapping and write enriched CSVs to CACHE_DIR."""
        ua     = "RYUREXUltimateFlipper - CacheUpdate"
        ts_now = int(time.time())
        results = {}
        for endpoint in ["5m", "1h", "24h"]:
            try:
                count = self._update_timeseries_cache_endpoint(endpoint, ua, ts_now)
                if count is not None:
                    results[endpoint] = count
            except Exception as e:
                self.logger.warning("Cache update failed for %s: %s", endpoint, e)
        try:
            count = self._update_latest_cache(ua)
            if count is not None:
                results["latest"] = count
        except Exception as e:
            self.logger.warning("Cache update failed for latest: %s", e)
        try:
            count = self._update_mapping_cache()
            if count is not None:
                results["mapping"] = count
        except Exception as e:
            self.logger.warning("Cache update failed for mapping: %s", e)
        return results

    def _startup_cache_check(self):
        """Rebuild CSV cache in background if any file is missing or older than 6 hours."""
        STALE = 6 * 3600
        now   = time.time()
        for endpoint in ["5m", "1h", "24h", "latest"]:
            try:
                if self._cache_is_stale_or_missing(endpoint, now, STALE):
                    self.logger.info("Cache stale/missing — rebuilding in background.")
                    threading.Thread(target=self.update_data_cache, daemon=True).start()
                    break
            except Exception:
                threading.Thread(target=self.update_data_cache, daemon=True).start()
                break
        threading.Thread(target=self._refresh_blocklist_from_api, daemon=True).start()

    def _cache_update_message(self, res: Dict[str, int]) -> str:
        if not res:
            return "Cache update produced no data."
        return "Cache updated:\n" + "\n".join(f"  {k}: {v} rows" for k, v in res.items())

    def _show_cache_update_result(self, msg: str) -> None:
        messagebox.showinfo("Cache Updated", msg)

    def trigger_cache_update_ui(self):
        """Run cache update in background and notify when done."""
        def _bg():
            res = self.update_data_cache()
            msg = self._cache_update_message(res)
            self.root.after(0, lambda: self._show_cache_update_result(msg))
        threading.Thread(target=_bg, daemon=True).start()

    # ==========================================================================
    # Tab 10 — GE Slot Advisor
    # ==========================================================================
    def setup_slot_advisor_tab(self):
        """GE Slot Advisor + Price Predictions: full-width, full height."""
        frm = self.slot_advisor_frame
        frm.rowconfigure(0, weight=1)
        frm.columnconfigure(0, weight=1)

        # ── GE Slot Advisor (full width) ──────────────────────────────────
        slot_lf = ttk.LabelFrame(frm, text="GE Slot Advisor")
        slot_lf.grid(row=0, column=0, sticky="nsew", padx=(8, 8), pady=8)
        slot_lf.rowconfigure(1, weight=1)
        slot_lf.columnconfigure(0, weight=1)

        toolbar = ttk.Frame(slot_lf)
        toolbar.grid(row=0, column=0, sticky="ew", padx=6, pady=(4, 4))

        ttk.Label(toolbar, text="Character:").pack(side="left")
        self.slot_char_var = tk.StringVar(value="Auto")
        self.slot_char_combo = ttk.Combobox(toolbar, textvariable=self.slot_char_var,
                                            width=18, state="readonly")
        self.slot_char_combo.pack(side="left", padx=4)
        self._refresh_slot_characters()

        self.slot_run_btn = ttk.Button(toolbar, text="Refresh Slots",
                                       command=self.run_slot_scan)
        self.slot_run_btn.pack(side="left", padx=4)

        self.slot_auto_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(toolbar, text="Auto (30s)", variable=self.slot_auto_var,
                        command=self._slot_auto_toggle).pack(side="left", padx=4)

        self.slot_free_lbl = ttk.Label(toolbar, text="Free slots: —",
                                       font=("Segoe UI", 9, "bold"))
        self.slot_free_lbl.pack(side="right", padx=6)

        self.slot_status_lbl = ttk.Label(
            toolbar,
            text="Click 'Refresh Slots' to read your Ryurex plugin slots.")
        self.slot_status_lbl.pack(side="left", padx=4)

        # ── PanedWindow: Slot table (top) + Predictions (bottom) ─────────
        slot_pw = ttk.PanedWindow(slot_lf, orient="vertical")
        slot_pw.grid(row=1, column=0, sticky="nsew", padx=6, pady=(0, 2))

        # ── Top pane: GE Slot table ───────────────────────────────────────
        top_slot_pane = ttk.Frame(slot_pw)
        top_slot_pane.rowconfigure(0, weight=1)
        top_slot_pane.columnconfigure(0, weight=1)
        slot_pw.add(top_slot_pane, weight=1)

        cols = ("Slot", "Item", "Type", "Status", "Your Price",
                "Market Hi", "Market Lo", "Action", "Suggested", "GP Impact", "Fill %")
        tree_frm = ttk.Frame(top_slot_pane)
        tree_frm.grid(row=0, column=0, sticky="nsew")
        tree_frm.rowconfigure(0, weight=1)
        tree_frm.columnconfigure(0, weight=1)

        pv = ttk.Scrollbar(tree_frm, orient="vertical")
        ph = ttk.Scrollbar(tree_frm, orient="horizontal")
        self.slot_tree = ttk.Treeview(tree_frm, columns=cols, show="headings",
                                      yscrollcommand=pv.set, xscrollcommand=ph.set)
        pv.config(command=self.slot_tree.yview)
        ph.config(command=self.slot_tree.xview)

        col_w = {
            "Slot": 42, "Item": 145, "Type": 48, "Status": 72,
            "Your Price": 82, "Market Hi": 82, "Market Lo": 82,
            "Action": 140, "Suggested": 95, "GP Impact": 90, "Fill %": 56,
        }
        for col in cols:
            self.slot_tree.heading(col, text=col)
            self.slot_tree.column(col, width=col_w.get(col, 75), anchor="center")

        self.slot_tree.grid(row=0, column=0, sticky="nsew")
        pv.grid(row=0, column=1, sticky="ns")
        ph.grid(row=1, column=0, sticky="ew")

        self.slot_tree.tag_configure("SELL_NOW",  foreground="#a6e3a1")
        self.slot_tree.tag_configure("COMPLETE",  foreground="#94e2d5")
        self.slot_tree.tag_configure("RAISE_BID", foreground="#fab387")
        self.slot_tree.tag_configure("LOWER_ASK", foreground="#fab387")
        self.slot_tree.tag_configure("ABORT",     foreground="#f38ba8")
        self.slot_tree.tag_configure("OK",        foreground="#cdd6f4")
        self.slot_tree.tag_configure("NO_DATA",   foreground="#585b70")
        self.slot_tree.tag_configure("NO_PRICE",  foreground="#585b70")
        self.slot_tree.tag_configure("HOLD_LOSS", foreground="#f38ba8")
        self.slot_tree.tag_configure("LOWER_BID", foreground="#fab387")
        self.slot_tree.tag_configure("RAISE_ASK", foreground="#fab387")
        self.slot_tree.tag_configure("COLLECT_CANCELLED", foreground="#fab387")

        # ── Bottom pane: Price Predictions ────────────────────────────────
        pred_lf = ttk.LabelFrame(slot_pw, text="Price Predictions")
        pred_lf.rowconfigure(1, weight=1)
        pred_lf.columnconfigure(0, weight=1)
        slot_pw.add(pred_lf, weight=1)

        pred_toolbar = ttk.Frame(pred_lf)
        pred_toolbar.grid(row=0, column=0, sticky="ew", padx=6, pady=(4, 2))

        ttk.Button(pred_toolbar, text="⟳ Refresh Predictions",
                   command=self._refresh_slot_predictions).pack(side="left", padx=4)

        ttk.Separator(pred_toolbar, orient="vertical").pack(side="left", padx=6, fill="y")
        ttk.Label(pred_toolbar, text="Notify timeframes:").pack(side="left", padx=(0, 2))

        self._pred_notify_vars: Dict[str, tk.BooleanVar] = {}
        for _tf in ("1m", "1h", "4h", "1d", "1mo"):
            _v = tk.BooleanVar(value=True)
            self._pred_notify_vars[_tf] = _v
            ttk.Checkbutton(pred_toolbar, text=_tf, variable=_v).pack(side="left", padx=2)

        ttk.Separator(pred_toolbar, orient="vertical").pack(side="left", padx=6, fill="y")
        self._pred_notify_favorable_var   = tk.BooleanVar(value=True)
        self._pred_notify_unfavorable_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(pred_toolbar, text="✔ Favorable",
                        variable=self._pred_notify_favorable_var).pack(side="left", padx=2)
        ttk.Checkbutton(pred_toolbar, text="⚠ Unfavorable",
                        variable=self._pred_notify_unfavorable_var).pack(side="left", padx=2)

        ttk.Separator(pred_toolbar, orient="vertical").pack(side="left", padx=6, fill="y")
        ttk.Checkbutton(pred_toolbar, text="Auto Pred", variable=self.slot_pred_auto_var,
                        command=self._slot_pred_auto_toggle).pack(side="left", padx=(2, 2))
        ttk.Label(pred_toolbar, text="TF:").pack(side="left", padx=(2, 1))
        self.slot_pred_tf_combo = ttk.Combobox(
            pred_toolbar,
            textvariable=self.slot_pred_auto_tf_var,
            values=["1m", "1h", "4h", "1d", "1mo"],
            state="readonly",
            width=4,
        )
        self.slot_pred_tf_combo.pack(side="left", padx=(0, 2))
        self.slot_pred_tf_combo.bind("<<ComboboxSelected>>", lambda _e: self._slot_pred_apply_interval_from_tf())
        ttk.Label(pred_toolbar, text="Every (s):").pack(side="left", padx=(2, 1))
        self.slot_pred_interval_entry = ttk.Spinbox(
            pred_toolbar,
            from_=30,
            to=86400,
            increment=30,
            textvariable=self.slot_pred_auto_interval_sec,
            width=6,
        )
        self.slot_pred_interval_entry.pack(side="left", padx=(0, 3))

        ttk.Separator(pred_toolbar, orient="vertical").pack(side="left", padx=6, fill="y")
        ttk.Label(pred_toolbar, text="Set Alert:").pack(side="left", padx=(2, 2))
        self.slot_pred_alert_tf_combo = ttk.Combobox(
            pred_toolbar,
            textvariable=self.slot_pred_alert_tf_var,
            values=["1m", "1h", "4h", "1d", "1mo"],
            state="readonly",
            width=4,
        )
        self.slot_pred_alert_tf_combo.pack(side="left", padx=(0, 2))
        self.slot_pred_alert_dir_combo = ttk.Combobox(
            pred_toolbar,
            textvariable=self.slot_pred_alert_dir_var,
            values=["Above", "Below"],
            state="readonly",
            width=6,
        )
        self.slot_pred_alert_dir_combo.pack(side="left", padx=(0, 2))
        self.slot_pred_alert_target_entry = ttk.Entry(
            pred_toolbar,
            textvariable=self.slot_pred_alert_target_var,
            width=9,
        )
        self.slot_pred_alert_target_entry.pack(side="left", padx=(0, 2))
        ttk.Label(pred_toolbar, text="CDm:").pack(side="left", padx=(1, 1))
        self.slot_pred_alert_cd_entry = ttk.Spinbox(
            pred_toolbar,
            from_=1,
            to=240,
            increment=1,
            textvariable=self.slot_pred_alert_cooldown_min,
            width=4,
        )
        self.slot_pred_alert_cd_entry.pack(side="left", padx=(0, 2))
        ttk.Button(pred_toolbar, text="Add Selected Alert",
                   command=self._slot_add_selected_price_alert).pack(side="left", padx=(2, 2))
        ttk.Button(pred_toolbar, text="Clear Slot Alerts",
                   command=self._slot_clear_price_alerts).pack(side="left", padx=(2, 2))

        self.pred_status_lbl = ttk.Label(pred_toolbar,
                                         text="Refresh slots to load predictions.")
        self.pred_status_lbl.pack(side="left", padx=10)

        pred_cols = ("Item", "Type", "Current",
                     "1m", "1h", "4h", "1d", "1mo",
                     "Confidence", "Alert")
        pred_tree_frm = ttk.Frame(pred_lf)
        pred_tree_frm.grid(row=1, column=0, sticky="nsew", padx=6, pady=(0, 4))
        pred_tree_frm.rowconfigure(0, weight=1)
        pred_tree_frm.columnconfigure(0, weight=1)

        pred_pv = ttk.Scrollbar(pred_tree_frm, orient="vertical")
        pred_ph = ttk.Scrollbar(pred_tree_frm, orient="horizontal")
        self.pred_tree = ttk.Treeview(
            pred_tree_frm, columns=pred_cols, show="headings", height=7,
            yscrollcommand=pred_pv.set, xscrollcommand=pred_ph.set
        )
        pred_pv.config(command=self.pred_tree.yview)
        pred_ph.config(command=self.pred_tree.xview)

        pred_col_w = {
            "Item": 150, "Type": 48, "Current": 90,
            "1m": 82, "1h": 82, "4h": 82, "1d": 82, "1mo": 82,
            "Confidence": 80, "Alert": 170,
        }
        for col in pred_cols:
            self.pred_tree.heading(col, text=col)
            self.pred_tree.column(col, width=pred_col_w.get(col, 80), anchor="center")

        self.pred_tree.grid(row=0, column=0, sticky="nsew")
        pred_pv.grid(row=0, column=1, sticky="ns")
        pred_ph.grid(row=1, column=0, sticky="ew")

        self.pred_tree.tag_configure("pred_favorable",   foreground="#a6e3a1")
        self.pred_tree.tag_configure("pred_unfavorable", foreground="#f38ba8")
        self.pred_tree.tag_configure("pred_neutral",     foreground="#cdd6f4")

        # ── Shared state ──────────────────────────────────────────────────
        self.slot_detail_lbl = ttk.Label(slot_lf, text="", wraplength=1000, anchor="w")
        self.slot_detail_lbl.grid(row=2, column=0, sticky="ew", padx=6, pady=(2, 4))
        self.slot_tree.bind("<<TreeviewSelect>>", self._slot_on_select)

        self._slot_auto_job = None
        self._slot_scan_inflight = False
        self._slot_actions: list = []
        self._synced_slot_keys: set = set()              # dedup tracker for auto-sync
        self._slot_pred_last_notified: Dict[Tuple[int, str], float] = {}

    # ------------------------------------------------------------------
    def setup_flip_tracker_tab(self):
        """Flip Tracker popup: Flips (top) + Recipes (bottom), full width."""
        frm = self.flip_tracker_frame
        frm.rowconfigure(0, weight=0)
        frm.rowconfigure(1, weight=1)
        frm.columnconfigure(0, weight=1)

        c = self.colors

        # ── Toolbar ────────────────────────────────────────────────────────
        ft_toolbar = ttk.Frame(frm)
        ft_toolbar.grid(row=0, column=0, sticky="ew", padx=8, pady=(6, 4))

        ttk.Button(ft_toolbar, text="⟳ Sync from RuneLite",
                   command=self.sync_from_runelite).pack(side="left", padx=3)
        ttk.Button(ft_toolbar, text="Import RuneLite GE JSON",
                   command=self._tracker_import).pack(side="left", padx=3)
        ttk.Button(ft_toolbar, text="Add Manually",
                   command=self.flip_tracker_add_manual).pack(side="left", padx=3)
        ttk.Button(ft_toolbar, text="Toggle Open/Closed",
                   command=self.flip_tracker_toggle_status).pack(side="left", padx=3)
        ttk.Button(ft_toolbar, text="Delete",
                   command=self.flip_tracker_delete_selected).pack(side="left", padx=3)
        ttk.Button(ft_toolbar, text="Clear All",
                   command=self.flip_tracker_clear_all).pack(side="left", padx=3)
        ttk.Button(ft_toolbar, text="Refresh",
                   command=self.load_flip_tracker).pack(side="left", padx=3)
        ttk.Button(ft_toolbar, text="⬆ Sync Tracker → VPS",
               command=self.sync_flip_tracker_to_vps).pack(side="left", padx=6)

        ttk.Label(ft_toolbar, text="  Show:").pack(side="left")
        self.ft_filter_var = tk.StringVar(value="All")
        for txt in ("All", "Open", "Closed"):
            ttk.Radiobutton(ft_toolbar, text=txt, variable=self.ft_filter_var,
                            value=txt, command=self.load_flip_tracker).pack(side="left", padx=2)

        # ── Paned container: Flips (top) / Recipes (bottom) ───────────────
        ft_paned = ttk.PanedWindow(frm, orient="vertical")
        ft_paned.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 6))

        # ── TOP PANE: Flips ────────────────────────────────────────────────
        top_pane = ttk.Frame(ft_paned)
        top_pane.rowconfigure(1, weight=1)
        top_pane.columnconfigure(0, weight=1)
        ttk.Label(top_pane, text="Flips",
                  font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w", pady=(2, 0))
        ft_paned.add(top_pane, weight=1)

        ft_cols = ("Item", "Status", "Buy", "Sell", "Qty",
                   "Profit/Unit", "Total Profit", "ROI%", "Notes", "Date")
        ft_tree_frame = ttk.Frame(top_pane)
        ft_tree_frame.grid(row=1, column=0, sticky="nsew")
        ft_tree_frame.rowconfigure(0, weight=1)
        ft_tree_frame.columnconfigure(0, weight=1)

        ft_vsb = ttk.Scrollbar(ft_tree_frame, orient="vertical")
        ft_hsb = ttk.Scrollbar(ft_tree_frame, orient="horizontal")
        self.ft_tree = ttk.Treeview(
            ft_tree_frame, columns=ft_cols, show="headings",
            yscrollcommand=ft_vsb.set, xscrollcommand=ft_hsb.set
        )
        ft_vsb.config(command=self.ft_tree.yview)
        ft_hsb.config(command=self.ft_tree.xview)

        ft_col_widths = {
            "Item": 200, "Status": 70, "Buy": 95, "Sell": 95,
            "Qty": 60, "Profit/Unit": 95, "Total Profit": 105,
            "ROI%": 65, "Notes": 200, "Date": 130,
        }
        for col in ft_cols:
            self.ft_tree.heading(col, text=col,
                                 command=lambda _c=col: self._ft_sort(_c))
            self.ft_tree.column(col, width=ft_col_widths.get(col, 80), anchor="center")

        self.ft_tree.grid(row=0, column=0, sticky="nsew")
        ft_vsb.grid(row=0, column=1, sticky="ns")
        ft_hsb.grid(row=1, column=0, sticky="ew")

        self.ft_tree.tag_configure("profit",
            background=c.get("tree_bg", "#1e1e2e"), foreground="#a6e3a1")
        self.ft_tree.tag_configure("open",
            background=c.get("tree_bg", "#1e1e2e"), foreground="#cdd6f4")
        self.ft_tree.tag_configure("closed",
            background=c.get("tree_bg", "#1e1e2e"), foreground="#6c7086")
        self.ft_tree.tag_configure("loss",
            background=c.get("tree_bg", "#1e1e2e"), foreground="#f38ba8")
        self.ft_tree.bind("<Double-1>", self._ft_edit_notes)

        ft_summary = ttk.Frame(top_pane)
        ft_summary.grid(row=2, column=0, sticky="ew", pady=(0, 2))
        self.ft_total_lbl   = ttk.Label(ft_summary, text="Flips: 0")
        self.ft_profit_lbl  = ttk.Label(ft_summary, text="Total Profit: 0 gp")
        self.ft_avg_roi_lbl = ttk.Label(ft_summary, text="Avg ROI: 0.00%")
        for lbl in (self.ft_total_lbl, self.ft_profit_lbl, self.ft_avg_roi_lbl):
            lbl.pack(side="left", padx=12)

        ft_split_summary = ttk.Frame(top_pane)
        ft_split_summary.grid(row=3, column=0, sticky="ew", pady=(0, 2))
        self.ft_main_profit_lbl = ttk.Label(ft_split_summary, text="Main (RuneLite): 0 gp")
        self.ft_leaderboard_profit_lbl = ttk.Label(ft_split_summary, text="Leaderboard (Tracked): 0 gp")
        self.ft_main_profit_lbl.pack(side="left", padx=12)
        self.ft_leaderboard_profit_lbl.pack(side="left", padx=12)

        # ── BOTTOM PANE: Recipes ───────────────────────────────────────────
        bot_pane = ttk.Frame(ft_paned)
        bot_pane.rowconfigure(1, weight=1)
        bot_pane.columnconfigure(0, weight=1)
        ttk.Label(bot_pane, text="Recipes  (potions decant / seed→sapling)",
                  font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w", pady=(4, 0))
        ft_paned.add(bot_pane, weight=1)

        rec_cols = ("Recipe", "Buy Item", "Sell Item", "Buy Price", "Sell Price",
                    "Qty", "Profit/Unit", "Total Profit", "ROI%", "Date")
        rec_tree_frame = ttk.Frame(bot_pane)
        rec_tree_frame.grid(row=1, column=0, sticky="nsew")
        rec_tree_frame.rowconfigure(0, weight=1)
        rec_tree_frame.columnconfigure(0, weight=1)

        rec_vsb = ttk.Scrollbar(rec_tree_frame, orient="vertical")
        rec_hsb = ttk.Scrollbar(rec_tree_frame, orient="horizontal")
        self.ft_recipe_tree = ttk.Treeview(
            rec_tree_frame, columns=rec_cols, show="headings",
            yscrollcommand=rec_vsb.set, xscrollcommand=rec_hsb.set
        )
        rec_vsb.config(command=self.ft_recipe_tree.yview)
        rec_hsb.config(command=self.ft_recipe_tree.xview)

        rec_col_widths = {
            "Recipe": 200, "Buy Item": 165, "Sell Item": 165,
            "Buy Price": 90, "Sell Price": 90, "Qty": 60,
            "Profit/Unit": 95, "Total Profit": 105, "ROI%": 65, "Date": 130,
        }
        for col in rec_cols:
            self.ft_recipe_tree.heading(col, text=col,
                                        command=lambda _c=col: self._recipe_sort(_c))
            self.ft_recipe_tree.column(col, width=rec_col_widths.get(col, 80), anchor="center")

        self.ft_recipe_tree.grid(row=0, column=0, sticky="nsew")
        rec_vsb.grid(row=0, column=1, sticky="ns")
        rec_hsb.grid(row=1, column=0, sticky="ew")

        self.ft_recipe_tree.tag_configure("recipe_profit", foreground="#cba6f7")
        self.ft_recipe_tree.tag_configure("recipe_loss",   foreground="#f38ba8")

        rec_summary = ttk.Frame(bot_pane)
        rec_summary.grid(row=2, column=0, sticky="ew", pady=(0, 2))
        self.ft_recipe_total_lbl = ttk.Label(rec_summary,
                                             text="Recipes: 0  |  Total Profit: 0 gp")
        self.ft_recipe_total_lbl.pack(side="left", padx=12)

        self._ft_sort_col = None
        self._ft_sort_asc = True
        self._recipe_sort_col = None
        self._recipe_sort_asc = True

        self.load_flip_tracker()

    def _slot_sync_to_tracker(self, actions: list):
        """Auto-insert/close flip tracker entries based on completed GE slot actions."""
        if not getattr(self, "conn", None):
            return
        if not getattr(self, "_db_alive", True):
            return
        if not hasattr(self, "_synced_slot_keys"):
            self._synced_slot_keys = set()

        changed = False
        cur = self.conn.cursor()

        for act in actions:
            # Unique key per offer so we don't double-insert across refreshes
            key = (act.item_name, act.is_buy, act.offer_price or 0, act.qty_total)

            # SELL_NOW or HOLD_LOSS = buy order fully filled → record as open flip (need to sell)
            if act.action in ("SELL_NOW", "HOLD_LOSS") and act.is_buy:
                if key not in self._synced_slot_keys:
                    self._synced_slot_keys.add(key)
                    existing = cur.execute(
                        "SELECT id FROM flips WHERE name=? AND buy=? "
                        "AND COALESCE(status,'open')='open' " + self._flip_world_sql(),
                        (act.item_name, act.offer_price or 0)
                    ).fetchone()
                    if not existing:
                        ts = int(time.time())
                        cur.execute(
                            "INSERT INTO flips (item_id,name,buy,sell,profit_unit,qty,"
                            "est_profit,roi_pct,vol_buy,vol_sell,timeframe,ts,status,notes) "
                            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (act.item_id, act.item_name, act.offer_price or 0, 0, 0,
                             act.qty_total, 0, 0.0, 0, 0, "slot_advisor", ts,
                             "open", self._world_note("[auto] Buy complete — waiting to sell"))
                        )
                        changed = True

            # COMPLETE on a BUY = bought & collected → also open flip if not present
            elif act.action == "COMPLETE" and act.is_buy:
                if key not in self._synced_slot_keys:
                    self._synced_slot_keys.add(key)
                    existing = cur.execute(
                        "SELECT id FROM flips WHERE name=? AND buy=? "
                        "AND COALESCE(status,'open')='open' " + self._flip_world_sql(),
                        (act.item_name, act.offer_price or 0)
                    ).fetchone()
                    if not existing:
                        ts = int(time.time())
                        cur.execute(
                            "INSERT INTO flips (item_id,name,buy,sell,profit_unit,qty,"
                            "est_profit,roi_pct,vol_buy,vol_sell,timeframe,ts,status,notes) "
                            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (act.item_id, act.item_name, act.offer_price or 0, 0, 0,
                             act.qty_total, 0, 0.0, 0, 0, "slot_advisor", ts,
                             "open", self._world_note("[auto] Buy collected — waiting to sell"))
                        )
                        changed = True

            # COMPLETE on a SELL = sell done → close the matching open flip
            elif act.action == "COMPLETE" and not act.is_buy:
                if key not in self._synced_slot_keys:
                    self._synced_slot_keys.add(key)
                    sell_p = act.offer_price or 0
                    row = cur.execute(
                        "SELECT id,buy,qty FROM flips WHERE name=? "
                        "AND COALESCE(status,'open')='open' " + self._flip_world_sql() + " ORDER BY ts DESC LIMIT 1",
                        (act.item_name,)
                    ).fetchone()
                    if row:
                        rid, buy_p, qty = row
                        buy_p = buy_p or 0
                        qty   = qty or act.qty_total or 1
                        tax   = resale_cost(sell_p, act.item_name) if sell_p else 0
                        ppu   = sell_p - buy_p - tax
                        est   = ppu * qty
                        roi   = (est / (buy_p * qty) * 100) if buy_p and qty else 0.0
                        cur.execute(
                            "UPDATE flips SET sell=?,profit_unit=?,est_profit=?,"
                            "roi_pct=?,status='closed',notes=? WHERE id=?",
                            (sell_p, ppu, est, roi,
                             self._world_note("[auto] Sold via GE Slot Advisor"), rid)
                        )
                        changed = True

        if changed:
            self.conn.commit()
            self.root.after(0, self.load_flip_tracker)

    def _refresh_slot_characters(self):
        try:
            chars = _fu_list_characters()
            values = ["Auto"] + chars
        except Exception:
            values = ["Auto"]
        self.slot_char_combo["values"] = values
        if self.slot_char_var.get() not in values:
            self.slot_char_var.set("Auto")

    def _cancel_slot_auto_job(self) -> None:
        if self._slot_auto_job:
            self.root.after_cancel(self._slot_auto_job)
            self._slot_auto_job = None

    def _schedule_slot_auto_tick(self) -> None:
        self._slot_auto_job = self.root.after(30000, self._slot_auto_tick)

    def _slot_auto_toggle(self):
        self._cancel_slot_auto_job()
        if self.slot_auto_var.get():
            self.run_slot_scan()
            self._schedule_slot_auto_tick()

    def _slot_auto_tick(self):
        if self.slot_auto_var.get():
            self.run_slot_scan()
            self._schedule_slot_auto_tick()

    def run_slot_scan(self):
        if self._slot_scan_inflight:
            self.slot_status_lbl.config(text="Slot scan already running…")
            return

        try:
            character = self._slot_character_selection()
        except Exception:
            character = None

        self._slot_scan_inflight = True
        self.slot_status_lbl.config(text="Reading your Ryurex plugin slots…")
        self.slot_run_btn.config(state="disabled")
        threading.Thread(
            target=self._compute_slot_report,
            args=(character,),
            daemon=True,
        ).start()

    def _slot_character_selection(self) -> Optional[str]:
        char = self.slot_char_var.get()
        return None if char == "Auto" else char

    def _slot_set_no_offers_ui(self, free: int) -> None:
        self.slot_status_lbl.config(text="No active GE offers found.")
        self.slot_free_lbl.config(text=f"Free slots: {free}/8")
        self._slot_scan_inflight = False
        self.slot_run_btn.config(state="normal")

    def _slot_live_prices_from_latest(self, latest_raw: Dict[str, Any]) -> Dict[int, Dict[str, Optional[int]]]:
        live_prices: Dict[int, Dict[str, Optional[int]]] = {}
        for sid, data in latest_raw.items():
            try:
                iid = int(sid)
                hi = safe_int(data.get("high") or 0) or None
                lo = safe_int(data.get("low") or 0) or None
                live_prices[iid] = {"high": hi, "low": lo}
            except Exception:
                continue
        return live_prices

    def _format_slot_tree_row(self, act: Any) -> Tuple[Any, ...]:
        fill_pct = f"{act.qty_filled / act.qty_total * 100:.0f}%" if act.qty_total else "—"
        sug = f"{act.suggested_price:,}" if act.suggested_price else "—"
        gp = f"{act.gp_impact:+,}" if act.gp_impact is not None else "—"
        hi = f"{act.market_hi:,}" if act.market_hi else "—"
        lo = f"{act.market_lo:,}" if act.market_lo else "—"
        op = f"{act.offer_price:,}" if act.offer_price else "—"
        typ = "BUY" if act.is_buy else "SELL"
        return (
            act.slot + 1,
            act.item_name,
            typ,
            act.status,
            op,
            hi,
            lo,
            act.action,
            sug,
            gp,
            fill_pct,
        )

    def _slot_row_tags(self, act: Any) -> Tuple[str, str]:
        return act.action, f"act_{id(act)}"

    def _compute_slot_report(self, character: Optional[str]):
        if not HAS_SLOT_ADVISOR:
            self.root.after(0, lambda: self.slot_status_lbl.config(
                text="slot_advisor module unavailable."))
            self.root.after(0, lambda: setattr(self, "_slot_scan_inflight", False))
            self.root.after(0, lambda: self.slot_run_btn.config(state="normal"))
            return
        try:
            offers = _fu_current_offers(character)
            free = _fu_free_slots(character)

            if not offers:
                self.root.after(0, lambda f=free: self._slot_set_no_offers_ui(f))
                return

            ua = "RYUREXUltimateFlipper - SlotAdvisor"
            latest_raw = get_json("latest", ua).get("data", {})
            live_prices = self._slot_live_prices_from_latest(latest_raw)
            names = getattr(self, "item_name_map", None) or {}
            for offer in offers:  # the tax depends on the name, which the plugin does not always send
                if offer["item_name"] in ("", f"item#{offer['item_id']}"):
                    offer["item_name"] = names.get(offer["item_id"]) or offer["item_name"]

            actions = _fu_analyze_offers(offers, live_prices)
            self.root.after(0, lambda a=actions, f=free: self._slot_populate(a, f))
        except FileNotFoundError as e:
            msg = str(e)
            self.root.after(0, lambda m=msg: self.slot_status_lbl.config(text=f"FU Error: {m}"))
            self.root.after(0, lambda: setattr(self, "_slot_scan_inflight", False))
            self.root.after(0, lambda: self.slot_run_btn.config(state="normal"))
        except Exception as e:
            self.logger.exception("Slot scan error: %s", e)
            msg = str(e)
            self.root.after(0, lambda m=msg: self.slot_status_lbl.config(text=f"Error: {m}"))
            self.root.after(0, lambda: setattr(self, "_slot_scan_inflight", False))
            self.root.after(0, lambda: self.slot_run_btn.config(state="normal"))

    def _slot_populate(self, actions: list, free_count: int):
        self._slot_actions = actions
        tree = self.slot_tree
        for row in tree.get_children():
            tree.delete(row)
        for act in actions:
            tree.insert("", "end", values=self._format_slot_tree_row(act), tags=self._slot_row_tags(act))
        self.slot_free_lbl.config(text=f"Free slots: {free_count}/8")
        self.slot_status_lbl.config(
            text=f"{len(actions)} active slot(s) — updated {dt.datetime.now().strftime('%H:%M:%S')}")
        self._slot_scan_inflight = False
        self.slot_run_btn.config(state="normal")
        self._slot_sync_to_tracker(actions)
        # Auto-trigger predictions for the newly loaded slot items
        self.root.after(200, self._refresh_slot_predictions)

    def _selected_slot_tree_values(self) -> Optional[Tuple[Any, ...]]:
        sel = self.slot_tree.selection()
        if not sel:
            return None
        values = self.slot_tree.item(sel[0])["values"]
        return tuple(values) if values else None

    def _slot_detail_text(self, vals: Tuple[Any, ...]) -> str:
        info = f"Slot {vals[0]}: {vals[1]}  |  {vals[7]}"
        if vals[8] and vals[8] != "—":
            info += f"  |  Suggested: {vals[8]}"
        if vals[9] and vals[9] != "—":
            info += f"  |  GP Impact: {vals[9]}"
        for act in self._slot_actions:
            if act.slot + 1 == int(vals[0]):
                info += "\n" + act.detail
        return info

    def _slot_prediction_items(self) -> List[Tuple[int, str, str]]:
        return [
            (act.item_id, act.item_name, "BUY" if act.is_buy else "SELL")
            for act in self._slot_actions
            if act.item_id
        ]

    def _slot_on_select(self, _event=None):
        vals = self._selected_slot_tree_values()
        if vals:
            self.slot_detail_lbl.config(text=self._slot_detail_text(vals))

    # ==========================================================================
    # GE Slot Advisor — Price Predictions
    # ==========================================================================

    def _slot_pred_default_interval_seconds(self, timeframe: str) -> int:
        tf = (timeframe or "1h").strip()
        return {
            "1m": 60,
            "1h": 300,
            "4h": 900,
            "1d": 1800,
            "1mo": 3600,
        }.get(tf, 300)

    def _slot_pred_apply_interval_from_tf(self) -> None:
        default_sec = self._slot_pred_default_interval_seconds(self.slot_pred_auto_tf_var.get())
        self.slot_pred_auto_interval_sec.set(default_sec)
        self.save_config()

    def _cancel_slot_pred_auto_job(self) -> None:
        if self._slot_pred_auto_job:
            self.root.after_cancel(self._slot_pred_auto_job)
            self._slot_pred_auto_job = None

    def _schedule_slot_pred_auto_tick(self) -> None:
        sec = max(30, safe_int(self.slot_pred_auto_interval_sec.get(), 300))
        self._slot_pred_auto_job = self.root.after(sec * 1000, self._slot_pred_auto_tick)

    def _slot_pred_auto_toggle(self) -> None:
        self._cancel_slot_pred_auto_job()
        if self.slot_pred_auto_var.get():
            self._refresh_slot_predictions()
            self._schedule_slot_pred_auto_tick()
        self.save_config()

    def _slot_pred_auto_tick(self) -> None:
        if self.slot_pred_auto_var.get():
            self._refresh_slot_predictions()
            self._schedule_slot_pred_auto_tick()

    def _slot_selected_prediction_item(self) -> Optional[Dict[str, Any]]:
        sel = self.pred_tree.selection()
        if not sel:
            return None
        vals = self.pred_tree.item(sel[0], "values")
        if not vals:
            return None
        item_name = str(vals[0])
        return self._slot_pred_results_by_name.get(item_name)

    def _slot_alert_key(self, item_id: int, timeframe: str, direction: str, target: int) -> str:
        return f"slot:{item_id}:{timeframe}:{direction}:{target}"

    def _slot_add_selected_price_alert(self) -> None:
        row = self._slot_selected_prediction_item()
        if not row:
            messagebox.showwarning("Slot Predictor", "Select a prediction row first.")
            return
        item_id = safe_int(row.get("item_id"), 0)
        item_name = str(row.get("item_name", f"Item {item_id}"))
        timeframe = self.slot_pred_alert_tf_var.get() or "1h"
        direction = self.slot_pred_alert_dir_var.get() or "Above"
        target = safe_int(self.slot_pred_alert_target_var.get(), 0)
        if target <= 0:
            target = safe_int(row.get("price"), 0)
            self.slot_pred_alert_target_var.set(str(target))
        if target <= 0:
            messagebox.showwarning("Slot Predictor", "Set a valid target price.")
            return

        key = self._slot_alert_key(item_id, timeframe, direction, target)
        if any(a.get("key") == key for a in self.slot_price_alerts):
            messagebox.showinfo("Slot Predictor", "That slot price alert already exists.")
            return

        self.slot_price_alerts.append({
            "key": key,
            "item_id": item_id,
            "item_name": item_name,
            "timeframe": timeframe,
            "direction": direction,
            "target": target,
            "last_ts": 0.0,
            "hits": 0,
        })
        self.pred_status_lbl.config(text=f"Slot alerts: {len(self.slot_price_alerts)} active")
        self.display_alerts()
        self.save_config()

    def _slot_clear_price_alerts(self) -> None:
        self.slot_price_alerts = []
        self.pred_status_lbl.config(text="Slot alerts cleared.")
        self.display_alerts()

    def _slot_send_price_alert_discord(self, alert: Dict[str, Any], current_price: int) -> None:
        if not (self.discord_enabled and self.discord_webhook_url):
            return
        item_id = safe_int(alert.get("item_id"), 0)
        item_name = str(alert.get("item_name", f"Item {item_id}"))
        direction = str(alert.get("direction", "Above"))
        target = safe_int(alert.get("target"), 0)
        timeframe = str(alert.get("timeframe", "1h"))
        ge_url = self._item_page_url(item_name=item_name, item_id=item_id, prefer_remote=True)
        color = 0x2E7D32 if direction == "Above" else 0xEF6C00
        self.discord_notifier.send_custom_message(
            title=f"📈 Slot Price Alert — {item_name}",
            description=f"[Open {item_name} Item Page]({ge_url})",
            color=color,
            fields=[
                {"name": "Direction", "value": direction, "inline": True},
                {"name": "Timeframe", "value": timeframe, "inline": True},
                {"name": "Current", "value": f"{current_price:,}", "inline": True},
                {"name": "Target", "value": f"{target:,}", "inline": True},
            ],
            thumbnail_url=self._item_icon_url(item_id),
            url=ge_url,
        )

    def _slot_check_price_alerts(self, results: List[Dict[str, Any]]) -> int:
        if not self.slot_price_alerts:
            return 0
        by_id = {safe_int(r.get("item_id"), 0): r for r in results}
        now_ts = time.time()
        cooldown_sec = max(60, safe_int(self.slot_pred_alert_cooldown_min.get(), 15) * 60)
        fired = 0
        for alert in self.slot_price_alerts:
            item_id = safe_int(alert.get("item_id"), 0)
            row = by_id.get(item_id)
            if not row:
                continue
            current_price = safe_int(row.get("price"), 0)
            target = safe_int(alert.get("target"), 0)
            if current_price <= 0 or target <= 0:
                continue
            direction = str(alert.get("direction", "Above"))
            hit = (current_price >= target) if direction == "Above" else (current_price <= target)
            if not hit:
                continue
            last_ts = float(alert.get("last_ts", 0.0) or 0.0)
            if (now_ts - last_ts) < cooldown_sec:
                continue
            alert["last_ts"] = now_ts
            alert["hits"] = safe_int(alert.get("hits", 0), 0) + 1
            fired += 1
            self._slot_send_price_alert_discord(alert, current_price)
            self.play_notification()
        return fired

    def _refresh_slot_predictions(self):
        """Trigger background computation of price predictions for all active slot items."""
        if not self._slot_actions:
            self.pred_status_lbl.config(text="No active GE slots — refresh slots first.")
            return
        items = self._slot_prediction_items()
        if not items:
            self.pred_status_lbl.config(text="No slot items with valid IDs.")
            return
        self.pred_status_lbl.config(text="Fetching timeseries data…")
        threading.Thread(
            target=self._compute_slot_predictions,
            args=(items,),
            daemon=True
        ).start()

    def _fetch_item_timeseries_mids(self, item_id: int, timestep: str, ua: str,
                                    max_bars: int = 200) -> List[float]:
        """Fetch /timeseries for one item at *timestep*, return list of mid prices (oldest→newest)."""
        try:
            data = get_json(f"timeseries?id={item_id}&timestep={timestep}", ua)
            bars: List[dict] = data.get("data", [])
            if not bars:
                return []
            recent = bars[-max_bars:] if len(bars) > max_bars else bars
            mids: List[float] = []
            for bar in recent:
                h = safe_int(bar.get("avgHighPrice") or 0)
                lo = safe_int(bar.get("avgLowPrice") or 0)
                if h > 0 and lo > 0:
                    mids.append((h + lo) / 2.0)
            return mids
        except Exception:
            return []

    @staticmethod
    def _predict_direction(prices: List[float], lookback: int,
                           horizon: int) -> Dict[str, Any]:
        """OLS linear regression over last *lookback* prices; extrapolate *horizon* bars ahead.

        Returns dict: dir (↑/↓/→), pct (predicted % change), conf (R²-based quality 0–1).
        """
        tail = prices[-lookback:] if len(prices) >= lookback else prices
        n = len(tail)
        if n < 3:
            return {"dir": "→", "pct": 0.0, "conf": 0.0}
        try:
            arr       = np.array(tail, dtype=float)
            x         = np.arange(n, dtype=float)
            slope, intercept = np.polyfit(x, arr, 1)
            current   = arr[-1]
            predicted = slope * (n - 1 + horizon) + intercept
            pct       = (predicted - current) / current * 100.0 if current > 0 else 0.0

            # R² as quality proxy
            y_fit  = np.polyval([slope, intercept], x)
            ss_res = float(np.sum((arr - y_fit) ** 2))
            ss_tot = float(np.sum((arr - float(arr.mean())) ** 2))
            r2     = float(np.clip(1.0 - ss_res / ss_tot, 0.0, 1.0)) if ss_tot > 0 else 0.0

            # Scale conf by magnitude — needs ≥ 1% predicted to reach max confidence
            conf = float(np.clip(r2 * min(1.0, abs(pct) / 1.0), 0.0, 1.0))

            if pct > 0.3:
                direction = "↑"
            elif pct < -0.3:
                direction = "↓"
            else:
                direction = "→"
            return {"dir": direction, "pct": round(pct, 2), "conf": round(conf, 3)}
        except Exception:
            return {"dir": "→", "pct": 0.0, "conf": 0.0}

    def _slot_current_price(self, item_id: int, latest_raw: Dict[str, Any]) -> int:
        sid = str(item_id)
        latest = latest_raw.get(sid, {})
        cur_hi = safe_int(latest.get("high") or 0)
        cur_lo = safe_int(latest.get("low") or 0)
        return (cur_hi + cur_lo) // 2 if (cur_hi and cur_lo) else (cur_hi or cur_lo)

    def _slot_prediction_pack(self, item_id: int, ua: str) -> Dict[str, Dict[str, Any]]:
        mids_5m = self._fetch_item_timeseries_mids(item_id, "5m", ua, max_bars=200)
        mids_1h = self._fetch_item_timeseries_mids(item_id, "1h", ua, max_bars=200)
        mids_6h = self._fetch_item_timeseries_mids(item_id, "6h", ua, max_bars=200)
        return {
            "1m": self._predict_direction(mids_5m, lookback=5, horizon=1),
            "1h": self._predict_direction(mids_5m, lookback=12, horizon=12),
            "4h": self._predict_direction(mids_1h, lookback=24, horizon=4),
            "1d": self._predict_direction(mids_1h, lookback=48, horizon=24),
            "1mo": self._predict_direction(mids_6h, lookback=120, horizon=120),
        }

    def _slot_item_rsi(self, item_id: int) -> float:
        rsi_14 = -1.0
        try:
            if getattr(self, "conn", None):
                mom = self.conn.execute(
                    "SELECT rsi_14 FROM momentum_data WHERE item_id=?",
                    (item_id,)
                ).fetchone()
                if mom and mom[0] is not None:
                    rsi_14 = float(mom[0])
        except Exception:
            self.logger.debug("Momentum RSI lookup failed for item %s", item_id, exc_info=True)
        return rsi_14

    def _apply_slot_rsi_bias(self, preds: Dict[str, Dict[str, Any]], rsi_14: float) -> None:
        if rsi_14 > 70:
            for key in ("1m", "1h", "4h"):
                if preds[key]["dir"] == "↑":
                    preds[key]["conf"] = max(0.0, round(preds[key]["conf"] - 0.15, 3))
        elif 0 < rsi_14 < 30:
            for key in ("1m", "1h", "4h"):
                if preds[key]["dir"] == "↓":
                    preds[key]["conf"] = max(0.0, round(preds[key]["conf"] - 0.15, 3))

    def _slot_prediction_avg_conf(self, preds: Dict[str, Dict[str, Any]]) -> float:
        avg_conf = float(np.mean([
            preds["1m"]["conf"],
            preds["1h"]["conf"],
            preds["4h"]["conf"],
            preds["1d"]["conf"],
        ]))
        return round(avg_conf, 3)

    def _build_slot_prediction_result(
        self,
        item_id: int,
        item_name: str,
        slot_type: str,
        current_price: int,
        preds: Dict[str, Dict[str, Any]],
        rsi_14: float,
    ) -> Dict[str, Any]:
        return {
            "item_id": item_id,
            "item_name": item_name,
            "slot_type": slot_type,
            "price": current_price,
            "pred_1m": preds["1m"],
            "pred_1h": preds["1h"],
            "pred_4h": preds["4h"],
            "pred_1d": preds["1d"],
            "pred_1mo": preds["1mo"],
            "rsi_14": rsi_14,
            "avg_conf": self._slot_prediction_avg_conf(preds),
        }

    def _slot_fmt_pred(self, pred: Dict[str, Any]) -> str:
        sign = "+" if pred["pct"] >= 0 else ""
        return f"{pred['dir']} {sign}{pred['pct']:.1f}%"

    def _slot_conf_label(self, conf: float) -> str:
        if conf >= 0.55:
            return "High"
        if conf >= 0.25:
            return "Med"
        return "Low"

    def _slot_pred_row_tag(self, slot_type: str, p1m: Dict[str, Any], p1h: Dict[str, Any], p4h: Dict[str, Any]) -> str:
        dirs = [p1m["dir"], p1h["dir"], p4h["dir"]]
        ups = dirs.count("↑")
        downs = dirs.count("↓")
        if slot_type == "BUY":
            if ups >= 2:
                return "pred_favorable"
            if downs >= 2:
                return "pred_unfavorable"
        else:
            if ups >= 2:
                return "pred_favorable"
            if downs >= 2:
                return "pred_unfavorable"
        return "pred_neutral"

    def _slot_pred_alert_label(self, slot_type: str, p1m: Dict[str, Any], p1h: Dict[str, Any], p4h: Dict[str, Any], p1d: Dict[str, Any]) -> str:
        dirs = [p1m["dir"], p1h["dir"], p4h["dir"]]
        ups = dirs.count("↑")
        downs = dirs.count("↓")
        if slot_type == "BUY":
            if downs >= 2:
                return "⬇ Price dropping — act fast"
            if ups >= 2:
                return "⬆ Price rising — value up"
        else:
            if downs >= 2:
                return "⬇ Dropping — lower ask!"
            if ups >= 2:
                return "⬆ Rising — hold / reprice"
        return "—"

    def _slot_prediction_tree_row(self, row: Dict[str, Any]) -> Tuple[Tuple[Any, ...], str]:
        p1m = row["pred_1m"]
        p1h = row["pred_1h"]
        p4h = row["pred_4h"]
        p1d = row["pred_1d"]
        p1mo = row["pred_1mo"]
        slot_type = row["slot_type"]
        price_str = f"{row['price']:,}" if row["price"] else "—"
        tag = self._slot_pred_row_tag(slot_type, p1m, p1h, p4h)
        alert = self._slot_pred_alert_label(slot_type, p1m, p1h, p4h, p1d)
        values = (
            row["item_name"],
            slot_type,
            price_str,
            self._slot_fmt_pred(p1m),
            self._slot_fmt_pred(p1h),
            self._slot_fmt_pred(p4h),
            self._slot_fmt_pred(p1d),
            self._slot_fmt_pred(p1mo),
            self._slot_conf_label(row["avg_conf"]),
            alert,
        )
        return values, tag

    def _compute_slot_predictions(self, items: List[Tuple[int, str, str]]):
        """Background worker: fetch per-item timeseries and compute multi-horizon price direction."""
        try:
            ua = "RYUREXUltimateFlipper - SlotPredictions"
            lat_raw = get_json("latest", ua).get("data", {})

            results: List[Dict[str, Any]] = []
            seen_ids: set = set()

            for item_id, item_name, slot_type in items:
                if item_id in seen_ids:
                    continue
                seen_ids.add(item_id)

                try:
                    current_price = self._slot_current_price(item_id, lat_raw)
                    preds = self._slot_prediction_pack(item_id, ua)
                    rsi_14 = self._slot_item_rsi(item_id)
                    self._apply_slot_rsi_bias(preds, rsi_14)
                    results.append(
                        self._build_slot_prediction_result(
                            item_id,
                            item_name,
                            slot_type,
                            current_price,
                            preds,
                            rsi_14,
                        )
                    )
                except Exception as item_err:
                    self.logger.warning("Prediction error for %s: %s", item_name, item_err)
                    continue

            self.root.after(0, lambda r=results: self._slot_populate_predictions(r))
        except Exception as e:
            self.logger.exception("Slot predictions compute error: %s", e)
            self.root.after(0, lambda: self.pred_status_lbl.config(text=f"Prediction error: {e}"))

    def _slot_populate_predictions(self, results: List[Dict[str, Any]]):
        """Populate the Predictions treeview and fire alerts (runs on main thread)."""
        tree = self.pred_tree
        tree.delete(*tree.get_children())
        self._slot_pred_results_by_item = {safe_int(r.get("item_id"), 0): r for r in results}
        self._slot_pred_results_by_name = {
            str(r.get("item_name", "")): r for r in results if r.get("item_name")
        }

        if not results:
            self.pred_status_lbl.config(text="No predictions available.")
            return

        for r in results:
            values, tag = self._slot_prediction_tree_row(r)
            tree.insert("", "end", values=values, tags=(tag,))

        ts = dt.datetime.now().strftime("%H:%M:%S")
        fired = self._slot_check_price_alerts(results)
        fired_note = f" | alerts: {fired}" if fired > 0 else ""
        self.pred_status_lbl.config(text=f"Predictions updated {ts}{fired_note}")
        self._slot_check_prediction_alerts(results)

    def _slot_check_prediction_alerts(self, results: List[Dict[str, Any]]):
        """Fire winsound / Discord notifications when predictions cross magnitude thresholds."""
        # Slot prediction alerts are disabled (no sound or Discord calls).
        self.logger.debug("Slot prediction alerts disabled — skipping %d results", len(results))
        return

    # ==========================================================================
    # Tab 11 — Snipe Candidates
    # ==========================================================================
    def setup_snipe_tab(self):
        """Snipe Candidates: items sorted by time-since-last-trade (stalest first)."""
        frm = self.snipe_frame

        toolbar = ttk.Frame(frm)
        toolbar.pack(fill="x", padx=10, pady=(8, 4))

        self.snipe_run_btn = ttk.Button(toolbar, text="Find Snipe Candidates",
                                        command=self.run_snipe_scan)
        self.snipe_run_btn.pack(side="left", padx=4)

        ttk.Label(toolbar, text="  Min Price (k):").pack(side="left")
        self.snipe_min_price = tk.IntVar(value=200)
        ttk.Spinbox(toolbar, from_=0, to=1000000, increment=100,
                    textvariable=self.snipe_min_price, width=7).pack(side="left", padx=4)

        ttk.Label(toolbar, text="  Max Price (k):").pack(side="left")
        self.snipe_max_price = tk.IntVar(value=0)
        ttk.Spinbox(toolbar, from_=0, to=10000000, increment=100,
                textvariable=self.snipe_max_price, width=7).pack(side="left", padx=4)

        ttk.Label(toolbar, text="  Max Vol/Hr:").pack(side="left")
        self.snipe_max_vol = tk.DoubleVar(value=50.0)
        ttk.Spinbox(toolbar, from_=0.1, to=10000, increment=5.0, format="%.1f",
                    textvariable=self.snipe_max_vol, width=7).pack(side="left", padx=4)

        ttk.Label(toolbar, text="  Min Hours Ago:").pack(side="left")
        self.snipe_min_hours = tk.DoubleVar(value=0.0)
        ttk.Spinbox(toolbar, from_=0, to=720, increment=1,
                    textvariable=self.snipe_min_hours, width=6).pack(side="left", padx=4)

        ttk.Label(toolbar, text="  Top N:").pack(side="left")
        self.snipe_top_n = tk.IntVar(value=100)
        ttk.Spinbox(toolbar, from_=10, to=500, increment=10,
                    textvariable=self.snipe_top_n, width=6).pack(side="left", padx=4)

        self.snipe_auto_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(toolbar, text="Auto (5m)", variable=self.snipe_auto_var,
                        command=self._snipe_auto_toggle).pack(side="left", padx=4)

        self.snipe_status_lbl = ttk.Label(toolbar, text="Click 'Find Snipe Candidates' to scan.")
        self.snipe_status_lbl.pack(side="left", padx=12)

        cols = ("Item", "Hours Ago", "Mid Price", "High", "Low",
                "Vol/Hr", "Spread %", "Net Profit/u", "ROI %", "Pot. Profit (k)", "GE Limit")
        tree_frm = ttk.Frame(frm)
        tree_frm.pack(fill="both", expand=True, padx=10, pady=(8, 6))

        pv = ttk.Scrollbar(tree_frm, orient="vertical")
        ph = ttk.Scrollbar(tree_frm, orient="horizontal")
        self.snipe_tree = ttk.Treeview(tree_frm, columns=cols, show="headings",
                                        yscrollcommand=pv.set, xscrollcommand=ph.set)
        pv.config(command=self.snipe_tree.yview)
        ph.config(command=self.snipe_tree.xview)

        col_w = {
            "Item": 185, "Hours Ago": 85, "Mid Price": 95,
            "High": 85, "Low": 85, "Vol/Hr": 70, "Spread %": 70,
            "Net Profit/u": 95, "ROI %": 63, "Pot. Profit (k)": 100, "GE Limit": 70,
        }
        for col in cols:
            self.snipe_tree.heading(col, text=col,
                                     command=lambda _c=col: self._snipe_sort(_c))
            self.snipe_tree.column(col, width=col_w.get(col, 80), anchor="center")

        self.snipe_tree.grid(row=0, column=0, sticky="nsew")
        pv.grid(row=0, column=1, sticky="ns")
        ph.grid(row=1, column=0, sticky="ew")
        tree_frm.rowconfigure(0, weight=1)
        tree_frm.columnconfigure(0, weight=1)

        self.snipe_tree.tag_configure("stale_24",  foreground="#f9e2af")
        self.snipe_tree.tag_configure("stale_12",  foreground="#f5c2e7")
        self.snipe_tree.tag_configure("stale_6",   foreground="#cdd6f4")
        self.snipe_tree.tag_configure("stale_low", foreground="#585b70")

        self.snipe_tree.bind("<Button-3>", self._snipe_right_click)
        self.snipe_tree.bind("<Double-1>", self._snipe_open_ge_tracker)

        self._snipe_data: list[dict] = []
        self._snipe_sort_col: Optional[str] = None
        self._snipe_sort_asc: bool = True
        self._snipe_auto_job = None
        self._snipe_scan_inflight = False

    def _snipe_auto_toggle(self):
        self._cancel_snipe_auto_job()
        if self.snipe_auto_var.get():
            self.run_snipe_scan()
            self._schedule_snipe_auto_tick()

    def _snipe_auto_tick(self):
        if self.snipe_auto_var.get():
            self.run_snipe_scan()
            self._schedule_snipe_auto_tick()

    def _cancel_snipe_auto_job(self) -> None:
        if self._snipe_auto_job:
            self.root.after_cancel(self._snipe_auto_job)
            self._snipe_auto_job = None

    def _schedule_snipe_auto_tick(self) -> None:
        self._snipe_auto_job = self.root.after(300000, self._snipe_auto_tick)

    def _build_snipe_latest_lookup(self, latest_raw: Dict[str, Any]) -> Dict[int, Dict[str, int]]:
        latest: Dict[int, Dict[str, int]] = {}
        for sid, data in latest_raw.items():
            try:
                latest[int(sid)] = {
                    "high": safe_int(data.get("high") or 0),
                    "highTime": data.get("highTime") or 0,
                    "low": safe_int(data.get("low") or 0),
                    "lowTime": data.get("lowTime") or 0,
                }
            except Exception:
                continue
        return latest

    def _build_snipe_agg6h_lookup(self, agg6h_raw: Dict[str, Any]) -> Dict[int, Dict[str, int]]:
        agg6h: Dict[int, Dict[str, int]] = {}
        for sid, data in agg6h_raw.items():
            try:
                agg6h[int(sid)] = {
                    "avgHighPrice": safe_int(data.get("avgHighPrice") or 0),
                    "highPriceVolume": safe_int(data.get("highPriceVolume") or 0),
                    "avgLowPrice": safe_int(data.get("avgLowPrice") or 0),
                    "lowPriceVolume": safe_int(data.get("lowPriceVolume") or 0),
                }
            except Exception:
                continue
        return agg6h

    def _snipe_scan_params(self) -> Tuple[set[int], int, Optional[int], float, float, int]:
        blocked = {b["id"] for b in self.blocklist}
        min_price = self.snipe_min_price.get() * 1000
        max_price_k = safe_int(self.snipe_max_price.get(), 0)
        max_price = (max_price_k * 1000) if max_price_k > 0 else None
        max_vol = self.snipe_max_vol.get()
        min_hrs = self.snipe_min_hours.get()
        top_n = self.snipe_top_n.get()
        return blocked, min_price, max_price, max_vol, min_hrs, top_n

    def _snipe_row_tag(self, hours_ago: float) -> str:
        if hours_ago > 24:
            return "stale_24"
        if hours_ago > 12:
            return "stale_12"
        if hours_ago > 6:
            return "stale_6"
        return "stale_low"

    def _snipe_row_profit_metrics(self, row: Dict[str, Any]) -> Tuple[int, float, float]:
        high = row["high"] or 0
        low = row["low"] or 0
        if high > 0 and low > 0:
            net_profit = high - low - resale_cost(high, row.get("name"))
            roi_pct = (net_profit / low * 100) if low > 0 else 0.0
        else:
            net_profit = 0
            roi_pct = 0.0
        limit = row["limit"] or 0
        daily_vol_est = row["vol_hr"] * 24
        eff_qty = min(limit, daily_vol_est) if limit else daily_vol_est
        pot_profit_k = (net_profit * eff_qty) / 1000 if net_profit > 0 and eff_qty > 0 else 0.0
        return net_profit, roi_pct, pot_profit_k

    def _format_snipe_tree_row(self, row: Dict[str, Any], net_profit: int, roi_pct: float, pot_profit_k: float) -> Tuple[str, ...]:
        hours_ago = row["hours_ago"]
        high = row["high"] or 0
        low = row["low"] or 0
        hours_ago_str = f"{hours_ago:.1f}h" if hours_ago < 998 else "No data"
        return (
            row["name"],
            hours_ago_str,
            f"{int(row['mid']):,}",
            f"{high:,}" if high else "—",
            f"{low:,}" if low else "—",
            f"{row['vol_hr']:.1f}",
            f"{row['spread_pct']:.1f}%",
            f"{net_profit:+,}" if (high and low) else "—",
            f"{roi_pct:.2f}%" if (high and low) else "—",
            f"{pot_profit_k:.1f}" if pot_profit_k > 0 else "—",
            str(row["limit"]) if row["limit"] else "?",
        )

    def _snipe_sort_value(self, value: str) -> Any:
        v = value.strip().rstrip("%h").lstrip("+").replace(",", "")\
            .replace("?", "0").replace("—", "0").replace("No data", "9999")
        try:
            return float(v)
        except Exception:
            return v

    def _selected_snipe_row_id(self) -> Optional[str]:
        sel = self.snipe_tree.selection()
        if not sel:
            return None
        return sel[0]

    def _snipe_row_name(self, row_id: str) -> str:
        vals = self.snipe_tree.item(row_id, "values")
        return str(vals[0]) if vals else ""

    def _snipe_row_item_id(self, row_id: str) -> Optional[int]:
        for tag in self.snipe_tree.item(row_id, "tags"):
            try:
                return int(tag)
            except ValueError:
                continue
        return None

    def run_snipe_scan(self):
        if self._snipe_scan_inflight:
            self.snipe_status_lbl.config(text="Snipe scan already running…")
            return

        blocked, min_price, max_price, max_vol, min_hrs, top_n = self._snipe_scan_params()
        self._snipe_scan_inflight = True
        self.snipe_status_lbl.config(text="Fetching data…")
        self.snipe_run_btn.config(state="disabled")
        threading.Thread(
            target=self._compute_snipe_report,
            args=(blocked, min_price, max_price, max_vol, min_hrs, top_n),
            daemon=True,
        ).start()

    def _compute_snipe_report(
        self,
        blocked: set[int],
        min_price: int,
        max_price: Optional[int],
        max_vol: float,
        min_hrs: float,
        top_n: int,
    ):
        if not HAS_SNIPE:
            self.root.after(0, lambda: self.snipe_status_lbl.config(text="snipe module not available."))
            self.root.after(0, lambda: setattr(self, "_snipe_scan_inflight", False))
            self.root.after(0, lambda: self.snipe_run_btn.config(state="normal"))
            return
        try:
            ua = "RYUREXUltimateFlipper - SnipeCandidates"
            latest_raw = get_json("latest", ua).get("data", {})
            agg6h_raw  = get_json("6h",     ua).get("data", {})

            latest = self._build_snipe_latest_lookup(latest_raw)
            agg6h = self._build_snipe_agg6h_lookup(agg6h_raw)

            results = _compute_snipe_candidates(
                self.mapping, latest, agg6h,
                min_price=min_price, max_price=max_price, max_vol_hr=max_vol,
                min_hours_ago=min_hrs, top_n=top_n, blocklist=blocked,
            )
            results = self._apply_snipe_recency_suppression(results, top_n)
            self.root.after(0, lambda r=results: self._snipe_populate(r))
        except Exception as e:
            self.logger.exception("Snipe scan error: %s", e)
            msg = str(e)
            self.root.after(0, lambda m=msg: self.snipe_status_lbl.config(text=f"Error: {m}"))
            self.root.after(0, lambda: setattr(self, "_snipe_scan_inflight", False))
            self.root.after(0, lambda: self.snipe_run_btn.config(state="normal"))

    def _snipe_populate(self, results: list[dict]):
        self._snipe_data = results
        tree = self.snipe_tree
        for row in tree.get_children():
            tree.delete(row)
        for r in results:
            tag = self._snipe_row_tag(r["hours_ago"])
            net_profit, roi_pct, pot_profit_k = self._snipe_row_profit_metrics(r)
            tree.insert(
                "",
                "end",
                values=self._format_snipe_tree_row(r, net_profit, roi_pct, pot_profit_k),
                tags=(tag, str(r["iid"])),
            )
        self.snipe_status_lbl.config(
            text=f"{len(results)} candidates — updated {dt.datetime.now().strftime('%H:%M:%S')}")
        self._snipe_scan_inflight = False
        self.snipe_run_btn.config(state="normal")

    def _apply_snipe_recency_suppression(self, results: List[Dict[str, Any]], top_n: int) -> List[Dict[str, Any]]:
        if not results:
            return results
        now_ts = time.time()
        recent_window_sec = 7200
        fresh: List[Dict[str, Any]] = []
        stale: List[Dict[str, Any]] = []
        with self._snipe_recent_lock:
            for row in results:
                item_id = safe_int(row.get("iid"), 0)
                if item_id <= 0:
                    stale.append(row)
                    continue
                last_seen = safe_float(self._snipe_recent_seen.get(item_id, 0.0), 0.0)
                if (now_ts - last_seen) >= recent_window_sec:
                    fresh.append(row)
                else:
                    stale.append(row)
            ranked = fresh[:max(1, top_n)]
            if not ranked:
                ranked = stale[:max(1, top_n)]
            for row in ranked:
                item_id = safe_int(row.get("iid"), 0)
                if item_id > 0:
                    self._snipe_recent_seen[item_id] = now_ts
        return ranked

    def _snipe_sort(self, col: str):
        if self._snipe_sort_col == col:
            self._snipe_sort_asc = not self._snipe_sort_asc
        else:
            self._snipe_sort_col = col
            self._snipe_sort_asc = False
        tree = self.snipe_tree
        rows = [(tree.set(c, col), c) for c in tree.get_children("")]

        def _cv(v: str):
            return self._snipe_sort_value(v)
        rows.sort(key=lambda x: _cv(x[0]), reverse=not self._snipe_sort_asc)
        for idx, (_, c) in enumerate(rows):
            tree.move(c, "", idx)

    def _snipe_open_ge_tracker(self, _event=None):
        row_id = self._selected_snipe_row_id()
        if not row_id:
            return
        name = self._snipe_row_name(row_id)
        if name:
            webbrowser.open(self._item_page_url(item_name=name, item_id=self._snipe_row_item_id(row_id)))

    def _snipe_chart(self, _event=None):
        row_id = self._selected_snipe_row_id()
        if not row_id:
            return
        iid = self._snipe_row_item_id(row_id)
        if iid is not None:
            threading.Thread(target=self.show_margin_chart, args=(iid,), daemon=True).start()

    def _snipe_right_click(self, event):
        row_id = self.snipe_tree.identify_row(event.y)
        if not row_id:
            return
        self.snipe_tree.selection_set(row_id)
        item_id = self._snipe_row_item_id(row_id)
        name = self._snipe_row_name(row_id)
        menu = tk.Menu(self.root, tearoff=0)
        self._style_menu(menu)
        if item_id:
            menu.add_command(
                label="View Chart",
                command=lambda i=item_id: threading.Thread(
                    target=self.show_margin_chart, args=(i,), daemon=True).start())
            menu.add_command(
                label="Add to Favorites",
                command=lambda i=item_id, n=name: self._snipe_add_fav(i, n))
            menu.add_command(
                label="Block Item",
                command=lambda i=item_id, n=name: self._snipe_block(i, n))
        menu.tk_popup(event.x_root, event.y_root)

    def _snipe_add_fav(self, item_id: int, name: str):
        if item_id not in self.favorites:
            self.favorites.append(item_id)
            self.save_config()
            messagebox.showinfo("Favorites", f"{name} added to Favorites.")

    def _snipe_block(self, item_id: int, name: str):
        if not any(b["id"] == item_id for b in self.blocklist):
            self.blocklist.append({"id": item_id, "name": name})
            self.save_config()
        # Remove the row from the snipe tree immediately
        for row in self.snipe_tree.get_children():
            for tag in self.snipe_tree.item(row, "tags"):
                try:
                    if int(tag) == item_id:
                        self.snipe_tree.delete(row)
                        break
                except ValueError:
                    continue

    # ==========================================================================
    # Tab 12 — Conversion Arbitrage
    # ==========================================================================
    def setup_conversion_tab(self):
        """Conversion Arbitrage: potion decanting, armour sets, godsword assembly."""
        frm = self.conversion_frame

        toolbar = ttk.Frame(frm)
        toolbar.pack(fill="x", padx=10, pady=(8, 4))

        self.conv_run_btn = ttk.Button(toolbar, text="Run Conversion Scan",
                                       command=self.run_conversion_scan)
        self.conv_run_btn.pack(side="left", padx=4)

        self.conv_auto_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(toolbar, text="Auto-refresh every", variable=self.conv_auto_var,
                        command=self._conv_auto_toggle).pack(side="left", padx=4)
        self.conv_auto_interval_sec = tk.IntVar(value=120)
        ttk.Spinbox(
            toolbar,
            from_=30,
            to=3600,
            increment=10,
            width=6,
            textvariable=self.conv_auto_interval_sec,
        ).pack(side="left", padx=(4, 2))
        ttk.Label(toolbar, text="sec").pack(side="left", padx=(0, 8))

        self.conv_status_lbl = ttk.Label(toolbar, text="Click 'Run Conversion Scan' to scan.")
        self.conv_status_lbl.pack(side="left", padx=12)

        self.conv_inner_nb = ttk.Notebook(frm)
        self.conv_inner_nb.pack(fill="both", expand=True, padx=10, pady=(4, 6))

        self.conv_ps_frame = ttk.Frame(self.conv_inner_nb)
        self.conv_sets_frame = ttk.Frame(self.conv_inner_nb)
        self.conv_craft_frame = ttk.Frame(self.conv_inner_nb)
        self.conv_alch_frame = ttk.Frame(self.conv_inner_nb)
        self.conv_herb_frame = ttk.Frame(self.conv_inner_nb)
        self.conv_decant_frame = ttk.Frame(self.conv_inner_nb)
        self.conv_inner_nb.add(self.conv_ps_frame, text="Potions & Saplings")
        self.conv_inner_nb.add(self.conv_decant_frame, text="Potion Decant")
        self.conv_inner_nb.add(self.conv_sets_frame, text="Sets & Godswords")
        self.conv_inner_nb.add(self.conv_craft_frame, text="Crafting")
        self.conv_inner_nb.add(self.conv_alch_frame, text="High Alch")
        self.conv_inner_nb.add(self.conv_herb_frame, text="Herb")

        self._conv_filters: Dict[str, Dict[str, tk.Variable]] = {
            "ps_potions": {
                "min_profit_k": tk.IntVar(value=0),
                "min_roi": tk.DoubleVar(value=0.0),
                "min_profit_hr_k": tk.DoubleVar(value=0.0),
            },
            "decant": {
                "min_profit_k": tk.IntVar(value=0),
                "min_roi": tk.DoubleVar(value=0.0),
                "min_profit_hr_k": tk.DoubleVar(value=0.0),
            },
            "ps_saplings": {
                "min_profit_k": tk.IntVar(value=0),
                "min_roi": tk.DoubleVar(value=0.0),
                "min_profit_hr_k": tk.DoubleVar(value=0.0),
            },
            "sets": {
                "min_profit_k": tk.IntVar(value=0),
                "min_roi": tk.DoubleVar(value=0.0),
                "min_profit_hr_k": tk.DoubleVar(value=0.0),
            },
            "craft": {
                "min_profit_k": tk.IntVar(value=0),
                "min_roi": tk.DoubleVar(value=0.0),
                "min_profit_hr_k": tk.DoubleVar(value=0.0),
            },
            "alch": {
                "min_profit_k": tk.IntVar(value=0),
                "min_roi": tk.DoubleVar(value=0.0),
                "min_profit_hr_k": tk.DoubleVar(value=0.0),
            },
            "herb": {
                "min_profit_k": tk.IntVar(value=0),
                "min_roi": tk.DoubleVar(value=0.0),
                "min_profit_hr_k": tk.DoubleVar(value=0.0),
            },
        }

        conv_filter_cfg = self.config.get("conversion_filters", {}) if isinstance(getattr(self, "config", None), dict) else {}
        if isinstance(conv_filter_cfg, dict):
            for key, filters in self._conv_filters.items():
                raw = conv_filter_cfg.get(key, {})
                if not isinstance(raw, dict):
                    continue
                filters["min_profit_k"].set(max(0, safe_int(raw.get("min_profit_k"), 0)))
                filters["min_roi"].set(max(0.0, safe_float(raw.get("min_roi"), 0.0)))
                filters["min_profit_hr_k"].set(max(0.0, safe_float(raw.get("min_profit_hr_k"), 0.0)))

        def _add_filter_bar(parent: ttk.Frame, key: str) -> None:
            bar = ttk.Frame(parent)
            bar.pack(fill="x", padx=6, pady=(6, 4))
            ttk.Label(bar, text="Min Profit (k):").pack(side="left")
            ttk.Spinbox(
                bar, from_=0, to=100000, increment=50, width=7,
                textvariable=self._conv_filters[key]["min_profit_k"],
            ).pack(side="left", padx=(4, 8))
            ttk.Label(bar, text="Min ROI %:").pack(side="left")
            ttk.Spinbox(
                bar, from_=0, to=100, increment=0.5, format="%.1f", width=6,
                textvariable=self._conv_filters[key]["min_roi"],
            ).pack(side="left", padx=(4, 8))
            ttk.Label(bar, text="Min Profit/Hr (k):").pack(side="left")
            ttk.Spinbox(
                bar, from_=0, to=200000, increment=100, format="%.0f", width=8,
                textvariable=self._conv_filters[key]["min_profit_hr_k"],
            ).pack(side="left", padx=(4, 8))
            ttk.Button(bar, text="Apply", command=self.run_conversion_scan).pack(side="left")

        _add_filter_bar(self.conv_sets_frame, "sets")
        _add_filter_bar(self.conv_decant_frame, "decant")
        ttk.Label(
            self.conv_decant_frame,
            text="Other decant routes (1>3, 2>4, 3>1, ...). 3>4 stays in Potions & Saplings. Prices after GE tax; 4h and day profit use your volume share.",
            foreground="#888888",
        ).pack(anchor="w", padx=8, pady=(0, 4))
        decant_wrap = ttk.Frame(self.conv_decant_frame)
        decant_wrap.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.conv_decant_tree = ttk.Treeview(decant_wrap, show="headings", height=14)
        _decant_cols = ("potion", "route", "buy", "sell", "margin", "profit4h", "profitday", "roi", "limited")
        _decant_heads = ["Potion", "Route", "Buy", "Sell", "Margin / potion", "Profit 4h", "Profit day", "ROI %", "Limited by"]
        _decant_widths = [190, 80, 90, 90, 110, 120, 130, 70, 100]
        self.conv_decant_tree["columns"] = _decant_cols
        for _c, _h, _w in zip(_decant_cols, _decant_heads, _decant_widths):
            self.conv_decant_tree.heading(_c, text=_h)
            self.conv_decant_tree.column(_c, width=_w, anchor="w" if _c == "potion" else "center")
        _dsb = ttk.Scrollbar(decant_wrap, orient="vertical", command=self.conv_decant_tree.yview)
        self.conv_decant_tree.configure(yscrollcommand=_dsb.set)
        _dsb.pack(side="right", fill="y")
        self.conv_decant_tree.pack(side="left", fill="both", expand=True)
        _add_filter_bar(self.conv_craft_frame, "craft")
        _add_filter_bar(self.conv_alch_frame, "alch")
        _add_filter_bar(self.conv_herb_frame, "herb")

        # Potions (top) + Saplings (bottom) inside Conversion tab
        ps_pane = ttk.PanedWindow(self.conv_ps_frame, orient="vertical")
        ps_pane.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        pot_wrap = ttk.Frame(ps_pane)
        pot_wrap.rowconfigure(2, weight=1)
        pot_wrap.columnconfigure(0, weight=1)
        ttk.Label(pot_wrap, text="Potions", font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w")
        pot_filter = ttk.Frame(pot_wrap)
        pot_filter.grid(row=1, column=0, sticky="ew", pady=(2, 4))
        ttk.Label(pot_filter, text="Min Profit (k):").pack(side="left")
        ttk.Spinbox(pot_filter, from_=0, to=100000, increment=50, width=7,
                textvariable=self._conv_filters["ps_potions"]["min_profit_k"]).pack(side="left", padx=(4, 8))
        ttk.Label(pot_filter, text="Min ROI %:").pack(side="left")
        ttk.Spinbox(pot_filter, from_=0, to=100, increment=0.5, format="%.1f", width=6,
                textvariable=self._conv_filters["ps_potions"]["min_roi"]).pack(side="left", padx=(4, 8))
        ttk.Label(pot_filter, text="Min Profit/Hr (k):").pack(side="left")
        ttk.Spinbox(pot_filter, from_=0, to=200000, increment=100, format="%.0f", width=8,
                textvariable=self._conv_filters["ps_potions"]["min_profit_hr_k"]).pack(side="left", padx=(4, 8))
        ttk.Button(pot_filter, text="Apply", command=self.run_conversion_scan).pack(side="left")
        ps_pane.add(pot_wrap, weight=1)

        self.conv_ps_potions_tree = ttk.Treeview(pot_wrap, show="headings", height=8)
        self.conv_ps_potions_tree.grid(row=2, column=0, sticky="nsew")
        pot_cols = ("potion", "profit_after_tax", "roi", "buy3", "sell4", "cost", "return", "vol3", "vol4", "trend3", "trend4", "action")
        pot_headers = ["Potion", "Profit (After Tax)", "ROI %", "Buy (3)", "Sell (4)", "Cost", "Return", "Vol (3, 4h)", "Vol (4, 4h)", "Trend (3)", "Trend (4)", "Action"]
        pot_widths = [160, 120, 68, 86, 86, 98, 98, 92, 92, 102, 102, 78]
        self.conv_ps_potions_tree["columns"] = pot_cols
        for col, header, width in zip(pot_cols, pot_headers, pot_widths):
            self.conv_ps_potions_tree.heading(col, text=header)
            self.conv_ps_potions_tree.column(col, width=width, anchor="center")

        sap_wrap = ttk.Frame(ps_pane)
        sap_wrap.rowconfigure(2, weight=1)
        sap_wrap.columnconfigure(0, weight=1)
        ttk.Label(sap_wrap, text="Seed → Saplings", font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w")
        sap_filter = ttk.Frame(sap_wrap)
        sap_filter.grid(row=1, column=0, sticky="ew", pady=(2, 4))
        ttk.Label(sap_filter, text="Min Profit (k):").pack(side="left")
        ttk.Spinbox(sap_filter, from_=0, to=100000, increment=50, width=7,
                textvariable=self._conv_filters["ps_saplings"]["min_profit_k"]).pack(side="left", padx=(4, 8))
        ttk.Label(sap_filter, text="Min ROI %:").pack(side="left")
        ttk.Spinbox(sap_filter, from_=0, to=100, increment=0.5, format="%.1f", width=6,
                textvariable=self._conv_filters["ps_saplings"]["min_roi"]).pack(side="left", padx=(4, 8))
        ttk.Label(sap_filter, text="Min Profit/Hr (k):").pack(side="left")
        ttk.Spinbox(sap_filter, from_=0, to=200000, increment=100, format="%.0f", width=8,
                textvariable=self._conv_filters["ps_saplings"]["min_profit_hr_k"]).pack(side="left", padx=(4, 8))
        ttk.Button(sap_filter, text="Apply", command=self.run_conversion_scan).pack(side="left")
        ps_pane.add(sap_wrap, weight=1)

        self.conv_ps_sapling_tree = ttk.Treeview(sap_wrap, show="headings", height=8)
        self.conv_ps_sapling_tree.grid(row=2, column=0, sticky="nsew")
        sap_cols = ("tree", "profit_after_tax", "roi", "seed", "sap", "cost", "return", "vol_seed", "vol_sap", "trend_seed", "trend_sap", "action")
        sap_headers = ["Tree", "Profit (After Tax)", "ROI %", "Buy Seed", "Sell Sap", "Cost", "Return", "Vol Seed (4h)", "Vol Sap (4h)", "Trend (Seed)", "Trend (Sap)", "Action"]
        sap_widths = [120, 120, 68, 84, 84, 98, 98, 92, 92, 106, 106, 78]
        self.conv_ps_sapling_tree["columns"] = sap_cols
        for col, header, width in zip(sap_cols, sap_headers, sap_widths):
            self.conv_ps_sapling_tree.heading(col, text=header)
            self.conv_ps_sapling_tree.column(col, width=width, anchor="center")

        cols = (
            "Type", "Main Set", "Direction", "Components",
            "Buy Price", "Sell (Net)", "Vol/h", "Profit/Unit", "Profit/Hr (k)", "Trend", "ROI %"
        )
        col_ws = {
            "Type": 90,
            "Main Set": 180,
            "Direction": 100,
            "Components": 530,
            "Buy Price": 100,
            "Sell (Net)": 100,
            "Vol/h": 80,
            "Profit/Unit": 95,
            "Profit/Hr (k)": 110,
            "Trend": 110,
            "ROI %": 70,
        }
        tf = ttk.Frame(self.conv_sets_frame)
        tf.pack(fill="both", expand=True)
        pv2 = ttk.Scrollbar(tf, orient="vertical")
        ph2 = ttk.Scrollbar(tf, orient="horizontal")
        self.conv_sets_tree = ttk.Treeview(
            tf,
            columns=cols,
            show="tree headings",
            yscrollcommand=pv2.set,
            xscrollcommand=ph2.set,
        )
        pv2.config(command=self.conv_sets_tree.yview)
        ph2.config(command=self.conv_sets_tree.xview)
        self.conv_sets_tree.heading("#0", text="Breakdown")
        self.conv_sets_tree.column("#0", width=280, anchor="w")
        for col in cols:
            self.conv_sets_tree.heading(
                col,
                text=col,
                command=lambda _c=col, _t=self.conv_sets_tree: self._conv_sort(_t, _c),
            )
            anchor = "w" if col in ("Main Set", "Components") else "center"
            self.conv_sets_tree.column(col, width=col_ws.get(col, 80), anchor=anchor)
        self.conv_sets_tree.grid(row=0, column=0, sticky="nsew")
        pv2.grid(row=0, column=1, sticky="ns")
        ph2.grid(row=1, column=0, sticky="ew")
        tf.rowconfigure(0, weight=1)
        tf.columnconfigure(0, weight=1)
        self.conv_sets_tree.tag_configure("profit", foreground="#a6e3a1")
        self.conv_sets_tree.tag_configure("marginal", foreground="#f9e2af")
        self.conv_sets_tree.tag_configure("loss", foreground="#f38ba8")
        self._configure_trend_tags(self.conv_sets_tree)
        self.conv_sets_tree.bind("<Button-1>", self._on_conv_sets_click)

        # High Alch sub-tab tree
        alch_cols = ("Item", "Market Buy", "High Alch Val", "Nature Rune",
                 "Profit/Alch", "Profit/Hr (k)", "Pot. Profit (k)", "Trend", "ROI %", "GE Limit")
        alch_col_w = {
            "Item": 155, "Market Buy": 90, "High Alch Val": 100, "Nature Rune": 90,
            "Profit/Alch": 85, "Profit/Hr (k)": 95, "Pot. Profit (k)": 100,
            "Trend": 110,
            "ROI %": 65, "GE Limit": 70,
        }
        _atf = ttk.Frame(self.conv_alch_frame)
        _atf.pack(fill="both", expand=True)
        _apv = ttk.Scrollbar(_atf, orient="vertical")
        _aph = ttk.Scrollbar(_atf, orient="horizontal")
        self.conv_alch_tree = ttk.Treeview(
            _atf, columns=alch_cols, show="headings",
            yscrollcommand=_apv.set, xscrollcommand=_aph.set)
        _apv.config(command=self.conv_alch_tree.yview)
        _aph.config(command=self.conv_alch_tree.xview)
        for col in alch_cols:
            self.conv_alch_tree.heading(
                col, text=col,
                command=lambda _c=col: self._conv_sort(self.conv_alch_tree, _c))
            self.conv_alch_tree.column(col, width=alch_col_w.get(col, 80), anchor="center")
        self.conv_alch_tree.grid(row=0, column=0, sticky="nsew")
        _apv.grid(row=0, column=1, sticky="ns")
        _aph.grid(row=1, column=0, sticky="ew")
        _atf.rowconfigure(0, weight=1)
        _atf.columnconfigure(0, weight=1)
        self.conv_alch_tree.tag_configure("profitable", foreground="#a6e3a1")
        self.conv_alch_tree.tag_configure("marginal",   foreground="#f9e2af")
        self._configure_trend_tags(self.conv_alch_tree)
        self.conv_alch_tree.bind("<Button-1>", self._on_conv_alch_click)

        # Herb sub-tab tree (same logic as Herb & Craft tab)
        herb_cols = ("Potion", "Grimy Herb", "Secondary",
                     "Herb Buy", "Sec Buy", "Finished Sell",
                     "Cost", "Profit/Dose", "Profit/Hr (k)", "Trend", "ROI %")
        _htf = ttk.Frame(self.conv_herb_frame)
        _htf.pack(fill="both", expand=True)
        _hpv = ttk.Scrollbar(_htf, orient="vertical")
        _hph = ttk.Scrollbar(_htf, orient="horizontal")
        self.conv_herb_tree = ttk.Treeview(
            _htf, columns=herb_cols, show="headings",
            yscrollcommand=_hpv.set, xscrollcommand=_hph.set)
        _hpv.config(command=self.conv_herb_tree.yview)
        _hph.config(command=self.conv_herb_tree.xview)
        herb_col_w = {
            "Potion": 155, "Grimy Herb": 160, "Secondary": 160,
            "Herb Buy": 78, "Sec Buy": 78, "Finished Sell": 100,
            "Cost": 80, "Profit/Dose": 88, "Profit/Hr (k)": 100, "Trend": 110, "ROI %": 68,
        }
        for col in herb_cols:
            self.conv_herb_tree.heading(
                col, text=col,
                command=lambda _c=col: self._herb_sort(self.conv_herb_tree, _c))
            self.conv_herb_tree.column(col, width=herb_col_w.get(col, 80), anchor="center")
        self.conv_herb_tree.grid(row=0, column=0, sticky="nsew")
        _hpv.grid(row=0, column=1, sticky="ns")
        _hph.grid(row=1, column=0, sticky="ew")
        _htf.rowconfigure(0, weight=1)
        _htf.columnconfigure(0, weight=1)
        self.conv_herb_tree.tag_configure("profit",   foreground="#a6e3a1")
        self.conv_herb_tree.tag_configure("marginal", foreground="#f9e2af")
        self.conv_herb_tree.tag_configure("loss",     foreground="#f38ba8")
        self._configure_trend_tags(self.conv_herb_tree)
        self.conv_herb_tree.bind("<Button-1>", self._on_conv_herb_click)

        # Crafting sub-tab tree (matches Sets & Godswords with expandable breakdown)
        craft_cols = (
            "Type", "Recipe", "Direction", "Components",
            "Buy Price", "Sell (Net)", "Vol/h", "Profit/Unit", "Profit/Hr (k)", "Trend", "ROI %"
        )
        _ctf = ttk.Frame(self.conv_craft_frame)
        _ctf.pack(fill="both", expand=True)
        _cpv = ttk.Scrollbar(_ctf, orient="vertical")
        _cph = ttk.Scrollbar(_ctf, orient="horizontal")
        self.conv_craft_tree = ttk.Treeview(
            _ctf, columns=craft_cols, show="tree headings",
            yscrollcommand=_cpv.set, xscrollcommand=_cph.set)
        _cpv.config(command=self.conv_craft_tree.yview)
        _cph.config(command=self.conv_craft_tree.xview)
        self.conv_craft_tree.heading("#0", text="Breakdown")
        self.conv_craft_tree.column("#0", width=280, anchor="w")
        craft_col_w = {
            "Type": 90,
            "Recipe": 190,
            "Direction": 100,
            "Components": 260,
            "Buy Price": 100,
            "Sell (Net)": 95,
            "Vol/h": 80,
            "Profit/Unit": 95,
            "Profit/Hr (k)": 110,
            "Trend": 110,
            "ROI %": 70,
        }
        for col in craft_cols:
            self.conv_craft_tree.heading(
                col, text=col,
                command=lambda _c=col: self._herb_sort(self.conv_craft_tree, _c))
            _anchor = "w" if col in ("Recipe", "Components") else "center"
            self.conv_craft_tree.column(col, width=craft_col_w.get(col, 80), anchor=_anchor)
        self.conv_craft_tree.grid(row=0, column=0, sticky="nsew")
        _cpv.grid(row=0, column=1, sticky="ns")
        _cph.grid(row=1, column=0, sticky="ew")
        _ctf.rowconfigure(0, weight=1)
        _ctf.columnconfigure(0, weight=1)
        self.conv_craft_tree.tag_configure("profit",   foreground="#a6e3a1")
        self.conv_craft_tree.tag_configure("marginal", foreground="#f9e2af")
        self.conv_craft_tree.tag_configure("loss",     foreground="#f38ba8")
        self._configure_trend_tags(self.conv_craft_tree)
        self.conv_craft_tree.bind("<Button-1>", self._on_conv_craft_click)

        self.conv_ps_potions_tree.bind("<Button-1>", self._on_conv_ps_potions_click)
        self.conv_ps_sapling_tree.bind("<Button-1>", self._on_conv_ps_saplings_click)

        self._conv_sets_row_item_id: Dict[str, int] = {}
        self._conv_alch_row_item_id: Dict[str, int] = {}
        self._conv_herb_row_item_id: Dict[str, int] = {}
        self._conv_craft_row_item_id: Dict[str, int] = {}
        self._conv_ps_potion_row_item_id: Dict[str, int] = {}
        self._conv_ps_sapling_row_item_id: Dict[str, int] = {}

        self._conv_auto_job = None
        self._conv_sort_state: dict = {}
        self._herb_sort_state: dict = {}
        self._conv_scan_inflight = False
        self._conv_scan_seq = 0
        self._conv_workers_pending = 0
        self._conv_last_auto_trigger_ts = 0.0

    def _cancel_conv_auto_job(self) -> None:
        if self._conv_auto_job:
            self.root.after_cancel(self._conv_auto_job)
            self._conv_auto_job = None

    def _schedule_conv_auto_tick(self) -> None:
        try:
            sec = max(30, safe_int(self.conv_auto_interval_sec.get(), 120))
        except Exception:
            sec = 120
        self._conv_auto_job = self.root.after(sec * 1000, self._conv_auto_tick)

    def _conv_auto_toggle(self):
        self._cancel_conv_auto_job()
        if self.conv_auto_var.get():
            self.run_conversion_scan()
            self._schedule_conv_auto_tick()

    def _conv_auto_tick(self):
        if self.conv_auto_var.get():
            self.run_conversion_scan()
            self._schedule_conv_auto_tick()

    def _conversion_int_lookup(self, raw: Dict[str, Any]) -> Dict[int, Dict[str, int]]:
        out: Dict[int, Dict[str, int]] = {}
        for sid, data in raw.items():
            try:
                out[int(sid)] = {
                    "high": safe_int(data.get("high") or data.get("avgHighPrice") or 0),
                    "low": safe_int(data.get("low") or data.get("avgLowPrice") or 0),
                    "avgHighPrice": safe_int(data.get("avgHighPrice") or 0),
                    "avgLowPrice": safe_int(data.get("avgLowPrice") or 0),
                    "highPriceVolume": safe_int(data.get("highPriceVolume") or 0),
                    "lowPriceVolume": safe_int(data.get("lowPriceVolume") or 0),
                }
            except Exception:
                continue
        return out

    def _conv_filter_vals(self, key: str) -> Tuple[int, float, float]:
        cfg = self._conv_filters.get(key, {}) if hasattr(self, "_conv_filters") else {}
        min_profit = max(0, safe_int(getattr(cfg.get("min_profit_k"), "get", lambda: 0)(), 0)) * 1000
        min_roi = max(0.0, safe_float(getattr(cfg.get("min_roi"), "get", lambda: 0.0)(), 0.0))
        min_hr = max(0.0, safe_float(getattr(cfg.get("min_profit_hr_k"), "get", lambda: 0.0)(), 0.0))
        return min_profit, min_roi, min_hr

    def _conv_pass_filters(self, key: str, profit_gp: float, roi_pct: float, profit_hr_k: float) -> bool:
        min_profit, min_roi, min_hr = self._conv_filter_vals(key)
        return profit_gp >= min_profit and roi_pct >= min_roi and profit_hr_k >= min_hr

    def _trend_from_raw(self, item_id: int, latest_raw: Dict[str, Any], one_hour_raw: Dict[str, Any]) -> str:
        if item_id <= 0:
            return "🟡 Sideways"
        trend, _ = self._compute_trend_label(item_id, latest_raw, one_hour_raw)
        return trend

    def _conversion_sets_rows(self, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return [r for r in rows if r.get("category") in ("Sets", "Godswords")]

    def _conversion_row_tag(self, profit: int) -> str:
        if profit > 50_000:
            return "profit"
        if profit >= 0:
            return "marginal"
        return "loss"

    def _format_conversion_tree_row(self, row: Dict[str, Any]) -> Tuple[str, ...]:
        component_count = len(row.get("buy_lines", [])) + len(row.get("sell_lines", []))
        return (
            row["category"],
            row["name"],
            row["direction"],
            f"{component_count} lines",
            f"{safe_int(row.get('buy_price', 0)):,}",
            f"{safe_int(row.get('sell_price_net', 0)):,}",
            f"{safe_int(row.get('volume_h', 0)):,}",
            f"{safe_int(row.get('profit_unit', 0)):+,}",
            f"{safe_float(row.get('profit_hr_k', 0.0)):.1f}",
            row.get("trend", "🟡 Sideways"),
            f"{row['roi_pct']:.2f}%",
        )

    def _conversion_detail_lines(self, row: Dict[str, Any]) -> List[str]:
        lines: List[str] = []
        for text in row.get("component_lines", []):
            if text:
                lines.append(str(text))
        for text in row.get("buy_lines", []):
            if text:
                lines.append(f"BUY: {text}")
        for text in row.get("sell_lines", []):
            if text:
                lines.append(f"SELL: {text}")
        return lines

    def _insert_conversion_set_row(self, tree: ttk.Treeview, row: Dict[str, Any], expand: bool = False) -> str:
        trend_tag = self._trend_tag_from_text(row.get("trend", ""))
        parent_id = tree.insert(
            "",
            "end",
            text=row.get("name", "Set"),
            values=self._format_conversion_tree_row(row),
            tags=(self._conversion_row_tag(row.get("profit", 0)), trend_tag),
            open=expand,
        )
        for detail in self._conversion_detail_lines(row):
            tree.insert(
                parent_id,
                "end",
                text=f"• {detail}",
                values=("", "", "", detail, "", "", "", "", "", "", ""),
                tags=("marginal",),
            )
        return parent_id

    def _build_conv_ps_payload(self, latest_raw: Dict[str, Any], one_hour_raw: Dict[str, Any]) -> Dict[str, Any]:
        latest = latest_raw
        one_hour = one_hour_raw
        six_hour = get_json("6h", "RYUREXUltimateFlipper - ConvPS").get("data", {})
        now_ts = time.time()

        pot_trends: Dict[str, Tuple[str, str]] = {}
        for potion in POTIONS:
            name = str(potion.get("name", ""))
            trend3, _ = self._compute_trend_label(safe_int(potion.get("id3"), 0), latest, one_hour)
            trend4, _ = self._compute_trend_label(safe_int(potion.get("id4"), 0), latest, one_hour)
            pot_trends[name] = (trend3, trend4)

        sap_trends: Dict[str, Tuple[str, str]] = {}
        for tree in TREE_DATA:
            name = str(tree.get("name", ""))
            trend_seed, _ = self._compute_trend_label(safe_int(tree.get("id_seed"), 0), latest, one_hour)
            trend_sap, _ = self._compute_trend_label(safe_int(tree.get("id_sap"), 0), latest, one_hour)
            sap_trends[name] = (trend_seed, trend_sap)

        pot_active, pot_hidden = self._build_potion_rows(latest, one_hour, six_hour, now_ts)
        sap_active, sap_hidden = self._build_sapling_rows(latest, one_hour, six_hour, now_ts)
        try:
            day_raw = get_json("24h", "RYUREXUltimateFlipper - ConvPS").get("data", {})
            decant_rows = self._build_decant_rows(latest, six_hour, day_raw)
        except Exception:
            self.logger.exception("Potion Decant rows failed")
            decant_rows = []

        def _pass(row: Tuple[Any, ...], key: str) -> bool:
            min_profit, min_roi, min_hr = self._conv_filter_vals(key)
            profit_gp = safe_float(row[1], 0.0)
            roi = safe_float(row[2], 0.0)
            profit_hr_k = max(0.0, profit_gp / 1000.0)
            return profit_gp >= min_profit and roi >= min_roi and profit_hr_k >= min_hr

        pot_active = [r for r in pot_active if _pass(r, "ps_potions")]
        sap_active = [r for r in sap_active if _pass(r, "ps_saplings")]
        decant_rows = [r for r in decant_rows if _pass((r[0], r[5], r[7]), "decant")]

        self._send_potion_notifications(pot_active)
        self._send_sapling_notifications(sap_active)

        return {
            "potions": sorted(pot_active + pot_hidden, key=lambda x: x[1], reverse=True),
            "saplings": sorted(sap_active + sap_hidden, key=lambda x: x[1], reverse=True),
            "decants": decant_rows,
            "pot_trends": pot_trends,
            "sap_trends": sap_trends,
        }

    def _send_conversion_top_notification(
        self,
        category_key: str,
        item_name: str,
        item_id: int,
        profit_gp: int,
        roi_pct: float,
        trend: str,
        profit_label: str = "Profit",
        detail: Dict[str, Any] | None = None,
    ) -> None:
        if not (self.discord_enabled and self.discord_webhook_url):
            return

        enabled_map = {
            "sets": self._discord_setting_enabled("notify_sets_var", "notify_sets"),
            "godswords": self._discord_setting_enabled("notify_godswords_var", "notify_godswords"),
            "craft": self._discord_setting_enabled("notify_crafting_var", "notify_crafting"),
            "herb": self._discord_setting_enabled("notify_herb_var", "notify_herb"),
            "alch": self._discord_setting_enabled("notify_high_alch_var", "notify_high_alch"),
        }
        threshold_map = {
            "sets": self._discord_threshold_value("sets_value_entry", "sets_value", 200000),
            "godswords": self._discord_threshold_value("godswords_value_entry", "godswords_value", 200000),
            "craft": self._discord_threshold_value("crafting_value_entry", "crafting_value", 200000),
            "herb": self._discord_threshold_value("herb_value_entry", "herb_value", 200000),
            "alch": self._discord_threshold_value("high_alch_value_entry", "high_alch_value", 400, multiplier=1),
        }
        title_map = {
            "sets": "🛡️ Sets Alert",
            "godswords": "⚔️ Godswords Alert",
            "craft": "🧵 Crafting Alert",
            "herb": "🌿 Herb Alert",
            "alch": "✨ High Alch Alert",
        }

        if not enabled_map.get(category_key, False):
            return

        threshold = threshold_map.get(category_key, 500000)
        if profit_gp < threshold:
            return

        cooldown_sec = self._conversion_alert_cooldown_seconds()
        if not hasattr(self, "last_conversion_notifications"):
            self.last_conversion_notifications = {}
        cache_key = f"conversion:{category_key}:{item_name.lower()}"
        now_ts = time.time()
        if not self._discord_alert_try_acquire(cache_key, cooldown_sec, now_ts):
            return
        sig_key = f"conversion-sig:{category_key}:{item_name.lower()}:{safe_int(profit_gp, 0)}:{round(safe_float(roi_pct, 0.0), 2)}"
        if not self._discord_alert_try_acquire(sig_key, 900, now_ts):
            return

        ge_link = self._item_page_url(item_name=item_name, item_id=item_id, target="live-web")
        fields = [
            {"name": profit_label, "value": f"`{profit_gp:,} gp`", "inline": True},
            {"name": "ROI", "value": f"`{roi_pct:.2f}%`", "inline": True},
            {"name": "Threshold", "value": f"`{threshold:,} gp`", "inline": True},
        ]
        if category_key in {"sets", "godswords"} and detail:
            buy_lines = [str(line) for line in list(detail.get("buy_lines", []))[:8] if line]
            sell_lines = [str(line) for line in list(detail.get("sell_lines", []))[:8] if line]
            if buy_lines:
                fields.append({"name": "Buy parts:", "value": "\n".join(f"`{line}`" for line in buy_lines), "inline": False})
            if sell_lines:
                sell_label = "Sell set:" if category_key == "sets" else "Sell blade:"
                fields.append({"name": sell_label, "value": "\n".join(f"`{line}`" for line in sell_lines), "inline": False})
        fields.extend([
            {"name": "Time", "value": f"`{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`", "inline": False},
            {"name": "Trend", "value": trend or "🟡 Sideways", "inline": True},
        ])
        thumbnail_url = self._item_icon_url(item_id)
        self.discord_notifier.send_custom_message(
            title=title_map.get(category_key, "Conversion Alert"),
            description=f"[{item_name}]({ge_link}) crossed threshold.",
            color=0x00FF00,
            fields=fields,
            thumbnail_url=thumbnail_url,
            url=ge_link,
        )
        self.last_conversion_notifications[cache_key] = now_ts

    def _populate_conv_ps_tab(self, payload: Dict[str, Any]) -> None:
        pots = list(payload.get("potions", []))
        saps = list(payload.get("saplings", []))
        pot_trends = dict(payload.get("pot_trends", {}))
        sap_trends = dict(payload.get("sap_trends", {}))

        self.conv_ps_potions_tree.delete(*self.conv_ps_potions_tree.get_children())
        self.conv_ps_sapling_tree.delete(*self.conv_ps_sapling_tree.get_children())
        if hasattr(self, "conv_decant_tree"):
            self.conv_decant_tree.delete(*self.conv_decant_tree.get_children())
            for d in payload.get("decants", []):
                self.conv_decant_tree.insert("", "end", values=(
                    d[0], d[1], f"{d[2]:,}", f"{d[3]:,}", f"{d[4]:,}", f"{d[5]:,}", f"{d[6]:,}", f"{d[7]:.2f}%", d[8],
                ))
        self._conv_ps_potion_row_item_id.clear()
        self._conv_ps_sapling_row_item_id.clear()

        for row in pots:
            name = str(row[0])
            trend3, trend4 = pot_trends.get(name, ("🟡 Sideways", "🟡 Sideways"))
            tags: List[str] = []
            if "Bull" in trend4:
                tags.append("trend_bull")
            elif "Bear" in trend4:
                tags.append("trend_bear")
            else:
                tags.append("trend_side")
            if "Show" in str(row[10]):
                tags.append("hidden")

            iid = self.conv_ps_potions_tree.insert(
                "",
                "end",
                values=(
                    row[0], f"{row[1]:,}", f"{row[2]:.2f}%", f"{row[3]:,}", f"{row[4]:,}",
                    f"{row[5]:,}", f"{row[6]:,}", f"{row[7]:,}", f"{row[8]:,}", trend3, trend4, row[10],
                ),
                tags=tuple(tags),
            )
            potion = next((p for p in POTIONS if p["name"] == row[0]), None)
            self._conv_ps_potion_row_item_id[iid] = safe_int((potion or {}).get("id4"), 0)

        for row in saps:
            name = str(row[0])
            trend_seed, trend_sap = sap_trends.get(name, ("🟡 Sideways", "🟡 Sideways"))
            tags = []
            if "Bull" in trend_sap:
                tags.append("trend_bull")
            elif "Bear" in trend_sap:
                tags.append("trend_bear")
            else:
                tags.append("trend_side")
            if "Show" in str(row[10]):
                tags.append("hidden")

            iid = self.conv_ps_sapling_tree.insert(
                "",
                "end",
                values=(
                    row[0], f"{row[1]:,}", f"{row[2]:.2f}%", f"{row[3]:,}", f"{row[4]:,}",
                    f"{row[5]:,}", f"{row[6]:,}", f"{row[7]:,}", f"{row[8]:,}", trend_seed, trend_sap, row[10],
                ),
                tags=tuple(tags),
            )
            tree = next((t for t in TREE_DATA if t["name"] == row[0]), None)
            self._conv_ps_sapling_row_item_id[iid] = safe_int((tree or {}).get("id_sap"), 0)

        for t in (self.conv_ps_potions_tree, self.conv_ps_sapling_tree):
            self._apply_trend_tags(t)
            t.tag_configure("hidden", foreground="#888888")

    def _open_ge_item(self, item_id: int, fallback_name: str = "") -> None:
        if item_id > 0:
            item_name = self.item_name_map.get(item_id, fallback_name)
        else:
            item_name = fallback_name
        if not item_name:
            return
        webbrowser.open(self._item_page_url(item_name=item_name, item_id=item_id))

    def _on_conv_sets_click(self, event) -> None:
        if self.conv_sets_tree.identify_region(event.x, event.y) != "cell":
            return
        if self.conv_sets_tree.identify_column(event.x) != "#2":
            return
        row_id = self.conv_sets_tree.identify_row(event.y)
        self._open_ge_item(self._conv_sets_row_item_id.get(row_id, 0), str(self.conv_sets_tree.item(row_id, "text") or ""))

    def _on_conv_alch_click(self, event) -> None:
        if self.conv_alch_tree.identify_region(event.x, event.y) != "cell":
            return
        if self.conv_alch_tree.identify_column(event.x) != "#1":
            return
        row_id = self.conv_alch_tree.identify_row(event.y)
        vals = self.conv_alch_tree.item(row_id, "values")
        self._open_ge_item(self._conv_alch_row_item_id.get(row_id, 0), str(vals[0]) if vals else "")

    def _on_conv_herb_click(self, event) -> None:
        if self.conv_herb_tree.identify_region(event.x, event.y) != "cell":
            return
        if self.conv_herb_tree.identify_column(event.x) != "#1":
            return
        row_id = self.conv_herb_tree.identify_row(event.y)
        vals = self.conv_herb_tree.item(row_id, "values")
        self._open_ge_item(self._conv_herb_row_item_id.get(row_id, 0), str(vals[0]) if vals else "")

    def _on_conv_craft_click(self, event) -> None:
        if self.conv_craft_tree.identify_region(event.x, event.y) != "cell":
            return
        if self.conv_craft_tree.identify_column(event.x) != "#2":
            return
        row_id = self.conv_craft_tree.identify_row(event.y)
        self._open_ge_item(self._conv_craft_row_item_id.get(row_id, 0), str(self.conv_craft_tree.item(row_id, "text") or ""))

    def _on_conv_ps_potions_click(self, event) -> None:
        if self.conv_ps_potions_tree.identify_region(event.x, event.y) != "cell":
            return
        col = self.conv_ps_potions_tree.identify_column(event.x)
        row_id = self.conv_ps_potions_tree.identify_row(event.y)
        if not row_id:
            return
        vals = self.conv_ps_potions_tree.item(row_id, "values")
        if not vals:
            return
        potion_name = str(vals[0])
        potion = next((p for p in POTIONS if p.get("name") == potion_name), None)
        if not potion:
            return

        if col == "#1":
            self._open_ge_item(safe_int(potion.get("id4"), 0), potion_name)
        elif col == "#4":  # Buy (3)
            webbrowser.open(self._item_page_url(item_name=f"{potion_name}-3", item_id=safe_int(potion.get("id3"), 0)))
        elif col == "#5":  # Sell (4)
            webbrowser.open(self._item_page_url(item_name=f"{potion_name}-4", item_id=safe_int(potion.get("id4"), 0)))
        elif col == "#12":  # Action
            action = str(vals[11]) if len(vals) > 11 else ""
            now = time.time()
            if action == "X":
                self.hidden_potions[potion_name] = now + 14400
            elif action.startswith("Show") and potion_name in self.hidden_potions:
                del self.hidden_potions[potion_name]
            self.run_conversion_scan()

    def _on_conv_ps_saplings_click(self, event) -> None:
        if self.conv_ps_sapling_tree.identify_region(event.x, event.y) != "cell":
            return
        col = self.conv_ps_sapling_tree.identify_column(event.x)
        row_id = self.conv_ps_sapling_tree.identify_row(event.y)
        if not row_id:
            return
        vals = self.conv_ps_sapling_tree.item(row_id, "values")
        if not vals:
            return
        tree_name = str(vals[0])
        tree = next((t for t in TREE_DATA if t.get("name") == tree_name), None)
        if not tree:
            return

        if col == "#1":
            self._open_ge_item(safe_int(tree.get("id_sap"), 0), tree_name)
        elif col == "#4":  # Buy Seed
            base_seed = self.item_name_map.get(safe_int(tree.get("id_seed"), 0), f"{tree_name} seed")
            if not base_seed.lower().endswith("seed"):
                base_seed += " seed"
            webbrowser.open(self._item_page_url(item_name=base_seed, item_id=safe_int(tree.get("id_seed"), 0)))
        elif col == "#5":  # Sell Sap
            base_sap = self.item_name_map.get(safe_int(tree.get("id_sap"), 0), f"{tree_name} sapling")
            if not base_sap.lower().endswith("sapling"):
                base_sap += " sapling"
            webbrowser.open(self._item_page_url(item_name=base_sap, item_id=safe_int(tree.get("id_sap"), 0)))
        elif col == "#12":  # Action
            action = str(vals[11]) if len(vals) > 11 else ""
            now = time.time()
            if action == "X":
                self.hidden_trees[tree_name] = now + 14400
            elif action.startswith("Show") and tree_name in self.hidden_trees:
                del self.hidden_trees[tree_name]
            self.run_conversion_scan()

    def _conv_sort_value(self, value: str) -> Any:
        v = value.strip().replace(",", "").replace("%", "").replace("+", "")\
            .replace("—", "0")
        try:
            return float(v)
        except Exception:
            return v.lower()

    def _conv_alch_nat_price(self, hourly_raw: Dict[str, Any], latest_raw: Dict[str, Any]) -> int:
        nat_sid = "561"
        return safe_int(
            hourly_raw.get(nat_sid, {}).get("avgHighPrice")
            or latest_raw.get(nat_sid, {}).get("high")
            or 0
        )

    def _compute_conv_alch_row(
        self,
        item: Dict[str, Any],
        hourly_raw: Dict[str, Any],
        latest_raw: Dict[str, Any],
        blocked: set[int],
        nat_high: int,
    ) -> Optional[Dict[str, Any]]:
        ALCH_PER_HOUR = 1200
        iid = item.get("id")
        name = item.get("name", f"Item {iid}")
        highalch = safe_int(item.get("highalch") or 0)
        limit = safe_int(item.get("limit", 0))
        if not iid or iid in blocked or highalch <= 0:
            return None
        sid = str(iid)
        hrly = hourly_raw.get(sid, {})
        avg_high = safe_int(hrly.get("avgHighPrice") or latest_raw.get(sid, {}).get("high") or 0)
        if avg_high <= 0:
            return None
        cost_per_alch = avg_high + nat_high
        profit_per_alch = highalch - cost_per_alch
        if profit_per_alch <= 0:
            return None
        roi = (profit_per_alch / cost_per_alch * 100) if cost_per_alch > 0 else 0.0
        min_vol_a = safe_int(hrly.get("lowPriceVolume") or 0)
        # casts in an hour: held back by the casting speed, by what was traded and by a quarter of the buy limit
        runs = min([ALCH_PER_HOUR, min_vol_a] + ([limit / 4] if limit > 0 else []))
        profit_per_hour = (profit_per_alch * runs) / 1000
        slot_vol = min(limit, min_vol_a) if limit > 0 else min_vol_a
        pot_profit = (profit_per_alch * slot_vol) / 1000 if slot_vol > 0 else 0.0
        return {
            "iid": iid,
            "name": name,
            "avg_high": avg_high,
            "highalch": highalch,
            "nat_high": nat_high,
            "profit_per_alch": profit_per_alch,
            "profit_per_hour": profit_per_hour,
            "traded": min_vol_a,
            "runs": runs,
            "pot_profit": pot_profit,
            "roi": roi,
            "limit": limit,
        }

    def _format_conv_alch_tree_row(self, row: Dict[str, Any]) -> Tuple[str, ...]:
        return (
            row["name"],
            f"{row['avg_high']:,}",
            f"{row['highalch']:,}",
            f"{row['nat_high']:,}",
            f"{row['profit_per_alch']:,}",
            f"{row['profit_per_hour']:.1f}",
            f"{row['pot_profit']:.1f}",
            row.get("trend", "🟡 Sideways"),
            f"{row['roi']:.2f}",
            f"{row['limit']:,}" if row["limit"] else "—",
        )

    def run_conversion_scan(self):
        try:
            if self._conv_scan_inflight:
                self.conv_status_lbl.config(text="Conversion scan already running…")
                return

            self._conv_scan_seq += 1
            scan_id = self._conv_scan_seq
            self._conv_scan_inflight = True
            self._conv_workers_pending = 3
            self.conv_status_lbl.config(text="Fetching live prices…")
            self.conv_run_btn.config(state="disabled")
            threading.Thread(
                target=self._compute_conversion_report,
                args=(scan_id,),
                daemon=True,
            ).start()
            threading.Thread(target=self._compute_conv_alch_report, args=(scan_id,), daemon=True).start()
            threading.Thread(
                target=self._compute_conv_herb_craft_report,
                args=(scan_id,),
                daemon=True,
            ).start()
        except Exception as e:
            self.logger.exception("Conversion scan launch error: %s", e)
            try:
                self._conv_scan_inflight = False
                self.conv_status_lbl.config(text=f"Error: {e}")
                self.conv_run_btn.config(state="normal")
            except Exception as _ui_exc:
                self.logger.debug("Conversion scan UI reset failed: %s", _ui_exc)

    def _conv_ui_alive(self) -> bool:
        try:
            return bool(self.root.winfo_exists() and self.conv_status_lbl.winfo_exists())
        except Exception:
            return False

    def _conv_after_safe(self, callback: Callable[[], None], context: str) -> bool:
        """Schedule Conversion UI work on the Tk thread; tolerate shutdown races."""
        if not getattr(self, "_app_running", True):
            return False
        try:
            if not self.root.winfo_exists():
                return False
        except Exception:
            return False
        try:
            self.root.after(0, callback)
            return True
        except RuntimeError as e:
            # Common during shutdown: "main thread is not in main loop"
            self.logger.debug("Conversion after dropped (%s): %s", context, e)
            return False
        except Exception:
            self.logger.exception("Conversion after scheduling error (%s)", context)
            return False

    def _conv_mark_worker_done(self, scan_id: int) -> None:
        if scan_id != self._conv_scan_seq:
            return
        self._conv_workers_pending = max(0, self._conv_workers_pending - 1)
        if self._conv_workers_pending == 0 and self._conv_ui_alive():
            self._conv_scan_inflight = False
            try:
                self.conv_run_btn.config(state="normal")
            except Exception:
                self.logger.exception("Conversion scan completion UI update error")

    def _conv_abort_scan(self, scan_id: int) -> None:
        """Abort conversion scan state when UI callback scheduling is unavailable."""
        if scan_id != self._conv_scan_seq:
            return
        self._conv_workers_pending = 0
        self._conv_scan_inflight = False

    def _compute_conversion_report(self, scan_id: int):
        if not HAS_CONVERSION:
            self._conv_after_safe(
                lambda sid=scan_id: self._conversion_fail_ui(sid, "conversion module not available."),
                "conversion-unavailable",
            )
            return
        try:
            ua        = "RYUREXUltimateFlipper - Conversion"
            lat_raw   = get_json("latest", ua).get("data", {})
            agg1h_raw = get_json("1h",     ua).get("data", {})

            latest = self._conversion_int_lookup(lat_raw)
            agg1h = self._conversion_int_lookup(agg1h_raw)
            blocked = {b["id"] for b in self.blocklist}

            limits = {i["id"]: i.get("limit") or 0 for i in self.mapping}
            results = _compute_conversions_fn(latest, agg1h, self.item_name_map, blocked, limits)
            for row in results:
                row["trend"] = self._trend_from_raw(safe_int(row.get("output_id"), 0), lat_raw, agg1h_raw)
            filtered = [
                r for r in results
                if self._conv_pass_filters(
                    "sets",
                    safe_float(r.get("profit", 0.0), 0.0),
                    safe_float(r.get("roi_pct", 0.0), 0.0),
                    safe_float(r.get("profit_hr_k", 0.0), 0.0),
                )
            ]
            sets = self._conversion_sets_rows(filtered)
            if not self._conv_after_safe(
                lambda s=sets, sid=scan_id: self._conversion_populate(s, sid),
                "conversion-populate",
            ):
                self._conv_abort_scan(scan_id)
        except Exception as e:
            self.logger.exception("Conversion scan error: %s", e)
            msg = str(e)
            if not self._conv_after_safe(
                lambda sid=scan_id, m=msg: self._conversion_fail_ui(sid, f"Error: {m}"),
                "conversion-fail-ui",
            ):
                self._conv_scan_inflight = False

    def _conversion_fail_ui(self, scan_id: int, message: str) -> None:
        if scan_id != self._conv_scan_seq or not self._conv_ui_alive():
            return
        try:
            self.conv_status_lbl.config(text=message)
            self._conv_mark_worker_done(scan_id)
        except Exception:
            self.logger.exception("Conversion fail UI update error")

    def _conversion_populate(self, sets: list[dict], scan_id: int):
        if scan_id != self._conv_scan_seq or not self._conv_ui_alive():
            return

        def _fill(tree, rows: list[dict]):
            for ch in tree.get_children():
                tree.delete(ch)
            self._conv_sets_row_item_id.clear()
            ranked_rows = sorted(rows, key=lambda r: safe_int(r.get("profit", 0)), reverse=True)
            for idx, r in enumerate(ranked_rows):
                try:
                    parent_id = self._insert_conversion_set_row(tree, r, expand=(idx < 5))
                    self._conv_sets_row_item_id[parent_id] = safe_int(r.get("output_id"), 0)
                except Exception:
                    self.logger.exception("Failed to insert conversion row")
                    continue

        try:
            _fill(self.conv_sets_tree, sets)
            if sets:
                top_sets = max((r for r in sets if str(r.get("category", "")).lower() == "sets"), key=lambda x: safe_int(x.get("profit", 0), 0), default=None)
                top_godswords = max((r for r in sets if str(r.get("category", "")).lower() == "godswords"), key=lambda x: safe_int(x.get("profit", 0), 0), default=None)
                if top_sets:
                    self._send_conversion_top_notification(
                        category_key="sets",
                        item_name=str(top_sets.get("name", "Set")),
                        item_id=safe_int(top_sets.get("output_id", 0), 0),
                        profit_gp=safe_int(top_sets.get("profit", 0), 0),
                        roi_pct=safe_float(top_sets.get("roi_pct", 0.0), 0.0),
                        trend=str(top_sets.get("trend", "🟡 Sideways")),
                        detail=top_sets,
                    )
                if top_godswords:
                    self._send_conversion_top_notification(
                        category_key="godswords",
                        item_name=str(top_godswords.get("name", "Godsword")),
                        item_id=safe_int(top_godswords.get("output_id", 0), 0),
                        profit_gp=safe_int(top_godswords.get("profit", 0), 0),
                        roi_pct=safe_float(top_godswords.get("roi_pct", 0.0), 0.0),
                        trend=str(top_godswords.get("trend", "🟡 Sideways")),
                        detail=top_godswords,
                    )
            self.conv_status_lbl.config(
                text=f"{len(sets)} set/godsword conversions — "
                     f"updated {dt.datetime.now().strftime('%H:%M:%S')}")
            self._conv_mark_worker_done(scan_id)
        except Exception:
            self.logger.exception("Conversion populate UI error")
            self._conv_mark_worker_done(scan_id)

    def _conv_sort(self, tree, col: str):
        key = (id(tree), col)
        asc = not self._conv_sort_state.get(key, False)
        self._conv_sort_state[key] = asc
        rows = [(tree.set(c, col), c) for c in tree.get_children("")]

        def _cv(v: str):
            return self._conv_sort_value(v)
        rows.sort(key=lambda x: _cv(x[0]), reverse=not asc)
        for idx, (_, c) in enumerate(rows):
            tree.move(c, "", idx)

    def _compute_conv_alch_report(self, scan_id: int):
        """Background: compute High Alch profit data for the Conversion → High Alch sub-tab."""
        try:
            ua         = "RYUREXUltimateFlipper - ConvAlch"
            hourly_raw = get_json("1h",     ua).get("data", {})
            latest_raw = get_json("latest", ua).get("data", {})
            blocked    = {b["id"] for b in self.blocklist}

            nat_high = self._conv_alch_nat_price(hourly_raw, latest_raw)
            if nat_high <= 0:
                self._conv_after_safe(
                    lambda sid=scan_id: self._conv_mark_worker_done(sid),
                    "conv-alch-no-nat",
                )
                return

            results: list[dict] = []
            for item in self.mapping:
                try:
                    row = self._compute_conv_alch_row(item, hourly_raw, latest_raw, blocked, nat_high)
                    if row:
                        row["trend"] = self._trend_from_raw(safe_int(row.get("iid"), 0), latest_raw, hourly_raw)
                        if not self._conv_pass_filters(
                            "alch",
                            safe_float(row.get("profit_per_alch", 0.0), 0.0),
                            safe_float(row.get("roi", 0.0), 0.0),
                            safe_float(row.get("profit_per_hour", 0.0), 0.0),
                        ):
                            continue
                        results.append(row)
                except Exception:
                    continue

            results.sort(key=lambda x: (x["profit_per_hour"], x["profit_per_alch"]), reverse=True)
            if not self._conv_after_safe(
                lambda r=results, n=nat_high, sid=scan_id: self._conv_alch_populate(r, n, sid),
                "conv-alch-populate",
            ):
                self._conv_abort_scan(scan_id)
        except Exception as e:
            self.logger.exception("Conv alch report error: %s", e)
            if not self._conv_after_safe(
                lambda sid=scan_id: self._conv_mark_worker_done(sid),
                "conv-alch-fail-mark-done",
            ):
                self._conv_scan_inflight = False

    def _conv_alch_populate(self, results: list, nat_price: int, scan_id: int):
        """Populate Conversion → High Alch sub-tab."""
        if scan_id != self._conv_scan_seq or not self._conv_ui_alive():
            return
        try:
            self.conv_alch_tree.delete(*self.conv_alch_tree.get_children())
            self._conv_alch_row_item_id.clear()
            for r in results:
                tag = "profitable" if r["pot_profit"] >= 1000 else "marginal"
                trend_tag = self._trend_tag_from_text(r.get("trend", ""))
                iid = self.conv_alch_tree.insert("", "end", values=self._format_conv_alch_tree_row(r), tags=(tag, trend_tag))
                self._conv_alch_row_item_id[iid] = safe_int(r.get("iid"), 0)
            if results:
                top = max(results, key=lambda x: safe_float(x.get("pot_profit", 0.0), 0.0))
                self._send_conversion_top_notification(
                    category_key="alch",
                    item_name=str(top.get("name", "High Alch")),
                    item_id=safe_int(top.get("iid", 0), 0),
                    profit_gp=int(max(0.0, safe_float(top.get("pot_profit", 0.0), 0.0) * 1000)),
                    roi_pct=safe_float(top.get("roi", 0.0), 0.0),
                    trend=str(top.get("trend", "🟡 Sideways")),
                )
            self._conv_mark_worker_done(scan_id)
        except Exception:
            self.logger.exception("Conversion high alch populate UI error")
            self._conv_mark_worker_done(scan_id)

    def _compute_conv_herb_craft_report(self, scan_id: int):
        """Background: compute Herb/Craft data for Conversion Arb sub-tabs."""
        if not HAS_HERB_CRAFT:
            self._conv_after_safe(
                lambda sid=scan_id: self._conv_mark_worker_done(sid),
                "conv-herb-craft-unavailable",
            )
            return
        try:
            ua = "RYUREXUltimateFlipper - ConvHerbCraft"
            lat_raw = get_json("latest", ua).get("data", {})
            agg1h_raw = get_json("1h", ua).get("data", {})

            latest = self._herb_id_lookup(lat_raw)
            agg1h = self._herb_id_lookup(agg1h_raw)
            blocked = {b["id"] for b in self.blocklist}

            herb_results = _compute_herb_profits_fn(self.mapping, latest, agg1h, blocked)
            craft_results = _compute_craft_profits_fn(self.mapping, latest, agg1h, blocked)
            for row in herb_results:
                row["trend"] = self._trend_from_raw(safe_int(row.get("output_id"), 0), lat_raw, agg1h_raw)
            for row in craft_results:
                row["trend"] = self._trend_from_raw(safe_int(row.get("output_id"), 0), lat_raw, agg1h_raw)

            herb_results = [
                r for r in herb_results
                if self._conv_pass_filters(
                    "herb",
                    safe_float(r.get("profit", 0.0), 0.0),
                    safe_float(r.get("roi_pct", 0.0), 0.0),
                    safe_float(r.get("profit_per_hr_k", 0.0), 0.0),
                )
            ]
            craft_results = [
                r for r in craft_results
                if self._conv_pass_filters(
                    "craft",
                    safe_float(r.get("profit", 0.0), 0.0),
                    safe_float(r.get("roi_pct", 0.0), 0.0),
                    safe_float(r.get("profit_per_hr_k", 0.0), 0.0),
                )
            ]

            ps_payload = self._build_conv_ps_payload(lat_raw, agg1h_raw)

            if not self._conv_after_safe(
                lambda h=herb_results, c=craft_results, ps=ps_payload, sid=scan_id:
                    self._conv_herb_craft_populate(h, c, ps, sid),
                "conv-herb-craft-populate",
            ):
                self._conv_abort_scan(scan_id)
        except Exception as e:
            self.logger.exception("Conversion herb/craft scan error: %s", e)
            if not self._conv_after_safe(
                lambda sid=scan_id: self._conv_mark_worker_done(sid),
                "conv-herb-craft-fail-mark-done",
            ):
                self._conv_scan_inflight = False

    def _conv_herb_craft_populate(self, herb_results: list[dict], craft_results: list[dict], ps_payload: Dict[str, Any], scan_id: int):
        if scan_id != self._conv_scan_seq or not self._conv_ui_alive():
            return
        try:
            tree = self.conv_herb_tree
            for ch in tree.get_children():
                tree.delete(ch)
            self._conv_herb_row_item_id.clear()
            for r in herb_results:
                tag = self._herb_row_tag(r.get("profit_per_dose", 0.0))
                trend_tag = self._trend_tag_from_text(r.get("trend", ""))
                iid = tree.insert("", "end", values=self._format_herb_tree_row(r), tags=(tag, trend_tag))
                self._conv_herb_row_item_id[iid] = safe_int(r.get("output_id"), 0)

            tree2 = self.conv_craft_tree
            for ch in tree2.get_children():
                tree2.delete(ch)
            self._conv_craft_row_item_id.clear()
            ranked_craft = sorted(craft_results, key=lambda x: safe_float(x.get("profit_per_hr_k", 0.0)), reverse=True)
            for idx, r in enumerate(ranked_craft):
                tag = self._craft_row_tag(r.get("profit", 0.0))
                trend_tag = self._trend_tag_from_text(r.get("trend", ""))
                parent_id = tree2.insert(
                    "",
                    "end",
                    text=r.get("name", "Craft"),
                    values=self._format_craft_tree_row(r),
                    tags=(tag, trend_tag),
                    open=(idx < 5),
                )
                self._conv_craft_row_item_id[parent_id] = safe_int(r.get("output_id"), 0)
                for detail in self._craft_detail_lines(r):
                    tree2.insert(
                        parent_id,
                        "end",
                        text=f"• {detail}",
                        values=("", "", "", detail, "", "", "", "", "", "", ""),
                        tags=("marginal",),
                    )

            if ranked_craft:
                top = ranked_craft[0]
                self._send_conversion_top_notification(
                    category_key="craft",
                    item_name=str(top.get("name", "Crafting")),
                    item_id=safe_int(top.get("output_id", 0), 0),
                    profit_gp=safe_int(top.get("profit", 0), 0),
                    roi_pct=safe_float(top.get("roi_pct", 0.0), 0.0),
                    trend=str(top.get("trend", "🟡 Sideways")),
                )
            if herb_results:
                top_herb = max(herb_results, key=lambda x: safe_float(x.get("profit_per_hr_k", 0.0), 0.0))
                self._send_conversion_top_notification(
                    category_key="herb",
                    item_name=str(top_herb.get("name", "Herb")),
                    item_id=safe_int(top_herb.get("output_id", 0), 0),
                    profit_gp=int(max(0.0, safe_float(top_herb.get("profit_per_hr_k", 0.0), 0.0) * 1000)),
                    roi_pct=safe_float(top_herb.get("roi_pct", 0.0), 0.0),
                    trend=str(top_herb.get("trend", "🟡 Sideways")),
                    profit_label="Profit / hr",
                )

            self._populate_conv_ps_tab(ps_payload)
            self._conv_mark_worker_done(scan_id)
        except Exception:
            self.logger.exception("Conversion herb/craft populate UI error")
            self._conv_mark_worker_done(scan_id)

    def _herb_id_lookup(self, raw: Dict[str, Any]) -> Dict[int, Dict[str, int]]:
        out: Dict[int, Dict[str, int]] = {}
        for sid, data in raw.items():
            try:
                out[int(sid)] = {
                    "high": safe_int(data.get("high") or data.get("avgHighPrice") or 0),
                    "low": safe_int(data.get("low") or data.get("avgLowPrice") or 0),
                    "avgHighPrice": safe_int(data.get("avgHighPrice") or 0),
                    "avgLowPrice": safe_int(data.get("avgLowPrice") or 0),
                    "highPriceVolume": safe_int(data.get("highPriceVolume") or 0),
                    "lowPriceVolume": safe_int(data.get("lowPriceVolume") or 0),
                }
            except Exception:
                continue
        return out

    def _filter_profit_per_hour(self, rows: List[Dict[str, Any]], min_hr: float) -> List[Dict[str, Any]]:
        return [r for r in rows if r["profit_per_hr_k"] >= min_hr]

    def _herb_row_tag(self, profit_per_dose: float) -> str:
        if profit_per_dose > 0:
            return "profit"
        if profit_per_dose > -100:
            return "marginal"
        return "loss"

    def _craft_row_tag(self, profit: float) -> str:
        if profit > 0:
            return "profit"
        if profit > -1000:
            return "marginal"
        return "loss"

    def _craft_inputs_str(self, row: Dict[str, Any]) -> str:
        return " + ".join(
            f"{qty}x {name}" if qty > 1 else name
            for name, qty in zip(row["inputs"], row["qtys_in"])
        )

    def _craft_input_prices_str(self, row: Dict[str, Any]) -> str:
        return " + ".join(
            f"{name} @{price:,}"
            for name, price in zip(row.get("inputs", []), row.get("input_prices", []))
        )

    def _format_herb_tree_row(self, row: Dict[str, Any]) -> Tuple[str, ...]:
        return (
            row["name"],
            row["grimy"],
            row["secondary"],
            f"{row['grimy_buy']:,}",
            f"{row['sec_buy']:,}",
            f"{row['fin_sell']:,}",
            f"{row['cost']:,}",
            f"{row['profit_per_dose']:,.0f}",
            f"{row['profit_per_hr_k']:,.0f}",
            row.get("trend", "🟡 Sideways"),
            f"{row['roi_pct']:.2f}%",
        )

    def _format_craft_tree_row(self, row: Dict[str, Any]) -> Tuple[str, ...]:
        component_count = len(row.get("inputs", []))
        actions_per_hour = safe_int(row.get("actions_per_hr", 0), 0)
        return (
            "Crafting",
            row["name"],
            "Make→Sell",
            f"{component_count} inputs",
            f"{row['cost']:,}",
            f"{row['revenue']:,}",
            f"{actions_per_hour:,}" if actions_per_hour > 0 else "—",
            f"{row['profit']:+,}",
            f"{row['profit_per_hr_k']:,.0f}",
            row.get("trend", "🟡 Sideways"),
            f"{row['roi_pct']:.2f}%",
        )

    def _craft_detail_lines(self, row: Dict[str, Any]) -> List[str]:
        lines: List[str] = []
        inputs = row.get("inputs", [])
        qtys_in = row.get("qtys_in", [])
        prices = row.get("input_prices", [])
        for name, qty, price in zip(inputs, qtys_in, prices):
            qty_i = safe_int(qty, 0)
            price_i = safe_int(price, 0)
            subtotal = qty_i * price_i
            qty_txt = f"{qty_i}x " if qty_i > 1 else ""
            lines.append(f"BUY: {qty_txt}{name} @ {price_i:,} = {subtotal:,}")
        lines.append(f"BUY TOTAL: {safe_int(row.get('cost', 0), 0):,}")

        qty_out = safe_int(row.get("qty_out", 0), 0)
        output_name = str(row.get("output") or "Output")
        revenue = safe_int(row.get("revenue", 0), 0)
        unit_net = int(revenue / qty_out) if qty_out > 0 else 0
        qty_out_txt = f"{qty_out}x " if qty_out > 1 else ""
        if qty_out > 0:
            lines.append(f"SELL: {qty_out_txt}{output_name} (net ~{unit_net:,} each)")
        else:
            lines.append(f"SELL: {output_name}")
        lines.append(f"SELL NET: {revenue:,}")
        lines.append(f"PROFIT/UNIT: {safe_int(row.get('profit', 0), 0):+,}")
        return lines

    def _herb_sort_value(self, value: str) -> Any:
        v = value.strip().replace(",", "").replace("%", "").replace("+", "")
        try:
            return float(v)
        except Exception:
            return v.lower()

    def _herb_sort(self, tree, col: str):
        key = (id(tree), col)
        asc = not self._herb_sort_state.get(key, False)
        self._herb_sort_state[key] = asc
        rows = [(tree.set(c, col), c) for c in tree.get_children("")]

        def _cv(v: str):
            return self._herb_sort_value(v)
        rows.sort(key=lambda x: _cv(x[0]), reverse=not asc)
        for idx, (_, c) in enumerate(rows):
            tree.move(c, "", idx)

    # ==========================================================================
    # Tab 14 — Market Intelligence (Investment Signal Tracker)
    # ==========================================================================
    def setup_market_intel_tab(self):
        """Market Intelligence: manual investment signals with live price tracking."""
        frm = self.market_intel_frame

        toolbar = ttk.Frame(frm)
        toolbar.pack(fill="x", padx=10, pady=(8, 4))

        ttk.Button(toolbar, text="Add Signal",
                   command=self._mi_add_signal).pack(side="left", padx=4)
        ttk.Button(toolbar, text="Add Examples",
               command=self._mi_add_examples).pack(side="left", padx=4)
        ttk.Button(toolbar, text="Refresh Prices",
                   command=self.run_market_intel_refresh).pack(side="left", padx=4)
        ttk.Button(toolbar, text="Delete Selected",
                   command=self._mi_delete).pack(side="left", padx=4)
        ttk.Button(toolbar, text="Export CSV",
                   command=self._mi_export_csv).pack(side="left", padx=4)

        self.mi_auto_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(toolbar, text="Auto (5m)", variable=self.mi_auto_var,
                        command=self._mi_auto_toggle).pack(side="left", padx=4)

        self.mi_status_lbl = ttk.Label(
            toolbar, text="Add signals and click 'Refresh Prices' to track.")
        self.mi_status_lbl.pack(side="left", padx=12)

        self.mi_summary_lbl = ttk.Label(frm, text="", font=("Segoe UI", 9))
        self.mi_summary_lbl.pack(fill="x", padx=10, pady=(2, 0))

        cols = ("Item", "Signal", "Dir", "Conf",
                "Entry", "Current", "\u0394%", "Target", "Days Old", "Notes")
        tree_frm = ttk.Frame(frm)
        tree_frm.pack(fill="both", expand=True, padx=10, pady=(8, 6))

        pv = ttk.Scrollbar(tree_frm, orient="vertical")
        ph = ttk.Scrollbar(tree_frm, orient="horizontal")
        self.mi_tree = ttk.Treeview(tree_frm, columns=cols, show="headings",
                                     yscrollcommand=pv.set, xscrollcommand=ph.set)
        pv.config(command=self.mi_tree.yview)
        ph.config(command=self.mi_tree.xview)

        col_w = {
            "Item": 158, "Signal": 105, "Dir": 55, "Conf": 72,
            "Entry": 88, "Current": 88, "\u0394%": 68,
            "Target": 88, "Days Old": 72, "Notes": 220,
        }
        for col in cols:
            self.mi_tree.heading(col, text=col,
                                  command=lambda _c=col: self._mi_sort(_c))
            self.mi_tree.column(col, width=col_w.get(col, 80), anchor="center")

        self.mi_tree.grid(row=0, column=0, sticky="nsew")
        pv.grid(row=0, column=1, sticky="ns")
        ph.grid(row=1, column=0, sticky="ew")
        tree_frm.rowconfigure(0, weight=1)
        tree_frm.columnconfigure(0, weight=1)

        self.mi_tree.tag_configure("up_win",   foreground="#a6e3a1")
        self.mi_tree.tag_configure("down_win", foreground="#a6e3a1")
        self.mi_tree.tag_configure("losing",   foreground="#f38ba8")
        self.mi_tree.tag_configure("neutral",  foreground="#cdd6f4")

        self.mi_tree.bind("<Double-1>", self._mi_edit_notes)

        self._mi_sort_col:  Optional[str] = None
        self._mi_sort_asc:  bool = True
        self._mi_auto_job = None
        self._mi_refresh_inflight = False

        self.root.after(600, self._mi_populate_from_db)

    def _cancel_mi_auto_job(self) -> None:
        if self._mi_auto_job:
            self.root.after_cancel(self._mi_auto_job)
            self._mi_auto_job = None

    def _schedule_mi_auto_tick(self) -> None:
        self._mi_auto_job = self.root.after(300000, self._mi_auto_tick)

    def _mi_signal_id_from_row(self, row_id: str) -> Optional[int]:
        for tag in self.mi_tree.item(row_id, "tags"):
            if tag.startswith("sig_"):
                return int(tag[4:])
        return None

    def _mi_row_delta(self, entry_price: int, current_price: int) -> Tuple[float, str]:
        if entry_price and current_price and entry_price > 0:
            delta_pct = (current_price - entry_price) / entry_price * 100.0
            return delta_pct, f"{delta_pct:+.1f}%"
        return 0.0, "—"

    def _mi_row_tag(self, direction: str, delta_pct: float) -> Tuple[str, bool]:
        is_win = ((direction == "UP" and delta_pct > 0) or
                  (direction == "DOWN" and delta_pct < 0))
        if is_win:
            return ("up_win" if direction == "UP" else "down_win"), True
        if delta_pct != 0.0:
            return "losing", False
        return "neutral", False

    def _mi_display_signal_label(self, sig_type: str) -> str:
        return sig_type.split(":")[0] if ":" in sig_type else sig_type

    def _format_mi_tree_row(
        self,
        name: str,
        sig_type: str,
        direction: str,
        confidence: str,
        entry_price: int,
        current_price: int,
        delta_str: str,
        target_price: int,
        days_old: float,
        notes: str,
    ) -> Tuple[str, ...]:
        return (
            name,
            self._mi_display_signal_label(sig_type),
            direction,
            confidence,
            f"{entry_price:,}" if entry_price else "—",
            f"{current_price:,}" if current_price else "—",
            delta_str,
            f"{target_price:,}" if target_price else "—",
            f"{days_old:.0f}d",
            notes or "",
        )

    def _mi_sort_value(self, value: str) -> Any:
        v = value.strip().replace(",", "").replace("%", "").replace("+", "")\
            .replace("d", "").replace("—", "0")
        try:
            return float(v)
        except Exception:
            return v.lower()

    def _mi_export_rows(self) -> List[Tuple[Any, ...]]:
        cur = self.conn.cursor()
        cur.execute(
            """
                SELECT item_name, signal_type, direction, confidence,
                       entry_price, current_price, target_price, notes, created_at
                FROM investment_signals ORDER BY created_at DESC
            """
        )
        return cur.fetchall()

    def _write_mi_csv(self, path: str, rows: List[Tuple[Any, ...]]) -> None:
        with open(path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow([
                "Item", "Signal", "Direction", "Confidence",
                "Entry", "Current", "Target", "Notes", "Created",
            ])
            writer.writerows(rows)

    def _mi_find_item_id_by_name(self, name: str) -> Optional[int]:
        return next((item["id"] for item in self.mapping if item.get("name") == name), None)

    def _mi_find_item_name_by_candidates(self, candidates: List[str]) -> Optional[str]:
        candidate_set = set(candidates)
        for item in self.mapping:
            name = item.get("name")
            if name in candidate_set:
                return str(name)
        return None

    def _mi_signal_exists(self, item_id: int, signal_type: str, direction: str) -> bool:
        cur = self.conn.cursor()
        cur.execute(
            """
                SELECT 1 FROM investment_signals
                WHERE item_id=? AND signal_type=? AND direction=?
                LIMIT 1
            """,
            (item_id, signal_type, direction),
        )
        return cur.fetchone() is not None

    def _mi_example_templates(self) -> List[Dict[str, Any]]:
        return [
            {
                "candidates": ["Bandos chestplate", "Bandos tassets"],
                "signal_type": "S1: BiS Displacement",
                "direction": "DOWN",
                "confidence": "HIGH",
                "target_mult": 0.90,
                "notes": "Example: stronger competing item can displace legacy BiS demand.",
            },
            {
                "candidates": ["Ranarr weed", "Snapdragon", "Toadflax"],
                "signal_type": "S2: Drop Rate / Supply Change",
                "direction": "UP",
                "confidence": "HIGH",
                "target_mult": 1.12,
                "notes": "Example: supply reduction or bot bans tightening herb supply.",
            },
            {
                "candidates": ["Prayer potion(4)", "Saradomin brew(4)", "Super restore(4)"],
                "signal_type": "S4: Content Demand Shift",
                "direction": "UP",
                "confidence": "MEDIUM",
                "target_mult": 1.10,
                "notes": "Example: new PvM content increases consumable demand.",
            },
            {
                "candidates": ["Abyssal whip", "Dragon claws", "Toxic blowpipe"],
                "signal_type": "S5: Meta Rebalancing",
                "direction": "UP",
                "confidence": "MEDIUM",
                "target_mult": 1.08,
                "notes": "Example: buffed combat item after rebalance pass.",
            },
        ]

    def _mi_add_examples(self) -> None:
        """Insert several Market Intelligence example signals using current live prices."""
        try:
            latest_raw = get_json("latest", "RYUREXUltimateFlipper-MIExamples").get("data", {})
            inserted = 0
            skipped = 0
            for tpl in self._mi_example_templates():
                name = self._mi_find_item_name_by_candidates(tpl["candidates"])
                if not name:
                    skipped += 1
                    continue
                item_id = self._mi_find_item_id_by_name(name)
                if not item_id:
                    skipped += 1
                    continue
                signal_type = str(tpl["signal_type"])
                direction = str(tpl["direction"])
                if self._mi_signal_exists(item_id, signal_type, direction):
                    skipped += 1
                    continue

                mid = self._mi_mid_price(latest_raw, item_id)
                entry = mid if mid > 0 else 0
                mult = safe_float(tpl.get("target_mult", 1.0), 1.0)
                target = int(entry * mult) if entry > 0 else 0
                self._mi_insert_signal(
                    item_id,
                    name,
                    signal_type,
                    direction,
                    str(tpl["confidence"]),
                    entry,
                    target,
                    str(tpl["notes"]),
                )
                inserted += 1

            self._mi_populate_from_db()
            self.mi_status_lbl.config(
                text=f"Added {inserted} example signal(s)" + (f"; skipped {skipped}." if skipped else ".")
            )
            if inserted == 0:
                messagebox.showinfo("Market Intelligence", "No new examples added (already present or item not found).")
        except Exception as e:
            self.logger.exception("Failed to add MI examples: %s", e)
            messagebox.showerror("Market Intelligence", f"Failed to add examples: {e}")

    def _mi_search_item_names(self, query: str, max_results: int = 8) -> List[str]:
        q = query.lower()
        if len(q) < 2:
            return []
        blocked = {b["id"] for b in self.blocklist}
        results: List[str] = []
        for item in self.mapping:
            if item.get("id") in blocked:
                continue
            if q in item.get("name", "").lower():
                results.append(item["name"])
                if len(results) >= max_results:
                    break
        return results

    def _mi_autofill_entry_price(self, item_name: str) -> int:
        item_id = self._mi_find_item_id_by_name(item_name)
        if not item_id:
            return 0
        data = get_json("latest", "RYUREXUltimateFlipper-MI").get("data", {}).get(str(item_id), {})
        high = safe_int(data.get("high") or 0)
        low = safe_int(data.get("low") or 0)
        return (high + low) // 2

    def _mi_insert_signal(
        self,
        item_id: int,
        item_name: str,
        signal_type: str,
        direction: str,
        confidence: str,
        entry_price: int,
        target_price: int,
        notes: str,
    ) -> None:
        cur = self.conn.cursor()
        cur.execute(
            """
                INSERT INTO investment_signals
                    (item_id, item_name, signal_type, direction, confidence,
                     entry_price, current_price, target_price, notes,
                     created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?,
                        strftime('%s','now'), strftime('%s','now'))
            """,
            (item_id, item_name, signal_type, direction, confidence, entry_price, entry_price, target_price, notes),
        )
        self.conn.commit()

    def _mi_signal_rows(self) -> List[Tuple[int, int]]:
        cur = self.conn.cursor()
        cur.execute("SELECT id, item_id FROM investment_signals")
        return cur.fetchall()

    def _mi_mid_price(self, latest_raw: Dict[str, Any], item_id: int) -> int:
        data = latest_raw.get(str(item_id), {})
        high = safe_int(data.get("high") or 0)
        low = safe_int(data.get("low") or 0)
        return (high + low) // 2 if (high and low) else (high or low)

    def _mi_apply_price_update(self, sig_id: int, item_id: int, latest_raw: Dict[str, Any], now_ts: int, cur: sqlite3.Cursor) -> None:
        mid = self._mi_mid_price(latest_raw, item_id)
        if mid > 0:
            cur.execute(
                "UPDATE investment_signals SET current_price=?, updated_at=? WHERE id=?",
                (mid, now_ts, sig_id),
            )

    def _mi_auto_toggle(self):
        self._cancel_mi_auto_job()
        if self.mi_auto_var.get():
            self.run_market_intel_refresh()
            self._schedule_mi_auto_tick()

    def _mi_auto_tick(self):
        if self.mi_auto_var.get():
            self.run_market_intel_refresh()
            self._schedule_mi_auto_tick()

    def _mi_add_signal(self):
        """Dialog to add a new investment signal."""
        dlg = tk.Toplevel(self.root)
        dlg.title("Add Market Signal")
        dlg.geometry("520x440")
        dlg.grab_set()
        dlg.configure(bg=self.colors["background"])

        form = ttk.Frame(dlg)
        form.pack(fill="both", expand=True, padx=16, pady=12)
        form.columnconfigure(1, weight=1)

        ttk.Label(form, text="Item name:").grid(row=0, column=0, sticky="w", pady=4)
        item_var = tk.StringVar()
        item_entry = ttk.Entry(form, textvariable=item_var, width=34)
        item_entry.grid(row=0, column=1, sticky="ew", pady=4)
        item_entry.focus()

        result_box = tk.Listbox(form, height=5, width=34,
                                 bg=self.colors["tree_bg"],
                                 fg=self.colors["foreground"])
        self._style_listbox(result_box)
        result_box.grid(row=1, column=1, sticky="ew")

        def _update_search(*_):
            result_box.delete(0, "end")
            for name in self._mi_search_item_names(item_var.get(), max_results=8):
                result_box.insert("end", name)

        def _pick(_event=None):
            sel = result_box.curselection()
            if sel:
                item_var.set(result_box.get(sel[0]))

        item_var.trace_add("write", _update_search)
        result_box.bind("<<ListboxSelect>>", _pick)

        ttk.Label(form, text="Signal type:").grid(row=2, column=0, sticky="w", pady=4)
        sig_var = tk.StringVar(value="S4: Content Demand Shift")
        sig_combo = ttk.Combobox(form, textvariable=sig_var, width=32, state="readonly")
        sig_combo["values"] = [
            "S1: BiS Displacement",
            "S2: Drop Rate / Supply Change",
            "S3: Item Sink Addition",
            "S4: Content Demand Shift",
            "S5: Meta Rebalancing",
            "S6: Production Meta Substitution",
            "Manual: Custom Note",
        ]
        sig_combo.grid(row=2, column=1, sticky="ew", pady=4)

        ttk.Label(form, text="Direction:").grid(row=3, column=0, sticky="w", pady=4)
        dir_var = tk.StringVar(value="UP")
        dir_frame = ttk.Frame(form)
        dir_frame.grid(row=3, column=1, sticky="w")
        ttk.Radiobutton(dir_frame, text="UP \u2191",   variable=dir_var, value="UP").pack(side="left")
        ttk.Radiobutton(dir_frame, text="DOWN \u2193", variable=dir_var, value="DOWN").pack(side="left", padx=8)

        ttk.Label(form, text="Confidence:").grid(row=4, column=0, sticky="w", pady=4)
        conf_var = tk.StringVar(value="MEDIUM")
        ttk.Combobox(form, textvariable=conf_var, width=12, state="readonly",
                     values=["HIGH", "MEDIUM", "LOW"]).grid(row=4, column=1, sticky="w", pady=4)

        ttk.Label(form, text="Entry price:").grid(row=5, column=0, sticky="w", pady=4)
        ep_row_frame = ttk.Frame(form)
        ep_row_frame.grid(row=5, column=1, sticky="ew")
        entry_price_var = tk.StringVar(value="0")
        ttk.Entry(ep_row_frame, textvariable=entry_price_var, width=16).pack(side="left")

        def _auto_fill_ep():
            name = item_var.get().strip()
            try:
                mid = self._mi_autofill_entry_price(name)
                if mid > 0:
                    entry_price_var.set(str(mid))
            except Exception:
                self.logger.warning("Auto-fill entry price failed for item '%s'", name, exc_info=True)
        ttk.Button(ep_row_frame, text="Auto-fill", command=_auto_fill_ep).pack(side="left", padx=6)

        ttk.Label(form, text="Target price:").grid(row=6, column=0, sticky="w", pady=4)
        target_var = tk.StringVar(value="0")
        ttk.Entry(form, textvariable=target_var, width=18).grid(row=6, column=1, sticky="w", pady=4)

        ttk.Label(form, text="Notes:").grid(row=7, column=0, sticky="nw", pady=4)
        notes_text = tk.Text(form, height=3, width=34,
                              bg=self.colors["tree_bg"], fg=self.colors["foreground"])
        self._style_text(notes_text)
        notes_text.grid(row=7, column=1, sticky="ew", pady=4)

        def _submit():
            name = item_var.get().strip()
            if not name:
                messagebox.showwarning("Add Signal", "Please enter an item name.", parent=dlg)
                return
            iid = self._mi_find_item_id_by_name(name)
            if not iid:
                messagebox.showwarning("Add Signal",
                                       f"'{name}' not found in GE mapping.", parent=dlg)
                return
            ep  = safe_int(entry_price_var.get())
            tp  = safe_int(target_var.get())
            notes = notes_text.get("1.0", "end").strip()
            try:
                self._mi_insert_signal(
                    iid,
                    name,
                    sig_var.get(),
                    dir_var.get(),
                    conf_var.get(),
                    ep,
                    tp,
                    notes,
                )
            except Exception as ex:
                messagebox.showerror("DB Error", str(ex), parent=dlg)
                return
            dlg.destroy()
            self._mi_populate_from_db()

        btn_frm = ttk.Frame(dlg)
        btn_frm.pack(fill="x", padx=16, pady=8)
        ttk.Button(btn_frm, text="Add Signal", command=_submit).pack(side="right", padx=4)
        ttk.Button(btn_frm, text="Cancel", command=dlg.destroy).pack(side="right")

    def _mi_delete(self):
        sel = self.mi_tree.selection()
        if not sel:
            return
        if not messagebox.askyesno("Delete", f"Delete {len(sel)} signal(s)?"):
            return
        try:
            cur = self.conn.cursor()
            for row_id in sel:
                sig_id = self._mi_signal_id_from_row(row_id)
                if sig_id:
                    cur.execute("DELETE FROM investment_signals WHERE id = ?", (sig_id,))
            self.conn.commit()
        except Exception as e:
            messagebox.showerror("DB Error", str(e))
        self._mi_populate_from_db()

    def run_market_intel_refresh(self):
        if self._mi_refresh_inflight:
            self.mi_status_lbl.config(text="Refresh already running…")
            return
        self._mi_refresh_inflight = True
        self.mi_status_lbl.config(text="Refreshing live prices…")
        threading.Thread(target=self._compute_mi_refresh, daemon=True).start()

    def _compute_mi_refresh(self):
        if not getattr(self, '_db_alive', True):
            self.root.after(0, lambda: setattr(self, "_mi_refresh_inflight", False))
            return
        try:
            # Own connection: the shared self.conn is also written by the price collector and predictor threads, and
            # mixing them caused "cannot start a transaction within a transaction" / "not an error". SQLite's own
            # file locking (with a timeout) serialises this writer against the others.
            with closing(sqlite3.connect(DB_FILE, timeout=30.0)) as mi_conn:
                cur = mi_conn.cursor()
                rows = cur.execute("SELECT id, item_id FROM investment_signals").fetchall()
                if rows:
                    ua         = "RYUREXUltimateFlipper - MarketIntel"
                    latest_raw = get_json("latest", ua).get("data", {})
                    now_ts     = int(time.time())
                    for sig_id, item_id in rows:
                        self._mi_apply_price_update(sig_id, item_id, latest_raw, now_ts, cur)
                    mi_conn.commit()
            if not rows:
                self.root.after(0, lambda: self.mi_status_lbl.config(
                    text="No signals to refresh."))
                self.root.after(0, lambda: setattr(self, "_mi_refresh_inflight", False))
                return
            self.root.after(0, self._mi_populate_from_db)
        except Exception as e:
            self.logger.exception("MI refresh error: %s", e)
            msg = str(e)
            self.root.after(0, lambda m=msg: self.mi_status_lbl.config(text=f"Error: {m}"))
            self.root.after(0, lambda: setattr(self, "_mi_refresh_inflight", False))

    def _mi_populate_from_db(self):
        try:
            cur = self.conn.cursor()
            cur.execute("""
                SELECT id, item_id, item_name, signal_type, direction, confidence,
                       entry_price, current_price, target_price, notes, created_at
                FROM investment_signals
                ORDER BY created_at DESC
            """)
            rows = cur.fetchall()
        except Exception:
            return

        tree = self.mi_tree
        for ch in tree.get_children():
            tree.delete(ch)

        now_ts = int(time.time())
        wins   = 0
        for (sig_id, item_id, name, sig_type, direction, confidence,
             entry_price, current_price, target_price, notes, created_at) in rows:

            days_old = (now_ts - (created_at or now_ts)) / 86400.0
            delta_pct, delta_str = self._mi_row_delta(entry_price, current_price)
            tag, is_win = self._mi_row_tag(direction, delta_pct)
            if is_win:
                wins += 1

            tree.insert(
                "",
                "end",
                values=self._format_mi_tree_row(
                    name,
                    sig_type,
                    direction,
                    confidence,
                    entry_price,
                    current_price,
                    delta_str,
                    target_price,
                    days_old,
                    notes,
                ),
                tags=(tag, f"sig_{sig_id}"),
            )

        total = len(rows)
        win_pct = f"{wins / total * 100:.0f}%" if total > 0 else "—"
        self.mi_summary_lbl.config(
            text=f"{total} signal(s) tracked  |  {wins}/{total} winning ({win_pct})" if total
            else "No signals yet. Click 'Add Signal' to start tracking.")
        self.mi_status_lbl.config(
            text=f"{total} signals — updated {dt.datetime.now().strftime('%H:%M:%S')}")
        self._mi_refresh_inflight = False

    def _mi_edit_notes(self, _event=None):
        sel = self.mi_tree.selection()
        if not sel:
            return
        row_id = sel[0]
        sig_id = self._mi_signal_id_from_row(row_id)
        if not sig_id:
            return
        current_notes = self.mi_tree.set(row_id, "Notes")
        new_notes = simpledialog.askstring("Edit Notes", "Notes:", initialvalue=current_notes)
        if new_notes is None:
            return
        try:
            cur = self.conn.cursor()
            cur.execute("UPDATE investment_signals SET notes=? WHERE id=?",
                        (new_notes.strip(), sig_id))
            self.conn.commit()
        except Exception as e:
            messagebox.showerror("DB Error", str(e))
        self._mi_populate_from_db()

    def _mi_sort(self, col: str):
        if self._mi_sort_col == col:
            self._mi_sort_asc = not self._mi_sort_asc
        else:
            self._mi_sort_col = col
            self._mi_sort_asc = True
        tree = self.mi_tree
        rows = [(tree.set(c, col), c) for c in tree.get_children("")]

        def _cv(v: str):
            return self._mi_sort_value(v)
        rows.sort(key=lambda x: _cv(x[0]), reverse=not self._mi_sort_asc)
        for idx, (_, c) in enumerate(rows):
            tree.move(c, "", idx)

    def _mi_export_csv(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv")],
            title="Export Market Signals")
        if not path:
            return
        try:
            rows = self._mi_export_rows()
            self._write_mi_csv(path, rows)
            messagebox.showinfo("Export", f"Exported {len(rows)} signal(s) to {path}")
        except Exception as e:
            messagebox.showerror("Export Error", str(e))

    def _on_app_closing(self) -> None:
        try:
            self._sync_container_on_close()
            self.save_config()
            self.cleanup()
        except Exception as e:
            self.logger.exception("Error in on_closing: %s", e)
        finally:
            self.root.destroy()

    def _tk_report_callback_exception(self, exc: type, val: BaseException, tb: Any) -> None:
        """Route Tk event/callback exceptions into crash.log + logger."""
        try:
            _write_crash(exc, val, tb)
        except Exception:
            logging.getLogger("RYUREX").exception("Failed to write Tk callback crash")
        try:
            self.logger.exception("Unhandled Tk callback exception: %s", val)
        except Exception as _log_exc:
            logging.getLogger("RYUREX").debug("Failed logging Tk callback exception: %s", _log_exc)

    def run(self):
        self._start_container_sync()
        self.root.protocol("WM_DELETE_WINDOW", self._on_app_closing)
        self.root.mainloop()


apply_flipping_favorites_overrides(UltimateFlipper)
_set_alerter_settings_runtime_flags(has_predictor=HAS_PREDICTOR)
apply_alerter_settings_overrides(UltimateFlipper)
_set_analytics_dip_runtime_flags(
    has_stat_engine=HAS_STAT_ENGINE,
    run_full_scan=_run_full_scan,
    wiki_client_cls=_WikiClient,
    ts_get_or_fetch=_ts_get_or_fetch,
)
apply_analytics_dip_overrides(UltimateFlipper)
_set_slot_advisor_runtime_flags(
    has_slot_advisor=HAS_SLOT_ADVISOR,
    fu_list_characters=_fu_list_characters,
    fu_current_offers=_fu_current_offers,
    fu_analyze_offers=_fu_analyze_offers,
    fu_free_slots=_fu_free_slots,
)
apply_slot_advisor_overrides(UltimateFlipper)
_set_snipe_conversion_runtime_flags(
    has_snipe=HAS_SNIPE,
    has_conversion=HAS_CONVERSION,
    compute_snipe_candidates=_compute_snipe_candidates,
    compute_conversions_fn=_compute_conversions_fn,
)
apply_snipe_conversion_overrides(UltimateFlipper)
apply_market_intel_overrides(UltimateFlipper)
apply_potions_tracker_overrides(UltimateFlipper)
apply_container_methods(UltimateFlipper)

def main():
    try:
        from app.backend.discord_auth import require_discord_auth
    except Exception:
        require_discord_auth = importlib.import_module("discord_auth").require_discord_auth
    if not require_discord_auth():
        sys.exit(0)

    import traceback as _tb_main
    try:
        app = UltimateFlipper(api_process=None)
        app.start_local_companion_services()
        app.run()
    except Exception as _main_exc:
        _write_crash(type(_main_exc), _main_exc, _main_exc.__traceback__)
        # Try to show a Tk error dialog if root is available, else fall back to stderr
        try:
            import tkinter as _tk_err
            _err_root = _tk_err.Tk()
            _err_root.withdraw()
            import tkinter.messagebox as _mb
            _mb.showerror(
                "RYUREX Flipper — Fatal Crash",
                f"The application crashed on startup.\n\n"
                f"{type(_main_exc).__name__}: {_main_exc}\n\n"
                f"Full details written to:\n  logs/crash.log\n  logs/flipper.log"
            )
            _err_root.destroy()
        except Exception:
            print("Failed to show fatal crash dialog.", file=sys.stderr, flush=True)
        sys.exit(1)



if __name__ == "__main__":
    main()
