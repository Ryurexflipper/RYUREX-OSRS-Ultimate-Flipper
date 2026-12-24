import os
import sys
import time
import json
import hashlib
import urllib.parse
import webbrowser
import threading
import logging
import tkinter as tk
from tkinter import messagebox
from typing import Any, Dict
from uuid import uuid4

try:
    import requests
except ImportError:
    print("Missing requests library. Please install requests (pip install requests).")
    sys.exit(1)

from dotenv import load_dotenv

# Load explicitly from project root if possible
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from app.backend.runtime_paths import writable_root, bundle_root, is_frozen
except ImportError:
    from runtime_paths import writable_root, bundle_root, is_frozen
project_root = writable_root(project_root)  # frozen exe: .env and cache next to the exe
load_dotenv(os.path.join(project_root, ".env"))

# gui/ must be importable for the shared atomic JSON writer
if not is_frozen() and project_root not in sys.path:
    sys.path.insert(0, project_root)
from app.backend.srv.atomic_io import atomic_write_json  # noqa: E402

DISCORD_INVITE_URL = os.getenv("DISCORD_INVITE_URL", "https://discord.gg/kYqgq2uDvB")

BASE_DIR = writable_root(os.path.dirname(os.path.dirname(__file__)))
AUTH_CACHE_FILE = os.path.join(project_root, "data", "cache", "discord_auth_session.json")
AUTH_CONNECTIONS_FILE = os.path.join(project_root, "data", "cache", "discord_connected_users.json")
LEGACY_AUTH_CACHE_FILE = os.path.join(BASE_DIR, "data", "cache", "discord_auth_session.json")
AUTH_CACHE_TTL_SEC = 6 * 60 * 60

logger = logging.getLogger("RYUREX_DISCORD_AUTH")


def _load_auth_cache() -> Dict[str, Any]:
    try:
        legacy_payload: Dict[str, Any] = {}
        if os.path.exists(LEGACY_AUTH_CACHE_FILE):
            with open(LEGACY_AUTH_CACHE_FILE, "r", encoding="utf-8") as legacy_fh:
                legacy_data = json.load(legacy_fh)
                if isinstance(legacy_data, dict):
                    legacy_payload = legacy_data

        if not os.path.exists(AUTH_CACHE_FILE):
            if legacy_payload:
                _write_auth_cache(legacy_payload)
                return legacy_payload
            return {}

        with open(AUTH_CACHE_FILE, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
            if not isinstance(payload, dict):
                payload = {}

            if legacy_payload:
                merged = dict(payload)
                for key in ("username", "global_name", "display_name", "discriminator", "connection_id"):
                    if not str(merged.get(key, "") or "").strip() and str(legacy_payload.get(key, "") or "").strip():
                        merged[key] = legacy_payload.get(key)
                if merged != payload:
                    _write_auth_cache(merged)
                return merged

            return payload
    except Exception as exc:
        logger.warning("Failed loading auth cache: %s", exc)
        return {}


def _write_auth_cache(payload: Dict[str, Any]) -> None:
    try:
        atomic_write_json(AUTH_CACHE_FILE, payload, indent=2)
    except Exception as exc:
        logger.warning("Failed writing auth cache '%s': %s", AUTH_CACHE_FILE, exc)


def _load_connection_registry() -> Dict[str, Any]:
    try:
        if not os.path.exists(AUTH_CONNECTIONS_FILE):
            return {"connections": []}
        with open(AUTH_CONNECTIONS_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and isinstance(data.get("connections"), list):
            return data
    except Exception as exc:
        logger.warning("Failed loading connection registry '%s': %s", AUTH_CONNECTIONS_FILE, exc)
    return {"connections": []}


def _write_connection_registry(payload: Dict[str, Any]) -> None:
    try:
        atomic_write_json(AUTH_CONNECTIONS_FILE, payload, indent=2)
    except Exception as exc:
        logger.warning("Failed writing connection registry '%s': %s", AUTH_CONNECTIONS_FILE, exc)


def _ensure_connection_registry_from_cache() -> None:
    cache = _load_auth_cache()
    if not cache:
        return
    if not bool(cache.get("auth_success", False)):
        return
    user_id = str(cache.get("user_id", "") or "").strip()
    if not user_id:
        return
    display_name = str(cache.get("display_name", "") or "").strip() or str(cache.get("username", "") or "").strip() or user_id
    connection_id = str(cache.get("connection_id", "") or "").strip()
    if not connection_id:
        connection_id = f"C-{uuid4().hex[:8].upper()}"
        cache["connection_id"] = connection_id
        _write_auth_cache(cache)
    _upsert_connection(user_id, display_name, connection_id)


def _upsert_connection(user_id: str, display_name: str, connection_id: str) -> None:
    registry = _load_connection_registry()
    now_ts = int(time.time())
    rows = registry.get("connections", []) if isinstance(registry, dict) else []
    updated: list[Dict[str, Any]] = []
    found = False
    for row in rows:
        if not isinstance(row, dict):
            continue
        rid = str(row.get("user_id", "") or "").strip()
        if rid == user_id and user_id:
            row["display_name"] = display_name
            row["connection_id"] = connection_id
            row["last_seen"] = now_ts
            row["authenticated_at"] = now_ts
            found = True
        updated.append(row)
    if not found:
        updated.append(
            {
                "user_id": user_id,
                "display_name": display_name,
                "connection_id": connection_id,
                "authenticated_at": now_ts,
                "last_seen": now_ts,
            }
        )
    registry["connections"] = sorted(updated, key=lambda x: int(x.get("last_seen", 0) or 0), reverse=True)[:250]
    _write_connection_registry(registry)


def _api_key_fingerprint(api_key: str) -> str:
    key = str(api_key or "").strip()
    if not key:
        return ""
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _has_valid_api_key_cache(api_key: str) -> bool:
    cache = _load_auth_cache()
    if not cache:
        return False
    if not bool(cache.get("auth_success", False)):
        return False
    if str(cache.get("auth_mode", "") or "").strip() != "api_key":
        return False
    return str(cache.get("api_key_fingerprint", "") or "").strip() == _api_key_fingerprint(api_key)


CONFIG_FILE = os.path.join(project_root, "config", "ryurex_flipper_config.json")
DEFAULT_REMOTE_AUTH_BASE = "https://ryurexflipper.bond"

# ── head bridge ───────────────────────────────────────────────────────
# GUI_LEGACY_DISCORD_SESSION_PATH matches head/paths.py:
#   GUI_LEGACY_DISCORD_SESSION_PATH = GUI_ROOT / "data" / "cache" / "discord_auth_session.json"
# AuthService._load_local() reads this as a shim and promotes it to head/auth/session.json.
# We also POST /auth/unlock so head marks the session as unlocked immediately.
_HEAD_API_BASE = os.getenv("RYUREX_HEAD_BASE_URL", "http://127.0.0.1:3069").rstrip("/")
_HEAD_BRIDGE_TIMEOUT_SEC = 3.0


def _bridge_auth_to_head(cache: Dict[str, Any], api_key: str = "") -> None:
    """
    Mirror the GUI auth cache into the head's legacy shim path so AuthService
    can auto-promote it to head/auth/session.json, then call /auth/unlock so
    the head marks the local session as unlocked.

    This is fire-and-forget: failures are logged but never raise to callers.
    """
    try:
        # 1. Write the GUI cache file — this IS the legacy shim that AuthService reads.
        #    AUTH_CACHE_FILE already points to gui/data/cache/discord_auth_session.json
        #    which matches GUI_LEGACY_DISCORD_SESSION_PATH in head/paths.py.
        #    Nothing extra to write here — _write_auth_cache() already keeps it current.
        pass  # cache was already written by _persist_api_key_login / _write_auth_cache
    except Exception as exc:
        logger.warning("_bridge_auth_to_head: cache write step failed: %s", exc)

    key = str(api_key or "").strip()
    if not key:
        logger.warning("Head auth bridge: no API key available, not asking head to unlock.")
        return
    try:
        # 2. POST /auth/unlock with the API key (local connection only). Head verifies the key itself and
        #    unlocks only on success; it never unlocks on a bare desktop claim.
        response = requests.post(
            f"{_HEAD_API_BASE}/auth/unlock",
            json={"api_key": key, "auth_mode": "api_key"},
            timeout=_HEAD_BRIDGE_TIMEOUT_SEC,
        )
        if response.status_code == 200:
            logger.info("Head auth bridge: /auth/unlock succeeded (user_scope=%s)", cache.get("user_scope", ""))
        else:
            logger.warning("Head auth bridge: /auth/unlock returned %s: %s", response.status_code, response.text[:200])
    except Exception as exc:
        logger.warning("Head auth bridge: /auth/unlock failed (head may not be running yet): %s", exc)


def _load_local_config() -> Dict[str, Any]:
    try:
        if not os.path.exists(CONFIG_FILE):
            return {}
        with open(CONFIG_FILE, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
        return payload if isinstance(payload, dict) else {}
    except Exception as exc:
        logger.warning("Failed reading local config '%s': %s", CONFIG_FILE, exc)
        return {}


def _save_local_config(payload: Dict[str, Any]) -> None:
    try:
        atomic_write_json(CONFIG_FILE, payload, indent=2)
    except Exception as exc:
        logger.warning("Failed writing local config '%s': %s", CONFIG_FILE, exc)


def _is_local_url(value: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(str(value or "").strip())
        host = str(parsed.hostname or "").strip().lower()
        return host in {"", "127.0.0.1", "localhost", "0.0.0.0"}
    except Exception:
        return False


def _is_secure_remote_auth_base(value: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(str(value or "").strip())
        if _is_local_url(value):
            return True
        return str(parsed.scheme or "").strip().lower() == "https"
    except Exception:
        return False


def _resolve_remote_auth_base() -> str:
    cfg = _load_local_config()
    candidates = [
        cfg.get("remote_api_base_url", ""),
        cfg.get("website_url", ""),
        cfg.get("remote_site_url", ""),
        os.getenv("REMOTE_SYNC_BASE_URL", ""),
        os.getenv("USER_REMOTE_BASE_URL", ""),
        os.getenv("RYUREX_REMOTE_BASE_URL", ""),
        os.getenv("RYUREX_PUBLIC_SITE_URL", ""),
        DEFAULT_REMOTE_AUTH_BASE,
    ]
    for raw in candidates:
        base = str(raw or "").strip().rstrip("/")
        if not base:
            continue
        if _is_local_url(base):
            return base
        if not _is_secure_remote_auth_base(base):
            logger.warning("Ignoring insecure non-local remote auth base: %s", base)
            continue
        return base
    return DEFAULT_REMOTE_AUTH_BASE


def _persist_api_key_login(api_key: str, remote_base: str, auth_payload: Dict[str, Any]) -> None:
    cfg = _load_local_config()
    previous = dict(cfg)
    prior_cache = _load_auth_cache()
    display_name = str(auth_payload.get("user", "") or auth_payload.get("display_name", "") or prior_cache.get("display_name", "")).strip()
    user_scope = str(auth_payload.get("user_scope", "") or prior_cache.get("user_scope", "")).strip()
    key_id = str(auth_payload.get("key_id", "") or prior_cache.get("key_id", "")).strip()
    connection_id = str(auth_payload.get("connection_id", "") or prior_cache.get("connection_id", "")).strip()
    cfg["user_api_key"] = str(api_key or "").strip()
    cfg["api_connection_enabled"] = True
    if remote_base:
        cfg["remote_api_base_url"] = remote_base
        try:
            from app.backend.remote_base import infer_mode as _infer_mode, mode_from_config as _mode_from_config
        except ImportError:
            from remote_base import infer_mode as _infer_mode, mode_from_config as _mode_from_config  # type: ignore
        if _infer_mode(remote_base) != _mode_from_config(previous):
            cfg["vps_sync_answered"] = ""  # another server: the app asks which data to keep before it syncs
        cfg["remote_base_mode"] = _infer_mode(remote_base)
        existing_site = str(cfg.get("remote_site_url", "") or "").strip()
        if not existing_site or _is_local_url(existing_site):
            cfg["remote_site_url"] = remote_base
    _save_local_config(cfg)
    _write_auth_cache(
        {
            "auth_success": True,
            "authenticated_at": int(time.time()),
            "auth_mode": "api_key",
            "api_key_fingerprint": _api_key_fingerprint(api_key),
            "remote_base": remote_base,
            "display_name": display_name,
            "user_scope": user_scope,
            "key_id": key_id,
            "connection_id": connection_id,
        }
    )
    _bridge_auth_to_head(
        {
            "auth_success": True,
            "authenticated_at": int(time.time()),
            "auth_mode": "api_key",
            "display_name": display_name,
            "user_scope": user_scope,
            "key_id": key_id,
        },
        api_key,
    )


def _validate_api_key(api_key: str, remote_base: str) -> tuple[bool, Dict[str, Any], str]:
    key = str(api_key or "").strip()
    base = str(remote_base or "").strip().rstrip("/")
    if not key:
        return False, {}, "API key required."
    if not base:
        return False, {}, "Remote auth URL missing."
    if not _is_secure_remote_auth_base(base):
        return False, {}, "HTTPS is required for non-local remote auth URLs."

    headers = {"Authorization": f"Bearer {key}"}
    payload = {"api_key": key}
    try:
        response = requests.post(f"{base}/api/v1/auth/key-login", json=payload, headers=headers, timeout=20)
        if response.status_code == 401:
            return False, {}, "API key required."
        if response.status_code == 403:
            return False, {}, "Invalid API key. Use !apikey in Discord to generate a fresh key."
        response.raise_for_status()
        data = response.json() if response.content else {}
        if not isinstance(data, dict) or not bool(data.get("authenticated", False)):
            return False, {}, "Remote server rejected the API key."
        return True, data, ""
    except requests.RequestException as exc:
        return False, {}, f"Could not reach {base}. {exc}"
    except Exception as exc:
        return False, {}, f"API key validation failed. {exc}"


def _show_api_key_gate(prefill_key: str = "", initial_status: str = "") -> bool:
    remote_base = _resolve_remote_auth_base()
    root = tk.Tk()
    root.title("RYUREX Ultimate Flipper - API Key Login")
    root.geometry("560x460")
    root.configure(bg="#2b2d31")
    root.resizable(False, False)

    try:
        icon_path = os.path.join(bundle_root(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "assets", "favicon.ico")
        if os.path.exists(icon_path):
            root.iconbitmap(icon_path)
    except Exception as exc:
        logger.warning("Failed setting auth API gate window icon: %s", exc)

    root.update_idletasks()
    width = root.winfo_width()
    frm_width = root.winfo_rootx() - root.winfo_x()
    win_width = width + 2 * frm_width
    height = root.winfo_height()
    titlebar_height = root.winfo_rooty() - root.winfo_y()
    win_height = height + titlebar_height + frm_width
    x = root.winfo_screenwidth() // 2 - win_width // 2
    y = root.winfo_screenheight() // 2 - win_height // 2
    root.geometry(f'{width}x{height}+{x}+{y}')

    tk.Label(
        root,
        text="Login now uses your Discord-issued API key.",
        bg="#2b2d31",
        fg="white",
        font=("Arial", 12, "bold"),
        wraplength=480,
        justify="center",
    ).pack(pady=(22, 10))

    tk.Label(
        root,
        text=(
            "Step 1: Join the official Discord.\n"
            "Step 2: Run !apikey in the server or bot DM.\n"
            "Step 3: Paste that key here to unlock the app."
        ),
        bg="#2b2d31",
        fg="#cfd3da",
        font=("Arial", 10),
        wraplength=480,
        justify="center",
    ).pack(pady=(0, 14))

    key_frame = tk.Frame(root, bg="#2b2d31")
    key_frame.pack(fill="x", padx=28, pady=(0, 10))
    tk.Label(key_frame, text="API Key", bg="#2b2d31", fg="white", font=("Arial", 10, "bold")).pack(anchor="w")
    key_var = tk.StringVar(value=str(prefill_key or "").strip())
    show_var = tk.BooleanVar(value=False)
    entry = tk.Entry(key_frame, textvariable=key_var, show="*", font=("Consolas", 10), bg="#202225", fg="white", insertbackground="white")
    entry.pack(fill="x", pady=(6, 6), ipady=7)

    def _toggle_show() -> None:
        entry.config(show="" if show_var.get() else "*")

    tk.Checkbutton(
        key_frame,
        text="Show key",
        variable=show_var,
        command=_toggle_show,
        bg="#2b2d31",
        fg="#cfd3da",
        selectcolor="#2b2d31",
        activebackground="#2b2d31",
        activeforeground="#cfd3da",
    ).pack(anchor="w")

    status_var = tk.StringVar(value=str(initial_status or "Paste your key to continue."))
    status_label = tk.Label(root, textvariable=status_var, bg="#2b2d31", fg="#9ecbff", wraplength=490, justify="center")
    status_label.pack(pady=(6, 14))

    button_row = tk.Frame(root, bg="#2b2d31")
    button_row.pack(pady=(4, 8))

    def _open_invite() -> None:
        webbrowser.open(DISCORD_INVITE_URL)

    def _set_busy(is_busy: bool) -> None:
        login_btn.config(state=tk.DISABLED if is_busy else tk.NORMAL)
        join_btn.config(state=tk.DISABLED if is_busy else tk.NORMAL)
        close_btn.config(state=tk.DISABLED if is_busy else tk.NORMAL)

    auth_ok = False

    def _attempt_login() -> None:
        key = key_var.get().strip()
        if not key:
            status_var.set("Paste the API key you received from !apikey.")
            status_label.config(fg="#ffb4b4")
            return

        _set_busy(True)
        status_var.set(f"Validating key against {remote_base} ...")
        status_label.config(fg="#9ecbff")

        def _worker() -> None:
            nonlocal auth_ok
            ok, payload, message = _validate_api_key(key, remote_base)
            if ok:
                _persist_api_key_login(key, remote_base, payload)
                auth_ok = True
                root.after(0, lambda: status_var.set(f"Login success. Welcome {str(payload.get('user', '') or 'flipper')}."))
                root.after(0, lambda: status_label.config(fg="#8be28b"))
                root.after(250, root.destroy)
                return
            root.after(0, lambda: status_var.set(message or "Login failed."))
            root.after(0, lambda: status_label.config(fg="#ffb4b4"))
            root.after(0, lambda: _set_busy(False))

        threading.Thread(target=_worker, daemon=True).start()

    join_btn = tk.Button(
        button_row,
        text="Join Discord",
        bg="#5865F2",
        fg="white",
        font=("Arial", 10, "bold"),
        relief=tk.FLAT,
        command=_open_invite,
        padx=10,
        pady=5,
    )
    join_btn.pack(side="left", padx=6)

    login_btn = tk.Button(
        button_row,
        text="Login with API Key",
        bg="#3ba55c",
        fg="white",
        font=("Arial", 10, "bold"),
        relief=tk.FLAT,
        command=_attempt_login,
        padx=10,
        pady=5,
    )
    login_btn.pack(side="left", padx=6)

    close_btn = tk.Button(
        button_row,
        text="Close App",
        bg="#3b3f45",
        fg="white",
        font=("Arial", 10, "bold"),
        relief=tk.FLAT,
        command=root.destroy,
        padx=10,
        pady=5,
    )
    close_btn.pack(side="left", padx=6)

    tk.Label(
        root,
        text=f"Remote validation server: {remote_base}",
        bg="#2b2d31",
        fg="#8e949d",
        font=("Arial", 9),
        wraplength=500,
        justify="center",
    ).pack(pady=(10, 0))

    entry.focus_set()
    entry.bind("<Return>", lambda _event: _attempt_login())
    root.protocol("WM_DELETE_WINDOW", root.destroy)
    root.mainloop()
    return auth_ok


def require_discord_auth() -> bool:
    """
    Require the user to paste their API key (from !apikey in the Discord) before startup.
    API-key login is the only login; there is no Discord OAuth flow.
    """
    cfg = _load_local_config()
    remote_base = _resolve_remote_auth_base()
    saved_key = str(cfg.get("user_api_key", "") or os.getenv("USER_API_KEY", "") or os.getenv("RYUREX_API_KEY", "")).strip()
    if saved_key:
        if _has_valid_api_key_cache(saved_key):
            _persist_api_key_login(saved_key, remote_base, _load_auth_cache())
            _bridge_auth_to_head(_load_auth_cache(), saved_key)
            print("Using cached API-key verification.")
            return True
        ok, payload, message = _validate_api_key(saved_key, remote_base)
        if ok:
            _persist_api_key_login(saved_key, remote_base, payload)
            print("Using saved API key.")
            return True
        print(f"Saved API key rejected. {message}")
        return _show_api_key_gate(saved_key, message)

    print("No saved API key found. Showing API-key login gate.")
    return _show_api_key_gate("", "Join Discord, run !apikey, then paste the key here.")
