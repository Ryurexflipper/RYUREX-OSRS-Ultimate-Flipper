from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from typing import Any


def _chmod_owner_only(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:
        return


def default_session() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "provider": "discord",
        "issued_at": 0,
        "expires_at": 0,
        "unlocked": False,
        "user_id": "",
        "display_name": "",
        "user_scope": "",
        "auth_mode": "api_key",
        "last_success_at": 0,
        "last_failure_at": 0,
        "last_failure_reason": "",
    }


def default_remote() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "has_api_key": False,
        "api_key_ref": "local",
        "remote_connected": False,
        "last_success_at": 0,
        "last_failure_at": 0,
        "last_failure_reason": "",
        "last_validated_at": 0,
        "base_url_choice": "vps",
        "base_url_custom": "",
    }


def _load_json_dict(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    return data


def _merge_known_keys(defaults: dict[str, Any], raw: dict[str, Any] | None) -> dict[str, Any]:
    merged = defaults.copy()
    if not raw:
        return merged
    for key in merged:
        if key in raw:
            merged[key] = raw.get(key)
    return merged


def load_session(path: Path) -> tuple[dict[str, Any], bool]:
    raw = _load_json_dict(path)
    if raw is not None:
        return _merge_known_keys(default_session(), raw), True
    if path.is_file():
        data = default_session()
        data["last_failure_at"] = int(time.time())
        data["last_failure_reason"] = "corrupt canonical session"
        return data, True
    return default_session(), False


def load_remote(path: Path) -> tuple[dict[str, Any], bool]:
    raw = _load_json_dict(path)
    if raw is not None:
        return _merge_known_keys(default_remote(), raw), True
    if path.is_file():
        data = default_remote()
        data["last_failure_at"] = int(time.time())
        data["last_failure_reason"] = "corrupt canonical remote metadata"
        return data, True
    return default_remote(), False


def _replace_with_retry(tmp_path: Path, path: Path, attempts: int = 12, delay: float = 0.08) -> None:
    """Atomically move ``tmp_path`` over ``path``.

    ``os.replace`` is atomic and overwrites the destination, but on Windows it
    raises ``PermissionError`` (WinError 5 / 32) when another process briefly
    holds the destination open — e.g. a concurrent reader of remote.json during
    remote validation, or an antivirus/indexer scan of the freshly written tmp
    file. Those locks are transient, so retry with a short backoff before giving
    up. We deliberately do NOT fall back to unlink-then-rename: unlinking a file
    another process has open also fails on Windows (WinError 32) and risks losing
    the existing file.
    """
    for attempt in range(1, attempts + 1):
        try:
            os.replace(tmp_path, path)
            return
        except PermissionError:
            if attempt == attempts:
                raise
            time.sleep(delay)


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / f".{path.name}.{uuid.uuid4().hex}.tmp"
    payload = json.dumps(data, indent=2, sort_keys=True)
    try:
        tmp_path.write_text(payload, encoding="utf-8")
        _chmod_owner_only(tmp_path)
        _replace_with_retry(tmp_path, path)
        _chmod_owner_only(path)
    except Exception:
        try:
            tmp_path.unlink()
        except FileNotFoundError:
            pass
        raise


def write_secret(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / f".{path.name}.{uuid.uuid4().hex}.tmp"
    try:
        tmp_path.write_text(value, encoding="utf-8")
        _chmod_owner_only(tmp_path)
        _replace_with_retry(tmp_path, path)
        _chmod_owner_only(path)
    except Exception:
        try:
            tmp_path.unlink()
        except FileNotFoundError:
            pass
        raise


def remove_file(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        return
