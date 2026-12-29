"""The item-alert limit.

Every verified user gets the same limit. Founder and Mod are unlimited and handled by the caller
(``unlimited=True``).

This module is pure (no database, no FastAPI) so it can be tested on its own.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple

# Fields the alert check endpoint can evaluate right now (see check_item_alerts: buy, sell, margin, profit).
# Volume fields do not exist in the evaluator yet, so no tier lists one; when the evaluator learns volume fields,
# add them to VOLUME_FIELDS.
PRICE_FIELDS: Tuple[str, ...] = ("buy", "sell")
MARGIN_FIELDS: Tuple[str, ...] = ("margin", "profit")
VOLUME_FIELDS: Tuple[str, ...] = ()
OTHER_FIELDS: Tuple[str, ...] = ()

MAX_ALERTS = 20
# Every condition field that works today is free for all verified users. Keep limits equal for everyone: RuneLite does
# not allow plugin features that depend on payment.
ALLOWED_FIELDS: Tuple[str, ...] = PRICE_FIELDS + MARGIN_FIELDS + VOLUME_FIELDS + OTHER_FIELDS
# Fields a user can ask for in the legacy payload (min_margin_gp / min_profit_gp) map onto these conditions.
# The desktop apps' names for the same prices.
_DESKTOP_FIELDS = {"buy_price": "buy", "sell_price": "sell"}
_LEGACY_FIELDS = {"min_margin_gp": "margin", "min_profit_gp": "profit"}


def max_alerts(unlimited: bool = False) -> Optional[int]:
    """Alert cap (the same for everyone), or None when unlimited."""
    return None if unlimited else MAX_ALERTS


def allowed_fields(unlimited: bool = False) -> Optional[Tuple[str, ...]]:
    """Condition fields a user may use, or None when every field is allowed."""
    return None if unlimited else ALLOWED_FIELDS


def _alert_id(alert: Dict[str, Any]) -> str:
    return str(alert.get("id") or "")


def alert_fields(alert: Dict[str, Any]) -> set:
    """Condition fields an alert uses, including the legacy min_margin_gp / min_profit_gp thresholds."""
    fields = set()
    for cond in alert.get("conditions") or []:
        if isinstance(cond, dict):
            field = str(cond.get("field") or "").strip().lower()
            if field:
                fields.add(_DESKTOP_FIELDS.get(field, field))
    if not (alert.get("conditions") or []):
        for key, field in _LEGACY_FIELDS.items():
            try:
                if int(alert.get(key) or 0) > 0:
                    fields.add(field)
            except (TypeError, ValueError):
                continue
    return fields


def check_alert_change(
    *,
    unlimited: bool,
    existing: Iterable[Dict[str, Any]],
    incoming: Iterable[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Validate a full replacement of a user's alert list (web, plugin and desktop alerts counted together).

    Returns None when the change is fine, otherwise a JSON-able error dict ({"error": ..., "message": ...}).
    Existing rows are grandfathered: a user already above the cap or already using a field that is no longer
    allowed may keep, edit, disable and delete those rows. Only a net addition over the cap, or a condition field
    that is new on an alert, is refused.
    """
    if unlimited:
        return None
    existing_list: List[Dict[str, Any]] = [a for a in existing if isinstance(a, dict)]
    incoming_list: List[Dict[str, Any]] = [a for a in incoming if isinstance(a, dict)]

    cap = max_alerts()
    if cap is not None and len(incoming_list) > max(cap, len(existing_list)):
        return {
            "error": "alert_limit",
            "limit": cap,
            "message": f"You can have up to {cap} alerts.",
        }

    allowed = set(allowed_fields() or ())
    before = {_alert_id(a): alert_fields(a) for a in existing_list}
    bad: set = set()
    for alert in incoming_list:
        new_fields = alert_fields(alert) - before.get(_alert_id(alert), set())
        bad |= {f for f in new_fields if f not in allowed}
    if bad:
        names = ", ".join(sorted(bad))
        return {
            "error": "condition_not_allowed",
            "fields": sorted(bad),
            "allowed_fields": sorted(allowed),
            "message": f"These alert conditions are not available: {names}.",
        }
    return None
