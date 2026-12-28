from __future__ import annotations

import csv
import datetime as dt
import json
import requests
import threading
import time
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk
from typing import Any, Dict, List, Optional

from flipper_api_notifier import DiscordNotifier, get_json
from flipper_utils import safe_float, safe_int


HAS_PREDICTOR = False


def set_runtime_flags(*, has_predictor: bool) -> None:
    global HAS_PREDICTOR
    HAS_PREDICTOR = bool(has_predictor)


def setup_alerter_tab(self):
    container = ttk.Frame(self.alerter_frame)
    container.pack(fill="both", expand=True, padx=20, pady=20)
    top = ttk.Frame(container)
    top.pack(fill="x", pady=(0,10))
    ttk.Label(top, text="Search Item:").pack(side="left")
    self.alert_search_entry = ttk.Entry(top, textvariable=self.alert_search_var, width=50)
    self.alert_search_entry.pack(side="left", fill="x", expand=True, padx=5)
    self.alert_search_var.trace_add("write", self.update_item_list)
    ttk.Label(top, text="Top Alerts:").pack(side="left", padx=(14, 4))
    ttk.Spinbox(top, from_=1, to=50, increment=1,
            textvariable=self.unified_alert_n, width=4).pack(side="left")
    ttk.Button(top, text="Seed from Combined", command=self.run_seed_unified_alerts).pack(side="left", padx=5)

    timestep_frame = ttk.Frame(top)
    timestep_frame.pack(side="left", padx=30)
    ttk.Label(timestep_frame, text="Chart Timestep:").pack(side="left")
    self.alerter_timestep_combo = ttk.Combobox(timestep_frame, textvariable=self.timestep_var,
                                              values=["5m", "1h", "6h", "24h"], state="readonly", width=8)
    self.alerter_timestep_combo.pack(side="left", padx=5)

    self.item_listbox = tk.Listbox(container, height=10, width=60, bg=self.colors["button_bg"], fg=self.colors["foreground"])
    self._style_listbox(self.item_listbox)
    self.item_listbox.pack(fill="x", pady=10)
    self.item_listbox.bind("<<ListboxSelect>>", self.on_item_select)

    price_frame = ttk.Frame(container)
    price_frame.pack(fill="x", pady=5)
    self.current_buy_label = ttk.Label(price_frame, text="Current Buy: N/A")
    self.current_buy_label.pack(side="left", padx=10)
    self.current_sell_label = ttk.Label(price_frame, text="Current Sell: N/A")
    self.current_sell_label.pack(side="left", padx=10)

    alert_set = ttk.Frame(container)
    alert_set.pack(fill="x", pady=10)
    ttk.Label(alert_set, text="Buy Alert (<=):").pack(side="left")
    self.buy_alert_entry = ttk.Entry(alert_set, width=15)
    self.buy_alert_entry.pack(side="left", padx=5)
    ttk.Label(alert_set, text="Sell Alert (>=):").pack(side="left", padx=5)
    self.sell_alert_entry = ttk.Entry(alert_set, width=15)
    self.sell_alert_entry.pack(side="left", padx=5)
    self.volume_spike_var = tk.BooleanVar()
    ttk.Checkbutton(alert_set, text="Volume Spike Alert", variable=self.volume_spike_var).pack(side="left", padx=10)
    self.notify_once_var = tk.BooleanVar(value=True)
    ttk.Checkbutton(alert_set, text="Notify only once", variable=self.notify_once_var).pack(side="left", padx=10)
    ttk.Button(alert_set, text="Add Alert", command=self.add_alert).pack(side="left", padx=10)
    ttk.Label(alert_set, text="Spike Multiplier:").pack(side="left", padx=(20,5))
    self.spike_multiplier_entry = ttk.Entry(alert_set, width=8)
    self.spike_multiplier_entry.pack(side="left")
    self.spike_multiplier_entry.insert(0, str(self.volume_spike_multiplier))
    self.spike_multiplier_entry.bind("<Return>", lambda *_: self.update_spike_multiplier())

    signal_set = ttk.Frame(container)
    signal_set.pack(fill="x", pady=6)
    ttk.Label(signal_set, text="Signal Alerts:").pack(side="left")
    ttk.Checkbutton(signal_set, text="Flip", variable=self.signal_alert_flip_enabled).pack(side="left", padx=4)
    ttk.Checkbutton(signal_set, text="Snipe", variable=self.signal_alert_snipe_enabled).pack(side="left", padx=4)
    ttk.Checkbutton(signal_set, text="Dump", variable=self.signal_alert_dump_enabled).pack(side="left", padx=4)
    ttk.Checkbutton(signal_set, text="Dip (Discord)", variable=self.signal_alert_dip_enabled).pack(side="left", padx=4)
    ttk.Label(signal_set, text="Min ★:").pack(side="left", padx=(6, 3))
    ttk.Spinbox(signal_set, from_=1, to=3, increment=1,
        textvariable=self.dip_discord_min_stars, width=3).pack(side="left")
    ttk.Label(signal_set, text="Min Score:").pack(side="left", padx=(10, 3))
    ttk.Spinbox(signal_set, from_=0.50, to=1.00, increment=0.01,
            textvariable=self.signal_alert_min_score, width=6, format="%.2f").pack(side="left")
    ttk.Label(signal_set, text="Cooldown (min):").pack(side="left", padx=(10, 3))
    ttk.Spinbox(signal_set, from_=5, to=240, increment=5,
            textvariable=self.signal_alert_cooldown_min, width=5).pack(side="left")
    ttk.Button(signal_set, text="Scan Signal Alerts", command=self._start_alert_check_thread).pack(side="left", padx=10)

    auto_frame = ttk.Frame(container)
    auto_frame.pack(fill="x", pady=5)
    self.auto_alert_var = tk.BooleanVar(value=True)
    ttk.Checkbutton(auto_frame, text="Auto-check every", variable=self.auto_alert_var, command=self.toggle_alert_auto).pack(side="left")
    self.interval_alert = ttk.Entry(auto_frame, width=6)
    self.interval_alert.pack(side="left", padx=5)
    self.interval_alert.insert(0, "60")
    ttk.Label(auto_frame, text="seconds").pack(side="left")
    self.refresh_label_alerter = ttk.Label(auto_frame, text="Last checked: Never")
    self.refresh_label_alerter.pack(side="right")

    self.alerts_tree = ttk.Treeview(container, show="headings", height=15)
    self.alerts_tree.pack(fill="both", expand=True, pady=(10,0))
    cols = ("item", "conditions", "hits", "chart", "actions")
    headers = ["Item", "Conditions", "Hits", "Chart", "Actions"]
    widths = [300, 300, 80, 80, 100]
    self.alerts_tree["columns"] = cols
    for i, col in enumerate(cols):
        self.alerts_tree.heading(col, text=headers[i])
        self.alerts_tree.column(col, width=widths[i], anchor="center" if i > 0 else "w")
    self.alerts_tree.bind("<Button-1>", self.on_alerts_tree_click)

    self.display_alerts()

def update_item_list(self, *_):
    query = self.alert_search_var.get().lower()
    blocked_ids = {b["id"] for b in self.blocklist}
    self.item_listbox.delete(0, tk.END)
    for item in self.mapping:
        if item.get("id") in blocked_ids:
            continue
        if query in item["name"].lower():
            self.item_listbox.insert(tk.END, f'{item["name"]} (ID: {item["id"]})')

def on_item_select(self, event):
    sel = self.item_listbox.curselection()
    if not sel:
        return
    text = self.item_listbox.get(sel[0])
    name, item_id = self._parse_alert_listbox_item(text)
    self.selected_id = item_id
    self.selected_name = name
    try:
        data = self._fetch_selected_item_latest(self.selected_id)
        self._set_selected_price_labels(data)
    except Exception:
        messagebox.showerror("Error", "Failed to fetch price.")

def update_spike_multiplier(self):
    try:
        val = safe_float(self.spike_multiplier_entry.get(), 5.0)
        self.volume_spike_multiplier = max(1.0, val)
        self.spike_multiplier_entry.delete(0, tk.END)
        self.spike_multiplier_entry.insert(0, str(self.volume_spike_multiplier))
    except Exception:
        self.logger.warning("Invalid spike multiplier input; keeping previous value.", exc_info=True)

def add_alert(self):
    buy_alert, sell_alert, volume_spike = self._build_alert_conditions()
    if not self._validate_new_alert_conditions(buy_alert, sell_alert, volume_spike):
        return
    alert = self._build_alert_record(buy_alert, sell_alert, volume_spike)
    self.alerts.append(alert)
    self.display_alerts()
    self._reset_alert_form_inputs()

def display_alerts(self):
    self.alerts_tree.delete(*self.alerts_tree.get_children())
    for idx, alert in enumerate(self.alerts):
        self.alerts_tree.insert(
            "",
            "end",
            values=self._format_alert_tree_row(alert),
            tags=(str(alert["id"]), f"std:{idx}"),
        )
    for idx, alert in enumerate(self.slot_price_alerts):
        self.alerts_tree.insert(
            "",
            "end",
            values=self._format_slot_alert_tree_row(alert),
            tags=(str(safe_int(alert.get("item_id"), 0)), f"slot:{idx}"),
        )

def on_alerts_tree_click(self, event):
    try:
        col = self.alerts_tree.identify_column(event.x)
        item = self.alerts_tree.identify_row(event.y)
        if not item:
            return
        item_id = self._alert_tree_row_item_id(item)
        values = tuple(self.alerts_tree.item(item, "values"))
        self._handle_alert_tree_click(col, item, item_id, values, event)
    except Exception as e:
        self.logger.exception("Error in on_alerts_tree_click: %s", e)

def remove_alert(self, iid):
    source, index = self._alert_tree_source_index(iid)
    if source == "slot":
        if 0 <= index < len(self.slot_price_alerts):
            del self.slot_price_alerts[index]
    else:
        if 0 <= index < len(self.alerts):
            del self.alerts[index]
    self.display_alerts()

def reset_alert(self, iid):
    source, index = self._alert_tree_source_index(iid)
    if source == "slot":
        if 0 <= index < len(self.slot_price_alerts):
            self.slot_price_alerts[index]["hits"] = 0
            self.slot_price_alerts[index]["last_ts"] = 0.0
    else:
        if 0 <= index < len(self.alerts):
            self.alerts[index]["hits"] = 0
            self.alerts[index]["notified"] = False
    self.display_alerts()

def run_alerts_check(self):
    """Background worker: fetch prices, evaluate alert conditions, post UI updates to main thread."""
    try:
        ua = "RYUREXUltimateFlipper - Alerts"
        latest, daily, hour = self._fetch_alerts_market_data(ua)

        notifications: list[tuple[str, str]] = []  # (name, message)
        for alert in list(self.alerts):  # snapshot to avoid mutation during iteration
            try:
                note = self._evaluate_single_alert(alert, latest, daily, hour)
                if note:
                    notifications.append(note)
            except Exception:
                continue

        signal_alert_count = self._run_unified_signal_alert_scan()

        ts = dt.datetime.now().strftime("%H:%M:%S")
        self.root.after(0, lambda: self._apply_alerts_ui_update(ts, notifications, signal_alert_count))
    except Exception as e:
        self.logger.exception("Error in run_alerts_check: %s", e)
        self.root.after(0, lambda: self.refresh_label_alerter.config(
            text=f"Check failed: {dt.datetime.now().strftime('%H:%M:%S')}"))

def toggle_alert_auto(self):
    if self.auto_alert_var.get():
        self.auto_refresh_alerts()
    else:
        self._cancel_alert_job()

def auto_refresh_alerts(self):
    if not self.auto_alert_var.get():
        return
    self._start_alert_check_thread()
    sec = self._alert_refresh_interval_seconds()
    self._schedule_next_alert_refresh(sec)

def open_settings_window(self):
    """Show the floating Settings window (re-opens if hidden via X)."""
    if hasattr(self, "flipping_panel_width_entry"):
        try:
            width = safe_int(self.config.get("flipping_filters_width", FLIPPING_PANEL_DEFAULT_WIDTH), FLIPPING_PANEL_DEFAULT_WIDTH)
            if hasattr(self, "flipping_paned"):
                width = safe_int(self.flipping_paned.sashpos(0), width)
            width = self._clamp_flipping_panel_width(width)
            self.flipping_panel_width_entry.delete(0, tk.END)
            self.flipping_panel_width_entry.insert(0, str(width))
        except Exception:
            self.logger.debug("Failed to sync settings panel width field", exc_info=True)
    self._settings_win.deiconify()
    self._settings_win.lift()
    self._settings_win.focus_set()

def setup_settings_tab(self):
    # Scrollable canvas wrapper so content is always accessible
    _canvas = tk.Canvas(self.settings_frame, highlightthickness=0,
                        bg=self.colors.get("background", "#1e1e1e"))
    _vsb = ttk.Scrollbar(self.settings_frame, orient="vertical", command=_canvas.yview)
    _canvas.configure(yscrollcommand=_vsb.set)
    _vsb.pack(side="right", fill="y")
    _canvas.pack(side="left", fill="both", expand=True)
    main = ttk.Frame(_canvas)
    _cwin = _canvas.create_window((0, 0), window=main, anchor="nw")
    def _on_cfg(e): _canvas.configure(scrollregion=_canvas.bbox("all"))
    def _on_resize(e): _canvas.itemconfig(_cwin, width=e.width)
    main.bind("<Configure>", _on_cfg)
    _canvas.bind("<Configure>", _on_resize)
    _canvas.bind("<Enter>", lambda e: _canvas.bind_all(
        "<MouseWheel>", lambda ev: _canvas.yview_scroll(int(-1*(ev.delta/120)), "units")))
    _canvas.bind("<Leave>", lambda e: _canvas.unbind_all("<MouseWheel>"))
    blk = ttk.LabelFrame(main, text=" Blocked Items ")
    blk.pack(fill="both", expand=True, pady=(0, 15))
    self.block_tree = ttk.Treeview(blk, columns=("name", "id", "action"), show="headings", height=12)
    self.block_tree.heading("name", text="Name");
    self.block_tree.column("name", width=400)
    self.block_tree.heading("id", text="ID");
    self.block_tree.column("id", width=100, anchor="center")
    self.block_tree.heading("action", text="");
    self.block_tree.column("action", width=100, anchor="center")
    self.block_tree.pack(side="left", fill="both", expand=True)
    v = ttk.Scrollbar(blk, orient="vertical", command=self.block_tree.yview)
    v.pack(side="right", fill="y")
    self.block_tree.configure(yscrollcommand=v.set)
    self.block_tree.bind("<Button-1>", self.on_block_tree_click)
    self.display_blocklist()

    blocklist_buttons = ttk.Frame(blk)
    blocklist_buttons.pack(fill="x", padx=6, pady=(6, 2))
    ttk.Button(blocklist_buttons, text="Import Blocklist", command=self.import_blocklist).pack(side="left", padx=(0, 8))
    ttk.Button(blocklist_buttons, text="Export Blocklist", command=self.export_blocklist).pack(side="left", padx=(0, 8))
    ttk.Button(blocklist_buttons, text="Clear Blocklist", command=self.clear_blocklist).pack(side="left", padx=(0, 8))
    ttk.Button(blocklist_buttons, text="Send to server", command=lambda: self.run_vps_list_sync("push", ["blocklist"])).pack(side="left", padx=(0, 8))
    ttk.Button(blocklist_buttons, text="Get from server", command=lambda: self.run_vps_list_sync("pull", ["blocklist"])).pack(side="left")

    sound_frame = ttk.LabelFrame(main, text=" Notification Sound (.wav only on Windows)")
    sound_frame.pack(fill="x", pady=10)
    ttk.Label(sound_frame, text="Sound File:").pack(side="left", padx=10)
    self.sound_entry = ttk.Entry(sound_frame, width=60)
    self.sound_entry.pack(side="left", padx=5, fill="x", expand=True)
    self.sound_entry.insert(0, self.notification_sound)
    ttk.Button(sound_frame, text="Browse", command=self.choose_sound).pack(side="left", padx=5)
    ttk.Button(sound_frame, text="Test", command=self.play_notification).pack(side="left", padx=5)

    # One box for where the app talks to (server + account key + list sync), one for the RuneLite plugin's local key.
    self._build_server_account_frame(main, pady=10)
    self._build_local_api_key_box(main)

    discord_frame = ttk.LabelFrame(main, text=" Discord Notifications ")
    discord_frame.pack(fill="x", pady=10)

    # Enable Discord notifications checkbox
    self.discord_enabled_var = tk.BooleanVar(value=self.discord_enabled)
    ttk.Checkbutton(discord_frame, text="Enable Discord Notifications", variable=self.discord_enabled_var,
                    command=self.toggle_discord_enabled).pack(anchor="w", padx=10, pady=5)

    # Webhook URL frame
    webhook_frame = ttk.Frame(discord_frame)
    webhook_frame.pack(fill="x", padx=10, pady=5)
    ttk.Label(webhook_frame, text="Webhook URL:").pack(side="left")
    self.webhook_url_entry = ttk.Entry(webhook_frame, width=70, show="*")
    self.webhook_url_entry.pack(side="left", fill="x", expand=True, padx=5)
    self.webhook_url_entry.insert(0, self.discord_webhook_url)
    self.discord_test_button = ttk.Button(webhook_frame, text="Test", command=self.test_discord_webhook)
    self.discord_test_button.pack(side="left", padx=2)
    ttk.Button(webhook_frame, text="Clear", command=lambda: self.webhook_url_entry.delete(0, tk.END)).pack(side="left", padx=2)
    self.discord_test_status_label = ttk.Label(discord_frame, text="Webhook test status: idle")
    self.discord_test_status_label.pack(fill="x", padx=10, pady=(0, 6))

    # Notification types frame
    notif_frame = ttk.Frame(discord_frame)
    notif_frame.pack(fill="x", padx=10, pady=5)
    self.discord_price_alerts_var = tk.BooleanVar(value=self.discord_price_alerts)
    ttk.Checkbutton(notif_frame, text="Price Alerts", variable=self.discord_price_alerts_var).pack(side="left", padx=5)

    self.notify_potions_var = tk.BooleanVar(value=self.notify_potions)
    ttk.Checkbutton(notif_frame, text="Potions", variable=self.notify_potions_var).pack(side="left", padx=5)
    ttk.Label(notif_frame, text="K:").pack(side="left")
    self.potions_value_entry = ttk.Entry(notif_frame, width=6)
    self.potions_value_entry.pack(side="left", padx=2)
    self.potions_value_entry.insert(0, str(max(0, safe_int(self.potions_value, 200000) // 1000)))

    self.notify_saplings_var = tk.BooleanVar(value=self.notify_saplings)
    ttk.Checkbutton(notif_frame, text="Saplings", variable=self.notify_saplings_var).pack(side="left", padx=5)
    ttk.Label(notif_frame, text="K:").pack(side="left")
    self.saplings_value_entry = ttk.Entry(notif_frame, width=6)
    self.saplings_value_entry.pack(side="left", padx=2)
    self.saplings_value_entry.insert(0, str(max(0, safe_int(self.saplings_value, 400000) // 1000)))
    ttk.Label(notif_frame, text="Cooldown (min):").pack(side="left")
    self.conversion_alert_cooldown_entry = ttk.Entry(notif_frame, width=4)
    self.conversion_alert_cooldown_entry.pack(side="left", padx=2)
    self.conversion_alert_cooldown_entry.insert(0, str(self.conversion_alert_cooldown))

    conv_notif_frame = ttk.Frame(discord_frame)
    conv_notif_frame.pack(fill="x", padx=10, pady=(2, 6))
    ttk.Label(conv_notif_frame, text="Conversion alerts:").pack(side="left", padx=(0, 6))

    self.notify_sets_var = tk.BooleanVar(value=self.notify_sets)
    ttk.Checkbutton(conv_notif_frame, text="Sets", variable=self.notify_sets_var).pack(side="left", padx=4)
    ttk.Label(conv_notif_frame, text="K:").pack(side="left")
    self.sets_value_entry = ttk.Entry(conv_notif_frame, width=5)
    self.sets_value_entry.pack(side="left", padx=(0, 8))
    self.sets_value_entry.insert(0, str(max(0, safe_int(self.sets_value, 200000) // 1000)))

    self.notify_godswords_var = tk.BooleanVar(value=self.notify_godswords)
    ttk.Checkbutton(conv_notif_frame, text="Godswords", variable=self.notify_godswords_var).pack(side="left", padx=4)
    ttk.Label(conv_notif_frame, text="K:").pack(side="left")
    self.godswords_value_entry = ttk.Entry(conv_notif_frame, width=5)
    self.godswords_value_entry.pack(side="left", padx=(0, 8))
    self.godswords_value_entry.insert(0, str(max(0, safe_int(self.godswords_value, 200000) // 1000)))

    self.notify_crafting_var = tk.BooleanVar(value=self.notify_crafting)
    ttk.Checkbutton(conv_notif_frame, text="Crafting", variable=self.notify_crafting_var).pack(side="left", padx=4)
    ttk.Label(conv_notif_frame, text="K:").pack(side="left")
    self.crafting_value_entry = ttk.Entry(conv_notif_frame, width=5)
    self.crafting_value_entry.pack(side="left", padx=(0, 8))
    self.crafting_value_entry.insert(0, str(max(0, safe_int(self.crafting_value, 200000) // 1000)))

    self.notify_herb_var = tk.BooleanVar(value=self.notify_herb)
    ttk.Checkbutton(conv_notif_frame, text="Herb", variable=self.notify_herb_var).pack(side="left", padx=4)
    ttk.Label(conv_notif_frame, text="K:").pack(side="left")
    self.herb_value_entry = ttk.Entry(conv_notif_frame, width=5)
    self.herb_value_entry.pack(side="left", padx=(0, 8))
    self.herb_value_entry.insert(0, str(max(0, safe_int(self.herb_value, 200000) // 1000)))

    self.notify_high_alch_var = tk.BooleanVar(value=self.notify_high_alch)
    ttk.Checkbutton(conv_notif_frame, text="High Alch", variable=self.notify_high_alch_var).pack(side="left", padx=4)
    ttk.Label(conv_notif_frame, text="GP:").pack(side="left")
    self.high_alch_value_entry = ttk.Entry(conv_notif_frame, width=5)
    self.high_alch_value_entry.pack(side="left", padx=(0, 8))
    self.high_alch_value_entry.insert(0, str(max(0, safe_int(self.high_alch_value, 400))))

    col = ttk.LabelFrame(main, text=" Theme Colors ")
    col.pack(fill="x", pady=10)
    inner = ttk.Frame(col)
    inner.pack(padx=10, pady=10)
    row = 0
    for key in self.colors:
        if row % 5 == 0 and row > 0:
            inner = ttk.Frame(col)
            inner.pack(padx=10, pady=2)
        f = ttk.Frame(inner)
        f.pack(side="left", padx=10)
        ttk.Label(f, text=key.replace("_", " ").title() + ":", width=16, anchor="w").pack(side="left")
        lbl = ttk.Label(f, text=" ", background=self.colors[key])
        lbl.pack(side="left", padx=5)
        ttk.Button(f, text="Change", command=lambda k=key, l=lbl: self.choose_color(k, l)).pack(side="left")
        row += 1

    ts_frame = ttk.LabelFrame(main, text=" Timeseries Predictor (Historical Data) ")
    ts_frame.pack(fill="x", pady=10)
    ts_inner = ttk.Frame(ts_frame)
    ts_inner.pack(fill="x", padx=10, pady=8)
    self.collect_ts_var = tk.BooleanVar(value=self.collect_ts_enabled)
    ttk.Checkbutton(
        ts_inner,
        text="Collect Historical Data  (5-min OSRS GE timeseries — background thread, updates every 5 min)",
        variable=self.collect_ts_var,
        command=self.toggle_ts_collector,
    ).pack(side="left")
    if not HAS_PREDICTOR:
        ttk.Label(ts_inner,
            text="  ⚠  aiohttp not installed — run:  pip install aiohttp").pack(side="left", padx=10)

    btns = ttk.Frame(main)
    btns.pack(pady=20)
    button_frame = ttk.Frame(btns)
    button_frame.pack()
    ttk.Button(button_frame, text="Save Config", command=self.save_config).pack(side="left", padx=10)
    ttk.Button(button_frame, text="Export Config", command=self.export_config).pack(side="left", padx=10)
    ttk.Button(button_frame, text="Import Config", command=self.import_config).pack(side="left", padx=10)
    ttk.Button(button_frame, text="Close", command=self._settings_win.withdraw).pack(side="left", padx=10)

def choose_sound(self):
    path = filedialog.askopenfilename(filetypes=[("Audio Files", "*.wav *.mp3 *.ogg")])
    if path:
        self.notification_sound = path
        self.sound_entry.delete(0, tk.END)
        self.sound_entry.insert(0, path)

def toggle_discord_enabled(self):
    """Toggle Discord notifications on/off and restart the notifier."""
    try:
        enabled = self.discord_enabled_var.get()
        webhook_url = self.webhook_url_entry.get().strip()

        if enabled and not webhook_url:
            messagebox.showwarning("Discord Configuration", "Please enter a webhook URL before enabling Discord notifications.")
            self.discord_enabled_var.set(False)
            return

        self.discord_enabled = enabled

        # Stop existing notifier
        if hasattr(self, 'discord_notifier'):
            self.discord_notifier.stop()

        # Create and start new notifier if enabled
        if enabled and webhook_url:
            self.discord_webhook_url = webhook_url
            self.discord_notifier = DiscordNotifier(webhook_url=webhook_url)
            self.discord_notifier.start()
            messagebox.showinfo("Discord", "Discord notifications enabled and started.")
            self.logger.info("Discord notifications enabled with webhook")
        else:
            messagebox.showinfo("Discord", "Discord notifications disabled.")
            self.logger.info("Discord notifications disabled")
    except Exception as e:
        self.logger.exception("Error toggling Discord: %s", e)
        messagebox.showerror("Error", f"Failed to enable Discord notifications: {e}")
        self.discord_enabled_var.set(False)

def test_discord_webhook(self):
    """Test the Discord webhook URL."""
    webhook_url = ""
    try:
        webhook_url = self.webhook_url_entry.get().strip()
        if not webhook_url:
            if hasattr(self, "discord_test_status_label"):
                self.discord_test_status_label.config(text="Webhook test status: missing URL")
            messagebox.showwarning("Discord Test", "Please enter a webhook URL.")
            return

        masked_tail = webhook_url.rsplit("/", 1)[-1][-8:] if "/" in webhook_url else webhook_url[-8:]
        if hasattr(self, "discord_test_status_label"):
            self.discord_test_status_label.config(text="Webhook test status: sending test request...")
        if hasattr(self, "discord_test_button"):
            self.discord_test_button.config(state="disabled")

        payload = {
            "embeds": [{
                "title": "🧪 Test Notification",
                "description": "Discord webhook is working correctly!",
                "color": 0x0099FF,
                "fields": [
                    {"name": "Status", "value": "✅ Connected", "inline": True},
                    {"name": "Timestamp", "value": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "inline": False}
                ]
            }]
        }

        self.logger.info("Discord webhook test started (tail=%s)", masked_tail)

        def _worker() -> None:
            try:
                response = requests.post(webhook_url, json=payload, timeout=10)
                status_code = int(response.status_code)
                body = (response.text or "").strip()
                self.root.after(0, lambda: self._finish_discord_webhook_test(
                    ok=status_code in [200, 204],
                    status_code=status_code,
                    detail=body,
                    webhook_tail=masked_tail,
                ))
            except requests.Timeout:
                self.root.after(0, lambda: self._finish_discord_webhook_test(
                    ok=False,
                    status_code=None,
                    detail="Connection timeout. Please check the URL.",
                    webhook_tail=masked_tail,
                ))
            except requests.RequestException as e:
                self.root.after(0, lambda: self._finish_discord_webhook_test(
                    ok=False,
                    status_code=None,
                    detail=str(e),
                    webhook_tail=masked_tail,
                ))
            except Exception as e:
                self.logger.exception("Discord webhook test error: %s", e)
                self.root.after(0, lambda: self._finish_discord_webhook_test(
                    ok=False,
                    status_code=None,
                    detail=str(e),
                    webhook_tail=masked_tail,
                ))

        threading.Thread(target=_worker, daemon=True).start()
    except Exception as e:
        if hasattr(self, "discord_test_status_label"):
            self.discord_test_status_label.config(text=f"Webhook test status: error — {e}")
        if hasattr(self, "discord_test_button"):
            self.discord_test_button.config(state="normal")
        messagebox.showerror("Discord Test", f"❌ Error: {e}")
        self.logger.exception("Discord webhook test error: %s", e)


def _finish_discord_webhook_test(self, ok: bool, status_code: Optional[int], detail: str, webhook_tail: str) -> None:
    if hasattr(self, "discord_test_button"):
        self.discord_test_button.config(state="normal")
    if ok:
        if hasattr(self, "discord_test_status_label"):
            self.discord_test_status_label.config(
                text=f"Webhook test status: success (HTTP {status_code}) • tail {webhook_tail}"
            )
        messagebox.showinfo("Discord Test", "✅ Webhook test successful! Message sent to Discord.")
        self.logger.info("Discord webhook test successful (status=%s, tail=%s)", status_code, webhook_tail)
        return

    short_detail = (detail or "").strip()
    if len(short_detail) > 300:
        short_detail = short_detail[:300] + "..."
    if hasattr(self, "discord_test_status_label"):
        status_text = "Webhook test status: failed"
        if status_code is not None:
            status_text += f" (HTTP {status_code})"
        if short_detail:
            status_text += f" — {short_detail}"
        self.discord_test_status_label.config(text=status_text)
    if status_code is not None:
        messagebox.showerror("Discord Test", f"❌ Failed: HTTP {status_code}\n{short_detail}")
        self.logger.error("Discord webhook test failed: status=%s tail=%s detail=%s", status_code, webhook_tail, short_detail)
    else:
        messagebox.showerror("Discord Test", f"❌ Connection error: {short_detail}")
        self.logger.error("Discord webhook test error: tail=%s detail=%s", webhook_tail, short_detail)

def choose_color(self, key: str, label: ttk.Label):
    color = colorchooser.askcolor(self.colors[key])[1]
    if color:
        self.colors[key] = color
        label.config(background=color)
        self.apply_styles()

def on_block_tree_click(self, event):
    try:
        col = self.block_tree.identify_column(event.x)
        item = self.block_tree.identify_row(event.y)
        if self._is_block_action_click(col, item):
            item_id = self._block_tree_item_id(item)
            self._remove_from_blocklist(item_id)
            self.display_blocklist()
    except Exception as e:
        self.logger.exception("Error in on_block_tree_click: %s", e)
        if hasattr(self, "all_results"):
            self.run_finder()

def display_blocklist(self):
    if not (hasattr(self, "block_tree") and self.block_tree.winfo_exists()):
        return
    self.block_tree.delete(*self.block_tree.get_children())
    for blocked_item in self.blocklist:
        self.block_tree.insert("", "end", values=self._format_blocklist_row(blocked_item))

def block_item(self, item_id: int, name: str):
    if not self._is_item_blocked(item_id):
        self.blocklist.append({"name": name, "id": item_id})
        self.display_blocklist()
        self.apply_all_filters()

def export_config(self):
    path = self._choose_export_config_path()
    if not path:
        return
    self.save_config()
    self._write_json_file(path, self.config)
    messagebox.showinfo("Success", "Config exported!")

def import_config(self):
    path = self._choose_import_config_path()
    if not path:
        return
    imported = self._read_json_file(path)
    self._apply_imported_config_state(imported)
    self.apply_styles()
    self.display_blocklist()
    self.display_alerts()
    self._sync_imported_config_widgets()
    self.load_filter_values()
    self.refresh_favorites()
    messagebox.showinfo("Success", "Config imported! Restart recommended.")

def _vps_sync_modules():
    try:
        from app.backend import vps_list_sync as mod
    except ImportError:
        import vps_list_sync as mod  # type: ignore
    return mod


def _sync_mode_module():
    try:
        from app.backend import sync_mode as mod
    except ImportError:
        import sync_mode as mod  # type: ignore
    return mod


def _flip_sync_module():
    try:
        from app.backend import flip_sync as mod
    except ImportError:
        import flip_sync as mod  # type: ignore
    return mod


def _app_path(self, name: str):
    """A path constant (CONFIG_FILE, DATA_DIR, DB_FILE) of the module that holds the app class."""
    import sys

    return getattr(sys.modules.get(type(self).__module__), name, None)


def _sync_backup_folder(self) -> str:
    import os

    return os.path.join(_app_path(self, "DATA_DIR") or "", "sync-backups")


def _vps_sync_base_path(self):
    cfg = _app_path(self, "CONFIG_FILE")
    return _vps_sync_modules().default_base_path(cfg) if cfg else None


def _vps_sync_name_helpers(self):
    """(name_of, id_of) over the app's item list."""
    item_map = getattr(self, "item_map", {}) or {}
    by_name = {}
    for iid, item in item_map.items():
        name = str((item or {}).get("name") or "").strip().lower()
        if name:
            by_name.setdefault(name, safe_int(iid, 0))
    name_of = lambda iid: str((item_map.get(iid) or {}).get("name") or "")  # noqa: E731
    id_of = lambda name: by_name.get(str(name or "").strip().lower(), 0)  # noqa: E731
    return name_of, id_of


def _remote_base_module():
    try:
        from app.backend import remote_base as mod
    except ImportError:
        import remote_base as mod  # type: ignore
    return mod


def _build_api_base_url_selector(self, parent) -> None:
    """VPS / Local / Custom choice for the API base URL (replaces the free URL box and the enable toggle)."""
    rb = _remote_base_module()
    mode = rb.mode_from_config(getattr(self, "config", {}) or {})
    current = rb.normalize_url(getattr(self, "remote_api_base_url", ""))
    self.remote_base_mode = mode
    if mode != rb.MODE_CUSTOM:
        self.remote_api_base_url = rb.resolve_base_url(mode)
    self.api_base_mode_var = tk.StringVar(value=rb.MODE_LABELS[mode])
    ttk.Label(parent, text="API Base URL:").pack(side="left")
    combo = ttk.Combobox(
        parent, textvariable=self.api_base_mode_var, values=[rb.MODE_LABELS[m] for m in rb.MODES], state="readonly", width=34,
    )
    combo.pack(side="left", padx=6)
    combo.bind("<<ComboboxSelected>>", lambda _event: self._on_api_base_mode_changed())
    self.api_base_url_entry = ttk.Entry(parent, width=40)
    self.api_base_url_entry.pack(side="left", fill="x", expand=True, padx=6)
    self.api_base_url_entry.insert(0, rb.resolve_base_url(mode, current) if mode != rb.MODE_CUSTOM else current)
    self.api_base_apply_button = ttk.Button(parent, text="Apply", command=self._apply_api_base_choice)
    self.api_base_apply_button.pack(side="left")
    self._refresh_api_base_entry_state()
    threading.Thread(target=self._sync_base_choice_with_head, daemon=True).start()


def _sync_base_choice_with_head(self) -> None:
    """Adopt the choice the head holds (it has the website's latest), unless a change here is still waiting to reach it."""
    rb = _remote_base_module()
    if self.config.get("base_push_pending"):
        self._push_base_choice(self.remote_base_mode, self.remote_api_base_url)
        return
    pulled = rb.pull_from_head()
    if not pulled:
        return
    mode, custom = pulled

    def _apply():
        url = rb.resolve_base_url(mode, custom)
        if self._sync_busy() or (mode == self.remote_base_mode and url == rb.normalize_url(self.remote_api_base_url)):
            return
        self.remote_base_mode = mode
        self.remote_api_base_url = url
        self.config[_sync_mode_module().ANSWER_KEY] = ""  # a switch made on the website also needs the question
        self._show_server_mode()

    try:
        self.root.after(0, _apply)
    except Exception:
        pass


def _push_base_choice(self, mode: str, url: str) -> None:
    """Tell the head which server was chosen (background thread). When it is not running, the next start tells it."""
    rb = _remote_base_module()
    ok, message = rb.push_to_head(mode, url if mode == rb.MODE_CUSTOM else "")
    if bool(self.config.get("base_push_pending")) == ok:
        self.config["base_push_pending"] = not ok
        self.root.after(0, self.save_config)
    if not ok and message and "not reachable" not in message:
        self.root.after(0, lambda: messagebox.showwarning("API Base URL", f"The local website did not accept this URL: {message}"))


def _api_base_mode_from_widgets(self) -> str:
    rb = _remote_base_module()
    label = self.api_base_mode_var.get() if hasattr(self, "api_base_mode_var") else ""
    for m, text in rb.MODE_LABELS.items():
        if text == label:
            return m
    return rb.normalize_mode(getattr(self, "remote_base_mode", "")) or rb.MODE_VPS


def _refresh_api_base_entry_state(self) -> None:
    rb = _remote_base_module()
    entry = getattr(self, "api_base_url_entry", None)
    if entry is None:
        return
    mode = self._api_base_mode_from_widgets()
    try:
        if mode == rb.MODE_CUSTOM:
            entry.configure(state="normal")
        else:
            entry.configure(state="normal")
            entry.delete(0, tk.END)
            entry.insert(0, rb.resolve_base_url(mode))
            entry.configure(state="disabled")
    except Exception:
        pass


def _on_api_base_mode_changed(self) -> None:
    rb = _remote_base_module()
    self._refresh_api_base_entry_state()
    if self._api_base_mode_from_widgets() != rb.MODE_CUSTOM:
        self._apply_api_base_choice()  # VPS and Local need no typing; Custom waits for Apply


def _apply_api_base_choice(self) -> None:
    """Use the server chosen in Settings. A VPS or custom server is only used after the question which data to keep."""
    rb = _remote_base_module()
    mode = self._api_base_mode_from_widgets()
    custom = rb.normalize_url(self.api_base_url_entry.get()) if mode == rb.MODE_CUSTOM else ""
    if mode == rb.MODE_CUSTOM and not custom:
        messagebox.showwarning("API Base URL", "Type the custom base URL first.")
        return
    self._request_server_mode(mode, custom)


def _sync_busy(self) -> bool:
    return bool(getattr(self, "_choice_busy", False) or getattr(self, "_sync_jobs", 0))


def _request_server_mode(self, mode: str, custom: str = "") -> None:
    """The user picked Local, VPS or a custom server (bottom bar or Settings)."""
    rb = _remote_base_module()
    if self._sync_busy():
        self._show_server_mode()
        messagebox.showinfo("Local / VPS", "A sync is still running. Try again when it is done.")
        return
    url = rb.resolve_base_url(mode, custom)
    same = mode == self.remote_base_mode and url == rb.normalize_url(self.remote_api_base_url)
    if rb.is_local_url(url):
        self._set_server_mode(mode, url)
    elif same and not self._remote_sync_waits():
        self._set_server_mode(mode, url, answered=_sync_mode_module().account_for(url, self._sync_target()[1]))
    else:
        self._ask_sync_choice(mode, url)


def _set_server_mode(self, mode: str, url: str, *, answered: str = "") -> None:
    """Switch to a server, save it and tell the head. ``answered``: the account the user chose which data to keep for."""
    self.remote_base_mode = mode
    self.remote_api_base_url = url
    self.config[_sync_mode_module().ANSWER_KEY] = answered  # empty: ask before the next sync with a VPS
    self._show_server_mode()
    try:
        self.save_config()
    except Exception:
        self.logger.debug("save_config after base URL change failed", exc_info=True)
    threading.Thread(target=self._push_base_choice, args=(mode, url), daemon=True).start()


def _show_server_mode(self) -> None:
    """Show the active server in Settings, the bottom bar and the status text."""
    rb = _remote_base_module()
    if hasattr(self, "api_base_mode_var"):
        self.api_base_mode_var.set(rb.MODE_LABELS[self.remote_base_mode])
    if hasattr(self, "api_base_url_entry"):
        self.api_base_url_entry.configure(state="normal")
        self.api_base_url_entry.delete(0, tk.END)
        self.api_base_url_entry.insert(0, self.remote_api_base_url)
        self._refresh_api_base_entry_state()
    self._derive_api_connection_enabled()
    self._refresh_api_connection_controls()


def _build_server_mode_switch(self, parent) -> None:
    """Local | VPS in the bottom bar. A custom server is chosen in Settings and only shown here."""
    rb = _remote_base_module()
    box = ttk.Frame(parent)
    box.pack(side="left", padx=(10, 0))
    self._mode_btns = {}
    for mode, text in ((rb.MODE_LOCAL, "Local"), (rb.MODE_VPS, "VPS"), (rb.MODE_CUSTOM, "Custom server")):
        btn = tk.Label(box, text=f" {text} ", font=("Segoe UI", 9, "bold"), cursor="hand2", padx=6, pady=2)
        if mode != rb.MODE_CUSTOM:
            btn.pack(side="left", padx=(0, 2))
            btn.bind("<Button-1>", lambda _e, m=mode: self._request_server_mode(m))
        else:
            btn.bind("<Button-1>", lambda _e: self.open_settings_window())
        self._mode_btns[mode] = btn
    self._paint_server_mode()


def _paint_server_mode(self) -> None:
    rb = _remote_base_module()
    for mode, btn in getattr(self, "_mode_btns", {}).items():
        active = mode == self.remote_base_mode
        waits = active and mode != rb.MODE_LOCAL and self._remote_sync_waits()
        btn.config(bg="#b45309" if waits else "#2563eb" if active else "#3a3d52", fg="#ffffff" if active else "#9aa5ce")
        if mode == rb.MODE_CUSTOM:
            btn.pack(side="left", padx=(0, 2)) if active else btn.pack_forget()


def _derive_api_connection_enabled(self) -> bool:
    """Remote mode = a key plus a non-local base URL. There is no separate on/off switch any more."""
    rb = _remote_base_module()
    key = self.api_key_entry.get().strip() if hasattr(self, "api_key_entry") else str(getattr(self, "user_api_key", "") or "").strip()
    enabled = bool(key) and bool(self.remote_api_base_url) and not rb.is_local_url(self.remote_api_base_url)
    self.api_connection_enabled = enabled
    if hasattr(self, "api_connection_enabled_var"):
        self.api_connection_enabled_var.set(enabled)
    return enabled


def _known_key_state(self, base: str, key: str):
    """Result of the status bar's last key check, or None when it was for another server or key."""
    checked = getattr(self, "_key_check", None)
    return checked[1] if checked and checked[0] == (base, key) else None


def _refresh_api_connection_controls(self) -> None:
    rb = _remote_base_module()
    base = rb.normalize_url(getattr(self, "remote_api_base_url", ""))
    key = self.api_key_entry.get().strip() if hasattr(self, "api_key_entry") else str(getattr(self, "user_api_key", "") or "").strip()
    text = rb.mode_label(base, has_key=bool(key), connected=getattr(self, "_list_sync_connected", None),
                         key_ok=self._known_key_state(base, key))
    if key and self._remote_sync_waits():
        text = "Not synced yet - press Sync to choose which data to keep"
    self._paint_server_mode()
    for name in ("api_connection_status_label", "list_sync_mode_label"):
        label = getattr(self, name, None)
        if label is not None:
            try:
                label.configure(text=text)
            except Exception:
                pass


def _build_server_account_frame(self, parent, **pack_kw) -> None:
    """Server choice, account key and 'Sync both ways' in one box, with a single status line."""
    frame = ttk.LabelFrame(parent, text=" Server and account ")
    frame.pack(fill="x", **pack_kw)

    url_row = ttk.Frame(frame)
    url_row.pack(fill="x", padx=10, pady=(8, 4))
    self._build_api_base_url_selector(url_row)

    key_row = ttk.Frame(frame)
    key_row.pack(fill="x", padx=10, pady=(2, 4))
    ttk.Label(key_row, text="API Key:").pack(side="left")
    self.api_key_entry = ttk.Entry(key_row, width=72, show="*")
    self.api_key_entry.pack(side="left", fill="x", expand=True, padx=6)
    self.api_key_entry.insert(0, self.user_api_key)
    ttk.Label(
        frame,
        text="API Key: your key from the Discord bot (!apikey), used for the VPS. Not needed for Local.",
        justify="left", wraplength=640,
    ).pack(anchor="w", padx=10, pady=(0, 6))

    sync_row = ttk.Frame(frame)
    sync_row.pack(fill="x", padx=10, pady=(4, 2))
    ttk.Button(sync_row, text="Sync both ways", command=lambda: self.run_vps_list_sync("merge")).pack(side="left", padx=(0, 10))
    ttk.Button(sync_row, text="Undo last sync choice", command=self._undo_sync_choice).pack(side="left", padx=(0, 10))
    status = ttk.Label(sync_row, text="")
    status.pack(side="left")
    # One status label; both old names point at it so existing refresh code keeps working.
    self.api_connection_status_label = status
    self.list_sync_mode_label = status
    ttk.Label(
        frame,
        text="Sync both ways merges Favorites, Blocklist, Alerts, Presets and Filters with the server above "
             "(Local: the local website; VPS: your account) and carries removals. With the VPS it also combines your flips. "
             "Undo last sync choice puts both sides back as they were before the last time data was replaced or combined by choice.",
        justify="left", wraplength=640,
    ).pack(anchor="w", padx=10, pady=(2, 2))
    self.vps_sync_status_label = ttk.Label(frame, text="", justify="left")
    self.vps_sync_status_label.pack(anchor="w", padx=10, pady=(2, 8))
    self._derive_api_connection_enabled()
    self._refresh_api_connection_controls()


def _build_list_sync_frame(self, parent, **pack_kw) -> None:
    """One 'Sync both ways' button for the lists, presets and filters, with the mode it will sync against."""
    frame = ttk.LabelFrame(parent, text=" List Sync - Favorites, Blocklists, Alerts, Presets, Filters ")
    frame.pack(fill="x", **pack_kw)
    ttk.Label(
        frame,
        text=(
            "Syncs with the API Base URL above: the local website in Localhost mode, your account on the VPS otherwise. "
            "Adds what is missing on each side and carries removals."
        ),
        justify="left", wraplength=640,
    ).pack(anchor="w", padx=10, pady=(8, 4))
    row = ttk.Frame(frame)
    row.pack(fill="x", padx=10, pady=(4, 4))
    ttk.Button(row, text="Sync both ways", command=lambda: self.run_vps_list_sync("merge")).pack(side="left", padx=(0, 10))
    self.list_sync_mode_label = ttk.Label(row, text="")
    self.list_sync_mode_label.pack(side="left")
    self.vps_sync_status_label = ttk.Label(frame, text="", justify="left")
    self.vps_sync_status_label.pack(anchor="w", padx=10, pady=(2, 8))
    self._refresh_api_connection_controls()


def _sync_target(self):
    """(base url, api key) the app syncs with. The server is the one in use, never text that is still being typed."""
    rb = _remote_base_module()
    mode = rb.normalize_mode(getattr(self, "remote_base_mode", "")) or rb.MODE_VPS
    base = rb.LOCAL_URL if mode == rb.MODE_LOCAL else rb.normalize_url(getattr(self, "remote_api_base_url", ""))
    key = self.api_key_entry.get().strip() if hasattr(self, "api_key_entry") else ""
    return base, key or str(getattr(self, "user_api_key", "") or "").strip()


def _remote_sync_waits(self) -> bool:
    """True while nothing may be synced with the VPS, because the user has not chosen which data to keep."""
    base, key = self._sync_target()
    return _sync_mode_module().question_open(self.config, base, key, _vps_sync_base_path(self))


def _collect_sync_data(self) -> dict:
    """The app's side of a sync: lists, presets and the current filters. Tk thread."""
    filters = {
        "bank": str(safe_int(self.config.get("bank", 100_000_000), 100_000_000)),
        "aggr": self._get_core_filter_text("aggr", "0.15"),
        "max_data_age_min": self._get_core_filter_text("max_data_age_min", "30"),
        "use_tax": bool(self.config.get("use_tax", True)),
        "active_preset": self.preset_var.get(),
    }
    filters.update({k: v for k, v in (getattr(self, "preset_filters", {}) or {}).items() if v is not None and v != ""})
    return {
        "favorites": list(getattr(self, "favorites", []) or []),
        "blocklist": self._normalized_blocklist_rows(getattr(self, "blocklist", [])),
        "alerts": [dict(a) for a in getattr(self, "alerts", []) or [] if isinstance(a, dict)],
        "presets": {str(k): dict(v) for k, v in (getattr(self, "custom_presets", {}) or {}).items() if isinstance(v, dict)},
        "filters": filters,
    }


def _apply_synced_filters(self, filters: dict) -> None:
    """Use filters that came from the other side and show them. Tk thread."""
    core = _vps_sync_modules().preset_sync.CORE_FIELDS
    self.config["bank"] = str(safe_int(filters.get("bank"), 100_000_000))
    self.config["aggr"] = str(filters.get("aggr") or "0.15")
    self.config["max_data_age_min"] = safe_int(filters.get("max_data_age_min"), 30)
    self.config["use_tax"] = bool(filters.get("use_tax", True))
    self.preset_filters = {k: v for k, v in filters.items() if k not in core and k != "website_filters"}
    name = str(filters.get("active_preset") or "Custom")
    self.preset_var.set(name if name in self._preset_choices() else "Custom")
    self.load_filter_values()
    self._sync_min_est_profit_panel_from_preset()
    self._update_preset_state_label()
    self.run_finder()


def _apply_synced_lists(self, new: dict, scopes) -> None:
    """Put the result of a sync in the app, save it and refresh the screens. Tk thread."""
    before = self._collect_sync_data()["filters"]
    if "favorites" in scopes:
        self.favorites = list(new.get("favorites") or [])
    if "blocklist" in scopes:
        self.blocklist = list(new.get("blocklist") or [])
    if "alerts" in scopes:
        self.alerts = [self._normalize_standard_alert(a) for a in new.get("alerts") or [] if isinstance(a, dict)]
    if "presets" in scopes:
        self.custom_presets = dict(new.get("presets") or {})
    try:
        if "presets" in scopes:
            self._refresh_preset_choices()
            if self.preset_var.get() not in self._preset_choices():
                self.preset_var.set("Custom")
        if "filters" in scopes and new.get("filters") and new["filters"] != before:
            self._apply_synced_filters(new["filters"])
        self.save_config()
        self.display_blocklist()
        self.display_alerts()
        self.refresh_favorites()
        self.apply_all_filters()
    except Exception as exc:
        self.logger.warning("Refresh after list sync failed: %s", exc)


def _finish_list_sync(self, lines, ok, quiet: bool, on_done) -> None:
    self._list_sync_connected = bool(ok)
    try:
        self._refresh_api_connection_controls()
    except Exception:
        pass
    self._list_sync_status("\n".join(lines))
    if on_done is not None:
        on_done(lines, ok)
    elif not quiet:
        (messagebox.showinfo if ok else messagebox.showwarning)("List Sync", "\n".join(lines))


def _list_sync_status(self, text: str) -> None:
    if hasattr(self, "vps_sync_status_label"):
        try:
            self.vps_sync_status_label.configure(text=text)
        except Exception:
            pass


def run_vps_list_sync(self, direction: str = "merge", scopes=None, *, quiet: bool = False, ask=None, on_done=None) -> None:
    """Sync the lists with the server in use, in a background thread. All lists (``scopes`` None) with a VPS includes flips.

    direction: "merge" (3-way: removals propagate, first sync is a union), "push" (app -> server, replaces) or "pull" (server -> app, replaces).
    quiet: no dialogs (used by the main Sync button, which shows its own summary through on_done).
    ask: when the user has not chosen yet which data to keep, True asks now and False skips the sync. Default: ask unless quiet.
    """
    mod = _vps_sync_modules()
    rb = _remote_base_module()
    with_flips = scopes is None
    scopes = list(mod.SCOPES if scopes is None else scopes)
    base_url, api_key = self._sync_target()
    local_mode = rb.is_local_url(base_url)

    if not scopes:
        self._finish_list_sync(["Nothing to sync."], False, quiet, on_done)
        return
    if self._remote_sync_waits():
        if not (not quiet if ask is None else ask):
            text = _sync_mode_module().SKIPPED
            self._list_sync_status(text)
            if on_done is not None:
                on_done([text], False)
            return
        self._ask_sync_choice(self.remote_base_mode, base_url, on_done)
        return
    if not base_url or not (api_key or local_mode):
        self._finish_list_sync(["Set the API Base URL and API Key above first."], False, quiet, on_done)
        return
    if direction in ("push", "pull") and not quiet:
        what = ", ".join(scopes)
        server = rb.target_name(base_url)
        target = server if direction == "push" else "the app"
        if not messagebox.askyesno(
            "List Sync",
            f"Replace the copy on {target} of: {what}?\n\nAnything on {target} that is not on the other side is removed. "
            "Both sides are saved first: Settings > Undo last sync choice puts them back.",
        ):
            return
    self._start_list_sync(direction, scopes, base_url, api_key, with_flips=with_flips and not local_mode,
                          keep_backup=direction != "merge", done=lambda lines, ok: self._finish_list_sync(lines, ok, quiet, on_done))


def _start_list_sync(self, direction, scopes, base_url, api_key, *, with_flips, keep_backup, done, use_base=True, on_ok=None) -> None:
    """Run one sync in the background and show the result. Only call this when the sync is allowed (see _remote_sync_waits)."""
    mod = _vps_sync_modules()
    local = self._collect_sync_data()
    name_of, id_of = _vps_sync_name_helpers(self)
    server = _remote_base_module().target_name(base_url)
    reserved = [*self._builtin_presets(), "Custom"]
    self._sync_jobs = getattr(self, "_sync_jobs", 0) + 1
    self._list_sync_status("Syncing...")

    def _backup(account, site):
        _sync_mode_module().write_backup(_sync_backup_folder(self), account=account, target=base_url, action=direction,
                                         local=local, site=site)

    def _bg():
        try:
            result = mod.sync_lists(api_key=api_key, base_url=base_url, direction=direction, scopes=scopes, local=local,
                                    name_of=name_of, id_of=id_of, base_path=_vps_sync_base_path(self),
                                    reserved_presets=reserved, use_base=use_base, backup=_backup if keep_backup else None)
        except Exception as exc:  # never leave the status on "Syncing..."
            self.logger.exception("List sync crashed: %s", exc)
            result = {"status": "error", "stage": "internal", "detail": str(exc)}
        lines, ok = mod.summary_lines(result, server), result.get("status") == "ok"
        if ok:
            self.root.after(0, lambda: _apply(result["local"]))
            if with_flips:
                flips = self._sync_flips(base_url, api_key)
                lines.append(_flip_sync_module().summary(flips, server))
                ok = flips.get("status") == "ok"
        self.root.after(0, lambda: _end(lines, ok))

    def _apply(new):
        self._apply_synced_lists(new, scopes)
        if on_ok is not None:
            on_ok()

    def _end(lines, ok):
        self._sync_jobs -= 1
        done(lines, ok)

    threading.Thread(target=_bg, daemon=True).start()


def _sync_flips(self, base_url: str, api_key: str) -> dict:
    """Combine the app's flips with the account's flips (background thread, own database connection)."""
    import sqlite3
    from contextlib import closing

    try:
        with closing(sqlite3.connect(_app_path(self, "DB_FILE"), timeout=30.0)) as conn:
            result = _flip_sync_module().sync_flips(conn, base_url=base_url, api_key=api_key)
    except Exception as exc:
        self.logger.exception("Flip sync failed: %s", exc)
        return {"status": "error", "detail": str(exc)}
    if result.get("added"):
        self.root.after(0, self.load_flip_tracker)
    return result


def _ask_sync_choice(self, mode: str, url: str, on_done=None) -> None:
    """Before the first sync after a switch to a VPS or custom server: show what both sides have and let the user choose.

    Only reads from the server until a choice is made. Without a choice the app stays in (or goes back to) Local mode."""
    mod = _vps_sync_modules()
    server = _remote_base_module().target_name(url)
    api_key = self._sync_target()[1]

    def _end(lines, ok):
        self._choice_busy = False
        if not ok and self.remote_base_mode != "local" and self._remote_sync_waits():
            self._set_server_mode("local", _remote_base_module().LOCAL_URL)
        else:
            self._show_server_mode()
        self._finish_list_sync(lines, ok, False, on_done)

    def _stop(text):
        _end([text, "Nothing was sent or changed."], False)

    if getattr(self, "_choice_busy", False):
        if on_done is not None:
            on_done(["The question which data to keep is already open."], False)
        return
    if not api_key:
        _stop(f"Syncing with {server} needs your API key. Get it with !apikey in the Discord, enter it in Settings > "
              "Server and account, then try again.")
        return
    self._choice_busy = True
    self._list_sync_status(f"Reading your data on {server}...")

    def _read():
        try:
            found = mod.read_site(api_key=api_key, base_url=url)
            flips = _flip_sync_module().read_remote(base_url=url, api_key=api_key) if found["status"] == "ok" else {}
        except Exception as exc:
            self.logger.exception("Reading the server's lists failed: %s", exc)
            found, flips = {"status": "error", "detail": str(exc)}, {}
        self.root.after(0, lambda: _question(found, flips))

    def _question(found, flips):
        if found["status"] != "ok":
            _stop(f"Could not read your data on {server}: {found.get('detail')}.")
            return
        rows = [(name.capitalize(), mine, theirs) for name, mine, theirs in mod.count_items(self._collect_sync_data(), found["site"])]
        rows.append(("Flips", self._flip_count(), len(flips["rows"]) if flips.get("status") == "ok" else "?"))
        choice = self._show_sync_choice_dialog(server, rows)
        if choice not in mod.DIRECTIONS:
            _stop("Cancelled.")
            return

        def _chosen():
            if choice != "push":
                self._alerts_sent = {}  # so an alert that came back is not removed from the account again
            self._set_server_mode(mode, url, answered=_sync_mode_module().account_for(url, api_key))

        self._start_list_sync(choice, list(mod.SCOPES), url, api_key, with_flips=True, keep_backup=True, use_base=False,
                              on_ok=_chosen, done=_end)

    threading.Thread(target=_read, daemon=True).start()


def _flip_count(self):
    try:
        return self.conn.execute("SELECT COUNT(*) FROM flips WHERE COALESCE(timeframe,'') != 'recipe'").fetchone()[0]
    except Exception:
        return "?"


def _show_sync_choice_dialog(self, server: str, rows) -> str:
    """The four choices. Returns "push", "pull", "merge" or "" (cancel, also when the window is closed)."""
    win = tk.Toplevel(self.root)
    win.title("Which data do you want to keep?")
    win.transient(self.root)
    win.resizable(False, False)
    wrap = ttk.Frame(win, padding=14)
    wrap.pack(fill="both", expand=True)
    ttk.Label(wrap, text=f"You are switching to {server}. Nothing has been sent yet.\nChoose which data counts:",
              justify="left").pack(anchor="w", pady=(0, 8))
    table = ttk.Frame(wrap)
    table.pack(anchor="w", pady=(0, 8))
    for r, row in enumerate([("", "In the app", f"On {server}"), *rows]):
        for c, value in enumerate(row):
            ttk.Label(table, text=str(value)).grid(row=r, column=c, sticky="w" if c == 0 else "e", padx=(0, 24), pady=1)
    answer = {"choice": ""}

    def _pick(choice):
        answer["choice"] = choice
        win.destroy()

    for choice, title, text in (
        ("push", f"Send my local data to {server}", f"Replaces the copy on {server}."),
        ("pull", f"Get the data from {server}", "Replaces the copy in the app."),
        ("merge", "Combine both", "Keeps everything from both sides. If the same preset or alert differs, the app's version is used."),
        ("", "Cancel", "Stay in Local mode."),
    ):
        line = ttk.Frame(wrap)
        line.pack(fill="x", pady=2)
        ttk.Button(line, text=title, width=36, command=lambda c=choice: _pick(c)).pack(side="left")
        ttk.Label(line, text=text).pack(side="left", padx=(10, 0))
    ttk.Label(
        wrap, justify="left", wraplength=620,
        text="Flips are always combined, never replaced. Both sides are saved first: Settings > Undo last sync choice puts "
             "them back.\nThe RuneLite plugin has its own server setting. Set it to the same server in the plugin's settings.",
    ).pack(anchor="w", pady=(10, 0))
    win.protocol("WM_DELETE_WINDOW", lambda: _pick(""))
    win.update_idletasks()
    win.geometry(f"+{self.root.winfo_rootx() + 80}+{self.root.winfo_rooty() + 80}")
    try:
        win.grab_set()
    except tk.TclError:
        pass  # the window is not on the screen yet (Linux); a second question cannot open anyway
    self.root.wait_window(win)
    return answer["choice"]


def _undo_sync_choice(self) -> None:
    """Put both sides back as they were before the last time lists were replaced or combined by choice."""
    import time as _time

    sm, rb, mod = _sync_mode_module(), _remote_base_module(), _vps_sync_modules()
    title = "Undo last sync choice"
    saved = sm.latest_backup(_sync_backup_folder(self))
    if self._sync_busy():
        messagebox.showinfo(title, "A sync is still running. Try again when it is done.")
        return
    if saved is None:
        messagebox.showinfo(title, "There is no saved copy to go back to.")
        return
    url, remote = str(saved.get("target") or ""), not rb.is_local_url(saved.get("target"))
    server, api_key = rb.target_name(url), self._sync_target()[1]
    if remote and saved.get("account") != sm.account_for(url, api_key):
        messagebox.showwarning(title, f"The last choice was made with another API key or server than the one in Settings ({server}).")
        return
    when = _time.strftime("%Y-%m-%d %H:%M", _time.localtime(saved.get("created_at") or 0))
    switch = remote and rb.is_local_url(self._sync_target()[0])
    if not messagebox.askyesno(
        title,
        f"Put favorites, blocklist, alerts, presets and filters back as they were on {when}, in the app and on {server}?\n\n"
        + ("The app switches from Local to VPS mode for this.\n\n" if switch else "")
        + "Changes made after that are replaced (they are saved first, so you can undo this too). Flips stay as they are.",
    ):
        return
    local = self._collect_sync_data()
    self._sync_jobs = getattr(self, "_sync_jobs", 0) + 1

    def _backup(account, site):
        sm.write_backup(_sync_backup_folder(self), account=account, target=url, action="undo", local=local, site=site)

    def _bg():
        try:
            result = mod.restore_site(api_key=api_key, base_url=url, account=str(saved.get("account") or ""),
                                      resources=saved["server"], backup=_backup, base_path=_vps_sync_base_path(self))
        except Exception as exc:
            self.logger.exception("Undo failed: %s", exc)
            result = {"status": "error", "detail": str(exc)}
        self.root.after(0, lambda: _end(result))

    def _end(result):
        self._sync_jobs -= 1
        if result["status"] != "ok":
            messagebox.showwarning(title, f"Nothing was put back: {result.get('detail')}.")
            return
        if remote:
            self._set_server_mode(rb.infer_mode(url), url)  # the question opens again: the choice is undone
        self._apply_synced_lists(saved["app"], [s for s in mod.SCOPES if s in saved["app"]])
        messagebox.showinfo(title, f"The app and {server} are back to {when}."
                            + (" The next Sync asks again which data to keep." if remote else ""))

    threading.Thread(target=_bg, daemon=True).start()


def apply_alerter_settings_overrides(cls) -> None:
    for method in (
        run_vps_list_sync, _start_list_sync, _finish_list_sync, _list_sync_status, _sync_target, _remote_sync_waits, _sync_busy,
        _collect_sync_data, _apply_synced_lists, _apply_synced_filters, _sync_flips, _flip_count, _ask_sync_choice,
        _show_sync_choice_dialog, _undo_sync_choice, _request_server_mode, _set_server_mode, _show_server_mode,
        _build_server_mode_switch, _paint_server_mode, _push_base_choice,
    ):
        setattr(cls, method.__name__, method)
    cls._build_api_base_url_selector = _build_api_base_url_selector
    cls._api_base_mode_from_widgets = _api_base_mode_from_widgets
    cls._refresh_api_base_entry_state = _refresh_api_base_entry_state
    cls._on_api_base_mode_changed = _on_api_base_mode_changed
    cls._apply_api_base_choice = _apply_api_base_choice
    cls._sync_base_choice_with_head = _sync_base_choice_with_head
    cls._derive_api_connection_enabled = _derive_api_connection_enabled
    cls._known_key_state = _known_key_state
    cls._refresh_api_connection_controls = _refresh_api_connection_controls
    cls._build_list_sync_frame = _build_list_sync_frame
    cls._build_server_account_frame = _build_server_account_frame
    cls.setup_alerter_tab = setup_alerter_tab
    cls.update_item_list = update_item_list
    cls.on_item_select = on_item_select
    cls.update_spike_multiplier = update_spike_multiplier
    cls.add_alert = add_alert
    cls.display_alerts = display_alerts
    cls.on_alerts_tree_click = on_alerts_tree_click
    cls.remove_alert = remove_alert
    cls.reset_alert = reset_alert
    cls.run_alerts_check = run_alerts_check
    cls.toggle_alert_auto = toggle_alert_auto
    cls.auto_refresh_alerts = auto_refresh_alerts
    cls.open_settings_window = open_settings_window
    cls.setup_settings_tab = setup_settings_tab
    cls.choose_sound = choose_sound
    cls.toggle_discord_enabled = toggle_discord_enabled
    cls.test_discord_webhook = test_discord_webhook
    cls._finish_discord_webhook_test = _finish_discord_webhook_test
    cls.choose_color = choose_color
    cls.on_block_tree_click = on_block_tree_click
    cls.display_blocklist = display_blocklist
    cls.block_item = block_item
    cls.export_config = export_config
    cls.import_config = import_config
