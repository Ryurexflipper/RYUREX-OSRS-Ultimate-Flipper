"""The item panel beside the Flipping table: key numbers, quick actions and a price history chart."""
from __future__ import annotations

import time
import tkinter as tk
import webbrowser
from tkinter import ttk
from typing import Any, Callable, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageTk

from flipper_utils import humanize_time, safe_int

try:
    from app.backend import chart_colours
except ImportError:  # flat layout (the frozen app puts the backend folder on the path)
    import chart_colours  # type: ignore

RANGES = (("1 day", "5m"), ("2 weeks", "1h"), ("3 months", "6h"), ("1 year", "24h"))
VOLUME_COLOR, GRID_COLOR = "#47536b", "#2a3244"
_SCALE = 3  # lines are drawn three times too large and scaled down, which gives them smooth edges

Point = Tuple[int, int, int, int]  # time, sell side, buy side, volume; a price is 0 when nothing traded


def parse_points(payload: Any) -> List[Point]:
    """Usable points from a price history answer, oldest first. Anything malformed is left out."""
    rows = payload.get("data") if isinstance(payload, dict) else None
    points = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        when = safe_int(row.get("timestamp"))
        high, low = max(0, safe_int(row.get("avgHighPrice"))), max(0, safe_int(row.get("avgLowPrice")))
        volume = max(0, safe_int(row.get("highPriceVolume"))) + max(0, safe_int(row.get("lowPriceVolume")))
        if when > 0 and (high or low):
            points.append((when, high, low, volume))
    return sorted(points)


def axis_steps(low: float, high: float) -> List[float]:
    """Round values that cover low..high, about four steps apart."""
    raw = max(1.0, (high - low) / 4.0)
    power = 10 ** (len(str(int(raw))) - 1)
    step = next(m * power for m in (1, 2, 5, 10) if m * power >= raw)
    first = int(low // step)
    last = max(first + 1, int(-(-high // step)))
    return [i * step for i in range(first, last + 1)]


def short_gp(value: float, step: float = 0) -> str:
    """1234000 as 1.234M, with just enough decimals that neighbouring axis labels differ."""
    for size, unit in ((1_000_000, "M"), (10_000, "K")):
        if abs(value) >= size:
            div = 1_000_000 if unit == "M" else 1_000
            decimals = 1 if not step else next((d for d in range(4) if step / div * 10 ** d >= 1), 3)
            return f"{value / div:,.{decimals}f}{unit}"
    return f"{value:,.0f}"


class PriceChart(tk.Canvas):
    """Sell and buy price lines, traded volume below on its own scale, and a crosshair with the exact values."""

    LEFT, RIGHT, TOP, BOTTOM, GAP = 58, 12, 26, 20, 22

    def __init__(self, parent: tk.Misc, colors: Dict[str, str]) -> None:
        super().__init__(parent, height=300, width=360, highlightthickness=0, bg=colors.get("tree_bg", "#171a21"))
        self._bg = colors.get("tree_bg", "#171a21")
        self._ink = colors.get("foreground", "#e6ecff")
        self._muted = colors.get("secondary_fg", "#9fb1d6")
        self._points: List[Point] = []
        self._message = "Select an item"
        self._short = False
        self._image: Optional[ImageTk.PhotoImage] = None
        self._redraw_job: Optional[str] = None
        self.bind("<Configure>", self._on_resize)
        self.bind("<Motion>", lambda e: self._hover(e.x))
        self.bind("<Leave>", lambda _e: self.delete("hover"))

    def show_message(self, text: str) -> None:
        self._points, self._message = [], text
        self._draw()

    def show_points(self, points: List[Point], short_range: bool) -> None:
        self._points = points if len(points) > 1 else []
        self._message = "Not enough trades in this period"
        self._short = short_range
        self._draw()

    def _on_resize(self, _event: Any) -> None:
        if self._redraw_job:
            self.after_cancel(self._redraw_job)
        self._redraw_job = self.after(60, self._draw)

    def _x(self, when: float) -> float:
        first, last = self._points[0][0], self._points[-1][0]
        return self.LEFT + (when - first) / max(1, last - first) * (self.winfo_width() - self.LEFT - self.RIGHT)

    def _y(self, price: float) -> float:
        low, high = self._axis[0], self._axis[-1]
        return self._price_bottom - (price - low) / (high - low) * (self._price_bottom - self.TOP)

    def _text(self, x: float, y: float, text: str, anchor: str, color: Optional[str] = None, tag: str = "") -> int:
        return self.create_text(x, y, text=text, anchor=anchor, fill=color or self._muted, font=("Segoe UI", 8), tags=tag)

    def _draw(self) -> None:
        self._redraw_job = None
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 160 or h < 90:
            return  # not on screen yet, or squeezed too small to read
        if not self._points:
            self._text(w / 2, h / 2, self._message, "center")
            return
        prices = [p for point in self._points for p in point[1:3] if p]
        self._axis = axis_steps(min(prices), max(prices))
        volume_bottom = h - self.BOTTOM
        show_volume = h >= 190  # a low chart keeps its room for the prices; hovering still gives the volume
        volume_height = max(28, (volume_bottom - self.TOP) // 6) if show_volume else 0
        self._price_bottom = volume_bottom - (volume_height + self.GAP if show_volume else 4)
        self._volume_bottom = volume_bottom

        image = Image.new("RGB", (w * _SCALE, h * _SCALE), self._bg)
        pen = ImageDraw.Draw(image)
        for value in self._axis:
            y = self._y(value) * _SCALE
            pen.line([(self.LEFT * _SCALE, y), ((w - self.RIGHT) * _SCALE, y)], fill=GRID_COLOR, width=_SCALE)
        top_volume = max(1, max(p[3] for p in self._points))
        bar = max(1.0, min(8.0, (w - self.LEFT - self.RIGHT) / len(self._points) - 1))
        for when, _high, _low, volume in self._points:
            x = min(w - self.RIGHT - bar, max(self.LEFT, self._x(when) - bar / 2))
            top = volume_bottom - volume / top_volume * volume_height
            if volume and show_volume:
                pen.rectangle([x * _SCALE, top * _SCALE, (x + bar) * _SCALE, volume_bottom * _SCALE], fill=VOLUME_COLOR)
        sell_color, buy_color = chart_colours.colour("sell"), chart_colours.colour("buy")
        for side, color in ((1, sell_color), (2, buy_color)):
            line = [(self._x(p[0]) * _SCALE, self._y(p[side]) * _SCALE) for p in self._points if p[side]]
            if len(line) > 1:
                pen.line(line, fill=color, width=2 * _SCALE, joint="curve")
        self._image = ImageTk.PhotoImage(image.resize((w, h), Image.Resampling.BOX), master=self)
        self.create_image(0, 0, image=self._image, anchor="nw")

        step = self._axis[1] - self._axis[0]
        every = max(1, -(-14 * (len(self._axis) - 1) // max(1, int(self._price_bottom - self.TOP))))
        for value in self._axis[::every]:
            self._text(self.LEFT - 6, self._y(value), short_gp(value, step), "e")
        if show_volume:
            self._text(self.LEFT, volume_bottom - volume_height - 9, f"Volume traded, highest {short_gp(top_volume)}", "w")
        x = float(self.LEFT)
        for name, color in (("Sell side (high)", sell_color), ("Buy side (low)", buy_color)):
            self.create_line(x, 11, x + 16, 11, fill=color, width=2)
            label = self._text(x + 21, 11, name, "w", self._ink)
            x = self.bbox(label)[2] + 14
        first, last = self._points[0][0], self._points[-1][0]
        form = "%H:%M" if self._short else "%d %b"
        for i, anchor in ((0, "w"), (1, "center"), (2, "center"), (3, "e")):
            when = first + (last - first) * i / 3
            self._text(self._x(when), h - 8, time.strftime(form, time.localtime(when)), anchor)

    def _hover(self, mouse_x: int) -> None:
        self.delete("hover")
        if not self._points or self._image is None:
            return
        when, high, low, volume = min(self._points, key=lambda p: abs(self._x(p[0]) - mouse_x))
        x = self._x(when)
        self.create_line(x, self.TOP, x, self._volume_bottom, fill=self._muted, tags="hover")
        for price, color in ((high, chart_colours.colour("sell")), (low, chart_colours.colour("buy"))):
            if price:
                y = self._y(price)
                self.create_oval(x - 5, y - 5, x + 5, y + 5, fill=color, outline=self._bg, width=2, tags="hover")
        text = "\n".join((
            time.strftime("%d %b %H:%M", time.localtime(when)),
            f"Sell  {high:,}" if high else "Sell  no trades",
            f"Buy  {low:,}" if low else "Buy  no trades",
            f"Volume  {volume:,}"))
        left = x + 130 < self.winfo_width()
        label = self._text(x + 18 if left else x - 18, self.TOP + 12, text, "nw" if left else "ne", self._ink, "hover")
        x0, y0, x1, y1 = self.bbox(label)
        box = self.create_rectangle(x0 - 8, y0 - 6, x1 + 8, y1 + 6, fill="#1d2230", outline="#3a4a66", tags="hover")
        self.tag_lower(box, label)


class FlipDetails(ttk.Frame):
    """Shows one flip. `load_series(item_id, step, on_done, on_error)` must fetch off the Tk thread."""

    FACTS = ("Buy at", "Sell at", "Profit after tax", "ROI", "Buy limit", "Profit at buy limit",
             "GP for buy limit", "Sell after tax", "Time to sell", "Quality")
    LOW_PANEL = 560
    CHART_DELAY_MS = 150  # holding an arrow key in the table should not load a chart for every row passed

    def __init__(self, parent: tk.Misc, colors: Dict[str, str], load_series: Callable[..., None],
                 actions: List[Tuple[str, Callable[[Dict[str, Any]], None]]]) -> None:
        super().__init__(parent, padding=(12, 4, 4, 4))
        self._load_series = load_series
        self._row: Optional[Dict[str, Any]] = None
        self._world = "main"
        self._chart_job: Optional[str] = None
        self._step = tk.StringVar(self, value="1h")
        ink = colors.get("foreground", "#e6ecff")

        self._name = ttk.Label(self, text="Select an item", foreground=ink, font=("Segoe UI", 14, "bold"))
        self._name.pack(fill="x")
        self._sub = ttk.Label(self, text="Click a row to see its numbers and price history.")
        self._sub.pack(fill="x", pady=(0, 8))
        facts = ttk.Frame(self)
        facts.pack(fill="x")
        self._facts: Dict[str, ttk.Label] = {}
        self._cells: List[ttk.Frame] = []
        for title in self.FACTS:
            cell = ttk.Frame(facts)
            self._cells.append(cell)
            ttk.Label(cell, text=title, font=("Segoe UI", 8)).pack(anchor="w")
            value = ttk.Label(cell, text="-", foreground=ink, font=("Segoe UI", 11, "bold"))
            value.pack(anchor="w")
            self._facts[title] = value
        self._fact_columns = 0
        self._place_facts(2)
        self.bind("<Configure>", lambda e: self._place_facts(3 if e.height < self.LOW_PANEL else 2))
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", pady=(8, 8))
        self._buttons = []
        for i, (text, action) in enumerate(actions):
            button = ttk.Button(buttons, text=text, state="disabled", command=lambda a=action: self._row and a(self._row))
            button.grid(row=i // 2, column=i % 2, sticky="ew", padx=2, pady=2)
            buttons.columnconfigure(i % 2, weight=1, uniform="action")
            self._buttons.append(button)
        ranges = ttk.Frame(self)
        ranges.pack(fill="x")
        for text, step in RANGES:
            ttk.Radiobutton(ranges, text=text, value=step, variable=self._step, command=self._load_chart,
                            style="Toolbutton").pack(side="left", padx=(0, 4))
        self.chart = PriceChart(self, colors)
        self.chart.pack(fill="both", expand=True, pady=(6, 0))

    def _place_facts(self, columns: int) -> None:
        """A low panel shows only the first six facts, three side by side, so that the chart keeps its height."""
        if columns == self._fact_columns:
            return
        self._fact_columns = columns
        for i, cell in enumerate(self._cells):
            if columns == 3 and i >= 6:
                cell.grid_remove()
            else:
                cell.grid(row=i // columns, column=i % columns, sticky="ew", pady=2)
        for i in range(3):
            used = i < columns
            cell.master.columnconfigure(i, weight=int(used), uniform="fact" if used else "")

    @property
    def item_id(self) -> Optional[int]:
        return self._row["id"] if self._row else None

    def show(self, row: Dict[str, Any], world: str) -> None:
        """Fill the panel. The chart is loaded again only for another item or another economy."""
        same = self.item_id == row["id"] and self._world == world
        self._row, self._world = row, world
        limit = max(0, safe_int(row.get("limit")))
        self._name.config(text=row.get("name", "Unknown"))
        self._sub.config(text=f"ID {row['id']}  |  last trade "
                              f"{humanize_time(max(safe_int(row.get('high_time')), safe_int(row.get('low_time'))))}")
        profit = safe_int(row.get("profit_unit"))
        values = (f"{row.get('buy', 0):,}", f"{row.get('sell', 0):,}", f"{profit:,}", f"{row.get('roi_pct', 0):.2f}%",
                  f"{limit:,}", f"{profit * limit:,}", f"{safe_int(row.get('buy')) * limit:,}",
                  f"{safe_int(row.get('net_sell')):,}", str(row.get("sell_time") or "Unknown"),
                  f"{row.get('quality') or '-'} ({safe_int(row.get('quality_score'))})")
        for title, value in zip(self.FACTS, values):
            self._facts[title].config(text=value)
        for button in self._buttons:
            button.config(state="normal")
        if not same:
            if self._chart_job:
                self.after_cancel(self._chart_job)
            self.chart.show_message("Loading price history...")
            self._chart_job = self.after(self.CHART_DELAY_MS, self._load_chart)

    def _load_chart(self) -> None:
        if self._chart_job:
            self.after_cancel(self._chart_job)
        self._chart_job = None
        if not self._row:
            return
        wanted = (self._row["id"], self._step.get(), self._world)

        def _current() -> bool:
            return bool(self.winfo_exists()) and wanted == (self.item_id, self._step.get(), self._world)

        def _done(payload: Any) -> None:
            if _current():
                self.chart.show_points(parse_points(payload), wanted[1] == "5m")

        def _failed(_exc: Exception) -> None:
            if _current():
                self.chart.show_message("Price history unavailable")

        self._load_series(wanted[0], wanted[1], _done, _failed)


def open_item_page(url: str) -> None:
    if url.startswith(("https://", "http://")):
        webbrowser.open(url)
