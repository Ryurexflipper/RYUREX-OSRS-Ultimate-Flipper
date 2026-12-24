"""At app start: ask GitHub once for a newer release, and show a bar with a link when there is one.

It never downloads or installs anything. No answer, an error or an up-to-date app shows nothing.
"""
from __future__ import annotations

import threading
import tkinter as tk
import webbrowser
from tkinter import ttk
from typing import Any, Callable, Dict, Optional

try:
    from app import version_check
except Exception:  # flat import layout
    import version_check  # type: ignore

CONFIG_KEY = "update_check_on_start"
START_DELAY_MS = 4000  # let the window and first prices load first
POLL_MS = 250


def enabled(config: Dict[str, Any]) -> bool:
    return bool(config.get(CONFIG_KEY, True))


def show_notice(root: Any, message: str, before: Optional[Any] = None) -> Any:
    """A bar above the bottom buttons; `before` is the packed widget it goes under."""
    bar = tk.Frame(root, bg="#3a2f0b")
    tk.Label(bar, text=message, bg="#3a2f0b", fg="#ffe485", font=("Segoe UI", 9, "bold")).pack(side="left", padx=10, pady=3)
    ttk.Button(bar, text="Hide", command=bar.destroy).pack(side="right", padx=(4, 10), pady=3)
    ttk.Button(bar, text="Open releases page", command=lambda: webbrowser.open(version_check.RELEASES_URL)).pack(side="right", pady=3)
    place: Dict[str, Any] = {"before": before} if before is not None else {}
    bar.pack(side="bottom", fill="x", padx=10, pady=(0, 2), **place)
    return bar


def schedule(root: Any, get_config: Callable[[], Dict[str, Any]], before: Optional[Any] = None,
             check: Callable[[], Any] = version_check.check_for_update, delay_ms: int = START_DELAY_MS) -> None:
    """Check once in the background. Tk is only touched on the main thread."""
    results: list = []

    def show() -> None:
        if not results:
            root.after(POLL_MS, show)
        elif results[0] is not None and results[0].newer:
            show_notice(root, results[0].message, before)

    def work() -> None:
        try:
            results.append(check())
        except Exception:
            results.append(None)

    def start() -> None:
        if enabled(get_config()):  # read now: saving settings replaces the config object
            threading.Thread(target=work, daemon=True).start()
            root.after(POLL_MS, show)

    root.after(delay_ms, start)
