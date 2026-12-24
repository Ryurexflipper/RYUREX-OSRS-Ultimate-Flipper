"""Local mode and VPS mode: may the app sync with the VPS now, and the backups made before lists are replaced.

After every switch to VPS mode the user is asked once which side counts. Until then nothing is synced with the VPS.
The answer is stored in the app's config under ``ANSWER_KEY`` as the account it was given for. No GUI code.
"""
from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, List, Optional

try:
    from app.backend import remote_base, vps_list_sync
except ImportError:  # flat layout (the frozen app puts the backend folder on the path)
    import remote_base  # type: ignore
    import vps_list_sync  # type: ignore

ANSWER_KEY = "vps_sync_answered"
SKIPPED = "Not synced with the VPS yet: press Sync and choose which data to keep first."
KEEP_BACKUPS = 10


def account_for(base_url: Any, api_key: Any) -> str:
    return vps_list_sync.account_id(remote_base.normalize_url(base_url), str(api_key or ""))


def question_open(cfg: Dict[str, Any], base_url: Any, api_key: Any, snapshot_path: Optional[str]) -> bool:
    """True when a sync with this server must wait for the user's choice. Local mode never needs one.

    A config from before this question existed has no answer. It counts as answered when the lists were synced with
    this account before (there is a saved snapshot)."""
    if remote_base.is_local_url(base_url):
        return False
    account = account_for(base_url, api_key)
    answered = cfg.get(ANSWER_KEY)
    if answered is None:
        return not vps_list_sync.load_base(snapshot_path, account)
    return answered != account


# --------------------------------------------------------------------------------------------------
# Backups
# --------------------------------------------------------------------------------------------------


def list_backups(folder: str) -> List[str]:
    """Backup files, oldest first."""
    try:
        names = sorted(n for n in os.listdir(folder) if n.startswith("sync-") and n.endswith(".json"))
    except OSError:
        return []
    return [os.path.join(folder, n) for n in names]


def write_backup(folder: str, *, account: str, target: str, action: str, local: Dict[str, Any], site: Dict[str, Any]) -> str:
    """Save both sides to a dated file and keep the newest ones. Raises when it cannot be written.
    Only the lists are saved: no API key and no other account data."""
    os.makedirs(folder, exist_ok=True)
    data = {
        "created_at": int(time.time()), "account": account, "target": target, "action": action,
        "app": {k: local.get(k) for k in vps_list_sync.SCOPES if k in local},
        "server": {k: site.get(k) for k in vps_list_sync.SITE_RESOURCES if k in site},
    }
    while True:  # UTC with microseconds: the names sort by age, also when the clock changes for summer time
        now = time.time()
        path = os.path.join(folder, f"sync-{time.strftime('%Y%m%d-%H%M%S', time.gmtime(now))}-{int(now % 1 * 1e6):06d}.json")
        if not os.path.exists(path):
            break
        time.sleep(0.001)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(path + ".tmp", path)
    for old in list_backups(folder)[:-KEEP_BACKUPS]:
        try:
            os.remove(old)
        except OSError:
            pass
    return path


def latest_backup(folder: str) -> Optional[Dict[str, Any]]:
    for path in reversed(list_backups(folder)):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and isinstance(data.get("app"), dict) and isinstance(data.get("server"), dict):
            return {**data, "path": path}
    return None
