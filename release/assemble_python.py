#!/usr/bin/env python3
"""Make the Python edition: a folder that runs with Python 3.12, then check it before it can be shared.

    python release/assemble_python.py --app <new folder> --web-build <folder> --node-exe <node.exe>
    python release/assemble_python.py --app <new folder> --no-website

Called by scripts/build-python-edition.ps1 with the Python of the build venv (THIRD-PARTY.txt lists its packages).
Writes only below --app. Exit code 2 means a check failed and the folder must not be shared.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assemble_allinone as allinone  # noqa: E402
import build_repos  # noqa: E402
import edition_docker  # noqa: E402

TEMPLATES = Path(__file__).resolve().parent / "python-edition"
# The desktop app's start files. They are outside app/, so allinone.service_files() does not list them.
ENTRY_FILES = ("gui/desktop_entry.py", "gui/service_runner.py")
ENTRY_MODULES = allinone.ENTRY_MODULES + ("desktop_entry", "service_runner", "app.frontend.flipper")


def requirements(source: Path) -> list[str]:
    """The pinned packages of a requirements file and the files it includes, without the build tool of the exe."""
    out: list[str] = []
    for line in source.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("-r "):
            out += requirements(source.parent / line[3:].strip())
        elif line and not line.startswith(("#", "pyinstaller")):
            out.append(line)
    return out


def third_party(web: Path) -> str:
    """The list of the exe edition, worded for a folder that downloads its Python packages."""
    text = allinone.third_party(web)
    text = text.replace("PyInstaller start program (GPL-2.0-or-later with Bootloader-exception)\n", "")
    text = text.replace("(PSF-2.0), with Tcl/Tk (TCL license)", "(PSF-2.0) with Tcl/Tk, installed on this PC")
    return text.replace("\nPython packages\n", "\nPython packages (downloaded into .venv at the first start)\n")


def write_text(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\r\n")  # cmd.exe needs Windows line ends


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", type=Path, required=True, help="folder to make; it must be new or empty")
    allinone.add_website_options(ap)
    args = ap.parse_args(argv)
    allinone.check_website_options(ap, args)
    app = args.app.resolve()
    services = app / "services"
    if app.exists() and any(app.iterdir()):
        raise SystemExit(f"{app} is not empty: build into a new folder")

    files = allinone.service_files() + [allinone.SRC / name for name in ENTRY_FILES]
    allinone.copy_services(files, services)
    allinone.add_website(args, services)
    shutil.copy2(build_repos.PROJECT / "LICENSE", app / "LICENSE")
    write_text(app / "THIRD-PARTY.txt", third_party(services / "web"))
    for name in ("Ryurexflipper.bat", "README.txt"):
        write_text(app / name, (TEMPLATES / name).read_text(encoding="utf-8"))
    packages = requirements(allinone.SRC / "gui" / "requirements-allinone.txt")
    write_text(app / "requirements.txt", "\n".join(packages) + "\n")
    edition_docker.copy_docker(app, web_source=args.no_website)

    missing, checked = allinone.missing_modules(services, entries=ENTRY_MODULES)
    print(f"services: {len(files)} program files, {checked} of them reached by imports")
    problems = [f"missing module: {m}" for m in missing]
    problems += [f"private file or folder: {p}" for p in allinone.private_files(app)]
    for hit in build_repos.scan(app, build_repos.secret_values()):
        if allinone.is_library_noise(hit):
            print("  note: random match inside an unchanged library file:", hit)
        else:
            problems.append(f"secret scan: {hit}")
    for problem in problems:
        print("  PROBLEM", problem)
    print(f"checks: {len(problems)} problems")
    return 2 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
