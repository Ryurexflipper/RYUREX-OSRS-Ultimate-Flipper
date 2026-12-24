#!/usr/bin/env python3
"""Add the local services to the one-folder desktop build, then check the whole folder before it can be shared.

    python release/assemble_allinone.py --app <build folder> --web-build <folder> --node-exe <node.exe>
    python release/assemble_allinone.py --app <build folder> --no-website

Called by scripts/build-allinone.ps1 with the Python of the build venv (THIRD-PARTY.txt lists its packages). Writes only
below --app. Exit code 2 means a check failed and the folder must not be shared. Secret values are never printed.
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import importlib.metadata as metadata
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_repos  # noqa: E402
import edition_docker  # noqa: E402

SRC = build_repos.SRC
ENTRY_MODULES = ("app.backend.srv.headless_api_backend", "head.api.app")
# Folders the engine puts on sys.path, relative to services/ (or to the source folder, which has the same layout).
MODULE_ROOTS = ("", "gui", "gui/app", "gui/app/backend", "gui/app/backend/srv", "gui/app/frontend")
WEB_SKIP = (".env*", "*.vrm", "PLACE_VRM_HERE.txt")
PUBLIC_SKIP = {"docs", "models", "robots.txt"}  # only for the public site; the footer links to the guides there
BUILD_ONLY = {"pip", "setuptools", "wheel", "pyinstaller", "pyinstaller-hooks-contrib", "altgraph", "pefile",
              "pywin32-ctypes"}
# Created on the user's PC, so never part of a release. Files anywhere; folders only where our own code writes.
PRIVATE_FILES = (".env", ".env.*", "*.db", "*.db-wal", "*.db-shm", "*.sqlite", "*.sqlite3", "*.log", "*.log.old",
                 "*.key", "*_api_key.txt", "docker.env", "local-service-key.txt", "local-dev-key.txt", "api_access_keys.json",
                 "session.json", "*auth_session.json", "remote.json", "sync_state.json", "ryurex_flipper_config.json",
                 "vps_list_sync_base.json")
PRIVATE_DIRS = tuple(f"{base}{name}" for base in ("", "services/gui/", "services/gui/app/", "services/head/")
                     for name in ("data", "config", "cache", "logs")) + ("services/web/.next/cache",)


def service_files() -> list[Path]:
    """Engine and head files that pass the public release filter, without settings and documents."""
    out = []
    for path in build_repos.collect(public=True):
        r = build_repos.rel(path)
        if r.startswith(("gui/app/", "head/")) and "/config/" not in r and path.suffix not in {".md", ".txt"}:
            if r.startswith("gui/app/assets/") and path.suffix == ".svg":
                continue  # the pages fall back to the .png and .ico icons
            out.append(path)
    return out


def copy_services(files: list[Path], services: Path) -> None:
    for path in files:
        target = services / build_repos.rel(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)


def _find_module(root: Path, name: str) -> Path | None:
    for base in MODULE_ROOTS:
        stem = root / base / name.replace(".", "/")
        for path in (stem.with_name(stem.name + ".py"), stem / "__init__.py"):
            if path.is_file():
                return path
    return None


def _imports(path: Path, root: Path):
    """Every module name a file may import, lazy imports and import_module("x") included, as (name, line)."""
    package = list(path.relative_to(root).with_suffix("").parts)
    if package[0] == "gui":
        package = package[1:]
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name, node.lineno
        elif isinstance(node, ast.ImportFrom):
            base = ".".join(package[:-node.level]) if node.level else ""
            module = ".".join(part for part in (base, node.module or "") if part)
            yield module, node.lineno
            for alias in node.names:  # `from package import module`
                yield f"{module}.{alias.name}", node.lineno
        elif isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "import_module" and node.args:
            if isinstance(node.args[0], ast.Constant):
                yield str(node.args[0].value), node.lineno


def missing_modules(services: Path, source: Path = SRC, entries=ENTRY_MODULES) -> tuple[list[str], int]:
    """Our own modules that the shipped engine or head imports but the folder lacks. Also returns files checked."""
    missing: list[str] = []
    seen: set[Path] = set()
    todo = []
    for name in entries:
        path = _find_module(services, name)
        if path is None:
            missing.append(f"entry module {name}")
        else:
            todo.append(path)
    while todo:
        path = todo.pop()
        if path in seen:
            continue
        seen.add(path)
        for name, line in _imports(path, services):
            found = _find_module(services, name)
            if found:
                todo.append(found)
            elif _find_module(source, name):
                missing.append(f"{path.relative_to(services).as_posix()}:{line} imports {name}")
    return sorted(set(missing)), len(seen)


def copy_web(web_build: Path, services: Path) -> None:
    standalone = web_build / ".next" / "standalone"
    for needed in (standalone / "server.js", standalone / ".next" / "BUILD_ID", web_build / ".next" / "static",
                   web_build / "public"):
        if not needed.exists():
            raise SystemExit(f"website build is incomplete, missing: {needed}")
    # The proxy addresses are fixed when the website is built: a build made for the public site must not ship here.
    routes = (standalone / ".next" / "routes-manifest.json").read_text(encoding="utf-8")
    for url in ("http://127.0.0.1:3420/", "http://127.0.0.1:3069/"):
        if url not in routes:
            raise SystemExit(f"website build does not point to {url}: build it with ENGINE_INTERNAL_URL and "
                             "HEAD_INTERNAL_URL set to the addresses on this PC")
    public = web_build / "public"
    icons = public / "icons"
    skip = shutil.ignore_patterns(*WEB_SKIP)

    def skip_public(folder: str, names: list[str]) -> set[str]:
        ignored = set(skip(folder, names))
        if Path(folder) == public:
            ignored |= PUBLIC_SKIP & set(names)
        if Path(folder) == icons:
            ignored.add("item")  # bulk game icons: not published, the website downloads them when needed
        return ignored

    def skip_standalone(folder: str, names: list[str]) -> set[str]:
        ignored = set(skip(folder, names))
        if Path(folder) == standalone:
            ignored.add("public")  # copied below from the full folder
        if Path(folder) == standalone / ".next":
            ignored.add("cache")
        return ignored

    web = services / "web"
    shutil.copytree(standalone, web, ignore=skip_standalone)
    shutil.copytree(web_build / ".next" / "static", web / ".next" / "static", dirs_exist_ok=True)
    shutil.copytree(public, web / "public", ignore=skip_public)


def copy_web_source(services: Path) -> None:
    """Without a website build: the source, so that Docker can still build the website. Nothing runs it on Windows."""
    copy_services([path for path in build_repos.collect(public=True) if build_repos.rel(path).startswith("web/")
                   and not any(fnmatch.fnmatch(path.name, pattern) for pattern in WEB_SKIP)], services)


def add_website_options(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--web-build", type=Path)
    ap.add_argument("--node-exe", type=Path)
    ap.add_argument("--no-website", action="store_true", help="only the website source, for Docker; needs no build")


def add_website(args: argparse.Namespace, services: Path) -> None:
    if args.no_website:
        copy_web_source(services)
        return
    copy_web(args.web_build.resolve(), services)
    copy_node(args.node_exe.resolve(), services)


def check_website_options(ap: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    if not args.no_website and not (args.web_build and args.node_exe):
        ap.error("--web-build and --node-exe are needed, or use --no-website")


def copy_node(node_exe: Path, services: Path) -> None:
    licence = node_exe.parent / "LICENSE"
    if not node_exe.is_file() or not licence.is_file():
        raise SystemExit(f"node.exe and the LICENSE file from the same Node.js download are both needed: {node_exe.parent}")
    target = services / "node"
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(node_exe, target / "node.exe")
    shutil.copy2(licence, target / "LICENSE")


def _licence(meta) -> str:
    text = str(meta.get("License-Expression") or "").strip()
    if not text:
        names = [c.rsplit("::", 1)[-1].strip() for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
        text = ", ".join(n for n in names if n != "OSI Approved")
    if not text:
        text = (str(meta.get("License") or "").strip().splitlines() or [""])[0][:80]
    return text or "see the package"


def third_party(web: Path) -> str:
    lines = ["Third-party software in this folder. Ryurexflipper itself: AGPL-3.0-or-later, see LICENSE.", "",
             f"Python {sys.version.split()[0]} (PSF-2.0), with Tcl/Tk (TCL license)",
             "PyInstaller start program (GPL-2.0-or-later with Bootloader-exception)",
             "Node.js: see services/node/LICENSE", "", "Python packages", ""]
    if not (web.parent / "node").is_dir():  # built with --no-website
        lines.remove("Node.js: see services/node/LICENSE")
    rows = {}
    for dist in metadata.distributions():
        name = str(dist.metadata["Name"])
        if name.lower().replace("_", "-") not in BUILD_ONLY:
            rows[name.lower()] = f"{name} {dist.version} ({_licence(dist.metadata)})"
    lines += [rows[key] for key in sorted(rows)]
    lines += ["", "Website packages", ""]
    packages: dict[str, str] = {}
    for manifest in (web / "node_modules").rglob("package.json"):
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if data.get("name") and data.get("version"):
            packages[data["name"]] = f"{data['name']} {data['version']} ({data.get('license') or 'see the package'})"
    try:  # built into the website's own files, so not in node_modules
        direct = json.loads((web / "package.json").read_text(encoding="utf-8")).get("dependencies") or {}
    except (OSError, ValueError):
        direct = {}
    for name, version in direct.items():
        packages.setdefault(name, f"{name} {version} (see the package)")
    lines += [packages[key] for key in sorted(packages)]
    return "\n".join(lines) + "\n"


def private_files(app: Path) -> list[str]:
    found = [name for name in PRIVATE_DIRS if (app / name).exists()]
    for path in app.rglob("*"):
        if path.is_file() and any(fnmatch.fnmatch(path.name.lower(), pattern) for pattern in PRIVATE_FILES):
            found.append(path.relative_to(app).as_posix())
    return sorted(found)


def is_library_noise(hit: str) -> bool:
    """The scan's token patterns match random bytes in big compiled libraries (arrow.dll, node.exe). Only those are
    excused; one of our own secret values is a problem in every file."""
    path, _, what = hit.rpartition(": ")
    return (what.startswith("matches ") and path.startswith(("_internal/", "services/node/"))
            and path.endswith((".dll", ".pyd", ".exe")))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", type=Path, required=True, help="folder made by RyurexFlipperAllInOne.spec")
    add_website_options(ap)
    args = ap.parse_args(argv)
    check_website_options(ap, args)
    app = args.app.resolve()
    services = app / "services"
    if not (app / "RyurexFlipperUltimateGUI.exe").is_file():
        raise SystemExit(f"no desktop build in {app}")
    if services.exists():
        raise SystemExit(f"{services} already exists: build into a clean folder")

    files = service_files()
    copy_services(files, services)
    add_website(args, services)
    edition_docker.copy_docker(app, web_source=args.no_website)
    shutil.copy2(build_repos.PROJECT / "LICENSE", app / "LICENSE")
    (app / "THIRD-PARTY.txt").write_text(third_party(services / "web"), encoding="utf-8", newline="\r\n")

    missing, checked = missing_modules(services)
    print(f"services: {len(files)} engine and head files, {checked} of them reached by imports")
    problems = [f"missing module: {m}" for m in missing]
    problems += [f"private file or folder: {p}" for p in private_files(app)]
    for hit in build_repos.scan(app, build_repos.secret_values()):
        if is_library_noise(hit):
            print("  note: random match inside an unchanged library file:", hit)
        else:
            problems.append(f"secret scan: {hit}")
    for problem in problems:
        print("  PROBLEM", problem)
    print(f"checks: {len(problems)} problems")
    return 2 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
