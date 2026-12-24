"""Local Dashboard of a complete edition (exe or Python): run the local services on this PC itself or in Docker, and
keep the app and that container equal. The app class gets these functions as methods."""
from __future__ import annotations

import os
import sqlite3
import sys
import threading
import time
import webbrowser
from contextlib import closing
from typing import Any, Callable, Dict, List, Optional

try:
    from app import local_stack
    from app.backend import container_sync, edition_container, remote_base, vps_list_sync
    from app.backend.runtime_paths import edition_root
except ImportError:  # flat layout (the frozen app puts these folders on the path)
    import local_stack  # type: ignore
    import container_sync  # type: ignore
    import edition_container  # type: ignore
    import remote_base  # type: ignore
    import vps_list_sync  # type: ignore
    from runtime_paths import edition_root  # type: ignore

SYNC_EVERY_SECONDS = 180
CLOSE_WAIT_SECONDS = 4.0
READY_SECONDS = 180.0
TITLE = "Local Dashboard"
DASHBOARD_URL = "http://127.0.0.1:3670/dashboard"
ACCOUNT_KEY = "container_account"  # config: the account the container was last signed in with (a hash, not the key)


def _path(self, name: str) -> str:
    """A path constant (BASE_DIR, CONFIG_DIR, ...) of the module that holds the app class."""
    return str(getattr(sys.modules[type(self).__module__], name))


def docker_edition() -> Optional[str]:
    """The folder of this edition when it has Docker files, else None."""
    root = edition_root()
    return root if edition_container.compose_file(root) else None


def _on_tk(self, func: Callable[[], Any]) -> Any:
    """Run ``func`` on the Tk thread and wait for its result. None when the app closes first."""
    done, box = threading.Event(), []

    def _run() -> None:
        try:
            box.append(func())
        except Exception:
            self.logger.exception("Container sync: a step on the screen thread failed")
        finally:
            done.set()

    try:
        self.root.after(0, _run)
    except Exception:
        return None
    while not done.wait(0.5):
        if self._closing:
            return None
    return box[0] if box else None


# --------------------------------------------------------------------------------------------------
# Local Dashboard button
# --------------------------------------------------------------------------------------------------


def _run_edition_dashboard(self, root: str) -> None:
    """Worker thread. Every start asks where to run when Docker is installed; without Docker it runs on this PC itself."""
    web_up = self._local_service_up("web")
    if web_up and self._own_service_running("web"):
        self._open_native_dashboard()
        return
    cli = local_stack.find_docker_cli()
    daemon_up = bool(cli) and local_stack.daemon_running(cli)
    mine = edition_container.find(cli, root) if daemon_up else None
    if mine and mine.running:
        choice = self._ask_user(
            TITLE, "Ryurexflipper is running in Docker on this PC. The app keeps your lists and flips equal with it.",
            [("open", "Open website"), ("native", "Start locally instead"), ("stop", "Stop Docker version"), ("cancel", "Cancel")])
        if choice == "open":
            self._start_edition_container(cli, root)
        elif choice in ("native", "stop") and self._stop_edition_container(cli, root) and choice == "native":
            self._open_native_dashboard()
        return
    if web_up:
        name = edition_container.owner_of_port(cli, local_stack.PORTS["web"]) if daemon_up else ""
        who = f'The Docker container "{name}"' if name else "Another program"
        if self._ask_user(
            TITLE, f"{who} already runs a website on port 3670. It is not part of this copy of Ryurexflipper, so the app "
                   "does not sync with it or stop it. To use this copy, stop that one first.",
            [("open", "Open that website"), ("cancel", "Cancel")]) == "open":
            webbrowser.open(DASHBOARD_URL)
        return
    included = local_stack.included_services(_path(self, "BASE_DIR"), root, True) >= local_stack.ALL_SERVICES
    if not cli and included:
        self._open_native_dashboard()
        return
    choices = [("native", "Start locally")] if included else []
    choices += [("docker", "Start with Docker")] if cli else []
    text = "How do you want to run Ryurexflipper on this PC?"
    if not choices:  # built with -NoWebsite, and no Docker
        text = ("This copy was built without the local website. To run it on this PC, install Docker Desktop and press "
                "Local Dashboard again.")
    if cli and not daemon_up:
        text += "\n\nDocker is installed but not running. Start with Docker starts it first."
    if cli and mine is None:
        text += ("\n\nThe first start with Docker downloads and builds everything it needs. That takes several minutes and "
                 "about 2 GB. Your data stays in the app and is copied to it.")
    choice = self._ask_user(TITLE, text, choices + [("site", "Open ryurexflipper.bond"), ("cancel", "Cancel")])
    if choice == "site":
        webbrowser.open(local_stack.SITE_URL)
    elif choice == "native":
        self._open_native_dashboard()
    elif choice == "docker" and (daemon_up or self._start_docker_desktop(cli)):
        self._start_edition_container(cli, root)


def _open_native_dashboard(self) -> None:
    if self._ensure_local_dashboard_server(on_status=self._set_local_start_status):
        webbrowser.open(DASHBOARD_URL)
    elif not self._closing:
        self._show_dashboard_error(self._local_start_error)


def _start_edition_container(self, cli: str, root: str) -> None:
    """Build the image when it is missing or from another version, start the container, sync, then open the website."""
    log_path = os.path.join(_path(self, "LOGS_DIR"), "docker-build.log")
    mine = edition_container.find(cli, root)
    if not (mine and mine.running):
        for name, port in local_stack.PORTS.items():
            if local_stack.port_in_use(port) and not self._own_service_running(name):
                owner = edition_container.owner_of_port(cli, port)
                self._show_dashboard_error(
                    f"Port {port} is in use by " + (f'the Docker container "{owner}"' if owner else "another program")
                    + ", so Ryurexflipper cannot start with Docker.\nStop it, then press Local Dashboard again.")
                return
    self._set_local_start_status("Checking version...")
    wanted, old_image = edition_container.build_id(root), ""
    if edition_container.image_build(cli, root) != wanted:
        self._set_local_start_status("Building...")
        old_image = edition_container.image_id(cli, root)
        built = edition_container.build(cli, root, log_path, wanted, self._service_job.add, self._set_local_start_status)
        if self._closing:
            return
        if not built:
            self._show_dashboard_error("Docker could not build Ryurexflipper. The first time needs an internet connection. "
                                       f"Details are in the log:\n{log_path}")
            return
    if mine and mine.running and mine.build != wanted:
        self._sync_container()  # it is about to be replaced
    stopped: List[str] = []
    ready = False
    try:
        if not (mine and mine.running and mine.build == wanted):
            stopped = self._stop_own_services()
            self._set_local_start_status("Starting container...")
            edition_container.write_env(root, _path(self, "CONFIG_DIR"))
            started, err = edition_container.start(cli, root)
            if not started:
                self.logger.error("docker compose up failed: %s", err)
                self._show_dashboard_error("Docker could not start the Ryurexflipper container. Details are in the log:\n"
                                           + os.path.join(_path(self, "LOGS_DIR"), "flipper.log"))
                return
        self._set_local_start_status("Waiting for website...")
        deadline = time.time() + READY_SECONDS
        while not all(self._local_service_up(name) for name in local_stack.PORTS):
            if self._closing:
                return
            if time.time() >= deadline:
                self._show_dashboard_error("The Ryurexflipper container did not become ready in time.\n"
                                           "Look at its log in Docker Desktop, then try again.")
                return
            time.sleep(1.0)
        ready = True
    finally:
        if not ready and stopped and not self._closing:
            edition_container.stop(cli, root)  # frees the ports for the services that were running before
            spawn = {"engine": self._spawn_local_engine, "head": self._spawn_local_head, "web": self._spawn_local_web}
            for name in stopped:
                spawn[name]()
    edition_container.remove_old_image(cli, root, old_image)
    if not (mine and mine.running):
        self._push_base_choice(self.remote_base_mode, self.remote_api_base_url)  # the container's website starts in the same mode
    self._set_local_start_status("Syncing your data...")
    lines = self._sync_container()
    self.logger.info("Container sync: %s", "; ".join(lines or ["the container did not answer"]))
    webbrowser.open(DASHBOARD_URL)


def _stop_edition_container(self, cli: str, root: str) -> bool:
    self._set_local_start_status("Syncing your data...")
    self._sync_container()
    self._set_local_start_status("Stopping container...")
    ok, err = edition_container.stop(cli, root)
    if ok:
        self._container_up = False
    else:
        self.logger.error("docker compose stop failed: %s", err)
        self._show_dashboard_error("Docker could not stop the Ryurexflipper container. Stop it in Docker Desktop.")
    return ok


def _own_service_running(self, name: str) -> bool:
    proc = getattr(self, self._LOCAL_SERVICES[name][1], None)
    return proc is not None and proc.poll() is None


def _local_service_up(self, name: str) -> bool:
    return container_sync.local_call(self._LOCAL_SERVICES[name][2], timeout=2.0)[0] == 200


# --------------------------------------------------------------------------------------------------
# Sync with the container
# --------------------------------------------------------------------------------------------------


def _start_container_sync(self) -> None:
    """At app start, for an edition with Docker files: sync every few minutes while its container runs."""
    if not docker_edition():
        return

    def _loop() -> None:
        wait = 20  # the item names are loaded first
        while not self._closing:
            time.sleep(1)
            wait -= 1
            if wait > 0:
                continue
            wait = SYNC_EVERY_SECONDS
            try:
                lines = self._sync_container()
                if lines:
                    self.logger.info("Container sync: %s", "; ".join(lines))
            except Exception:
                self.logger.exception("Container sync failed")

    threading.Thread(target=_loop, daemon=True, name="ContainerSync").start()


def _sync_container(self) -> Optional[List[str]]:
    """Make the app and the container equal (worker thread). Returns what was done, None when no container runs."""
    root = docker_edition()
    if not root or self._own_service_running("engine"):
        return None
    key = local_stack.service_key(_path(self, "CONFIG_DIR"))
    self._container_up = container_sync.is_running(key)
    if not self._container_up:
        return None
    if not self._container_lock.acquire(blocking=False):
        return ["a sync with the container is already running"]
    try:
        lines = [container_sync.flip_summary(self._sync_container_flips(key))]
        work = self._on_tk(self._begin_container_lists)
        if work is None:
            return lines + ["Lists: later, another sync is running or the item list is not loaded yet"]
        result = self._sync_container_lists(work)
        self._on_tk(lambda: self._end_container_lists(work, result))
        return lines + vps_list_sync.summary_lines(result, "the container")
    finally:
        self._container_lock.release()


def _sync_container_flips(self, key: str) -> Dict[str, Any]:
    try:
        with closing(sqlite3.connect(_path(self, "DB_FILE"), timeout=30.0)) as conn:
            result = container_sync.sync_flips(conn, key, os.path.join(_path(self, "DATA_DIR"), "sync-backups"))
    except Exception as exc:
        self.logger.exception("Flip sync with the container failed")
        return {"status": "error", "detail": str(exc)}
    if (result.get("added") or result.get("removed")) and not self._closing:
        self.root.after(0, self.load_flip_tracker)
    return result


def _begin_container_lists(self) -> Optional[Dict[str, Any]]:
    """Tk thread: the app's side of the lists. None while another sync runs or the item names are not known yet."""
    if self._sync_busy() or not getattr(self, "item_map", None):
        return None
    self._sync_jobs = getattr(self, "_sync_jobs", 0) + 1
    local = self._collect_sync_data()
    by_name = {str((item or {}).get("name") or "").strip().lower(): int(iid) for iid, item in self.item_map.items()}
    names = {int(iid): str((item or {}).get("name") or "") for iid, item in self.item_map.items()}
    ids = [vps_list_sync._int(f.get("id") if isinstance(f, dict) else f) for f in local["favorites"]]
    return {
        "api_key": self._sync_target()[1], "local": local, "account": "",
        "kwargs": {
            "scopes": vps_list_sync.SCOPES, "local": local, "base_path": vps_list_sync.default_base_path(_path(self, "CONFIG_FILE")),
            "name_of": lambda iid: names.get(iid, ""), "id_of": lambda name: by_name.get(str(name or "").strip().lower(), 0),
            "reserved_presets": [*self._builtin_presets(), "Custom"],
            # A favourite without a name cannot be compared and would look removed: then only add.
            "use_base": all(names.get(iid) for iid in ids),
        },
    }


def _sync_container_lists(self, work: Dict[str, Any]) -> Dict[str, Any]:
    """Worker thread: sign the container in when needed, then combine the lists."""
    try:
        account = vps_list_sync.account_id("container", work["api_key"])
        if not work["api_key"]:
            return {"status": "error", "stage": "container", "detail": "enter your API key in Settings first"}
        if self._container_key != work["api_key"]:
            if container_sync.unlock(work["api_key"]) == 200:
                self._container_key, work["account"] = work["api_key"], account
            elif self.config.get(ACCOUNT_KEY) != account:
                return {"status": "error", "stage": "container",
                        "detail": "your API key could not be checked. Is there an internet connection?"}
        return container_sync.sync_lists(**work["kwargs"])
    except Exception as exc:
        self.logger.exception("List sync with the container failed")
        return {"status": "error", "stage": "internal", "detail": str(exc)}


def _end_container_lists(self, work: Dict[str, Any], result: Dict[str, Any], closing_app: bool = False) -> None:
    """Tk thread: put the result in the app and only then save the snapshot. When the user changed a list in the
    meantime the result is dropped: nothing is lost, and the next sync compares again with the old snapshot."""
    self._sync_jobs -= 1
    if work["account"] and self.config.get(ACCOUNT_KEY) != work["account"]:
        self.config[ACCOUNT_KEY] = work["account"]
        self.save_config()
    if result.get("status") != "ok" or self._collect_sync_data() != work["local"]:
        return
    changed = [s for s in work["kwargs"]["scopes"] if result["local"].get(s) != work["local"].get(s)]
    if changed and closing_app:  # save_config follows; no screens to refresh
        for scope in changed:
            setattr(self, "custom_presets" if scope == "presets" else scope, result["local"][scope])
    elif changed:
        self._apply_synced_lists(result["local"], changed)
    if result.get("account"):
        vps_list_sync.save_base(work["kwargs"]["base_path"], result["account"], result["base"])


def _sync_container_on_close(self) -> None:
    """Tk thread, while the app closes: one last sync that may take a few seconds. The container keeps running."""
    if not self._container_up or not self._container_lock.acquire(blocking=False):
        return
    work = self._begin_container_lists()
    if work:
        work["kwargs"]["scopes"] = [s for s in vps_list_sync.SCOPES if s != "filters"]
    results: List[Dict[str, Any]] = []

    def _work() -> None:
        self._sync_container_flips(local_stack.service_key(_path(self, "CONFIG_DIR")))
        results.append(self._sync_container_lists(work) if work else {})

    worker = threading.Thread(target=_work, daemon=True, name="ContainerSyncClose")
    worker.start()
    worker.join(CLOSE_WAIT_SECONDS)
    if work and results:
        self._end_container_lists(work, results[0], closing_app=True)


def apply_container_methods(cls) -> None:
    cls._container_up = False  # the edition's container answered the last time
    cls._container_key = ""  # the API key the container was signed in with since the app started
    cls._container_lock = threading.Lock()
    for method in (
        _on_tk, _run_edition_dashboard, _open_native_dashboard, _start_edition_container,
        _stop_edition_container, _own_service_running, _local_service_up, _start_container_sync, _sync_container,
        _sync_container_flips, _begin_container_lists, _sync_container_lists, _end_container_lists, _sync_container_on_close,
    ):
        setattr(cls, method.__name__, method)
