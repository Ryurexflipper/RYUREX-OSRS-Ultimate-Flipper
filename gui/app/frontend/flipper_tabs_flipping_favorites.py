from __future__ import annotations

import csv
import datetime as dt
import math
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np

from flipper_api_notifier import get_json
from flipper_utils import (
    calculate_confidence,
    trade_quality as _trade_quality,
    calculate_price_stability,
    calculate_recommended_qty,
    choose_prices,
    estimate_sell_time,
    ge_tax,
    humanize_time,
    live_trend,
    make_slug,
    safe_float,
    safe_int,
)


FLIPPING_PANEL_DEFAULT_WIDTH = 280
FLIP_RESULTS_FIXED_N = 500


def setup_flipping_tab(self):
    main = ttk.Frame(self.flipping_frame)
    main.pack(fill="both", expand=True, padx=10, pady=10)

    self.flipping_paned = ttk.Panedwindow(main, orient="horizontal")
    self.flipping_paned.pack(fill="both", expand=True)

    left = ttk.LabelFrame(self.flipping_paned, text="Filters", padding=(10, 8, 10, 8))
    right = ttk.LabelFrame(self.flipping_paned, text="Results")
    self.flipping_filters_frame = left
    self.flipping_results_frame = right
    self.flipping_paned.add(left, weight=1)
    self.flipping_paned.add(right, weight=4)

    def _init_flipping_sash() -> None:
        try:
            requested = safe_int(self.config.get("flipping_filters_width", FLIPPING_PANEL_DEFAULT_WIDTH), FLIPPING_PANEL_DEFAULT_WIDTH)
            requested = self._clamp_flipping_panel_width(requested)
            self.flipping_paned.sashpos(0, requested)
        except Exception:
            self.logger.debug("Failed to initialize flipping pane sash", exc_info=True)

    self.root.after(0, _init_flipping_sash)

    search_frame = ttk.Frame(right)
    search_frame.pack(fill="x", padx=8, pady=5)
    ttk.Label(search_frame, text="Search:").pack(side="left", padx=(0,5))
    self.search_entry = ttk.Entry(search_frame, textvariable=self.search_var, width=50)
    self.search_entry.pack(side="left", fill="x", expand=True, padx=(0,8))
    self.search_var.trace_add("write", lambda *_: self.apply_all_filters())

    self.filter_label = ttk.Label(right, text="", foreground="#2ecc71")
    self.filter_label.pack(pady=2)

    lifecycle_frame = ttk.Frame(right)
    lifecycle_frame.pack(fill="x", padx=8, pady=(0, 4))
    self.offer_lifecycle_var = tk.StringVar(value="Lifecycle: loading…")
    self.offer_lifecycle_lbl = ttk.Label(lifecycle_frame, textvariable=self.offer_lifecycle_var, anchor="w")
    self.offer_lifecycle_lbl.pack(side="left", fill="x", expand=True)
    ttk.Button(
        lifecycle_frame,
        text="Refresh Lifecycle",
        width=18,
        command=self._refresh_offer_lifecycle_strip,
    ).pack(side="right", padx=(8, 0))

    tree_cont = ttk.Frame(right)
    tree_cont.pack(fill="both", expand=True)
    self.tree = ttk.Treeview(tree_cont, show="headings")
    self.tree.pack(side="left", fill="both", expand=True)
    v = ttk.Scrollbar(tree_cont, orient="vertical", command=self.tree.yview)
    v.pack(side="right", fill="y")
    h = ttk.Scrollbar(right, orient="horizontal", command=self.tree.xview)
    h.pack(side="bottom", fill="x")
    self.tree.configure(yscrollcommand=v.set, xscrollcommand=h.set)

    self.tree.bind("<Button-1>", self.on_tree_click)
    self.tree.bind("<ButtonRelease-1>", self.handle_sort_click)
    self.tree.bind("<Button-3>", self.show_flipping_menu)

    row = 0
    side_pad = 16

    preset_row = ttk.Frame(left)
    preset_row.grid(row=row, column=0, columnspan=3, pady=(8, 10), sticky="")

    preset_inner = ttk.Frame(preset_row)
    preset_inner.pack(anchor="center")

    ttk.Label(preset_inner, text="Preset:").pack(side="left", padx=(0, 6))
    self.preset_combo = ttk.Combobox(preset_inner, textvariable=self.preset_var,
                     values=self._preset_choices(),
                     state="readonly", width=17)
    self.preset_combo.pack(side="left")
    row += 1

    ttk.Button(left, text="Load Preset", command=self.load_preset).grid(row=row, column=0, columnspan=3, padx=side_pad, pady=(24,8), sticky="ew")
    row += 1
    ttk.Button(left, text="Save Preset", command=self.save_preset).grid(row=row, column=0, columnspan=3, padx=side_pad, pady=(0,8), sticky="ew")
    row += 1
    ttk.Button(left, text="Delete Preset", command=self.delete_preset).grid(row=row, column=0, columnspan=3, padx=side_pad, pady=(0,8), sticky="ew")
    row += 1
    ttk.Button(left, text="Edit Preset Filters", command=self.open_preset_filter_window).grid(row=row, column=0, columnspan=3, padx=side_pad, pady=(0,8), sticky="ew")
    row += 1

    age_block = ttk.Frame(left)
    age_block.grid(row=row, column=0, columnspan=3, padx=side_pad, pady=(4, 10), sticky="ew")

    ttk.Label(age_block, text="Data Age", anchor="center", justify="center").pack(anchor="center", pady=(0, 2))
    ttk.Label(age_block, text="Pick a time window", anchor="center", justify="center").pack(anchor="center", pady=(0, 4))

    age_center = ttk.Frame(age_block)
    age_center.pack(anchor="center")

    self._data_age_buttons: Dict[str, ttk.Button] = {}
    age_layout: List[str] = [
        "1m", "10m", "30m",
        "1hr", "4hr", "12hr",
        "1d", "1w", "1mo",
        "3mo", "6mo", "1y",
    ]
    for idx, label in enumerate(age_layout):
        btn = ttk.Button(
            age_center,
            text=label,
            width=5,
            padding=(2, 1),
            command=lambda l=label: self._set_data_age_preset(l),
        )
        btn.grid(row=idx // 3, column=idx % 3, padx=2, pady=2, sticky="ew")
        self._data_age_buttons[label] = btn

    for col in range(3):
        age_center.grid_columnconfigure(col, weight=1, uniform="agebtn")

    self.data_age_selected_lbl = ttk.Label(age_block, text="")
    self.data_age_selected_lbl.pack(anchor="center", pady=(4, 0))
    self._refresh_data_age_button_states()

    profit_block = ttk.Frame(left)
    profit_block.grid(row=row + 1, column=0, columnspan=3, padx=side_pad, pady=(2, 8), sticky="ew")
    ttk.Label(profit_block, text="Min Profit (After Tax, K)").pack(anchor="center")
    profit_inner = ttk.Frame(profit_block)
    profit_inner.pack(anchor="center", pady=(2, 0))
    self.min_est_profit_var = tk.StringVar(value="")
    self.min_est_profit_entry = ttk.Entry(profit_inner, textvariable=self.min_est_profit_var, width=10)
    self.min_est_profit_entry.pack(side="left", padx=(0, 4))
    ttk.Button(profit_inner, text="Apply", width=6, command=self._apply_min_est_profit_from_panel).pack(side="left")
    self.min_est_profit_entry.bind("<Return>", lambda _e: self._apply_min_est_profit_from_panel())
    self.min_est_profit_entry.bind("<FocusOut>", lambda _e: self._sync_min_est_profit_panel_from_preset())
    self._sync_min_est_profit_panel_from_preset()

    left.grid_rowconfigure(2000, weight=1)
    bottom_actions = ttk.Frame(left)
    bottom_actions.grid(row=3000, column=0, columnspan=3, sticky="sew", padx=side_pad, pady=(10, 6))
    ttk.Button(bottom_actions, text="Run Flip Finder", command=self.run_finder).pack(fill="x", pady=(0, 6))
    ttk.Button(bottom_actions, text="Clear All Filters", command=self.clear_all_filters).pack(fill="x", pady=(0, 6))
    ttk.Button(bottom_actions, text="Export to CSV", command=self.export_csv).pack(fill="x", pady=(0, 8))

    auto_outer = ttk.Frame(bottom_actions)
    auto_outer.pack(fill="x", pady=(0, 8))
    auto_inner = ttk.Frame(auto_outer)
    auto_inner.pack(anchor="center")
    self.flipping_filters_auto_frame = auto_inner
    self.auto_var = tk.BooleanVar(value=True)
    ttk.Checkbutton(auto_inner, text="Auto-refresh every", variable=self.auto_var, command=self.toggle_auto).pack(side="left")
    self.interval_entry = ttk.Entry(auto_inner, width=6)
    self.interval_entry.pack(side="left", padx=(5, 0))
    self.interval_entry.insert(0, "60")
    ttk.Label(auto_inner, text="seconds").pack(side="left", padx=(5, 0))

    left.grid_columnconfigure(0, weight=1)
    left.grid_columnconfigure(1, weight=0)
    left.grid_columnconfigure(2, weight=0)
    self._update_preset_state_label()

    def _configure_width_cap() -> None:
        try:
            required_width = 0
            if hasattr(self, "flipping_filters_frame"):
                self.flipping_filters_frame.update_idletasks()
                required_width = safe_int(self.flipping_filters_frame.winfo_reqwidth(), 0)
            if required_width <= 0 and hasattr(self, "flipping_filters_auto_frame"):
                self.flipping_filters_auto_frame.update_idletasks()
                required_width = safe_int(self.flipping_filters_auto_frame.winfo_reqwidth(), 0)
            self.flipping_filters_max_width = max(220, required_width + 10)
            self._enforce_flipping_panel_width()
        except Exception:
            self.logger.debug("Failed to configure flipping panel width cap", exc_info=True)

    self.flipping_paned.bind("<Configure>", self._enforce_flipping_panel_width, add="+")
    self.flipping_paned.bind("<ButtonPress-1>", self._on_flipping_paned_press, add="+")
    self.flipping_paned.bind("<B1-Motion>", self._on_flipping_paned_drag, add="+")
    self.flipping_paned.bind("<ButtonRelease-1>", self._on_flipping_paned_release, add="+")
    self.root.after(0, _configure_width_cap)
    self.root.after(0, self._refresh_offer_lifecycle_strip)

def get_col_name(self, col):
    col_map = {
        "#1": "item", "#2": "buy", "#3": "sell", "#4": "net_sell", "#5": "ppu",
        "#6": "limit", "#7": "gp", "#8": "profit_after_tax", "#9": "roi", "#10": "bvol", "#11": "svol",
        "#12": "quality", "#13": "time_sell", "#14": "trend", "#15": "block",
    }
    return col_map.get(col, None)

def show_flipping_menu(self, event):
    item = self.tree.identify_row(event.y)
    if not item: return
    values = self.tree.item(item, "values")
    name = values[0].split(" (ID ")[0]
    item_id = int(values[0].split(" (ID ")[1][:-1])
    col = self.tree.identify_column(event.x)
    col_name = self.get_col_name(col)
    menu = tk.Menu(self.root, tearoff=0)
    self._style_menu(menu)
    if col_name and col_name != "block":
        menu.add_command(label=f"Filter {col_name.capitalize()}", command=lambda c=col_name: self.open_filter_dialog(c))
    menu.add_separator()
    if item_id not in self.favorites:
        menu.add_command(label="Add to Favorites", command=lambda: self.add_to_favorites(item_id, name))
    if item_id not in [b["id"] for b in self.blocklist]:
        menu.add_command(label="Block Item", command=lambda: self.block_item(item_id, name))
    menu.add_command(label="Clear All Filters", command=self.clear_all_filters)
    menu.add_separator()
    menu.add_command(label="Open on ryurexflipper.bond",
        command=lambda: webbrowser.open(self._item_page_url(item_name=name, item_id=item_id, target="live-web")))
    menu.add_command(label="Open in Local Dashboard",
        command=lambda: webbrowser.open(self._item_page_url(item_name=name, item_id=item_id, target="local-web")))
    menu.add_command(label="Open in RuneLite plugin (faster with GE open)",
        command=lambda: self.send_item_to_plugin(item_id, name))
    menu.add_command(label="View Price Forecast",
        command=lambda: self.show_price_forecast(item_id, name))
    try:
        menu.tk_popup(event.x_root, event.y_root)
    finally:
        menu.grab_release()

def on_tree_click(self, event):
    try:
        col = self.tree.identify_column(event.x)
        item = self.tree.identify_row(event.y)
        if not item: return
        if col == "#1" and item in self.url_map:
            webbrowser.open(self.url_map[item])
        elif col == "#15":  # Block column
            values = self.tree.item(item, "values")
            name = values[0].split(" (ID ")[0]
            item_id = int(values[0].split(" (ID ")[1][:-1])
            self.block_item(item_id, name)
    except Exception as e:
        self.logger.exception("Error in on_tree_click: %s", e)

def load_preset(self):
    p = self.preset_var.get()
    presets = {**self._builtin_presets(), **self.custom_presets}

    if p == "Custom":
        self.preset_filters = {}
        self._sync_min_est_profit_panel_from_preset()
        self._update_preset_state_label()
        self.run_finder()
        return

    if p not in presets:
        return

    data = presets[p]

    # Apply basic settings
    self._set_core_filter_text("bank", str(safe_int(data.get("bank", "100000000"), 100_000_000) / 1_000_000))
    self._set_core_filter_text("aggr", data.get("aggr", "0.15"))
    self._set_core_filter_text("max_data_age_min", data.get("max_data_age_min", "10"))

    # use_tax_var fully removed

    # Hidden preset filters: auto-applied in get_filters().
    self.preset_filters = {
        "min_buy_price": data.get("min_buy_price"),
        "max_buy_price": data.get("max_buy_price"),
        "min_sell_price": data.get("min_sell_price"),
        "max_sell_price": data.get("max_sell_price"),
        "min_profit_unit": data.get("min_profit_unit"),
        "max_profit_unit": data.get("max_profit_unit"),
        "min_est_profit": data.get("min_est_profit"),
        "max_est_profit": data.get("max_est_profit"),
        "min_roi": data.get("min_roi"),
        "max_roi": data.get("max_roi"),
        "min_daily_vol": data.get("min_daily_vol", data.get("min_vol")),
        "max_daily_vol": data.get("max_daily_vol"),
        "min_qty": data.get("min_qty"),
        "max_qty": data.get("max_qty"),
    }
    self._sync_min_est_profit_panel_from_preset()
    self._update_preset_state_label()
    self.run_finder()

def open_filter_dialog(self, col: str):
    if col == "item":
        label_min = "Min Length:"
        label_max = "Max Length:"
    else:
        label_min = "Min:"
        label_max = "Max:"
    dialog = tk.Toplevel(self.root)
    dialog.title(f"Filter {col.capitalize()}")
    ttk.Label(dialog, text=label_min).pack(padx=10, pady=5)
    min_entry = ttk.Entry(dialog)
    min_entry.pack()
    ttk.Label(dialog, text=label_max).pack(padx=10, pady=5)
    max_entry = ttk.Entry(dialog)
    max_entry.pack()
    if col in self.column_filters:
        min_val, max_val = self.column_filters[col]
        if min_val is not None:
            min_entry.insert(0, str(min_val))
        if max_val is not None:
            max_entry.insert(0, str(max_val))
    def apply():
        min_val = safe_float(min_entry.get()) if col == "roi" else safe_int(min_entry.get()) if min_entry.get().strip() else None
        max_val = safe_float(max_entry.get()) if col == "roi" else safe_int(max_entry.get()) if max_entry.get().strip() else None
        if min_val is None and max_val is None:
            self.column_filters.pop(col, None)
        else:
            self.column_filters[col] = (min_val, max_val)
        self.update_filter_label()
        self.apply_all_filters()
        dialog.destroy()
    ttk.Button(dialog, text="Apply", command=apply).pack(pady=5)
    ttk.Button(dialog, text="Clear", command=lambda: (self.column_filters.pop(col, None), self.update_filter_label(), self.apply_all_filters(), dialog.destroy())).pack(pady=5)

def clear_all_filters(self):
    self.column_filters = {}
    self.search_var.set("")
    preset_filters = getattr(self, "preset_filters", {}) or {}
    has_active = any(v is not None and str(v) != "" for v in preset_filters.values()) if isinstance(preset_filters, dict) else False
    if has_active:
        self.preset_filters = {}
        if hasattr(self, "preset_var"):
            self.preset_var.set("Custom")
        self._sync_min_est_profit_panel_from_preset()
        self._update_preset_state_label()
        self.run_finder()
        return
    self.update_filter_label()
    self.apply_all_filters()

def update_filter_label(self):
    count = len(self.column_filters)
    self.filter_label.config(text=f"Active Filters: {count}" if count else "")

def _apply_base_result_filters(self) -> List[Dict[str, Any]]:
    blocked_ids = {b["id"] for b in self.blocklist}
    results = [r for r in self.all_results if r.get("id") not in blocked_ids]
    query = self.search_var.get().strip().lower()
    if query:
        results = [r for r in results if query in r["name"].lower()]
    return results

def _apply_single_column_filter(
    self,
    results: List[Dict[str, Any]],
    col: str,
    min_val: Optional[float],
    max_val: Optional[float],
) -> List[Dict[str, Any]]:
    if col == "item":
        if min_val is not None:
            results = [r for r in results if len(r["name"]) >= min_val]
        if max_val is not None:
            results = [r for r in results if len(r["name"]) <= max_val]
        return results
    if col == "buy":
        return [r for r in results if (min_val is None or r.get("buy", 0) >= min_val) and (max_val is None or r.get("buy", 0) <= max_val)]
    if col == "sell":
        return [r for r in results if (min_val is None or r.get("sell", 0) >= min_val) and (max_val is None or r.get("sell", 0) <= max_val)]
    if col == "ppu":
        return [r for r in results if (min_val is None or r.get("profit_unit", 0) >= min_val) and (max_val is None or r.get("profit_unit", 0) <= max_val)]
    if col in ("qty", "limit"):
        key = "limit" if col == "limit" else "qty"
        return [r for r in results if (min_val is None or r.get(key, 0) >= min_val) and (max_val is None or r.get(key, 0) <= max_val)]
    if col == "gp":
        return [r for r in results if (min_val is None or (r.get("buy", 0) * r.get("qty", 0)) >= min_val) and (max_val is None or (r.get("buy", 0) * r.get("qty", 0)) <= max_val)]
    if col == "est":
        return [r for r in results if (min_val is None or r.get("est_profit", 0) >= min_val) and (max_val is None or r.get("est_profit", 0) <= max_val)]
    if col == "roi":
        return [r for r in results if (min_val is None or r.get("roi_pct", 0) >= min_val) and (max_val is None or r.get("roi_pct", 0) <= max_val)]
    if col == "bvol":
        return [r for r in results if (min_val is None or r.get("vol_buy", 0) >= min_val) and (max_val is None or r.get("vol_buy", 0) <= max_val)]
    if col == "svol":
        return [r for r in results if (min_val is None or r.get("vol_sell", 0) >= min_val) and (max_val is None or r.get("vol_sell", 0) <= max_val)]
    return results

def apply_all_filters(self):
    try:
        results = self._apply_base_result_filters()
        for col, (min_val, max_val) in self.column_filters.items():
            results = self._apply_single_column_filter(results, col, min_val, max_val)
        self.filtered_results = results
        self.display_results(results)
    except Exception as e:
        self.logger.exception("Error in apply_all_filters: %s", e)

def _flip_sort_value(self, row: Dict[str, Any], col_name: str) -> Any:
    try:
        if col_name == "item":
            return row.get("name", "").lower()
        if col_name == "buy":
            return row.get("buy", 0) or 0
        if col_name == "sell":
            return row.get("sell", 0) or 0
        if col_name == "ppu":
            return row.get("profit_unit", 0) or 0
        if col_name == "qty":
            return row.get("qty", 0) or 0
        if col_name == "gp":
            return (row.get("buy", 0) or 0) * (row.get("limit", 0) or row.get("qty", 0) or 0)
        if col_name == "est":
            return row.get("est_profit", 0) or 0
        if col_name == "roi":
            return row.get("roi_pct", 0) or 0
        if col_name == "bvol":
            return row.get("vol_buy", 0) or 0
        if col_name == "svol":
            return row.get("vol_sell", 0) or 0
        if col_name == "confidence":
            return row.get("confidence", 0.0) or 0.0
        if col_name == "quality":
            return row.get("quality_score", 0) or 0
        if col_name == "net_sell":
            return row.get("net_sell", 0) or 0
        if col_name == "limit":
            return row.get("limit", 0) or 0
        if col_name == "time_sell":
            return row.get("sell_time", "") or ""
        if col_name == "profit_after_tax":
            return (row.get("profit_unit", 0) or 0) * (row.get("limit", 0) or row.get("qty", 0) or 0)
        return 0
    except TypeError:
        return 0

def handle_sort_click(self, event):
    try:
        col = self.tree.identify_column(event.x)
        if col and self.tree.identify_region(event.x, event.y) == "heading":
            col_name = self.get_col_name(col)
            if not col_name: return
            reverse = getattr(self, f"{col_name}_reverse", False)
            reverse = not reverse
            setattr(self, f"{col_name}_reverse", reverse)
            self.filtered_results.sort(
                key=lambda row: self._flip_sort_value(row, col_name),
                reverse=reverse,
            )
            self.display_results(self.filtered_results)
    except Exception as e:
        self.logger.exception("Error in handle_sort_click: %s", e)

def toggle_auto(self):
    if self.auto_var.get():
        self.auto_refresh()
    else:
        if hasattr(self, "auto_job"):
            self.root.after_cancel(self.auto_job)

def auto_refresh(self):
    if not self.auto_var.get(): return
    try:
        interval = max(30, int(self.interval_entry.get() or "60")) * 1000
    except Exception:
        interval = 60000
    self.run_finder()
    self.auto_job = self.root.after(interval, self.auto_refresh)

def run_finder(self):
    try:
        self.save_config()
        filters = self.get_filters()
        self.tree.delete(*self.tree.get_children())
        top, _ = self.calculate_flips(filters)
        preset_name = self.preset_var.get().strip() if hasattr(self, "preset_var") else "Custom"

        min_target = max(20, min(120, safe_int(filters.get("n", 100), 100)))
        if preset_name not in ("", "Custom") and len(top) < min_target:
            top = self._run_multi_variant_core_scan(filters, top)

        if not top:
            relaxed_filters, did_relax = self._relax_preset_filters_for_retry(filters)
            if did_relax:
                top, _ = self.calculate_flips(relaxed_filters)
                if top and hasattr(self, "preset_state_label"):
                    self.preset_state_label.config(text=f"{self.preset_var.get()} (auto-relaxed)")
        self.all_results = top
        self.apply_all_filters()
        self._refresh_offer_lifecycle_strip()
    except Exception as e:
        messagebox.showerror("Error", f"Failed: {e}")

def _run_multi_variant_core_scan(self, base_filters: Dict[str, Any], seed_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    variants = self._build_core_variant_filters_for_retry(base_filters)
    if not variants:
        return seed_rows

    merged: Dict[int, Dict[str, Any]] = {}
    for row in seed_rows:
        item_id = safe_int(row.get("id"), 0)
        if item_id > 0:
            merged[item_id] = row

    target_n = max(200, safe_int(base_filters.get("n", 200), 200))
    for vf in variants:
        rows, _ = self.calculate_flips(vf)
        for row in rows:
            item_id = safe_int(row.get("id"), 0)
            if item_id <= 0:
                continue
            prev = merged.get(item_id)
            if not prev:
                merged[item_id] = row
                continue
            prev_score = safe_float(prev.get("score", 0.0), 0.0)
            row_score = safe_float(row.get("score", 0.0), 0.0)
            prev_profit = safe_int(prev.get("est_profit", 0), 0)
            row_profit = safe_int(row.get("est_profit", 0), 0)
            if (row_score, row_profit) > (prev_score, prev_profit):
                merged[item_id] = row

        if len(merged) >= target_n:
            break

    merged_rows = list(merged.values())
    merged_rows.sort(
        key=lambda row: (
            safe_float(row.get("score", 0.0), 0.0),
            safe_int(row.get("est_profit", 0), 0),
            safe_float(row.get("roi_pct", 0.0), 0.0),
        ),
        reverse=True,
    )
    return merged_rows[:target_n]

def _build_core_variant_filters_for_retry(self, base_filters: Dict[str, Any]) -> List[Dict[str, Any]]:
    try:
        preset_name = self.preset_var.get().strip() if hasattr(self, "preset_var") else "Custom"
    except Exception:
        preset_name = "Custom"

    if preset_name in ("", "Custom") or not isinstance(base_filters, dict):
        return []

    base_n = max(50, safe_int(base_filters.get("n", 100), 100))
    base_aggr = max(0.0, min(0.5, safe_float(base_filters.get("aggr", 0.10), 0.10)))
    base_min_vol = max(0, safe_int(base_filters.get("min_vol_24h", 0), 0))
    base_age = max(5, safe_int(base_filters.get("max_data_age_min", 10), 10))

    variant_profiles: List[Tuple[float, int, float, float]] = [
        (0.70, max(base_age, 20), 0.03, 1.20),
        (0.45, max(base_age, 40), 0.07, 1.50),
        (0.25, max(base_age, 60), 0.11, 2.00),
    ]

    variants: List[Dict[str, Any]] = []
    for vol_scale, age_min, aggr_delta, n_scale in variant_profiles:
        vf = dict(base_filters)
        vf["min_vol_24h"] = int(base_min_vol * vol_scale)
        vf["max_data_age_min"] = int(age_min)
        vf["aggr"] = round(max(0.0, min(0.5, base_aggr + aggr_delta)), 3)
        vf["n"] = int(max(base_n, min(400, int(base_n * n_scale))))
        variants.append(vf)
    return variants

def _relax_preset_filters_for_retry(self, filters: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
    try:
        preset_name = getattr(self, "preset_var", None).get() if hasattr(self, "preset_var") else "Custom"
    except Exception:
        preset_name = "Custom"

    if not isinstance(filters, dict):
        return filters, False
    if preset_name in ("", "Custom"):
        return filters, False

    active = getattr(self, "preset_filters", {}) or {}
    has_active = any(v is not None and str(v) != "" for v in active.values()) if isinstance(active, dict) else False
    if not has_active:
        return filters, False

    relaxed = dict(filters)
    changed = False

    min_profit_unit = relaxed.get("min_profit_unit")
    if min_profit_unit is not None:
        relaxed["min_profit_unit"] = max(0, int(min_profit_unit * 0.4))
        changed = True

    min_est_profit = relaxed.get("min_est_profit")
    if min_est_profit is not None:
        relaxed["min_est_profit"] = max(0, int(min_est_profit * 0.5))
        changed = True

    min_roi = relaxed.get("min_roi")
    if min_roi is not None:
        relaxed["min_roi"] = max(0.0, float(min_roi) * 0.5)
        changed = True

    min_daily_vol = relaxed.get("min_daily_vol")
    if min_daily_vol is not None:
        relaxed["min_daily_vol"] = max(0, int(min_daily_vol * 0.5))
        changed = True

    min_vol_24h = relaxed.get("min_vol_24h")
    if min_vol_24h is not None:
        relaxed["min_vol_24h"] = max(0, int(min_vol_24h * 0.5))
        changed = True

    max_data_age_min = relaxed.get("max_data_age_min")
    if max_data_age_min is not None and int(max_data_age_min) < 30:
        relaxed["max_data_age_min"] = 30
        changed = True

    return relaxed, changed

def get_filters(self) -> dict:
    # More permissive defaults
    f = {
        "bank": safe_int(self._get_core_filter_text("bank", "1000000000"), 1_000_000_000),
        "n": FLIP_RESULTS_FIXED_N,
        "aggr": max(0.0, min(0.5, safe_float(self._get_core_filter_text("aggr", "0.10"), 0.10))),
        "min_vol_24h": 0,
        "use_tax": self.config.get("use_tax", True),
        "max_data_age_min": safe_int(self._get_core_filter_text("max_data_age_min", "30"), 30),
    }
    preset_filters = getattr(self, "preset_filters", {}) or {}
    for k in [
        "min_buy_price", "max_buy_price", "min_sell_price", "max_sell_price",
        "min_profit_unit", "max_profit_unit", "min_roi", "max_roi",
        "min_est_profit", "max_est_profit",
        "min_daily_vol", "max_daily_vol", "min_qty", "max_qty",
    ]:
        v = preset_filters.get(k)
        if v is None or v == "":
            f[k] = None
        elif k in ("min_roi", "max_roi"):
            f[k] = safe_float(v)
        else:
            f[k] = safe_int(v)
    # est_enable and related fields removed
    return f

def _fetch_flip_market_data(self, ua: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any], Dict[str, Any]]:
    mapping = get_json("mapping", ua)
    latest = get_json("latest", ua).get("data", {})
    try:
        daily = get_json("24h", ua).get("data", {})
    except Exception:
        daily = get_json("5m", ua).get("data", {})
    return mapping, latest, daily

def _get_momentum_adjustment(self, item_id: int) -> Tuple[str, float, float]:
    trend_label: str = ""
    rsi_14: float = -1.0
    multiplier: float = 1.0
    try:
        # momentum_data holds main-game prices only, and is old when the collector has been off
        if self.conn and getattr(self, "world", "main") == "main":
            _mcur = self.conn.cursor()
            _mcur.execute(
                "SELECT trend, rsi_14 FROM momentum_data WHERE item_id = ? AND last_updated >= datetime('now', '-1 day')",
                (item_id,),
            )
            _mom = _mcur.fetchone()
            if _mom:
                trend_label = _mom[0] or ""
                rsi_14 = float(_mom[1]) if _mom[1] is not None else -1.0
                _mult = 1.25 if trend_label == "bullish" else 0.75 if trend_label == "bearish" else 1.0
                _penalty = 0.9 if rsi_14 > 70 else 1.0
                multiplier = _mult * _penalty
    except Exception:
        self.logger.debug("Momentum multiplier unavailable for item %s", item_id, exc_info=True)
    return trend_label, rsi_14, multiplier

def _passes_flip_price_profit_filters(
    self,
    f: Dict[str, Any],
    buy: int,
    sell: int,
    profit: int,
    roi: float,
    est_profit: int,
) -> bool:
    if f.get("min_buy_price") is not None and buy < f.get("min_buy_price"):
        return False
    if f.get("max_buy_price") is not None and buy > f.get("max_buy_price"):
        return False
    if f.get("min_sell_price") is not None and sell < f.get("min_sell_price"):
        return False
    if f.get("max_sell_price") is not None and sell > f.get("max_sell_price"):
        return False
    if f.get("min_profit_unit") is not None and profit < f.get("min_profit_unit"):
        return False
    if f.get("max_profit_unit") is not None and profit > f.get("max_profit_unit"):
        return False
    if f.get("min_roi") is not None and roi < f.get("min_roi"):
        return False
    if f.get("max_roi") is not None and roi > f.get("max_roi"):
        return False
    if f.get("min_est_profit") is not None and est_profit < f.get("min_est_profit"):
        return False
    if f.get("max_est_profit") is not None and est_profit > f.get("max_est_profit"):
        return False
    return True

def _build_flip_row(
    self,
    item: Dict[str, Any],
    latest_row: Dict[str, Any],
    daily_row: Dict[str, Any],
    f: Dict[str, Any],
    now_ts: int,
) -> Optional[Dict[str, Any]]:
    debug_reasons: List[str] = []
    iid = item["id"]
    limit = safe_int(item.get("limit", 0))
    if limit <= 0:
        debug_reasons.append("limit <= 0")
        return None

    high = safe_int(latest_row.get("high"))
    low = safe_int(latest_row.get("low"))
    if not (high > 0 and low > 0 and high > low):
        debug_reasons.append(f"bad prices: high={high}, low={low}")
        return None

    max_age_sec = f.get("max_data_age_min", 10) * 60
    low_time = safe_int(latest_row.get("lowTime", 0))
    high_time = safe_int(latest_row.get("highTime", 0))
    if max_age_sec > 0 and low_time and high_time:
        if (now_ts - low_time) > max_age_sec or (now_ts - high_time) > max_age_sec:
            debug_reasons.append("stale data")
            return None

    buy, sell = choose_prices(low, high, f["aggr"])
    if sell <= buy:
        debug_reasons.append(f"sell <= buy: {sell} <= {buy}")
        return None

    tax = ge_tax(sell) if f["use_tax"] else 0
    profit = sell - buy - tax
    if profit <= 0:
        debug_reasons.append(f"profit <= 0: {profit}")
        return None

    vol_buy = safe_int(daily_row.get("lowPriceVolume") or daily_row.get("volume", 0))
    vol_sell = safe_int(daily_row.get("highPriceVolume") or daily_row.get("volume", 0))
    vol = min(vol_buy, vol_sell) if vol_buy and vol_sell else 0
    if vol < f["min_vol_24h"]:
        debug_reasons.append(f"vol < min_vol_24h: {vol} < {f['min_vol_24h']}")
        return None

    stability = calculate_price_stability(high, low)
    confidence = calculate_confidence(vol, high, low)
    qty = calculate_recommended_qty(vol, limit, buy, f["bank"])
    sell_time = estimate_sell_time(vol, qty, stability, limit)

    if f.get("min_daily_vol") is not None and vol < f["min_daily_vol"]:
        debug_reasons.append(f"vol < min_daily_vol: {vol} < {f['min_daily_vol']}")
        return None
    if f.get("max_daily_vol") is not None and vol > f["max_daily_vol"]:
        debug_reasons.append(f"vol > max_daily_vol: {vol} > {f['max_daily_vol']}")
        return None
    if f.get("min_qty") is not None and qty < f["min_qty"]:
        debug_reasons.append(f"qty < min_qty: {qty} < {f['min_qty']}")
        return None
    if f.get("max_qty") is not None and qty > f["max_qty"]:
        debug_reasons.append(f"qty > max_qty: {qty} > {f['max_qty']}")
        return None
    if qty <= 0:
        debug_reasons.append(f"qty <= 0: {qty}")
        return None

    est_profit = profit * qty
    roi = (est_profit / (buy * qty)) * 100 if buy * qty > 0 else 0
    if not self._passes_flip_price_profit_filters(f, buy, sell, profit, roi, est_profit):
        return None
    # Quality grade (S-D), same scoring as the website and the plugin: volume, ROI, profit at the buy limit, freshness
    _age_min = max(0.0, (now_ts - max(safe_int(high_time, 0), safe_int(low_time, 0))) / 60.0) if (high_time or low_time) else 9999.0
    _q = _trade_quality(vol_buy + vol_sell, roi, profit * max(limit, 1), _age_min)

    score = profit * qty * (1 + min(1, roi / 20))
    trend_label, rsi_14, momentum_multiplier = self._get_momentum_adjustment(iid)
    score *= momentum_multiplier

    return {
        "name": item["name"],
        "id": iid,
        "buy": buy,
        "sell": sell,
        "profit_unit": profit,
        "qty": qty,
        "limit": limit,
        "gp_needed": buy * qty,
        "est_profit": est_profit,
        "roi_pct": roi,
        "vol_buy": vol_buy,
        "vol_sell": vol_sell,
        "score": score,
        "confidence": confidence,
        "quality": _q["grade"],
        "quality_score": _q["score"],
        "net_sell": sell - tax,
        "stability": stability,
        "sell_time": sell_time,
        "high_time": high_time,
        "low_time": low_time,
        "trend": trend_label,
        "rsi": rsi_14,
        "url": self._item_page_url(item_name=str(item["name"]), item_id=iid),
        "debug": debug_reasons,
    }

def _fill_missing_trends(self, rows: List[Dict[str, Any]], latest: Dict[str, Any], ua: str) -> None:
    """Give rows without a history-based trend the live one. Display only: it never changes the score."""
    missing = [r for r in rows if not r.get("trend")]
    if not missing:
        return
    try:
        hourly = get_json("1h", ua).get("data", {}) or {}
        for r in missing:
            key = str(r["id"])
            r["trend"] = live_trend(latest.get(key) or {}, hourly.get(key) or {})
    except Exception:
        self.logger.debug("Live trend unavailable", exc_info=True)

def calculate_flips(self, f: dict):
    ua = "RYUREXUltimateFlipper - Ryurex"
    mapping, latest, daily = self._fetch_flip_market_data(ua)
    blocked = {b["id"] for b in self.blocklist}
    rows: List[Dict[str, Any]] = []
    now_ts = int(time.time())
    _members_only: bool = f.get("members_only", bool(self.config.get("members_only", True)))
    for item in mapping:
        if _members_only and not item.get("members", False):
            continue
        iid = item["id"]
        if iid in blocked:
            continue
        l = latest.get(str(iid))
        if not l:
            continue
        d = daily.get(str(iid), {})
        row = self._build_flip_row(item, l, d, f, now_ts)
        if row:
            rows.append(row)
    # Sort by multiple criteria: prioritize high total profit, then high ROI, then high per-unit profit
    # This prevents small cheap items from dominating the list
    rows.sort(key=lambda x: (x["est_profit"], x["roi_pct"], x["profit_unit"]), reverse=True)
    top_rows = rows[:f["n"]]  # FLIP_RESULTS_FIXED_N=500; the dead max(...,200) wrapper removed
    self._fill_missing_trends(top_rows, latest, ua)
    return top_rows, "24h"

def record_flips(self, flips: list, timeframe: str):
    """Deprecated: no-op. Previously auto-inserted scanner results into the flips table,
    which polluted the Flip Tracker with junk data. Flip Tracker now only contains
    manually added entries and RuneLite imports."""
    pass

def _ensure_flipping_tree_columns(self) -> None:
    cols = (
        "item", "buy", "sell", "net_sell", "ppu", "limit", "gp", "profit_after_tax", "roi",
        "bvol", "svol", "quality", "time_sell", "trend", "block",
    )
    if self.tree["columns"] != cols:
        self.tree["columns"] = cols
        headers = {
            "item": "Item", "buy": "Buy (GE price)", "sell": "Sell (GE price)",
            "net_sell": "Sell after tax", "ppu": "Profit/unit (after tax)", "limit": "Buy Limit",
            "gp": "GP for limit", "profit_after_tax": "Profit at limit (after tax)", "roi": "ROI %",
            "bvol": "Daily Buy Vol", "svol": "Daily Sell Vol",
            "quality": "Quality", "time_sell": "Time to Sell",
            "trend": "Trend", "block": "",
        }
        widths = {
            "item": 300, "buy": 100, "sell": 100, "net_sell": 100, "ppu": 140, "limit": 80, "gp": 110,
            "profit_after_tax": 160, "roi": 70, "bvol": 95, "svol": 95,
            "quality": 80, "time_sell": 95,
            "trend": 110, "block": 70,
        }
        for col in cols:
            self.tree.heading(col, text=headers.get(col, col))
            self.tree.column(col, width=widths.get(col, 80), anchor="center")

def _build_explainability_chips(self, row: Dict[str, Any]) -> str:
    chips: List[str] = []

    confidence = safe_float(row.get("confidence", 0.0), 0.0)
    if confidence >= 0.75:
        chips.append("SAFE")
    elif confidence >= 0.55:
        chips.append("BALANCED")
    else:
        chips.append("RISKY")

    vol_buy = safe_int(row.get("vol_buy", 0), 0)
    vol_sell = safe_int(row.get("vol_sell", 0), 0)
    side_vol = min(vol_buy, vol_sell) if (vol_buy > 0 and vol_sell > 0) else max(vol_buy, vol_sell)
    if side_vol >= 50_000:
        chips.append("FAST")
    elif side_vol >= 20_000:
        chips.append("LIQUID")
    else:
        chips.append("THIN")

    roi_pct = safe_float(row.get("roi_pct", 0.0), 0.0)
    if roi_pct >= 8.0:
        chips.append("HIGH_ROI")
    elif roi_pct >= 4.0:
        chips.append("ROI")

    trend = str(row.get("trend", "")).lower()
    if trend == "bullish":
        chips.append("BULL")
    elif trend == "bearish":
        chips.append("BEAR")

    return " ".join(f"[{chip}]" for chip in chips[:4])

def _format_flipping_tree_row(self, row: Dict[str, Any]) -> Tuple[Any, ...]:
    limit = max(0, safe_int(row.get("limit", 0), 0))
    # profit per unit after the 2% tax, times the full buy limit: what one full limit earns
    profit_after_tax = safe_int(row.get("profit_unit", 0), 0) * (limit or max(0, safe_int(row.get("qty", 0), 0)))
    trend_text = {
        "bullish": "🟢 Bull (Buy)",
        "bearish": "🔴 Bear (Sell)",
        "sideways": "🟡 Side",
    }.get((row.get("trend", "") or "").lower(), "⚪ None")
    # Trend stays short; the explainability chips are in the right-click menu ("Trend details")
    gp_for_limit = safe_int(row.get("buy", 0), 0) * (limit or max(0, safe_int(row.get("qty", 0), 0)))
    quality = str(row.get("quality", "") or "-")
    return (
        f"{row.get('name', 'Unknown')} (ID {row.get('id', 0)})",
        f"{row.get('buy', 0):,}",
        f"{row.get('sell', 0):,}",
        f"{safe_int(row.get('net_sell', row.get('sell', 0)), 0):,}",
        f"{row.get('profit_unit', 0):,}",
        f"{limit:,}" if limit else "-",
        f"{gp_for_limit:,}",
        f"{profit_after_tax:,}",
        f"{row.get('roi_pct', 0):.2f}%",
        f"{row.get('vol_buy', 0):,}",
        f"{row.get('vol_sell', 0):,}",
        f"{quality} ({safe_int(row.get('quality_score', 0), 0)})" if quality != "-" else "-",
        row.get('sell_time', '?'),
        trend_text,
        "Block",
    )

def display_results(self, top):
    try:
        self.tree.delete(*self.tree.get_children())
        if not top:
            return
        self._ensure_flipping_tree_columns()
        self.tree.tag_configure("trend_bull", foreground=self._TREND_TAG_COLORS["trend_bull"])
        self.tree.tag_configure("trend_bear", foreground=self._TREND_TAG_COLORS["trend_bear"])
        self.tree.tag_configure("trend_side", foreground=self._TREND_TAG_COLORS["trend_side"])
        self.tree.tag_configure("trend_none", foreground=self._TREND_TAG_COLORS["trend_none"])
        self.url_map = {}
        for r in top:
            try:
                trend = (r.get("trend", "") or "").lower()
                tag = "trend_bull" if trend == "bullish" else "trend_bear" if trend == "bearish" else "trend_side" if trend == "sideways" else "trend_none"
                iid = self.tree.insert("", "end", values=self._format_flipping_tree_row(r), tags=(tag,))
                self.url_map[iid] = r.get("url", "")
            except Exception as e:
                self.logger.exception("Failed to display result row: %s", e)
                continue
    except Exception as e:
        self.logger.exception("Error in display_results: %s", e)

def export_csv(self):
    try:
        if not self.filtered_results:
            messagebox.showinfo("No Data", "No results to export.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path: return
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Item","ID","Buy","Sell","P/Unit","Qty","Limit","GP Needed","Est Profit","ROI %","Buy Vol","Sell Vol","Link"])
            for r in self.filtered_results:
                w.writerow([r.get("name", ""), r.get("id", 0), r.get("buy", 0), r.get("sell", 0), r.get("profit_unit", 0), 
                            r.get("qty", 0), r.get("limit", 0), r.get("gp_needed", 0), r.get("est_profit", 0), 
                            f"{r.get('roi_pct', 0):.2f}", r.get("vol_buy", 0), r.get("vol_sell", 0), r.get("url", "")])
        messagebox.showinfo("Success", f"Exported {len(self.filtered_results)} rows to CSV.")
    except Exception as e:
        self.logger.exception("Error in export_csv: %s", e)
        messagebox.showerror("Error", f"Failed to export CSV: {e}")

def show_price_forecast(self, item_id: int, item_name: str):
    """Price forecast: the native item window with open-on-site and local-dashboard buttons."""
    self._open_price_insight_window(item_id, item_name)

def setup_favorites_tab(self):
    container = ttk.Frame(self.favorites_frame)
    container.pack(fill="both", expand=True, padx=20, pady=20)
    top = ttk.Frame(container)
    top.pack(fill="x", pady=(0,10))
    ttk.Button(top, text="Refresh Favorites", command=self.refresh_favorites).pack(side="left", padx=5)
    ttk.Label(top, text="Top Picks:").pack(side="left", padx=(14, 4))
    ttk.Spinbox(top, from_=1, to=50, increment=1,
                textvariable=self.unified_fav_n, width=4).pack(side="left")
    ttk.Button(top, text="Add Top Picks", command=self.run_add_unified_favorites).pack(side="left", padx=5)
    ttk.Button(top, text="Import", command=self.import_favorites).pack(side="left", padx=(14, 2))
    ttk.Button(top, text="Export", command=self.export_favorites).pack(side="left", padx=2)
    ttk.Button(top, text="Sync to VPS", command=lambda: self.run_vps_list_sync("push", ["favorites"])).pack(side="left", padx=2)
    ttk.Button(top, text="Get from VPS", command=lambda: self.run_vps_list_sync("pull", ["favorites"])).pack(side="left", padx=2)
    auto_frame = ttk.Frame(top)
    auto_frame.pack(side="left", padx=20)
    self.auto_fav = tk.BooleanVar(value=True)
    ttk.Checkbutton(auto_frame, text="Auto-refresh every", variable=self.auto_fav, command=self.toggle_fav_auto).pack(side="left")
    self.interval_fav = ttk.Entry(auto_frame, width=6)
    self.interval_fav.pack(side="left", padx=5)
    self.interval_fav.insert(0, "60")
    ttk.Label(auto_frame, text="seconds").pack(side="left")

    timestep_frame = ttk.Frame(top)
    timestep_frame.pack(side="left", padx=20)
    ttk.Label(timestep_frame, text="Chart Timestep:").pack(side="left")
    self.timestep_combo = ttk.Combobox(timestep_frame, textvariable=self.timestep_var,
                                     values=["5m", "1h", "6h", "24h", "1wk", "1mo", "3mo", "1y"], state="readonly", width=8)
    self.timestep_combo.pack(side="left", padx=5)
    self.timestep_var.set("6h")

    add_search_frame = ttk.Frame(container)
    add_search_frame.pack(fill="x", pady=(10,5))
    ttk.Label(add_search_frame, text="Search to Add:").pack(side="left")
    ttk.Entry(add_search_frame, textvariable=self.fav_add_search_var, width=50).pack(side="left", fill="x", expand=True, padx=5)
    self.fav_add_search_var.trace_add("write", self.update_fav_add_list)
    self.fav_add_listbox = tk.Listbox(container, height=8, bg=self.colors["button_bg"], fg=self.colors["foreground"])
    self._style_listbox(self.fav_add_listbox)
    self.fav_add_listbox.pack(fill="x", pady=(0,10))
    self.fav_add_listbox.bind("<Double-1>", self.add_from_fav_list)

    search_fav_frame = ttk.Frame(container)
    search_fav_frame.pack(fill="x", pady=(0,5))
    ttk.Label(search_fav_frame, text="Search Favorites:").pack(side="left")
    self.fav_search_entry = ttk.Entry(search_fav_frame, textvariable=self.fav_search_var, width=50)
    self.fav_search_entry.pack(side="left", fill="x", expand=True, padx=5)
    self.fav_search_var.trace_add("write", self.apply_fav_filters)

    self.fav_tree = ttk.Treeview(container, show="headings", height=20)
    self.fav_tree.pack(fill="both", expand=True)
    cols = ("item","buy","sell","profit_after_tax","roi","vol","last_traded","trend","chart","remove")
    self.fav_tree["columns"] = cols
    headers = ["Item","Buy","Sell","Profit (After Tax)","ROI %","Volume","Last Traded","Trend","Chart","Remove"]
    widths = [280,100,100,120,80,100,110,100,80,80]
    for i, (col, h, w) in enumerate(zip(cols, headers, widths)):
        self.fav_tree.heading(col, text=h)
        self.fav_tree.column(col, width=w, anchor="center" if col != "item" else "w")

    # Enable sorting by clicking column headers
    self.fav_tree.bind("<Button-1>", self.on_fav_heading_click)
    self.fav_tree.bind("<Button-1>", self.on_fav_click)
    self.fav_tree.bind("<ButtonRelease-1>", self.on_fav_heading_click)
    self.fav_tree.bind("<Button-3>", self.show_fav_menu)

    self.refresh_favorites()

def update_fav_add_list(self, *_):
    query = self.fav_add_search_var.get().lower()
    self.fav_add_listbox.delete(0, tk.END)
    for item in self.mapping:
        item_id = item["id"]
        name = item["name"]
        if query in name.lower() and item_id not in self.favorites:
            self.fav_add_listbox.insert(tk.END, f'{name} (ID: {item_id})')

def add_from_fav_list(self, event):
    sel = self.fav_add_listbox.curselection()
    if not sel: return
    text = self.fav_add_listbox.get(sel[0])
    name = text.split(" (ID: ")[0]
    item_id = int(text.split(" (ID: ")[1][:-1])
    self.add_to_favorites(item_id, name)

def on_fav_heading_click(self, event):
    region = self.fav_tree.identify_region(event.x, event.y)
    if region != "heading": return
    col = self.fav_tree.identify_column(event.x)
    col_map = {
        "#1": "name", "#2": "buy", "#3": "sell", "#4": "margin", "#5": "roi", "#6": "vol", "#8": "trend"
    }
    sort_key = col_map.get(col)
    if not sort_key:
        return
    reverse = getattr(self, f"fav_{sort_key}_reverse", False)
    def sort_value(r):
        if sort_key == "name":
            v = r.get(sort_key, "")
            return v.lower() if isinstance(v, str) else str(v)
        elif sort_key == "profit_after_tax":
            # Calculate profit after tax from margin
            margin = r.get("margin", 0)
            profit_after_tax = margin - round(margin * 0.02)
            return profit_after_tax
        else:
            v = r.get(sort_key, 0)
            try:
                return float(v)
            except Exception:
                return 0
    self.fav_all_results.sort(key=sort_value, reverse=not reverse)
    self.apply_fav_filters()
    setattr(self, f"fav_{sort_key}_reverse", not reverse)

def show_fav_menu(self, event):
    item = self.fav_tree.identify_row(event.y)
    if not item: return
    col = self.fav_tree.identify_column(event.x)
    col_name = self.get_fav_col_name(col)
    menu = tk.Menu(self.root, tearoff=0)
    self._style_menu(menu)
    if col_name:
        menu.add_command(label=f"Filter {col_name.capitalize()}", command=lambda c=col_name: self.open_fav_filter_dialog(c))
    menu.add_separator()
    item_id = self._fav_row_item_id(item)
    values = self.fav_tree.item(item, "values")
    item_name = str(values[0]) if values else ""
    menu.add_command(label="Open in RuneLite plugin (faster with GE open)", command=lambda i=item_id, n=item_name: self.send_item_to_plugin(i, n))
    menu.add_command(label="View Chart", command=lambda i=item_id: threading.Thread(target=self.show_margin_chart, args=(i,), daemon=True).start())
    menu.add_command(label="Add to Market Intel…", command=lambda i=item_id, n=item_name: self._open_market_intel_add_dialog(i, n))
    menu.add_command(label="Remove", command=lambda: self.remove_fav(item))
    menu.add_command(label="Clear All Filters", command=self.clear_fav_filters)
    try:
        menu.tk_popup(event.x_root, event.y_root)
    finally:
        menu.grab_release()

def get_fav_col_name(self, col):
    col_map = {
        "#1": "item", "#2": "buy", "#3": "sell", "#4": "margin", "#5": "roi", "#6": "vol", "#8": "trend",
    }
    return col_map.get(col, None)

def open_fav_filter_dialog(self, col: str):
    if col == "item":
        label_min = "Min Length:"
        label_max = "Max Length:"
    else:
        label_min = "Min:"
        label_max = "Max:"
    dialog = tk.Toplevel(self.root)
    dialog.title(f"Filter {col.capitalize()}")
    ttk.Label(dialog, text=label_min).pack(padx=10, pady=5)
    min_entry = ttk.Entry(dialog)
    min_entry.pack()
    ttk.Label(dialog, text=label_max).pack(padx=10, pady=5)
    max_entry = ttk.Entry(dialog)
    max_entry.pack()
    if col in self.fav_column_filters:
        min_val, max_val = self.fav_column_filters[col]
        if min_val is not None:
            min_entry.insert(0, str(min_val))
        if max_val is not None:
            max_entry.insert(0, str(max_val))
    def apply():
        min_val = safe_float(min_entry.get()) if col == "roi" else safe_int(min_entry.get()) if min_entry.get().strip() else None
        max_val = safe_float(max_entry.get()) if col == "roi" else safe_int(max_entry.get()) if max_entry.get().strip() else None
        if min_val is None and max_val is None:
            self.fav_column_filters.pop(col, None)
        else:
            self.fav_column_filters[col] = (min_val, max_val)
        self.update_fav_filter_label()
        self.apply_fav_filters()
        dialog.destroy()
    ttk.Button(dialog, text="Apply", command=apply).pack(pady=5)
    ttk.Button(dialog, text="Clear", command=lambda: (self.fav_column_filters.pop(col, None), self.update_filter_label(), self.apply_fav_filters(), dialog.destroy())).pack(pady=5)

def clear_fav_filters(self):
    self.fav_column_filters = {}
    self.fav_search_var.set("")
    self.update_fav_filter_label()
    self.apply_fav_filters()

def update_fav_filter_label(self):
    count = len(self.fav_column_filters)
    if hasattr(self, "fav_filter_label") and self.fav_filter_label is not None:
        self.fav_filter_label.config(text=f"Active Filters: {count}" if count else "")

def _apply_fav_search_filter(self, results: List[Dict[str, Any]], query: str) -> List[Dict[str, Any]]:
    if not query:
        return results
    q = query.lower()
    return [r for r in results if q in r["name"].lower()]

def _apply_fav_column_filter(
    self,
    results: List[Dict[str, Any]],
    col: str,
    min_val: Optional[Union[int, float]],
    max_val: Optional[Union[int, float]],
) -> List[Dict[str, Any]]:
    if col == "item":
        if min_val is not None:
            results = [r for r in results if len(r["name"]) >= min_val]
        if max_val is not None:
            results = [r for r in results if len(r["name"]) <= max_val]
        return results
    if col == "buy":
        return [
            r for r in results
            if (min_val is None or r["buy"] >= min_val)
            and (max_val is None or r["buy"] <= max_val)
        ]
    if col == "sell":
        return [
            r for r in results
            if (min_val is None or r["sell"] >= min_val)
            and (max_val is None or r["sell"] <= max_val)
        ]
    if col == "profit_after_tax":
        return [
            r for r in results
            if (min_val is None or (r["sell"] - math.ceil(r["sell"] * 0.02) - r["buy"]) >= min_val)
            and (max_val is None or (r["sell"] - math.ceil(r["sell"] * 0.02) - r["buy"]) <= max_val)
        ]
    if col == "roi":
        return [
            r for r in results
            if (min_val is None or r["roi"] >= min_val)
            and (max_val is None or r["roi"] <= max_val)
        ]
    if col == "vol":
        return [
            r for r in results
            if (min_val is None or r["vol"] >= min_val)
            and (max_val is None or r["vol"] <= max_val)
        ]
    return results

def apply_fav_filters(self, *_):
    if not hasattr(self, "fav_all_results"):
        self.refresh_favorites()
        return
    results = self.fav_all_results[:]
    results = self._apply_fav_search_filter(results, self.fav_search_var.get())
    for col, (min_val, max_val) in self.fav_column_filters.items():
        results = self._apply_fav_column_filter(results, col, min_val, max_val)
    self.fav_filtered_results = results
    self.display_fav_results(results)

def display_fav_results(self, results):
    self.fav_tree.delete(*self.fav_tree.get_children())
    for r in results:
        self.fav_tree.insert(
            "",
            "end",
            values=self._format_fav_tree_row(r),
            tags=(str(r['id']),),
        )

def _format_fav_tree_row(self, row: Dict[str, Any]) -> Tuple[str, str, str, str, str, str, str, str, str, str]:
    tax = math.ceil(row["sell"] * 0.02)
    profit = row["sell"] - tax - row["buy"]
    last_traded = humanize_time(row.get("high_time", 0))
    return (
        row["name"],
        f"{row['buy']:,}",
        f"{row['sell']:,}",
        f"{profit:,}",
        f"{row['roi']:.2f}%",
        f"{row['vol']:,}",
        last_traded,
        row.get("trend", "🟡 Sideways"),
        "Chart",
        "Remove",
    )

def remove_fav(self, iid):
    item_id = int(self.fav_tree.item(iid, "tags")[0])
    self.favorites.remove(item_id)
    self.refresh_favorites()

def _fetch_favorites_market_data(self, ua: str) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    latest = get_json("latest", ua).get("data", {})
    one_hour = get_json("1h", ua).get("data", {})
    try:
        daily = get_json("24h", ua).get("data", {})
    except Exception:
        daily = get_json("5m", ua).get("data", {})
    return latest, one_hour, daily

def _build_favorite_result_row(
    self,
    item_id: int,
    latest: Dict[str, Any],
    one_hour: Dict[str, Any],
    daily: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    name = self.item_name_map.get(item_id, f"Unknown ({item_id})")
    data = latest.get(str(item_id))
    if not data:
        return None
    low = safe_int(data.get("low"))
    high = safe_int(data.get("high"))
    high_time = safe_int(data.get("highTime", 0))
    if low <= 0 or high <= 0:
        return None
    margin = high - low
    roi = (margin / low) * 100 if low > 0 else 0
    vol_high = safe_int(daily.get(str(item_id), {}).get("highPriceVolume", 0))
    vol_low = safe_int(daily.get(str(item_id), {}).get("lowPriceVolume", 0))
    vol = vol_high + vol_low
    return {
        "id": item_id,
        "name": name,
        "buy": low,
        "sell": high,
        "margin": margin,
        "roi": roi,
        "vol": vol,
        "high_time": high_time,
        "trend": self._trend_from_raw(item_id, latest, one_hour),
    }

def refresh_favorites(self):
    self.fav_all_results = []
    if not self.favorites:
        self.apply_fav_filters()
        return
    ua = "RYUREXUltimateFlipper - Favorites"
    latest, one_hour, daily = self._fetch_favorites_market_data(ua)
    for item_id in self.favorites:
        row = self._build_favorite_result_row(item_id, latest, one_hour, daily)
        if row:
            self.fav_all_results.append(row)
    self.apply_fav_filters()

def add_to_favorites(self, item_id: int, name: str):
    if item_id not in self.favorites:
        self.favorites.append(item_id)
        messagebox.showinfo("Favorites", f"{name} added to favorites!")
        self.refresh_favorites()

def _fav_row_item_id(self, item: str) -> int:
    return int(self.fav_tree.item(item, "tags")[0])

def _handle_fav_click_action(self, col: str, item: str, item_id: int) -> None:
    if col == "#1":
        name = self.fav_tree.item(item, "values")[0]
        url = self._item_page_url(item_name=str(name), item_id=item_id)
        webbrowser.open(url)
    elif col == "#9":
        self.show_margin_chart(item_id)
    elif col == "#10":
        self.favorites.remove(item_id)
        self.refresh_favorites()

def on_fav_click(self, event):
    try:
        col = self.fav_tree.identify_column(event.x)
        item = self.fav_tree.identify_row(event.y)
        if not item:
            return
        item_id = self._fav_row_item_id(item)
        self._handle_fav_click_action(col, item, item_id)
    except Exception as e:
        self.logger.exception("Error in on_fav_click: %s", e)

def toggle_fav_auto(self):
    if self.auto_fav.get():
        self.auto_refresh_fav()
    else:
        if hasattr(self, "job_fav"):
            self.root.after_cancel(self.job_fav)

def auto_refresh_fav(self):
    if not self.auto_fav.get(): return
    self.refresh_favorites()
    try:
        sec = max(30, int(self.interval_fav.get() or "60"))
    except Exception:
        sec = 60
    self.job_fav = self.root.after(sec * 1000, self.auto_refresh_fav)

def apply_flipping_favorites_overrides(cls) -> None:
    cls.setup_flipping_tab = setup_flipping_tab
    cls.get_col_name = get_col_name
    cls.show_flipping_menu = show_flipping_menu
    cls.on_tree_click = on_tree_click
    cls.load_preset = load_preset
    cls.open_filter_dialog = open_filter_dialog
    cls.clear_all_filters = clear_all_filters
    cls.update_filter_label = update_filter_label
    cls._apply_base_result_filters = _apply_base_result_filters
    cls._apply_single_column_filter = _apply_single_column_filter
    cls.apply_all_filters = apply_all_filters
    cls._flip_sort_value = _flip_sort_value
    cls.handle_sort_click = handle_sort_click
    cls.toggle_auto = toggle_auto
    cls.auto_refresh = auto_refresh
    cls.run_finder = run_finder
    cls._run_multi_variant_core_scan = _run_multi_variant_core_scan
    cls._build_core_variant_filters_for_retry = _build_core_variant_filters_for_retry
    cls._relax_preset_filters_for_retry = _relax_preset_filters_for_retry
    cls.get_filters = get_filters
    cls._fetch_flip_market_data = _fetch_flip_market_data
    cls._get_momentum_adjustment = _get_momentum_adjustment
    cls._passes_flip_price_profit_filters = _passes_flip_price_profit_filters
    cls._build_flip_row = _build_flip_row
    cls._fill_missing_trends = _fill_missing_trends
    cls.calculate_flips = calculate_flips
    cls.record_flips = record_flips
    cls._ensure_flipping_tree_columns = _ensure_flipping_tree_columns
    cls._build_explainability_chips = _build_explainability_chips
    cls._format_flipping_tree_row = _format_flipping_tree_row
    cls.display_results = display_results
    cls.export_csv = export_csv
    cls.show_price_forecast = show_price_forecast
    cls.setup_favorites_tab = setup_favorites_tab
    cls.update_fav_add_list = update_fav_add_list
    cls.add_from_fav_list = add_from_fav_list
    cls.on_fav_heading_click = on_fav_heading_click
    cls.show_fav_menu = show_fav_menu
    cls.get_fav_col_name = get_fav_col_name
    cls.open_fav_filter_dialog = open_fav_filter_dialog
    cls.clear_fav_filters = clear_fav_filters
    cls.update_fav_filter_label = update_fav_filter_label
    cls._apply_fav_search_filter = _apply_fav_search_filter
    cls._apply_fav_column_filter = _apply_fav_column_filter
    cls.apply_fav_filters = apply_fav_filters
    cls.display_fav_results = display_fav_results
    cls._format_fav_tree_row = _format_fav_tree_row
    cls.remove_fav = remove_fav
    cls._fetch_favorites_market_data = _fetch_favorites_market_data
    cls._build_favorite_result_row = _build_favorite_result_row
    cls.refresh_favorites = refresh_favorites
    cls.add_to_favorites = add_to_favorites
    cls._fav_row_item_id = _fav_row_item_id
    cls._handle_fav_click_action = _handle_fav_click_action
    cls.on_fav_click = on_fav_click
    cls.toggle_fav_auto = toggle_fav_auto
    cls.auto_refresh_fav = auto_refresh_fav
