"""
Canonical runtime paths for ryurex-v3 head.

Every module in head/, and every client (web/gui) that needs to locate
shared state, imports paths from here. Nothing else decides where
config, data, logs, cache, auth, or sync state lives.
"""

import os
from pathlib import Path

# ── root anchors ──────────────────────────────────────────────────────
HEAD_ROOT = Path(__file__).resolve().parent          # .../ryurex-v3/head/
V3_ROOT = HEAD_ROOT.parent                           # .../ryurex-v3/
# All-in-one Windows version only: the desktop app's folder. Head state then lives in its data folder, so replacing
# the program files never touches it. Unset everywhere else, where state stays next to this file.
_APP_DATA_ROOT = os.environ.get("RYUREX_APP_DATA_ROOT", "").strip()
STATE_ROOT = Path(_APP_DATA_ROOT) / "data" / "head" if _APP_DATA_ROOT else HEAD_ROOT

# ── canonical data ownership ──────────────────────────────────────────
CONFIG_DIR = STATE_ROOT / "config"
DATA_DIR = STATE_ROOT / "data"
# Local dev: the launcher sets RYUREX_LOG_DIR to <ryurex-v3>/logs so every
# service logs into one folder. Containers leave it unset and keep head/logs
# (the VPS compose files mount that path).
LOG_DIR = Path(os.environ.get("RYUREX_LOG_DIR") or STATE_ROOT / "logs")
CACHE_DIR = STATE_ROOT / "cache"
AUTH_DIR = STATE_ROOT / "auth"
SYNC_DIR = STATE_ROOT / "sync"

# ── client roots (for launcher awareness, not for head to import) ─
WEB_ROOT = V3_ROOT / "web"
GUI_ROOT = Path(_APP_DATA_ROOT) if _APP_DATA_ROOT else V3_ROOT / "gui"  # used for its data and config only

# ── key files ─────────────────────────────────────────────────────────
DB_PATH = DATA_DIR / "ryurex_v3.db"
CONFIG_PATH = CONFIG_DIR / "head_config.json"
AUTH_STATE_PATH = AUTH_DIR / "session.json"
AUTH_REMOTE_PATH = AUTH_DIR / "remote.json"
AUTH_REMOTE_SECRET_PATH = AUTH_DIR / "remote_api_key.txt"
AUTH_LEGACY_DIR = AUTH_DIR / "legacy"
AUTH_LEGACY_DISCORD_SESSION_PATH = AUTH_LEGACY_DIR / "discord_auth_session.json"
GUI_AUTH_CACHE_DIR = GUI_ROOT / "data" / "cache"
GUI_LEGACY_DISCORD_SESSION_PATH = GUI_AUTH_CACHE_DIR / "discord_auth_session.json"
SYNC_STATE_PATH = SYNC_DIR / "sync_state.json"

# ── network ───────────────────────────────────────────────────────────
# In Docker head and engine are separate containers; RYUREX_ENGINE_HOST names the engine service.
ENGINE_HOST = os.getenv("RYUREX_ENGINE_HOST", "").strip() or "127.0.0.1"
ENGINE_PORT = 3420
HEAD_HOST = "127.0.0.1"
HEAD_PORT = 3069


def ensure_dirs() -> None:
    """Create all canonical directories if they don't exist."""
    for d in (
        CONFIG_DIR,
        DATA_DIR,
        LOG_DIR,
        CACHE_DIR,
        AUTH_DIR,
        AUTH_LEGACY_DIR,
        SYNC_DIR,
    ):
        d.mkdir(parents=True, exist_ok=True)
