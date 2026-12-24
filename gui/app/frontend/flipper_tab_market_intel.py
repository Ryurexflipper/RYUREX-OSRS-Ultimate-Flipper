from __future__ import annotations

import datetime as dt
import sqlite3
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Any, Dict, List, Optional, Tuple

import json
import os
import sys

from flipper_api_notifier import get_json
from flipper_utils import safe_float, safe_int

_APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
try:
    from app.backend.runtime_paths import writable_root as _writable_root
except ImportError:
    from runtime_paths import writable_root as _writable_root
_DATA_DIR = os.path.join(_writable_root(_APP_DIR), "data")  # next to the exe when frozen
FLEET_DB_PATH = os.path.join(_DATA_DIR, "local_paper_fleet.db")
COLLECTOR_PLAN_PATH = os.path.join(_DATA_DIR, "fleet_collector_plan.json")
COLLECTOR_CHOSEN_PATH = os.path.join(_DATA_DIR, "fleet_collector_plan.chosen.json")
COLLECTOR_STOP_PATH = os.path.join(_DATA_DIR, "fleet_collector.stop")
COLLECTOR_POLL_MS = 60_000          # status refresh while the collector runs
COLLECTOR_SYNC_EVERY_S = 180        # signal auto-fill cadence while it runs

MI_COLUMNS = ("Item", "Style", "Buy at (low)", "Sell at (high)", "Now (mid)", "Margin after tax",
              "Qty / GE limit", "Profit per flip", "Hold time", "Proven (sim)", "Confidence", "Age", "Notes")
MI_COL_WIDTHS = {
    "Item": 170, "Style": 150, "Buy at (low)": 100, "Sell at (high)": 100, "Now (mid)": 100,
    "Margin after tax": 130, "Qty / GE limit": 100, "Profit per flip": 110, "Hold time": 90,
    "Proven (sim)": 210, "Confidence": 80, "Age": 60, "Notes": 320,
}


def _fc():
    """Import the backend fleet_collector module (backend dir is on sys.path in the app; add it for tools)."""
    backend = os.path.join(_APP_DIR, "backend")
    if backend not in sys.path:
        sys.path.insert(0, backend)
    import fleet_collector  # type: ignore
    return fleet_collector


def _fmt_gp(v: Any) -> str:
    return f"{int(v):,}" if v else "\u2014"


def _fmt_age(secs: float) -> str:
    secs = max(0, int(secs))
    if secs < 3600:
        return f"{secs // 60} min"
    if secs < 86400:
        return f"{secs // 3600} h"
    return f"{secs // 86400} d"


def format_fleet_row(d: Dict[str, Any], now_ts: int) -> Tuple[str, ...]:
    """Table values for one collector row (dict from fleet_collector.build_fleet_signal_rows)."""
    fc = _fc()
    proven = "No closed flips yet"
    if d.get("closed"):
        share = d["wins"] / d["closed"] * 100.0
        proven = f"{d['closed']} flips, {share:.0f}% won, {d['realized']:+,} gp"
    hold = fc.format_duration(d["hold_secs"]) if d.get("hold_secs") is not None else "not sold yet"
    limit = d.get("buy_limit") or 0
    return (
        d["item_name"],
        d.get("fleet") or f"Fleet \u00b7 {fc.STYLE_SHORT[d['style']]}",
        _fmt_gp(d["buy_at"]),
        _fmt_gp(d["sell_at"]),
        _fmt_gp(d["now"]),
        f"{d['margin_each']:,} ({d['margin_pct']:.1f}%)",
        f"{d['qty']:,} / {limit:,}" if limit else f"{d['qty']:,}",
        f"{d['profit_per_flip']:,}",
        hold,
        proven,
        f"{d['confidence_pct']}%",
        _fmt_age(now_ts - d["last_ts"]),
        d.get("notes", ""),
    )


def format_manual_row(name, sig_type, direction, confidence, entry, current, target, created_at, notes, now_ts) -> Tuple[str, ...]:
    fc = _fc()
    margin = "\u2014"
    if entry and target:
        m = fc.net_sell(int(target), name) - int(entry)
        margin = f"{m:,} ({m / int(entry) * 100:.1f}%)"
    note = (notes or "").strip()
    if str(direction).upper() == "DOWN":
        note = ("Expects the price to fall. " + note).strip()
    kind = sig_type.split(":", 1)[1].strip() if ":" in sig_type else sig_type
    return (
        name, f"Manual \u00b7 {kind}", _fmt_gp(entry), _fmt_gp(target), _fmt_gp(current), margin,
        "\u2014", "\u2014", "\u2014", "\u2014", str(confidence or "").title(),
        _fmt_age(now_ts - int(created_at or now_ts)), note,
    )


def _mi_confidence_weight(self, confidence: str) -> float:
    conf = (confidence or "").strip().upper()
    if conf == "HIGH":
        return 1.0
    if conf == "MEDIUM":
        return 0.6
    if conf == "LOW":
        return 0.3
    return 0.2

def setup_market_intel_tab(self):
    """Market Intelligence: manual investment signals with live price tracking."""
    outer = self.market_intel_frame
    self.mi_inner_nb = ttk.Notebook(outer)
    self.mi_inner_nb.pack(fill="both", expand=True)
    frm = ttk.Frame(self.mi_inner_nb)
    self.mi_inner_nb.add(frm, text="Signals")
    self.mi_fleet_frame = ttk.Frame(self.mi_inner_nb)
    self.mi_inner_nb.add(self.mi_fleet_frame, text="Fleet Simulator & Market Intel")
    self._mi_build_fleet_results()

    toolbar = ttk.Frame(frm)
    toolbar.pack(fill="x", padx=10, pady=(8, 4))

    ttk.Button(toolbar, text="Add Signal",
               command=self._mi_add_signal).pack(side="left", padx=4)
    ttk.Button(toolbar, text="Add Examples",
           command=self._mi_add_examples).pack(side="left", padx=4)
    ttk.Button(toolbar, text="Refresh Prices",
               command=self.run_market_intel_refresh).pack(side="left", padx=4)
    ttk.Button(toolbar, text="Delete Selected",
               command=self._mi_delete).pack(side="left", padx=4)
    ttk.Button(toolbar, text="Clear All",
               command=self._mi_clear_all).pack(side="left", padx=4)
    ttk.Button(toolbar, text="Export CSV",
               command=self._mi_export_csv).pack(side="left", padx=4)
    ttk.Button(toolbar, text="Run Fleet Collector",
               command=self._mi_run_collector).pack(side="left", padx=(12, 4))
    ttk.Button(toolbar, text="Stop Collector",
               command=self._mi_stop_collector).pack(side="left", padx=4)

    self.mi_auto_var = tk.BooleanVar(value=True)
    ttk.Checkbutton(toolbar, text="Auto (5m)", variable=self.mi_auto_var,
                    command=self._mi_auto_toggle).pack(side="left", padx=4)

    self.mi_status_lbl = ttk.Label(
        toolbar, text="Add signals and click 'Refresh Prices' to track.")
    self.mi_status_lbl.pack(side="left", padx=12)

    self.mi_summary_lbl = ttk.Label(frm, text="", font=("Segoe UI", 9))
    self.mi_summary_lbl.pack(fill="x", padx=10, pady=(2, 0))

    self.mi_collector_lbl = ttk.Label(frm, text="Fleet collector: not running. Press 'Run Fleet Collector' to start it.",
                                      font=("Segoe UI", 9), justify="left")
    self.mi_collector_lbl.pack(fill="x", padx=10, pady=(2, 0))
    ttk.Label(
        frm,
        text=("Fleet rows are simulated (paper trades, trade-through fills, after 2% GE tax). Buy at = current "
              "insta-sell low, Sell at = current insta-buy high. Hold time = average buy-to-sell time of the "
              "fleet's closed flips. Confidence = volume, price stability and spread score at the last buy "
              "(0-100%), not a chance of winning."),
        font=("Segoe UI", 8), wraplength=1400, justify="left",
    ).pack(fill="x", padx=10, pady=(2, 0))

    cols = MI_COLUMNS
    tree_frm = ttk.Frame(frm)
    tree_frm.pack(fill="both", expand=True, padx=10, pady=(8, 6))

    pv = ttk.Scrollbar(tree_frm, orient="vertical")
    ph = ttk.Scrollbar(tree_frm, orient="horizontal")
    self.mi_tree = ttk.Treeview(tree_frm, columns=cols, show="headings",
                                 yscrollcommand=pv.set, xscrollcommand=ph.set)
    pv.config(command=self.mi_tree.yview)
    ph.config(command=self.mi_tree.xview)

    for col in cols:
        self.mi_tree.heading(col, text=col,
                              command=lambda _c=col: self._mi_sort(_c))
        anchor = "w" if col in ("Item", "Style", "Proven (sim)", "Notes") else "e"
        self.mi_tree.column(col, width=MI_COL_WIDTHS.get(col, 90), anchor=anchor, stretch=(col == "Notes"))

    self.mi_tree.grid(row=0, column=0, sticky="nsew")
    pv.grid(row=0, column=1, sticky="ns")
    ph.grid(row=1, column=0, sticky="ew")
    tree_frm.rowconfigure(0, weight=1)
    tree_frm.columnconfigure(0, weight=1)

    self.mi_tree.tag_configure("up_win",   foreground="#a6e3a1")
    self.mi_tree.tag_configure("down_win", foreground="#a6e3a1")
    self.mi_tree.tag_configure("losing",   foreground="#f38ba8")
    self.mi_tree.tag_configure("neutral",  foreground="#cdd6f4")

    self.mi_tree.bind("<Double-1>", self._mi_edit_notes)

    self._mi_sort_col:  Optional[str] = None
    self._mi_sort_asc:  bool = True
    self._mi_auto_job = None
    self._mi_refresh_inflight = False
    self._mi_collector_proc = None
    self._mi_collector_poll_id = None
    self._mi_collector_last_sync = 0.0
    self._mi_collector_stop_deadline = 0.0

    try:
        with self._db_lock:
            _fc().ensure_details_column(self.conn)
            self.conn.commit()
    except Exception:
        self.logger.warning("Could not add details_json to investment_signals", exc_info=True)

    self.root.after(600, self._mi_populate_from_db)
    self.root.after(900, self._mi_fleet_refresh)

def _mi_signal_id_from_row(self, row_id: str) -> Optional[int]:
    for tag in self.mi_tree.item(row_id, "tags"):
        if tag.startswith("sig_"):
            return int(tag[4:])
    return None

def _mi_row_delta(self, entry_price: int, current_price: int) -> Tuple[float, str]:
    if entry_price and current_price and entry_price > 0:
        delta_pct = (current_price - entry_price) / entry_price * 100.0
        return delta_pct, f"{delta_pct:+.1f}%"
    return 0.0, "—"

def _mi_row_tag(self, direction: str, delta_pct: float) -> Tuple[str, bool]:
    is_win = ((direction == "UP" and delta_pct > 0) or
              (direction == "DOWN" and delta_pct < 0))
    if is_win:
        return ("up_win" if direction == "UP" else "down_win"), True
    if delta_pct != 0.0:
        return "losing", False
    return "neutral", False

def _mi_display_signal_label(self, sig_type: str) -> str:
    return sig_type.split(":")[0] if ":" in sig_type else sig_type

def _mi_sort_value(self, value: str) -> Any:
    v = value.strip().replace(",", "").replace("%", "").replace("+", "")\
        .replace("d", "").replace("—", "0")
    try:
        return float(v)
    except Exception:
        return v.lower()

def _mi_export_rows(self) -> List[Tuple[Any, ...]]:
    cur = self.conn.cursor()
    cur.execute(
        """
            SELECT item_name, signal_type, direction, confidence,
                   entry_price, current_price, target_price, notes, created_at
            FROM investment_signals ORDER BY created_at DESC
        """
    )
    return cur.fetchall()

def _mi_find_item_id_by_name(self, name: str) -> Optional[int]:
    return next((item["id"] for item in self.mapping if item.get("name") == name), None)

def _mi_find_item_name_by_candidates(self, candidates: List[str]) -> Optional[str]:
    candidate_set = set(candidates)
    for item in self.mapping:
        name = item.get("name")
        if name in candidate_set:
            return str(name)
    return None

def _mi_signal_exists(self, item_id: int, signal_type: str, direction: str) -> bool:
    cur = self.conn.cursor()
    cur.execute(
        """
            SELECT 1 FROM investment_signals
            WHERE item_id=? AND signal_type=? AND direction=?
            LIMIT 1
        """,
        (item_id, signal_type, direction),
    )
    return cur.fetchone() is not None

def _mi_example_templates(self) -> List[Dict[str, Any]]:
    return [
        {
            "candidates": ["Bandos chestplate", "Bandos tassets"],
            "signal_type": "S1: BiS Displacement",
            "direction": "DOWN",
            "confidence": "HIGH",
            "target_mult": 0.90,
            "notes": "Example: stronger competing item can displace legacy BiS demand.",
        },
        {
            "candidates": ["Ranarr weed", "Snapdragon", "Toadflax"],
            "signal_type": "S2: Drop Rate / Supply Change",
            "direction": "UP",
            "confidence": "HIGH",
            "target_mult": 1.12,
            "notes": "Example: supply reduction or bot bans tightening herb supply.",
        },
        {
            "candidates": ["Prayer potion(4)", "Saradomin brew(4)", "Super restore(4)"],
            "signal_type": "S4: Content Demand Shift",
            "direction": "UP",
            "confidence": "MEDIUM",
            "target_mult": 1.10,
            "notes": "Example: new PvM content increases consumable demand.",
        },
        {
            "candidates": ["Abyssal whip", "Dragon claws", "Toxic blowpipe"],
            "signal_type": "S5: Meta Rebalancing",
            "direction": "UP",
            "confidence": "MEDIUM",
            "target_mult": 1.08,
            "notes": "Example: buffed combat item after rebalance pass.",
        },
    ]

def _mi_add_examples(self) -> None:
    """Insert several Market Intelligence example signals using current live prices."""
    try:
        latest_raw = get_json("latest", "RYUREXUltimateFlipper-MIExamples").get("data", {})
        inserted = 0
        skipped = 0
        for tpl in self._mi_example_templates():
            name = self._mi_find_item_name_by_candidates(tpl["candidates"])
            if not name:
                skipped += 1
                continue
            item_id = self._mi_find_item_id_by_name(name)
            if not item_id:
                skipped += 1
                continue
            signal_type = str(tpl["signal_type"])
            direction = str(tpl["direction"])
            if self._mi_signal_exists(item_id, signal_type, direction):
                skipped += 1
                continue

            mid = self._mi_mid_price(latest_raw, item_id)
            entry = mid if mid > 0 else 0
            mult = safe_float(tpl.get("target_mult", 1.0), 1.0)
            target = int(entry * mult) if entry > 0 else 0
            self._mi_insert_signal(
                item_id,
                name,
                signal_type,
                direction,
                str(tpl["confidence"]),
                entry,
                target,
                str(tpl["notes"]),
            )
            inserted += 1

        self._mi_populate_from_db()
        self.mi_status_lbl.config(
            text=f"Added {inserted} example signal(s)" + (f"; skipped {skipped}." if skipped else ".")
        )
        if inserted == 0:
            messagebox.showinfo("Market Intelligence", "No new examples added (already present or item not found).")
    except Exception as e:
        self.logger.exception("Failed to add MI examples: %s", e)
        messagebox.showerror("Market Intelligence", f"Failed to add examples: {e}")

def _mi_search_item_names(self, query: str, max_results: int = 8) -> List[str]:
    q = query.lower()
    if len(q) < 2:
        return []
    blocked = {b["id"] for b in self.blocklist}
    results: List[str] = []
    for item in self.mapping:
        if item.get("id") in blocked:
            continue
        if q in item.get("name", "").lower():
            results.append(item["name"])
            if len(results) >= max_results:
                break
    return results

def _mi_autofill_entry_price(self, item_name: str) -> int:
    item_id = self._mi_find_item_id_by_name(item_name)
    if not item_id:
        return 0
    data = get_json("latest", "RYUREXUltimateFlipper-MI").get("data", {}).get(str(item_id), {})
    high = safe_int(data.get("high") or 0)
    low = safe_int(data.get("low") or 0)
    return (high + low) // 2

def _mi_insert_signal(
    self,
    item_id: int,
    item_name: str,
    signal_type: str,
    direction: str,
    confidence: str,
    entry_price: int,
    target_price: int,
    notes: str,
) -> None:
    cur = self.conn.cursor()
    cur.execute(
        """
            INSERT INTO investment_signals
                (item_id, item_name, signal_type, direction, confidence,
                 entry_price, current_price, target_price, notes,
                 created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?,
                    strftime('%s','now'), strftime('%s','now'))
        """,
        (item_id, item_name, signal_type, direction, confidence, entry_price, entry_price, target_price, notes),
    )
    self.conn.commit()

def _mi_signal_rows(self) -> List[Tuple[int, int]]:
    cur = self.conn.cursor()
    cur.execute("SELECT id, item_id FROM investment_signals")
    return cur.fetchall()

def _mi_mid_price(self, latest_raw: Dict[str, Any], item_id: int) -> int:
    data = latest_raw.get(str(item_id), {})
    high = safe_int(data.get("high") or 0)
    low = safe_int(data.get("low") or 0)
    return (high + low) // 2 if (high and low) else (high or low)

def _mi_apply_price_update(self, sig_id: int, item_id: int, latest_raw: Dict[str, Any], now_ts: int, cur: sqlite3.Cursor) -> None:
    """Now (mid) for every row; fleet collector rows also get Buy at = low and Sell at = high from the market."""
    data = latest_raw.get(str(item_id), {})
    low = safe_int(data.get("low") or 0)
    high = safe_int(data.get("high") or 0)
    mid = self._mi_mid_price(latest_raw, item_id)
    if mid <= 0:
        return
    cur.execute(
        """UPDATE investment_signals SET current_price=?, updated_at=?,
               entry_price = CASE WHEN signal_type LIKE 'Fleet collector%' AND ? > 0 THEN ? ELSE entry_price END,
               target_price = CASE WHEN signal_type LIKE 'Fleet collector%' AND ? > 0 THEN ? ELSE target_price END
           WHERE id=?""",
        (mid, now_ts, low, low, high, high, sig_id),
    )

def _mi_auto_toggle(self):
    self._cancel_mi_auto_job()
    if self.mi_auto_var.get():
        self.run_market_intel_refresh()
        self._schedule_mi_auto_tick()

def _mi_auto_tick(self):
    if self.mi_auto_var.get():
        self.run_market_intel_refresh()
        self._schedule_mi_auto_tick()

def _mi_add_signal(self):
    """Dialog to add a new investment signal."""
    dlg = tk.Toplevel(self.root)
    dlg.title("Add Market Signal")
    dlg.geometry("520x440")
    dlg.grab_set()
    dlg.configure(bg=self.colors["background"])

    form = ttk.Frame(dlg)
    form.pack(fill="both", expand=True, padx=16, pady=12)
    form.columnconfigure(1, weight=1)

    ttk.Label(form, text="Item name:").grid(row=0, column=0, sticky="w", pady=4)
    item_var = tk.StringVar()
    item_entry = ttk.Entry(form, textvariable=item_var, width=34)
    item_entry.grid(row=0, column=1, sticky="ew", pady=4)
    item_entry.focus()

    result_box = tk.Listbox(form, height=5, width=34,
                             bg=self.colors["tree_bg"],
                             fg=self.colors["foreground"])
    result_box.grid(row=1, column=1, sticky="ew")

    def _update_search(*_):
        result_box.delete(0, "end")
        for name in self._mi_search_item_names(item_var.get(), max_results=8):
            result_box.insert("end", name)

    def _pick(_event=None):
        sel = result_box.curselection()
        if sel:
            item_var.set(result_box.get(sel[0]))

    item_var.trace_add("write", _update_search)
    result_box.bind("<<ListboxSelect>>", _pick)

    ttk.Label(form, text="Signal type:").grid(row=2, column=0, sticky="w", pady=4)
    sig_var = tk.StringVar(value="S4: Content Demand Shift")
    sig_combo = ttk.Combobox(form, textvariable=sig_var, width=32, state="readonly")
    sig_combo["values"] = [
        "S1: BiS Displacement",
        "S2: Drop Rate / Supply Change",
        "S3: Item Sink Addition",
        "S4: Content Demand Shift",
        "S5: Meta Rebalancing",
        "S6: Production Meta Substitution",
        "Manual: Custom Note",
    ]
    sig_combo.grid(row=2, column=1, sticky="ew", pady=4)

    ttk.Label(form, text="Direction:").grid(row=3, column=0, sticky="w", pady=4)
    dir_var = tk.StringVar(value="UP")
    dir_frame = ttk.Frame(form)
    dir_frame.grid(row=3, column=1, sticky="w")
    ttk.Radiobutton(dir_frame, text="UP \u2191",   variable=dir_var, value="UP").pack(side="left")
    ttk.Radiobutton(dir_frame, text="DOWN \u2193", variable=dir_var, value="DOWN").pack(side="left", padx=8)

    ttk.Label(form, text="Confidence:").grid(row=4, column=0, sticky="w", pady=4)
    conf_var = tk.StringVar(value="MEDIUM")
    ttk.Combobox(form, textvariable=conf_var, width=12, state="readonly",
                 values=["HIGH", "MEDIUM", "LOW"]).grid(row=4, column=1, sticky="w", pady=4)

    ttk.Label(form, text="Entry price:").grid(row=5, column=0, sticky="w", pady=4)
    ep_row_frame = ttk.Frame(form)
    ep_row_frame.grid(row=5, column=1, sticky="ew")
    entry_price_var = tk.StringVar(value="0")
    ttk.Entry(ep_row_frame, textvariable=entry_price_var, width=16).pack(side="left")

    def _auto_fill_ep():
        name = item_var.get().strip()
        try:
            mid = self._mi_autofill_entry_price(name)
            if mid > 0:
                entry_price_var.set(str(mid))
        except Exception:
            self.logger.warning("Auto-fill entry price failed for item '%s'", name, exc_info=True)
    ttk.Button(ep_row_frame, text="Auto-fill", command=_auto_fill_ep).pack(side="left", padx=6)

    ttk.Label(form, text="Target price:").grid(row=6, column=0, sticky="w", pady=4)
    target_var = tk.StringVar(value="0")
    ttk.Entry(form, textvariable=target_var, width=18).grid(row=6, column=1, sticky="w", pady=4)

    ttk.Label(form, text="Notes:").grid(row=7, column=0, sticky="nw", pady=4)
    notes_text = tk.Text(form, height=3, width=34,
                          bg=self.colors["tree_bg"], fg=self.colors["foreground"])
    self._style_text(notes_text)
    notes_text.grid(row=7, column=1, sticky="ew", pady=4)

    def _submit():
        name = item_var.get().strip()
        if not name:
            messagebox.showwarning("Add Signal", "Please enter an item name.", parent=dlg)
            return
        iid = self._mi_find_item_id_by_name(name)
        if not iid:
            messagebox.showwarning("Add Signal",
                                   f"'{name}' not found in GE mapping.", parent=dlg)
            return
        ep  = safe_int(entry_price_var.get())
        tp  = safe_int(target_var.get())
        notes = notes_text.get("1.0", "end").strip()
        try:
            self._mi_insert_signal(
                iid,
                name,
                sig_var.get(),
                dir_var.get(),
                conf_var.get(),
                ep,
                tp,
                notes,
            )
        except Exception as ex:
            messagebox.showerror("DB Error", str(ex), parent=dlg)
            return
        dlg.destroy()
        self._mi_populate_from_db()

    btn_frm = ttk.Frame(dlg)
    btn_frm.pack(fill="x", padx=16, pady=8)
    ttk.Button(btn_frm, text="Add Signal", command=_submit).pack(side="right", padx=4)
    ttk.Button(btn_frm, text="Cancel", command=dlg.destroy).pack(side="right")

def _mi_delete(self):
    sel = self.mi_tree.selection()
    if not sel:
        return
    if not messagebox.askyesno("Delete", f"Delete {len(sel)} signal(s)?"):
        return
    try:
        with self._db_lock:
            cur = self.conn.cursor()
            for row_id in sel:
                sig_id = self._mi_signal_id_from_row(row_id)
                if sig_id:
                    cur.execute("DELETE FROM investment_signals WHERE id = ?", (sig_id,))
            self.conn.commit()
    except Exception as e:
        messagebox.showerror("DB Error", str(e))
    self._mi_populate_from_db()

def _mi_clear_all(self):
    """Delete every Market Intel signal (manual and Fleet-Derived) after one confirmation."""
    count = len(self.mi_tree.get_children())
    if not count:
        return
    if not messagebox.askyesno("Clear All", f"Delete all {count} signal(s)? This cannot be undone."):
        return
    try:
        with self._db_lock:
            self.conn.execute("DELETE FROM investment_signals")
            self.conn.commit()
    except Exception as e:
        messagebox.showerror("DB Error", str(e))
    self._mi_populate_from_db()

def run_market_intel_refresh(self):
    if self._mi_refresh_inflight:
        self.mi_status_lbl.config(text="Refresh already running…")
        return
    self._mi_refresh_inflight = True
    self.mi_status_lbl.config(text="Refreshing live prices…")
    threading.Thread(target=self._compute_mi_refresh, daemon=True).start()

def _mi_populate_from_db(self):
    """Fill the table: fleet collector rows first (best realized profit on top), then manual signals."""
    try:
        cur = self.conn.cursor()
        cur.execute("""
            SELECT id, item_id, item_name, signal_type, direction, confidence,
                   entry_price, current_price, target_price, notes, created_at, details_json
            FROM investment_signals
            WHERE signal_type != 'Fleet-Derived'
        """)
        rows = cur.fetchall()
    except Exception:
        self.logger.warning("Market Intel: could not read signals", exc_info=True)
        self._mi_refresh_inflight = False
        return

    fc = _fc()
    tree = self.mi_tree
    for ch in tree.get_children():
        tree.delete(ch)

    now_ts = int(time.time())
    fleet_rows, manual_rows = [], []
    for row in rows:
        (sig_id, _iid, name, sig_type, direction, confidence,
         entry, current, target, notes, created_at, details) = row
        if str(sig_type).startswith(fc.SIGNAL_PREFIX) and details:
            try:
                d = json.loads(details)
            except ValueError:
                continue
            # Price refresh keeps entry/target/current live; recompute the after-tax margin from them.
            d["buy_at"], d["sell_at"], d["now"] = int(entry or d["buy_at"]), int(target or d["sell_at"]), int(current or d["now"])
            d["notes"] = notes or ""
            if d["buy_at"] and d["sell_at"]:
                d["margin_each"] = fc.net_sell(d["sell_at"], name) - d["buy_at"]
                d["margin_pct"] = d["margin_each"] / d["buy_at"] * 100.0
                d["profit_per_flip"] = d["margin_each"] * int(d.get("qty") or 0)
            if not fc.passes_style_floor(d.get("style"), int(d.get("margin_each") or 0), int(d.get("buy_limit") or 0)):
                continue  # owner floor per style (low vol 100,000 gp each, high vol 200,000 gp per buy limit)
            fleet_rows.append((sig_id, d))
        else:
            manual_rows.append((sig_id, row))

    # Per fleet (fleet1 first), best realized profit on top within each fleet.
    fleet_rows.sort(key=lambda x: (int(x[1].get("run_id") or 0), -int(x[1].get("realized", 0)),
                                   -int(x[1].get("profit_per_flip", 0))))
    for sig_id, d in fleet_rows:
        tag = "up_win" if d.get("realized", 0) > 0 else "losing" if d.get("realized", 0) < 0 else "neutral"
        tree.insert("", "end", values=format_fleet_row(d, now_ts), tags=(tag, f"sig_{sig_id}"))

    manual_rows.sort(key=lambda x: x[1][10] or 0, reverse=True)
    for sig_id, row in manual_rows:
        (_sid, _iid, name, sig_type, direction, confidence,
         entry, current, target, notes, created_at, _details) = row
        delta_pct, _ = self._mi_row_delta(entry, current)
        tag, _ = self._mi_row_tag(direction, delta_pct)
        tree.insert("", "end", values=format_manual_row(
            name, sig_type, direction, confidence, entry, current, target, created_at, notes, now_ts),
            tags=(tag, f"sig_{sig_id}"))

    total = len(fleet_rows) + len(manual_rows)
    realized = sum(int(d.get("realized", 0)) for _, d in fleet_rows)
    closed = sum(int(d.get("closed", 0)) for _, d in fleet_rows)
    self.mi_summary_lbl.config(
        text=(f"{len(fleet_rows)} fleet item(s) (simulated: {closed} closed flips, {realized:+,} gp net after tax)"
              f"  |  {len(manual_rows)} manual signal(s)") if total
        else "No signals yet. Run the Fleet Collector or click 'Add Signal'.")
    self.mi_status_lbl.config(
        text=f"{total} rows \u2014 updated {dt.datetime.now().strftime('%H:%M:%S')}")
    self._mi_refresh_inflight = False

def _mi_edit_notes(self, _event=None):
    sel = self.mi_tree.selection()
    if not sel:
        return
    row_id = sel[0]
    sig_id = self._mi_signal_id_from_row(row_id)
    if not sig_id:
        return
    current_notes = self.mi_tree.set(row_id, "Notes")
    new_notes = simpledialog.askstring("Edit Notes", "Notes:", initialvalue=current_notes)
    if new_notes is None:
        return
    try:
        cur = self.conn.cursor()
        cur.execute("UPDATE investment_signals SET notes=? WHERE id=?",
                    (new_notes.strip(), sig_id))
        self.conn.commit()
    except Exception as e:
        messagebox.showerror("DB Error", str(e))
    self._mi_populate_from_db()

def _mi_sort(self, col: str):
    if self._mi_sort_col == col:
        self._mi_sort_asc = not self._mi_sort_asc
    else:
        self._mi_sort_col = col
        self._mi_sort_asc = True
    tree = self.mi_tree
    rows = [(tree.set(c, col), c) for c in tree.get_children("")]

    def _cv(v: str):
        return self._mi_sort_value(v)
    rows.sort(key=lambda x: _cv(x[0]), reverse=not self._mi_sort_asc)
    for idx, (_, c) in enumerate(rows):
        tree.move(c, "", idx)

def _mi_export_csv(self):
    path = filedialog.asksaveasfilename(
        defaultextension=".csv",
        filetypes=[("CSV", "*.csv")],
        title="Export Market Signals")
    if not path:
        return
    try:
        rows = self._mi_export_rows()
        self._write_mi_csv(path, rows)
        messagebox.showinfo("Export", f"Exported {len(rows)} signal(s) to {path}")
    except Exception as e:
        messagebox.showerror("Export Error", str(e))

# ---------------------------------------------------------------------------
# Fleet collector (owner-triggered only; nothing here runs on a timer unless the owner started it)
# ---------------------------------------------------------------------------

def _mi_collector_running(self) -> bool:
    proc = getattr(self, "_mi_collector_proc", None)
    return proc is not None and proc.poll() is None


def _mi_ask_collector_plan(self) -> Optional[Tuple[int, int, int]]:
    """Modal dialog: number of fleets (1-8), capital per fleet (exact gp) and how many of them hold to target.

    Returns (fleets, capital, hold_fleets) or None on cancel.
    """
    fc = _fc()
    dlg = tk.Toplevel(self.root)
    dlg.title("Run Fleet Collector")
    dlg.transient(self.root)
    dlg.grab_set()
    dlg.configure(bg=self.colors["background"])
    form = ttk.Frame(dlg)
    form.pack(fill="both", expand=True, padx=16, pady=12)

    ttk.Label(form, text=f"Number of fleets ({fc.MIN_FLEETS} to {fc.MAX_FLEETS}):").grid(row=0, column=0, sticky="w", pady=4)
    n_var = tk.StringVar(value="2")
    ttk.Spinbox(form, from_=fc.MIN_FLEETS, to=fc.MAX_FLEETS, textvariable=n_var, width=6, state="readonly")\
        .grid(row=0, column=1, sticky="w", pady=4)
    ttk.Label(form, text="Capital per fleet (gp):").grid(row=1, column=0, sticky="w", pady=4)
    cap_var = tk.StringVar(value="50,000,000")
    cap_entry = ttk.Entry(form, textvariable=cap_var, width=18)
    cap_entry.grid(row=1, column=1, sticky="w", pady=4)

    def _reformat(_e=None):
        try:
            cap_var.set(f"{fc.parse_gp(cap_var.get()):,}")
        except ValueError:
            pass
    cap_entry.bind("<FocusOut>", _reformat)
    ttk.Label(form, text="Of these, Hold to target fleets:").grid(row=3, column=0, sticky="w", pady=4)
    hold_var = tk.StringVar(value="0")
    ttk.Spinbox(form, from_=0, to=fc.MAX_FLEETS, textvariable=hold_var, width=6, state="readonly")\
        .grid(row=3, column=1, sticky="w", pady=4)
    ttk.Label(
        form, wraplength=380, justify="left",
        text=("Each fleet is a simulated trader with its own capital and 8 GE slots. The collector picks a style "
              "per fleet from the current market: Low volume / high price (items of 1,000,000 gp or more, "
              "at most 5 bought per flip) or High volume / lower price (cheaper items, up to the GE buy limit). "
              "Hold to target fleets buy and keep the stock until it sells for "
              f"{int(fc.HOLD_TARGET_NET_PCT * 100)}% profit after GE tax, with no stop-loss; after {fc.HOLD_MAX_DAYS} days "
              "it is sold at the instant-sell price. Judge them on total profit including unsold stock, not on win rate. "
              "It runs only until you press Stop Collector."),
    ).grid(row=4, column=0, columnspan=2, sticky="w", pady=(8, 4))

    result: Dict[str, Any] = {}

    def _ok():
        try:
            n = int(n_var.get())
            hold = int(hold_var.get())
            if hold > n:
                raise ValueError(f"Hold to target fleets ({hold}) cannot be more than the number of fleets ({n})")
            cap = fc.parse_gp(cap_var.get())
            if not fc.MIN_CAPITAL_GP <= cap <= fc.MAX_CAPITAL_GP:
                raise ValueError(f"Capital per fleet must be {fc.MIN_CAPITAL_GP:,} to {fc.MAX_CAPITAL_GP:,} gp")
        except ValueError as exc:
            messagebox.showwarning("Run Fleet Collector", str(exc), parent=dlg)
            return
        result["plan"] = (n, cap, hold)
        dlg.destroy()

    btns = ttk.Frame(dlg)
    btns.pack(fill="x", padx=16, pady=(0, 12))
    ttk.Button(btns, text="Start", command=_ok).pack(side="right", padx=4)
    ttk.Button(btns, text="Cancel", command=dlg.destroy).pack(side="right")
    self.root.wait_window(dlg)
    return result.get("plan")


def _mi_run_collector(self) -> None:
    """Owner pressed Run Fleet Collector: ask for fleets and capital, then start the local fleet process."""
    if self._mi_collector_running():
        messagebox.showinfo("Fleet Collector", f"The collector is already running (pid {self._mi_collector_proc.pid}).")
        return
    plan = self._mi_ask_collector_plan()
    if not plan:
        return
    n, cap, hold = plan
    try:
        import subprocess
        fc = _fc()
        configured = str(getattr(self, "local_fleet_script_path", "") or "").strip()
        script_path = self._resolve_local_fleet_script_path(configured)
        if not script_path:
            messagebox.showerror("Fleet Collector", "Local fleet script (local_paper_fleet.py) not found.")
            return
        fc.write_plan_request(COLLECTOR_PLAN_PATH, n, cap, hold_fleets=hold)
        for stale in (COLLECTOR_CHOSEN_PATH, COLLECTOR_STOP_PATH):
            if os.path.exists(stale):
                os.remove(stale)
        env = dict(os.environ, RYUREX_FLEET_STOP_FILE=COLLECTOR_STOP_PATH)
        env[fc.PLAN_ENV] = COLLECTOR_PLAN_PATH
        self._mi_collector_proc = subprocess.Popen(
            [sys.executable, script_path], cwd=self._project_root_dir(), env=env,
            creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
        )
        self._mi_collector_stop_deadline = 0.0
        self._mi_collector_last_sync = 0.0  # first poll (after 1 minute) fills the rows
        self.mi_collector_lbl.config(
            text=f"Fleet collector: starting {n} fleet(s) x {cap:,} gp"
                 + (f", {hold} hold to target" if hold else "") + "; choosing styles from the current market...")
        self._mi_collector_poll()
    except Exception as exc:
        self.logger.exception("Could not start the fleet collector")
        messagebox.showerror("Fleet Collector", f"Could not start the collector: {exc}")


def _mi_stop_collector(self) -> None:
    proc = getattr(self, "_mi_collector_proc", None)
    if proc is None or proc.poll() is not None:
        self.mi_collector_lbl.config(text="Fleet collector: not running.")
        return
    try:
        with open(COLLECTOR_STOP_PATH, "w", encoding="utf-8") as fh:
            fh.write(str(int(time.time())))
    except OSError:
        self.logger.exception("Could not write collector stop file; terminating instead")
        proc.terminate()
    self._mi_collector_stop_deadline = time.time() + 20
    self.mi_collector_lbl.config(text=f"Fleet collector: stopping (pid {proc.pid})...")
    self._mi_collector_poll()


def _mi_collector_run_ids(self) -> List[int]:
    try:
        with open(COLLECTOR_CHOSEN_PATH, encoding="utf-8") as fh:
            chosen = json.load(fh)
        return [int(f["run_id"]) for f in chosen.get("fleets", []) if f.get("run_id")]
    except (OSError, ValueError, TypeError):
        return []


def _mi_collector_poll(self) -> None:
    """While the collector runs: update the status line every minute and auto-fill signals every 3 minutes.
    After it stops: one final auto-fill, then the timer ends."""
    pending = getattr(self, "_mi_collector_poll_id", None)
    if pending:
        try:
            self.root.after_cancel(pending)
        except Exception:
            pass
    self._mi_collector_poll_id = None
    proc = getattr(self, "_mi_collector_proc", None)
    if proc is None:
        return
    running = proc.poll() is None
    if running and self._mi_collector_stop_deadline and time.time() > self._mi_collector_stop_deadline:
        self.logger.warning("Fleet collector did not stop within 20 s; terminating pid %s", proc.pid)
        proc.terminate()
        self._mi_collector_stop_deadline = 0.0
    run_ids = self._mi_collector_run_ids()
    if running:
        if time.time() - self._mi_collector_last_sync >= COLLECTOR_SYNC_EVERY_S:
            self._mi_collector_last_sync = time.time()
            self._mi_collector_sync(run_ids, final=False)
        else:
            self._mi_collector_show_status(run_ids, running=True)
        self._mi_collector_poll_id = self.root.after(COLLECTOR_POLL_MS, self._mi_collector_poll)
    else:
        self._mi_collector_stop_deadline = 0.0
        try:
            os.remove(COLLECTOR_STOP_PATH)
        except OSError:
            pass
        self._mi_collector_sync(run_ids, final=True)
        self._mi_collector_proc = None


def _mi_collector_show_status(self, run_ids: List[int], running: bool, exit_code: Optional[int] = None) -> None:
    fc = _fc()
    try:
        fleets = fc.collector_status(FLEET_DB_PATH, run_ids)
    except Exception:
        self.logger.warning("Fleet collector status read failed", exc_info=True)
        fleets = []
    if running:
        head = f"Fleet collector: running (pid {self._mi_collector_proc.pid})"
    else:
        head = "Fleet collector: stopped" + (f" (exit {exit_code})" if exit_code else "")
    if not fleets:
        tail = "waiting for the first cycle..." if running else (
            "no fleet started (check the console: Discord login is required)." if exit_code else "no fleet data.")
        self.mi_collector_lbl.config(text=f"{head}, {tail}")
        return
    lines = [head + " \u2014 simulated, net after tax:"]
    for f in fleets:
        lines.append(
            f"  {f['label']} ({fc.STYLE_SHORT[f['style']]}): capital {f['capital']:,} gp, "
            f"holding {f['held']} item(s), {f['closed']} closed flip(s), {f['realized']:+,} gp")
    self.mi_collector_lbl.config(text="\n".join(lines))


def _mi_collector_sync(self, run_ids: List[int], final: bool) -> None:
    """Rebuild the collector's signal rows from the local fleet DB in a worker thread."""
    if not run_ids:
        exit_code = None if not final or self._mi_collector_proc is None else self._mi_collector_proc.returncode
        self._mi_collector_show_status(run_ids, running=not final, exit_code=exit_code)
        return
    main_db = self.conn.execute("PRAGMA database_list").fetchone()[2]
    exit_code = self._mi_collector_proc.returncode if (final and self._mi_collector_proc) else None

    def _worker():
        try:
            fc = _fc()
            latest = get_json("latest", "RYUREXUltimateFlipper - FleetCollector").get("data", {})
            rows = fc.build_fleet_signal_rows(FLEET_DB_PATH, latest=latest, run_ids=None, proven_only=True,
                                              min_profit_gp=fc.MIN_LIST_PROFIT_GP)
            fc.write_fleet_signals(main_db, rows)
            self.root.after(0, self._mi_populate_from_db)
            self.root.after(0, self._mi_fleet_refresh)
        except Exception as exc:
            self.logger.exception("Fleet collector signal sync failed")
            self.root.after(0, lambda m=str(exc): self.mi_status_lbl.config(text=f"Collector sync error: {m}"))
        self.root.after(0, lambda: self._mi_collector_show_status(run_ids, running=not final, exit_code=exit_code))

    threading.Thread(target=_worker, daemon=True).start()


# ---------------------------------------------------------------------------
# Fleet results ("Fleet Simulator & Market Intel" sub-tab): read-only view of the local fleet DB
# ---------------------------------------------------------------------------

FLEET_TRADE_COLS = ("Run", "ID", "Item", "Status", "Qty", "Buy", "Sell", "Pred profit", "Actual profit",
                    "Tax", "Pred ROI %", "Actual ROI %", "Confidence", "Opened", "Closed", "Exit")
FLEET_TRADE_WIDTHS = {"Run": 130, "ID": 60, "Item": 180, "Status": 90, "Qty": 70, "Buy": 90, "Sell": 90,
                      "Pred profit": 90, "Actual profit": 100, "Tax": 80, "Pred ROI %": 80, "Actual ROI %": 85,
                      "Confidence": 80, "Opened": 130, "Closed": 130, "Exit": 170}
_FLEET_SORT_KEYS = {"Run": "Preset", "ID": "TradeID", "Item": "ItemName", "Status": "Status", "Qty": "Qty",
                    "Buy": "BuyPrice", "Sell": "SellPrice", "Pred profit": "PredProfitUnit",
                    "Actual profit": "ActualProfit", "Tax": "Tax", "Pred ROI %": "PredROIPct",
                    "Actual ROI %": "ActualROIPct", "Confidence": "Confidence", "Opened": "OpenTS",
                    "Closed": "ClosedTS", "Exit": "ExitReason"}
_FLEET_TEXT_KEYS = {"Preset", "ItemName", "Status", "ExitReason"}
_FLEET_TRADES_SQL = """
SELECT r.label AS Preset, t.id AS TradeID, t.item_id AS ItemID, t.item_name AS ItemName, t.status AS Status,
       t.slot AS Slot, t.qty AS Qty, t.buy_price AS BuyPrice, t.sell_price AS SellPrice,
       t.pred_profit_unit AS PredProfitUnit, t.actual_profit AS ActualProfit, t.pred_roi_pct AS PredROIPct,
       t.actual_roi_pct AS ActualROIPct, t.vol_daily AS Vol1h, t.confidence AS Confidence,
       t.open_ts AS OpenTS, t.closed_ts AS ClosedTS, t.exit_reason AS ExitReason, t.outcome AS Outcome,
       t.tax AS Tax, t.price_at_close AS PriceAtClose, t.est_buy_fill_secs AS EstBuyFillSecs,
       t.est_sell_fill_secs AS EstSellFillSecs, t.actual_fill_secs AS ActualFillSecs
FROM paper_trades t JOIN paper_trader_runs r ON t.run_id = r.id
ORDER BY t.id DESC
"""
_FLEET_TONES = {"good": "#22c55e", "bad": "#ff5c7a", "neutral": "#e6ecff", "muted": "#9fb1d6"}


def _mi_build_fleet_results(self) -> None:
    frm = self.mi_fleet_frame
    c = self.colors
    bg = c.get("background", "#0f1115")
    card_bg = c.get("button_bg", "#171a21")
    muted = c.get("secondary_fg", _FLEET_TONES["muted"])
    self._mi_fleet_tones = dict(_FLEET_TONES, neutral=c.get("foreground", "#e6ecff"), muted=muted)
    self._mi_fleet_trades: List[Dict[str, Any]] = []
    self._mi_fleet_sort_col = "ID"
    self._mi_fleet_sort_asc = False

    top = ttk.Frame(frm)
    top.pack(fill="x", padx=8, pady=(8, 4))
    ttk.Label(top, text="Fleet Simulator & Market Intel", font=("Helvetica", 14, "bold")).pack(side="left")
    self.mi_fleet_status_lbl = ttk.Label(top, text="", foreground=muted)
    self.mi_fleet_status_lbl.pack(side="left", padx=(12, 0))
    ttk.Button(top, text="Refresh", command=self._mi_fleet_refresh).pack(side="right")

    flt = ttk.Frame(frm)
    flt.pack(fill="x", padx=8, pady=(0, 4))
    self.mi_fleet_text_var = tk.StringVar(value="")
    self.mi_fleet_status_var = tk.StringVar(value="All")
    self.mi_fleet_run_var = tk.StringVar(value="All runs")
    ttk.Label(flt, text="Search:").pack(side="left")
    ent = ttk.Entry(flt, textvariable=self.mi_fleet_text_var, width=22)
    ent.pack(side="left", padx=(4, 10))
    ent.bind("<KeyRelease>", lambda _e: self._mi_fleet_render())
    ttk.Label(flt, text="Status:").pack(side="left")
    cb = ttk.Combobox(flt, textvariable=self.mi_fleet_status_var, width=12, state="readonly",
                      values=("All", "open", "closed", "no_fill", "queued"))
    cb.pack(side="left", padx=(4, 10))
    cb.bind("<<ComboboxSelected>>", lambda _e: self._mi_fleet_render())
    ttk.Label(flt, text="Run:").pack(side="left")
    self.mi_fleet_run_cb = ttk.Combobox(flt, textvariable=self.mi_fleet_run_var, width=26, state="readonly",
                                        values=("All runs",))
    self.mi_fleet_run_cb.pack(side="left", padx=(4, 10))
    self.mi_fleet_run_cb.bind("<<ComboboxSelected>>", lambda _e: self._mi_fleet_render())
    ttk.Button(flt, text="Clear", command=self._mi_fleet_clear_filters).pack(side="left")

    panel = tk.Frame(frm, bg=bg)
    panel.pack(fill="x", padx=8, pady=(0, 4))
    row = tk.Frame(panel, bg=bg)
    row.pack(fill="x")
    self._mi_fleet_kpis: List[Dict[str, tk.Label]] = []
    for i in range(6):
        row.grid_columnconfigure(i, weight=1, uniform="mi_kpi")
        box = tk.Frame(row, bg=card_bg, padx=12, pady=8)
        box.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0))
        title = tk.Label(box, text="", bg=card_bg, fg=muted, font=("Segoe UI", 8, "bold"), anchor="w")
        value = tk.Label(box, text="-", bg=card_bg, fg=self._mi_fleet_tones["neutral"],
                         font=("Segoe UI", 15, "bold"), anchor="w")
        note = tk.Label(box, text="", bg=card_bg, fg=muted, font=("Segoe UI", 8), anchor="w")
        for w in (title, value, note):
            w.pack(fill="x")
        self._mi_fleet_kpis.append({"label": title, "value": value, "note": note})
    self.mi_fleet_detail_lbl = tk.Label(panel, text="", bg=bg, fg=self._mi_fleet_tones["neutral"],
                                        font=("Segoe UI", 9), anchor="w", justify="left")
    self.mi_fleet_detail_lbl.pack(fill="x", pady=(6, 0))
    try:
        _backend = os.path.join(_APP_DIR, "backend")
        if _backend not in sys.path:
            sys.path.insert(0, _backend)
        from paper_metrics import DISCLAIMER
    except Exception:
        DISCLAIMER = "Simulated results, not real GE trades."
    tk.Label(panel, text=DISCLAIMER, bg=bg, fg=muted, font=("Segoe UI", 8, "italic"),
             anchor="w", justify="left", wraplength=1400).pack(fill="x")

    tf = ttk.Frame(frm)
    tf.pack(fill="both", expand=True, padx=8, pady=(4, 8))
    vs = ttk.Scrollbar(tf, orient="vertical")
    hs = ttk.Scrollbar(tf, orient="horizontal")
    tree = ttk.Treeview(tf, columns=FLEET_TRADE_COLS, show="headings", yscrollcommand=vs.set, xscrollcommand=hs.set)
    vs.config(command=tree.yview)
    hs.config(command=tree.xview)
    for col in FLEET_TRADE_COLS:
        tree.heading(col, text=col, command=lambda _c=col: self._mi_fleet_sort_click(_c))
        tree.column(col, width=FLEET_TRADE_WIDTHS[col], anchor="w" if col in ("Run", "Item", "Status", "Exit") else "e")
    tree.grid(row=0, column=0, sticky="nsew")
    vs.grid(row=0, column=1, sticky="ns")
    hs.grid(row=1, column=0, sticky="ew")
    tf.rowconfigure(0, weight=1)
    tf.columnconfigure(0, weight=1)
    tree.tag_configure("win", foreground=self._mi_fleet_tones["good"])
    tree.tag_configure("loss", foreground=self._mi_fleet_tones["bad"])
    tree.tag_configure("no_fill", foreground=muted)
    self.mi_fleet_tree = tree


def _mi_fleet_clear_filters(self) -> None:
    self.mi_fleet_text_var.set("")
    self.mi_fleet_status_var.set("All")
    self.mi_fleet_run_var.set("All runs")
    self._mi_fleet_render()


def _mi_fleet_sort_click(self, col: str) -> None:
    if self._mi_fleet_sort_col == col:
        self._mi_fleet_sort_asc = not self._mi_fleet_sort_asc
    else:
        self._mi_fleet_sort_col = col
        self._mi_fleet_sort_asc = True
    self._mi_fleet_render()


def _mi_fleet_value_open(self, trades: List[Dict[str, Any]]) -> None:
    """Add UnrealisedProfit (sold now, after tax) to trades that still hold stock. Runs in the worker thread."""
    try:
        _fc()  # puts the backend dir on sys.path
        from paper_metrics import add_open_values, metric_rows_from_gui
        rows = metric_rows_from_gui(trades)
        if not any(r.get("status") not in ("closed", "cancelled", "buy_queued") for r in rows):
            return
        add_open_values(rows, get_json("latest", "RYUREXUltimateFlipper - FleetResults").get("data", {}))
        for t, r in zip(trades, rows):
            t["UnrealisedProfit"] = r.get("unrealised_profit")
    except Exception:
        self.logger.warning("Fleet open positions could not be valued", exc_info=True)


def _mi_fleet_refresh(self) -> None:
    """Load all trades from the local fleet DB (worker thread), then render."""
    def _worker():
        trades: List[Dict[str, Any]] = []
        try:
            if os.path.exists(FLEET_DB_PATH):
                with sqlite3.connect(f"file:{FLEET_DB_PATH}?mode=ro", uri=True) as conn:
                    cur = conn.execute(_FLEET_TRADES_SQL)
                    cols = [d[0] for d in cur.description]
                    trades = [dict(zip(cols, r)) for r in cur.fetchall()]
            _mi_fleet_value_open(self, trades)
        except Exception:
            self.logger.warning("Fleet results read failed", exc_info=True)

        def _apply():
            self._mi_fleet_trades = trades
            self._mi_fleet_render()
        self.root.after(0, _apply)

    threading.Thread(target=_worker, daemon=True).start()


def _mi_fleet_sort_value(trade: Dict[str, Any], col: str) -> Any:
    key = _FLEET_SORT_KEYS.get(col, "TradeID")
    val = trade.get(key)
    if key in _FLEET_TEXT_KEYS:
        return str(val or "").lower()
    return safe_float(val, 0.0)


def _mi_fleet_render(self) -> None:
    tree = self.mi_fleet_tree
    for iid in tree.get_children():
        tree.delete(iid)
    trades = self._mi_fleet_trades
    runs = sorted({str(t.get("Preset") or "") for t in trades})
    self.mi_fleet_run_cb.configure(values=("All runs", *runs))
    run_choice = self.mi_fleet_run_var.get()
    if run_choice != "All runs" and run_choice not in runs:
        run_choice = "All runs"
        self.mi_fleet_run_var.set(run_choice)
    run_trades = [t for t in trades if run_choice == "All runs" or str(t.get("Preset") or "") == run_choice]

    # KPIs follow the run choice only: text/status filters would bias the stats.
    try:
        backend = os.path.join(_APP_DIR, "backend")
        if backend not in sys.path:
            sys.path.insert(0, backend)
        from paper_metrics import (compute_paper_metrics, detail_line, kpi_cards, metric_rows_from_gui,
                                   open_value_line, trade_tag)
        m = compute_paper_metrics(metric_rows_from_gui(run_trades))
        variants = len(runs) if run_choice == "All runs" else 1
        for w, card in zip(self._mi_fleet_kpis, kpi_cards(m, variants=variants)):
            w["label"].configure(text=card["label"].upper())
            w["value"].configure(text=card["value"], fg=self._mi_fleet_tones.get(card["tone"], self._mi_fleet_tones["neutral"]))
            w["note"].configure(text=card["note"])
        last_ts = max((safe_int(t.get("OpenTS"), 0) for t in run_trades), default=0)
        self.mi_fleet_detail_lbl.configure(text=detail_line(m, last_trade_ts=last_ts) + "\n" + open_value_line(m))
    except Exception:
        self.logger.warning("Fleet KPI render failed", exc_info=True)

        def trade_tag(_row):  # type: ignore
            return ""

    text = self.mi_fleet_text_var.get().strip().lower()
    status = self.mi_fleet_status_var.get().strip().lower()
    shown = []
    for t in run_trades:
        if status != "all" and str(t.get("Status") or "").lower() != status:
            continue
        if text:
            hay = " ".join(str(t.get(k) or "") for k in ("Preset", "ItemName", "Status", "ExitReason", "Outcome", "TradeID")).lower()
            if text not in hay:
                continue
        shown.append(t)
    shown.sort(key=lambda t: _mi_fleet_sort_value(t, self._mi_fleet_sort_col), reverse=not self._mi_fleet_sort_asc)

    def _ts(v: Any) -> str:
        n = safe_int(v, 0)
        return dt.datetime.fromtimestamp(n).strftime("%Y-%m-%d %H:%M") if n > 0 else ""

    for t in shown:
        exit_text = f"{t.get('ExitReason') or ''} | {t.get('Outcome') or ''}".strip(" |")
        tree.insert("", "end", values=(
            t.get("Preset") or "", t.get("TradeID") or "", t.get("ItemName") or "", t.get("Status") or "",
            f"{safe_int(t.get('Qty'), 0):,}", f"{safe_int(t.get('BuyPrice'), 0):,}",
            f"{safe_int(t.get('SellPrice'), 0):,}", f"{safe_int(t.get('PredProfitUnit'), 0):,}",
            f"{safe_int(t.get('ActualProfit'), 0):,}", f"{safe_int(t.get('Tax'), 0):,}",
            f"{safe_float(t.get('PredROIPct'), 0.0):.2f}%", f"{safe_float(t.get('ActualROIPct'), 0.0):.2f}%",
            f"{safe_float(t.get('Confidence'), 0.0):.3f}", _ts(t.get("OpenTS")), _ts(t.get("ClosedTS")), exit_text,
        ), tags=(trade_tag(t),))
    if not trades:
        self.mi_fleet_status_lbl.config(text="No local fleet results yet. Use 'Run Fleet Collector' on the Signals tab.")
    else:
        self.mi_fleet_status_lbl.config(
            text=f"Local fleet DB  \u2022  Runs: {len(runs)}  \u2022  Trades: {len(shown)}/{len(trades)}")


def apply_market_intel_overrides(cls) -> None:
    cls._mi_confidence_weight = _mi_confidence_weight
    cls.setup_market_intel_tab = setup_market_intel_tab
    cls._mi_signal_id_from_row = _mi_signal_id_from_row
    cls._mi_row_delta = _mi_row_delta
    cls._mi_row_tag = _mi_row_tag
    cls._mi_display_signal_label = _mi_display_signal_label
    cls._mi_sort_value = _mi_sort_value
    cls._mi_export_rows = _mi_export_rows
    cls._mi_find_item_id_by_name = _mi_find_item_id_by_name
    cls._mi_find_item_name_by_candidates = _mi_find_item_name_by_candidates
    cls._mi_signal_exists = _mi_signal_exists
    cls._mi_example_templates = _mi_example_templates
    cls._mi_add_examples = _mi_add_examples
    cls._mi_search_item_names = _mi_search_item_names
    cls._mi_autofill_entry_price = _mi_autofill_entry_price
    cls._mi_insert_signal = _mi_insert_signal
    cls._mi_signal_rows = _mi_signal_rows
    cls._mi_mid_price = _mi_mid_price
    cls._mi_apply_price_update = _mi_apply_price_update
    cls._mi_auto_toggle = _mi_auto_toggle
    cls._mi_auto_tick = _mi_auto_tick
    cls._mi_add_signal = _mi_add_signal
    cls._mi_delete = _mi_delete
    cls._mi_clear_all = _mi_clear_all
    cls.run_market_intel_refresh = run_market_intel_refresh
    cls._mi_populate_from_db = _mi_populate_from_db
    cls._mi_edit_notes = _mi_edit_notes
    cls._mi_sort = _mi_sort
    cls._mi_export_csv = _mi_export_csv
    cls._mi_collector_running = _mi_collector_running
    cls._mi_ask_collector_plan = _mi_ask_collector_plan
    cls._mi_run_collector = _mi_run_collector
    cls._mi_stop_collector = _mi_stop_collector
    cls._mi_collector_run_ids = _mi_collector_run_ids
    cls._mi_collector_poll = _mi_collector_poll
    cls._mi_collector_show_status = _mi_collector_show_status
    cls._mi_collector_sync = _mi_collector_sync
    cls._mi_build_fleet_results = _mi_build_fleet_results
    cls._mi_fleet_clear_filters = _mi_fleet_clear_filters
    cls._mi_fleet_sort_click = _mi_fleet_sort_click
    cls._mi_fleet_refresh = _mi_fleet_refresh
    cls._mi_fleet_render = _mi_fleet_render
