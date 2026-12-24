"""
analysis_engine.py
Regime-aware 24-hour scan pipeline for OSRS GE items.

Adapted from Research to Use/osrs_trader-main/analysis/scanner.py
— standalone: uses only modules/wiki_client.py and modules/regime.py,
  no dependency on the original osrs_trader package.

Entry point: run_full_scan(...)

Pipeline
--------
1. Pre-filter all items by fast_score from mapping + latest + 1h aggregate.
2. Fetch 1h timeseries for the top SCAN_TIMESERIES_N candidates via WikiClient.
3. Classify each item's price regime (ADF + linear R²).
4. Score with the mean-reversion, momentum, or flip strategy as appropriate.
5. Return a list of score dicts sorted by expected_gp_24h descending.
"""
from __future__ import annotations

import logging
import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable, Dict, Optional

import numpy as np
import pandas as pd
from app.backend.ge_tax import ge_tax

log = logging.getLogger(__name__)

try:
    from timeseries_cache import load_df as _ts_load_df, save_df as _ts_save_df  # type: ignore
    _HAS_TS_CACHE = True
except Exception:
    _HAS_TS_CACHE = False
    _ts_load_df = None  # type: ignore
    _ts_save_df = None  # type: ignore

# ── Constants (mirrors osrs_trader config.py) ─────────────────────────────────

GE_TAX_RATE        = 0.02
GE_TAX_CAP         = 5_000_000

ST_LOOKBACK_HOURS  = 48    # rolling window for μ/σ/z-score
ST_Z_ENTRY         = -1.0
ST_Z_EXIT          = 0.0
ST_Z_STOP          = -3.0
ST_MAX_HOLD_HOURS  = 24
ST_MIN_TRADES      = 3

MOM_LOOKBACK_HOURS = 24
BID_FILL_FRACTION  = 0.60   # fraction of lowPriceVolume we can fill at the bid
SIM_MIN_HOURLY_GP_VOLUME = 1_000_000

SCAN_PREFILTER_N   = 500    # items passed to timeseries stage
SCAN_TIMESERIES_N  = 400
SCAN_WORKERS       = 12     # parallel HTTP threads for timeseries

# Event-window scoring (Phase 1 scaffolding)
EVENT_WINDOW_DEFAULT_HOURS = 24.0
EVENT_WINDOW_MAX_HOURS     = 168.0
EVENT_DECAY_DEFAULT        = 0.30
EVENT_DECAY_MAX            = 1.00


_ge_tax = ge_tax  # shared rule, see app/backend/ge_tax.py


# ── Feature computation ────────────────────────────────────────────────────────

def compute_features_st(ts_df: pd.DataFrame) -> pd.DataFrame:
    """Compute short-term mean-reversion features from a 1h timeseries DataFrame."""
    df = ts_df.copy()
    df["mid"]    = (df["avgHighPrice"] + df["avgLowPrice"]) / 2
    df["volume"] = df.get("highPriceVolume", pd.Series(0, index=df.index)).fillna(0) + \
                   df.get("lowPriceVolume",  pd.Series(0, index=df.index)).fillna(0)

    tax = np.minimum(np.floor(df["avgHighPrice"] * GE_TAX_RATE), GE_TAX_CAP)
    df["net_margin"]     = df["avgHighPrice"] - df["avgLowPrice"] - tax
    df["net_margin_pct"] = df["net_margin"] / df["avgLowPrice"]

    w     = ST_LOOKBACK_HOURS
    min_p = max(1, w // 4)
    df["roll_mean"] = df["mid"].rolling(w, min_periods=min_p).mean()
    df["roll_std"]  = df["mid"].rolling(w, min_periods=min_p).std()
    df["z_score"]   = (df["mid"] - df["roll_mean"]) / df["roll_std"].replace(0, np.nan)
    return df


# ── Mean-reversion simulation ─────────────────────────────────────────────────

def run_simulation_24h(
    feat: pd.DataFrame,
    buy_limit: int,
    capital: float,
) -> list[dict]:
    """Walk-forward mean-reversion simulation. Returns list of completed trades."""
    trades: list[dict] = []
    in_pos     = False
    entry_price = 0.0
    entry_bar   = 0
    entry_time  = None

    for i, (ts, row) in enumerate(feat.iterrows()):
        z      = row.get("z_score")
        high   = row.get("avgHighPrice")
        low    = row.get("avgLowPrice")
        volume = row.get("volume", 0)

        if z is None or (isinstance(z, float) and math.isnan(z)):
            continue
        if not high or high <= 0 or not low or low <= 0:
            continue

        if not in_pos:
            if (z <= ST_Z_ENTRY and
                    float(high) * float(volume) >= SIM_MIN_HOURLY_GP_VOLUME):
                in_pos      = True
                entry_price = float(low)
                entry_bar   = i
                entry_time  = ts
        else:
            hold_bars   = i - entry_bar
            exit_reason = None

            if z >= ST_Z_EXIT:
                exit_reason = "revert"
            elif z <= ST_Z_STOP:
                exit_reason = "stop"
            elif hold_bars >= ST_MAX_HOLD_HOURS:
                exit_reason = "timeout"
            elif i == len(feat) - 1:
                exit_reason = "end_of_data"

            if exit_reason:
                exit_price  = float(high)
                tax         = _ge_tax(exit_price)
                pnl_per_unit = exit_price - entry_price - tax
                pnl_pct     = pnl_per_unit / entry_price if entry_price else 0.0

                low_vol_at_entry = float(
                    feat.iloc[entry_bar].get("lowPriceVolume", 0) or 0
                )
                fill_cap = max(1, int(low_vol_at_entry * BID_FILL_FRACTION))
                units    = min(int(capital / entry_price) if entry_price else 0,
                               buy_limit, fill_cap)

                trades.append({
                    "entry_time":  entry_time,
                    "exit_time":   ts,
                    "entry_price": entry_price,
                    "exit_price":  exit_price,
                    "pnl_pct":     pnl_pct,
                    "pnl_gp":      pnl_per_unit * units,
                    "hold_bars":   hold_bars,
                    "units":       units,
                    "exit_reason": exit_reason,
                })
                in_pos = False

    return trades


def _score_mr(
    trades: list[dict],
    feat: pd.DataFrame,
    item_id: int,
    item_name: str,
    buy_limit: int,
) -> dict | None:
    """Build mean-reversion score dict from completed trades. Returns None if too few."""
    if len(trades) < ST_MIN_TRADES:
        return None

    pnl_pcts      = np.array([t["pnl_pct"] for t in trades])
    pnl_gps       = np.array([t["pnl_gp"]  for t in trades])
    holds         = np.array([t["hold_bars"] for t in trades])
    avg_hold      = float(holds.mean())
    avg_pnl_gp    = float(pnl_gps.mean())
    win_rate      = float((pnl_pcts > 0).mean())
    sharpe        = float(pnl_pcts.mean() / (pnl_pcts.std() + 1e-9) * np.sqrt(len(trades)))
    per_day       = min(24.0 / max(avg_hold, 1.0), 6.0)
    exp_gp_24h    = avg_pnl_gp * per_day
    last          = feat.iloc[-1]

    return {
        "item_id":        item_id,
        "item_name":      item_name,
        "buy_limit":      buy_limit,
        "n_trades":       len(trades),
        "win_rate":       win_rate,
        "avg_pnl_pct":    float(pnl_pcts.mean()),
        "avg_hold_hours": avg_hold,
        "trades_per_24h": per_day,
        "expected_gp_24h": exp_gp_24h,
        "sharpe":         sharpe,
        "current_price":  int(last.get("avgHighPrice") or 0),
        "sell_target":    int(last.get("roll_mean") or 0),
        "current_z":      float(last.get("z_score", float("nan"))),
        "strategy":       "mean_revert",
    }


# ── Flip strategy scorer ───────────────────────────────────────────────────────

def _score_flip(
    ts_df: pd.DataFrame,
    item_id: int,
    item_name: str,
    buy_limit: int,
    capital: float,
) -> dict | None:
    """Score an item using bid-ask margin capture (flip strategy)."""
    if ts_df.empty or len(ts_df) < 10:
        return None

    ask      = ts_df["avgHighPrice"].dropna()
    bid      = ts_df["avgLowPrice"].dropna()
    low_vol  = ts_df.get("lowPriceVolume",  pd.Series(0, index=ts_df.index)).fillna(0)
    high_vol = ts_df.get("highPriceVolume", pd.Series(0, index=ts_df.index)).fillna(0)
    total_vol = low_vol + high_vol

    if ask.empty or bid.empty:
        return None

    common  = ask.index.intersection(bid.index)
    tax_arr = np.minimum(np.floor(ask.loc[common] * GE_TAX_RATE), GE_TAX_CAP)
    margin  = ask.loc[common] - bid.loc[common] - tax_arr

    consistency = float((margin > 0).mean())
    med_margin  = float(margin.median())
    med_ask     = float(ask.median())

    if consistency < 0.5 or med_margin <= 0:
        return None

    nz_low  = low_vol[low_vol > 0]
    nz_tot  = total_vol[total_vol > 0]
    med_low_vol  = float(nz_low.median())  if len(nz_low)  > 0 else 0.0
    med_hourly   = float(nz_tot.median())  if len(nz_tot)  > 0 else 0.0
    fill_cap     = max(1, int(med_low_vol * BID_FILL_FRACTION))
    units        = min(buy_limit, int(capital / med_ask) if med_ask > 0 else 0, fill_cap)
    if units == 0:
        return None

    fill_hours  = buy_limit / max(fill_cap, 1)
    sell_hours  = buy_limit / max(med_hourly, 1)
    cycle_hours = fill_hours + 0.5 + sell_hours
    per_day     = min(24.0 / cycle_hours, 6.0)
    gp_per_flip = med_margin * units
    exp_gp_24h  = gp_per_flip * per_day

    pct_series = margin / ask.loc[common]
    sharpe     = float(pct_series.mean() / (pct_series.std() + 1e-9) * np.sqrt(len(pct_series)))

    feat = compute_features_st(ts_df)
    last = feat.iloc[-1]

    return {
        "item_id":         item_id,
        "item_name":       item_name,
        "buy_limit":       buy_limit,
        "n_trades":        int((margin > 0).sum()),
        "win_rate":        consistency,
        "avg_pnl_pct":     float(med_margin / med_ask) if med_ask > 0 else 0.0,
        "avg_hold_hours":  cycle_hours,
        "trades_per_24h":  per_day,
        "expected_gp_24h": exp_gp_24h,
        "sharpe":          sharpe,
        "current_price":   int(last.get("avgLowPrice") or 0),
        "sell_target":     max(0, int(last.get("avgHighPrice") or 0) - 1),
        "current_z":       float(last.get("z_score", float("nan"))),
        "strategy":        "flip",
    }


# ── Regime-aware router ────────────────────────────────────────────────────────

def score_item_routed(
    ts_df: pd.DataFrame,
    item_id: int,
    item_name: str,
    buy_limit: int,
    capital: float,
) -> dict | None:
    """Classify regime and apply the best strategy. Returns score dict or None."""
    try:
        from regime import Regime, classify_regime
        rr = classify_regime(ts_df)
    except Exception:
        rr = None

    flip_score = _score_flip(ts_df, item_id, item_name, buy_limit, capital)

    # CV Regime Gate thresholds (§3.9 / §21.3)
    _CV_MIN = 0.15
    _CV_MAX = 0.60

    directional = None
    if rr is not None:
        try:
            from regime import Regime
            if rr.regime == Regime.MEAN_REVERTING:
                rr_cv = getattr(rr, "cv", float("inf"))
                cv_ok = _CV_MIN < rr_cv < _CV_MAX
                if not cv_ok:
                    log.debug(
                        "CV gate blocked MR for item %d: cv=%.3f (need %.2f–%.2f)",
                        item_id, rr_cv, _CV_MIN, _CV_MAX,
                    )
                elif len(ts_df) >= ST_LOOKBACK_HOURS + ST_MIN_TRADES:
                    feat   = compute_features_st(ts_df)
                    trades = run_simulation_24h(feat, buy_limit, capital)
                    directional = _score_mr(trades, feat, item_id, item_name, buy_limit)
        except Exception as exc:
            log.debug("score_item_routed regime routing error for %d: %s", item_id, exc)

    flip_gp = flip_score["expected_gp_24h"] if flip_score else -1e18
    dirn_gp = directional["expected_gp_24h"] if directional else -1e18

    score = directional if dirn_gp > flip_gp else (flip_score if flip_score else None)
    if score is not None and score["expected_gp_24h"] <= 0:
        score = None
    if score is None:
        return None

    # Annotate with flip fallback strategy label when used
    if score is flip_score or score.get("strategy") == "flip":
        score["strategy"] = "flip"

    if rr is not None:
        score["regime"]          = rr.regime.value
        score["adf_pvalue"]      = rr.adf_pvalue
        score["trend_r2"]        = rr.trend_r2
        score["trend_slope_pct"] = rr.trend_slope_pct
    else:
        score.setdefault("regime",          "flip")
        score.setdefault("adf_pvalue",      float("nan"))
        score.setdefault("trend_r2",        float("nan"))
        score.setdefault("trend_slope_pct", float("nan"))

    return score


# ── Pre-filter (no timeseries) ────────────────────────────────────────────────

def _prefilter(
    mapping: pd.DataFrame,
    latest: pd.DataFrame,
    agg_1h: pd.DataFrame,
    blocked_ids: set | None = None,
    metrics: Optional[Dict[str, Any]] = None,
    members_mode: str = "p2p",
) -> pd.DataFrame:
    """Quick candidate filter using mapping + latest + 1h aggregate.

    ``members_mode`` keeps members items ("p2p", the default and the old behaviour), only free-to-play
    items ("f2p"), or everything ("all").
    """
    blocked = blocked_ids or set()
    if metrics is not None:
        metrics["prefilter_input_latest"] = int(len(latest))
        metrics["prefilter_input_mapping"] = int(len(mapping))
        metrics["prefilter_input_agg_1h"] = int(len(agg_1h))

    joined = latest.join(
        agg_1h[["highPriceVolume", "lowPriceVolume"]], how="inner"
    ).join(mapping[["name", "limit", "members"]], how="inner")
    if metrics is not None:
        metrics["prefilter_joined"] = int(len(joined))

    pre_drop = len(joined)
    joined = joined.dropna(subset=["high", "low", "limit"])
    if metrics is not None:
        metrics["prefilter_dropna_removed"] = int(max(0, pre_drop - len(joined)))

    pre_blocked = len(joined)
    joined = joined[~joined.index.isin(blocked)]
    if metrics is not None:
        metrics["prefilter_blocked_removed"] = int(max(0, pre_blocked - len(joined)))

    pre_non_member = len(joined)
    if members_mode != "all":
        is_members = joined["members"].fillna(True).astype(bool)
        joined = joined[~is_members] if members_mode == "f2p" else joined[is_members]
    if metrics is not None:
        metrics["prefilter_non_members_removed"] = int(max(0, pre_non_member - len(joined)))

    joined["volume"] = joined["highPriceVolume"].fillna(0) + joined["lowPriceVolume"].fillna(0)
    tax = np.minimum(np.floor(joined["high"] * GE_TAX_RATE), GE_TAX_CAP)
    net_margin = joined["high"] - joined["low"] - tax
    joined["fast_score"] = (
        net_margin * joined[["volume", "limit"]].min(axis=1) / joined["low"].replace(0, np.nan)
    )
    pre_fast = len(joined)
    joined = joined[joined["fast_score"] > 0]
    if metrics is not None:
        metrics["prefilter_nonpositive_fastscore_removed"] = int(max(0, pre_fast - len(joined)))
        metrics["prefilter_output_candidates"] = int(len(joined))
    return joined.sort_values("fast_score", ascending=False)


def _event_multiplier(event_cfg: Optional[Dict[str, Any]], ts_df: pd.DataFrame) -> float:
    """Compute bounded event-window multiplier from latest bar age (default = 1.0)."""
    if not event_cfg:
        return 1.0
    enabled = bool(event_cfg.get("enabled", False))
    if not enabled or ts_df is None or ts_df.empty:
        return 1.0

    try:
        window_hours = max(1.0, min(
            float(event_cfg.get("window_hours", EVENT_WINDOW_DEFAULT_HOURS)),
            EVENT_WINDOW_MAX_HOURS,
        ))
        decay_strength = max(0.0, min(
            float(event_cfg.get("decay_strength", EVENT_DECAY_DEFAULT)),
            EVENT_DECAY_MAX,
        ))

        latest_ts = ts_df.index.max()
        if latest_ts is None:
            return 1.0

        now = pd.Timestamp.utcnow()
        latest_ts = pd.Timestamp(latest_ts)
        if latest_ts.tzinfo is None:
            latest_ts = latest_ts.tz_localize("UTC")
        else:
            latest_ts = latest_ts.tz_convert("UTC")

        age_hours = max(0.0, (now - latest_ts).total_seconds() / 3600.0)
        if age_hours >= window_hours:
            return 1.0

        freshness = 1.0 - (age_hours / window_hours)
        mult = 1.0 + (decay_strength * freshness)
        return max(1.0, min(mult, 1.0 + EVENT_DECAY_MAX))
    except Exception as exc:
        log.debug("event multiplier fallback to 1.0: %s", exc)
        return 1.0


# ── Main scan ─────────────────────────────────────────────────────────────────

def run_full_scan(
    capital: float,
    mapping_df: pd.DataFrame,
    latest_df: pd.DataFrame,
    agg_df: pd.DataFrame,
    wiki_client,                          # WikiClient instance for timeseries
    top_n: int = 15,
    blocked_ids: set | None = None,
    progress_cb: Optional[Callable[[str], None]] = None,
    prefilter_limit: Optional[int] = SCAN_PREFILTER_N,
    timeseries_limit: Optional[int] = SCAN_TIMESERIES_N,
    scan_workers: int = SCAN_WORKERS,
    event_cfg: Optional[Dict[str, Any]] = None,
    metrics_cb: Optional[Callable[[Dict[str, Any]], None]] = None,
    members_mode: str = "p2p",
) -> list[dict]:
    """
    Full regime-aware scan pipeline.

    Parameters
    ----------
    capital      : Available GP for position sizing.
    mapping_df   : DataFrame from WikiClient.get_mapping().
    latest_df    : DataFrame from WikiClient.get_latest().
    agg_df       : DataFrame from WikiClient.get_aggregate('1h').
    wiki_client  : WikiClient instance (for timeseries fetches).
    top_n            : Maximum number of results to return.
    blocked_ids      : Set of item IDs to exclude.
    progress_cb      : Optional callable(str) for progress updates.
    prefilter_limit  : Max candidate ids passed beyond fast prefilter. <=0 means all.
    timeseries_limit : Max ids fetched/scored with timeseries. <=0 means all prefiltered ids.
    scan_workers     : Parallel worker count for timeseries fetches.

    Returns
    -------
    List of score dicts sorted by expected_gp_24h descending.
    """
    def _prog(msg: str) -> None:
        if progress_cb:
            try:
                progress_cb(msg)
            except Exception as exc:
                log.debug("progress callback failed: %s", exc)

    scan_metrics: Dict[str, Any] = {
        "candidate_ids_total": 0,
        "candidate_ids_prefiltered": 0,
        "timeseries_requested": 0,
        "timeseries_loaded": 0,
        "timeseries_missing": 0,
        "scored_positive": 0,
        "avg_expected_gp_24h": 0.0,
        "avg_win_rate": 0.0,
        "avg_sharpe": 0.0,
    }

    _prog("Stat Engine: pre-filtering candidates…")
    try:
        candidates = _prefilter(mapping_df, latest_df, agg_df, blocked_ids, scan_metrics, members_mode)
    except Exception as exc:
        log.error("run_full_scan: prefilter error: %s", exc)
        return []

    candidate_ids_all = candidates.index.tolist()
    scan_metrics["candidate_ids_total"] = int(len(candidate_ids_all))
    effective_prefilter_limit = SCAN_PREFILTER_N if prefilter_limit is None else prefilter_limit
    candidate_ids = (
        candidate_ids_all
        if effective_prefilter_limit <= 0
        else candidate_ids_all[:effective_prefilter_limit]
    )
    scan_metrics["candidate_ids_prefiltered"] = int(len(candidate_ids))
    if not candidate_ids:
        if metrics_cb is not None:
            try:
                metrics_cb(dict(scan_metrics))
            except Exception as exc:
                log.debug("metrics callback failed: %s", exc)
        return []

    # ── Fetch timeseries in parallel ─────────────────────────────────────────
    _prog(f"Stat Engine: fetching timeseries for {len(candidate_ids)} candidates…")
    timeseries: dict[int, pd.DataFrame] = {}

    def _fetch(item_id: int):
        cache_key = f"ts_{item_id}_1h"
        # Try disk cache first (4h TTL) to avoid redundant API calls
        if _HAS_TS_CACHE and _ts_load_df is not None:
            cached = _ts_load_df(cache_key, "timeseries_1h")
            if cached is not None and not cached.empty:
                return item_id, cached
        try:
            df = wiki_client.get_timeseries(item_id, "1h", bulk=True)
            if df is not None and not df.empty and _HAS_TS_CACHE and _ts_save_df is not None:
                try:
                    _ts_save_df(cache_key, df, "timeseries_1h")
                except Exception as exc:
                    log.debug("timeseries cache save failed for %d: %s", item_id, exc)
            return item_id, df
        except Exception as exc:
            log.debug("timeseries fetch error for %d: %s", item_id, exc)
            return item_id, None

    done = 0
    effective_timeseries_limit = SCAN_TIMESERIES_N if timeseries_limit is None else timeseries_limit
    timeseries_ids = (
        candidate_ids
        if effective_timeseries_limit <= 0
        else candidate_ids[:effective_timeseries_limit]
    )
    scan_metrics["timeseries_requested"] = int(len(timeseries_ids))
    with ThreadPoolExecutor(max_workers=max(1, int(scan_workers))) as pool:
        futures = {pool.submit(_fetch, iid): iid for iid in timeseries_ids}
        for future in as_completed(futures):
            iid, df = future.result()
            done += 1
            if done % 25 == 0:
                _prog(f"Stat Engine: fetching timeseries {done}/{len(futures)}…")
            if df is not None and not df.empty:
                timeseries[iid] = df
    scan_metrics["timeseries_loaded"] = int(len(timeseries))
    scan_metrics["timeseries_missing"] = int(max(0, len(timeseries_ids) - len(timeseries)))

    _prog(f"Stat Engine: scoring {len(timeseries)} items with timeseries data…")

    # ── Score each candidate ──────────────────────────────────────────────────
    results: list[dict] = []
    for iid, ts_df in timeseries.items():
        try:
            row = candidates.loc[iid]
            limit  = int(row.get("limit") or 0)
            name   = str(row.get("name") or f"Item {iid}")
            if limit <= 0:
                continue
            score = score_item_routed(ts_df, iid, name, limit, capital)
            if score is not None:
                event_mult = _event_multiplier(event_cfg, ts_df)
                if event_mult > 1.0:
                    score["event_mode"] = "active"
                    score["event_mult"] = event_mult
                    score["expected_gp_24h"] = float(score.get("expected_gp_24h", 0.0)) * event_mult
                results.append(score)
        except Exception as exc:
            log.debug("scoring error for %d: %s", iid, exc)

    scan_metrics["scored_positive"] = int(len(results))
    if results:
        scan_metrics["avg_expected_gp_24h"] = float(np.mean([safe.get("expected_gp_24h", 0.0) for safe in results]))
        scan_metrics["avg_win_rate"] = float(np.mean([safe.get("win_rate", 0.0) for safe in results]))
        scan_metrics["avg_sharpe"] = float(np.mean([safe.get("sharpe", 0.0) for safe in results]))
    if metrics_cb is not None:
        try:
            metrics_cb(dict(scan_metrics))
        except Exception as exc:
            log.debug("metrics callback failed: %s", exc)

    results.sort(key=lambda x: x.get("expected_gp_24h", 0), reverse=True)
    _prog(f"Stat Engine: done — {len(results)} profitable items found.")
    return results[:top_n]
