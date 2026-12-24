"""Atomic JSON writes. A crash, a full disk or a bad value never leaves a half-written file behind.

Usage: atomic_write_json(path, payload, indent=2)

- The text is built in memory first, so a serialization error leaves the target file untouched.
- Data goes to a temp file in the same directory, is fsynced, then os.replace() swaps it in.
- Permission bits: an existing file keeps its mode. A new file gets 0o644 unless mode is given.
"""

from __future__ import annotations

import json
import os
import stat
import tempfile
import time
from typing import Any, Dict, Optional

_DEFAULT_MODE = 0o644


def atomic_write_json(path: "str | os.PathLike[str]", data: Any, *, mode: Optional[int] = None, **dump_kwargs: Any) -> None:
    target = os.path.abspath(os.fspath(path))
    text = json.dumps(data, **dump_kwargs)  # serialize first: a failure here never touches target
    directory = os.path.dirname(target)
    os.makedirs(directory, exist_ok=True)
    if mode is None:
        try:
            mode = stat.S_IMODE(os.stat(target).st_mode)
        except FileNotFoundError:
            mode = _DEFAULT_MODE
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=os.path.basename(target) + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        _replace(tmp, target)
    except BaseException:
        try:
            os.remove(tmp)
        except FileNotFoundError:
            pass
        raise
    _fsync_dir(directory)


def _replace(tmp: str, target: str, attempts: int = 12, delay: float = 0.08) -> None:
    """os.replace, tried again while Windows refuses it because another program has the target open for a moment."""
    for attempt in range(attempts):
        try:
            os.replace(tmp, target)
            return
        except PermissionError:
            if os.name != "nt" or attempt == attempts - 1:
                raise
            time.sleep(delay)


def keep_outside_changes(ours: Dict[str, Any], seen: Dict[str, Any], on_disk: Dict[str, Any],
                         skip: "tuple[str, ...]" = ()) -> Dict[str, Any]:
    """The settings to save when another program may have changed the file since we last read or wrote it.

    seen is our own state at that time. A value we did not change since then is taken from the file; a value we did
    change wins. Keys in skip are always ours. All three are plain JSON data.
    """
    merged = dict(ours)
    for key, value in on_disk.items():
        if key not in skip and ours.get(key) == seen.get(key) and (key in ours) == (key in seen):
            merged[key] = value
    return merged


def _fsync_dir(directory: str) -> None:
    """Make the rename itself durable. Best effort: not every platform allows opening a directory."""
    try:
        dir_fd = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(dir_fd)
    except OSError:
        pass
    finally:
        os.close(dir_fd)
