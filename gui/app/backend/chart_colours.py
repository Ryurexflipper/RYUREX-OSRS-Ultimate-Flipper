"""The line colours of the price charts: the shared defaults and the ones picked on the account.

Buy (the low, insta-sell price) is green and sell (the high, insta-buy price) is red in every app. The desktop app has
no colour picker, so it only reads the account's ``chart_colors`` and never sends them. In Local mode they come from the
profile of the local website on this PC, otherwise from the server with the API key. An answer without the field, or no
answer, changes nothing.
"""

from __future__ import annotations

import re
import threading
import time
from typing import Any, Callable, Dict, Optional

try:
    from app.backend import remote_base, vps_list_sync
except ImportError:  # flat layout (the frozen app puts the backend folder on the path)
    import remote_base  # type: ignore
    import vps_list_sync  # type: ignore

BUY, SELL, LIVE = "#50fa7b", "#ff5555", "#62b0ff"
DEFAULTS = {"buy": BUY, "sell": SELL, "live": LIVE}
READ_EVERY_SECONDS = 300.0
_HEX = re.compile(r"#[0-9a-fA-F]{6}")

_lock = threading.Lock()
_picked: Dict[str, str] = {}
_account = ""  # the server and key the picked colours belong to
_next_read = 0.0


def colour(key: str) -> str:
    """The colour to draw with: the picked one, else the default."""
    with _lock:
        return _picked.get(key) or DEFAULTS[key]


def parse(answer: Any) -> Optional[Dict[str, str]]:
    """The picked colours in a profile answer; None when the answer has no ``chart_colors``."""
    saved = answer.get("chart_colors") if isinstance(answer, dict) else None
    if not isinstance(saved, dict):
        return None
    return {k: v.lower() for k, v in saved.items() if k in DEFAULTS and isinstance(v, str) and _HEX.fullmatch(v)}


def read_picked(base_url: str, api_key: str, *, post_json: Optional[Callable] = None,
                get_json: Optional[Callable] = None) -> Optional[Dict[str, str]]:
    """Blocking. None when the colours could not be read or the server does not know them yet."""
    post_json = post_json or vps_list_sync._default_post_json
    get_json = get_json or vps_list_sync._default_get_json
    if remote_base.is_local_url(base_url):
        code, answer = get_json(f"{base_url}/profile/web-config", None)
    elif api_key and base_url.lower().startswith("https://"):
        code, login = post_json(f"{base_url}/api/v1/auth/login", {"api_key": api_key}, None)
        token = str((login or {}).get("session_token") or "")
        if code != 200 or not token:
            return None
        auth = {"Authorization": f"Bearer {token}"}
        code, answer = get_json(f"{base_url}/api/v1/sync/preferences", auth)
        post_json(f"{base_url}/api/v1/auth/logout", {}, auth)
    else:
        return None
    return parse(answer) if code == 200 else None


def _read(account: str, base_url: str, api_key: str, calls: Dict[str, Callable]) -> None:
    picked = read_picked(base_url, api_key, **calls)
    with _lock:
        if picked is not None and account == _account:
            _picked.clear()
            _picked.update(picked)


def refresh_soon(base_url: str, api_key: str, **calls: Callable) -> Optional[threading.Thread]:
    """Reads the colours in the background, at most once in five minutes. Another account starts from the defaults."""
    global _account, _next_read
    account = vps_list_sync.account_id(base_url, "" if remote_base.is_local_url(base_url) else api_key)
    with _lock:
        if account != _account:
            _account, _next_read = account, 0.0
            _picked.clear()
        now = time.monotonic()
        if now < _next_read:
            return None
        _next_read = now + READ_EVERY_SECONDS
    thread = threading.Thread(target=_read, args=(account, base_url, api_key, calls), daemon=True)
    thread.start()
    return thread


def refresh_for(app: Any) -> None:
    """refresh_soon for the server the desktop app is using. Call on the Tk thread, when a price chart is shown."""
    target = getattr(app, "_sync_target", None)
    if target is not None:
        refresh_soon(*target())
