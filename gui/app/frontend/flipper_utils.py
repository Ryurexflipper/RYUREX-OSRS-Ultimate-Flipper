from __future__ import annotations

import math
import time
from typing import Any, Dict, Union

import numpy as np
import pandas as pd


from app.backend.ge_tax import ge_tax as _shared_ge_tax


def ge_tax(price: Union[int, float], name: str | None = None) -> int:
    """GE tax per item: 2%, capped at 5M, zero under 50 gp, and zero for exempt items when ``name`` is given."""
    return _shared_ge_tax(price, name)


def choose_prices(low: int, high: int, aggressiveness: float) -> tuple[int, int]:
    spread = high - low
    if spread <= 1:
        return low, high
    step = max(1, int(spread * aggressiveness))
    return low + step, high - step


def extract_timeseries_df(data: Dict[str, Any], timestamp: int = 0) -> pd.DataFrame:
    """Convert a bulk timeseries API 'data' dict into an enriched DataFrame.
    Columns added: tax, margin, ROI, total_volume, percent_sold, minVol, margin_volume."""
    if not data:
        return pd.DataFrame()
    rows = []
    for sid, v in data.items():
        try:
            rows.append({
                "id": int(sid),
                "avgHighPrice": int(v.get("avgHighPrice") or 0),
                "avgLowPrice": int(v.get("avgLowPrice") or 0),
                "highPriceVolume": int(v.get("highPriceVolume") or 0),
                "lowPriceVolume": int(v.get("lowPriceVolume") or 0),
                "timestamp": timestamp,
            })
        except Exception:
            continue
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    tax_limit = 5_000_000
    df["tax"] = (df["avgHighPrice"] * 0.02).clip(upper=tax_limit).round(0).astype(int)
    df.loc[df["tax"] < 1, "tax"] = 0
    # Bonds (ID 13190) pay a 10% bond fee that REPLACES GE tax entirely — not in addition to it.
    if (df["id"] == 13190).any():
        df.loc[df["id"] == 13190, "tax"] = (df.loc[df["id"] == 13190, "avgHighPrice"] * 0.1).astype(int)
    df["margin"] = (df["avgHighPrice"] - df["tax"] - df["avgLowPrice"]).round(0).astype(int)
    df["ROI"] = np.where(df["avgLowPrice"] > 0,
                         (df["margin"] / df["avgLowPrice"] * 100).round(3), 0.0)
    df["total_volume"] = df["highPriceVolume"] + df["lowPriceVolume"]
    df["percent_sold"] = np.where(df["total_volume"] > 0,
                                  (df["lowPriceVolume"] / df["total_volume"] * 100).round(2), 0.0)
    df["margin_volume"] = df["lowPriceVolume"] * df["margin"]
    df["minVol"] = np.minimum(df["highPriceVolume"], df["lowPriceVolume"])
    return df


def extract_latest_df(data: Dict[str, Any]) -> pd.DataFrame:
    """Convert the 'latest' API 'data' dict into a clean DataFrame with int IDs."""
    if not data:
        return pd.DataFrame()
    rows = []
    for sid, v in data.items():
        try:
            rows.append({
                "id": int(sid),
                "high": int(v.get("high") or 0),
                "highTime": v.get("highTime"),
                "low": int(v.get("low") or 0),
                "lowTime": v.get("lowTime"),
            })
        except Exception:
            continue
    return pd.DataFrame(rows) if rows else pd.DataFrame()


def safe_int(x: Any, default: int = 0) -> int:
    try:
        s = str(x).replace(",", "").strip().lower()
        if s.endswith("b"):
            return int(float(s[:-1]) * 1_000_000_000)
        if s.endswith("m"):
            return int(float(s[:-1]) * 1_000_000)
        if s.endswith("k"):
            return int(float(s[:-1]) * 1_000)
        return int(float(s))
    except Exception:
        return default


def safe_float(x: Any, default: float = 0.0) -> float:
    try:
        return float(x)
    except Exception:
        return default


def make_slug(name: str) -> str:
    suffixes_to_remove = [
        "(tablet)", "(unf)", "(3)", "(4)", "(un)", "(e)", "(c)", "(o)"
    ]
    lower_name = name.lower()
    for suffix in suffixes_to_remove:
        if lower_name.endswith(suffix):
            name = name[:-len(suffix)].strip()
            break
    name = name.replace("'", "-")
    name = name.lower().replace(" ", "-").replace("(", "").replace(")", "")
    name = "".join(c for c in name if c.isalnum() or c in "-")
    while "--" in name:
        name = name.replace("--", "-")
    name = name.strip("-")
    return name


def humanize_time(ts: int) -> str:
    """Convert Unix timestamp to a relative time string like '3m ago'."""
    if not ts:
        return "Unknown"
    try:
        diff = int(time.time()) - int(ts)
        if diff < 0:
            return "just now"
        if diff < 60:
            return f"{diff}s ago"
        if diff < 3600:
            return f"{diff // 60}m ago"
        if diff < 86400:
            return f"{diff // 3600}h ago"
        return f"{diff // 86400}d ago"
    except Exception:
        return "Unknown"


def calculate_price_stability(high: int, low: int) -> float:
    """Price stability 0-1. Higher = tighter relative spread = more stable."""
    if high <= 0 or low <= 0:
        return 0.0
    avg_price = (high + low) / 2.0
    spread_pct = (high - low) / avg_price
    return max(0.0, 1.0 - spread_pct * 2.0)


def calculate_confidence(volume: int, high: int, low: int) -> float:
    """Trade confidence 0-1 = volScore*0.4 + stability*0.4 + (1-spreadScore)*0.2."""
    if high <= 0 or low <= 0:
        return 0.0
    vol_score = min(1.0, volume / 10_000)
    stability = calculate_price_stability(high, low)
    spread_score = min(1.0, ((high - low) / low) * 10)
    return vol_score * 0.4 + stability * 0.4 + (1.0 - spread_score) * 0.2


def trade_quality(volume24h: float, roi_pct: float, potential_profit: float, age_minutes: float) -> dict:
    """Quality grade S-D, the same points and thresholds as the website and the RuneLite plugin (computeTradeQuality)."""
    score = 0
    score += 30 if volume24h >= 200_000 else 25 if volume24h >= 50_000 else 18 if volume24h >= 5_000 else 8 if volume24h >= 500 else 0
    score += 25 if roi_pct >= 10 else 20 if roi_pct >= 5 else 14 if roi_pct >= 2 else 8 if roi_pct >= 0.5 else 0
    pot_k = potential_profit / 1000
    score += 25 if pot_k >= 1000 else 18 if pot_k >= 200 else 12 if pot_k >= 50 else 6 if pot_k >= 5 else 0
    if age_minutes > 360:
        score += 0
    elif age_minutes > 180:
        score += 4
    elif age_minutes > 60:
        score += 10
    elif age_minutes > 30:
        score += 16
    else:
        score += 20
    grade = "S" if score >= 80 else "A" if score >= 65 else "B" if score >= 45 else "C" if score >= 25 else "D"
    return {"score": score, "grade": grade}


def live_trend(latest_row: Dict[str, Any], hour_row: Dict[str, Any]) -> str:
    """Short-term trend: live price against the 1-hour average, with a 1% threshold. "" when there is nothing to compare."""
    pairs = [
        (safe_float(latest_row.get("low")), safe_float(hour_row.get("avgLowPrice"))),
        (safe_float(latest_row.get("high")), safe_float(hour_row.get("avgHighPrice"))),
    ]
    pairs = [(now, avg) for now, avg in pairs if now > 0 and avg > 0]
    if not pairs:
        return ""
    now_sum, avg_sum = sum(p[0] for p in pairs), sum(p[1] for p in pairs)
    change_pct = (now_sum - avg_sum) / avg_sum * 100
    return "bullish" if change_pct >= 1.0 else "bearish" if change_pct <= -1.0 else "sideways"


def calculate_recommended_qty(volume: int, buy_limit: int, buy_price: int, bank: int) -> int:
    """Volume-and-budget-aware recommended quantity."""
    if buy_price <= 0 or buy_limit <= 0:
        return 0
    vol_cap = max(1, int(volume * 0.1))
    budget_cap = max(1, bank // buy_price)
    return max(1, min(vol_cap, budget_cap, buy_limit))


def estimate_sell_time(volume: int, qty: int, price_stability: float, buy_limit: int) -> str:
    """Estimated time to sell accounting for daily volume, stability, and 4h buy-limit periods."""
    if volume <= 0 or qty <= 0:
        return "Unknown"
    hourly_vol = volume / 24.0
    if hourly_vol <= 0:
        return "Unknown"
    stability_factor = 1.0 + (1.0 - price_stability)
    base_hours = (qty / hourly_vol) * stability_factor
    if buy_limit > 0 and qty > buy_limit:
        periods = math.ceil(qty / buy_limit)
        base_hours = max(base_hours, periods * 4)
    if base_hours < 1:
        return "< 1h"
    if base_hours < 24:
        return f"~{math.ceil(base_hours)}h"
    return f"~{math.ceil(base_hours / 24)}d"


def roll_spread(prices: pd.Series, window: int = 72) -> float:
    """Roll (1984) bid-ask spread estimator from successive-price serial covariance.

    Computed over a rolling *window*-bar window on *prices* (mid-price series).
    Returns 2 * sqrt(max(0, -Cov(Δp_t, Δp_{t-1}))).

    Use as a quality gate: if (ask - bid) / roll_spread(mids) < 2 the observed
    spread is mostly noise rather than structural edge (§3.8, §21.2).
    Returns 0.0 when there is insufficient data or the covariance is positive.
    """
    if len(prices) < window + 2:
        return 0.0
    try:
        tail = prices.iloc[-window:].dropna()
        delta = tail.diff().dropna()
        if len(delta) < 4:
            return 0.0
        cov = float(pd.Series(delta.values[:-1]).cov(pd.Series(delta.values[1:])))
        return 2.0 * math.sqrt(max(0.0, -cov))
    except Exception:
        return 0.0
