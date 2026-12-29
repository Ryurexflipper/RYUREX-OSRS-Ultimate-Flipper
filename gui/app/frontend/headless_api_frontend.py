"""
RYUREX Core Engine API (Headless HFT Bridge)

Phase 1 of transitioning to an Event-Driven, Zero-Latency Architecture.
This server exposes the RYUREX analytics engines via HTTP and WebSockets,
ready to receive nanosecond ZMQ/HTTP data from the RuneLite plugin
or broadcast intelligence down to the Discord bot environment.
"""

from contextlib import asynccontextmanager
import sys
import os
import logging
import sqlite3
import json
import time
import hashlib
import threading
import html
import re
from pathlib import Path
from urllib.parse import quote
from collections import deque
from typing import Dict, Any, List, Optional
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, BackgroundTasks, Request, Header, Depends, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
import uvicorn
import asyncio
from pydantic import BaseModel
import requests

# Inject modules folder to path before any app.* imports.
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(BACKEND_DIR)
PROJECT_ROOT = os.path.dirname(APP_DIR)
sys.path.insert(0, BACKEND_DIR)
sys.path.insert(0, APP_DIR)
sys.path.insert(0, PROJECT_ROOT)
sys.path.insert(0, os.path.join(APP_DIR, "backend"))

try:
    from app.backend import chart_colours
except ImportError:  # flat layout (the frozen app puts the backend folder on the path)
    import chart_colours  # type: ignore

try:
    from app.auth_presence import resolve_discord_presence
except Exception:
    from auth_presence import resolve_discord_presence  # type: ignore

# Maintain BASE_DIR compatibility for old configs
BASE_DIR = PROJECT_ROOT

try:
    from wiki_client import WikiClient
    from analysis_engine import run_full_scan
except ImportError as e:
    logging.error(f"Failed to import core RYUREX modules: {e}")

# Simple Logging for API
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(message)s")
logger = logging.getLogger("RYUREX_API")

# Core Memory & Broadcaster connections
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"Client connected. Active clients: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)
        logger.info(f"Client disconnected. Active clients: {len(self.active_connections)}")

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            await connection.send_text(message)

manager = ConnectionManager()

# --- Server Lifecycle ---
DB_PATH = os.path.join(BASE_DIR, "data", "ryurex_flipper.db")
CONFIG_PATH = os.path.join(BASE_DIR, "config", "ryurex_flipper_config.json")

_RATE_LOCK = threading.Lock()
_RATE_BUCKETS: Dict[str, deque] = {}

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

    enabled = _parse_bool(
        os.getenv("RYUREX_API_ACCESS_ENABLED", cfg.get("api_access_enabled", False)),
        default=False,
    )
    allow_localhost_without_key = _parse_bool(
        os.getenv("RYUREX_API_ALLOW_LOCALHOST", cfg.get("api_access_allow_localhost", True)),
        default=True,
    )
    rpm = max(1, int(str(os.getenv("RYUREX_API_RATE_LIMIT_RPM", cfg.get("api_access_rate_limit_rpm", 60)))))

    key_map: Dict[str, str] = {}

    cfg_keys = cfg.get("api_access_keys", {})
    if isinstance(cfg_keys, dict):
        for label, key in cfg_keys.items():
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

    return {
        "enabled": enabled,
        "allow_localhost_without_key": allow_localhost_without_key,
        "rate_limit_rpm": rpm,
        "keys": key_map,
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


def _ip_for_usage_log(key_id: str, client_ip: str) -> str:
    """No IP is stored for requests made with an account key (it would identify the person behind the account); requests
    with no valid key keep only a shortened address. Same rule as the engine."""
    import ipaddress

    if str(key_id or "") != "unauth":
        return ""
    try:
        addr = ipaddress.ip_address(str(client_ip or "").strip())
    except ValueError:
        return ""
    if isinstance(addr, ipaddress.IPv4Address):
        return str(ipaddress.ip_address(int(addr) & 0xFFFFFF00))
    return str(ipaddress.IPv6Address(int(addr) & (((1 << 48) - 1) << 80)))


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


async def _require_api_access(
    request: Request,
    x_api_key: str = Header(default="", alias="X-API-Key"),
    authorization: str = Header(default="", alias="Authorization"),
) -> Dict[str, Any]:
    settings = _api_access_settings()
    client_ip = str(getattr(request.client, "host", "") or "")
    endpoint = str(request.url.path)
    method = str(request.method)

    if not settings["enabled"]:
        return {"key_id": "local-open", "mode": "disabled", "rate_limit_rpm": settings["rate_limit_rpm"]}

    if settings["allow_localhost_without_key"] and client_ip in {"127.0.0.1", "::1", "localhost"}:
        return {"key_id": "local-bypass", "mode": "localhost", "rate_limit_rpm": settings["rate_limit_rpm"]}

    supplied = str(x_api_key or "").strip() or _extract_bearer(authorization)
    if not supplied:
        _log_api_usage("unauth", endpoint, method, client_ip, "denied", "missing-api-key")
        raise HTTPException(status_code=401, detail="API key required")

    key_map = settings["keys"]
    if supplied not in key_map:
        _log_api_usage("unauth", endpoint, method, client_ip, "denied", "invalid-api-key")
        raise HTTPException(status_code=403, detail="Invalid API key")

    token_id = _key_id(supplied)
    if not _rate_limit_check(token_id, settings["rate_limit_rpm"]):
        _log_api_usage(token_id, endpoint, method, client_ip, "denied", "rate-limit")
        raise HTTPException(status_code=429, detail="Rate limit exceeded")

    return {
        "key_id": token_id,
        "label": str(key_map.get(supplied, "key")),
        "mode": "key",
        "rate_limit_rpm": settings["rate_limit_rpm"],
        "client_ip": client_ip,
    }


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


def _local_dashboard_snapshot(limit: int = 30) -> Dict[str, Any]:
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
        "SELECT item_id, item_name, COUNT(*) AS samples, MAX(timestamp) AS last_ts "
        "FROM price_snapshots "
        "GROUP BY item_id, item_name "
        "ORDER BY last_ts DESC "
        "LIMIT ?",
        (max(1, min(limit, 500)),),
    )

    items_payload: List[Dict[str, Any]] = []
    for item_id, item_name, samples, last_ts in item_rows:
        clean_name = str(item_name or "").strip()
        if not clean_name:
            continue
        items_payload.append({
            "item_id": int(item_id or 0),
            "item_name": clean_name,
            "samples": int(samples or 0),
            "last_ts": str(last_ts or ""),
        })

    return {
        "mode": "offline-first",
        "db_path": DB_PATH,
        "account": account_payload,
        "offers": offer_items,
        "items": items_payload,
        "profit_split": _profit_split_summary(),
        "generated_at": int(time.time()),
    }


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
    discord_display = str(presence.get("discord_display", "") or "").strip()

    return {
        "brand_name": _get("brand_name", "RYUREX Ultimate Flipper"),
        "brand_tagline": _get("brand_tagline", "Offline-first local intelligence hub"),
        "banner_primary": _get("banner_primary", "/assets/ryurex_dragon_banner_v2.gif"),
        "banner_mobile": _get("banner_mobile", "/assets/1920x1080.jpg"),
        "banner_tablet": _get("banner_tablet", "/assets/2560×1440.jpg"),
        "banner_ultra": _get("banner_ultra", "/assets/3840×2160.jpg"),
        "banner_desktop": _get("banner_desktop", "/assets/ryurex_dragon_banner_v2.gif"),
        "logo": _get("brand_logo", "/assets/ryurex_mascot.png"),
        "github_icon": _get("github_icon", "https://github.githubassets.com/images/modules/logos_page/GitHub-Mark.png"),
        "discord_icon": _get("discord_icon", "https://assets-global.website-files.com/6257adef93867e50d84d30e2/636e0a6a49cf127bf92de1e2_icon_clyde_blurple_RGB.png"),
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

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Initialize DB, Caches, Modules
    logger.info("Initializing RYUREX Core Headless Engine...")
    init_db()
    app.state.wiki_client = WikiClient()
    app.state.remote_base_url = _remote_base_url_from_config()
    app.state.remote_health_cache = _safe_remote_health(app.state.remote_base_url)
    yield
    # Shutdown: Clean up connections
    logger.info("Shutting down RYUREX Core Headless Engine...")

app = FastAPI(
    title="RYUREX Headless Engine",
    description="High Velocity Analysis Bridge for Discord & RuneLite",
    version="2.0.1-HFT",
    lifespan=lifespan
)

app.mount("/assets", StaticFiles(directory=os.path.join(APP_DIR, "assets")), name="assets")


def _load_dashboard_html() -> str:
    """Load dashboard markup from disk so local edits are applied immediately."""
    candidates = [
        Path(PROJECT_ROOT) / "dashboard.html",
        Path(BACKEND_DIR) / "templates" / "dashboard.html",
    ]
    for candidate in candidates:
        try:
            if candidate.exists():
                return candidate.read_text(encoding="utf-8")
        except Exception as exc:
            logger.warning("Failed reading dashboard file %s: %s", candidate, exc)
    return OSRS_DASHBOARD_HTML

# Offline-first local website dashboard
OSRS_DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
        <meta charset="UTF-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1.0" />
        <title>RYUREX Local Dashboard</title>
        <style>
                :root {
                        --bg: #0f1115;
                        --panel: #171a21;
                        --panel-2: #1d2230;
                        --text: #e6ecff;
                        --muted: #9fb1d6;
                        --ok: #2ecc71;
                        --warn: #ffb020;
                        --bad: #ff5c7a;
                        --accent: #4da3ff;
                        --border: #2a3244;
                }
                body {
                        margin: 0;
                        background: radial-gradient(circle at 20% -10%, #1d2638, var(--bg) 45%);
                        color: var(--text);
                        font-family: Segoe UI, system-ui, -apple-system, sans-serif;
                }
                .wrap { max-width: 1200px; margin: 0 auto; padding: 20px; }
                .hero {
                    display: grid;
                    grid-template-columns: 84px 1fr;
                    gap: 12px;
                    align-items: center;
                    margin-bottom: 12px;
                }
                .hero-logo {
                    width: 78px;
                    height: 78px;
                    object-fit: cover;
                    border-radius: 14px;
                    border: 1px solid var(--border);
                    background: #0f1523;
                }
                .hero-title { font-size: 1.4rem; font-weight: 800; letter-spacing: .2px; }
                .hero-sub { color: var(--muted); margin-top: 2px; }
                .hero-banner {
                    border: 1px solid var(--border);
                    border-radius: 12px;
                    overflow: hidden;
                    background: #111726;
                    min-height: 180px;
                    margin-bottom: 12px;
                }
                .hero-banner img {
                    width: 100%;
                    height: 100%;
                    object-fit: cover;
                    display: block;
                }
                .header {
                        display: flex; align-items: center; justify-content: space-between;
                        gap: 16px; margin-bottom: 14px;
                }
                .status-pills {
                    display: flex;
                    gap: 8px;
                    flex-wrap: wrap;
                    justify-content: flex-end;
                }
                .title { font-size: 1.25rem; font-weight: 700; }
                .sub { color: var(--muted); font-size: .9rem; }
                .status-pill {
                        padding: 6px 10px; border-radius: 999px; border: 1px solid var(--border);
                        background: var(--panel); color: var(--muted); font-size: .85rem;
                }
                .grid { display: grid; grid-template-columns: repeat(4, minmax(160px, 1fr)); gap: 10px; margin-bottom: 10px; }
                .card {
                        background: linear-gradient(180deg, var(--panel), var(--panel-2));
                        border: 1px solid var(--border); border-radius: 10px; padding: 12px;
                }
                .k { color: var(--muted); font-size: .8rem; }
                .v { font-size: 1.05rem; font-weight: 700; margin-top: 3px; }
                .split { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 10px; }
                .table-wrap { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; overflow: hidden; }
                table { width: 100%; border-collapse: collapse; font-size: .9rem; }
                th, td { padding: 10px 8px; border-bottom: 1px solid var(--border); text-align: left; }
                th { color: var(--muted); font-weight: 600; background: #121621; }
                .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
                .ok { color: var(--ok); }
                .bad { color: var(--bad); }
                .warn { color: var(--warn); }
                .actions { display: flex; gap: 8px; margin-bottom: 10px; }
                .dash-nav { display: flex; gap: 8px; margin-bottom: 10px; flex-wrap: wrap; }
                .dash-tab {
                    border: 1px solid var(--border);
                    background: #151c2c;
                    color: var(--text);
                    padding: 8px 12px;
                    border-radius: 8px;
                    cursor: pointer;
                    font-size: .9rem;
                }
                .dash-tab.active { border-color: var(--accent); background: #1b2740; }
                .section-pane { display: none; }
                .section-pane.active { display: block; }
                .chart-grid {
                    display: grid;
                    grid-template-columns: repeat(2, minmax(240px, 1fr));
                    gap: 10px;
                }
                .chart-card {
                    background: linear-gradient(180deg, var(--panel), var(--panel-2));
                    border: 1px solid var(--border);
                    border-radius: 10px;
                    padding: 12px;
                }
                .chart-head { display: flex; justify-content: space-between; gap: 8px; margin-bottom: 6px; }
                .chart-title { font-size: .92rem; color: var(--muted); }
                .chart-svg {
                    width: 100%;
                    height: 170px;
                    border-radius: 8px;
                    border: 1px solid var(--border);
                    background: radial-gradient(circle at 15% 0%, #1a2844, #111726 55%);
                }
                .socials { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
                .social-link {
                    display: inline-flex;
                    gap: 8px;
                    align-items: center;
                    text-decoration: none;
                    border: 1px solid var(--border);
                    background: #182033;
                    color: var(--text);
                    padding: 8px 12px;
                    border-radius: 8px;
                    font-size: .9rem;
                }
                .social-link:hover { border-color: var(--accent); }
                .social-ico {
                    width: 16px;
                    height: 16px;
                    object-fit: contain;
                    border-radius: 3px;
                }
                .social-link.disabled {
                    opacity: .45;
                    pointer-events: none;
                }
                button {
                        border: 1px solid var(--border); background: #182033; color: var(--text);
                        padding: 8px 12px; border-radius: 8px; cursor: pointer;
                }
                button:hover { border-color: var(--accent); }
                .small { font-size: .8rem; color: var(--muted); }
                @media (max-width: 900px) {
                    .hero { grid-template-columns: 1fr; text-align: center; }
                    .hero-logo { margin: 0 auto; }
                        .grid { grid-template-columns: repeat(2, minmax(140px, 1fr)); }
                        .split { grid-template-columns: 1fr; }
                    .chart-grid { grid-template-columns: 1fr; }
                }
        </style>
        <script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
</head>
<body>
    <div class="wrap">
            <div class="hero">
                <img id="brandLogo" class="hero-logo" src="/assets/ryurex_mascot.png" alt="RYUREX" />
                <div>
                <div id="brandName" class="hero-title">RYUREX Ultimate Flipper</div>
                <div id="brandTagline" class="hero-sub">Offline-first local intelligence hub</div>
                </div>
            </div>

            <div class="hero-banner">
                <picture>
                    <source id="bannerUltra" media="(min-width: 2200px)" srcset="/assets/3840×2160.jpg" />
                    <source id="bannerDesktop" media="(min-width: 1440px)" srcset="/assets/ryurex_dragon_banner_v2.gif" />
                    <source id="bannerTablet" media="(min-width: 900px)" srcset="/assets/2560×1440.jpg" />
                    <source id="bannerMobile" media="(max-width: 899px)" srcset="/assets/1920x1080.jpg" />
                    <img id="bannerPrimary" src="/assets/ryurex_dragon_banner_v2.gif" alt="Hero banner" />
                </picture>
            </div>

            <div class="socials" id="socialLinks"></div>

        <div class="header">
            <div>
                <div class="title">RYUREX Local Website (Offline-First)</div>
                <div class="sub">Runs from local DB at all times; remote site link is optional.</div>
            </div>
            <div class="status-pills">
                <div id="appStatus" class="status-pill" style="background:#164e63; color:#67e8f9; border-color:#0891b2;">App: Online</div>
                <div id="clientStatus" class="status-pill">Client: checking…</div>
                <div id="remoteStatus" class="status-pill">Remote: checking…</div>
            </div>
        </div>

        <div class="actions">
            <button onclick="refreshAll()">Refresh Now</button>
            <button onclick="toggleAuto()" id="autoBtn">Auto: ON</button>
            <a href="/item" style="text-decoration:none;"><button type="button">Item DB</button></a>
            <span class="small" id="lastUpdated">Last update: —</span>
            <span class="small" id="heartbeatDetail">Client heartbeat: —</span>
            <span class="small" id="heartbeatLegend">Legend: fresh/warn/stale based on heartbeat age</span>
        </div>

        <div class="dash-nav">
            <button class="dash-tab active" data-target="overview" onclick="setPane('overview', this)">Overview</button>
            <button class="dash-tab" data-target="charts" onclick="setPane('charts', this)">Charts</button>
            <button class="dash-tab" data-target="offers" onclick="setPane('offers', this)">Offers</button>
            <button class="dash-tab" data-target="items" onclick="setPane('items', this)">Items</button>
        </div>

        <section id="pane-overview" class="section-pane active">
            <div style="display: flex; flex-wrap: wrap; gap: 16px;">
                <div style="flex: 1; min-width: 300px;">
            <div class="grid">
                <div class="card"><div class="k">Inventory Cash</div><div class="v mono" id="invCash">0</div></div>
                <div class="card"><div class="k">GE Committed</div><div class="v mono" id="geCash">0</div></div>
                <div class="card"><div class="k">GE Uncollected</div><div class="v mono" id="geUnclaimed">0</div></div>
                <div class="card"><div class="k">Bank Value</div><div class="v mono" id="bankValue">0</div></div>
            </div>

            <div class="split">
                <div class="card">
                    <div class="k">Main Profit (RuneLite Import)</div>
                    <div class="v mono" id="mainProfit">0 gp</div>
                    <div class="small" id="mainCount">0 flips</div>
                </div>
                <div class="card">
                    <div class="k">Leaderboard Profit (Tracked Closed)</div>
                    <div class="v mono" id="lbProfit">0 gp</div>
                    <div class="small" id="lbCount">0 closed</div>
                </div>
            </div>
                </div>
                <div id="discordWidgetWrapper" style="display: none;">
                    <!-- Insert iframe via JS once guild_id is known -->
                </div>
            </div>
        </section>

        <section id="pane-charts" class="section-pane">
            <div class="chart-grid">
                <div class="chart-card">
                    <div class="chart-head">
                        <div class="chart-title" id="bankTrendTitle">Bank Value Trend</div>
                        <div class="small" id="bankTrendMeta">No samples</div>
                    </div>
                    <svg id="bankTrendChart" class="chart-svg" viewBox="0 0 600 170" preserveAspectRatio="none"></svg>
                </div>
                <div class="chart-card">
                    <div class="chart-head">
                        <div class="chart-title" id="offerTrendTitle">Offer Fill % Trend</div>
                        <div class="small" id="offerTrendMeta">No samples</div>
                    </div>
                    <svg id="offerTrendChart" class="chart-svg" viewBox="0 0 600 170" preserveAspectRatio="none"></svg>
                </div>
            </div>
            <div id="plotlyBigChart" style="width: 100%; height: 800px; display: none;"></div>
        </section>

        <section id="pane-offers" class="section-pane">
            <div class="table-wrap">
                <table>
                    <thead>
                        <tr>
                            <th>Slot</th><th>Item ID</th><th>Price</th><th>Progress</th><th>State</th><th>Timestamp</th>
                        </tr>
                    </thead>
                    <tbody id="offerRows"></tbody>
                </table>
            </div>
        </section>

        <section id="pane-items" class="section-pane">
            <div style="display:flex; gap:8px; align-items:center; margin-bottom:8px; flex-wrap:wrap;">
                <input id="itemSearchInput" type="text" placeholder="Search item by name or ID..." style="min-width:280px; padding:8px; border-radius:8px; border:1px solid var(--border); background:#111726; color:var(--text);" />
                <button type="button" onclick="openFirstItemMatch()">Open First Match</button>
                <span id="itemSearchMeta" class="small"></span>
            </div>
            <div class="table-wrap">
                <table>
                    <thead>
                        <tr>
                            <th>Item ID</th><th>Item Name</th><th>Samples</th><th>Last Seen</th><th>Open</th>
                        </tr>
                    </thead>
                    <tbody id="itemRows"></tbody>
                </table>
            </div>
        </section>
        
        <div style="margin-top: 40px; border-top: 1px solid var(--border); padding-top: 20px; text-align: center; color: var(--muted); font-size: 0.85rem;">
            <p>RYUREX Ultimate Flipper &copy; 2026 - Built for Old School RuneScape</p>
            <p>
                <a class="social-link" style="display: inline-flex; margin-top: 10px; text-decoration: none;" href="https://buymeacoffee.com/ryurex" target="_blank" rel="noopener noreferrer">
                    <span style="background: #FFDD00; color: #000; padding: 6px 12px; border-radius: 8px; font-weight: bold; align-items: center; justify-content: center;">☕ Buy Me A Coffee</span>
                </a>
            </p>
        </div>
    </div>

    <script>
        let autoOn = true;
        let timer = null;
        let itemCache = [];

        const fmt = (n) => Number(n || 0).toLocaleString();

        function renderSocialLinks(branding) {
            const root = document.getElementById('socialLinks');
            root.innerHTML = '';

            const links = [
                { label: 'GitHub', url: branding.github_url || '', icon: branding.github_icon || '' },
                { label: 'Discord', url: branding.discord_url || '', icon: branding.discord_icon || '' },
                { label: 'Main Site', url: branding.website_url || '', icon: '' }
            ];

            for (const item of links) {
                if (!item.url) continue;
                const a = document.createElement('a');
                a.className = 'social-link';
                const iconHtml = item.icon
                    ? `<img class="social-ico" src="${item.icon}" alt="" onerror="this.style.display='none'" />`
                    : '';
                a.innerHTML = `${iconHtml}<span>${item.label}</span>`;
                if (item.url) {
                    a.href = item.url;
                    a.target = '_blank';
                    a.rel = 'noopener noreferrer';
                } else {
                    a.classList.add('disabled');
                    a.href = '#';
                    a.innerHTML = `${iconHtml}<span>${item.label} (set in config)</span>`;
                }
                root.appendChild(a);
            }

            if (branding.guild_id) {
                const discordWrapper = document.getElementById('discordWidgetWrapper');
                if (discordWrapper) {
                    discordWrapper.style.display = 'block';
                    discordWrapper.innerHTML = `<iframe src="https://discord.com/widget?id=${branding.guild_id}&theme=dark" width="350" height="300" allowtransparency="true" frameborder="0" sandbox="allow-popups allow-popups-to-escape-sandbox allow-same-origin allow-scripts"></iframe>`;
                }
            }
        }

        function renderBranding(branding) {
            document.getElementById('brandName').textContent = branding.brand_name || 'RYUREX Ultimate Flipper';
            document.getElementById('brandTagline').textContent = branding.brand_tagline || 'Offline-first local intelligence hub';
            if (branding.logo) document.getElementById('brandLogo').src = branding.logo;
            if (branding.banner_primary) document.getElementById('bannerPrimary').src = branding.banner_primary;
            if (branding.banner_mobile) document.getElementById('bannerMobile').srcset = branding.banner_mobile;
            if (branding.banner_tablet) document.getElementById('bannerTablet').srcset = branding.banner_tablet;
            if (branding.banner_ultra) document.getElementById('bannerUltra').srcset = branding.banner_ultra;
            if (branding.banner_desktop) document.getElementById('bannerDesktop').srcset = branding.banner_desktop;
            renderSocialLinks(branding);
        }

        function setPane(target, btn) {
            for (const pane of document.querySelectorAll('.section-pane')) {
                pane.classList.remove('active');
            }
            const selectedPane = document.getElementById(`pane-${target}`);
            if (selectedPane) selectedPane.classList.add('active');

            for (const node of document.querySelectorAll('.dash-tab')) {
                node.classList.remove('active');
            }
            if (btn) btn.classList.add('active');
            if (window.location.hash !== `#${target}`) {
                window.location.hash = target;
            }
        }

        function setPaneFromHash() {
            const target = (window.location.hash || '#overview').replace('#', '');
            const btn = document.querySelector(`.dash-tab[data-target="${target}"]`) || document.querySelector('.dash-tab[data-target="overview"]');
            const safeTarget = btn?.dataset?.target || 'overview';
            setPane(safeTarget, btn);
        }

        function renderLineChart(svgId, series, valueKey, colorHex, metaId, formatter) {
            const svg = document.getElementById(svgId);
            const meta = document.getElementById(metaId);
            svg.innerHTML = '';
            const svgNs = ['http', '://www.w3.org/2000/svg'].join('');

            if (!series || series.length < 2) {
                meta.textContent = 'No samples';
                return;
            }

            const values = series.map((p) => Number(p?.[valueKey] ?? 0));
            const minV = Math.min(...values);
            const maxV = Math.max(...values);
            const width = 600;
            const height = 170;
            const pad = 12;
            const span = Math.max(1, maxV - minV);

            const points = values.map((v, i) => {
                const x = pad + (i * (width - pad * 2)) / Math.max(1, values.length - 1);
                const y = height - pad - ((v - minV) / span) * (height - pad * 2);
                return `${x},${y}`;
            }).join(' ');

            const areaPoints = `${pad},${height - pad} ${points} ${width - pad},${height - pad}`;
            const area = document.createElementNS(svgNs, 'polygon');
            area.setAttribute('points', areaPoints);
            area.setAttribute('fill', colorHex);
            area.setAttribute('fill-opacity', '0.16');

            const line = document.createElementNS(svgNs, 'polyline');
            line.setAttribute('points', points);
            line.setAttribute('fill', 'none');
            line.setAttribute('stroke', colorHex);
            line.setAttribute('stroke-width', '2.2');

            svg.appendChild(area);
            svg.appendChild(line);

            meta.textContent = `${values.length} samples • min ${formatter(minV)} • max ${formatter(maxV)}`;
        }

        function renderCharts(payload) {
            if (payload?.item_series && payload.item_series.length > 0) {
                document.querySelector('#pane-charts .chart-grid').style.display = 'none';
                document.getElementById('plotlyBigChart').style.display = 'block';
                
                const series = payload.item_series;
                const displayName = payload.item_name ? payload.item_name.replace(/-/g, ' ') : ('Item ' + payload.item_id);
                const timestamps = series.map(d => new Date(d.timestamp * 1000));
                const avg_high = series.map(d => d.avg_high);
                const avg_low = series.map(d => d.avg_low);
                const margins = series.map(d => d.avg_high - d.avg_low);
                const volumes = series.map(d => d.high_vol + d.low_vol);
                
                const ma_period = 7;
                const ma_high = avg_high.map((val, i) => { if(i < ma_period - 1) return null; let sum=0; for(let j=0; j<ma_period; j++) sum+=avg_high[i-j]; return sum/ma_period; });
                const ma_low = avg_low.map((val, i) => { if(i < ma_period - 1) return null; let sum=0; for(let j=0; j<ma_period; j++) sum+=avg_low[i-j]; return sum/ma_period; });
                const ma_volume = volumes.map((val, i) => { if(i < ma_period - 1) return null; let sum=0; for(let j=0; j<ma_period; j++) sum+=volumes[i-j]; return sum/ma_period; });
                
                const n = volumes.length;
                let volume_trend = volumes.map(() => 0);
                if(n > 1) {
                    const sumX = (n*(n-1))/2;
                    const sumY = volumes.reduce((a,b)=>a+b,0);
                    const sumXY = volumes.reduce((a,b,i)=>a+i*b,0);
                    const sumXX = volumes.reduce((a,b,i)=>a+i*i,0);
                    const slope = (n*sumXY - sumX*sumY) / (n*sumXX - sumX*sumX);
                    const intercept = (sumY - slope*sumX)/n;
                    volume_trend = volumes.map((_, i) => slope*i + intercept);
                }

                const layout = {
                    title: displayName + ' - Advanced Price History',
                    template: 'plotly_dark', paper_bgcolor: '#1e1e1e', plot_bgcolor: '#1e1e1e',
                    font: { color: '#e8e8e8' },
                    xaxis: { title: 'Time', domain: [0, 1] },
                    yaxis: { title: 'Price (GP)', domain: [0.55, 1] },
                    yaxis2: { title: 'Margin (GP)', overlaying: 'y', side: 'right' },
                    xaxis2: { title: 'Time', domain: [0, 1], anchor: 'y3' },
                    yaxis3: { title: 'Volume', domain: [0, 0.45] },
                    yaxis4: { title: 'Volume Trends', overlaying: 'y3', side: 'right' },
                    hovermode: 'x unified', height: 800, margin: { l: 60, r: 60, t: 60, b: 60 }
                };
                
                const data = [
                    { x: timestamps, y: avg_low, name: 'Buy Price (Low)', line: {color: '__BUY__'}, type: 'scatter' },
                    { x: timestamps, y: avg_high, name: 'Sell Price (High)', line: {color: '__SELL__'}, type: 'scatter' },
                    { x: timestamps, y: margins, name: 'Margin', line: {color: 'blue'}, type: 'scatter', yaxis: 'y2' },
                    { x: timestamps, y: ma_low, name: ma_period+'-Period MA Low', line: {color: 'lightgreen', dash: 'dash'}, type: 'scatter' },
                    { x: timestamps, y: ma_high, name: ma_period+'-Period MA High', line: {color: 'pink', dash: 'dash'}, type: 'scatter' },
                    { x: timestamps, y: volumes, name: 'Total Volume', marker: {color: 'purple'}, type: 'bar', yaxis: 'y3', xaxis: 'x2' },
                    { x: timestamps, y: ma_volume, name: ma_period+'-Period MA Volume', line: {color: 'orange'}, type: 'scatter', yaxis: 'y4', xaxis: 'x2' },
                    { x: timestamps, y: volume_trend, name: 'Volume Linear Trend', line: {color: 'cyan', dash: 'dot'}, type: 'scatter', yaxis: 'y4', xaxis: 'x2' }
                ];
                
                Plotly.newPlot('plotlyBigChart', data, layout);
                return;
            }

            // Normal fallback to simple charts
            document.querySelector('#pane-charts .chart-grid').style.display = 'grid';
            document.getElementById('plotlyBigChart').style.display = 'none';
            renderLineChart('bankTrendChart', payload?.account_series || [], 'bank_value', '#4da3ff', 'bankTrendMeta', (v) => `${fmt(v)} gp`);
            renderLineChart('offerTrendChart', payload?.offer_fill_series || [], 'fill_pct', '#2ecc71', 'offerTrendMeta', (v) => `${Number(v).toFixed(1)}%`);
        }

        function setRemoteStatus(payload) {
            const node = document.getElementById('remoteStatus');
            if (!payload.configured) {
                node.textContent = 'Remote: not configured (local-only)';
                node.className = 'status-pill warn';
                return;
            }
            if (payload.online) {
                node.textContent = `Remote: online (${payload.latency_ms ?? '?'} ms)`;
                node.className = 'status-pill ok';
            } else {
                node.textContent = 'Remote: offline (local still active)';
                node.className = 'status-pill bad';
            }
        }

        function setClientStatus(payload) {
            const node = document.getElementById('clientStatus');
            if (!payload || payload.connected === undefined) {
                node.textContent = 'Client: unknown';
                node.className = 'status-pill warn';
                setHeartbeatDetail(null);
                setHeartbeatLegend(null);
                return;
            }

            const age = payload.last_seen_sec;
            const tier = getClientStalenessTier(payload);
            if (payload.connected) {
                node.textContent = `Client: online (${age ?? 0}s ago, ${tier})`;
                node.className = tier === 'fresh' ? 'status-pill ok' : 'status-pill warn';
            } else {
                if (age === null || age === undefined) {
                    node.textContent = 'Client: offline (no data yet)';
                } else {
                    node.textContent = `Client: offline (${age}s since last, stale)`;
                }
                node.className = 'status-pill bad';
            }
            setHeartbeatDetail(payload);
            setHeartbeatLegend(payload);
        }

        function getClientStalenessTier(payload) {
            const age = Number(payload?.last_seen_sec ?? NaN);
            const staleAfter = Number(payload?.stale_after_sec ?? NaN);
            if (!Number.isFinite(age) || !Number.isFinite(staleAfter) || staleAfter <= 0) {
                return 'unknown';
            }
            if (age <= staleAfter * 0.5) {
                return 'fresh';
            }
            if (age <= staleAfter) {
                return 'warn';
            }
            return 'stale';
        }

        function setHeartbeatDetail(payload) {
            const node = document.getElementById('heartbeatDetail');
            if (!node) return;
            if (!payload || !payload.last_seen_ts) {
                node.textContent = 'Client heartbeat: no data yet';
                return;
            }

            const when = new Date((payload.last_seen_ts || 0) * 1000).toLocaleString();
            const source = payload.heartbeat_source || 'unknown';
            const age = payload.last_seen_sec ?? '?';
            const tier = getClientStalenessTier(payload);
            node.textContent = `Client heartbeat: ${when} (${age}s ago, ${source}, ${tier})`;
        }

        function setHeartbeatLegend(payload) {
            const node = document.getElementById('heartbeatLegend');
            if (!node) return;

            const staleAfter = Number(payload?.stale_after_sec ?? NaN);
            if (!Number.isFinite(staleAfter) || staleAfter <= 0) {
                node.textContent = 'Legend: fresh/warn/stale based on heartbeat age';
                return;
            }

            const freshCutoff = Math.max(1, Math.floor(staleAfter * 0.5));
            node.textContent = `Legend: fresh ≤ ${freshCutoff}s · warn ≤ ${staleAfter}s · stale > ${staleAfter}s`;
        }

        async function fetchJson(url) {
            const response = await fetch(url);
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }
            return response.json();
        }

        function renderOffers(offers) {
            const body = document.getElementById('offerRows');
            body.innerHTML = '';
            if (!offers || !offers.length) {
                body.innerHTML = '<tr><td colspan="6" class="small">No live offers ingested yet.</td></tr>';
                return;
            }
            for (const row of offers) {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td>${(row.slot ?? 0) + 1}</td>
                    <td class="mono">${fmt(row.item_id)}</td>
                    <td class="mono">${fmt(row.price)}</td>
                    <td class="mono">${fmt(row.qty_sold)} / ${fmt(row.total_qty)} (${row.fill_pct ?? 0}%)</td>
                    <td>${row.state || 'UNKNOWN'}</td>
                    <td class="small">${row.timestamp || ''}</td>
                `;
                body.appendChild(tr);
            }
        }

        function _filteredItems() {
            const query = (document.getElementById('itemSearchInput')?.value || '').trim().toLowerCase();
            if (!query) return itemCache;
            return (itemCache || []).filter((row) => {
                const itemName = String(row?.item_name || '').toLowerCase();
                const itemId = String(row?.item_id || '');
                return itemName.includes(query) || itemId.includes(query);
            });
        }

        function renderItems(items) {
            itemCache = Array.isArray(items) ? items : [];
            const filtered = _filteredItems();
            const body = document.getElementById('itemRows');
            const meta = document.getElementById('itemSearchMeta');
            body.innerHTML = '';
            if (meta) {
                meta.textContent = `Showing ${filtered.length} / ${itemCache.length} items`;
            }
            if (!filtered || !filtered.length) {
                body.innerHTML = '<tr><td colspan="5" class="small">No item snapshot data available yet.</td></tr>';
                return;
            }
            for (const row of filtered) {
                const tr = document.createElement('tr');
                const itemName = row.item_name || '';
                const href = '/item/' + encodeURIComponent(itemName);
                let lastSeen = '';
                if (row.last_ts) {
                    const numericTs = Number(row.last_ts);
                    if (Number.isFinite(numericTs) && numericTs > 0) {
                        lastSeen = new Date(numericTs * 1000).toLocaleString();
                    } else {
                        const parsed = new Date(row.last_ts);
                        lastSeen = Number.isNaN(parsed.getTime()) ? String(row.last_ts) : parsed.toLocaleString();
                    }
                }
                tr.innerHTML = `
                    <td class="mono">${fmt(row.item_id)}</td>
                    <td>${itemName}</td>
                    <td class="mono">${fmt(row.samples)}</td>
                    <td class="small">${lastSeen}</td>
                    <td><a href="${href}"><button type="button">Open</button></a></td>
                `;
                body.appendChild(tr);
            }
        }

        function openFirstItemMatch() {
            const filtered = _filteredItems();
            if (!filtered.length) return;
            const itemName = filtered[0]?.item_name || '';
            if (!itemName) return;
            window.location.href = '/item/' + encodeURIComponent(itemName);
        }

        async function refreshAll() {
            const urlParams = new URLSearchParams(window.location.search);
            const requestedItemId = urlParams.get('item_id');
            const requestedItemName = urlParams.get('item_name');

            let chartsUrl = '/api/v1/local/charts?limit=180';
            if (requestedItemId) chartsUrl += `&item_id=${requestedItemId}`;
            if (requestedItemName) chartsUrl += `&item_name=${encodeURIComponent(requestedItemName)}`;

            const results = await Promise.allSettled([
                fetchJson('/api/v1/local/dashboard-data'),
                fetchJson('/api/v1/local/remote-status'),
                fetchJson('/api/v1/local/branding'),
                fetchJson(chartsUrl),
                fetchJson('/api/v1/local/client-status')
            ]);

            let successCount = 0;
            const [dashR, remoteR, brandR, chartR, clientR] = results;

            if (dashR.status === 'fulfilled') {
                const dash = dashR.value;
                document.getElementById('invCash').textContent = fmt(dash.account?.inventory_cash);
                document.getElementById('geCash').textContent = fmt(dash.account?.ge_cash_committed);
                document.getElementById('geUnclaimed').textContent = fmt(dash.account?.ge_cash_uncollected);
                document.getElementById('bankValue').textContent = fmt(dash.account?.bank_value);

                document.getElementById('mainProfit').textContent = `${fmt(dash.profit_split?.main?.profit_gp)} gp`;
                document.getElementById('mainCount').textContent = `${fmt(dash.profit_split?.main?.count)} flips`;
                document.getElementById('lbProfit').textContent = `${fmt(dash.profit_split?.leaderboard?.profit_gp)} gp`;
                document.getElementById('lbCount').textContent = `${fmt(dash.profit_split?.leaderboard?.count)} closed`;
                renderOffers(dash.offers || []);
                renderItems(dash.items || []);
                successCount += 1;
            }

            if (remoteR.status === 'fulfilled') {
                setRemoteStatus(remoteR.value);
                successCount += 1;
            }

            if (clientR.status === 'fulfilled') {
                setClientStatus(clientR.value);
                successCount += 1;
            }

            if (brandR.status === 'fulfilled') {
                renderBranding(brandR.value || {});
                successCount += 1;
            }

            if (chartR.status === 'fulfilled') {
                renderCharts(chartR.value || {});
                successCount += 1;
            }

            if (successCount > 0) {
                if (successCount === results.length) {
                    document.getElementById('lastUpdated').textContent = `Last update: ${new Date().toLocaleTimeString()}`;
                } else {
                    document.getElementById('lastUpdated').textContent = `Last update: partial (${successCount}/${results.length})`;
                }
            } else {
                document.getElementById('lastUpdated').textContent = 'Last update: failed (local server unavailable)';
            }
        }

        function toggleAuto() {
            autoOn = !autoOn;
            document.getElementById('autoBtn').textContent = `Auto: ${autoOn ? 'ON' : 'OFF'}`;
            if (timer) clearInterval(timer);
            if (autoOn) timer = setInterval(refreshAll, 8000);
        }

        window.addEventListener('hashchange', setPaneFromHash);
        window.addEventListener('DOMContentLoaded', () => {
            const search = document.getElementById('itemSearchInput');
            if (search) {
                search.addEventListener('input', () => renderItems(itemCache));
                search.addEventListener('keydown', (ev) => {
                    if (ev.key === 'Enter') {
                        ev.preventDefault();
                        openFirstItemMatch();
                    }
                });
            }
        });
        setPaneFromHash();
        refreshAll();
        timer = setInterval(refreshAll, 8000);
    </script>
</body>
</html>
""".replace("__BUY__", chart_colours.BUY).replace("__SELL__", chart_colours.SELL)

# --- Standard Rest Endpoints (For Discord Slash Commands & Sync Fetching) ---


from fastapi.responses import HTMLResponse
import sqlite3
import pandas as pd
import plotly.graph_objects as go
try:
    from app.frontend.web_pages import render_item_index_page as _render_item_index_html
    from app.frontend.item_page_minimal import render_item_page_minimal as _render_item_page_html
except Exception:
    from frontend.web_pages import render_item_index_page as _render_item_index_html  # type: ignore
    from frontend.item_page_minimal import render_item_page_minimal as _render_item_page_html  # type: ignore


def _safe_timestep(value: str) -> str:
    ts = str(value or "1h").strip().lower()
    # "1min" = local snapshots only (no wiki call); other accepted wiki timesteps
    return ts if ts in {"1min", "5m", "1h", "6h", "24h"} else "1h"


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
                buy = int((latest_row.get("low", 0) if latest_row is not None else 0) or 0)
                sell = int((latest_row.get("high", 0) if latest_row is not None else 0) or 0)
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
    """Serve interactive frontend item page with timeframe controls and links."""
    try:
        from pathlib import Path
        db_path = Path("data/ryurex_flipper.db")

        clean_item_name = str(item_name or "").strip()
        resolved_item_id = 0
        resolved_item_name = clean_item_name
        last_buy = 0
        last_sell = 0
        last_margin = 0
        last_volume = 0
        sample_count = 0

        # 1. Try local snapshots first
        if db_path.exists():
            with sqlite3.connect(db_path) as conn:
                query = "SELECT * FROM price_snapshots WHERE item_name = ? COLLATE NOCASE ORDER BY timestamp ASC"
                df = pd.read_sql_query(query, conn, params=(clean_item_name,))
                if df.empty and clean_item_name.isdigit():
                    df = pd.read_sql_query(
                        "SELECT * FROM price_snapshots WHERE item_id = ? ORDER BY timestamp ASC",
                        conn, params=(int(clean_item_name),),
                    )
            if not df.empty:
                df = df.sort_values("timestamp").copy()
                resolved_item_id = int(df["item_id"].iloc[-1]) if "item_id" in df.columns else 0
                resolved_item_name = str(df["item_name"].iloc[-1] if "item_name" in df.columns else clean_item_name).strip() or clean_item_name
                last_buy = int(df["buy_price"].iloc[-1]) if "buy_price" in df.columns else 0
                last_sell = int(df["sell_price"].iloc[-1]) if "sell_price" in df.columns else 0
                last_margin = max(0, last_sell - last_buy)
                last_volume = int(df["total_volume"].iloc[-1]) if "total_volume" in df.columns else 0
                sample_count = int(len(df))

        # 2. If no local data, try wiki mapping + latest prices
        if resolved_item_id == 0:
            try:
                client = getattr(app.state, "wiki_client", None)
                if client:
                    mapping_df = client.get_mapping()
                    latest_df = client.get_latest()
                    if mapping_df is not None and not mapping_df.empty:
                        name_lower = clean_item_name.lower()
                        for iid, row in mapping_df.iterrows():
                            if str(row.get("name", "") or "").lower() == name_lower:
                                resolved_item_id = int(iid)
                                resolved_item_name = str(row.get("name", clean_item_name))
                                break
                    if resolved_item_id > 0 and latest_df is not None and not latest_df.empty:
                        lr = latest_df.loc[resolved_item_id] if resolved_item_id in latest_df.index else None
                        if lr is not None:
                            last_buy = int(lr.get("low", 0) or 0)
                            last_sell = int(lr.get("high", 0) or 0)
                            last_margin = max(0, last_sell - last_buy)
                            last_volume = int(lr.get("lowPriceVolume", 0) or 0) + int(lr.get("highPriceVolume", 0) or 0)
            except Exception as wiki_exc:
                logger.warning("Wiki fallback for item page '%s': %s", clean_item_name, wiki_exc)

        if resolved_item_id == 0 and not sample_count:
            # Build a minimal page anyway so the user sees the search UI
            resolved_item_name = clean_item_name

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

@app.get("/", response_class=HTMLResponse)

async def serve_osrs_dashboard():
    """Serve local offline-first dashboard."""
    return HTMLResponse(content=_load_dashboard_html(), status_code=200)


@app.get("/dashboard", response_class=HTMLResponse)
async def serve_dashboard_alias():
    return HTMLResponse(content=_load_dashboard_html(), status_code=200)

@app.get("/health")
async def health_check():
    return {"status": "online", "mode": "headless", "engine": "RYUREX 2.0 HFT"}


@app.get("/api/v1/local/dashboard-data")
async def local_dashboard_data(limit: int = 30):
    return _local_dashboard_snapshot(limit=limit)


@app.get("/api/v1/local/charts")
async def local_charts(limit: int = 180, item_id: int = 0, item_name: str = "", timestep: str = "1h"):
    payload = _local_chart_snapshot(limit=limit)
    safe_ts = _safe_timestep(timestep)
    payload["timestep"] = safe_ts
    item_series: List[Dict[str, int]] = []

    # Resolve item_id from name if not provided
    resolved_id = int(item_id or 0)
    if resolved_id <= 0 and item_name:
        try:
            rows = _db_fetchall(
                "SELECT item_id FROM price_snapshots WHERE item_name = ? COLLATE NOCASE LIMIT 1",
                (item_name,),
            )
            if rows:
                resolved_id = int(rows[0][0] or 0)
        except Exception as exc:
            logger.debug("Chart item id lookup from snapshots failed: %s", exc)
        if resolved_id <= 0:
            try:
                client = getattr(app.state, "wiki_client", None)
                if client:
                    mapping_df = client.get_mapping()
                    if mapping_df is not None and not mapping_df.empty:
                        name_lower = item_name.lower()
                        for iid, row in mapping_df.iterrows():
                            if str(row.get("name", "") or "").lower() == name_lower:
                                resolved_id = int(iid)
                                break
            except Exception as exc:
                logger.debug("Chart item id lookup from mapping failed: %s", exc)

    if resolved_id > 0:
        # "1min" = use local price_snapshots only (most granular local data, ~5m intervals)
        use_wiki = (safe_ts != "1min")
        if use_wiki:
            try:
                client = getattr(app.state, "wiki_client", None)
                if client:
                    ts_df = client.get_timeseries(resolved_id, timestep=safe_ts)
                    if ts_df is not None and not ts_df.empty:
                        view = ts_df.tail(max(30, min(limit, 720))).copy().reset_index()
                        for _, row in view.iterrows():
                            ts_val = row.get("timestamp", None)
                            if hasattr(ts_val, "timestamp"):
                                ts_i = int(ts_val.timestamp())
                            else:
                                ts_i = int(ts_val or 0)
                            avg_high = int(row.get("avgHighPrice", 0) or 0)
                            avg_low = int(row.get("avgLowPrice", 0) or 0)
                            high_vol = int(row.get("highPriceVolume", 0) or 0)
                            low_vol = int(row.get("lowPriceVolume", 0) or 0)
                            item_series.append({
                                "timestamp": ts_i,
                                "avg_high": avg_high,
                                "avg_low": avg_low,
                                "high_vol": high_vol,
                                "low_vol": low_vol,
                            })
            except Exception as e:
                logger.error("Error fetching item charts from wiki: %s", e)

        if not item_series:
            # Fallback: local price_snapshots (also the primary source for "1min")
            try:
                snap_limit = max(30, min(limit, 720)) if not use_wiki else max(30, min(limit, 240))
                rows = _db_fetchall(
                    "SELECT timestamp, buy_price, sell_price, buy_volume, sell_volume "
                    "FROM price_snapshots WHERE item_id = ? "
                    "ORDER BY timestamp DESC LIMIT ?",
                    (resolved_id, snap_limit),
                )
                if rows:
                    rows = list(reversed(rows))
                    for ts, buy_price, sell_price, buy_vol, sell_vol in rows:
                        item_series.append({
                            "timestamp": int(ts or 0),
                            "avg_high": int(sell_price or 0),
                            "avg_low": int(buy_price or 0),
                            "high_vol": int(sell_vol or 0),
                            "low_vol": int(buy_vol or 0),
                        })
            except Exception as exc:
                logger.warning("Local snapshot fallback failed for item %s: %s", resolved_id, exc)

        payload["item_series"] = item_series
        payload["item_id"] = resolved_id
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


@app.get("/api/v1/local/item-list")
async def local_item_list():
    """Returns a flat list of all known items (from wiki mapping + local snapshots) for search autocomplete."""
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
                        items.append({"item_id": int(iid), "name": name})
                        seen_ids.add(int(iid))
    except Exception as exc:
        logger.warning("item-list wiki mapping failed: %s", exc)
    try:
        snap_rows = _db_fetchall(
            "SELECT DISTINCT item_id, item_name FROM price_snapshots WHERE item_name IS NOT NULL AND item_name != '' LIMIT 2000"
        )
        for iid, iname in snap_rows:
            if int(iid or 0) not in seen_ids and iname:
                items.append({"item_id": int(iid or 0), "name": str(iname)})
    except Exception as exc:
        logger.warning("item-list snapshot fallback failed: %s", exc)
    items.sort(key=lambda r: r["name"])
    return {"count": len(items), "items": items}


class AddAlertPayload(BaseModel):
    item_name: str = ""
    item_id: int = 0
    buy_alert: Optional[int] = None
    sell_alert: Optional[int] = None
    volume_spike: bool = False
    notify_once: bool = True


@app.post("/api/v1/add-alert")
async def add_web_alert(payload: AddAlertPayload):
    """Write a web alert request to DB. Picked up by the GUI poller (_poll_web_alerts)."""
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS web_alert_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_name TEXT,
                    item_id INTEGER DEFAULT 0,
                    buy_alert INTEGER,
                    sell_alert INTEGER,
                    volume_spike INTEGER DEFAULT 0,
                    notify_once INTEGER DEFAULT 1,
                    created_at INTEGER,
                    status TEXT DEFAULT 'pending'
                )
            """)
            conn.execute(
                "INSERT INTO web_alert_requests (item_name, item_id, buy_alert, sell_alert, volume_spike, notify_once, created_at, status) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'pending')",
                (
                    str(payload.item_name or ""),
                    int(payload.item_id or 0),
                    payload.buy_alert,
                    payload.sell_alert,
                    1 if payload.volume_spike else 0,
                    1 if payload.notify_once else 0,
                    int(time.time()),
                ),
            )
            conn.commit()
        return {"success": True}
    except Exception as exc:
        logger.exception("add-alert failed: %s", exc)
        return {"success": False, "error": str(exc)}


@app.get("/api/v1/local/favorites")
async def get_favorites():
    """Return the favorites list from config (item names). Used by the web LP panel."""
    try:
        cfg_path = Path("config/ryurex_flipper_config.json")
        if cfg_path.exists():
            with open(cfg_path, encoding="utf-8") as f:
                cfg = json.load(f)
            favs = cfg.get("favorites", [])
            if not isinstance(favs, list):
                favs = []

            names: List[str] = []
            for item in favs:
                if isinstance(item, dict):
                    name = str(item.get("name", "") or "").strip()
                    if name:
                        names.append(name)
                    continue

                if isinstance(item, str):
                    name = item.strip()
                    if name:
                        names.append(name)

            return {"favorites": names, "count": len(names)}
    except Exception as exc:
        logger.warning("get_favorites failed: %s", exc)
    return {"favorites": [], "count": 0}


class FavoritesUpdatePayload(BaseModel):
    favorites: List[str] = []


@app.post("/api/v1/local/favorites")
async def set_favorites(payload: FavoritesUpdatePayload):
    """Overwrite the favorites list in config from the web LP panel names list."""
    try:
        cfg_path = Path("config/ryurex_flipper_config.json")
        cfg: Dict[str, Any] = {}
        if cfg_path.exists():
            with open(cfg_path, encoding="utf-8") as f:
                cfg = json.load(f)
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
            logger.debug("set_favorites mapping enrichment failed: %s", exc)
        fav_list = []
        for name in payload.favorites:
            name = str(name or "").strip()
            if not name:
                continue
            iid = name_to_id.get(name.lower(), 0)
            fav_list.append({"id": iid, "name": name})
        cfg["favorites"] = fav_list
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
        return {"success": True, "count": len(fav_list)}
    except Exception as exc:
        logger.exception("set_favorites failed: %s", exc)
        return {"success": False, "error": str(exc)}

@app.get("/api/v1/latest")
async def get_latest_prices(api_ctx: Dict[str, Any] = Depends(_require_api_access)):
    """Bypasses Tkinter completely, returns naked JSON dictionary directly from Wiki."""
    client = app.state.wiki_client
    data = client.get_latest()
    if data is None or data.empty:
        _log_api_usage(api_ctx.get("key_id", "unknown"), "/api/v1/latest", "GET", api_ctx.get("client_ip", ""), "error", "wiki-empty")
        return {"error": "Failed to fetch latest prices"}
    
    # Convert DataFrame to records for JSON API
    records = data.reset_index().to_dict(orient="records")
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
    data: str = ""
    token: str = ""
    # Legacy fallbacks
    item_id: int = 0
    item_name: str = ""
    instant_buy: int = 0
    instant_sell: int = 0
    volume: int = 0
    timestamp: int = 0

class AuthPayload(BaseModel):
    token: str
    pass

class PaperSyncPushPayload(BaseModel):
    runs: List[Dict[str, Any]] = []
    trades: List[Dict[str, Any]] = []
    runs_columns: List[str] = []
    trades_columns: List[str] = []
@app.post("/api/v1/auth")
async def authenticate_client(payload: AuthPayload):
    """
    RuneLite plugin hits this POST route to handshake using the UUID generated by !auth in Discord.
    """
    logger.info(f"Authenticating linking token from RuneLite: {payload.token}")
    if len(payload.token) < 4:
        return {"status": "error"}
    return {"status": "success", "message": "RYUREX Client Linked"}

@app.post("/api/v1/sync/paper-trader/push")
async def sync_paper_trader_push(
    payload: PaperSyncPushPayload,
    api_ctx: Dict[str, Any] = Depends(_require_api_access),
):
    try:
        runs_added = _upsert_sync_rows(
            "paper_trader_runs",
            list(payload.runs or []),
            list(payload.runs_columns or []),
        )
        trades_added = _upsert_sync_rows(
            "paper_trades",
            list(payload.trades or []),
            list(payload.trades_columns or []),
        )
        _log_api_usage(
            api_ctx.get("key_id", "unknown"),
            "/api/v1/sync/paper-trader/push",
            "POST",
            api_ctx.get("client_ip", ""),
            "ok",
            f"runs={runs_added};trades={trades_added}",
        )
        return {
            "status": "ok",
            "runs_upserted": int(runs_added),
            "trades_upserted": int(trades_added),
            "generated_at": int(time.time()),
        }
    except Exception as exc:
        _log_api_usage(
            api_ctx.get("key_id", "unknown"),
            "/api/v1/sync/paper-trader/push",
            "POST",
            api_ctx.get("client_ip", ""),
            "error",
            str(exc),
        )
        raise HTTPException(status_code=500, detail=f"sync push failed: {exc}")


@app.post("/api/v1/sink/tick")
async def ingest_memory_tick(payload: PluginTickPayload, background_tasks: BackgroundTasks):
    """
    RuneLite plugin flushes memory writes here.
    Supports either TICK_SYNC or GE_OFFER_UPDATE formats.
    """
    # Quick parse to check what type of data the Plugin just sent
    try:
        # If the plugin is sending the new custom format with {"type", "data", "token"}
        if hasattr(payload, 'type'):
            msg_type = getattr(payload, 'type', '')
            data_str = getattr(payload, 'data', '')
            
            if msg_type == "GE_OFFER_UPDATE":
                # Parse the internal JSON string we constructed in Java
                try:
                    offer_data = json.loads(data_str)
                    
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
                    return {"status": "Trade state secured", "latency": "sub-ms"}
                except json.JSONDecodeError:
                    logger.error("Failed to parse GE_OFFER JSON")

            if msg_type == "ACCOUNT_METRICS":
                try:
                    metrics = json.loads(data_str)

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
                    return {"status": "Account metrics secured", "latency": "sub-ms"}
                except json.JSONDecodeError:
                    logger.error("Failed to parse ACCOUNT_METRICS JSON")
            
            # Simple status broadcasts
            await manager.broadcast(f"PLUGIN_SYNC: {msg_type}")
            return {"status": "ingested", "latency": "sub-ms"}
            
    except Exception as e:
        logger.error(f"Tick ingestion failed: {e}")

    # Fallback to older Tick formats
# --- WebSocket Hub (The Real-Time Hose for Discord & Local Overlays) ---

@app.websocket("/ws/stream")
async def websocket_endpoint(websocket: WebSocket):
    """
    Connect Discord bots or web dashboards here. They will receive instantaneous
    price updates and signal firing without polling.
    """
    await manager.connect(websocket)
    try:
        while True:
            # We can also receive commands from Discord through here
            data = await websocket.receive_text()
            logger.info(f"WS Command Received: {data}")
            # Echo it back or process it
            await websocket.send_text(f"Processed Command: {data}")
            
    except WebSocketDisconnect:
        manager.disconnect(websocket)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("RYUREX_LOCAL_ENGINE_PORT", "3420")), reload=False)
