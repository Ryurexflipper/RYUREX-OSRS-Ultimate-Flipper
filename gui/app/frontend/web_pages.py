from __future__ import annotations

import html
import json
import pathlib
from typing import Any, Dict, List
from urllib.parse import quote

try:
    from app.backend import chart_colours
except ImportError:  # flat layout (the frozen app puts the backend folder on the path)
    import chart_colours  # type: ignore


LOGO_URL = "/assets/ryurex_mascot.png"

# ---------------------------------------------------------------------------
# Local item icon lookup
# ---------------------------------------------------------------------------
_ICON_ASSET_PATH = "/assets/item_images"
_MANIFEST_FILE = pathlib.Path(__file__).parent.parent / "assets" / "item_images" / "manifest.json"


def _load_local_icon_set() -> frozenset:
    try:
        data = json.loads(_MANIFEST_FILE.read_text(encoding="utf-8"))
        return frozenset(n.lower() for n in data.get("items", []))
    except Exception:
        return frozenset()


_LOCAL_ICONS: frozenset = _load_local_icon_set()


def _icon_img(name: str, size: int = 28, extra_style: str = "") -> str:
    """Return an <img> tag for the item icon.
    Tries the local copy first; falls back to the OSRS Wiki image on error.
    """
    _wiki_file = (name[0].upper() + name[1:]).replace(" ", "_") if name else "item"
    wiki_url = f"https://oldschool.runescape.wiki/images/{quote(_wiki_file)}.png"
    if name.lower() in _LOCAL_ICONS:
        primary = f"{_ICON_ASSET_PATH}/{quote(name)}.png"
        onerror = f"if(!this._fb){{this._fb=1;this.src=&quot;{wiki_url}&quot;}}"
    else:
        primary = wiki_url
        onerror = "this.style.display=&quot;none&quot;"
    return (
        f'<img src="{primary}" alt="" '
        f'style="width:{size}px;height:{size}px;object-fit:contain;'
        f'image-rendering:pixelated;vertical-align:middle;flex-shrink:0;{extra_style}" '
        f'onerror="{onerror}">'
    )

# ---------------------------------------------------------------------------


def render_item_index_page(item_rows: List[Dict[str, Any]], summary: Dict[str, Any]) -> str:
    rows_data: List[Dict[str, Any]] = []
    body_rows: List[str] = []
    for row in item_rows:
        clean_name = str(row.get("name", "") or "").strip()
        if not clean_name:
            continue
        item_id = int(row.get("item_id", 0) or 0)
        samples = int(row.get("samples", 0) or 0)
        last_seen = str(row.get("last_seen", "") or "—")
        buy = int(row.get("buy", 0) or 0)
        sell = int(row.get("sell", 0) or 0)
        spread = max(0, sell - buy)
        roi_pct = (spread / buy * 100.0) if buy > 0 else 0.0
        href = f"/item/{quote(clean_name)}"
        rows_data.append(
            {
                "item_id": item_id,
                "name": clean_name,
                "buy": buy,
                "sell": sell,
                "spread": spread,
                "roi_pct": round(roi_pct, 2),
                "samples": samples,
                "last_seen": last_seen,
            }
        )
        body_rows.append(
            "<tr>"
            f"<td class='mono'>{item_id:,}</td>"
            f"<td><a class='item-link' href='{href}'>{html.escape(clean_name)}</a></td>"
            f"<td class='mono'>{buy:,}</td>"
            f"<td class='mono'>{sell:,}</td>"
            f"<td class='mono'>{spread:,}</td>"
            f"<td class='mono'>{roi_pct:.2f}%</td>"
            f"<td class='mono'>{samples:,}</td>"
            f"<td>{html.escape(last_seen)}</td>"
            f"<td><a href='{href}'><button type='button'>Open</button></a></td>"
            "</tr>"
        )

    rows_html = "".join(body_rows) if body_rows else "<tr><td colspan='9' class='small'>No item rows available.</td></tr>"
    mapping_total = int(summary.get("mapping_total", 0) or 0)
    snapshots_total = int(summary.get("snapshots_total", 0) or 0)
    rendered_total = int(summary.get("rendered_total", len(rows_data)) or len(rows_data))
    rows_json = json.dumps(rows_data)

    return f"""
<!DOCTYPE html>
<html lang=\"en\" dir=\"auto\">
<head>
    <meta charset=\"UTF-8\" />
    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\" />
    <meta name=\"description\" content=\"RYUREX Item Index — OSRS items with live buy/sell, spread, ROI, and recorded samples.\" />
    <meta name=\"color-scheme\" content=\"dark light\" />
    <meta name=\"theme-color\" content=\"#ffffff\" media=\"(prefers-color-scheme: light)\" />
    <meta name=\"theme-color\" content=\"#0f172a\" media=\"(prefers-color-scheme: dark)\" />
    <link rel=\"canonical\" href=\"/item/\" />
    <link rel=\"icon\" type=\"image/png\" sizes=\"96x96\" href=\"/assets/favicon-96x96.png\">
    <link rel=\"icon\" href=\"/assets/favicon.svg\" type=\"image/svg+xml\" sizes=\"any\">
    <link rel=\"icon\" href=\"/assets/favicon.ico\">
    <link rel=\"apple-touch-icon\" href=\"/assets/apple-touch-icon.png\">
    <link rel=\"manifest\" href=\"/assets/site.webmanifest\">
    <title>Items | RYUREX Flipper</title>
    <style>
        :root {{
            --bg: #0f1115;
            --panel: #171a21;
            --panel-2: #1d2230;
            --text: #e6ecff;
            --muted: #9fb1d6;
            --accent: #4da3ff;
            --border: #2a3244;
            --ok: #2ecc71;
            --bad: #ff5c7a;
        }}
        body {{ margin: 0; background: radial-gradient(circle at 20% -10%, #1d2638, var(--bg) 45%); color: var(--text); font-family: Segoe UI, system-ui, -apple-system, sans-serif; }}
        .wrap {{ width: 100%; max-width: 98vw; margin: 0 auto; padding: 20px; box-sizing: border-box; }}
        .hero {{ display: grid; grid-template-columns: 84px 1fr; gap: 12px; align-items: center; margin-bottom: 12px; }}
        .hero-logo {{ width: 78px; height: 78px; object-fit: cover; border-radius: 14px; border: 1px solid var(--border); background: #0f1523; }}
        .hero-title {{ font-size: 1.35rem; font-weight: 800; }}
        .hero-sub {{ color: var(--muted); margin-top: 2px; }}
        .top-row {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }}
        .status-pill {{ padding: 6px 10px; border-radius: 999px; border: 1px solid var(--border); background: var(--panel); color: var(--muted); font-size: .85rem; }}
        .controls {{ display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 10px; }}
        input, select {{ padding: 8px; border-radius: 8px; border: 1px solid var(--border); background: #111726; color: var(--text); }}
        button {{ border: 1px solid var(--border); background: #182033; color: var(--text); padding: 8px 12px; border-radius: 8px; cursor: pointer; }}
        button:hover {{ border-color: var(--accent); }}
        .table-wrap {{ background: var(--panel); border: 1px solid var(--border); border-radius: 10px; overflow: hidden; }}
        table {{ width: 100%; border-collapse: collapse; font-size: .9rem; }}
        th, td {{ padding: 10px 8px; border-bottom: 1px solid var(--border); text-align: left; }}
        th {{ color: var(--muted); font-weight: 600; background: #121621; }}
        .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
        .small {{ font-size: .8rem; color: var(--muted); }}
        .item-link {{ color: var(--text); text-decoration: none; font-weight: 600; }}
        .item-link:hover {{ color: var(--accent); }}
        .foot {{ margin-top: 14px; color: var(--muted); font-size: .82rem; }}
        @media (max-width: 900px) {{ .hero {{ grid-template-columns: 1fr; text-align: center; }} .hero-logo {{ margin: 0 auto; }} }}
        /* v2 a11y: visible keyboard focus */
        :focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; border-radius: 4px; }}
        .sr-only {{ position: absolute; inline-size: 1px; block-size: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0,0,0,0); white-space: nowrap; border: 0; }}
        @media (prefers-reduced-motion: reduce) {{
            *, *::before, *::after {{
                animation-duration: 0.01ms !important;
                animation-iteration-count: 1 !important;
                transition-duration: 0.01ms !important;
                scroll-behavior: auto !important;
            }}
        }}
    </style>
</head>
<body>
    <a href=\"#main-content\" class=\"sr-only\">Skip to main content</a>
    <main id=\"main-content\" class=\"wrap\" role=\"main\">
        <div class=\"hero\">
            <a href="/" style="text-decoration:none;" aria-label="RYUREX home"><img class="hero-logo" src="{LOGO_URL}" alt="RYUREX mascot" width="78" height="78" decoding="async" fetchpriority="high" /></a>
            <div>
                <h1 class="hero-title">RYUREX Item Index</h1>
                <p class="hero-sub">Local market universe with live buy/sell + recorded samples.</p>
            </div>
        </div>

        <div class=\"top-row\">
            <span class=\"status-pill\">Rendered: {rendered_total:,}</span>
            <span class=\"status-pill\">Mapping: {mapping_total:,}</span>
            <span class=\"status-pill\">Snapshots: {snapshots_total:,}</span>
            <span class="status-pill"><a href="/" style="color:inherit;text-decoration:none;">← Home</a></span>
        </div>

        <div class=\"controls\">
            <input id=\"q\" type=\"text\" placeholder=\"Search item name or id...\" style=\"min-width:260px\" />
            <select id=\"sortBy\">
                <option value=\"spread\">Sort: Spread</option>
                <option value=\"roi_pct\">Sort: ROI %</option>
                <option value=\"samples\">Sort: Samples</option>
                <option value=\"item_id\">Sort: Item ID</option>
            </select>
            <select id=\"sortDir\">
                <option value=\"desc\">Desc</option>
                <option value=\"asc\">Asc</option>
            </select>
            <button type=\"button\" onclick=\"applyFilter()\">Apply</button>
            <button type=\"button\" onclick=\"resetFilter()\">Reset</button>
            <span class=\"small\" id=\"meta\">Showing {len(rows_data):,} / {len(rows_data):,}</span>
        </div>

        <div class=\"table-wrap\">
            <table>
                <thead>
                    <tr>
                        <th>Item ID</th><th>Item Name</th><th>Buy</th><th>Sell</th><th>Spread</th><th>ROI%</th><th>Samples</th><th>Last Seen</th><th>Open</th>
                    </tr>
                </thead>
                <tbody id=\"rows\">{rows_html}</tbody>
            </table>
        </div>

        <div class=\"foot\">Generated by <b>RYUREX Engine</b> • Endpoint: <b>/item/</b></div>
    </div>

    <script>
        const ALL_ROWS = {rows_json};
        const fmt = (n) => Number(n || 0).toLocaleString();

        function renderRows(rows) {{
            const body = document.getElementById('rows');
            const meta = document.getElementById('meta');
            if (!rows.length) {{
                body.innerHTML = '<tr><td colspan="9" class="small">No rows match current filter.</td></tr>';
                meta.textContent = `Showing 0 / ${{ALL_ROWS.length.toLocaleString()}}`;
                return;
            }}
            body.innerHTML = rows.map((r) => {{
                const href = '/item/' + encodeURIComponent(r.name || '');
                return `<tr>
                    <td class="mono">${{fmt(r.item_id)}}</td>
                    <td><a class="item-link" href="${{href}}">${{(r.name || '').replace(/</g,'&lt;').replace(/>/g,'&gt;')}}</a></td>
                    <td class="mono">${{fmt(r.buy)}}</td>
                    <td class="mono">${{fmt(r.sell)}}</td>
                    <td class="mono">${{fmt(r.spread)}}</td>
                    <td class="mono">${{Number(r.roi_pct || 0).toFixed(2)}}%</td>
                    <td class="mono">${{fmt(r.samples)}}</td>
                    <td>${{r.last_seen || '—'}}</td>
                    <td><a href="${{href}}"><button type="button">Open</button></a></td>
                </tr>`;
            }}).join('');
            meta.textContent = `Showing ${{rows.length.toLocaleString()}} / ${{ALL_ROWS.length.toLocaleString()}}`;
        }}

        function applyFilter() {{
            const q = (document.getElementById('q').value || '').trim().toLowerCase();
            const sortBy = document.getElementById('sortBy').value || 'spread';
            const sortDir = document.getElementById('sortDir').value || 'desc';
            let rows = ALL_ROWS.filter((r) => {{
                if (!q) return true;
                return String(r.name || '').toLowerCase().includes(q) || String(r.item_id || '').includes(q);
            }});
            rows.sort((a, b) => {{
                const av = Number(a[sortBy] || 0);
                const bv = Number(b[sortBy] || 0);
                return sortDir === 'asc' ? av - bv : bv - av;
            }});
            renderRows(rows);
        }}

        function resetFilter() {{
            document.getElementById('q').value = '';
            document.getElementById('sortBy').value = 'spread';
            document.getElementById('sortDir').value = 'desc';
            renderRows(ALL_ROWS.slice());
        }}

        document.getElementById('q').addEventListener('keydown', (ev) => {{ if (ev.key === 'Enter') applyFilter(); }});
        renderRows(ALL_ROWS.slice());
    </script>
    </main>
</body>
</html>
"""


def _format_trend(val: int) -> str:
    if val > 0: return 'text-green-400'
    if val < 0: return 'text-red-400'
    return 'text-gray-400'

def _format_profit(val: int, color: str = 'none') -> str:
    return f"{val:,}"

def render_item_page(item_id: int, item_name: str, sample_count: int, last_buy: int, last_sell: int, last_margin: int, last_volume: int) -> str:
    """Render item details with dashboard-style theme and full local chart logic."""
    clean_item_name = html.escape(str(item_name or "Unknown Item"))
    safe_js_name = json.dumps(str(item_name or "Unknown Item"))
    item_id_i = int(item_id or 0)
    sample_count_i = int(sample_count or 0)
    buy_i = int(last_buy or 0)
    sell_i = int(last_sell or 0)
    spread_i = int(last_margin or 0)
    volume_i = int(last_volume or 0)
    roi_pct = (spread_i / buy_i * 100.0) if buy_i > 0 else 0.0

    def _gp_or_dash(v: int) -> str:
        return f"{int(v):,}" if int(v) > 0 else "—"

    def _roi_or_dash(spread: int, buy: int) -> str:
        if int(buy) > 0 and int(spread) > 0:
            return f"{(int(spread) / int(buy) * 100.0):.2f}%"
        return "—"

    buy_display = _gp_or_dash(buy_i)
    sell_display = _gp_or_dash(sell_i)
    spread_display = _gp_or_dash(spread_i)
    roi_display = _roi_or_dash(spread_i, buy_i)
    volume_display = _gp_or_dash(volume_i)
    item_preview_icon = _icon_img(str(item_name or ""), size=30, extra_style="border:1px solid #2a3244;border-radius:6px;padding:3px;background:#0f1523;")

    return f"""
<!DOCTYPE html>
<html lang=\"en\" dir=\"auto\">
<head>
    <meta charset=\"UTF-8\" />
    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\" />
    <meta name=\"description\" content=\"{clean_item_name} — live OSRS buy/sell, spread, ROI, volume and historical chart.\" />
    <meta name=\"color-scheme\" content=\"dark light\" />
    <meta name=\"theme-color\" content=\"#ffffff\" media=\"(prefers-color-scheme: light)\" />
    <meta name=\"theme-color\" content=\"#0f172a\" media=\"(prefers-color-scheme: dark)\" />
    <link rel=\"canonical\" href=\"/item/{quote(str(item_name or ''))}\" />
    <link rel=\"icon\" type=\"image/png\" sizes=\"96x96\" href=\"/assets/favicon-96x96.png\">
    <link rel=\"icon\" href=\"/assets/favicon.svg\" type=\"image/svg+xml\" sizes=\"any\">
    <link rel=\"icon\" href=\"/assets/favicon.ico\">
    <link rel=\"apple-touch-icon\" href=\"/assets/apple-touch-icon.png\">
    <link rel=\"manifest\" href=\"/assets/site.webmanifest\">
    <title>{clean_item_name} | RYUREX Flipper</title>
    <script src=\"https://cdn.plot.ly/plotly-2.35.2.min.js\" defer></script>
    <style>
        :root {{
            --bg: #0f1115;
            --panel: #171a21;
            --panel-2: #1d2230;
            --text: #e6ecff;
            --muted: #9fb1d6;
            --accent: #4da3ff;
            --border: #2a3244;
            --ok: #2ecc71;
            --bad: #ff5c7a;
        }}
        body {{ margin: 0; background: radial-gradient(circle at 20% -10%, #1d2638, var(--bg) 45%); color: var(--text); font-family: Segoe UI, system-ui, -apple-system, sans-serif; }}
        .wrap {{ width: 100%; max-width: 98vw; margin: 0 auto; padding: 20px; box-sizing: border-box; }}
        .hero {{ display: grid; grid-template-columns: 84px 1fr; gap: 12px; align-items: center; margin-bottom: 12px; }}
        .hero-logo {{ width: 78px; height: 78px; object-fit: cover; border-radius: 14px; border: 1px solid var(--border); background: #0f1523; }}
        .hero-title {{ font-size: 1.35rem; font-weight: 800; }}
        .hero-sub {{ color: var(--muted); margin-top: 2px; }}
        .top-row {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }}
        .status-pill {{ padding: 6px 10px; border-radius: 999px; border: 1px solid var(--border); background: var(--panel); color: var(--muted); font-size: .85rem; }}
        .grid {{ display: grid; grid-template-columns: repeat(6, minmax(130px, 1fr)); gap: 10px; margin-bottom: 12px; }}
        .card {{ background: linear-gradient(180deg, var(--panel), var(--panel-2)); border: 1px solid var(--border); border-radius: 10px; padding: 12px; }}
        .k {{ color: var(--muted); font-size: .8rem; }}
        .v {{ font-size: 1.05rem; font-weight: 700; margin-top: 4px; }}
        .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
        .ok {{ color: var(--ok); }}
        .bad {{ color: var(--bad); }}
        .controls {{ display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 10px; }}
        .text-input {{ padding: 8px; border-radius: 8px; border: 1px solid var(--border); background: #111726; color: var(--text); min-width: 250px; }}
        button {{ border: 1px solid var(--border); background: #182033; color: var(--text); padding: 8px 12px; border-radius: 8px; cursor: pointer; }}
        button:hover {{ border-color: var(--accent); }}
        .table-wrap {{ background: var(--panel); border: 1px solid var(--border); border-radius: 10px; overflow: hidden; }}
        table {{ width: 100%; border-collapse: collapse; font-size: .9rem; }}
        th, td {{ padding: 10px 8px; border-bottom: 1px solid var(--border); text-align: left; }}
        th {{ color: var(--muted); font-weight: 600; background: #121621; }}
        #itemChart {{ width: 100%; height: 520px; }}
        .small {{ font-size: .8rem; color: var(--muted); }}
        .alert-panel {{ display: none; background: linear-gradient(180deg, #151c2b, #111726); border: 1px solid var(--border); border-radius: 10px; padding: 12px; margin-bottom: 12px; }}
        .alert-grid {{ display: grid; grid-template-columns: repeat(2, minmax(180px, 1fr)); gap: 10px; }}
        .alert-label {{ display: flex; flex-direction: column; gap: 4px; color: var(--muted); font-size: .82rem; }}
        .footer-bar {{ margin-top: 14px; border: 1px solid var(--border); border-radius: 10px; background: linear-gradient(180deg, var(--panel), var(--panel-2)); padding: 12px; display: flex; justify-content: space-between; align-items: center; gap: 12px; }}
        .footer-item {{ display: flex; align-items: center; gap: 10px; color: var(--muted); }}
        .footer-mascot {{ width: 68px; height: 68px; object-fit: contain; border-radius: 10px; border: 1px solid var(--border); background: #0f1523; margin-left: auto; }}
        @media (max-width: 1100px) {{ .grid {{ grid-template-columns: repeat(3, minmax(130px, 1fr)); }} }}
        @media (max-width: 900px) {{ .hero {{ grid-template-columns: 1fr; text-align: center; }} .hero-logo {{ margin: 0 auto; }} .grid {{ grid-template-columns: repeat(2, minmax(120px, 1fr)); }} .alert-grid {{ grid-template-columns: 1fr; }} .text-input {{ min-width: 0; width: 100%; }} }}
        /* v2 a11y: visible keyboard focus */
        :focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; border-radius: 4px; }}
        .sr-only {{ position: absolute; inline-size: 1px; block-size: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0,0,0,0); white-space: nowrap; border: 0; }}
        @media (prefers-reduced-motion: reduce) {{
            *, *::before, *::after {{
                animation-duration: 0.01ms !important;
                animation-iteration-count: 1 !important;
                transition-duration: 0.01ms !important;
                scroll-behavior: auto !important;
            }}
        }}
    </style>
</head>
<body>
    <a href=\"#main-content\" class=\"sr-only\">Skip to main content</a>
    <main id=\"main-content\" class=\"wrap\" role=\"main\">
        <div class=\"hero\">
            <a href="/" style="text-decoration:none;" aria-label="RYUREX home"><img class="hero-logo" src="{LOGO_URL}" alt="RYUREX mascot" width="78" height="78" decoding="async" fetchpriority="high" /></a>
            <div>
                <h1 class=\"hero-title\">{clean_item_name}</h1>
                <p class=\"hero-sub\">Full local detail view with dynamic timeframe chart, spread, ROI, volume and item links.</p>
            </div>
        </div>

        <div class=\"top-row\">
            <span class=\"status-pill\">Item ID: {item_id_i:,}</span>
            <span class=\"status-pill\">Samples: {sample_count_i:,}</span>
            <span class=\"status-pill\"><a href=\"/item/\" style=\"color:inherit;text-decoration:none;\">← Item Index</a></span>
        </div>

        <div class=\"grid\">
            <div class=\"card\"><div class=\"k\">Buy</div><div class=\"v mono\" id=\"statBuy\">{buy_display}</div></div>
            <div class=\"card\"><div class=\"k\">Sell</div><div class=\"v mono\" id=\"statSell\">{sell_display}</div></div>
            <div class=\"card\"><div class=\"k\">Spread</div><div class=\"v mono {'ok' if spread_i >= 0 else 'bad'}\" id=\"statSpread\">{spread_display}</div></div>
            <div class=\"card\"><div class=\"k\">ROI %</div><div class=\"v mono {'ok' if roi_pct >= 0 else 'bad'}\" id=\"statRoi\">{roi_display}</div></div>
            <div class=\"card\"><div class=\"k\">24h Volume</div><div class=\"v mono\" id=\"statVolume\">{volume_display}</div></div>
            <div class=\"card\"><div class=\"k\">Timestep</div><div class=\"v mono\" id=\"statTimestep\">1h</div></div>
        </div>

        <div class=\"controls\" id=\"timeBtns\">
            <button type=\"button\" class=\"tf-btn\" data-ts=\"1min\">1min</button>
            <button type=\"button\" class=\"tf-btn\" data-ts=\"5min\">5min</button>
            <button type=\"button\" class=\"tf-btn\" data-ts=\"1h\">1h</button>
            <button type=\"button\" class=\"tf-btn\" data-ts=\"6h\">6h</button>
            <button type=\"button\" class=\"tf-btn\" data-ts=\"24h\">24h</button>
            <button type=\"button\" class=\"tf-btn\" data-ts=\"1wk\">1wk</button>
            <button type=\"button\" class=\"tf-btn\" data-ts=\"1mo\">1mo</button>
            <button type=\"button\" class=\"tf-btn\" data-ts=\"3mo\">3mo</button>
            <button type=\"button\" class=\"tf-btn\" data-ts=\"1y\">1y</button>
            </div>
            <div class="controls" id="searchAlerter">
                <input id="itemQuickSearch" class="text-input" type="text" placeholder="Search another item (e.g. Elysian spirit shield)" />
                <button type="button" onclick="openItemFromSearch()">Open Item</button>
                <button type="button" onclick="openAlertPanel()">🔔 Alerter</button>
            </div>

        <div class=\"table-wrap\" style=\"margin-bottom:12px;\">
            <div id=\"itemChart\"></div>
        </div>

        <div class=\"table-wrap\">
            <table>
                <thead>
                    <tr><th>Field</th><th>Value</th></tr>
                </thead>
                <tbody>
                    <tr><td>Item Name</td><td>{clean_item_name}</td></tr>
                    <tr><td>Item ID</td><td class=\"mono\" id=\"detailItemId\">{item_id_i:,}</td></tr>
                    <tr><td>Live Buy</td><td class=\"mono\" id=\"detailBuy\">{buy_display}</td></tr>
                    <tr><td>Live Sell</td><td class=\"mono\" id=\"detailSell\">{sell_display}</td></tr>
                    <tr><td>Live Spread</td><td class=\"mono\" id=\"detailSpread\">{spread_display}</td></tr>
                    <tr><td>Live ROI %</td><td class=\"mono\" id=\"detailRoi\">{roi_display}</td></tr>
                    <tr><td>Volume</td><td class=\"mono\" id=\"detailVolume\">{volume_display}</td></tr>
                    <tr><td>Data Points</td><td class=\"mono\">{sample_count_i:,}</td></tr>
                    <tr><td>Last Chart Point</td><td class=\"mono\" id=\"detailLastPoint\">—</td></tr>
                </tbody>
            </table>
        </div>
        <div class=\"small\" style=\"margin-top:10px;\" id=\"statusLine\">Ready.</div>

        <footer class=\"footer-bar\">
            <div class=\"footer-item\">
                {item_preview_icon}
                <span class=\"small\"><a href=\"/item/\" style=\"color:inherit;text-decoration:none;\">Item Index</a> • <a href=\"https://buymeacoffee.com/ryurex\" target=\"_blank\" rel=\"noopener noreferrer\" style=\"color:inherit;text-decoration:none;\">Buy Me A Coffee</a></span>
            </div>
            <img src=\"/assets/ryurex_mascot.png\" alt=\"RYUREX Mascot\" class=\"footer-mascot\" />
        </footer>
    </div>

    <script>
        const ITEM_ID = {item_id_i};
        const ITEM_NAME = {safe_js_name};

        function fmt(v) {{
            const n = Number(v || 0);
            if (!Number.isFinite(n) || n <= 0) return '—';
            return n.toLocaleString();
        }}

        function fmtRoi(spread, buy) {{
            const spreadNum = Number(spread || 0);
            const buyNum = Number(buy || 0);
            if (!Number.isFinite(spreadNum) || !Number.isFinite(buyNum) || spreadNum <= 0 || buyNum <= 0) return '—';
            return `${{((spreadNum / buyNum) * 100).toFixed(2)}}%`;
        }}

        function setActive(ts) {{
            document.querySelectorAll('.tf-btn').forEach((b) => {{
                if (b.dataset.ts === ts) b.style.borderColor = '#4da3ff';
                else b.style.borderColor = '#2a3244';
            }});
            document.getElementById('statTimestep').textContent = ts;
        }}

        async function loadItemChart(ts) {{
            setActive(ts);
            const status = document.getElementById('statusLine');
            status.textContent = `Loading ${{ts}} data...`;

            try {{
                const url = `/api/v1/local/charts?item_id=${{encodeURIComponent(String(ITEM_ID))}}&item_name=${{encodeURIComponent(ITEM_NAME)}}&timestep=${{encodeURIComponent(ts)}}&limit=240`;
                const res = await fetch(url, {{ cache: 'no-store' }});
                if (!res.ok) throw new Error(`HTTP ${{res.status}}`);
                const payload = await res.json();
                const series = Array.isArray(payload.item_series) ? payload.item_series : [];

                if (!series.length) {{
                    Plotly.react('itemChart', [], {{ title: `${{ITEM_NAME}} • ${{ts}} (no data)` }}, {{ responsive: true, displaylogo: false }});
                    status.textContent = 'No chart data available for this timeframe.';
                    return;
                }}

                const x = series.map((p) => new Date((Number(p.timestamp) || 0) * 1000));
                const low = series.map((p) => Number(p.avg_low || 0));
                const high = series.map((p) => Number(p.avg_high || 0));
                const spread = series.map((p) => Math.max(0, Number(p.avg_high || 0) - Number(p.avg_low || 0)));
                const volume = series.map((p) => Number(p.high_vol || 0) + Number(p.low_vol || 0));

                const traces = [
                    {{ x, y: low, mode: 'lines', name: 'Insta-Sell / Low', line: {{ color: '{chart_colours.BUY}', width: 1.6 }} }},
                    {{ x, y: high, mode: 'lines', name: 'Insta-Buy / High', line: {{ color: '{chart_colours.SELL}', width: 1.6 }} }},
                    {{ x, y: spread, mode: 'lines', name: 'Spread', yaxis: 'y2', line: {{ color: '#4da3ff', width: 1.2 }} }},
                    {{ x, y: volume, type: 'bar', name: 'Volume', yaxis: 'y3', marker: {{ color: '#1f6b8b', opacity: 0.45 }} }}
                ];

                const layout = {{
                    title: `${{ITEM_NAME}} • ${{ts}}`,
                    paper_bgcolor: '#171a21',
                    plot_bgcolor: '#171a21',
                    font: {{ color: '#e6ecff', family: 'Segoe UI, sans-serif' }},
                    hovermode: 'x unified',
                    margin: {{ t: 42, r: 48, b: 36, l: 56 }},
                    xaxis: {{ domain: [0, 1], anchor: 'y', gridcolor: '#2a3244' }},
                    yaxis: {{ title: 'Price (GP)', domain: [0.34, 1], gridcolor: '#2a3244' }},
                    yaxis2: {{ title: 'Spread', overlaying: 'y', side: 'right', gridcolor: '#2a3244' }},
                    yaxis3: {{ title: 'Volume', domain: [0, 0.25], gridcolor: '#2a3244' }},
                    legend: {{ orientation: 'h', x: 0, y: 1.08 }}
                }};

                Plotly.react('itemChart', traces, layout, {{ responsive: true, displaylogo: false }});

                const summary = payload.item_summary || {{}};
                const lastIdx = Math.max(series.length - 1, 0);
                const liveBuy = Number(summary.buy || low[lastIdx] || 0);
                const liveSell = Number(summary.sell || high[lastIdx] || 0);
                const liveSpread = Number(summary.spread || spread[lastIdx] || Math.max(0, liveSell - liveBuy));
                const liveVolume = Number(summary.volume || volume[lastIdx] || 0);

                document.getElementById('statBuy').textContent = fmt(liveBuy);
                document.getElementById('statSell').textContent = fmt(liveSell);
                document.getElementById('statSpread').textContent = fmt(liveSpread);
                document.getElementById('statRoi').textContent = fmtRoi(liveSpread, liveBuy);
                document.getElementById('statVolume').textContent = fmt(liveVolume);

                document.getElementById('detailBuy').textContent = fmt(liveBuy);
                document.getElementById('detailSell').textContent = fmt(liveSell);
                document.getElementById('detailSpread').textContent = fmt(liveSpread);
                document.getElementById('detailRoi').textContent = fmtRoi(liveSpread, liveBuy);
                document.getElementById('detailVolume').textContent = fmt(liveVolume);
                const lastPoint = x[lastIdx] instanceof Date && !Number.isNaN(x[lastIdx].getTime()) ? x[lastIdx].toLocaleString() : '—';
                document.getElementById('detailLastPoint').textContent = lastPoint;

                status.textContent = `Loaded ${{series.length}} points for ${{ts}}.`;
            }} catch (err) {{
                const errorText = String(err || '').toLowerCase();
                const hint = (errorText.includes('failed to fetch') || errorText.includes('networkerror'))
                    ? 'Network issue while loading chart data. Retry in a moment.'
                    : `Failed to load chart: ${{err}}`;
                document.getElementById('statusLine').textContent = hint;
            }}
        }}

        document.querySelectorAll('.tf-btn').forEach((btn) => {{
            btn.addEventListener('click', () => loadItemChart(btn.dataset.ts || '1h'));
        }});

        const initialTs = (window.location.hash || '#1h').replace('#', '') || '1h';
        loadItemChart(initialTs);
    </script>
    </main>
</body>
</html>
"""

