"""One-way storage for API keys.

The key registry used to hold every key in plain text, so anyone who could read the file (a backup, a leaked copy, a
mis-set permission) could use every account. It now holds a SHA-256 hash instead, written ``sha256:<64 hex>``. A presented
key is hashed and compared; the original cannot be recovered from the file.

Plain SHA-256 is enough here because the keys are long random strings (the bot issues 72 random bytes), not passwords a
person chose. Entries that are still plain text keep working, so the move can be done in steps; ``migrate_registry`` turns
them into hashes.

This file exists twice, in the engine (gui/app/backend/srv) and in the account service (head/auth). A test keeps the two
identical. Do not edit one without the other.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import tempfile
from typing import Callable

PREFIX = "sha256:"
_HEX = set("0123456789abcdef")


def hash_key(raw: str) -> str:
    """The stored form of a key."""
    return PREFIX + hashlib.sha256(str(raw).encode("utf-8", errors="ignore")).hexdigest()


def is_hashed(stored: str) -> bool:
    text = str(stored or "").strip()
    digest = text[len(PREFIX):]
    return text.startswith(PREFIX) and len(digest) == 64 and set(digest) <= _HEX


def matches(supplied: str, stored: str) -> bool:
    """True if the presented key is the one a registry entry stands for. Constant time; plain-text entries still work."""
    supplied = str(supplied or "").strip()
    stored = str(stored or "").strip()
    if not supplied or not stored:
        return False
    if is_hashed(stored):
        return hmac.compare_digest(hash_key(supplied).encode("ascii"), stored.encode("ascii"))
    return hmac.compare_digest(supplied.encode("utf-8", errors="ignore"), stored.encode("utf-8", errors="ignore"))


def key_id(stored_or_raw: str) -> str:
    """Short id used in usage logs. The same for a key whether it is stored as plain text or as its hash."""
    text = str(stored_or_raw or "").strip()
    digest = text[len(PREFIX):] if is_hashed(text) else hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()
    return f"k_{digest[:12]}"


def store_form(raw_or_stored: str) -> str:
    """Hash a plain key; leave something that is already a hash alone."""
    text = str(raw_or_stored or "").strip()
    return text if is_hashed(text) else hash_key(text)


def _rewrite(path: str, mutate: Callable[[dict], bool]) -> bool:
    if not path or not os.path.exists(path):
        return False
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or not mutate(data):
        return False
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return True


def migrate_registry(paths: list[str]) -> int:
    """Replace plain-text keys with their hashes in each registry file. Returns how many entries changed."""
    changed = 0

    def mutate(data: dict) -> bool:
        nonlocal changed
        keys = data.get("api_access_keys")
        if not isinstance(keys, dict):
            return False
        touched = False
        for label, value in list(keys.items()):
            text = str(value or "").strip()
            if text and not is_hashed(text):
                keys[label] = hash_key(text)
                changed += 1
                touched = True
        return touched

    for path in paths:
        try:
            _rewrite(path, mutate)
        except (OSError, ValueError):
            continue
    return changed
