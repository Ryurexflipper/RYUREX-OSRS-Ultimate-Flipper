from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional

import pandas as pd

try:
    from statsmodels.tsa.stattools import coint as _statsmodels_coint
except Exception:
    _statsmodels_coint = None


_PAIR_LIBRARY: List[Dict[str, str]] = [
    {
        "left": "Ranarr weed",
        "right": "Prayer potion(4)",
        "rationale": "Herblore input/output chain for recurring prayer demand.",
    },
    {
        "left": "Snapdragon",
        "right": "Super restore(4)",
        "rationale": "Herb-to-potion conversion pair with durable PvM demand.",
    },
    {
        "left": "Toadflax",
        "right": "Saradomin brew(4)",
        "rationale": "Consumable supply chain pair tied to bossing and raids.",
    },
    {
        "left": "Bandos chestplate",
        "right": "Bandos tassets",
        "rationale": "Same drop table and same demand segment for melee gear.",
    },
    {
        "left": "Ancestral robe top",
        "right": "Ancestral robe bottom",
        "rationale": "CoX robe pieces move together on raid supply shifts.",
    },
    {
        "left": "Dragon bones",
        "right": "Superior dragon bones",
        "rationale": "Close substitute prayer training inputs.",
    },
    {
        "left": "Torstol",
        "right": "Super combat potion(4)",
        "rationale": "High-end herb-to-combat-potion chain used in sustained PvM demand.",
    },
    {
        "left": "Cadantine",
        "right": "Sanfew serum(4)",
        "rationale": "Herblore input/output pair with shared raid and Slayer demand drivers.",
    },
    {
        "left": "Magic seed",
        "right": "Magic sapling",
        "rationale": "Seed-to-sapling conversion pair driven by farming prep margins.",
    },
    {
        "left": "Yew seed",
        "right": "Yew sapling",
        "rationale": "Seed-to-sapling farming pair with shared conversion economics.",
    },
    {
        "left": "Palm tree seed",
        "right": "Palm sapling",
        "rationale": "Fruit-tree seed and sapling pair tied to the same farming conversion chain.",
    },
    {
        "left": "Redwood tree seed",
        "right": "Redwood sapling",
        "rationale": "High-value tree farming pair with tightly linked conversion demand.",
    },
    {
        "left": "Armadyl chestplate",
        "right": "Armadyl chainskirt",
        "rationale": "Same boss table and same ranged-gear demand segment.",
    },
    {
        "left": "Ahrim's robetop",
        "right": "Ahrim's robeskirt",
        "rationale": "Barrows robe pieces with common supply and shared mage-gear demand.",
    },
    {
        "left": "Justiciar chestguard",
        "right": "Justiciar legguards",
        "rationale": "TOB armour pieces that reprice together on tank-gear demand shifts.",
    },
    {
        "left": "Masori body",
        "right": "Masori chaps",
        "rationale": "TOA armour pieces with the same ranged meta and supply source.",
    },
    {
        "left": "Virtus robe top",
        "right": "Virtus robe bottom",
        "rationale": "DT2 mage set pieces with correlated supply and shared demand shocks.",
    },
    {
        "left": "Superior dragon bones",
        "right": "Crushed superior dragon bones",
        "rationale": "Processing-linked prayer training pair where conversion economics tie the legs together.",
    },
]

_BAR_HOURS = {
    "5m": 5.0 / 60.0,
    "1h": 1.0,
    "6h": 6.0,
    "24h": 24.0,
    "1wk": 24.0 * 7.0,
    "1mo": 24.0 * 30.0,
    "5mo": 24.0 * 30.0 * 5.0,
    "1y": 24.0 * 365.0,
}


def _normalize_name(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().lower())


def _extract_mid_series(ts_df: pd.DataFrame) -> pd.Series:
    if ts_df is None or ts_df.empty:
        return pd.Series(dtype="float64")
    low = pd.to_numeric(ts_df.get("avgLowPrice"), errors="coerce")
    high = pd.to_numeric(ts_df.get("avgHighPrice"), errors="coerce")
    mid = (low + high) / 2.0
    mid = mid.replace([float("inf"), float("-inf")], pd.NA).dropna()
    return mid.astype("float64")


def _align_pair(left_series: pd.Series, right_series: pd.Series, limit: int) -> pd.DataFrame:
    pair_df = pd.concat([left_series.rename("left"), right_series.rename("right")], axis=1, join="inner").dropna()
    if limit > 0 and len(pair_df) > limit:
        pair_df = pair_df.tail(limit)
    return pair_df


def _ols_beta(left_series: pd.Series, right_series: pd.Series) -> Optional[float]:
    if left_series.empty or right_series.empty or len(left_series) != len(right_series):
        return None
    right_mean = float(right_series.mean())
    left_mean = float(left_series.mean())
    denom = float(((right_series - right_mean) ** 2).sum())
    if denom <= 0:
        return None
    numer = float(((right_series - right_mean) * (left_series - left_mean)).sum())
    return numer / denom


def _spread_half_life(spread: pd.Series, timestep: str) -> Optional[float]:
    if spread.empty or len(spread) < 24:
        return None
    lagged = spread.shift(1)
    delta = spread - lagged
    aligned = pd.concat([lagged.rename("lagged"), delta.rename("delta")], axis=1).dropna()
    if len(aligned) < 24:
        return None
    x = aligned["lagged"] - float(spread.mean())
    y = aligned["delta"]
    denom = float((x ** 2).sum())
    if denom <= 0:
        return None
    beta = float((x * y).sum()) / denom
    if beta >= 0:
        return None
    half_life_bars = -math.log(2.0) / beta if beta != 0 else None
    if half_life_bars is None or not math.isfinite(half_life_bars) or half_life_bars <= 0:
        return None
    return half_life_bars * _BAR_HOURS.get(str(timestep or "1h"), 1.0)


def _cointegration_pvalue(left_series: pd.Series, right_series: pd.Series) -> Optional[float]:
    if _statsmodels_coint is None or left_series.empty or right_series.empty:
        return None
    try:
        _stat, p_value, _crit = _statsmodels_coint(left_series, right_series)
        return float(p_value)
    except Exception:
        return None


def _pair_signal(left_name: str, right_name: str, z_score: float) -> str:
    if not math.isfinite(z_score) or abs(z_score) < 1.5:
        return "Neutral"
    if z_score > 0:
        return f"Sell {left_name} / Buy {right_name}"
    return f"Buy {left_name} / Sell {right_name}"


def _focus_action(focus_on_left: bool, z_score: float) -> str:
    if not math.isfinite(z_score) or abs(z_score) < 1.5:
        return "Watch"
    if focus_on_left:
        return "Reduce / short focus" if z_score > 0 else "Accumulate / long focus"
    return "Accumulate / long focus" if z_score > 0 else "Reduce / short focus"


def compute_pairs_for_item(
    client: Any,
    item_id: int,
    item_name: str,
    timestep: str = "1h",
    limit: int = 168,
    max_pairs: int = 4,
) -> Dict[str, Any]:
    normalized_focus = _normalize_name(item_name)
    try:
        mapping_df = client.get_mapping()
    except Exception as exc:
        return {
            "focus_item_id": int(item_id or 0),
            "focus_item_name": str(item_name or ""),
            "rows": [],
            "error": f"mapping lookup failed: {exc}",
        }

    name_to_id: Dict[str, int] = {}
    for map_id, row in mapping_df.iterrows():
        name_to_id[_normalize_name(str(row.get("name", "")))] = int(map_id)

    candidates: List[Dict[str, str]] = []
    for spec in _PAIR_LIBRARY:
        left_norm = _normalize_name(spec["left"])
        right_norm = _normalize_name(spec["right"])
        if normalized_focus in {left_norm, right_norm}:
            candidates.append(spec)

    rows: List[Dict[str, Any]] = []
    if not candidates:
        return {
            "focus_item_id": int(item_id or 0),
            "focus_item_name": str(item_name or ""),
            "rows": [],
            "summary": {
                "candidate_count": 0,
                "tradeable_count": 0,
                "best_signal": "No curated pair configured",
            },
        }

    for spec in candidates:
        left_name = spec["left"]
        right_name = spec["right"]
        left_id = name_to_id.get(_normalize_name(left_name), 0)
        right_id = name_to_id.get(_normalize_name(right_name), 0)
        if left_id <= 0 or right_id <= 0:
            continue
        try:
            left_df = client.get_timeseries(left_id, timestep=timestep, bulk=True)
            right_df = client.get_timeseries(right_id, timestep=timestep, bulk=True)
        except Exception:
            continue
        aligned = _align_pair(_extract_mid_series(left_df), _extract_mid_series(right_df), limit)
        if len(aligned) < 48:
            continue
        beta = _ols_beta(aligned["left"], aligned["right"])
        if beta is None or not math.isfinite(beta):
            continue
        spread = aligned["left"] - (beta * aligned["right"])
        spread_mean = float(spread.mean())
        spread_std = float(spread.std(ddof=1)) if len(spread) > 1 else 0.0
        z_score = float((spread.iloc[-1] - spread_mean) / spread_std) if spread_std > 0 else 0.0
        p_value = _cointegration_pvalue(aligned["left"], aligned["right"])
        half_life_hours = _spread_half_life(spread, timestep)
        focus_on_left = normalized_focus == _normalize_name(left_name) or int(item_id or 0) == left_id
        other_name = right_name if focus_on_left else left_name
        other_id = right_id if focus_on_left else left_id
        score = abs(z_score)
        if p_value is not None:
            score += max(0.0, 0.25 - p_value) * 4.0
        if half_life_hours is not None and half_life_hours > 0:
            score += max(0.0, (120.0 - min(120.0, half_life_hours)) / 120.0)
        rows.append({
            "pair_name": f"{left_name} vs {right_name}",
            "focus_item_id": left_id if focus_on_left else right_id,
            "focus_item_name": item_name,
            "other_item_id": other_id,
            "other_item_name": other_name,
            "left_item_id": left_id,
            "left_item_name": left_name,
            "right_item_id": right_id,
            "right_item_name": right_name,
            "rationale": spec["rationale"],
            "samples": int(len(aligned)),
            "beta": float(beta),
            "spread_mean": spread_mean,
            "spread_std": spread_std,
            "z_score": float(z_score),
            "cointegration_pvalue": p_value,
            "half_life_hours": half_life_hours,
            "trade_signal": _pair_signal(left_name, right_name, z_score),
            "focus_action": _focus_action(focus_on_left, z_score),
            "focus_on_left": focus_on_left,
            "score": float(score),
            "current_ratio": float(aligned["left"].iloc[-1] / aligned["right"].iloc[-1]) if float(aligned["right"].iloc[-1]) > 0 else None,
        })

    rows.sort(
        key=lambda row: (
            row.get("cointegration_pvalue") is None,
            float(row.get("cointegration_pvalue") or 1.0),
            -float(row.get("score") or 0.0),
        )
    )
    rows = rows[: max(1, int(max_pairs or 4))]
    best_signal = rows[0]["trade_signal"] if rows else "No pair signal available"
    actionable_count = sum(1 for row in rows if abs(float(row.get("z_score") or 0.0)) >= 1.5)
    return {
        "focus_item_id": int(item_id or 0),
        "focus_item_name": str(item_name or ""),
        "rows": rows,
        "summary": {
            "candidate_count": len(candidates),
            "tradeable_count": actionable_count,
            "best_signal": best_signal,
        },
    }