# -*- mode: python ; coding: utf-8 -*-
# Build: scripts\build-allinone.ps1 (run from gui/). Output: <distpath>\Ryurexflipper\ (one folder, no console).
# The exe is the desktop app and, with --serve, also the runtime of the local engine and head. Their code is loaded
# from the plain files in <folder>\services (release/assemble_allinone.py); here it is only analysed, so that the
# packages and standard library modules it needs get bundled.
import os
from PyInstaller.utils.hooks import collect_submodules

HERE = os.path.abspath(SPECPATH)  # gui/
APP = os.path.join(HERE, "app")
V3 = os.path.dirname(HERE)

# Desktop app.
_SKIP = {"__init__", "discord_bot", "headless_api_backend", "headless_api_frontend"}


def _mods(folder):
    return [f[:-3] for f in os.listdir(os.path.join(APP, folder)) if f.endswith(".py") and f[:-3] not in _SKIP]


hidden = ["app", "app.auth_presence", "auth_presence", "app.backend.srv.atomic_io", "app.backend.srv.key_hash",
          "app.backend.srv"]
for _m in _mods("backend"):
    hidden += ["app.backend." + _m, _m]
for _m in _mods("frontend"):
    hidden += ["app.frontend." + _m, _m]

# Local services: the two entry modules, and what uvicorn and anyio load by name.
hidden += ["service_runner", "app.backend.srv.headless_api_backend", "head.api.app", "anyio._backends._asyncio"]
hidden += collect_submodules("uvicorn") + collect_submodules("websockets")

assets = os.path.join(APP, "assets")
datas = [
    (os.path.join(assets, "favicon.ico"), "assets"),
    (os.path.join(assets, "icon-192.png"), "assets"),
]

a = Analysis(
    [os.path.join(HERE, "desktop_entry.py")],
    pathex=[HERE, APP, os.path.join(APP, "backend"), os.path.join(APP, "frontend"), V3],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["discord", "docker", "httpx", "psutil", "joblib", "pytest", "IPython", "matplotlib", "PyQt5", "PyQt6",
              "PySide6"],
    noarchive=False,
    optimize=0,
)

# Service-only code stays out of the archive, so a file missing from services\ fails loudly instead of being replaced.
_GUI_SRV = {"app.backend.srv", "app.backend.srv.atomic_io", "app.backend.srv.key_hash"}
a.pure = [e for e in a.pure if not (e[0].split(".")[0] == "head"
                                    or (e[0].startswith("app.backend.srv.") and e[0] not in _GUI_SRV))]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="RyurexFlipperUltimateGUI",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[os.path.join(assets, "ryurex_mascot.ico")],
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Ryurexflipper")
