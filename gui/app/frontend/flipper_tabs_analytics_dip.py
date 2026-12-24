from __future__ import annotations

import csv
import datetime as dt
import os
import threading
import time
import tkinter as tk
import webbrowser
from datetime import datetime
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from flipper_api_notifier import get_json
from flipper_utils import (
    extract_latest_df,
    extract_timeseries_df,
    ge_tax,
    humanize_time,
    make_slug,
    safe_float,
    safe_int,
)


HAS_STAT_ENGINE = False
_run_full_scan = None
_WikiClient = None
_ts_get_or_fetch = None


def set_runtime_flags(*, has_stat_engine: bool, run_full_scan, wiki_client_cls, ts_get_or_fetch) -> None:
    global HAS_STAT_ENGINE, _run_full_scan, _WikiClient, _ts_get_or_fetch
    HAS_STAT_ENGINE = bool(has_stat_engine)
    _run_full_scan = run_full_scan
    _WikiClient = wiki_client_cls
    _ts_get_or_fetch = ts_get_or_fetch


def setup_analytics_tab(self):
    """Analytics: Flip Predictor with GE-limit potential profit scoring."""
    frm = self.analytics_frame

    # ── Toolbar ───────────────────────────────────────────────────────
    toolbar = ttk.Frame(frm)
    toolbar.pack(fill="x", padx=10, pady=(8, 4))

    self.analytics_refresh_btn = ttk.Button(
        toolbar, text="Refresh Predictions", command=self.run_analytics_refresh
    )
    self.analytics_refresh_btn.pack(side="left", padx=4)

    ttk.Label(toolbar, text="  Timeframe:").pack(side="left")
    self.analytics_timeframe = tk.StringVar(value="5m")
    tf_cb = ttk.Combobox(
        toolbar, textvariable=self.analytics_timeframe,
        values=["Latest (real-time)", "5m", "1h"],
        state="readonly", width=14
    )
    tf_cb.pack(side="left", padx=4)

    ttk.Label(toolbar, text="  Top N:").pack(side="left")
    self.analytics_top_n = tk.IntVar(value=50)
    ttk.Spinbox(toolbar, from_=10, to=500, increment=10,
                textvariable=self.analytics_top_n, width=5).pack(side="left", padx=4)

    ttk.Label(toolbar, text="  Min volume:").pack(side="left")
    self.analytics_min_vol = tk.IntVar(value=5)
    ttk.Spinbox(toolbar, from_=0, to=9999, increment=5,
                textvariable=self.analytics_min_vol, width=6).pack(side="left", padx=4)

    self.analytics_status_lbl = ttk.Label(toolbar, text="")
    self.analytics_status_lbl.pack(side="left", padx=12)

    ttk.Button(toolbar, text="Update Cache",
               command=self.trigger_cache_update_ui).pack(side="left", padx=4)

    ttk.Label(toolbar, text="  Mode:").pack(side="left")
    ttk.Combobox(
        toolbar, textvariable=self.analytics_mode,
        values=["Fast Heuristic", "Stat Engine (timeseries)"],
        state="readonly", width=20
    ).pack(side="left", padx=4)

    ttk.Label(toolbar, text="  Capital (M gp):").pack(side="left")
    ttk.Spinbox(toolbar, from_=1, to=10000, increment=10,
                textvariable=self.analytics_capital, width=6).pack(side="left", padx=4)

    if not HAS_STAT_ENGINE:
        ttk.Label(toolbar, text="  ⚠ statsmodels/pyarrow missing").pack(side="left", padx=4)

    ttk.Separator(toolbar, orient="vertical").pack(side="left", fill="y", padx=6)
    self.analytics_auto_var = tk.BooleanVar(value=True)
    ttk.Checkbutton(toolbar, text="Auto (5m)", variable=self.analytics_auto_var,
                    command=self._analytics_auto_toggle).pack(side="left", padx=4)

    # ── Signal weight sliders ─────────────────────────────────────────
    weight_frame = ttk.LabelFrame(frm, text="Signal Weights  (Profit · Sell % · ROI · Volume)")
    weight_frame.pack(fill="x", padx=10, pady=(0, 4))
    for _wlabel, _wvar in [("Profit", self.signal_w0), ("Sell %", self.signal_w1),
                           ("ROI",    self.signal_w2), ("Volume", self.signal_w3)]:
        _wf = ttk.Frame(weight_frame)
        _wf.pack(side="left", expand=True, fill="x", padx=8, pady=2)
        ttk.Label(_wf, text=_wlabel).pack()
        ttk.Scale(_wf, from_=0.0, to=1.0, orient="horizontal",
                  variable=_wvar, length=120).pack()
        ttk.Label(_wf, textvariable=_wvar).pack()

    unified_weight_frame = ttk.LabelFrame(frm, text="Unified Blend Weights  (Dip · Snipe · Market Intel)")
    unified_weight_frame.pack(fill="x", padx=10, pady=(0, 4))
    for _wlabel, _wvar in [
        ("Dip", self.unified_w_dip),
        ("Snipe", self.unified_w_snipe),
        ("Market Intel", self.unified_w_mi),
    ]:
        _wf = ttk.Frame(unified_weight_frame)
        _wf.pack(side="left", expand=True, fill="x", padx=8, pady=2)
        ttk.Label(_wf, text=_wlabel).pack()
        ttk.Scale(_wf, from_=0.0, to=1.0, orient="horizontal",
                  variable=_wvar, length=140).pack()
        ttk.Label(_wf, textvariable=_wvar).pack()

    # ── Predictor treeview ────────────────────────────────────────────
    pred_cols = ("Item", "Buy Avg", "Sell (recv.)", "Margin (after tax)",
             "GE Limit", "Pot. Profit (k)", "% Sold", "Min Vol",
             "ROI %", "Trend", "Signal", "Confidence", "Score")
    tree_frm = ttk.Frame(frm)
    tree_frm.pack(fill="both", expand=True, padx=10, pady=(8, 6))

    pv = ttk.Scrollbar(tree_frm, orient="vertical")
    ph = ttk.Scrollbar(tree_frm, orient="horizontal")
    self.an_pred_tree = ttk.Treeview(
        tree_frm, columns=pred_cols, show="headings",
        yscrollcommand=pv.set, xscrollcommand=ph.set
    )
    pv.config(command=self.an_pred_tree.yview)
    ph.config(command=self.an_pred_tree.xview)

    pred_col_w = {
        "Item": 155, "Buy Avg": 85, "Sell (recv.)": 90,
        "Margin (after tax)": 110, "GE Limit": 70, "Pot. Profit (k)": 100,
        "% Sold": 70, "Min Vol": 70, "ROI %": 65, "Trend": 100, "Signal": 70, "Confidence": 80, "Score": 80,
    }
    for col in pred_cols:
        self.an_pred_tree.heading(
            col, text=col,
            command=lambda _c=col: self._an_pred_sort(_c)
        )
        self.an_pred_tree.column(col, width=pred_col_w.get(col, 80), anchor="center")

    self.an_pred_tree.grid(row=0, column=0, sticky="nsew")
    pv.grid(row=0, column=1, sticky="ns")
    ph.grid(row=1, column=0, sticky="ew")
    tree_frm.rowconfigure(0, weight=1)
    tree_frm.columnconfigure(0, weight=1)

    # Only two tiers — no grey
    self.an_pred_tree.tag_configure("s_high", foreground="#a6e3a1")
    self.an_pred_tree.tag_configure("s_med",  foreground="#f9e2af")
    self.an_pred_tree.tag_configure("trend_bull", foreground=self._TREND_TAG_COLORS["trend_bull"])
    self.an_pred_tree.tag_configure("trend_bear", foreground=self._TREND_TAG_COLORS["trend_bear"])
    self.an_pred_tree.tag_configure("trend_side", foreground=self._TREND_TAG_COLORS["trend_side"])
    self.an_pred_tree.tag_configure("trend_none", foreground=self._TREND_TAG_COLORS["trend_none"])

    # Right-click context menu
    self._an_ctx_menu = tk.Menu(self.an_pred_tree, tearoff=0)
    self._style_menu(self._an_ctx_menu)
    self._an_ctx_menu.add_command(label="Open Item Page",
                                  command=self._an_open_ge_tracker)
    self._an_ctx_menu.add_command(label="Open in Local Dashboard",
                                  command=self._an_open_local_dashboard)
    self._an_ctx_menu.add_command(label="Open in RuneLite plugin (faster with GE open)",
                                  command=self._an_send_to_plugin)
    self._an_ctx_menu.add_command(label="View Chart",
                                  command=self._an_view_chart)
    self._an_ctx_menu.add_command(label="Add to Market Intel…",
                      command=self._an_add_selected_to_market_intel)
    self._an_ctx_menu.add_separator()
    self._an_ctx_menu.add_command(label="Block this item",
                                  command=self._an_block_selected)
    self._an_block_menu_index = self._an_ctx_menu.index("end")
    self.an_pred_tree.bind("<Button-3>", self._an_show_ctx_menu)
    self.an_pred_tree.bind("<Button-1>", self._an_left_click)

    self._an_pred_sort_col = None
    self._an_pred_sort_asc = True
    self._analytics_auto_job: Optional[str] = None
    self._analytics_scan_inflight = False

def run_analytics_refresh(self):
    """Kick off background prediction fetch — dispatches on current mode."""
    if self._analytics_scan_inflight:
        self.analytics_status_lbl.config(text="Analytics scan already running…")
        return

    self.analytics_status_lbl.config(text="Fetching live prices…")
    self.analytics_refresh_btn.config(state="disabled")
    mode = self.analytics_mode.get() if hasattr(self, "analytics_mode") else "Fast Heuristic"
    self._analytics_scan_inflight = True
    if mode == "Stat Engine (timeseries)" and HAS_STAT_ENGINE:
        try:
            capital_gp = (safe_int(self.analytics_capital.get(), 100) if hasattr(self, "analytics_capital") else 100) * 1_000_000
        except Exception:
            capital_gp = 100 * 1_000_000
        try:
            top_n = safe_int(self.analytics_top_n.get(), 200)
        except Exception:
            top_n = 200
        threading.Thread(
            target=self._analytics_stat_engine_scan,
            args=(capital_gp, top_n),
            daemon=True,
        ).start()
    else:
        try:
            tf = str(self.analytics_timeframe.get())
        except Exception:
            tf = "5m"
        try:
            min_vol = safe_int(self.analytics_min_vol.get(), 0)
        except Exception:
            min_vol = 0
        try:
            top_n = safe_int(self.analytics_top_n.get(), 200)
        except Exception:
            top_n = 200
        try:
            weights = (
                safe_float(self.signal_w0.get(), 0.94),
                safe_float(self.signal_w1.get(), 0.03),
                safe_float(self.signal_w2.get(), 0.01),
                safe_float(self.signal_w3.get(), 0.02),
            )
        except Exception:
            weights = (0.94, 0.03, 0.01, 0.02)
        threading.Thread(
            target=self._analytics_compute_predictions,
            args=(tf, min_vol, top_n, weights),
            daemon=True,
        ).start()

def _analytics_auto_toggle(self):
    if getattr(self, "_analytics_auto_job", None):
        self.root.after_cancel(self._analytics_auto_job)
        self._analytics_auto_job = None
    if self.analytics_auto_var.get():
        self.run_analytics_refresh()
        self._analytics_auto_job = self.root.after(300_000, self._analytics_auto_tick)

def _analytics_auto_tick(self):
    if self.analytics_auto_var.get():
        self.run_analytics_refresh()
        self._analytics_auto_job = self.root.after(300_000, self._analytics_auto_tick)

def _analytics_compute_predictions(
    self,
    tf: str,
    min_vol: int,
    top_n: int,
    weights: Tuple[float, float, float, float],
):
    """Background: fetch API data for the selected timeframe, score items, push results to UI."""
    try:
        ua  = "RYUREXUltimateFlipper - Analytics"

        # Always fetch latest for insta-price consistency check
        latest_data = get_json("latest", ua).get("data", {})
        one_hour_data = get_json("1h", ua).get("data", {})

        avg_data, tf_label = self._analytics_select_avg_data(tf, ua, latest_data)

        # Build blocked id set from the shared blocklist
        blocked_ids = {b["id"] for b in self.blocklist}

        results = []

        for item in self.mapping:
            try:
                scored = self._analytics_score_item(item, latest_data, avg_data, one_hour_data, min_vol, blocked_ids)
                if scored:
                    results.append(scored)
            except Exception:
                continue

        if not results:
            self.root.after(0, lambda: self._analytics_populate_predictions([], tf_label))
            return

        results = self._analytics_rank_weighted_results(results, top_n, weights)

        self.root.after(0, lambda: self._analytics_populate_predictions(results, tf_label))
    except Exception as e:
        self.logger.exception("Prediction compute error: %s", e)
        self.root.after(0, lambda: self.analytics_status_lbl.config(text=f"Error: {e}"))
        self.root.after(0, lambda: setattr(self, "_analytics_scan_inflight", False))
        self.root.after(0, lambda: self.analytics_refresh_btn.config(state="normal"))

def _analytics_populate_predictions(self, results: list, tf_label: str = "5m"):
    """Populate the Flip Predictor treeview with scored results."""
    self.an_pred_tree.delete(*self.an_pred_tree.get_children())
    if not results:
        self.analytics_status_lbl.config(text="No results (try lowering Min volume or changing timeframe)")
        self._analytics_scan_inflight = False
        self.analytics_refresh_btn.config(state="normal")
        return

    for r in results:
        self.an_pred_tree.insert("", "end",
            iid=str(r["iid"]),
            values=self._analytics_prediction_row_values(r),
            tags=self._analytics_prediction_row_tag(r)
        )

    self.analytics_status_lbl.config(
        text=f"Showing {len(results)} items  │  timeframe: {tf_label}  │  "
             f"updated {datetime.now().strftime('%H:%M:%S')}")
    self._analytics_scan_inflight = False
    self.analytics_refresh_btn.config(state="normal")

def _analytics_populate_profit(self):
    pass  # removed — profit tracking lives in the Flip Tracker tab

def _an_pred_sort(self, col: str):
    """Sort Flip Predictor treeview by column (type-safe)."""
    items = [(self.an_pred_tree.set(k, col), k)
             for k in self.an_pred_tree.get_children("")]
    self._an_pred_sort_toggle_state(col)
    items.sort(key=lambda x: self._an_pred_sort_key(x[0]), reverse=not self._an_pred_sort_asc)
    for idx, (_, k) in enumerate(items):
        self.an_pred_tree.move(k, "", idx)

def _an_left_click(self, event):
    """Col-1 left-click opens GE Tracker for that item."""
    col = self.an_pred_tree.identify_column(event.x)
    row = self.an_pred_tree.identify_row(event.y)
    if not row or col != "#1":
        return
    try:
        self._an_open_ge_tracker_for_row(row)
    except Exception as e:
        self.logger.exception("Failed to open GE Tracker from analytics row click: %s", e)

def _an_open_ge_tracker(self):
    sel = self.an_pred_tree.selection()
    if not sel:
        return
    try:
        self._an_open_ge_tracker_for_row(sel[0])
    except Exception as e:
        self.logger.exception("Failed to open GE Tracker from analytics context menu: %s", e)

def _an_view_chart(self):
    sel = self.an_pred_tree.selection()
    if not sel:
        return
    try:
        iid = int(sel[0])
        threading.Thread(target=self.show_margin_chart, args=(iid,), daemon=True).start()
    except Exception as e:
        self.logger.exception("Failed to open analytics chart view: %s", e)

def _an_show_ctx_menu(self, event):
    """Show right-click context menu on the predictor tree."""
    row = self.an_pred_tree.identify_row(event.y)
    if not row:
        return
    self.an_pred_tree.selection_set(row)
    self._an_ctx_menu_configure_block_action(int(row))
    self._an_ctx_menu.tk_popup(event.x_root, event.y_root)

def _an_block_selected(self):
    """Add selected predictor item to the shared blocklist and remove it from the tree."""
    sel = self.an_pred_tree.selection()
    if not sel:
        return
    for row in sel:
        try:
            self._an_block_row(row)
        except Exception:
            continue
    self.save_config()

def _an_unblock_selected(self):
    """Remove selected predictor item from the shared blocklist."""
    sel = self.an_pred_tree.selection()
    if not sel:
        return
    for row in sel:
        try:
            self._an_unblock_row(row)
        except Exception:
            continue
    self.save_config()

def _analytics_stat_engine_scan(self, capital_gp: int, top_n: int):
    """Background: regime-aware stat-engine scan; populates Analytics treeview."""
    try:
        import time as _time
        blocked_ids = {safe_int(b.get("id"), 0) for b in self.blocklist if safe_int(b.get("id"), 0) > 0}
        blocked_sig = hash(tuple(sorted(blocked_ids)))
        world = getattr(self, "world", "main")  # HCW: OSRS | Hardcore Worlds switch in the bottom bar
        cache_key = (safe_int(capital_gp, 0), safe_int(top_n, 0), blocked_sig, world)
        cache_ttl_sec = 120
        # Use cached result if recent and same request scope
        if (
            self._se_cache
            and getattr(self, "_se_cache_key", None) == cache_key
            and (_time.time() - self._se_cache_ts) < cache_ttl_sec
        ):
            self.root.after(0, lambda: self._analytics_populate_stat_results(
                self._se_cache, cached=True))
            return

        self.root.after(0, lambda: self.analytics_status_lbl.config(
            text="Stat Engine: fetching mapping + aggregate prices…"))

        client     = _WikiClient(world)
        _pfx       = "" if world == "main" else f"{world}_"   # HCW: separate cache files per economy
        mapping_df = _ts_get_or_fetch(_pfx + "mapping", "mapping",      client.get_mapping)
        latest_df  = _ts_get_or_fetch(_pfx + "latest",  "latest",       client.get_latest)
        agg_df     = _ts_get_or_fetch(_pfx + "agg_1h",  "aggregate_1h", lambda: client.get_aggregate("1h"))

        def _prog(msg: str):
            self.root.after(0, lambda m=msg: self.analytics_status_lbl.config(text=m))

        results = _run_full_scan(
            capital     = capital_gp,
            mapping_df  = mapping_df,
            latest_df   = latest_df,
            agg_df      = agg_df,
            wiki_client = client,
            top_n       = top_n,
            blocked_ids = blocked_ids,
            progress_cb = _prog,
        )

        self._se_cache    = results
        self._se_cache_ts = _time.time()
        self._se_cache_key = cache_key
        self.root.after(0, lambda: self._analytics_populate_stat_results(results))

    except Exception as exc:
        self.logger.exception("Stat engine scan error: %s", exc)
        self.root.after(0, lambda: self.analytics_status_lbl.config(text=f"Stat Engine Error: {exc}"))
        self.root.after(0, lambda: setattr(self, "_analytics_scan_inflight", False))
        self.root.after(0, lambda: self.analytics_refresh_btn.config(state="normal"))

def _analytics_populate_stat_results(self, results: list, cached: bool = False):
    """Populate Analytics treeview with stat-engine regime+strategy results."""
    se_cols = (
        "Item", "Strategy", "Regime", "Exp GP/day",
        "Win Rate", "Sharpe", "Avg Hold (h)", "n Trades",
        "Buy Price", "Sell Target", "Z-Score",
    )
    # Reconfigure treeview columns for stat-engine view
    self.an_pred_tree.delete(*self.an_pred_tree.get_children())
    if list(self.an_pred_tree["columns"]) != list(se_cols):
        self.an_pred_tree["columns"] = se_cols
        se_widths = {
            "Item": 160, "Strategy": 90, "Regime": 100,
            "Exp GP/day": 100, "Win Rate": 75, "Sharpe": 70,
            "Avg Hold (h)": 85, "n Trades": 70,
            "Buy Price": 90, "Sell Target": 90, "Z-Score": 75,
        }
        for col in se_cols:
            self.an_pred_tree.heading(col, text=col,
                command=lambda _c=col: self._an_pred_sort(_c))
            self.an_pred_tree.column(col, width=se_widths.get(col, 85), anchor="center")
        self.an_pred_tree.tag_configure("mr",   foreground="#cba6f7")
        self.an_pred_tree.tag_configure("flip", foreground="#89dceb")

    if not results:
        self.analytics_status_lbl.config(text="Stat Engine: no profitable items found.")
        self._analytics_scan_inflight = False
        self.analytics_refresh_btn.config(state="normal")
        return

    for r in results:
        strategy = r.get("strategy", "flip")
        tag = "mr" if strategy == "mean_revert" else "flip"
        z   = r.get("current_z", float("nan"))
        self.an_pred_tree.insert("", "end", values=(
            r.get("item_name", ""),
            strategy,
            r.get("regime", "—"),
            f"{r.get('expected_gp_24h', 0):,.0f}",
            f"{r.get('win_rate', 0):.1%}",
            f"{r.get('sharpe', 0):.2f}",
            f"{r.get('avg_hold_hours', 0):.1f}",
            str(r.get("n_trades", 0)),
            f"{r.get('current_price', 0):,}",
            f"{r.get('sell_target', 0):,}",
            f"{z:.2f}" if z == z else "—",   # nan check
        ), tags=(tag,))

    cache_note = "  (cached)" if cached else ""
    self.analytics_status_lbl.config(
        text=f"Stat Engine: {len(results)} items  │  updated {datetime.now().strftime('%H:%M:%S')}{cache_note}")
    self._analytics_scan_inflight = False
    self.analytics_refresh_btn.config(state="normal")

def export_all_ge_items_csv(self):
    """Export all GE-tradable items (itemid, name, GE data) as CSV."""
    # Prompt for file location
    path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files", "*.csv"), ("All files", "*.*")], title="Export All GE Items as CSV")
    if not path:
        return
    # Fetch latest GE data
    ua = "UltimateFlipper/1.0 (by RYUREX)"
    ge_data = get_json("latest", ua).get("data", {})
    # Prepare header
    headers = ["item_id", "name", "low", "high", "avgLowPrice", "avgHighPrice", "lowPriceVolume", "highPriceVolume"]
    rows = self._build_ge_export_rows(ge_data)
    try:
        self._write_ge_export_csv(path, headers, rows)
        messagebox.showinfo("Export Complete", f"Exported {len(rows)} items to:\n{path}")
    except Exception as e:
        messagebox.showerror("Export Error", f"Failed to write CSV: {e}")

def update_data_cache(self) -> dict:
    """Fetch 5m/1h/24h/latest/mapping and write enriched CSVs to CACHE_DIR."""
    ua     = "RYUREXUltimateFlipper - CacheUpdate"
    ts_now = int(time.time())
    results = {}
    for endpoint in ["5m", "1h", "24h"]:
        try:
            count = self._update_timeseries_cache_endpoint(endpoint, ua, ts_now)
            if count is not None:
                results[endpoint] = count
        except Exception as e:
            self.logger.warning("Cache update failed for %s: %s", endpoint, e)
    try:
        count = self._update_latest_cache(ua)
        if count is not None:
            results["latest"] = count
    except Exception as e:
        self.logger.warning("Cache update failed for latest: %s", e)
    try:
        count = self._update_mapping_cache()
        if count is not None:
            results["mapping"] = count
    except Exception as e:
        self.logger.warning("Cache update failed for mapping: %s", e)
    return results

def _startup_cache_check(self):
    """Rebuild CSV cache in background if any file is missing or older than 6 hours."""
    STALE = 6 * 3600
    now   = time.time()
    for endpoint in ["5m", "1h", "24h", "latest"]:
        try:
            if self._cache_is_stale_or_missing(endpoint, now, STALE):
                self.logger.info("Cache stale/missing — rebuilding in background.")
                threading.Thread(target=self.update_data_cache, daemon=True).start()
                return
        except Exception:
            threading.Thread(target=self.update_data_cache, daemon=True).start()
            return

def trigger_cache_update_ui(self):
    """Run cache update in background and notify when done."""
    def _bg():
        res = self.update_data_cache()
        msg = self._cache_update_message(res)
        self.root.after(0, lambda: self._show_cache_update_result(msg))
    threading.Thread(target=_bg, daemon=True).start()

def setup_dip_tab(self):
    """Dip Alert: items where the instant buy price is below the hourly average."""
    frm = self.dip_frame
    self._dip_result_by_iid: Dict[int, Dict[str, Any]] = {}
    self._dip_selected_item_id: Optional[int] = None

    toolbar = ttk.Frame(frm)
    toolbar.pack(fill="x", padx=10, pady=(8, 4))

    self.dip_scan_btn = ttk.Button(toolbar, text="Scan Dips", command=self.run_dip_scan)
    self.dip_scan_btn.pack(side="left", padx=4)

    self.dip_auto_var = tk.BooleanVar(value=True)
    ttk.Checkbutton(toolbar, text="Auto (5m)", variable=self.dip_auto_var,
                    command=self._dip_auto_toggle).pack(side="left", padx=4)

    ttk.Label(toolbar, text="  Dip Sensitivity (alpha):").pack(side="left")
    self._dip_alpha_lbl = ttk.Label(toolbar, text=f"{self.dip_alpha.get():.3f}")
    self._dip_alpha_lbl.pack(side="left", padx=2)

    def _update_alpha(v):
        self._dip_alpha_lbl.config(text=f"{float(v):.3f}")

    ttk.Scale(toolbar, from_=1.00, to=1.10, orient="horizontal",
              variable=self.dip_alpha, length=160,
              command=_update_alpha).pack(side="left", padx=4)

    ttk.Label(toolbar, text="  Min ROI %:").pack(side="left")
    self.dip_min_roi = tk.DoubleVar(value=1.0)
    ttk.Spinbox(toolbar, from_=0.0, to=50.0, increment=0.5,
                textvariable=self.dip_min_roi, width=5, format="%.1f").pack(side="left", padx=4)

    self.dip_status_lbl = ttk.Label(toolbar, text="Click 'Scan Dips' to fetch live data.")
    self.dip_status_lbl.pack(side="left", padx=12)
    self._dip_auto_job: Optional[str] = None

    dip_cols = ("Item", "Buy Now", "1h Avg Low", "Profit/Unit", "Pot. Profit (k)",
            "Dip Score", "ROI %", "GE Limit", "Stars")
    tree_frm = ttk.Frame(frm)
    tree_frm.pack(fill="both", expand=True, padx=10, pady=(8, 6))

    pv = ttk.Scrollbar(tree_frm, orient="vertical")
    ph = ttk.Scrollbar(tree_frm, orient="horizontal")
    self.dip_tree = ttk.Treeview(
        tree_frm, columns=dip_cols, show="headings",
        yscrollcommand=pv.set, xscrollcommand=ph.set
    )
    pv.config(command=self.dip_tree.yview)
    ph.config(command=self.dip_tree.xview)

    dip_col_w = {
        "Item": 155, "Buy Now": 90, "1h Avg Low": 90, "Profit/Unit": 90,
        "Pot. Profit (k)": 105, "Dip Score": 85, "ROI %": 65, "GE Limit": 70, "Stars": 70,
    }
    for col in dip_cols:
        self.dip_tree.heading(col, text=col, command=lambda _c=col: self._dip_sort(_c))
        self.dip_tree.column(col, width=dip_col_w.get(col, 80), anchor="center")

    self.dip_tree.grid(row=0, column=0, sticky="nsew")
    pv.grid(row=0, column=1, sticky="ns")
    ph.grid(row=1, column=0, sticky="ew")
    tree_frm.rowconfigure(0, weight=1)
    tree_frm.columnconfigure(0, weight=1)

    self.dip_tree.tag_configure("flagged",   foreground="#a6e3a1")
    self.dip_tree.tag_configure("unflagged", foreground="#cdd6f4")
    self._dip_sort_col = None
    self._dip_sort_asc = True
    self._dip_scan_inflight = False
    self.dip_tree.bind("<Button-1>", self._dip_left_click)
    self.dip_tree.bind("<Button-3>", self._dip_right_click)

def run_dip_scan(self):
    if self._dip_scan_inflight:
        self.dip_status_lbl.config(text="Dip scan already running…")
        return

    try:
        alpha = safe_float(self.dip_alpha.get(), 1.02)
    except Exception:
        alpha = 1.02
    try:
        min_roi = safe_float(self.dip_min_roi.get(), 0.0)
    except Exception:
        min_roi = 0.0

    self._dip_scan_inflight = True
    self.dip_status_lbl.config(text="Fetching live data…")
    self.dip_scan_btn.config(state="disabled")
    threading.Thread(
        target=self._compute_dip_report,
        args=(alpha, min_roi),
        daemon=True,
    ).start()

def _dip_auto_toggle(self):
    self._cancel_dip_auto_job()
    if self.dip_auto_var.get():
        self.run_dip_scan()
        self._schedule_dip_auto_tick()

def _dip_auto_tick(self):
    if self.dip_auto_var.get():
        self.run_dip_scan()
        self._schedule_dip_auto_tick()

def _compute_dip_report(self, alpha: float, min_roi: float):
    """Background: fetch latest + 1h, compute dip scores."""
    try:
        ua = "RYUREXUltimateFlipper - DipAlert"
        latest_raw, hourly_raw, day_raw = self._fetch_dip_market_data(ua)
        blocked = {b["id"] for b in self.blocklist}

        results = []
        for item in self.mapping:
            try:
                row = self._compute_single_dip_row(item, latest_raw, hourly_raw, day_raw, blocked, alpha, min_roi)
                if row:
                    results.append(row)
            except Exception:
                continue

        results = self._dip_sort_results(results)
        self._send_dip_discord_alerts(results)
        self.root.after(0, lambda: self._dip_populate(results, alpha))
    except Exception as e:
        self.logger.exception("Dip scan error: %s", e)
        self.root.after(0, lambda: self.dip_status_lbl.config(text=f"Error: {e}"))
        self.root.after(0, lambda: setattr(self, "_dip_scan_inflight", False))
        self.root.after(0, lambda: self.dip_scan_btn.config(state="normal"))

def _dip_populate(self, results: list, alpha: float):
    self.dip_tree.delete(*self.dip_tree.get_children())
    self._dip_result_by_iid = {}
    self._dip_selected_item_id = None
    if not results:
        self.dip_status_lbl.config(text="No dips detected (try lowering alpha or Min ROI).")
        self._dip_scan_inflight = False
        self.dip_scan_btn.config(state="normal")
        return
    flagged = sum(1 for r in results if r["good"])
    self.dip_status_lbl.config(
        text=f"{len(results)} items  —  {flagged} flagged as dips  (alpha={alpha:.3f})"
    )
    for r in results:
        tag = "flagged" if r["good"] else "unflagged"
        self.dip_tree.insert("", "end", values=self._format_dip_tree_row(r), tags=(tag, str(r["iid"])))
        self._dip_result_by_iid[safe_int(r.get("iid"), 0)] = r
    self._dip_scan_inflight = False
    self.dip_scan_btn.config(state="normal")

def _dip_left_click(self, event):
    """Col-1 left-click opens the configured item page."""
    col = self.dip_tree.identify_column(event.x)
    row = self.dip_tree.identify_row(event.y)
    if not row or col != "#1":
        return
    try:
        name = self._dip_row_name(row)
        webbrowser.open(self._item_page_url(item_name=name, item_id=self._dip_row_item_id(row)))
    except Exception as e:
        self.logger.exception("Failed to open item page from dip row click: %s", e)

def _dip_right_click(self, event):
    row_id = self.dip_tree.identify_row(event.y)
    if not row_id:
        return
    self.dip_tree.selection_set(row_id)
    item_id: Optional[int] = None
    name = ""
    vals = self.dip_tree.item(row_id)["values"]
    if vals:
        name = str(vals[0])
    item_id = self._dip_row_item_id(row_id)
    menu = tk.Menu(self.root, tearoff=0)
    self._style_menu(menu)
    if item_id:
        menu.add_command(
            label="Open Item Page",
            command=lambda n=name, i=item_id: webbrowser.open(self._item_page_url(item_name=n, item_id=i)))
        menu.add_command(
            label="Open in RuneLite plugin (faster with GE open)",
            command=lambda n=name, i=item_id: self.send_item_to_plugin(i, n))
        menu.add_command(
            label="View Chart",
            command=lambda i=item_id: threading.Thread(
                target=self.show_margin_chart, args=(i,), daemon=True).start())
    menu.tk_popup(event.x_root, event.y_root)

def _dip_sort(self, col: str):
    items = [(self.dip_tree.set(k, col), k) for k in self.dip_tree.get_children("")]
    if self._dip_sort_col == col:
        self._dip_sort_asc = not self._dip_sort_asc
    else:
        self._dip_sort_col = col
        self._dip_sort_asc = True
    items.sort(key=lambda x: self._dip_sort_key(x[0]), reverse=not self._dip_sort_asc)
    for idx, (_, k) in enumerate(items):
        self.dip_tree.move(k, "", idx)

def apply_analytics_dip_overrides(cls) -> None:
    cls.setup_analytics_tab = setup_analytics_tab
    cls.run_analytics_refresh = run_analytics_refresh
    cls._analytics_auto_toggle = _analytics_auto_toggle
    cls._analytics_auto_tick = _analytics_auto_tick
    cls._analytics_compute_predictions = _analytics_compute_predictions
    cls._analytics_populate_predictions = _analytics_populate_predictions
    cls._analytics_populate_profit = _analytics_populate_profit
    cls._an_pred_sort = _an_pred_sort
    cls._an_left_click = _an_left_click
    cls._an_open_ge_tracker = _an_open_ge_tracker
    cls._an_view_chart = _an_view_chart
    cls._an_show_ctx_menu = _an_show_ctx_menu
    cls._an_block_selected = _an_block_selected
    cls._an_unblock_selected = _an_unblock_selected
    cls._analytics_stat_engine_scan = _analytics_stat_engine_scan
    cls._analytics_populate_stat_results = _analytics_populate_stat_results
    cls.export_all_ge_items_csv = export_all_ge_items_csv
    cls.update_data_cache = update_data_cache
    cls._startup_cache_check = _startup_cache_check
    cls.trigger_cache_update_ui = trigger_cache_update_ui
    cls.setup_dip_tab = setup_dip_tab
    cls.run_dip_scan = run_dip_scan
    cls._dip_auto_toggle = _dip_auto_toggle
    cls._dip_auto_tick = _dip_auto_tick
    cls._compute_dip_report = _compute_dip_report
    cls._dip_populate = _dip_populate
    cls._dip_left_click = _dip_left_click
    cls._dip_right_click = _dip_right_click
    cls._dip_sort = _dip_sort
