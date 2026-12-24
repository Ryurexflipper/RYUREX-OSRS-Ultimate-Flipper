#!/usr/bin/env python3
from __future__ import annotations

import json
import logging
import os
import signal
import sqlite3
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List

import requests

# Layout: apps/ryurex-v3/gui/app/backend/local_paper_fleet.py
PROJECT_ROOT = Path(__file__).resolve().parents[2]  # gui/
BASE_DIR = Path(__file__).resolve().parent.parent  # gui/app/
BACKEND_DIR = Path(__file__).resolve().parent  # gui/app/backend/ (paper_trader, fleet_collector)

for _path in (PROJECT_ROOT, BASE_DIR, BACKEND_DIR):
    _str_path = str(_path)
    if _str_path not in sys.path:
        sys.path.insert(0, _str_path)

try:
    from app.auth_presence import load_head_auth_presence
except Exception:
    from auth_presence import load_head_auth_presence  # type: ignore

DATA_DIR = BASE_DIR / "data"
CONFIG_DIR = BASE_DIR / "config"
CACHE_DIR = DATA_DIR / "cache"

LOGS_DIR = Path(os.environ.get("RYUREX_LOG_DIR") or BASE_DIR / "logs")

for p in (DATA_DIR, CONFIG_DIR, CACHE_DIR, LOGS_DIR):
    p.mkdir(parents=True, exist_ok=True)

from paper_trader import PaperTrader  # type: ignore

DEFAULT_CONFIG: Dict[str, Any] = {
    "fleet_db_path": "data/local_paper_fleet.db",
    "discord_auth_required": True,
    "discord_auth_cache": "data/cache/discord_auth_session.json",
    "discord_auth_ttl_hours": 6,
    "api_key_fallback": "",
    "fleet": [
        {
            "label": "local_core_50m",
            "budget_gp": 50_000_000,
            "interval_sec": 300,
            "min_vol": 200,
            "min_roi": 0.3,
            "min_est_profit": 100_000,
            "volume_cap_pct": 0.33,
        }
    ],
    "sync": {
        "enabled": False,
        "base_url": "http://127.0.0.1:3420",
        "api_key": "",
        "interval_sec": 60,
        "pull_enabled": True,
        "push_enabled": True,
        "limit_runs": 500,
        "limit_trades": 10000,
    },
}

LOG = logging.getLogger("RYUREX.LocalFleet")
if not LOG.handlers:
    LOG.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [FLEET] %(levelname)s %(message)s")
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    LOG.addHandler(sh)
    fh = logging.FileHandler(str(LOGS_DIR / "local_paper_fleet.log"), encoding="utf-8")
    fh.setFormatter(fmt)
    LOG.addHandler(fh)


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = dict(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def _load_config() -> Dict[str, Any]:
    cfg_path = CONFIG_DIR / "local_paper_fleet_config.json"
    if not cfg_path.exists():
        cfg_path.write_text(json.dumps(DEFAULT_CONFIG, indent=2), encoding="utf-8")
        return dict(DEFAULT_CONFIG)
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        return _deep_merge(DEFAULT_CONFIG, raw if isinstance(raw, dict) else {})
    except Exception:
        LOG.exception("Failed parsing local_paper_fleet_config.json, using defaults")
        return dict(DEFAULT_CONFIG)


def _is_discord_auth_valid(cfg: Dict[str, Any]) -> bool:
    head_presence = load_head_auth_presence(logger=LOG, log_level="debug") or {}
    local_presence = head_presence.get("local") if isinstance(head_presence, dict) else None
    if isinstance(local_presence, dict):
        return bool(local_presence.get("unlocked"))

    cache_rel = str(cfg.get("discord_auth_cache", "data/cache/discord_auth_session.json"))
    cache_path = PROJECT_ROOT / cache_rel
    if not cache_path.exists():
        cache_path = BASE_DIR / cache_rel
    if not cache_path.exists():
        return False
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        auth_ok = bool(data.get("auth_success", False))
        auth_ts = int(data.get("authenticated_at", 0) or 0)
        ttl_h = max(1, int(cfg.get("discord_auth_ttl_hours", 6) or 6))
        return auth_ok and auth_ts > 0 and (time.time() - auth_ts) < (ttl_h * 3600)
    except Exception:
        return False


def _table_columns(conn: sqlite3.Connection, table_name: str) -> List[str]:
    cur = conn.cursor()
    cur.execute(f"PRAGMA table_info({table_name})")
    return [str(r[1]) for r in cur.fetchall() if len(r) > 1]


def _upsert_rows(conn: sqlite3.Connection, table_name: str, rows: List[Dict[str, Any]], columns: List[str]) -> int:
    if not rows or not columns:
        return 0
    existing = _table_columns(conn, table_name)
    use_cols = [c for c in columns if c in existing]
    if not use_cols:
        return 0
    placeholders = ", ".join(["?"] * len(use_cols))
    col_csv = ", ".join(use_cols)
    sql = f"INSERT OR REPLACE INTO {table_name} ({col_csv}) VALUES ({placeholders})"
    payload = [tuple(row.get(c) for c in use_cols) for row in rows]
    conn.executemany(sql, payload)
    return len(payload)


class LocalFleetRunner:
    def __init__(self, cfg: Dict[str, Any]) -> None:
        self.cfg = cfg
        self.stop_flag = threading.Event()
        self.agents: List[PaperTrader] = []
        self.agent_threads: List[threading.Thread] = []

        db_rel = str(cfg.get("fleet_db_path", "data/local_paper_fleet.db"))
        self.db_path = Path(db_rel) if Path(db_rel).is_absolute() else BASE_DIR / db_rel
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self.sync_state_path = DATA_DIR / "local_paper_fleet_sync_state.json"
        self.sync_state = self._load_sync_state()

    def _load_sync_state(self) -> Dict[str, int]:
        if not self.sync_state_path.exists():
            return {"pull_run_id": 0, "pull_trade_id": 0, "push_run_id": 0, "push_trade_id": 0}
        try:
            data = json.loads(self.sync_state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {
                    "pull_run_id": int(data.get("pull_run_id", 0) or 0),
                    "pull_trade_id": int(data.get("pull_trade_id", 0) or 0),
                    "push_run_id": int(data.get("push_run_id", 0) or 0),
                    "push_trade_id": int(data.get("push_trade_id", 0) or 0),
                }
        except Exception:
            LOG.exception("Failed reading sync state, resetting")
        return {"pull_run_id": 0, "pull_trade_id": 0, "push_run_id": 0, "push_trade_id": 0}

    def _save_sync_state(self) -> None:
        self.sync_state_path.write_text(json.dumps(self.sync_state, indent=2), encoding="utf-8")

    def _validate_auth(self) -> None:
        if self.cfg.get("server_mode"):
            # Always-on VPS container: no desktop user to log in. Never set by the desktop GUI.
            LOG.info("Server mode: API-key login not used (VPS fleet).")
            return
        discord_required = bool(self.cfg.get("discord_auth_required", True))
        api_key = str(self.cfg.get("api_key_fallback", "") or "").strip()
        if not discord_required:
            return
        if _is_discord_auth_valid(self.cfg):
            LOG.info("API-key login verified.")
            return
        if api_key:
            LOG.warning("No API-key login session; using api_key_fallback.")
            return
        raise RuntimeError("Not logged in with an API key and no api_key_fallback configured.")

    def _build_agent(self, entry: Dict[str, Any]) -> PaperTrader:
        label = str(entry.get("label", "fleet_run")).strip() or "fleet_run"
        budget_gp = int(entry.get("budget_gp", 50_000_000) or 50_000_000)
        interval = int(entry.get("interval_sec", 300) or 300)
        min_vol = int(entry.get("min_vol", 200) or 200)
        min_roi = float(entry.get("min_roi", 0.3) or 0.3)
        volume_cap_pct = float(entry.get("volume_cap_pct", 0.33) or 0.33)
        filters: Dict[str, Any] = {
            "min_vol_24h": max(0, min_vol),
            "min_roi": max(0.0, min_roi),
            "volume_cap_pct": min(1.0, max(0.01, volume_cap_pct)),
        }
        for source_key, target_key in (
            ("min_profit_unit", "min_profit_unit"),
            ("min_est_profit", "min_est_profit"),
            ("max_est_profit", "max_est_profit"),
            ("max_data_age_min", "max_data_age_min"),
        ):
            if entry.get(source_key) is not None:
                filters[target_key] = int(entry.get(source_key) or 0)
        if entry.get("aggr") is not None:
            filters["aggr"] = float(entry.get("aggr") or 0.0)
        if entry.get("use_tax") is not None:
            filters["use_tax"] = bool(entry.get("use_tax"))
        # Fleet collector entries carry their full style filter set (see fleet_collector.style_filters).
        extra = entry.get("filters")
        if isinstance(extra, dict):
            filters.update(extra)
        return PaperTrader(
            budget_gp=budget_gp,
            label=label,
            db_path=str(self.db_path),
            cycle_interval=max(30, interval),
            filters=filters,
        )

    def start_agents(self) -> None:
        fleet = self.cfg.get("fleet", [])
        if not isinstance(fleet, list) or not fleet:
            raise RuntimeError("No fleet presets configured.")

        claims = None
        if self.cfg.get("exclusive_items"):
            from paper_trader import ItemClaims  # type: ignore
            claims = ItemClaims()
        for entry in fleet:
            if not isinstance(entry, dict):
                continue
            agent = self._build_agent(entry)
            if claims is not None:
                agent.shared_claims = claims  # one item belongs to one fleet at a time
                claims.run_ids.append(agent.run_id)
            thread = threading.Thread(target=agent.run_forever, daemon=True)
            thread.start()
            self.agents.append(agent)
            self.agent_threads.append(thread)
            LOG.info("Started fleet preset '%s' (run_id=%s)", agent.label, agent.run_id)

    def stop_agents(self) -> None:
        for agent in self.agents:
            try:
                agent.stop()
            except Exception:
                LOG.exception("Failed stopping fleet agent")

    def _sync_headers(self) -> Dict[str, str]:
        key = str(self.cfg.get("sync", {}).get("api_key", "") or "").strip() or str(self.cfg.get("api_key_fallback", "") or "").strip()
        return {"X-API-Key": key} if key else {}

    def _sync_pull(self, base_url: str, headers: Dict[str, str], sync_cfg: Dict[str, Any]) -> None:
        params = {
            "since_run_id": int(self.sync_state.get("pull_run_id", 0)),
            "since_trade_id": int(self.sync_state.get("pull_trade_id", 0)),
            "limit_runs": int(sync_cfg.get("limit_runs", 500)),
            "limit_trades": int(sync_cfg.get("limit_trades", 10000)),
        }
        res = requests.get(f"{base_url}/api/v1/sync/paper-trader", headers=headers, params=params, timeout=20)
        res.raise_for_status()
        data = res.json() if isinstance(res.json(), dict) else {}

        runs = list(data.get("runs", []) or [])
        trades = list(data.get("trades", []) or [])
        runs_cols = list(data.get("runs_columns", []) or [])
        trades_cols = list(data.get("trades_columns", []) or [])

        with sqlite3.connect(str(self.db_path)) as conn:
            added_runs = _upsert_rows(conn, "paper_trader_runs", runs, runs_cols)
            added_trades = _upsert_rows(conn, "paper_trades", trades, trades_cols)
            conn.commit()

        self.sync_state["pull_run_id"] = int(data.get("max_run_id", self.sync_state["pull_run_id"]))
        self.sync_state["pull_trade_id"] = int(data.get("max_trade_id", self.sync_state["pull_trade_id"]))
        self._save_sync_state()
        LOG.info("SYNC PULL: runs=%d trades=%d", added_runs, added_trades)

    def _read_local_delta(self, since_run_id: int, since_trade_id: int, limit_runs: int, limit_trades: int) -> Dict[str, Any]:
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            run_cols = _table_columns(conn, "paper_trader_runs")
            trade_cols = _table_columns(conn, "paper_trades")
            if not run_cols or not trade_cols:
                return {
                    "runs": [], "trades": [], "runs_columns": run_cols, "trades_columns": trade_cols,
                    "max_run_id": since_run_id, "max_trade_id": since_trade_id,
                }

            cur = conn.cursor()
            cur.execute(
                f"SELECT {', '.join(run_cols)} FROM paper_trader_runs WHERE id > ? ORDER BY id ASC LIMIT ?",
                (max(0, since_run_id), max(1, limit_runs)),
            )
            run_rows = [dict(r) for r in cur.fetchall()]

            cur.execute(
                f"SELECT {', '.join(trade_cols)} FROM paper_trades WHERE id > ? ORDER BY id ASC LIMIT ?",
                (max(0, since_trade_id), max(1, limit_trades)),
            )
            trade_rows = [dict(r) for r in cur.fetchall()]

        max_run_id = max([since_run_id] + [int(r.get("id", 0) or 0) for r in run_rows])
        max_trade_id = max([since_trade_id] + [int(t.get("id", 0) or 0) for t in trade_rows])
        return {
            "runs": run_rows,
            "trades": trade_rows,
            "runs_columns": run_cols,
            "trades_columns": trade_cols,
            "max_run_id": max_run_id,
            "max_trade_id": max_trade_id,
        }

    def _sync_push(self, base_url: str, headers: Dict[str, str], sync_cfg: Dict[str, Any]) -> None:
        delta = self._read_local_delta(
            since_run_id=int(self.sync_state.get("push_run_id", 0)),
            since_trade_id=int(self.sync_state.get("push_trade_id", 0)),
            limit_runs=int(sync_cfg.get("limit_runs", 500)),
            limit_trades=int(sync_cfg.get("limit_trades", 10000)),
        )
        if not delta["runs"] and not delta["trades"]:
            return

        res = requests.post(
            f"{base_url}/api/v1/sync/paper-trader/push",
            headers=headers,
            json={
                "runs": delta["runs"],
                "trades": delta["trades"],
                "runs_columns": delta["runs_columns"],
                "trades_columns": delta["trades_columns"],
            },
            timeout=30,
        )
        res.raise_for_status()
        self.sync_state["push_run_id"] = int(delta["max_run_id"])
        self.sync_state["push_trade_id"] = int(delta["max_trade_id"])
        self._save_sync_state()
        LOG.info("SYNC PUSH: runs=%d trades=%d", len(delta["runs"]), len(delta["trades"]))

    def sync_loop(self) -> None:
        sync_cfg = dict(self.cfg.get("sync", {}) or {})
        if not bool(sync_cfg.get("enabled", False)):
            LOG.info("Remote sync disabled.")
            return

        base_url = str(sync_cfg.get("base_url", "") or "").strip().rstrip("/")
        if not base_url:
            LOG.warning("Remote sync enabled but base_url is empty.")
            return

        interval = max(10, int(sync_cfg.get("interval_sec", 60) or 60))
        headers = self._sync_headers()

        LOG.info("Remote sync loop started (%ss) -> %s", interval, base_url)
        while not self.stop_flag.is_set():
            try:
                if bool(sync_cfg.get("pull_enabled", True)):
                    self._sync_pull(base_url, headers, sync_cfg)
                if bool(sync_cfg.get("push_enabled", True)):
                    self._sync_push(base_url, headers, sync_cfg)
            except Exception as exc:
                LOG.warning("Remote sync cycle failed: %s", exc)
            self.stop_flag.wait(interval)

    def run(self) -> None:
        self._validate_auth()
        self.start_agents()
        on_started = getattr(self, "on_started", None)
        if callable(on_started):
            try:
                on_started()
            except Exception:
                LOG.exception("Could not record the fleet collector plan")

        sync_thread = threading.Thread(target=self.sync_loop, daemon=True)
        sync_thread.start()

        def _stop(_sig=None, _frm=None):
            LOG.info("Shutdown signal received; stopping local fleet...")
            self.stop_flag.set()
            self.stop_agents()

        signal.signal(signal.SIGINT, _stop)
        signal.signal(signal.SIGTERM, _stop)
        if hasattr(signal, "SIGBREAK"):  # Ctrl+Break in the Windows console
            signal.signal(signal.SIGBREAK, _stop)

        # The desktop GUI asks for a clean stop by creating this file (Windows has no
        # SIGTERM between processes; Popen.terminate() there is a hard kill).
        stop_file = os.environ.get("RYUREX_FLEET_STOP_FILE", "").strip()
        if stop_file and os.path.exists(stop_file):
            os.remove(stop_file)

        while not self.stop_flag.is_set():
            if stop_file and os.path.exists(stop_file):
                LOG.info("Stop file found (%s); stopping local fleet...", stop_file)
                _stop()
                try:
                    os.remove(stop_file)
                except OSError:
                    pass
                break
            time.sleep(1.0)

        # Let each agent finish its current cycle (daemon threads die with the process).
        for thread in self.agent_threads:
            thread.join(timeout=15)
        LOG.info("Local fleet stopped.")


def _apply_collector_plan(cfg: Dict[str, Any], plan_path: str) -> Dict[str, Any]:
    """Fleet collector mode: replace the configured fleet list (in memory only) with N styled fleets.

    The plan file holds {"fleets": N, "capital_gp": C}; styles are picked from live market data. The user's
    config file is never rewritten. The chosen plan is written next to the plan file as *.chosen.json so the
    GUI can show what was picked.
    """
    import paper_trader as pt  # type: ignore
    from fleet_collector import plan_fleet_entries  # type: ignore

    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    entries, counts = plan_fleet_entries(plan, pt._fetch_mapping(), pt._fetch_latest(), pt._fetch_1h())
    out = dict(cfg)
    out["fleet"] = entries
    out["sync"] = dict(cfg.get("sync", {}) or {}, enabled=False)  # collector results stay local
    LOG.info("Fleet collector plan: %d fleets x %s gp, candidates %s", len(entries), f"{entries[0]['budget_gp']:,}", counts)
    return out


def _write_chosen_plan(plan_path: str, runner: "LocalFleetRunner", cfg: Dict[str, Any]) -> None:
    chosen = {
        "started_at": int(time.time()),
        "pid": os.getpid(),
        "fleets": [
            {"label": a.label, "run_id": a.run_id, "capital_gp": a.budget_gp, "style": e.get("style")}
            for a, e in zip(runner.agents, cfg.get("fleet", []))
        ],
    }
    Path(plan_path).with_suffix(".chosen.json").write_text(json.dumps(chosen, indent=2), encoding="utf-8")


def _apply_server_mode(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Always-on VPS fleet (RYUREX_FLEET_SERVER=1): fleets, capital and DB come from env, styles split equally.

    Writes the plan request next to the DB and reuses the collector plan path, so the VPS runs the exact same
    fleet logic as the desktop Fleet Collector.
    """
    from fleet_collector import write_plan_request  # type: ignore

    db_path = os.environ.get("RYUREX_FLEET_DB", "").strip() or "/app/data/vps_paper_fleet.db"
    fleets = int(os.environ.get("RYUREX_FLEET_SERVER_FLEETS", "8") or 8)
    capital = int(os.environ.get("RYUREX_FLEET_SERVER_CAPITAL_GP", "250000000") or 250_000_000)
    # hold_target fleets are part of the fleet count (0 = none); the rest keep the usual style split
    hold = int(os.environ.get("RYUREX_FLEET_SERVER_HOLD_FLEETS", "0") or 0)
    plan_path = str(Path(db_path).with_name("vps_fleet_plan.json"))
    write_plan_request(plan_path, fleets, capital, hold_fleets=hold)
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    plan["split"] = "equal"
    Path(plan_path).write_text(json.dumps(plan, indent=2), encoding="utf-8")
    out = _apply_collector_plan(dict(cfg, fleet_db_path=db_path, server_mode=True), plan_path)
    out["server_plan_path"] = plan_path
    out["exclusive_items"] = True
    return out


def _proven_loop(runner: "LocalFleetRunner", every_sec: int) -> None:
    try:
        from proven_flips import refresh_proven  # type: ignore
    except ImportError:  # VPS-only module (apps/VPS/runtime/tracker): feature off in the public tree
        LOG.info("proven_flips module not installed; proven refresh disabled.")
        return

    while not runner.stop_flag.wait(every_sec):
        try:
            n = refresh_proven(str(runner.db_path))
            LOG.info("Proven flips refreshed: %d item(s) pass the strict rule.", n)
        except Exception:
            LOG.exception("Proven flips refresh failed")


def _tracker_loop(runner: "LocalFleetRunner") -> None:
    """Watchlist tracker (VPS server mode): many items, one simulated flip each, checked every few minutes."""
    try:
        from watchlist_tracker import WatchlistTracker  # type: ignore
    except ImportError:  # VPS-only module (apps/VPS/runtime/tracker): feature off in the public tree
        LOG.info("watchlist_tracker module not installed; tracker disabled.")
        return

    tracker = WatchlistTracker(
        str(runner.db_path),
        max_items=int(os.environ.get("RYUREX_TRACKER_MAX_ITEMS", "1000") or 1000),
    )
    every = int(os.environ.get("RYUREX_TRACKER_INTERVAL_SEC", "900") or 900)
    while not runner.stop_flag.is_set():
        try:
            tracker.run_cycle()
        except Exception:
            LOG.exception("Watchlist tracker cycle failed")
        if runner.stop_flag.wait(every):
            break


def main() -> int:
    cfg = _load_config()
    plan_path = os.environ.get("RYUREX_FLEET_COLLECTOR_PLAN", "").strip()
    server = os.environ.get("RYUREX_FLEET_SERVER", "").strip() == "1"
    if server:
        cfg = _apply_server_mode(cfg)
        plan_path = cfg["server_plan_path"]
    elif plan_path:
        cfg = _apply_collector_plan(cfg, plan_path)
    runner = LocalFleetRunner(cfg)
    if server:
        every = int(os.environ.get("RYUREX_PROVEN_REFRESH_SEC", "600") or 600)
        threading.Thread(target=_proven_loop, args=(runner, every), daemon=True).start()
        if os.environ.get("RYUREX_TRACKER", "1").strip() != "0":
            threading.Thread(target=_tracker_loop, args=(runner,), daemon=True).start()
    if plan_path:
        runner.on_started = lambda: _write_chosen_plan(plan_path, runner, cfg)
    runner.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
