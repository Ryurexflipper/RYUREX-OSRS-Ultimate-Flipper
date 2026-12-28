from __future__ import annotations

import datetime as dt
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from flipper_api_notifier import get_json
from flipper_utils import resale_cost, safe_float, safe_int


HAS_SLOT_ADVISOR = False
_fu_list_characters = None
_fu_current_offers = None
_fu_analyze_offers = None
_fu_free_slots = None


def set_runtime_flags(*, has_slot_advisor: bool, fu_list_characters, fu_current_offers, fu_analyze_offers, fu_free_slots) -> None:
    global HAS_SLOT_ADVISOR, _fu_list_characters, _fu_current_offers, _fu_analyze_offers, _fu_free_slots
    HAS_SLOT_ADVISOR = bool(has_slot_advisor)
    _fu_list_characters = fu_list_characters
    _fu_current_offers = fu_current_offers
    _fu_analyze_offers = fu_analyze_offers
    _fu_free_slots = fu_free_slots


def setup_slot_advisor_tab(self):
    """GE Slot Advisor + Price Predictions: full-width, full height."""
    frm = self.slot_advisor_frame
    frm.rowconfigure(0, weight=1)
    frm.columnconfigure(0, weight=1)

    # ── GE Slot Advisor (full width) ──────────────────────────────────
    slot_lf = ttk.LabelFrame(frm, text="GE Slot Advisor")
    slot_lf.grid(row=0, column=0, sticky="nsew", padx=(8, 8), pady=8)
    slot_lf.rowconfigure(1, weight=1)
    slot_lf.columnconfigure(0, weight=1)

    toolbar = ttk.Frame(slot_lf)
    toolbar.grid(row=0, column=0, sticky="ew", padx=6, pady=(4, 4))

    ttk.Label(toolbar, text="Character:").pack(side="left")
    self.slot_char_var = tk.StringVar(value="Auto")
    self.slot_char_combo = ttk.Combobox(toolbar, textvariable=self.slot_char_var,
                                        width=18, state="readonly")
    self.slot_char_combo.pack(side="left", padx=4)
    self._refresh_slot_characters()

    self.slot_run_btn = ttk.Button(toolbar, text="Refresh Slots",
                                   command=self.run_slot_scan)
    self.slot_run_btn.pack(side="left", padx=4)

    self.slot_auto_var = tk.BooleanVar(value=True)
    ttk.Checkbutton(toolbar, text="Auto (30s)", variable=self.slot_auto_var,
                    command=self._slot_auto_toggle).pack(side="left", padx=4)

    self.slot_free_lbl = ttk.Label(toolbar, text="Free slots: —",
                                   font=("Segoe UI", 9, "bold"))
    self.slot_free_lbl.pack(side="right", padx=6)

    self.slot_status_lbl = ttk.Label(
        toolbar,
        text="Click 'Refresh Slots' to read your Ryurex plugin slots.")
    self.slot_status_lbl.pack(side="left", padx=4)

    # ── PanedWindow: Slot table (top) + Predictions (bottom) ─────────
    slot_pw = ttk.PanedWindow(slot_lf, orient="vertical")
    slot_pw.grid(row=1, column=0, sticky="nsew", padx=6, pady=(0, 2))

    # ── Top pane: GE Slot table ───────────────────────────────────────
    top_slot_pane = ttk.Frame(slot_pw)
    top_slot_pane.rowconfigure(0, weight=1)
    top_slot_pane.columnconfigure(0, weight=1)
    slot_pw.add(top_slot_pane, weight=1)

    cols = ("Slot", "Item", "Type", "Status", "Your Price",
            "Market Hi", "Market Lo", "Action", "Suggested", "GP Impact", "Fill %")
    tree_frm = ttk.Frame(top_slot_pane)
    tree_frm.grid(row=0, column=0, sticky="nsew")
    tree_frm.rowconfigure(0, weight=1)
    tree_frm.columnconfigure(0, weight=1)

    pv = ttk.Scrollbar(tree_frm, orient="vertical")
    ph = ttk.Scrollbar(tree_frm, orient="horizontal")
    self.slot_tree = ttk.Treeview(tree_frm, columns=cols, show="headings",
                                  yscrollcommand=pv.set, xscrollcommand=ph.set)
    pv.config(command=self.slot_tree.yview)
    ph.config(command=self.slot_tree.xview)

    col_w = {
        "Slot": 42, "Item": 145, "Type": 48, "Status": 72,
        "Your Price": 82, "Market Hi": 82, "Market Lo": 82,
        "Action": 140, "Suggested": 95, "GP Impact": 90, "Fill %": 56,
    }
    for col in cols:
        self.slot_tree.heading(col, text=col)
        self.slot_tree.column(col, width=col_w.get(col, 75), anchor="center")

    self.slot_tree.grid(row=0, column=0, sticky="nsew")
    pv.grid(row=0, column=1, sticky="ns")
    ph.grid(row=1, column=0, sticky="ew")

    self.slot_tree.tag_configure("SELL_NOW",  foreground="#a6e3a1")
    self.slot_tree.tag_configure("COMPLETE",  foreground="#94e2d5")
    self.slot_tree.tag_configure("RAISE_BID", foreground="#fab387")
    self.slot_tree.tag_configure("LOWER_ASK", foreground="#fab387")
    self.slot_tree.tag_configure("ABORT",     foreground="#f38ba8")
    self.slot_tree.tag_configure("OK",        foreground="#cdd6f4")
    self.slot_tree.tag_configure("NO_DATA",   foreground="#585b70")
    self.slot_tree.tag_configure("NO_PRICE",  foreground="#585b70")
    self.slot_tree.tag_configure("HOLD_LOSS", foreground="#f38ba8")
    self.slot_tree.tag_configure("LOWER_BID", foreground="#fab387")
    self.slot_tree.tag_configure("RAISE_ASK", foreground="#fab387")
    self.slot_tree.tag_configure("COLLECT_CANCELLED", foreground="#fab387")

    # ── Bottom pane: Price Predictions ────────────────────────────────
    pred_lf = ttk.LabelFrame(slot_pw, text="Price Predictions")
    pred_lf.rowconfigure(1, weight=1)
    pred_lf.columnconfigure(0, weight=1)
    slot_pw.add(pred_lf, weight=1)

    pred_toolbar = ttk.Frame(pred_lf)
    pred_toolbar.grid(row=0, column=0, sticky="ew", padx=6, pady=(4, 2))

    ttk.Button(pred_toolbar, text="⟳ Refresh Predictions",
               command=self._refresh_slot_predictions).pack(side="left", padx=4)

    ttk.Separator(pred_toolbar, orient="vertical").pack(side="left", padx=6, fill="y")
    ttk.Label(pred_toolbar, text="Notify timeframes:").pack(side="left", padx=(0, 2))

    self._pred_notify_vars: Dict[str, tk.BooleanVar] = {}
    for _tf in ("1m", "1h", "4h", "1d", "1mo"):
        _v = tk.BooleanVar(value=True)
        self._pred_notify_vars[_tf] = _v
        ttk.Checkbutton(pred_toolbar, text=_tf, variable=_v).pack(side="left", padx=2)

    ttk.Separator(pred_toolbar, orient="vertical").pack(side="left", padx=6, fill="y")
    self._pred_notify_favorable_var   = tk.BooleanVar(value=True)
    self._pred_notify_unfavorable_var = tk.BooleanVar(value=True)
    ttk.Checkbutton(pred_toolbar, text="✔ Favorable",
                    variable=self._pred_notify_favorable_var).pack(side="left", padx=2)
    ttk.Checkbutton(pred_toolbar, text="⚠ Unfavorable",
                    variable=self._pred_notify_unfavorable_var).pack(side="left", padx=2)

    ttk.Separator(pred_toolbar, orient="vertical").pack(side="left", padx=6, fill="y")
    ttk.Checkbutton(pred_toolbar, text="Auto Pred", variable=self.slot_pred_auto_var,
                    command=self._slot_pred_auto_toggle).pack(side="left", padx=(2, 2))
    ttk.Label(pred_toolbar, text="TF:").pack(side="left", padx=(2, 1))
    self.slot_pred_tf_combo = ttk.Combobox(
        pred_toolbar,
        textvariable=self.slot_pred_auto_tf_var,
        values=["1m", "1h", "4h", "1d", "1mo"],
        state="readonly",
        width=4,
    )
    self.slot_pred_tf_combo.pack(side="left", padx=(0, 2))
    self.slot_pred_tf_combo.bind("<<ComboboxSelected>>", lambda _e: self._slot_pred_apply_interval_from_tf())
    ttk.Label(pred_toolbar, text="Every (s):").pack(side="left", padx=(2, 1))
    self.slot_pred_interval_entry = ttk.Spinbox(
        pred_toolbar,
        from_=30,
        to=86400,
        increment=30,
        textvariable=self.slot_pred_auto_interval_sec,
        width=6,
    )
    self.slot_pred_interval_entry.pack(side="left", padx=(0, 3))

    ttk.Separator(pred_toolbar, orient="vertical").pack(side="left", padx=6, fill="y")
    ttk.Label(pred_toolbar, text="Set Alert:").pack(side="left", padx=(2, 2))
    self.slot_pred_alert_tf_combo = ttk.Combobox(
        pred_toolbar,
        textvariable=self.slot_pred_alert_tf_var,
        values=["1m", "1h", "4h", "1d", "1mo"],
        state="readonly",
        width=4,
    )
    self.slot_pred_alert_tf_combo.pack(side="left", padx=(0, 2))
    self.slot_pred_alert_dir_combo = ttk.Combobox(
        pred_toolbar,
        textvariable=self.slot_pred_alert_dir_var,
        values=["Above", "Below"],
        state="readonly",
        width=6,
    )
    self.slot_pred_alert_dir_combo.pack(side="left", padx=(0, 2))
    self.slot_pred_alert_target_entry = ttk.Entry(
        pred_toolbar,
        textvariable=self.slot_pred_alert_target_var,
        width=9,
    )
    self.slot_pred_alert_target_entry.pack(side="left", padx=(0, 2))
    ttk.Label(pred_toolbar, text="CDm:").pack(side="left", padx=(1, 1))
    self.slot_pred_alert_cd_entry = ttk.Spinbox(
        pred_toolbar,
        from_=1,
        to=240,
        increment=1,
        textvariable=self.slot_pred_alert_cooldown_min,
        width=4,
    )
    self.slot_pred_alert_cd_entry.pack(side="left", padx=(0, 2))
    ttk.Button(pred_toolbar, text="Add Selected Alert",
               command=self._slot_add_selected_price_alert).pack(side="left", padx=(2, 2))
    ttk.Button(pred_toolbar, text="Clear Slot Alerts",
               command=self._slot_clear_price_alerts).pack(side="left", padx=(2, 2))

    self.pred_status_lbl = ttk.Label(pred_toolbar,
                                     text="Refresh slots to load predictions.")
    self.pred_status_lbl.pack(side="left", padx=10)

    pred_cols = ("Item", "Type", "Current",
                 "1m", "1h", "4h", "1d", "1mo",
                 "Confidence", "Alert")
    pred_tree_frm = ttk.Frame(pred_lf)
    pred_tree_frm.grid(row=1, column=0, sticky="nsew", padx=6, pady=(0, 4))
    pred_tree_frm.rowconfigure(0, weight=1)
    pred_tree_frm.columnconfigure(0, weight=1)

    pred_pv = ttk.Scrollbar(pred_tree_frm, orient="vertical")
    pred_ph = ttk.Scrollbar(pred_tree_frm, orient="horizontal")
    self.pred_tree = ttk.Treeview(
        pred_tree_frm, columns=pred_cols, show="headings", height=7,
        yscrollcommand=pred_pv.set, xscrollcommand=pred_ph.set
    )
    pred_pv.config(command=self.pred_tree.yview)
    pred_ph.config(command=self.pred_tree.xview)

    pred_col_w = {
        "Item": 150, "Type": 48, "Current": 90,
        "1m": 82, "1h": 82, "4h": 82, "1d": 82, "1mo": 82,
        "Confidence": 80, "Alert": 170,
    }
    for col in pred_cols:
        self.pred_tree.heading(col, text=col)
        self.pred_tree.column(col, width=pred_col_w.get(col, 80), anchor="center")

    self.pred_tree.grid(row=0, column=0, sticky="nsew")
    pred_pv.grid(row=0, column=1, sticky="ns")
    pred_ph.grid(row=1, column=0, sticky="ew")

    self.pred_tree.tag_configure("pred_favorable",   foreground="#a6e3a1")
    self.pred_tree.tag_configure("pred_unfavorable", foreground="#f38ba8")
    self.pred_tree.tag_configure("pred_neutral",     foreground="#cdd6f4")

    # ── Shared state ──────────────────────────────────────────────────
    self.slot_detail_lbl = ttk.Label(slot_lf, text="", wraplength=1000, anchor="w")
    self.slot_detail_lbl.grid(row=2, column=0, sticky="ew", padx=6, pady=(2, 4))
    self.slot_tree.bind("<<TreeviewSelect>>", self._slot_on_select)

    self._slot_auto_job = None
    self._slot_scan_inflight = False
    self._slot_actions: list = []
    self._synced_slot_keys: set = set()              # dedup tracker for auto-sync
    self._slot_pred_last_notified: Dict[Tuple[int, str], float] = {}

def _slot_sync_to_tracker(self, actions: list):
    """Auto-insert/close flip tracker entries based on completed GE slot actions."""
    if not getattr(self, "conn", None):
        return
    if not getattr(self, "_db_alive", True):
        return
    if not hasattr(self, "_synced_slot_keys"):
        self._synced_slot_keys = set()

    changed = False
    cur = self.conn.cursor()

    for act in actions:
        # Unique key per offer so we don't double-insert across refreshes
        key = (act.item_name, act.is_buy, act.offer_price or 0, act.qty_total)

        # SELL_NOW or HOLD_LOSS = buy order fully filled → record as open flip (need to sell)
        if act.action in ("SELL_NOW", "HOLD_LOSS") and act.is_buy:
            if key not in self._synced_slot_keys:
                self._synced_slot_keys.add(key)
                existing = cur.execute(
                    "SELECT id FROM flips WHERE name=? AND buy=? "
                    "AND COALESCE(status,'open')='open' " + self._flip_world_sql(),
                    (act.item_name, act.offer_price or 0)
                ).fetchone()
                if not existing:
                    ts = int(time.time())
                    cur.execute(
                        "INSERT INTO flips (item_id,name,buy,sell,profit_unit,qty,"
                        "est_profit,roi_pct,vol_buy,vol_sell,timeframe,ts,status,notes) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (act.item_id, act.item_name, act.offer_price or 0, 0, 0,
                         act.qty_total, 0, 0.0, 0, 0, "slot_advisor", ts,
                         "open", self._world_note("[auto] Buy complete — waiting to sell"))
                    )
                    changed = True

        # COMPLETE on a BUY = bought & collected → also open flip if not present
        elif act.action == "COMPLETE" and act.is_buy:
            if key not in self._synced_slot_keys:
                self._synced_slot_keys.add(key)
                existing = cur.execute(
                    "SELECT id FROM flips WHERE name=? AND buy=? "
                    "AND COALESCE(status,'open')='open' " + self._flip_world_sql(),
                    (act.item_name, act.offer_price or 0)
                ).fetchone()
                if not existing:
                    ts = int(time.time())
                    cur.execute(
                        "INSERT INTO flips (item_id,name,buy,sell,profit_unit,qty,"
                        "est_profit,roi_pct,vol_buy,vol_sell,timeframe,ts,status,notes) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (act.item_id, act.item_name, act.offer_price or 0, 0, 0,
                         act.qty_total, 0, 0.0, 0, 0, "slot_advisor", ts,
                         "open", self._world_note("[auto] Buy collected — waiting to sell"))
                    )
                    changed = True

        # COMPLETE on a SELL = sell done → close the matching open flip
        elif act.action == "COMPLETE" and not act.is_buy:
            if key not in self._synced_slot_keys:
                self._synced_slot_keys.add(key)
                sell_p = act.offer_price or 0
                row = cur.execute(
                    "SELECT id,buy,qty FROM flips WHERE name=? "
                    "AND COALESCE(status,'open')='open' " + self._flip_world_sql() + " ORDER BY ts DESC LIMIT 1",
                    (act.item_name,)
                ).fetchone()
                if row:
                    rid, buy_p, qty = row
                    buy_p = buy_p or 0
                    qty   = qty or act.qty_total or 1
                    tax   = resale_cost(sell_p, act.item_name) if sell_p else 0
                    ppu   = sell_p - buy_p - tax
                    est   = ppu * qty
                    roi   = (est / (buy_p * qty) * 100) if buy_p and qty else 0.0
                    cur.execute(
                        "UPDATE flips SET sell=?,profit_unit=?,est_profit=?,"
                        "roi_pct=?,status='closed',notes=? WHERE id=?",
                        (sell_p, ppu, est, roi,
                         self._world_note("[auto] Sold via GE Slot Advisor"), rid)
                    )
                    changed = True

    if changed:
        self.conn.commit()
        self.root.after(0, self.load_flip_tracker)

def _refresh_slot_characters(self):
    try:
        chars = _fu_list_characters()
        values = ["Auto"] + chars
    except Exception:
        values = ["Auto"]
    self.slot_char_combo["values"] = values
    if self.slot_char_var.get() not in values:
        self.slot_char_var.set("Auto")

def _slot_auto_toggle(self):
    self._cancel_slot_auto_job()
    if self.slot_auto_var.get():
        self.run_slot_scan()
        self._schedule_slot_auto_tick()

def _slot_auto_tick(self):
    if self.slot_auto_var.get():
        self.run_slot_scan()
        self._schedule_slot_auto_tick()

def run_slot_scan(self):
    if self._slot_scan_inflight:
        self.slot_status_lbl.config(text="Slot scan already running…")
        return

    try:
        character = self._slot_character_selection()
    except Exception:
        character = None

    self._slot_scan_inflight = True
    self.slot_status_lbl.config(text="Reading your Ryurex plugin slots…")
    self.slot_run_btn.config(state="disabled")
    threading.Thread(
        target=self._compute_slot_report,
        args=(character,),
        daemon=True,
    ).start()

def _compute_slot_report(self, character: Optional[str]):
    if not HAS_SLOT_ADVISOR:
        self.root.after(0, lambda: self.slot_status_lbl.config(
            text="slot_advisor module unavailable."))
        self.root.after(0, lambda: setattr(self, "_slot_scan_inflight", False))
        self.root.after(0, lambda: self.slot_run_btn.config(state="normal"))
        return
    try:
        offers = _fu_current_offers(character)
        free = _fu_free_slots(character)

        if not offers:
            self.root.after(0, lambda f=free: self._slot_set_no_offers_ui(f))
            return

        ua = "RYUREXUltimateFlipper - SlotAdvisor"
        latest_raw = get_json("latest", ua).get("data", {})
        live_prices = self._slot_live_prices_from_latest(latest_raw)
        names = getattr(self, "item_name_map", None) or {}
        for offer in offers:  # the tax depends on the name, which the plugin does not always send
            if offer["item_name"] in ("", f"item#{offer['item_id']}"):
                offer["item_name"] = names.get(offer["item_id"]) or offer["item_name"]

        actions = _fu_analyze_offers(offers, live_prices)
        self.root.after(0, lambda a=actions, f=free: self._slot_populate(a, f))
    except FileNotFoundError as e:
        msg = str(e)
        self.root.after(0, lambda m=msg: self.slot_status_lbl.config(text=f"FU Error: {m}"))
        self.root.after(0, lambda: setattr(self, "_slot_scan_inflight", False))
        self.root.after(0, lambda: self.slot_run_btn.config(state="normal"))
    except Exception as e:
        self.logger.exception("Slot scan error: %s", e)
        msg = str(e)
        self.root.after(0, lambda m=msg: self.slot_status_lbl.config(text=f"Error: {m}"))
        self.root.after(0, lambda: setattr(self, "_slot_scan_inflight", False))
        self.root.after(0, lambda: self.slot_run_btn.config(state="normal"))

def _slot_populate(self, actions: list, free_count: int):
    self._slot_actions = actions
    tree = self.slot_tree
    for row in tree.get_children():
        tree.delete(row)
    for act in actions:
        tree.insert("", "end", values=self._format_slot_tree_row(act), tags=self._slot_row_tags(act))
    self.slot_free_lbl.config(text=f"Free slots: {free_count}/8")
    self.slot_status_lbl.config(
        text=f"{len(actions)} active slot(s) — updated {dt.datetime.now().strftime('%H:%M:%S')}")
    self._slot_scan_inflight = False
    self.slot_run_btn.config(state="normal")
    self._slot_sync_to_tracker(actions)
    # Auto-trigger predictions for the newly loaded slot items
    self.root.after(200, self._refresh_slot_predictions)

def _slot_on_select(self, _event=None):
    vals = self._selected_slot_tree_values()
    if vals:
        self.slot_detail_lbl.config(text=self._slot_detail_text(vals))

def _refresh_slot_predictions(self):
    """Trigger background computation of price predictions for all active slot items."""
    if not self._slot_actions:
        self.pred_status_lbl.config(text="No active GE slots — refresh slots first.")
        return
    items = self._slot_prediction_items()
    if not items:
        self.pred_status_lbl.config(text="No slot items with valid IDs.")
        return
    self.pred_status_lbl.config(text="Fetching timeseries data…")
    threading.Thread(
        target=self._compute_slot_predictions,
        args=(items,),
        daemon=True
    ).start()

def _fetch_item_timeseries_mids(self, item_id: int, timestep: str, ua: str,
                                max_bars: int = 200) -> List[float]:
    """Fetch /timeseries for one item at *timestep*, return list of mid prices (oldest→newest)."""
    try:
        data = get_json(f"timeseries?id={item_id}&timestep={timestep}", ua)
        bars: List[dict] = data.get("data", [])
        if not bars:
            return []
        recent = bars[-max_bars:] if len(bars) > max_bars else bars
        mids: List[float] = []
        for bar in recent:
            h = safe_int(bar.get("avgHighPrice") or 0)
            lo = safe_int(bar.get("avgLowPrice") or 0)
            if h > 0 and lo > 0:
                mids.append((h + lo) / 2.0)
        return mids
    except Exception:
        return []

def _predict_direction(prices: List[float], lookback: int,
                       horizon: int) -> Dict[str, Any]:
    """OLS linear regression over last *lookback* prices; extrapolate *horizon* bars ahead.

    Returns dict: dir (↑/↓/→), pct (predicted % change), conf (R²-based quality 0–1).
    """
    tail = prices[-lookback:] if len(prices) >= lookback else prices
    n = len(tail)
    if n < 3:
        return {"dir": "→", "pct": 0.0, "conf": 0.0}
    try:
        arr       = np.array(tail, dtype=float)
        x         = np.arange(n, dtype=float)
        slope, intercept = np.polyfit(x, arr, 1)
        current   = arr[-1]
        predicted = slope * (n - 1 + horizon) + intercept
        pct       = (predicted - current) / current * 100.0 if current > 0 else 0.0

        # R² as quality proxy
        y_fit  = np.polyval([slope, intercept], x)
        ss_res = float(np.sum((arr - y_fit) ** 2))
        ss_tot = float(np.sum((arr - float(arr.mean())) ** 2))
        r2     = float(np.clip(1.0 - ss_res / ss_tot, 0.0, 1.0)) if ss_tot > 0 else 0.0

        # Scale conf by magnitude — needs ≥ 1% predicted to reach max confidence
        conf = float(np.clip(r2 * min(1.0, abs(pct) / 1.0), 0.0, 1.0))

        if pct > 0.3:
            direction = "↑"
        elif pct < -0.3:
            direction = "↓"
        else:
            direction = "→"
        return {"dir": direction, "pct": round(pct, 2), "conf": round(conf, 3)}
    except Exception:
        return {"dir": "→", "pct": 0.0, "conf": 0.0}

def _compute_slot_predictions(self, items: List[Tuple[int, str, str]]):
    """Background worker: fetch per-item timeseries and compute multi-horizon price direction."""
    try:
        ua = "RYUREXUltimateFlipper - SlotPredictions"
        lat_raw = get_json("latest", ua).get("data", {})

        results: List[Dict[str, Any]] = []
        seen_ids: set = set()

        for item_id, item_name, slot_type in items:
            if item_id in seen_ids:
                continue
            seen_ids.add(item_id)

            try:
                current_price = self._slot_current_price(item_id, lat_raw)
                preds = self._slot_prediction_pack(item_id, ua)
                rsi_14 = self._slot_item_rsi(item_id)
                self._apply_slot_rsi_bias(preds, rsi_14)
                results.append(
                    self._build_slot_prediction_result(
                        item_id,
                        item_name,
                        slot_type,
                        current_price,
                        preds,
                        rsi_14,
                    )
                )
            except Exception as item_err:
                self.logger.warning("Prediction error for %s: %s", item_name, item_err)
                continue

        self.root.after(0, lambda r=results: self._slot_populate_predictions(r))
    except Exception as e:
        self.logger.exception("Slot predictions compute error: %s", e)
        self.root.after(0, lambda: self.pred_status_lbl.config(text=f"Prediction error: {e}"))

def _slot_populate_predictions(self, results: List[Dict[str, Any]]):
    """Populate the Predictions treeview and fire alerts (runs on main thread)."""
    tree = self.pred_tree
    tree.delete(*tree.get_children())
    self._slot_pred_results_by_item = {safe_int(r.get("item_id"), 0): r for r in results}
    self._slot_pred_results_by_name = {
        str(r.get("item_name", "")): r for r in results if r.get("item_name")
    }

    if not results:
        self.pred_status_lbl.config(text="No predictions available.")
        return

    for r in results:
        values, tag = self._slot_prediction_tree_row(r)
        tree.insert("", "end", values=values, tags=(tag,))

    ts = dt.datetime.now().strftime("%H:%M:%S")
    fired = self._slot_check_price_alerts(results)
    fired_note = f" | alerts: {fired}" if fired > 0 else ""
    self.pred_status_lbl.config(text=f"Predictions updated {ts}{fired_note}")
    self._slot_check_prediction_alerts(results)

def _slot_check_prediction_alerts(self, results: List[Dict[str, Any]]):
    """Fire winsound / Discord notifications when predictions cross magnitude thresholds."""
    # Slot prediction alerts are disabled (no sound or Discord calls).
    self.logger.debug("Slot prediction alerts disabled — skipping %d results", len(results))
    return

def apply_slot_advisor_overrides(cls) -> None:
    cls.setup_slot_advisor_tab = setup_slot_advisor_tab
    cls._slot_sync_to_tracker = _slot_sync_to_tracker
    cls._refresh_slot_characters = _refresh_slot_characters
    cls._slot_auto_toggle = _slot_auto_toggle
    cls._slot_auto_tick = _slot_auto_tick
    cls.run_slot_scan = run_slot_scan
    cls._compute_slot_report = _compute_slot_report
    cls._slot_populate = _slot_populate
    cls._slot_on_select = _slot_on_select
    cls._refresh_slot_predictions = _refresh_slot_predictions
    cls._fetch_item_timeseries_mids = _fetch_item_timeseries_mids
    cls._predict_direction = staticmethod(_predict_direction)
    cls._compute_slot_predictions = _compute_slot_predictions
    cls._slot_populate_predictions = _slot_populate_predictions
    cls._slot_check_prediction_alerts = _slot_check_prediction_alerts
