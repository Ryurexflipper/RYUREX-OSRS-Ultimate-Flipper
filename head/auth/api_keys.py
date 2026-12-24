"""Per-user API key registry access for head.

head's public login (`/api/v1/auth/login`) must accept ANY key the Discord bot
issued — not a single shared operator key — and resolve it to a stable per-user
identity. This module reads the SAME registry the bot writes and the engine
reads (`api_access_keys.json` / the GUI `ryurex_flipper_config.json`), maps a
presented key to its owner label (e.g. ``discord_<id>``), and derives a stable
``user_scope`` from that owner so a user keeps their data across key rotation.

The registry is read fresh on each lookup so newly issued keys work without a
head restart. Set ``RYUREX_API_KEYS_PATH`` (os.pathsep-separated) to point head
at the exact registry file(s); when set it OVERRIDES the default search paths
(this also keeps tests hermetic).
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from head.auth import key_hash
from head.paths import GUI_ROOT

_DISCORD_LABEL_RE = re.compile(r"^discord[_:](\d+)$", re.IGNORECASE)


def _candidate_registry_paths() -> list[Path]:
    """Files to read the ``api_access_keys`` map from, in priority order.

    ``RYUREX_API_KEYS_PATH`` (os.pathsep-separated), when set, fully replaces the
    defaults. Otherwise fall back to the known GUI/engine locations.
    """
    env = str(os.getenv("RYUREX_API_KEYS_PATH", "")).strip()
    if env:
        return [Path(token.strip()) for token in env.split(os.pathsep) if token.strip()]
    return [
        GUI_ROOT / "config" / "ryurex_flipper_config.json",
        GUI_ROOT / "app" / "data" / "api_access_keys.json",
        GUI_ROOT / "data" / "api_access_keys.json",
        GUI_ROOT / "app" / "config" / "ryurex_flipper_config.json",
    ]


def _extract_key_map(payload: Any) -> dict[str, str]:
    """Pull a ``{label: stored key (hash or plain)}`` map out of a registry/config payload."""
    if not isinstance(payload, dict):
        return {}
    raw = payload.get("api_access_keys")
    if not isinstance(raw, dict):
        # Allow a bare ``{label: key}`` file too (all-string values).
        if payload and all(isinstance(value, str) for value in payload.values()):
            raw = payload
        else:
            return {}
    out: dict[str, str] = {}
    for label, key in raw.items():
        key_str = str(key or "").strip()
        if key_str:
            out[str(label or "key").strip()] = key_str
    return out


def load_api_key_registry() -> dict[str, str]:
    """Return the merged ``{label: stored key}`` registry across all known files.

    First file that defines a label wins; unreadable/malformed files are skipped.
    """
    merged: dict[str, str] = {}
    for path in _candidate_registry_paths():
        try:
            if not path.is_file():
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        for label, key in _extract_key_map(data).items():
            merged.setdefault(label, key)
    return merged


def resolve_api_key_owner(api_key: str) -> str | None:
    """Constant-time match a presented key against the registry.

    Returns the owner label (e.g. ``discord_<id>``) or ``None`` if unknown. All
    entries are compared (no early return) to limit the timing signal.
    """
    supplied = str(api_key or "").strip()
    if not supplied:
        return None
    matched: str | None = None
    for label, key in load_api_key_registry().items():
        # `key` is the stored form: a hash, or a plain key until the registry is migrated.
        if key_hash.matches(supplied, key):
            matched = label
    return matched


def user_scope_from_owner(label: str) -> str:
    """Map an owner label to a stable per-user ``user_scope``.

    ``discord_<id>`` / ``discord:<id>`` → ``user:discord:<id>`` (tied to the
    Discord identity, so it survives key rotation). Any other label →
    ``user:<sanitized-label>``.
    """
    text = str(label or "").strip()
    match = _DISCORD_LABEL_RE.match(text)
    if match:
        return f"user:discord:{match.group(1)}"
    safe = re.sub(r"[^A-Za-z0-9._:-]", "-", text)[:64].strip("-")
    return f"user:{safe or 'unknown'}"
