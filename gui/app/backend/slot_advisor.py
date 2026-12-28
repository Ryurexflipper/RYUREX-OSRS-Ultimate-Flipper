"""
modules/slot_advisor.py
-----------------------
Read the Ryurex RuneLite plugin's Grand Exchange slots and advise action per active slot.
The plugin is the only source: no other RuneLite plugin's files are read.

Actions returned:
  RAISE_BID   – market moved >1% above your bid, suggest raise
  LOWER_ASK   – your ask >1% above market, suggest lower
  LOWER_BID   – your bid is >1% above market hi, you offer more than needed
  RAISE_ASK   – your ask is >1% below market lo, you ask less than needed
  ABORT       – stale >2h AND drift >5%, cancel and re-enter
  SELL_NOW    – item fully bought, show suggested sell price + margin
  HOLD_LOSS   – item bought, selling now loses GP; shows the break-even sell price
  COMPLETE    – order already sold/bought (collect GP)
  COLLECT_CANCELLED – cancelled offer, its slot stays taken until you collect it
  OK          – on track, no action needed
  NO_DATA     – no live price available
  NO_PRICE    – the plugin did not send the offer's listed price
"""
from __future__ import annotations

import json
import logging
import math
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from app.backend.ge_tax import BOND_NAME, ge_tax, is_exempt, resale_cost

log = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
try:
    from app.backend.runtime_paths import writable_root as _writable_root
except ImportError:
    from runtime_paths import writable_root as _writable_root
PROJECT_ROOT = _writable_root(PROJECT_ROOT)  # next to the exe when frozen
# The desktop app writes the Ryurex plugin's slots (read from the account) here; nothing else is ever read.
STAGED_FLIPPING_DIR = PROJECT_ROOT / "data" / "runelite" / "flipping"
PLUGIN_STAGED_PREFIX = "ryurex-plugin"
TOTAL_SLOTS = 8  # members account

RAISE_BID_THRESHOLD = 0.01   # raise bid if market lo > bid by >1%
LOWER_ASK_THRESHOLD = 0.01   # lower ask if ask > market hi by >1%
ABORT_AGE_SECONDS   = 2 * 3600   # 2 hours
ABORT_DRIFT_THRESHOLD = 0.05  # 5% drift triggers abort over raise/lower


@dataclass
class SlotAction:
    slot: int
    item_id: int
    item_name: str
    is_buy: bool
    status: str          # BUYING / SELLING / BOUGHT / SOLD / CANCELLED_BUY / CANCELLED_SELL
    offer_price: int
    qty_filled: int
    qty_total: int
    market_hi: Optional[int] = None
    market_lo: Optional[int] = None
    action: str = "NO_DATA"
    detail: str = ""
    suggested_price: Optional[int] = None
    gp_impact: Optional[int] = None


def _search_message() -> str:
    return str(STAGED_FLIPPING_DIR)


def _sanitize_snapshot_name(filename: str) -> str:
    stem = Path(str(filename or "").strip() or "imported").stem.strip()
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._-") or "imported"
    return f"{stem}.json"


def _coerce_epoch_seconds(value: object) -> float:
    try:
        numeric = float(value or 0)
    except (TypeError, ValueError):
        return 0.0
    if numeric <= 0:
        return 0.0
    if numeric > 1_000_000_000_000:
        return numeric / 1000.0
    return numeric


def _offer_value(offer: dict, *keys: str, default=None):
    for key in keys:
        if key in offer and offer.get(key) is not None:
            return offer.get(key)
    return default


def stage_flipping_snapshot(payload: dict, filename: str = "") -> dict[str, str]:
    """Write the Ryurex plugin's slot picture where the desktop advisor reads it. Plugin snapshots only."""
    if not isinstance(payload, dict):
        raise ValueError("Slot snapshot must be a JSON object")
    if not isinstance(payload.get("lastOffers", {}), dict):
        raise ValueError("Slot snapshot must include a lastOffers object")

    STAGED_FLIPPING_DIR.mkdir(parents=True, exist_ok=True)
    raw_name = str(filename or payload.get("accountName") or "").strip()
    safe_name = _sanitize_snapshot_name(raw_name)
    if not safe_name.startswith(PLUGIN_STAGED_PREFIX):
        safe_name = f"{PLUGIN_STAGED_PREFIX}-{safe_name}"
    output_path = STAGED_FLIPPING_DIR / safe_name
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "filename": output_path.name,
        "character": output_path.stem,
        "path": str(output_path),
    }


_ge_tax = ge_tax  # shared rule, see app/backend/ge_tax.py


def find_character_files() -> list[Path]:
    """The Ryurex plugin's staged slot files, newest first. Files from any other plugin are never read."""
    if not STAGED_FLIPPING_DIR.exists():
        return []
    files = [f for f in STAGED_FLIPPING_DIR.glob(f"{PLUGIN_STAGED_PREFIX}*.json") if f.is_file()]
    return sorted(files, key=lambda f: (f.stat().st_mtime, f.name), reverse=True)


def list_characters() -> list[str]:
    """Names of the staged Ryurex plugin slot files (stem = name)."""
    return list(dict.fromkeys(f.stem for f in find_character_files()))


def _load(character: Optional[str] = None) -> dict:
    files = find_character_files()
    if not files:
        raise FileNotFoundError(
            "No Grand Exchange slot data yet. In the Ryurex Flipper RuneLite plugin turn on 'Send my GE offers', "
            "log in and open the Grand Exchange once; your slots then show up here on their own within a minute."
        )
    if character:
        for f in files:
            if f.stem.lower() == character.lower():
                path = f
                break
        else:
            raise FileNotFoundError(f"No Ryurex plugin slot data for '{character}'")
    else:
        path = files[0]

    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except json.JSONDecodeError as exc:
        log.warning("Malformed slot snapshot %s: %s", path, exc)
        return {}


def current_offers(character: Optional[str] = None, data: Optional[dict] = None) -> list[dict]:
    """
    Return active GE offers, sorted by slot index. `data` is a ready-made ``{"lastOffers": {...}}`` picture (the
    Ryurex plugin's slots read from the account's store); without it the staged Ryurex plugin slot file is read.
    Each dict: slot, item_id, item_name, is_buy, status, price,
                qty_filled, qty_total, pct_filled, updated_at, started_at.
    """
    if data is None:
        data = _load(character)
    last_offers = data.get("lastOffers", {})

    # Build id → name from trade history for display names
    id_to_name: dict[int, str] = {}
    for trade in data.get("trades", []):
        iid  = trade.get("id")
        name = trade.get("name", "")
        if iid and name:
            id_to_name[iid] = name

    active_statuses = {"BUYING", "SELLING", "BOUGHT", "SOLD", "CANCELLED_BUY", "CANCELLED_SELL"}  # cancelled keeps its slot
    result = []
    for slot_str, offer in last_offers.items():
        st = str(_offer_value(offer, "st", "state", default="EMPTY") or "EMPTY")
        if st not in active_statuses:
            continue
        try:
            slot = int(slot_str)
        except ValueError:
            log.warning("Non-integer slot key in slot snapshot: %r — skipping", slot_str)
            continue
        iid       = int(_offer_value(offer, "id", "itemId", default=0) or 0)
        started   = _coerce_epoch_seconds(_offer_value(offer, "tradeStartedAt", "startedAt", "started_at", default=0))
        updated   = _coerce_epoch_seconds(_offer_value(offer, "t", "tickTime", "updatedAt", "updated_at", default=0))
        qty_fill  = int(_offer_value(offer, "cQIT", "quantitySold", "qtySold", "qtyFilled", default=0) or 0)
        qty_total = int(_offer_value(offer, "tQIT", "totalQuantity", "totalQty", "qtyTotal", default=0) or 0)
        is_buy    = bool(_offer_value(offer, "b", "isBuy", default=True))
        price     = int(_offer_value(offer, "p", "price", "offerPrice", default=0) or 0)
        result.append({
            "slot":        slot,
            "item_id":     iid,
            "item_name":   id_to_name.get(iid) or _offer_value(offer, "name", "itemName", default=f"item#{iid}"),
            "is_buy":      is_buy,
            "status":      st,
            "price":       price,
            "qty_filled":  qty_fill,
            "qty_total":   qty_total,
            "pct_filled":  qty_fill / qty_total if qty_total else 0.0,
            "updated_at":  updated,
            "started_at":  started,
        })
    return sorted(result, key=lambda x: x["slot"])


def free_slots(character: Optional[str] = None, data: Optional[dict] = None) -> int:
    """Return number of empty GE slots (TOTAL_SLOTS − occupied)."""
    occupied = {o["slot"] for o in current_offers(character, data)}
    return TOTAL_SLOTS - len(occupied)


def _price(value: object) -> Optional[int]:
    """A live price as whole GP; None when there is none (also 0 or NaN from a price table)."""
    try:
        price = int(value or 0)
    except (TypeError, ValueError, OverflowError):
        return None
    return price if price > 0 else None


def break_even(paid: int, name: str) -> int:
    """The lowest sell price that gives back at least what was paid, after tax (for a bond: after the fee)."""
    price = paid
    while price - resale_cost(price, name) < paid:
        price = paid + resale_cost(price, name)
    return price


def analyze_offers(offers: list[dict], live_prices: dict[int, dict]) -> list[SlotAction]:
    """
    Cross-reference active offers against live prices.

    Parameters
    ----------
    offers      : output of current_offers()
    live_prices : {item_id: {"high": int, "low": int}}

    Returns
    -------
    list of SlotAction, one per occupied slot.
    """
    actions: list[SlotAction] = []

    for offer in offers:
        iid        = offer["item_id"]
        st         = offer["status"]
        your_price = offer["price"]
        started    = offer.get("started_at", 0)
        age_s      = time.time() - started if started > 0 else 0

        lp = live_prices.get(iid, {})
        hi = _price(lp.get("high"))
        lo = _price(lp.get("low"))
        name        = offer["item_name"]  # the tax depends on the name

        base = dict(
            slot=offer["slot"],
            item_id=iid,
            item_name=name,
            is_buy=offer["is_buy"],
            status=st,
            offer_price=your_price,
            qty_filled=offer["qty_filled"],
            qty_total=offer["qty_total"],
            market_hi=hi,
            market_lo=lo,
        )

        # ── Completed ──────────────────────────────────────────────────────
        if st == "SOLD":
            actions.append(SlotAction(**base, action="COMPLETE", detail="Sold — collect GP"))
            continue

        if st.startswith("CANCELLED"):
            what, done = ("buy", "bought") if offer["is_buy"] else ("sell", "sold")
            actions.append(SlotAction(**base, action="COLLECT_CANCELLED", detail=(
                f"Cancelled {what} offer, {offer['qty_filled']:,} of {offer['qty_total']:,} {done}."
                " Collect it: the slot stays taken until you do.")))
            continue

        # ── Bought, still to be sold ───────────────────────────────────────
        # The offer price stands for what was paid; the plugin does not send the GP spent.
        if st == "BOUGHT":
            if not hi:
                actions.append(SlotAction(**base, action="NO_DATA",
                                          detail="No live price for sell suggestion"))
                continue
            sell_at = max(1, hi - 1)
            net_ea  = sell_at - resale_cost(sell_at, name)
            gross   = net_ea - your_price if your_price > 0 else None
            qty     = offer["qty_filled"]
            gp_tot  = gross * qty if gross is not None else None
            after   = (" after the 10% bond fee" if str(name).strip().lower() == BOND_NAME
                       else ", no tax on this item" if is_exempt(name) else " after 2% tax")
            if gross is not None and gross < 0:
                actions.append(SlotAction(**base, action="HOLD_LOSS", gp_impact=gp_tot, detail=(
                    f"Selling at {sell_at:,} gives {net_ea:,}/ea{after}: {gross:+,} ({gross/your_price:+.1%})"
                    f" on your {your_price:,}, {gp_tot:+,} for {qty:,}. Break-even sell price:"
                    f" {break_even(your_price, name):,}. Market now: high {hi:,}, low "
                    + (f"{lo:,}" if lo else "unknown") + ". Wait or sell: your choice.")))
                continue
            detail = f"List at {sell_at:,} → net {net_ea:,}/ea{after}"
            if gross is not None:
                detail += f" | margin {gross:+,} ({gross/your_price:+.1%}) × {qty:,} = {gp_tot:+,}"
            actions.append(SlotAction(**base, action="SELL_NOW",
                                      suggested_price=sell_at, gp_impact=gp_tot, detail=detail))
            continue

        # ── No price recorded ──────────────────────────────────────────────
        if your_price <= 0:
            actions.append(SlotAction(**base, action="NO_PRICE",
                                      detail="The plugin did not send this offer's listed price"))
            continue

        # ── No live market data ────────────────────────────────────────────
        if hi is None and lo is None:
            actions.append(SlotAction(**base, action="NO_DATA", detail="No live price available"))
            continue

        # ── Offers that pay more, or ask less, than the market needs ───────
        filling = (" Such an offer normally fills at once at the best counter offer,"
                   " so this matters mostly if it is still open.")
        if offer["is_buy"] and hi and (your_price - hi) / hi > RAISE_BID_THRESHOLD:
            actions.append(SlotAction(**base, action="LOWER_BID", suggested_price=hi, detail=(
                f"Bid {your_price:,} is {(your_price - hi) / hi:+.1%} above market hi {hi:,}"
                f" → {hi:,} is enough.{filling}")))
            continue
        if not offer["is_buy"] and lo and (lo - your_price) / lo > LOWER_ASK_THRESHOLD:
            actions.append(SlotAction(**base, action="RAISE_ASK", suggested_price=lo, detail=(
                f"Ask {your_price:,} is {(lo - your_price) / lo * 100:.1f}% below market lo {lo:,}"
                f" → {lo:,} is enough.{filling}")))
            continue

        qty_rem = max(0, offer["qty_total"] - offer["qty_filled"])

        # ── Active buy offer ───────────────────────────────────────────────
        if offer["is_buy"] and lo:
            drift  = (lo - your_price) / your_price
            new_p  = lo + 1
            extra_cost = (new_p - your_price) * qty_rem
            if drift > RAISE_BID_THRESHOLD:
                if age_s > ABORT_AGE_SECONDS and drift > ABORT_DRIFT_THRESHOLD:
                    actions.append(SlotAction(
                        **base, action="ABORT",
                        suggested_price=new_p, gp_impact=-extra_cost,
                        detail=(f"No change for {age_s/3600:.1f} h, market {drift:+.1%} above bid"
                                f" — cancel & re-enter at {new_p:,}"),
                    ))
                else:
                    actions.append(SlotAction(
                        **base, action="RAISE_BID",
                        suggested_price=new_p, gp_impact=-extra_cost,
                        detail=(f"Market lo {lo:,} is {drift:+.1%} above"
                                f" bid {your_price:,} → raise to {new_p:,}"),
                    ))
            else:
                actions.append(SlotAction(
                    **base, action="OK",
                    detail=f"Bid {your_price:,} vs market lo {lo:,} ({drift:+.1%})",
                ))

        # ── Active sell offer ──────────────────────────────────────────────
        elif not offer["is_buy"] and hi:
            drift   = (your_price - hi) / hi
            new_p   = max(1, hi - 1)
            # GP impact: difference in after-tax revenue for remaining qty
            old_rev = (your_price - _ge_tax(your_price, name)) * qty_rem
            new_rev = (new_p - _ge_tax(new_p, name)) * qty_rem
            impact  = new_rev - old_rev
            if drift > LOWER_ASK_THRESHOLD:
                if age_s > ABORT_AGE_SECONDS and drift > ABORT_DRIFT_THRESHOLD:
                    actions.append(SlotAction(
                        **base, action="ABORT",
                        suggested_price=new_p, gp_impact=impact,
                        detail=(f"No change for {age_s/3600:.1f} h, ask {drift:+.1%} above market"
                                f" — cancel & re-enter at {new_p:,}"),
                    ))
                else:
                    actions.append(SlotAction(
                        **base, action="LOWER_ASK",
                        suggested_price=new_p, gp_impact=impact,
                        detail=(f"Ask {your_price:,} is {drift:+.1%} above"
                                f" market hi {hi:,} → lower to {new_p:,}"),
                    ))
            else:
                actions.append(SlotAction(
                    **base, action="OK",
                    detail=f"Ask {your_price:,} vs market hi {hi:,} ({drift:+.1%})",
                ))
        else:
            actions.append(SlotAction(**base, action="NO_DATA",
                                      detail="Incomplete price data for this offer"))

    return actions
