"""Pure rules for phone notifications: what counts as news, what it says and how loud it is.

Nothing here reads a clock, a file or the network. Callers pass ``now`` and the data, so every rule can be tested on
plain values.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

# type -> (on by default, Android channel, FCM time to live in seconds)
TYPES: Dict[str, Tuple[bool, str, int]] = {
    "offer_done": (True, "offers", 12 * 3600),
    "offer_cancelled": (True, "offers", 12 * 3600),
    "price_alert": (True, "alerts", 3600),
    "offer_outpriced": (False, "offers", 3600),
    "market_move": (False, "market", 1800),
    "test": (True, "alerts", 300),
}
DEFAULT_SETTINGS: Dict[str, Any] = {
    **{name: spec[0] for name, spec in TYPES.items() if name != "test"},
    "quiet_on": False, "quiet_from": 1380, "quiet_to": 480,
}
QUIET_CHANNEL = "quiet"
SOUND_GAP_S = 60
TITLE_MAX = 100
BODY_MAX = 400

HC_SUFFIX = "__hc"  # Hardcore World accounts never cause a notification
DONE_STATES = ("BOUGHT", "SOLD")
CANCELLED_STATES = ("CANCELLED_BUY", "CANCELLED_SELL")
ACTIVE_STATES = ("BUYING", "SELLING")
REPEAT_WINDOW_S = 12 * 3600

ALERT_COOLDOWN_S = 30 * 60
OUTPRICED_CONFIRM_S = 10 * 60
SLOT_MAX_AGE_S = 6 * 3600

MARKET_MIN_BUY = 100
MARKET_MIN_VOLUME = 500
MARKET_ITEM_GAP_S = 6 * 3600
MARKET_DEVICE_GAP_S = 30 * 60
MARKET_ITEMS = 3


def note(kind: str, title: str, body: str, item_id: Optional[int] = None) -> Dict[str, Any]:
    """One notification, cut to what a phone shows. ``item_id`` is None when it is about several items."""
    def cut(text: str, size: int) -> str:
        return text if len(text) <= size else text[: size - 3].rstrip() + "..."

    return {"type": kind, "title": cut(title, TITLE_MAX), "body": cut(body, BODY_MAX), "item_id": item_id}


# -- loudness ---------------------------------------------------------------------------------------------


def in_quiet_hours(settings: Dict[str, Any], utc_offset_min: int, now: float) -> bool:
    if not settings.get("quiet_on"):
        return False
    start, end = int(settings.get("quiet_from", 0)), int(settings.get("quiet_to", 0))
    local = (int(now // 60) + int(utc_offset_min)) % 1440
    if start == end:
        return True
    if start < end:
        return start <= local < end
    return local >= start or local < end


def channel_for(kind: str, settings: Dict[str, Any], utc_offset_min: int, last_sound_at: float, now: float) -> str:
    """A test must always be heard; anything else is silent at night or right after another sound."""
    if kind != "test" and (in_quiet_hours(settings, utc_offset_min, now) or now - last_sound_at < SOUND_GAP_S):
        return QUIET_CHANNEL
    return TYPES[kind][1]


# -- slots ------------------------------------------------------------------------------------------------


def signature(offer: Dict[str, Any]) -> List[Any]:
    """What makes two looks at a slot the same offer in the same state."""
    return [offer["item_id"], offer["state"], offer["price"], offer["total_qty"], offer["qty_sold"]]


def slot_diff(
    old: Dict[int, Dict[str, Any]], first_post: bool, new: Dict[int, Dict[str, Any]],
    memory: Dict[str, List[Any]], now: int,
) -> Tuple[List[Dict[str, Any]], Dict[str, List[Any]]]:
    """Offers that have just finished, and the updated memory of what was already announced per slot.

    ``old`` is the stored picture and ``new`` the posted one (occupied slots only, keyed by slot). The memory exists
    because RuneLite empties and refills the slots at login and world hop: a refill must not be announced again, while
    a slot seen buying or selling in between always means a new offer.
    """
    memory = dict(memory)
    finished: List[Dict[str, Any]] = []
    for slot, offer in sorted(new.items()):
        key, sig = str(slot), signature(offer)
        if offer["state"] in ACTIVE_STATES:
            memory.pop(key, None)
            continue
        if offer["state"] not in DONE_STATES + CANCELLED_STATES:
            continue
        before = old.get(slot)
        seen = memory.get(key)
        if first_post:
            memory[key] = [sig, now]  # baseline: known, not news
        elif before is not None and signature(before) == sig:
            if not seen or seen[0] != sig:  # stored before push was on: known, so a refill stays quiet
                memory[key] = [sig, now]
        elif before is None and seen and seen[0] == sig and now - seen[1] < REPEAT_WINDOW_S:
            continue
        else:
            memory[key] = [sig, now]
            finished.append(offer)
    return finished, memory


def _slot_line(offer: Dict[str, Any]) -> str:
    where = f"(slot {offer['slot'] + 1})"
    if offer["state"] in DONE_STATES:
        verb = "Bought" if offer["state"] == "BOUGHT" else "Sold"
        return f"{verb} {offer['qty_sold'] or offer['total_qty']:,} {offer['name']} at {offer['price']:,} {where}"
    verb = "bought" if offer["state"] == "CANCELLED_BUY" else "sold"
    return f"{offer['name']}: {offer['qty_sold']:,} of {offer['total_qty']:,} {verb} {where}"


def slot_notes(finished: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One notification per type, however many offers one post finished."""
    out: List[Dict[str, Any]] = []
    for kind, states, plural in (("offer_done", DONE_STATES, "done"), ("offer_cancelled", CANCELLED_STATES, "cancelled")):
        offers = [o for o in finished if o["state"] in states]
        if not offers:
            continue
        if len(offers) > 1:
            out.append(note(kind, f"{len(offers)} offers {plural}", "\n".join(_slot_line(o) for o in offers)))
            continue
        o = offers[0]
        ready = f"Slot {o['slot'] + 1} is ready to collect."
        if kind == "offer_done":
            verb = "Bought" if o["state"] == "BOUGHT" else "Sold"
            title = f"{verb} {o['qty_sold'] or o['total_qty']:,} {o['name']}"
            body = f"Offer price {o['price']:,} each. {ready}"
        else:
            side, verb = ("Buy", "bought") if o["state"] == "CANCELLED_BUY" else ("Sell", "sold")
            title = f"{side} offer cancelled: {o['name']}"
            body = f"{o['qty_sold']:,} of {o['total_qty']:,} {verb} at {o['price']:,} each. {ready}"
        out.append(note(kind, title, body, o["item_id"]))
    return out


# -- price alerts -----------------------------------------------------------------------------------------

_ALERT_OPS = {
    "<=": lambda a, b: a <= b, "<": lambda a, b: a < b,
    ">=": lambda a, b: a >= b, ">": lambda a, b: a > b,
}


def conditions_met(conditions: List[Dict[str, Any]], values: Dict[str, int]) -> bool:
    """All conditions must hold. Unknown fields or operators never trigger (fail quiet, not noisy)."""
    for cond in conditions:
        field = str(cond.get("field") or "").strip().lower()
        op = _ALERT_OPS.get(str(cond.get("op") or "").strip())
        if field not in values or op is None:
            return False
        try:
            target = float(cond.get("value") or 0)
        except Exception:
            return False
        if values[field] <= 0 or not op(values[field], target):
            return False
    return True


# The desktop apps store their alerts with these names. Their two prices count each on its own.
_DESKTOP_FIELDS = {"buy_price": "buy", "sell_price": "sell"}


def _field(cond: Dict[str, Any]) -> str:
    return str(cond.get("field") or "").strip().lower()


def _raw_conditions(alert: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [c for c in (alert.get("conditions") or []) if isinstance(c, dict)]


def is_desktop_alert(alert: Dict[str, Any]) -> bool:
    """Whether one reached price is enough, as in the desktop apps. Otherwise all conditions must hold."""
    return any(_field(c) in _DESKTOP_FIELDS for c in _raw_conditions(alert))


def _conditions(alert: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The conditions with the names used here. A volume spike beside a desktop price is left to the desktop app."""
    raw = _raw_conditions(alert)
    if not is_desktop_alert(alert):
        return raw
    return [{**c, "field": _DESKTOP_FIELDS.get(_field(c), _field(c))} for c in raw if _field(c) != "volume_spike"]


def evaluate_alerts(
    alerts: List[Any],
    price_of: Callable[[int], Optional[Tuple[int, int]]],
    name_index: Dict[str, int],
    limit_of: Dict[int, int],
    margin_of: Optional[Callable[[Dict[str, Any], str, int, int], Optional[int]]] = None,
) -> Iterator[Dict[str, Any]]:
    """The one alert check, used by the website route and by push: every enabled alert that has a price row.

    ``price_of`` gives (buy, sell). ``margin_of`` may replace the plain spread for an alert by returning a number.
    """
    for alert in alerts:
        if not isinstance(alert, dict) or not bool(alert.get("enabled", True)):
            continue
        item_name = str(alert.get("item_name", "") or alert.get("name", "") or "").strip()
        item_id = int(alert.get("item_id", 0) or 0)
        if item_id <= 0 and item_name:
            item_id = int(name_index.get(item_name.lower(), 0) or 0)
        if item_id <= 0:
            continue
        price = price_of(item_id)
        if price is None:
            continue
        buy_price, sell_price = price
        margin_gp = max(0, sell_price - buy_price)
        if margin_of is not None:
            replaced = margin_of(alert, item_name, buy_price, sell_price)
            if replaced is not None:
                margin_gp = replaced
        potential_profit = margin_gp * max(0, int(limit_of.get(item_id, 0) or 0))
        values = {"buy": buy_price, "sell": sell_price, "margin": margin_gp, "profit": potential_profit}
        conditions = _conditions(alert)
        if conditions:
            met = (any(conditions_met([c], values) for c in conditions) if is_desktop_alert(alert)
                   else conditions_met(conditions, values))
        else:
            met = (potential_profit >= int(alert.get("min_profit_gp", 0) or 0)
                   and margin_gp >= int(alert.get("min_margin_gp", 0) or 0))
        yield {"alert": alert, "item_id": item_id, "item_name": item_name, "values": values, "met": met}


def alert_has_prices(alert: Dict[str, Any], buy: int, sell: int) -> bool:
    """Whether the sides of the market this alert looks at have a price. Without one nothing can be decided."""
    fields = {str(c.get("field") or "").strip().lower() for c in _conditions(alert)}
    if fields == {"buy"}:
        return buy > 0
    if fields == {"sell"}:
        return sell > 0
    return buy > 0 and sell > 0


def alert_fingerprint(alert: Dict[str, Any], item_id: int) -> str:
    """Changes when the user changes what the alert watches, not when a client merely rewrites it."""
    conds = [(str(c.get("field")), str(c.get("op")), str(c.get("value"))) for c in _conditions(alert)]
    return repr((item_id, conds, alert.get("min_profit_gp") or 0, alert.get("min_margin_gp") or 0))


def alert_key(alert: Dict[str, Any], item_id: int) -> Optional[Tuple[Any, ...]]:
    """Equal for two alerts that watch the same prices of the same item, such as a desktop alert and the plugin's copy.
    None when that cannot be said: a plugin margin is after tax and other margins are not."""
    conditions = _conditions(alert)
    if not conditions or any(_field(c) not in ("buy", "sell") for c in conditions):
        return None
    try:
        parts = tuple(sorted((_field(c), str(c.get("op") or "").strip(), float(c.get("value") or 0)) for c in conditions))
    except (TypeError, ValueError):
        return None
    return item_id, parts, len(parts) > 1 and is_desktop_alert(alert)


def alert_step(state: Optional[Dict[str, Any]], fingerprint: str, met: Optional[bool], now: int
               ) -> Tuple[Dict[str, Any], bool]:
    """(new state, fire). Fires when the condition becomes true, then not before it was seen false and 30 min passed."""
    if state is None or state["fingerprint"] != fingerprint:
        state = {"fingerprint": fingerprint, "armed": True, "fired_at": 0}
    else:
        state = dict(state)
    if met is None:
        return state, False
    if not met:
        state["armed"] = True
        return state, False
    if state["armed"] and now - state["fired_at"] >= ALERT_COOLDOWN_S:
        state.update(armed=False, fired_at=now)
        return state, True
    return state, False


_FIELD_LABELS = {"buy": "Buy price", "sell": "Sell price", "margin": "Margin", "profit": "Profit at the buy limit"}


def _alert_targets(hit: Dict[str, Any]) -> List[Tuple[str, int]]:
    alert = hit["alert"]
    conditions = _conditions(alert)
    if is_desktop_alert(alert):
        conditions = [c for c in conditions if conditions_met([c], hit["values"])] or conditions
    if conditions:
        return [(str(c.get("field")).strip().lower(), int(float(c.get("value") or 0))) for c in conditions]
    pairs = [("margin", int(alert.get("min_margin_gp", 0) or 0)), ("profit", int(alert.get("min_profit_gp", 0) or 0))]
    return [p for p in pairs if p[1] > 0] or [("margin", 0)]


def price_alert_note(hits: List[Dict[str, Any]], names: Dict[int, str]) -> Dict[str, Any]:
    """``hits`` come from evaluate_alerts; the text says the current price and the alert price."""
    def name(hit: Dict[str, Any]) -> str:
        return hit["item_name"] or names.get(hit["item_id"]) or f"Item {hit['item_id']}"

    if len(hits) == 1:
        hit = hits[0]
        body = " ".join(f"{_FIELD_LABELS[f]} is {hit['values'][f]:,} gp, your alert is at {target:,} gp."
                        for f, target in _alert_targets(hit))
        return note("price_alert", f"Price alert: {name(hit)}", body, hit["item_id"])
    lines = [name(hit) + ": " + ", ".join(
        f"{_FIELD_LABELS[f].lower()} {hit['values'][f]:,} gp (alert {target:,} gp)" for f, target in _alert_targets(hit))
        for hit in hits]
    return note("price_alert", f"{len(hits)} price alerts", "\n".join(lines))


# -- outpriced --------------------------------------------------------------------------------------------


def outpriced_step(state: Optional[Dict[str, Any]], offer: Optional[Dict[str, Any]], price: Optional[Dict[str, Any]],
                   now: int) -> Tuple[Optional[Dict[str, Any]], bool]:
    """(state to keep for this slot, notify). ``offer`` is None for an empty slot, ``price`` is the live price row.

    A warned offer keeps its state while the slot is empty, so a world hop does not warn about it twice.
    """
    if offer is None:
        return (state if state and state["notified"] else None), False
    if offer["state"] not in ACTIVE_STATES:
        return None, False
    key = {k: offer[k] for k in ("item_id", "price", "total_qty")}
    if state is not None and any(state[k] != v for k, v in key.items()):
        state = None
    if state is not None and state["notified"]:
        return state, False
    side = "low" if offer["state"] == "BUYING" else "high"
    live = int((price or {}).get(side) or 0)
    traded = int((price or {}).get(side + "Time") or 0)
    worse = offer["price"] < live if offer["state"] == "BUYING" else offer["price"] > live
    if live <= 0 or not worse or traded <= offer["updated_at"]:
        return None, False
    if state is None:
        return {**key, "first_seen": now, "notified": False}, False
    if now - state["first_seen"] >= OUTPRICED_CONFIRM_S:
        return {**state, "notified": True}, True
    return state, False


def outpriced_note(offers: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Each offer carries ``live``, the price that passed it."""
    if len(offers) > 1:
        lines = [f"{o['name']}: offer {o['price']:,}, live price {o['live']:,} (slot {o['slot'] + 1})" for o in offers]
        return note("offer_outpriced", f"{len(offers)} offers outpriced", "\n".join(lines))
    o = offers[0]
    side, where = ("buy", "below") if o["state"] == "BUYING" else ("sell", "above")
    body = f"Your {side} offer at {o['price']:,} is {where} the live price of {o['live']:,}. Slot {o['slot'] + 1}."
    return note("offer_outpriced", f"Outpriced: {o['name']}", body, o["item_id"])


# -- market moves -----------------------------------------------------------------------------------------


def market_best(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The few rows worth a notification, one per item, by what a full buy limit could earn."""
    best: List[Dict[str, Any]] = []
    for row in sorted(rows, key=lambda r: r["est_profit"] * min(max(r["limit"], 1), 1000), reverse=True):
        if all(row["id"] != kept["id"] for kept in best):
            best.append(row)
    return best[:MARKET_ITEMS]


def market_note(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    title = "Market move: " + ", ".join(r["name"] for r in rows)
    body = "\n".join(f"{r['name']}: {r['note']}, buy {r['buy']:,} gp" for r in rows)
    return note("market_move", title, body, rows[0]["id"] if len(rows) == 1 else None)
