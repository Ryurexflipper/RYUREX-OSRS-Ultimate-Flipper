"""The flip exchange between the desktop app and the engine in its own Docker container.

The engine only adds this route when RYUREX_EDITION_CONTAINER=1, which only the compose file of an edition sets. It does
not exist on the public server, in the public container and in the engine the app starts itself. It writes to the main
flips table, so a caller needs all of: this PC, no proxy or browser in between, and the edition's service key.
"""
from __future__ import annotations

import hmac
import os
import sqlite3
from contextlib import closing
from typing import Any, Callable, Dict

from fastapi import Body, FastAPI, HTTPException, Request

from app.backend import container_sync

_NOT_DIRECT = ("x-forwarded-for", "x-forwarded-host", "x-real-ip", "forwarded", "origin", "referer", "sec-fetch-site")


def enabled() -> bool:
    return os.environ.get(container_sync.CONTAINER_ENV) == "1"


def register(app: FastAPI, db_path: str, is_this_pc: Callable[[str], bool]) -> None:
    def _check(request: Request) -> None:
        expected = os.environ.get("RYUREX_API_KEYS", "").strip()
        given = request.headers.get("x-api-key", "").strip()
        direct = is_this_pc(str(getattr(request.client, "host", "") or ""))
        if not direct or any(request.headers.get(name) for name in _NOT_DIRECT):
            raise HTTPException(status_code=403, detail="Only the desktop app on this PC can use this")
        if len(expected) < 32 or not hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8")):
            raise HTTPException(status_code=403, detail="Invalid service key")

    @app.get(container_sync.ROUTE)
    def container_sync_status(request: Request) -> Dict[str, Any]:
        _check(request)
        return {"status": "ok"}

    @app.post(container_sync.ROUTE)
    def container_sync_flips(request: Request, payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
        _check(request)
        with closing(sqlite3.connect(db_path, timeout=20.0)) as conn:
            return container_sync.answer_app(conn, payload)
