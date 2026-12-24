"""Runs one local service of a complete edition: `RyurexFlipperUltimateGUI.exe --serve engine|head`, or in the
Python edition `python desktop_entry.py --serve engine|head` with RYUREX_EDITION_ROOT set.

Its data (settings, databases, cache) is the desktop app's own, next to the exe: see RYUREX_APP_DATA_ROOT in
app/backend/runtime_paths.py. The services folder holds program files only.

The service code is NOT taken from the exe. It is loaded from the plain files in <exe folder>/services, so every path
the engine and the head derive from __file__ is real. PyInstaller serves its archive only through the
sys.path entry of the _internal folder, so a folder placed before that entry wins; _check_loose() verifies it. This
file is a top-level module on purpose: importing anything from `app` first would bind `app` to the archived copy.
"""
from __future__ import annotations

import importlib
import io
import logging
import os
import sys
import threading
import traceback
from typing import List

HOST = "127.0.0.1"
MAX_LOG_BYTES = 5_000_000
# name: (folder on sys.path, working folder, module with the FastAPI `app`, port); folders are below services
SERVICES = {
    "engine": ("gui", "gui", "app.backend.srv.headless_api_backend", 3420),
    "head": ("", "", "head.api.app", 3069),
}


class SizedLog(io.TextIOBase):
    """Text log for a program without a console. Above the size limit the file moves to <name>.old."""

    def __init__(self, path: str, max_bytes: int = MAX_LOG_BYTES) -> None:
        self._path = path
        self._max = max_bytes
        self._lock = threading.RLock()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._open()

    def _open(self) -> None:
        self._file = open(self._path, "a", encoding="utf-8", errors="replace", buffering=1)
        self._size = os.path.getsize(self._path)

    def writable(self) -> bool:
        return True

    def write(self, text: str) -> int:
        with self._lock:
            if self._size > self._max:
                self._file.close()
                try:
                    os.replace(self._path, self._path + ".old")
                except OSError:  # the file is open in another program: start it again instead
                    open(self._path, "w").close()
                self._open()
            self._size += len(text)
            return self._file.write(text)

    def flush(self) -> None:
        with self._lock:
            if not self._file.closed:
                self._file.flush()


def _check_loose(module, services_dir: str) -> None:
    path = os.path.abspath(module.__file__ or "")
    if os.path.commonpath([path, services_dir]) != services_dir:
        raise RuntimeError(f"{module.__name__} was not loaded from the services folder")


def main(args: List[str]) -> int:
    name = args[0] if args else ""
    if name not in SERVICES:
        return 2
    # The folder of the edition: of the exe, or the one the Python edition names. Read here, not with
    # runtime_paths.edition_root(): see above about importing `app`.
    named = "" if getattr(sys, "frozen", False) else os.environ.get("RYUREX_EDITION_ROOT", "").strip()
    exe_dir = os.path.abspath(named or os.path.dirname(os.path.abspath(sys.executable)))
    services_dir = os.path.join(exe_dir, "services")
    path_dir, work_dir, module_name, port = SERVICES[name]
    log = SizedLog(os.path.join(os.environ.get("RYUREX_LOG_DIR") or os.path.join(exe_dir, "logs"), f"local-{name}.log"))
    sys.stdout = sys.stderr = log
    logging.basicConfig(level=logging.INFO, stream=log, format="%(asctime)s - %(name)s - %(message)s")
    try:
        sys.ryurex_service = name  # see app/backend/runtime_paths.py
        os.environ.setdefault("RYUREX_APP_DATA_ROOT", exe_dir)
        sys.dont_write_bytecode = False  # PyInstaller turns this off; cached bytecode makes the next start faster
        sys.path.insert(0, os.path.normpath(os.path.join(services_dir, path_dir)))
        os.chdir(os.path.join(services_dir, work_dir))
        import uvicorn

        module = importlib.import_module(module_name)
        _check_loose(module, services_dir)
        uvicorn.run(module.app, host=HOST, port=port, workers=1, log_config=None, access_log=False)
        return 0
    except Exception:
        log.write(traceback.format_exc())
        return 1
    finally:
        log.flush()
