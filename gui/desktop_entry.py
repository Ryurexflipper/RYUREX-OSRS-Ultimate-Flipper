"""PyInstaller entry point for RyurexFlipperUltimateGUI.exe (also runnable as `python desktop_entry.py`).

`--serve engine|head` runs one local service of a complete edition instead of the desktop app. The Python edition
(Ryurexflipper.bat) runs this file with pythonw.exe.
"""
import multiprocessing
import os
import sys
import traceback


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "--serve":
        import service_runner

        sys.exit(service_runner.main(sys.argv[2:]))
    if os.environ.get("RYUREX_SERVICE_PROCESS"):
        sys.exit(2)  # started by a local service through sys.executable: never open a second desktop app
    try:
        from app.frontend import flipper

        flipper.main()
    except Exception:
        root = os.environ.get("RYUREX_EDITION_ROOT")
        if root and sys.stderr is None:  # Python edition under pythonw.exe: a failed start would leave no trace
            os.makedirs(os.path.join(root, "logs"), exist_ok=True)
            with open(os.path.join(root, "logs", "start-error.log"), "w", encoding="utf-8") as log:
                log.write(traceback.format_exc())
        raise


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
