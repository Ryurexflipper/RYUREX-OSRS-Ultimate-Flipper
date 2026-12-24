"""Where files live when the desktop app runs as a PyInstaller exe.

Not frozen (python flipper.py): every helper returns the default it is given, so behaviour is unchanged.
Frozen: writable data (data/, config/, cache/, logs/) goes next to the exe, read-only bundled files come from the
temporary unpack folder (sys._MEIPASS).
Local services of the all-in-one version (service_runner.py) run inside the exe but from loose files, so they count as
not frozen. RYUREX_APP_DATA_ROOT then names the app's own folder, so app and services share one set of data files.
Without that setting (source runs, Docker, the server) nothing changes.
The Python edition is a complete folder that is not frozen: Ryurexflipper.bat names it in RYUREX_EDITION_ROOT, and
it then counts as the folder for data, like the folder of the exe.
"""
from __future__ import annotations

import os
import sys

DATA_ROOT_ENV = "RYUREX_APP_DATA_ROOT"
EDITION_ROOT_ENV = "RYUREX_EDITION_ROOT"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False)) and not getattr(sys, "ryurex_service", False)


def edition_root():
    """Folder of a complete edition: the folder of the exe when frozen (also in its local services), else the folder
    in RYUREX_EDITION_ROOT (Python edition). None in development, Docker and on the server."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    root = os.environ.get(EDITION_ROOT_ENV, "").strip()
    return os.path.abspath(root) if root else None


def writable_root(default):
    """Folder for data the app writes, never for code or assets. Next to the exe when frozen, else the folder in
    RYUREX_APP_DATA_ROOT when that is set, else the folder of the Python edition, else `default` (str or Path)."""
    if is_frozen():
        return type(default)(os.path.dirname(os.path.abspath(sys.executable)))
    shared = os.environ.get(DATA_ROOT_ENV, "").strip()
    if shared:
        return type(default)(shared)
    root = edition_root()
    if root and not getattr(sys, "frozen", False):
        return type(default)(root)
    return default


def bundle_root(default):
    """Folder holding files bundled read-only into the exe. `default` when not frozen."""
    if is_frozen():
        return type(default)(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable))))
    return default
