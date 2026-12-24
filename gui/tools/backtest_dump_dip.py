"""Walk-forward backtest of the Dumps and Dips tools on the engine's own price snapshots.

The collector stores every item's latest instant-buy (high) and instant-sell (low) price in `price_snapshots`
several times an hour. This replays the two scans exactly as `_dump_scan_payload` / `_dip_scan_payload` compute
them (hourly averages come from the snapshots of the previous 60 minutes), keeps the top picks at each point in
time, and scores them against the snapshots that followed, with the 2% GE tax on every sell.

Execution is deliberately realistic, because one bad print in the data otherwise looks like a miracle trade:
  dump  the signal is seen at one snapshot and acted on at the NEXT one, paying that snapshot's instant-buy price;
  dip   the limit buy at the signalled low only counts if a later snapshot inside 30 minutes actually trades at or
        strictly below it (an unchanged price proves nothing; a price that never came back was a bad print).
Sells are limit orders at the tool's predicted price (filled when a later instant-buy price reaches it), otherwise
an instant sell when the hold ends.

    python gui/tools/backtest_dump_dip.py [--since 2026-10-20] [--top 10] [--base http://127.0.0.1:3420]

Daily volume (only used for the 20,000 volume filter) comes from today's 24h feed, a small look-ahead on which
items are liquid, not on prices. Read-only: the database is opened read-only and nothing is written.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sqlite3
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

try:
    DB = Path(__file__).resolve().parents[1] / "data" / "ryurex_flipper.db"
except NameError:  # piped in over stdin (python -): give --db
    DB = Path("data/ryurex_flipper.db")

ALPHA = 1.03
MIN_ROI = 1.0
MIN_VOL = 20_000
HOUR = 3600
BATCH_GAP = 90          # seconds: rows closer than this belong to one snapshot
HORIZONS = {"1h": 3600, "4h": 4 * 3600, "24h": 24 * 3600}
HORIZON_SLACK = 20 * 60  # the snapshot that closes a trade may be this far past the horizon
CONFIRM_WINDOW = 30 * 60  # the dip limit buy must trade within this long
EXEC_DELAY_MAX = 30 * 60  # the dump buy happens at the next snapshot, if it is at most this far away


def tax(price: np.ndarray | float):
    p = np.asarray(price, dtype=float)
    return np.where(p < 50, 0.0, np.minimum(np.floor(p * 0.02), 5_000_000.0))


def load(since: str, source: str = "snapshots", bucket: int = 600):
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    if source == "1m":
        # price_history_1m: one row per item per minute for the last 7 days. Keep the last row in every `bucket`
        # seconds so the replay works on a grid like the snapshots (and fits in memory).
        df = pd.read_sql_query(
            f"SELECT item_id, low, high, max(ts) AS ts FROM price_history_1m WHERE low > 0 AND high > 0 GROUP BY item_id, ts / {int(bucket)}",
            con,
        )
        df["ts"] = (df["ts"] // bucket) * bucket
    else:
        df = pd.read_sql_query(
            "SELECT item_id, buy_price AS low, sell_price AS high, CAST(strftime('%s', timestamp) AS INTEGER) AS ts "
            "FROM price_snapshots WHERE timestamp >= ? AND buy_price > 0 AND sell_price > 0",
            con, params=(since,),
        )
    con.close()
    stamps = np.sort(df["ts"].unique())
    starts = np.concatenate(([0], np.nonzero(np.diff(stamps) > BATCH_GAP)[0] + 1))
    batch_of_stamp = np.zeros(len(stamps), dtype=int)
    for b, s in enumerate(starts):
        batch_of_stamp[s:(starts[b + 1] if b + 1 < len(starts) else len(stamps))] = b
    df["batch"] = batch_of_stamp[np.searchsorted(stamps, df["ts"].to_numpy())]
    items = np.sort(df["item_id"].unique())
    col = {int(i): k for k, i in enumerate(items)}
    nb = int(df["batch"].max()) + 1
    low = np.full((nb, len(items)), np.nan)
    high = np.full((nb, len(items)), np.nan)
    idx = df["item_id"].map(col).to_numpy()
    low[df["batch"].to_numpy(), idx] = df["low"].to_numpy()
    high[df["batch"].to_numpy(), idx] = df["high"].to_numpy()
    times = df.groupby("batch")["ts"].median().to_numpy()
    return times, items, low, high


def daily_volume(base: str, items: np.ndarray) -> np.ndarray:
    with urllib.request.urlopen(f"{base}/api/v1/proxy/osrs/24h", timeout=60) as r:
        data = json.load(r).get("data", {})
    out = np.zeros(len(items))
    for k, i in enumerate(items):
        row = data.get(str(int(i))) or {}
        out[k] = (row.get("lowPriceVolume") or 0) + (row.get("highPriceVolume") or 0)
    return out


def close_index(times: np.ndarray, i: int, horizon: int) -> int | None:
    j = int(np.searchsorted(times, times[i] + horizon))
    if j >= len(times) or times[j] - (times[i] + horizon) > HORIZON_SLACK:
        return None
    return j


def sell_outcome(high: np.ndarray, low: np.ndarray, col: int, buy: float, target: float, start: int, end: int) -> float | None:
    """Limit sell at `target` fills at the first later snapshot whose instant-buy price reaches it; otherwise sell
    at the instant-sell price when the horizon closes. Returns the net return in percent, or None when unknown."""
    seg = high[start + 1:end + 1, col]
    hit = np.nonzero(seg >= target)[0]
    if hit.size:
        return float((target - tax(target) - buy) / buy * 100)
    exit_price = low[end, col]
    if not np.isfinite(exit_price) or exit_price <= 0:
        return None
    return float((exit_price - tax(exit_price) - buy) / buy * 100)


def instant_exit(low: np.ndarray, col: int, buy: float, end: int) -> float | None:
    p = low[end, col]
    if not np.isfinite(p) or p <= 0:
        return None
    return float((p - tax(p) - buy) / buy * 100)


def summarize(rets: list[tuple[int, float]]) -> str:
    """Picks made at the same moment move together, so the confidence interval is taken over decision times
    (each moment's average return), not over single picks."""
    if not rets:
        return "n=    0"
    a = np.array([r for _, r in rets])
    by_time: dict[int, list[float]] = {}
    for t, r in rets:
        by_time.setdefault(t, []).append(r)
    means = np.array([np.mean(v) for v in by_time.values()])
    half = 1.96 * means.std(ddof=1) / math.sqrt(len(means)) if len(means) > 1 else float("nan")
    return f"n={len(a):5d} at {len(means):3d} moments  avg {a.mean():+6.2f}% (95% CI +-{half:4.2f})  median {np.median(a):+6.2f}%  win {100 * (a > 0).mean():3.0f}%"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2026-10-20", help="default: the recent dense days, where today's volume feed is a fair liquidity filter")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--base", default="http://127.0.0.1:3420")
    ap.add_argument("--stride", type=int, default=3, help="evaluate every Nth snapshot to limit overlap")
    ap.add_argument("--max-roi", type=float, default=20.0, help="drop picks whose predicted return exceeds this percent: at that size it is a stale or bad print, not a market")
    ap.add_argument("--summary-out", default="", help="write the 1h numbers the Dumps / Dips pages show (web/src/lib/backtest/marketToolStats.json)")
    ap.add_argument("--db", default="", help="sqlite file (default: the local engine database)")
    ap.add_argument("--source", choices=["snapshots", "1m"], default="snapshots", help="1m = the collector's price_history_1m table (7 days, every minute)")
    ap.add_argument("--bucket", type=int, default=600, help="seconds per grid step when --source 1m")
    ap.add_argument("--json", default="")
    args = ap.parse_args()
    random.seed(7)

    global DB
    if args.db:
        DB = Path(args.db)
    times, items, low, high = load(args.since, args.source, args.bucket)
    vol = daily_volume(args.base, items)
    liquid = vol >= MIN_VOL
    gaps = np.diff(times) / 60
    print(f"{len(times)} snapshots of {len(items)} items, {(times[-1] - times[0]) / 86400:.1f} days, median gap {np.median(gaps):.1f} min, {int(liquid.sum())} liquid items")

    results: dict[str, dict[str, dict[str, list[tuple[int, float]]]]] = {}
    for tool in ("dump", "dip"):
        results[tool] = {h: {"top": [], "random": [], "all": [], "null": []} for h in HORIZONS}

    for i in range(0, len(times), args.stride):
        win = np.nonzero((times >= times[i] - HOUR) & (times <= times[i]))[0]
        if len(win) < 3:
            continue
        with np.errstate(all="ignore"):
            h_high = np.nanmean(high[win], axis=0)
            h_low = np.nanmean(low[win], axis=0)
        cur_high, cur_low = high[i], low[i]
        ok = liquid & np.isfinite(cur_high) & np.isfinite(cur_low) & np.isfinite(h_high) & np.isfinite(h_low)

        # --- dumps: buy at the instant-buy price, sell at the hourly average instant-buy price
        buy = cur_high
        pred = np.maximum(h_high, buy)
        profit = pred - buy - tax(pred)
        dump_ok = ok & (h_high > buy * ALPHA) & (profit > 0) & (profit / buy * 100 >= MIN_ROI) & (profit / buy * 100 <= args.max_roi)
        dump_score = (h_high - buy) / h_high * 100 * np.log10(np.maximum(vol, 10))
        dump_pick = np.nonzero(dump_ok)[0]

        # --- dips: buy at the instant-sell price, sell at the best of hourly high / hourly low / latest high
        lbuy = cur_low
        pred2 = np.maximum.reduce([h_high, h_low, cur_high])
        profit2 = pred2 - lbuy - tax(pred2)
        dip_score = h_low / (lbuy * ALPHA)
        dip_ok = ok & (profit2 > 0) & (profit2 / lbuy * 100 >= MIN_ROI) & (profit2 / lbuy * 100 <= args.max_roi) & (h_low > lbuy * ALPHA)
        dip_pick = np.nonzero(dip_ok)[0]

        for hname, hsec in HORIZONS.items():
            j = close_index(times, i, hsec)
            if j is None:
                continue
            for tool, picks, score, entry, target in (
                ("dump", dump_pick, dump_score, buy, pred),
                ("dip", dip_pick, dip_score, lbuy, pred2),
            ):
                if not len(picks):
                    continue
                order = picks[np.argsort(-score[picks])]
                chosen = list(order[:args.top])
                rand = random.sample(list(picks), min(args.top, len(picks)))
                for label, group in (("top", chosen), ("random", rand), ("all", list(picks))):
                    for c in group:
                        c = int(c)
                        tg = float(target[c])
                        if tool == "dump":
                            if i + 1 >= j or times[i + 1] - times[i] > EXEC_DELAY_MAX:
                                continue
                            start, e = i + 1, float(high[i + 1, c])
                            if not np.isfinite(e) or e <= 0 or e >= tg:
                                continue  # the discount is gone by the time you could act
                        else:
                            e = float(entry[c])
                            seg = low[i + 1:j + 1, c]
                            fills = [k for k in range(len(seg)) if times[i + 1 + k] - times[i] <= CONFIRM_WINDOW and seg[k] < e]
                            if not fills:
                                continue  # the limit buy never traded: no position
                            start = i + 1 + fills[0]
                        if start >= j:
                            continue
                        r = sell_outcome(high, low, c, e, tg, start, j)
                        if r is not None:
                            results[tool][hname][label].append((i, r))
                        if label == "top":
                            n = instant_exit(low, c, e, j)
                            if n is not None:
                                results[tool][hname]["null"].append((i, n))

    print(f"\nTop {args.top} picks per snapshot vs random picks vs every pick that passes the filters.")
    print("'null' = same top picks, but sold instantly when the horizon closes (what the spread and tax alone cost).\n")
    for tool, per in results.items():
        print(f"== {tool}")
        for hname, groups in per.items():
            print(f"  hold {hname:>3}")
            for label in ("top", "random", "all", "null"):
                print(f"    {label:<7} {summarize(groups[label])}")
    if args.summary_out:
        def pack(rows: list[tuple[int, float]]) -> dict:
            a = np.array([r for _, r in rows])
            by_time: dict[int, list[float]] = {}
            for t, r in rows:
                by_time.setdefault(t, []).append(r)
            means = np.array([np.mean(v) for v in by_time.values()])
            half = 1.96 * means.std(ddof=1) / math.sqrt(len(means)) if len(means) > 1 else 0.0
            return {"picks": int(len(a)), "moments": int(len(means)), "avgReturnPct": round(float(a.mean()), 2), "ciPct": round(float(half), 2), "medianPct": round(float(np.median(a)), 2), "winPct": round(float(100 * (a > 0).mean()))}
        out = {"generated": __import__("datetime").date.today().isoformat(), "days": round(float((times[-1] - times[0]) / 86400), 1), "snapshots": int(len(times)), "top": args.top, "source": args.source, "holds": {}}
        for hname in HORIZONS:
            out["holds"][hname] = {}
            for tool in ("dump", "dip"):
                per = results[tool][hname]
                out["holds"][hname][tool] = {k: pack(per[k]) for k in ("top", "random", "all", "null") if per[k]}
        Path(args.summary_out).write_text(json.dumps(out, indent=2) + "\n")
    if args.json:
        Path(args.json).write_text(json.dumps({t: {h: {k: (float(np.mean([r for _, r in v])) if v else None, len(v)) for k, v in g.items()} for h, g in per.items()} for t, per in results.items()}))


if __name__ == "__main__":
    main()
