"""Version of the desktop app, and a check for a newer release on GitHub (no Tk).

The check runs once at app start (frontend/update_notice.py, can be switched off in the Info window) and when the user
presses "Check for updates". It asks GitHub for the latest release number and sends no key or user data. It never
downloads or installs anything.
"""
from __future__ import annotations

import json
import re
import urllib.request
from typing import Any, Callable, NamedTuple, Optional, Tuple

APP_VERSION = "1.0.0"
REPO = "Ryurexflipper/RYUREX-OSRS-Ultimate-Flipper"
RELEASES_URL = f"https://github.com/{REPO}/releases"
LATEST_API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
MAX_REPLY_BYTES = 1_000_000


class UpdateResult(NamedTuple):
    message: str
    newer: bool


def parse_version(text: Any) -> Optional[Tuple[int, int, int]]:
    """'v1.2.3' or '1.2' as numbers. Anything else, pre-releases included, is None."""
    match = re.fullmatch(r"v?(\d{1,6})\.(\d{1,6})(?:\.(\d{1,6}))?", str(text or "").strip())
    return (int(match[1]), int(match[2]), int(match[3] or 0)) if match else None


def check_for_update(current: str = APP_VERSION, opener: Callable[..., Any] = urllib.request.urlopen) -> UpdateResult:
    request = urllib.request.Request(
        LATEST_API_URL, headers={"Accept": "application/vnd.github+json", "User-Agent": "Ryurexflipper-desktop"}
    )
    try:
        with opener(request, timeout=8) as reply:
            latest = parse_version(json.loads(reply.read(MAX_REPLY_BYTES)).get("tag_name"))
    except Exception:
        latest = None
    mine = parse_version(current)
    if latest is None or mine is None:
        return UpdateResult("Could not check for updates. Open the releases page to look yourself.", False)
    if latest > mine:
        return UpdateResult(f"Version {'.'.join(map(str, latest))} is available.", True)
    return UpdateResult("You have the latest version.", False)
