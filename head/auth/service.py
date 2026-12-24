from __future__ import annotations

import json
import ipaddress
import os
import socket
import ssl
import time
import urllib.request
import urllib.error
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from head.auth.legacy import build_legacy_session_mirror, load_legacy_session
from head.auth.store import (
    _replace_with_retry,
    default_remote,
    default_session,
    load_remote,
    load_session,
    remove_file,
    write_json,
    write_secret,
)
from head.paths import (
    AUTH_LEGACY_DISCORD_SESSION_PATH,
    AUTH_REMOTE_PATH,
    AUTH_REMOTE_SECRET_PATH,
    AUTH_STATE_PATH,
    GUI_LEGACY_DISCORD_SESSION_PATH,
    GUI_ROOT,
)

# Session TTL — operator must re-auth after this many seconds.
# Override with RYUREX_HEAD_SESSION_TTL_SECONDS (e.g. set to 0 to disable expiry).
_DEFAULT_SESSION_TTL_SECONDS = 24 * 60 * 60
# The one public host a desktop install may validate its API key against when nothing is configured.
_DEFAULT_REMOTE_VALIDATE_HOSTS = frozenset({"ryurexflipper.bond"})


def _session_ttl_seconds() -> int:
    raw = str(os.getenv("RYUREX_HEAD_SESSION_TTL_SECONDS", "")).strip()
    if not raw:
        return _DEFAULT_SESSION_TTL_SECONDS
    try:
        value = int(raw)
    except ValueError:
        return _DEFAULT_SESSION_TTL_SECONDS
    return max(value, 0)


def tls_context() -> ssl.SSLContext | None:
    """TLS context that trusts the certifi CA bundle, or None to use Python's default.

    Python on Windows reads the system store, which can still carry an expired Let's Encrypt cross-signed root;
    with OpenSSL 1.1.1 that fails verification of ryurexflipper.bond ("certificate has expired") although the
    served chain is valid. certifi has the current roots, so prefer it whenever it is installed.
    """
    try:
        import certifi
    except ImportError:
        return None
    try:
        return ssl.create_default_context(cafile=certifi.where())
    except (OSError, ssl.SSLError):
        return None


@dataclass(frozen=True)
class AuthPaths:
    session_path: Path = AUTH_STATE_PATH
    remote_path: Path = AUTH_REMOTE_PATH
    remote_secret_path: Path = AUTH_REMOTE_SECRET_PATH
    legacy_session_path: Path = AUTH_LEGACY_DISCORD_SESSION_PATH
    gui_legacy_session_path: Path = GUI_LEGACY_DISCORD_SESSION_PATH


class AuthService:
    def __init__(self, paths: AuthPaths | None = None, *, gui_config_path: Path | None = None) -> None:
        self.paths = paths or AuthPaths()
        # When set, a key the user connects in the dashboard is mirrored into the desktop app's settings (the
        # app's own sync jobs read their key from there). Only the real head process passes it; tests do not.
        self.gui_config_path = gui_config_path

    def _now(self) -> int:
        return int(time.time())

    def _write_session(self, session: dict[str, Any], *, mirror_legacy: bool = True) -> None:
        write_json(self.paths.session_path, session)
        if mirror_legacy:
            write_json(self.paths.legacy_session_path, build_legacy_session_mirror(session))

    def _load_local(self) -> tuple[dict[str, Any], str]:
        session, has_canonical = load_session(self.paths.session_path)
        session_is_corrupt = bool(session.get("last_failure_reason") == "corrupt canonical session")
        if has_canonical and not session_is_corrupt:
            return session, "canonical"

        legacy_failure = session.get("last_failure_reason") if session_is_corrupt else ""
        for legacy_path in (self.paths.legacy_session_path, self.paths.gui_legacy_session_path):
            legacy_session, _legacy_exists, legacy_error = load_legacy_session(legacy_path)
            if legacy_session is not None:
                if legacy_failure:
                    legacy_session["last_failure_at"] = session.get("last_failure_at", 0)
                    legacy_session["last_failure_reason"] = legacy_failure
                self._write_session(legacy_session)
                return legacy_session, "legacy-shim"
            if legacy_error:
                legacy_failure = legacy_error

        if legacy_failure:
            session = default_session()
            session["last_failure_at"] = self._now()
            session["last_failure_reason"] = legacy_failure
        return session, "missing"

    def _load_remote(self) -> tuple[dict[str, Any], str]:
        remote, has_canonical = load_remote(self.paths.remote_path)
        if self.paths.remote_secret_path.is_file():
            remote["has_api_key"] = True
            remote["api_key_ref"] = str(remote.get("api_key_ref") or "local")
        return remote, "canonical" if has_canonical else "missing"

    def get_state(self) -> dict[str, Any]:
        local, local_source = self._load_local()
        remote, remote_source = self._load_remote()
        return {
            "local": local,
            "remote": remote,
            "source": {
                "session": local_source,
                "remote": remote_source,
            },
        }

    def get_presence(self) -> dict[str, Any]:
        state = self.get_state()
        local = state.get("local") or {}
        remote = state.get("remote") or {}
        return {
            "local": {
                "unlocked": bool(local.get("unlocked")),
                "display_name": str(local.get("display_name") or ""),
                "user_scope": str(local.get("user_scope") or ""),
                "auth_mode": str(local.get("auth_mode") or "api_key"),
                "last_success_at": int(local.get("last_success_at") or 0),
                "last_failure_at": int(local.get("last_failure_at") or 0),
                "last_failure_reason": str(local.get("last_failure_reason") or ""),
            },
            "remote": {
                "has_api_key": bool(remote.get("has_api_key")),
                "api_key_ref": str(remote.get("api_key_ref") or "local"),
                "api_key_masked": self._masked_api_key() if bool(remote.get("has_api_key")) else "",
                "remote_connected": bool(remote.get("remote_connected")),
                "last_validated_at": int(remote.get("last_validated_at") or 0),
                "last_success_at": int(remote.get("last_success_at") or 0),
                "last_failure_at": int(remote.get("last_failure_at") or 0),
                "last_failure_reason": str(remote.get("last_failure_reason") or ""),
                "base_url_choice": self.get_base_url_choice(),
                "base_url": self._current_base_url(remote),
                "base_url_custom": str(remote.get("base_url_custom") or ""),
            },
            "source": state.get("source") or {},
        }

    def unlock(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        session, local_source = self._load_local()
        if local_source == "missing":
            raise ValueError("existing local auth state is required before unlock")

        # Always refresh user_scope/display_name from the GUI legacy shim when
        # available — prevents stale test/QA data from persisting after re-auth.
        gui_shim, _exists, _err = load_legacy_session(self.paths.gui_legacy_session_path)
        if gui_shim is not None:
            gui_scope = str(gui_shim.get("user_scope") or "").strip()
            gui_name = str(gui_shim.get("display_name") or "").strip()
            if gui_scope:
                session["user_scope"] = gui_scope
            if gui_name:
                session["display_name"] = gui_name

        session["schema_version"] = 1
        session["unlocked"] = True
        if session["unlocked"] and not int(session.get("issued_at") or 0):
            session["issued_at"] = self._now()
        session["last_success_at"] = self._now()
        session["last_failure_at"] = 0
        session["last_failure_reason"] = ""
        self._write_session(session)
        return self.get_state()

    def unlock_with_verified_key(
        self,
        api_key: str,
        *,
        user_scope: str,
        display_name: str = "",
        auth_mode: str = "api_key",
    ) -> dict[str, Any]:
        """Unlock the local session for a key the caller has ALREADY verified (never call with an unchecked key).

        Builds the session from the verified identity. The key is not stored as the VPS connection; the user
        connects in VPS Settings. The key is never logged.
        """
        key = str(api_key or "").strip()
        scope = str(user_scope or "").strip()
        if not key or not scope:
            raise ValueError("a verified api_key and user_scope are required")
        now = self._now()
        session, _ = self._load_local()
        session["schema_version"] = 1
        session["unlocked"] = True
        session["user_scope"] = scope
        session["display_name"] = str(display_name or "").strip() or session.get("display_name") or ""
        session["auth_mode"] = str(auth_mode or "api_key")
        session["issued_at"] = now
        session["last_success_at"] = now
        session["last_failure_at"] = 0
        session["last_failure_reason"] = ""
        self._write_session(session)
        # The VPS connection is NOT set up here: VPS Settings stays empty until the user presses Connect there
        # (owner decision 2026-12-21). Signing in to the desktop app only unlocks the local session.
        return self.get_state()

    def verify_key_remote(self, api_key: str) -> dict[str, Any] | None:
        """Verify a key the way the desktop app does: POST it to the configured remote auth base.

        Returns the validation payload on success, ``None`` on any rejection or failure. Only the allowlisted
        https host is contacted. The key is never logged.
        """
        key = str(api_key or "").strip()
        if not key:
            return None
        base_url = (self._resolve_vps_base_url() or "").strip() or "https://ryurexflipper.bond"
        ok, _err = self._validate_remote_base_url(base_url)
        if not ok:
            return None
        try:
            req = urllib.request.Request(
                base_url.rstrip("/") + "/api/v1/auth/key-login",
                data=json.dumps({"api_key": key}).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {key}",
                    "User-Agent": "ryurex-head/1.0",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=20, context=tls_context()) as resp:
                if resp.status != 200:
                    return None
                body = json.loads(resp.read() or b"{}")
        except Exception:
            return None
        if not isinstance(body, dict) or body.get("authenticated") is not True:
            return None
        return body

    def remote_connect(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        local, _ = self._load_local()
        if not bool(local.get("unlocked")):
            raise ValueError("local auth must be unlocked before remote connect")
        api_key = str(payload.get("api_key") or "").strip()
        if not api_key and payload.get("from_gui"):
            # The desktop GUI already holds the key the user got from the Discord bot. Read it here, server side,
            # so it never has to travel through the browser (the hint endpoint deliberately never echoes it).
            api_key = self._read_gui_config_key()
            if not api_key:
                # A key the desktop app sent at login (verified, stored by unlock) lives in the secret file.
                try:
                    if self.paths.remote_secret_path.is_file():
                        api_key = self.paths.remote_secret_path.read_text(encoding="utf-8").strip()
                except OSError:
                    api_key = ""
            if not api_key:
                raise ValueError("no API key is enabled in the desktop app settings")
        if not api_key:
            raise ValueError("api_key is required")

        remote, _ = load_remote(self.paths.remote_path)
        now = self._now()
        write_secret(self.paths.remote_secret_path, api_key)
        if not payload.get("from_gui"):
            self._mirror_key_to_gui_config(api_key)
        remote["schema_version"] = 1
        remote["has_api_key"] = True
        remote["api_key_ref"] = str(payload.get("api_key_ref") or remote.get("api_key_ref") or "local")
        remote["remote_connected"] = False
        remote["last_success_at"] = now
        remote["last_failure_at"] = 0
        remote["last_failure_reason"] = ""
        remote["last_validated_at"] = 0
        write_json(self.paths.remote_path, remote)
        return self.get_state()

    def remote_disconnect(self) -> dict[str, Any]:
        # Forget the key as well, not just the connected flag: the presence view treats a stored secret as
        # "configured", so leaving it behind made Disconnect look like it did nothing.
        remote, _ = load_remote(self.paths.remote_path)
        remote["schema_version"] = 1
        remote["has_api_key"] = False
        remote["api_key_ref"] = ""
        remote["remote_connected"] = False
        remote["last_validated_at"] = 0
        remote["last_failure_at"] = 0
        remote["last_failure_reason"] = ""
        write_json(self.paths.remote_path, remote)
        remove_file(self.paths.remote_secret_path)
        return self.get_state()

    def _allowed_remote_validate_hosts(self) -> frozenset[str]:
        configured = str(os.getenv("RYUREX_HEAD_ALLOWED_REMOTE_VALIDATE_HOSTS", "")).strip()
        if configured:
            return frozenset(token.strip().lower() for token in configured.split(",") if token.strip())
        public_hosts = frozenset(
            token.strip().lower()
            for token in str(os.getenv("RYUREX_HEAD_ALLOWED_PUBLIC_HOSTS", "")).split(",")
            if token.strip()
        )
        # A desktop install sets neither variable. Without a default the allowlist was empty, so validation
        # failed before it sent anything and the dashboard showed "VPS disconnected" forever.
        return public_hosts or _DEFAULT_REMOTE_VALIDATE_HOSTS

    def _validate_remote_base_url(self, base_url: str) -> tuple[bool, str]:
        parsed = urlparse(base_url)
        if parsed.scheme.lower() != "https":
            return False, "remote validation requires https"

        hostname = str(parsed.hostname or "").strip().lower()
        if not hostname:
            return False, "remote validation requires a hostname"

        allowed_hosts = self._allowed_remote_validate_hosts()
        if not allowed_hosts:
            return False, "remote validation allowlist is empty"
        if hostname not in allowed_hosts:
            return False, f"remote validation host '{hostname}' is not allowlisted"

        try:
            port = int(parsed.port or 443)
        except ValueError:
            return False, "remote validation URL uses an invalid port"

        try:
            addrinfos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
        except OSError as exc:
            return False, f"remote validation host resolution failed: {exc}"

        for addrinfo in addrinfos:
            sockaddr = addrinfo[4]
            ip_text = str(sockaddr[0] or "").strip()
            if not ip_text:
                continue
            try:
                ip = ipaddress.ip_address(ip_text)
            except ValueError:
                continue
            if (
                ip.is_private
                or ip.is_loopback
                or ip.is_link_local
                or ip.is_reserved
                or ip.is_multicast
                or ip.is_unspecified
            ):
                return False, f"remote validation target resolves to a non-public address ({ip_text})"

        return True, ""

    def validate_remote(self) -> dict[str, Any]:
        """Ping the VPS using the stored API key and update remote_connected.

        Reads the remote_api_base_url from the GUI config as the target URL.
        Falls back to the remote.json api_key_ref if GUI config is absent.
        Sets remote_connected=True on HTTP 2xx, False on any failure.
        Never raises — failure is recorded in last_failure_reason.
        """
        remote, _ = load_remote(self.paths.remote_path)
        now = self._now()

        if not self.paths.remote_secret_path.is_file():
            remote["remote_connected"] = False
            remote["last_failure_at"] = now
            remote["last_failure_reason"] = "no api key stored"
            write_json(self.paths.remote_path, remote)
            return self.get_state()

        api_key = self.paths.remote_secret_path.read_text(encoding="utf-8").strip()
        if not api_key:
            remote["remote_connected"] = False
            remote["last_failure_at"] = now
            remote["last_failure_reason"] = "stored api key is empty"
            write_json(self.paths.remote_path, remote)
            return self.get_state()

        # Resolve the VPS base URL from GUI config (canonical source)
        base_url = self._resolve_vps_base_url()
        if not base_url:
            remote["remote_connected"] = False
            remote["last_failure_at"] = now
            remote["last_failure_reason"] = "Local base URL selected - choose VPS to connect"
            remote["last_validated_at"] = now
            write_json(self.paths.remote_path, remote)
            return self.get_state()

        base_url_ok, base_url_error = self._validate_remote_base_url(base_url)
        if not base_url_ok:
            remote["remote_connected"] = False
            remote["last_failure_at"] = now
            remote["last_failure_reason"] = base_url_error
            remote["last_validated_at"] = now
            write_json(self.paths.remote_path, remote)
            return self.get_state()

        # The head's own login is the one check that accepts every key kind the site accepts (Discord-bot keys
        # from the engine registry and the operator key). The engine's data routes only know the registry, so
        # pinging one of those rejected a perfectly good operator key.
        login_url = base_url.rstrip("/") + "/_head/api/v1/auth/login"
        session_token = ""
        try:
            req = urllib.request.Request(
                login_url,
                data=json.dumps({"api_key": api_key}).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": "ryurex-head/1.0"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=8, context=tls_context()) as resp:
                status_code = resp.status
                try:
                    body = json.loads(resp.read() or b"{}")
                except (ValueError, TypeError):
                    body = {}
            if isinstance(body, dict):
                session_token = str(body.get("session_token") or "")
                if status_code == 200 and body.get("authenticated") is False:
                    status_code = 401
        except urllib.error.HTTPError as exc:
            status_code = exc.code
        except Exception as exc:
            remote["remote_connected"] = False
            remote["last_failure_at"] = now
            remote["last_failure_reason"] = f"ping failed: {exc}"
            remote["last_validated_at"] = now
            write_json(self.paths.remote_path, remote)
            return self.get_state()

        if session_token:
            self._best_effort_remote_logout(base_url, session_token)

        if 200 <= status_code < 300:
            remote["remote_connected"] = True
            remote["last_success_at"] = now
            remote["last_failure_at"] = 0
            remote["last_failure_reason"] = ""
        elif status_code in (401, 403):
            remote["remote_connected"] = False
            remote["last_failure_at"] = now
            remote["last_failure_reason"] = "VPS rejected the API key"
        else:
            remote["remote_connected"] = False
            remote["last_failure_at"] = now
            remote["last_failure_reason"] = f"VPS returned HTTP {status_code}"

        remote["last_validated_at"] = now
        write_json(self.paths.remote_path, remote)
        return self.get_state()

    def _best_effort_remote_logout(self, base_url: str, session_token: str) -> None:
        """Drop the throw-away session a validation login created, so checks do not pile up sessions on the VPS."""
        try:
            req = urllib.request.Request(
                base_url.rstrip("/") + "/_head/api/v1/auth/logout",
                data=b"{}",
                headers={
                    "Authorization": f"Bearer {session_token}",
                    "Content-Type": "application/json",
                    "User-Agent": "ryurex-head/1.0",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5, context=tls_context()):
                pass
        except Exception:
            pass

    def _mirror_key_to_gui_config(self, api_key: str) -> bool:
        """Write the connected key into the desktop app's API connection settings so the app and the dashboard use
        the same one. Returns whether the file changed. Never raises: the dashboard connection must not fail on it."""
        path = self.gui_config_path
        if path is None or not path.is_file():
            return False
        try:
            cfg = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(cfg, dict):
                return False
            before = json.dumps(cfg, sort_keys=True)
            cfg["user_api_key"] = api_key
            cfg["api_connection_enabled"] = True
            if not str(cfg.get("remote_api_base_url") or cfg.get("remote_site_url") or "").strip():
                cfg["remote_api_base_url"] = "https://ryurexflipper.bond"
            if json.dumps(cfg, sort_keys=True) == before:
                return False
            tmp = path.with_name(path.name + ".tmp")
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump(cfg, handle, indent=2)
            _replace_with_retry(tmp, path)
            return True
        except Exception:
            return False

    def _read_gui_config_key(self) -> str:
        """The API key saved in the desktop app settings (the old on/off flag is tolerated but no longer consulted)."""
        gui_config_path = GUI_ROOT / "config" / "ryurex_flipper_config.json"
        if not gui_config_path.is_file():
            return ""
        try:
            cfg = json.loads(gui_config_path.read_text(encoding="utf-8"))
        except Exception:
            return ""
        return str(cfg.get("user_api_key") or "").strip()

    def _masked_api_key(self) -> str:
        """``****abcd`` for the stored key (never the key itself), or an empty string when none is stored."""
        try:
            if not self.paths.remote_secret_path.is_file():
                return ""
            key = self.paths.remote_secret_path.read_text(encoding="utf-8").strip()
        except OSError:
            return ""
        if not key:
            return ""
        return "****" + key[-4:] if len(key) > 8 else "****"

    VPS_DEFAULT_BASE_URL = "https://ryurexflipper.bond"
    LOCAL_BASE_URL = "http://127.0.0.1:3420"

    def get_base_url_choice(self) -> str:
        """``vps`` (default), ``local`` or ``custom``: the base URL chosen in VPS Settings."""
        remote, _ = load_remote(self.paths.remote_path)
        value = str(remote.get("base_url_choice") or "").strip().lower()
        return value if value in ("local", "custom") else "vps"

    def set_base_url_choice(self, choice: str, custom_url: str = "") -> dict[str, Any]:
        """Persist the base URL choice. A custom URL must pass the same SSRF/allowlist check as any VPS target;
        the validator's message is raised as ``ValueError`` so callers can show it."""
        value = str(choice or "").strip().lower()
        if value not in ("vps", "local", "custom"):
            raise ValueError("base_url_choice must be 'vps', 'local' or 'custom'")
        remote, _ = load_remote(self.paths.remote_path)
        if value == "custom":
            url = str(custom_url or "").strip().rstrip("/")
            if not url:
                raise ValueError("enter a custom base URL")
            ok, error = self._validate_remote_base_url(url)
            if not ok:
                raise ValueError(error)
            remote["base_url_custom"] = url
        remote["base_url_choice"] = value
        remote["remote_connected"] = False
        remote["last_failure_reason"] = ""
        write_json(self.paths.remote_path, remote)
        return self.get_state()

    def _current_base_url(self, remote: dict[str, Any] | None = None) -> str:
        if remote is None:
            remote, _ = load_remote(self.paths.remote_path)
        choice = str(remote.get("base_url_choice") or "").strip().lower()
        if choice == "local":
            return self.LOCAL_BASE_URL
        if choice == "custom":
            return str(remote.get("base_url_custom") or "").strip().rstrip("/")
        return self.VPS_DEFAULT_BASE_URL

    def _resolve_vps_base_url(self) -> str:
        """The base URL chosen in VPS Settings (default https://ryurexflipper.bond; custom if typed).

        Returns an empty string when Local is chosen or Custom has no URL: the local engine is not a VPS, so there
        is nothing to connect to. Legacy ``remote_api_base_url`` values in the desktop config are not consulted.
        """
        remote, _ = load_remote(self.paths.remote_path)
        if str(remote.get("base_url_choice") or "").strip().lower() == "local":
            return ""
        return self._current_base_url(remote)

    def get_gui_config_key_hint(self) -> dict[str, Any]:
        """Return whether the GUI config has an API key configured, plus the base URL.

        Never echoes the raw key. Used by the web to pre-populate the VPS URL field
        and know whether to show 'key already configured in GUI'.
        """
        gui_config_path = GUI_ROOT / "config" / "ryurex_flipper_config.json"
        if not gui_config_path.is_file():
            return {"has_gui_key": False, "remote_base_url": "", "api_connection_enabled": False}
        try:
            cfg = json.loads(gui_config_path.read_text(encoding="utf-8"))
            raw_key = str(cfg.get("user_api_key") or "").strip()
            base_url = str(cfg.get("remote_api_base_url") or cfg.get("remote_site_url") or "").strip()
            enabled = bool(cfg.get("api_connection_enabled", False))
            return {
                "has_gui_key": bool(raw_key),
                "remote_base_url": base_url,
                "api_connection_enabled": enabled,
            }
        except Exception:
            return {"has_gui_key": False, "remote_base_url": "", "api_connection_enabled": False}

    def lock(self) -> dict[str, Any]:
        session, _ = self._load_local()
        session["unlocked"] = False
        session["last_success_at"] = self._now()
        session["last_failure_at"] = 0
        session["last_failure_reason"] = ""
        self._write_session(session)
        return self.get_state()

    def clear(self) -> dict[str, Any]:
        write_json(self.paths.session_path, default_session())
        write_json(self.paths.remote_path, default_remote())
        remove_file(self.paths.remote_secret_path)
        remove_file(self.paths.legacy_session_path)
        remove_file(self.paths.gui_legacy_session_path)
        return self.get_state()
