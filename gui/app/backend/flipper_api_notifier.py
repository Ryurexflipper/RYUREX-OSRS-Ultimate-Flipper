from __future__ import annotations

import datetime as dt
import logging
import sqlite3
import threading
import time
from queue import Empty, Queue
from typing import Any, Dict, List

import os
import requests
import requests_cache


try:
    from app.backend import hcw  # HCW: which economies exist and where their feeds are
except ImportError:  # flat import layout
    import hcw  # type: ignore

BASE = "https://prices.runescape.wiki/api/v1/osrs"  # main game; kept for older imports

# HCW: the economy every get_json() call reads. Held in the process environment on purpose: this module is imported
# twice in the GUI (as app.backend.flipper_api_notifier and as the flat flipper_api_notifier the tab modules use), and
# two module objects must still agree on the world.
_ENV_KEY = "RYUREX_ACTIVE_WORLD"
# the v2 Hardcore feed takes `lookback` where the main feed takes `timestep`
_V2_LOOKBACK = {"5m": "24h", "1h": "7d", "6h": "30d", "24h": "30d"}


def set_world(world: str) -> str:
    """Point every get_json() call at the main game ("main") or Hardcore Worlds ("hc"). Returns the world in use."""
    try:
        w = hcw.normalize_world(world)
    except ValueError:
        w = "main"
    os.environ[_ENV_KEY] = w
    return w


def current_world() -> str:
    return os.environ.get(_ENV_KEY, "main")


def _world_path(path: str) -> str:
    """HCW: translate main-feed paths to the Hardcore feed's (timeseries uses lookback instead of timestep)."""
    if current_world() == "main" or not path.startswith("timeseries"):
        return path
    from urllib.parse import parse_qs
    q = parse_qs(path.split("?", 1)[1]) if "?" in path else {}
    item = (q.get("id") or [""])[0]
    return f"timeseries?id={item}&lookback={_V2_LOOKBACK.get((q.get('timestep') or ['1h'])[0], '7d')}"


def get_json(path: str, ua: str) -> Dict[str, Any]:
    """Fetch JSON from OSRS wiki API with comprehensive error handling."""
    try:
        base = BASE if current_world() == "main" else hcw.feed_base(current_world())
        with requests_cache.disabled():
            response = requests.get(f"{base}/{_world_path(path)}", headers={"User-Agent": ua}, timeout=30)
        response.raise_for_status()
        return response.json()
    except requests.Timeout:
        logging.error("API request timeout for %s", path)
        return {}
    except requests.HTTPError as error:
        logging.error("HTTP error %s for %s", error.response.status_code, path)
        return {}
    except requests.RequestException as error:
        logging.error("Request exception for %s: %s", path, error)
        return {}
    except ValueError as error:
        logging.error("JSON decode error for %s: %s", path, error)
        return {}
    except (sqlite3.ProgrammingError, sqlite3.OperationalError) as error:
        logging.warning("requests_cache DB error for %s (cache closed?): %s", path, error)
        return {}
    except Exception as error:
        logging.exception("Unexpected error fetching %s: %s", path, error)
        return {}


class DiscordNotifier:
    """Handle Discord webhook notifications for price alerts, flip completions, and profit milestones."""

    def send_custom_message(
        self,
        title: str,
        description: str,
        color: int = 0x0099FF,
        fields: List[Dict] = None,
        thumbnail_url: str = "",
        url: str = "",
        content: str = "",
    ):
        """Send custom notification message."""
        if not self.webhook_url:
            return

        embed = {
            "title": title,
            "description": description,
            "color": color,
            "fields": fields or [],
            "timestamp": dt.datetime.utcnow().isoformat(),
        }
        if thumbnail_url:
            embed["thumbnail"] = {"url": thumbnail_url}
        if url:
            embed["url"] = url

        payload = {"embeds": [embed]}
        if content:
            payload["content"] = str(content)
        self.notification_queue.put(payload)

    def __init__(self, webhook_url: str = "", max_retries: int = 3, timeout: float = 10.0):
        self.webhook_url = webhook_url
        self.max_retries = max_retries
        self.timeout = timeout
        self.notification_queue = Queue()
        self.worker_thread = None
        self.running = False

    def start(self):
        """Start the notification worker thread."""
        if not self.webhook_url:
            return
        self.running = True
        self.worker_thread = threading.Thread(target=self._worker, daemon=True)
        self.worker_thread.start()

    def stop(self):
        """Stop the notification worker thread."""
        self.running = False
        if self.worker_thread and self.worker_thread.is_alive():
            self.notification_queue.put(None)
            self.worker_thread.join(timeout=2)

    def _worker(self):
        """Background worker that sends queued notifications."""
        while self.running:
            try:
                notification = self.notification_queue.get(timeout=1)
                if notification is None:
                    break
                self._send_webhook(notification)
            except Empty:
                continue
            except Exception as error:
                logging.exception("Unexpected error in Discord notifier worker: %s", error)
                continue

    def _send_webhook(self, payload: Dict[str, Any]) -> bool:
        """Send notification to Discord webhook with retry logic."""
        for attempt in range(self.max_retries):
            try:
                response = requests.post(self.webhook_url, json=payload, timeout=self.timeout)
                if response.status_code in [200, 204]:
                    return True
                time.sleep(0.5 * (attempt + 1))
            except Exception as error:
                if attempt == self.max_retries - 1:
                    logging.error("Failed to send Discord notification: %s", error)
                time.sleep(0.5 * (attempt + 1))
        return False

    def send_price_alert(self, item_name: str, current_price: int, alert_price: int,
                        alert_type: str = "BUY"):
        """Send price alert notification."""
        if not self.webhook_url:
            return

        color = 0x00FF00 if alert_type == "BUY" else 0xFF0000

        embed = {
            "title": f"💰 Price Alert - {item_name}",
            "description": f"{alert_type} opportunity detected!",
            "color": color,
            "fields": [
                {"name": "Current Price", "value": f"{current_price:,} gp", "inline": True},
                {"name": "Alert Price", "value": f"{alert_price:,} gp", "inline": True},
                {"name": "Difference", "value": f"{abs(current_price - alert_price):,} gp", "inline": True},
                {"name": "Timestamp", "value": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "inline": False},
            ],
        }

        payload = {"embeds": [embed]}
        self.notification_queue.put(payload)

    def send_flip_completed(self, item_name: str, buy_price: int, sell_price: int,
                           quantity: int, profit: int, roi_percent: float):
        """Send flip completion notification."""
        if not self.webhook_url:
            return

        profit_per_unit = 0
        if quantity > 0:
            profit_per_unit = profit // quantity

        embed = {
            "title": f"✅ Flip Completed - {item_name}",
            "description": "Your flip has been successfully executed!",
            "color": 0x0099FF,
            "fields": [
                {"name": "Buy Price", "value": f"{buy_price:,} gp", "inline": True},
                {"name": "Sell Price", "value": f"{sell_price:,} gp", "inline": True},
                {"name": "Quantity", "value": f"{quantity:,}", "inline": True},
                {"name": "Total Profit", "value": f"{profit:,} gp", "inline": True},
                {"name": "ROI", "value": f"{roi_percent:.2f}%", "inline": True},
                {"name": "Profit/Unit", "value": f"{profit_per_unit:,} gp", "inline": True},
                {"name": "Timestamp", "value": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "inline": False},
            ],
        }

        payload = {"embeds": [embed]}
        self.notification_queue.put(payload)

    def send_profit_milestone(self, total_profit: int, milestone: int):
        """Send profit milestone notification."""
        if not self.webhook_url:
            return

        embed = {
            "title": "🎉 Milestone Reached!",
            "description": f"You've earned {total_profit:,} gp!",
            "color": 0xFFFF00,
            "fields": [
                {"name": "Total Profit", "value": f"{total_profit:,} gp", "inline": True},
                {"name": "Milestone", "value": f"{milestone:,} gp", "inline": True},
                {"name": "Timestamp", "value": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "inline": False},
            ],
        }

        payload = {"embeds": [embed]}
        self.notification_queue.put(payload)
