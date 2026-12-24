"""Convert the app's filter presets to the website's preset format and back, and merge the two sides.

The website keeps ``{key: {label, filters}}``. It rewrites every preset when one is saved, keeps only ``label`` and
``filters``, and turns filter values into text. So everything the app needs is stored inside ``filters``:

  * a field that means the same on both sides is written as the website's own filter (see ``_PRICE_MAP`` and the age),
  * every app field is also stored as ``app_<field>``, so it comes back exactly as it was.

Left out on purpose, because the numbers do not mean the same: volume (app: the smaller of buy and sell volume, website:
both added up), profit per item (app: after tax, website margin: before tax), total profit, quantity and ROI.

The app's current filters travel as one preset under ``FILTERS_KEY``. Website filters the app does not know are kept
with the preset (``website_filters``) and are never dropped. No GUI and no network code.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

FILTERS_KEY = "desktop-app-current-filters"
FILTERS_LABEL = "Desktop app: current filters"
APP_PREFIX = "app_"
MAX_PRESETS = 200  # the server keeps at most this many
_MAX_VALUE = 64  # and cuts filter values at this length

_TEXT_FIELDS = {"bank", "n", "aggr", "max_data_age_min", "active_preset"}
_FLOAT_FIELDS = {"min_roi", "max_roi"}
_BOOL_FIELDS = {"use_tax"}
_META = {"site_key", "site_label", "website_filters"}
CORE_FIELDS = {"bank", "n", "aggr", "max_data_age_min", "use_tax", "active_preset"}

# The app buys near the low price (website: instasell) and sells near the high price (website: instabuy), both in gp.
_PRICE_MAP = {"min_buy_price": "minInstasell", "max_buy_price": "maxInstasell",
              "min_sell_price": "minInstabuy", "max_sell_price": "maxInstabuy"}
_AGE_KEYS = ("maxBuyAge", "maxSellAge")  # minutes; the app has one limit for both


def preset_key(name: str) -> str:
    """The key the website makes from a preset name (makePresetKey in usePresets.ts)."""
    slug = re.sub(r"[^a-z0-9]+", "-", str(name or "").strip().lower()).strip("-")[:48]
    return slug or "preset-" + hashlib.sha256(str(name).encode("utf-8")).hexdigest()[:10]


def _number(value: Any) -> Optional[int]:
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError, OverflowError):
        return None


def _to_text(field: str, value: Any) -> str:
    if field in _BOOL_FIELDS:
        return "true" if value else "false"
    if field in _FLOAT_FIELDS:
        try:
            return str(float(value))
        except (TypeError, ValueError):
            return ""
    return str(value).strip()[:_MAX_VALUE]


def _from_text(field: str, text: str) -> Any:
    if field in _TEXT_FIELDS:
        return text
    if field in _BOOL_FIELDS:
        return text.strip().lower() in ("true", "1")
    if field in _FLOAT_FIELDS:
        try:
            return float(text)
        except ValueError:
            return None
    number = _number(text)
    return text if number is None else number


def clean_site_entry(entry: Any) -> Optional[Dict[str, Any]]:
    """A website preset as the server and website store it: text values only, empty ones dropped."""
    if not isinstance(entry, dict):
        return None
    raw = entry.get("filters") if isinstance(entry.get("filters"), dict) else {}
    filters = {str(k): str(v).strip()[:_MAX_VALUE] for k, v in raw.items() if v is not None and str(v).strip()}
    return {**entry, "label": str(entry.get("label") or "").strip()[:120], "filters": filters}


def to_site(name: str, preset: Dict[str, Any], current: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The app preset as a website preset. ``current`` is the website's version, whose own filters are kept."""
    website = preset.get("website_filters")
    if not isinstance(website, dict):
        website = website_only((current or {}).get("filters") or {})
    filters = {str(k): str(v) for k, v in website.items() if str(v)}
    fields = {k: v for k, v in preset.items() if k not in _META and v is not None and v != ""}
    for field, site_field in _PRICE_MAP.items():
        value = _number(fields.get(field))
        if value is not None:
            filters.setdefault(site_field, str(value))
    age = _number(fields.get("max_data_age_min"))
    if age and not any(k in filters for k in _AGE_KEYS):
        filters.update({k: str(age) for k in _AGE_KEYS})
    for field, value in fields.items():
        if isinstance(value, (str, int, float, bool)):
            text = _to_text(field, value)
            if text:
                filters[APP_PREFIX + field] = text
    return {**(current or {}), "label": str(preset.get("site_label") or name).strip()[:120], "filters": filters}


def _mapped(filters: Dict[str, str]) -> Tuple[Dict[str, Any], set]:
    """(app fields read from the website's own filters, the website filters used for them)."""
    fields: Dict[str, Any] = {}
    used = set()
    for field, site_field in _PRICE_MAP.items():
        value = _number(filters.get(site_field)) if site_field in filters else None
        if value is not None:
            fields[field] = value
            used.add(site_field)
    ages = [_number(filters.get(k)) for k in _AGE_KEYS]
    if ages[0] and ages[0] == ages[1]:
        fields["max_data_age_min"] = str(ages[0])
        used.update(_AGE_KEYS)
    return fields, used


def website_only(filters: Dict[str, Any]) -> Dict[str, str]:
    """The filters of a website preset that the app has no field for."""
    clean = {str(k): str(v) for k, v in filters.items()}
    app_fields = {k[len(APP_PREFIX):] for k in clean if k.startswith(APP_PREFIX)}
    fields, used = _mapped(clean)
    if app_fields:  # made by the app: a website filter without its app field was added on the website
        used = {site for field, site in _PRICE_MAP.items() if field in app_fields and site in used}
        if "max_data_age_min" in app_fields and "max_data_age_min" in fields:
            used.update(_AGE_KEYS)
    return {k: v for k, v in clean.items() if k not in used and not k.startswith(APP_PREFIX)}


def from_site(entry: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """A website preset as an app preset, or None when none of its filters has a counterpart in the app."""
    filters = (clean_site_entry(entry) or {}).get("filters") or {}
    stored = {k[len(APP_PREFIX):]: v for k, v in filters.items() if k.startswith(APP_PREFIX)}
    if stored:
        fields = {k: _from_text(k, v) for k, v in stored.items() if k and k not in _META}
        fields = {k: v for k, v in fields.items() if v is not None}
    else:
        fields, _used = _mapped(filters)
    if not fields:
        return None
    extra = website_only(filters)
    if extra:
        fields["website_filters"] = extra
    return fields


def _fingerprint(label: str, filters: Dict[str, Any]) -> str:
    raw = json.dumps([label, sorted((str(k), str(v)) for k, v in filters.items())], ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _site_print(entry: Dict[str, Any]) -> str:
    return _fingerprint(entry.get("label") or "", entry.get("filters") or {})


def _local_print(name: str, preset: Dict[str, Any]) -> str:
    entry = to_site(name, preset)
    return _fingerprint(entry["label"], entry["filters"])


def _keyed(local: Dict[str, Any]) -> Dict[str, Tuple[str, Dict[str, Any]]]:
    """The app's presets by website key. Two names that give the same key get different ones."""
    out: Dict[str, Tuple[str, Dict[str, Any]]] = {}
    items = [(str(n), p) for n, p in local.items() if isinstance(p, dict)]
    for name, preset in sorted(items, key=lambda i: (not i[1].get("site_key"), i[0])):
        key = str(preset.get("site_key") or preset_key(name))
        if key in out or key == FILTERS_KEY:
            key = f"{key[:37]}-{hashlib.sha256(name.encode('utf-8')).hexdigest()[:10]}"
        out[key] = (name, preset)
    return out


def _free_name(label: str, taken: Iterable[str]) -> str:
    names = set(taken)
    if label not in names:
        return label
    name, n = f"{label} (website)", 2
    while name in names:
        name, n = f"{label} (website {n})", n + 1
    return name


def _count(counts: Dict[str, int], name: str) -> None:
    counts[name] = counts.get(name, 0) + 1


def merge_presets(direction: str, local: Dict[str, Any], site: Dict[str, Any], base: Optional[List[Any]],
                  reserved: Iterable[str] = ()) -> Tuple[Dict[str, Any], Dict[str, Any], List[Any], Dict[str, int]]:
    """Return (new app presets, new website presets, snapshot rows, counts).

    ``direction`` is "merge" (3-way against ``base``; both changed: the app wins), "push" or "pull". A website preset
    the app cannot use stays on the website in every direction. ``reserved`` are names the app uses itself."""
    mine = _keyed(local)
    theirs = {str(k): clean_site_entry(v) for k, v in site.items() if str(k) != FILTERS_KEY}
    prints = {str(r[0]): r for r in base or [] if isinstance(r, (list, tuple)) and len(r) == 3}
    new_mine, new_theirs = dict(mine), {str(k): v for k, v in site.items()}
    counts: Dict[str, int] = {}

    def to_app(key: str) -> None:
        entry = theirs[key]
        label = entry["label"] or key
        old = new_mine.pop(key, None)
        name = _free_name(label, [n for n, _p in new_mine.values()] + list(reserved))
        preset = from_site(entry)
        if preset_key(name) != key:
            preset["site_key"] = key
        if name != label:
            preset["site_label"] = label
        new_mine[key] = (name, preset)
        _count(counts, "updated_in_app" if old else "to_app")

    def to_vps(key: str) -> None:
        name, preset = mine[key]
        current = theirs.get(key)
        if current is None and len(new_theirs) >= MAX_PRESETS:
            _count(counts, "over_limit")
            return
        new_theirs[key] = to_site(name, preset, current)
        _count(counts, "updated_on_vps" if current else "to_vps")

    for key in list(dict.fromkeys([*mine, *theirs])):
        entry, have = theirs.get(key), key in mine
        if key in theirs and entry is None:
            continue
        usable = entry is not None and from_site(entry) is not None
        if entry is not None and not usable and not have:
            _count(counts, "not_representable_here")
            continue
        same = have and entry is not None and _site_print(to_site(*mine[key], entry)) == _site_print(entry)
        if same:
            extra = website_only(entry["filters"])
            if extra and "website_filters" not in mine[key][1]:
                new_mine[key] = (mine[key][0], {**mine[key][1], "website_filters": extra})
            continue
        if direction == "push":
            if have:
                to_vps(key)
            else:
                del new_theirs[key]
                _count(counts, "removed_from_vps")
            continue
        if direction == "pull":
            if usable:
                to_app(key)
            elif entry is None:
                del new_mine[key]
                _count(counts, "removed_from_app")
            continue
        row = prints.get(key)
        mine_changed = have and (row is None or _local_print(*mine[key]) != row[2])
        theirs_changed = entry is not None and (row is None or _site_print(entry) != row[1])
        if have and entry is not None:
            if mine_changed:
                if theirs_changed:
                    _count(counts, "app_version_kept")
                to_vps(key)
            elif theirs_changed and usable:
                to_app(key)
        elif have:
            if mine_changed:
                to_vps(key)
            else:
                del new_mine[key]
                _count(counts, "removed_from_app")
        elif theirs_changed:
            to_app(key)
        else:
            del new_theirs[key]
            _count(counts, "removed_from_vps")

    rows = [[key, _site_print(clean_site_entry(new_theirs[key])), _local_print(*new_mine[key])]
            for key in new_mine if clean_site_entry(new_theirs.get(key))]
    return {name: preset for name, preset in new_mine.values()}, new_theirs, rows, counts


def merge_filters(direction: str, local: Dict[str, Any], site: Dict[str, Any],
                  base: Optional[List[Any]]) -> Tuple[Dict[str, Any], Dict[str, Any], List[Any], Dict[str, int]]:
    """The same for the app's current filters (one reserved preset). They are never cleared because the website has none."""
    entry = clean_site_entry(site.get(FILTERS_KEY))
    usable = entry is not None and from_site(entry) is not None
    row = next((r for r in base or [] if isinstance(r, (list, tuple)) and len(r) == 3), None)
    new_local, new_site, counts = dict(local), dict(site), {}
    mine = to_site(FILTERS_LABEL, local, entry) if local else None
    if mine is None or (entry is not None and _site_print(mine) == _site_print(entry)):
        take = usable and mine is None and direction != "push"
        send = False
    elif not usable:
        take, send = False, direction != "pull"
    elif direction == "merge":
        mine_changed = row is None or _local_print(FILTERS_LABEL, local) != row[2]
        theirs_changed = row is None or _site_print(entry) != row[1]
        send, take = mine_changed, theirs_changed and not mine_changed
        if mine_changed and theirs_changed:
            counts["app_version_kept"] = 1
    else:
        take, send = direction == "pull", direction == "push"
    if take:
        new_local = {**{k: v for k, v in local.items() if k in CORE_FIELDS}, **from_site(entry)}
        new_local.pop("website_filters", None)
        counts["updated_in_app"] = 1
    elif send:
        if entry is None and len(new_site) >= MAX_PRESETS:
            counts["over_limit"] = 1
        else:
            new_site[FILTERS_KEY] = mine
            counts["updated_on_vps"] = 1
    final = clean_site_entry(new_site.get(FILTERS_KEY))
    rows = [[FILTERS_KEY, _site_print(final), _local_print(FILTERS_LABEL, new_local)]] if final and new_local else []
    return new_local, new_site, rows, counts


def count_filters(filters: Dict[str, Any]) -> int:
    """How many filters are set, for the question that is asked before the first VPS sync."""
    return len([k for k, v in filters.items() if k not in _META and k not in ("n", "active_preset", "use_tax") and v not in (None, "")])
