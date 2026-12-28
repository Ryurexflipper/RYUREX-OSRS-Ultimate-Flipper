from __future__ import annotations

import datetime as dt
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk
from typing import Any, Dict, List, Optional, Tuple

from flipper_api_notifier import get_json
from flipper_utils import make_slug, safe_float, safe_int


HAS_SNIPE = False
HAS_CONVERSION = False
_compute_snipe_candidates = None
_compute_conversions_fn = None


def set_runtime_flags(*, has_snipe: bool, has_conversion: bool, compute_snipe_candidates, compute_conversions_fn) -> None:
    global HAS_SNIPE, HAS_CONVERSION, _compute_snipe_candidates, _compute_conversions_fn
    HAS_SNIPE = bool(has_snipe)
    HAS_CONVERSION = bool(has_conversion)
    _compute_snipe_candidates = compute_snipe_candidates
    _compute_conversions_fn = compute_conversions_fn


def setup_snipe_tab(self):
    """Snipe Candidates: items sorted by time-since-last-trade (stalest first)."""
    frm = self.snipe_frame

    toolbar = ttk.Frame(frm)
    toolbar.pack(fill="x", padx=10, pady=(8, 4))

    self.snipe_run_btn = ttk.Button(toolbar, text="Find Snipe Candidates",
                                    command=self.run_snipe_scan)
    self.snipe_run_btn.pack(side="left", padx=4)

    ttk.Label(toolbar, text="  Min Price (k):").pack(side="left")
    self.snipe_min_price = tk.IntVar(value=200)
    ttk.Spinbox(toolbar, from_=0, to=1000000, increment=100,
                textvariable=self.snipe_min_price, width=7).pack(side="left", padx=4)

    ttk.Label(toolbar, text="  Max Price (k):").pack(side="left")
    self.snipe_max_price = tk.IntVar(value=0)
    ttk.Spinbox(toolbar, from_=0, to=10000000, increment=100,
            textvariable=self.snipe_max_price, width=7).pack(side="left", padx=4)

    ttk.Label(toolbar, text="  Max Vol/Hr:").pack(side="left")
    self.snipe_max_vol = tk.DoubleVar(value=50.0)
    ttk.Spinbox(toolbar, from_=0.1, to=10000, increment=5.0, format="%.1f",
                textvariable=self.snipe_max_vol, width=7).pack(side="left", padx=4)

    ttk.Label(toolbar, text="  Min Hours Ago:").pack(side="left")
    self.snipe_min_hours = tk.DoubleVar(value=0.0)
    ttk.Spinbox(toolbar, from_=0, to=720, increment=1,
                textvariable=self.snipe_min_hours, width=6).pack(side="left", padx=4)

    ttk.Label(toolbar, text="  Top N:").pack(side="left")
    self.snipe_top_n = tk.IntVar(value=100)
    ttk.Spinbox(toolbar, from_=10, to=500, increment=10,
                textvariable=self.snipe_top_n, width=6).pack(side="left", padx=4)

    self.snipe_auto_var = tk.BooleanVar(value=True)
    ttk.Checkbutton(toolbar, text="Auto (5m)", variable=self.snipe_auto_var,
                    command=self._snipe_auto_toggle).pack(side="left", padx=4)

    self.snipe_status_lbl = ttk.Label(toolbar, text="Click 'Find Snipe Candidates' to scan.")
    self.snipe_status_lbl.pack(side="left", padx=12)

    cols = ("Item", "Hours Ago", "Mid Price", "High", "Low",
            "Vol/Hr", "Spread %", "Net Profit/u", "ROI %", "Pot. Profit (k)", "GE Limit")
    tree_frm = ttk.Frame(frm)
    tree_frm.pack(fill="both", expand=True, padx=10, pady=(8, 6))

    pv = ttk.Scrollbar(tree_frm, orient="vertical")
    ph = ttk.Scrollbar(tree_frm, orient="horizontal")
    self.snipe_tree = ttk.Treeview(tree_frm, columns=cols, show="headings",
                                    yscrollcommand=pv.set, xscrollcommand=ph.set)
    pv.config(command=self.snipe_tree.yview)
    ph.config(command=self.snipe_tree.xview)

    col_w = {
        "Item": 185, "Hours Ago": 85, "Mid Price": 95,
        "High": 85, "Low": 85, "Vol/Hr": 70, "Spread %": 70,
        "Net Profit/u": 95, "ROI %": 63, "Pot. Profit (k)": 100, "GE Limit": 70,
    }
    for col in cols:
        self.snipe_tree.heading(col, text=col,
                                 command=lambda _c=col: self._snipe_sort(_c))
        self.snipe_tree.column(col, width=col_w.get(col, 80), anchor="center")

    self.snipe_tree.grid(row=0, column=0, sticky="nsew")
    pv.grid(row=0, column=1, sticky="ns")
    ph.grid(row=1, column=0, sticky="ew")
    tree_frm.rowconfigure(0, weight=1)
    tree_frm.columnconfigure(0, weight=1)

    self.snipe_tree.tag_configure("stale_24",  foreground="#f9e2af")
    self.snipe_tree.tag_configure("stale_12",  foreground="#f5c2e7")
    self.snipe_tree.tag_configure("stale_6",   foreground="#cdd6f4")
    self.snipe_tree.tag_configure("stale_low", foreground="#585b70")

    self.snipe_tree.bind("<Button-3>", self._snipe_right_click)
    self.snipe_tree.bind("<Double-1>", self._snipe_open_ge_tracker)

    self._snipe_data: list[dict] = []
    self._snipe_sort_col: Optional[str] = None
    self._snipe_sort_asc: bool = True
    self._snipe_auto_job = None
    self._snipe_scan_inflight = False

def _snipe_auto_toggle(self):
    self._cancel_snipe_auto_job()
    if self.snipe_auto_var.get():
        self.run_snipe_scan()
        self._schedule_snipe_auto_tick()

def _snipe_auto_tick(self):
    if self.snipe_auto_var.get():
        self.run_snipe_scan()
        self._schedule_snipe_auto_tick()

def run_snipe_scan(self):
    if self._snipe_scan_inflight:
        self.snipe_status_lbl.config(text="Snipe scan already running…")
        return

    blocked, min_price, max_price, max_vol, min_hrs, top_n = self._snipe_scan_params()
    self._snipe_scan_inflight = True
    self.snipe_status_lbl.config(text="Fetching data…")
    self.snipe_run_btn.config(state="disabled")
    threading.Thread(
        target=self._compute_snipe_report,
        args=(blocked, min_price, max_price, max_vol, min_hrs, top_n),
        daemon=True,
    ).start()

def _compute_snipe_report(
    self,
    blocked: set[int],
    min_price: int,
    max_price: Optional[int],
    max_vol: float,
    min_hrs: float,
    top_n: int,
):
    if not HAS_SNIPE:
        self.root.after(0, lambda: self.snipe_status_lbl.config(text="snipe module not available."))
        self.root.after(0, lambda: setattr(self, "_snipe_scan_inflight", False))
        self.root.after(0, lambda: self.snipe_run_btn.config(state="normal"))
        return
    try:
        ua = "RYUREXUltimateFlipper - SnipeCandidates"
        latest_raw = get_json("latest", ua).get("data", {})
        agg6h_raw  = get_json("6h",     ua).get("data", {})

        latest = self._build_snipe_latest_lookup(latest_raw)
        agg6h = self._build_snipe_agg6h_lookup(agg6h_raw)

        results = _compute_snipe_candidates(
            self.mapping, latest, agg6h,
            min_price=min_price, max_price=max_price, max_vol_hr=max_vol,
            min_hours_ago=min_hrs, top_n=top_n, blocklist=blocked,
        )
        self.root.after(0, lambda r=results: self._snipe_populate(r))
    except Exception as e:
        self.logger.exception("Snipe scan error: %s", e)
        msg = str(e)
        self.root.after(0, lambda m=msg: self.snipe_status_lbl.config(text=f"Error: {m}"))
        self.root.after(0, lambda: setattr(self, "_snipe_scan_inflight", False))
        self.root.after(0, lambda: self.snipe_run_btn.config(state="normal"))

def _snipe_populate(self, results: list[dict]):
    self._snipe_data = results
    tree = self.snipe_tree
    for row in tree.get_children():
        tree.delete(row)
    for r in results:
        tag = self._snipe_row_tag(r["hours_ago"])
        net_profit, roi_pct, pot_profit_k = self._snipe_row_profit_metrics(r)
        tree.insert(
            "",
            "end",
            values=self._format_snipe_tree_row(r, net_profit, roi_pct, pot_profit_k),
            tags=(tag, str(r["iid"])),
        )
    self.snipe_status_lbl.config(
        text=f"{len(results)} candidates — updated {dt.datetime.now().strftime('%H:%M:%S')}")
    self._snipe_scan_inflight = False
    self.snipe_run_btn.config(state="normal")

def _snipe_sort(self, col: str):
    if self._snipe_sort_col == col:
        self._snipe_sort_asc = not self._snipe_sort_asc
    else:
        self._snipe_sort_col = col
        self._snipe_sort_asc = False
    tree = self.snipe_tree
    rows = [(tree.set(c, col), c) for c in tree.get_children("")]

    def _cv(v: str):
        return self._snipe_sort_value(v)
    rows.sort(key=lambda x: _cv(x[0]), reverse=not self._snipe_sort_asc)
    for idx, (_, c) in enumerate(rows):
        tree.move(c, "", idx)

def _snipe_open_ge_tracker(self, _event=None):
    row_id = self._selected_snipe_row_id()
    if not row_id:
        return
    name = self._snipe_row_name(row_id)
    if name:
        webbrowser.open(self._item_page_url(item_name=name, item_id=self._snipe_row_item_id(row_id)))

def _snipe_chart(self, _event=None):
    row_id = self._selected_snipe_row_id()
    if not row_id:
        return
    iid = self._snipe_row_item_id(row_id)
    if iid is not None:
        threading.Thread(target=self.show_margin_chart, args=(iid,), daemon=True).start()

def _snipe_right_click(self, event):
    row_id = self.snipe_tree.identify_row(event.y)
    if not row_id:
        return
    self.snipe_tree.selection_set(row_id)
    item_id = self._snipe_row_item_id(row_id)
    name = self._snipe_row_name(row_id)
    menu = tk.Menu(self.root, tearoff=0)
    self._style_menu(menu)
    if item_id:
        menu.add_command(
            label="Open in RuneLite plugin (faster with GE open)",
            command=lambda i=item_id, n=name: self.send_item_to_plugin(i, n))
        menu.add_command(
            label="View Chart",
            command=lambda i=item_id: threading.Thread(
                target=self.show_margin_chart, args=(i,), daemon=True).start())
        menu.add_command(
            label="Add to Favorites",
            command=lambda i=item_id, n=name: self._snipe_add_fav(i, n))
        menu.add_command(
            label="Block Item",
            command=lambda i=item_id, n=name: self._snipe_block(i, n))
    menu.tk_popup(event.x_root, event.y_root)

def _snipe_add_fav(self, item_id: int, name: str):
    if item_id not in self.favorites:
        self.favorites.append(item_id)
        self.save_config()
        messagebox.showinfo("Favorites", f"{name} added to Favorites.")

def _snipe_block(self, item_id: int, name: str):
    if not any(b["id"] == item_id for b in self.blocklist):
        self.blocklist.append({"id": item_id, "name": name})
        self.save_config()
    # Remove the row from the snipe tree immediately
    for row in self.snipe_tree.get_children():
        for tag in self.snipe_tree.item(row, "tags"):
            try:
                if int(tag) == item_id:
                    self.snipe_tree.delete(row)
                    break
            except ValueError:
                continue

def setup_conversion_tab(self):
    """Conversion Arbitrage: potion decanting, armour sets, godsword assembly."""
    frm = self.conversion_frame

    toolbar = ttk.Frame(frm)
    toolbar.pack(fill="x", padx=10, pady=(8, 4))

    self.conv_run_btn = ttk.Button(toolbar, text="Run Conversion Scan",
                                   command=self.run_conversion_scan)
    self.conv_run_btn.pack(side="left", padx=4)

    self.conv_auto_var = tk.BooleanVar(value=True)
    ttk.Checkbutton(toolbar, text="Auto-refresh every", variable=self.conv_auto_var,
                    command=self._conv_auto_toggle).pack(side="left", padx=4)
    self.conv_auto_interval_sec = tk.IntVar(value=120)
    ttk.Spinbox(
        toolbar,
        from_=30,
        to=3600,
        increment=10,
        width=6,
        textvariable=self.conv_auto_interval_sec,
    ).pack(side="left", padx=(4, 2))
    ttk.Label(toolbar, text="sec").pack(side="left", padx=(0, 8))

    self.conv_status_lbl = ttk.Label(toolbar, text="Click 'Run Conversion Scan' to scan.")
    self.conv_status_lbl.pack(side="left", padx=12)

    self.conv_inner_nb = ttk.Notebook(frm)
    self.conv_inner_nb.pack(fill="both", expand=True, padx=10, pady=(4, 6))

    self.conv_ps_frame = ttk.Frame(self.conv_inner_nb)
    self.conv_sets_frame = ttk.Frame(self.conv_inner_nb)
    self.conv_craft_frame = ttk.Frame(self.conv_inner_nb)
    self.conv_alch_frame = ttk.Frame(self.conv_inner_nb)
    self.conv_herb_frame = ttk.Frame(self.conv_inner_nb)
    self.conv_inner_nb.add(self.conv_ps_frame, text="Potions & Saplings")
    self.conv_inner_nb.add(self.conv_sets_frame, text="Sets & Godswords")
    self.conv_inner_nb.add(self.conv_craft_frame, text="Crafting")
    self.conv_inner_nb.add(self.conv_alch_frame, text="High Alch")
    self.conv_inner_nb.add(self.conv_herb_frame, text="Herb")

    self._conv_filters: Dict[str, Dict[str, tk.Variable]] = {
        "ps_potions": {
            "min_profit_k": tk.IntVar(value=0),
            "min_roi": tk.DoubleVar(value=0.0),
            "min_profit_hr_k": tk.DoubleVar(value=0.0),
        },
        "ps_saplings": {
            "min_profit_k": tk.IntVar(value=0),
            "min_roi": tk.DoubleVar(value=0.0),
            "min_profit_hr_k": tk.DoubleVar(value=0.0),
        },
        "sets": {
            "min_profit_k": tk.IntVar(value=0),
            "min_roi": tk.DoubleVar(value=0.0),
            "min_profit_hr_k": tk.DoubleVar(value=0.0),
        },
        "craft": {
            "min_profit_k": tk.IntVar(value=0),
            "min_roi": tk.DoubleVar(value=0.0),
            "min_profit_hr_k": tk.DoubleVar(value=0.0),
        },
        "alch": {
            "min_profit_k": tk.IntVar(value=0),
            "min_roi": tk.DoubleVar(value=0.0),
            "min_profit_hr_k": tk.DoubleVar(value=0.0),
        },
        "herb": {
            "min_profit_k": tk.IntVar(value=0),
            "min_roi": tk.DoubleVar(value=0.0),
            "min_profit_hr_k": tk.DoubleVar(value=0.0),
        },
    }

    conv_filter_cfg = self.config.get("conversion_filters", {}) if isinstance(getattr(self, "config", None), dict) else {}
    if isinstance(conv_filter_cfg, dict):
        for key, filters in self._conv_filters.items():
            raw = conv_filter_cfg.get(key, {})
            if not isinstance(raw, dict):
                continue
            filters["min_profit_k"].set(max(0, safe_int(raw.get("min_profit_k"), 0)))
            filters["min_roi"].set(max(0.0, safe_float(raw.get("min_roi"), 0.0)))
            filters["min_profit_hr_k"].set(max(0.0, safe_float(raw.get("min_profit_hr_k"), 0.0)))

    def _add_filter_bar(parent: ttk.Frame, key: str) -> None:
        bar = ttk.Frame(parent)
        bar.pack(fill="x", padx=6, pady=(6, 4))
        ttk.Label(bar, text="Min Profit (k):").pack(side="left")
        ttk.Spinbox(
            bar, from_=0, to=100000, increment=50, width=7,
            textvariable=self._conv_filters[key]["min_profit_k"],
        ).pack(side="left", padx=(4, 8))
        ttk.Label(bar, text="Min ROI %:").pack(side="left")
        ttk.Spinbox(
            bar, from_=0, to=100, increment=0.5, format="%.1f", width=6,
            textvariable=self._conv_filters[key]["min_roi"],
        ).pack(side="left", padx=(4, 8))
        ttk.Label(bar, text="Min Profit/Hr (k):").pack(side="left")
        ttk.Spinbox(
            bar, from_=0, to=200000, increment=100, format="%.0f", width=8,
            textvariable=self._conv_filters[key]["min_profit_hr_k"],
        ).pack(side="left", padx=(4, 8))
        ttk.Button(bar, text="Apply", command=self.run_conversion_scan).pack(side="left")

    _add_filter_bar(self.conv_sets_frame, "sets")
    _add_filter_bar(self.conv_craft_frame, "craft")
    _add_filter_bar(self.conv_alch_frame, "alch")
    _add_filter_bar(self.conv_herb_frame, "herb")

    # Potions (top) + Saplings (bottom) inside Conversion tab
    ps_pane = ttk.PanedWindow(self.conv_ps_frame, orient="vertical")
    ps_pane.pack(fill="both", expand=True, padx=6, pady=(0, 6))

    pot_wrap = ttk.Frame(ps_pane)
    pot_wrap.rowconfigure(2, weight=1)
    pot_wrap.columnconfigure(0, weight=1)
    ttk.Label(pot_wrap, text="Potions", font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w")
    pot_filter = ttk.Frame(pot_wrap)
    pot_filter.grid(row=1, column=0, sticky="ew", pady=(2, 4))
    ttk.Label(pot_filter, text="Min Profit (k):").pack(side="left")
    ttk.Spinbox(pot_filter, from_=0, to=100000, increment=50, width=7,
            textvariable=self._conv_filters["ps_potions"]["min_profit_k"]).pack(side="left", padx=(4, 8))
    ttk.Label(pot_filter, text="Min ROI %:").pack(side="left")
    ttk.Spinbox(pot_filter, from_=0, to=100, increment=0.5, format="%.1f", width=6,
            textvariable=self._conv_filters["ps_potions"]["min_roi"]).pack(side="left", padx=(4, 8))
    ttk.Label(pot_filter, text="Min Profit/Hr (k):").pack(side="left")
    ttk.Spinbox(pot_filter, from_=0, to=200000, increment=100, format="%.0f", width=8,
            textvariable=self._conv_filters["ps_potions"]["min_profit_hr_k"]).pack(side="left", padx=(4, 8))
    ttk.Button(pot_filter, text="Apply", command=self.run_conversion_scan).pack(side="left")
    ps_pane.add(pot_wrap, weight=1)

    self.conv_ps_potions_tree = ttk.Treeview(pot_wrap, show="headings", height=8)
    self.conv_ps_potions_tree.grid(row=2, column=0, sticky="nsew")
    pot_cols = ("potion", "profit_after_tax", "roi", "buy3", "sell4", "cost", "return", "vol3", "vol4", "trend3", "trend4", "action")
    pot_headers = ["Potion", "Profit (After Tax)", "ROI %", "Buy (3)", "Sell (4)", "Cost", "Return", "Vol (3, 4h)", "Vol (4, 4h)", "Trend (3)", "Trend (4)", "Action"]
    pot_widths = [160, 120, 68, 86, 86, 98, 98, 92, 92, 102, 102, 78]
    self.conv_ps_potions_tree["columns"] = pot_cols
    for col, header, width in zip(pot_cols, pot_headers, pot_widths):
        self.conv_ps_potions_tree.heading(col, text=header)
        self.conv_ps_potions_tree.column(col, width=width, anchor="center")

    sap_wrap = ttk.Frame(ps_pane)
    sap_wrap.rowconfigure(2, weight=1)
    sap_wrap.columnconfigure(0, weight=1)
    ttk.Label(sap_wrap, text="Seed → Saplings", font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w")
    sap_filter = ttk.Frame(sap_wrap)
    sap_filter.grid(row=1, column=0, sticky="ew", pady=(2, 4))
    ttk.Label(sap_filter, text="Min Profit (k):").pack(side="left")
    ttk.Spinbox(sap_filter, from_=0, to=100000, increment=50, width=7,
            textvariable=self._conv_filters["ps_saplings"]["min_profit_k"]).pack(side="left", padx=(4, 8))
    ttk.Label(sap_filter, text="Min ROI %:").pack(side="left")
    ttk.Spinbox(sap_filter, from_=0, to=100, increment=0.5, format="%.1f", width=6,
            textvariable=self._conv_filters["ps_saplings"]["min_roi"]).pack(side="left", padx=(4, 8))
    ttk.Label(sap_filter, text="Min Profit/Hr (k):").pack(side="left")
    ttk.Spinbox(sap_filter, from_=0, to=200000, increment=100, format="%.0f", width=8,
            textvariable=self._conv_filters["ps_saplings"]["min_profit_hr_k"]).pack(side="left", padx=(4, 8))
    ttk.Button(sap_filter, text="Apply", command=self.run_conversion_scan).pack(side="left")
    ps_pane.add(sap_wrap, weight=1)

    self.conv_ps_sapling_tree = ttk.Treeview(sap_wrap, show="headings", height=8)
    self.conv_ps_sapling_tree.grid(row=2, column=0, sticky="nsew")
    sap_cols = ("tree", "profit_after_tax", "roi", "seed", "sap", "cost", "return", "vol_seed", "vol_sap", "trend_seed", "trend_sap", "action")
    sap_headers = ["Tree", "Profit (After Tax)", "ROI %", "Buy Seed", "Sell Sap", "Cost", "Return", "Vol Seed (4h)", "Vol Sap (4h)", "Trend (Seed)", "Trend (Sap)", "Action"]
    sap_widths = [120, 120, 68, 84, 84, 98, 98, 92, 92, 106, 106, 78]
    self.conv_ps_sapling_tree["columns"] = sap_cols
    for col, header, width in zip(sap_cols, sap_headers, sap_widths):
        self.conv_ps_sapling_tree.heading(col, text=header)
        self.conv_ps_sapling_tree.column(col, width=width, anchor="center")

    cols = (
        "Type", "Main Set", "Direction", "Components",
        "Buy Price", "Sell (Net)", "Vol/h", "Profit/Unit", "Profit/Hr (k)", "Trend", "ROI %"
    )
    col_ws = {
        "Type": 90,
        "Main Set": 180,
        "Direction": 100,
        "Components": 530,
        "Buy Price": 100,
        "Sell (Net)": 100,
        "Vol/h": 80,
        "Profit/Unit": 95,
        "Profit/Hr (k)": 110,
        "Trend": 110,
        "ROI %": 70,
    }
    tf = ttk.Frame(self.conv_sets_frame)
    tf.pack(fill="both", expand=True)
    pv2 = ttk.Scrollbar(tf, orient="vertical")
    ph2 = ttk.Scrollbar(tf, orient="horizontal")
    self.conv_sets_tree = ttk.Treeview(
        tf,
        columns=cols,
        show="tree headings",
        yscrollcommand=pv2.set,
        xscrollcommand=ph2.set,
    )
    pv2.config(command=self.conv_sets_tree.yview)
    ph2.config(command=self.conv_sets_tree.xview)
    self.conv_sets_tree.heading("#0", text="Breakdown")
    self.conv_sets_tree.column("#0", width=280, anchor="w")
    for col in cols:
        self.conv_sets_tree.heading(
            col,
            text=col,
            command=lambda _c=col, _t=self.conv_sets_tree: self._conv_sort(_t, _c),
        )
        anchor = "w" if col in ("Main Set", "Components") else "center"
        self.conv_sets_tree.column(col, width=col_ws.get(col, 80), anchor=anchor)
    self.conv_sets_tree.grid(row=0, column=0, sticky="nsew")
    pv2.grid(row=0, column=1, sticky="ns")
    ph2.grid(row=1, column=0, sticky="ew")
    tf.rowconfigure(0, weight=1)
    tf.columnconfigure(0, weight=1)
    self.conv_sets_tree.tag_configure("profit", foreground="#a6e3a1")
    self.conv_sets_tree.tag_configure("marginal", foreground="#f9e2af")
    self.conv_sets_tree.tag_configure("loss", foreground="#f38ba8")
    self.conv_sets_tree.bind("<Button-1>", self._on_conv_sets_click)

    # High Alch sub-tab tree
    alch_cols = ("Item", "Market Buy", "High Alch Val", "Nature Rune",
             "Profit/Alch", "Profit/Hr (k)", "Pot. Profit (k)", "Trend", "ROI %", "GE Limit")
    alch_col_w = {
        "Item": 155, "Market Buy": 90, "High Alch Val": 100, "Nature Rune": 90,
        "Profit/Alch": 85, "Profit/Hr (k)": 95, "Pot. Profit (k)": 100,
        "Trend": 110,
        "ROI %": 65, "GE Limit": 70,
    }
    _atf = ttk.Frame(self.conv_alch_frame)
    _atf.pack(fill="both", expand=True)
    _apv = ttk.Scrollbar(_atf, orient="vertical")
    _aph = ttk.Scrollbar(_atf, orient="horizontal")
    self.conv_alch_tree = ttk.Treeview(
        _atf, columns=alch_cols, show="headings",
        yscrollcommand=_apv.set, xscrollcommand=_aph.set)
    _apv.config(command=self.conv_alch_tree.yview)
    _aph.config(command=self.conv_alch_tree.xview)
    for col in alch_cols:
        self.conv_alch_tree.heading(
            col, text=col,
            command=lambda _c=col: self._conv_sort(self.conv_alch_tree, _c))
        self.conv_alch_tree.column(col, width=alch_col_w.get(col, 80), anchor="center")
    self.conv_alch_tree.grid(row=0, column=0, sticky="nsew")
    _apv.grid(row=0, column=1, sticky="ns")
    _aph.grid(row=1, column=0, sticky="ew")
    _atf.rowconfigure(0, weight=1)
    _atf.columnconfigure(0, weight=1)
    self.conv_alch_tree.tag_configure("profitable", foreground="#a6e3a1")
    self.conv_alch_tree.tag_configure("marginal",   foreground="#f9e2af")
    self.conv_alch_tree.bind("<Button-1>", self._on_conv_alch_click)

    # Herb sub-tab tree (same logic as Herb & Craft tab)
    herb_cols = ("Potion", "Grimy Herb", "Secondary",
                 "Herb Buy", "Sec Buy", "Finished Sell",
                 "Cost", "Profit/Dose", "Profit/Hr (k)", "Trend", "ROI %")
    _htf = ttk.Frame(self.conv_herb_frame)
    _htf.pack(fill="both", expand=True)
    _hpv = ttk.Scrollbar(_htf, orient="vertical")
    _hph = ttk.Scrollbar(_htf, orient="horizontal")
    self.conv_herb_tree = ttk.Treeview(
        _htf, columns=herb_cols, show="headings",
        yscrollcommand=_hpv.set, xscrollcommand=_hph.set)
    _hpv.config(command=self.conv_herb_tree.yview)
    _hph.config(command=self.conv_herb_tree.xview)
    herb_col_w = {
        "Potion": 155, "Grimy Herb": 160, "Secondary": 160,
        "Herb Buy": 78, "Sec Buy": 78, "Finished Sell": 100,
        "Cost": 80, "Profit/Dose": 88, "Profit/Hr (k)": 100, "Trend": 110, "ROI %": 68,
    }
    for col in herb_cols:
        self.conv_herb_tree.heading(
            col, text=col,
            command=lambda _c=col: self._herb_sort(self.conv_herb_tree, _c))
        self.conv_herb_tree.column(col, width=herb_col_w.get(col, 80), anchor="center")
    self.conv_herb_tree.grid(row=0, column=0, sticky="nsew")
    _hpv.grid(row=0, column=1, sticky="ns")
    _hph.grid(row=1, column=0, sticky="ew")
    _htf.rowconfigure(0, weight=1)
    _htf.columnconfigure(0, weight=1)
    self.conv_herb_tree.tag_configure("profit",   foreground="#a6e3a1")
    self.conv_herb_tree.tag_configure("marginal", foreground="#f9e2af")
    self.conv_herb_tree.tag_configure("loss",     foreground="#f38ba8")
    self.conv_herb_tree.bind("<Button-1>", self._on_conv_herb_click)

    # Crafting sub-tab tree (matches Sets & Godswords with expandable breakdown)
    craft_cols = (
        "Type", "Recipe", "Direction", "Components",
        "Buy Price", "Sell (Net)", "Vol/h", "Profit/Unit", "Profit/Hr (k)", "Trend", "ROI %"
    )
    _ctf = ttk.Frame(self.conv_craft_frame)
    _ctf.pack(fill="both", expand=True)
    _cpv = ttk.Scrollbar(_ctf, orient="vertical")
    _cph = ttk.Scrollbar(_ctf, orient="horizontal")
    self.conv_craft_tree = ttk.Treeview(
        _ctf, columns=craft_cols, show="tree headings",
        yscrollcommand=_cpv.set, xscrollcommand=_cph.set)
    _cpv.config(command=self.conv_craft_tree.yview)
    _cph.config(command=self.conv_craft_tree.xview)
    self.conv_craft_tree.heading("#0", text="Breakdown")
    self.conv_craft_tree.column("#0", width=280, anchor="w")
    craft_col_w = {
        "Type": 90,
        "Recipe": 190,
        "Direction": 100,
        "Components": 260,
        "Buy Price": 100,
        "Sell (Net)": 95,
        "Vol/h": 80,
        "Profit/Unit": 95,
        "Profit/Hr (k)": 110,
        "Trend": 110,
        "ROI %": 70,
    }
    for col in craft_cols:
        self.conv_craft_tree.heading(
            col, text=col,
            command=lambda _c=col: self._herb_sort(self.conv_craft_tree, _c))
        _anchor = "w" if col in ("Recipe", "Components") else "center"
        self.conv_craft_tree.column(col, width=craft_col_w.get(col, 80), anchor=_anchor)
    self.conv_craft_tree.grid(row=0, column=0, sticky="nsew")
    _cpv.grid(row=0, column=1, sticky="ns")
    _cph.grid(row=1, column=0, sticky="ew")
    _ctf.rowconfigure(0, weight=1)
    _ctf.columnconfigure(0, weight=1)
    self.conv_craft_tree.tag_configure("profit",   foreground="#a6e3a1")
    self.conv_craft_tree.tag_configure("marginal", foreground="#f9e2af")
    self.conv_craft_tree.tag_configure("loss",     foreground="#f38ba8")
    self.conv_craft_tree.bind("<Button-1>", self._on_conv_craft_click)

    self.conv_ps_potions_tree.bind("<Button-1>", self._on_conv_ps_potions_click)
    self.conv_ps_sapling_tree.bind("<Button-1>", self._on_conv_ps_saplings_click)

    self._conv_sets_row_item_id: Dict[str, int] = {}
    self._conv_alch_row_item_id: Dict[str, int] = {}
    self._conv_herb_row_item_id: Dict[str, int] = {}
    self._conv_craft_row_item_id: Dict[str, int] = {}
    self._conv_ps_potion_row_item_id: Dict[str, int] = {}
    self._conv_ps_sapling_row_item_id: Dict[str, int] = {}

    self._conv_auto_job = None
    self._conv_sort_state: dict = {}
    self._herb_sort_state: dict = {}
    self._conv_scan_inflight = False
    self._conv_scan_seq = 0
    self._conv_workers_pending = 0
    self._conv_last_auto_trigger_ts = 0.0

    # Apply trend tags to all conversion sub-tab trees
    for _tree in (
        self.conv_sets_tree, self.conv_alch_tree,
        self.conv_herb_tree, self.conv_craft_tree,
    ):
        self._configure_trend_tags(_tree)
    self._conv_scan_seq = 0
    self._conv_workers_pending = 0
    self._conv_last_auto_trigger_ts = 0.0

def _conv_auto_toggle(self):
    self._cancel_conv_auto_job()
    if self.conv_auto_var.get():
        self.run_conversion_scan()
        self._schedule_conv_auto_tick()

def _conv_auto_tick(self):
    if self.conv_auto_var.get():
        self.run_conversion_scan()
        self._schedule_conv_auto_tick()

def run_conversion_scan(self):
    try:
        if self._conv_scan_inflight:
            self.conv_status_lbl.config(text="Conversion scan already running…")
            return

        self._conv_scan_seq += 1
        scan_id = self._conv_scan_seq
        self._conv_scan_inflight = True
        self._conv_workers_pending = 3
        self.conv_status_lbl.config(text="Fetching live prices…")
        self.conv_run_btn.config(state="disabled")
        threading.Thread(
            target=self._compute_conversion_report,
            args=(scan_id,),
            daemon=True,
        ).start()
        threading.Thread(target=self._compute_conv_alch_report, args=(scan_id,), daemon=True).start()
        threading.Thread(
            target=self._compute_conv_herb_craft_report,
            args=(scan_id,),
            daemon=True,
        ).start()
    except Exception as e:
        self.logger.exception("Conversion scan launch error: %s", e)
        try:
            self._conv_scan_inflight = False
            self.conv_status_lbl.config(text=f"Error: {e}")
            self.conv_run_btn.config(state="normal")
        except Exception as ui_exc:
            self.logger.debug("Conversion scan UI reset failed: %s", ui_exc)

def _compute_conversion_report(self, scan_id: int):
    if not HAS_CONVERSION:
        self._conv_after_safe(
            lambda sid=scan_id: self._conversion_fail_ui(sid, "conversion module not available."),
            "conversion-unavailable",
        )
        return
    try:
        ua        = "RYUREXUltimateFlipper - Conversion"
        lat_raw   = get_json("latest", ua).get("data", {})
        agg1h_raw = get_json("1h",     ua).get("data", {})

        latest = self._conversion_int_lookup(lat_raw)
        agg1h = self._conversion_int_lookup(agg1h_raw)
        blocked = {b["id"] for b in self.blocklist}

        limits = {i["id"]: i.get("limit") or 0 for i in self.mapping}
        results = _compute_conversions_fn(latest, agg1h, self.item_name_map, blocked, limits)
        for row in results:
            row["trend"] = self._trend_from_raw(safe_int(row.get("output_id"), 0), lat_raw, agg1h_raw)
        filtered = [
            r for r in results
            if self._conv_pass_filters(
                "sets",
                safe_float(r.get("profit", 0.0), 0.0),
                safe_float(r.get("roi_pct", 0.0), 0.0),
                safe_float(r.get("profit_hr_k", 0.0), 0.0),
            )
        ]
        sets = self._conversion_sets_rows(filtered)
        if not self._conv_after_safe(
            lambda s=sets, sid=scan_id: self._conversion_populate(s, sid),
            "conversion-populate",
        ):
            self._conv_abort_scan(scan_id)
    except Exception as e:
        self.logger.exception("Conversion scan error: %s", e)
        msg = str(e)
        if not self._conv_after_safe(
            lambda sid=scan_id, m=msg: self._conversion_fail_ui(sid, f"Error: {m}"),
            "conversion-fail-ui",
        ):
            self._conv_scan_inflight = False

def _conversion_populate(self, sets: list[dict], scan_id: int):
    if scan_id != self._conv_scan_seq or not self._conv_ui_alive():
        return

    def _fill(tree, rows: list[dict]):
        for ch in tree.get_children():
            tree.delete(ch)
        self._conv_sets_row_item_id.clear()
        ranked_rows = sorted(rows, key=lambda r: safe_int(r.get("profit", 0)), reverse=True)
        for idx, r in enumerate(ranked_rows):
            try:
                parent_id = self._insert_conversion_set_row(tree, r, expand=(idx < 5))
                self._conv_sets_row_item_id[parent_id] = safe_int(r.get("output_id"), 0)
            except Exception:
                self.logger.exception("Failed to insert conversion row")
                continue

    try:
        _fill(self.conv_sets_tree, sets)
        if sets:
            top = max(sets, key=lambda x: safe_int(x.get("profit", 0), 0))
            self._send_conversion_top_notification(
                category_key="sets",
                item_name=str(top.get("name", "Set")),
                item_id=safe_int(top.get("output_id", 0), 0),
                profit_gp=safe_int(top.get("profit", 0), 0),
                roi_pct=safe_float(top.get("roi_pct", 0.0), 0.0),
                trend=str(top.get("trend", "🟡 Sideways")),
            )
        self.conv_status_lbl.config(
            text=f"{len(sets)} set/godsword conversions — "
                 f"updated {dt.datetime.now().strftime('%H:%M:%S')}")
        self._conv_mark_worker_done(scan_id)
    except Exception:
        self.logger.exception("Conversion populate UI error")
        self._conv_mark_worker_done(scan_id)

def _conv_sort(self, tree, col: str):
    key = (id(tree), col)
    asc = not self._conv_sort_state.get(key, False)
    self._conv_sort_state[key] = asc
    rows = [(tree.set(c, col), c) for c in tree.get_children("")]

    def _cv(v: str):
        return self._conv_sort_value(v)
    rows.sort(key=lambda x: _cv(x[0]), reverse=not asc)
    for idx, (_, c) in enumerate(rows):
        tree.move(c, "", idx)

def _compute_conv_alch_report(self, scan_id: int):
    """Background: compute High Alch profit data for the Conversion → High Alch sub-tab."""
    try:
        ua         = "RYUREXUltimateFlipper - ConvAlch"
        hourly_raw = get_json("1h",     ua).get("data", {})
        latest_raw = get_json("latest", ua).get("data", {})
        blocked    = {b["id"] for b in self.blocklist}

        nat_high = self._conv_alch_nat_price(hourly_raw, latest_raw)
        if nat_high <= 0:
            self._conv_after_safe(
                lambda sid=scan_id: self._conv_mark_worker_done(sid),
                "conv-alch-no-nat",
            )
            return

        results: list[dict] = []
        for item in self.mapping:
            try:
                row = self._compute_conv_alch_row(item, hourly_raw, latest_raw, blocked, nat_high)
                if row:
                    row["trend"] = self._trend_from_raw(safe_int(row.get("iid"), 0), latest_raw, hourly_raw)
                    if not self._conv_pass_filters(
                        "alch",
                        safe_float(row.get("profit_per_alch", 0.0), 0.0),
                        safe_float(row.get("roi", 0.0), 0.0),
                        safe_float(row.get("profit_per_hour", 0.0), 0.0),
                    ):
                        continue
                    results.append(row)
            except Exception:
                continue

        results.sort(key=lambda x: (x["profit_per_hour"], x["profit_per_alch"]), reverse=True)
        if not self._conv_after_safe(
            lambda r=results, n=nat_high, sid=scan_id: self._conv_alch_populate(r, n, sid),
            "conv-alch-populate",
        ):
            self._conv_abort_scan(scan_id)
    except Exception as e:
        self.logger.exception("Conv alch report error: %s", e)
        if not self._conv_after_safe(
            lambda sid=scan_id: self._conv_mark_worker_done(sid),
            "conv-alch-fail-mark-done",
        ):
            self._conv_scan_inflight = False

def _conv_alch_populate(self, results: list, nat_price: int, scan_id: int):
    """Populate Conversion → High Alch sub-tab."""
    if scan_id != self._conv_scan_seq or not self._conv_ui_alive():
        return
    try:
        self.conv_alch_tree.delete(*self.conv_alch_tree.get_children())
        self._conv_alch_row_item_id.clear()
        for r in results:
            tag = "profitable" if r["pot_profit"] >= 1000 else "marginal"
            iid = self.conv_alch_tree.insert("", "end", values=self._format_conv_alch_tree_row(r), tags=(tag,))
            self._conv_alch_row_item_id[iid] = safe_int(r.get("iid"), 0)
        if results:
            top = max(results, key=lambda x: safe_float(x.get("pot_profit", 0.0), 0.0))
            self._send_conversion_top_notification(
                category_key="alch",
                item_name=str(top.get("name", "High Alch")),
                item_id=safe_int(top.get("iid", 0), 0),
                profit_gp=int(max(0.0, safe_float(top.get("pot_profit", 0.0), 0.0) * 1000)),
                roi_pct=safe_float(top.get("roi", 0.0), 0.0),
                trend=str(top.get("trend", "🟡 Sideways")),
            )
        self._conv_mark_worker_done(scan_id)
    except Exception:
        self.logger.exception("Conversion high alch populate UI error")
        self._conv_mark_worker_done(scan_id)

def apply_snipe_conversion_overrides(cls) -> None:
    cls.setup_snipe_tab = setup_snipe_tab
    cls._snipe_auto_toggle = _snipe_auto_toggle
    cls._snipe_auto_tick = _snipe_auto_tick
    cls.run_snipe_scan = run_snipe_scan
    cls._compute_snipe_report = _compute_snipe_report
    cls._snipe_populate = _snipe_populate
    cls._snipe_sort = _snipe_sort
    cls._snipe_open_ge_tracker = _snipe_open_ge_tracker
    cls._snipe_chart = _snipe_chart
    cls._snipe_right_click = _snipe_right_click
    cls._snipe_add_fav = _snipe_add_fav
    cls._snipe_block = _snipe_block
    cls.setup_conversion_tab = setup_conversion_tab
    cls._conv_auto_toggle = _conv_auto_toggle
    cls._conv_auto_tick = _conv_auto_tick
    cls.run_conversion_scan = run_conversion_scan
    cls._compute_conversion_report = _compute_conversion_report
    cls._conversion_populate = _conversion_populate
    cls._conv_sort = _conv_sort
    cls._compute_conv_alch_report = _compute_conv_alch_report
    cls._conv_alch_populate = _conv_alch_populate
