"""The Docker container of a Ryurexflipper edition: build its image, start it and stop it. No GUI code.

Everything is done with the edition's own docker/docker-compose.yml, whose project name is unique per edition. No other
container, image or volume is started, changed or removed. That file and the Dockerfile come from release/docker-edition.
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
from typing import Any, Callable, List, NamedTuple, Optional, Tuple

try:
    from app import local_stack
except ImportError:  # flat layout (the frozen app puts the app folder on the path)
    import local_stack  # type: ignore

PROJECT_LABEL = "com.docker.compose.project"
BUILD_LABEL = local_stack.EDITION_LABEL
CONTEXT = ("docker", "services/gui", "services/head", "services/web")  # what Dockerfile.dockerignore lets through
_SKIP_DIRS = {"__pycache__", "data", "config", "cache", "logs"}
_STEP = re.compile(r"^#\d+ \[stage-1 +(\d+)/(\d+)\]")  # the last stage; the short website stage runs beside it


class Mine(NamedTuple):
    running: bool
    build: str  # build id of the program files in its image


def compose_file(root: Optional[str]) -> Optional[str]:
    """The edition's compose file, or None when this copy has no Docker files (development, the one-file .exe)."""
    path = os.path.join(root, "docker", "docker-compose.yml") if root else ""
    return path if path and os.path.isfile(path) else None


def _setting(root: str, pattern: str) -> str:
    with open(os.path.join(root, "docker", "docker-compose.yml"), encoding="utf-8") as fh:
        found = re.search(pattern, fh.read(), re.M)
    if not found:
        raise ValueError("docker/docker-compose.yml is damaged")
    return found.group(1)


def project(root: str) -> str:
    return _setting(root, r"^name:\s*([\w-]+)\s*$")


def image(root: str) -> str:
    return _setting(root, r"^\s+image:\s*(\S+)\s*$")


def build_id(root: str) -> str:
    """Changes when a program file that goes into the image changes, so an image from an older version is rebuilt."""
    digest = hashlib.sha256()
    for part in CONTEXT:
        top = os.path.join(root, *part.split("/"))
        for folder, dirs, files in os.walk(top):
            inside_program = os.path.relpath(folder, top).count(os.sep) > 0
            dirs[:] = sorted(d for d in dirs if d != "__pycache__" and (inside_program or d not in _SKIP_DIRS))
            for name in sorted(files):
                path = os.path.join(folder, name)
                digest.update(os.path.relpath(path, root).replace(os.sep, "/").encode("utf-8") + b"\0")
                with open(path, "rb") as fh:
                    digest.update(hashlib.sha256(fh.read()).digest())
    return digest.hexdigest()[:16]


def write_env(root: str, config_dir: str) -> None:
    """The service key for the container, in a file that compose reads. It is not part of the image or of a command."""
    key = local_stack.service_key(config_dir)
    os.makedirs(config_dir, exist_ok=True)
    with open(os.path.join(config_dir, "docker.env"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(f"RYUREX_API_KEYS={key}\nENGINE_INTERNAL_API_KEY={key}\n")


def find(cli: str, root: str) -> Optional[Mine]:
    """This edition's own container, or None."""
    filters = ["--filter", f"label={PROJECT_LABEL}={project(root)}",
               "--filter", f"label={local_stack.SERVICE_LABEL}={local_stack.SERVICE_NAME}"]
    ok, out, _ = local_stack.run_docker(
        cli, ["ps", "-a", *filters, "--format", '{{.State}}\t{{.Label "' + BUILD_LABEL + '"}}'])
    if not ok or not out:
        return None
    state, _, build = out.splitlines()[0].partition("\t")
    return Mine(state == "running", build.strip())


def image_build(cli: str, root: str) -> str:
    """Build id of the image on this PC, "" when there is none."""
    ok, out, _ = local_stack.run_docker(
        cli, ["image", "inspect", image(root), "--format", '{{index .Config.Labels "' + BUILD_LABEL + '"}}'])
    return out if ok else ""


def owner_of_port(cli: str, port: int) -> str:
    """Name of the running container that has this port on this PC, "" when it is no container."""
    ok, out, _ = local_stack.run_docker(cli, ["ps", "--filter", f"publish={port}", "--format", "{{.Names}}"])
    return out.splitlines()[0] if ok and out else ""


def _compose(cli: str, root: str, args: List[str]) -> List[str]:
    return [cli, "compose", "-f", compose_file(root) or "", "-p", project(root), *args]


def step_text(line: str) -> str:
    """Progress for the button from one line of `docker compose build --progress plain`, "" when it has none."""
    found = _STEP.match(line)
    return f"Building {found.group(1)}/{found.group(2)}..." if found else ""


def build(cli: str, root: str, log_path: str, wanted: str, started: Callable[[Any], Any],
          on_status: Callable[[str], None]) -> bool:
    """Build the image; the output goes to ``log_path``. ``started(process)`` lets the app end it when it closes."""
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    with open(log_path, "w", encoding="utf-8", errors="replace") as log:
        proc = subprocess.Popen(
            _compose(cli, root, ["--progress", "plain", "build"]), env={**os.environ, "RYUREX_BUILD_ID": wanted},
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        started(proc)
        for line in proc.stdout or ():
            log.write(line)
            text = step_text(line)
            if text:
                on_status(text)
        return proc.wait() == 0


def image_id(cli: str, root: str) -> str:
    ok, out, _ = local_stack.run_docker(cli, ["image", "inspect", image(root), "--format", "{{.Id}}"])
    return out if ok else ""


def remove_old_image(cli: str, root: str, old: str) -> None:
    """Free the disk space of the image an update replaced. Docker refuses when anything still uses it."""
    if old and old != image_id(cli, root):
        local_stack.run_docker(cli, ["image", "rm", old], timeout=60.0)


def start(cli: str, root: str) -> Tuple[bool, str]:
    """Create or start the container. An existing one is replaced when the image or the key changed; the volume with
    its data stays."""
    ok, _, err = local_stack.run_docker(cli, _compose(cli, root, ["up", "-d", "--no-build"])[1:], timeout=120.0)
    return ok, err


def stop(cli: str, root: str) -> Tuple[bool, str]:
    ok, _, err = local_stack.run_docker(cli, _compose(cli, root, ["stop"])[1:], timeout=60.0)
    return ok, err
