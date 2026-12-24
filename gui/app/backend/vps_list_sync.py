"""Sync the desktop app's favorites, blocklist, price alerts, presets and filters with the VPS or the local website.

The website shows what is stored in the account profile (``/api/v1/sync/pull|push`` on the public head). The desktop
app keeps its own lists in a different shape, so this module converts between the two and reconciles them:

  * ``merge`` - 3-way merge against the snapshot saved after the last successful sync (the "base"): an item removed
                on one side since then is removed on the other too, an item new on one side is added to the other.
                With no base yet (first sync) it is a plain union. Used by the main Sync button.
  * ``push``  - the VPS copy becomes the app's copy, for the chosen lists only (replaces; removes what the app lacks).
  * ``pull``  - the app's copy becomes the VPS copy, for the chosen lists only (replaces; removes what the VPS lacks).

Other profile data (account settings, themes, the RuneScape name) is never written here. Presets and filters are
converted by ``preset_sync``. In Local mode the other side is the profile the local website reads from the head on this
PC; that needs no API key and never leaves this PC.

The module has no GUI code. ``post_json`` and ``get_json`` are injectable so it runs without a network in tests.
"""

from __future__ import annotations

import os
import time
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

try:
    from app.backend import preset_sync, remote_base
except ImportError:  # flat layout (the frozen app puts the backend folder on the path)
    import preset_sync  # type: ignore
    import remote_base  # type: ignore

SCOPES = ("favorites", "blocklist", "alerts", "presets", "filters")
SITE_RESOURCES = ("favorites", "blocklist", "alerts", "presets")  # filters travel inside presets
DIRECTIONS = ("merge", "push", "pull")

# Alert conditions the desktop app understands. Anything else on the site (margin alerts, ...) is left alone.
_BUY = ("buy_price", "<=")
_SELL = ("sell_price", ">=")
_VOLUME = "volume_spike"

PostJson = Callable[[str, Dict[str, Any], Optional[Dict[str, str]]], Tuple[int, Dict[str, Any]]]
GetJson = Callable[[str, Optional[Dict[str, str]]], Tuple[int, Dict[str, Any]]]


def _fav_key(name: Any) -> str:
    return str(name or "").strip().lower()


def _int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


# --------------------------------------------------------------------------------------------------
# Conversion between the app's lists and the account's lists
# --------------------------------------------------------------------------------------------------


def favorites_to_site(favorite_ids: Iterable[Any], name_of: Callable[[int], str]) -> List[str]:
    """The site stores favorites as item names. Ids the app cannot name are skipped."""
    names: List[str] = []
    seen = set()
    for raw in favorite_ids:
        item_id = _int(raw.get("id") if isinstance(raw, dict) else raw)
        name = str(name_of(item_id) or "").strip() if item_id > 0 else ""
        if name and name.lower() not in seen:
            seen.add(name.lower())
            names.append(name)
    return names


def favorites_from_site(names: Iterable[Any], id_of: Callable[[str], int]) -> Tuple[List[int], List[str]]:
    """Item ids for the site's favorite names, plus the names that match no item."""
    ids: List[int] = []
    unknown: List[str] = []
    for raw in names:
        name = str(raw or "").strip()
        if not name:
            continue
        item_id = _int(id_of(name))
        if item_id > 0:
            if item_id not in ids:
                ids.append(item_id)
        else:
            unknown.append(name)
    return ids, unknown


def blocklist_rows(rows: Iterable[Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen = set()
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        item_id, name = _int(row.get("id")), str(row.get("name") or "").strip()
        if item_id > 0 and name and item_id not in seen:
            seen.add(item_id)
            out.append({"id": item_id, "name": name})
    return out


BLOCKLIST_CSV_FIELDS = ("item_id", "name")


def blocklist_to_csv(rows: Iterable[Any]) -> str:
    """Blocklist rows as CSV text with an ``item_id,name`` header."""
    import csv
    import io

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(BLOCKLIST_CSV_FIELDS)
    for row in blocklist_rows(rows):
        writer.writerow([row["id"], row["name"]])
    return buf.getvalue()


def blocklist_from_csv(text: str, id_of: Callable[[str], int] = lambda name: 0) -> Tuple[List[Dict[str, Any]], int]:
    """Parse blocklist CSV text. Returns (rows, skipped).

    Accepts a header with ``item_id`` or ``id`` and/or ``name``. A row with only a name is resolved through
    ``id_of``; a row with only an id keeps it, and the name is filled in by ``id_of``'s caller if known. Rows that
    still have no valid id and name are counted in ``skipped``. Extra columns (for example the blocklist job output's
    ``flag_reason``) are ignored.
    """
    import csv
    import io

    reader = csv.DictReader(io.StringIO((text or "").lstrip("\ufeff")))
    if not reader.fieldnames:
        return [], 0
    out: List[Dict[str, Any]] = []
    skipped = 0
    for raw in reader:
        row = {str(k or "").strip().lower(): (v or "").strip() for k, v in raw.items() if k is not None}
        item_id = _int(row.get("item_id") or row.get("id"))
        name = row.get("name", "")
        if item_id <= 0 and name:
            item_id = _int(id_of(name))
        if item_id > 0 and name:
            out.append({"id": item_id, "name": name})
        else:
            skipped += 1
    return blocklist_rows(out), skipped


def favorites_rows(ids: Iterable[Any], name_of: Callable[[int], str]) -> List[Dict[str, Any]]:
    """Favorite ids as ``{id, name}`` rows (the shared exchange shape). Ids the app cannot name keep an empty name."""
    out: List[Dict[str, Any]] = []
    seen = set()
    for raw in ids or []:
        item_id = _int(raw.get("id") if isinstance(raw, dict) else raw)
        if item_id > 0 and item_id not in seen:
            seen.add(item_id)
            out.append({"id": item_id, "name": str(name_of(item_id) or "").strip()})
    return out


def favorites_to_csv(ids: Iterable[Any], name_of: Callable[[int], str]) -> str:
    """Favorites as CSV text with the same ``item_id,name`` header the blocklist uses."""
    import csv
    import io

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(BLOCKLIST_CSV_FIELDS)
    for row in favorites_rows(ids, name_of):
        writer.writerow([row["id"], row["name"]])
    return buf.getvalue()


def favorites_from_csv(text: str, id_of: Callable[[str], int] = lambda name: 0) -> Tuple[List[int], int]:
    """Parse favorites CSV text (``item_id,name``; name-only rows are resolved through ``id_of``). Returns (ids, skipped)."""
    import csv
    import io

    reader = csv.DictReader(io.StringIO((text or "").lstrip("\ufeff")))
    if not reader.fieldnames:
        return [], 0
    ids: List[int] = []
    skipped = 0
    for raw in reader:
        row = {str(k or "").strip().lower(): (v or "").strip() for k, v in raw.items() if k is not None}
        item_id = _int(row.get("item_id") or row.get("id"))
        if item_id <= 0 and row.get("name"):
            item_id = _int(id_of(row["name"]))
        if item_id > 0:
            if item_id not in ids:
                ids.append(item_id)
        else:
            skipped += 1
    return ids, skipped


def _json_list_rows(payload: Any) -> List[Any]:
    """The list inside a JSON favorites/blocklist payload: a bare array, ``{blocklist|favorites|rows|items: [...]}``."""
    if isinstance(payload, dict):
        for key in ("blocklist", "favorites", "rows", "items"):
            if isinstance(payload.get(key), list):
                return payload[key]
        return []
    return payload if isinstance(payload, list) else []


def list_from_text(text: str, is_json: bool, id_of: Callable[[str], int] = lambda name: 0) -> Tuple[List[Dict[str, Any]], int]:
    """Parse an import file for either list into ``{id, name}`` rows plus a skipped count.

    CSV (``item_id,name``) is the primary format; JSON accepts ``{id,name}`` / ``{item_id,name}`` objects, bare ids,
    bare names, and the wrappers ``{blocklist: [...]}`` / ``{favorites: [...]}``. Name-only entries go through ``id_of``.
    """
    if not is_json:
        import csv
        import io

        reader = csv.DictReader(io.StringIO((text or "").lstrip("\ufeff")))
        rows: List[Dict[str, Any]] = []
        bad = 0
        for raw in reader if reader.fieldnames else []:
            row = {str(k or "").strip().lower(): (v or "").strip() for k, v in raw.items() if k is not None}
            item_id = _int(row.get("item_id") or row.get("id"))
            name = row.get("name", "")
            if item_id <= 0 and name:
                item_id = _int(id_of(name))
            if item_id > 0:
                rows.append({"id": item_id, "name": name})
            else:
                bad += 1
        return rows, bad
    import json

    try:
        payload = json.loads((text or "").lstrip("\ufeff") or "[]")
    except ValueError:
        return [], 0
    out: List[Dict[str, Any]] = []
    skipped = 0
    for raw in _json_list_rows(payload):
        if isinstance(raw, dict):
            item_id = _int(raw.get("id") or raw.get("item_id"))
            name = str(raw.get("name") or "").strip()
        elif isinstance(raw, (int, float)) or (isinstance(raw, str) and raw.strip().isdigit()):
            item_id, name = _int(raw), ""
        else:
            item_id, name = 0, str(raw or "").strip()
        if item_id <= 0 and name:
            item_id = _int(id_of(name))
        if item_id > 0:
            out.append({"id": item_id, "name": name})
        else:
            skipped += 1
    return out, skipped


def merge_list_rows(current: Iterable[Any], incoming: Iterable[Any]) -> Tuple[List[Dict[str, Any]], int, int]:
    """Merge ``incoming`` rows into ``current`` (both ``{id, name}``). Returns (merged, added, duplicates_skipped).

    A duplicate is an id already present (or, for rows without an id, a lowercase name already present). Existing
    rows are never changed or removed. Rows whose name is empty are accepted as long as the id is valid.
    """
    merged: List[Dict[str, Any]] = []
    ids = set()
    for r in current or []:
        if isinstance(r, dict) and _int(r.get("id")) > 0 and _int(r.get("id")) not in ids:
            ids.add(_int(r["id"]))
            merged.append({"id": _int(r["id"]), "name": str(r.get("name") or "").strip()})
    added = dupes = 0
    for r in incoming or []:
        item_id = _int(r.get("id")) if isinstance(r, dict) else 0
        if item_id <= 0:
            continue
        if item_id in ids:
            dupes += 1
            continue
        ids.add(item_id)
        merged.append({"id": item_id, "name": str(r.get("name") or "").strip()})
        added += 1
    return merged, added, dupes


def alert_to_site(alert: Dict[str, Any], now: int) -> Optional[Dict[str, Any]]:
    """One desktop alert as a site alert (price conditions plus the volume-spike flag)."""
    item_id = _int(alert.get("id"))
    if item_id <= 0:
        return None
    conditions: List[Dict[str, Any]] = []
    if _int(alert.get("buy_alert")) > 0:
        conditions.append({"field": _BUY[0], "op": _BUY[1], "value": _int(alert.get("buy_alert"))})
    if _int(alert.get("sell_alert")) > 0:
        conditions.append({"field": _SELL[0], "op": _SELL[1], "value": _int(alert.get("sell_alert"))})
    if alert.get("volume_spike"):
        conditions.append({"field": _VOLUME, "op": "=", "value": 1})
    if not conditions:
        return None
    name = str(alert.get("name") or f"Item {item_id}")[:120]
    return {
        "id": f"item-{item_id}", "item_id": item_id, "item_name": name, "name": name, "conditions": conditions,
        "hits": max(0, _int(alert.get("hits"))), "enabled": True, "updated_at": now,
    }


def alert_from_site(row: Dict[str, Any], id_of: Callable[[str], int]) -> Optional[Dict[str, Any]]:
    """One site alert as a desktop alert, or None when it uses conditions the desktop app has no counterpart for."""
    if not isinstance(row, dict):
        return None
    name = str(row.get("item_name") or row.get("name") or "").strip()
    item_id = _int(row.get("item_id")) or (_int(id_of(name)) if name else 0)
    if item_id <= 0:
        return None
    buy = sell = 0
    volume = False
    for cond in row.get("conditions") or []:
        if not isinstance(cond, dict):
            return None
        field, op, value = str(cond.get("field") or ""), str(cond.get("op") or ""), cond.get("value")
        if (field, op) == _BUY:
            buy = _int(value)
        elif (field, op) == _SELL:
            sell = _int(value)
        elif field == _VOLUME:
            volume = True
        else:
            return None  # a condition we cannot represent: the site keeps this alert as it is
    if buy <= 0 and sell <= 0 and not volume:
        return None
    return {
        "id": item_id, "name": name or f"Item {item_id}", "buy_alert": buy or None, "sell_alert": sell or None,
        "volume_spike": volume, "notify_once": True, "hits": max(0, _int(row.get("hits"))), "notified": False,
        "from_account": False,
    }


# --------------------------------------------------------------------------------------------------
# Last-synced snapshot ("base") for the 3-way merge
# --------------------------------------------------------------------------------------------------


def three_way_merge(local_keys: Iterable[Any], remote_keys: Iterable[Any], base_keys: Optional[Iterable[Any]]) -> Dict[str, set]:
    """Pure 3-way set merge. ``base_keys`` None means no snapshot yet (first sync): a plain union.

    Returns sets: ``add_local`` / ``del_local`` (changes for the app) and ``add_remote`` / ``del_remote`` (for the VPS).
      * remote-only, in base  -> removed locally  -> ``del_remote``;  not in base -> ``add_local``
      * local-only,  in base  -> removed remotely -> ``del_local``;   not in base -> ``add_remote``
    """
    local, remote = set(local_keys), set(remote_keys)
    out: Dict[str, set] = {"add_local": set(), "del_local": set(), "add_remote": set(), "del_remote": set()}
    if base_keys is None:
        out["add_local"], out["add_remote"] = remote - local, local - remote
        return out
    base = set(base_keys)
    for key in remote - local:
        (out["del_remote"] if key in base else out["add_local"]).add(key)
    for key in local - remote:
        (out["del_local"] if key in base else out["add_remote"]).add(key)
    return out


def account_id(base_url: str, api_key: str) -> str:
    """Stable id for one remote account (so snapshots of different keys/servers never mix). The key itself is not stored."""
    import hashlib

    raw = f"{str(base_url or '').strip().rstrip('/').lower()}|{str(api_key or '').strip()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def default_base_path(config_file: Any) -> str:
    """Snapshot file of the last synced lists, next to the app's config file."""
    return os.path.join(os.path.dirname(str(config_file)), "vps_list_sync_base.json")


def load_base(path: Optional[str], account: str) -> Dict[str, List[Any]]:
    """Saved snapshot for ``account``: ``{scope: [keys]}``. Missing/corrupt file -> ``{}`` (first-sync behaviour)."""
    if not path:
        return {}
    import json

    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        entry = data.get(account) if isinstance(data, dict) else None
        return {k: list(v) for k, v in entry.items() if k in SCOPES and isinstance(v, list)} if isinstance(entry, dict) else {}
    except (OSError, ValueError, AttributeError):
        return {}


def save_base(path: Optional[str], account: str, base: Optional[Dict[str, List[Any]]]) -> None:
    """Merge ``base`` into the saved snapshot for ``account`` (scopes not in ``base`` keep their old snapshot).
    ``None`` forgets the account's snapshot, so the next merge drops nothing on either side."""
    if not path or base == {}:
        return
    import json

    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    if base is None:
        data.pop(account, None)
    else:
        entry = data.get(account) if isinstance(data.get(account), dict) else {}
        entry.update({k: list(v) for k, v in base.items() if k in SCOPES})
        data[account] = entry
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        tmp = f"{path}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.replace(tmp, path)
    except OSError:
        pass


# --------------------------------------------------------------------------------------------------
# Reconciliation (pure: lists in, lists out)
# --------------------------------------------------------------------------------------------------


def reconcile(
    direction: str,
    scopes: Iterable[str],
    local: Dict[str, Any],
    site: Dict[str, Any],
    *,
    name_of: Callable[[int], str],
    id_of: Callable[[str], int],
    now: Optional[int] = None,
    base: Optional[Dict[str, Any]] = None,
    base_out: Optional[Dict[str, List[Any]]] = None,
    reserved_presets: Iterable[str] = (),
) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Dict[str, int]]]:
    """Return (new_local, new_site_resources, counts).

    ``local`` is ``{"favorites": [ids], "blocklist": [rows], "alerts": [desktop alerts], "presets": {name: preset},
    "filters": {field: value}}``; ``site`` is the account's ``{"favorites": [names], "blocklist": [rows],
    "alerts": [site alerts], "presets": {key: preset}}``. Lists not in ``scopes`` come back unchanged.
    ``new_site_resources`` holds only the lists that changed on the site side (what to push).

    ``base`` is the last-synced snapshot (``{"favorites": [lowercase names], "blocklist": [ids]}``); merge uses it for the
    3-way merge. ``base_out``, if given, is filled with the snapshot to save once the sync succeeds (favorites/blocklist).
    """
    if direction not in DIRECTIONS:
        raise ValueError(f"unknown direction {direction!r}")
    now = int(now or time.time())
    chosen = [s for s in SCOPES if s in set(scopes)]
    new_local: Dict[str, Any] = {k: dict(v) if isinstance(v, dict) else list(v) for k, v in local.items()}
    to_site: Dict[str, Any] = {}
    counts: Dict[str, Dict[str, int]] = {}

    if "favorites" in chosen:
        local_ids = [_int(f.get("id") if isinstance(f, dict) else f) for f in local.get("favorites", [])]
        local_ids = [i for i in dict.fromkeys(local_ids) if i > 0]
        site_names = [str(n).strip() for n in site.get("favorites", []) if str(n or "").strip()]
        site_ids, unknown = favorites_from_site(site_names, id_of)
        local_names = favorites_to_site(local_ids, name_of)
        if direction == "pull":
            new_local["favorites"] = site_ids
            counts["favorites"] = {"to_app": len(site_ids), "removed_from_app": len(set(local_ids) - set(site_ids))}
            if base_out is not None:
                base_out["favorites"] = sorted({_fav_key(n) for n in site_names} - {_fav_key(n) for n in unknown})
        elif direction == "push":
            to_site["favorites"] = local_names
            lower = {n.lower() for n in local_names}
            counts["favorites"] = {"to_vps": len(local_names), "removed_from_vps": len([n for n in site_names if n.lower() not in lower])}
            if base_out is not None:
                base_out["favorites"] = sorted(lower)
        else:
            local_by_key = {_fav_key(n): n for n in local_names}
            site_by_key: Dict[str, str] = {}
            for n in site_names:
                site_by_key.setdefault(_fav_key(n), n)
            unknown_keys = {_fav_key(n) for n in unknown}
            known_site_keys = set(site_by_key) - unknown_keys
            base_keys = base.get("favorites") if isinstance(base, dict) else None
            plan = three_way_merge(local_by_key, known_site_keys, None if base_keys is None else [_fav_key(k) for k in base_keys])
            gone = {i for i in local_ids if _fav_key(name_of(i)) in plan["del_local"]}
            added_ids = [i for i in site_ids if i not in local_ids and _fav_key(name_of(i)) not in plan["del_remote"]]
            new_local["favorites"] = [i for i in local_ids if i not in gone] + added_ids
            merged_names = [n for n in site_names if _fav_key(n) not in plan["del_remote"]]
            have = {_fav_key(n) for n in merged_names}
            for key in local_by_key:  # app-only favorites that are new (not removed on the site)
                if key in plan["add_remote"] and key not in have:
                    have.add(key)
                    merged_names.append(local_by_key[key])
            to_site["favorites"] = merged_names
            counts["favorites"] = {"to_app": len(added_ids), "to_vps": len(plan["add_remote"]),
                                   "removed_from_app": len(gone), "removed_from_vps": len(plan["del_remote"])}
            if unknown:
                counts["favorites"]["unmatched_names"] = len(unknown)
            if base_out is not None:
                final_keys = {_fav_key(n) for n in merged_names} - unknown_keys
                base_out["favorites"] = sorted(final_keys)

    if "blocklist" in chosen:
        mine, theirs = blocklist_rows(local.get("blocklist", [])), blocklist_rows(site.get("blocklist", []))
        my_ids, their_ids = {r["id"] for r in mine}, {r["id"] for r in theirs}
        if direction == "pull":
            new_local["blocklist"] = theirs
            counts["blocklist"] = {"to_app": len(theirs), "removed_from_app": len(my_ids - their_ids)}
            if base_out is not None:
                base_out["blocklist"] = sorted(their_ids)
        elif direction == "push":
            to_site["blocklist"] = mine
            counts["blocklist"] = {"to_vps": len(mine), "removed_from_vps": len(their_ids - my_ids)}
            if base_out is not None:
                base_out["blocklist"] = sorted(my_ids)
        else:
            base_ids = base.get("blocklist") if isinstance(base, dict) else None
            plan = three_way_merge(my_ids, their_ids, None if base_ids is None else [_int(i) for i in base_ids])
            add_local = [r for r in theirs if r["id"] in plan["add_local"]]
            new_local["blocklist"] = [r for r in mine if r["id"] not in plan["del_local"]] + add_local
            to_site["blocklist"] = [r for r in theirs if r["id"] not in plan["del_remote"]] + [r for r in mine if r["id"] in plan["add_remote"]]
            counts["blocklist"] = {"to_app": len(add_local), "to_vps": len(plan["add_remote"]),
                                   "removed_from_app": len(plan["del_local"]), "removed_from_vps": len(plan["del_remote"])}
            if base_out is not None:
                base_out["blocklist"] = sorted(r["id"] for r in new_local["blocklist"])

    if "alerts" in chosen:
        mine_alerts: Dict[int, Dict[str, Any]] = {}
        for a in local.get("alerts", []):
            if isinstance(a, dict) and _int(a.get("id")) > 0:
                mine_alerts[_int(a.get("id"))] = a
        site_rows = [r for r in site.get("alerts", []) if isinstance(r, dict)]
        site_by_item: Dict[int, Dict[str, Any]] = {}
        site_other: List[Dict[str, Any]] = []  # alerts the app cannot represent: never dropped by a merge
        for r in site_rows:
            converted = alert_from_site(r, id_of)
            if converted is None:
                site_other.append(r)
            else:
                site_by_item[converted["id"]] = converted
        site_converted_rows: Dict[int, Dict[str, Any]] = {}  # item id -> the site's own row for it
        for r in site_rows:
            converted = alert_from_site(r, id_of)
            if converted is not None:
                site_converted_rows[converted["id"]] = r
        local_as_site = {iid: s for iid, a in mine_alerts.items() if (s := alert_to_site(a, now)) is not None}
        skipped = len(mine_alerts) - len(local_as_site)  # an alert with no price condition and no volume flag
        if direction == "pull":
            new_local["alerts"] = list(site_by_item.values())
            counts["alerts"] = {"to_app": len(site_by_item), "removed_from_app": len([i for i in mine_alerts if i not in site_by_item]),
                                "not_representable_here": len(site_other)}
        elif direction == "push":
            to_site["alerts"] = list(local_as_site.values())
            counts["alerts"] = {"to_vps": len(local_as_site), "removed_from_vps": len(site_rows) - len([i for i in site_converted_rows if i in local_as_site]),
                                "skipped_no_condition": skipped}
        else:
            add_local = [a for iid, a in site_by_item.items() if iid not in mine_alerts]
            new_local["alerts"] = list(local.get("alerts", [])) + add_local
            merged_site = list(site_rows)
            added_site = 0
            for iid, s in local_as_site.items():
                if iid in site_converted_rows:
                    merged_site[merged_site.index(site_converted_rows[iid])] = {**site_converted_rows[iid], **s, "id": site_converted_rows[iid].get("id") or s["id"]}
                else:
                    merged_site.append(s)
                    added_site += 1
            to_site["alerts"] = merged_site
            counts["alerts"] = {"to_app": len(add_local), "to_vps": added_site, "not_representable_here": len(site_other), "skipped_no_condition": skipped}

    site_presets = site.get("presets") if isinstance(site.get("presets"), dict) else {}
    new_site_presets = dict(site_presets)
    for scope in ("presets", "filters"):
        if scope not in chosen:
            continue
        saved = base.get(scope) if isinstance(base, dict) else None
        if scope == "presets":
            new_local[scope], new_site_presets, rows, counts[scope] = preset_sync.merge_presets(
                direction, local.get(scope) or {}, new_site_presets, saved, reserved_presets)
        else:
            new_local[scope], new_site_presets, rows, counts[scope] = preset_sync.merge_filters(
                direction, local.get(scope) or {}, new_site_presets, saved)
        if base_out is not None:
            base_out[scope] = rows
    if new_site_presets != site_presets:
        to_site["presets"] = new_site_presets
    return new_local, to_site, counts


# --------------------------------------------------------------------------------------------------
# Talking to the VPS
# --------------------------------------------------------------------------------------------------


def _default_post_json(url: str, body: Dict[str, Any], headers: Optional[Dict[str, str]] = None) -> Tuple[int, Dict[str, Any]]:
    import requests

    try:
        resp = requests.post(url, json=body, headers={"User-Agent": "RyurexFlipperGUI/1.0", **(headers or {})}, timeout=20)
        try:
            return resp.status_code, resp.json()
        except ValueError:
            return resp.status_code, {}
    except requests.RequestException as exc:
        return 0, {"detail": f"request failed: {exc}"}


def _default_get_json(url: str, headers: Optional[Dict[str, str]] = None) -> Tuple[int, Dict[str, Any]]:
    import requests

    try:
        with remote_base.uncached():
            resp = requests.get(url, headers={"User-Agent": "RyurexFlipperGUI/1.0", **(headers or {})}, timeout=30,
                                allow_redirects=False)
        try:
            return resp.status_code, resp.json()
        except ValueError:
            return resp.status_code, {}
    except requests.RequestException as exc:
        return 0, {"detail": f"request failed: {exc}"}


def _allowed_base(base_url: str) -> bool:
    return base_url.lower().startswith("https://") or remote_base.is_local_url(base_url)


def _error(stage: str, detail: Any, code: Optional[int] = None) -> Dict[str, Any]:
    out: Dict[str, Any] = {"status": "error", "stage": stage, "detail": str(detail)}
    if code is not None:
        out["http_status"] = code
    return out


class _VpsSite:
    """The account on the VPS (or a custom server): API key -> session -> pull and push with a version check."""

    def __init__(self, base: str, api_key: str, post_json: PostJson) -> None:
        self.base, self.api_key, self.post_json = base, api_key, post_json
        self.auth: Dict[str, str] = {}

    def open(self) -> Optional[Dict[str, Any]]:
        code, login = self.post_json(f"{self.base}/api/v1/auth/login", {"api_key": self.api_key}, None)
        token = str((login or {}).get("session_token") or "")
        if code != 200 or not token:
            return _error("login", (login or {}).get("detail") or "the server rejected the API key", code)
        self.auth = {"Authorization": f"Bearer {token}"}
        return None

    def account(self, _resources: Dict[str, Any]) -> str:
        return account_id(self.base, self.api_key)

    def read(self) -> Tuple[Optional[Dict[str, Any]], int, Dict[str, Any]]:
        code, pulled = self.post_json(f"{self.base}/api/v1/sync/pull", {"since_version": 0}, self.auth)
        if code != 200:
            return _error("pull", (pulled or {}).get("detail") or "could not read the lists on the server", code), 0, {}
        resources = (pulled or {}).get("resources")
        return None, _int((pulled or {}).get("version")), resources if isinstance(resources, dict) else {}

    def write(self, version: int, resources: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], bool]:
        """(error, conflict). Conflict: the server changed since ``version``, read again and redo."""
        code, pushed = self.post_json(f"{self.base}/api/v1/sync/push", {"base_version": version, "resources": resources}, self.auth)
        if code == 409:
            return None, True
        if code != 200:
            return _error("push", (pushed or {}).get("detail") or "the server refused the update", code), False
        return None, False


class _LocalSite:
    """The profile the local website uses without a login: the head on this PC, no API key."""

    def __init__(self, base: str, post_json: PostJson, get_json: GetJson) -> None:
        self.url, self.base, self.post_json, self.get_json = f"{base}/profile/web-config", base, post_json, get_json

    def open(self) -> Optional[Dict[str, Any]]:
        return None

    def account(self, resources: Dict[str, Any]) -> str:
        """The head in the app's Docker container names its store: a snapshot made with another store, or with the head
        that runs without Docker, must not count there. Empty while that store is still new."""
        store = resources.get("store_id")
        if store is None:
            return account_id(self.base, "")
        return account_id(self.base, f"container {store}") if store else ""

    @staticmethod
    def _problem(code: int, body: Any) -> Dict[str, Any]:
        detail = str((body or {}).get("detail") or "")
        if code == 0:
            return _error("local website", "the local website is not running. Press Local Dashboard to start it, then sync again", code)
        if "unlocked" in detail or "user_scope" in detail:
            return _error("local website", "the local website does not know you yet. Restart Ryurexflipper while the "
                                           "local website runs, then sync again", code)
        if "API key is required" in detail:
            return _error("local website", "this version of the local website still needs a connected API key. Update it, "
                                           "or connect your key in its VPS Settings", code)
        return _error("local website", detail or f"the local website answered HTTP {code}", code)

    def read(self) -> Tuple[Optional[Dict[str, Any]], int, Dict[str, Any]]:
        code, body = self.get_json(self.url, None)
        if code == 400 and "API key is required" in str((body or {}).get("detail") or ""):
            # The head allows this without a key when it knows the app is in Local mode, so tell it and ask again.
            self.post_json(f"{self.base}/auth/remote/base-url", {"choice": remote_base.MODE_LOCAL, "url": ""}, None)
            code, body = self.get_json(self.url, None)
        if code != 200 or not isinstance(body, dict):
            return self._problem(code, body if isinstance(body, dict) else {}), 0, {}
        return None, _int(body.get("version")), body

    def write(self, version: int, resources: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], bool]:
        code, body = self.post_json(self.url, resources, None)
        return (None if code == 200 else self._problem(code, body)), False


def _open_site(base_url: str, api_key: str, post_json: PostJson, get_json: GetJson):
    """(error, site) for the server in ``base_url``. Local mode uses the head on this PC and no key."""
    base = remote_base.normalize_url(base_url)
    if not base:
        return _error("config", "API base URL is empty (Settings > Server and account)"), None
    if not _allowed_base(base):
        return _error("config", "the API base URL must start with https://"), None
    if remote_base.is_local_url(base):
        base = remote_base.list_sync_target(base)
        site: Any = _LocalSite(base, post_json, get_json)
    else:
        if not str(api_key or "").strip():
            return _error("config", "API key is empty (Settings > Server and account)"), None
        site = _VpsSite(base, api_key, post_json)
    return site.open(), site


def read_site(*, api_key: str, base_url: str, post_json: PostJson = _default_post_json,
              get_json: GetJson = _default_get_json) -> Dict[str, Any]:
    """Read the lists on the other side; changes nothing. ``{"status": "ok", "site": {...}}`` or an error."""
    error, site = _open_site(base_url, api_key, post_json, get_json)
    if error is None:
        error, _version, resources = site.read()
    return error or {"status": "ok", "site": resources}


def count_items(local: Dict[str, Any], site: Dict[str, Any]) -> List[Tuple[str, int, int]]:
    """(list, items in the app, items on the server) for the question asked before the first VPS sync."""
    presets = site.get("presets") if isinstance(site.get("presets"), dict) else {}
    site_filters = preset_sync.from_site(presets.get(preset_sync.FILTERS_KEY) or {}) or {}
    rows = [(s, len(local.get(s) or []), len(site.get(s) or [])) for s in ("favorites", "blocklist", "alerts")]
    rows.append(("presets", len(local.get("presets") or {}), len([k for k in presets if k != preset_sync.FILTERS_KEY])))
    rows.append(("filters", preset_sync.count_filters(local.get("filters") or {}), preset_sync.count_filters(site_filters)))
    return rows


def sync_lists(
    *,
    api_key: str,
    base_url: str,
    direction: str,
    scopes: Iterable[str],
    local: Dict[str, Any],
    name_of: Callable[[int], str],
    id_of: Callable[[str], int],
    post_json: PostJson = _default_post_json,
    get_json: GetJson = _default_get_json,
    now: Optional[int] = None,
    base_path: Optional[str] = None,
    reserved_presets: Iterable[str] = (),
    use_base: bool = True,
    backup: Optional[Callable[[str, Dict[str, Any]], Any]] = None,
    save_snapshot: bool = True,
) -> Dict[str, Any]:
    """Run one sync. On success returns ``{"status": "ok", "local": new_local, "counts": {...}}``; the caller applies
    ``local`` to the app. With ``base_path`` the last-synced snapshot is read for the 3-way merge and rewritten after a
    successful sync (per remote account); ``use_base=False`` ignores the old one, so a merge removes nothing.
    ``backup(account, site)`` runs before anything is written; when it fails nothing is changed.
    ``save_snapshot=False`` leaves saving the snapshot (``account`` and ``base`` in the result) to the caller.
    On failure returns ``{"status": "error", "stage", "detail"}`` and changes nothing."""
    if direction not in DIRECTIONS:
        return _error("config", f"unknown direction {direction!r}")
    chosen = [s for s in SCOPES if s in set(scopes)]
    if not chosen:
        return _error("config", "pick at least one list to sync")
    error, server = _open_site(base_url, api_key, post_json, get_json)
    if error is not None:
        return error

    for _attempt in range(2):  # a second pass only after a version conflict
        error, version, site = server.read()
        if error is not None:
            return error
        account = server.account(site)
        saved_base = load_base(base_path, account) if use_base and account else {}
        if backup is not None:
            try:
                backup(account, site)
            except Exception as exc:
                return _error("backup", f"could not save a backup, so nothing was changed: {exc}")
        new_base: Dict[str, List[Any]] = {}
        new_local, to_site, counts = reconcile(direction, chosen, local, site, name_of=name_of, id_of=id_of, now=now,
                                               base=saved_base, base_out=new_base, reserved_presets=reserved_presets)
        if direction != "pull" and to_site:
            error, conflict = server.write(version, to_site)
            if conflict:
                continue  # the VPS changed while we worked: read again and redo
            if error is not None:
                return error
            if not account:  # a new store has its name after the first write
                error, version, site = server.read()
                account = "" if error is not None else server.account(site)
        if save_snapshot and account:
            save_base(base_path, account, new_base)
        return {"status": "ok", "direction": direction, "local": new_local, "counts": counts, "account": account,
                "base": new_base}
    return _error("push", "the lists on the server kept changing, try again")


def restore_site(*, api_key: str, base_url: str, account: str, resources: Dict[str, Any],
                 backup: Callable[[str, Dict[str, Any]], Any], base_path: Optional[str] = None,
                 post_json: PostJson = _default_post_json, get_json: GetJson = _default_get_json) -> Dict[str, Any]:
    """Put the lists of a backup back on the other side (undo). The current state is backed up first."""
    error, server = _open_site(base_url, api_key, post_json, get_json)
    if error is not None:
        return error
    for _attempt in range(2):
        error, version, site = server.read()
        if error is not None:
            return error
        if server.account(site) != account:
            return _error("config", "the backup belongs to another account or server")
        try:
            backup(account, site)
        except Exception as exc:
            return _error("backup", f"could not save a backup, so nothing was changed: {exc}")
        error, conflict = server.write(version, {k: resources.get(k) or ({} if k == "presets" else []) for k in SITE_RESOURCES})
        if conflict:
            continue
        if error is not None:
            return error
        save_base(base_path, account, None)
        return {"status": "ok"}
    return _error("push", "the lists on the server kept changing, try again")


def summary_lines(result: Dict[str, Any], target: str = "the VPS") -> List[str]:
    """Plain lines for the result dialog. ``target`` names the other side ("the VPS", "the local website", ...)."""
    if result.get("status") != "ok":
        return [f"Sync failed ({result.get('stage', 'unknown')}): {result.get('detail', 'unknown error')}"]
    labels = {"favorites": "Favorites", "blocklist": "Blocklist", "alerts": "Alerts", "presets": "Presets", "filters": "Filters"}
    text = {"to_app": "added to the app", "to_vps": f"added to {target}", "removed_from_app": "removed from the app",
            "removed_from_vps": f"removed from {target}", "unmatched_names": "site names that match no item (kept on the site)",
            "not_representable_here": f"the app cannot use (kept on {target})",
            "updated_in_app": f"replaced in the app by {target}'s version", "updated_on_vps": f"updated on {target}",
            "app_version_kept": "changed on both sides, the app's version was kept",
            "over_limit": f"not sent: {target} keeps at most {preset_sync.MAX_PRESETS} presets",
            "skipped_no_condition": "app alerts without a price or volume condition (not sent)"}
    lines: List[str] = []
    for scope, parts in (result.get("counts") or {}).items():
        shown = [f"{n} {text.get(k, k)}" for k, n in parts.items() if n]
        lines.append(f"{labels.get(scope, scope)}: " + (", ".join(shown) if shown else "already in sync"))
    return lines
