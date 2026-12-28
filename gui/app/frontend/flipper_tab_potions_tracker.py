from __future__ import annotations

import datetime as dt
import json
import math
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Any, Dict, List, Optional, Tuple

from flipper_api_notifier import get_json
from flipper_utils import make_slug, safe_float, safe_int


def setup_potions_saplings_tab(self):
    container = ttk.Frame(self.potions_saplings_frame)
    container.pack(fill="both", expand=True, padx=20, pady=20)

    potions_cont = ttk.LabelFrame(container, text="Potions")
    potions_cont.pack(fill="x", pady=(0, 20))
    potions_top = ttk.Frame(potions_cont)
    potions_top.pack(fill="x", pady=(14, 28), anchor="w")

    potions_left = ttk.Frame(potions_top)
    potions_left.pack(side="left", padx=(24, 0), anchor="w")
    ttk.Button(potions_left, text="Run Potions Check", command=self.run_potions).pack(side="left", padx=(0, 10))
    ttk.Label(potions_left, text="Min Profit:").pack(side="left", padx=(8, 5))
    self.min_profit_entry = ttk.Entry(potions_left, width=12)
    self.min_profit_entry.pack(side="left")
    self.min_profit_entry.insert(0, str(self.min_potion_profit))
    self.min_profit_entry.bind("<Return>", lambda *_: self.update_min_potion_profit())
    self.min_profit_entry.bind("<FocusOut>", lambda *_: self.update_min_potion_profit())
    ttk.Label(potions_left, text="Volume share %:").pack(side="left", padx=(14, 5))
    self.potion_share_box = ttk.Combobox(potions_left, width=5, state="readonly", values=("5", "10", "20", "30", "50"))
    self.potion_share_box.set(str(int(getattr(self, "potion_share_pct", 10))))
    self.potion_share_box.pack(side="left")
    self.potion_share_box.bind("<<ComboboxSelected>>", lambda *_: self.update_potion_share())

    potions_right = ttk.Frame(potions_top)
    potions_right.pack(side="right", padx=(0, 24), anchor="e")
    self.refresh_label_potions = ttk.Label(potions_right, text="Last refreshed: Never", anchor="e")
    self.refresh_label_potions.pack(side="right")

    potions_auto = ttk.Frame(potions_right)
    potions_auto.pack(side="right", padx=(16, 0))
    self.auto_potions = tk.BooleanVar(value=True)
    ttk.Checkbutton(potions_auto, text="Auto-refresh every", variable=self.auto_potions, command=self.toggle_potions_auto).pack(side="left")
    self.interval_potions = ttk.Entry(potions_auto, width=6)
    self.interval_potions.pack(side="left", padx=5)
    self.interval_potions.insert(0, "60")
    ttk.Label(potions_auto, text="seconds").pack(side="left")

    self.potions_tree = ttk.Treeview(potions_cont, show="headings", height=10)
    self.potions_tree.pack(fill="x")
    self.potions_tree.bind("<Button-1>", self.on_potions_click)

    saplings_cont = ttk.LabelFrame(container, text="Seed to Saplings")
    saplings_cont.pack(fill="x")
    saplings_top = ttk.Frame(saplings_cont)
    saplings_top.pack(fill="x", pady=(14, 28), anchor="w")

    saplings_left = ttk.Frame(saplings_top)
    saplings_left.pack(side="left", padx=(24, 0), anchor="w")
    ttk.Button(saplings_left, text="Run Seed to Saplings Check", command=self.run_sapling).pack(side="left", padx=(0, 10))
    ttk.Label(saplings_left, text="Min Profit:").pack(side="left", padx=(8, 5))
    self.min_sapling_profit_entry = ttk.Entry(saplings_left, width=12)
    self.min_sapling_profit_entry.pack(side="left")
    self.min_sapling_profit_entry.insert(0, str(self.min_sapling_profit))
    self.min_sapling_profit_entry.bind("<Return>", lambda *_: self.update_min_sapling_profit())
    self.min_sapling_profit_entry.bind("<FocusOut>", lambda *_: self.update_min_sapling_profit())

    saplings_right = ttk.Frame(saplings_top)
    saplings_right.pack(side="right", padx=(0, 24), anchor="e")
    self.refresh_label_sapling = ttk.Label(saplings_right, text="Last refreshed: Never", anchor="e")
    self.refresh_label_sapling.pack(side="right")

    saplings_auto = ttk.Frame(saplings_right)
    saplings_auto.pack(side="right", padx=(16, 0))
    self.auto_sapling = tk.BooleanVar(value=True)
    ttk.Checkbutton(saplings_auto, text="Auto-refresh every", variable=self.auto_sapling, command=self.toggle_sapling_auto).pack(side="left")
    self.interval_sapling = ttk.Entry(saplings_auto, width=6)
    self.interval_sapling.pack(side="left", padx=5)
    self.interval_sapling.insert(0, "60")
    ttk.Label(saplings_auto, text="seconds").pack(side="left")

    self.sapling_tree = ttk.Treeview(saplings_cont, show="headings", height=8)
    self.sapling_tree.pack(fill="x")
    self.sapling_tree.bind("<Button-1>", self.on_sapling_click)

def update_potion_share(self):
    try:
        self.potion_share_pct = max(1, min(100, int(self.potion_share_box.get())))
    except Exception:
        self.potion_share_pct = 10
    self.run_potions()

def update_min_potion_profit(self):
    try:
        val = safe_int(self.min_profit_entry.get(), 250000)
        self.min_potion_profit = max(0, val)
        self.min_profit_entry.delete(0, tk.END)
        self.min_profit_entry.insert(0, str(self.min_potion_profit))
    except Exception:
        self.min_profit_entry.delete(0, tk.END)
        self.min_profit_entry.insert(0, str(self.min_potion_profit))

def update_min_sapling_profit(self):
    try:
        val = safe_int(self.min_sapling_profit_entry.get(), 400000)
        self.min_sapling_profit = max(0, val)
        self.min_sapling_profit_entry.delete(0, tk.END)
        self.min_sapling_profit_entry.insert(0, str(self.min_sapling_profit))
    except Exception:
        self.min_sapling_profit_entry.delete(0, tk.END)
        self.min_sapling_profit_entry.insert(0, str(self.min_sapling_profit))

def on_potions_click(self, event):
    try:
        col = self.potions_tree.identify_column(event.x)
        item = self.potions_tree.identify_row(event.y)
        if not item: return
        values = self.potions_tree.item(item, "values")
        potion_name = values[0]
        action = values[10]
        # Find the potion dict to get the correct item name
        p = next((p for p in POTIONS if p["name"] == potion_name), None)
        # the Route column ("(3) > (4)") says which doses to buy and sell; older rows had no route and meant (3) > (4)
        doses = [d for d in str(values[11]) if d in "1234"] if len(values) > 11 else []
        buy_dose, sell_dose = (doses + ["3", "4"])[:2] if len(doses) < 2 else doses[:2]
        if col == "#4":
            webbrowser.open(self._item_page_url(item_name=f"{potion_name}-{buy_dose}"))
        elif col == "#5":
            webbrowser.open(self._item_page_url(item_name=f"{potion_name}-{sell_dose}"))
        elif col == "#11":
            now = time.time()
            if action == "X":
                self.hidden_potions[potion_name] = now + 14400  # 4 hours
            elif action.startswith("Show"):
                if potion_name in self.hidden_potions:
                    del self.hidden_potions[potion_name]
            self.run_potions()
    except Exception as e:
        self.logger.exception("Error in on_potions_click: %s", e)

def run_potions(self):
    now_ts = time.time()
    self.potions_tree.delete(*self.potions_tree.get_children())
    self._setup_potions_tree_columns()
    ua = "RYUREXUltimateFlipper - Potions"
    latest = get_json("latest", ua).get("data", {})
    one_hour = get_json("1h", ua).get("data", {})
    six_hour = get_json("6h", ua).get("data", {})
    active_rows, hidden_rows = self._build_potion_rows(latest, one_hour, six_hour, now_ts)
    self._send_potion_notifications(active_rows)
    self._render_potion_rows(active_rows, hidden_rows)
    self.refresh_label_potions.config(text=f"Last refreshed: {dt.datetime.now().strftime('%H:%M:%S')}")

def on_sapling_click(self, event):
    try:
        col = self.sapling_tree.identify_column(event.x)
        item = self.sapling_tree.identify_row(event.y)
        if not item: return
        values = self.sapling_tree.item(item, "values")
        tree_name = values[0]
        action = values[10]
        t = next((tt for tt in TREE_DATA if tt["name"] == tree_name), None)
        if col == "#4" and t:
            # Buy Seed: always use mapped name + " seed" if not already present
            base_seed = self.item_name_map.get(t["id_seed"], f"{tree_name} seed")
            if not base_seed.lower().endswith("seed"):
                base_seed += " seed"
            webbrowser.open(self._item_page_url(item_name=base_seed, item_id=safe_int(t.get("id_seed"), 0)))
        elif col == "#5" and t:
            # Sell Sapling: always use mapped name + " sapling" if not already present
            base_sap = self.item_name_map.get(t["id_sap"], f"{tree_name} sapling")
            if not base_sap.lower().endswith("sapling"):
                base_sap += " sapling"
            webbrowser.open(self._item_page_url(item_name=base_sap, item_id=safe_int(t.get("id_sap"), 0)))
        elif col == "#11":
            now = time.time()
            if action == "X":
                self.hidden_trees[tree_name] = now + 14400
            elif action.startswith("Show"):
                if tree_name in self.hidden_trees:
                    del self.hidden_trees[tree_name]
            self.run_sapling()
    except Exception as e:
        self.logger.exception("Error in on_sapling_click: %s", e)

def run_sapling(self):
    now_ts = time.time()
    self.sapling_tree.delete(*self.sapling_tree.get_children())
    self._setup_sapling_tree_columns()
    ua = "RYUREXUltimateFlipper - Saplings"
    latest = get_json("latest", ua).get("data", {})
    one_hour = get_json("1h", ua).get("data", {})
    six_hour = get_json("6h", ua).get("data", {})
    active_rows, hidden_rows = self._build_sapling_rows(latest, one_hour, six_hour, now_ts)
    self._send_sapling_notifications(active_rows)
    self._render_sapling_rows(active_rows, hidden_rows)
    self.refresh_label_sapling.config(text=f"Last refreshed: {dt.datetime.now().strftime('%H:%M:%S')}")

def toggle_potions_auto(self):
    if self.auto_potions.get():
        self.auto_refresh_potions()
    else:
        if hasattr(self, "job_potions"):
            self.root.after_cancel(self.job_potions)

def auto_refresh_potions(self):
    if not self.auto_potions.get(): return
    self.run_potions()
    try:
        sec = max(30, int(self.interval_potions.get() or "60"))
    except Exception:
        sec = 60
    self.job_potions = self.root.after(sec * 1000, self.auto_refresh_potions)

def toggle_sapling_auto(self):
    if self.auto_sapling.get():
        self.auto_refresh_sapling()
    else:
        if hasattr(self, "job_sapling"):
            self.root.after_cancel(self.job_sapling)

def auto_refresh_sapling(self):
    if not self.auto_sapling.get(): return
    self.run_sapling()
    try:
        sec = max(30, int(self.interval_sapling.get() or "60"))
    except Exception:
        sec = 60
    self.job_sapling = self.root.after(sec * 1000, self.auto_refresh_sapling)

def setup_flip_tracker_tab(self):
    """Flip Tracker popup: Flips (top) + Recipes (bottom), full width."""
    frm = self.flip_tracker_frame
    frm.rowconfigure(0, weight=0)
    frm.rowconfigure(1, weight=1)
    frm.columnconfigure(0, weight=1)

    c = self.colors

    # ── Toolbar ────────────────────────────────────────────────────────
    ft_toolbar = ttk.Frame(frm)
    ft_toolbar.grid(row=0, column=0, sticky="ew", padx=8, pady=(6, 4))

    ttk.Button(ft_toolbar, text="⟳ Sync from Ryurex plugin",
               command=self.sync_from_runelite).pack(side="left", padx=3)
    ttk.Button(ft_toolbar, text="Add Manually",
               command=self.flip_tracker_add_manual).pack(side="left", padx=3)
    ttk.Button(ft_toolbar, text="Toggle Open/Closed",
               command=self.flip_tracker_toggle_status).pack(side="left", padx=3)
    ttk.Button(ft_toolbar, text="Delete",
               command=self.flip_tracker_delete_selected).pack(side="left", padx=3)
    ttk.Button(ft_toolbar, text="Clear All",
               command=self.flip_tracker_clear_all).pack(side="left", padx=3)
    ttk.Button(ft_toolbar, text="Refresh",
               command=self.load_flip_tracker).pack(side="left", padx=3)
    ttk.Button(ft_toolbar, text="⬆ Sync Tracker → VPS",
               command=self.sync_flip_tracker_to_vps).pack(side="left", padx=6)

    ttk.Label(ft_toolbar, text="  Show:").pack(side="left")
    self.ft_filter_var = tk.StringVar(value="All")
    for txt in ("All", "Open", "Closed"):
        ttk.Radiobutton(ft_toolbar, text=txt, variable=self.ft_filter_var,
                        value=txt, command=self.load_flip_tracker).pack(side="left", padx=2)

    # ── Paned container: Flips (top) / Recipes (bottom) ───────────────
    ft_paned = ttk.PanedWindow(frm, orient="vertical")
    ft_paned.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 6))

    # ── TOP PANE: Flips ────────────────────────────────────────────────
    top_pane = ttk.Frame(ft_paned)
    top_pane.rowconfigure(1, weight=1)
    top_pane.columnconfigure(0, weight=1)
    ttk.Label(top_pane, text="Flips",
              font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w", pady=(2, 0))
    ft_paned.add(top_pane, weight=1)

    ft_cols = ("Item", "Status", "Buy", "Sell", "Qty",
               "Profit/Unit", "Total Profit", "ROI%", "Notes", "Date")
    ft_tree_frame = ttk.Frame(top_pane)
    ft_tree_frame.grid(row=1, column=0, sticky="nsew")
    ft_tree_frame.rowconfigure(0, weight=1)
    ft_tree_frame.columnconfigure(0, weight=1)

    ft_vsb = ttk.Scrollbar(ft_tree_frame, orient="vertical")
    ft_hsb = ttk.Scrollbar(ft_tree_frame, orient="horizontal")
    self.ft_tree = ttk.Treeview(
        ft_tree_frame, columns=ft_cols, show="headings",
        yscrollcommand=ft_vsb.set, xscrollcommand=ft_hsb.set
    )
    ft_vsb.config(command=self.ft_tree.yview)
    ft_hsb.config(command=self.ft_tree.xview)

    ft_col_widths = {
        "Item": 200, "Status": 70, "Buy": 95, "Sell": 95,
        "Qty": 60, "Profit/Unit": 95, "Total Profit": 105,
        "ROI%": 65, "Notes": 200, "Date": 130,
    }
    for col in ft_cols:
        self.ft_tree.heading(col, text=col,
                             command=lambda _c=col: self._ft_sort(_c))
        self.ft_tree.column(col, width=ft_col_widths.get(col, 80), anchor="center")

    self.ft_tree.grid(row=0, column=0, sticky="nsew")
    ft_vsb.grid(row=0, column=1, sticky="ns")
    ft_hsb.grid(row=1, column=0, sticky="ew")

    self.ft_tree.tag_configure("profit",
        background=c.get("tree_bg", "#1e1e2e"), foreground="#a6e3a1")
    self.ft_tree.tag_configure("open",
        background=c.get("tree_bg", "#1e1e2e"), foreground="#cdd6f4")
    self.ft_tree.tag_configure("closed",
        background=c.get("tree_bg", "#1e1e2e"), foreground="#6c7086")
    self.ft_tree.tag_configure("loss",
        background=c.get("tree_bg", "#1e1e2e"), foreground="#f38ba8")
    self.ft_tree.bind("<Double-1>", self._ft_edit_notes)

    ft_summary = ttk.Frame(top_pane)
    ft_summary.grid(row=2, column=0, sticky="ew", pady=(0, 2))
    self.ft_total_lbl   = ttk.Label(ft_summary, text="Flips: 0")
    self.ft_profit_lbl  = ttk.Label(ft_summary, text="Total Profit: 0 gp")
    self.ft_avg_roi_lbl = ttk.Label(ft_summary, text="Avg ROI: 0.00%")
    for lbl in (self.ft_total_lbl, self.ft_profit_lbl, self.ft_avg_roi_lbl):
        lbl.pack(side="left", padx=12)

    ft_split_summary = ttk.Frame(top_pane)
    ft_split_summary.grid(row=3, column=0, sticky="ew", pady=(0, 2))
    self.ft_main_profit_lbl = ttk.Label(ft_split_summary, text="Main (RuneLite): 0 gp")
    self.ft_leaderboard_profit_lbl = ttk.Label(ft_split_summary, text="Leaderboard (Tracked): 0 gp")
    self.ft_main_profit_lbl.pack(side="left", padx=12)
    self.ft_leaderboard_profit_lbl.pack(side="left", padx=12)

    # ── BOTTOM PANE: Recipes ───────────────────────────────────────────
    bot_pane = ttk.Frame(ft_paned)
    bot_pane.rowconfigure(1, weight=1)
    bot_pane.columnconfigure(0, weight=1)
    ttk.Label(bot_pane, text="Recipes  (potions decant / seed→sapling)",
              font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w", pady=(4, 0))
    ft_paned.add(bot_pane, weight=1)

    rec_cols = ("Recipe", "Buy Item", "Sell Item", "Buy Price", "Sell Price",
                "Qty", "Profit/Unit", "Total Profit", "ROI%", "Date")
    rec_tree_frame = ttk.Frame(bot_pane)
    rec_tree_frame.grid(row=1, column=0, sticky="nsew")
    rec_tree_frame.rowconfigure(0, weight=1)
    rec_tree_frame.columnconfigure(0, weight=1)

    rec_vsb = ttk.Scrollbar(rec_tree_frame, orient="vertical")
    rec_hsb = ttk.Scrollbar(rec_tree_frame, orient="horizontal")
    self.ft_recipe_tree = ttk.Treeview(
        rec_tree_frame, columns=rec_cols, show="headings",
        yscrollcommand=rec_vsb.set, xscrollcommand=rec_hsb.set
    )
    rec_vsb.config(command=self.ft_recipe_tree.yview)
    rec_hsb.config(command=self.ft_recipe_tree.xview)

    rec_col_widths = {
        "Recipe": 200, "Buy Item": 165, "Sell Item": 165,
        "Buy Price": 90, "Sell Price": 90, "Qty": 60,
        "Profit/Unit": 95, "Total Profit": 105, "ROI%": 65, "Date": 130,
    }
    for col in rec_cols:
        self.ft_recipe_tree.heading(col, text=col,
                                    command=lambda _c=col: self._recipe_sort(_c))
        self.ft_recipe_tree.column(col, width=rec_col_widths.get(col, 80), anchor="center")

    self.ft_recipe_tree.grid(row=0, column=0, sticky="nsew")
    rec_vsb.grid(row=0, column=1, sticky="ns")
    rec_hsb.grid(row=1, column=0, sticky="ew")

    self.ft_recipe_tree.tag_configure("recipe_profit", foreground="#cba6f7")
    self.ft_recipe_tree.tag_configure("recipe_loss",   foreground="#f38ba8")

    rec_summary = ttk.Frame(bot_pane)
    rec_summary.grid(row=2, column=0, sticky="ew", pady=(0, 2))
    self.ft_recipe_total_lbl = ttk.Label(rec_summary,
                                         text="Recipes: 0  |  Total Profit: 0 gp")
    self.ft_recipe_total_lbl.pack(side="left", padx=12)

    self._ft_sort_col = None
    self._ft_sort_asc = True
    self._recipe_sort_col = None
    self._recipe_sort_asc = True

    self.load_flip_tracker()

def import_runelite_json(self):
    """Import Runelite GE JSON export file containing transaction data."""
    path = filedialog.askopenfilename(filetypes=[("JSON", "*.json"), ("All", "*.*")])
    if not path:
        return

    self._maybe_clear_existing_import_rows()
    data = self._load_runelite_json_data(path)
    ts = int(time.time())

    if not isinstance(data, list):
        messagebox.showerror("Import Error", "Expected a JSON array of transactions.")
        return

    item_transactions = self._group_runelite_transactions(data)
    to_insert = self._build_import_flip_rows(item_transactions, ts)
    recipe_insert = self._build_import_recipe_rows(item_transactions, ts)

    try:
        self._persist_import_rows(to_insert, recipe_insert)
        self.logger.info("Imported %d flips, %d recipes from Runelite JSON",
                         len(to_insert), len(recipe_insert))
        self._show_runelite_import_success(len(to_insert), len(recipe_insert))
        self._refresh_trackers_after_import()
    except Exception as e:
        self.logger.exception("Failed to import flips: %s", e)
        messagebox.showerror("Import Error", f"Failed to save imported flips: {e}")

def load_flip_tracker(self):
    """Load/refresh flips (non-recipe) from the DB into the tracker treeview."""
    if not getattr(self, "conn", None):
        return
    try:
        filt = getattr(self, "ft_filter_var", None)
        status_filter = filt.get() if filt else "All"
        rows = self._flip_tracker_rows_for_status(status_filter)

        self.ft_tree.delete(*self.ft_tree.get_children())

        total_profit = 0
        roi_list = []
        for row in rows:
            rid, values, est, roi = self._format_flip_tracker_row(row)
            tag = "open"
            if est is not None and est > 0:
                tag = "profit"
            elif est is not None and est < 0:
                tag = "loss"
            elif str(values[1]).lower() == "closed":
                tag = "closed"

            self.ft_tree.insert("", "end", iid=rid, values=values, tags=(tag,))
            if est:
                total_profit += est
            if roi is not None:
                roi_list.append(roi)

        avg_roi = sum(roi_list) / len(roi_list) if roi_list else 0.0
        self.ft_total_lbl.config(text=f"Flips: {len(rows)}")
        self.ft_profit_lbl.config(text=f"Total Profit: {total_profit:,} gp")
        self.ft_avg_roi_lbl.config(text=f"Avg ROI: {avg_roi:.2f}%")
        self._refresh_profit_split_labels()

    except Exception as e:
        self.logger.exception("load_flip_tracker error: %s", e)

    # Also refresh the Recipes table below
    self.load_recipe_tracker()

def load_recipe_tracker(self):
    """Load/refresh recipe entries (timeframe='recipe') into the recipe treeview."""
    if not getattr(self, "conn", None) or not hasattr(self, "ft_recipe_tree"):
        return
    try:
        rows = self._recipe_tracker_rows()

        self.ft_recipe_tree.delete(*self.ft_recipe_tree.get_children())

        total_profit = 0
        for row in rows:
            rid, values, est, tag = self._format_recipe_tracker_row(row)
            self.ft_recipe_tree.insert("", "end", iid=rid, values=values, tags=(tag,))
            if est:
                total_profit += est

        self.ft_recipe_total_lbl.config(
            text=f"Recipes: {len(rows)}  |  Total Profit: {total_profit:,} gp"
        )
    except Exception as e:
        self.logger.exception("load_recipe_tracker error: %s", e)

def _recipe_sort(self, col: str):
    """Sort the recipe treeview by column."""
    items = [(self.ft_recipe_tree.set(k, col), k)
             for k in self.ft_recipe_tree.get_children("")]
    if self._recipe_sort_col == col:
        self._recipe_sort_asc = not self._recipe_sort_asc
    else:
        self._recipe_sort_col = col
        self._recipe_sort_asc = True
    def _key(x):
        v = x[0]
        try:
            return float(v.replace(",", "").replace("%", "").replace("-", "0"))
        except Exception:
            return v.lower()
    items.sort(key=_key, reverse=not self._recipe_sort_asc)
    for idx, (_, k) in enumerate(items):
        self.ft_recipe_tree.move(k, "", idx)

def _tracker_import(self):
    """Import RuneLite GE JSON then refresh tracker."""
    self.import_runelite_json()
    self.load_flip_tracker()

def sync_from_runelite(self):
    """Pull your finished flips from the Ryurex RuneLite plugin's own flip log.

    The plugin is the only source: no other RuneLite plugin's files are read."""
    rows, note = self._ryurex_plugin_flip_rows()
    if rows and getattr(self, "conn", None):
        try:
            self._persist_ryurex_plugin_rows(rows)
            self.load_flip_tracker()
            messagebox.showinfo("RuneLite Sync Complete",
                                f"Source:  Ryurex RuneLite plugin\n\nFlips synced:  {len(rows)}")
            self._sync_after_runelite_import()
        except Exception as exc:
            self.logger.exception("Ryurex plugin sync DB error: %s", exc)
            messagebox.showerror("RuneLite Sync", f"Database error:\n{exc}")
        return
    messagebox.showinfo(
        "RuneLite Sync",
        (note or "The Ryurex plugin has not recorded any finished flips yet.") + "\n\n"
        "Finish a buy and a sell in the Grand Exchange with the Ryurex Flipper plugin running, then sync again.",
    )


def flip_tracker_add_manual(self):
    """Open a dialog to manually add a flip entry."""
    dlg = tk.Toplevel(self.root)
    dlg.title("Add Flip Manually")
    dlg.grab_set()
    dlg.resizable(False, False)
    dlg.configure(bg=self.colors["background"])

    fields = [
        ("Item Name",    "name",  ""),
        ("Buy Price",    "buy",   ""),
        ("Sell Price",   "sell",  ""),
        ("Quantity",     "qty",   "1"),
        ("Notes",        "notes", ""),
    ]
    entries = {}
    for i, (label, key, default) in enumerate(fields):
        ttk.Label(dlg, text=label).grid(row=i, column=0, padx=12, pady=5, sticky="e")
        var = tk.StringVar(value=default)
        e = ttk.Entry(dlg, textvariable=var, width=22)
        e.grid(row=i, column=1, padx=12, pady=5)
        entries[key] = var

    def _save():
        try:
            name  = entries["name"].get().strip()
            buy   = safe_int(entries["buy"].get())
            sell  = safe_int(entries["sell"].get())
            qty   = safe_int(entries["qty"].get()) or 1
            notes = entries["notes"].get().strip()
        except Exception:
            messagebox.showerror("Invalid input", "Please check your values.", parent=dlg)
            return
        if not name:
            messagebox.showerror("Missing", "Item name is required.", parent=dlg)
            return

        ppu_net, est, roi, ts = self._manual_flip_metrics(buy, sell, qty, name)

        if not getattr(self, "conn", None):
            messagebox.showerror("DB Error", "Database not available.", parent=dlg)
            return
        try:
            self._insert_manual_flip_row(name, buy, sell, qty, notes, ppu_net, est, roi, ts)
            self.load_flip_tracker()
            dlg.destroy()
        except Exception as ex:
            messagebox.showerror("DB Error", str(ex), parent=dlg)

    btn_row = len(fields)
    ttk.Button(dlg, text="Save",   command=_save).grid(row=btn_row, column=0, pady=10, padx=5)
    ttk.Button(dlg, text="Cancel", command=dlg.destroy).grid(row=btn_row, column=1, pady=10, padx=5)

def flip_tracker_toggle_status(self):
    """Toggle the status of selected flips between open and closed."""
    ids = self._selected_flip_tracker_ids()
    if not self._require_flip_tracker_selection(ids, "Select one or more flips first."):
        return
    if not getattr(self, "conn", None):
        return
    self._toggle_flip_status_rows(ids)
    self.load_flip_tracker()

def flip_tracker_delete_selected(self):
    """Delete the selected flip entries after confirmation."""
    ids = self._selected_flip_tracker_ids()
    if not self._require_flip_tracker_selection(ids, "Select one or more flips first."):
        return
    if not self._confirm_delete_selected_flips(len(ids)):
        return
    if not getattr(self, "conn", None):
        return
    self._delete_flip_rows(ids)
    self.load_flip_tracker()

def flip_tracker_clear_all(self):
    """Delete every flip entry from the database after confirmation."""
    if not messagebox.askyesno(
        "Clear All Flips",
        "This will permanently delete ALL flip entries.\nAre you sure?"
    ):
        return
    if not getattr(self, "conn", None):
        return
    try:
        self._clear_all_flips_rows()
        self.load_flip_tracker()
    except Exception as e:
        self.logger.exception("flip_tracker_clear_all error: %s", e)
        messagebox.showerror("Error", f"Failed to clear flips: {e}")

def _ft_sort(self, col: str):
    """Sort the tracker treeview by column."""
    items = [(self.ft_tree.set(k, col), k)
             for k in self.ft_tree.get_children("")]
    if self._ft_sort_col == col:
        self._ft_sort_asc = not self._ft_sort_asc
    else:
        self._ft_sort_col = col
        self._ft_sort_asc = True

    items.sort(key=lambda x: self._ft_sort_key(x[0]), reverse=not self._ft_sort_asc)
    for idx, (_, k) in enumerate(items):
        self.ft_tree.move(k, "", idx)

def _ft_edit_notes(self, event):
    """Double-click on a row to edit its notes."""
    iid = self._selected_flip_tracker_iid()
    if not iid:
        return
    current = self.ft_tree.set(iid, "Notes")
    new_note = self._prompt_flip_note(current)
    if new_note is None:
        return
    if not getattr(self, "conn", None):
        return
    self._update_flip_note(iid, new_note)

def apply_potions_tracker_overrides(cls) -> None:
    cls.setup_potions_saplings_tab = setup_potions_saplings_tab
    cls.update_min_potion_profit = update_min_potion_profit
    cls.update_potion_share = update_potion_share
    cls.update_min_sapling_profit = update_min_sapling_profit
    cls.on_potions_click = on_potions_click
    cls.run_potions = run_potions
    cls.on_sapling_click = on_sapling_click
    cls.run_sapling = run_sapling
    cls.toggle_potions_auto = toggle_potions_auto
    cls.auto_refresh_potions = auto_refresh_potions
    cls.toggle_sapling_auto = toggle_sapling_auto
    cls.auto_refresh_sapling = auto_refresh_sapling
    cls.setup_flip_tracker_tab = setup_flip_tracker_tab
    cls.import_runelite_json = import_runelite_json
    cls.load_flip_tracker = load_flip_tracker
    cls.load_recipe_tracker = load_recipe_tracker
    cls._recipe_sort = _recipe_sort
    cls._tracker_import = _tracker_import
    cls.sync_from_runelite = sync_from_runelite
    cls.flip_tracker_add_manual = flip_tracker_add_manual
    cls.flip_tracker_toggle_status = flip_tracker_toggle_status
    cls.flip_tracker_delete_selected = flip_tracker_delete_selected
    cls.flip_tracker_clear_all = flip_tracker_clear_all
    cls._ft_sort = _ft_sort
    cls._ft_edit_notes = _ft_edit_notes
