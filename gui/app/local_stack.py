"""Local Dashboard helpers: included services, how to start and stop them, and how to reach a Docker install (no Tk)."""
from __future__ import annotations

import ctypes
import json
import logging
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
from typing import Any, Dict, IO, List, NamedTuple, Optional, Set, Tuple

try:
    from app.backend.runtime_paths import EDITION_ROOT_ENV, edition_root
except ImportError:
    from runtime_paths import EDITION_ROOT_ENV, edition_root

SITE_URL = "https://ryurexflipper.bond/"
RUN_IT_YOURSELF_URL = "https://github.com/Ryurexflipper/RYUREX-OSRS-Ultimate-Flipper#run-it-yourself"
IMAGE = "ryurexflipper:local"
SERVICE_LABEL = "com.docker.compose.service"
SERVICE_NAME = "ryurex"
EDITION_LABEL = "bond.ryurexflipper.build"
WEB_PORT_KEY = "3670/tcp"
ALL_SERVICES = frozenset({"engine", "head", "web"})
PORTS = {"engine": 3420, "head": 3069, "web": 3670}

# Files of the all-in-one version, relative to the folder of the .exe. All of them must exist for a service to count.
BUNDLED_FILES = {
    "engine": ("services/gui/app/backend/srv/headless_api_backend.py",),
    "head": ("services/head/api/app.py",),
    "web": ("services/web/server.js", "services/web/.next/BUILD_ID", "services/web/.next/static",
            "services/node/node.exe"),
}
KEY_FILE = "local-service-key.txt"
_KEY_FORMAT = re.compile(r"[0-9a-f]{64}")
MAX_LOG_BYTES = 5_000_000

# Settings of the desktop app (or of a .env file it loaded) that must not reach the bundled services: they could
# change ports and addresses, or hand over the user's own keys.
_ENV_DROP_PREFIXES = ("RYUREX_", "USER_", "REMOTE_", "DISCORD_", "VPS_", "ENGINE_", "HEAD_", "NEXT_", "UVICORN_",
                      "PYTHON", "PT_")
_ENV_DROP_NAMES = {"PORT", "HOSTNAME", "NODE_ENV", "NODE_OPTIONS", "NODE_PATH", "ICON_CACHE_DIR", "WEB_CONCURRENCY",
                   "FORWARDED_ALLOW_IPS"}
_ENV_SECRET = re.compile(r"KEY|TOKEN|SECRET|PASSW|WEBHOOK")

_log = logging.getLogger("RYUREX")


class Container(NamedTuple):
    container_id: str
    running: bool
    web_port: Optional[int]  # None until Docker has assigned a random host port


def included_services(base_dir: str, v3_root: str, frozen: bool) -> Set[str]:
    """Local services whose files ship with this copy. The one-file .exe has none, the all-in-one version and the
    Python edition have all."""
    if frozen or edition_root():
        return {name for name, files in BUNDLED_FILES.items()
                if all(os.path.exists(os.path.join(base_dir, *path.split("/"))) for path in files)}
    files = {
        "engine": os.path.join(base_dir, "app", "backend", "srv", "headless_api_backend.py"),
        "head": os.path.join(v3_root, "head", "api", "app.py"),
        "web": os.path.join(v3_root, "web", "package.json"),
    }
    return {name for name, path in files.items() if os.path.isfile(path)}


def decide_step(web_up: bool, has_docker: bool, daemon_up: bool, has_container: bool, included: bool,
                container_running: bool = True) -> str:
    """What the Local Dashboard button does next; the first match wins."""
    if web_up:
        return "open"
    if daemon_up and has_container:
        return "container" if container_running or not included else "ask_start_container"
    if has_docker and not daemon_up:
        return "ask_start_docker"
    return "source" if included else "not_included"


def service_key(config_dir: str) -> str:
    """The key the bundled website uses to talk to the bundled engine. Made at first use, never logged."""
    path = os.path.join(config_dir, KEY_FILE)
    try:
        with open(path, encoding="utf-8") as fh:
            key = fh.read().strip()
        if _KEY_FORMAT.fullmatch(key):
            return key
    except (FileNotFoundError, UnicodeDecodeError):
        pass
    key = secrets.token_hex(32)
    os.makedirs(config_dir, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(key + "\n")
    return key


def service_env(name: str, base_dir: str, config_dir: str, logs_dir: str) -> Dict[str, str]:
    """Environment for one bundled service: the system's variables plus only what that service needs."""
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(_ENV_DROP_PREFIXES)
           and k.upper() not in _ENV_DROP_NAMES and not _ENV_SECRET.search(k.upper())}
    if name == "web":
        env.update(
            PORT=str(PORTS["web"]),
            HOSTNAME="127.0.0.1",
            NODE_ENV="production",
            NEXT_TELEMETRY_DISABLED="1",
            ENGINE_INTERNAL_URL=f"http://127.0.0.1:{PORTS['engine']}",
            HEAD_INTERNAL_URL=f"http://127.0.0.1:{PORTS['head']}",
            ENGINE_INTERNAL_API_KEY=service_key(config_dir),
            ICON_CACHE_DIR=os.path.join(base_dir, "cache", "item-icons"),
        )
        return env
    if edition_root() and not getattr(sys, "frozen", False):
        env[EDITION_ROOT_ENV] = edition_root()  # the Python edition: the service is one too
    env.update(
        RYUREX_LOG_DIR=logs_dir,
        RYUREX_APP_DATA_ROOT=base_dir,  # one set of settings and databases for the app, the engine and the head
        RYUREX_SERVICE_PROCESS=name,  # desktop_entry.py: a child of a service must never open the desktop app
        PYINSTALLER_RESET_ENVIRONMENT="1",  # this is a new program start, not a helper of the running one
    )
    if name == "engine":
        head_state = os.path.join(base_dir, "data", "head")  # STATE_ROOT in head/paths.py
        env.update(
            RYUREX_API_ACCESS_ENABLED="true",
            RYUREX_API_KEYS=service_key(config_dir),
            # The engine then uses the favourites and block list that the website keeps in the head.
            RYUREX_HEAD_PROFILE_DB=os.path.join(head_state, "data", "ryurex_v3.db"),
            RYUREX_HEAD_DIR=head_state,
            RYUREX_USER_ROLES_DB=os.path.join(base_dir, "data", "user_roles.db"),
        )
    return env


def service_command(name: str, base_dir: str, exe: str) -> Tuple[List[str], str]:
    """(command, working folder) that starts one bundled service."""
    if name == "web":
        return ([os.path.join(base_dir, "services", "node", "node.exe"), "server.js"],
                os.path.join(base_dir, "services", "web"))
    if edition_root() and not getattr(sys, "frozen", False):  # Python edition: the Python of its own .venv
        return ([os.path.join(base_dir, ".venv", "Scripts", "python.exe"),
                 os.path.join(base_dir, "services", "gui", "desktop_entry.py"), "--serve", name], base_dir)
    return [exe, "--serve", name], base_dir


def service_log_path(logs_dir: str, name: str) -> str:
    return os.path.join(logs_dir, f"local-{name}.log")


def open_service_log(logs_dir: str, name: str) -> IO[bytes]:
    """Append to the log of one service; a log that has grown too large is first moved to <name>.old."""
    path = service_log_path(logs_dir, name)
    os.makedirs(logs_dir, exist_ok=True)
    try:
        if os.path.getsize(path) > MAX_LOG_BYTES:
            os.replace(path, path + ".old")
    except OSError:
        pass  # no log yet, or still open elsewhere: keep appending
    return open(path, "ab")


def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


class _BasicLimits(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", ctypes.c_uint32), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32), ("SchedulingClass", ctypes.c_uint32)]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", _BasicLimits), ("IoInfo", ctypes.c_uint64 * 6),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


class ServiceJob:
    """Windows Job Object: Windows ends the services in it when this app ends, also after a crash.

    The handle stays open for the life of the app. Only services are added, never Docker Desktop.
    """

    _EXTENDED_LIMIT_INFORMATION = 9
    _KILL_ON_JOB_CLOSE = 0x2000

    def __init__(self) -> None:
        self._handle: Optional[int] = None

    def add(self, proc: Any) -> bool:
        """False when Windows refuses (or on another system); normal closing still stops the service."""
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            if not self._handle:
                self._handle = self._create(kernel32)
            kernel32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            if not kernel32.AssignProcessToJobObject(self._handle, int(proc._handle)):
                raise ctypes.WinError(ctypes.get_last_error())
            return True
        except (AttributeError, OSError, TypeError, ValueError) as exc:
            if sys.platform == "win32":
                _log.warning("Local service is not tied to the app by a job object: %s", exc)
            return False

    def _create(self, kernel32: Any) -> int:
        kernel32.CreateJobObjectW.restype = ctypes.c_void_p
        kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        kernel32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel32.CreateJobObjectW(None, None)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = _ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = self._KILL_ON_JOB_CLOSE
        if not kernel32.SetInformationJobObject(
                handle, self._EXTENDED_LIMIT_INFORMATION, ctypes.byref(limits), ctypes.sizeof(limits)):
            error = ctypes.WinError(ctypes.get_last_error())
            kernel32.CloseHandle(handle)
            raise error
        return handle


def _program_dirs() -> List[str]:
    return [d for d in (os.environ.get("ProgramW6432"), os.environ.get("ProgramFiles")) if d]


def find_docker_cli() -> Optional[str]:
    found = shutil.which("docker")
    if found:
        return found
    for root in _program_dirs():
        path = os.path.join(root, "Docker", "Docker", "resources", "bin", "docker.exe")
        if os.path.isfile(path):
            return path
    return None


def find_docker_desktop(cli: str) -> Optional[str]:
    candidates = [os.path.join(root, "Docker", "Docker", "Docker Desktop.exe") for root in _program_dirs()]
    folder = os.path.dirname(cli or "")
    for _ in range(3):  # <install>/resources/bin/docker.exe
        if not folder:
            break
        candidates.append(os.path.join(folder, "Docker Desktop.exe"))
        folder = os.path.dirname(folder)
    return next((path for path in candidates if os.path.isfile(path)), None)


def run_docker(cli: str, args: List[str], timeout: float = 15.0) -> Tuple[bool, str, str]:
    """Run one Docker CLI command without a shell. Returns (ok, stdout, stderr) and never raises."""
    try:
        result = subprocess.run(
            [cli] + args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, "", str(exc)
    return result.returncode == 0, (result.stdout or "").strip(), (result.stderr or "").strip()


def daemon_running(cli: str) -> bool:
    ok, out, _ = run_docker(cli, ["info", "--format", "{{.ServerVersion}}"], timeout=10.0)
    return ok and bool(out)


def _inspect(cli: str, container_ids: List[str]) -> List[Any]:
    ok, out, err = run_docker(cli, ["inspect"] + container_ids)
    if not ok:
        _log.warning("docker inspect failed: %s", err)
        return []
    try:
        data = json.loads(out)
    except ValueError:
        _log.warning("docker inspect returned invalid JSON")
        return []
    return data if isinstance(data, list) else []


def parse_container(info: Any) -> Optional[Container]:
    """A Container from `docker inspect` output, or None if it is not a Ryurexflipper website."""
    try:
        config = info.get("Config") or {}
        labels = config.get("Labels") or {}
        if config.get("Image") != IMAGE and labels.get(SERVICE_LABEL) != SERVICE_NAME:
            return None
        if EDITION_LABEL in labels:
            return None  # belongs to an exe or Python edition, which manages it itself (backend/edition_container.py)
        running = bool((info.get("State") or {}).get("Running"))
        bindings = (info.get("HostConfig") or {}).get("PortBindings") or {}
        live = (info.get("NetworkSettings") or {}).get("Ports") or {}
        if WEB_PORT_KEY not in bindings:
            return None
        entries = (live.get(WEB_PORT_KEY) if running else None) or bindings.get(WEB_PORT_KEY) or []
        ports = [int(e.get("HostPort") or 0) for e in entries]
        return Container(str(info["Id"]), running, next((p for p in ports if p > 0), None))
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def find_container(cli: str) -> Optional[Container]:
    """The Ryurexflipper container, running ones first. Matches the image name or the compose service."""
    ids: List[str] = []
    for flt in (f"ancestor={IMAGE}", f"label={SERVICE_LABEL}={SERVICE_NAME}"):
        ok, out, err = run_docker(cli, ["ps", "-a", "--no-trunc", "--filter", flt, "--format", "{{.ID}}"])
        if not ok:
            _log.warning("docker ps failed: %s", err)
            continue
        ids.extend(i for i in out.split() if i not in ids)
    if not ids:
        return None
    found = [c for c in (parse_container(info) for info in _inspect(cli, ids)) if c]
    found.sort(key=lambda c: not c.running)
    return found[0] if found else None


def start_container(cli: str, container_id: str) -> Tuple[bool, str]:
    ok, _, err = run_docker(cli, ["start", container_id], timeout=90.0)
    return ok, err


def container_web_port(cli: str, container_id: str) -> Optional[int]:
    """The published website port of one container (read again after it has started)."""
    for info in _inspect(cli, [container_id]):
        container = parse_container(info)
        if container:
            return container.web_port
    return None
