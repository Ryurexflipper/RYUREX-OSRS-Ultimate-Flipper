"""Shared helpers of the edition builds: which source files go in, and the check for secrets before a folder is shared.

Used by assemble_allinone.py, assemble_python.py and edition_docker.py. Secret values are never printed.
"""
from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]  # the repository
PROJECT = SRC                              # where LICENSE is

# Made on your own PC by building or running the source code, so never part of an edition.
SKIP_DIRS = {
    ".git", ".idea", ".vscode", ".venv", "__pycache__", ".pytest_cache", "node_modules", ".next", "build", "dist", "out",
    "cache", "data", "logs", "item_images", "models",
}
SKIP_PATHS = {"head/auth/remote.json", "head/sync/sync_state.json"}
SKIP_GLOBS = [
    ".env", ".env.*", "*.db", "*.db-*", "*.sqlite", "*.sqlite3", "*.parquet", "*.log", "*.bak*", "*.tmp", "*.pid", "*.pyc",
    "*.pem", "*.key", "*_api_key.txt", "local-dev-key.txt", "api_access_keys.json", "session.json", "*auth_session.json",
    "ryurex_flipper_config.json", "vps_list_sync_base.json", "*.zip", "*.vrm", "test_*.py",
]
MAX_BYTES = 2_000_000


def rel(path: Path) -> str:
    return path.relative_to(SRC).as_posix()


def collect(public: bool = True) -> list[Path]:
    """The source files of this repository, without anything that running it created."""
    out = []
    for root, dirs, files in os.walk(SRC):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not (Path(root) / d).is_symlink())
        for name in sorted(files):
            path = Path(root) / name
            if (path.is_symlink() or rel(path) in SKIP_PATHS or any(fnmatch.fnmatch(name, g) for g in SKIP_GLOBS)
                    or path.stat().st_size > MAX_BYTES):
                continue
            out.append(path)
    return out


def secret_values() -> dict[str, bytes]:
    """Label -> value of the keys in your own .env files, to check that none of them ends up in an edition."""
    found = {}
    for env in (SRC / ".env", SRC / "web" / ".env.local", SRC / "web" / ".env.production"):
        if not env.is_file():
            continue
        for line in env.read_text(encoding="utf-8", errors="ignore").splitlines():
            name, sep, value = line.partition("=")
            value = value.strip().strip("\"'")
            if (sep and not name.lstrip().startswith("#") and re.search(r"key|token|secret|password|webhook", name, re.I)
                    and len(value) >= 12 and not value.startswith(("http://", "https://", "change-me"))):
                found[f"{env.name}:{name.strip()}"] = value.encode("utf-8")
    return found


PATTERNS = {
    "private-key-block": re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "github-token": re.compile(rb"gh[pousr]_[A-Za-z0-9]{30,}"),
    "discord-bot-token": re.compile(rb"[MNO][A-Za-z0-9_-]{23,25}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,}"),
    "discord-webhook": re.compile(rb"discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]+"),
    "aws-key": re.compile(rb"AKIA[0-9A-Z]{16}"),
}


def scan(root: Path, secrets: dict[str, bytes]) -> list[str]:
    """Files below root that hold one of the secrets, or something that looks like one."""
    hits = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        data = path.read_bytes()
        name = path.relative_to(root).as_posix()
        hits += [f"{name}: contains secret value from {label}" for label, value in secrets.items() if value in data]
        hits += [f"{name}: matches {label}" for label, pattern in PATTERNS.items() if pattern.search(data)]
    return hits
