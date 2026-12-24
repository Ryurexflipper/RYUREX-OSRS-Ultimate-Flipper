"""Local API key for the engine that runs on this PC (never the VPS).

The desktop app starts a local engine on http://127.0.0.1:3420. The RuneLite plugin and the local website need an API
key to talk to it. This module makes one:

1. Generate a random key.
2. Store ONLY its SHA-256 hash in the local engine registry ``gui/data/api_access_keys.json`` under the label
   ``discord_localdev`` (the folder is git-ignored; an existing file is backed up to ``.json.bak`` first). The engine
   reads this file on every request, so a new key works at once without a restart.
3. Save the raw key outside the repo, in ``~/.ryurex/local-api-key``, so the app can show and copy it again.

Making a key again replaces the old one. ``register_with_engine`` also sends the key's hash (never the key) to the
engine on 127.0.0.1:3420, so a Docker engine that cannot read this file accepts the key too. Nothing else here talks
to the network.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import socket
from pathlib import Path
from typing import List, Optional

from app.backend.srv import key_hash
from app.backend.srv.atomic_io import atomic_write_json
from app.backend.runtime_paths import writable_root

LABEL = "discord_localdev"
LOCAL_PORT = 3420

GUI_DIR = writable_root(Path(__file__).resolve().parents[2])  # .../apps/ryurex-v3/gui (next to the exe when frozen)
DEFAULT_REGISTRY = GUI_DIR / "data" / "api_access_keys.json"


# Key file written by the old runelite-plugin/tools/make_local_dev_key.py; still read so an existing key keeps working.
LEGACY_KEY_FILE = Path.home() / ".ryurex" / "dev-key"


def default_key_file() -> Path:
    override = os.environ.get("RYUREX_LOCAL_KEY_FILE", "").strip()
    if override:
        return Path(override)
    return Path.home() / ".ryurex" / "local-api-key"


def read_key(key_file: Optional[Path] = None) -> str:
    """The saved local key, or "" when none was made yet."""
    paths = [Path(key_file)] if key_file else [default_key_file(), LEGACY_KEY_FILE]
    for path in paths:
        try:
            key = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if key:
            return key
    return ""


def make_key(registry: Optional[Path] = None, key_file: Optional[Path] = None) -> str:
    """Create (or replace) the local key, register its hash with the local engine and return the raw key."""
    reg = Path(registry) if registry else DEFAULT_REGISTRY
    kf = Path(key_file) if key_file else default_key_file()
    data: dict = {}
    if reg.exists():
        data = json.loads(reg.read_text(encoding="utf-8") or "{}")
        if not isinstance(data, dict):
            raise ValueError(f"{reg} is not a JSON object; refusing to overwrite it")
        keys = data.get("api_access_keys", {})
        if not isinstance(keys, dict):
            raise ValueError(f"{reg} has a malformed api_access_keys; refusing to overwrite it")
        shutil.copy2(reg, reg.with_suffix(".json.bak"))
    raw = secrets.token_urlsafe(48)
    data.setdefault("api_access_keys", {})[LABEL] = key_hash.hash_key(raw)
    data["api_access_enabled"] = True
    reg.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(reg, data, mode=0o600, indent=2)
    kf.parent.mkdir(parents=True, exist_ok=True)
    kf.write_text(raw + "\n", encoding="utf-8")
    try:
        os.chmod(kf, 0o600)
    except OSError:
        pass
    return raw


def register_with_engine(raw_key: str, base_url: str = f"http://127.0.0.1:{LOCAL_PORT}", timeout: float = 4.0) -> bool:
    """Tell the local engine about the key, so it also works when the engine runs in Docker (which cannot read this
    app's files). Sends only the key's hash, only to this PC. Returns True when the engine saved it; never raises."""
    import urllib.request

    key = str(raw_key or "").strip()
    if not key:
        return False
    body = json.dumps({"key_hash": key_hash.hash_key(key)}).encode("utf-8")
    req = urllib.request.Request(
        base_url.rstrip("/") + "/api/v1/local/local-key/register",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False


def lan_ip() -> str:
    """This PC's address on the home network, or "" if there is none. Sends no packets (UDP connect only)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        ip = sock.getsockname()[0]
    except OSError:
        ip = ""
    finally:
        sock.close()
    return "" if ip.startswith("127.") else ip


def connector_urls(port: int = LOCAL_PORT) -> List[str]:
    """Connector URLs for the plugin: this PC first, then the LAN address for RuneLite on another PC."""
    urls = [f"http://127.0.0.1:{port}"]
    ip = lan_ip()
    if ip:
        urls.append(f"http://{ip}:{port}")
    return urls
