# modules/regime.py
"""
Market regime classifier for OSRS item price timeseries.
Adapted from Research to Use/osrs_trader-main/analysis/regime.py

Classifies each item into one of three regimes that determine which
trading strategy is applied:

  MEAN_REVERTING  — ADF p < 0.05 (price is stationary; oscillates around mean)
  TRENDING        — ADF fails but linear R² >= 0.25 (coherent drift)
  FLIP            — default; no strong statistical structure detected
                    → exploit bid-ask spread regardless of regime
"""
from __future__ import annotations
import logging
from dataclasses import dataclass
from enum import Enum

import numpy as np
import pandas as pd

log = logging.getLogger(__name__)

# Classification thresholds
REGIME_ADF_ALPHA    = 0.05   # p < this → stationary → MEAN_REVERTING
REGIME_TREND_R2_MIN = 0.25   # R² >= this (when ADF fails) → TRENDING
MIN_BARS            = 30     # minimum valid observations required


class Regime(Enum):
    MEAN_REVERTING = "mean_reverting"
    TRENDING       = "trending"
    FLIP           = "flip"


@dataclass
class RegimeResult:
    """Full output of classify_regime()."""
    regime:          Regime
    adf_pvalue:      float
    trend_r2:        float
    trend_slope_pct: float  # price change per bar as fraction of mean price
    notes:           str
    cv:              float = 0.0  # coefficient of variation σ/μ (§3.9 CV Regime Gate)


# ── Statistical tests ─────────────────────────────────────────────────────────

def _adf_test(prices: np.ndarray) -> tuple[float, bool]:
    """Augmented Dickey-Fuller stationarity test.

    Returns (p_value, is_stationary). Returns (nan, False) on failure.
    """
    if len(prices) < 20:
        return float("nan"), False
    try:
        from statsmodels.tsa.stattools import adfuller
        result  = adfuller(prices, autolag="AIC", regression="c")
        p_value = float(result[1])
        return p_value, p_value < REGIME_ADF_ALPHA
    except Exception as exc:
        log.debug("ADF test failed: %s", exc)
        return float("nan"), False


def _linear_trend_quality(prices: np.ndarray) -> tuple[float, float]:
    """Fit linear trend; return (R², normalised_slope_per_bar).

    Both 0.0 if fewer than 4 observations.
    """
    if len(prices) < 4:
        return 0.0, 0.0
    t      = np.arange(len(prices), dtype=float)
    slope, ic = np.polyfit(t, prices, 1)
    fitted = slope * t + ic
    ss_res = float(np.sum((prices - fitted) ** 2))
    ss_tot = float(np.sum((prices - prices.mean()) ** 2))
    r2     = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    slope_pct = slope / prices.mean() if prices.mean() != 0 else 0.0
    return float(r2), float(slope_pct)


# ── Main classifier ───────────────────────────────────────────────────────────

def classify_regime(ts_df: pd.DataFrame) -> RegimeResult:
    """Classify market regime from a 1h timeseries DataFrame.

    Parameters
    ----------
    ts_df : pd.DataFrame
        Must contain avgHighPrice and avgLowPrice columns.

    Returns
    -------
    RegimeResult
        .regime (Regime enum), .adf_pvalue, .trend_r2, .trend_slope_pct, .notes
    """
    _fallback = RegimeResult(
        regime=Regime.FLIP, adf_pvalue=0.5, trend_r2=0.0,
        trend_slope_pct=0.0,
        notes=f"Insufficient data ({len(ts_df)} bars, need {MIN_BARS})",
    )

    if ts_df.empty or len(ts_df) < MIN_BARS:
        return _fallback

    mid = ((ts_df["avgHighPrice"] + ts_df["avgLowPrice"]) / 2).dropna().values

    if len(mid) < MIN_BARS:
        return RegimeResult(
            regime=Regime.FLIP, adf_pvalue=0.5, trend_r2=0.0,
            trend_slope_pct=0.0,
            notes=f"Too many NaN bars — only {len(mid)} valid observations",
        )

    adf_p, is_stat = _adf_test(mid)
    r2, slope_pct  = _linear_trend_quality(mid)

    # Coefficient of variation — used as CV Regime Gate (§3.9 / §21.3)
    mu = float(mid.mean())
    cv = float(mid.std() / mu) if mu != 0.0 else float("inf")

    if is_stat:
        regime = Regime.MEAN_REVERTING
        notes  = (f"ADF p={adf_p:.3f} < {REGIME_ADF_ALPHA} → stationary. "
                  f"R²={r2:.2f}, slope={slope_pct:+.5f}/bar, CV={cv:.3f}")
    elif r2 >= REGIME_TREND_R2_MIN:
        regime = Regime.TRENDING
        notes  = (f"ADF p={adf_p:.3f} (non-stationary). "
                  f"R²={r2:.2f} >= {REGIME_TREND_R2_MIN} → linear drift. "
                  f"slope={slope_pct:+.5f}/bar, CV={cv:.3f}")
    else:
        regime = Regime.FLIP
        notes  = (f"ADF p={adf_p:.3f}. "
                  f"R²={r2:.2f} < {REGIME_TREND_R2_MIN} — no coherent structure. CV={cv:.3f}")

    log.debug("Regime %s: %s", regime.value, notes)
    return RegimeResult(
        regime=regime, adf_pvalue=adf_p,
        trend_r2=r2, trend_slope_pct=slope_pct, notes=notes, cv=cv,
    )
