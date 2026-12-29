"""Tracking dashboard tab (what the Ryurex RuneLite plugin tracks): portfolio, flips, items, profit graph, transactions and price graph.

Reads what the RuneLite plugin sent to the local engine (per-user store), so it only shows data once the plugin has
"Send my GE offers" turned on. Everything here runs against the loopback-only engine routes; no key is needed.
"""

from __future__ import annotations

import datetime as dt
import queue
import threading
import tkinter as tk
from tkinter import simpledialog, ttk
from typing import Any, Dict, List, Optional

try:
    from app.backend import chart_colours
except ImportError:  # flat layout (the frozen app puts the backend folder on the path)
    import chart_colours  # type: ignore

BASE = "http://127.0.0.1:3420"
# Overwritten from the app's own palette (self.colors) when the tab is built, so it follows the chosen theme.
BG, PANEL, PANEL2, TEXT, MUTED, BORDER = "#0f1115", "#171a21", "#1d2230", "#e6ecff", "#9fb1d6", "#2a3244"
OK, BAD, GOLD, ACCENT = "#2ecc71", "#ff5c7a", "#f7c948", "#4da3ff"


def _use_palette(colors: Dict[str, str]) -> None:
    global BG, PANEL, PANEL2, TEXT, MUTED
    BG = colors.get("background", BG)
    PANEL = colors.get("button_bg", PANEL)
    PANEL2 = colors.get("active_bg", PANEL2)
    TEXT = colors.get("foreground", TEXT)
    MUTED = colors.get("secondary_fg", MUTED)


def _round_rect(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float, r: float, **kw: Any) -> int:
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return canvas.create_polygon(pts, smooth=True, **kw)


class Tile(tk.Canvas):
    """Small rounded stat tile: muted title above a big value."""

    def __init__(self, parent: tk.Widget, title: str) -> None:
        super().__init__(parent, bg=BG, height=58, highlightthickness=0)
        self.title, self.value, self.color, self.sub = title, "-", TEXT, ""
        self.bind("<Configure>", lambda e: self.redraw())

    def set(self, value: str, color: str = "", sub: str = "") -> None:
        self.value, self.color, self.sub = value, color or TEXT, sub
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        w, h = max(self.winfo_width(), 40), max(self.winfo_height(), 40)
        _round_rect(self, 1, 1, w - 2, h - 2, 10, fill=PANEL, outline=BORDER)
        self.create_text(12, 14, text=self.title, fill=MUTED, anchor="w", font=("Segoe UI", 8))
        self.create_text(12, 36, text=self.value, fill=self.color, anchor="w", font=("Segoe UI", 14, "bold"))
        if self.sub:
            self.create_text(w - 10, 36, text=self.sub, fill=MUTED, anchor="e", font=("Segoe UI", 8))
DAY_CHOICES = {"7 days": 7, "30 days": 30, "90 days": 90, "1 year": 365}


def gp(v: float) -> str:
    """Short GP: 12.4K / 1.62M / 2.1B."""
    n = int(v)
    a = abs(n)
    sign = "-" if n < 0 else ""
    if a >= 1_000_000_000:
        return f"{sign}{a / 1_000_000_000:.2f}B"
    if a >= 1_000_000:
        return f"{sign}{a / 1_000_000:.2f}M"
    if a >= 10_000:
        return f"{sign}{a / 1000:.1f}K"
    return f"{sign}{a:,}"


def signed(v: float) -> str:
    return ("+" if v > 0 else "") + gp(v)


def when(ts: int) -> str:
    try:
        return dt.datetime.fromtimestamp(int(ts)).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return "-"


def draw_profit_chart(canvas: tk.Canvas, daily: List[Dict[str, Any]]) -> None:
    """Daily profit bars (green/red) with the running total as a gold line."""
    canvas.delete("all")
    w, h = max(canvas.winfo_width(), 300), max(canvas.winfo_height(), 160)
    _round_rect(canvas, 1, 1, w - 2, h - 2, 12, fill=PANEL, outline=BORDER)
    pad_l, pad_r, pad_t, pad_b = 64, 56, 14, 26
    if not daily or all(d["profit"] == 0 for d in daily):
        canvas.create_text(w / 2, h / 2, text="No closed flips in this period yet", fill=MUTED)
        return
    n = len(daily)
    vals = [d["profit"] for d in daily]
    cum = [d["cumulative"] for d in daily]
    lo, hi = min(0, min(vals)), max(0, max(vals))
    span = (hi - lo) or 1
    clo, chi = min(0, min(cum)), max(0, max(cum))
    cspan = (chi - clo) or 1
    pw, ph = w - pad_l - pad_r, h - pad_t - pad_b

    def y_bar(v: float) -> float:
        return pad_t + ph * (1 - (v - lo) / span)

    def y_cum(v: float) -> float:
        return pad_t + ph * (1 - (v - clo) / cspan)

    zero = y_bar(0)
    canvas.create_line(pad_l, zero, w - pad_r, zero, fill=BORDER)
    for frac in (0.0, 0.5, 1.0):
        v = lo + span * frac
        y = y_bar(v)
        canvas.create_text(pad_l - 6, y, text=gp(v), fill=MUTED, anchor="e", font=("Segoe UI", 8))
        canvas.create_line(pad_l, y, w - pad_r, y, fill=PANEL2)
    bw = max(1.0, pw / n * 0.7)
    pts = []
    for i, d in enumerate(daily):
        x = pad_l + pw * (i + 0.5) / n
        y = y_bar(d["profit"])
        canvas.create_rectangle(x - bw / 2, min(y, zero), x + bw / 2, max(y, zero), fill=OK if d["profit"] >= 0 else BAD, outline="")
        pts.extend([x, y_cum(d["cumulative"])])
    if len(pts) >= 4:
        canvas.create_line(*pts, fill=GOLD, width=2, smooth=False)
    canvas.create_text(w - pad_r + 6, y_cum(cum[-1]), text=gp(cum[-1]), fill=GOLD, anchor="w", font=("Segoe UI", 8, "bold"))
    for i in (0, n // 2, n - 1):
        x = pad_l + pw * (i + 0.5) / n
        canvas.create_text(x, h - 10, text=dt.datetime.fromtimestamp(daily[i]["day"]).strftime("%d %b"), fill=MUTED, font=("Segoe UI", 8))


def draw_price_chart(canvas: tk.Canvas, points: List[List[float]], marks: Optional[List[Dict[str, Any]]] = None) -> None:
    """Buy (lowest) and sell (highest) price lines, with this item's own trades marked on them."""
    canvas.delete("all")
    w, h = max(canvas.winfo_width(), 300), max(canvas.winfo_height(), 160)
    _round_rect(canvas, 1, 1, w - 2, h - 2, 12, fill=PANEL, outline=BORDER)
    pad_l, pad_r, pad_t, pad_b = 64, 16, 14, 24
    rows = [p for p in points if len(p) >= 3]
    if len(rows) < 2:
        canvas.create_text(w / 2, h / 2, text="No price history for this item", fill=MUTED)
        return
    prices = [v for p in rows for v in (p[1], p[2]) if v > 0]
    lo, hi = min(prices), max(prices)
    span = (hi - lo) or 1
    t0, t1 = rows[0][0], rows[-1][0]
    tspan = (t1 - t0) or 1
    pw, ph = w - pad_l - pad_r, h - pad_t - pad_b

    def xy(t: float, v: float):
        return pad_l + pw * (t - t0) / tspan, pad_t + ph * (1 - (v - lo) / span)

    for frac in (0.0, 0.5, 1.0):
        v = lo + span * frac
        _, y = xy(t0, v)
        canvas.create_line(pad_l, y, w - pad_r, y, fill=PANEL2)
        canvas.create_text(pad_l - 6, y, text=gp(v), fill=MUTED, anchor="e", font=("Segoe UI", 8))
    buy, sell = chart_colours.colour("buy"), chart_colours.colour("sell")
    for idx, colour in ((1, buy), (2, sell)):
        line: List[float] = []
        for p in rows:
            if p[idx] > 0:
                line.extend(xy(p[0], p[idx]))
        if len(line) >= 4:
            canvas.create_line(*line, fill=colour, width=2)
    for m in marks or []:
        if t0 <= m["ts"] <= t1:
            x, y = xy(m["ts"], m["price"])
            canvas.create_oval(x - 4, y - 4, x + 4, y + 4, fill=GOLD if m["side"] == "sell" else ACCENT, outline=TEXT)
    canvas.create_text(pad_l, h - 8, text=dt.datetime.fromtimestamp(t0).strftime("%d %b"), fill=MUTED, anchor="w", font=("Segoe UI", 8))
    canvas.create_text(w - pad_r, h - 8, text=dt.datetime.fromtimestamp(t1).strftime("%d %b"), fill=MUTED, anchor="e", font=("Segoe UI", 8))
    right = w - pad_r  # the legend, written from the right, each line's name in its colour
    for text, fill in (("gold dot = your sell, blue dot = your buy", MUTED), ("highest price (sell)", sell), ("lowest price (buy)", buy)):
        label = canvas.create_text(right, pad_t, text=text, fill=fill, anchor="ne", font=("Segoe UI", 8))
        right = canvas.bbox(label)[0] - 12


def _tree(parent, columns: List[tuple]) -> ttk.Treeview:
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True)
    tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings", height=14)
    for key, title, width, anchor in columns:
        tree.heading(key, text=title)
        tree.column(key, width=width, anchor=anchor)
    bar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=bar.set)
    tree.pack(side="left", fill="both", expand=True)
    bar.pack(side="right", fill="y")
    tree.tag_configure("pos", foreground=OK)
    tree.tag_configure("neg", foreground=BAD)
    return tree


def setup_runelite_dashboard(self) -> None:
    """Build the tab. Called once at start-up; data loads when the tab is first shown and on Refresh."""
    import requests

    root = self.runelite_dashboard_frame
    _use_palette(getattr(self, "colors", {}) or getattr(self, "default_colors", {}))
    top = ttk.Frame(root)
    top.pack(fill="x", padx=12, pady=(10, 4))
    ttk.Label(top, text="Period:").pack(side="left")
    days_var = tk.StringVar(value="30 days")
    days_box = ttk.Combobox(top, textvariable=days_var, values=list(DAY_CHOICES), width=9, state="readonly")
    days_box.pack(side="left", padx=(4, 12))
    ttk.Label(top, text="Account:").pack(side="left")
    acct_var = tk.StringVar(value="All")
    acct_box = ttk.Combobox(top, textvariable=acct_var, values=["All"], width=22, state="readonly")
    acct_box.pack(side="left", padx=(4, 4))
    acct_ids: Dict[str, str] = {}  # label shown in the box -> the plugin's account id (never sent anywhere)

    def aliases() -> Dict[str, str]:
        cfg = getattr(self, "config", None)
        if not isinstance(cfg, dict):
            return {}
        found = cfg.setdefault("account_aliases", {})
        return found if isinstance(found, dict) else {}

    def label_for(acct_id: str) -> str:
        """The name you gave an account here, else a short form of its id. Names stay on this computer."""
        return str(aliases().get(acct_id) or f"Account {acct_id[:8]}") if acct_id else "(unknown)"

    def rename_account() -> None:
        acct_id = acct_ids.get(acct_var.get(), "")
        if not acct_id:
            return
        name = simpledialog.askstring("Account name", "Name for this account (kept on this computer only):",
                                      initialvalue=aliases().get(acct_id, ""), parent=root)
        if name is None:
            return
        if name.strip():
            aliases()[acct_id] = name.strip()[:40]
        else:
            aliases().pop(acct_id, None)
        try:
            self.save_config()
        except Exception:
            pass
        if state["data"]:
            render(state["data"])
            acct_var.set(label_for(acct_id))

    ttk.Button(top, text="Rename", command=rename_account).pack(side="left", padx=(0, 12))
    status = ttk.Label(top, text="Not loaded yet")
    status.pack(side="right")
    refresh_btn = ttk.Button(top, text="Refresh")
    refresh_btn.pack(side="right", padx=8)

    kpi = ttk.Frame(root)
    kpi.pack(fill="x", padx=12, pady=4)
    kpi_labels: Dict[str, Tile] = {}
    for i, (key, title) in enumerate([
        ("profit", "Profit (period)"), ("today", "Today"), ("week", "7 days"), ("month", "30 days"), ("flips", "Flips"),
        ("win", "Win rate"), ("avg", "Avg per flip"), ("roi", "ROI"), ("tax", "Tax paid"), ("held", "Held, cost > value"),
    ]):
        tile = Tile(kpi, title)
        tile.grid(row=i // 5, column=i % 5, padx=3, pady=3, sticky="nsew")
        kpi.grid_columnconfigure(i % 5, weight=1)
        kpi_labels[key] = tile

    nb = ttk.Notebook(root)
    nb.pack(fill="both", expand=True, padx=12, pady=(4, 10))

    overview = ttk.Frame(nb)
    nb.add(overview, text="Profit")
    chart = tk.Canvas(overview, bg=BG, highlightthickness=0, height=300)
    chart.pack(fill="both", expand=True, padx=4, pady=4)
    best_label = ttk.Label(overview, text=" ")
    best_label.pack(anchor="w", padx=8, pady=(0, 6))

    flips_tab = ttk.Frame(nb)
    nb.add(flips_tab, text="Flips")
    flips_tree = _tree(flips_tab, [("when", "When", 130, "w"), ("name", "Item", 220, "w"), ("qty", "Qty", 70, "e"),
                                   ("buy", "Buy each", 90, "e"), ("sell", "Sell each", 90, "e"), ("profit", "Profit (after tax)", 120, "e")])
    items_tab = ttk.Frame(nb)
    nb.add(items_tab, text="Items")
    items_tree = _tree(items_tab, [("name", "Item", 240, "w"), ("flips", "Flips", 60, "e"), ("qty", "Units", 80, "e"),
                                   ("profit", "Profit", 110, "e"), ("roi", "ROI %", 70, "e")])
    ttk.Label(items_tab, text="Double-click an item to see its price graph with your trades").pack(anchor="w", padx=8, pady=2)
    port_tab = ttk.Frame(nb)
    nb.add(port_tab, text="Portfolio")
    port_tree = _tree(port_tab, [("name", "Item", 220, "w"), ("account", "Account", 110, "w"), ("qty", "Held", 70, "e"),
                                 ("avg", "Avg cost", 90, "e"), ("cost", "Cost", 100, "e"), ("value", "Worth now (after tax)", 130, "e"),
                                 ("gain", "Unrealised", 100, "e")])
    tx_tab = ttk.Frame(nb)
    nb.add(tx_tab, text="Transactions")
    tx_tree = _tree(tx_tab, [("when", "When", 130, "w"), ("account", "Account", 110, "w"), ("name", "Item", 220, "w"),
                             ("side", "Side", 60, "w"), ("qty", "Qty", 70, "e"), ("price", "Price each", 100, "e"), ("total", "Total", 110, "e")])
    graph_tab = ttk.Frame(nb)
    nb.add(graph_tab, text="Price graph")
    graph_top = ttk.Frame(graph_tab)
    graph_top.pack(fill="x", padx=6, pady=4)
    graph_title = ttk.Label(graph_top, text="Pick an item on the Items tab")
    graph_title.pack(side="left")
    range_var = tk.StringVar(value="7d")
    range_box = ttk.Combobox(graph_top, textvariable=range_var, values=["24h", "7d", "30d"], width=6, state="readonly")
    range_box.pack(side="right")
    price_canvas = tk.Canvas(graph_tab, bg=BG, highlightthickness=0, height=300)
    price_canvas.pack(fill="both", expand=True, padx=4, pady=4)

    state: Dict[str, Any] = {"data": None, "loading": False, "item": None, "after": None, "pts": None, "marks": None}

    # Worker threads never touch Tk: they queue a callback and the main thread runs it (safe on any Tk build).
    todo: "queue.Queue" = queue.Queue()

    def ui(fn):
        todo.put(fn)

    def drain() -> None:
        try:
            while True:
                todo.get_nowait()()
        except queue.Empty:
            pass
        except Exception:
            import logging
            logging.getLogger("RYUREX").exception("RuneLite dashboard update failed")
        try:
            self.root.after(120, drain)
        except Exception:
            pass

    self.root.after(120, drain)

    def render(data: Dict[str, Any]) -> None:
        state["data"] = data
        s = data["summary"]
        kpi_labels["profit"].set(signed(s["profit"]), OK if s["profit"] >= 0 else BAD)
        for k in ("today", "week", "month"):
            kpi_labels[k].set(signed(s[k]), OK if s[k] >= 0 else BAD)
        kpi_labels["flips"].set(str(s["flips"]))
        kpi_labels["win"].set(f'{s["win_rate"]:.0f}%', OK if s["win_rate"] >= 50 else BAD)
        kpi_labels["avg"].set(signed(s["avg_profit"]), OK if s["avg_profit"] >= 0 else BAD)
        kpi_labels["roi"].set(f'{s["roi"]:.1f}%', OK if s["roi"] >= 0 else BAD)
        kpi_labels["tax"].set(gp(s["tax_paid"]), GOLD)
        kpi_labels["held"].set(gp(s["held_cost"]), TEXT, f'worth {gp(s["held_value"])}')
        acct_ids.clear()
        for a in data.get("accounts", []):
            acct_ids[label_for(a)] = a
        acct_box.config(values=["All"] + list(acct_ids))
        if acct_var.get() != "All" and acct_var.get() not in acct_ids:
            acct_var.set("All")
        draw_profit_chart(chart, data["daily"])
        b = s.get("best_flip")
        best_label.config(text=f'Best flip: {b["name"]} {signed(b["profit"])}' if b else "No closed flips yet")
        for tree in (flips_tree, items_tree, port_tree, tx_tree):
            tree.delete(*tree.get_children())
        for f in data["flips"]:
            flips_tree.insert("", "end", values=(when(f["ts"]), f["name"], f"{f['qty']:,}", f"{f['buy']:,}", f"{f['sell']:,}", signed(f["profit"])),
                              tags=("pos" if f["profit"] > 0 else "neg",))
        for it in data["items"]:
            items_tree.insert("", "end", iid=str(it["item_id"]), values=(it["name"], it["flips"], f"{it['qty']:,}", signed(it["profit"]), f"{it['roi']:.1f}"),
                              tags=("pos" if it["profit"] > 0 else "neg",))
        for p in data["positions"]:
            port_tree.insert("", "end", values=(p["name"], label_for(p["account"]), f"{p['qty']:,}", f"{p['avg_cost']:,}", gp(p["cost"]),
                                                gp(p["value"]) if p["value"] else "-", signed(p["unrealised"]) if p["value"] else "-"),
                             tags=("pos" if p["unrealised"] > 0 else "neg" if p["unrealised"] < 0 else (),))
        for t in data["transactions"]:
            tx_tree.insert("", "end", values=(when(t["ts"]), label_for(t["account"]), t["name"], t["side"], f"{t['qty']:,}", f"{t['price']:,}", gp(t["qty"] * t["price"])),
                           tags=("pos" if t["side"] == "sell" else (),))
        status.config(text=f'Updated {dt.datetime.now().strftime("%H:%M:%S")}')

    def load() -> None:
        if state["loading"]:
            return
        state["loading"] = True
        status.config(text="Loading...")
        days = DAY_CHOICES.get(days_var.get(), 30)
        acct = "" if acct_var.get() == "All" else acct_ids.get(acct_var.get(), "")

        live = self._live_connection() if getattr(self, "runelite_source", "ryurex") == "ryurex" else None
        world = getattr(self, "world", "main")  # HCW: Hardcore stats are kept apart from the main game

        def work() -> None:
            try:
                if live:
                    # the plugin sends to your account on the live site, so read the dashboard from there
                    r = requests.get(f"{live[0]}/api/v1/plugin/dashboard", params={"days": days, "account": acct, "world": world},
                                     headers={"Authorization": f"Bearer {live[1]}", "User-Agent": "RyurexFlipperGUI/1.0"}, timeout=20)
                else:
                    r = requests.get(f"{BASE}/api/v1/local/plugin-dashboard", params={"days": days, "account": acct, "world": world}, timeout=15)
                data = r.json()
                if r.status_code != 200:
                    ui(lambda: status.config(text=f"Engine said {r.status_code}"))
                elif data.get("status") == "empty":
                    ui(lambda: status.config(text=data.get("detail", "No data yet")))
                else:
                    ui(lambda: render(data))
            except Exception:
                ui(lambda: status.config(text="Engine offline"))
            finally:
                state["loading"] = False

        threading.Thread(target=work, daemon=True).start()

    def show_item(item_id: int, name: str) -> None:
        chart_colours.refresh_for(self)
        state["item"] = (item_id, name)
        graph_title.config(text=name)
        nb.select(graph_tab)
        state["pts"] = None
        price_canvas.delete("all")
        price_canvas.create_text(150, 80, text="Loading...", fill=MUTED)
        rng = range_var.get()  # read here: worker threads must not touch Tk variables
        live = self._live_connection() if getattr(self, "runelite_source", "ryurex") == "ryurex" else None
        world = getattr(self, "world", "main")  # HCW: Hardcore stats are kept apart from the main game

        def work() -> None:
            try:
                if live:
                    r = requests.get(f"{live[0]}/api/v1/plugin/item", params={"id": item_id, "range": rng, "world": world},
                                     headers={"Authorization": f"Bearer {live[1]}", "User-Agent": "RyurexFlipperGUI/1.0"}, timeout=30)
                else:
                    r = requests.get(f"{BASE}/api/v1/local/plugin-chart", params={"id": item_id, "range": rng, "world": world}, timeout=30)
                pts = r.json().get("chart", {}).get("points", []) if r.status_code == 200 else []
            except Exception:
                pts = []
            data = state["data"] or {}
            marks = [{"ts": t["ts"], "price": t["price"], "side": t["side"]} for t in data.get("transactions", []) if t["item_id"] == item_id]
            state["pts"], state["marks"] = pts, marks
            ui(lambda: draw_price_chart(price_canvas, pts, marks))

        threading.Thread(target=work, daemon=True).start()

    items_tree.bind("<Double-1>", lambda e: (lambda sel: show_item(int(sel), items_tree.item(sel, "values")[0]) if sel else None)(items_tree.focus()))
    range_box.bind("<<ComboboxSelected>>", lambda e: state["item"] and show_item(*state["item"]))
    days_box.bind("<<ComboboxSelected>>", lambda e: load())
    acct_box.bind("<<ComboboxSelected>>", lambda e: load())
    refresh_btn.config(command=load)
    chart.bind("<Configure>", lambda e: state["data"] and draw_profit_chart(chart, state["data"]["daily"]))
    price_canvas.bind("<Configure>", lambda e: state["pts"] is not None and draw_price_chart(price_canvas, state["pts"], state["marks"]))

    def tick() -> None:
        # reload once a minute, but only while this tab is the one on screen
        try:
            if str(self.notebook.select()) == str(root):
                load()
        except Exception:
            pass
        self.root.after(60000, tick)

    self.runelite_dashboard_refresh = load
    self.runelite_dashboard_show_item = show_item
    # the global tab-change hook is switched off, so load as soon as this tab is shown
    self.notebook.bind("<<NotebookTabChanged>>", lambda e: str(self.notebook.select()) == str(root) and load(), add="+")
    self.root.after(2000, tick)
