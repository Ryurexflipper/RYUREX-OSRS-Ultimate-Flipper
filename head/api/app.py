"""
ryurex-v3 head — shared localhost FastAPI service.

This is the single runtime that both web/ and gui/ talk to.
Binds to 127.0.0.1:3069 by default.

Run directly:
    py -3.10 -m uvicorn head.api.app:app --host 127.0.0.1 --port 3069
"""

import ipaddress
import hashlib
import json
import os
import socket
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request as _UrllibRequest, urlopen

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

# Resolve paths relative to head/ regardless of cwd
_head_root = Path(__file__).resolve().parent.parent
if str(_head_root.parent) not in sys.path:
    sys.path.insert(0, str(_head_root.parent))

from head.paths import (
    CONFIG_DIR, DATA_DIR, LOG_DIR, CACHE_DIR,
    AUTH_DIR, SYNC_DIR,
    DB_PATH, CONFIG_PATH, AUTH_STATE_PATH, SYNC_STATE_PATH,
    ENGINE_HOST, ENGINE_PORT, GUI_ROOT,
    ensure_dirs,
)
from head.auth.service import AuthService
from head.auth.api_keys import resolve_api_key_owner, user_scope_from_owner
from head.sync.vps_sync import sync_profile_with_vps
from head.profile_store import (
    delete_web_profile,
    get_web_profile_status,
    load_web_profile,
    upsert_web_profile,
)
from head.auth.sessions import (
    create_session,
    delete_sessions_for_scope,
    list_sessions,
    revoke_session,
    update_display_name as _update_session_display_name,
    validate_session,
)

# ── bootstrap ─────────────────────────────────────────────────────────
ensure_dirs()

_START_TIME = time.time()


def _parse_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _coerce_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


_LOCALHOST_HOSTS = frozenset({"127.0.0.1", "::1", "localhost", "testclient"})
_TRUSTED_PROXY_HOSTS = frozenset(
    _LOCALHOST_HOSTS
    | {
        token.strip().lower()
        for token in str(os.getenv("RYUREX_TRUSTED_PROXY_HOSTS", "")).split(",")
        if token.strip()
    }
)
_ALLOWED_PUBLIC_HOSTS = frozenset(
    _LOCALHOST_HOSTS
    | {
        token.strip().lower()
        for token in str(
            os.getenv(
                "RYUREX_HEAD_ALLOWED_PUBLIC_HOSTS",
                "ryurexflipper.bond,www.ryurexflipper.bond",
            )
        ).split(",")
        if token.strip()
    }
)
# Docker Desktop delivers published-port traffic from the host (the native desktop app) to the
# container from the bridge gateway, not from 127.0.0.1. The compose file publishes ports on the
# host loopback only, so with this opt-in a private-range peer is treated as the local host.
_TRUST_DOCKER_HOST = _parse_bool(os.getenv("RYUREX_TRUST_DOCKER_HOST", "0"), default=False)


# Set only in the Docker container of a Ryurexflipper edition (release/docker-edition/docker-compose.yml).
_EDITION_CONTAINER = os.getenv("RYUREX_EDITION_CONTAINER") == "1"


def _is_docker_host_peer(host: str) -> bool:
    if not _TRUST_DOCKER_HOST:
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private and not ip.is_loopback


_HEAD_INTERNAL_TOKEN = str(os.getenv("RYUREX_HEAD_INTERNAL_TOKEN", "")).strip()
_HEAD_ENABLE_DOCS = _parse_bool(os.getenv("RYUREX_HEAD_ENABLE_DOCS", "0"), default=False)

app = FastAPI(
    title="ryurex-v3 head",
    version="0.1.0",
    docs_url="/docs" if _HEAD_ENABLE_DOCS else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3670",
        "http://127.0.0.1:3670",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.state.auth_service = AuthService(gui_config_path=GUI_ROOT / "config" / "ryurex_flipper_config.json")
# RYUREX_HEAD_DB_PATH lets an instance use a relocated profile/session DB (e.g. a
# mounted volume on the VPS, or a throwaway DB for testing/multi-instance runs).
app.state.profile_db_path = Path(os.getenv("RYUREX_HEAD_DB_PATH") or DB_PATH)
app.state.chart_validation_jobs: dict[str, dict[str, Any]] = {}
app.state.chart_validation_job_keys: dict[str, str] = {}
app.state.chart_validation_job_lock = threading.Lock()

_CHART_VALIDATION_JOB_TTL_SECONDS = 15 * 60
_CHART_VALIDATION_POLL_AFTER_MS = 1_000


# ── helpers ───────────────────────────────────────────────────────────

def _read_json(path: Path) -> dict | None:
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None


def _auth_service() -> AuthService:
    return app.state.auth_service


def _profile_db_path() -> Path:
    return Path(getattr(app.state, "profile_db_path", DB_PATH))


def _chart_validation_job_state() -> tuple[dict[str, dict[str, Any]], dict[str, str], threading.Lock]:
    return (
        getattr(app.state, "chart_validation_jobs"),
        getattr(app.state, "chart_validation_job_keys"),
        getattr(app.state, "chart_validation_job_lock"),
    )


def _chart_validation_job_result_path(job_id: str) -> str:
    return f"/api/v1/local/chart-validation/jobs/{job_id}"


def _chart_validation_job_key(path: str, params: dict[str, Any]) -> str:
    stable = json.dumps(
        {
            "path": path,
            "params": {key: value for key, value in params.items() if value is not None},
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(stable.encode("utf-8")).hexdigest()


def _prune_chart_validation_jobs(now: float | None = None) -> None:
    jobs, job_keys, _ = _chart_validation_job_state()
    cutoff = float(now or time.time()) - _CHART_VALIDATION_JOB_TTL_SECONDS
    remove_ids = [
        job_id
        for job_id, job in jobs.items()
        if float(job.get("updated_at", 0.0) or 0.0) < cutoff
    ]
    for job_id in remove_ids:
        job = jobs.pop(job_id, None)
        job_key = str((job or {}).get("job_key") or "")
        if job_key and job_keys.get(job_key) == job_id:
            job_keys.pop(job_key, None)


def _public_chart_validation_job_payload(
    job: dict[str, Any],
    *,
    include_result: bool = False,
    include_error: bool = False,
) -> dict[str, Any]:
    payload = {
        "job_id": str(job.get("job_id") or ""),
        "status": str(job.get("status") or "unknown"),
        "created_at": float(job.get("created_at") or 0.0),
        "updated_at": float(job.get("updated_at") or 0.0),
        "started_at": job.get("started_at"),
        "completed_at": job.get("completed_at"),
        "params": dict(job.get("params") or {}),
        "poll_after_ms": _CHART_VALIDATION_POLL_AFTER_MS,
        "result_path": _chart_validation_job_result_path(str(job.get("job_id") or "")),
    }
    if include_result and job.get("result") is not None:
        payload["http_status"] = int(job.get("http_status") or 200)
        payload["result"] = job.get("result")
    if include_error and job.get("error") is not None:
        payload["http_status"] = int(job.get("http_status") or 500)
        payload["error"] = job.get("error")
    return payload


def _engine_local_url(path: str, params: dict[str, Any] | None = None) -> str:
    query = urlencode(
        [(key, value) for key, value in (params or {}).items() if value is not None],
        doseq=True,
    )
    base = f"http://{ENGINE_HOST}:{ENGINE_PORT}{path}"
    return f"{base}?{query}" if query else base


def _fetch_engine_local_json(path: str, params: dict[str, Any] | None = None) -> tuple[int, Any]:
    url = _engine_local_url(path, params=params)
    try:
        with urlopen(url, timeout=180) as response:
            payload = json.loads(response.read().decode("utf-8"))
            return int(getattr(response, "status", 200) or 200), payload
    except HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8"))
        except Exception:
            payload = {"detail": str(exc.reason or exc)}
        return int(exc.code or 502), payload
    except URLError as exc:
        reason = getattr(exc, "reason", None)
        if isinstance(reason, socket.timeout):
            raise HTTPException(
                status_code=504,
                detail=f"engine backend timed out after 180s at {ENGINE_HOST}:{ENGINE_PORT}",
            ) from exc
        raise HTTPException(
            status_code=502,
            detail=f"engine backend unreachable at {ENGINE_HOST}:{ENGINE_PORT}",
        ) from exc
    except socket.timeout as exc:
        raise HTTPException(
            status_code=504,
            detail=f"engine backend timed out after 180s at {ENGINE_HOST}:{ENGINE_PORT}",
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"engine proxy failed: {exc}") from exc


def _proxy_engine_local_get(path: str, params: dict[str, Any] | None = None) -> JSONResponse:
    status_code, payload = _fetch_engine_local_json(path, params=params)
    return JSONResponse(status_code=status_code, content=payload)


def _post_engine_local_json(path: str, body: dict[str, Any], *, timeout: float = 8.0) -> tuple[int, Any]:
    """POST JSON to the local engine. Returns ``(status_code, payload)``.

    ``status_code == 0`` means the engine could not be reached at all
    (connection refused, DNS/socket error, timeout) — callers should treat
    that as "unknown, fall back" rather than "engine said no." Any other
    status code (including 4xx/5xx) is the engine's definitive answer.
    """
    url = _engine_local_url(path)
    data = json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if _HEAD_INTERNAL_TOKEN:
        # The engine's internal routes accept this token from the private Docker network.
        headers["x-ryurex-head-token"] = _HEAD_INTERNAL_TOKEN
    req = _UrllibRequest(url, data=data, method="POST", headers=headers)
    try:
        with urlopen(req, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
            return int(getattr(response, "status", 200) or 200), payload
    except HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8"))
        except Exception:
            payload = {"detail": str(exc.reason or exc)}
        return int(exc.code or 502), payload
    except (URLError, socket.timeout, OSError):
        return 0, None
    except Exception:
        return 0, None


def _run_chart_validation_job(job_id: str, path: str, params: dict[str, Any]) -> None:
    jobs, job_keys, lock = _chart_validation_job_state()
    with lock:
        job = jobs.get(job_id)
        if job is None:
            return
        job["status"] = "running"
        job["started_at"] = time.time()
        job["updated_at"] = job["started_at"]

    try:
        status_code, payload = _fetch_engine_local_json(path, params=params)
        completed_at = time.time()
        with lock:
            job = jobs.get(job_id)
            if job is None:
                return
            job["http_status"] = int(status_code)
            job["updated_at"] = completed_at
            job["completed_at"] = completed_at
            if 200 <= int(status_code) < 300:
                job["status"] = "completed"
                job["result"] = payload
                job["error"] = None
            else:
                job["status"] = "failed"
                job["result"] = None
                job["error"] = payload
    except HTTPException as exc:
        completed_at = time.time()
        with lock:
            job = jobs.get(job_id)
            if job is None:
                return
            job["status"] = "failed"
            job["http_status"] = int(exc.status_code or 500)
            job["updated_at"] = completed_at
            job["completed_at"] = completed_at
            job["result"] = None
            job["error"] = {"detail": exc.detail}
    except Exception as exc:
        completed_at = time.time()
        with lock:
            job = jobs.get(job_id)
            if job is None:
                return
            job["status"] = "failed"
            job["http_status"] = 500
            job["updated_at"] = completed_at
            job["completed_at"] = completed_at
            job["result"] = None
            job["error"] = {"detail": f"job execution failed: {exc}"}


def _get_or_start_chart_validation_job(
    path: str,
    params: dict[str, Any],
    *,
    force: bool = False,
) -> tuple[dict[str, Any], bool]:
    jobs, job_keys, lock = _chart_validation_job_state()
    now = time.time()
    with lock:
        _prune_chart_validation_jobs(now)
        job_key = _chart_validation_job_key(path, params)
        existing_job_id = job_keys.get(job_key)
        if not force and existing_job_id:
            existing_job = jobs.get(existing_job_id)
            if existing_job is not None:
                return existing_job, False

        job_id = uuid.uuid4().hex
        job = {
            "job_id": job_id,
            "job_key": job_key,
            "path": path,
            "params": dict(params),
            "status": "queued",
            "http_status": None,
            "result": None,
            "error": None,
            "created_at": now,
            "updated_at": now,
            "started_at": None,
            "completed_at": None,
        }
        jobs[job_id] = job
        job_keys[job_key] = job_id

    worker = threading.Thread(
        target=_run_chart_validation_job,
        args=(job_id, path, dict(params)),
        daemon=True,
        name=f"chart-validation-{job_id[:8]}",
    )
    worker.start()
    return job, True


def _extract_forwarded_ip(raw_value: str, *, prefer_last: bool = False) -> str:
    text = str(raw_value or "").strip()
    if not text:
        return ""
    parts = [segment.strip() for segment in text.split(",") if segment.strip()]
    if not parts:
        return ""
    ordered = list(reversed(parts)) if prefer_last else parts
    for candidate in ordered:
        try:
            parsed = ipaddress.ip_address(candidate)
        except ValueError:
            continue
        return parsed.compressed
    return ""


def _request_is_from_trusted_proxy(remote_host: str) -> bool:
    return str(remote_host or "").strip().lower() in _TRUSTED_PROXY_HOSTS


def _request_origin_host(request: Request) -> str:
    for header_name in ("origin", "referer"):
        raw = str(request.headers.get(header_name, "") or "").strip()
        if not raw:
            continue
        try:
            parsed = urlparse(raw)
        except Exception:
            continue
        host = str(parsed.hostname or "").strip().lower()
        if host:
            return host
    return ""


def _request_public_host(request: Request) -> str:
    forwarded_host = str(request.headers.get("x-forwarded-host") or "").split(",", 1)[0].strip()
    host_raw = forwarded_host or str(request.headers.get("host") or "")
    return host_raw.split(":", 1)[0].strip().lower()


def _is_forwarded_request(request: Request) -> bool:
    direct_host = str(getattr(request.client, "host", "") or "").strip().lower()
    if not _request_is_from_trusted_proxy(direct_host):
        return False
    return any(
        str(request.headers.get(header, "") or "").strip()
        for header in ("x-forwarded-for", "x-forwarded-proto", "x-real-ip", "x-forwarded-host")
    )


def _request_client_ip(request: Request) -> str:
    direct_host = str(getattr(request.client, "host", "") or "").strip().lower()
    if _request_is_from_trusted_proxy(direct_host):
        forwarded = _extract_forwarded_ip(request.headers.get("x-forwarded-for", ""), prefer_last=False)
        if forwarded:
            return forwarded
        real_ip = _extract_forwarded_ip(request.headers.get("x-real-ip", ""), prefer_last=False)
        if real_ip:
            return real_ip
    return direct_host


def _require_profile_user_scope() -> str:
    state = _auth_service().get_state()
    local = state.get("local") or {}
    remote = state.get("remote") or {}
    if not bool(local.get("unlocked")):
        raise HTTPException(status_code=400, detail="local auth must be unlocked before profile access")
    # Local mode keeps everything on this PC, so it needs no key for a remote server.
    if not bool(remote.get("has_api_key")) and remote.get("base_url_choice") != "local":
        raise HTTPException(status_code=400, detail="remote API key is required before profile access")
    user_scope = str(local.get("user_scope") or "").strip()
    if not user_scope:
        raise HTTPException(status_code=400, detail="resolved user_scope is required before profile access")
    return user_scope


def _require_control_plane_access(request: Request) -> None:
    direct_host = str(getattr(request.client, "host", "") or "").strip().lower()
    origin_host = _request_origin_host(request)

    if _is_forwarded_request(request):
        # Local-proxy fast path: Next.js rewrites add x-forwarded-* headers even
        # for same-machine proxying (web on :3670 → head on :3069).  When both the
        # direct TCP peer and the forwarded-host are localhost we allow the request
        # without a token — this is still fully localhost-restricted.
        forwarded_host_raw = str(request.headers.get("x-forwarded-host") or "").split(",", 1)[0].strip().lower()
        forwarded_host = forwarded_host_raw.split(":", 1)[0]  # strip port
        if direct_host in _LOCALHOST_HOSTS and (not forwarded_host or forwarded_host in _LOCALHOST_HOSTS):
            if origin_host and origin_host not in _LOCALHOST_HOSTS:
                raise HTTPException(status_code=403, detail="Untrusted local control-plane origin")
            return

        if not _HEAD_INTERNAL_TOKEN:
            raise HTTPException(status_code=403, detail="Head control-plane proxy token is not configured")
        presented_token = str(request.headers.get("x-ryurex-head-token") or "").strip()
        if presented_token != _HEAD_INTERNAL_TOKEN:
            raise HTTPException(status_code=403, detail="Invalid head control-plane token")
        forwarded_proto = str(request.headers.get("x-forwarded-proto") or "").split(",", 1)[0].strip().lower()
        if forwarded_proto and forwarded_proto != "https":
            raise HTTPException(status_code=403, detail="Head control-plane requires HTTPS at the trusted proxy")
        public_host = _request_public_host(request)
        if public_host and public_host not in _ALLOWED_PUBLIC_HOSTS:
            raise HTTPException(status_code=403, detail="Untrusted head control-plane host")
        if origin_host and origin_host not in _ALLOWED_PUBLIC_HOSTS:
            raise HTTPException(status_code=403, detail="Untrusted head control-plane origin")
        return

    if direct_host in _LOCALHOST_HOSTS or _is_docker_host_peer(direct_host):
        if origin_host and origin_host not in _LOCALHOST_HOSTS:
            raise HTTPException(status_code=403, detail="Untrusted local control-plane origin")
        return

    client_ip = _request_client_ip(request)
    if client_ip in _LOCALHOST_HOSTS:
        return

    raise HTTPException(status_code=403, detail="Head control-plane is restricted to localhost or a trusted proxy")


# ── routes: health / status ───────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok", "uptime_s": round(time.time() - _START_TIME, 1)}


@app.get("/status")
def status():
    return {
        "head": "running",
        "uptime_s": round(time.time() - _START_TIME, 1),
        "db_exists": DB_PATH.is_file(),
        "config_exists": CONFIG_PATH.is_file(),
        "auth_state_exists": AUTH_STATE_PATH.is_file(),
        "sync_state_exists": SYNC_STATE_PATH.is_file(),
    }


# ── routes: auth state ───────────────────────────────────────────────

@app.get("/auth/state")
def auth_state(request: Request):
    _require_control_plane_access(request)
    return _auth_service().get_state()


@app.get("/auth/presence")
def auth_presence(request: Request):
    _require_control_plane_access(request)
    return _auth_service().get_presence()


@app.post("/auth/unlock")
def auth_unlock(request: Request, payload: dict | None = Body(default=None)):
    _require_control_plane_access(request)
    payload = payload or {}
    api_key = str(payload.get("api_key") or "").strip()
    if api_key:
        # The desktop app sends its API key; unlock only after the key is verified (never on a bare claim).
        service = _auth_service()
        identity = _resolve_login_identity(api_key)
        if identity is not None:
            user_scope, owner = identity
            display_name = "" if owner == "operator" else owner
        else:
            remote_payload = service.verify_key_remote(api_key)
            if remote_payload is None:
                raise HTTPException(status_code=401, detail="Invalid API key")
            owner = str(
                remote_payload.get("label") or remote_payload.get("user") or remote_payload.get("display_name") or ""
            ).strip()
            user_scope = str(remote_payload.get("user_scope") or "").strip()
            if not user_scope.startswith("user:"):
                user_scope = user_scope_from_owner(owner or str(remote_payload.get("key_id") or ""))
            display_name = str(remote_payload.get("user") or remote_payload.get("display_name") or owner).strip()
        try:
            return service.unlock_with_verified_key(
                api_key, user_scope=user_scope, display_name=display_name, auth_mode="api_key"
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        return _auth_service().unlock(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/auth/remote/connect")
def auth_remote_connect(request: Request, payload: dict | None = Body(default=None)):
    _require_control_plane_access(request)
    try:
        return _auth_service().remote_connect(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/auth/remote/disconnect")
def auth_remote_disconnect(request: Request):
    _require_control_plane_access(request)
    return _auth_service().remote_disconnect()


@app.post("/auth/remote/base-url")
def auth_remote_base_url(request: Request, payload: dict | None = Body(default=None)):
    _require_control_plane_access(request)
    try:
        return _auth_service().set_base_url_choice(
            str((payload or {}).get("choice") or ""), str((payload or {}).get("url") or "")
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/auth/remote/validate")
def auth_remote_validate(request: Request):
    _require_control_plane_access(request)
    return _auth_service().validate_remote()


@app.get("/auth/remote/api-key-hint")
def auth_remote_api_key_hint(request: Request):
    _require_control_plane_access(request)
    return _auth_service().get_gui_config_key_hint()


@app.post("/auth/clear")
def auth_clear(request: Request):
    _require_control_plane_access(request)
    return _auth_service().clear()


@app.post("/auth/logout")
def auth_logout(request: Request):
    _require_control_plane_access(request)
    return _auth_service().lock()


# ── routes: sync state ───────────────────────────────────────────────

@app.get("/sync/state")
def sync_state(request: Request):
    _require_control_plane_access(request)
    """Return current VPS sync state from head/sync/sync_state.json."""
    data = _read_json(SYNC_STATE_PATH)
    if data is None:
        return {"connected": False, "reason": "no sync state file"}
    return data


@app.post("/sync/vps-sync")
def sync_vps_now(request: Request):
    """Operator-triggered local↔VPS profile sync (control-plane only).

    Uses the stored remote API key + the VPS base URL from GUI config, validated
    SSRF-safe, then reconciles the operator's local profile with the VPS by
    last-write-wins. The public per-user equivalent runs from each user's client.
    """
    _require_control_plane_access(request)
    user_scope = _require_profile_user_scope()
    api_key = _read_remote_api_key()
    if not api_key:
        raise HTTPException(status_code=400, detail="no remote API key stored")
    auth_service = _auth_service()
    base_url = auth_service._resolve_vps_base_url()
    if not base_url:
        raise HTTPException(status_code=400, detail="VPS base URL not available (Local is selected)")
    base_url_ok, base_url_error = auth_service._validate_remote_base_url(base_url)
    if not base_url_ok:
        raise HTTPException(status_code=400, detail=f"VPS base URL rejected: {base_url_error}")
    result = sync_profile_with_vps(
        api_key=api_key,
        base_url=base_url,
        local_user_scope=user_scope,
        db_path=_profile_db_path(),
    )
    if result.get("status") != "ok":
        raise HTTPException(status_code=502, detail=str(result.get("detail") or "VPS sync failed"))
    return result


# ── routes: config / runtime summary ─────────────────────────────────

@app.get("/config/summary")
def config_summary(request: Request):
    _require_control_plane_access(request)
    """Return head config and directory existence map."""
    cfg = _read_json(CONFIG_PATH)
    return {
        "config": cfg,
        "dirs": {
            "config": CONFIG_DIR.is_dir(),
            "data": DATA_DIR.is_dir(),
            "logs": LOG_DIR.is_dir(),
            "cache": CACHE_DIR.is_dir(),
            "auth": AUTH_DIR.is_dir(),
            "sync": SYNC_DIR.is_dir(),
        },
    }


@app.get("/api/v1/local/chart-validation")
def local_chart_validation_proxy(
    request: Request,
    item_id: int | None = None,
    item_name: str | None = None,
    timeframes: str | None = None,
    limit_items: int | None = None,
    status_filter: str | None = None,
    wait: bool = False,
    force: bool = False,
):
    _require_control_plane_access(request)
    params = {
        "item_id": item_id,
        "item_name": item_name,
        "timeframes": timeframes,
        "limit_items": limit_items,
        "status_filter": status_filter,
    }
    if wait:
        return _proxy_engine_local_get(
            "/api/v1/local/chart-validation",
            params=params,
        )

    job, created = _get_or_start_chart_validation_job(
        "/api/v1/local/chart-validation",
        params=params,
        force=force,
    )
    payload = _public_chart_validation_job_payload(job)
    payload["created"] = created
    return JSONResponse(
        status_code=202 if str(job.get("status") or "") in {"queued", "running"} else 200,
        content=payload,
    )


@app.get("/api/v1/local/chart-validation/jobs/{job_id}")
def local_chart_validation_job_status(request: Request, job_id: str):
    _require_control_plane_access(request)
    jobs, _, lock = _chart_validation_job_state()
    with lock:
        _prune_chart_validation_jobs()
        job = jobs.get(str(job_id))
        if job is None:
            raise HTTPException(status_code=404, detail="chart validation job not found")
        status = str(job.get("status") or "unknown")
        payload = _public_chart_validation_job_payload(
            job,
            include_result=status == "completed",
            include_error=status == "failed",
        )
    return JSONResponse(
        status_code=202 if status in {"queued", "running"} else 200,
        content=payload,
    )


# ── routes: canonical web profile state ──────────────────────────────

@app.get("/sync/favorites")
def sync_favorites_get(request: Request):
    _require_control_plane_access(request)
    user_scope = _require_profile_user_scope()
    profile = load_web_profile(user_scope, db_path=_profile_db_path())
    return {
        "status": "ok",
        "authenticated": True,
        "user_scope": profile["user_scope"],
        "favorites": list(profile.get("favorites") or []),
        "source": profile.get("source") or "v3",
        "last_write_origin": profile.get("last_write_origin") or "",
        "synced_at": profile.get("synced_at") or 0,
    }


@app.put("/sync/favorites")
def sync_favorites_put(request: Request, payload: dict[str, Any] | None = Body(default=None)):
    _require_control_plane_access(request)
    user_scope = _require_profile_user_scope()
    payload = payload or {}
    profile = upsert_web_profile(
        user_scope,
        db_path=_profile_db_path(),
        favorites=list(payload.get("favorites")) if isinstance(payload.get("favorites"), list) else [],
        source="v3",
        last_write_origin="head-sync-favorites",
    )
    return {
        "status": "ok",
        "authenticated": True,
        "user_scope": profile["user_scope"],
        "favorites": list(profile.get("favorites") or []),
        "source": profile.get("source") or "v3",
        "last_write_origin": profile.get("last_write_origin") or "",
        "synced_at": profile.get("synced_at") or 0,
    }


@app.get("/sync/blocklist")
def sync_blocklist_get(request: Request):
    _require_control_plane_access(request)
    user_scope = _require_profile_user_scope()
    profile = load_web_profile(user_scope, db_path=_profile_db_path())
    return {
        "status": "ok",
        "authenticated": True,
        "user_scope": profile["user_scope"],
        "rows": list(profile.get("blocklist") or []),
        "source": profile.get("source") or "v3",
        "last_write_origin": profile.get("last_write_origin") or "",
        "synced_at": profile.get("synced_at") or 0,
    }


@app.put("/sync/blocklist")
def sync_blocklist_put(request: Request, payload: dict[str, Any] | None = Body(default=None)):
    _require_control_plane_access(request)
    user_scope = _require_profile_user_scope()
    payload = payload or {}
    profile = upsert_web_profile(
        user_scope,
        db_path=_profile_db_path(),
        blocklist=list(payload.get("rows")) if isinstance(payload.get("rows"), list) else [],
        source="v3",
        last_write_origin="head-sync-blocklist",
    )
    return {
        "status": "ok",
        "authenticated": True,
        "user_scope": profile["user_scope"],
        "rows": list(profile.get("blocklist") or []),
        "source": profile.get("source") or "v3",
        "last_write_origin": profile.get("last_write_origin") or "",
        "synced_at": profile.get("synced_at") or 0,
    }

@app.get("/profile/web-config")
def profile_web_config_get(request: Request):
    _require_control_plane_access(request)
    user_scope = _require_profile_user_scope()
    payload = load_web_profile(user_scope, db_path=_profile_db_path())
    if _EDITION_CONTAINER:
        # Names this store for the desktop app's list sync. Empty until something is saved, and different after the
        # container's data was emptied, so missing items are then never taken for removed ones.
        payload["store_id"] = f"{user_scope}|{payload['created_at']}" if payload.get("created_at") else ""
    return {
        "status": "ok",
        "authenticated": True,
        **payload,
    }


@app.get("/profile/web-config/status")
def profile_web_config_status(request: Request):
    _require_control_plane_access(request)
    user_scope = _require_profile_user_scope()
    payload = get_web_profile_status(user_scope, db_path=_profile_db_path())
    return {
        "status": "ok",
        "authenticated": True,
        **payload,
    }


@app.post("/profile/web-config")
def profile_web_config_upsert(request: Request, payload: dict[str, Any] | None = Body(default=None)):
    _require_control_plane_access(request)
    user_scope = _require_profile_user_scope()
    payload = payload or {}
    profile = upsert_web_profile(
        user_scope,
        db_path=_profile_db_path(),
        favorites=list(payload.get("favorites")) if isinstance(payload.get("favorites"), list) else None,
        alerts=list(payload.get("alerts")) if isinstance(payload.get("alerts"), list) else None,
        blocklist=list(payload.get("blocklist")) if isinstance(payload.get("blocklist"), list) else None,
        live_price=dict(payload.get("live_price")) if isinstance(payload.get("live_price"), dict) else None,
        presets=dict(payload.get("presets")) if isinstance(payload.get("presets"), dict) else None,
        account_settings=dict(payload.get("account_settings")) if isinstance(payload.get("account_settings"), dict) else None,
        theme_settings=dict(payload.get("theme_settings")) if isinstance(payload.get("theme_settings"), dict) else None,
        intelligence_state=dict(payload.get("intelligence_state")) if isinstance(payload.get("intelligence_state"), dict) else None,
        chart_colors=dict(payload.get("chart_colors")) if isinstance(payload.get("chart_colors"), dict) else None,
        source="v3",
        last_write_origin="head-api",
    )
    return {
        "status": "ok",
        "authenticated": True,
        **profile,
    }


@app.post("/profile/web-config/backfill")
def profile_web_config_backfill(request: Request, payload: dict[str, Any] | None = Body(default=None)):
    _require_control_plane_access(request)
    user_scope = _require_profile_user_scope()
    payload = payload or {}
    force = bool(payload.get("force", False))
    current_status = get_web_profile_status(user_scope, db_path=_profile_db_path())
    if current_status.get("exists") and not force:
        existing = load_web_profile(user_scope, db_path=_profile_db_path())
        return {
            "status": "ok",
            "authenticated": True,
            "backfilled": False,
            **existing,
        }

    imported_at = int(time.time())
    profile = upsert_web_profile(
        user_scope,
        db_path=_profile_db_path(),
        favorites=list(payload.get("favorites")) if isinstance(payload.get("favorites"), list) else None,
        alerts=list(payload.get("alerts")) if isinstance(payload.get("alerts"), list) else None,
        blocklist=list(payload.get("blocklist")) if isinstance(payload.get("blocklist"), list) else None,
        live_price=dict(payload.get("live_price")) if isinstance(payload.get("live_price"), dict) else None,
        presets=dict(payload.get("presets")) if isinstance(payload.get("presets"), dict) else None,
        account_settings=dict(payload.get("account_settings")) if isinstance(payload.get("account_settings"), dict) else None,
        theme_settings=dict(payload.get("theme_settings")) if isinstance(payload.get("theme_settings"), dict) else None,
        intelligence_state=dict(payload.get("intelligence_state")) if isinstance(payload.get("intelligence_state"), dict) else None,
        source="legacy-backfill",
        imported_from_legacy_at=imported_at,
        last_write_origin="admin-backfill",
    )
    return {
        "status": "ok",
        "authenticated": True,
        "backfilled": True,
        **profile,
    }


# ── public user auth (API key → per-user session) ─────────────────────

import hmac as _hmac


def _read_remote_api_key() -> str | None:
    from head.paths import AUTH_REMOTE_SECRET_PATH
    if AUTH_REMOTE_SECRET_PATH.is_file():
        return AUTH_REMOTE_SECRET_PATH.read_text(encoding="utf-8").strip() or None
    return None


def _validate_api_key(api_key: str) -> bool:
    stored = _read_remote_api_key()
    if not stored:
        return False
    return _hmac.compare_digest(api_key.strip(), stored)


def _resolve_login_identity(api_key: str) -> tuple[str, str] | None:
    """Resolve a presented key to ``(user_scope, owner_label)`` or ``None``.

    Primary path: ask the engine (the canonical owner of the shared key
    registry, ``SHARED_API_KEYS_PATH``) via its localhost-only
    ``/internal/v1/auth/validate-key`` endpoint. head still derives the
    ``user_scope`` itself from the returned owner label via
    ``user_scope_from_owner`` — the engine's own ``user_scope`` format
    differs from head's and must not leak into head's sessions/profile data.

    If the engine can't be reached at all (down, not deployed, or a
    hermetic test with no engine process), fall back to head's own copy of
    the registry (``resolve_api_key_owner``) so behavior degrades gracefully
    rather than locking everyone out. When the engine IS reachable and gives
    a definitive answer, that answer is trusted over a possibly-stale local
    file — it does not fall through to the local registry.

    Independent of both: the single legacy operator key
    (``remote_api_key.txt``) for local/dev use, mapped to a stable
    ``user:operator`` scope — this is head-local only and not part of the
    engine's registry, so it's always checked as a last resort.
    """
    key = str(api_key or "").strip()
    if not key:
        return None

    status_code, payload = _post_engine_local_json(
        "/internal/v1/auth/validate-key", {"api_key": key}
    )
    if status_code == 200 and isinstance(payload, dict) and payload.get("valid"):
        owner = str(payload.get("label") or "").strip()
        if owner:
            return user_scope_from_owner(owner), owner
    elif status_code != 0:
        # Engine is reachable and gave a definitive "no" — trust it over a
        # possibly-stale local copy of the registry, but still allow the
        # head-local operator fallback below.
        if _validate_api_key(key):
            return user_scope_from_owner("operator"), "operator"
        return None

    # Engine unreachable — degrade to head's own local registry copy.
    owner = resolve_api_key_owner(key)
    if owner:
        return user_scope_from_owner(owner), owner
    if _validate_api_key(key):
        return user_scope_from_owner("operator"), "operator"
    return None


def _operator_user_scopes() -> set[str]:
    """user_scope values treated as the site operator.

    Always includes ``user:operator`` (the ``remote_api_key.txt`` fallback
    login). Additional scopes — e.g. ``user:discord:<id>`` for the operator's
    own Discord-issued key — are configured via ``RYUREX_OPERATOR_USER_SCOPES``
    (comma-separated) so the operator's Discord id never has to live in the
    public web bundle.
    """
    configured = {
        token.strip()
        for token in str(os.getenv("RYUREX_OPERATOR_USER_SCOPES", "")).split(",")
        if token.strip()
    }
    return configured | {"user:operator"}


def _is_operator_scope(user_scope: str) -> bool:
    return str(user_scope or "").strip() in _operator_user_scopes()


def _get_bearer_token(request: Request) -> str | None:
    auth_header = str(request.headers.get("authorization") or "").strip()
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return None


def _require_user_session(request: Request) -> dict:
    token = _get_bearer_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    session = validate_session(token, db_path=_profile_db_path())
    if session is None:
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    return session


@app.post("/api/v1/auth/login")
@app.post("/api/v1/auth/key-login")
def user_login(payload: dict | None = Body(default=None)):
    """Exchange an issued API key for a per-user session token.

    ``/api/v1/auth/key-login`` is an alias of this route, kept for parity
    with the engine's route name — the engine's own public key-login route
    remains in place for the desktop GUI/RuneLite plugin, which call it
    directly and don't go through head.
    """
    payload = payload or {}
    api_key = str(payload.get("api_key") or payload.get("token") or "").strip()
    if not api_key:
        raise HTTPException(status_code=400, detail="api_key is required")
    identity = _resolve_login_identity(api_key)
    if identity is None:
        raise HTTPException(status_code=401, detail="Invalid API key")
    user_scope, _owner = identity
    display_name = str(payload.get("display_name") or "").strip()
    session = create_session(
        api_key,
        display_name=display_name,
        db_path=_profile_db_path(),
        user_scope=user_scope,
    )
    return {
        "status": "ok",
        "authenticated": True,
        "session_token": session["session_token"],
        "user_scope": session["user_scope"],
        "display_name": session["display_name"],
        "expires_at": session["expires_at"],
        "is_operator": _is_operator_scope(session["user_scope"]),
    }


@app.post("/api/v1/auth/logout")
def user_logout(request: Request):
    token = _get_bearer_token(request)
    if token:
        revoke_session(token, db_path=_profile_db_path())
    return {"status": "logged_out"}


@app.get("/api/v1/auth/me")
def user_me(request: Request):
    session = _require_user_session(request)
    return {
        "status": "ok",
        "user_scope": session["user_scope"],
        "display_name": session["display_name"],
        "expires_at": session["expires_at"],
        "is_operator": _is_operator_scope(session["user_scope"]),
    }


@app.patch("/api/v1/auth/me")
def user_update_me(request: Request, payload: dict | None = Body(default=None)):
    session = _require_user_session(request)
    payload = payload or {}
    display_name = str(payload.get("display_name") or "").strip()
    if display_name:
        _update_session_display_name(
            session["session_token"], display_name, db_path=_profile_db_path()
        )
    return {
        "status": "ok",
        "user_scope": session["user_scope"],
        "display_name": display_name or session["display_name"],
        "is_operator": _is_operator_scope(session["user_scope"]),
    }


_ERASE_CONFIRM_PHRASE = "DELETE MY DATA"


def _export_for_scope(user_scope: str, display_name: str = "") -> dict:
    db_path = _profile_db_path()
    return {
        "status": "ok",
        "generated_at": int(time.time()),
        "account": {"user_scope": user_scope, "display_name": display_name},
        "web_profile": load_web_profile(user_scope, db_path=db_path),
        "sessions": list_sessions(user_scope, db_path=db_path),
        "notes": "Session tokens and key hashes are left out on purpose. Sessions expire after 30 days.",
    }


def _erase_scope(user_scope: str) -> dict:
    """Delete a user's profile and sessions here. Operator accounts are never erased through the API."""
    if _is_operator_scope(user_scope):
        raise HTTPException(status_code=403, detail="Operator accounts cannot be erased through the API")
    db_path = _profile_db_path()
    profiles = delete_web_profile(user_scope, db_path=db_path)
    sessions = delete_sessions_for_scope(user_scope, db_path=db_path)
    return {"status": "erased", "profiles_removed": profiles, "sessions_removed": sessions}


def _confirm_or_400(payload: dict | None) -> None:
    if str((payload or {}).get("confirm") or "").strip() != _ERASE_CONFIRM_PHRASE:
        raise HTTPException(status_code=400, detail=f'Send {{"confirm": "{_ERASE_CONFIRM_PHRASE}"}} to confirm')


@app.get("/api/v1/auth/me/export")
def user_export(request: Request):
    """Everything this service holds about the logged-in user (GDPR access and portability)."""
    session = _require_user_session(request)
    return _export_for_scope(session["user_scope"], session["display_name"])


@app.delete("/api/v1/auth/me")
def user_erase(request: Request, payload: dict | None = Body(default=None)):
    """Delete the logged-in user's profile and sessions here (GDPR erasure). Engine data is erased by its own route."""
    session = _require_user_session(request)
    _confirm_or_400(payload)
    return _erase_scope(session["user_scope"])


def _require_internal_service_call(request: Request) -> None:
    """For the Discord bot on the private Docker network: it must present the shared token, and the call must not have
    come through the public proxy (the site forwards /_head/* to this service, so a forwarded request is never trusted)."""
    if not _HEAD_INTERNAL_TOKEN:
        raise HTTPException(status_code=403, detail="Internal token is not configured")
    if _is_forwarded_request(request):
        raise HTTPException(status_code=403, detail="Not available through the public site")
    presented = str(request.headers.get("x-ryurex-head-token") or "").strip()
    if not _hmac.compare_digest(presented.encode("utf-8"), _HEAD_INTERNAL_TOKEN.encode("utf-8")):
        raise HTTPException(status_code=403, detail="Invalid internal token")


def _internal_scope(payload: dict | None) -> str:
    scope = str((payload or {}).get("user_scope") or "").strip()
    if not scope.startswith("user:"):
        raise HTTPException(status_code=400, detail="user_scope is required")
    return scope


@app.post("/internal/v1/users/export")
def internal_user_export(request: Request, payload: dict | None = Body(default=None)):
    _require_internal_service_call(request)
    return _export_for_scope(_internal_scope(payload))


@app.post("/internal/v1/users/erase")
def internal_user_erase(request: Request, payload: dict | None = Body(default=None)):
    _require_internal_service_call(request)
    _confirm_or_400(payload)
    return _erase_scope(_internal_scope(payload))


# ── public per-user sync routes ───────────────────────────────────────

@app.get("/api/v1/sync/bootstrap")
def user_sync_bootstrap(request: Request):
    session = _require_user_session(request)
    user_scope = session["user_scope"]
    profile = load_web_profile(user_scope, db_path=_profile_db_path())
    return {
        "status": "ok",
        "user_scope": user_scope,
        "display_name": session["display_name"],
        "server_time": int(time.time()),
        "favorites_count": len(profile.get("favorites") or []),
        "blocklist_count": len(profile.get("blocklist") or []),
        "alerts_count": len(profile.get("alerts") or []),
        "synced_at": profile.get("synced_at") or 0,
    }


@app.get("/api/v1/sync/favorites")
def user_sync_favorites_get(request: Request):
    session = _require_user_session(request)
    profile = load_web_profile(session["user_scope"], db_path=_profile_db_path())
    return {
        "status": "ok",
        "user_scope": session["user_scope"],
        "favorites": list(profile.get("favorites") or []),
        "synced_at": profile.get("synced_at") or 0,
    }


@app.put("/api/v1/sync/favorites")
def user_sync_favorites_put(request: Request, payload: dict | None = Body(default=None)):
    session = _require_user_session(request)
    payload = payload or {}
    profile = upsert_web_profile(
        session["user_scope"],
        db_path=_profile_db_path(),
        favorites=list(payload.get("favorites")) if isinstance(payload.get("favorites"), list) else [],
        source="v3-public",
        last_write_origin="user-sync-favorites",
    )
    return {
        "status": "ok",
        "user_scope": session["user_scope"],
        "favorites": list(profile.get("favorites") or []),
        "synced_at": profile.get("synced_at") or 0,
    }


@app.get("/api/v1/sync/blocklist")
def user_sync_blocklist_get(request: Request):
    session = _require_user_session(request)
    profile = load_web_profile(session["user_scope"], db_path=_profile_db_path())
    return {
        "status": "ok",
        "user_scope": session["user_scope"],
        "rows": list(profile.get("blocklist") or []),
        "synced_at": profile.get("synced_at") or 0,
    }


@app.put("/api/v1/sync/blocklist")
def user_sync_blocklist_put(request: Request, payload: dict | None = Body(default=None)):
    session = _require_user_session(request)
    payload = payload or {}
    profile = upsert_web_profile(
        session["user_scope"],
        db_path=_profile_db_path(),
        blocklist=list(payload.get("rows")) if isinstance(payload.get("rows"), list) else [],
        source="v3-public",
        last_write_origin="user-sync-blocklist",
    )
    return {
        "status": "ok",
        "user_scope": session["user_scope"],
        "rows": list(profile.get("blocklist") or []),
        "synced_at": profile.get("synced_at") or 0,
    }


@app.get("/api/v1/sync/preferences")
def user_sync_preferences_get(request: Request):
    session = _require_user_session(request)
    profile = load_web_profile(session["user_scope"], db_path=_profile_db_path())
    return {
        "status": "ok",
        "user_scope": session["user_scope"],
        "account_settings": dict(profile.get("account_settings") or {}),
        "theme_settings": dict(profile.get("theme_settings") or {}),
        "live_price": dict(profile.get("live_price") or {}),
        "presets": dict(profile.get("presets") or {}),
        "intelligence_state": dict(profile.get("intelligence_state") or {}),
        "chart_colors": dict(profile.get("chart_colors") or {}),
        "synced_at": profile.get("synced_at") or 0,
    }


@app.put("/api/v1/sync/preferences")
def user_sync_preferences_put(request: Request, payload: dict | None = Body(default=None)):
    session = _require_user_session(request)
    payload = payload or {}
    profile = upsert_web_profile(
        session["user_scope"],
        db_path=_profile_db_path(),
        account_settings=dict(payload["account_settings"]) if isinstance(payload.get("account_settings"), dict) else None,
        theme_settings=dict(payload["theme_settings"]) if isinstance(payload.get("theme_settings"), dict) else None,
        live_price=dict(payload["live_price"]) if isinstance(payload.get("live_price"), dict) else None,
        presets=dict(payload["presets"]) if isinstance(payload.get("presets"), dict) else None,
        intelligence_state=dict(payload["intelligence_state"]) if isinstance(payload.get("intelligence_state"), dict) else None,
        chart_colors=dict(payload["chart_colors"]) if isinstance(payload.get("chart_colors"), dict) else None,
        source="v3-public",
        last_write_origin="user-sync-preferences",
    )
    return {
        "status": "ok",
        "user_scope": session["user_scope"],
        "account_settings": dict(profile.get("account_settings") or {}),
        "theme_settings": dict(profile.get("theme_settings") or {}),
        "live_price": dict(profile.get("live_price") or {}),
        "presets": dict(profile.get("presets") or {}),
        "intelligence_state": dict(profile.get("intelligence_state") or {}),
        "chart_colors": dict(profile.get("chart_colors") or {}),
        "synced_at": profile.get("synced_at") or 0,
    }


@app.get("/api/v1/sync/item-alerts")
def user_sync_item_alerts_get(request: Request):
    session = _require_user_session(request)
    profile = load_web_profile(session["user_scope"], db_path=_profile_db_path())
    return {
        "status": "ok",
        "user_scope": session["user_scope"],
        "alerts": list(profile.get("alerts") or []),
        "synced_at": profile.get("synced_at") or 0,
    }


@app.put("/api/v1/sync/item-alerts")
def user_sync_item_alerts_put(request: Request, payload: dict | None = Body(default=None)):
    session = _require_user_session(request)
    payload = payload or {}
    incoming = list(payload.get("alerts")) if isinstance(payload.get("alerts"), list) else []
    # The engine knows the user's Discord role; ask it whether this save fits the role's alert limits.
    current = load_web_profile(session["user_scope"], db_path=_profile_db_path())
    status_code, verdict = _post_engine_local_json(
        "/internal/v1/alerts/check",
        {
            "head_scope": session["user_scope"],
            "existing": [a for a in (current.get("alerts") or []) if isinstance(a, dict)],
            "incoming": [a for a in incoming if isinstance(a, dict)],
        },
    )
    if status_code == 403 and isinstance(verdict, dict) and isinstance(verdict.get("detail"), dict):
        raise HTTPException(status_code=403, detail=verdict["detail"])
    if status_code not in (0, 200, 404):
        # An unreachable engine (0) or an engine without the check (404) does not block saving; a real error does.
        raise HTTPException(status_code=502, detail="could not check alert limits, try again")
    profile = upsert_web_profile(
        session["user_scope"],
        db_path=_profile_db_path(),
        alerts=incoming,
        source="v3-public",
        last_write_origin="user-sync-item-alerts",
    )
    return {
        "status": "ok",
        "user_scope": session["user_scope"],
        "alerts": list(profile.get("alerts") or []),
        "synced_at": profile.get("synced_at") or 0,
    }


@app.get("/api/v1/sync/me/limits")
def user_sync_me_limits(request: Request):
    """Role-based limits of the signed-in user (alert cap, usable condition fields), for the alerts page."""
    session = _require_user_session(request)
    profile = load_web_profile(session["user_scope"], db_path=_profile_db_path())
    used = len([a for a in (profile.get("alerts") or []) if isinstance(a, dict)])
    status_code, body = _post_engine_local_json(
        "/internal/v1/me/limits", {"head_scope": session["user_scope"], "alerts_used": used}
    )
    if status_code != 200 or not isinstance(body, dict):
        raise HTTPException(status_code=503, detail="limits unavailable")
    return body


@app.delete("/api/v1/sync/item-alerts/plugin/{item_id}")
def user_sync_plugin_alert_delete(item_id: int, request: Request):
    """Delete one plugin price alert of the signed-in user. The engine writes the tombstone in this user's plugin
    list (so the plugin and desktop app drop it and a stale re-send is ignored) and removes the mirrored row."""
    session = _require_user_session(request)
    if item_id <= 0 or item_id > 1_000_000:
        raise HTTPException(status_code=400, detail="bad item id")
    status_code, _payload = _post_engine_local_json(
        "/internal/v1/plugin/alerts/delete",
        {"head_scope": session["user_scope"], "item_id": item_id},
    )
    if status_code != 200:
        # Never pretend it is gone: the plugin copy would bring it back.
        raise HTTPException(status_code=502, detail="could not delete the alert, try again")
    profile = load_web_profile(session["user_scope"], db_path=_profile_db_path())
    alerts = list(profile.get("alerts") or [])
    kept = [a for a in alerts if not (isinstance(a, dict) and str(a.get("id") or "") == f"plugin-{item_id}")]
    if len(kept) != len(alerts):
        profile = upsert_web_profile(
            session["user_scope"],
            db_path=_profile_db_path(),
            alerts=kept,
            source="v3-public",
            last_write_origin="user-sync-plugin-alert-delete",
        )
    return {
        "status": "ok",
        "user_scope": session["user_scope"],
        "alerts": list(profile.get("alerts") or []),
        "synced_at": profile.get("synced_at") or 0,
    }


# ── per-user sync exchange (local ↔ VPS) ──────────────────────────────

def _profile_sync_snapshot(profile: dict[str, Any]) -> dict[str, Any]:
    """The syncable per-user resource set carried by pull/push."""
    return {
        "favorites": list(profile.get("favorites") or []),
        "blocklist": list(profile.get("blocklist") or []),
        "alerts": list(profile.get("alerts") or []),
        "account_settings": dict(profile.get("account_settings") or {}),
        "theme_settings": dict(profile.get("theme_settings") or {}),
        "live_price": dict(profile.get("live_price") or {}),
        "presets": dict(profile.get("presets") or {}),
        "intelligence_state": dict(profile.get("intelligence_state") or {}),
        "chart_colors": dict(profile.get("chart_colors") or {}),
    }


@app.post("/api/v1/sync/pull")
def user_sync_pull(request: Request, payload: dict | None = Body(default=None)):
    """Return the user's profile if it changed past the client's cursor.

    Body: ``{"since_version": int}``. Returns the server-owned ``version`` and,
    when ``version > since_version``, the full resource snapshot.
    """
    session = _require_user_session(request)
    payload = payload or {}
    since_version = max(0, _coerce_int(payload.get("since_version")))
    profile = load_web_profile(session["user_scope"], db_path=_profile_db_path())
    version = max(0, _coerce_int(profile.get("version")))
    changed = version > since_version
    result: dict[str, Any] = {
        "status": "ok",
        "user_scope": session["user_scope"],
        "version": version,
        "updated_at": max(0, _coerce_int(profile.get("updated_at"))),
        "server_time": int(time.time()),
        "changed": changed,
    }
    if changed:
        result["resources"] = _profile_sync_snapshot(profile)
    return result


@app.post("/api/v1/sync/push")
def user_sync_push(request: Request, payload: dict | None = Body(default=None)):
    """Apply a full resource snapshot with last-write-wins by version.

    Body: ``{"base_version": int, "resources": {...}}``. If the server moved past
    ``base_version`` since the client last pulled, returns ``409`` with the
    server's current state so the client can reconcile and retry.
    """
    session = _require_user_session(request)
    payload = payload or {}
    resources = payload.get("resources")
    if not isinstance(resources, dict):
        raise HTTPException(status_code=400, detail="resources object is required")
    base_version = max(0, _coerce_int(payload.get("base_version")))

    current = load_web_profile(session["user_scope"], db_path=_profile_db_path())
    current_version = max(0, _coerce_int(current.get("version")))

    if base_version < current_version:
        return JSONResponse(
            status_code=409,
            content={
                "status": "conflict",
                "user_scope": session["user_scope"],
                "version": current_version,
                "server_time": int(time.time()),
                "resources": _profile_sync_snapshot(current),
            },
        )

    profile = upsert_web_profile(
        session["user_scope"],
        db_path=_profile_db_path(),
        favorites=list(resources["favorites"]) if isinstance(resources.get("favorites"), list) else None,
        blocklist=list(resources["blocklist"]) if isinstance(resources.get("blocklist"), list) else None,
        alerts=list(resources["alerts"]) if isinstance(resources.get("alerts"), list) else None,
        account_settings=dict(resources["account_settings"]) if isinstance(resources.get("account_settings"), dict) else None,
        theme_settings=dict(resources["theme_settings"]) if isinstance(resources.get("theme_settings"), dict) else None,
        live_price=dict(resources["live_price"]) if isinstance(resources.get("live_price"), dict) else None,
        presets=dict(resources["presets"]) if isinstance(resources.get("presets"), dict) else None,
        intelligence_state=dict(resources["intelligence_state"]) if isinstance(resources.get("intelligence_state"), dict) else None,
        chart_colors=dict(resources["chart_colors"]) if isinstance(resources.get("chart_colors"), dict) else None,
        source="v3-public",
        last_write_origin="user-sync-push",
    )
    return {
        "status": "ok",
        "user_scope": session["user_scope"],
        "version": max(0, _coerce_int(profile.get("version"))),
        "updated_at": max(0, _coerce_int(profile.get("updated_at"))),
        "server_time": int(time.time()),
        "resources": _profile_sync_snapshot(profile),
    }
