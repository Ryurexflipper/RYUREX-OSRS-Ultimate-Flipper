"""
RYUREX Paper Trader Fleet

Boots multiple autonomous Paper Traders concurrently with vastly different 
parameter configs to stress-test the model's profitability in various regimes.
"""
import os
import sys
import logging
import signal
import threading
import time
import random
from pathlib import Path

def _find_project_root() -> Path:
    start = Path(__file__).resolve().parent
    for candidate in (start, *start.parents):
        if (candidate / "app" / "backend" / "paper_trader.py").exists():
            return candidate
    return Path(__file__).resolve().parents[4]


PROJECT_ROOT = _find_project_root()
sys.path.insert(0, str(PROJECT_ROOT))

from app.backend.paper_trader import PaperTrader

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
log = logging.getLogger("fleet")

FLEET_PRESETS = [
    {
        "label": "bot_farmer",
        "budget": 20_000_000,
        "filters": {"min_roi": 1.5, "min_vol_24h": 50, "aggr": 1} 
    },
    {
        "label": "high_freq",
        "budget": 100_000_000,
        "filters": {"min_roi": 0.2, "min_vol_24h": 1000, "aggr": 0.5} 
    },
    {
        "label": "whale_investor",
        "budget": 500_000_000,
        "filters": {"min_roi": 0.5, "min_vol_24h": 300, "aggr": 0, "min_profit_unit": 500} 
    },
    {
        "label": "penny_stocks",
        "budget": 5_000_000,
        "filters": {"min_roi": 3.0, "min_vol_24h": 10, "min_profit_unit": 20, "aggr": 2} 
    },
    {
        "label": "conservative_core",
        "budget": 50_000_000,
        "filters": {"min_roi": 0.4, "min_vol_24h": 250, "min_profit_unit": 100, "aggr": 0} 
    },
    {
        "label": "aggressive_scalper",
        "budget": 25_000_000,
        "filters": {"min_roi": 0.1, "min_vol_24h": 2000, "aggr": 3} 
    },
    {
        "label": "high_tax_immune",
        "budget": 10_000_000,
        "filters": {"min_roi": 0.5, "min_vol_24h": 2000, "use_tax": False}
    }
]

traders = []
threads = []
stop_flag = threading.Event()

def handle_stop(sig, frame):
    log.info("Shutdown signal received. Spinning down fleet...")
    stop_flag.set()
    for t in traders:
        t.stop()

def generate_experimental_presets(num=3):
    """Dynamically creates new presets based on varying random limits to stress test configurations"""
    presets = []
    for _ in range(num):
        presets.append({
            "label": f"experimental_AI_{random.randint(1000, 9999)}",
            "budget": random.choice([5_000_000, 10_000_000, 25_000_000, 50_000_000, 100_000_000, 250_000_000]),
            "filters": {
                "min_roi": round(random.uniform(0.1, 4.0), 2),
                "min_vol_24h": random.choice([10, 50, 100, 500, 1000, 2500]),
                "min_profit_unit": random.choice([0, 10, 50, 100, 200, 500]),
                "aggr": random.randint(0, 3),
                "use_tax": random.choices([True, False], weights=[0.8, 0.2])[0]
            }
        })
    return presets

def run_fleet():
    signal.signal(signal.SIGINT, handle_stop)
    signal.signal(signal.SIGTERM, handle_stop)

    # Generate new random presets to test the model dynamically
    experimental = generate_experimental_presets(3)
    for ext_p in experimental:
        log.info(f"Invented new preset: {ext_p['label']} -> Config: {ext_p}")
    FLEET_PRESETS.extend(experimental)

    # Boot the fleet staggered to prevent identical cycle timing
    for i, preset in enumerate(FLEET_PRESETS):
        log.info(f"Igniting fleet instance {i+1}/{len(FLEET_PRESETS)} [{preset['label']}]")
        pt = PaperTrader(
            budget_gp=preset["budget"],
            label=preset["label"],
            cycle_interval=120, # run relatively fast 2 min intervals to capture fills
            filters=preset["filters"]
        )
        traders.append(pt)
        
        t = threading.Thread(target=pt.run_forever, daemon=True, name=f"Thread-{preset['label']}")
        t.start()
        threads.append(t)
        time.sleep(3)

    log.info(f"All {len(traders)} fleet instances fully started and independently running.")

    # Keep main thread alive
    while not stop_flag.is_set():
        time.sleep(1)
        
    for t in threads:
        t.join(timeout=10)
    
    log.info("Fleet shutdown complete.")

if __name__ == "__main__":
    run_fleet()
