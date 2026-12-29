from __future__ import annotations

import html
import json
from urllib.parse import quote

try:
    from app.backend import chart_colours
except ImportError:  # flat layout (the frozen app puts the backend folder on the path)
    import chart_colours  # type: ignore


PLOTLY_CDN_URL = "https://cdn.plot.ly/plotly-2.35.2.min.js"
HTML2CANVAS_CDN_URL = "https://cdn.jsdelivr.net/npm/html2canvas@1.4.1/dist/html2canvas.min.js"


def render_item_page_minimal(
    item_id: int,
    item_name: str,
    sample_count: int,
    last_buy: int,
    last_sell: int,
    last_margin: int,
    last_volume: int,
) -> str:
    safe_name = html.escape(str(item_name or "Unknown Item"))
    safe_js_name = json.dumps(str(item_name or "Unknown Item"))
    item_id_i = int(item_id or 0)
    sample_count_i = int(sample_count or 0)
    buy_i = int(last_buy or 0)
    sell_i = int(last_sell or 0)
    spread_i = int(last_margin or 0)
    volume_i = int(last_volume or 0)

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
    # Prefer wiki-hosted image to avoid third-party cookie warnings from services.runescape.com.
    wiki_icon_name = quote(str(item_name or "").replace(" ", "_"))
    ge_sprite_url = f"https://oldschool.runescape.wiki/images/{wiki_icon_name}.png" if wiki_icon_name else ""
    _on_err = "this.style.display='none'"
    hero_item_img_html = (
        f"<img class='hero-item-img' id='heroItemImg' src='{ge_sprite_url}' alt='{safe_name}' onerror=\"{_on_err}\" />"
        if ge_sprite_url else ""
    )
    footer_item_img_html = (
        f"<img class='footer-item-img' src='{ge_sprite_url}' alt='{safe_name}' onerror=\"{_on_err}\" />"
        if ge_sprite_url else ""
    )

    return f"""
<!DOCTYPE html>
<html lang=\"en\" dir=\"auto\">
<head>
  <meta charset=\"UTF-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\" />
  <meta name=\"description\" content=\"{safe_name} — live OSRS price chart, spread, ROI, volume, alerts and layout tools.\" />
  <meta name=\"color-scheme\" content=\"dark light\" />
  <meta name=\"theme-color\" content=\"#ffffff\" media=\"(prefers-color-scheme: light)\" />
  <meta name=\"theme-color\" content=\"#0f172a\" media=\"(prefers-color-scheme: dark)\" />
  <link rel=\"canonical\" href=\"/item/{quote(str(item_name or ''))}\" />
  <title>{safe_name} | RYUREX</title>
  <link rel=\"icon\" type=\"image/png\" sizes=\"96x96\" href=\"/assets/favicon-96x96.png\" />
  <link rel=\"icon\" href=\"/assets/favicon.svg\" type=\"image/svg+xml\" sizes=\"any\" />
  <link rel=\"icon\" href=\"/assets/favicon.ico\" />
  <link rel=\"apple-touch-icon\" href=\"/assets/apple-touch-icon.png\" />
  <link rel=\"manifest\" href=\"/assets/site.webmanifest\" />
    <script src="{PLOTLY_CDN_URL}"></script>
    <script src="https://unpkg.com/lightweight-charts@4.2.1/dist/lightweight-charts.standalone.production.js"></script>
    <script src="{HTML2CANVAS_CDN_URL}"></script>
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
    body {{ margin:0; background: radial-gradient(circle at 20% -10%, #1d2638, var(--bg) 45%); color:var(--text); font-family: Segoe UI, system-ui, -apple-system, sans-serif; }}
    .wrap {{ width:100%; max-width:98vw; margin:0 auto; padding:20px 16px 20px 6px; box-sizing:border-box; }}
    /* Hero: item image left, title centre-left, RYUREX logo far right */
    .hero {{ display:flex; align-items:center; gap:12px; margin-bottom:12px; }}
    .hero-item-img {{ width:78px; height:78px; object-fit:contain; border-radius:14px; border:1px solid var(--border); background:#0f1523; image-rendering:pixelated; flex-shrink:0; }}
    .hero-info {{ flex:1; min-width:0; }}
    .hero-logo {{ width:78px; height:78px; object-fit:cover; border-radius:14px; border:1px solid var(--border); background:#0f1523; flex-shrink:0; }}
    .hero-title {{ font-size:1.35rem; font-weight:800; }}
    .hero-sub {{ color:var(--muted); margin-top:2px; }}
    .top-row {{ display:flex; flex-wrap:wrap; gap:8px; margin-bottom:12px; }}
    .status-pill {{ padding:6px 10px; border-radius:999px; border:1px solid var(--border); background:var(--panel); color:var(--muted); font-size:.85rem; }}
    .grid {{ display:grid; grid-template-columns:repeat(6,minmax(120px,1fr)); gap:10px; margin-bottom:12px; }}
    .card {{ background:linear-gradient(180deg,var(--panel),var(--panel-2)); border:1px solid var(--border); border-radius:10px; padding:12px; }}
    .k {{ color:var(--muted); font-size:.8rem; }}
    .v {{ font-size:1.05rem; font-weight:700; margin-top:4px; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
    .controls {{ display:flex; gap:8px; align-items:center; flex-wrap:wrap; margin-bottom:10px; }}
    .controls.tight {{ gap:6px; margin-bottom:8px; }}
    .text-input {{ padding:8px; border-radius:8px; border:1px solid var(--border); background:#111726; color:var(--text); min-width:0; }}
    button {{ border:1px solid var(--border); background:#182033; color:var(--text); padding:8px 12px; border-radius:8px; cursor:pointer; }}
    button:hover {{ border-color:var(--accent); }}
    .controls.tight button, .controls.tight .text-input, .controls.tight select {{ padding:7px 10px; font-size:.84rem; }}
    .engine-note {{ display:inline-flex; align-items:center; padding:5px 10px; border-radius:999px; border:1px solid var(--border); background:#111726; color:var(--muted); font-size:.78rem; }}
    .engine-note.fallback {{ border-color:#ff9f43; color:#ffc27a; background:#1b1620; }}
    .chart-state-badge {{ padding:4px 9px; border-radius:999px; border:1px solid var(--border); background:#111726; color:var(--muted); font-size:.78rem; }}
    .chart-state-badge.init {{ border-color:#6f7d98; color:#c8d6f2; }}
    .chart-state-badge.loading_layout {{ border-color:#4da3ff; color:#9cc9ff; }}
    .chart-state-badge.ready {{ border-color:#2ecc71; color:#8ce0a9; }}
    .chart-state-badge.autosaving {{ border-color:#f7c948; color:#f7c948; }}
    .chart-state-badge.save_error {{ border-color:#ff5c7a; color:#ff9aaa; }}
    .chart-state-badge.fallback_plotly {{ border-color:#ff9f43; color:#ffc27a; }}
    .autosave-badge {{ padding:4px 9px; border-radius:999px; border:1px solid var(--border); background:#111726; color:var(--muted); font-size:.78rem; }}
    .autosave-badge.pending {{ border-color:#4da3ff; color:#9cc9ff; }}
    .autosave-badge.saving {{ border-color:#f7c948; color:#f7c948; }}
    .autosave-badge.saved {{ border-color:#2ecc71; color:#8ce0a9; }}
    .autosave-badge.error {{ border-color:#ff5c7a; color:#ff9aaa; }}
    .toast-container {{ position:fixed; top:16px; right:16px; z-index:9999; display:flex; flex-direction:column; gap:8px; pointer-events:none; max-width:min(360px, calc(100vw - 32px)); }}
    .toast {{ pointer-events:auto; padding:10px 12px; border-radius:10px; border:1px solid var(--border); background:rgba(17,23,38,.96); color:var(--text); box-shadow:0 10px 30px rgba(0,0,0,.28); font-size:.84rem; line-height:1.35; opacity:0; transform:translateY(-6px); transition:opacity .18s ease, transform .18s ease; }}
    .toast.show {{ opacity:1; transform:translateY(0); }}
    .toast.info {{ border-color:#4da3ff; }}
    .toast.success {{ border-color:#2ecc71; }}
    .toast.warn {{ border-color:#f7c948; }}
    .toast.error {{ border-color:#ff5c7a; }}
    .table-wrap {{ background:var(--panel); border:1px solid var(--border); border-radius:10px; overflow:hidden; }}
    table {{ width:100%; border-collapse:collapse; font-size:.9rem; }}
    th, td {{ padding:10px 8px; border-bottom:1px solid var(--border); text-align:left; }}
    th {{ color:var(--muted); font-weight:600; background:#121621; }}
    /* Chart container: fixed height + min-height prevents collapse when Plotly is loading */
    #itemChart {{ width:100%; height:640px; min-height:640px; display:block; }}
    #itemChartRsi {{ width:100%; height:140px; min-height:140px; display:none; border-top:1px solid var(--border); }}
    .chart-workbench {{ display:grid; grid-template-columns:270px minmax(0, 1fr); gap:12px; align-items:stretch; margin:0 0 12px -4px; }}
    .chart-workbench.sidebar-hidden {{ grid-template-columns:1fr; }}
    .chart-workbench.sidebar-hidden #chartSidebar {{ display:none; }}
    .chart-sidebar {{ display:flex; flex-direction:column; gap:12px; min-width:0; margin-left:0; }}
    .chart-main {{ display:flex; flex-direction:column; gap:12px; min-width:0; }}
    .chart-topbar {{ display:flex; gap:12px; align-items:flex-start; justify-content:space-between; flex-wrap:wrap; }}
    .chart-underbar {{ display:flex; flex-direction:column; gap:10px; }}
    .chart-sidebar .controls, .chart-main .controls {{ margin-bottom:0; }}
    .chart-sidebar #drawTools {{ flex-direction:column; flex-wrap:nowrap; align-items:flex-start; gap:4px; }}
    .chart-sidebar #drawTools button {{ text-align:left; width:270px; }}
    .chart-sidebar #drawTools .small {{ margin-top:2px; }}
    #indicatorTools {{ justify-content:flex-start; margin-left:0; padding:8px 10px; border:1px solid var(--border); border-radius:10px; background:#111726; flex-wrap:wrap; }}
    #indicatorTools label {{ display:inline-flex; align-items:center; gap:4px; }}
    #indicatorTools .ind-group {{ display:inline-flex; align-items:center; gap:6px; padding:2px 8px; border:1px solid #222a3a; border-radius:8px; background:#0e1422; }}
    #indicatorTools .ind-group-label {{ font-size:.7rem; color:var(--muted); text-transform:uppercase; letter-spacing:.06em; padding-right:4px; border-right:1px solid #222a3a; margin-right:2px; }}
    #drawManager {{ display:flex; flex-direction:column; gap:8px; align-items:stretch; }}
    #drawManager .draw-manager-actions {{ display:flex; gap:4px; flex-direction:column; align-items:stretch; }}
    #drawManager .draw-manager-actions button {{ width:100%; text-align:left; white-space:normal; line-height:1.15; padding:6px 8px; }}
    #drawManager .draw-manager-meta {{ display:block; max-width:100%; white-space:normal; line-height:1.25; word-break:break-word; }}
    .chart-outer {{ position:relative; width:100%; }}
    .chart-meta-bar {{ display:flex; gap:8px; flex-wrap:wrap; align-items:center; margin:0 0 12px 0; padding:10px 12px; border:1px solid var(--border); border-radius:10px; background:linear-gradient(180deg,#121826,#101522); }}
    .chart-meta-pill {{ display:inline-flex; align-items:center; gap:6px; padding:5px 10px; border-radius:999px; border:1px solid var(--border); background:#111726; color:var(--muted); font-size:.8rem; }}
    .chart-meta-pill strong {{ color:var(--text); font-weight:700; }}
    #chartPlaceholder {{
      position:absolute; inset:0; display:flex; align-items:center; justify-content:center;
      color:var(--muted); font-size:.9rem; pointer-events:none; z-index:1;
    }}
    .small {{ font-size:.8rem; color:var(--muted); }}
    .alert-panel {{ display:none; background:linear-gradient(180deg,#151c2b,#111726); border:1px solid var(--border); border-radius:10px; padding:12px; margin-bottom:12px; }}
    .alert-grid {{ display:grid; grid-template-columns:repeat(2,minmax(180px,1fr)); gap:10px; }}
    .alert-label {{ display:flex; flex-direction:column; gap:4px; color:var(--muted); font-size:.82rem; }}
    .modal-backdrop {{ position:fixed; inset:0; z-index:9998; background:rgba(7,10,18,.72); display:none; align-items:center; justify-content:center; padding:20px; }}
    .modal-backdrop.open {{ display:flex; }}
    .modal-card {{ width:min(680px, calc(100vw - 32px)); max-height:min(80vh, 760px); overflow:auto; border:1px solid var(--border); border-radius:14px; background:linear-gradient(180deg,#151c2b,#111726); box-shadow:0 18px 60px rgba(0,0,0,.42); padding:16px; }}
    .modal-title {{ font-size:1.05rem; font-weight:800; margin-bottom:6px; }}
    .modal-body {{ color:var(--muted); font-size:.86rem; line-height:1.45; }}
    .modal-grid {{ display:grid; grid-template-columns:repeat(2,minmax(220px,1fr)); gap:10px; margin:14px 0; }}
    .modal-pane {{ border:1px solid var(--border); border-radius:10px; background:#0f1523; padding:10px; }}
    .modal-pane h4 {{ margin:0 0 8px 0; font-size:.86rem; color:var(--text); }}
    .modal-pre {{ margin:0; white-space:pre-wrap; word-break:break-word; font-family:ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size:.78rem; color:#c8d6f2; }}
    .modal-actions {{ display:flex; gap:8px; flex-wrap:wrap; margin-top:14px; }}
    .modal-note {{ margin-top:10px; color:#f7c948; font-size:.8rem; }}
    .ind-form-grid {{ display:grid; grid-template-columns:1fr auto; gap:8px 12px; align-items:center; }}
    .ind-form-grid input[type=color] {{ width:40px; height:28px; padding:2px; border-radius:4px; border:1px solid var(--border); cursor:pointer; }}
    .ind-tab-btn {{ padding:4px 10px; font-size:.78rem; border:1px solid var(--border); border-radius:6px; background:#111726; color:var(--muted); cursor:pointer; }}
    .ind-tab-btn.active {{ background:#1a2540; color:var(--text); border-color:#4da3ff; }}
    .ind-settings-panel {{ display:none; }}
    .ind-settings-panel.active {{ display:block; }}
    .footer-bar {{ margin-top:14px; border:1px solid var(--border); border-radius:10px; background:linear-gradient(180deg,var(--panel),var(--panel-2)); padding:12px; display:flex; justify-content:space-between; align-items:center; gap:12px; }}
    .footer-item {{ display:flex; align-items:center; gap:10px; color:var(--muted); }}
    .footer-images {{ display:flex; gap:8px; align-items:center; }}
    .footer-item-img {{ width:48px; height:48px; object-fit:contain; border-radius:8px; border:1px solid var(--border); background:#0f1523; image-rendering:pixelated; }}
    .footer-mascot {{ width:72px; height:72px; object-fit:contain; border-radius:10px; border:1px solid var(--border); background:#0f1523; }}
    .item-chip {{ display:inline-flex; align-items:center; gap:8px; border:1px solid var(--border); border-radius:8px; padding:5px 8px; background:#111726; color:var(--text); }}
    @media (max-width:1100px) {{ .grid {{ grid-template-columns:repeat(3,minmax(130px,1fr)); }} .chart-workbench {{ grid-template-columns:1fr; margin-left:0; }} .chart-sidebar {{ margin-left:0; }} .chart-topbar {{ flex-direction:column; align-items:stretch; }} #indicatorTools {{ margin-left:0; justify-content:flex-start; }} }}
    @media (max-width:900px) {{ .hero {{ flex-wrap:wrap; }} .hero-item-img, .hero-logo {{ width:56px; height:56px; }} .grid {{ grid-template-columns:repeat(2,minmax(120px,1fr)); }} .alert-grid {{ grid-template-columns:1fr; }} .text-input {{ width:100%; }} #drawManager {{ align-items:stretch; }} }}
    @media (max-width:640px) {{ #drawTools {{ display:none; }} #drawTools.mobile-open {{ display:flex; flex-wrap:wrap; }} #drawTools.mobile-open button {{ width:100%; }} #drawManager {{ display:none; }} #drawManager.mobile-open {{ display:flex; }} #drawToolsToggle {{ display:inline-flex !important; }} #drawManagerToggle {{ display:inline-flex !important; }} }}
    /* search results dropdown */
    #searchDropdown {{ position:absolute; top:100%; left:0; right:0; z-index:999; background:var(--panel); border:1px solid var(--border); border-radius:0 0 8px 8px; max-height:300px; overflow-y:auto; display:none; }}
    #searchDropdown .s-item {{ display:flex; align-items:center; gap:8px; padding:7px 10px; cursor:pointer; font-size:.88rem; border-bottom:1px solid #1e2840; }}
    #searchDropdown .s-item:last-child {{ border-bottom:none; }}
    #searchDropdown .s-item:hover {{ background:#1d2748; }}
    #searchDropdown .s-icon {{ width:28px; height:28px; object-fit:contain; image-rendering:pixelated; flex-shrink:0; border-radius:4px; background:#0f1523; }}
    #searchDropdown .s-meta {{ font-size:.75rem; color:var(--muted); margin-left:auto; }}
    .s-star {{ background:none; border:none; cursor:pointer; color:var(--muted); font-size:.95rem; padding:0 2px 0 4px; flex-shrink:0; line-height:1; }}
    .s-star:hover, .s-star.starred {{ color:#f7c948; }}
    .hero-star {{ background:none; border:1px solid transparent; border-radius:6px; cursor:pointer; font-size:1.5rem; color:var(--muted); padding:2px 6px; line-height:1; transition:color .15s,border-color .15s; }}
    .hero-star:hover, .hero-star.starred {{ color:#f7c948; border-color:#f7c948; }}
    .preset-bar {{ display:flex; gap:6px; flex-wrap:wrap; margin-bottom:10px; }}
    .preset-btn {{ border:1px solid var(--border); background:#111726; color:var(--muted); padding:5px 10px; border-radius:999px; cursor:pointer; font-size:.82rem; white-space:nowrap; }}
    .preset-btn:hover, .preset-btn.active {{ border-color:var(--accent); color:var(--text); background:#1a2440; }}
    .search-wrap {{ position:relative; flex:1; min-width:0; }}
    .drawing-row {{ display:flex; gap:8px; align-items:center; padding:5px 6px; border:1px solid transparent; border-radius:8px; cursor:pointer; margin-bottom:4px; }}
    .drawing-row:hover {{ background:#16213a; }}
    .drawing-row.selected {{ border-color:var(--accent); background:#16213a; }}
    .drawing-row-main {{ min-width:0; flex:1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
    .drawing-row input[type="checkbox"] {{ cursor:pointer; }}
    .drawing-color {{ width:28px; height:22px; padding:0; border-radius:6px; border:1px solid var(--border); background:#111726; cursor:pointer; }}
    .drawing-width, .drawing-dash {{ height:24px; border-radius:6px; border:1px solid var(--border); background:#111726; color:var(--text); font-size:.74rem; padding:0 4px; cursor:pointer; }}
    .drawing-width {{ width:52px; }}
    .drawing-dash {{ width:68px; }}
    .signal-badge {{ display:inline-flex; align-items:center; padding:4px 8px; border-radius:999px; border:1px solid var(--border); background:#111726; color:var(--muted); font-size:.75rem; white-space:nowrap; }}
    .signal-badge.good {{ border-color:var(--ok); color:#8ce0a9; }}
    .signal-badge.warn {{ border-color:#f7c948; color:#ffd97a; }}
    .signal-badge.bad {{ border-color:var(--bad); color:#ff9aaa; }}
    /* v2 a11y: visible keyboard focus */
    :focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; border-radius: 4px; }}
    a:focus:not(:focus-visible), button:focus:not(:focus-visible), input:focus:not(:focus-visible) {{ outline: none; }}
    /* v2 a11y: screen-reader-only utility */
    .sr-only {{ position:absolute; inline-size:1px; block-size:1px; padding:0; margin:-1px; overflow:hidden; clip:rect(0,0,0,0); white-space:nowrap; border:0; }}
    /* v2 motion: respect reduced-motion preference */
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
  <div id=\"main-content\" class=\"wrap\" role=\"main\">
    <div class=\"hero\">
      <div style="display:flex;flex-direction:column;align-items:center;gap:6px;">
        <a href="/dashboard" style="text-decoration:none;font-size:.82rem;padding:4px 10px;border:1px solid var(--border);border-radius:6px;color:var(--accent);background:#111726;white-space:nowrap;" title="Back to Dashboard">← Dashboard</a>
        {hero_item_img_html}
      </div>
      <div class=\"hero-info\">
        <div style="display:flex;align-items:center;gap:8px;">
          <div class=\"hero-title\">{safe_name}</div>
          <button type="button" id="heroStarBtn" class="hero-star" onclick="toggleCurrentFav()" title="Toggle Favorite">☆</button>
        </div>
        <div class="hero-search" style="display:flex;gap:8px;margin-top:8px;">
          <div class="search-wrap" style="flex:1;">
            <input id="itemQuickSearch" class="text-input" style="width:100%;box-sizing:border-box;" type="text" placeholder="Search another item…" autocomplete="off" />
            <div id="searchDropdown"></div>
          </div>
          <button type="button" onclick="openItemFromSearch()">Open</button>
        </div>
      </div>
      <a href="/dashboard" style="text-decoration:none;"><img class="hero-logo" src="/assets/ryurex_mascot.png" alt="RYUREX" /></a>
    </div>
    <div class="preset-bar" id="presetBar">
      <span class="small" style="align-self:center;padding-right:2px;">Jump to:</span>
      <button type="button" class="preset-btn" data-preset="recent">🕓 Recent</button>
      <button type="button" class="preset-btn" data-preset="favorites">⭐ Favorites</button>
      <button type="button" class="preset-btn" data-preset="snapshots">📊 Has Data</button>
      <button type="button" class="preset-btn" onclick="openAlertPanel()">🔔 Alerter</button>
      <button type="button" class="preset-btn" onclick="exportChartScreenshot()">📷 Screenshot</button>
      <button type="button" class="preset-btn" data-preset="clear" aria-label="Clear item search preset" style="margin-left:auto;">✕</button>
    </div>
    <div class=\"top-row\">
      <span class=\"status-pill\">Item ID: {item_id_i:,}</span>
      <span class=\"status-pill\">Samples: {sample_count_i:,}</span>
      <span class=\"status-pill\"><a href=\"/item/\" style=\"color:inherit;text-decoration:none;\">← Item Index</a></span>
    </div>

    <div class=\"grid\">
      <div class=\"card\"><div class=\"k\">Buy</div><div class=\"v mono\" id=\"statBuy\">{buy_display}</div></div>
      <div class=\"card\"><div class=\"k\">Sell</div><div class=\"v mono\" id=\"statSell\">{sell_display}</div></div>
      <div class=\"card\"><div class=\"k\">Spread</div><div class=\"v mono\" id=\"statSpread\">{spread_display}</div></div>
      <div class=\"card\"><div class=\"k\">ROI %</div><div class=\"v mono\" id=\"statRoi\">{roi_display}</div></div>
      <div class=\"card\"><div class=\"k\">24h Volume</div><div class=\"v mono\" id=\"statVolume\">{volume_display}</div></div>
      <div class=\"card\"><div class=\"k\">Timestep</div><div class=\"v mono\" id=\"statTimestep\">1h</div></div>
    </div>

    <div id="chartWorkbench" class="chart-workbench">

      <!-- LEFT SIDEBAR: Draw tools + Drawing Manager -->
      <div id="chartSidebar" class="chart-sidebar">
        <div style="display:none;" id="drawToolsToggle"><button type="button" onclick="document.getElementById('drawTools').classList.toggle('mobile-open')" style="width:100%;">⚒ Draw Tools</button></div>
        <div style="display:none;" id="drawManagerToggle"><button type="button" onclick="document.getElementById('drawManager').classList.toggle('mobile-open')" style="width:100%;">📐 Drawing Manager</button></div>

    <div class=\"controls tight\" id=\"drawTools\">
      <span class=\"small\">Draw:</span>
      <button type=\"button\" onclick=\"setDrawMode('zoom')\">Select</button>
      <button type="button" onclick="setDrawMode('drawline')" title="Trendline">↗ Line</button>
      <button type="button" onclick="setDrawMode('drawrect')" title="Rectangle">▭ Rect</button>
      <button type="button" onclick="addHLine()" title="Horizontal line">═ HLine</button>
      <button type="button" onclick="addVLine()" title="Vertical line">║ VLine</button>
      <button type="button" onclick="addFibLite()" title="Fib Lite">∿ Fib</button>
      <button type="button" onclick="addTextDrawing()" title="Text note">T Text</button>
      <button type="button" onclick="addPriceBand()" title="Price target band">⬛ Band</button>
      <button type="button" onclick="addPin()" title="Annotation pin">📌 Pin</button>
      <button type="button" onclick="addVwapAnchor()" title="Anchor VWAP from selected time">∿ VWAP</button>
      <button type=\"button\" onclick=\"clearDrawings()\">Clear Drawings</button>
      <button type="button" onclick="showShortcutHelp()" title="Keyboard shortcuts">? Help</button>
      <span class=\"small\" id=\"drawState\">Draw mode ready.</span>
    </div>

    <div class=\"controls\" id=\"drawManager\">
      <div style=\"display:flex;flex-direction:column;gap:6px;width:100%;\">
        <span class=\"small\">Drawing Manager</span>
        <input type="text" id="drawingSearch" class="text-input" placeholder="Filter drawings…" oninput="_refreshDrawingManager()" style="font-size:.78rem;padding:3px 8px;border-radius:6px;width:100%;margin-bottom:2px;box-sizing:border-box;" />
        <div id=\"drawingList\" class=\"small\" style=\"max-height:130px;overflow:auto;border:1px solid var(--border);border-radius:8px;padding:6px;background:#111726;width:100%;box-sizing:border-box;\">No drawings.</div>
      </div>
      <div class=\"draw-manager-actions\">
        <button type=\"button\" onclick=\"deleteSelectedDrawings()\">Delete Sel</button>
        <button type=\"button\" onclick=\"setAlertFromSelectedHLine()\">Alert HLine</button>
        <button type="button" onclick="importExampleDrawings()">Example Set</button>
        <button type="button" onclick="importDrawings()">Import Draw</button>
        <button type="button" onclick="exportDrawings()">Export Draw</button>
        <button type="button" onclick="exportIndicators()" title="Export enabled indicators with formulas as JSON file">Export Ind</button>
        <button type="button" onclick="importIndicators()" title="Import indicators JSON file">Import Ind</button>
        <button type="button" onclick="exportFullTemplate()">Export Tpl</button>
        <button type="button" onclick="importFullTemplate()">Import Tpl</button>
      </div>
      <span id="drawManagerState" class="small draw-manager-meta">Click row to select. Checkbox toggles show/hide.</span>
      <span id="drawManagerHint" class="small draw-manager-meta">Plotly: drag line/rect/H/V/text. Row controls: color/width/dash. Fib Lite: drag anchors.</span>
    </div>

      </div><!-- end .chart-sidebar -->

      <!-- RIGHT MAIN: Timeframe controls + chart -->
      <div id="chartMain" class="chart-main">

        <div class=\"controls tight\" id=\"timeBtns\">
      <button type=\"button\" id=\"drawSidebarToggle\" onclick=\"toggleDrawSidebar()\" title=\"Toggle draw sidebar\">⊞ Draw</button>
      <button type=\"button\" class=\"tf-btn\" data-ts=\"5m\">5m</button>
      <button type=\"button\" class=\"tf-btn\" data-ts=\"1h\">1h</button>
      <button type=\"button\" class=\"tf-btn\" data-ts=\"6h\">6h</button>
      <button type=\"button\" class=\"tf-btn\" data-ts=\"24h\">24h</button>
      <button type=\"button\" class=\"tf-btn\" data-ts=\"1wk\">1wk</button>
      <button type=\"button\" class=\"tf-btn\" data-ts=\"1mo\">1mo</button>
      <button type=\"button\" class=\"tf-btn\" data-ts=\"5mo\">5mo</button>
      <button type=\"button\" class=\"tf-btn\" data-ts=\"1y\">1y</button>
      <button type=\"button\" onclick=\"zoomChartIn()\" title=\"Zoom in\">＋</button>
      <button type=\"button\" onclick=\"zoomChartOut()\" title=\"Zoom out\">－</button>
      <button type=\"button\" onclick=\"resetChartZoom()\" title=\"Reset zoom\">Reset Zoom</button>
      <button type=\"button\" onclick=\"openTaxCalculator()\" title=\"Open GE tax calculator\">Tax Calc</button>
      <button type=\"button\" onclick=\"openChartSettings()\" title=\"Open chart settings\">⚙ Settings</button>
      <button type=\"button\" id=\"refreshBtn\" onclick=\"refreshCurrentChart()\" title=\"Refresh current chart\">⟳ Refresh</button>
      <button type=\"button\" onclick=\"forceReloadChart()\" title=\"Force reload data and redraw\">↻ Force Reload</button>
      <select id=\"barStyleSelect\" onchange=\"setBarStyle(this.value)\" title=\"Chart bar/series style\" style=\"padding:4px 6px;font-size:.78rem;background:#111726;color:var(--text);border:1px solid var(--border);border-radius:6px;cursor:pointer;\">
        <option value=\"line\">Line</option>
        <option value=\"area\">Area</option>
        <option value=\"candle\">Candles</option>
        <option value=\"bar\">Bars</option>
      </select>
    </div>

    <div class=\"controls tight\" id=\"indicatorTools\">
      <span class=\"small\">Indicators:</span>
      <span class=\"ind-group\" title=\"Moving averages &amp; trend-following overlays\">
        <span class=\"ind-group-label\">Trend / MA</span>
        <label class=\"small\"><input id=\"indSMA\" type=\"checkbox\" /> SMA</label>
        <label class=\"small\"><input id=\"indSMA2\" type=\"checkbox\" /> SMA 2</label>
        <label class=\"small\"><input id=\"indEMA\" type=\"checkbox\" /> EMA</label>
        <label class="small"><input id="indAHMA" type="checkbox" /> 72S HMA</label>
        <label class=\"small\"><input id=\"indVWMA\" type=\"checkbox\" /> VWMA</label>
        <label class=\"small\"><input id=\"indAST\" type=\"checkbox\" /> Adaptive ST</label>
      </span>
      <span class=\"ind-group\" title=\"Volatility &amp; channel bands\">
        <span class=\"ind-group-label\">Volatility / Bands</span>
        <label class="small"><input id="indBOLL" type="checkbox" /> Bollinger</label>
        <label class=\"small\"><input id=\"indKELTNER\" type=\"checkbox\" /> Keltner</label>
        <label class=\"small\"><input id=\"indDONCHIAN\" type=\"checkbox\" /> Donchian</label>
      </span>
      <span class=\"ind-group\" title=\"Momentum &amp; mean-reversion oscillators\">
        <span class=\"ind-group-label\">Oscillators</span>
        <label class=\"small\"><input id=\"indRSI\" type=\"checkbox\" /> RSI</label>
        <label class=\"small\"><input id=\"indSTOCHRSI\" type=\"checkbox\" /> StochRSI</label>
        <label class=\"small\"><input id=\"indMACD\" type=\"checkbox\" /> MACD</label>
        <label class=\"small\"><input id=\"indCCI\" type=\"checkbox\" /> CCI</label>
      </span>
      <span class=\"ind-group\" title=\"Market microstructure quality gates\">
        <span class=\"ind-group-label\">Microstructure</span>
        <label class=\"small\"><input id=\"indILLIQ\" type=\"checkbox\" /> ILLIQ</label>
        <label class=\"small\"><input id=\"indROLL\" type=\"checkbox\" /> Roll Edge</label>
        <label class=\"small\"><input id=\"indCV\" type=\"checkbox\" /> CV Gate</label>
      </span>
      <span class=\"ind-group\" title=\"GE buy-limit cycle markers\">
        <span class=\"ind-group-label\">GE Cycles</span>
        <label class=\"small\"><input id=\"indFOURH\" type=\"checkbox\" /> 4h Cycle</label>
        <label class=\"small\"><input id=\"indGEReset\" type=\"checkbox\" onchange=\"toggleGeResetWindows(this.checked)\" /> GE Reset</label>
      </span>
      <button type=\"button\" onclick=\"openIndicatorSettings('SMA')\">⚙ Ind Settings</button>
      <button type=\"button\" onclick=\"addCustomIndicator()\">Add Custom</button>
    </div>

    <div id=\"alertPanel\" class=\"alert-panel\">
      <div class=\"small\" style=\"margin-bottom:10px;\">Create alert for <b>{safe_name}</b> (ID {item_id_i:,}). Leave fields empty to skip a condition.</div>
      <div class=\"alert-grid\">
        <label class=\"alert-label\">Buy Alert ≤
          <input id=\"alertBuy\" class=\"text-input\" type=\"number\" min=\"0\" placeholder=\"e.g. 500000\" />
        </label>
        <label class=\"alert-label\">Sell Alert ≥
          <input id=\"alertSell\" class=\"text-input\" type=\"number\" min=\"0\" placeholder=\"e.g. 600000\" />
        </label>
        <label class=\"alert-label\" style=\"justify-content:flex-end;\">
          <span><input id=\"alertVolumeSpike\" type=\"checkbox\" /> Volume Spike Alert</span>
        </label>
        <label class=\"alert-label\" style=\"justify-content:flex-end;\">
          <span><input id=\"alertNotifyOnce\" type=\"checkbox\" checked /> Notify once</span>
        </label>
      </div>
      <div style=\"display:flex;gap:8px;margin-top:10px;flex-wrap:wrap;\">
        <button type=\"button\" onclick=\"saveItemAlert()\">Save Alert</button>
        <button type=\"button\" onclick=\"closeAlertPanel()\">Close</button>
        <span id=\"alertStatus\" class=\"small\" style=\"align-self:center;\"></span>
      </div>
    </div>

    <div class=\"table-wrap chart-outer\" style=\"margin-bottom:12px;\">
      <div id=\"notesPanelToggle\" style=\"margin-bottom:6px;display:flex;align-items:center;gap:8px;\">
        <button type="button" class="small" style="padding:2px 10px;font-size:.78rem;" onclick="toggleNotesPanel()">📝 Notes</button>
        <span id="notesSavedBadge" class="small" style="color:var(--muted);display:none;">Saved</span>
        <button type="button" class="small" style="padding:2px 10px;font-size:.78rem;" onclick="toggleAlertHistoryPanel()">🔔 Alert History</button>
        <input id="chartTitleInput" class="text-input" type="text" maxlength="120" placeholder="Chart title" style="padding:2px 8px;font-size:.78rem;min-width:180px;" />
        <button type="button" class="small" style="padding:2px 10px;font-size:.78rem;" onclick="applyChartTitleFromInput()">Apply Title</button>
      </div>
      <div id="alertHistoryPanel" style="display:none;margin-bottom:8px;border:1px solid var(--border);border-radius:8px;padding:8px;background:var(--panel);">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
          <span class="small" style="color:var(--muted);">Recent alerts for this item</span>
          <button type="button" class="small" style="padding:2px 8px;font-size:.78rem;" onclick="loadAlertHistory()">↻ Refresh</button>
        </div>
        <div id="alertHistoryList" class="small" style="max-height:140px;overflow:auto;color:var(--text);">Loading…</div>
      </div>
      <div id="notesPanel" style="display:none;margin-bottom:8px;border:1px solid var(--border);border-radius:8px;padding:8px;background:var(--panel);">
        <textarea id="itemNoteTextarea" rows="4" style="width:100%;background:#111726;color:var(--text);border:1px solid var(--border);border-radius:6px;font-size:.83rem;padding:6px;resize:vertical;box-sizing:border-box;" placeholder="Add notes for this item…"></textarea>
        <div style="display:flex;gap:6px;margin-top:6px;">
          <button type="button" onclick="saveItemNote()">Save Note</button>
          <button type="button" onclick="clearItemNote()">Clear</button>
        </div>
      </div>
      <div id=\"chartPlaceholder\">Loading chart…</div>
      <div id=\"itemChart\"></div>
      <div id=\"itemChartRsi\"></div>
    </div>

    <div class=\"chart-meta-bar\" id=\"chartMetaBar\">
      <span class=\"chart-meta-pill\" style=\"gap:6px;\">
        <label for=\"engineModeSelect\" class=\"small\">Engine</label>
        <select id=\"engineModeSelect\" class=\"text-input\" style=\"padding:3px 8px;font-size:.78rem;border-radius:6px;min-width:130px;\">
          <option value=\"plotly\">Plotly (default)</option>
          <option value=\"tvlite\">Lightweight Charts</option>
        </select>
        <strong id=\"chartMetaEngine\" style=\"display:none;\">plotly</strong>
      </span>
      <span id=\"engineFallbackHint\" class=\"engine-note\"></span>
      <span class=\"chart-meta-pill\">Timeframe <strong id=\"chartMetaTimeframe\">1h</strong></span>
      <span class=\"chart-meta-pill\">Points <strong id=\"chartMetaPoints\">0</strong></span>
      <span class=\"chart-meta-pill\">Last Point <strong id=\"chartMetaLastPoint\">—</strong></span>
      <span class=\"chart-meta-pill\" id=\"pairOverlayMeta\">Pair Overlay <strong>Off</strong></span>
      <button type="button" onclick="setPairOverlayFromPrompt()" title="Overlay another item price series" style="padding:3px 8px;font-size:.78rem;border-radius:6px;">Pair Overlay</button>
      <button type="button" onclick="clearPairOverlay()" title="Clear pair overlay" style="padding:3px 8px;font-size:.78rem;border-radius:6px;">Clear Pair</button>
      <button type="button" onclick="exportChartPng()" title="Save chart as PNG" style="padding:3px 8px;font-size:.78rem;border-radius:6px;">📷 PNG</button>
    </div>

      </div><!-- end .chart-main -->
    </div><!-- end .chart-workbench -->

    <div class=\"controls tight\" id=\"layoutTools\">
      <span class=\"small\">Layout:</span>
      <select id=\"layoutList\" class=\"text-input\" style=\"max-width:220px;\"></select>
      <input id=\"layoutNameInput\" class=\"text-input\" type=\"text\" value=\"default\" maxlength=\"64\" style=\"max-width:180px;\" />
      <button type=\"button\" id=\"layoutAccessBtn\" onclick=\"enableLayoutPersistenceLogin()\">Layout Login</button>
      <button type=\"button\" onclick=\"manualSaveLayout()\">Save Layout</button>
      <button type=\"button\" onclick=\"reloadActiveLayout()\">Reload Layout</button>
      <button type=\"button\" onclick=\"deleteSelectedLayout()\">Delete Layout</button>
      <span id=\"chartStateBadge\" class=\"chart-state-badge init\">Init</span>
      <span id=\"autosaveBadge\" class=\"autosave-badge\">Idle</span>
      <span id=\"layoutState\" class=\"small\">Autosave ready.</span>
    </div>


    <div class="card" id="pairsPanel" style="margin-bottom:12px;">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
        <div>
          <div class="k">Pairs View</div>
          <div class="small" id="pairsSummary">Loading curated pair relationships…</div>
        </div>
        <button type="button" id="pairsRefreshBtn" onclick="refreshPairsView()">Refresh Pairs</button>
      </div>
      <div class="small" id="pairsStatus" style="margin-top:8px;">Waiting for first load.</div>
      <div class="table-wrap" style="margin-top:10px;">
        <table>
          <thead>
            <tr>
              <th>Pair</th>
              <th>Focus Action</th>
              <th>Z-Score</th>
              <th>Beta</th>
              <th>Half-Life</th>
              <th>p-value</th>
            </tr>
          </thead>
          <tbody id="pairsTableBody">
            <tr><td colspan="6" class="small">Loading pair analysis…</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class=\"table-wrap\">
      <table>
        <thead><tr><th>Field</th><th>Value</th></tr></thead>
        <tbody>
          <tr><td>Item Name</td><td>{safe_name}</td></tr>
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

  <div id=\"toastContainer\" class=\"toast-container\" aria-live=\"polite\" aria-atomic=\"true\"></div>

  <div id=\"conflictDialog\" class=\"modal-backdrop\" aria-hidden=\"true\">
    <div class=\"modal-card\" role=\"dialog\" aria-modal=\"true\" aria-labelledby=\"conflictDialogTitle\">
      <div id=\"conflictDialogTitle\" class=\"modal-title\">Newer Layout Version Found</div>
      <div class=\"modal-body\">Another tab or device saved this layout more recently. Choose how to continue.</div>
      <div class=\"modal-grid\">
        <div class=\"modal-pane\">
          <h4>Your Local Changes</h4>
          <pre id=\"conflictClientSummary\" class=\"modal-pre\">—</pre>
        </div>
        <div class=\"modal-pane\">
          <h4>Latest Saved Version</h4>
          <pre id=\"conflictServerSummary\" class=\"modal-pre\">—</pre>
        </div>
      </div>
      <div id=\"conflictReviewPane\" class=\"modal-pane\" style=\"display:none;\">
        <h4>Review Changes</h4>
        <pre id=\"conflictReviewDetails\" class=\"modal-pre\">—</pre>
      </div>
      <div class=\"modal-note\">Overwrite will replace newer saved changes.</div>
      <div class=\"modal-actions\">
        <button type=\"button\" id=\"conflictUseLatestBtn\">Use Latest</button>
        <button type=\"button\" id=\"conflictOverwriteBtn\">Overwrite with Mine</button>
        <button type=\"button\" id=\"conflictReviewBtn\">Review Changes</button>
        <button type=\"button\" id=\"conflictCancelBtn\">Cancel</button>
        <button type=\"button\" id=\"conflictMergeBtn\" title=\"Keep all drawings from both versions (dedup by ID, prefer local)\">Merge (Keep All)</button>
      </div>
    </div>
  </div>

  <div id=\"layoutDiffDialog\" class=\"modal-backdrop\" aria-hidden=\"true\">
    <div class=\"modal-card\" role=\"dialog\" aria-modal=\"true\" aria-labelledby=\"layoutDiffDialogTitle\">
      <div id=\"layoutDiffDialogTitle\" class=\"modal-title\">Layout Diff</div>
      <div class=\"modal-body\">Compare two saved layouts for drawing, indicator, and viewport drift.</div>
      <div class=\"modal-grid\">
        <div class=\"modal-pane\">
          <h4>Left Layout</h4>
          <select id=\"layoutDiffLeft\" class=\"text-input\" style=\"width:100%;\"></select>
        </div>
        <div class=\"modal-pane\">
          <h4>Right Layout</h4>
          <select id=\"layoutDiffRight\" class=\"text-input\" style=\"width:100%;\"></select>
        </div>
      </div>
      <div class=\"modal-pane\">
        <h4>Diff Summary</h4>
        <pre id=\"layoutDiffSummary\" class=\"modal-pre\">—</pre>
      </div>
      <div class=\"modal-actions\">
        <button type=\"button\" id=\"layoutDiffRefreshBtn\">Compare</button>
        <button type=\"button\" id=\"layoutDiffCloseBtn\">Close</button>
      </div>
    </div>
  </div>

  <div id=\"collaborationDialog\" class=\"modal-backdrop\" aria-hidden=\"true\">
    <div class=\"modal-card\" role=\"dialog\" aria-modal=\"true\" aria-labelledby=\"collaborationDialogTitle\">
      <div id=\"collaborationDialogTitle\" class=\"modal-title\">Collaborative Layouts</div>
      <div class=\"modal-body\">Use the existing VPS sync store as a collaboration source, then copy or import collaborator packets scoped to authenticated users.</div>
      <div class=\"modal-grid\">
        <div class=\"modal-pane\">
          <h4>Sync Identity</h4>
          <pre id=\"collabIdentitySummary\" class=\"modal-pre\">Checking collaboration access…</pre>
        </div>
        <div class=\"modal-pane\">
          <h4>Packet Summary</h4>
          <pre id=\"collabPacketSummary\" class=\"modal-pre\">No collaboration packet prepared yet.</pre>
        </div>
      </div>
      <div class=\"modal-actions\">
        <button type=\"button\" id=\"collabRefreshBtn\">Refresh</button>
        <button type=\"button\" id=\"collabCopyBtn\">Copy Packet</button>
        <button type=\"button\" id=\"collabImportBtn\">Import Packet</button>
        <button type=\"button\" id=\"collabCloseBtn\">Close</button>
      </div>
    </div>
  </div>

  <div id=\"chartSettingsDialog\" class=\"modal-backdrop\" aria-hidden=\"true\">
    <div class=\"modal-card\" role=\"dialog\" aria-modal=\"true\" aria-labelledby=\"chartSettingsTitle\">
      <div id=\"chartSettingsTitle\" class=\"modal-title\">Chart Settings</div>
      <div class=\"modal-body\">Configure chart rendering defaults and visibility toggles.</div>
      <div class=\"modal-grid\">
        <div class=\"modal-pane\">
          <h4>Display</h4>
          <div class=\"small\" style=\"display:grid;grid-template-columns:1fr auto;gap:8px;align-items:center;\">
            <label for=\"setChartHeight\">Chart Height</label>
            <input id=\"setChartHeight\" type=\"range\" min=\"460\" max=\"900\" step=\"10\" value=\"640\" />
            <label for=\"setIndicatorOpacity\">Indicator Opacity</label>
            <input id=\"setIndicatorOpacity\" type=\"range\" min=\"20\" max=\"100\" step=\"5\" value=\"80\" />
            <label for=\"setShowSpread\">Show Spread</label>
            <input id=\"setShowSpread\" type=\"checkbox\" />
            <label for=\"setShowLastPoint\">Show Last Traded Price</label>
            <input id=\"setShowLastPoint\" type=\"checkbox\" checked />
            <label for=\"setShowRsUpdates\">Show RS Updates</label>
            <input id=\"setShowRsUpdates\" type=\"checkbox\" />
            <label for=\"setShowBuyLine\">Show Buy Line</label>
            <input id=\"setShowBuyLine\" type=\"checkbox\" checked />
            <label for=\"setShowSellLine\">Show Sell Line</label>
            <input id=\"setShowSellLine\" type=\"checkbox\" checked />
            <label for=\"setSplitVolume\">Split Volume Bars</label>
            <input id=\"setSplitVolume\" type=\"checkbox\" checked />
            <label for=\"setShowGeReset\">Show GE Reset Windows</label>
            <input id=\"setShowGeReset\" type=\"checkbox\" />
          </div>
        </div>
        <div class=\"modal-pane\">
          <h4>Price / Indicator Style</h4>
          <div class=\"small\" style=\"display:grid;grid-template-columns:1fr auto;gap:8px;align-items:center;\">
            <label for=\"setPriceView\">Price View</label>
            <select id=\"setPriceView\" class=\"text-input\" style=\"padding:4px 6px;font-size:.8rem;\">
              <option value=\"split\">Buy + Sell Split</option>
              <option value=\"weighted\">Weighted Average</option>
            </select>
            <label for=\"setSmaColor\">SMA Color</label>
            <input id=\"setSmaColor\" type=\"color\" value=\"#f7c948\" />
            <label for=\"setEmaColor\">EMA Color</label>
            <input id=\"setEmaColor\" type=\"color\" value=\"#ff8f4d\" />
            <label for=\"setRsiColor\">RSI Color</label>
            <input id=\"setRsiColor\" type=\"color\" value=\"#c792ea\" />
          </div>
        </div>
      </div>
      <div class=\"modal-actions\">
        <button type=\"button\" onclick=\"setAllIndicatorsEnabled(true)\">Indicators ON</button>
        <button type=\"button\" onclick=\"setAllIndicatorsEnabled(false)\">Indicators OFF</button>
        <button type=\"button\" onclick=\"applyChartSettings()\">Apply</button>
        <button type=\"button\" onclick=\"forceReloadChart()\">Force Reload</button>
        <button type=\"button\" onclick=\"closeChartSettings()\">Close</button>
      </div>
    </div>
  </div>

  <div id=\"taxCalcDialog\" class=\"modal-backdrop\" aria-hidden=\"true\">
    <div class=\"modal-card\" role=\"dialog\" aria-modal=\"true\" aria-labelledby=\"taxCalcTitle\">
      <div id=\"taxCalcTitle\" class=\"modal-title\">GE Tax Calculator</div>
      <div class=\"modal-body\">Interactive tax calculator. Uses 2% GE tax with floor/cap logic.</div>
      <div class=\"modal-grid\">
        <div class=\"modal-pane\">
          <h4>Inputs</h4>
          <div class=\"small\" style=\"display:grid;grid-template-columns:1fr auto;gap:8px;align-items:center;\">
            <label for=\"taxBuyPrice\">Buy price (gp)</label>
            <input id=\"taxBuyPrice\" class=\"text-input\" type=\"number\" min=\"1\" value=\"100000\" style=\"width:130px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"taxSellPrice\">Sell price (gp)</label>
            <input id=\"taxSellPrice\" class=\"text-input\" type=\"number\" min=\"1\" value=\"105000\" style=\"width:130px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"taxQty\">Quantity</label>
            <input id=\"taxQty\" class=\"text-input\" type=\"number\" min=\"1\" value=\"1\" style=\"width:130px;padding:4px 6px;font-size:.8rem;\" />
          </div>
        </div>
        <div class=\"modal-pane\">
          <h4>Results</h4>
          <pre id=\"taxCalcOutput\" class=\"modal-pre\">Set values and click Calculate.</pre>
        </div>
      </div>
      <div class=\"modal-actions\">
        <button type=\"button\" onclick=\"recalcTaxCalculator()\">Calculate</button>
        <button type=\"button\" onclick=\"closeTaxCalculator()\">Close</button>
      </div>
    </div>
  </div>

  <div id=\"indSettingsDialog\" class=\"modal-backdrop\" aria-hidden=\"true\">
    <div class=\"modal-card\" role=\"dialog\" aria-modal=\"true\" aria-labelledby=\"indSettingsTitle\" style=\"width:min(680px,calc(100vw - 32px));max-height:min(90vh,800px);\">
      <div style=\"display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;\">
        <div id=\"indSettingsTitle\" class=\"modal-title\">Indicator Settings</div>
        <button type=\"button\" onclick=\"closeIndicatorSettings()\" style=\"background:none;border:none;color:var(--muted);font-size:1.1rem;cursor:pointer;padding:4px 8px;\">✕</button>
      </div>
      <div id=\"indSettingsTabs\" style=\"display:flex;gap:4px;flex-wrap:wrap;margin-bottom:12px;\">
        <button type=\"button\" class=\"ind-tab-btn active\" data-key=\"SMA\" onclick=\"_indSettingsTab('SMA')\">SMA</button>
        <button type=\"button\" class=\"ind-tab-btn\" data-key=\"SMA2\" onclick=\"_indSettingsTab('SMA2')\">SMA 2</button>
        <button type=\"button\" class=\"ind-tab-btn\" data-key=\"EMA\" onclick=\"_indSettingsTab('EMA')\">EMA</button>
        <button type=\"button\" class=\"ind-tab-btn\" data-key=\"RSI\" onclick=\"_indSettingsTab('RSI')\">RSI</button>
        <button type=\"button\" class=\"ind-tab-btn\" data-key=\"ADAPTIVE_SUPERTREND\" onclick=\"_indSettingsTab('ADAPTIVE_SUPERTREND')\">Adaptive ST</button>
        <button type=\"button\" class=\"ind-tab-btn\" data-key=\"ILLIQ_168\" onclick=\"_indSettingsTab('ILLIQ_168')\">ILLIQ</button>
        <button type=\"button\" class=\"ind-tab-btn\" data-key=\"ROLL_EDGE_72\" onclick=\"_indSettingsTab('ROLL_EDGE_72')\">Roll Edge</button>
        <button type=\"button\" class=\"ind-tab-btn\" data-key=\"CV_REGIME_168\" onclick=\"_indSettingsTab('CV_REGIME_168')\">CV Gate</button>
        <button type=\"button\" class=\"ind-tab-btn\" data-key=\"VWMA\" onclick=\"_indSettingsTab('VWMA')\">VWMA</button>
        <button type=\"button\" class=\"ind-tab-btn\" data-key=\"MACD\" onclick=\"_indSettingsTab('MACD')\">MACD</button>
        <button type=\"button\" class=\"ind-tab-btn\" data-key=\"KELTNER\" onclick=\"_indSettingsTab('KELTNER')\">Keltner</button>
        <button type=\"button\" class=\"ind-tab-btn\" data-key=\"STOCHRSI\" onclick=\"_indSettingsTab('STOCHRSI')\">StochRSI</button>
        <button type=\"button\" class=\"ind-tab-btn\" data-key=\"DONCHIAN\" onclick=\"_indSettingsTab('DONCHIAN')\">Donchian</button>
        <button type=\"button\" class=\"ind-tab-btn\" data-key=\"CCI\" onclick=\"_indSettingsTab('CCI')\">CCI</button>
        <button type=\"button\" class=\"ind-tab-btn\" data-key=\"FOUR_H_CYCLE\" onclick=\"_indSettingsTab('FOUR_H_CYCLE')\">4h Cycle</button>
      </div>
      <div id=\"indPanel_SMA\" class=\"ind-settings-panel active\">
        <div class=\"modal-grid\">
          <div class=\"modal-pane\"><h4>Inputs</h4><div class=\"small ind-form-grid\">
            <label for=\"indSMA_length\">Length</label><input id=\"indSMA_length\" type=\"number\" min=\"2\" max=\"500\" value=\"20\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indSMA_source\">Source</label><select id=\"indSMA_source\" class=\"text-input ind-input\" style=\"padding:4px 6px;font-size:.8rem;\"><option value=\"close\">Close (mid)</option><option value=\"high\">High (ask)</option><option value=\"low\">Low (bid)</option><option value=\"hl2\">HL/2</option><option value=\"ohlc4\">OHLC/4</option></select>
            <label for=\"indSMA_offset\">Offset (bars)</label><input id=\"indSMA_offset\" type=\"number\" min=\"-100\" max=\"100\" value=\"0\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indSMA_smoothing\">Smoothing</label><select id=\"indSMA_smoothing\" class=\"text-input ind-input\" style=\"padding:4px 6px;font-size:.8rem;\"><option value=\"none\">None</option><option value=\"sma\">SMA</option><option value=\"ema\">EMA</option><option value=\"wma\">WMA</option></select>
            <label for=\"indSMA_timeframe\">Timeframe</label><select id=\"indSMA_timeframe\" class=\"text-input ind-input\" style=\"padding:4px 6px;font-size:.8rem;\"><option value=\"\">Chart</option><option value=\"5m\">5m</option><option value=\"1h\">1h</option><option value=\"6h\">6h</option><option value=\"24h\">24h</option></select>
          </div></div>
          <div class=\"modal-pane\"><h4>Style</h4><div class=\"small ind-form-grid\">
            <label for=\"indSMA_color\">Rising Color</label><input id=\"indSMA_color\" type=\"color\" value=\"#ff5c7a\" class=\"ind-input\" />
            <label for=\"indSMA_fallingColor\">Falling Color</label><input id=\"indSMA_fallingColor\" type=\"color\" value=\"#24d17e\" class=\"ind-input\" />
            <label for=\"indSMA_width\">Line Width</label><input id=\"indSMA_width\" type=\"number\" min=\"1\" max=\"6\" value=\"2\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indSMA_priceLine\">Show Price Line</label><input id=\"indSMA_priceLine\" type=\"checkbox\" checked class=\"ind-input\" />
            <label for=\"indSMA_priceLineColor\">Price Line Color</label><input id=\"indSMA_priceLineColor\" type=\"color\" value=\"#f7c948\" class=\"ind-input\" />
          </div></div>
        </div>
      </div>
      <div id=\"indPanel_SMA2\" class=\"ind-settings-panel\">
        <div class=\"modal-grid\">
          <div class=\"modal-pane\"><h4>Inputs</h4><div class=\"small ind-form-grid\">
            <label for=\"indSMA2_length\">Length</label><input id=\"indSMA2_length\" type=\"number\" min=\"2\" max=\"500\" value=\"50\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indSMA2_source\">Source</label><select id=\"indSMA2_source\" class=\"text-input ind-input\" style=\"padding:4px 6px;font-size:.8rem;\"><option value=\"close\">Close (mid)</option><option value=\"high\">High (ask)</option><option value=\"low\">Low (bid)</option><option value=\"hl2\">HL/2</option><option value=\"ohlc4\">OHLC/4</option></select>
            <label for=\"indSMA2_offset\">Offset (bars)</label><input id=\"indSMA2_offset\" type=\"number\" min=\"-100\" max=\"100\" value=\"0\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indSMA2_smoothing\">Smoothing</label><select id=\"indSMA2_smoothing\" class=\"text-input ind-input\" style=\"padding:4px 6px;font-size:.8rem;\"><option value=\"none\">None</option><option value=\"sma\">SMA</option><option value=\"ema\">EMA</option><option value=\"wma\">WMA</option></select>
            <label for=\"indSMA2_timeframe\">Timeframe</label><select id=\"indSMA2_timeframe\" class=\"text-input ind-input\" style=\"padding:4px 6px;font-size:.8rem;\"><option value=\"\">Chart</option><option value=\"5m\">5m</option><option value=\"1h\">1h</option><option value=\"6h\">6h</option><option value=\"24h\">24h</option></select>
          </div></div>
          <div class=\"modal-pane\"><h4>Style</h4><div class=\"small ind-form-grid\">
            <label for=\"indSMA2_color\">Rising Color</label><input id=\"indSMA2_color\" type=\"color\" value=\"#ff5c7a\" class=\"ind-input\" />
            <label for=\"indSMA2_fallingColor\">Falling Color</label><input id=\"indSMA2_fallingColor\" type=\"color\" value=\"#24d17e\" class=\"ind-input\" />
            <label for=\"indSMA2_width\">Line Width</label><input id=\"indSMA2_width\" type=\"number\" min=\"1\" max=\"6\" value=\"2\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indSMA2_priceLine\">Show Price Line</label><input id=\"indSMA2_priceLine\" type=\"checkbox\" class=\"ind-input\" />
            <label for=\"indSMA2_priceLineColor\">Price Line Color</label><input id=\"indSMA2_priceLineColor\" type=\"color\" value=\"#a0d468\" class=\"ind-input\" />
          </div></div>
        </div>
      </div>
      <div id=\"indPanel_EMA\" class=\"ind-settings-panel\">
        <div class=\"modal-grid\">
          <div class=\"modal-pane\"><h4>Inputs</h4><div class=\"small ind-form-grid\">
            <label for=\"indEMA_length\">Length</label><input id=\"indEMA_length\" type=\"number\" min=\"2\" max=\"500\" value=\"21\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indEMA_source\">Source</label><select id=\"indEMA_source\" class=\"text-input ind-input\" style=\"padding:4px 6px;font-size:.8rem;\"><option value=\"close\">Close (mid)</option><option value=\"high\">High (ask)</option><option value=\"low\">Low (bid)</option><option value=\"hl2\">HL/2</option><option value=\"ohlc4\">OHLC/4</option></select>
            <label for=\"indEMA_offset\">Offset (bars)</label><input id=\"indEMA_offset\" type=\"number\" min=\"-100\" max=\"100\" value=\"0\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indEMA_smoothing\">Smoothing</label><select id=\"indEMA_smoothing\" class=\"text-input ind-input\" style=\"padding:4px 6px;font-size:.8rem;\"><option value=\"none\">None</option><option value=\"sma\">SMA</option><option value=\"ema\">EMA</option><option value=\"wma\">WMA</option></select>
            <label for=\"indEMA_timeframe\">Timeframe</label><select id=\"indEMA_timeframe\" class=\"text-input ind-input\" style=\"padding:4px 6px;font-size:.8rem;\"><option value=\"\">Chart</option><option value=\"5m\">5m</option><option value=\"1h\">1h</option><option value=\"6h\">6h</option><option value=\"24h\">24h</option></select>
          </div></div>
          <div class=\"modal-pane\"><h4>Style</h4><div class=\"small ind-form-grid\">
            <label for=\"indEMA_color\">MA Color</label><input id=\"indEMA_color\" type=\"color\" value=\"#ff8f4d\" class=\"ind-input\" />
            <label for=\"indEMA_width\">Line Width</label><input id=\"indEMA_width\" type=\"number\" min=\"1\" max=\"6\" value=\"2\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indEMA_priceLine\">Show Price Line</label><input id=\"indEMA_priceLine\" type=\"checkbox\" checked class=\"ind-input\" />
            <label for=\"indEMA_priceLineColor\">Price Line Color</label><input id=\"indEMA_priceLineColor\" type=\"color\" value=\"#ff8f4d\" class=\"ind-input\" />
          </div></div>
        </div>
      </div>
      <div id=\"indPanel_RSI\" class=\"ind-settings-panel\">
        <div class=\"modal-grid\">
          <div class=\"modal-pane\"><h4>Inputs</h4><div class=\"small ind-form-grid\">
            <label for=\"indRSI_length\">Length</label><input id=\"indRSI_length\" type=\"number\" min=\"2\" max=\"200\" value=\"14\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indRSI_source\">Source</label><select id=\"indRSI_source\" class=\"text-input ind-input\" style=\"padding:4px 6px;font-size:.8rem;\"><option value=\"close\">Close (mid)</option><option value=\"high\">High</option><option value=\"low\">Low</option><option value=\"hl2\">HL/2</option></select>
            <label for=\"indRSI_upperBand\">Overbought Level</label><input id=\"indRSI_upperBand\" type=\"number\" min=\"50\" max=\"95\" value=\"70\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indRSI_lowerBand\">Oversold Level</label><input id=\"indRSI_lowerBand\" type=\"number\" min=\"5\" max=\"50\" value=\"30\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          </div></div>
          <div class=\"modal-pane\"><h4>Style</h4><div class=\"small ind-form-grid\">
            <label for=\"indRSI_color\">RSI Line</label><input id=\"indRSI_color\" type=\"color\" value=\"#c792ea\" class=\"ind-input\" />
            <label for=\"indRSI_width\">Line Width</label><input id=\"indRSI_width\" type=\"number\" min=\"1\" max=\"6\" value=\"2\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indRSI_upperColor\">Overbought Line</label><input id=\"indRSI_upperColor\" type=\"color\" value=\"#ff9f43\" class=\"ind-input\" />
            <label for=\"indRSI_lowerColor\">Oversold Line</label><input id=\"indRSI_lowerColor\" type=\"color\" value=\"#24d17e\" class=\"ind-input\" />
          </div></div>
        </div>
      </div>
      <div id=\"indPanel_ADAPTIVE_SUPERTREND\" class=\"ind-settings-panel\">
        <div class=\"modal-grid\">
          <div class=\"modal-pane\"><h4>Inputs</h4><div class=\"small ind-form-grid\">
            <label for=\"indAST_atr_length\">ATR Length</label><input id=\"indAST_atr_length\" type=\"number\" min=\"2\" max=\"100\" value=\"10\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indAST_factor\">Factor</label><input id=\"indAST_factor\" type=\"number\" min=\"0.5\" max=\"20\" step=\"0.5\" value=\"3\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indAST_training_length\">Training Length</label><input id=\"indAST_training_length\" type=\"number\" min=\"20\" max=\"500\" value=\"100\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          </div></div>
          <div class=\"modal-pane\"><h4>Style</h4><div class=\"small ind-form-grid\">
            <label for=\"indAST_color\">Bull Color</label><input id=\"indAST_color\" type=\"color\" value=\"#00ffbb\" class=\"ind-input\" />
            <label for=\"indAST_width\">Line Width</label><input id=\"indAST_width\" type=\"number\" min=\"1\" max=\"6\" value=\"2\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          </div></div>
        </div>
      </div>
      <div id=\"indPanel_ILLIQ_168\" class=\"ind-settings-panel\">
        <div class=\"modal-pane\" style=\"width:100%;\"><h4>Inputs + Style</h4><div class=\"small ind-form-grid\">
          <label for=\"indILLIQ_length\">Lookback Length</label><input id=\"indILLIQ_length\" type=\"number\" min=\"10\" max=\"500\" value=\"168\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          <label for=\"indILLIQ_quantile\">Top Quantile</label><input id=\"indILLIQ_quantile\" type=\"number\" min=\"0.5\" max=\"0.99\" step=\"0.05\" value=\"0.75\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          <label for=\"indILLIQ_color\">Color</label><input id=\"indILLIQ_color\" type=\"color\" value=\"#4da3ff\" class=\"ind-input\" />
          <label for=\"indILLIQ_width\">Line Width</label><input id=\"indILLIQ_width\" type=\"number\" min=\"1\" max=\"6\" value=\"2\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
        </div></div>
      </div>
      <div id=\"indPanel_ROLL_EDGE_72\" class=\"ind-settings-panel\">
        <div class=\"modal-pane\" style=\"width:100%;\"><h4>Inputs + Style</h4><div class=\"small ind-form-grid\">
          <label for=\"indROLL_length\">Lookback Length</label><input id=\"indROLL_length\" type=\"number\" min=\"10\" max=\"500\" value=\"72\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          <label for=\"indROLL_min_ratio\">Min Spread Ratio</label><input id=\"indROLL_min_ratio\" type=\"number\" min=\"0.5\" max=\"10\" step=\"0.5\" value=\"2.0\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          <label for=\"indROLL_color\">Color</label><input id=\"indROLL_color\" type=\"color\" value=\"#ff9f43\" class=\"ind-input\" />
          <label for=\"indROLL_width\">Line Width</label><input id=\"indROLL_width\" type=\"number\" min=\"1\" max=\"6\" value=\"2\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
        </div></div>
      </div>
      <div id=\"indPanel_CV_REGIME_168\" class=\"ind-settings-panel\">
        <div class=\"modal-pane\" style=\"width:100%;\"><h4>Inputs + Style</h4><div class=\"small ind-form-grid\">
          <label for=\"indCV_length\">Lookback Length</label><input id=\"indCV_length\" type=\"number\" min=\"10\" max=\"500\" value=\"168\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          <label for=\"indCV_cv_min\">CV Min</label><input id=\"indCV_cv_min\" type=\"number\" min=\"0\" max=\"1\" step=\"0.05\" value=\"0.15\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          <label for=\"indCV_cv_max\">CV Max</label><input id=\"indCV_cv_max\" type=\"number\" min=\"0\" max=\"2\" step=\"0.05\" value=\"0.6\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          <label for=\"indCV_color\">Color</label><input id=\"indCV_color\" type=\"color\" value=\"#24d17e\" class=\"ind-input\" />
          <label for=\"indCV_width\">Line Width</label><input id=\"indCV_width\" type=\"number\" min=\"1\" max=\"6\" value=\"2\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
        </div></div>
      </div>
      <div id=\"indPanel_VWMA\" class=\"ind-settings-panel\">
        <div class=\"modal-grid\">
          <div class=\"modal-pane\"><h4>Inputs</h4><div class=\"small ind-form-grid\">
            <label for=\"indVWMA_length\">Length</label><input id=\"indVWMA_length\" type=\"number\" min=\"2\" max=\"500\" value=\"20\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indVWMA_source\">Source</label><select id=\"indVWMA_source\" class=\"text-input ind-input\" style=\"padding:4px 6px;font-size:.8rem;\"><option value=\"close\">Close (mid)</option><option value=\"high\">High (ask)</option><option value=\"low\">Low (bid)</option><option value=\"hl2\">HL/2</option><option value=\"ohlc4\">OHLC/4</option></select>
            <label for=\"indVWMA_offset\">Offset (bars)</label><input id=\"indVWMA_offset\" type=\"number\" min=\"-100\" max=\"100\" value=\"0\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          </div></div>
          <div class=\"modal-pane\"><h4>Style</h4><div class=\"small ind-form-grid\">
            <label for=\"indVWMA_color\">MA Color</label><input id=\"indVWMA_color\" type=\"color\" value=\"#00d4ff\" class=\"ind-input\" />
            <label for=\"indVWMA_width\">Line Width</label><input id=\"indVWMA_width\" type=\"number\" min=\"1\" max=\"6\" value=\"2\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          </div></div>
        </div>
      </div>
      <div id=\"indPanel_MACD\" class=\"ind-settings-panel\">
        <div class=\"modal-grid\">
          <div class=\"modal-pane\"><h4>Inputs</h4><div class=\"small ind-form-grid\">
            <label for=\"indMACD_fast\">Fast EMA</label><input id=\"indMACD_fast\" type=\"number\" min=\"2\" max=\"100\" value=\"12\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indMACD_slow\">Slow EMA</label><input id=\"indMACD_slow\" type=\"number\" min=\"2\" max=\"300\" value=\"26\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indMACD_signal\">Signal EMA</label><input id=\"indMACD_signal\" type=\"number\" min=\"2\" max=\"100\" value=\"9\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indMACD_source\">Source</label><select id=\"indMACD_source\" class=\"text-input ind-input\" style=\"padding:4px 6px;font-size:.8rem;\"><option value=\"close\">Close (mid)</option><option value=\"high\">High (ask)</option><option value=\"low\">Low (bid)</option><option value=\"hl2\">HL/2</option><option value=\"ohlc4\">OHLC/4</option></select>
          </div></div>
          <div class=\"modal-pane\"><h4>Style</h4><div class=\"small ind-form-grid\">
            <label for=\"indMACD_color\">MACD Line</label><input id=\"indMACD_color\" type=\"color\" value=\"#4da3ff\" class=\"ind-input\" />
            <label for=\"indMACD_signalColor\">Signal Line</label><input id=\"indMACD_signalColor\" type=\"color\" value=\"#ff9f43\" class=\"ind-input\" />
            <label for=\"indMACD_width\">Line Width</label><input id=\"indMACD_width\" type=\"number\" min=\"1\" max=\"6\" value=\"2\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indMACD_note\">Note</label><span class=\"small\" style=\"color:var(--muted);\">Sub-pane (% of price)</span>
          </div></div>
        </div>
      </div>
      <div id=\"indPanel_KELTNER\" class=\"ind-settings-panel\">
        <div class=\"modal-grid\">
          <div class=\"modal-pane\"><h4>Inputs</h4><div class=\"small ind-form-grid\">
            <label for=\"indKELT_length\">Length</label><input id=\"indKELT_length\" type=\"number\" min=\"2\" max=\"500\" value=\"20\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indKELT_mult\">ATR Mult</label><input id=\"indKELT_mult\" type=\"number\" min=\"0.1\" max=\"10\" step=\"0.1\" value=\"2.0\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indKELT_source\">Source</label><select id=\"indKELT_source\" class=\"text-input ind-input\" style=\"padding:4px 6px;font-size:.8rem;\"><option value=\"close\">Close (mid)</option><option value=\"high\">High (ask)</option><option value=\"low\">Low (bid)</option><option value=\"hl2\">HL/2</option><option value=\"ohlc4\">OHLC/4</option></select>
          </div></div>
          <div class=\"modal-pane\"><h4>Style</h4><div class=\"small ind-form-grid\">
            <label for=\"indKELT_upperColor\">Upper Color</label><input id=\"indKELT_upperColor\" type=\"color\" value=\"#ff9f43\" class=\"ind-input\" />
            <label for=\"indKELT_lowerColor\">Lower Color</label><input id=\"indKELT_lowerColor\" type=\"color\" value=\"#ff9f43\" class=\"ind-input\" />
            <label for=\"indKELT_basisColor\">Basis Color</label><input id=\"indKELT_basisColor\" type=\"color\" value=\"#9fb1d6\" class=\"ind-input\" />
            <label for=\"indKELT_fillOpacity\">Fill Opacity %</label><input id=\"indKELT_fillOpacity\" type=\"number\" min=\"0\" max=\"100\" value=\"10\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indKELT_width\">Line Width</label><input id=\"indKELT_width\" type=\"number\" min=\"1\" max=\"6\" value=\"1\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          </div></div>
        </div>
      </div>
      <div id=\"indPanel_STOCHRSI\" class=\"ind-settings-panel\">
        <div class=\"modal-grid\">
          <div class=\"modal-pane\"><h4>Inputs</h4><div class=\"small ind-form-grid\">
            <label for=\"indSR_rsiLen\">RSI Length</label><input id=\"indSR_rsiLen\" type=\"number\" min=\"2\" max=\"100\" value=\"14\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indSR_stochLen\">Stoch Length</label><input id=\"indSR_stochLen\" type=\"number\" min=\"2\" max=\"100\" value=\"14\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indSR_kSmooth\">%K Smooth</label><input id=\"indSR_kSmooth\" type=\"number\" min=\"1\" max=\"20\" value=\"3\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indSR_dSmooth\">%D Smooth</label><input id=\"indSR_dSmooth\" type=\"number\" min=\"1\" max=\"20\" value=\"3\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indSR_upper\">Overbought</label><input id=\"indSR_upper\" type=\"number\" min=\"50\" max=\"99\" value=\"80\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indSR_lower\">Oversold</label><input id=\"indSR_lower\" type=\"number\" min=\"1\" max=\"50\" value=\"20\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          </div></div>
          <div class=\"modal-pane\"><h4>Style</h4><div class=\"small ind-form-grid\">
            <label for=\"indSR_color\">%K Color</label><input id=\"indSR_color\" type=\"color\" value=\"#4da3ff\" class=\"ind-input\" />
            <label for=\"indSR_dColor\">%D Color</label><input id=\"indSR_dColor\" type=\"color\" value=\"#ff8f4d\" class=\"ind-input\" />
            <label for=\"indSR_width\">Line Width</label><input id=\"indSR_width\" type=\"number\" min=\"1\" max=\"6\" value=\"2\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          </div></div>
        </div>
      </div>
      <div id=\"indPanel_DONCHIAN\" class=\"ind-settings-panel\">
        <div class=\"modal-grid\">
          <div class=\"modal-pane\"><h4>Inputs</h4><div class=\"small ind-form-grid\">
            <label for=\"indDC_length\">Length (bars)</label><input id=\"indDC_length\" type=\"number\" min=\"2\" max=\"500\" value=\"20\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          </div></div>
          <div class=\"modal-pane\"><h4>Style</h4><div class=\"small ind-form-grid\">
            <label for=\"indDC_risingColor\">Rising Color</label><input id=\"indDC_risingColor\" type=\"color\" value=\"#ff5c7a\" class=\"ind-input\" />
            <label for=\"indDC_fallingColor\">Falling Color</label><input id=\"indDC_fallingColor\" type=\"color\" value=\"#24d17e\" class=\"ind-input\" />
            <label for=\"indDC_midColor\">Mid Line Color</label><input id=\"indDC_midColor\" type=\"color\" value=\"#9fb1d6\" class=\"ind-input\" />
            <label for=\"indDC_fillOpacity\">Fill Opacity %</label><input id=\"indDC_fillOpacity\" type=\"number\" min=\"0\" max=\"100\" value=\"8\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indDC_width\">Line Width</label><input id=\"indDC_width\" type=\"number\" min=\"1\" max=\"6\" value=\"1\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          </div></div>
        </div>
      </div>
      <div id=\"indPanel_CCI\" class=\"ind-settings-panel\">
        <div class=\"modal-grid\">
          <div class=\"modal-pane\"><h4>Inputs</h4><div class=\"small ind-form-grid\">
            <label for=\"indCCI_length\">Length</label><input id=\"indCCI_length\" type=\"number\" min=\"2\" max=\"500\" value=\"20\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indCCI_upper\">Upper Band</label><input id=\"indCCI_upper\" type=\"number\" min=\"50\" max=\"500\" value=\"100\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indCCI_lower\">Lower Band (abs)</label><input id=\"indCCI_lower\" type=\"number\" min=\"50\" max=\"500\" value=\"100\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indCCI_source\">Source</label><select id=\"indCCI_source\" class=\"text-input ind-input\" style=\"padding:4px 6px;font-size:.8rem;\"><option value=\"close\">Close (mid)</option><option value=\"high\">High</option><option value=\"low\">Low</option><option value=\"hl2\">HL/2</option></select>
          </div></div>
          <div class=\"modal-pane\"><h4>Style</h4><div class=\"small ind-form-grid\">
            <label for=\"indCCI_color\">Color</label><input id=\"indCCI_color\" type=\"color\" value=\"#c792ea\" class=\"ind-input\" />
            <label for=\"indCCI_width\">Line Width</label><input id=\"indCCI_width\" type=\"number\" min=\"1\" max=\"6\" value=\"2\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          </div></div>
        </div>
      </div>
      <div id=\"indPanel_FOUR_H_CYCLE\" class=\"ind-settings-panel\">
        <div class=\"modal-grid\">
          <div class=\"modal-pane\"><h4>Inputs</h4><div class=\"small ind-form-grid\">
            <label for=\"indFH_length\">Rolling Window (bars)</label><input id=\"indFH_length\" type=\"number\" min=\"4\" max=\"200\" value=\"16\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
            <label for=\"indFH_note\">Note</label><span class=\"small\" style=\"color:var(--muted);\">OSRS buy-limit reset signal (sub-pane)</span>
          </div></div>
          <div class=\"modal-pane\"><h4>Style</h4><div class=\"small ind-form-grid\">
            <label for=\"indFH_color\">Color</label><input id=\"indFH_color\" type=\"color\" value=\"#00ffbb\" class=\"ind-input\" />
            <label for=\"indFH_width\">Line Width</label><input id=\"indFH_width\" type=\"number\" min=\"1\" max=\"6\" value=\"2\" class=\"text-input ind-input\" style=\"width:90px;padding:4px 6px;font-size:.8rem;\" />
          </div></div>
        </div>
      </div>
      <div id=\"indExportPanel\" style=\"display:none;margin-top:10px;border-top:1px solid var(--border);padding-top:10px;\">
        <div style=\"display:flex;align-items:center;gap:8px;margin-bottom:6px;\">
          <span class=\"small\" style=\"color:var(--muted);flex:1;\">Formula JSON — copy &amp; re-import via Add Custom:</span>
          <button type=\"button\" onclick=\"copyIndExportFormula()\" style=\"padding:3px 10px;font-size:.78rem;background:#1a2540;border:1px solid var(--border);color:var(--text);border-radius:6px;cursor:pointer;\">Copy</button>
          <button type=\"button\" onclick=\"document.getElementById('indExportPanel').style.display='none'\" style=\"background:none;border:none;color:var(--muted);cursor:pointer;padding:2px 6px;\">✕</button>
        </div>
        <textarea id=\"indExportTextarea\" readonly style=\"width:100%;height:80px;resize:vertical;font-size:.75rem;font-family:monospace;background:#0d1117;color:#9fb1d6;border:1px solid var(--border);border-radius:6px;padding:6px 8px;box-sizing:border-box;\"></textarea>
      </div>
      <div class=\"modal-actions\">
        <button type=\"button\" onclick=\"applyIndicatorSettings()\">Apply</button>
        <button type=\"button\" onclick=\"resetIndicatorToDefaults()\">Reset Defaults</button>
        <button type=\"button\" onclick=\"deleteCurrentIndicator()\" style=\"color:#ff5c7a;\">🗑 Delete</button>
        <button type=\"button\" onclick=\"exportCurrentIndicatorFormula()\">↗ Export</button>
        <button type=\"button\" onclick=\"closeIndicatorSettings()\">Close</button>
      </div>
    </div>
  </div>

    <footer class=\"footer-bar\">
      <div class=\"footer-item\">
        <span class=\"item-chip\">{safe_name}</span>
        <span class=\"small\">Item ID {item_id_i:,} • Samples {sample_count_i:,}</span>
        <span class=\"small\"><a href=\"/item/\" style=\"color:inherit;text-decoration:none;\">Item Index</a> • <a href=\"https://buymeacoffee.com/ryurex\" target=\"_blank\" rel=\"noopener noreferrer\" style=\"color:inherit;text-decoration:none;\">Buy Me A Coffee</a></span>
      </div>
      <div class="footer-images">
        {footer_item_img_html}
        <img src="/assets/ryurex_mascot.png" alt="RYUREX Mascot" class="footer-mascot" />
      </div>
    </footer>
  </div>

  <script>
    const ITEM_ID = {item_id_i};
    const ITEM_NAME = {safe_js_name};

    const _layoutState = {{
      activeChart: 'item-main',
      activeSymbol: ITEM_NAME,
      activeTimeframe: '1h',
      activeTimeframeLabel: '1h',
      activeLayoutName: 'default',
      layoutPersistenceAvailable: true,
      layoutCapabilityChecked: false,
      layoutAuthenticated: false,
      layoutAuthRequired: false,
      layoutStorageScope: 'unknown',
      layoutAvailabilityMessage: 'Autosave ready.',
      drawings: [],
      indicators: [],
      viewport: {{}},
      autosaveRev: 0,
      autosaveTimer: null,
      autosaveBadgeTimer: null,
      chartState: 'init',
      applyingRemote: false,
      collabIdentity: null,
      collabPacket: null,
      showSpread: false,
      showLastPoint: true,
      showRsUpdates: false,
      showBuyLine: true,
      showSellLine: true,
      priceViewMode: 'split',
      volumeMode: 'split',
      chartHeight: 640,
      indicatorOpacity: 0.8,
      chartTitle: '',
      barStyle: 'line',
    }};
    const _drawManager = {{
      selected: new Set(),
      groupLocked: false,
      magnetSnap: true,
      drag: {{ active: false, startTime: 0, startPrice: 0, moved: false, undoPushed: false }},
      rerenderQueued: false,
      undoStack: [],
      redoStack: [],
      captureMuted: false,
      perf: {{
        dragEvents: 0,
        frameRenders: 0,
        queuedSkips: 0,
          frameMsSamples: [],
        totalDragEvents: 0,
        totalFrameRenders: 0,
        totalQueuedSkips: 0,
        snapshotDragEvents: 0,
        snapshotFrameRenders: 0,
        snapshotQueuedSkips: 0,
        snapshotTs: 0,
        lastEventTs: 0,
          lastFrameTs: 0,
        idleRolloverMs: 2500,
      }},
      adaptive: {{ enabled: true, active: false, skipEvery: 2, skipCounter: 0, lastQueuedSkips: 0, lastFrameRenders: 0 }},
    }};
    let _chartSeriesCache = {{ x: [], mid: [], low: [], high: [], spread: [], buyVolume: [], sellVolume: [] }};
    let _pairOverlay = {{ enabled: false, itemId: 0, itemName: '', x: [], mid: [] }};
    let _tvlite = {{ chart: null, priceSeries: null, buySeries: null, sellSeries: null, volumeSeries: null, rsiChart: null, rsiSeries: null, syncingRange: false, lastTraces: [], lastLayout: null, resizeHandler: null, resizeObserver: null, drawingSeries: [], drawingPriceLines: [], indicatorSeries: [], midPriceLine: null }};
    // Live mid-price line between current insta-buy and insta-sell; refreshed every 60s, spans full chart.
    let _liveMid = {{ value: 0, ts: 0, timer: null }};
    const _LAYOUT_SHARE_QUERY_KEY = 'layout';
    const _COLLAB_PACKET_FORMAT = 'item-chart-collab';
    const _initialSearchParams = new URLSearchParams(window.location.search);
    const _engineParam = _initialSearchParams.get('engine');
    let _requestedChartEngine = 'plotly';
    let _chartEngine = 'plotly';
    let _sharedLayoutSeed = null;
    const _AUTOSAVE_DEBOUNCE_MS = 8000;

    function _setLayoutStateText(msg, isError = false) {{
      const el = document.getElementById('layoutState');
      if (!el) return;
      el.textContent = String(msg || '');
      el.style.color = isError ? '#ff5c7a' : '#9fb1d6';
    }}

    function _setChartState(state = 'init') {{
      const el = document.getElementById('chartStateBadge');
      const safeState = ['init', 'loading_layout', 'ready', 'autosaving', 'save_error', 'fallback_plotly'].includes(String(state || '')) ? String(state) : 'init';
      _layoutState.chartState = safeState;
      if (!el) return;
      el.className = `chart-state-badge ${{safeState}}`;
      el.textContent = {{
        init: 'Init',
        loading_layout: 'Loading Layout',
        ready: 'Ready',
        autosaving: 'Autosaving',
        save_error: 'Save Error',
        fallback_plotly: 'Fallback Plotly',
      }}[safeState] || 'Init';
      _syncEngineUi();
    }}

    function _setAutosaveBadge(state = 'idle', msg = '') {{
      const el = document.getElementById('autosaveBadge');
      if (!el) return;
      if (_layoutState.autosaveBadgeTimer) {{
        clearTimeout(_layoutState.autosaveBadgeTimer);
        _layoutState.autosaveBadgeTimer = null;
      }}
      const safeState = ['idle', 'pending', 'saving', 'saved', 'error'].includes(String(state || '')) ? String(state) : 'idle';
      el.className = `autosave-badge ${{safeState === 'idle' ? '' : safeState}}`.trim();
      if (safeState === 'pending') el.textContent = msg || 'Saving...';
      else if (safeState === 'saving') el.textContent = msg || 'Saving...';
      else if (safeState === 'saved') el.textContent = msg || 'Saved ✓';
      else if (safeState === 'error') el.textContent = msg || 'Save failed ✗';
      else el.textContent = msg || 'Idle';
      if (safeState === 'saved') {{
        _layoutState.autosaveBadgeTimer = setTimeout(() => {{
          const badge = document.getElementById('autosaveBadge');
          if (!badge) return;
          badge.className = 'autosave-badge';
          badge.textContent = 'Idle';
          _layoutState.autosaveBadgeTimer = null;
        }}, 3000);
      }}
    }}

    function showToast(message, level = 'info', opts = {{}}) {{
      const host = document.getElementById('toastContainer');
      if (!host || !message) return;
      const safeLevel = ['info', 'success', 'warn', 'error'].includes(String(level || '')) ? String(level) : 'info';
      const duration = Math.max(1200, Number(opts.duration || 3200));
      const toast = document.createElement('div');
      toast.className = `toast ${{safeLevel}}`;
      toast.textContent = String(message);
      host.appendChild(toast);
      if (host.childElementCount > 4) host.removeChild(host.firstElementChild);
      window.requestAnimationFrame(() => toast.classList.add('show'));
      const removeToast = () => {{
        toast.classList.remove('show');
        setTimeout(() => {{
          if (toast.parentNode === host) host.removeChild(toast);
        }}, 220);
      }};
      setTimeout(removeToast, duration);
    }}

    const _UNDO_SESSION_KEY_PREFIX = 'ryurex_item_chart_undo_v2';

    function _cloneDrawingPayload(value) {{
      if (typeof structuredClone === 'function') return structuredClone(value);
      return JSON.parse(JSON.stringify(value));
    }}

    function _drawingStateSnapshot(reason = '') {{
      return {{
        reason: String(reason || ''),
        drawings: _cloneDrawingPayload(Array.isArray(_layoutState.drawings) ? _layoutState.drawings : []),
        selected: Array.from(_drawManager.selected || []),
      }};
    }}

    function _undoSessionKey() {{
      return [
        _UNDO_SESSION_KEY_PREFIX,
        String(_layoutState.activeChart || 'item-main'),
        String(_layoutState.activeSymbol || ITEM_NAME || 'item'),
        String(_layoutState.activeTimeframe || '1h'),
        String(_layoutState.activeLayoutName || 'default'),
      ].join('::');
    }}

    function _persistUndoHistory() {{
      if (!window.sessionStorage) return;
      try {{
        window.sessionStorage.setItem(_undoSessionKey(), JSON.stringify({{
          undoStack: Array.isArray(_drawManager.undoStack) ? _drawManager.undoStack : [],
          redoStack: Array.isArray(_drawManager.redoStack) ? _drawManager.redoStack : [],
        }}));
      }} catch (_err) {{
      }}
    }}

    function _restoreUndoHistory() {{
      _drawManager.undoStack = [];
      _drawManager.redoStack = [];
      if (!window.sessionStorage) return;
      try {{
        const raw = String(window.sessionStorage.getItem(_undoSessionKey()) || '');
        if (!raw) return;
        const parsed = JSON.parse(raw);
        _drawManager.undoStack = Array.isArray(parsed?.undoStack) ? parsed.undoStack : [];
        _drawManager.redoStack = Array.isArray(parsed?.redoStack) ? parsed.redoStack : [];
      }} catch (_err) {{
        _drawManager.undoStack = [];
        _drawManager.redoStack = [];
      }}
    }}

    function _pushUndoSnapshot(reason = '') {{
      _drawManager.undoStack.push(_drawingStateSnapshot(reason));
      _drawManager.redoStack = [];
      _persistUndoHistory();
      return true;
    }}

    function _popUndoSnapshot() {{
      if (!_drawManager.undoStack.length) return null;
      const snapshot = _drawManager.undoStack.pop() || null;
      _persistUndoHistory();
      return snapshot;
    }}

    function _popRedoSnapshot() {{
      if (!_drawManager.redoStack.length) return null;
      const snapshot = _drawManager.redoStack.pop() || null;
      _persistUndoHistory();
      return snapshot;
    }}

    function _clearUndoSnapshots() {{
      _drawManager.undoStack = [];
      _drawManager.redoStack = [];
      _persistUndoHistory();
    }}

    function _urlSafeBase64Encode(text) {{
      const input = String(text || '');
      const bytes = encodeURIComponent(input).replace(/%([0-9A-F]{{2}})/g, (_, hex) => String.fromCharCode(parseInt(hex, 16)));
      return btoa(bytes).replace(/\\+/g, '-').replace(/\\//g, '_').replace(/=+$/g, '');
    }}

    function _urlSafeBase64Decode(text) {{
      const normalized = String(text || '').replace(/-/g, '+').replace(/_/g, '/');
      const padded = normalized + '==='.slice((normalized.length + 3) % 4);
      const bytes = atob(padded);
      const encoded = Array.from(bytes).map((ch) => `%${{ch.charCodeAt(0).toString(16).padStart(2, '0')}}`).join('');
      return decodeURIComponent(encoded);
    }}

    function _normalizeSharedLayoutPayload(raw) {{
      const item = (raw && typeof raw === 'object') ? raw : null;
      if (!item) return null;
      if (Number(item.version || 1) !== 1) return null;
      if (item.symbol && String(item.symbol) !== String(ITEM_NAME)) return null;
      return {{
        version: 1,
        chart: String(item.chart || _layoutState.activeChart || 'item-main'),
        symbol: String(ITEM_NAME),
        timeframe: _normalizeTs(item.timeframe || _layoutState.activeTimeframe || '1h'),
        layout_name: String(item.layout_name || 'shared'),
        drawings: _cloneDrawingPayload(Array.isArray(item.drawings) ? item.drawings : []),
        indicators: _cloneDrawingPayload(Array.isArray(item.indicators) ? item.indicators : []),
        viewport: (item.viewport && typeof item.viewport === 'object') ? _cloneDrawingPayload(item.viewport) : {{}},
        autosave_rev: Number(item.autosave_rev || 0) || 0,
      }};
    }}

    function _safeCollaboratorLabel(value) {{
      const raw = String(value || '').trim();
      const clean = raw.replace(/[^A-Za-z0-9 _\\-.]+/g, ' ').replace(/\\s+/g, ' ').trim();
      return clean || 'Collaborator';
    }}

    function _collaborativeLayoutName(owner, layoutName) {{
      const left = _safeCollaboratorLabel(owner?.user || owner?.user_scope || owner?.key_id || 'Collaborator');
      const raw = String(layoutName || 'shared').trim() || 'shared';
      const prefix = `${{left}} - `;
      if (raw === left || raw.startsWith(prefix)) {{
        const existing = raw.slice(0, 64).trim();
        return existing || `${{left}} - shared`;
      }}
      const right = _safeCollaboratorLabel(raw);
      const joined = `${{left}} - ${{right}}`.slice(0, 64).trim();
      return joined || 'Collaborator - shared';
    }}

    function _resolveImportedActiveLayoutName(packet, results, fallbackName = '') {{
      const rows = Array.isArray(results) ? results : [];
      const target = String(packet?.active_layout_name || '').trim();
      const applied = rows.filter((row) => String(row?.status || '') === 'merged' || String(row?.status || '') === 'overwritten');
      const matched = applied.find((row) => String(row?.rawLayoutName || '').trim() === target);
      if (matched?.importedName) return String(matched.importedName);
      const firstApplied = applied.find((row) => String(row?.importedName || '').trim());
      if (firstApplied?.importedName) return String(firstApplied.importedName);
      return String(fallbackName || '').trim();
    }}

    function _normalizeCollaborativeLayout(raw, fallbackTimeframe = '1h') {{
      const item = (raw && typeof raw === 'object') ? raw : null;
      if (!item) return null;
      const symbol = String(item.symbol || ITEM_NAME || '').trim();
      if (!symbol || symbol !== String(ITEM_NAME)) return null;
      return {{
        chart: String(item.chart || _layoutState.activeChart || 'item-main'),
        symbol,
        timeframe: _normalizeTs(item.timeframe || fallbackTimeframe || _layoutState.activeTimeframe || '1h'),
        layout_name: String(item.layout_name || 'shared'),
        drawings: _cloneDrawingPayload(Array.isArray(item.drawings) ? item.drawings : []),
        indicators: _cloneDrawingPayload(Array.isArray(item.indicators) ? item.indicators : []),
        viewport: (item.viewport && typeof item.viewport === 'object') ? _cloneDrawingPayload(item.viewport) : {{}},
        autosave_rev: Number(item.autosave_rev || 0) || 0,
      }};
    }}

    function _normalizeCollaborativePacket(raw) {{
      const item = (raw && typeof raw === 'object') ? raw : null;
      if (!item) return null;
      if (String(item.format || '') !== _COLLAB_PACKET_FORMAT) return null;
      if (Number(item.version || 1) !== 1) return null;
      const symbol = String(item.symbol || ITEM_NAME || '').trim();
      if (!symbol || symbol !== String(ITEM_NAME)) return null;
      const timeframe = _normalizeTs(item.timeframe || _layoutState.activeTimeframe || '1h');
      const rawLayouts = Array.isArray(item.layouts) ? item.layouts : [];
      const layouts = rawLayouts
        .map((row) => _normalizeCollaborativeLayout(row, timeframe))
        .filter(Boolean);
      if (!layouts.length) return null;
      return {{
        format: _COLLAB_PACKET_FORMAT,
        version: 1,
        source: String(item.source || 'remote-sync'),
        exported_at: String(item.exported_at || ''),
        owner: {{
          user: String(item.owner?.user || ''),
          user_scope: String(item.owner?.user_scope || ''),
          key_id: String(item.owner?.key_id || ''),
        }},
        chart: String(item.chart || _layoutState.activeChart || 'item-main'),
        symbol,
        timeframe,
        active_layout_name: String(item.active_layout_name || layouts[0]?.layout_name || 'shared'),
        total_layouts: rawLayouts.length,
        compatible_layouts: layouts.length,
        ignored_layouts: Math.max(0, rawLayouts.length - layouts.length),
        layouts,
      }};
    }}

    function _parseCollaborativePacket(raw) {{
      const item = (raw && typeof raw === 'object') ? raw : null;
      if (!item) return {{ packet: null, error: 'Collab packet import failed: unsupported payload.' }};
      if (String(item.format || '') !== _COLLAB_PACKET_FORMAT) {{
        return {{ packet: null, error: 'Collab packet import failed: unsupported packet format.' }};
      }}
      if (Number(item.version || 1) !== 1) {{
        return {{ packet: null, error: 'Collab packet import failed: unsupported packet version.' }};
      }}
      const symbol = String(item.symbol || ITEM_NAME || '').trim();
      if (!symbol || symbol !== String(ITEM_NAME)) {{
        return {{ packet: null, error: 'Collab packet import failed: packet is for another item.' }};
      }}
      const packet = _normalizeCollaborativePacket(item);
      if (!packet) {{
        return {{ packet: null, error: 'Collab packet import failed: no compatible layouts for this item.' }};
      }}
      return {{ packet, error: '' }};
    }}

    function _collabPacketCompatibilityText(packet) {{
      const item = (packet && typeof packet === 'object') ? packet : null;
      if (!item) return 'unknown';
      const total = Math.max(0, Number(item.total_layouts || (Array.isArray(item.layouts) ? item.layouts.length : 0)));
      const compatible = Math.max(0, Number(item.compatible_layouts || (Array.isArray(item.layouts) ? item.layouts.length : 0)));
      const ignored = Math.max(0, Number(item.ignored_layouts || 0));
      if (compatible <= 0) return 'none';
      if (ignored > 0 && total > compatible) return `partial (${{compatible}} compatible, ${{ignored}} ignored)`;
      return 'full';
    }}

    function _collabPacketSummaryText(packet) {{
      const item = (packet && typeof packet === 'object') ? packet : null;
      if (!item) return 'No collaboration packet prepared yet.';
      const owner = item.owner || {{}};
      const names = (Array.isArray(item.layouts) ? item.layouts : []).map((row) => String(row?.layout_name || 'shared')).filter(Boolean);
      return [
        `source: ${{String(item.source || 'remote-sync')}}`,
        `owner: ${{String(owner.user || owner.user_scope || owner.key_id || 'unknown')}}`,
        `user_scope: ${{String(owner.user_scope || 'unknown')}}`,
        `symbol: ${{String(item.symbol || ITEM_NAME)}}`,
        `timeframe: ${{String(item.timeframe || _layoutState.activeTimeframe)}}`,
        `compatibility: ${{_collabPacketCompatibilityText(item)}}`,
        `total_layouts: ${{Number(item.total_layouts || (Array.isArray(item.layouts) ? item.layouts.length : 0))}}`,
        `compatible_layouts: ${{Number(item.compatible_layouts || (Array.isArray(item.layouts) ? item.layouts.length : 0))}}`,
        `ignored_layouts: ${{Number(item.ignored_layouts || 0)}}`,
        `layouts: ${{names.length ? names.join(', ') : 'none'}}`,
        `active_layout: ${{String(item.active_layout_name || 'shared')}}`,
      ].join('\\n');
    }}

    function undoLastDrawingChange() {{
      const snapshot = _popUndoSnapshot();
      if (!snapshot) {{
        _setDrawManagerState('Undo empty.');
        return;
      }}
      _drawManager.redoStack.push(_drawingStateSnapshot('redo-return'));
      _layoutState.drawings = _cloneDrawingPayload(Array.isArray(snapshot.drawings) ? snapshot.drawings : []);
      _drawManager.selected = new Set(Array.isArray(snapshot.selected) ? snapshot.selected.map((id) => String(id || '')) : []);
      _persistUndoHistory();
      _applyDrawingStateChange('Undo applied.');
    }}

    function redoLastDrawingChange() {{
      const snapshot = _popRedoSnapshot();
      if (!snapshot) {{
        _setDrawManagerState('Redo empty.');
        return;
      }}
      _drawManager.undoStack.push(_drawingStateSnapshot('undo-return'));
      _layoutState.drawings = _cloneDrawingPayload(Array.isArray(snapshot.drawings) ? snapshot.drawings : []);
      _drawManager.selected = new Set(Array.isArray(snapshot.selected) ? snapshot.selected.map((id) => String(id || '')) : []);
      _persistUndoHistory();
      _applyDrawingStateChange('Redo applied.');
    }}

    let _conflictDialogResolver = null;
    let _conflictDialogReviewOpen = false;

    function _conflictDialogText(details = {{}}) {{
      const dialog = (details && typeof details.dialog === 'object') ? details.dialog : {{}};
      return {{
        title: String(dialog.title || 'Newer Layout Version Found'),
        body: String(dialog.body || 'Another tab or device saved this layout more recently. Choose how to continue.'),
        clientLabel: String(dialog.clientLabel || 'Your Local Changes'),
        serverLabel: String(dialog.serverLabel || 'Latest Saved Version'),
        reviewLabel: String(dialog.reviewLabel || 'Review Changes'),
        note: String(dialog.note || 'Overwrite will replace newer saved changes.'),
        useLatestLabel: String(dialog.useLatestLabel || 'Use Latest'),
        overwriteLabel: String(dialog.overwriteLabel || 'Overwrite with Mine'),
        cancelLabel: String(dialog.cancelLabel || 'Cancel'),
      }};
    }}

    function _collectLayoutDrawingIds(layout) {{
      return new Set((Array.isArray(layout?.drawings) ? layout.drawings : []).map((drawing) => String(drawing?.id || '')).filter(Boolean));
    }}

    function _viewportDiffText(leftLayout, rightLayout) {{
      const leftTime = leftLayout?.viewport?.time_range || {{}};
      const rightTime = rightLayout?.viewport?.time_range || {{}};
      const leftPrice = leftLayout?.viewport?.price_range || {{}};
      const rightPrice = rightLayout?.viewport?.price_range || {{}};
      const timeBits = [];
      const priceBits = [];
      if (leftTime.from && rightTime.from) timeBits.push(`from Δ: ${{Number(rightTime.from || 0) - Number(leftTime.from || 0)}}s`);
      if (leftTime.to && rightTime.to) timeBits.push(`to Δ: ${{Number(rightTime.to || 0) - Number(leftTime.to || 0)}}s`);
      if (leftPrice.min && rightPrice.min) priceBits.push(`min Δ: ${{(Number(rightPrice.min || 0) - Number(leftPrice.min || 0)).toFixed(2)}}`);
      if (leftPrice.max && rightPrice.max) priceBits.push(`max Δ: ${{(Number(rightPrice.max || 0) - Number(leftPrice.max || 0)).toFixed(2)}}`);
      return [
        `time_range: ${{timeBits.length ? timeBits.join(', ') : 'n/a'}}`,
        `price_range: ${{priceBits.length ? priceBits.join(', ') : 'n/a'}}`,
      ].join('\\n');
    }}

    function _layoutDiffSummaryText(leftLayout, rightLayout) {{
      const left = leftLayout && typeof leftLayout === 'object' ? leftLayout : {{}};
      const right = rightLayout && typeof rightLayout === 'object' ? rightLayout : {{}};
      const leftIds = _collectLayoutDrawingIds(left);
      const rightIds = _collectLayoutDrawingIds(right);
      const leftOnly = [...leftIds].filter((id) => !rightIds.has(id));
      const rightOnly = [...rightIds].filter((id) => !leftIds.has(id));
      const leftIndicators = new Set((Array.isArray(left.indicators) ? left.indicators : []).map((item) => String(item?.key || item?.id || '')).filter(Boolean));
      const rightIndicators = new Set((Array.isArray(right.indicators) ? right.indicators : []).map((item) => String(item?.key || item?.id || '')).filter(Boolean));
      const leftIndOnly = [...leftIndicators].filter((key) => !rightIndicators.has(key));
      const rightIndOnly = [...rightIndicators].filter((key) => !leftIndicators.has(key));
      return [
        `left: ${{String(left.layout_name || 'default')}}`,
        `right: ${{String(right.layout_name || 'default')}}`,
        `drawings left/right: ${{Array.isArray(left.drawings) ? left.drawings.length : 0}} / ${{Array.isArray(right.drawings) ? right.drawings.length : 0}}`,
        `left_only_drawing_ids: ${{leftOnly.length ? leftOnly.join(', ') : 'none'}}`,
        `right_only_drawing_ids: ${{rightOnly.length ? rightOnly.join(', ') : 'none'}}`,
        `left_only_indicators: ${{leftIndOnly.length ? leftIndOnly.join(', ') : 'none'}}`,
        `right_only_indicators: ${{rightIndOnly.length ? rightIndOnly.join(', ') : 'none'}}`,
        _viewportDiffText(left, right),
      ].join('\\n');
    }}

    async function _populateLayoutDiffSelectors() {{
      const left = document.getElementById('layoutDiffLeft');
      const right = document.getElementById('layoutDiffRight');
      if (!left || !right) return false;
      const out = await listLayouts({{
        chart: _layoutState.activeChart,
        symbol: _layoutState.activeSymbol,
        timeframe: _layoutState.activeTimeframe,
      }});
      const rows = out.ok && Array.isArray(out.body?.layouts) ? out.body.layouts : [];
      const names = [];
      const seen = new Set();
      const pushName = (name) => {{
        const clean = String(name || '').trim() || 'default';
        if (seen.has(clean)) return;
        seen.add(clean);
        names.push(clean);
      }};
      pushName(_layoutState.activeLayoutName || 'default');
      pushName('default');
      rows.forEach((row) => pushName(row?.layout_name));
      const options = names.map((name) => `<option value="${{name.replace(/"/g, '&quot;')}}">${{name}}</option>`).join('');
      left.innerHTML = options;
      right.innerHTML = options;
      left.value = names.includes(String(_layoutState.activeLayoutName || 'default')) ? String(_layoutState.activeLayoutName || 'default') : 'default';
      right.value = names.find((name) => name !== left.value) || left.value;
      return true;
    }}

    async function renderLayoutDiff() {{
      const leftEl = document.getElementById('layoutDiffLeft');
      const rightEl = document.getElementById('layoutDiffRight');
      const summaryEl = document.getElementById('layoutDiffSummary');
      if (!leftEl || !rightEl || !summaryEl) return;
      const leftName = String(leftEl.value || 'default').trim() || 'default';
      const rightName = String(rightEl.value || 'default').trim() || 'default';
      if (leftName === rightName) {{
        summaryEl.textContent = 'Pick two different layouts.';
        return;
      }}
      const baseQuery = {{
        chart: _layoutState.activeChart,
        symbol: _layoutState.activeSymbol,
        timeframe: _layoutState.activeTimeframe,
      }};
      const [leftOut, rightOut] = await Promise.all([
        getLayout({{ ...baseQuery, layout_name: leftName }}),
        getLayout({{ ...baseQuery, layout_name: rightName }}),
      ]);
      if (!leftOut.ok || !rightOut.ok || !leftOut.body?.layout || !rightOut.body?.layout) {{
        summaryEl.textContent = 'Layout diff load failed.';
        return;
      }}
      summaryEl.textContent = _layoutDiffSummaryText(leftOut.body.layout, rightOut.body.layout);
    }}

    async function openLayoutDiffDialog() {{
      const dialog = document.getElementById('layoutDiffDialog');
      if (!dialog) return;
      const ready = await _populateLayoutDiffSelectors();
      dialog.classList.add('open');
      dialog.setAttribute('aria-hidden', 'false');
      if (ready) await renderLayoutDiff();
    }}

    function closeLayoutDiffDialog() {{
      if (!dialog) return;
      dialog.classList.remove('open');
      dialog.setAttribute('aria-hidden', 'true');
    }}

    function _layoutConflictSummary(layout, label = '') {{
      const item = (layout && typeof layout === 'object') ? layout : {{}};
      const drawings = Array.isArray(item.drawings) ? item.drawings.length : 0;
      const indicators = Array.isArray(item.indicators) ? item.indicators.length : 0;
      const viewport = item.viewport && typeof item.viewport === 'object' ? item.viewport : {{}};
      const hasTime = viewport.time_range?.from && viewport.time_range?.to;
      const hasPrice = viewport.price_range?.min && viewport.price_range?.max;
      return [
        `layout: ${{String(item.layout_name || _layoutState.activeLayoutName || 'default')}}`,
        `timeframe: ${{String(item.timeframe || _layoutState.activeTimeframe || '1h')}}`,
        `drawings: ${{drawings}}`,
        `indicators: ${{indicators}}`,
        `viewport price: ${{hasPrice ? 'yes' : 'no'}}`,
        `autosave_rev: ${{Number(item.autosave_rev || 0)}}`,
      ].join('\\n');
    }}

    function _layoutConflictDetailText(localLayout, serverLayout, details = {{}}) {{
      const copy = _conflictDialogText(details);
      const localDrawings = Array.isArray(localLayout?.drawings) ? localLayout.drawings : [];
      const serverDrawings = Array.isArray(serverLayout?.drawings) ? serverLayout.drawings : [];
      const localIds = new Set(localDrawings.map((d) => String(d?.id || '')).filter(Boolean));
      const serverIds = new Set(serverDrawings.map((d) => String(d?.id || '')).filter(Boolean));
      const localOnly = [...localIds].filter((id) => !serverIds.has(id));
      const serverOnly = [...serverIds].filter((id) => !localIds.has(id));
      const requestLabel = String(details.requestLabel || 'request_id');
      const localRevLabel = String(details.localRevLabel || `${{copy.clientLabel}} autosave_rev`);
      const serverRevLabel = String(details.serverRevLabel || `${{copy.serverLabel}} autosave_rev`);
      const serverUpdatedLabel = String(details.serverUpdatedLabel || `${{copy.serverLabel}} updated_at`);
      const localOnlyLabel = String(details.localOnlyLabel || `${{copy.clientLabel}} only drawing ids`);
      const serverOnlyLabel = String(details.serverOnlyLabel || `${{copy.serverLabel}} only drawing ids`);
      return [
        `${{requestLabel}}: ${{String(details.request_id || details.conflict_request_id || 'n/a')}}`,
        `${{localRevLabel}}: ${{Number(details.client_autosave_rev || localLayout?.autosave_rev || 0)}}`,
        `${{serverRevLabel}}: ${{Number(details.server_autosave_rev || serverLayout?.autosave_rev || 0)}}`,
        `${{serverUpdatedLabel}}: ${{Number(details.server_updated_at || serverLayout?.updated_at || 0)}}`,
        '',
        `${{localOnlyLabel}}: ${{localOnly.length ? localOnly.join(', ') : 'none'}}`,
        `${{serverOnlyLabel}}: ${{serverOnly.length ? serverOnly.join(', ') : 'none'}}`,
      ].join('\\n');
    }}

    function _resolveConflictDialog(action) {{
      const dialog = document.getElementById('conflictDialog');
      if (dialog) {{
        dialog.classList.remove('open');
        dialog.setAttribute('aria-hidden', 'true');
      }}
      const reviewPane = document.getElementById('conflictReviewPane');
      if (reviewPane) reviewPane.style.display = 'none';
      _conflictDialogReviewOpen = false;
      const resolver = _conflictDialogResolver;
      _conflictDialogResolver = null;
      if (resolver) resolver(String(action || 'cancel'));
    }}

    function openConflictDialog(localLayout, serverLayout, details = {{}}) {{
      const dialog = document.getElementById('conflictDialog');
      const titleEl = document.getElementById('conflictDialogTitle');
      const bodyEl = dialog?.querySelector('.modal-body');
      const paneTitles = dialog ? dialog.querySelectorAll('.modal-grid .modal-pane h4') : [];
      const reviewLabelEl = dialog?.querySelector('#conflictReviewPane h4');
      const noteEl = dialog?.querySelector('.modal-note');
      const clientSummary = document.getElementById('conflictClientSummary');
      const serverSummary = document.getElementById('conflictServerSummary');
      const reviewPane = document.getElementById('conflictReviewPane');
      const reviewDetails = document.getElementById('conflictReviewDetails');
      const useLatestBtn = document.getElementById('conflictUseLatestBtn');
      const overwriteBtn = document.getElementById('conflictOverwriteBtn');
      const reviewBtn = document.getElementById('conflictReviewBtn');
      const cancelBtn = document.getElementById('conflictCancelBtn');
      const mergeBtn = document.getElementById('conflictMergeBtn');
      if (!dialog || !titleEl || !bodyEl || paneTitles.length < 2 || !reviewLabelEl || !noteEl || !clientSummary || !serverSummary || !reviewPane || !reviewDetails || !useLatestBtn || !overwriteBtn || !reviewBtn || !cancelBtn) return Promise.resolve('cancel');
      const copy = _conflictDialogText(details);
      titleEl.textContent = copy.title;
      bodyEl.textContent = copy.body;
      paneTitles[0].textContent = copy.clientLabel;
      paneTitles[1].textContent = copy.serverLabel;
      reviewLabelEl.textContent = copy.reviewLabel;
      noteEl.textContent = copy.note;
      useLatestBtn.textContent = copy.useLatestLabel;
      overwriteBtn.textContent = copy.overwriteLabel;
      reviewBtn.textContent = copy.reviewLabel;
      cancelBtn.textContent = copy.cancelLabel;
      clientSummary.textContent = _layoutConflictSummary(localLayout, copy.clientLabel);
      serverSummary.textContent = _layoutConflictSummary(serverLayout, copy.serverLabel);
      reviewDetails.textContent = _layoutConflictDetailText(localLayout, serverLayout, details);
      reviewPane.style.display = 'none';
      _conflictDialogReviewOpen = false;
      dialog.classList.add('open');
      dialog.setAttribute('aria-hidden', 'false');
      return new Promise((resolve) => {{
        _conflictDialogResolver = resolve;
      }});
    }}

    function _toggleConflictReview() {{
      const reviewPane = document.getElementById('conflictReviewPane');
      if (!reviewPane) return;
      _conflictDialogReviewOpen = !_conflictDialogReviewOpen;
      reviewPane.style.display = _conflictDialogReviewOpen ? 'block' : 'none';
    }}

    function _mergeLayoutsKeepAll(localLayout, serverLayout) {{
      const local = localLayout || {{}};
      const server = serverLayout || {{}};
      const localDrawings = Array.isArray(local.drawings) ? local.drawings : [];
      const serverDrawings = Array.isArray(server.drawings) ? server.drawings : [];
      const mergedById = new Map();
      serverDrawings.forEach((d) => mergedById.set(String(d?.id || ''), d));
      localDrawings.forEach((d) => mergedById.set(String(d?.id || ''), d));
      return {{
        ...server,
        ...local,
        drawings: Array.from(mergedById.values()),
        indicators: Array.isArray(local.indicators) ? local.indicators : (Array.isArray(server.indicators) ? server.indicators : []),
        viewport: (local.viewport && typeof local.viewport === 'object') ? local.viewport : ((server.viewport && typeof server.viewport === 'object') ? server.viewport : {{}}),
      }};
    }}

    function _normalizeTs(ts) {{
      const val = String(ts || '').trim().toLowerCase();
      if (val === '1min') return '1m';
      if (val === '5min') return '5m';
      if (val === '1hr') return '1h';
      if (val === '1d') return '24h';
      if (val === '3mo') return '5mo';
      return val || '1h';
    }}

    function _reflowChartWorkbench() {{
      const alertPanel = document.getElementById('alertPanel');
      const timeBtns = document.getElementById('timeBtns');
      const chartOuter = document.querySelector('.chart-outer');
      const chartMetaBar = document.getElementById('chartMetaBar');
      const searchAlerter = document.getElementById('searchAlerter');
      const layoutTools = document.getElementById('layoutTools');
      const indicatorTools = document.getElementById('indicatorTools');
      const drawTools = document.getElementById('drawTools');
      const drawManager = document.getElementById('drawManager');
      if (!alertPanel || !timeBtns || !chartOuter || !chartMetaBar || !layoutTools || !indicatorTools || !drawTools || !drawManager) return;

      const host = alertPanel.parentElement;
      if (!host) return;

      let workbench = document.getElementById('chartWorkbench');
      if (!workbench) {{
        workbench = document.createElement('div');
        workbench.id = 'chartWorkbench';
        workbench.className = 'chart-workbench';
        host.insertBefore(workbench, alertPanel);
      }}

      let chartSidebar = document.getElementById('chartSidebar');
      if (!chartSidebar) {{
        chartSidebar = document.createElement('div');
        chartSidebar.id = 'chartSidebar';
        chartSidebar.className = 'chart-sidebar';
      }}

      let chartMain = document.getElementById('chartMain');
      if (!chartMain) {{
        chartMain = document.createElement('div');
        chartMain.id = 'chartMain';
        chartMain.className = 'chart-main';
      }}

      let chartTopbar = document.getElementById('chartTopbar');
      if (!chartTopbar) {{
        chartTopbar = document.createElement('div');
        chartTopbar.id = 'chartTopbar';
        chartTopbar.className = 'chart-topbar';
      }}

      let chartUnderbar = document.getElementById('chartUnderbar');
      if (!chartUnderbar) {{
        chartUnderbar = document.createElement('div');
        chartUnderbar.id = 'chartUnderbar';
        chartUnderbar.className = 'chart-underbar';
      }}

      workbench.appendChild(chartSidebar);
      workbench.appendChild(chartMain);
      chartSidebar.appendChild(drawTools);
      chartSidebar.appendChild(drawManager);
      chartTopbar.appendChild(timeBtns);
      chartTopbar.appendChild(indicatorTools);
      chartMain.appendChild(chartTopbar);
      chartMain.appendChild(chartOuter);
      chartMain.appendChild(chartMetaBar);
      if (searchAlerter) chartUnderbar.appendChild(searchAlerter);
      chartUnderbar.appendChild(layoutTools);
      chartMain.appendChild(chartUnderbar);
    }}

    function _readLayoutName() {{
      const raw = (document.getElementById('layoutNameInput')?.value || 'default').trim();
      return raw || 'default';
    }}

    function _isLayoutPersistenceUnauthorized(status) {{
      const code = Number(status || 0);
      return code === 401 || code === 403;
    }}

    function _layoutAccessMessage(fallback = 'Layout persistence unavailable on this site.') {{
      return String(_layoutState.layoutAvailabilityMessage || fallback || 'Layout persistence unavailable on this site.');
    }}

    function _syncLayoutAccessUi() {{
      const btn = document.getElementById('layoutAccessBtn');
      if (!btn) return;
      const storageScope = String(_layoutState.layoutStorageScope || 'unknown');
      if (storageScope === 'local') {{
        btn.textContent = 'Local Layouts';
        btn.title = 'Layout persistence is running in local mode.';
        return;
      }}
      if (_layoutState.layoutPersistenceAvailable && _layoutState.layoutAuthenticated) {{
        btn.textContent = 'Layout Auth ✓';
        btn.title = 'Authenticated public layout persistence is enabled.';
        return;
      }}
      btn.textContent = _layoutState.layoutAuthRequired ? 'Layout Login' : 'Read-only';
      btn.title = _layoutAccessMessage();
    }}

    function _disableLayoutPersistence(msg = 'Layout persistence unavailable on this site.') {{
      _layoutState.layoutPersistenceAvailable = false;
      _layoutState.layoutCapabilityChecked = true;
      _layoutState.layoutAuthenticated = false;
      _layoutState.layoutAvailabilityMessage = String(msg || 'Layout persistence unavailable on this site.');
      if (_layoutState.autosaveTimer) {{
        clearTimeout(_layoutState.autosaveTimer);
        _layoutState.autosaveTimer = null;
      }}
      _setChartState('ready');
      _setAutosaveBadge('idle', 'Read-only');
      _setLayoutStateText(_layoutState.layoutAvailabilityMessage, false);
      _syncLayoutAccessUi();
    }}

    function _composeSyncHeaders(syncKey = '', baseHeaders = {{}}) {{
      const headers = {{ ...(baseHeaders || {{}}) }};
      const cleanKey = String(syncKey || '').trim();
      if (!cleanKey) return headers;
      headers['X-API-Key'] = cleanKey;
      headers['Authorization'] = `Bearer ${{cleanKey}}`;
      return headers;
    }}

    async function _layoutFetchJson(url, options = {{}}, promptIfMissing = false) {{
      let syncKey = _readSyncApiKey();
      if (!syncKey && promptIfMissing) syncKey = await _ensureSyncApiKey(true);
      const headers = _composeSyncHeaders(syncKey, options.headers || {{}});
      const res = await fetch(url, {{ ...options, headers }});
      let body = {{}};
      try {{ body = await res.json(); }} catch {{ body = {{}}; }}
      return {{ ok: res.ok, status: res.status, body }};
    }}

    function _layoutCapabilityStateSnapshot() {{
      return {{
        can_read: !!_layoutState.layoutPersistenceAvailable,
        can_write: !!_layoutState.layoutPersistenceAvailable,
        authenticated: !!_layoutState.layoutAuthenticated,
        requires_api_key: !!_layoutState.layoutAuthRequired,
        storage_scope: String(_layoutState.layoutStorageScope || 'unknown'),
        message: _layoutAccessMessage(),
      }};
    }}

    function _applyLayoutCapability(body = {{}}) {{
      const canRead = !!body?.can_read;
      const canWrite = !!body?.can_write;
      const storageScope = String(body?.storage_scope || 'none');
      const authenticated = !!body?.authenticated;
      const requiresApiKey = !!body?.requires_api_key;
      const message = String(body?.message || (canRead && canWrite ? 'Layout persistence ready.' : 'Layout persistence unavailable on this site.'));
      _layoutState.layoutCapabilityChecked = true;
      _layoutState.layoutPersistenceAvailable = canRead && canWrite;
      _layoutState.layoutAuthenticated = authenticated;
      _layoutState.layoutAuthRequired = requiresApiKey && storageScope !== 'local';
      _layoutState.layoutStorageScope = storageScope;
      _layoutState.layoutAvailabilityMessage = message;
      if (!_layoutState.layoutPersistenceAvailable && _layoutState.autosaveTimer) {{
        clearTimeout(_layoutState.autosaveTimer);
        _layoutState.autosaveTimer = null;
      }}
      _setAutosaveBadge('idle', _layoutState.layoutPersistenceAvailable ? 'Idle' : 'Read-only');
      _setLayoutStateText(message, false);
      _syncLayoutAccessUi();
      return {{
        can_read: canRead,
        can_write: canWrite,
        authenticated,
        requires_api_key: _layoutState.layoutAuthRequired,
        storage_scope: storageScope,
        message,
      }};
    }}

    async function _ensureLayoutCapability(promptIfMissing = false) {{
      if (_layoutState.layoutCapabilityChecked && !promptIfMissing) return _layoutCapabilityStateSnapshot();
      const out = await _layoutFetchJson('/api/v1/local/chart-layouts/capabilities', {{ cache: 'no-store' }}, promptIfMissing);
      if (!out.ok) {{
        const msg = String(out.body?.error?.message || 'Layout capability check failed.');
        _disableLayoutPersistence(msg);
        return {{ ..._layoutCapabilityStateSnapshot(), status: out.status }};
      }}
      return {{ ..._applyLayoutCapability(out.body || {{}}), status: out.status }};
    }}

    async function listLayouts(query) {{
      const capability = await _ensureLayoutCapability(false);
      if (!capability.can_read) {{
        return {{ ok: false, status: Number(capability.status || 403), body: {{ success: false, error: {{ message: capability.message || _layoutAccessMessage() }} }} }};
      }}
      const qs = new URLSearchParams(query).toString();
      return _layoutFetchJson('/api/v1/local/chart-layouts/list?' + qs, {{ cache: 'no-store' }}, false);
    }}

    async function deleteLayout(payload) {{
      const capability = await _ensureLayoutCapability(false);
      if (!capability.can_write) {{
        return {{ ok: false, status: Number(capability.status || 403), body: {{ success: false, error: {{ message: capability.message || _layoutAccessMessage() }} }} }};
      }}
      return _layoutFetchJson('/api/v1/local/chart-layouts/delete', {{
        method: 'DELETE',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify(payload),
      }}, false);
    }}

    async function refreshLayoutList(selectedName = '') {{
      const select = document.getElementById('layoutList');
      if (!select) return;
      const activeName = String(selectedName || _layoutState.activeLayoutName || _readLayoutName() || 'default');
      const out = await listLayouts({{
        chart: _layoutState.activeChart,
        symbol: _layoutState.activeSymbol,
        timeframe: _layoutState.activeTimeframe,
      }});
      if (_isLayoutPersistenceUnauthorized(out.status)) {{
        select.innerHTML = '<option value="default">default</option>';
        select.value = 'default';
        _disableLayoutPersistence(String(out.body?.error?.message || _layoutAccessMessage()));
        return;
      }}
      const rows = out.ok && Array.isArray(out.body?.layouts) ? out.body.layouts : [];
      const names = [];
      const seen = new Set();
      const pushName = (name) => {{
        const clean = String(name || '').trim() || 'default';
        if (seen.has(clean)) return;
        seen.add(clean);
        names.push(clean);
      }};
      pushName(activeName);
      pushName('default');
      rows.forEach((row) => pushName(row?.layout_name));
      select.innerHTML = names.map((name) => `<option value="${{name.replace(/"/g, '&quot;')}}">${{name}}</option>`).join('');
      select.value = seen.has(activeName) ? activeName : 'default';
    }}

    async function deleteSelectedLayout() {{
      const targetName = String(document.getElementById('layoutList')?.value || _readLayoutName() || 'default').trim() || 'default';
      if (targetName === 'default') {{
        showToast('Default layout is protected.', 'warn');
        return;
      }}
      const out = await deleteLayout({{
        chart: _layoutState.activeChart,
        symbol: _layoutState.activeSymbol,
        timeframe: _layoutState.activeTimeframe,
        layout_name: targetName,
      }});
      if (_isLayoutPersistenceUnauthorized(out.status)) {{
        const msg = String(out.body?.error?.message || _layoutAccessMessage());
        _disableLayoutPersistence(msg);
        showToast(msg, 'warn');
        return;
      }}
      if (!out.ok || !out.body?.success) {{
        showToast('Layout delete failed.', 'error');
        return;
      }}
      _layoutState.activeLayoutName = 'default';
      const nameInput = document.getElementById('layoutNameInput');
      if (nameInput) nameInput.value = 'default';
      await refreshLayoutList('default');
      showToast(`Layout deleted: ${{targetName}}`, 'success');
      await loadActiveLayout();
    }}

    async function saveLayout(payload, force = false) {{
      const capability = await _ensureLayoutCapability(false);
      if (!capability.can_write) {{
        return {{ ok: false, status: Number(capability.status || 403), body: {{ success: false, error: {{ message: capability.message || _layoutAccessMessage() }} }} }};
      }}
      const suffix = force ? '?force=true' : '';
      return _layoutFetchJson('/api/v1/local/chart-layouts/upsert' + suffix, {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify(payload),
      }}, false);
    }}

    async function getLayout(query) {{
      const capability = await _ensureLayoutCapability(false);
      if (!capability.can_read) {{
        return {{ ok: false, status: Number(capability.status || 403), body: {{ success: false, error: {{ message: capability.message || _layoutAccessMessage() }} }} }};
      }}
      const qs = new URLSearchParams(query).toString();
      return _layoutFetchJson('/api/v1/local/chart-layouts/get?' + qs, {{ cache: 'no-store' }}, false);
    }}

    function _readSyncApiKey() {{
      try {{ return String(localStorage.getItem('ryurex_sync_api_key') || '').trim(); }} catch {{ return ''; }}
    }}

    function _writeSyncApiKey(value) {{
      try {{
        const clean = String(value || '').trim();
        if (clean) localStorage.setItem('ryurex_sync_api_key', clean);
      }} catch {{}}
    }}

    async function _ensureSyncApiKey(promptIfMissing = true) {{
      let key = _readSyncApiKey();
      if (!key && promptIfMissing) {{
        key = String(window.prompt('Enter VPS API key for chart layout sync') || '').trim();
        if (key) _writeSyncApiKey(key);
      }}
      return key;
    }}

    async function _syncFetchJson(url, options = {{}}, promptIfMissing = true) {{
      const syncKey = await _ensureSyncApiKey(promptIfMissing);
      if (!syncKey) return {{ ok: false, status: 401, body: {{ error: {{ message: 'sync key missing' }} }} }};
      const headers = _composeSyncHeaders(syncKey, options.headers || {{}});
      const res = await fetch(url, {{ ...options, headers }});
      let body = {{}};
      try {{ body = await res.json(); }} catch {{ body = {{}}; }}
      return {{ ok: res.ok, status: res.status, body }};
    }}

    async function enableLayoutPersistenceLogin() {{
      const capability = await _ensureLayoutCapability(true);
      if (!capability.can_write) {{
        const msg = String(capability.message || _layoutAccessMessage());
        _setLayoutStateText(msg, true);
        showToast(msg, capability.requires_api_key ? 'warn' : 'error');
        return;
      }}
      await refreshLayoutList(_layoutState.activeLayoutName || 'default');
      await loadActiveLayout();
      const msg = capability.storage_scope === 'local'
        ? 'Local layout persistence ready.'
        : 'Authenticated public layout persistence enabled.';
      _setLayoutStateText(msg, false);
      showToast(msg, 'success');
    }}

    async function syncLayoutToVps() {{
      _layoutState.activeLayoutName = _readLayoutName();
      const payload = {{ rows: [_buildLayoutPayload()] }};
      const out = await _syncFetchJson('/api/v1/sync/chart-layouts/push', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify(payload),
      }}, true);
      if (!out.ok || !out.body?.success) {{
        const msg = String(out.body?.error?.message || out.body?.error || 'Layout sync push failed.');
        _setLayoutStateText(msg, true);
        showToast(msg, out.status === 401 || out.status === 403 ? 'warn' : 'error');
        return;
      }}
      const rowsUpserted = Number(out.body?.rows_upserted || 0);
      _setLayoutStateText(`Layout synced to VPS (${{rowsUpserted}} row).`, false);
      showToast(`Layout synced to VPS (${{rowsUpserted}} row).`, 'success');
    }}

    async function fetchLayoutsFromVps() {{
      const query = new URLSearchParams({{
        chart: _layoutState.activeChart,
        symbol: _layoutState.activeSymbol,
        timeframe: _layoutState.activeTimeframe,
      }}).toString();
      const out = await _syncFetchJson('/api/v1/sync/chart-layouts/my?' + query, {{ cache: 'no-store' }}, true);
      if (!out.ok || !out.body?.success) {{
        const msg = String(out.body?.error?.message || out.body?.error || 'VPS layout fetch failed.');
        _setLayoutStateText(msg, true);
        showToast(msg, out.status === 401 || out.status === 403 ? 'warn' : 'error');
        return;
      }}
      const layouts = Array.isArray(out.body?.layouts) ? out.body.layouts : [];
      if (!layouts.length) {{
        _setLayoutStateText('No VPS layouts found for this item/timeframe.', false);
        showToast('No VPS layouts found for this item/timeframe.', 'info');
        return;
      }}
      let merged = 0;
      let skipped = 0;
      let activeRemote = null;
      for (const layout of layouts) {{
        const incoming = {{
          chart: String(layout?.chart || _layoutState.activeChart),
          symbol: String(layout?.symbol || _layoutState.activeSymbol),
          timeframe: _normalizeTs(layout?.timeframe || _layoutState.activeTimeframe),
          layout_name: String(layout?.layout_name || 'default'),
          drawings: Array.isArray(layout?.drawings) ? layout.drawings : [],
          indicators: Array.isArray(layout?.indicators) ? layout.indicators : [],
          viewport: (layout?.viewport && typeof layout.viewport === 'object') ? layout.viewport : {{}},
          autosave_rev: Number(layout?.autosave_rev || 0) || 0,
        }};
        const saved = await saveLayout(incoming, false);
        if (saved.ok && saved.body?.success) {{
          merged += 1;
          if (incoming.layout_name === _layoutState.activeLayoutName) activeRemote = incoming;
        }} else if (saved.status === 409) {{
          skipped += 1;
        }} else {{
          skipped += 1;
        }}
      }}
      await refreshLayoutList(_layoutState.activeLayoutName);
      if (activeRemote && !skipped) {{
        await applyLayoutFromServer(activeRemote);
      }}
      const msg = `Fetched VPS layouts: merged ${{merged}}, skipped ${{skipped}}.`;
      _setLayoutStateText(msg, false);
      showToast(msg, merged > 0 ? 'success' : 'info');
    }}

    async function _fetchCollabIdentity(promptIfMissing = false) {{
      const out = await _syncFetchJson('/api/v1/auth/key-login', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify({{}}),
      }}, promptIfMissing);
      if (!out.ok || !out.body?.authenticated) {{
        return {{ ok: false, status: out.status, body: out.body || {{}}, identity: null }};
      }}
      const identity = {{
        user: String(out.body?.user || ''),
        user_scope: String(out.body?.user_scope || ''),
        key_id: String(out.body?.key_id || ''),
      }};
      _layoutState.collabIdentity = identity;
      return {{ ok: true, status: out.status, body: out.body || {{}}, identity }};
    }}

    async function _fetchCollaborativeLayouts(promptIfMissing = false) {{
      const query = new URLSearchParams({{
        chart: _layoutState.activeChart,
        symbol: _layoutState.activeSymbol,
        timeframe: _layoutState.activeTimeframe,
      }}).toString();
      const out = await _syncFetchJson('/api/v1/sync/chart-layouts/my?' + query, {{ cache: 'no-store' }}, promptIfMissing);
      if (!out.ok || !out.body?.success) {{
        return {{ ok: false, status: out.status, body: out.body || {{}}, layouts: [] }};
      }}
      const layouts = (Array.isArray(out.body?.layouts) ? out.body.layouts : [])
        .map((row) => _normalizeCollaborativeLayout(row, _layoutState.activeTimeframe))
        .filter(Boolean);
      return {{ ok: true, status: out.status, body: out.body || {{}}, user_scope: String(out.body?.user_scope || ''), layouts }};
    }}

    async function refreshCollaborativeStatus(promptIfMissing = false) {{
      const identityEl = document.getElementById('collabIdentitySummary');
      const packetEl = document.getElementById('collabPacketSummary');
      if (!identityEl || !packetEl) return;
      const keyPresent = !!_readSyncApiKey();
      const lines = [
        `api_key: ${{keyPresent ? 'present' : 'missing'}}`,
        `item: ${{String(ITEM_NAME)}}`,
        `timeframe: ${{String(_layoutState.activeTimeframe)}}`,
      ];
      if (!keyPresent && !promptIfMissing) {{
        lines.push('status: add a VPS API key to enable collaboration.');
        identityEl.textContent = lines.join('\\n');
        packetEl.textContent = _collabPacketSummaryText(_layoutState.collabPacket);
        return;
      }}
      const authOut = await _fetchCollabIdentity(promptIfMissing);
      if (!authOut.ok || !authOut.identity) {{
        const msg = String(authOut.body?.error?.message || authOut.body?.error || 'Collaboration login failed.');
        lines.push(`status: ${{msg}}`);
        identityEl.textContent = lines.join('\\n');
        packetEl.textContent = _collabPacketSummaryText(_layoutState.collabPacket);
        return;
      }}
      lines.push(`user: ${{String(authOut.identity.user || 'unknown')}}`);
      lines.push(`user_scope: ${{String(authOut.identity.user_scope || 'unknown')}}`);
      lines.push(`key_id: ${{String(authOut.identity.key_id || 'unknown')}}`);
      const remoteOut = await _fetchCollaborativeLayouts(false);
      if (remoteOut.ok) {{
        lines.push(`remote_layouts: ${{remoteOut.layouts.length}}`);
      }} else {{
        const msg = String(remoteOut.body?.error?.message || remoteOut.body?.error || 'remote fetch unavailable');
        lines.push(`remote_layouts: ${{msg}}`);
      }}
      identityEl.textContent = lines.join('\\n');
      packetEl.textContent = _collabPacketSummaryText(_layoutState.collabPacket);
    }}

    async function copyCollaborativeLayoutPacket() {{
      const authOut = await _fetchCollabIdentity(true);
      if (!authOut.ok || !authOut.identity) {{
        const msg = String(authOut.body?.error?.message || authOut.body?.error || 'Collaboration login failed.');
        _setLayoutStateText(msg, true);
        showToast(msg, authOut.status === 401 || authOut.status === 403 ? 'warn' : 'error');
        await refreshCollaborativeStatus(false);
        return;
      }}
      const remoteOut = await _fetchCollaborativeLayouts(true);
      const remoteLayouts = remoteOut.ok ? remoteOut.layouts : [];
      const packet = {{
        format: _COLLAB_PACKET_FORMAT,
        version: 1,
        source: remoteLayouts.length ? 'remote-sync' : 'local-fallback',
        exported_at: new Date().toISOString(),
        owner: authOut.identity,
        chart: _layoutState.activeChart,
        symbol: _layoutState.activeSymbol,
        timeframe: _layoutState.activeTimeframe,
        active_layout_name: _layoutState.activeLayoutName,
        layouts: remoteLayouts.length ? remoteLayouts : [_normalizeCollaborativeLayout(_buildLayoutPayload(), _layoutState.activeTimeframe)],
      }};
      _layoutState.collabPacket = packet;
      const packetText = JSON.stringify(packet, null, 2);
      try {{
        if (navigator.clipboard && navigator.clipboard.writeText) {{
          await navigator.clipboard.writeText(packetText);
          _setLayoutStateText('Collab packet copied to clipboard.', false);
          showToast('Collab packet copied to clipboard.', 'success');
        }} else {{
          window.prompt('Copy collaborator layout packet', packetText);
          _setLayoutStateText('Collab packet ready to copy.', false);
          showToast('Collab packet ready to copy.', 'info');
        }}
      }} catch (err) {{
        _setLayoutStateText('Collab packet export failed: ' + String(err), true);
        showToast('Collab packet export failed.', 'error');
      }}
      await refreshCollaborativeStatus(false);
    }}

    async function _importCollaborativeLayout(packet, layout) {{
      const rawLayoutName = String(layout?.layout_name || 'shared');
      const importedName = _collaborativeLayoutName(packet.owner, layout.layout_name);
      const incoming = {{
        chart: String(layout.chart || _layoutState.activeChart),
        symbol: String(layout.symbol || ITEM_NAME),
        timeframe: _normalizeTs(layout.timeframe || packet.timeframe || _layoutState.activeTimeframe),
        layout_name: importedName,
        drawings: _cloneDrawingPayload(Array.isArray(layout.drawings) ? layout.drawings : []),
        indicators: _cloneDrawingPayload(Array.isArray(layout.indicators) ? layout.indicators : []),
        viewport: (layout.viewport && typeof layout.viewport === 'object') ? _cloneDrawingPayload(layout.viewport) : {{}},
        autosave_rev: Number(layout.autosave_rev || 0) || 0,
      }};
      const saved = await saveLayout(incoming, false);
      if (saved.ok && saved.body?.success) {{
        return {{ status: 'merged', importedName, rawLayoutName }};
      }}
      if (saved.status === 409 && saved.body?.server_layout) {{
        showToast(`Collaborator layout conflict: ${{importedName}}`, 'warn');
        const conflictDetails = {{
          ...((((saved.body || {{}}).error || {{}}).details || {{}})),
          dialog: {{
            title: 'Collaborator Layout Conflict',
            body: 'A collaborator packet wants to update a namespaced local layout that already exists. Choose whether to keep the current local copy or overwrite it with the imported collaborator layout.',
            clientLabel: 'Incoming Collaborator Layout',
            serverLabel: 'Existing Local Copy',
            reviewLabel: 'Review Differences',
            note: 'Overwrite will replace the existing local collaborator layout for this imported name.',
            useLatestLabel: 'Keep Existing',
            overwriteLabel: 'Import And Overwrite',
            cancelLabel: 'Skip Import',
          }},
          requestLabel: 'import_request_id',
          localRevLabel: 'incoming collaborator autosave_rev',
          serverRevLabel: 'existing local copy autosave_rev',
          serverUpdatedLabel: 'existing local copy updated_at',
          localOnlyLabel: 'incoming collaborator only drawing ids',
          serverOnlyLabel: 'existing local copy only drawing ids',
        }};
        const resolution = await openConflictDialog(incoming, saved.body.server_layout, conflictDetails);
        if (resolution === 'server') {{
          return {{ status: 'skipped', importedName, rawLayoutName }};
        }}
        if (resolution === 'overwrite') {{
          const conflictReq = String(conflictDetails.request_id || '');
          const retryPayload = {{
            ...incoming,
            conflict_request_id: conflictReq,
            autosave_rev: Number(conflictDetails.server_autosave_rev || incoming.autosave_rev || 0) + 1,
          }};
          const forced = await saveLayout(retryPayload, true);
          if (forced.ok && forced.body?.success) {{
            return {{ status: 'overwritten', importedName, rawLayoutName }};
          }}
        }}
        if (resolution === 'merge') {{
          const conflictReq = String(conflictDetails.request_id || '');
          const merged = _mergeLayoutsKeepAll(incoming, saved.body.server_layout);
          const retryPayload = {{
            ...merged,
            conflict_request_id: conflictReq,
            autosave_rev: Number(conflictDetails.server_autosave_rev || incoming.autosave_rev || 0) + 1,
          }};
          const forced = await saveLayout(retryPayload, true);
          if (forced.ok && forced.body?.success) {{
            return {{ status: 'merged', importedName, rawLayoutName }};
          }}
        }}
      }}
      return {{ status: 'skipped', importedName, rawLayoutName }};
    }}

    async function importCollaborativeLayoutPacket() {{
      let raw = '';
      try {{
        if (navigator.clipboard && navigator.clipboard.readText) raw = String(await navigator.clipboard.readText() || '').trim();
      }} catch {{}}
      if (!raw) raw = String(window.prompt('Paste collaborator layout packet') || '').trim();
      if (!raw) {{
        _setLayoutStateText('Collab packet import cancelled.', false);
        showToast('Collab packet import cancelled.', 'info');
        return;
      }}
      let parsed = null;
      try {{
        parsed = JSON.parse(raw);
      }} catch {{
        _setLayoutStateText('Collab packet import failed: invalid JSON.', true);
        showToast('Collab packet import failed: invalid JSON.', 'error');
        return;
      }}
      const parsedPacket = _parseCollaborativePacket(parsed);
      const packet = parsedPacket.packet;
      if (!packet) {{
        const msg = String(parsedPacket.error || 'Collab packet import failed: unsupported payload.');
        _setLayoutStateText(msg, true);
        showToast(msg, 'error');
        return;
      }}
      let merged = 0;
      let overwritten = 0;
      let skipped = 0;
      const importResults = [];
      for (const layout of packet.layouts) {{
        const result = await _importCollaborativeLayout(packet, layout);
        importResults.push(result);
        if (result.status === 'merged') {{
          merged += 1;
        }} else if (result.status === 'overwritten') {{
          overwritten += 1;
        }} else {{
          skipped += 1;
        }}
      }}
      _layoutState.collabPacket = packet;
      const activeImportedName = _resolveImportedActiveLayoutName(packet, importResults, '');
      if (String(packet.timeframe || '') === String(_layoutState.activeTimeframe) && activeImportedName) {{
        _layoutState.activeLayoutName = activeImportedName;
        const nameInput = document.getElementById('layoutNameInput');
        if (nameInput) nameInput.value = _layoutState.activeLayoutName;
        await refreshLayoutList(_layoutState.activeLayoutName);
        await loadActiveLayout();
      }} else {{
        await refreshLayoutList(_layoutState.activeLayoutName);
      }}
      const applied = merged + overwritten;
      const ignored = Math.max(0, Number(packet.ignored_layouts || 0));
      const msg = ignored > 0
        ? `Collaborative packet imported: merged ${{merged}}, overwritten ${{overwritten}}, skipped ${{skipped}}, ignored ${{ignored}} incompatible layout(s).`
        : `Collaborative packet imported: merged ${{merged}}, overwritten ${{overwritten}}, skipped ${{skipped}}.`;
      _setLayoutStateText(msg, applied === 0);
      showToast(msg, applied > 0 ? 'success' : 'warn');
      await refreshCollaborativeStatus(false);
    }}

    async function openCollaborationDialog() {{
      const dialog = document.getElementById('collaborationDialog');
      if (!dialog) return;
      dialog.classList.add('open');
      dialog.setAttribute('aria-hidden', 'false');
      await refreshCollaborativeStatus(false);
    }}

    function closeCollaborationDialog() {{
      const dialog = document.getElementById('collaborationDialog');
      if (!dialog) return;
      dialog.classList.remove('open');
      dialog.setAttribute('aria-hidden', 'true');
    }}

    async function applyLayoutFromServer(layout) {{
      if (!layout) return;
      const prevDrawings = Array.isArray(_layoutState.drawings) ? _cloneDrawingPayload(_layoutState.drawings) : [];
      const prevPins = prevDrawings.filter((d) => String(d?.type || '') === 'pin');
      const prevIndicators = Array.isArray(_layoutState.indicators) ? _cloneDrawingPayload(_layoutState.indicators) : [];
      _layoutState.applyingRemote = true;
      const serverDrawings = Array.isArray(layout.drawings) ? layout.drawings : [];
      const serverDrawingIds = new Set(serverDrawings.map((d) => String(d?.id || '')));
      // Re-merge local pins not present in server layout (persist across timeframe switches)
      const survivingPins = prevPins.filter((p) => !serverDrawingIds.has(String(p?.id || '')));
      _layoutState.drawings = serverDrawings.concat(survivingPins);
      _layoutState.indicators = Array.isArray(layout.indicators) ? layout.indicators : [];
      _layoutState.viewport = (layout.viewport && typeof layout.viewport === 'object') ? layout.viewport : {{}};
      const uiFromLayout = _layoutState.viewport?.chart_ui || {{}};
      const prevUiSignature = JSON.stringify({{
        showSpread: !!_layoutState.showSpread,
        showLastPoint: !!_layoutState.showLastPoint,
        showRsUpdates: !!_layoutState.showRsUpdates,
        showBuyLine: _layoutState.showBuyLine !== false,
        showSellLine: _layoutState.showSellLine !== false,
        priceViewMode: String(_layoutState.priceViewMode || 'split'),
        volumeMode: String(_layoutState.volumeMode || 'split'),
        chartHeight: Math.max(460, Math.min(900, Number(_layoutState.chartHeight || 640))),
        indicatorOpacity: Math.max(0.2, Math.min(1, Number(_layoutState.indicatorOpacity || 0.8))),
      }});
      _layoutState.showSpread = !!uiFromLayout.show_spread;
      _layoutState.showLastPoint = uiFromLayout.show_last_point !== false;
      _layoutState.showRsUpdates = !!uiFromLayout.show_rs_updates;
      _layoutState.showBuyLine = uiFromLayout.show_buy_line !== false;
      _layoutState.showSellLine = uiFromLayout.show_sell_line !== false;
      _layoutState.priceViewMode = String(uiFromLayout.price_view_mode || 'split') === 'weighted' ? 'weighted' : 'split';
      _layoutState.volumeMode = String(uiFromLayout.volume_mode || 'split') === 'split' ? 'split' : 'total';
      _layoutState.chartHeight = Math.max(460, Math.min(900, Number(uiFromLayout.chart_height || _layoutState.chartHeight || 640)));
      _layoutState.indicatorOpacity = Math.max(0.2, Math.min(1, Number(uiFromLayout.indicator_opacity || _layoutState.indicatorOpacity || 0.8)));
      _layoutState.chartTitle = String(uiFromLayout.chart_title || _layoutState.chartTitle || '').slice(0, 120);
      if (uiFromLayout.bar_style) {{ _layoutState.barStyle = ['line','area','candle','bar'].includes(uiFromLayout.bar_style) ? uiFromLayout.bar_style : 'line'; }}
      const chartTitleInput = document.getElementById('chartTitleInput');
      if (chartTitleInput) chartTitleInput.value = _layoutState.chartTitle || ITEM_NAME;
      const nextUiSignature = JSON.stringify({{
        showSpread: !!_layoutState.showSpread,
        showLastPoint: !!_layoutState.showLastPoint,
        showRsUpdates: !!_layoutState.showRsUpdates,
        showBuyLine: _layoutState.showBuyLine !== false,
        showSellLine: _layoutState.showSellLine !== false,
        priceViewMode: String(_layoutState.priceViewMode || 'split'),
        volumeMode: String(_layoutState.volumeMode || 'split'),
        chartHeight: Math.max(460, Math.min(900, Number(_layoutState.chartHeight || 640))),
        indicatorOpacity: Math.max(0.2, Math.min(1, Number(_layoutState.indicatorOpacity || 0.8))),
      }});
      const uiChanged = prevUiSignature !== nextUiSignature;
      _layoutState.autosaveRev = Number(layout.autosave_rev || 0) || 0;

      const tf = _normalizeTs(layout.timeframe || _layoutState.activeTimeframe);
      _layoutState.activeTimeframe = tf;
      _layoutState.activeLayoutName = String(layout.layout_name || 'default');
      _restoreUndoHistory();
      const nameInput = document.getElementById('layoutNameInput');
      if (nameInput) nameInput.value = _layoutState.activeLayoutName;
      _updateIndicatorToggleUI();

      try {{
        const drawingsChanged = JSON.stringify(prevDrawings || []) !== JSON.stringify(_layoutState.drawings || []);
        const indicatorsChanged = JSON.stringify(prevIndicators || []) !== JSON.stringify(_layoutState.indicators || []);
        const timeframeChanged = tf !== _normalizeTs(_currentTs);
        let liveApplied = false;

        if (!timeframeChanged && _chartEngine === 'plotly') {{
          if (indicatorsChanged || uiChanged) {{
            if (!await _rerenderPlotlyFromCache()) throw new Error('plotly rerender unavailable');
          }} else {{
            await _applyViewportToCurrentChart();
            _applyDrawingsToChart();
          }}
          _applyChartUiToggles();
          _syncChartSettingsInputs();
          liveApplied = true;
        }} else if (!timeframeChanged && _chartEngine === 'tvlite') {{
          if ((indicatorsChanged || uiChanged) && !_rerenderTvliteIndicatorOverlaysOnly()) throw new Error('indicator rerender unavailable');
          if (drawingsChanged && !_rerenderTvliteDrawingsOnly()) throw new Error('drawing rerender unavailable');
          if (!_applyTvliteViewportFromState()) throw new Error('viewport rerender unavailable');
          _applyChartUiToggles();
          _syncChartSettingsInputs();
          _refreshDrawingManager();
          liveApplied = true;
        }}

        if (!liveApplied) refreshCurrentChart();
        else _setLayoutStateText('Layout loaded.', false);
      }} catch (err) {{
        refreshCurrentChart();
      }} finally {{
        setTimeout(() => {{ _layoutState.applyingRemote = false; }}, 120);
      }}
    }}

    function _indicatorEnabled(indicators, key) {{
      if (!Array.isArray(indicators)) return false;
      const hit = indicators.find((it) => String(it?.key || '').toUpperCase() === String(key || '').toUpperCase());
      return !!hit?.enabled;
    }}

    function _ensureDefaultIndicators() {{
      const defaults = [
        {{ id: 'i-sma-20', key: 'SMA', enabled: false, source: 'close', params: {{ length: 20 }}, style: {{ color: '#ff5c7a', fallingColor: '#24d17e', width: 2 }}, pane: 'main', custom_formula: '' }},
        {{ id: 'i-sma2-50', key: 'SMA2', enabled: false, source: 'close', params: {{ length: 50 }}, style: {{ color: '#ff5c7a', fallingColor: '#24d17e', width: 2 }}, pane: 'main', custom_formula: '' }},
        {{ id: 'i-ema-21', key: 'EMA', enabled: false, source: 'close', params: {{ length: 21 }}, style: {{ color: '#ff8f4d', width: 2 }}, pane: 'main', custom_formula: '' }},
        {{ id: 'i-boll-20', key: 'BOLLINGER', enabled: false, source: 'close', params: {{ length: 20, mult: 2 }}, style: {{ color: '#7aa2ff', basisColor: '#9fb1d6', width: 1, fillOpacity: 12 }}, pane: 'main', custom_formula: '' }},
        {{ id: 'i-rsi-14', key: 'RSI', enabled: false, source: 'close', params: {{ length: 14 }}, style: {{ color: '#c792ea', width: 2, upperColor: '#ff9f43', lowerColor: '#24d17e' }}, pane: 'sub1', custom_formula: '' }},
        {{ id: 'i-adaptive-st-ml', key: 'ADAPTIVE_SUPERTREND', enabled: false, source: 'hl2', params: {{ atr_length: 10, factor: 3, training_length: 100, highvol: 0.75, midvol: 0.5, lowvol: 0.25, max_iterations: 32 }}, style: {{ color: '#00ffbb', width: 2 }}, pane: 'main', custom_formula: '' }},
        {{ id: 'i-adaptive-hma-72s', key: 'ADAPTIVE_HMA_72S', enabled: false, source: 'close', params: {{ charger: 'volatility', min_length: 172, max_length: 233, adapt_pct: 0.03141, flat: 17, show_minor: true, minor_min: 89, minor_max: 121, show_zone: false, mult: 2.7, show_signals: true }}, style: {{ color: '#6fbf73', width: 3, minorColor: '#c0f5ae', neutralColor: '#f2d15f', bearColor: '#eb4d5c', bearMinorColor: '#f2b1d4' }}, pane: 'main', custom_formula: '' }},
        {{ id: 'i-illiq-168', key: 'ILLIQ_168', enabled: false, source: 'close', params: {{ length: 168, quantile: 0.75, marker_atr: 0.45 }}, style: {{ color: '#4da3ff', width: 2 }}, pane: 'main', custom_formula: '' }},
        {{ id: 'i-roll-edge-72', key: 'ROLL_EDGE_72', enabled: false, source: 'close', params: {{ length: 72, min_ratio: 2.0, marker_atr: 0.55 }}, style: {{ color: '#ff9f43', width: 2 }}, pane: 'main', custom_formula: '' }},
        {{ id: 'i-cv-regime-168', key: 'CV_REGIME_168', enabled: false, source: 'close', params: {{ length: 168, cv_min: 0.15, cv_max: 0.6, marker_atr: 0.7 }}, style: {{ color: '#24d17e', width: 2 }}, pane: 'main', custom_formula: '' }},
        {{ id: 'i-vwma-20', key: 'VWMA', enabled: false, source: 'close', params: {{ length: 20 }}, style: {{ color: '#00d4ff', width: 2 }}, pane: 'main', custom_formula: '' }},
        {{ id: 'i-atr-14', key: 'ATR', enabled: false, source: 'close', params: {{ length: 14 }}, style: {{ color: '#f7c948', width: 2 }}, pane: 'sub1', custom_formula: '' }},
        {{ id: 'i-macd', key: 'MACD', enabled: false, source: 'close', params: {{ fast: 12, slow: 26, signal: 9 }}, style: {{ color: '#4da3ff', signalColor: '#ff9f43', histUp: '#24d17e', histDown: '#ff5c7a', width: 2 }}, pane: 'sub1', custom_formula: '' }},
        {{ id: 'i-keltner-20', key: 'KELTNER', enabled: false, source: 'close', params: {{ length: 20, mult: 2.0 }}, style: {{ color: '#ff9f43', lowerColor: '#ff9f43', basisColor: '#9fb1d6', fillOpacity: 10, width: 1 }}, pane: 'main', custom_formula: '' }},
        {{ id: 'i-stochrsi-14', key: 'STOCHRSI', enabled: false, source: 'close', params: {{ rsi_length: 14, stoch_length: 14, k_smooth: 3, d_smooth: 3, upper_band: 80, lower_band: 20 }}, style: {{ color: '#4da3ff', dColor: '#ff8f4d', width: 2 }}, pane: 'sub1', custom_formula: '' }},
        {{ id: 'i-donchian-20', key: 'DONCHIAN', enabled: false, source: 'close', params: {{ length: 20 }}, style: {{ risingColor: '#ff5c7a', fallingColor: '#24d17e', midColor: '#9fb1d6', fillOpacity: 8, width: 1 }}, pane: 'main', custom_formula: '' }},
        {{ id: 'i-cci-20', key: 'CCI', enabled: false, source: 'close', params: {{ length: 20, upper_band: 100, lower_band: -100 }}, style: {{ color: '#c792ea', width: 2 }}, pane: 'sub1', custom_formula: '' }},
        {{ id: 'i-4hcycle', key: 'FOUR_H_CYCLE', enabled: false, source: 'close', params: {{ length: 16 }}, style: {{ color: '#00ffbb', width: 2 }}, pane: 'sub1', custom_formula: '' }}
      ];
      if (!Array.isArray(_layoutState.indicators)) _layoutState.indicators = [];
      // Strip any null/undefined entries from prior double-comma bugs
      _layoutState.indicators = _layoutState.indicators.filter((it) => it != null);
      defaults.forEach((indicator) => {{
        if (!indicator) return;
        const idx = _layoutState.indicators.findIndex((it) => String(it?.key || '').toUpperCase() === String(indicator.key || '').toUpperCase());
        if (idx < 0) {{
          _layoutState.indicators.push(indicator);
        }} else {{
          // Backfill fields added in newer versions onto indicators loaded from older saved layouts
          if (_layoutState.indicators[idx].custom_formula === undefined) _layoutState.indicators[idx].custom_formula = '';
        }}
      }});
    }}

    function _upsertIndicatorInState(indicator) {{
      _ensureDefaultIndicators();
      const idx = _layoutState.indicators.findIndex((it) => String(it.id || '') === String(indicator.id || ''));
      if (idx >= 0) _layoutState.indicators[idx] = indicator;
      else _layoutState.indicators.push(indicator);
    }}

    function _updateIndicatorToggleUI() {{
      _ensureDefaultIndicators();
      const sma = _layoutState.indicators.find((it) => String(it.key || '').toUpperCase() === 'SMA');
      const sma2 = _layoutState.indicators.find((it) => String(it.key || '').toUpperCase() === 'SMA2');
      const ema = _layoutState.indicators.find((it) => String(it.key || '').toUpperCase() === 'EMA');
      const boll = _layoutState.indicators.find((it) => String(it.key || '').toUpperCase() === 'BOLLINGER');
      const rsi = _layoutState.indicators.find((it) => String(it.key || '').toUpperCase() === 'RSI');
      const ast = _layoutState.indicators.find((it) => String(it.key || '').toUpperCase() === 'ADAPTIVE_SUPERTREND');
      const ahma = _layoutState.indicators.find((it) => String(it.key || '').toUpperCase() === 'ADAPTIVE_HMA_72S');
      const illiq = _layoutState.indicators.find((it) => String(it.key || '').toUpperCase() === 'ILLIQ_168');
      const roll = _layoutState.indicators.find((it) => String(it.key || '').toUpperCase() === 'ROLL_EDGE_72');
      const cv = _layoutState.indicators.find((it) => String(it.key || '').toUpperCase() === 'CV_REGIME_168');
      const smaEl = document.getElementById('indSMA');
      const sma2El = document.getElementById('indSMA2');
      const emaEl = document.getElementById('indEMA');
      const bollEl = document.getElementById('indBOLL');
      const rsiEl = document.getElementById('indRSI');
      const astEl = document.getElementById('indAST');
      const ahmaEl = document.getElementById('indAHMA');
      const illiqEl = document.getElementById('indILLIQ');
      const rollEl = document.getElementById('indROLL');
      const cvEl = document.getElementById('indCV');
      if (smaEl) smaEl.checked = !!(sma && sma.enabled);
      if (sma2El) sma2El.checked = !!(sma2 && sma2.enabled);
      if (emaEl) emaEl.checked = !!(ema && ema.enabled);
      if (bollEl) bollEl.checked = !!(boll && boll.enabled);
      if (rsiEl) rsiEl.checked = !!(rsi && rsi.enabled);
      if (astEl) astEl.checked = !!(ast && ast.enabled);
      if (ahmaEl) ahmaEl.checked = !!(ahma && ahma.enabled);
      if (illiqEl) illiqEl.checked = !!(illiq && illiq.enabled);
      if (rollEl) rollEl.checked = !!(roll && roll.enabled);
      if (cvEl) cvEl.checked = !!(cv && cv.enabled);
      const vwma = _layoutState.indicators.find((it) => String(it.key || '').toUpperCase() === 'VWMA');
      const atr = _layoutState.indicators.find((it) => String(it.key || '').toUpperCase() === 'ATR');
      const macd = _layoutState.indicators.find((it) => String(it.key || '').toUpperCase() === 'MACD');
      const keltner = _layoutState.indicators.find((it) => String(it.key || '').toUpperCase() === 'KELTNER');
      const stochrsi = _layoutState.indicators.find((it) => String(it.key || '').toUpperCase() === 'STOCHRSI');
      const donchian = _layoutState.indicators.find((it) => String(it.key || '').toUpperCase() === 'DONCHIAN');
      const cci = _layoutState.indicators.find((it) => String(it.key || '').toUpperCase() === 'CCI');
      const fourHCycle = _layoutState.indicators.find((it) => String(it.key || '').toUpperCase() === 'FOUR_H_CYCLE');
      const vwmaEl = document.getElementById('indVWMA');
      const atrEl = document.getElementById('indATR');
      const macdEl = document.getElementById('indMACD');
      const keltnerEl = document.getElementById('indKELTNER');
      const stochRsiEl = document.getElementById('indSTOCHRSI');
      const donchianEl = document.getElementById('indDONCHIAN');
      const cciEl = document.getElementById('indCCI');
      const fourHEl = document.getElementById('indFOURH');
      if (vwmaEl) vwmaEl.checked = !!(vwma && vwma.enabled);
      if (atrEl) atrEl.checked = !!(atr && atr.enabled);
      if (macdEl) macdEl.checked = !!(macd && macd.enabled);
      if (keltnerEl) keltnerEl.checked = !!(keltner && keltner.enabled);
      if (stochRsiEl) stochRsiEl.checked = !!(stochrsi && stochrsi.enabled);
      if (donchianEl) donchianEl.checked = !!(donchian && donchian.enabled);
      if (cciEl) cciEl.checked = !!(cci && cci.enabled);
      if (fourHEl) fourHEl.checked = !!(fourHCycle && fourHCycle.enabled);
    }}

    function _toggleIndicator(key, enabled) {{
      _ensureDefaultIndicators();
      const idx = _layoutState.indicators.findIndex((it) => String(it.key || '').toUpperCase() === String(key || '').toUpperCase());
      if (idx >= 0) {{
        _layoutState.indicators[idx].enabled = !!enabled;
      }}
      _updateIndicatorToggleUI();
      queueAutosave();
      if (_chartEngine === 'plotly') {{
        _rerenderPlotlyFromCache().catch(() => refreshCurrentChart());
        return;
      }}
      if (!_rerenderTvliteIndicatorOverlaysOnly(key)) refreshCurrentChart();
    }}

    function _movingAverage(values, length) {{
      const out = [];
      const n = Math.max(1, Number(length || 1));
      let sum = 0;
      for (let i = 0; i < values.length; i += 1) {{
        const v = Number(values[i] || 0);
        sum += v;
        if (i >= n) sum -= Number(values[i - n] || 0);
        out.push(i >= n - 1 ? (sum / n) : null);
      }}
      return out;
    }}

    function _exponentialMovingAverage(values, length) {{
      const out = [];
      const n = Math.max(1, Number(length || 1));
      const k = 2 / (n + 1);
      let prev = null;
      for (let i = 0; i < values.length; i += 1) {{
        const v = Number(values[i] || 0);
        if (!Number.isFinite(v) || v <= 0) {{ out.push(prev); continue; }}
        if (prev === null) prev = v;
        else prev = (v * k) + (prev * (1 - k));
        out.push(prev);
      }}
      return out;
    }}

    function _weightedMovingAverage(values, length) {{
      const out = [];
      const n = Math.max(1, Number(length || 1));
      for (let i = 0; i < values.length; i += 1) {{
        if (i < n - 1) {{ out.push(null); continue; }}
        let wsum = 0, denom = 0;
        for (let j = 0; j < n; j += 1) {{
          const w = n - j;
          wsum += Number(values[i - j] || 0) * w;
          denom += w;
        }}
        out.push(denom > 0 ? wsum / denom : null);
      }}
      return out;
    }}

    function _vwmaSeries(prices, volumes, length) {{
      const n = Math.max(1, Number(length || 1));
      const out = [];
      for (let i = 0; i < prices.length; i += 1) {{
        let pv = 0, v = 0;
        for (let j = Math.max(0, i - n + 1); j <= i; j += 1) {{
          const p = Number(prices[j] || 0), vol = Math.max(0, Number(volumes[j] || 0));
          pv += p * vol; v += vol;
        }}
        out.push(v > 0 ? pv / v : (Number(prices[i] || 0) || null));
      }}
      return out;
    }}

    function _atrSeries(high, low, mid, length) {{
      const n = Math.max(1, Number(length || 14));
      const tr = [];
      for (let i = 0; i < high.length; i += 1) {{
        const h = Number(high[i] || 0), l = Number(low[i] || 0);
        const pc = i > 0 ? Number(mid[i - 1] || 0) : 0;
        tr.push(Math.max(h - l, Math.abs(h - pc), Math.abs(l - pc)));
      }}
      return _exponentialMovingAverage(tr, n);
    }}

    function _macdSeries(src, fast, slow, signalLen) {{
      const emaFast = _exponentialMovingAverage(src, Math.max(2, Number(fast || 12)));
      const emaSlow = _exponentialMovingAverage(src, Math.max(2, Number(slow || 26)));
      const macd = emaFast.map((v, i) => v !== null && emaSlow[i] !== null ? v - emaSlow[i] : null);
      const signalLine = _exponentialMovingAverage(macd.map((v) => v !== null ? v : 0), Math.max(2, Number(signalLen || 9)));
      const hist = macd.map((v, i) => v !== null && signalLine[i] !== null ? v - signalLine[i] : null);
      return {{ macd, signal: signalLine, hist }};
    }}

    function _keltnerChannels(midArr, highArr, lowArr, length, mult) {{
      const n = Math.max(2, Number(length || 20));
      const m = Math.max(0.1, Number(mult || 2));
      const basis = _exponentialMovingAverage(midArr, n);
      const atr = _atrSeries(highArr, lowArr, midArr, n);
      return {{
        upper: basis.map((v, i) => v !== null && atr[i] !== null ? v + m * atr[i] : null),
        lower: basis.map((v, i) => v !== null && atr[i] !== null ? v - m * atr[i] : null),
        basis,
      }};
    }}

    function _stochRsiSeries(src, rsiLen, stochLen, kSmooth, dSmooth) {{
      const rsi = _rsiSeries(src, Math.max(2, Number(rsiLen || 14)));
      const sl = Math.max(2, Number(stochLen || 14));
      const stoch = [];
      for (let i = 0; i < rsi.length; i += 1) {{
        const win = rsi.slice(Math.max(0, i - sl + 1), i + 1).filter((v) => v !== null);
        if (win.length < sl) {{ stoch.push(null); continue; }}
        const mn = Math.min(...win), mx = Math.max(...win);
        stoch.push(mx === mn ? 50 : 100 * (rsi[i] - mn) / (mx - mn));
      }}
      const kArr = _movingAverage(stoch.map((v) => v !== null ? v : 50), Math.max(1, Number(kSmooth || 3)));
      const dArr = _movingAverage(kArr.map((v) => v !== null ? v : 50), Math.max(1, Number(dSmooth || 3)));
      return {{ k: kArr, d: dArr }};
    }}

    function _donchianChannels(highArr, lowArr, length) {{
      const n = Math.max(2, Number(length || 20));
      const upper = [], lower = [];
      for (let i = 0; i < highArr.length; i += 1) {{
        const wH = highArr.slice(Math.max(0, i - n + 1), i + 1).filter((v) => v > 0);
        const wL = lowArr.slice(Math.max(0, i - n + 1), i + 1).filter((v) => v > 0);
        upper.push(wH.length ? Math.max(...wH) : null);
        lower.push(wL.length ? Math.min(...wL) : null);
      }}
      const mid = upper.map((v, i) => v !== null && lower[i] !== null ? (v + lower[i]) / 2 : null);
      return {{ upper, lower, mid }};
    }}

    function _cciSeries(src, length) {{
      const n = Math.max(2, Number(length || 20));
      const out = [];
      for (let i = 0; i < src.length; i += 1) {{
        const win = src.slice(Math.max(0, i - n + 1), i + 1).map((v) => Number(v || 0));
        const mean = win.reduce((a, b) => a + b, 0) / win.length;
        const mad = win.reduce((a, b) => a + Math.abs(b - mean), 0) / win.length;
        out.push(mad > 0 ? (Number(src[i] || 0) - mean) / (0.015 * mad) : 0);
      }}
      return out;
    }}

    function _fourHCycleOscillator(volumes, length) {{
      const n = Math.max(4, Number(length || 16));
      const rollingMean = _movingAverage(volumes.map((v) => Math.max(0, Number(v || 0))), n);
      return volumes.map((v, i) => rollingMean[i] > 0 ? ((Number(v || 0) - rollingMean[i]) / rollingMean[i]) * 100 : 0);
    }}

    function _patchNoteMomentumSignals(midArr, highArr, lowArr, atrLen, threshold) {{
      const atr = _atrSeries(highArr, lowArr, midArr, Math.max(2, Number(atrLen || 14)));
      const minThresh = Math.max(0.5, Number(threshold || 3));
      const bull = [], bear = [];
      for (let i = 1; i < midArr.length; i += 1) {{
        const delta = Math.abs(Number(midArr[i] || 0) - Number(midArr[i - 1] || 0));
        const a = atr[i] || 0;
        const spike = a > 0 && delta / a >= minThresh;
        bull.push(spike && midArr[i] > midArr[i - 1] ? Number(midArr[i]) * 0.995 : null);
        bear.push(spike && midArr[i] < midArr[i - 1] ? Number(midArr[i]) * 1.005 : null);
      }}
      bull.unshift(null); bear.unshift(null);
      return {{ bull, bear }};
    }}

    function _getIndicatorSourceSeries(source) {{
      const src = String(source || 'close').toLowerCase();
      const mid = _chartSeriesCache.mid || [];
      const high = _chartSeriesCache.high || [];
      const low = _chartSeriesCache.low || [];
      if (src === 'high') return high;
      if (src === 'low') return low;
      if (src === 'hl2') return mid.map((m, i) => ((Number(high[i] || m || 0) + Number(low[i] || m || 0)) / 2));
      if (src === 'ohlc4') return mid.map((m, i) => ((Number(high[i] || m || 0) * 2 + Number(low[i] || m || 0) + Number(m || 0)) / 4));
      return mid;
    }}

    function _applyOffset(values, offset) {{
      const n = Math.round(Number(offset || 0));
      if (!n) return values;
      if (n > 0) return [...new Array(n).fill(null), ...values.slice(0, -n)];
      return [...values.slice(-n), ...new Array(-n).fill(null)];
    }}

    function _applySmoothing(values, method, length) {{
      const m = String(method || 'none').toLowerCase();
      if (!m || m === 'none') return values;
      const len = Math.max(2, Number(length || 2));
      if (m === 'sma') return _movingAverage(values, len);
      if (m === 'ema') return _exponentialMovingAverage(values, len);
      if (m === 'wma') return _weightedMovingAverage(values, len);
      return values;
    }}

    function _rsiSeries(values, length) {{
      const n = Math.max(2, Number(length || 14));
      const out = new Array(values.length).fill(null);
      if (!Array.isArray(values) || values.length <= n) return out;
      let gains = 0;
      let losses = 0;
      for (let i = 1; i <= n; i += 1) {{
        const delta = Number(values[i] || 0) - Number(values[i - 1] || 0);
        if (delta >= 0) gains += delta;
        else losses += Math.abs(delta);
      }}
      let avgGain = gains / n;
      let avgLoss = losses / n;
      out[n] = avgLoss === 0 ? 100 : (100 - (100 / (1 + (avgGain / avgLoss))));
      for (let i = n + 1; i < values.length; i += 1) {{
        const delta = Number(values[i] || 0) - Number(values[i - 1] || 0);
        const gain = delta > 0 ? delta : 0;
        const loss = delta < 0 ? Math.abs(delta) : 0;
        avgGain = ((avgGain * (n - 1)) + gain) / n;
        avgLoss = ((avgLoss * (n - 1)) + loss) / n;
        out[i] = avgLoss === 0 ? 100 : (100 - (100 / (1 + (avgGain / avgLoss))));
      }}
      return out;
    }}

    function _rollingStdDev(values, length) {{
      const out = [];
      const n = Math.max(2, Number(length || 2));
      for (let i = 0; i < values.length; i += 1) {{
        if (i < n - 1) {{
          out.push(null);
          continue;
        }}
        let sum = 0;
        let valid = true;
        for (let j = i - n + 1; j <= i; j += 1) {{
          const value = Number(values[j] || 0);
          if (!Number.isFinite(value) || value <= 0) {{
            valid = false;
            break;
          }}
          sum += value;
        }}
        if (!valid) {{
          out.push(null);
          continue;
        }}
        const mean = sum / n;
        let variance = 0;
        for (let j = i - n + 1; j <= i; j += 1) {{
          const value = Number(values[j] || 0);
          variance += (value - mean) * (value - mean);
        }}
        out.push(Math.sqrt(variance / n));
      }}
      return out;
    }}

    function _bollingerBands(values, length, mult) {{
      const len = Math.max(2, Number(length || 20));
      const width = Math.max(0.1, Number(mult || 2));
      const basis = _movingAverage(values, len);
      const sigma = _rollingStdDev(values, len);
      const upper = [];
      const lower = [];
      for (let i = 0; i < values.length; i += 1) {{
        const avg = Number(basis[i] || 0);
        const dev = Number(sigma[i] || 0);
        if (!Number.isFinite(avg) || avg <= 0 || !Number.isFinite(dev) || dev < 0) {{
          upper.push(null);
          lower.push(null);
          continue;
        }}
        upper.push(avg + (dev * width));
        lower.push(Math.max(0, avg - (dev * width)));
      }}
      return {{ basis, upper, lower }};
    }}

    function _rollingMeanValid(values, length, minValidRatio = 1.0) {{
      const out = [];
      const n = Math.max(1, Number(length || 1));
      const minValid = Math.max(1, Math.ceil(n * Math.max(0.01, Math.min(1, Number(minValidRatio || 1)))));
      for (let i = 0; i < values.length; i += 1) {{
        if (i < n - 1) {{
          out.push(null);
          continue;
        }}
        let sum = 0;
        let valid = 0;
        for (let j = i - n + 1; j <= i; j += 1) {{
          const value = Number(values[j]);
          if (!Number.isFinite(value)) continue;
          sum += value;
          valid += 1;
        }}
        out.push(valid >= minValid ? (sum / valid) : null);
      }}
      return out;
    }}

    function _quantileValue(values, quantile) {{
      const valid = (Array.isArray(values) ? values : [])
        .map((value) => Number(value))
        .filter((value) => Number.isFinite(value));
      if (!valid.length) return null;
      valid.sort((left, right) => left - right);
      const q = Math.max(0, Math.min(1, Number(quantile || 0.5)));
      const pos = (valid.length - 1) * q;
      const lo = Math.floor(pos);
      const hi = Math.ceil(pos);
      if (lo === hi) return valid[lo];
      const weight = pos - lo;
      return valid[lo] + ((valid[hi] - valid[lo]) * weight);
    }}

    function _amihudIlliqSeries(midSeries, lowSeries, highSeries, buyVolumeSeries, sellVolumeSeries, params = {{}}) {{
      const mids = Array.isArray(midSeries) ? midSeries.map((value) => Number(value || 0)) : [];
      const lows = Array.isArray(lowSeries) ? lowSeries.map((value) => Number(value || 0)) : [];
      const highs = Array.isArray(highSeries) ? highSeries.map((value) => Number(value || 0)) : [];
      const buyVolumes = Array.isArray(buyVolumeSeries) ? buyVolumeSeries.map((value) => Number(value || 0)) : [];
      const sellVolumes = Array.isArray(sellVolumeSeries) ? sellVolumeSeries.map((value) => Number(value || 0)) : [];
      const requestedLength = Math.max(10, Number(params.length || 168));
      const length = Math.max(10, Math.min(mids.length, requestedLength));
      const quantile = Math.max(0.5, Math.min(0.99, Number(params.quantile || 0.75)));
      const markerAtr = Math.max(0.05, Number(params.marker_atr || 0.45));
      const raw = new Array(mids.length).fill(null);
      for (let i = 1; i < mids.length; i += 1) {{
        const current = Number(mids[i] || 0);
        const prev = Number(mids[i - 1] || 0);
        const volume = Math.max(0, Number(buyVolumes[i] || 0) + Number(sellVolumes[i] || 0));
        if (!Number.isFinite(current) || current <= 0 || !Number.isFinite(prev) || prev <= 0 || volume <= 0) continue;
        raw[i] = Math.abs(current - prev) / volume;
      }}
      const illiq = _rollingMeanValid(raw, length, 0.6);
      const threshold = _quantileValue(illiq, quantile);
      const atr14 = _rma(_trueRangeSeries(highs, lows, mids), 14);
      const hotMarkers = new Array(mids.length).fill(null);
      if (Number.isFinite(threshold)) {{
        for (let i = 0; i < mids.length; i += 1) {{
          const value = Number(illiq[i]);
          const low = Number(lows[i] || 0);
          const atr = Number(atr14[i] || 0);
          if (!Number.isFinite(value) || value < threshold || !Number.isFinite(low) || low <= 0 || !Number.isFinite(atr) || atr <= 0) continue;
          hotMarkers[i] = Math.max(1, low - (atr * markerAtr));
        }}
      }}
      return {{
        illiq,
        threshold,
        thresholdLine: illiq.map(() => Number.isFinite(threshold) ? threshold : null),
        hotMarkers,
      }};
    }}

    function _rollSpreadEstimatorSeries(highSeries, lowSeries, params = {{}}) {{
      const highs = Array.isArray(highSeries) ? highSeries.map((value) => Number(value || 0)) : [];
      const lows = Array.isArray(lowSeries) ? lowSeries.map((value) => Number(value || 0)) : [];
      const requestedLength = Math.max(10, Number(params.length || 72));
      const length = Math.max(10, Math.min(Math.max(0, highs.length - 1), requestedLength));
      const minRatio = Math.max(0.1, Number(params.min_ratio || 2));
      const markerAtr = Math.max(0.05, Number(params.marker_atr || 0.55));
      const mids = highs.map((value, idx) => {{
        const high = Number(value || 0);
        const low = Number(lows[idx] || 0);
        return (Number.isFinite(high) && high > 0 && Number.isFinite(low) && low > 0) ? ((high + low) / 2) : null;
      }});
      const atr14 = _rma(_trueRangeSeries(highs, lows, mids), 14);
      const deltaHigh = new Array(highs.length).fill(null);
      for (let i = 1; i < highs.length; i += 1) {{
        const current = Number(highs[i] || 0);
        const prev = Number(highs[i - 1] || 0);
        if (!Number.isFinite(current) || current <= 0 || !Number.isFinite(prev) || prev <= 0) continue;
        deltaHigh[i] = current - prev;
      }}
      const rollSpread = new Array(highs.length).fill(null);
      const ratio = new Array(highs.length).fill(null);
      const passMarkers = new Array(highs.length).fill(null);
      for (let i = length; i < highs.length; i += 1) {{
        const x = [];
        const y = [];
        for (let j = i - length + 1; j <= i; j += 1) {{
          const current = Number(deltaHigh[j]);
          const prev = Number(deltaHigh[j - 1]);
          if (!Number.isFinite(current) || !Number.isFinite(prev)) continue;
          x.push(current);
          y.push(prev);
        }}
        if (x.length < Math.max(8, Math.floor(length * 0.5))) continue;
        const meanX = x.reduce((acc, value) => acc + value, 0) / x.length;
        const meanY = y.reduce((acc, value) => acc + value, 0) / y.length;
        let cov = 0;
        for (let idx = 0; idx < x.length; idx += 1) cov += (x[idx] - meanX) * (y[idx] - meanY);
        cov /= x.length;
        const roll = 2 * Math.sqrt(Math.max(0, -cov));
        if (!(Number.isFinite(roll) && roll > 0)) continue;
        rollSpread[i] = roll;
        const spread = Number(highs[i] || 0) - Number(lows[i] || 0);
        if (!(Number.isFinite(spread) && spread > 0)) continue;
        ratio[i] = spread / roll;
        const atr = Number(atr14[i] || 0);
        const high = Number(highs[i] || 0);
        if (ratio[i] >= minRatio && Number.isFinite(atr) && atr > 0 && Number.isFinite(high) && high > 0) passMarkers[i] = high + (atr * markerAtr);
      }}
      return {{
        rollSpread,
        ratio,
        minRatioLine: ratio.map(() => Number.isFinite(minRatio) ? minRatio : null),
        passMarkers,
      }};
    }}

    function _cvRegimeSeries(midSeries, lowSeries, highSeries, params = {{}}) {{
      const mids = Array.isArray(midSeries) ? midSeries.map((value) => Number(value || 0)) : [];
      const lows = Array.isArray(lowSeries) ? lowSeries.map((value) => Number(value || 0)) : [];
      const highs = Array.isArray(highSeries) ? highSeries.map((value) => Number(value || 0)) : [];
      const requestedLength = Math.max(10, Number(params.length || 168));
      const length = Math.max(10, Math.min(mids.length, requestedLength));
      const cvMin = Math.max(0.01, Number(params.cv_min || 0.15));
      const cvMax = Math.max(cvMin, Number(params.cv_max || 0.6));
      const markerAtr = Math.max(0.05, Number(params.marker_atr || 0.7));
      const mean = _rollingMeanValid(mids, length, 1.0);
      const sigma = _rollingStdDev(mids, length);
      const atr14 = _rma(_trueRangeSeries(highs, lows, mids), 14);
      const cv = new Array(mids.length).fill(null);
      const stableMarkers = new Array(mids.length).fill(null);
      const meanRevertMarkers = new Array(mids.length).fill(null);
      const volatileMarkers = new Array(mids.length).fill(null);
      for (let i = 0; i < mids.length; i += 1) {{
        const avg = Number(mean[i]);
        const std = Number(sigma[i]);
        const atr = Number(atr14[i] || 0);
        const low = Number(lows[i] || 0);
        const high = Number(highs[i] || 0);
        if (!(Number.isFinite(avg) && avg > 0) || !(Number.isFinite(std) && std >= 0) || !(Number.isFinite(atr) && atr > 0)) continue;
        cv[i] = std / avg;
        if (cv[i] < cvMin && Number.isFinite(low) && low > 0) stableMarkers[i] = Math.max(1, low - (atr * markerAtr));
        else if (cv[i] <= cvMax && Number.isFinite(low) && low > 0) meanRevertMarkers[i] = Math.max(1, low - (atr * (markerAtr * 1.45)));
        else if (Number.isFinite(high) && high > 0) volatileMarkers[i] = high + (atr * markerAtr);
      }}
      return {{
        cv,
        cvMinLine: cv.map(() => Number.isFinite(cvMin) ? cvMin : null),
        cvMaxLine: cv.map(() => Number.isFinite(cvMax) ? cvMax : null),
        stableMarkers,
        meanRevertMarkers,
        volatileMarkers,
      }};
    }}

    function _trueRangeSeries(highSeries, lowSeries, closeSeries) {{
      const highs = Array.isArray(highSeries) ? highSeries : [];
      const lows = Array.isArray(lowSeries) ? lowSeries : [];
      const closes = Array.isArray(closeSeries) ? closeSeries : [];
      const out = [];
      let prevClose = null;
      for (let i = 0; i < closes.length; i += 1) {{
        const high = Number(highs[i] || 0);
        const low = Number(lows[i] || 0);
        const close = Number(closes[i] || 0);
        if (!Number.isFinite(high) || high <= 0 || !Number.isFinite(low) || low <= 0) {{
          out.push(null);
          if (Number.isFinite(close) && close > 0) prevClose = close;
          continue;
        }}
        let tr = Math.max(0, high - low);
        if (Number.isFinite(prevClose) && prevClose > 0) tr = Math.max(tr, Math.abs(high - prevClose), Math.abs(low - prevClose));
        out.push(tr);
        if (Number.isFinite(close) && close > 0) prevClose = close;
        else prevClose = (high + low) / 2;
      }}
      return out;
    }}

    function _rma(values, length) {{
      const out = [];
      const n = Math.max(1, Number(length || 1));
      let prev = null;
      let seedCount = 0;
      let seedSum = 0;
      for (let i = 0; i < values.length; i += 1) {{
        const value = Number(values[i] || 0);
        if (!Number.isFinite(value) || value < 0) {{
          out.push(prev);
          continue;
        }}
        if (prev === null) {{
          seedCount += 1;
          seedSum += value;
          if (seedCount < n) {{
            out.push(null);
            continue;
          }}
          prev = seedSum / n;
          out.push(prev);
          continue;
        }}
        prev = ((prev * (n - 1)) + value) / n;
        out.push(prev);
      }}
      return out;
    }}

    function _kmeansAtrCentroids(windowValues, initialCentroids, maxIterations = 32) {{
      const values = (Array.isArray(windowValues) ? windowValues : [])
        .map((value) => Number(value || 0))
        .filter((value) => Number.isFinite(value) && value > 0);
      if (!values.length) return [null, null, null];
      let means = (Array.isArray(initialCentroids) ? initialCentroids : []).map((value) => Number(value || 0));
      while (means.length < 3) means.push(values[values.length - 1] || values[0]);
      means = means.slice(0, 3).map((value, idx) => (Number.isFinite(value) && value > 0) ? value : values[Math.min(idx, values.length - 1)]);
      const iterations = Math.max(1, Math.min(128, Number(maxIterations || 32)));
      for (let step = 0; step < iterations; step += 1) {{
        const buckets = [[], [], []];
        for (const value of values) {{
          let bestIdx = 0;
          let bestDist = Infinity;
          for (let idx = 0; idx < means.length; idx += 1) {{
            const dist = Math.abs(value - means[idx]);
            if (dist < bestDist) {{
              bestDist = dist;
              bestIdx = idx;
            }}
          }}
          buckets[bestIdx].push(value);
        }}
        const nextMeans = means.map((mean, idx) => buckets[idx].length ? (buckets[idx].reduce((acc, value) => acc + value, 0) / buckets[idx].length) : mean);
        const stable = nextMeans.every((value, idx) => Math.abs(value - means[idx]) <= 1e-8);
        means = nextMeans;
        if (stable) break;
      }}
      return means.map((value) => Number(value || 0)).sort((left, right) => right - left);
    }}

    function _adaptiveSupertrendSeries(highSeries, lowSeries, closeSeries, params = {{}}) {{
      const highs = Array.isArray(highSeries) ? highSeries : [];
      const lows = Array.isArray(lowSeries) ? lowSeries : [];
      const closes = Array.isArray(closeSeries) ? closeSeries : [];
      const len = closes.length;
      const atrLength = Math.max(1, Number(params.atr_length || 10));
      const factor = Math.max(0.1, Number(params.factor || 3));
      const trainingLength = Math.max(10, Number(params.training_length || 100));
      const highGuess = Math.min(0.99, Math.max(0.01, Number(params.highvol || 0.75)));
      const midGuess = Math.min(0.99, Math.max(0.01, Number(params.midvol || 0.5)));
      const lowGuess = Math.min(0.99, Math.max(0.01, Number(params.lowvol || 0.25)));
      const maxIterations = Math.max(1, Math.min(128, Number(params.max_iterations || 32)));

      const atr = _rma(_trueRangeSeries(highs, lows, closes), atrLength);
      const assignedAtr = atr.map((value) => (Number.isFinite(Number(value || 0)) && Number(value || 0) > 0) ? Number(value || 0) : null);
      const clusterIndex = new Array(len).fill(null);

      for (let i = 0; i < len; i += 1) {{
        const currentAtr = Number(atr[i] || 0);
        if (i < trainingLength - 1 || !Number.isFinite(currentAtr) || currentAtr <= 0) continue;
        const window = [];
        for (let j = i - trainingLength + 1; j <= i; j += 1) {{
          const value = Number(atr[j] || 0);
          if (Number.isFinite(value) && value > 0) window.push(value);
        }}
        if (window.length < Math.max(5, Math.floor(trainingLength * 0.6))) continue;
        const lower = Math.min(...window);
        const upper = Math.max(...window);
        const range = Math.max(0, upper - lower);
        const centroids = _kmeansAtrCentroids(window, [lower + (range * highGuess), lower + (range * midGuess), lower + (range * lowGuess)], maxIterations);
        let bestIdx = 0;
        let bestDist = Infinity;
        for (let idx = 0; idx < centroids.length; idx += 1) {{
          const centroid = Number(centroids[idx] || 0);
          if (!Number.isFinite(centroid) || centroid <= 0) continue;
          const dist = Math.abs(currentAtr - centroid);
          if (dist < bestDist) {{
            bestDist = dist;
            bestIdx = idx;
          }}
        }}
        assignedAtr[i] = Number(centroids[bestIdx] || 0) || assignedAtr[i] || null;
        clusterIndex[i] = bestIdx;
      }}

      const uptrend = new Array(len).fill(null);
      const downtrend = new Array(len).fill(null);
      const bullishShift = new Array(len).fill(null);
      const bearishShift = new Array(len).fill(null);
      let prevLowerBand = null;
      let prevUpperBand = null;
      let prevSuperTrend = null;
      let prevDirection = null;

      for (let i = 0; i < len; i += 1) {{
        const high = Number(highs[i] || 0);
        const low = Number(lows[i] || 0);
        const atrValue = Number(assignedAtr[i] || 0);
        let close = Number(closes[i] || 0);
        if ((!Number.isFinite(close) || close <= 0) && Number.isFinite(high) && high > 0 && Number.isFinite(low) && low > 0) close = (high + low) / 2;
        if (!Number.isFinite(high) || high <= 0 || !Number.isFinite(low) || low <= 0 || !Number.isFinite(close) || close <= 0 || !Number.isFinite(atrValue) || atrValue <= 0) continue;

        const src = (high + low) / 2;
        let upperBand = src + (factor * atrValue);
        let lowerBand = src - (factor * atrValue);
        const prevClose = i > 0 ? Number(closes[i - 1] || close) : close;
        if (Number.isFinite(prevLowerBand) && !(lowerBand > prevLowerBand || prevClose < prevLowerBand)) lowerBand = prevLowerBand;
        if (Number.isFinite(prevUpperBand) && !(upperBand < prevUpperBand || prevClose > prevUpperBand)) upperBand = prevUpperBand;

        let direction = 1;
        const prevAtr = i > 0 ? Number(assignedAtr[i - 1] || atr[i - 1] || 0) : 0;
        if (!(Number.isFinite(prevAtr) && prevAtr > 0) || prevSuperTrend === null) direction = 1;
        else if (prevSuperTrend === prevUpperBand) direction = close > upperBand ? -1 : 1;
        else direction = close < lowerBand ? 1 : -1;

        const superTrend = direction === -1 ? lowerBand : upperBand;
        if (close > superTrend) uptrend[i] = superTrend;
        else if (close < superTrend) downtrend[i] = superTrend;
        if (prevDirection !== null) {{
          if (prevDirection > 0 && direction < 0) bullishShift[i] = superTrend;
          else if (prevDirection < 0 && direction > 0) bearishShift[i] = superTrend;
        }}
        prevLowerBand = lowerBand;
        prevUpperBand = upperBand;
        prevSuperTrend = superTrend;
        prevDirection = direction;
      }}

      return {{ uptrend, downtrend, bullishShift, bearishShift, clusterIndex, assignedAtr }};
    }}

    function _rollingExtreme(values, length, mode = 'max') {{
      const out = [];
      const n = Math.max(1, Number(length || 1));
      for (let i = 0; i < values.length; i += 1) {{
        let extreme = null;
        const start = Math.max(0, i - n + 1);
        for (let j = start; j <= i; j += 1) {{
          const value = Number(values[j] || 0);
          if (!Number.isFinite(value) || value <= 0) continue;
          if (extreme === null) extreme = value;
          else if (mode === 'min') extreme = Math.min(extreme, value);
          else extreme = Math.max(extreme, value);
        }}
        out.push(extreme);
      }}
      return out;
    }}

    function _wmaAt(values, endIndex, length) {{
      const n = Math.max(1, Math.floor(Number(length || 1)));
      if (endIndex < n - 1) return null;
      let weighted = 0;
      let weightSum = 0;
      for (let offset = 0; offset < n; offset += 1) {{
        const value = Number(values[endIndex - offset] || 0);
        if (!Number.isFinite(value)) return null;
        const weight = n - offset;
        weighted += value * weight;
        weightSum += weight;
      }}
      return weightSum > 0 ? (weighted / weightSum) : null;
    }}

    function _hmaAt(values, endIndex, length) {{
      const n = Math.max(1, Math.floor(Number(length || 1)));
      if (endIndex < n - 1) return null;
      const half = Math.max(1, Math.floor(n / 2));
      const sqrtN = Math.max(1, Math.floor(Math.sqrt(n)));
      const diff = [];
      const diffStart = endIndex - sqrtN + 1;
      for (let i = diffStart; i <= endIndex; i += 1) {{
        const wmaHalf = _wmaAt(values, i, half);
        const wmaFull = _wmaAt(values, i, n);
        if (!Number.isFinite(Number(wmaHalf)) || !Number.isFinite(Number(wmaFull))) return null;
        diff.push((2 * Number(wmaHalf)) - Number(wmaFull));
      }}
      return _wmaAt(diff, diff.length - 1, sqrtN);
    }}

    function _adaptiveHma72Series(srcSeries, highSeries, lowSeries, buyVolumeSeries, sellVolumeSeries, params = {{}}) {{
      const src = Array.isArray(srcSeries) ? srcSeries.map((value) => Number(value || 0)) : [];
      const highs = Array.isArray(highSeries) ? highSeries.map((value) => Number(value || 0)) : [];
      const lows = Array.isArray(lowSeries) ? lowSeries.map((value) => Number(value || 0)) : [];
      const buyVolumes = Array.isArray(buyVolumeSeries) ? buyVolumeSeries.map((value) => Number(value || 0)) : [];
      const sellVolumes = Array.isArray(sellVolumeSeries) ? sellVolumeSeries.map((value) => Number(value || 0)) : [];
      const len = src.length;
      const charger = String(params.charger || 'volatility').toLowerCase();
      const minLength = Math.max(1, Number(params.min_length || 172));
      const maxLength = Math.max(minLength, Number(params.max_length || 233));
      const adaptPct = Math.max(0.00001, Number(params.adapt_pct || 0.03141));
      const flat = Math.max(1, Number(params.flat || 17));
      const showMinor = params.show_minor !== false;
      const minorMin = Math.max(1, Number(params.minor_min || 89));
      const minorMax = Math.max(minorMin, Number(params.minor_max || 121));
      const showZone = params.show_zone === true;
      const mult = Math.max(0.1, Number(params.mult || 2.7));
      const showSignals = params.show_signals !== false;

      const atr14 = _rma(_trueRangeSeries(highs, lows, src), 14);
      const atr46 = _rma(_trueRangeSeries(highs, lows, src), 46);
      const volumeSeries = src.map((_, idx) => Math.max(0, Number(buyVolumes[idx] || 0) + Number(sellVolumes[idx] || 0)));
      const rsiVol = _rsiSeries(volumeSeries, 14);
      const volumeOsc = src.map((_, idx) => _hmaAt(rsiVol, idx, 10));
      const atr40 = _rma(_trueRangeSeries(highs, lows, src), 40);
      const atr5 = _rma(_trueRangeSeries(highs, lows, src), 5);
      const highestHigh = _rollingExtreme(highs, 34, 'max');
      const lowestLow = _rollingExtreme(lows, 34, 'min');

      const dynamicHma = new Array(len).fill(null);
      const minorHma = new Array(len).fill(null);
      const dynamicState = new Array(len).fill('neutral');
      const minorState = new Array(len).fill('neutral');
      const buySignals = new Array(len).fill(null);
      const sellSignals = new Array(len).fill(null);
      const fastExitSignals = new Array(len).fill(null);
      const warningSignals = new Array(len).fill(null);
      const upperZone = new Array(len).fill(null);
      const lowerZone = new Array(len).fill(null);
      const topZone = new Array(len).fill(null);
      const bottomZone = new Array(len).fill(null);

      let dynamicLength = (minLength + maxLength) / 2;
      let minorLength = (minorMin + minorMax) / 2;
      let prevUpSig = false;
      let prevDnSig = false;
      let prevUpExit = false;
      let prevDnExit = false;
      let prevTopWarn = false;
      let prevBotWarn = false;

      const calcSlope = (maValue, idx) => {{
        if (idx < 2) return null;
        const current = Number(maValue || 0);
        const lag = Number(dynamicHma[idx - 2] || current);
        const srcNow = Number(src[idx] || 0);
        const hh = Number(highestHigh[idx] || 0);
        const ll = Number(lowestLow[idx] || 0);
        if (!Number.isFinite(current) || current <= 0 || !Number.isFinite(lag) || !Number.isFinite(srcNow) || srcNow <= 0 || !Number.isFinite(hh) || !Number.isFinite(ll) || hh <= ll) return null;
        const slopeRange = (25 / (hh - ll)) * ll;
        const dt = ((lag - current) / srcNow) * slopeRange;
        const c = Math.sqrt(1 + (dt * dt));
        const xAngle = Math.round((180 * Math.acos(1 / c)) / Math.PI);
        return dt > 0 ? -xAngle : xAngle;
      }};

      for (let i = 0; i < len; i += 1) {{
        const pluggedVol = Number(atr14[i] || 0) > Number(atr46[i] || 0);
        const pluggedVolume = Number(volumeOsc[i] || 0) > 49;
        const plugged = charger === 'volume' ? pluggedVolume : pluggedVol;
        dynamicLength = plugged ? Math.max(minLength, dynamicLength * (1 - adaptPct)) : Math.min(maxLength, dynamicLength * (1 + adaptPct));
        minorLength = plugged ? Math.max(minorMin, minorLength * (1 - adaptPct)) : Math.min(minorMax, minorLength * (1 + adaptPct));
        dynamicHma[i] = _hmaAt(src, i, Math.floor(dynamicLength));
        minorHma[i] = _hmaAt(src, i, Math.floor(minorLength));

        const slope = calcSlope(dynamicHma[i], i);
        const currentDynamic = Number(dynamicHma[i] || 0);
        const currentMinor = Number(minorHma[i] || 0);
        if (Number.isFinite(currentDynamic) && currentDynamic > 0) {{
          if (Number.isFinite(slope) && slope >= flat) dynamicState[i] = plugged ? 'bull-strong' : 'bull-soft';
          else if (Number.isFinite(slope) && slope <= -flat) dynamicState[i] = plugged ? 'bear-strong' : 'bear-soft';
          else dynamicState[i] = 'neutral';
        }}
        if (Number.isFinite(currentMinor) && currentMinor > 0) minorState[i] = dynamicState[i];

        const upSig = Number.isFinite(slope) && slope >= flat && plugged;
        const dnSig = Number.isFinite(slope) && slope <= -flat && plugged;
        const upExit = Number.isFinite(slope) && slope >= flat && !plugged && Number(src[i] || 0) < currentMinor;
        const dnExit = Number.isFinite(slope) && slope <= -flat && !plugged && Number(src[i] || 0) > currentMinor;
        const atrPos = 0.72 * Number(atr5[i] || 0);
        if (showSignals && upSig && !prevUpSig && Number.isFinite(currentDynamic) && Number.isFinite(atrPos)) buySignals[i] = currentDynamic - atrPos;
        if (showSignals && dnSig && !prevDnSig && Number.isFinite(currentDynamic) && Number.isFinite(atrPos)) sellSignals[i] = currentDynamic + atrPos;
        if (showSignals && (((upExit && !prevUpExit) || (dnExit && !prevDnExit))) && Number.isFinite(atrPos)) fastExitSignals[i] = upExit ? (currentMinor + atrPos) : (currentMinor - atrPos);

        const zoneAtr = Number(atr40[i] || 0);
        if (Number.isFinite(currentDynamic) && currentDynamic > 0 && Number.isFinite(zoneAtr) && zoneAtr > 0) {{
          upperZone[i] = currentDynamic + (mult * zoneAtr);
          lowerZone[i] = currentDynamic - (mult * zoneAtr);
          topZone[i] = currentDynamic + ((mult * 2) * zoneAtr);
          bottomZone[i] = currentDynamic - ((mult * 2) * zoneAtr);
          const topWarn = Number(highs[i] || 0) > Number(topZone[i] || 0);
          const botWarn = Number(lows[i] || 0) < Number(bottomZone[i] || 0);
          if (showSignals && ((topWarn && !prevTopWarn) || (botWarn && !prevBotWarn)) && Number.isFinite(atrPos)) warningSignals[i] = topWarn ? (Number(highs[i] || currentDynamic) + atrPos) : (Number(lows[i] || currentDynamic) - atrPos);
          prevTopWarn = topWarn;
          prevBotWarn = botWarn;
        }} else {{
          prevTopWarn = false;
          prevBotWarn = false;
        }}

        prevUpSig = upSig;
        prevDnSig = dnSig;
        prevUpExit = upExit;
        prevDnExit = dnExit;
      }}

      return {{ dynamicHma, minorHma, dynamicState, minorState, buySignals, sellSignals, fastExitSignals, warningSignals, upperZone, lowerZone, topZone, bottomZone, showMinor, showZone, showSignals }};
    }}

    function _traceSeriesToTvlitePoints(x, ys) {{
      const data = [];
      for (let i = 0; i < x.length; i += 1) {{
        const ts = Math.floor(new Date(x[i]).getTime() / 1000);
        const yv = Number(ys[i] || 0);
        if (Number.isFinite(ts) && ts > 0 && Number.isFinite(yv) && yv > 0) data.push({{ time: ts, value: yv }});
      }}
      return data;
    }}

    function _appendBollingerSeriesToTvlite(traces, x) {{
      if (!_tvlite.chart) return;
      const lowerTrace = traces.find((tr) => String(tr.name || '').toLowerCase().startsWith('bollinger lower'));
      const upperTrace = traces.find((tr) => String(tr.name || '').toLowerCase().startsWith('bollinger upper'));
      const basisTrace = traces.find((tr) => String(tr.name || '').toLowerCase().startsWith('bollinger basis'));
      const lowerData = _traceSeriesToTvlitePoints(x, lowerTrace?.y || []);
      const upperData = _traceSeriesToTvlitePoints(x, upperTrace?.y || []);
      const basisData = _traceSeriesToTvlitePoints(x, basisTrace?.y || []);

      if (upperData.length && typeof _tvlite.chart.addAreaSeries === 'function') {{
        const band = _trackTvliteIndicatorSeries(_tvlite.chart.addAreaSeries({{
          lineColor: String(upperTrace?.line?.color || '#7aa2ff'),
          lineWidth: 1,
          topColor: String(upperTrace?.fillcolor || 'rgba(122,162,255,0.12)'),
          bottomColor: 'rgba(122,162,255,0.03)',
          priceLineVisible: false,
          lastValueVisible: false,
        }}));
        band.setData(upperData);
      }}

      if (upperData.length) {{
        const upper = _trackTvliteIndicatorSeries(_tvlite.chart.addLineSeries({{
          color: String(upperTrace?.line?.color || '#7aa2ff'),
          lineWidth: Number(upperTrace?.line?.width || 1),
        }}));
        upper.setData(upperData);
      }}

      if (lowerData.length) {{
        const lower = _trackTvliteIndicatorSeries(_tvlite.chart.addLineSeries({{
          color: String(lowerTrace?.line?.color || '#7aa2ff'),
          lineWidth: Number(lowerTrace?.line?.width || 1),
        }}));
        lower.setData(lowerData);
      }}

      if (basisData.length) {{
        const basis = _trackTvliteIndicatorSeries(_tvlite.chart.addLineSeries({{
          color: String(basisTrace?.line?.color || '#9fb1d6'),
          lineWidth: Number(basisTrace?.line?.width || 1),
          lineStyle: 2,
        }}));
        basis.setData(basisData);
      }}
    }}

    function _appendAdaptiveSupertrendSeriesToTvlite(traces, x) {{
      if (!_tvlite.chart) return;
      const upTrace = traces.find((tr) => String(tr.name || '').toLowerCase().startsWith('adaptive st uptrend'));
      const downTrace = traces.find((tr) => String(tr.name || '').toLowerCase().startsWith('adaptive st downtrend'));
      const upData = _traceSeriesToTvlitePoints(x, upTrace?.y || []);
      const downData = _traceSeriesToTvlitePoints(x, downTrace?.y || []);
      if (upData.length) {{
        const upSeries = _trackTvliteIndicatorSeries(_tvlite.chart.addLineSeries({{ color: String(upTrace?.line?.color || '#00ffbb'), lineWidth: Number(upTrace?.line?.width || 2) }}));
        upSeries.setData(upData);
      }}
      if (downData.length) {{
        const downSeries = _trackTvliteIndicatorSeries(_tvlite.chart.addLineSeries({{ color: String(downTrace?.line?.color || '#ff1100'), lineWidth: Number(downTrace?.line?.width || 2) }}));
        downSeries.setData(downData);
      }}
    }}

    function _appendAdaptiveHmaSeriesToTvlite(traces, x) {{
      if (!_tvlite.chart) return;
      traces.forEach((tr) => {{
        const name = String(tr.name || '').toLowerCase();
        if (!name.startsWith('72s hma') && !name.startsWith('72s minor hma')) return;
        const data = _traceSeriesToTvlitePoints(x, tr.y || []);
        if (!data.length) return;
        const series = _trackTvliteIndicatorSeries(_tvlite.chart.addLineSeries({{
          color: String(tr?.line?.color || '#6fbf73'),
          lineWidth: Number(tr?.line?.width || 2),
        }}));
        series.setData(data);
      }});
    }}

    function _trackTvliteIndicatorSeries(series) {{
      if (!series) return series;
      if (!Array.isArray(_tvlite.indicatorSeries)) _tvlite.indicatorSeries = [];
      _tvlite.indicatorSeries.push(series);
      return series;
    }}

    function _clearTvliteIndicatorOverlays() {{
      if (Array.isArray(_tvlite.indicatorSeries) && _tvlite.chart && typeof _tvlite.chart.removeSeries === 'function') {{
        for (const series of _tvlite.indicatorSeries) {{
          try {{ _tvlite.chart.removeSeries(series); }} catch {{}}
        }}
      }}
      _tvlite.indicatorSeries = [];
    }}

    function _appendIndicatorSeriesToTvlite(traces, x) {{
      _clearTvliteIndicatorOverlays();
      if (!_tvlite.chart) return;
      traces.forEach((tr) => {{
        const nm = String(tr.name || '').toLowerCase();
        if (!nm.startsWith('sma ') && !nm.startsWith('ema ')) return;
        const extra = _trackTvliteIndicatorSeries(_tvlite.chart.addLineSeries({{
          color: String(tr?.line?.color || '#f7c948'),
          lineWidth: Number(tr?.line?.width || 2),
        }}));
        const d = _traceSeriesToTvlitePoints(x, tr.y || []);
        if (d.length) extra.setData(d);
      }});
      _appendBollingerSeriesToTvlite(traces, x);
      _appendAdaptiveSupertrendSeriesToTvlite(traces, x);
      _appendAdaptiveHmaSeriesToTvlite(traces, x);
    }}

    // Indicators that visually affect the main chart scale enough to warrant a fitContent call
    const _AUTOSCALE_KEYS = new Set(['BOLLINGER','KELTNER','DONCHIAN','ILLIQ_168','ROLL_EDGE_72',
      'CV_REGIME_168','VWMA','ADAPTIVE_HMA_72S','ADAPTIVE_SUPERTREND','PATCH_NOTE']);

    function _fitTvliteChart() {{
      try {{
        if (_tvlite.chart) {{
          // Re-enable autoScale on the price axis so it snaps to new data extents
          _tvlite.chart.priceScale('right').applyOptions({{ autoScale: true }});
          _tvlite.chart.timeScale().fitContent();
        }}
        if (_tvlite.rsiChart) _tvlite.rsiChart.timeScale().fitContent();
      }} catch {{}}
    }}

    function _rerenderTvliteIndicatorOverlaysOnly(key = '') {{
      if (_chartEngine !== 'tvlite' || !_tvlite.chart) return false;
      const x = _chartSeriesCache.x || [];
      const mid = _chartSeriesCache.mid || [];
      if (!x.length || !mid.length) return false;
      const traces = [];
      _appendIndicatorTraces(traces, x, mid);
      _appendIndicatorSeriesToTvlite(traces, x);
      const rsiTrace = traces.find((trace) => String(trace?.name || '').toLowerCase().startsWith('rsi '));
      if (!_renderTvliteRsiPaneFromTrace(rsiTrace, x)) return false;
      // Auto-fit when toggling indicators that significantly change the visible price range
      const toggledKey = String(key || '').toUpperCase();
      if (!toggledKey || _AUTOSCALE_KEYS.has(toggledKey)) _fitTvliteChart();
      return true;
    }}

    function _appendIndicatorTraces(traces, x, midSeries) {{
      _ensureDefaultIndicators();
      const highSeries = _chartSeriesCache.high || [];
      const lowSeries = _chartSeriesCache.low || [];
      for (const ind of _layoutState.indicators) {{
        if (!ind || !ind.enabled) continue;
        const key = String(ind.key || '').toUpperCase();
        // Legacy contract marker: if (key === 'SMA')
        if (key === 'SMA' || key === 'SMA2') {{
          const len = Number((ind.params || {{}}).length || 20);
          const offset = Number((ind.params || {{}}).offset || 0);
          const smoothing = String((ind.params || {{}}).smoothing || 'none');
          const src = _getIndicatorSourceSeries(ind.source || 'close');
          const raw = _movingAverage(src, len);
          const smoothed = _applySmoothing(raw, smoothing, len);
          const shifted = _applyOffset(smoothed, offset);
          const label = smoothing !== 'none' ? `SMA ${{len}} (${{smoothing.toUpperCase()}})` : `SMA ${{len}}`;
          const _lineW = Number((ind.style || {{}}).width || 2);
          // Dual-color: rising=red (uptrend), falling=green (downtrend); crossover point included in both for clean join
          const _risingY = shifted.map((v, i) => {{
            if (v === null) return null;
            if (i === 0) return v;
            const prev = shifted[i - 1];
            if (prev === null) return v;
            const s = v - prev;
            const ps = i > 1 && shifted[i - 2] !== null ? shifted[i - 1] - shifted[i - 2] : s;
            return (s >= 0 || (s < 0 && ps >= 0)) ? v : null;
          }});
          const _fallingY = shifted.map((v, i) => {{
            if (v === null) return null;
            if (i === 0) return v;
            const prev = shifted[i - 1];
            if (prev === null) return v;
            const s = v - prev;
            const ps = i > 1 && shifted[i - 2] !== null ? shifted[i - 1] - shifted[i - 2] : s;
            return (s < 0 || (s >= 0 && ps < 0)) ? v : null;
          }});
          const _smaRC = (ind.style || {{}}).color || '#ff5c7a';
          const _smaFC = (ind.style || {{}}).fallingColor || '#24d17e';
          traces.push({{ x, y: _risingY, mode: 'lines', connectgaps: false, name: `${{label}} ↑`, line: {{ color: _smaRC, width: _lineW, shape: 'spline' }} }});
          traces.push({{ x, y: _fallingY, mode: 'lines', connectgaps: false, name: `${{label}} ↓`, line: {{ color: _smaFC, width: _lineW, shape: 'spline' }} }});
        }} else if (key === 'EMA') {{
          const len = Number((ind.params || {{}}).length || 21);
          const offset = Number((ind.params || {{}}).offset || 0);
          const smoothing = String((ind.params || {{}}).smoothing || 'none');
          const src = _getIndicatorSourceSeries(ind.source || 'close');
          const raw = _exponentialMovingAverage(src, len);
          const smoothed = _applySmoothing(raw, smoothing, len);
          const shifted = _applyOffset(smoothed, offset);
          const label = smoothing !== 'none' ? `EMA ${{len}} (${{smoothing.toUpperCase()}})` : `EMA ${{len}}`;
          traces.push({{ x, y: shifted, mode: 'lines', connectgaps: true, name: label, line: {{ color: (ind.style || {{}}).color || '#ff8f4d', width: Number((ind.style || {{}}).width || 2) }} }});
        }} else if (key === 'BOLLINGER') {{
          const len = Number((ind.params || {{}}).length || 20);
          const mult = Number((ind.params || {{}}).mult || 2);
          const src = _getIndicatorSourceSeries(ind.source || 'close');
          const bb = _bollingerBands(src, len, mult);
          const style = ind.style || {{}};
          const bandColor = style.color || '#7aa2ff';
          const basisColor = style.basisColor || '#9fb1d6';
          const width = Number(style.width || 1);
          const fillOpacity = Number(style.fillOpacity || 12);
          traces.push({{
            x,
            y: bb.upper,
            mode: 'lines',
            connectgaps: false,
            name: `Bollinger Upper ${{len}}`,
            line: {{ color: bandColor, width }},
            fill: 'tonexty',
            fillcolor: `rgba(122,162,255,${{Math.max(0.02, Math.min(0.35, fillOpacity / 100)).toFixed(3)}})`,
          }});
          traces.push({{ x, y: bb.lower, mode: 'lines', connectgaps: false, name: `Bollinger Lower ${{len}}`, line: {{ color: bandColor, width }} }});
          traces.push({{ x, y: bb.basis, mode: 'lines', connectgaps: false, name: `Bollinger Basis ${{len}}`, line: {{ color: basisColor, width, dash: 'dot' }} }});
        }} else if (key === 'RSI') {{
          const len = Number((ind.params || {{}}).length || 14);
          const src = _getIndicatorSourceSeries(ind.source || 'close');
          traces.push({{ x, y: _rsiSeries(src, len), mode: 'lines', connectgaps: false, name: `RSI ${{len}}`, yaxis: 'y4', line: {{ color: (ind.style || {{}}).color || '#c792ea', width: Number((ind.style || {{}}).width || 2) }} }});
        }} else if (key === 'ADAPTIVE_SUPERTREND') {{
          const ast = _adaptiveSupertrendSeries(highSeries, lowSeries, midSeries, ind.params || {{}});
          const bullColor = (ind.style || {{}}).color || '#00ffbb';
          const bearColor = '#ff1100';
          const lineWidth = Number((ind.style || {{}}).width || 2);
          traces.push({{ x, y: ast.uptrend, mode: 'lines', connectgaps: false, name: 'Adaptive ST Uptrend', line: {{ color: bullColor, width: lineWidth }} }});
          traces.push({{ x, y: ast.downtrend, mode: 'lines', connectgaps: false, name: 'Adaptive ST Downtrend', line: {{ color: bearColor, width: lineWidth }} }});
          traces.push({{ x, y: ast.bullishShift, mode: 'markers', name: 'Adaptive ST Bullish Shift', marker: {{ symbol: 'triangle-down', color: bullColor, size: 8 }}, hoverinfo: 'skip' }});
          traces.push({{ x, y: ast.bearishShift, mode: 'markers', name: 'Adaptive ST Bearish Shift', marker: {{ symbol: 'triangle-up', color: bearColor, size: 8 }}, hoverinfo: 'skip' }});
        }} else if (key === 'ADAPTIVE_HMA_72S') {{
          const hma = _adaptiveHma72Series(midSeries, highSeries, lowSeries, _chartSeriesCache.buyVolume || [], _chartSeriesCache.sellVolume || [], ind.params || {{}});
          const palette = {{
            'bull-strong': (ind.style || {{}}).color || '#6fbf73',
            'bull-soft': (ind.style || {{}}).minorColor || '#c0f5ae',
            'bear-strong': (ind.style || {{}}).bearColor || '#eb4d5c',
            'bear-soft': (ind.style || {{}}).bearMinorColor || '#f2b1d4',
            'neutral': (ind.style || {{}}).neutralColor || '#f2d15f',
          }};
          const addStateTrace = (prefix, values, states, width) => {{
            Object.keys(palette).forEach((stateKey) => {{
              traces.push({{ x, y: values.map((value, idx) => states[idx] === stateKey ? value : null), mode: 'lines', connectgaps: false, name: `${{prefix}} ${{stateKey}}`, line: {{ color: palette[stateKey], width }} }});
            }});
          }};
          addStateTrace('72s HMA', hma.dynamicHma, hma.dynamicState, Number((ind.style || {{}}).width || 3));
          if (hma.showMinor) addStateTrace('72s Minor HMA', hma.minorHma, hma.minorState, 1);
          if (hma.showZone) {{
            traces.push({{ x, y: hma.upperZone, mode: 'lines', connectgaps: false, name: '72s HMA Zone Upper', line: {{ color: '#6fbf73', width: 1 }} }});
            traces.push({{ x, y: hma.lowerZone, mode: 'lines', connectgaps: false, name: '72s HMA Zone Lower', line: {{ color: '#eb4d5c', width: 1 }} }});
            traces.push({{ x, y: hma.topZone, mode: 'lines', connectgaps: false, name: '72s HMA Zone Top', line: {{ color: '#8d8f97', width: 1 }} }});
            traces.push({{ x, y: hma.bottomZone, mode: 'lines', connectgaps: false, name: '72s HMA Zone Bottom', line: {{ color: '#8d8f97', width: 1 }} }});
          }}
          if (hma.showSignals) {{
            traces.push({{ x, y: hma.buySignals, mode: 'markers', name: '72s HMA Buy', marker: {{ symbol: 'triangle-up', color: '#6fbf73', size: 7 }}, hoverinfo: 'skip' }});
            traces.push({{ x, y: hma.sellSignals, mode: 'markers', name: '72s HMA Sell', marker: {{ symbol: 'triangle-down', color: '#eb4d5c', size: 7 }}, hoverinfo: 'skip' }});
            traces.push({{ x, y: hma.fastExitSignals, mode: 'markers', name: '72s HMA Exit', marker: {{ symbol: 'x', color: '#f2d15f', size: 7 }}, hoverinfo: 'skip' }});
            traces.push({{ x, y: hma.warningSignals, mode: 'markers', name: '72s HMA Warning', marker: {{ symbol: 'diamond', color: '#ff9f43', size: 6 }}, hoverinfo: 'skip' }});
          }}
        }} else if (key === 'ILLIQ_168') {{
          const illiq = _amihudIlliqSeries(midSeries, lowSeries, highSeries, _chartSeriesCache.buyVolume || [], _chartSeriesCache.sellVolume || [], ind.params || {{}});
          traces.push({{ x, y: illiq.illiq, mode: 'lines', connectgaps: false, name: 'ILLIQ 168', yaxis: 'y5', line: {{ color: (ind.style || {{}}).color || '#4da3ff', width: Number((ind.style || {{}}).width || 2) }} }});
          traces.push({{ x, y: illiq.thresholdLine, mode: 'lines', connectgaps: false, name: 'ILLIQ Threshold', yaxis: 'y5', line: {{ color: '#9fb1d6', width: 1, dash: 'dot' }} }});
          traces.push({{ x, y: illiq.hotMarkers, mode: 'markers', name: 'ILLIQ Top Quartile', marker: {{ symbol: 'diamond', color: (ind.style || {{}}).color || '#4da3ff', size: 7 }}, hoverinfo: 'skip' }});
        }} else if (key === 'ROLL_EDGE_72') {{
          const roll = _rollSpreadEstimatorSeries(highSeries, lowSeries, ind.params || {{}});
          traces.push({{ x, y: roll.ratio, mode: 'lines', connectgaps: false, name: 'Roll Ratio 72', yaxis: 'y5', line: {{ color: (ind.style || {{}}).color || '#ff9f43', width: Number((ind.style || {{}}).width || 2) }} }});
          traces.push({{ x, y: roll.minRatioLine, mode: 'lines', connectgaps: false, name: 'Roll Ratio Min', yaxis: 'y5', line: {{ color: '#ffd27f', width: 1, dash: 'dot' }} }});
          traces.push({{ x, y: roll.passMarkers, mode: 'markers', name: 'Roll Edge Pass', marker: {{ symbol: 'circle', color: (ind.style || {{}}).color || '#ff9f43', size: 7 }}, hoverinfo: 'skip' }});
        }} else if (key === 'VWMA') {{
          const len = Number((ind.params || {{}}).length || 20);
          const offset = Number((ind.params || {{}}).offset || 0);
          const vol = (_chartSeriesCache.buyVolume || []).map((v, i) =>
            Math.max(0, Number(v || 0)) + Math.max(0, Number((_chartSeriesCache.sellVolume || [])[i] || 0)));
          const src = _getIndicatorSourceSeries(ind.source || 'close');
          const shifted = _applyOffset(_vwmaSeries(src, vol, len), offset);
          traces.push({{ x, y: shifted, mode: 'lines', connectgaps: true, name: `VWMA ${{len}}`, line: {{ color: (ind.style || {{}}).color || '#00d4ff', width: Number((ind.style || {{}}).width || 2) }} }});
        }} else if (key === 'ATR') {{
          const len = Number((ind.params || {{}}).length || 14);
          const atrArr = _atrSeries(highSeries, lowSeries, midSeries, len);
          const atrPct = midSeries.map((v, i) => v > 0 && atrArr[i] !== null ? (atrArr[i] / v) * 100 : null);
          traces.push({{ x, y: atrPct, mode: 'lines', connectgaps: true, name: `ATR% ${{len}}`, yaxis: 'y4', line: {{ color: (ind.style || {{}}).color || '#f7c948', width: Number((ind.style || {{}}).width || 2) }} }});
        }} else if (key === 'MACD') {{
          const fast = Number((ind.params || {{}}).fast || 12);
          const slow = Number((ind.params || {{}}).slow || 26);
          const signalLen = Number((ind.params || {{}}).signal || 9);
          const src = _getIndicatorSourceSeries(ind.source || 'close');
          const m = _macdSeries(src, fast, slow, signalLen);
          const stCl = (ind.style || {{}});
          traces.push({{ x, y: m.macd, mode: 'lines', connectgaps: true, name: `MACD ${{fast}}/${{slow}}`, yaxis: 'y4', line: {{ color: stCl.color || '#4da3ff', width: Number(stCl.width || 2) }} }});
          traces.push({{ x, y: m.signal, mode: 'lines', connectgaps: true, name: `MACD Signal ${{signalLen}}`, yaxis: 'y4', line: {{ color: stCl.signalColor || '#ff9f43', width: 1, dash: 'dot' }} }});
          traces.push({{ x, y: m.hist, type: 'bar', name: 'MACD Hist', yaxis: 'y4', marker: {{ color: (m.hist || []).map((v) => (v !== null && v >= 0) ? 'rgba(36,209,126,0.7)' : 'rgba(255,92,122,0.7)') }} }});
        }} else if (key === 'KELTNER') {{
          const len = Number((ind.params || {{}}).length || 20);
          const mult = Number((ind.params || {{}}).mult || 2);
          const src = _getIndicatorSourceSeries(ind.source || 'close');
          const kc = _keltnerChannels(src, highSeries, lowSeries, len, mult);
          const fillPct = Math.max(0, Math.min(100, Number((ind.style || {{}}).fillOpacity ?? 10)));
          const fillAlpha = (fillPct / 100).toFixed(2);
          const uc = (ind.style || {{}}).color || '#ff9f43';
          const lc = (ind.style || {{}}).lowerColor || '#ff9f43';
          traces.push({{ x, y: kc.lower, mode: 'lines', connectgaps: true, name: `Keltner Lower ${{len}}`, line: {{ color: lc, width: Number((ind.style || {{}}).width || 1) }} }});
          traces.push({{ x, y: kc.upper, mode: 'lines', connectgaps: true, name: `Keltner Upper ${{len}}`, fill: 'tonexty', fillcolor: `rgba(${{parseInt(uc.slice(1,3),16)}},${{parseInt(uc.slice(3,5),16)}},${{parseInt(uc.slice(5,7),16)}},${{fillAlpha}})`, line: {{ color: uc, width: Number((ind.style || {{}}).width || 1) }} }});
          traces.push({{ x, y: kc.basis, mode: 'lines', connectgaps: true, name: `Keltner Basis ${{len}}`, line: {{ color: (ind.style || {{}}).basisColor || '#9fb1d6', width: 1, dash: 'dot' }} }});
        }} else if (key === 'STOCHRSI') {{
          const p = ind.params || {{}};
          const src = _getIndicatorSourceSeries(ind.source || 'close');
          const sr = _stochRsiSeries(src, p.rsi_length || 14, p.stoch_length || 14, p.k_smooth || 3, p.d_smooth || 3);
          const stCl = (ind.style || {{}});
          traces.push({{ x, y: sr.k, mode: 'lines', connectgaps: true, name: `StochRSI K`, yaxis: 'y4', line: {{ color: stCl.color || '#4da3ff', width: Number(stCl.width || 2) }} }});
          traces.push({{ x, y: sr.d, mode: 'lines', connectgaps: true, name: `StochRSI D`, yaxis: 'y4', line: {{ color: stCl.dColor || '#ff8f4d', width: 1, dash: 'dot' }} }});
        }} else if (key === 'DONCHIAN') {{
          const len = Number((ind.params || {{}}).length || 20);
          const dc = _donchianChannels(highSeries, lowSeries, len);
          const fillPct = Math.max(0, Math.min(100, Number((ind.style || {{}}).fillOpacity ?? 8)));
          const fillAlpha = (fillPct / 100).toFixed(2);
          const dcRC = (ind.style || {{}}).risingColor || '#ff5c7a';
          const dcFC = (ind.style || {{}}).fallingColor || '#24d17e';
          const dcMid = (ind.style || {{}}).midColor || '#9fb1d6';
          const dcW = Number((ind.style || {{}}).width || 1);
          const _dcRgb = (h) => {{ const c = (h || '#888').replace('#', ''); return `${{parseInt(c.slice(0,2),16)}},${{parseInt(c.slice(2,4),16)}},${{parseInt(c.slice(4,6),16)}}`; }};
          traces.push({{ x, y: dc.lower, mode: 'lines', connectgaps: true, name: 'DC BgLow', showlegend: false, hoverinfo: 'skip', line: {{ color: 'rgba(0,0,0,0)', width: 0 }} }});
          traces.push({{ x, y: dc.upper, mode: 'lines', connectgaps: true, name: `Donchian ${{len}}`, fill: 'tonexty', fillcolor: `rgba(${{_dcRgb(dcRC)}},${{fillAlpha}})`, showlegend: false, hoverinfo: 'skip', line: {{ color: 'rgba(0,0,0,0)', width: 0 }} }});
          const _dcSplit = (arr) => {{
            const r = arr.map((v, i) => {{
              if (v === null) return null; if (i === 0) return v;
              const p = arr[i-1]; if (p === null) return v;
              const s = v - p; const ps = i > 1 && arr[i-2] !== null ? arr[i-1] - arr[i-2] : s;
              return (s >= 0 || (s < 0 && ps >= 0)) ? v : null;
            }});
            const f = arr.map((v, i) => {{
              if (v === null) return null; if (i === 0) return v;
              const p = arr[i-1]; if (p === null) return v;
              const s = v - p; const ps = i > 1 && arr[i-2] !== null ? arr[i-1] - arr[i-2] : s;
              return (s < 0 || (s >= 0 && ps < 0)) ? v : null;
            }});
            return {{ r, f }};
          }};
          const dcU = _dcSplit(dc.upper); const dcL = _dcSplit(dc.lower);
          traces.push({{ x, y: dcU.r, mode: 'lines', connectgaps: false, name: `DC Upper ${{len}} ↑`, line: {{ color: dcRC, width: dcW, shape: 'spline' }} }});
          traces.push({{ x, y: dcU.f, mode: 'lines', connectgaps: false, name: `DC Upper ${{len}} ↓`, line: {{ color: dcFC, width: dcW, shape: 'spline' }} }});
          traces.push({{ x, y: dcL.r, mode: 'lines', connectgaps: false, name: `DC Lower ${{len}} ↑`, line: {{ color: dcRC, width: dcW, shape: 'spline' }} }});
          traces.push({{ x, y: dcL.f, mode: 'lines', connectgaps: false, name: `DC Lower ${{len}} ↓`, line: {{ color: dcFC, width: dcW, shape: 'spline' }} }});
          traces.push({{ x, y: dc.mid, mode: 'lines', connectgaps: true, name: `DC Mid ${{len}}`, line: {{ color: dcMid, width: 1, dash: 'dash' }} }});
        }} else if (key === 'CCI') {{
          const len = Number((ind.params || {{}}).length || 20);
          const upper = Number((ind.params || {{}}).upper_band || 100);
          const lower = Number((ind.params || {{}}).lower_band ?? -100);
          const src = _getIndicatorSourceSeries(ind.source || 'close');
          const cciArr = _cciSeries(src, len);
          const stCl = (ind.style || {{}});
          traces.push({{ x, y: cciArr, mode: 'lines', connectgaps: true, name: `CCI ${{len}}`, yaxis: 'y4', line: {{ color: stCl.color || '#c792ea', width: Number(stCl.width || 2) }} }});
          traces.push({{ x, y: x.map(() => upper), mode: 'lines', connectgaps: false, name: `CCI +${{upper}}`, yaxis: 'y4', line: {{ color: '#ff9f43', width: 1, dash: 'dash' }}, hoverinfo: 'skip' }});
          traces.push({{ x, y: x.map(() => lower), mode: 'lines', connectgaps: false, name: `CCI ${{lower}}`, yaxis: 'y4', line: {{ color: '#24d17e', width: 1, dash: 'dash' }}, hoverinfo: 'skip' }});
          traces.push({{ x, y: x.map(() => 0), mode: 'lines', connectgaps: false, name: 'CCI Zero', yaxis: 'y4', line: {{ color: '#9fb1d6', width: 1, dash: 'dot' }}, hoverinfo: 'skip' }});
        }} else if (key === 'FOUR_H_CYCLE') {{
          const len = Number((ind.params || {{}}).length || 16);
          const vol = (_chartSeriesCache.buyVolume || []).map((v, i) =>
            Math.max(0, Number(v || 0)) + Math.max(0, Number((_chartSeriesCache.sellVolume || [])[i] || 0)));
          const osc = _fourHCycleOscillator(vol, len);
          traces.push({{ x, y: osc, mode: 'lines', connectgaps: true, name: '4h Cycle Osc', yaxis: 'y4', line: {{ color: (ind.style || {{}}).color || '#00ffbb', width: Number((ind.style || {{}}).width || 2) }} }});
          traces.push({{ x, y: x.map(() => 0), mode: 'lines', connectgaps: false, name: '4h Cycle Zero', yaxis: 'y4', line: {{ color: '#9fb1d6', width: 1, dash: 'dot' }}, hoverinfo: 'skip' }});
        }} else if (key === 'CV_REGIME_168') {{
          const cv = _cvRegimeSeries(midSeries, lowSeries, highSeries, ind.params || {{}});
          traces.push({{ x, y: cv.cv, mode: 'lines', connectgaps: false, name: 'CV 168', yaxis: 'y5', line: {{ color: (ind.style || {{}}).color || '#24d17e', width: Number((ind.style || {{}}).width || 2) }} }});
          traces.push({{ x, y: cv.cvMinLine, mode: 'lines', connectgaps: false, name: 'CV Min Gate', yaxis: 'y5', line: {{ color: '#9fb1d6', width: 1, dash: 'dot' }} }});
          traces.push({{ x, y: cv.cvMaxLine, mode: 'lines', connectgaps: false, name: 'CV Max Gate', yaxis: 'y5', line: {{ color: '#ff5c7a', width: 1, dash: 'dot' }} }});
          traces.push({{ x, y: cv.meanRevertMarkers, mode: 'markers', name: 'CV Mean-Revert', marker: {{ symbol: 'square', color: (ind.style || {{}}).color || '#24d17e', size: 7 }}, hoverinfo: 'skip' }});
          traces.push({{ x, y: cv.stableMarkers, mode: 'markers', name: 'CV Too Stable', marker: {{ symbol: 'circle-open', color: '#9fb1d6', size: 7 }}, hoverinfo: 'skip' }});
          traces.push({{ x, y: cv.volatileMarkers, mode: 'markers', name: 'CV Too Volatile', marker: {{ symbol: 'x', color: '#ff5c7a', size: 7 }}, hoverinfo: 'skip' }});
        }}
      }}
    }}

    function _baseChartTracesFromCache() {{
      const x = _chartSeriesCache.x || [];
      const lowSeries = _chartSeriesCache.low || [];
      const highSeries = _chartSeriesCache.high || [];
      const spreadSeries = _chartSeriesCache.spread || [];
      const buySeries = _chartSeriesCache.buyVolume || [];
      const sellSeries = _chartSeriesCache.sellVolume || [];
      const traces = [];

      if (String(_layoutState.priceViewMode || 'split') === 'weighted') {{
        traces.push({{
          x,
          y: _chartSeriesCache.mid || [],
          mode: 'lines',
          connectgaps: true,
          name: 'Weighted Average Price',
          line: {{ color: '#4da3ff', width: 2.2, shape: 'linear' }},
          opacity: 1,
        }});
      }} else {{
        if (_layoutState.showSellLine !== false) traces.push({{ x, y: lowSeries, mode: 'lines', connectgaps: true, name: 'Insta-Sell / Low', line: {{ color: '{chart_colours.BUY}', width: 1.8, shape: 'linear' }}, opacity: 1 }});
        if (_layoutState.showBuyLine !== false) traces.push({{ x, y: highSeries, mode: 'lines', connectgaps: true, name: 'Insta-Buy / High', line: {{ color: '{chart_colours.SELL}', width: 1.8, shape: 'linear' }}, opacity: 1 }});
      }}

      // Live mid-price line (midpoint between current insta-buy and insta-sell).
      // Spans full chart width by filling the entire x-axis at a constant y value.
      const liveMidValue = _currentLiveMid();
      if (liveMidValue > 0 && x.length) {{
        traces.push({{
          x,
          y: x.map(() => liveMidValue),
          mode: 'lines',
          connectgaps: true,
          name: `Live Mid (${{Math.round(liveMidValue).toLocaleString()}} gp)`,
          line: {{ color: '{chart_colours.LIVE}', width: 1.4, dash: 'dash', shape: 'linear' }},
          hoverinfo: 'name',
          opacity: 0.9,
        }});
      }}

      if (_layoutState.showSpread) {{
        traces.push({{ x, y: spreadSeries, mode: 'lines', connectgaps: true, name: 'Spread', yaxis: 'y2', line: {{ color: '#4da3ff', width: 1.2, shape: 'linear' }}, opacity: 1 }});
      }}

      const buyColors = buySeries.map((value, index) => {{
        const prev = index > 0 ? Number(buySeries[index - 1] || 0) : Number(value || 0);
        return Number(value || 0) > prev ? '#4da3ff' : '#ff9f43';
      }});
      const sellColors = sellSeries.map((value, index) => {{
        const prev = index > 0 ? Number(sellSeries[index - 1] || 0) : Number(value || 0);
        return Number(value || 0) < prev ? '#4da3ff' : '#ff9f43';
      }});

      if (String(_layoutState.volumeMode || 'split') === 'split') {{
        traces.push({{ x, y: buySeries, type: 'bar', name: 'Buy Volume', yaxis: 'y3', marker: {{ color: buyColors, opacity: 0.55 }} }});
        traces.push({{ x, y: sellSeries.map((value) => -Math.max(0, Number(value || 0))), type: 'bar', name: 'Sell Volume', yaxis: 'y3', marker: {{ color: sellColors, opacity: 0.55 }} }});
      }} else {{
        const totals = buySeries.map((value, index) => Number(value || 0) + Number(sellSeries[index] || 0));
        const totalColors = totals.map((value, index) => {{
          const prev = index > 0 ? Number(totals[index - 1] || 0) : Number(value || 0);
          return Number(value || 0) > prev ? '#4da3ff' : '#ff9f43';
        }});
        traces.push({{ x, y: totals, type: 'bar', name: 'Total Volume', yaxis: 'y3', marker: {{ color: totalColors, opacity: 0.55 }} }});
      }}

      return traces;
    }}

    function _computeVwapFromAnchor(anchorTimeSec) {{
      const x = _chartSeriesCache.x || [];
      const mid = _chartSeriesCache.mid || [];
      const buyVol = _chartSeriesCache.buyVolume || [];
      const sellVol = _chartSeriesCache.sellVolume || [];
      const out = new Array(mid.length).fill(null);
      let pv = 0;
      let vv = 0;
      for (let i = 0; i < x.length; i += 1) {{
        const ts = Math.floor(new Date(x[i]).getTime() / 1000);
        if (!Number.isFinite(ts) || ts < Number(anchorTimeSec || 0)) continue;
        const m = Number(mid[i] || 0);
        if (!(m > 0)) continue;
        const v = Math.max(1, Number(buyVol[i] || 0) + Number(sellVol[i] || 0));
        pv += m * v;
        vv += v;
        if (vv > 0) out[i] = pv / vv;
      }}
      return out;
    }}

    function _buildCurrentChartPayloadFromCache() {{
      const x = _chartSeriesCache.x || [];
      const mid = _chartSeriesCache.mid || [];
      const traces = _baseChartTracesFromCache();
      if (_pairOverlay.enabled && Array.isArray(_pairOverlay.mid) && _pairOverlay.mid.length) {{
        traces.push({{
          x: _pairOverlay.x,
          y: _pairOverlay.mid,
          mode: 'lines',
          name: `Pair Overlay: ${{String(_pairOverlay.itemName || _pairOverlay.itemId || '')}}`,
          yaxis: 'y6',
          line: {{ color: '#ffb84d', width: 1.5, dash: 'dot' }},
          opacity: 0.95,
        }});
      }}
      (_layoutState.drawings || []).forEach((d) => {{
        if (!d || d.visible === false || String(d.type || '') !== 'vwap-anchor') return;
        const p0 = Array.isArray(d.points) ? d.points[0] : null;
        if (!p0 || !Number.isFinite(Number(p0.time || 0))) return;
        const y = _computeVwapFromAnchor(Number(p0.time || 0));
        if (!Array.isArray(y) || !y.some((v) => Number.isFinite(Number(v)))) return;
        traces.push({{
          x,
          y,
          mode: 'lines',
          connectgaps: false,
          name: String(d.style?.label || `VWAP ${{String(d.id || '').slice(0, 6)}}`),
          line: {{ color: String(d.style?.color || '#ffb84d'), width: Number(d.style?.width || 2), dash: String(d.style?.dash || 'dash') }},
        }});
      }});
      const indicatorTraceStart = traces.length;
      _appendIndicatorTraces(traces, x, mid);
      const indicatorOpacity = Math.max(0.2, Math.min(1, Number(_layoutState.indicatorOpacity || 0.8)));
      for (let i = indicatorTraceStart; i < traces.length; i += 1) {{
        traces[i].opacity = indicatorOpacity;
        if (traces[i].marker && !Object.prototype.hasOwnProperty.call(traces[i].marker, 'opacity')) traces[i].marker.opacity = indicatorOpacity;
      }}
      const hasRsi = traces.some((trace) => String(trace?.name || '').toLowerCase().startsWith('rsi '));
      const hasMicro = traces.some((trace) => String(trace?.yaxis || '') === 'y5');
      let priceDomain = [0.34, 1];
      let volumeDomain = [0, 0.25];
      let microDomain = [0, 0];
      let rsiDomain = [0, 0];
      if (hasRsi && hasMicro) {{
        priceDomain = [0.58, 1];
        volumeDomain = [0.32, 0.52];
        microDomain = [0.16, 0.28];
        rsiDomain = [0, 0.12];
      }} else if (hasRsi) {{
        priceDomain = [0.46, 1];
        volumeDomain = [0.22, 0.39];
        rsiDomain = [0, 0.15];
      }} else if (hasMicro) {{
        priceDomain = [0.46, 1];
        volumeDomain = [0.20, 0.39];
        microDomain = [0, 0.14];
      }}
      const activeTitle = String((_layoutState.chartTitle || ITEM_NAME) || ITEM_NAME).trim() || ITEM_NAME;
      const _y4Traces = traces.filter((t) => String(t?.yaxis || '') === 'y4');
      const _y4OnlyRsi = _y4Traces.length > 0 && _y4Traces.every((t) => {{
        const n = String(t.name || '').toLowerCase();
        return n.startsWith('rsi ') || n.startsWith('stochrsi');
      }});
      const layout = {{
        title: `${{activeTitle}} • ${{String(_layoutState.activeTimeframeLabel || _currentTs || '1h')}}`,
        paper_bgcolor: '#171a21',
        plot_bgcolor: '#171a21',
        font: {{ color: '#e6ecff', family: 'Segoe UI, sans-serif' }},
        hovermode: 'x unified',
        margin: {{ t: 42, r: 60, b: 36, l: 28 }},
        xaxis: {{ domain: [0, 1], anchor: 'y', gridcolor: '#2a3244' }},
        yaxis: {{ title: 'Price (GP)', domain: priceDomain, gridcolor: '#2a3244', side: 'right', fixedrange: false }},
        yaxis2: {{ title: 'Spread', overlaying: 'y', side: 'right', gridcolor: '#2a3244' }},
        yaxis3: {{ title: 'Volume (+Buy / -Sell)', domain: volumeDomain, gridcolor: '#2a3244', zeroline: true, zerolinecolor: '#2a3244' }},
        yaxis4: {{ title: 'Oscillator', domain: rsiDomain, ...(_y4OnlyRsi ? {{ range: [0, 100] }} : {{ autorange: true }}), gridcolor: '#2a3244' }},
        yaxis5: {{ title: 'Microstructure', domain: microDomain, gridcolor: '#2a3244' }},
        yaxis6: {{ title: 'Pair Mid', overlaying: 'y', side: 'right', showgrid: false, zeroline: false }},
        barmode: String(_layoutState.volumeMode || 'split') === 'split' ? 'relative' : 'overlay',
        dragmode: 'zoom',
        legend: {{ orientation: 'h', x: 0, y: 1.08 }},
      }};
      return {{ traces, layout, hasRsi, hasMicro }};
    }}

    function _rolloverPerfWindow(nowTs) {{
      const p = _drawManager.perf || {{}};
      p.snapshotDragEvents = Number(p.dragEvents || 0);
      p.snapshotFrameRenders = Number(p.frameRenders || 0);
      p.snapshotQueuedSkips = Number(p.queuedSkips || 0);
      p.snapshotTs = Number(nowTs || Date.now());
      p.dragEvents = 0;
      p.frameRenders = 0;
      p.queuedSkips = 0;
    }}

    function _bumpDrawPerf(kind, delta = 1) {{
      const p = _drawManager.perf || {{}};
      const d = Number(delta || 0);
      if (!Number.isFinite(d) || d === 0) return;
      const nowTs = Date.now();
      const lastTs = Number(p.lastEventTs || 0);
      const idleMs = Number(p.idleRolloverMs || 2500);
      if (lastTs > 0 && (nowTs - lastTs) > idleMs) {{
        _rolloverPerfWindow(nowTs);
      }}
      p.lastEventTs = nowTs;

      if (kind === 'dragEvents') {{
        p.dragEvents = Number(p.dragEvents || 0) + d;
        p.totalDragEvents = Number(p.totalDragEvents || 0) + d;
        return;
      }}
      if (kind === 'frameRenders') {{
        p.frameRenders = Number(p.frameRenders || 0) + d;
        p.totalFrameRenders = Number(p.totalFrameRenders || 0) + d;
        return;
      }}
      if (kind === 'queuedSkips') {{
        p.queuedSkips = Number(p.queuedSkips || 0) + d;
        p.totalQueuedSkips = Number(p.totalQueuedSkips || 0) + d;
      }}
    }}

    function resetDrawPerfCounters() {{
      const p = _drawManager.perf || {{}};
      const nowTs = Date.now();
      p.dragEvents = 0;
      p.frameRenders = 0;
      p.queuedSkips = 0;
      p.frameMsSamples = [];
      p.totalDragEvents = 0;
      p.totalFrameRenders = 0;
      p.totalQueuedSkips = 0;
      p.snapshotDragEvents = 0;
      p.snapshotFrameRenders = 0;
      p.snapshotQueuedSkips = 0;
      p.snapshotTs = nowTs;
      p.lastEventTs = nowTs;
      p.lastFrameTs = 0;
      const a = _drawManager.adaptive || {{}};
      a.active = false;
      a.skipCounter = 0;
      a.lastQueuedSkips = 0;
      a.lastFrameRenders = 0;
      _setDrawManagerState('Perf counters reset.');
    }}

    function copyPerfSnapshot() {{
      const p = _drawManager.perf || {{}};
      const a = _drawManager.adaptive || {{}};
      const snapshot = {{
        ts: Date.now(),
        isoTs: new Date().toISOString(),
        perf: {{
          dragEvents: Number(p.dragEvents || 0),
          frameRenders: Number(p.frameRenders || 0),
          queuedSkips: Number(p.queuedSkips || 0),
          totalDragEvents: Number(p.totalDragEvents || 0),
          totalFrameRenders: Number(p.totalFrameRenders || 0),
          totalQueuedSkips: Number(p.totalQueuedSkips || 0),
          snapshotDragEvents: Number(p.snapshotDragEvents || 0),
          snapshotFrameRenders: Number(p.snapshotFrameRenders || 0),
          snapshotQueuedSkips: Number(p.snapshotQueuedSkips || 0),
          snapshotTs: Number(p.snapshotTs || 0),
          lastEventTs: Number(p.lastEventTs || 0),
          lastFrameTs: Number(p.lastFrameTs || 0),
          idleRolloverMs: Number(p.idleRolloverMs || 2500),
          frameMsSamples: Array.isArray(p.frameMsSamples) ? p.frameMsSamples.slice(-60) : [],
        }},
        adaptive: {{
          enabled: !!a.enabled,
          active: !!a.active,
          skipEvery: Number(a.skipEvery || 2),
          skipCounter: Number(a.skipCounter || 0),
          lastQueuedSkips: Number(a.lastQueuedSkips || 0),
          lastFrameRenders: Number(a.lastFrameRenders || 0),
        }},
      }};
      const json = JSON.stringify(snapshot, null, 2);
      if (navigator.clipboard && navigator.clipboard.writeText) {{
        navigator.clipboard.writeText(json).then(
          () => {{ _setDrawManagerState('Perf snapshot copied to clipboard.'); }},
          () => {{ _setDrawManagerState('Clipboard unavailable — see console.'); console.log('[copyPerfSnapshot]', json); }}
        );
      }} else {{
        _setDrawManagerState('Clipboard API not available.');
        console.log('[copyPerfSnapshot]', json);
      }}
    }}

    function _recordFrameSample(nowTs) {{
      const p = _drawManager.perf || {{}};
      const now = Number(nowTs || Date.now());
      const prev = Number(p.lastFrameTs || 0);
      p.lastFrameTs = now;
      if (!(prev > 0) || now <= prev) return;
      const delta = now - prev;
      if (!Number.isFinite(delta) || delta <= 0 || delta > 5000) return;
      if (!Array.isArray(p.frameMsSamples)) p.frameMsSamples = [];
      p.frameMsSamples.push(Math.round(delta * 10) / 10);
      if (p.frameMsSamples.length > 60) p.frameMsSamples = p.frameMsSamples.slice(-60);
    }}

    function _renderPerfSparkline() {{
      const host = document.getElementById('drawPerfSparkline');
      if (!host) return;
      const samples = Array.isArray(_drawManager.perf?.frameMsSamples) ? _drawManager.perf.frameMsSamples.slice(-60) : [];
      if (!samples.length) {{
        host.textContent = 'Perf sparkline idle.';
        return;
      }}
      const width = 180;
      const height = 30;
      const min = Math.min(...samples);
      const max = Math.max(...samples);
      const span = Math.max(1, max - min);
      const points = samples.map((value, idx) => {{
        const x = samples.length === 1 ? 0 : (idx / Math.max(1, samples.length - 1)) * width;
        const y = height - (((Number(value || 0) - min) / span) * (height - 4)) - 2;
        return `${{x.toFixed(1)}},${{y.toFixed(1)}}`;
      }}).join(' ');
      host.innerHTML = `
        <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;">
          <span>Frame ms</span>
          <span>min ${{min.toFixed(1)}} • max ${{max.toFixed(1)}} • n=${{samples.length}}</span>
        </div>
        <svg viewBox="0 0 ${{width}} ${{height}}" width="100%" height="30" preserveAspectRatio="none" aria-label="Frame timing sparkline">
          <polyline fill="none" stroke="#4da3ff" stroke-width="2" points="${{points}}"></polyline>
        </svg>
      `;
    }}

    function _drawPerfSummary() {{
      const p = _drawManager.perf || {{ dragEvents: 0, frameRenders: 0, queuedSkips: 0 }};
      const mode = _drawManager.adaptive?.active ? 'ADAPT' : 'NORM';
      return `Perf e:${{Number(p.dragEvents || 0)}} f:${{Number(p.frameRenders || 0)}} q:${{Number(p.queuedSkips || 0)}} m:${{mode}} tE:${{Number(p.totalDragEvents || 0)}}`;
    }}

    function _setDrawManagerState(msg) {{
      const el = document.getElementById('drawManagerState');
      if (!el) return;
      const base = String(msg || `Grp ${{_drawManager.groupLocked ? 'on' : 'off'}} • Mag ${{_drawManager.magnetSnap ? 'on' : 'off'}}`);
      if (_chartEngine === 'tvlite') el.textContent = `${{base}} • ${{_drawPerfSummary()}}`;
      else el.textContent = base;
      _renderPerfSparkline();
    }}

    function _refreshDrawingManager() {{
      const host = document.getElementById('drawingList');
      if (!host) return;
      const allRows = Array.isArray(_layoutState.drawings) ? _layoutState.drawings : [];
      const searchEl = document.getElementById('drawingSearch');
      const query = String(searchEl?.value || '').trim().toLowerCase();
      const rows = query
        ? allRows.filter((d) => {{
            const t = String(d?.type || '').toLowerCase();
            const l = String(d?.style?.label || '').toLowerCase();
            return t.includes(query) || l.includes(query);
          }})
        : allRows;
      if (!allRows.length) {{
        host.textContent = 'No drawings.';
        _setDrawManagerState();
        return;
      }}
      if (!rows.length) {{
        host.textContent = `No drawings match "${{query}}".`;
        _setDrawManagerState(`0 / ${{allRows.length}} shown.`);
        return;
      }}
      host.innerHTML = rows.map((d, idx) => {{
        const id = String(d.id || `d-${{idx}}`);
        const selected = _drawManager.selected.has(id) ? ' selected' : '';
        const visible = d.visible !== false ? 'checked' : '';
        const lockBadge = d.locked ? '[L] ' : '';
        const drawType = String(d.type || 'unknown');
        const hint = drawType === 'hline' ? 'Right-click to set alert at price' : '';
        const fillPickerHtml = drawType === 'hband' ? `<input class="drawing-fill" type="color" data-draw-fill="${{id}}" value="${{_drawingColorValue(d.style)}}" title="Band fill colour" aria-label="Band fill colour" /><input class="drawing-fill-alpha" type="range" min="0" max="50" step="5" data-draw-fill-alpha="${{id}}" value="10" title="Band fill opacity %" aria-label="Fill opacity" style="width:48px;" />` : '';
        return `<div class="drawing-row${{selected}}" data-draw-row="${{id}}" data-draw-type="${{drawType}}" title="${{hint}}"><input type="checkbox" data-draw-visible="${{id}}" ${{visible}} aria-label="Toggle drawing visibility" /><input class="drawing-color" type="color" data-draw-color="${{id}}" value="${{_drawingColorValue(d.style)}}" aria-label="Drawing color" /><select class="drawing-width" data-draw-width="${{id}}" aria-label="Drawing width"><option value="1"${{_drawingWidthValue(d.style) === '1' ? ' selected' : ''}}>1px</option><option value="2"${{_drawingWidthValue(d.style) === '2' ? ' selected' : ''}}>2px</option><option value="3"${{_drawingWidthValue(d.style) === '3' ? ' selected' : ''}}>3px</option><option value="4"${{_drawingWidthValue(d.style) === '4' ? ' selected' : ''}}>4px</option><option value="5"${{_drawingWidthValue(d.style) === '5' ? ' selected' : ''}}>5px</option><option value="6"${{_drawingWidthValue(d.style) === '6' ? ' selected' : ''}}>6px</option></select><select class="drawing-dash" data-draw-dash="${{id}}" aria-label="Drawing dash"><option value="solid"${{_drawingDashValue(d.style) === 'solid' ? ' selected' : ''}}>Solid</option><option value="dash"${{_drawingDashValue(d.style) === 'dash' ? ' selected' : ''}}>Dash</option><option value="dot"${{_drawingDashValue(d.style) === 'dot' ? ' selected' : ''}}>Dot</option></select>${{fillPickerHtml}}<span class="drawing-row-main" data-draw-label="${{id}}" title="Double-click to rename">${{_escapeHtml(lockBadge + _drawingSummaryText(d))}}</span></div>`;
      }}).join('');
      host.querySelectorAll('input[data-draw-visible]').forEach((el) => {{
        el.addEventListener('change', (ev) => {{
          ev.stopPropagation();
          const id = ev.target?.getAttribute('data-draw-visible') || '';
          if (!id) return;
          updateDrawingVisibility(id, !!ev.target.checked);
        }});
      }});
      host.querySelectorAll('input[data-draw-color]').forEach((el) => {{
        el.addEventListener('change', (ev) => {{
          ev.stopPropagation();
          const id = ev.target?.getAttribute('data-draw-color') || '';
          if (!id) return;
          updateDrawingColor(id, String(ev.target.value || '#4da3ff'));
        }});
      }});
      host.querySelectorAll('select[data-draw-width]').forEach((el) => {{
        el.addEventListener('change', (ev) => {{
          ev.stopPropagation();
          const id = ev.target?.getAttribute('data-draw-width') || '';
          if (!id) return;
          updateDrawingWidth(id, Number(ev.target.value || 2));
        }});
      }});
      host.querySelectorAll('select[data-draw-dash]').forEach((el) => {{
        el.addEventListener('change', (ev) => {{
          ev.stopPropagation();
          const id = ev.target?.getAttribute('data-draw-dash') || '';
          if (!id) return;
          updateDrawingDash(id, String(ev.target.value || 'solid'));
        }});
      }});
      host.querySelectorAll('[data-draw-row]').forEach((el) => {{
        el.addEventListener('click', (ev) => {{
          if (ev.target?.matches('input, select')) return;
          const id = el.getAttribute('data-draw-row') || '';
          if (!id) return;
          if (ev.ctrlKey || ev.metaKey) {{
            if (_drawManager.selected.has(id)) _drawManager.selected.delete(id);
            else _drawManager.selected.add(id);
          }} else {{
            _drawManager.selected = new Set([id]);
          }}
          _refreshDrawingManager();
        }});
        el.addEventListener('contextmenu', (ev) => {{
          const drawType = String(el.getAttribute('data-draw-type') || '');
          ev.preventDefault();
          const id = el.getAttribute('data-draw-row') || '';
          if (!id) return;
          _drawManager.selected = new Set([id]);
          _refreshDrawingManager();
          if (drawType === 'hline') {{
            setAlertFromDrawingId(id);
          }}
          // Batch hide/show by type context menu
          const existing = document.getElementById('_drawRowCtxMenu');
          if (existing) existing.remove();
          const ctxMenu = document.createElement('div');
          ctxMenu.id = '_drawRowCtxMenu';
          ctxMenu.style.cssText = 'position:fixed;z-index:9999;background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:6px 0;min-width:180px;font-size:.83rem;box-shadow:0 4px 20px #00000080;';
          const makeItem = (label, fn) => {{
            const div = document.createElement('div');
            div.textContent = label;
            div.style.cssText = 'padding:6px 14px;cursor:pointer;color:var(--text);';
            div.addEventListener('mouseenter', () => {{ div.style.background = '#1d2748'; }});
            div.addEventListener('mouseleave', () => {{ div.style.background = ''; }});
            div.addEventListener('click', (e) => {{ e.stopPropagation(); ctxMenu.remove(); fn(); }});
            return div;
          }};
          ctxMenu.appendChild(makeItem(`Hide all ${{drawType}} drawings`, () => {{
            _layoutState.drawings = (_layoutState.drawings||[]).map((d) => String(d?.type||'') === drawType ? {{...d, visible:false}} : d);
            _applyDrawingStateChange(`All ${{drawType}} hidden.`);
          }}));
          ctxMenu.appendChild(makeItem(`Show all ${{drawType}} drawings`, () => {{
            _layoutState.drawings = (_layoutState.drawings||[]).map((d) => String(d?.type||'') === drawType ? {{...d, visible:true}} : d);
            _applyDrawingStateChange(`All ${{drawType}} shown.`);
          }}));
          ctxMenu.appendChild(makeItem(`Select all ${{drawType}} drawings`, () => {{
            _drawManager.selected = new Set((_layoutState.drawings||[]).filter((d) => String(d?.type||'') === drawType).map((d) => String(d?.id||'')));
            _refreshDrawingManager();
          }}));
          document.body.appendChild(ctxMenu);
          ctxMenu.style.left = (ev.clientX + 200 > window.innerWidth ? ev.clientX - 200 : ev.clientX) + 'px';
          ctxMenu.style.top = (ev.clientY + 100 > window.innerHeight ? ev.clientY - 100 : ev.clientY) + 'px';
          const dismiss = () => {{ ctxMenu.remove(); document.removeEventListener('click', dismiss); }};
          setTimeout(() => document.addEventListener('click', dismiss, {{once:true}}), 0);
        }});
      }});
      host.querySelectorAll('input[data-draw-fill]').forEach((el) => {{
        el.addEventListener('change', (ev) => {{
          ev.stopPropagation();
          const id = ev.target?.getAttribute('data-draw-fill') || '';
          if (!id) return;
          const alphaEl = host.querySelector(`input[data-draw-fill-alpha="${{id}}"]`);
          const alpha = alphaEl ? Number(alphaEl.value || 10) / 100 : 0.10;
          updateDrawingFill(id, String(ev.target.value || '#4da3ff'), alpha);
        }});
      }});
      host.querySelectorAll('input[data-draw-fill-alpha]').forEach((el) => {{
        el.addEventListener('change', (ev) => {{
          ev.stopPropagation();
          const id = ev.target?.getAttribute('data-draw-fill-alpha') || '';
          if (!id) return;
          const colorEl = host.querySelector(`input[data-draw-fill="${{id}}"]`);
          const hex = colorEl ? String(colorEl.value || '#4da3ff') : '#4da3ff';
          updateDrawingFill(id, hex, Number(ev.target.value || 10) / 100);
        }});
      }});
      host.querySelectorAll('[data-draw-label]').forEach((el) => {{
        el.addEventListener('dblclick', (ev) => {{
          ev.stopPropagation();
          const id = el.getAttribute('data-draw-label') || '';
          if (!id) return;
          const d = _findDrawingById(id);
          const currentLabel = String(d?.style?.label || '');
          el.contentEditable = 'true';
          el.style.outline = '1px solid var(--accent)';
          el.textContent = currentLabel;
          el.focus();
          const range = document.createRange();
          range.selectNodeContents(el);
          window.getSelection()?.removeAllRanges();
          window.getSelection()?.addRange(range);
          const commit = () => {{
            el.contentEditable = 'false';
            el.style.outline = '';
            const newLabel = String(el.textContent || '').trim().slice(0, 80);
            updateDrawingStyle(id, {{ label: newLabel }}, 'Label updated.');
          }};
          el.addEventListener('blur', commit, {{ once: true }});
          el.addEventListener('keydown', (e) => {{
            if (e.key === 'Enter') {{ e.preventDefault(); el.blur(); }}
            if (e.key === 'Escape') {{ el.textContent = currentLabel; el.blur(); }}
          }}, {{ once: false }});
        }});
      }});
      _setDrawManagerState(`Sel ${{_drawManager.selected.size}} • Grp ${{_drawManager.groupLocked ? 'on' : 'off'}} • Mag ${{_drawManager.magnetSnap ? 'on' : 'off'}}`);
    }}

    function _findDrawingById(id) {{
      const targetId = String(id || '');
      return (_layoutState.drawings || []).find((drawing) => String(drawing?.id || '') === targetId) || null;
    }}

    function updateDrawingVisibility(id, visible) {{
      const targetId = String(id || '');
      if (!targetId) return;
      let changed = false;
      _pushUndoSnapshot('toggle-drawing-visibility');
      _layoutState.drawings = (_layoutState.drawings || []).map((drawing) => {{
        if (String(drawing?.id || '') !== targetId) return drawing;
        changed = true;
        return {{ ...drawing, visible: !!visible }};
      }});
      if (!changed) return;
      _applyDrawingStateChange(`Drawing ${{visible ? 'shown' : 'hidden'}}.`);
    }}

    function updateDrawingColor(id, color) {{
      const targetId = String(id || '');
      if (!targetId) return;
      const nextColor = _coerceColorHex(color, '#4da3ff');
      updateDrawingStyle(targetId, {{ color: nextColor }}, 'Drawing color updated.');
    }}

    function updateDrawingWidth(id, width) {{
      const targetId = String(id || '');
      if (!targetId) return;
      const nextWidth = Math.max(1, Math.min(12, Math.round(Number(width || 2))));
      updateDrawingStyle(targetId, {{ width: nextWidth }}, 'Drawing width updated.');
    }}

    function updateDrawingDash(id, dash) {{
      const targetId = String(id || '');
      if (!targetId) return;
      const nextDash = _drawingDashValue({{ dash }});
      updateDrawingStyle(targetId, {{ dash: nextDash }}, 'Drawing dash updated.');
    }}

    function updateDrawingFill(id, fillHex, alpha) {{
      const targetId = String(id || '');
      if (!targetId) return;
      const a = Math.max(0, Math.min(1, Number(alpha ?? 0.10))).toFixed(2);
      const hex = String(fillHex || '#4da3ff');
      const r = parseInt(hex.slice(1, 3), 16);
      const g = parseInt(hex.slice(3, 5), 16);
      const b = parseInt(hex.slice(5, 7), 16);
      const fill = `rgba(${{r}},${{g}},${{b}},${{a}})`;
      updateDrawingStyle(targetId, {{ fill }}, 'Band fill updated.');
    }}

    function updateDrawingStyle(id, stylePatch, message = 'Drawing style updated.') {{
      const targetId = String(id || '');
      if (!targetId) return;
      let changed = false;
      _pushUndoSnapshot('update-drawing-style');
      _layoutState.drawings = (_layoutState.drawings || []).map((drawing) => {{
        if (String(drawing?.id || '') !== targetId) return drawing;
        changed = true;
        const nextStyle = {{ ...(drawing.style || {{}}), ...(stylePatch || {{}}) }};
        if (Object.prototype.hasOwnProperty.call(stylePatch || {{}}, 'color') && String(drawing.type || '') === 'rect') nextStyle.fill = _hexToRgba(nextStyle.color, 0.12);
        return {{ ...drawing, style: nextStyle }};
      }});
      if (!changed) return;
      _applyDrawingStateChange(message);
    }}

    function _selectedHLineDrawing() {{
      const selectedIds = Array.from(_drawManager.selected || []);
      for (const id of selectedIds) {{
        const drawing = _findDrawingById(id);
        if (drawing && String(drawing.type || '') === 'hline') return drawing;
      }}
      return null;
    }}

    function _snapTime(ts) {{
      const raw = Number(ts || 0);
      if (!_drawManager.magnetSnap) return Math.max(1, Math.floor(raw));
      const points = (_chartSeriesCache.x || []).map((d) => Math.floor(new Date(d).getTime() / 1000)).filter((v) => Number.isFinite(v) && v > 0);
      if (!points.length) return Math.max(1, Math.floor(raw));
      let best = points[0];
      let bestDelta = Math.abs(points[0] - raw);
      for (let i = 1; i < points.length; i += 1) {{
        const delta = Math.abs(points[i] - raw);
        if (delta < bestDelta) {{
          bestDelta = delta;
          best = points[i];
        }}
      }}
      return Math.max(1, Math.floor(best));
    }}

    function _snapPrice(price) {{
      const raw = Number(price || 0);
      if (!_drawManager.magnetSnap) return Math.max(1, raw);
      const pts = (_chartSeriesCache.mid || []).map((v) => Number(v || 0)).filter((v) => Number.isFinite(v) && v > 0);
      if (!pts.length) return Math.max(1, raw);
      let best = pts[0];
      let bestDelta = Math.abs(pts[0] - raw);
      for (let i = 1; i < pts.length; i += 1) {{
        const delta = Math.abs(pts[i] - raw);
        if (delta < bestDelta) {{
          bestDelta = delta;
          best = pts[i];
        }}
      }}
      return Math.max(1, best);
    }}

    function _lastChartTime() {{
      const x = _chartSeriesCache.x || [];
      if (!x.length) return Math.floor(Date.now() / 1000);
      return Math.floor(new Date(x[x.length - 1]).getTime() / 1000);
    }}

    function _lastMidPrice() {{
      const m = _chartSeriesCache.mid || [];
      if (!m.length) return 1;
      return Math.max(1, Number(m[m.length - 1] || 1));
    }}

    function _currentLiveMid() {{
      const live = Number(_liveMid.value || 0);
      if (Number.isFinite(live) && live > 0) return live;
      // Fallback to latest cached mid so the line is visible until the first poll completes.
      const lows = _chartSeriesCache.low || [];
      const highs = _chartSeriesCache.high || [];
      for (let i = lows.length - 1; i >= 0; i -= 1) {{
        const lo = Number(lows[i] || 0);
        const hi = Number(highs[i] || 0);
        if (lo > 0 && hi > 0) return (lo + hi) / 2;
      }}
      return Number(_lastMidPrice()) || 0;
    }}

    function _liveMidAnnotation() {{
      const mid = _currentLiveMid();
      if (!(mid > 0)) return null;
      const xs = _chartSeriesCache.x || [];
      if (!xs.length) return null;
      const end = new Date(xs[xs.length - 1]);
      return {{
        name: '__live_mid_label__',
        x: end,
        y: mid,
        text: Math.round(mid).toLocaleString() + ' gp',
        showarrow: false,
        xanchor: 'left',
        yanchor: 'middle',
        bgcolor: 'rgba(23,26,33,0.92)',
        bordercolor: '{chart_colours.LIVE}',
        borderwidth: 1,
        font: {{ color: '{chart_colours.LIVE}', size: 11 }},
      }};
    }}

    function _applyTvliteMidPriceLine() {{
      if (_chartEngine !== 'tvlite' || !_tvlite.priceSeries) return;
      const mid = _currentLiveMid();
      try {{
        if (_tvlite.midPriceLine && typeof _tvlite.priceSeries.removePriceLine === 'function') {{
          _tvlite.priceSeries.removePriceLine(_tvlite.midPriceLine);
        }}
      }} catch {{}}
      _tvlite.midPriceLine = null;
      if (!(mid > 0)) return;
      if (typeof _tvlite.priceSeries.createPriceLine !== 'function') return;
      try {{
        _tvlite.midPriceLine = _tvlite.priceSeries.createPriceLine({{
          price: mid,
          color: '{chart_colours.LIVE}',
          lineWidth: 1,
          lineStyle: 2,
          axisLabelVisible: true,
          title: 'Live Mid',
        }});
      }} catch {{}}
    }}

    async function _pollLiveMidPrice() {{
      try {{
        const res = await fetch('/api/v1/proxy/osrs/latest', {{ cache: 'no-store' }});
        if (!res.ok) return;
        const body = await res.json();
        const entry = (body && body.data && body.data[String(ITEM_ID)]) || null;
        if (!entry) return;
        const high = Number(entry.high || 0);
        const low = Number(entry.low || 0);
        if (!(high > 0) || !(low > 0)) return;
        _liveMid.value = (high + low) / 2;
        _liveMid.ts = Date.now();
        if (_chartEngine === 'plotly') {{
          _rerenderPlotlyFromCache().catch(() => {{}});
        }} else {{
          _applyTvliteMidPriceLine();
        }}
      }} catch {{}}
    }}

    function _startLiveMidPricePolling() {{
      if (_liveMid.timer) return;
      _pollLiveMidPrice();
      _liveMid.timer = setInterval(_pollLiveMidPrice, 60000);
    }}

    function _fmtSignedGp(v) {{
      const n = Number(v || 0);
      if (!Number.isFinite(n) || n === 0) return '0 gp';
      const sign = n > 0 ? '+' : '-';
      return `${{sign}}${{Math.abs(n).toLocaleString()}} gp`;
    }}

    function _fmtSignedPct(v) {{
      const n = Number(v || 0);
      if (!Number.isFinite(n) || n === 0) return '0.00%';
      const sign = n > 0 ? '+' : '-';
      return `${{sign}}${{Math.abs(n).toFixed(2)}}%`;
    }}

    function _escapeHtml(value) {{
      return String(value || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    }}

    function _coerceColorHex(value, fallback = '#4da3ff') {{
      const raw = String(value || '').trim();
      const match = raw.match(/^#([0-9a-fA-F]{{3}}|[0-9a-fA-F]{{6}})$/);
      if (!match) return String(fallback || '#4da3ff');
      if (match[1].length === 3) return `#${{match[1].split('').map((ch) => ch + ch).join('').toLowerCase()}}`;
      return raw.toLowerCase();
    }}

    function _hexToRgba(hex, alpha = 0.12) {{
      const safe = _coerceColorHex(hex, '#4da3ff').slice(1);
      const r = parseInt(safe.slice(0, 2), 16);
      const g = parseInt(safe.slice(2, 4), 16);
      const b = parseInt(safe.slice(4, 6), 16);
      return `rgba(${{r}},${{g}},${{b}},${{Math.max(0, Math.min(1, Number(alpha || 0.12)))}})`;
    }}

    function _drawingColorValue(style) {{
      return _coerceColorHex(style?.color || '#4da3ff', '#4da3ff');
    }}

    function _drawingWidthValue(style) {{
      const width = Number(style?.width || 2);
      if (!Number.isFinite(width)) return '2';
      return String(Math.max(1, Math.min(12, Math.round(width))));
    }}

    function _drawingDashValue(style) {{
      const dash = String(style?.dash || 'solid').toLowerCase();
      return ['solid', 'dash', 'dot'].includes(dash) ? dash : 'solid';
    }}

    function _drawingSummaryText(d) {{
      const drawType = String(d?.type || 'unknown');
      const label = String(d?.style?.label || '').trim();
      const labelSuffix = label ? ` • ${{label.slice(0, 22)}}` : '';
      const hidden = d?.visible === false ? ' (hidden)' : '';
      return `${{drawType}}${{hidden}}${{labelSuffix}}`;
    }}

    function _hlineTargetMetrics(price) {{
      const targetPrice = Math.max(1, Number(price || 0));
      const currentPrice = _lastMidPrice();
      const deltaGp = targetPrice - currentPrice;
      const deltaPct = currentPrice > 0 ? (deltaGp / currentPrice) * 100 : 0;
      return {{ currentPrice, targetPrice, deltaGp, deltaPct }};
    }}

    function _hlineTargetLabel(d) {{
      const point = Array.isArray(d?.points) && d.points.length ? d.points[0] : null;
      const price = Number(point?.price || 0);
      if (!Number.isFinite(price) || price <= 0) return '';
      const metrics = _hlineTargetMetrics(price);
      const custom = String(d?.style?.label || '').trim();
      const prefix = custom ? `${{custom}} • ` : '';
      return `${{prefix}}Target ${{fmtGp(metrics.targetPrice)}} (${{_fmtSignedGp(metrics.deltaGp)}}, ${{_fmtSignedPct(metrics.deltaPct)}})`;
    }}

    function _newDrawingBase(type, p0, p1 = null, label = '') {{
      const first = {{ time: _snapTime(p0.time), price: _snapPrice(p0.price) }};
      const secondRaw = p1 || p0;
      const second = {{ time: _snapTime(secondRaw.time), price: _snapPrice(secondRaw.price) }};
      return {{
        id: _generateDrawingId(type),
        type,
        points: [first, second],
        style: {{ color: '#4da3ff', width: 2, dash: 'solid', fill: 'rgba(77,163,255,0.08)', label: String(label || '') }},
        locked: !!_drawManager.groupLocked,
        visible: true,
        symbol: _layoutState.activeSymbol,
        timeframe: _layoutState.activeTimeframe,
      }};
    }}

    function _generateDrawingId(type) {{
      const safeType = String(type || 'drawing').replace(/[^A-Za-z0-9._:-]+/g, '-').slice(0, 24) || 'drawing';
      return `d-${{safeType}}-${{Date.now()}}-${{Math.floor(Math.random() * 1e4)}}`;
    }}

    function _sanitizeImportedStyle(raw) {{
      const src = (raw && typeof raw === 'object') ? raw : {{}};
      const widthNum = Number(src.width || 2);
      return {{
        color: String(src.color || '#4da3ff').slice(0, 16) || '#4da3ff',
        width: Math.max(1, Math.min(12, Number.isFinite(widthNum) ? Math.round(widthNum) : 2)),
        dash: ['solid', 'dash', 'dot'].includes(String(src.dash || 'solid').toLowerCase()) ? String(src.dash || 'solid').toLowerCase() : 'solid',
        fill: String(src.fill || 'transparent').slice(0, 32) || 'transparent',
        label: String(src.label || '').slice(0, 80),
      }};
    }}

    function _sanitizeImportedPoint(raw) {{
      const src = (raw && typeof raw === 'object') ? raw : {{}};
      const timeNum = Number(src.time || 0);
      const priceNum = Number(src.price || 0);
      if (!Number.isFinite(timeNum) || timeNum <= 0) return null;
      if (!Number.isFinite(priceNum) || priceNum <= 0) return null;
      return {{
        time: _snapTime(timeNum),
        price: _snapPrice(priceNum),
      }};
    }}

    function _normalizeImportedDrawing(raw, idx) {{
      const src = (raw && typeof raw === 'object') ? raw : null;
      if (!src) return null;
      const type = String(src.type || '').toLowerCase();
      const allowed = new Set(['trendline', 'hline', 'vline', 'ray', 'rect', 'text', 'fib-lite']);
      if (!allowed.has(type)) return null;
      const pointsRaw = Array.isArray(src.points) ? src.points : [];
      const points = pointsRaw.map((point) => _sanitizeImportedPoint(point)).filter((point) => !!point);
      const needTwo = new Set(['trendline', 'ray', 'rect', 'fib-lite']);
      const needOne = new Set(['hline', 'vline', 'text']);
      if (needTwo.has(type) && points.length < 2) return null;
      if (needOne.has(type) && points.length < 1) return null;
      const cleanPoints = needOne.has(type) ? [points[0]] : [points[0], points[1]];
      const candidateId = String(src.id || '').trim();
      return {{
        id: candidateId || _generateDrawingId(`${{type}}-${{idx}}`),
        type,
        points: cleanPoints,
        style: _sanitizeImportedStyle(src.style),
        locked: !!src.locked,
        visible: src.visible !== false,
        symbol: _layoutState.activeSymbol,
        timeframe: _layoutState.activeTimeframe,
      }};
    }}

    function _applyDrawingStateChange(msg) {{
      _refreshDrawingManager();
      if (_chartEngine === 'plotly') {{
        const hasVwapAnchors = (_layoutState.drawings || []).some((d) => String(d?.type || '') === 'vwap-anchor');
        if (hasVwapAnchors) refreshCurrentChart();
        else _applyDrawingsToChart();
      }}
      else if (!_rerenderTvliteDrawingsOnly()) refreshCurrentChart();
      queueAutosave();
      _setLayoutStateText(String(msg || 'Drawing state updated.'), false);
    }}

    async function exportDrawings() {{
      const envelope = {{
        format: 'item-chart-layout',
        version: 1,
        exported_at: Math.floor(Date.now() / 1000),
        source: 'local',
        chart: _layoutState.activeChart,
        symbol: _layoutState.activeSymbol,
        timeframe: _layoutState.activeTimeframe,
        drawings: Array.isArray(_layoutState.drawings) ? _layoutState.drawings : [],
      }};
      const json = JSON.stringify(envelope, null, 2);
      if (navigator.clipboard && navigator.clipboard.writeText) {{
        try {{
          await navigator.clipboard.writeText(json);
          _setDrawManagerState(`Exported ${{envelope.drawings.length}} drawings to clipboard.`);
          return;
        }} catch (_err) {{
        }}
      }}
      console.log('[exportDrawings]', json);
      _setDrawManagerState('Clipboard unavailable for export — see console.');
    }}

    async function importDrawings() {{
      let rawText = '';
      if (navigator.clipboard && navigator.clipboard.readText) {{
        try {{
          rawText = String(await navigator.clipboard.readText() || '');
        }} catch (_err) {{
        }}
      }}
      if (!rawText) rawText = String(window.prompt('Paste drawing JSON export') || '');
      if (!rawText.trim()) return;

      let parsed = null;
      try {{
        parsed = JSON.parse(rawText);
      }} catch (_err) {{
        _setDrawManagerState('Import failed: invalid JSON.');
        return;
      }}

      let rawDrawings = [];
      if (Array.isArray(parsed)) rawDrawings = parsed;
      else if (parsed && typeof parsed === 'object') {{
        if (String(parsed.format || '') && String(parsed.format) !== 'item-chart-layout') {{
          _setDrawManagerState('Import failed: unsupported drawing format.');
          return;
        }}
        if (Object.prototype.hasOwnProperty.call(parsed, 'version') && Number(parsed.version) !== 1) {{
          _setDrawManagerState('Import failed: unsupported drawing version.');
          return;
        }}
        rawDrawings = Array.isArray(parsed.drawings) ? parsed.drawings : [];
      }}

      if (!rawDrawings.length) {{
        _setDrawManagerState('Import skipped: no drawings found.');
        return;
      }}

      const normalized = rawDrawings.map((drawing, idx) => _normalizeImportedDrawing(drawing, idx)).filter((drawing) => !!drawing);
      if (!normalized.length) {{
        _setDrawManagerState('Import failed: no valid drawings.');
        return;
      }}

      const existing = Array.isArray(_layoutState.drawings) ? _layoutState.drawings.slice() : [];
      const usedIds = new Set(existing.map((drawing) => String(drawing.id || '')));
      const merged = [];
      for (const drawing of normalized) {{
        let nextId = String(drawing.id || '');
        while (!nextId || usedIds.has(nextId)) nextId = _generateDrawingId(drawing.type || 'drawing');
        usedIds.add(nextId);
        merged.push({{ ...drawing, id: nextId }});
      }}

      if ((existing.length + merged.length) > 300) {{
        _setDrawManagerState('Import failed: drawing limit exceeded (300 max).');
        return;
      }}

      _pushUndoSnapshot('import-drawings');
      _layoutState.drawings = existing.concat(merged);
      _drawManager.selected = new Set(merged.map((drawing) => String(drawing.id || '')));
      _applyDrawingStateChange(`Imported ${{merged.length}} drawings.`);
    }}

    function showShortcutHelp() {{
      const existing = document.getElementById('shortcutHelpOverlay');
      if (existing) {{ existing.remove(); return; }}
      const overlay = document.createElement('div');
      overlay.id = 'shortcutHelpOverlay';
      overlay.style.cssText = 'position:fixed;inset:0;z-index:10001;background:rgba(0,0,0,0.7);display:flex;align-items:center;justify-content:center;';
      const box = document.createElement('div');
      box.style.cssText = 'background:var(--panel);border:1px solid var(--border);border-radius:12px;padding:24px;max-width:440px;width:90%;color:var(--text);font-size:.88rem;line-height:1.7;';
      box.innerHTML = `
        <div style="font-size:1rem;font-weight:600;margin-bottom:14px;color:var(--accent);">⌨ Drawing Keyboard Shortcuts</div>
        <table style="width:100%;border-collapse:collapse;">
          <tr><td style="color:var(--muted);padding:2px 8px 2px 0;"><kbd>Ctrl+Z</kbd></td><td>Undo last drawing change</td></tr>
          <tr><td style="color:var(--muted);padding:2px 8px 2px 0;"><kbd>Ctrl+Y</kbd> / <kbd>Ctrl+Shift+Z</kbd></td><td>Redo</td></tr>
          <tr><td style="color:var(--muted);padding:2px 8px 2px 0;"><kbd>Ctrl+A</kbd></td><td>Select all drawings</td></tr>
          <tr><td style="color:var(--muted);padding:2px 8px 2px 0;"><kbd>Delete</kbd> / <kbd>Backspace</kbd></td><td>Delete selected drawings</td></tr>
          <tr><td style="color:var(--muted);padding:2px 8px 2px 0;"><kbd>Escape</kbd></td><td>Cancel / switch to pan mode</td></tr>
          <tr><td style="color:var(--muted);padding:2px 8px 2px 0;"><kbd>G</kbd></td><td>Add HLine</td></tr>
          <tr><td style="color:var(--muted);padding:2px 8px 2px 0;"><kbd>L</kbd></td><td>Add VLine</td></tr>
          <tr><td style="color:var(--muted);padding:2px 8px 2px 0;"><kbd>J</kbd> / <kbd>K</kbd></td><td>Scroll chart left / right one bar</td></tr>
          <tr><td style="color:var(--muted);padding:2px 8px 2px 0;"><kbd>[</kbd> / <kbd>]</kbd></td><td>Zoom in / out (tvlite mode)</td></tr>
          <tr><td style="color:var(--muted);padding:2px 8px 2px 0;"><kbd>Ctrl+/</kbd></td><td>Toggle this help overlay</td></tr>
        </table>
        <div style="margin-top:12px;color:var(--muted);font-size:.8rem;">Double-click a drawing row label to rename it. Right-click chart or drawing rows for more options.</div>
        <button type="button" onclick="document.getElementById('shortcutHelpOverlay').remove()" style="margin-top:16px;width:100%;">Close</button>
      `;
      overlay.appendChild(box);
      overlay.addEventListener('click', (ev) => {{ if (ev.target === overlay) overlay.remove(); }});
      document.body.appendChild(overlay);
    }}

    async function exportChartPng() {{
      const safeName = String(_layoutState.activeSymbol || ITEM_NAME || 'chart').replace(/[^a-z0-9_-]/gi, '_').toLowerCase();
      const filename = `ryurex_chart_${{safeName}}_${{Math.floor(Date.now() / 1000)}}.png`;

      if (_chartEngine === 'tvlite' && _tvlite.chart) {{
        try {{
          if (typeof _tvlite.chart.takeScreenshot === 'function') {{
            const canvas = _tvlite.chart.takeScreenshot();
            canvas.toBlob((blob) => {{
              if (!blob) return;
              const url = URL.createObjectURL(blob);
              const a = document.createElement('a');
              a.href = url;
              a.download = filename;
              document.body.appendChild(a);
              a.click();
              setTimeout(() => {{ URL.revokeObjectURL(url); document.body.removeChild(a); }}, 1000);
            }}, 'image/png');
            return;
          }}
        }} catch (_err) {{}}
      }}

      const gd = document.getElementById('itemChart');
      if (!gd || !window.Plotly) {{ console.warn('[exportChartPng] Plotly not ready'); return; }}
      try {{
        const dataUrl = await Plotly.toImage(gd, {{ format: 'png', width: 1920, height: 900 }});
        const a = document.createElement('a');
        a.href = dataUrl;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        setTimeout(() => {{ document.body.removeChild(a); }}, 500);
      }} catch (_err) {{
        console.warn('[exportChartPng] failed:', _err);
      }}
    }}

    // Mathematical formula per indicator key — surfaced in exported JSON for reference/reproducibility.
    const _INDICATOR_FORMULAS = {{
      'SMA': 'SMA(t, N) = (1/N) * sum_{{k=0..N-1}} close(t-k)',
      'SMA2': 'SMA(t, N) = (1/N) * sum_{{k=0..N-1}} close(t-k)',
      'EMA': 'EMA(t) = alpha * close(t) + (1 - alpha) * EMA(t-1); alpha = 2/(N+1)',
      'RSI': 'RSI(N) = 100 - 100 / (1 + RS); RS = avg_gain(N) / avg_loss(N) (Wilder smoothing)',
      'ADAPTIVE_SUPERTREND': 'ATR-based band = hl2 +/- factor * ATR(atr_length); K-means cluster volatility (highvol/midvol/lowvol) over training_length; trend flips when close crosses active band',
      'ADAPTIVE_HMA_72S': 'Adaptive length L(t) in [min_length, max_length] driven by charger (volatility/volume); HMA(L) = WMA(2*WMA(L/2) - WMA(L), sqrt(L)); minor line HMA over [minor_min, minor_max]',
      'ILLIQ_168': 'ILLIQ(t) = |mid(t) - mid(t-1)| / total_volume(t); rolling mean over length bars; marker triggers in top (1 - quantile) tail',
      'ROLL_EDGE_72': 'Roll(t) = 2 * sqrt(max(0, -Cov(dP(t), dP(t-1)))) over length bars; marker when (high-low) / Roll > min_ratio',
      'CV_REGIME_168': 'CV(t) = sigma(mid, length) / mu(mid, length); regime = MEAN_REVERT if cv_min < CV < cv_max, else out-of-band',
      'VWMA': 'VWMA(t, N) = sum_{{k=0..N-1}} close(t-k) * vol(t-k) / sum_{{k=0..N-1}} vol(t-k)',
      'ATR': 'TR(t) = max(high-low, |high-close_prev|, |low-close_prev|); ATR(N) = Wilder smoothing of TR over N bars',
      'MACD': 'MACD = EMA(close, fast) - EMA(close, slow); signal = EMA(MACD, signal); histogram = MACD - signal',
      'KELTNER': 'basis = EMA(close, length); upper = basis + mult * ATR(length); lower = basis - mult * ATR(length)',
      'STOCHRSI': 'StochRSI(t) = (RSI(t) - min(RSI, stoch_length)) / (max(RSI, stoch_length) - min(RSI, stoch_length)); K = SMA(StochRSI, k_smooth); D = SMA(K, d_smooth)',
      'DONCHIAN': 'upper(t) = max(high, N); lower(t) = min(low, N); mid(t) = (upper + lower) / 2',
      'CCI': 'TP(t) = (high + low + close) / 3; CCI = (TP - SMA(TP, N)) / (0.015 * mean_abs_dev(TP, N))',
      'FOUR_H_CYCLE': 'raw(t) = sum(volume, length); osc(t) = raw(t) - SMA(raw, length); aligned to 4-hour GE buy-limit cycle',
      'CUSTOM': 'User-provided formula evaluated against close/high/low/mid/volume series (see custom_formula field)',
    }};

    function _formulaForIndicator(ind) {{
      const key = String(ind?.key || '').toUpperCase();
      if (key === 'CUSTOM') return String(ind?.custom_formula || '');
      const builtIn = _INDICATOR_FORMULAS[key];
      if (builtIn) return builtIn;
      return String(ind?.custom_formula || '');
    }}

    function exportIndicators() {{
      _ensureDefaultIndicators();
      const raw = Array.isArray(_layoutState.indicators) ? _layoutState.indicators : [];
      const enabled = raw.filter((ind) => ind && ind.enabled === true);
      const payload = enabled.map((ind) => ({{
        id: String(ind.id || ''),
        key: String(ind.key || ''),
        enabled: true,
        source: String(ind.source || 'close'),
        params: (ind.params && typeof ind.params === 'object') ? ind.params : {{}},
        style: (ind.style && typeof ind.style === 'object') ? ind.style : {{}},
        pane: String(ind.pane || 'main'),
        custom_formula: String(ind.custom_formula || ''),
        formula: _formulaForIndicator(ind),
      }}));
      const envelope = {{
        format: 'ryurex-indicator-set',
        version: 1,
        exported_at: Math.floor(Date.now() / 1000),
        symbol: _layoutState.activeSymbol,
        timeframe: _layoutState.activeTimeframe,
        count: payload.length,
        indicators: payload,
      }};
      const json = JSON.stringify(envelope, null, 2);
      if (!payload.length) {{
        _setDrawManagerState('Export indicators: no indicators enabled.');
        return;
      }}
      try {{
        const blob = new Blob([json], {{ type: 'application/json' }});
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        const safeName = String(_layoutState.activeSymbol || 'chart').replace(/[^a-z0-9_-]/gi, '_').toLowerCase();
        a.download = `ryurex_indicators_${{safeName}}_${{Math.floor(Date.now() / 1000)}}.json`;
        document.body.appendChild(a);
        a.click();
        setTimeout(() => {{ URL.revokeObjectURL(url); document.body.removeChild(a); }}, 1000);
        _setDrawManagerState(`Indicators exported: ${{payload.length}} with formulas.`);
      }} catch (_err) {{
        _setDrawManagerState('Export indicators failed: ' + String(_err?.message || _err));
      }}
    }}

    function importIndicators() {{
      const input = document.createElement('input');
      input.type = 'file';
      input.accept = '.json,application/json';
      input.style.display = 'none';
      document.body.appendChild(input);
      input.addEventListener('change', () => {{
        const file = input.files?.[0];
        if (!file) {{ if (input.parentNode) document.body.removeChild(input); return; }}
        const reader = new FileReader();
        reader.onload = (e) => {{
          if (input.parentNode) document.body.removeChild(input);
          let parsed = null;
          try {{
            parsed = JSON.parse(String(e.target?.result || ''));
          }} catch (_err) {{
            _setDrawManagerState('Import indicators failed: invalid JSON.');
            return;
          }}
          if (!parsed || typeof parsed !== 'object') {{ _setDrawManagerState('Import indicators failed: not an object.'); return; }}
          const fmt = String(parsed.format || '');
          if (fmt && fmt !== 'ryurex-indicator-set' && fmt !== 'ryurex-chart-template') {{
            _setDrawManagerState('Import indicators failed: unrecognised format "' + fmt + '".');
            return;
          }}
          if (parsed.version && Number(parsed.version) !== 1) {{
            _setDrawManagerState('Import indicators failed: unsupported version ' + String(parsed.version) + '.');
            return;
          }}
          const raw = Array.isArray(parsed.indicators) ? parsed.indicators : (Array.isArray(parsed) ? parsed : []);
          if (!raw.length) {{ _setDrawManagerState('Import indicators: empty payload.'); return; }}
          _ensureDefaultIndicators();
          _pushUndoSnapshot('import-indicators');
          let applied = 0;
          for (const rawInd of raw) {{
            if (!rawInd || typeof rawInd !== 'object') continue;
            const key = String(rawInd.key || '').toUpperCase();
            if (!key) continue;
            const idx = _layoutState.indicators.findIndex((it) => String(it?.key || '').toUpperCase() === key);
            const clean = {{
              id: String(rawInd.id || (idx >= 0 ? _layoutState.indicators[idx].id : `i-${{key.toLowerCase()}}-${{Date.now()}}`)),
              key,
              enabled: rawInd.enabled !== false,
              source: String(rawInd.source || 'close'),
              params: (rawInd.params && typeof rawInd.params === 'object') ? rawInd.params : {{}},
              style: (rawInd.style && typeof rawInd.style === 'object') ? rawInd.style : {{}},
              pane: String(rawInd.pane || 'main'),
              custom_formula: String(rawInd.custom_formula || (key === 'CUSTOM' ? (rawInd.formula || '') : '')),
            }};
            if (idx >= 0) _layoutState.indicators[idx] = clean;
            else _layoutState.indicators.push(clean);
            applied += 1;
          }}
          _applyDrawingStateChange(`Indicators imported: ${{applied}} applied.`);
          if (_chartEngine === 'plotly') _rerenderPlotlyFromCache().catch(() => refreshCurrentChart());
          else if (!_rerenderTvliteIndicatorOverlaysOnly()) refreshCurrentChart();
        }};
        reader.onerror = () => {{
          if (input.parentNode) document.body.removeChild(input);
          _setDrawManagerState('Import indicators failed: file read error.');
        }};
        reader.readAsText(file);
      }});
      input.click();
    }}

    function exportFullTemplate() {{
      const rawIndicators = Array.isArray(_layoutState.indicators) ? _layoutState.indicators : [];
      const indicatorsWithFormulas = rawIndicators.map((ind) => ({{
        ...ind,
        formula: _formulaForIndicator(ind),
      }}));
      const envelope = {{
        format: 'ryurex-chart-template',
        version: 1,
        exported_at: Math.floor(Date.now() / 1000),
        symbol: _layoutState.activeSymbol,
        timeframe: _layoutState.activeTimeframe,
        layout_name: _layoutState.activeLayoutName,
        drawings: Array.isArray(_layoutState.drawings) ? _layoutState.drawings : [],
        indicators: indicatorsWithFormulas,
        viewport: (_layoutState.viewport && typeof _layoutState.viewport === 'object') ? _layoutState.viewport : {{}},
      }};
      const json = JSON.stringify(envelope, null, 2);
      try {{
        const blob = new Blob([json], {{ type: 'application/json' }});
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        const safeName = String(_layoutState.activeSymbol || 'chart').replace(/[^a-z0-9_-]/gi, '_').toLowerCase();
        a.download = `ryurex_template_${{safeName}}_${{Math.floor(Date.now() / 1000)}}.json`;
        document.body.appendChild(a);
        a.click();
        setTimeout(() => {{ URL.revokeObjectURL(url); document.body.removeChild(a); }}, 1000);
        _setDrawManagerState(`Template exported: ${{envelope.drawings.length}} drawings, ${{envelope.indicators.length}} indicators.`);
      }} catch (_err) {{
        _setDrawManagerState('Export failed: ' + String(_err?.message || _err));
      }}
    }}

    function importFullTemplate() {{
      const input = document.createElement('input');
      input.type = 'file';
      input.accept = '.json,application/json';
      input.style.display = 'none';
      document.body.appendChild(input);
      input.addEventListener('change', () => {{
        const file = input.files?.[0];
        if (!file) {{ document.body.removeChild(input); return; }}
        const reader = new FileReader();
        reader.onload = (e) => {{
          document.body.removeChild(input);
          let parsed = null;
          try {{
            parsed = JSON.parse(String(e.target?.result || ''));
          }} catch (_err) {{
            _setDrawManagerState('Import template failed: invalid JSON.');
            return;
          }}
          if (!parsed || typeof parsed !== 'object') {{ _setDrawManagerState('Import template failed: not an object.'); return; }}
          if (String(parsed.format || '') && parsed.format !== 'ryurex-chart-template') {{
            _setDrawManagerState('Import template failed: unrecognised format "' + String(parsed.format) + '".');
            return;
          }}
          if (parsed.version && Number(parsed.version) !== 1) {{
            _setDrawManagerState('Import template failed: unsupported version ' + String(parsed.version) + '.');
            return;
          }}
          const rawDrawings = Array.isArray(parsed.drawings) ? parsed.drawings : [];
          const rawIndicators = Array.isArray(parsed.indicators) ? parsed.indicators : [];
          const rawViewport = (parsed.viewport && typeof parsed.viewport === 'object') ? parsed.viewport : null;
          _pushUndoSnapshot('import-full-template');
          if (rawDrawings.length) {{
            const normalized = rawDrawings.map((d, i) => _normalizeImportedDrawing(d, i)).filter((d) => !!d);
            const usedIds = new Set((_layoutState.drawings || []).map((d) => String(d.id || '')));
            const merged = normalized.map((d) => {{
              let id = String(d.id || '');
              while (!id || usedIds.has(id)) id = _generateDrawingId(d.type || 'drawing');
              usedIds.add(id);
              return {{ ...d, id }};
            }});
            _layoutState.drawings = (_layoutState.drawings || []).concat(merged);
          }}
          if (rawIndicators.length) {{
            const knownKeys = new Set((_layoutState.indicators || []).map((ind) => String(ind.key || '')));
            for (const ind of rawIndicators) {{
              if (!ind || typeof ind !== 'object' || !ind.key) continue;
              if (!knownKeys.has(String(ind.key))) {{
                _layoutState.indicators = (_layoutState.indicators || []).concat([ind]);
                knownKeys.add(String(ind.key));
              }}
            }}
          }}
          if (rawViewport) _layoutState.viewport = rawViewport;
          _applyDrawingStateChange(`Template imported: ${{rawDrawings.length}} drawings, ${{rawIndicators.length}} indicators.`);
        }};
        reader.onerror = () => {{
          if (input.parentNode) document.body.removeChild(input);
          _setDrawManagerState('Import template failed: file read error.');
        }};
        reader.readAsText(file);
      }});
      input.click();
    }}

    function importExampleDrawings() {{
      const xs = (_chartSeriesCache.x || []).map((value) => Math.floor(new Date(value).getTime() / 1000)).filter((value) => Number.isFinite(value) && value > 0);
      const mids = (_chartSeriesCache.mid || []).map((value) => Number(value || 0)).filter((value) => Number.isFinite(value) && value > 0);
      if (xs.length < 4 || mids.length < 4) {{
        _setDrawManagerState('Example drawings need chart data first.');
        return;
      }}
      const pickTime = (ratio) => xs[Math.max(0, Math.min(xs.length - 1, Math.floor((xs.length - 1) * ratio)))];
      const minPrice = Math.min(...mids);
      const maxPrice = Math.max(...mids);
      const midPrice = mids[mids.length - 1] || ((minPrice + maxPrice) / 2);
      const span = Math.max(1, maxPrice - minPrice);
      const t0 = pickTime(0.12);
      const t1 = pickTime(0.34);
      const t2 = pickTime(0.56);
      const t3 = pickTime(0.78);
      const examples = [
        {{ ..._newDrawingBase('trendline', {{ time: t0, price: midPrice - (span * 0.18) }}, {{ time: t2, price: midPrice + (span * 0.08) }}, 'trendline'), style: {{ ..._newDrawingBase('trendline', {{ time: t0, price: midPrice }}, {{ time: t2, price: midPrice }}).style, color: '#4da3ff' }} }},
        {{ ..._newDrawingBase('rect', {{ time: t1, price: midPrice - (span * 0.08) }}, {{ time: t2, price: midPrice + (span * 0.04) }}, 'range'), style: {{ ..._newDrawingBase('rect', {{ time: t1, price: midPrice }}, {{ time: t2, price: midPrice }}).style, color: '#ff9f43', fill: 'rgba(255,159,67,0.12)' }} }},
        {{ ..._newDrawingBase('hline', {{ time: t3, price: midPrice + (span * 0.02) }}, null, 'watch level'), style: {{ ..._newDrawingBase('hline', {{ time: t3, price: midPrice }}, null).style, color: '#24d17e' }} }},
        {{ ..._newDrawingBase('vline', {{ time: t2, price: midPrice }}, null, 'event'), style: {{ ..._newDrawingBase('vline', {{ time: t2, price: midPrice }}, null).style, color: '#f7c948' }} }},
        {{ ..._newDrawingBase('fib-lite', {{ time: t0, price: minPrice + (span * 0.10) }}, {{ time: t3, price: maxPrice - (span * 0.05) }}, 'fib'), style: {{ ..._newDrawingBase('fib-lite', {{ time: t0, price: midPrice }}, {{ time: t3, price: midPrice }}).style, color: '#c792ea' }} }},
        {{ ..._newDrawingBase('text', {{ time: t3, price: midPrice + (span * 0.12) }}, null, 'Take note here'), points: [{{ time: _snapTime(t3), price: _snapPrice(midPrice + (span * 0.12)) }}], style: {{ ..._newDrawingBase('text', {{ time: t3, price: midPrice }}, null, 'Take note here').style, color: '#9fb1d6', label: 'Take note here' }} }},
      ];
      const existing = Array.isArray(_layoutState.drawings) ? _layoutState.drawings.slice() : [];
      _pushUndoSnapshot('import-example-drawings');
      _layoutState.drawings = existing.concat(examples);
      _drawManager.selected = new Set(examples.map((drawing) => String(drawing.id || '')));
      _applyDrawingStateChange(`Loaded ${{examples.length}} example drawings.`);
    }}

    function _shapeToDrawing(shape, idx) {{
      const shapeId = String(shape.name || '').trim();
      if (shapeId.endsWith('::helper')) return null;
      const kind = String(shape.type || 'line').toLowerCase();
      const x0 = Math.floor(new Date(shape.x0).getTime() / 1000);
      const x1 = Math.floor(new Date(shape.x1).getTime() / 1000);
      const y0 = Number(shape.y0 || 0);
      const y1 = Number(shape.y1 || 0);
      if (!Number.isFinite(x0) || !Number.isFinite(y0) || y0 <= 0) return null;
      let type = 'trendline';
      if (kind === 'rect') type = 'rect';
      if (kind === 'line' && Number.isFinite(y1) && Math.abs(y1 - y0) < 0.0001) type = 'hline';
      if (kind === 'line' && Number.isFinite(x1) && Math.abs(x1 - x0) <= 1) type = 'vline';
      const existing = (_layoutState.drawings || []).find((d) => String(d.id || '') === shapeId) || (_layoutState.drawings || []).find((d) => String(d.id || '').startsWith(`d-shape-${{idx}}`));
      if (existing?.type) type = String(existing.type);
      return {{
        id: shapeId || existing?.id || `d-shape-${{idx}}`,
        type,
        points: [
          {{ time: _snapTime(x0), price: _snapPrice(y0) }},
          {{ time: _snapTime(Number.isFinite(x1) ? x1 : x0), price: _snapPrice(Number.isFinite(y1) && y1 > 0 ? y1 : y0) }},
        ],
        style: {{
          color: String((shape.line || {{}}).color || '#4da3ff'),
          width: Number((shape.line || {{}}).width || 2),
          dash: String((shape.line || {{}}).dash || 'solid'),
          fill: String(shape.fillcolor || 'transparent'),
          label: String(existing?.style?.label || ''),
        }},
        locked: !!existing?.locked,
        visible: true,
        symbol: _layoutState.activeSymbol,
        timeframe: _layoutState.activeTimeframe,
      }};
    }}

    function _annotationToDrawing(ann, idx) {{
      const annotationId = String(ann.name || '').trim();
      if (annotationId.endsWith('::helper')) return null;
      const ts = Math.floor(new Date(ann.x).getTime() / 1000);
      const price = Number(ann.y || 0);
      if (!Number.isFinite(ts) || !Number.isFinite(price) || price <= 0) return null;
      const existing = (_layoutState.drawings || []).find((d) => String(d.id || '') === annotationId) || (_layoutState.drawings || []).find((d) => String(d.id || '').startsWith(`d-text-${{idx}}`));
      return {{
        id: annotationId || existing?.id || `d-text-${{idx}}`,
        type: 'text',
        points: [{{ time: _snapTime(ts), price: _snapPrice(price) }}],
        style: {{ color: String(ann.font?.color || '#4da3ff'), width: 2, dash: 'solid', fill: 'transparent', label: String(ann.text || '') }},
        locked: !!existing?.locked,
        visible: true,
        symbol: _layoutState.activeSymbol,
        timeframe: _layoutState.activeTimeframe,
      }};
    }}

    function _captureDrawingsFromChart() {{
      const gd = document.getElementById('itemChart');
      if (!gd || !gd.layout || _chartEngine !== 'plotly') return;
      const shapes = Array.isArray(gd.layout.shapes) ? gd.layout.shapes : [];
      const anns = Array.isArray(gd.layout.annotations) ? gd.layout.annotations : [];
      const drawings = [];
      shapes.forEach((shape, idx) => {{
        const d = _shapeToDrawing(shape, idx);
        if (d) drawings.push(d);
      }});
      anns.forEach((ann, idx) => {{
        const d = _annotationToDrawing(ann, idx);
        if (d) drawings.push(d);
      }});
      const preserved = (_layoutState.drawings || []).filter((drawing) => drawing && drawing.visible === false);
      const preservedIds = new Set(preserved.map((drawing) => String(drawing.id || '')));
      _layoutState.drawings = drawings.filter((drawing) => !preservedIds.has(String(drawing.id || ''))).concat(preserved);
      const drawState = document.getElementById('drawState');
      if (drawState) drawState.textContent = `Drawings: ${{_layoutState.drawings.length}}`;
      _refreshDrawingManager();
    }}

    function _fibLevels(a, b) {{
      const low = Math.min(a, b);
      const high = Math.max(a, b);
      const range = high - low;
      return [0, 0.236, 0.382, 0.5, 0.618, 1].map((k) => low + (range * k));
    }}

    function _drawingToHelperShapes(d) {{
      if (String(d?.type || '') !== 'fib-lite') return [];
      const pts = Array.isArray(d.points) ? d.points : [];
      if (pts.length < 2) return [];
      const p0 = pts[0];
      const p1 = pts[1];
      const levels = _fibLevels(Number(p0.price), Number(p1.price));
      const x0 = new Date(Number(Math.min(p0.time, p1.time)) * 1000);
      const x1 = new Date(Number(Math.max(p0.time, p1.time)) * 1000);
      return levels.map((lv, idx) => ({{
        name: `${{String(d.id || '')}}::helper`,
        type: 'line',
        x0,
        y0: lv,
        x1,
        y1: lv,
        line: {{
          color: String(d.style?.color || '#4da3ff'),
          width: idx === 0 || idx === (levels.length - 1) ? Number(d.style?.width || 2) : Math.max(1, Number(d.style?.width || 2) - 1),
          dash: String(d.style?.dash || 'solid'),
        }},
      }}));
    }}

    function _drawingToShape(d) {{
      const points = Array.isArray(d.points) ? d.points : [];
      if (points.length < 1) return null;
      const p0 = points[0];
      const p1 = points[1] || points[0];
      const line = {{
        color: String(d.style?.color || '#4da3ff'),
        width: Number(d.style?.width || 2),
        dash: String(d.style?.dash || 'solid'),
      }};
      const editable = d.locked !== true;
      if (d.type === 'rect') {{
        return {{ name: String(d.id || ''), type: 'rect', x0: new Date(Number(p0.time) * 1000), y0: Number(p0.price), x1: new Date(Number(p1.time) * 1000), y1: Number(p1.price), line, fillcolor: String(d.style?.fill || 'rgba(77,163,255,0.08)'), editable, layer: 'below' }};
      }}
      if (d.type === 'hline') {{
        const t0 = _chartSeriesCache.x?.[0] ? new Date(_chartSeriesCache.x[0]) : new Date(Number(p0.time) * 1000);
        const t1 = _chartSeriesCache.x?.[_chartSeriesCache.x.length - 1] ? new Date(_chartSeriesCache.x[_chartSeriesCache.x.length - 1]) : new Date(Number(p1.time) * 1000);
        return {{ name: String(d.id || ''), type: 'line', x0: t0, y0: Number(p0.price), x1: t1, y1: Number(p0.price), line, editable }};
      }}
      if (d.type === 'vline') {{
        const yMin = Math.min(...(_chartSeriesCache.mid || [Number(p0.price)]));
        const yMax = Math.max(...(_chartSeriesCache.mid || [Number(p0.price)]));
        const t = new Date(Number(p0.time) * 1000);
        return {{ name: String(d.id || ''), type: 'line', x0: t, y0: Math.max(1, yMin), x1: t, y1: Math.max(yMin + 1, yMax), line, editable }};
      }}
      if (d.type === 'fib-lite') {{
        return {{
          name: String(d.id || ''),
          type: 'rect',
          x0: new Date(Number(p0.time) * 1000),
          y0: Number(p0.price),
          x1: new Date(Number(p1.time) * 1000),
          y1: Number(p1.price),
          line,
          fillcolor: 'rgba(0,0,0,0)',
          editable,
          layer: 'below',
        }};
      }}
      if (d.type === 'hband') {{
        const t0 = _chartSeriesCache.x?.[0] ? new Date(_chartSeriesCache.x[0]) : new Date(Number(p0.time) * 1000);
        const t1 = _chartSeriesCache.x?.[_chartSeriesCache.x.length - 1] ? new Date(_chartSeriesCache.x[_chartSeriesCache.x.length - 1]) : new Date(Number(p1.time) * 1000);
        return {{
          name: String(d.id || ''),
          type: 'rect',
          x0: t0,
          y0: Number(Math.min(p0.price, p1.price)),
          x1: t1,
          y1: Number(Math.max(p0.price, p1.price)),
          line: {{ ...line, width: 1 }},
          fillcolor: String(d.style?.fill || 'rgba(77,163,255,0.10)'),
          editable,
          layer: 'below',
        }};
      }}
      if (d.type === 'text') return null;
      return {{ name: String(d.id || ''), type: 'line', x0: new Date(Number(p0.time) * 1000), y0: Number(p0.price), x1: new Date(Number(p1.time) * 1000), y1: Number(p1.price), line, editable }};
    }}

    function _drawingToAnnotations(d) {{
      if (d.type === 'hline') {{
        const points = Array.isArray(d.points) ? d.points : [];
        const p0 = points[0] || null;
        if (!p0) return [];
        const end = _chartSeriesCache.x?.[_chartSeriesCache.x.length - 1] ? new Date(_chartSeriesCache.x[_chartSeriesCache.x.length - 1]) : new Date(Number(p0.time) * 1000);
        return [{{
          name: `${{String(d.id || '')}}::helper`,
          x: end,
          y: Number(p0.price),
          text: _hlineTargetLabel(d),
          showarrow: false,
          xanchor: 'left',
          bgcolor: 'rgba(23,26,33,0.88)',
          bordercolor: String(d.style?.color || '#4da3ff'),
          borderwidth: 1,
          font: {{ color: String(d.style?.color || '#4da3ff'), size: 11 }},
        }}];
      }}
      if (d.type === 'text') {{
        const p = (Array.isArray(d.points) && d.points.length) ? d.points[0] : null;
        if (!p) return [];
        return [{{ name: String(d.id || ''), x: new Date(Number(p.time) * 1000), y: Number(p.price), text: String(d.style?.label || 'note'), showarrow: true, arrowcolor: String(d.style?.color || '#4da3ff'), font: {{ color: String(d.style?.color || '#4da3ff') }} }}];
      }}
      if (d.type === 'fib-lite') {{
        const pts = Array.isArray(d.points) ? d.points : [];
        if (pts.length < 2) return [];
        const p0 = pts[0];
        const p1 = pts[1];
        const levels = _fibLevels(Number(p0.price), Number(p1.price));
        const end = new Date(Number(Math.max(p0.time, p1.time)) * 1000);
        return levels.map((lv, idx) => ({{
          name: `${{String(d.id || '')}}::helper`,
          x: end,
          y: lv,
          text: `fib ${{[0,23.6,38.2,50,61.8,100][idx]}}%`,
          showarrow: false,
          xanchor: 'left',
          font: {{ color: String(d.style?.color || '#4da3ff'), size: 10 }},
        }}));
      }}
      if (d.type === 'pin') {{
        const pts = Array.isArray(d.points) ? d.points : [];
        if (!pts.length) return [];
        const p0 = pts[0];
        const label = String(d?.style?.label || d?.name || 'pin').trim();
        return [{{
          name: String(d.id || ''),
          x: new Date(Number(p0.time) * 1000),
          y: Number(p0.price),
          text: label,
          showarrow: true,
          arrowhead: 6,
          arrowsize: 1,
          arrowwidth: 1.5,
          arrowcolor: String(d.style?.color || '#f7c948'),
          bgcolor: 'rgba(23,26,33,0.92)',
          bordercolor: String(d.style?.color || '#f7c948'),
          borderwidth: 1,
          font: {{ color: String(d.style?.color || '#f7c948'), size: 11 }},
          xanchor: 'left',
        }}];
      }}
      if (d.type === 'vwap-anchor') {{
        const pts = Array.isArray(d.points) ? d.points : [];
        if (!pts.length) return [];
        const p0 = pts[0];
        const label = String(d?.style?.label || 'VWAP');
        const color = String(d?.style?.color || '#ffb84d');
        return [{{
          name: String(d.id || ''),
          x: new Date(Number(p0.time) * 1000),
          y: Number(p0.price),
          text: `${{label}} anchor`,
          showarrow: true,
          arrowhead: 4,
          arrowsize: 1,
          arrowwidth: 1.4,
          arrowcolor: color,
          bgcolor: 'rgba(23,26,33,0.92)',
          bordercolor: color,
          borderwidth: 1,
          font: {{ color, size: 11 }},
          xanchor: 'left',
        }}];
      }}
      return [];
    }}

    function _applyDrawingsToChart() {{
      const drawState = document.getElementById('drawState');
      if (drawState) drawState.textContent = `Drawings: ${{(_layoutState.drawings || []).length}}`;
      _refreshDrawingManager();
      if (_chartEngine !== 'plotly') return;
      const gd = document.getElementById('itemChart');
      if (!gd || !window.Plotly) return;
      const shapes = [];
      const annotations = [];
      for (const d of (_layoutState.drawings || [])) {{
        if (!d || d.visible === false) continue;
        const s = _drawingToShape(d);
        if (s) shapes.push(s);
        const helperShapes = _drawingToHelperShapes(d);
        if (helperShapes && helperShapes.length) shapes.push(...helperShapes);
        const ann = _drawingToAnnotations(d);
        if (ann && ann.length) annotations.push(...ann);
      }}
      const liveMidAnn = _liveMidAnnotation();
      if (liveMidAnn) annotations.push(liveMidAnn);
      _drawManager.captureMuted = true;
      Plotly.relayout(gd, {{ shapes, annotations }})
        .catch(() => {{}})
        .finally(() => {{
          setTimeout(() => {{ _drawManager.captureMuted = false; }}, 0);
        }});
    }}

    function _tvliteLineStyle(dash) {{
      const value = String(dash || 'solid').toLowerCase();
      if (value === 'dot') return 1;
      if (value === 'dash') return 2;
      return 0;
    }}

    function _tvliteVisibleTimeBounds() {{
      const xs = (_chartSeriesCache.x || []).map((value) => Math.floor(new Date(value).getTime() / 1000)).filter((value) => Number.isFinite(value) && value > 0);
      if (!xs.length) {{
        const nowTs = Math.floor(Date.now() / 1000);
        return {{ first: nowTs - 3600, last: nowTs }};
      }}
      return {{ first: xs[0], last: xs[xs.length - 1] }};
    }}

    function _tvlitePriceBounds(fallbackPrice = 1) {{
      const values = (_chartSeriesCache.mid || []).map((value) => Number(value || 0)).filter((value) => Number.isFinite(value) && value > 0);
      if (!values.length) {{
        const base = Math.max(1, Number(fallbackPrice || 1));
        return {{ min: Math.max(1, base * 0.95), max: Math.max(base * 1.05, base + 1) }};
      }}
      return {{ min: Math.min(...values), max: Math.max(...values) }};
    }}

    function _setTvliteRsiPaneVisible(visible) {{
      const host = document.getElementById('itemChartRsi');
      if (!host) return;
      host.style.display = visible ? 'block' : 'none';
      if (!visible) host.innerHTML = '';
    }}

    function _renderTvliteRsiPaneFromTrace(rsiTrace, x) {{
      const rsiHost = document.getElementById('itemChartRsi');
      const hasRsiPane = !!(rsiTrace && Array.isArray(rsiTrace.y));
      _setTvliteRsiPaneVisible(hasRsiPane);
      if (!hasRsiPane || !rsiHost || !_tvlite.chart) {{
        if (typeof _tvlite.rsiChart?.remove === 'function') _tvlite.rsiChart.remove();
        _tvlite.rsiChart = null;
        _tvlite.rsiSeries = null;
        return true;
      }}

      if (typeof _tvlite.rsiChart?.remove === 'function') _tvlite.rsiChart.remove();
      rsiHost.innerHTML = '';
      _tvlite.rsiChart = window.LightweightCharts.createChart(rsiHost, {{
        width: Math.max(320, rsiHost.clientWidth || 960),
        height: Math.max(100, rsiHost.clientHeight || 140),
        layout: {{ background: {{ color: '#171a21' }}, textColor: '#9fb1d6' }},
        grid: {{ vertLines: {{ color: '#222836' }}, horzLines: {{ color: '#222836' }} }},
        timeScale: {{ borderColor: '#2a3244', timeVisible: true, secondsVisible: false }},
        rightPriceScale: {{ borderColor: '#2a3244', autoScale: false }},
        crosshair: {{ mode: 1 }},
      }});
      _tvlite.rsiSeries = _tvlite.rsiChart.addLineSeries({{
        color: String(rsiTrace?.line?.color || '#c792ea'),
        lineWidth: Number(rsiTrace?.line?.width || 2),
      }});
      const rsiData = _traceSeriesToTvlitePoints(x, rsiTrace?.y || []);
      if (rsiData.length) _tvlite.rsiSeries.setData(rsiData);
      try {{
        _tvlite.rsiSeries.applyOptions({{
          priceLineVisible: false,
          lastValueVisible: true,
          autoscaleInfoProvider: () => ({{ priceRange: {{ minValue: 0, maxValue: 100 }} }}),
        }});
      }} catch {{}}
      const upperLine = _tvlite.rsiChart.addLineSeries({{ color: String(rsiTrace?.line?.color || '#ff9f43'), lineWidth: 1, lineStyle: 2 }});
      upperLine.setData(_traceSeriesToTvlitePoints(x, (x || []).map(() => 70)));
      const lowerLine = _tvlite.rsiChart.addLineSeries({{ color: '#24d17e', lineWidth: 1, lineStyle: 2 }});
      lowerLine.setData(_traceSeriesToTvlitePoints(x, (x || []).map(() => 30)));
      _syncTvliteVisibleRange(_tvlite.chart, _tvlite.rsiChart);
      _syncTvliteVisibleRange(_tvlite.rsiChart, _tvlite.chart);
      // Fit sub-pane after creating it so it fills its allocated height
      try {{ _tvlite.rsiChart.timeScale().fitContent(); }} catch {{}}
      return true;
    }}

    function _unbindTvliteResizeBinding() {{
      if (_tvlite.resizeObserver && typeof _tvlite.resizeObserver.disconnect === 'function') {{
        _tvlite.resizeObserver.disconnect();
      }}
      _tvlite.resizeObserver = null;
      if (_tvlite.resizeHandler) {{
        window.removeEventListener('resize', _tvlite.resizeHandler);
      }}
      _tvlite.resizeHandler = null;
    }}

    function _applyTvliteSize(host, rsiHost) {{
      if (_tvlite.chart && host) _tvlite.chart.applyOptions({{ width: Math.max(320, host.clientWidth || 960), height: Math.max(320, host.clientHeight || 560) }});
      if (_tvlite.rsiChart && rsiHost) _tvlite.rsiChart.applyOptions({{ width: Math.max(320, rsiHost.clientWidth || 960), height: Math.max(100, rsiHost.clientHeight || 140) }});
    }}

    function _bindTvliteResizeBinding(host, rsiHost) {{
      _unbindTvliteResizeBinding();
      const run = () => {{
        _applyTvliteSize(host, rsiHost);
      }};
      _tvlite.resizeHandler = run;
      window.addEventListener('resize', run, {{ passive: true }});
      if (typeof ResizeObserver === 'function') {{
        const observer = new ResizeObserver(() => run());
        if (host) observer.observe(host);
        if (rsiHost) observer.observe(rsiHost);
        _tvlite.resizeObserver = observer;
      }}
    }}

    function _syncTvliteVisibleRange(sourceChart, targetChart) {{
      if (!sourceChart || !targetChart || typeof sourceChart.timeScale !== 'function' || typeof targetChart.timeScale !== 'function') return;
      sourceChart.timeScale().subscribeVisibleTimeRangeChange((range) => {{
        if (!range || _tvlite.syncingRange) return;
        _tvlite.syncingRange = true;
        try {{
          targetChart.timeScale().setVisibleRange(range);
        }} catch {{
        }} finally {{
          setTimeout(() => {{ _tvlite.syncingRange = false; }}, 0);
        }}
      }});
    }}

    function _applyTvliteViewportFromState() {{
      if (_chartEngine !== 'tvlite' || !_tvlite.chart) return false;
      const tr = _layoutState.viewport?.time_range;
      if (tr?.from && tr?.to) _tvlite.chart.timeScale().setVisibleRange({{ from: Number(tr.from), to: Number(tr.to) }});
      const pr = _layoutState.viewport?.price_range;
      if (pr?.min && pr?.max) {{
        try {{
          const ps = _tvlite.chart.priceScale('right');
          if (ps && typeof ps.setVisibleRange === 'function') {{
            ps.setVisibleRange({{ from: Number(pr.min), to: Number(pr.max) }});
          }} else {{
            _tvlite.priceSeries.applyOptions({{ priceLineVisible: true, lastValueVisible: true, autoscaleInfoProvider: () => ({{ priceRange: {{ minValue: Number(pr.min), maxValue: Number(pr.max) }} }}) }});
          }}
        }} catch (_e) {{
          _tvlite.priceSeries.applyOptions({{ priceLineVisible: true, lastValueVisible: true, autoscaleInfoProvider: () => ({{ priceRange: {{ minValue: Number(pr.min), maxValue: Number(pr.max) }} }}) }});
        }}
      }}
      return true;
    }}

    async function _applyViewportToCurrentChart() {{
      if (_chartEngine === 'tvlite') return _applyTvliteViewportFromState();
      const tr = _layoutState.viewport?.time_range || {{}};
      const pr = _layoutState.viewport?.price_range || {{}};
      const relayout = {{}};
      if (tr.from && tr.to) relayout['xaxis.range'] = [new Date(Number(tr.from) * 1000), new Date(Number(tr.to) * 1000)];
      if (pr.min && pr.max) relayout['yaxis.range'] = [Number(pr.min), Number(pr.max)];
      if (Object.keys(relayout).length) await Plotly.relayout('itemChart', relayout);
      return true;
    }}

    async function _rerenderPlotlyFromCache() {{
      if (_chartEngine !== 'plotly' || !window.Plotly) return false;
      const payload = _buildCurrentChartPayloadFromCache();
      _setTvliteRsiPaneVisible(false);
      await Plotly.react('itemChart', payload.traces, payload.layout, {{
        responsive: true,
        displaylogo: false,
        scrollZoom: true,
        modeBarButtonsToAdd: ['drawline', 'drawrect', 'eraseshape'],
        edits: {{ shapePosition: true, annotationPosition: true }},
      }});
      _applyDrawingsToChart();
      return true;
    }}

    function _trackTvliteDrawingSeries(series) {{
      if (!series) return series;
      if (!Array.isArray(_tvlite.drawingSeries)) _tvlite.drawingSeries = [];
      _tvlite.drawingSeries.push(series);
      return series;
    }}

    function _trackTvliteDrawingPriceLine(line) {{
      if (!line) return line;
      if (!Array.isArray(_tvlite.drawingPriceLines)) _tvlite.drawingPriceLines = [];
      _tvlite.drawingPriceLines.push(line);
      return line;
    }}

    function _clearTvliteDrawingOverlays() {{
      if (Array.isArray(_tvlite.drawingPriceLines) && _tvlite.priceSeries && typeof _tvlite.priceSeries.removePriceLine === 'function') {{
        for (const line of _tvlite.drawingPriceLines) {{
          try {{ _tvlite.priceSeries.removePriceLine(line); }} catch {{}}
        }}
      }}
      _tvlite.drawingPriceLines = [];
      if (Array.isArray(_tvlite.drawingSeries) && _tvlite.chart && typeof _tvlite.chart.removeSeries === 'function') {{
        for (const series of _tvlite.drawingSeries) {{
          try {{ _tvlite.chart.removeSeries(series); }} catch {{}}
        }}
      }}
      _tvlite.drawingSeries = [];
    }}

    function _appendRectSeriesToTvlite(d, color, points) {{
      if (!_tvlite.chart || points.length < 2 || typeof _tvlite.chart.addAreaSeries !== 'function') return false;
      const p0 = points[0];
      const p1 = points[1];
      const t0 = Number(Math.min(p0.time, p1.time));
      const t1 = Number(Math.max(p0.time, p1.time));
      const y0 = Number(p0.price);
      const y1 = Number(p1.price);
      const top = Math.max(y0, y1);
      const bottom = Math.min(y0, y1);
      const band = _trackTvliteDrawingSeries(_tvlite.chart.addAreaSeries({{
        lineColor: color,
        topColor: String(d.style?.fill || 'rgba(77,163,255,0.12)'),
        bottomColor: String(d.style?.fill || 'rgba(77,163,255,0.12)'),
        lineWidth: Number(d.style?.width || 2),
        lineStyle: _tvliteLineStyle(d.style?.dash),
      }}));
      band.setData([
        {{ time: t0, value: top }},
        {{ time: t1, value: top }},
      ]);
      const floor = _trackTvliteDrawingSeries(_tvlite.chart.addLineSeries({{ color, lineWidth: 1, lineStyle: _tvliteLineStyle(d.style?.dash) }}));
      floor.setData([
        {{ time: t0, value: bottom }},
        {{ time: t1, value: bottom }},
      ]);
      const left = _trackTvliteDrawingSeries(_tvlite.chart.addLineSeries({{ color, lineWidth: 1, lineStyle: _tvliteLineStyle(d.style?.dash) }}));
      left.setData([
        {{ time: t0, value: bottom }},
        {{ time: t0, value: top }},
      ]);
      const right = _trackTvliteDrawingSeries(_tvlite.chart.addLineSeries({{ color, lineWidth: 1, lineStyle: _tvliteLineStyle(d.style?.dash) }}));
      right.setData([
        {{ time: t1, value: bottom }},
        {{ time: t1, value: top }},
      ]);
      return true;
    }}

    function _appendDirectionalLineSeriesToTvlite(d, color, points) {{
      if (!_tvlite.chart || points.length < 2) return false;
      const p0 = points[0];
      const p1 = points[1];
      const t0 = Number(p0.time);
      const t1 = Number(p1.time);
      const y0 = Number(p0.price);
      const y1 = Number(p1.price);
      if (![t0, t1, y0, y1].every((value) => Number.isFinite(value))) return false;
      let endTime = t1;
      let endPrice = y1;
      if (d.type === 'ray') {{
        const bounds = _tvliteVisibleTimeBounds();
        const forward = t1 >= t0;
        endTime = forward ? Math.max(bounds.last, t1) : Math.min(bounds.first, t1);
        if (endTime === t0) endTime = forward ? t0 + 3600 : Math.max(1, t0 - 3600);
        const slope = (y1 - y0) / Math.max(1, (t1 - t0));
        endPrice = y0 + (slope * (endTime - t0));
      }}
      const series = _trackTvliteDrawingSeries(_tvlite.chart.addLineSeries({{ color, lineWidth: Number(d.style?.width || 2), lineStyle: _tvliteLineStyle(d.style?.dash) }}));
      series.setData([
        {{ time: t0, value: y0 }},
        {{ time: endTime, value: endPrice }},
      ]);
      return true;
    }}

    function _appendDrawingSeriesToTvlite() {{
      _clearTvliteDrawingOverlays();
      if (!_tvlite.chart || !_layoutState.drawings?.length) return;
      for (const d of _layoutState.drawings) {{
        if (!d || d.visible === false) continue;
        const p = Array.isArray(d.points) ? d.points : [];
        if (!p.length) continue;
        const color = String(d.style?.color || '#4da3ff');
        if (d.type === 'hline') {{
          if (typeof _tvlite.priceSeries?.createPriceLine === 'function') {{
            _trackTvliteDrawingPriceLine(_tvlite.priceSeries.createPriceLine({{
              price: Number(p[0].price),
              color,
              lineWidth: Number(d.style?.width || 2),
              lineStyle: _tvliteLineStyle(d.style?.dash),
              axisLabelVisible: true,
              title: _hlineTargetLabel(d),
            }}));
          }} else {{
            const s = _trackTvliteDrawingSeries(_tvlite.chart.addLineSeries({{ color, lineWidth: Number(d.style?.width || 2), lineStyle: _tvliteLineStyle(d.style?.dash) }}));
            const first = _chartSeriesCache.x?.[0] ? Math.floor(new Date(_chartSeriesCache.x[0]).getTime() / 1000) : Number(p[0].time);
            const last = _chartSeriesCache.x?.[_chartSeriesCache.x.length - 1] ? Math.floor(new Date(_chartSeriesCache.x[_chartSeriesCache.x.length - 1]).getTime() / 1000) : Number(p[0].time) + 1;
            s.setData([{{ time: first, value: Number(p[0].price) }}, {{ time: last, value: Number(p[0].price) }}]);
          }}
        }} else if (d.type === 'vline') {{
          const t = Number(p[0].time);
          const ymin = Math.min(...(_chartSeriesCache.mid || [Number(p[0].price)]));
          const ymax = Math.max(...(_chartSeriesCache.mid || [Number(p[0].price) + 1]));
          const s = _trackTvliteDrawingSeries(_tvlite.chart.addLineSeries({{ color, lineWidth: Number(d.style?.width || 2), lineStyle: _tvliteLineStyle(d.style?.dash) }}));
          s.setData([{{ time: t, value: Math.max(1, ymin) }}, {{ time: t + 1, value: Math.max(Math.max(1, ymin), ymax) }}]);
        }} else if (d.type === 'rect') {{
          if (_appendRectSeriesToTvlite(d, color, p)) continue;
        }} else if (d.type === 'fib-lite' && p.length >= 2) {{
          const levels = _fibLevels(Number(p[0].price), Number(p[1].price));
          const t0 = Number(Math.min(p[0].time, p[1].time));
          const t1 = Number(Math.max(p[0].time, p[1].time));
          levels.forEach((lv, idx) => {{
            const s = _trackTvliteDrawingSeries(_tvlite.chart.addLineSeries({{ color, lineWidth: idx === 0 || idx === (levels.length - 1) ? Number(d.style?.width || 2) : Math.max(1, Number(d.style?.width || 2) - 1), lineStyle: _tvliteLineStyle(d.style?.dash) }}));
            s.setData([{{ time: t0, value: lv }}, {{ time: t1, value: lv }}]);
          }});
        }} else if ((d.type === 'trendline' || d.type === 'ray') && p.length >= 2) {{
          if (_appendDirectionalLineSeriesToTvlite(d, color, p)) continue;
        }} else if (p.length >= 2) {{
          const s = _trackTvliteDrawingSeries(_tvlite.chart.addLineSeries({{ color, lineWidth: Number(d.style?.width || 2), lineStyle: _tvliteLineStyle(d.style?.dash) }}));
          s.setData([{{ time: Number(p[0].time), value: Number(p[0].price) }}, {{ time: Number(p[1].time), value: Number(p[1].price) }}]);
        }}
      }}
    }}

    function _rerenderTvliteDrawingsOnly() {{
      if (_chartEngine !== 'tvlite' || !_tvlite.chart || !_tvlite.priceSeries) return false;
      _appendDrawingSeriesToTvlite();
      _refreshDrawingManager();
      return true;
    }}

    function toggleDrawSidebar() {{
      const wb = document.getElementById('chartWorkbench');
      const btn = document.getElementById('drawSidebarToggle');
      if (!wb) return;
      const hidden = wb.classList.toggle('sidebar-hidden');
      if (btn) btn.textContent = hidden ? '⊟ Draw' : '⊞ Draw';
    }}

    function setDrawMode(mode) {{
      const drawState = document.getElementById('drawState');
      if (_chartEngine !== 'plotly') {{
        if (drawState) drawState.textContent = `Mode: ${{mode}} (tvlite static mode)`;
        return;
      }}
      const gd = document.getElementById('itemChart');
      if (!gd || !window.Plotly) return;
      Plotly.relayout(gd, {{ dragmode: mode }}).catch(() => {{}});
      if (drawState) drawState.textContent = `Mode: ${{mode}}`;
    }}

    function _pushDrawing(d) {{
      _pushUndoSnapshot('push-drawing');
      _layoutState.drawings.push(d);
      _drawManager.selected.add(String(d.id || ''));
      _applyDrawingStateChange('Drawing added.');
    }}

    function clearDrawings() {{
      if (!(_layoutState.drawings || []).length) return;
      _pushUndoSnapshot('clear-drawings');
      _layoutState.drawings = [];
      _drawManager.selected.clear();
      _applyDrawingStateChange('Drawings cleared.');
    }}

    function addTextDrawing() {{
      const text = window.prompt('Text annotation');
      if (!text) return;
      const t = _lastChartTime();
      const mid = _lastMidPrice();
      _pushDrawing({{ ..._newDrawingBase('text', {{ time: t, price: mid }}, null, String(text).slice(0, 80)), points: [{{ time: _snapTime(t), price: _snapPrice(mid) }}] }});
    }}

    function addHLine() {{
      const p = _lastMidPrice();
      const t = _lastChartTime();
      _pushDrawing(_newDrawingBase('hline', {{ time: t, price: p }}, {{ time: t + 60, price: p }}));
    }}

    function addVLine() {{
      const p = _lastMidPrice();
      const t = _lastChartTime();
      _pushDrawing(_newDrawingBase('vline', {{ time: t, price: p }}, {{ time: t, price: p + 1 }}));
    }}

    function addFibLite() {{
      const p = _lastMidPrice();
      const t = _lastChartTime();
      _pushDrawing(_newDrawingBase('fib-lite', {{ time: t - 3600, price: p * 0.97 }}, {{ time: t, price: p * 1.03 }}));
    }}

    function addPriceBand() {{
      const p = _lastMidPrice();
      const t = _lastChartTime();
      const t0 = _chartSeriesCache.x?.[0] ? Math.floor(new Date(_chartSeriesCache.x[0]).getTime() / 1000) : (t - 86400);
      _pushDrawing(_newDrawingBase('hband', {{ time: t0, price: p * 0.97 }}, {{ time: t, price: p * 1.03 }}));
    }}

    function addPin() {{
      const p = _lastMidPrice();
      const t = _lastChartTime();
      const label = String(window.prompt('Pin note (leave blank to cancel)', 'Note') || '').trim();
      if (!label) return;
      const base = _newDrawingBase('pin', {{ time: t, price: p }}, null, label);
      base.style.label = label.slice(0, 80);
      _pushDrawing(base);
    }}

    function addVwapAnchor() {{
      const p = _lastMidPrice();
      const t = _lastChartTime();
      const label = String(window.prompt('VWAP label', 'VWAP') || 'VWAP').trim().slice(0, 40);
      const base = _newDrawingBase('vwap-anchor', {{ time: t, price: p }}, null, label || 'VWAP');
      base.style.label = label || 'VWAP';
      base.style.color = base.style.color || '#ffb84d';
      _pushDrawing(base);
      _setDrawManagerState('VWAP anchor added.');
    }}

    function selectAllDrawings() {{
      _drawManager.selected = new Set((_layoutState.drawings || []).map((d) => String(d.id || '')));
      _refreshDrawingManager();
    }}

    function deleteSelectedDrawings() {{
      if (!_drawManager.selected.size) return;
      _pushUndoSnapshot('delete-selected-drawings');
      _layoutState.drawings = (_layoutState.drawings || []).filter((d) => !_drawManager.selected.has(String(d.id || '')));
      _drawManager.selected.clear();
      _applyDrawingStateChange('Selected drawings deleted.');
    }}

    function clearDrawingSelection() {{
      if (!_drawManager.selected.size) return;
      _drawManager.selected.clear();
      _refreshDrawingManager();
      _setDrawManagerState('Drawing selection cleared.');
    }}

    function _isEditableElement(target) {{
      if (!target || typeof target !== 'object') return false;
      const tag = String(target.tagName || '').toUpperCase();
      if (target.isContentEditable) return true;
      return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || !!target.closest?.('[contenteditable="true"]');
    }}

    function _handleDrawingShortcut(ev) {{
      if (!ev) return;
      if (_isEditableElement(ev.target)) return;
      const key = String(ev.key || '').toLowerCase();
      const ctrlOrMeta = !!(ev.ctrlKey || ev.metaKey);

      if (key === 'escape') {{
        ev.preventDefault();
        clearDrawingSelection();
        setDrawMode('pan');
        const drawState = document.getElementById('drawState');
        if (drawState) drawState.textContent = 'Draw mode cancelled.';
        return;
      }}

      if ((key === 'delete' || key === 'backspace') && _drawManager.selected.size) {{
        ev.preventDefault();
        deleteSelectedDrawings();
        return;
      }}

      if (ctrlOrMeta && key === 'a') {{
        ev.preventDefault();
        selectAllDrawings();
        _setDrawManagerState(`Selected: ${{_drawManager.selected.size}}`);
        return;
      }}

      if (ctrlOrMeta && key === 'z') {{
        ev.preventDefault();
        if (ev.shiftKey) redoLastDrawingChange();
        else undoLastDrawingChange();
        return;
      }}

      if (ctrlOrMeta && key === 'y') {{
        ev.preventDefault();
        redoLastDrawingChange();
        return;
      }}

      if (ctrlOrMeta && key === '/') {{
        ev.preventDefault();
        showShortcutHelp();
        return;
      }}

      if (ctrlOrMeta || ev.altKey || ev.shiftKey) return;

      if (key === 'g') {{
        ev.preventDefault();
        addHLine();
        setDrawMode('drawline');
        const drawState = document.getElementById('drawState');
        if (drawState) drawState.textContent = 'Shortcut: HLine added (G).';
        return;
      }}

      if (key === 'l') {{
        ev.preventDefault();
        addVLine();
        setDrawMode('drawline');
        const drawState = document.getElementById('drawState');
        if (drawState) drawState.textContent = 'Shortcut: VLine added (L).';
        return;
      }}

      if (key === 't') {{
        ev.preventDefault();
        addTextDrawing();
        return;
      }}

      if (key === 'j' || key === 'k') {{
        ev.preventDefault();
        if (_chartEngine === 'tvlite' && _tvlite.chart) {{
          try {{
            _tvlite.chart.timeScale().scrollLeft(key === 'k' ? 1 : -1);
          }} catch (_e) {{}}
        }} else {{
          const gd = document.getElementById('itemChart');
          if (gd && window.Plotly && gd._fullLayout?.xaxis?.range) {{
            const xs = (_chartSeriesCache.x||[]).map((d) => new Date(d).getTime());
            const barMs = xs.length > 1 ? (xs[xs.length-1] - xs[0]) / (xs.length - 1) : 3600000;
            const delta = key === 'k' ? barMs : -barMs;
            const [x0, x1] = gd._fullLayout.xaxis.range;
            const t0 = new Date(x0).getTime() + delta;
            const t1 = new Date(x1).getTime() + delta;
            Plotly.relayout(gd, {{'xaxis.range': [new Date(t0).toISOString(), new Date(t1).toISOString()]}}).catch(() => {{}});
          }}
        }}
        return;
      }}

      if (key === '[' || key === ']') {{
        ev.preventDefault();
        if (_chartEngine === 'tvlite' && _tvlite.chart) {{
          try {{
            const scale = key === ']' ? 0.8 : 1.25;
            _tvlite.chart.timeScale().applyOptions({{ barSpacing: (_tvlite.chart.timeScale().options().barSpacing || 6) * scale }});
          }} catch (_e) {{}}
        }}
        return;
      }}
    }}

    function toggleGroupLock() {{
      _drawManager.groupLocked = !_drawManager.groupLocked;
      if (_drawManager.selected.size) {{
        _layoutState.drawings = (_layoutState.drawings || []).map((d) => (
          _drawManager.selected.has(String(d.id || '')) ? {{ ...d, locked: _drawManager.groupLocked }} : d
        ));
        if (_chartEngine === 'plotly') _applyDrawingsToChart();
        else refreshCurrentChart();
        queueAutosave();
      }}
      _refreshDrawingManager();
    }}

    function toggleMagnetSnap() {{
      _drawManager.magnetSnap = !_drawManager.magnetSnap;
      _refreshDrawingManager();
    }}

    function _scheduleTvliteRerender() {{
      if (_chartEngine !== 'tvlite') return;
      if (_drawManager.rerenderQueued) {{
        _bumpDrawPerf('queuedSkips', 1);
        return;
      }}
      _drawManager.rerenderQueued = true;
      const run = () => {{
        _drawManager.rerenderQueued = false;
        _recordFrameSample(Date.now());
        _bumpDrawPerf('frameRenders', 1);
        _updateAdaptiveThrottle();
        if (!_rerenderTvliteDrawingsOnly()) _renderChartWithEngine(_tvlite.lastTraces || [], _tvlite.lastLayout || {{}}).catch(() => {{}});
      }};
      if (typeof window.requestAnimationFrame === 'function') {{
        window.requestAnimationFrame(run);
      }} else {{
        setTimeout(run, 16);
      }}
    }}

    function _updateAdaptiveThrottle() {{
      const a = _drawManager.adaptive;
      if (!a || !a.enabled) return;
      const qs = Number(_drawManager.perf.queuedSkips || 0);
      const fr = Number(_drawManager.perf.frameRenders || 0);
      const dqs = qs - Number(a.lastQueuedSkips || 0);
      const dfr = fr - Number(a.lastFrameRenders || 0);
      a.lastQueuedSkips = qs;
      a.lastFrameRenders = fr;
      if (!a.active && dqs >= 4 && dfr <= 1) {{
        a.active = true;
        a.skipCounter = 0;
      }} else if (a.active && dqs <= 1 && dfr >= 2) {{
        a.active = false;
        a.skipCounter = 0;
      }}
    }}

    function _shiftSelectedDrawings(deltaTimeSec, deltaPrice, opts = {{}}) {{
      if (!_drawManager.selected.size) return false;
      const dt = Number(deltaTimeSec || 0);
      const dp = Number(deltaPrice || 0);
      if (!Number.isFinite(dt) || !Number.isFinite(dp)) return false;
      let pushedUndo = false;
      if (opts.captureUndo) pushedUndo = _pushUndoSnapshot(String(opts.undoReason || 'move-drawings'));
      let changed = false;
      _layoutState.drawings = (_layoutState.drawings || []).map((d) => {{
        const id = String(d?.id || '');
        if (!_drawManager.selected.has(id)) return d;
        if (d?.locked) return d;
        const points = Array.isArray(d?.points) ? d.points : [];
        if (!points.length) return d;
        const nextPts = points.map((p) => {{
          const nt = _snapTime(Number(p?.time || 0) + dt);
          const np = _snapPrice(Math.max(1, Number(p?.price || 1) + dp));
          return {{ ...p, time: nt, price: np }};
        }});
        changed = true;
        return {{ ...d, points: nextPts }};
      }});
      if (!changed) {{
        if (pushedUndo) _popUndoSnapshot();
        return false;
      }}
      const shouldRender = opts.rerender !== false;
      const shouldAutosave = opts.autosave !== false;
      if (shouldRender) {{
        if (_chartEngine === 'plotly') _applyDrawingsToChart();
        else _scheduleTvliteRerender();
      }}
      if (shouldAutosave) queueAutosave();
      return true;
    }}

    function nudgeSelectedDrawings(deltaTimeSec, deltaPrice) {{
      _shiftSelectedDrawings(deltaTimeSec, deltaPrice, {{ autosave: true, rerender: true, captureUndo: true, undoReason: 'nudge-drawings' }});
    }}

    function toggleGeResetWindows(enabled) {{
      const gd = document.getElementById('itemChart');
      if (!gd || !window.Plotly) return;
      if (!enabled) {{
        Plotly.relayout(gd, {{ shapes: (gd.layout?.shapes || []).filter((s) => !String(s?.name || '').startsWith('ge-reset-')) }}).catch(() => {{}});
        return;
      }}
      const xs = (_chartSeriesCache.x || []).map((d) => new Date(d).getTime() / 1000).filter((v) => Number.isFinite(v) && v > 0);
      if (!xs.length) return;
      const GE_RESET_SECS = 14400;
      const t0 = xs[0];
      const t1 = xs[xs.length - 1];
      const windowStart = Math.floor(t0 / GE_RESET_SECS) * GE_RESET_SECS;
      const geShapes = [];
      for (let t = windowStart, i = 0; t < t1 + GE_RESET_SECS; t += GE_RESET_SECS, i++) {{
        if (i % 2 !== 0) continue;  // alternate: shade every other window
        const x0 = new Date(t * 1000);
        const x1 = new Date((t + GE_RESET_SECS) * 1000);
        const mids = (_chartSeriesCache.mid || []).map((v) => Number(v || 0)).filter((v) => v > 0);
        const yMin = mids.length ? Math.min(...mids) : 1;
        const yMax = mids.length ? Math.max(...mids) : 2;
        geShapes.push({{
          name: `ge-reset-${{i}}`,
          type: 'rect',
          x0, y0: yMin, x1, y1: yMax,
          line: {{ width: 0 }},
          fillcolor: 'rgba(77,163,255,0.04)',
          layer: 'below',
        }});
      }}
      const existing = (gd.layout?.shapes || []).filter((s) => !String(s?.name || '').startsWith('ge-reset-'));
      Plotly.relayout(gd, {{ shapes: [...existing, ...geShapes] }}).catch(() => {{}});
    }}

    async function addCustomIndicator() {{
      const name = (window.prompt('Custom indicator name') || '').trim();
      if (!name) return;
      const formula = (window.prompt('Custom formula (allow-list chars only)') || '').trim();
      if (!formula) return;
      try {{
        const capability = await _ensureLayoutCapability(false);
        if (!capability.can_write) {{
          const msg = String(capability.message || _layoutAccessMessage());
          _setLayoutStateText(msg, true);
          showToast(msg, 'warn');
          return;
        }}
        const out = await _layoutFetchJson('/api/v1/local/indicator-registry/custom', {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify({{ key: 'CUSTOM', name, formula, defaults: {{}} }}),
        }}, false);
        const body = out.body || {{}};
        if (!out.ok || !body?.success) {{
          _setLayoutStateText('Custom indicator save failed.', true);
          if (_isLayoutPersistenceUnauthorized(out.status)) _disableLayoutPersistence(String(body?.error?.message || _layoutAccessMessage()));
          return;
        }}
        _upsertIndicatorInState({{ id: `i-custom-${{Date.now()}}`, key: 'CUSTOM', enabled: false, source: 'close', params: {{}}, style: {{ color: '#9f7aea', width: 2 }}, pane: 'sub3', custom_formula: formula }});
        queueAutosave();
        _setLayoutStateText('Custom indicator saved.', false);
      }} catch (err) {{
        _setLayoutStateText('Custom indicator error: ' + String(err), true);
      }}
    }}

    function _tvliteTimeToEpoch(raw) {{
      if (typeof raw === 'number' && Number.isFinite(raw)) return Math.floor(raw);
      if (raw && typeof raw === 'object' && Number.isFinite(raw.year) && Number.isFinite(raw.month) && Number.isFinite(raw.day)) {{
        const d = new Date(Number(raw.year), Number(raw.month) - 1, Number(raw.day));
        const ts = Math.floor(d.getTime() / 1000);
        return Number.isFinite(ts) ? ts : NaN;
      }}
      return NaN;
    }}

    function _bindTvliteDragEdit(host) {{
      if (!host || !_tvlite.chart || !_tvlite.priceSeries) return;

      const avgBarSeconds = () => {{
        const xs = _chartSeriesCache.x || [];
        if (xs.length < 2) return 300;
        const t0 = new Date(xs[0]).getTime();
        const t1 = new Date(xs[xs.length - 1]).getTime();
        const bars = Math.max(1, xs.length - 1);
        const sec = Math.floor((t1 - t0) / (bars * 1000));
        return Number.isFinite(sec) && sec > 0 ? sec : 300;
      }};

      const nearestDragTarget = (t, p) => {{
        const drawings = (_layoutState.drawings || []).filter((d) => d && d.visible !== false && d.locked !== true && (d.type === 'hline' || d.type === 'vline'));
        if (!drawings.length) return null;
        const pThreshold = Math.max(1, Number(p || 0) * 0.0035);
        const tThreshold = Math.max(120, avgBarSeconds() * 4);
        let best = null;
        let bestScore = Number.POSITIVE_INFINITY;
        for (const d of drawings) {{
          const p0 = Array.isArray(d.points) ? d.points[0] : null;
          if (!p0) continue;
          if (d.type === 'hline') {{
            const dy = Math.abs(Number(p0.price || 0) - Number(p || 0));
            if (!Number.isFinite(dy) || dy > pThreshold) continue;
            const score = dy / Math.max(1, pThreshold);
            if (score < bestScore) {{
              best = {{ id: String(d.id || ''), type: 'hline' }};
              bestScore = score;
            }}
          }} else if (d.type === 'vline') {{
            const dtAbs = Math.abs(Number(p0.time || 0) - Number(t || 0));
            if (!Number.isFinite(dtAbs) || dtAbs > tThreshold) continue;
            const score = dtAbs / Math.max(1, tThreshold);
            if (score < bestScore) {{
              best = {{ id: String(d.id || ''), type: 'vline' }};
              bestScore = score;
            }}
          }}
        }}
        return best;
      }};

      const readPoint = (ev) => {{
        const rect = host.getBoundingClientRect();
        const x = Number(ev.clientX || 0) - rect.left;
        const y = Number(ev.clientY || 0) - rect.top;
        const tvTime = _tvlite.chart.timeScale().coordinateToTime(x);
        const tvPrice = _tvlite.priceSeries.coordinateToPrice(y);
        const t = _tvliteTimeToEpoch(tvTime);
        const p = Number(tvPrice || 0);
        if (!Number.isFinite(t) || t <= 0 || !Number.isFinite(p) || p <= 0) return null;
        return {{ t, p }};
      }};

      host.onpointerdown = (ev) => {{
        if (_chartEngine !== 'tvlite') return;
        if ((ev.button || 0) !== 0) return;
        const pt = readPoint(ev);
        if (!pt) return;
        let axisLock = '';
        if (!_drawManager.selected.size) {{
          const nearest = nearestDragTarget(pt.t, pt.p);
          if (!nearest || !nearest.id) return;
          _drawManager.selected = new Set([String(nearest.id)]);
          axisLock = nearest.type === 'hline' ? 'price' : 'time';
          _refreshDrawingManager();
        }} else if (_drawManager.selected.size === 1) {{
          const selectedId = Array.from(_drawManager.selected)[0] || '';
          const selected = (_layoutState.drawings || []).find((d) => String(d?.id || '') === String(selectedId));
          if (selected?.type === 'hline') axisLock = 'price';
          else if (selected?.type === 'vline') axisLock = 'time';
        }}
        _drawManager.drag = {{ active: true, startTime: pt.t, startPrice: pt.p, moved: false, undoPushed: false, axisLock }};
        if (typeof host.setPointerCapture === 'function') host.setPointerCapture(ev.pointerId);
      }};

      host.onpointermove = (ev) => {{
        if (!_drawManager.drag?.active) return;
        const pt = readPoint(ev);
        if (!pt) return;
        _bumpDrawPerf('dragEvents', 1);
        let dt = Math.floor(pt.t - Number(_drawManager.drag.startTime || pt.t));
        let dp = Number((pt.p - Number(_drawManager.drag.startPrice || pt.p)).toFixed(2));
        if (_drawManager.drag.axisLock === 'price') dt = 0;
        if (_drawManager.drag.axisLock === 'time') dp = 0;
        if (Math.abs(dt) < 1 && Math.abs(dp) < 0.01) return;

        const ad = _drawManager.adaptive;
        if (ad?.enabled && ad?.active) {{
          ad.skipCounter = Number(ad.skipCounter || 0) + 1;
          if (ad.skipCounter % Number(ad.skipEvery || 2) !== 0) {{
            _setDrawManagerState(`Adaptive throttle hold: dt=${{dt}}s dp=${{dp}}`);
            return;
          }}
        }}

        const moved = _shiftSelectedDrawings(dt, dp, {{ autosave: false, rerender: false, captureUndo: !_drawManager.drag.undoPushed, undoReason: 'drag-drawings' }});
        if (!moved) return;
        _drawManager.drag.undoPushed = true;
        _scheduleTvliteRerender();
        _drawManager.drag.startTime = pt.t;
        _drawManager.drag.startPrice = pt.p;
        _drawManager.drag.moved = true;
        const axisMsg = _drawManager.drag.axisLock ? ` axis=${{_drawManager.drag.axisLock}}` : '';
        _setDrawManagerState(`Dragging selected live: dt=${{dt}}s dp=${{dp}}${{axisMsg}}`);
      }};

      host.onpointerup = (ev) => {{
        if (!_drawManager.drag?.active) return;
        const pt = readPoint(ev);
        const startT = Number(_drawManager.drag.startTime || 0);
        const startP = Number(_drawManager.drag.startPrice || 0);
        const axisLock = String(_drawManager.drag.axisLock || '');
        const movedDuringDrag = !!_drawManager.drag.moved;
        _drawManager.drag = {{ active: false, startTime: 0, startPrice: 0, moved: false, undoPushed: false }};
        if (movedDuringDrag) {{
          queueAutosave();
          _setDrawManagerState('Drag applied live. Autosaved.');
          return;
        }}
        if (!pt) {{
          _refreshDrawingManager();
          return;
        }}
        let dt = Math.floor(pt.t - startT);
        let dp = Number((pt.p - startP).toFixed(2));
        if (axisLock === 'price') dt = 0;
        if (axisLock === 'time') dp = 0;
        if (Math.abs(dt) < 1 && Math.abs(dp) < 0.01) {{
          _refreshDrawingManager();
          return;
        }}
        _shiftSelectedDrawings(dt, dp, {{ autosave: true, rerender: true }});
        _setDrawManagerState(`Drag applied: dt=${{dt}}s dp=${{dp}}`);
      }};

      host.onpointercancel = () => {{
        if (!_drawManager.drag?.active) return;
        _drawManager.drag = {{ active: false, startTime: 0, startPrice: 0, moved: false, undoPushed: false }};
        _refreshDrawingManager();
      }};

      try {{
        if (host._tvliteCrosshairHandler && typeof _tvlite.chart.unsubscribeCrosshairMove === 'function') {{
          _tvlite.chart.unsubscribeCrosshairMove(host._tvliteCrosshairHandler);
        }}
      }} catch {{}}
      host._tvliteCrosshairHandler = (param) => {{
        if (_chartEngine !== 'tvlite' || _drawManager.drag?.active) return;
        const point = param?.point;
        const x = Number(point?.x);
        const y = Number(point?.y);
        if (!Number.isFinite(x) || !Number.isFinite(y)) {{
          host.style.cursor = '';
          return;
        }}
        const t = _tvliteTimeToEpoch(param?.time);
        const p = Number(_tvlite.priceSeries?.coordinateToPrice(y) || 0);
        if (!Number.isFinite(t) || t <= 0 || !Number.isFinite(p) || p <= 0) {{
          host.style.cursor = '';
          return;
        }}
        const nearest = nearestDragTarget(t, p);
        host.style.cursor = nearest ? 'grab' : '';
      }};
      if (typeof _tvlite.chart.subscribeCrosshairMove === 'function') _tvlite.chart.subscribeCrosshairMove(host._tvliteCrosshairHandler);
    }}

    async function _renderChartWithEngine(traces, layout) {{
      _tvlite.lastTraces = Array.isArray(traces) ? traces : [];
      _tvlite.lastLayout = layout || {{}};
      const config = {{
        responsive: true,
        displaylogo: false,
        scrollZoom: true,
        modeBarButtonsToAdd: ['drawline', 'drawrect', 'eraseshape'],
        edits: {{ shapePosition: true, annotationPosition: true }},
      }};
      if (_chartEngine === 'tvlite') {{
        try {{
          if (!window.LightweightCharts) throw new Error('LightweightCharts not loaded');
          const host = document.getElementById('itemChart');
          const rsiHost = document.getElementById('itemChartRsi');
          if (!host) throw new Error('Chart host missing');
          _unbindTvliteResizeBinding();
          _clearTvliteIndicatorOverlays();
          _clearTvliteDrawingOverlays();
          if (typeof _tvlite.chart?.remove === 'function') _tvlite.chart.remove();
          if (typeof _tvlite.rsiChart?.remove === 'function') _tvlite.rsiChart.remove();
          host.innerHTML = '';
          if (rsiHost) rsiHost.innerHTML = '';
          const width = Math.max(320, host.clientWidth || 960);
          const height = Math.max(320, host.clientHeight || 560);

          _tvlite.chart = window.LightweightCharts.createChart(host, {{
            width,
            height,
            layout: {{ background: {{ color: '#171a21' }}, textColor: '#9fb1d6' }},
            grid: {{ vertLines: {{ color: '#222836' }}, horzLines: {{ color: '#222836' }} }},
            timeScale: {{ borderColor: '#2a3244', timeVisible: true, secondsVisible: false }},
            rightPriceScale: {{ borderColor: '#2a3244' }},
            crosshair: {{ mode: 1 }},
          }});

          const _barStyle = String(_layoutState.barStyle || 'line');
          if (_barStyle === 'candle' && typeof _tvlite.chart.addCandlestickSeries === 'function') {{
            _tvlite.priceSeries = _tvlite.chart.addCandlestickSeries({{ upColor: '#24d17e', downColor: '#ff5c7a', borderVisible: false, wickUpColor: '#24d17e', wickDownColor: '#ff5c7a' }});
          }} else if (_barStyle === 'bar' && typeof _tvlite.chart.addBarSeries === 'function') {{
            _tvlite.priceSeries = _tvlite.chart.addBarSeries({{ upColor: '#24d17e', downColor: '#ff5c7a' }});
          }} else if (_barStyle === 'area') {{
            _tvlite.priceSeries = _tvlite.chart.addAreaSeries({{ lineColor: '#4da3ff', topColor: 'rgba(77,163,255,0.28)', bottomColor: 'rgba(77,163,255,0.02)', lineWidth: 2 }});
          }} else {{
            _tvlite.priceSeries = _tvlite.chart.addLineSeries({{ color: '#4da3ff', lineWidth: 2 }});
          }}
          _tvlite.buySeries = _tvlite.chart.addLineSeries({{ color: '{chart_colours.BUY}', lineWidth: 1 }});
          _tvlite.sellSeries = _tvlite.chart.addLineSeries({{ color: '{chart_colours.SELL}', lineWidth: 1 }});
          _tvlite.volumeSeries = _tvlite.chart.addHistogramSeries({{
            priceScaleId: '',
            color: '#4da3ff88',
            priceFormat: {{ type: 'volume' }},
          }});

          const x = _chartSeriesCache.x || [];
          const mid = _chartSeriesCache.mid || [];
          const lowTrace = traces.find((t) => String(t.name || '').toLowerCase().includes('low'));
          const highTrace = traces.find((t) => String(t.name || '').toLowerCase().includes('high'));
          const rsiTrace = traces.find((t) => {{
            const n = String(t.name || '').toLowerCase();
            return n.startsWith('rsi ') || n.startsWith('atr%') || n.startsWith('macd ') || n.startsWith('stochrsi') || n.startsWith('cci ') || n.startsWith('4h cycle') || n.startsWith('stochrsi k');
          }});

          const priceData = [];
          const buyData = [];
          const sellData = [];
          const volumeData = [];
          const useOhlc = _barStyle === 'candle' || _barStyle === 'bar';
          let prevClose = null;

          for (let i = 0; i < x.length; i += 1) {{
            const ts = Math.floor(new Date(x[i]).getTime() / 1000);
            if (!Number.isFinite(ts) || ts <= 0) continue;
            const midVal = Number(mid[i] || 0);
            const lowVal = Number((lowTrace?.y || [])[i] || 0);
            const highVal = Number((highTrace?.y || [])[i] || 0);
            const volVal = Math.max(0, Number((_chartSeriesCache.buyVolume || [])[i] || 0) + Number((_chartSeriesCache.sellVolume || [])[i] || 0));
            if (midVal > 0) {{
              if (useOhlc) {{
                const open = prevClose !== null ? prevClose : midVal;
                const close = midVal;
                const hi = highVal > 0 ? Math.max(highVal, open, close) : Math.max(open, close);
                const lo = lowVal > 0 ? Math.min(lowVal, open, close) : Math.min(open, close);
                priceData.push({{ time: ts, open, high: hi, low: lo, close }});
                prevClose = close;
              }} else {{
                priceData.push({{ time: ts, value: midVal }});
              }}
            }}
            if (lowVal > 0) buyData.push({{ time: ts, value: lowVal }});
            if (highVal > 0) sellData.push({{ time: ts, value: highVal }});
            if (volVal > 0) volumeData.push({{ time: ts, value: volVal, color: '#4da3ff66' }});
          }}

          _tvlite.priceSeries.setData(priceData);
          _tvlite.buySeries.setData(buyData);
          _tvlite.sellSeries.setData(sellData);
          _tvlite.volumeSeries.setData(volumeData);

          _appendIndicatorSeriesToTvlite(traces, x);
          _renderTvliteRsiPaneFromTrace(rsiTrace, x);

          _appendDrawingSeriesToTvlite();
          _applyTvliteMidPriceLine();

          _applyTvliteViewportFromState();

          _tvlite.chart.timeScale().subscribeVisibleTimeRangeChange((range) => {{
            if (!range || _layoutState.applyingRemote) return;
            if (Number.isFinite(range.from) && Number.isFinite(range.to) && range.to > range.from) {{
              _layoutState.viewport = {{ ...(_layoutState.viewport || {{}}), time_range: {{ from: Math.floor(range.from), to: Math.floor(range.to) }} }};
              queueAutosave();
            }}
          }});

          _bindTvliteResizeBinding(host, rsiHost);
          _bindTvliteDragEdit(host);
          _refreshDrawingManager();
          return;
        }} catch (err) {{
          _unbindTvliteResizeBinding();
          _chartEngine = 'plotly';
          _setChartState('fallback_plotly');
          _setLayoutStateText('tvlite unavailable, fallback to plotly.', true);
          _syncEngineUi();
          showToast('tvlite unavailable, fallback to plotly.', 'warn');
        }}
      }}
      _unbindTvliteResizeBinding();
      _setTvliteRsiPaneVisible(false);
      await Plotly.react('itemChart', traces, layout, config);
      _applyDrawingsToChart();
    }}

    function _captureViewportFromRelayout(ev) {{
      if (!ev || _layoutState.applyingRemote) return;
      const keys = Object.keys(ev || {{}});
      const drawingChanged = keys.some((k) => k.startsWith('shapes') || k.startsWith('annotations'));
      if (drawingChanged && !_drawManager.captureMuted) {{
        _pushUndoSnapshot('plotly-relayout');
        _captureDrawingsFromChart();
        // Re-emit shapes + annotations so derived labels (hline price target, fib helpers) refresh
        // against the new prices/times. captureMuted prevents a feedback loop.
        _applyDrawingsToChart();
      }}
      const xr = ev['xaxis.range'] || null;
      const yr = ev['yaxis.range'] || null;
      if (!xr && !yr && !drawingChanged) return;
      const next = {{ ...(_layoutState.viewport || {{}}) }};
      if (xr && xr.length === 2) {{
        const fromTs = Math.floor(new Date(xr[0]).getTime() / 1000);
        const toTs = Math.floor(new Date(xr[1]).getTime() / 1000);
        if (Number.isFinite(fromTs) && Number.isFinite(toTs) && fromTs > 0 && toTs > fromTs) {{
          next.time_range = {{ from: fromTs, to: toTs }};
        }}
      }}
      if (yr && yr.length === 2) {{
        const minP = Number(yr[0]);
        const maxP = Number(yr[1]);
        if (Number.isFinite(minP) && Number.isFinite(maxP) && minP > 0 && maxP > minP) {{
          next.price_range = {{ min: minP, max: maxP }};
        }}
      }}
      _layoutState.viewport = next;
      queueAutosave();
    }}

    async function loadActiveLayout() {{
      _setChartState('loading_layout');
      if (_sharedLayoutSeed && String(_sharedLayoutSeed.timeframe || _layoutState.activeTimeframe) === String(_layoutState.activeTimeframe)) {{
        const sharedLayout = _sharedLayoutSeed;
        _sharedLayoutSeed = null;
        await applyLayoutFromServer(sharedLayout);
        await refreshLayoutList(_layoutState.activeLayoutName);
        _setChartState('ready');
        _setLayoutStateText('Shared layout loaded from URL.', false);
        showToast('Shared layout loaded from URL.', 'success');
        return;
      }}
      const capability = await _ensureLayoutCapability(false);
      if (!capability.can_read) {{
        _restoreUndoHistory();
        await refreshLayoutList(_layoutState.activeLayoutName);
        _disableLayoutPersistence(String(capability.message || _layoutAccessMessage()));
        return;
      }}
      const query = {{
        chart: _layoutState.activeChart,
        symbol: _layoutState.activeSymbol,
        timeframe: _layoutState.activeTimeframe,
        layout_name: _layoutState.activeLayoutName,
      }};
      const out = await getLayout(query);
      if (_isLayoutPersistenceUnauthorized(out.status)) {{
        _restoreUndoHistory();
        await refreshLayoutList(_layoutState.activeLayoutName);
        _disableLayoutPersistence(String(out.body?.error?.message || _layoutAccessMessage()));
        return;
      }}
      if (!out.ok) {{
        _setChartState('save_error');
        _setLayoutStateText('Layout load failed.', true);
        showToast('Layout load failed.', 'error');
        return;
      }}
      if (out.body && out.body.layout) {{
        await applyLayoutFromServer(out.body.layout);
        await refreshLayoutList(_layoutState.activeLayoutName);
        _setChartState('ready');
        _setLayoutStateText('Layout loaded.', false);
      }} else {{
        _restoreUndoHistory();
        await refreshLayoutList(_layoutState.activeLayoutName);
        _setChartState('ready');
        _setLayoutStateText('No saved layout found. Using default view.', false);
      }}
    }}

    function _buildLayoutPayload() {{
      _layoutState.viewport = (typeof _layoutState.viewport === 'object' && _layoutState.viewport) ? _layoutState.viewport : {{}};
      _layoutState.viewport.chart_ui = {{
        show_spread: !!_layoutState.showSpread,
        show_last_point: !!_layoutState.showLastPoint,
        show_rs_updates: !!_layoutState.showRsUpdates,
        show_buy_line: _layoutState.showBuyLine !== false,
        show_sell_line: _layoutState.showSellLine !== false,
        price_view_mode: String(_layoutState.priceViewMode || 'split') === 'weighted' ? 'weighted' : 'split',
        volume_mode: String(_layoutState.volumeMode || 'split') === 'split' ? 'split' : 'total',
        chart_height: Math.max(460, Math.min(900, Number(_layoutState.chartHeight || 640))),
        indicator_opacity: Math.max(0.2, Math.min(1, Number(_layoutState.indicatorOpacity || 0.8))),
        chart_title: String(_layoutState.chartTitle || '').slice(0, 120),
      }};
      return {{
        chart: _layoutState.activeChart,
        symbol: _layoutState.activeSymbol,
        timeframe: _layoutState.activeTimeframe,
        layout_name: _layoutState.activeLayoutName,
        drawings: _layoutState.drawings,
        indicators: _layoutState.indicators,
        viewport: _layoutState.viewport,
        autosave_rev: _layoutState.autosaveRev,
      }};
    }}

    function _buildSharedLayoutEnvelope() {{
      const payload = _buildLayoutPayload();
      return {{
        version: 1,
        chart: payload.chart,
        symbol: payload.symbol,
        timeframe: payload.timeframe,
        layout_name: payload.layout_name,
        drawings: _cloneDrawingPayload(Array.isArray(payload.drawings) ? payload.drawings : []),
        indicators: _cloneDrawingPayload(Array.isArray(payload.indicators) ? payload.indicators : []),
        viewport: (payload.viewport && typeof payload.viewport === 'object') ? _cloneDrawingPayload(payload.viewport) : {{}},
        autosave_rev: Number(payload.autosave_rev || 0) || 0,
      }};
    }}

    function _buildShareUrl() {{
      const envelope = _buildSharedLayoutEnvelope();
      const encoded = _urlSafeBase64Encode(JSON.stringify(envelope));
      const url = new URL(window.location.href);
      url.searchParams.set(_LAYOUT_SHARE_QUERY_KEY, encoded);
      url.hash = `#${{String(envelope.timeframe || _layoutState.activeTimeframe || '1h')}}`;
      return url.toString();
    }}

    function _readSharedLayoutFromUrl() {{
      const raw = String(_initialSearchParams.get(_LAYOUT_SHARE_QUERY_KEY) || '').trim();
      if (!raw) return null;
      try {{
        const parsed = JSON.parse(_urlSafeBase64Decode(raw));
        return _normalizeSharedLayoutPayload(parsed);
      }} catch (_err) {{
        return null;
      }}
    }}

    async function shareActiveLayout() {{
      try {{
        const url = _buildShareUrl();
        if (navigator.clipboard && navigator.clipboard.writeText) {{
          await navigator.clipboard.writeText(url);
          _setLayoutStateText('Share URL copied to clipboard.', false);
          showToast('Share URL copied to clipboard.', 'success');
          return;
        }}
        window.prompt('Copy shared layout URL', url);
        _setLayoutStateText('Share URL ready to copy.', false);
        showToast('Share URL ready to copy.', 'info');
      }} catch (err) {{
        _setLayoutStateText('Share URL build failed: ' + String(err), true);
        showToast('Share URL build failed.', 'error');
      }}
    }}

    async function _saveLayoutInternal(manual = false) {{
      if (!_layoutState.layoutPersistenceAvailable) {{
        _disableLayoutPersistence(_layoutAccessMessage());
        if (manual) showToast(_layoutAccessMessage(), 'warn');
        return;
      }}
      _setChartState('autosaving');
      _setAutosaveBadge('saving', 'Saving...');
      const payload = _buildLayoutPayload();
      const out = await saveLayout(payload, false);
      if (_isLayoutPersistenceUnauthorized(out.status)) {{
        _disableLayoutPersistence(String(out.body?.error?.message || _layoutAccessMessage()));
        if (manual) showToast(_layoutAccessMessage(), 'warn');
        return;
      }}
      if (out.ok && out.body && out.body.success) {{
        _layoutState.autosaveRev = Number(out.body.autosave_rev || _layoutState.autosaveRev || 0);
        await refreshLayoutList(_layoutState.activeLayoutName);
        _setChartState('ready');
        _setLayoutStateText(manual ? 'Layout saved.' : 'Autosaved.', false);
        _setAutosaveBadge('saved', 'Saved ✓');
        return;
      }}
      if (out.status === 409 && out.body && out.body.server_layout) {{
        if (manual) {{
          showToast('Newer layout exists. Review conflict dialog.', 'warn');
          const conflictDetails = (((out.body || {{}}).error || {{}}).details || {{}});
          const resolution = await openConflictDialog(_buildLayoutPayload(), out.body.server_layout, conflictDetails);
          if (resolution === 'server') {{
            await applyLayoutFromServer(out.body.server_layout);
            _setChartState('ready');
            _setLayoutStateText('Loaded latest saved layout.', false);
            _setAutosaveBadge('idle', 'Idle');
            showToast('Loaded latest saved layout.', 'info');
            return;
          }}
          if (resolution === 'overwrite') {{
            const conflictReq = (((out.body || {{}}).error || {{}}).details || {{}}).request_id || '';
            const retryPayload = _buildLayoutPayload();
            retryPayload.conflict_request_id = String(conflictReq || '');
            retryPayload.autosave_rev = Number((((out.body || {{}}).error || {{}}).details || {{}}).server_autosave_rev || _layoutState.autosaveRev || 0) + 1;
            const forced = await saveLayout(retryPayload, true);
            if (forced.ok && forced.body && forced.body.success) {{
              _layoutState.autosaveRev = Number(forced.body.autosave_rev || retryPayload.autosave_rev || 0);
              await refreshLayoutList(_layoutState.activeLayoutName);
              _setChartState('ready');
              _setLayoutStateText('Layout overwritten and saved.', false);
              _setAutosaveBadge('saved', 'Saved ✓');
              showToast('Layout overwritten and saved.', 'success');
              return;
            }}
          }}
          if (resolution === 'merge') {{
            const details = (((out.body || {{}}).error || {{}}).details || {{}});
            const conflictReq = details.request_id || '';
            const retryPayload = _mergeLayoutsKeepAll(_buildLayoutPayload(), out.body.server_layout);
            retryPayload.conflict_request_id = String(conflictReq || '');
            retryPayload.autosave_rev = Number(details.server_autosave_rev || _layoutState.autosaveRev || 0) + 1;
            const forced = await saveLayout(retryPayload, true);
            if (forced.ok && forced.body && forced.body.success) {{
              _layoutState.autosaveRev = Number(forced.body.autosave_rev || retryPayload.autosave_rev || 0);
              await applyLayoutFromServer(retryPayload);
              await refreshLayoutList(_layoutState.activeLayoutName);
              _setChartState('ready');
              _setLayoutStateText('Layouts merged and saved.', false);
              _setAutosaveBadge('saved', 'Saved ✓');
              showToast('Layouts merged and saved.', 'success');
              return;
            }}
          }}
          _setChartState('save_error');
          _setLayoutStateText('Manual save cancelled.', true);
          _setAutosaveBadge('error', 'Save failed ✗');
          showToast('Manual save cancelled.', 'warn');
          return;
        }} else {{
          await applyLayoutFromServer(out.body.server_layout);
          _setChartState('ready');
          _setLayoutStateText('Conflict resolved: loaded latest server layout.', false);
          _setAutosaveBadge('saved', 'Synced ✓');
          showToast('Autosave conflict: loaded latest server layout.', 'warn');
          // Queue autosave so our current state gets persisted after loading server layout
          queueAutosave();
          return;
        }}
      }}
      _setChartState('save_error');
      _setLayoutStateText(manual ? 'Manual save failed.' : 'Autosave failed.', true);
      _setAutosaveBadge('error', 'Save failed ✗');
      showToast(manual ? 'Manual save failed.' : 'Autosave failed.', 'error');
    }}

    function queueAutosave() {{
      if (_layoutState.applyingRemote || !_layoutState.layoutPersistenceAvailable) return;
      if (_layoutState.autosaveTimer) clearTimeout(_layoutState.autosaveTimer);
      _setChartState('ready');
      _setAutosaveBadge('pending', `Queued ${{Math.round(_AUTOSAVE_DEBOUNCE_MS / 1000)}}s`);
      _setLayoutStateText(`Autosave queued (${{Math.round(_AUTOSAVE_DEBOUNCE_MS / 1000)}}s).`, false);
      _layoutState.autosaveTimer = setTimeout(() => {{
        _layoutState.autosaveTimer = null;
        _saveLayoutInternal(false).catch((err) => {{
          _setChartState('save_error');
          _setLayoutStateText('Autosave error: ' + String(err), true);
          _setAutosaveBadge('error', 'Save failed ✗');
          showToast('Autosave error: ' + String(err), 'error');
        }});
      }}, _AUTOSAVE_DEBOUNCE_MS);
    }}

    async function manualSaveLayout() {{
      _layoutState.activeLayoutName = _readLayoutName();
      await _saveLayoutInternal(true);
    }}

    async function reloadActiveLayout() {{
      _layoutState.activeLayoutName = _readLayoutName();
      await loadActiveLayout();
    }}

    function fmt(v) {{
      const n = Number(v || 0);
      return Number.isFinite(n) ? n.toLocaleString() : '0';
    }}

    function fmtGp(v) {{
      const n = Number(v || 0);
      return Number.isFinite(n) && n > 0 ? n.toLocaleString() : '—';
    }}

    function fmtPct(v) {{
      const n = Number(v);
      return Number.isFinite(n) && n > 0 ? `${{n.toFixed(2)}}%` : '—';
    }}

    function setActive(ts) {{
      document.querySelectorAll('.tf-btn').forEach((b) => {{
        b.style.borderColor = (b.dataset.ts === ts) ? '#4da3ff' : '#2a3244';
      }});
      document.getElementById('statTimestep').textContent = ts;
    }}

    function _itemPageHref(name) {{
      const url = new URL('/item/' + encodeURIComponent(String(name || '').trim()), window.location.origin);
      url.searchParams.set('engine', _requestedChartEngine);
      return url.pathname + url.search;
    }}

    function _syncEngineUrl() {{
      const url = new URL(window.location.href);
      url.searchParams.set('engine', 'plotly');
      history.replaceState({{}}, '', url.toString());
    }}

    function _syncEngineUi() {{
      const select = document.getElementById('engineModeSelect');
      const note = document.getElementById('engineFallbackHint');
      if (select) select.value = _requestedChartEngine;
      if (!note) return;
      const isFallback = _requestedChartEngine === 'tvlite' && _chartEngine === 'plotly';
      note.className = isFallback ? 'engine-note fallback' : 'engine-note';
      note.textContent = isFallback
        ? 'Requested tvlite - running plotly fallback'
        : `Requested ${{_requestedChartEngine}} - active ${{_chartEngine}}`;
    }}

    async function setChartEngine(engine) {{
      const safeEngine = (engine === 'tvlite') ? 'tvlite' : 'plotly';
      const previousRequested = _requestedChartEngine;
      const previousActual = _chartEngine;
      _requestedChartEngine = safeEngine;
      _chartEngine = safeEngine;
      _syncEngineUrl();
      _syncEngineUi();
      const shouldReload = previousRequested !== safeEngine || previousActual !== safeEngine || _layoutState.chartState === 'fallback_plotly';
      if (!shouldReload) return;
      _setChartState('init');
      _setLayoutStateText(`Engine: ${{safeEngine}}. Reloading chart...`, false);
      try {{
        await loadItemChart(_currentTs || '1h');
      }} catch (err) {{
        console.warn('tvlite load failed, falling back to plotly:', err);
        _requestedChartEngine = 'tvlite';
        _chartEngine = 'plotly';
        _syncEngineUi();
        _setChartState('fallback_plotly');
        _setLayoutStateText('tvlite failed — running plotly fallback.', true);
        await loadItemChart(_currentTs || '1h');
      }}
    }}

    function openItemFromSearch() {{
      const val = (document.getElementById('itemQuickSearch').value || '').trim();
      if (!val) return;
      window.location.href = _itemPageHref(val);
    }}

    function _prefillAlertForTargetPrice(targetPrice, source = 'HLine') {{
      const price = Math.max(1, Math.round(Number(targetPrice || 0)));
      if (!Number.isFinite(price) || price <= 0) return false;
      document.getElementById('alertPanel').style.display = 'block';
      const buyInput = document.getElementById('alertBuy');
      const sellInput = document.getElementById('alertSell');
      const status = document.getElementById('alertStatus');
      const metrics = _hlineTargetMetrics(price);
      if (buyInput) buyInput.value = '';
      if (sellInput) sellInput.value = '';
      if (price <= metrics.currentPrice) {{
        if (buyInput) buyInput.value = String(price);
      }} else {{
        if (sellInput) sellInput.value = String(price);
      }}
      if (status) {{
        status.textContent = `${{source}} alert ready at ${{fmtGp(price)}} (${{_fmtSignedGp(metrics.deltaGp)}}, ${{_fmtSignedPct(metrics.deltaPct)}}).`;
        status.style.color = '#4da3ff';
      }}
      showToast(`${{source}} alert prefilled at ${{fmtGp(price)}}.`, 'info');
      return true;
    }}

    function setAlertFromDrawingId(id) {{
      const drawing = _findDrawingById(id);
      if (!drawing || String(drawing.type || '') !== 'hline') {{
        _setDrawManagerState('Select an HLine to create an alert.');
        showToast('Select an HLine to create an alert.', 'warn');
        return;
      }}
      const point = Array.isArray(drawing.points) && drawing.points.length ? drawing.points[0] : null;
      const price = Number(point?.price || 0);
      if (!_prefillAlertForTargetPrice(price, 'HLine')) {{
        _setDrawManagerState('HLine alert prefill failed.');
        showToast('HLine alert prefill failed.', 'error');
        return;
      }}
      _setDrawManagerState(`Alert staged from HLine • ${{String(drawing.id || '')}}`);
    }}

    function setAlertFromSelectedHLine() {{
      const drawing = _selectedHLineDrawing();
      if (!drawing) {{
        _setDrawManagerState('Select an HLine to create an alert.');
        showToast('Select an HLine to create an alert.', 'warn');
        return;
      }}
      setAlertFromDrawingId(drawing.id || '');
    }}

    function openAlertPanel() {{
      document.getElementById('alertPanel').style.display = 'block';
      const buyText = (document.getElementById('statBuy').textContent || '0').replace(/,/g, '');
      const sellText = (document.getElementById('statSell').textContent || '0').replace(/,/g, '');
      const buyInput = document.getElementById('alertBuy');
      const sellInput = document.getElementById('alertSell');
      if (buyInput && !buyInput.value && Number(buyText) > 0) buyInput.value = buyText;
      if (sellInput && !sellInput.value && Number(sellText) > 0) sellInput.value = sellText;
    }}

    function closeAlertPanel() {{
      document.getElementById('alertPanel').style.display = 'none';
    }}

    function toggleNotesPanel() {{
      const panel = document.getElementById('notesPanel');
      if (!panel) return;
      const visible = panel.style.display !== 'none';
      panel.style.display = visible ? 'none' : 'block';
      if (!visible) loadItemNote();
    }}

    async function loadItemNote() {{
      try {{
        const headers = _composeSyncHeaders(_readSyncApiKey());
        const res = await fetch(`/api/v1/local/items/${{ITEM_ID}}/note`, {{ headers }});
        if (!res.ok) return;
        const data = await res.json();
        const ta = document.getElementById('itemNoteTextarea');
        if (ta) ta.value = data.note_text || '';
      }} catch (_e) {{}}
    }}

    async function saveItemNote() {{
      const ta = document.getElementById('itemNoteTextarea');
      const note_text = ta ? ta.value : '';
      try {{
        const headers = _composeSyncHeaders(_readSyncApiKey(), {{'Content-Type': 'application/json'}});
        const res = await fetch(`/api/v1/local/items/${{ITEM_ID}}/note`, {{
          method: 'POST',
          headers,
          body: JSON.stringify({{ note_text }})
        }});
        const badge = document.getElementById('notesSavedBadge');
        if (badge) {{
          let ok = false;
          try {{
            const payload = await res.json();
            ok = !!payload?.success;
          }} catch (_pe) {{}}
          badge.textContent = ok ? 'Saved' : 'Error';
          badge.style.display = 'inline';
          setTimeout(() => {{ badge.style.display = 'none'; }}, 2500);
        }}
      }} catch (_e) {{}}
    }}

    function clearItemNote() {{
      const ta = document.getElementById('itemNoteTextarea');
      if (ta) ta.value = '';
    }}

    function toggleAlertHistoryPanel() {{
      const panel = document.getElementById('alertHistoryPanel');
      if (!panel) return;
      const visible = panel.style.display !== 'none';
      panel.style.display = visible ? 'none' : 'block';
      if (!visible) loadAlertHistory();
    }}

    async function loadAlertHistory() {{
      const listEl = document.getElementById('alertHistoryList');
      if (!listEl) return;
      listEl.textContent = 'Loading...';
      try {{
        const headers = _composeSyncHeaders(_readSyncApiKey());
        const res = await fetch(`/api/v1/local/alerts/history?item_id=${{ITEM_ID}}&limit=30`, {{ headers }});
        if (!res.ok) {{ listEl.textContent = 'Failed to load.'; return; }}
        const data = await res.json();
        const items = data.items || [];
        if (!items.length) {{ listEl.textContent = 'No alert history for this item.'; return; }}
        listEl.innerHTML = items.map((r) => {{
          const d = new Date(Number(r.triggered_at || 0) * 1000).toLocaleString();
          const typeLabel = r.alert_type === 'buy' ? 'BUY' : (r.alert_type === 'sell' ? 'SELL' : 'VOL');
          const priceStr = r.price ? ` @ ${{Number(r.price || 0).toLocaleString()}} gp` : '';
          return `<div style="padding:3px 0;border-bottom:1px solid var(--border);">${{typeLabel}}${{priceStr}} | ${{d}}${{r.note ? ' - ' + r.note : ''}}</div>`;
        }}).join('');
      }} catch (_e) {{
        listEl.textContent = 'Network error.';
      }}
    }}

    async function saveItemAlert() {{
      const buyRaw = (document.getElementById('alertBuy').value || '').trim();
      const sellRaw = (document.getElementById('alertSell').value || '').trim();
      const volumeSpike = !!document.getElementById('alertVolumeSpike').checked;
      const notifyOnce = !!document.getElementById('alertNotifyOnce').checked;
      const buyAlert = buyRaw ? parseInt(buyRaw, 10) : null;
      const sellAlert = sellRaw ? parseInt(sellRaw, 10) : null;
      const status = document.getElementById('alertStatus');

      if (!buyAlert && !sellAlert && !volumeSpike) {{
        status.textContent = 'Set at least one condition.';
        status.style.color = '#ff5c7a';
        return;
      }}

      try {{
        const headers = _composeSyncHeaders(_readSyncApiKey(), {{ 'Content-Type': 'application/json' }});
        const res = await fetch('/api/v1/add-alert', {{
          method: 'POST',
          headers,
          body: JSON.stringify({{
            item_name: ITEM_NAME,
            item_id: ITEM_ID,
            buy_alert: buyAlert,
            sell_alert: sellAlert,
            volume_spike: volumeSpike,
            notify_once: notifyOnce,
          }}),
        }});
        const data = await res.json();
        if (data && data.success) {{
          status.textContent = 'Alert saved.';
          status.style.color = '#2ecc71';
          // Log to alert_history
          try {{
            const historyHeaders = _composeSyncHeaders(_readSyncApiKey(), {{'Content-Type': 'application/json'}});
            await fetch('/api/v1/local/alerts/history', {{
              method: 'POST',
              headers: historyHeaders,
              body: JSON.stringify({{
                item_id: ITEM_ID,
                item_name: ITEM_NAME,
                alert_type: buyAlert ? 'buy' : sellAlert ? 'sell' : 'volume_spike',
                price: buyAlert || sellAlert || 0,
                note: 'Set from item page'
              }})
            }});
          }} catch (_he) {{}}
        }} else if (res.status === 401 || res.status === 403) {{
          status.textContent = 'API key required. Use Layout Login first on public pages.';
          status.style.color = '#f7c948';
        }} else {{
          status.textContent = 'Failed: ' + String((data && data.error) || 'unknown error');
          status.style.color = '#ff5c7a';
        }}
      }} catch (err) {{
        status.textContent = 'Network error: ' + String(err);
        status.style.color = '#ff5c7a';
      }}
    }}

    async function loadItemChart(ts, forceReload = false, skipLayoutLoad = false) {{
      const normalizedTs = _normalizeTs(ts);
      _currentTs = normalizedTs;
      _layoutState.activeTimeframe = normalizedTs;
      _layoutState.activeLayoutName = _readLayoutName();
      setActive(normalizedTs);
      const status = document.getElementById('statusLine');
      const placeholder = document.getElementById('chartPlaceholder');
      status.textContent = `Loading ${{normalizedTs}} data...`;
      if (placeholder) {{
        placeholder.style.display = 'flex';
        placeholder.textContent = `Loading ${{normalizedTs}} data\u2026`;
      }}

      try {{
        const cacheBuster = forceReload ? `&_ts=${{Date.now()}}` : '';
        const query = `item_id=${{encodeURIComponent(String(ITEM_ID))}}&item_name=${{encodeURIComponent(ITEM_NAME)}}&timestep=${{encodeURIComponent(normalizedTs)}}${{cacheBuster}}`;
        const urls = [`/api/v1/local/charts?${{query}}`];
        if (!String(window.location.origin || '').includes('127.0.0.1:3420')) {{
          urls.push(`http://127.0.0.1:3420/api/v1/local/charts?${{query}}`);
        }}

        let payload = null;
        let lastErr = null;
        for (const url of urls) {{
          try {{
            const res = await fetch(url, {{ cache: 'no-store' }});
            if (!res.ok) throw new Error(`HTTP ${{res.status}}`);
            payload = await res.json();
            break;
          }} catch (err) {{
            lastErr = err;
          }}
        }}
        if (!payload) throw (lastErr || new Error('Chart endpoint unreachable'));
        const resolvedTs = _normalizeTs(payload.timestep || normalizedTs);
        const timeframeSpec = payload.timeframe_spec || {{}};
        const timeframeMeta = String(timeframeSpec.window_label || resolvedTs);
        _layoutState.activeTimeframeLabel = timeframeMeta;
        loadPairsView(resolvedTs);
        const series = Array.isArray(payload.item_series) ? payload.item_series : [];

        const normalized = series.map((p) => {{
          const lowRaw = Number(p.avg_low || 0);
          const highRaw = Number(p.avg_high || 0);
          const low = Number.isFinite(lowRaw) && lowRaw > 0 ? lowRaw : null;
          const high = Number.isFinite(highRaw) && highRaw > 0 ? highRaw : null;
          const spread = (low !== null && high !== null && high >= low) ? (high - low) : null;
          const buyVolume = Math.max(0, Number(p.low_vol || 0));
          const sellVolume = Math.max(0, Number(p.high_vol || 0));
          const volume = buyVolume + sellVolume;
          return {{
            timestamp: Number(p.timestamp || 0),
            low,
            high,
            spread,
            buyVolume,
            sellVolume,
            volume,
          }};
        }}).filter((p) => Number.isFinite(p.timestamp) && p.timestamp > 0);

        function buildContinuousSeries(points) {{
          let lastLow = null;
          let lastHigh = null;
          return points.map((point) => {{
            if (point.low !== null) lastLow = point.low;
            if (point.high !== null) lastHigh = point.high;
            const chartLow = point.low !== null ? point.low : lastLow;
            const chartHigh = point.high !== null ? point.high : lastHigh;
            const chartSpread = (chartLow !== null && chartHigh !== null && chartHigh >= chartLow)
              ? (chartHigh - chartLow)
              : null;
            return {{
              ...point,
              chartLow,
              chartHigh,
              chartSpread,
            }};
          }}).filter((point) => point.chartLow !== null || point.chartHigh !== null || point.volume > 0);
        }}

        const plotted = buildContinuousSeries(normalized);

        function lastPositive(points, key) {{
          for (let i = points.length - 1; i >= 0; i -= 1) {{
            const value = Number(points[i]?.[key]);
            if (Number.isFinite(value) && value > 0) return value;
          }}
          return 0;
        }}

        if (!plotted.length) {{
          Plotly.react('itemChart', [], {{
            title: `${{ITEM_NAME}} \u2022 ${{timeframeMeta}} (no data)`,
            paper_bgcolor: '#171a21', plot_bgcolor: '#171a21',
            font: {{ color: '#e6ecff' }},
          }}, {{ responsive: true, displaylogo: false }});
          if (placeholder) {{
            placeholder.style.display = 'flex';
            placeholder.textContent = 'No chart data available for this timeframe.';
          }}
          document.getElementById('chartMetaEngine').textContent = _chartEngine;
          document.getElementById('chartMetaTimeframe').textContent = timeframeMeta;
          document.getElementById('chartMetaPoints').textContent = '0';
          document.getElementById('chartMetaLastPoint').dataset.lastPointValue = '\u2014';
          document.getElementById('chartMetaLastPoint').textContent = '\u2014';
          _applyChartUiToggles();
          _syncEngineUi();
          status.textContent = 'No chart data available for this timeframe.';
          return;
        }}

        if (placeholder) placeholder.style.display = 'none';

        const x = plotted.map((p) => new Date((Number(p.timestamp) || 0) * 1000));
        const low = plotted.map((p) => p.chartLow);
        const high = plotted.map((p) => p.chartHigh);
        const mid = plotted.map((p) => {{
          const l = Number(p.chartLow || 0);
          const h = Number(p.chartHigh || 0);
          if (l > 0 && h > 0) return (l + h) / 2;
          return l > 0 ? l : (h > 0 ? h : 0);
        }});
        const spread = plotted.map((p) => p.chartSpread);
        const buyVolume = plotted.map((p) => p.buyVolume);
        const sellVolume = plotted.map((p) => p.sellVolume);
        const volume = plotted.map((p) => p.volume);
        _chartSeriesCache = {{ x, mid, low, high, spread, buyVolume, sellVolume }};

        _ensureDefaultIndicators();
        _updateIndicatorToggleUI();
        if (_chartEngine === 'tvlite' && !skipLayoutLoad) {{
          await loadActiveLayout();
        }}

        const {{ traces, layout }} = _buildCurrentChartPayloadFromCache();

        await _renderChartWithEngine(traces, layout);

        const chartEl = document.getElementById('itemChart');
        if (_chartEngine === 'plotly' && chartEl && !chartEl._layoutRelayoutHook) {{
          chartEl.on('plotly_relayout', _captureViewportFromRelayout);
          chartEl._layoutRelayoutHook = true;
        }}

        if (_chartEngine === 'plotly') {{
          await loadActiveLayout();
          _applyDrawingsToChart();
        }} else {{
          _refreshDrawingManager();
        }}

        const summary = payload.item_summary || {{}};
        const lastIdx = Math.max(plotted.length - 1, 0);
        const liveBuy = Number(summary.buy || lastPositive(plotted, 'low') || 0);
        const liveSell = Number(summary.sell || lastPositive(plotted, 'high') || 0);
        const liveSpread = Number(summary.spread || lastPositive(plotted, 'spread') || Math.max(0, liveSell - liveBuy));
        const liveVolume = Number(summary.volume || lastPositive(plotted, 'volume') || 0);
        const liveRoi = (liveBuy > 0 && liveSpread > 0) ? (liveSpread / liveBuy) * 100 : NaN;

        document.getElementById('statBuy').textContent = fmtGp(liveBuy);
        document.getElementById('statSell').textContent = fmtGp(liveSell);
        document.getElementById('statSpread').textContent = fmtGp(liveSpread);
        document.getElementById('statRoi').textContent = fmtPct(liveRoi);
        document.getElementById('statVolume').textContent = fmtGp(liveVolume);
        document.getElementById('detailBuy').textContent = fmtGp(liveBuy);
        document.getElementById('detailSell').textContent = fmtGp(liveSell);
        document.getElementById('detailSpread').textContent = fmtGp(liveSpread);
        document.getElementById('detailRoi').textContent = fmtPct(liveRoi);
        document.getElementById('detailVolume').textContent = fmtGp(liveVolume);

        const lastPoint = x[lastIdx] instanceof Date && !Number.isNaN(x[lastIdx].getTime()) ? x[lastIdx].toLocaleString() : '\u2014';
        document.getElementById('detailLastPoint').textContent = lastPoint;
        document.getElementById('chartMetaEngine').textContent = _chartEngine;
        document.getElementById('chartMetaTimeframe').textContent = timeframeMeta;
        document.getElementById('chartMetaPoints').textContent = String(plotted.length);
        document.getElementById('chartMetaLastPoint').dataset.lastPointValue = lastPoint;
        document.getElementById('chartMetaLastPoint').textContent = lastPoint;
        _applyChartUiToggles();
        _syncEngineUi();

        if (_requestedChartEngine === 'tvlite' && _chartEngine === 'plotly') _setChartState('fallback_plotly');
        else _setChartState('ready');
        status.textContent = `Loaded ${{plotted.length}} chart points for ${{timeframeMeta}} with continuous price lines.`;
      }} catch (err) {{
        if (placeholder) {{
          placeholder.style.display = 'flex';
          placeholder.textContent = `Chart unavailable. Check local API (127.0.0.1:3420).`;
        }}
        document.getElementById('chartMetaEngine').textContent = _chartEngine;
        document.getElementById('chartMetaTimeframe').textContent = normalizedTs;
        document.getElementById('chartMetaPoints').textContent = '0';
        document.getElementById('chartMetaLastPoint').dataset.lastPointValue = '\u2014';
        document.getElementById('chartMetaLastPoint').textContent = '\u2014';
        _applyChartUiToggles();
        _syncEngineUi();
        status.textContent = `Failed to load chart: ${{err?.message || err}}`;
      }}
    }}

    document.querySelectorAll('.tf-btn').forEach((btn) => {{
      btn.addEventListener('click', () => loadItemChart(btn.dataset.ts || '1h'));
    }});

    let _currentTs = '1h';
    function refreshCurrentChart() {{
      loadItemChart(_currentTs);
    }}

    function forceReloadChart() {{
      loadItemChart(_currentTs, true);
    }}

    function applyChartTitleFromInput() {{
      const input = document.getElementById('chartTitleInput');
      if (!input) return;
      _layoutState.chartTitle = String(input.value || '').trim().slice(0, 120);
      queueAutosave();
      if (_chartEngine === 'plotly') _rerenderPlotlyFromCache().catch(() => refreshCurrentChart());
      else refreshCurrentChart();
    }}

    function setBarStyle(style) {{
      const valid = ['line', 'area', 'candle', 'bar'];
      _layoutState.barStyle = valid.includes(style) ? style : 'line';
      const sel = document.getElementById('barStyleSelect');
      if (sel) sel.value = _layoutState.barStyle;
      queueAutosave();
      // skipLayoutLoad=true so loadActiveLayout() doesn't overwrite barStyle before we render
      loadItemChart(_currentTs, false, true);
      showToast(`Bar style: ${{_layoutState.barStyle}}`, 'info');
    }}

    function editIndicatorStyle() {{ openIndicatorSettings('SMA'); }}

    function openIndicatorSettings(key) {{
      _ensureDefaultIndicators();
      const k = String(key || 'SMA').toUpperCase();
      _syncIndSettingsUI();
      _indSettingsTab(k);
      const dialog = document.getElementById('indSettingsDialog');
      if (!dialog) return;
      dialog.classList.add('open');
      dialog.setAttribute('aria-hidden', 'false');
    }}

    function closeIndicatorSettings() {{
      const dialog = document.getElementById('indSettingsDialog');
      if (!dialog) return;
      dialog.classList.remove('open');
      dialog.setAttribute('aria-hidden', 'true');
    }}

    function _indSettingsTab(key) {{
      const tabs = document.querySelectorAll('#indSettingsTabs .ind-tab-btn');
      tabs.forEach((btn) => {{
        btn.classList.toggle('active', btn.dataset.key === key);
      }});
      document.querySelectorAll('.ind-settings-panel').forEach((p) => p.classList.remove('active'));
      const panel = document.getElementById(`indPanel_${{key}}`);
      if (panel) panel.classList.add('active');
    }}

    function _getIndEl(id) {{ return document.getElementById(id); }}

    function _syncIndSettingsUI() {{
      _ensureDefaultIndicators();
      const get = (key) => _layoutState.indicators.find((it) => String(it?.key || '').toUpperCase() === key) || {{}};
      const setVal = (id, val) => {{ const el = _getIndEl(id); if (el) el.value = val !== undefined && val !== null ? String(val) : el.value; }};
      const setChk = (id, val) => {{ const el = _getIndEl(id); if (el) el.checked = !!val; }};
      const setOpt = (id, val) => {{ const el = _getIndEl(id); if (el && val !== undefined) el.value = String(val); }};
      // SMA
      const sma = get('SMA'); const sp = sma.params || {{}}; const ss = sma.style || {{}};
      setVal('indSMA_length', sp.length || 20); setOpt('indSMA_source', sma.source || 'close');
      setVal('indSMA_offset', sp.offset || 0); setOpt('indSMA_smoothing', sp.smoothing || 'none');
      setOpt('indSMA_timeframe', sp.timeframe || ''); setVal('indSMA_color', ss.color || '#ff5c7a');
      setVal('indSMA_fallingColor', ss.fallingColor || '#24d17e'); setVal('indSMA_width', ss.width || 2); setChk('indSMA_priceLine', ss.priceLine !== false);
      setVal('indSMA_priceLineColor', ss.priceLineColor || ss.color || '#f7c948');
      // SMA2
      const sma2 = get('SMA2'); const sp2 = sma2.params || {{}}; const ss2 = sma2.style || {{}};
      setVal('indSMA2_length', sp2.length || 50); setOpt('indSMA2_source', sma2.source || 'close');
      setVal('indSMA2_offset', sp2.offset || 0); setOpt('indSMA2_smoothing', sp2.smoothing || 'none');
      setOpt('indSMA2_timeframe', sp2.timeframe || ''); setVal('indSMA2_color', ss2.color || '#ff5c7a');
      setVal('indSMA2_fallingColor', ss2.fallingColor || '#24d17e'); setVal('indSMA2_width', ss2.width || 2); setChk('indSMA2_priceLine', ss2.priceLine === true);
      setVal('indSMA2_priceLineColor', ss2.priceLineColor || ss2.color || '#a0d468');
      // EMA
      const ema = get('EMA'); const ep = ema.params || {{}}; const es = ema.style || {{}};
      setVal('indEMA_length', ep.length || 21); setOpt('indEMA_source', ema.source || 'close');
      setVal('indEMA_offset', ep.offset || 0); setOpt('indEMA_smoothing', ep.smoothing || 'none');
      setOpt('indEMA_timeframe', ep.timeframe || ''); setVal('indEMA_color', es.color || '#ff8f4d');
      setVal('indEMA_width', es.width || 2); setChk('indEMA_priceLine', es.priceLine !== false);
      setVal('indEMA_priceLineColor', es.priceLineColor || es.color || '#ff8f4d');
      // RSI
      const rsi = get('RSI'); const rp = rsi.params || {{}}; const rs = rsi.style || {{}};
      setVal('indRSI_length', rp.length || 14); setOpt('indRSI_source', rsi.source || 'close');
      setVal('indRSI_upperBand', rp.upper_band || 70); setVal('indRSI_lowerBand', rp.lower_band || 30);
      setVal('indRSI_color', rs.color || '#c792ea'); setVal('indRSI_width', rs.width || 2);
      setVal('indRSI_upperColor', rs.upperColor || '#ff9f43'); setVal('indRSI_lowerColor', rs.lowerColor || '#24d17e');
      // Adaptive ST
      const ast = get('ADAPTIVE_SUPERTREND'); const ap = ast.params || {{}}; const as2 = ast.style || {{}};
      setVal('indAST_atr_length', ap.atr_length || 10); setVal('indAST_factor', ap.factor || 3);
      setVal('indAST_training_length', ap.training_length || 100);
      setVal('indAST_color', as2.color || '#00ffbb'); setVal('indAST_width', as2.width || 2);
      // 72s HMA
      const ahma = get('ADAPTIVE_HMA_72S'); const ahp = ahma.params || {{}}; const ahs = ahma.style || {{}};
      setOpt('indAHMA_charger', ahp.charger || 'volatility'); setVal('indAHMA_min_length', ahp.min_length || 172);
      setVal('indAHMA_max_length', ahp.max_length || 233);
      setChk('indAHMA_show_signals', ahp.show_signals !== false); setChk('indAHMA_show_minor', ahp.show_minor !== false);
      setVal('indAHMA_color', ahs.color || '#6fbf73'); setVal('indAHMA_bearColor', ahs.bearColor || '#eb4d5c');
      setVal('indAHMA_neutralColor', ahs.neutralColor || '#f2d15f'); setVal('indAHMA_width', ahs.width || 3);
      // ILLIQ
      const illiq = get('ILLIQ_168'); const ilp = illiq.params || {{}}; const ils = illiq.style || {{}};
      setVal('indILLIQ_length', ilp.length || 168); setVal('indILLIQ_quantile', ilp.quantile || 0.75);
      setVal('indILLIQ_color', ils.color || '#4da3ff'); setVal('indILLIQ_width', ils.width || 2);
      // Roll Edge
      const roll = get('ROLL_EDGE_72'); const rlp = roll.params || {{}}; const rls = roll.style || {{}};
      setVal('indROLL_length', rlp.length || 72); setVal('indROLL_min_ratio', rlp.min_ratio || 2.0);
      setVal('indROLL_color', rls.color || '#ff9f43'); setVal('indROLL_width', rls.width || 2);
      // CV Gate
      const cv = get('CV_REGIME_168'); const cvp = cv.params || {{}}; const cvs = cv.style || {{}};
      setVal('indCV_length', cvp.length || 168); setVal('indCV_cv_min', cvp.cv_min || 0.15);
      setVal('indCV_cv_max', cvp.cv_max || 0.6);
      setVal('indCV_color', cvs.color || '#24d17e'); setVal('indCV_width', cvs.width || 2);
      // VWMA
      const vwmaInd = get('VWMA'); const vwmaP = vwmaInd.params || {{}}; const vwmaS = vwmaInd.style || {{}};
      setVal('indVWMA_length', vwmaP.length || 20); setOpt('indVWMA_source', vwmaInd.source || 'close');
      setVal('indVWMA_offset', vwmaP.offset || 0); setVal('indVWMA_color', vwmaS.color || '#00d4ff');
      setVal('indVWMA_width', vwmaS.width || 2);
      // ATR
      const atrInd = get('ATR'); const atrP = atrInd.params || {{}}; const atrS = atrInd.style || {{}};
      setVal('indATR_length', atrP.length || 14); setVal('indATR_color', atrS.color || '#f7c948');
      setVal('indATR_width', atrS.width || 2);
      // MACD
      const macdInd = get('MACD'); const macdP = macdInd.params || {{}}; const macdS = macdInd.style || {{}};
      setVal('indMACD_fast', macdP.fast || 12); setVal('indMACD_slow', macdP.slow || 26);
      setVal('indMACD_signal', macdP.signal || 9); setOpt('indMACD_source', macdInd.source || 'close');
      setVal('indMACD_color', macdS.color || '#4da3ff'); setVal('indMACD_signalColor', macdS.signalColor || '#ff9f43');
      setVal('indMACD_width', macdS.width || 2);
      // Keltner
      const keltInd = get('KELTNER'); const keltP = keltInd.params || {{}}; const keltS = keltInd.style || {{}};
      setVal('indKELT_length', keltP.length || 20); setVal('indKELT_mult', keltP.mult || 2.0);
      setOpt('indKELT_source', keltInd.source || 'close'); setVal('indKELT_upperColor', keltS.color || '#ff9f43');
      setVal('indKELT_lowerColor', keltS.lowerColor || '#ff9f43'); setVal('indKELT_basisColor', keltS.basisColor || '#9fb1d6');
      setVal('indKELT_fillOpacity', keltS.fillOpacity ?? 10); setVal('indKELT_width', keltS.width || 1);
      // StochRSI
      const srInd = get('STOCHRSI'); const srP = srInd.params || {{}}; const srS = srInd.style || {{}};
      setVal('indSR_rsiLen', srP.rsi_length || 14); setVal('indSR_stochLen', srP.stoch_length || 14);
      setVal('indSR_kSmooth', srP.k_smooth || 3); setVal('indSR_dSmooth', srP.d_smooth || 3);
      setVal('indSR_upper', srP.upper_band || 80); setVal('indSR_lower', srP.lower_band || 20);
      setVal('indSR_color', srS.color || '#4da3ff'); setVal('indSR_dColor', srS.dColor || '#ff8f4d');
      setVal('indSR_width', srS.width || 2);
      // Donchian
      const dcInd = get('DONCHIAN'); const dcP = dcInd.params || {{}}; const dcS = dcInd.style || {{}};
      setVal('indDC_length', dcP.length || 20); setVal('indDC_risingColor', dcS.risingColor || '#ff5c7a');
      setVal('indDC_fallingColor', dcS.fallingColor || '#24d17e'); setVal('indDC_midColor', dcS.midColor || '#9fb1d6');
      setVal('indDC_fillOpacity', dcS.fillOpacity ?? 8); setVal('indDC_width', dcS.width || 1);
      // CCI
      const cciInd = get('CCI'); const cciP = cciInd.params || {{}}; const cciS = cciInd.style || {{}};
      setVal('indCCI_length', cciP.length || 20); setVal('indCCI_upper', cciP.upper_band || 100);
      setVal('indCCI_lower', cciP.lower_band ?? -100); setOpt('indCCI_source', cciInd.source || 'close');
      setVal('indCCI_color', cciS.color || '#c792ea'); setVal('indCCI_width', cciS.width || 2);
      // 4h Cycle
      const fhInd = get('FOUR_H_CYCLE'); const fhP = fhInd.params || {{}}; const fhS = fhInd.style || {{}};
      setVal('indFH_length', fhP.length || 16); setVal('indFH_color', fhS.color || '#00ffbb');
      setVal('indFH_width', fhS.width || 2);
    }}

    function applyIndicatorSettings() {{
      _ensureDefaultIndicators();
      const g = (id) => document.getElementById(id);
      const nv = (id, def) => Math.max(0, Number(g(id)?.value) || def);
      const sv = (id) => String(g(id)?.value || '');
      const bv = (id, def) => g(id) ? !!g(id).checked : def;
      const patchInd = (key, patch) => {{
        const idx = _layoutState.indicators.findIndex((it) => String(it?.key || '').toUpperCase() === key);
        if (idx >= 0) _layoutState.indicators[idx] = {{ ..._layoutState.indicators[idx], ...patch }};
      }};
      patchInd('SMA', {{ source: sv('indSMA_source'), params: {{ length: Math.max(2, nv('indSMA_length', 20)), offset: nv('indSMA_offset', 0) - 0, smoothing: sv('indSMA_smoothing'), timeframe: sv('indSMA_timeframe') }}, style: {{ color: sv('indSMA_color') || '#ff5c7a', fallingColor: sv('indSMA_fallingColor') || '#24d17e', width: Math.max(1, Math.min(6, nv('indSMA_width', 2))), priceLine: bv('indSMA_priceLine', true), priceLineColor: sv('indSMA_priceLineColor') || sv('indSMA_color') || '#ff5c7a' }} }});
      patchInd('SMA2', {{ source: sv('indSMA2_source'), params: {{ length: Math.max(2, nv('indSMA2_length', 50)), offset: nv('indSMA2_offset', 0) - 0, smoothing: sv('indSMA2_smoothing'), timeframe: sv('indSMA2_timeframe') }}, style: {{ color: sv('indSMA2_color') || '#ff5c7a', fallingColor: sv('indSMA2_fallingColor') || '#24d17e', width: Math.max(1, Math.min(6, nv('indSMA2_width', 2))), priceLine: bv('indSMA2_priceLine', false), priceLineColor: sv('indSMA2_priceLineColor') || sv('indSMA2_color') || '#ff5c7a' }} }});
      patchInd('EMA', {{ source: sv('indEMA_source'), params: {{ length: Math.max(2, nv('indEMA_length', 21)), offset: nv('indEMA_offset', 0) - 0, smoothing: sv('indEMA_smoothing'), timeframe: sv('indEMA_timeframe') }}, style: {{ color: sv('indEMA_color') || '#ff8f4d', width: Math.max(1, Math.min(6, nv('indEMA_width', 2))), priceLine: bv('indEMA_priceLine', true), priceLineColor: sv('indEMA_priceLineColor') || sv('indEMA_color') || '#ff8f4d' }} }});
      patchInd('RSI', {{ source: sv('indRSI_source'), params: {{ length: Math.max(2, nv('indRSI_length', 14)), upper_band: Math.max(50, Math.min(95, nv('indRSI_upperBand', 70))), lower_band: Math.max(5, Math.min(50, nv('indRSI_lowerBand', 30))) }}, style: {{ color: sv('indRSI_color') || '#c792ea', width: Math.max(1, Math.min(6, nv('indRSI_width', 2))), upperColor: sv('indRSI_upperColor') || '#ff9f43', lowerColor: sv('indRSI_lowerColor') || '#24d17e' }} }});
      patchInd('ADAPTIVE_SUPERTREND', {{ params: {{ atr_length: Math.max(2, nv('indAST_atr_length', 10)), factor: Math.max(0.5, Number(g('indAST_factor')?.value) || 3), training_length: Math.max(20, nv('indAST_training_length', 100)) }}, style: {{ color: sv('indAST_color') || '#00ffbb', width: Math.max(1, Math.min(6, nv('indAST_width', 2))) }} }});
      patchInd('ADAPTIVE_HMA_72S', {{ params: {{ charger: sv('indAHMA_charger') || 'volatility', min_length: Math.max(20, nv('indAHMA_min_length', 172)), max_length: Math.max(20, nv('indAHMA_max_length', 233)), show_signals: bv('indAHMA_show_signals', true), show_minor: bv('indAHMA_show_minor', true) }}, style: {{ color: sv('indAHMA_color') || '#6fbf73', bearColor: sv('indAHMA_bearColor') || '#eb4d5c', neutralColor: sv('indAHMA_neutralColor') || '#f2d15f', width: Math.max(1, Math.min(6, nv('indAHMA_width', 3))) }} }});
      patchInd('ILLIQ_168', {{ params: {{ length: Math.max(10, nv('indILLIQ_length', 168)), quantile: Math.max(0.5, Math.min(0.99, Number(g('indILLIQ_quantile')?.value) || 0.75)) }}, style: {{ color: sv('indILLIQ_color') || '#4da3ff', width: Math.max(1, Math.min(6, nv('indILLIQ_width', 2))) }} }});
      patchInd('ROLL_EDGE_72', {{ params: {{ length: Math.max(10, nv('indROLL_length', 72)), min_ratio: Math.max(0.5, Number(g('indROLL_min_ratio')?.value) || 2.0) }}, style: {{ color: sv('indROLL_color') || '#ff9f43', width: Math.max(1, Math.min(6, nv('indROLL_width', 2))) }} }});
      patchInd('CV_REGIME_168', {{ params: {{ length: Math.max(10, nv('indCV_length', 168)), cv_min: Math.max(0, Number(g('indCV_cv_min')?.value) || 0.15), cv_max: Math.max(0, Number(g('indCV_cv_max')?.value) || 0.6) }}, style: {{ color: sv('indCV_color') || '#24d17e', width: Math.max(1, Math.min(6, nv('indCV_width', 2))) }} }});
      patchInd('VWMA', {{ source: sv('indVWMA_source'), params: {{ length: Math.max(2, nv('indVWMA_length', 20)), offset: nv('indVWMA_offset', 0) - 0 }}, style: {{ color: sv('indVWMA_color') || '#00d4ff', width: Math.max(1, Math.min(6, nv('indVWMA_width', 2))) }} }});
      patchInd('ATR', {{ params: {{ length: Math.max(2, nv('indATR_length', 14)) }}, style: {{ color: sv('indATR_color') || '#f7c948', width: Math.max(1, Math.min(6, nv('indATR_width', 2))) }} }});
      patchInd('MACD', {{ source: sv('indMACD_source'), params: {{ fast: Math.max(2, nv('indMACD_fast', 12)), slow: Math.max(2, nv('indMACD_slow', 26)), signal: Math.max(2, nv('indMACD_signal', 9)) }}, style: {{ color: sv('indMACD_color') || '#4da3ff', signalColor: sv('indMACD_signalColor') || '#ff9f43', width: Math.max(1, Math.min(6, nv('indMACD_width', 2))) }} }});
      patchInd('KELTNER', {{ source: sv('indKELT_source'), params: {{ length: Math.max(2, nv('indKELT_length', 20)), mult: Math.max(0.1, Number(g('indKELT_mult')?.value) || 2.0) }}, style: {{ color: sv('indKELT_upperColor') || '#ff9f43', lowerColor: sv('indKELT_lowerColor') || '#ff9f43', basisColor: sv('indKELT_basisColor') || '#9fb1d6', fillOpacity: Math.max(0, Math.min(100, nv('indKELT_fillOpacity', 10))), width: Math.max(1, Math.min(6, nv('indKELT_width', 1))) }} }});
      patchInd('STOCHRSI', {{ source: sv('indSR_source'), params: {{ rsi_length: Math.max(2, nv('indSR_rsiLen', 14)), stoch_length: Math.max(2, nv('indSR_stochLen', 14)), k_smooth: Math.max(1, nv('indSR_kSmooth', 3)), d_smooth: Math.max(1, nv('indSR_dSmooth', 3)), upper_band: Math.max(50, Math.min(99, nv('indSR_upper', 80))), lower_band: Math.max(1, Math.min(50, nv('indSR_lower', 20))) }}, style: {{ color: sv('indSR_color') || '#4da3ff', dColor: sv('indSR_dColor') || '#ff8f4d', width: Math.max(1, Math.min(6, nv('indSR_width', 2))) }} }});
      patchInd('DONCHIAN', {{ params: {{ length: Math.max(2, nv('indDC_length', 20)) }}, style: {{ risingColor: sv('indDC_risingColor') || '#ff5c7a', fallingColor: sv('indDC_fallingColor') || '#24d17e', midColor: sv('indDC_midColor') || '#9fb1d6', fillOpacity: Math.max(0, Math.min(100, nv('indDC_fillOpacity', 8))), width: Math.max(1, Math.min(6, nv('indDC_width', 1))) }} }});
      patchInd('CCI', {{ source: sv('indCCI_source'), params: {{ length: Math.max(2, nv('indCCI_length', 20)), upper_band: Math.max(50, nv('indCCI_upper', 100)), lower_band: Math.min(-50, -(nv('indCCI_lower', 100))) }}, style: {{ color: sv('indCCI_color') || '#c792ea', width: Math.max(1, Math.min(6, nv('indCCI_width', 2))) }} }});
      patchInd('FOUR_H_CYCLE', {{ params: {{ length: Math.max(4, nv('indFH_length', 16)) }}, style: {{ color: sv('indFH_color') || '#00ffbb', width: Math.max(1, Math.min(6, nv('indFH_width', 2))) }} }});
      _updateIndicatorToggleUI();
      _syncChartSettingsInputs();
      queueAutosave();
      if (_chartEngine === 'plotly') _rerenderPlotlyFromCache().catch(() => refreshCurrentChart());
      else if (!_rerenderTvliteIndicatorOverlaysOnly()) refreshCurrentChart();
      showToast('Indicator settings applied.', 'success');
    }}

    function resetIndicatorToDefaults() {{
      _layoutState.indicators = [];
      _ensureDefaultIndicators();
      _syncIndSettingsUI();
      _updateIndicatorToggleUI();
      queueAutosave();
      showToast('Indicator settings reset to defaults.', 'info');
    }}

    function _getActiveIndKey() {{
      const activeTab = document.querySelector('#indSettingsTabs .ind-tab-btn.active');
      return activeTab ? String(activeTab.dataset.key || '').toUpperCase() : '';
    }}

    const _BUILTIN_IND_KEYS = ['SMA','EMA','BOLLINGER','RSI','ADAPTIVE_SUPERTREND','ADAPTIVE_HMA_72S','ILLIQ_168','ROLL_EDGE_72','CV_REGIME_168'];

    function deleteCurrentIndicator() {{
      const key = _getActiveIndKey();
      if (!key) return;
      if (_BUILTIN_IND_KEYS.includes(key)) {{
        // Built-in: just disable + reset params; re-ensureDefaults will recreate it
        const idx = _layoutState.indicators.findIndex((it) => String(it?.key || '').toUpperCase() === key);
        if (idx >= 0) {{ _layoutState.indicators[idx].enabled = false; }}
        _updateIndicatorToggleUI();
        _syncIndSettingsUI();
        queueAutosave();
        showToast(`${{key}} disabled (built-in indicators cannot be removed).`, 'info');
        return;
      }}
      // Non-built-in (SMA2, CUSTOM, etc.): remove from state array
      const idx = _layoutState.indicators.findIndex((it) => String(it?.key || '').toUpperCase() === key);
      if (idx >= 0) _layoutState.indicators.splice(idx, 1);
      // Remove tab + panel from dialog
      const tabBtn = document.querySelector(`#indSettingsTabs .ind-tab-btn[data-key="${{key}}"]`);
      const panel = document.getElementById(`indPanel_${{key}}`);
      if (tabBtn) tabBtn.remove();
      if (panel) panel.remove();
      // Remove checkbox from #indicatorTools
      const chkId = key === 'SMA2' ? 'indSMA2' : `ind${{key.charAt(0)}}${{key.slice(1).toLowerCase()}}`;
      const chkLabel = document.getElementById(chkId)?.closest('label');
      if (chkLabel) chkLabel.remove();
      // Switch to SMA tab
      _indSettingsTab('SMA');
      _updateIndicatorToggleUI();
      queueAutosave();
      if (_chartEngine === 'plotly') _rerenderPlotlyFromCache().catch(() => refreshCurrentChart());
      else if (!_rerenderTvliteIndicatorOverlaysOnly()) refreshCurrentChart();
      showToast(`${{key}} indicator removed.`, 'success');
    }}

    function exportCurrentIndicatorFormula() {{
      const key = _getActiveIndKey();
      if (!key) return;
      _ensureDefaultIndicators();
      const ind = _layoutState.indicators.find((it) => String(it?.key || '').toUpperCase() === key);
      if (!ind) {{ showToast('Indicator not found.', 'warn'); return; }}
      const exportObj = {{
        key: ind.key,
        name: ind.key,
        source: ind.source || 'close',
        params: ind.params || {{}},
        style: ind.style || {{}},
        pane: ind.pane || 'main',
        formula: ind.custom_formula || '',
      }};
      const json = JSON.stringify(exportObj, null, 2);
      const panel = document.getElementById('indExportPanel');
      const ta = document.getElementById('indExportTextarea');
      if (ta) ta.value = json;
      if (panel) panel.style.display = 'block';
    }}

    function copyIndExportFormula() {{
      const ta = document.getElementById('indExportTextarea');
      if (!ta) return;
      navigator.clipboard.writeText(ta.value).then(() => showToast('Formula copied to clipboard.', 'success')).catch(() => {{
        ta.select();
        document.execCommand('copy');
        showToast('Formula copied.', 'success');
      }});
    }}

    function _setIndicatorColor(key, color) {{
      const idx = _layoutState.indicators.findIndex((it) => String(it?.key || '').toUpperCase() === String(key || '').toUpperCase());
      if (idx < 0) return;
      if (!_layoutState.indicators[idx].style || typeof _layoutState.indicators[idx].style !== 'object') _layoutState.indicators[idx].style = {{}};
      _layoutState.indicators[idx].style.color = String(color || '').trim() || _layoutState.indicators[idx].style.color;
    }}

    function _applyChartHeight() {{
      const chartEl = document.getElementById('itemChart');
      if (!chartEl) return;
      const px = Math.max(460, Math.min(900, Number(_layoutState.chartHeight || 640)));
      chartEl.style.height = `${{px}}px`;
      chartEl.style.minHeight = `${{px}}px`;
      if (_chartEngine === 'plotly' && window.Plotly && typeof window.Plotly.Plots?.resize === 'function') {{
        window.Plotly.Plots.resize(chartEl);
      }}
      if (_chartEngine === 'tvlite' && typeof _resizeTvlite === 'function') _resizeTvlite();
    }}

    function _applyChartUiToggles() {{
      const detailLastPoint = document.getElementById('detailLastPoint');
      if (detailLastPoint && detailLastPoint.parentElement) detailLastPoint.parentElement.style.display = _layoutState.showLastPoint ? '' : 'none';
      const chartMetaLastPoint = document.getElementById('chartMetaLastPoint');
      if (chartMetaLastPoint) {{
        const saved = String(chartMetaLastPoint.dataset.lastPointValue || chartMetaLastPoint.textContent || '—');
        chartMetaLastPoint.textContent = _layoutState.showLastPoint ? saved : 'Hidden';
      }}
      const pairsPanel = document.getElementById('pairsPanel');
      if (pairsPanel) pairsPanel.style.display = _layoutState.showRsUpdates ? '' : 'none';
      _applyChartHeight();
    }}

    function _syncChartSettingsInputs() {{
      const setChartHeight = document.getElementById('setChartHeight');
      const setIndicatorOpacity = document.getElementById('setIndicatorOpacity');
      const setShowSpread = document.getElementById('setShowSpread');
      const setShowLastPoint = document.getElementById('setShowLastPoint');
      const setShowRsUpdates = document.getElementById('setShowRsUpdates');
      const setShowBuyLine = document.getElementById('setShowBuyLine');
      const setShowSellLine = document.getElementById('setShowSellLine');
      const setSplitVolume = document.getElementById('setSplitVolume');
      const setPriceView = document.getElementById('setPriceView');
      if (setChartHeight) setChartHeight.value = String(Math.max(460, Math.min(900, Number(_layoutState.chartHeight || 640))));
      if (setIndicatorOpacity) setIndicatorOpacity.value = String(Math.round(Math.max(0.2, Math.min(1, Number(_layoutState.indicatorOpacity || 0.8))) * 100));
      if (setShowSpread) setShowSpread.checked = !!_layoutState.showSpread;
      if (setShowLastPoint) setShowLastPoint.checked = !!_layoutState.showLastPoint;
      if (setShowRsUpdates) setShowRsUpdates.checked = !!_layoutState.showRsUpdates;
      if (setShowBuyLine) setShowBuyLine.checked = _layoutState.showBuyLine !== false;
      if (setShowSellLine) setShowSellLine.checked = _layoutState.showSellLine !== false;
      if (setSplitVolume) setSplitVolume.checked = String(_layoutState.volumeMode || 'split') === 'split';
      if (setPriceView) setPriceView.value = String(_layoutState.priceViewMode || 'split') === 'weighted' ? 'weighted' : 'split';
      const setShowGeReset = document.getElementById('setShowGeReset');
      const indGeReset = document.getElementById('indGEReset');
      if (setShowGeReset) setShowGeReset.checked = !!(indGeReset && indGeReset.checked);
      const barStyleSel = document.getElementById('barStyleSelect');
      if (barStyleSel) barStyleSel.value = String(_layoutState.barStyle || 'line');
      _ensureDefaultIndicators();
      const sma = _layoutState.indicators.find((it) => String(it?.key || '').toUpperCase() === 'SMA');
      const ema = _layoutState.indicators.find((it) => String(it?.key || '').toUpperCase() === 'EMA');
      const rsi = _layoutState.indicators.find((it) => String(it?.key || '').toUpperCase() === 'RSI');
      const setSmaColor = document.getElementById('setSmaColor');
      const setEmaColor = document.getElementById('setEmaColor');
      const setRsiColor = document.getElementById('setRsiColor');
      if (setSmaColor && sma?.style?.color) setSmaColor.value = String(sma.style.color);
      if (setEmaColor && ema?.style?.color) setEmaColor.value = String(ema.style.color);
      if (setRsiColor && rsi?.style?.color) setRsiColor.value = String(rsi.style.color);
    }}

    function openChartSettings() {{
      _syncChartSettingsInputs();
      const dialog = document.getElementById('chartSettingsDialog');
      if (!dialog) return;
      dialog.classList.add('active');
      dialog.setAttribute('aria-hidden', 'false');
    }}

    function closeChartSettings() {{
      const dialog = document.getElementById('chartSettingsDialog');
      if (!dialog) return;
      dialog.classList.remove('active');
      dialog.setAttribute('aria-hidden', 'true');
    }}

    function applyChartSettings() {{
      const setChartHeight = document.getElementById('setChartHeight');
      const setIndicatorOpacity = document.getElementById('setIndicatorOpacity');
      const setShowSpread = document.getElementById('setShowSpread');
      const setShowLastPoint = document.getElementById('setShowLastPoint');
      const setShowRsUpdates = document.getElementById('setShowRsUpdates');
      const setShowBuyLine = document.getElementById('setShowBuyLine');
      const setShowSellLine = document.getElementById('setShowSellLine');
      const setSplitVolume = document.getElementById('setSplitVolume');
      const setPriceView = document.getElementById('setPriceView');
      const setSmaColor = document.getElementById('setSmaColor');
      const setEmaColor = document.getElementById('setEmaColor');
      const setRsiColor = document.getElementById('setRsiColor');
      _layoutState.chartHeight = Math.max(460, Math.min(900, Number(setChartHeight?.value || _layoutState.chartHeight || 640)));
      _layoutState.indicatorOpacity = Math.max(0.2, Math.min(1, Number(setIndicatorOpacity?.value || 80) / 100));
      _layoutState.showSpread = !!setShowSpread?.checked;
      _layoutState.showLastPoint = !!setShowLastPoint?.checked;
      _layoutState.showRsUpdates = !!setShowRsUpdates?.checked;
      _layoutState.showBuyLine = setShowBuyLine?.checked !== false;
      _layoutState.showSellLine = setShowSellLine?.checked !== false;
      _layoutState.volumeMode = setSplitVolume?.checked ? 'split' : 'total';
      _layoutState.priceViewMode = String(setPriceView?.value || 'split') === 'weighted' ? 'weighted' : 'split';
      const setShowGeReset = document.getElementById('setShowGeReset');
      if (setShowGeReset) {{
        const indGeReset = document.getElementById('indGEReset');
        if (indGeReset) indGeReset.checked = !!setShowGeReset.checked;
        try {{ toggleGeResetWindows(!!setShowGeReset.checked); }} catch {{}}
      }}
      _layoutState.viewport = (typeof _layoutState.viewport === 'object' && _layoutState.viewport) ? _layoutState.viewport : {{}};
      _layoutState.viewport.chart_ui = {{
        show_spread: !!_layoutState.showSpread,
        show_last_point: !!_layoutState.showLastPoint,
        show_rs_updates: !!_layoutState.showRsUpdates,
        show_buy_line: _layoutState.showBuyLine !== false,
        show_sell_line: _layoutState.showSellLine !== false,
        price_view_mode: String(_layoutState.priceViewMode || 'split'),
        volume_mode: String(_layoutState.volumeMode || 'split'),
        chart_height: Math.max(460, Math.min(900, Number(_layoutState.chartHeight || 640))),
        indicator_opacity: Math.max(0.2, Math.min(1, Number(_layoutState.indicatorOpacity || 0.8))),
        chart_title: String(_layoutState.chartTitle || '').slice(0, 120),
        bar_style: String(_layoutState.barStyle || 'line'),
      }};

      _ensureDefaultIndicators();
      _setIndicatorColor('SMA', setSmaColor?.value || '#f7c948');
      _setIndicatorColor('EMA', setEmaColor?.value || '#ff8f4d');
      _setIndicatorColor('RSI', setRsiColor?.value || '#c792ea');

      closeChartSettings();
      _applyChartUiToggles();
      queueAutosave();
      refreshCurrentChart();
      showToast('Chart settings applied.', 'success');
    }}

    function setAllIndicatorsEnabled(enabled) {{
      _ensureDefaultIndicators();
      _layoutState.indicators = (_layoutState.indicators || []).map((indicator) => ({{ ...indicator, enabled: !!enabled }}));
      _updateIndicatorToggleUI();
      _syncChartSettingsInputs();
      queueAutosave();
      refreshCurrentChart();
      showToast(enabled ? 'Indicators enabled.' : 'Indicators disabled.', 'success');
    }}

    function _computeGeTax(price) {{
      const p = Math.floor(Number(price || 0));
      if (!(p >= 50)) return 0;
      return Math.min(Math.floor(p * 0.02), 5000000);
    }}

    function openTaxCalculator() {{
      const dialog = document.getElementById('taxCalcDialog');
      if (!dialog) return;
      dialog.classList.add('active');
      dialog.setAttribute('aria-hidden', 'false');
      recalcTaxCalculator();
    }}

    function closeTaxCalculator() {{
      const dialog = document.getElementById('taxCalcDialog');
      if (!dialog) return;
      dialog.classList.remove('active');
      dialog.setAttribute('aria-hidden', 'true');
    }}

    function recalcTaxCalculator() {{
      const buy = Math.max(1, Math.floor(Number(document.getElementById('taxBuyPrice')?.value || 0)));
      const sell = Math.max(1, Math.floor(Number(document.getElementById('taxSellPrice')?.value || 0)));
      const qty = Math.max(1, Math.floor(Number(document.getElementById('taxQty')?.value || 1)));
      const taxUnit = _computeGeTax(sell);
      const grossUnit = sell - buy;
      const netUnit = grossUnit - taxUnit;
      const grossTotal = grossUnit * qty;
      const taxTotal = taxUnit * qty;
      const netTotal = netUnit * qty;
      const costTotal = buy * qty;
      const revenueTotal = sell * qty;
      const roi = buy > 0 ? (netUnit / buy) * 100 : 0;
      const out = document.getElementById('taxCalcOutput');
      if (!out) return;
      out.textContent = [
        `Buy/unit:   ${{buy.toLocaleString()}} gp`,
        `Sell/unit:  ${{sell.toLocaleString()}} gp`,
        `GE tax/unit:${{taxUnit.toLocaleString()}} gp`,
        `Pre-tax/unit: ${{grossUnit.toLocaleString()}} gp`,
        `Net/unit:   ${{netUnit.toLocaleString()}} gp`,
        `ROI/unit:   ${{roi.toFixed(2)}}%`,
        '---',
        `Quantity:   ${{qty.toLocaleString()}}`,
        `Cost total: ${{costTotal.toLocaleString()}} gp`,
        `Revenue total:${{revenueTotal.toLocaleString()}} gp`,
        `Pre-tax total:${{grossTotal.toLocaleString()}} gp`,
        `Tax total:  ${{taxTotal.toLocaleString()}} gp`,
        `Net total:  ${{netTotal.toLocaleString()}} gp`,
      ].join('\\n');
    }}

    function _scaleCurrentRange(range, factor) {{
      if (!Array.isArray(range) || range.length < 2) return null;
      const t0 = new Date(range[0]).getTime();
      const t1 = new Date(range[1]).getTime();
      if (!Number.isFinite(t0) || !Number.isFinite(t1) || t1 <= t0) return null;
      const mid = (t0 + t1) / 2;
      const half = ((t1 - t0) * factor) / 2;
      return [new Date(mid - half), new Date(mid + half)];
    }}

    function zoomChartIn() {{
      if (_chartEngine !== 'plotly') {{
        showToast('Zoom buttons currently target Plotly mode.', 'info');
        return;
      }}
      const chartEl = document.getElementById('itemChart');
      const currentRange = chartEl?.layout?.xaxis?.range;
      const nextRange = _scaleCurrentRange(currentRange, 0.7);
      if (!nextRange || !window.Plotly) return;
      Plotly.relayout(chartEl, {{ 'xaxis.range': nextRange }});
    }}

    function zoomChartOut() {{
      if (_chartEngine !== 'plotly') {{
        showToast('Zoom buttons currently target Plotly mode.', 'info');
        return;
      }}
      const chartEl = document.getElementById('itemChart');
      const currentRange = chartEl?.layout?.xaxis?.range;
      const nextRange = _scaleCurrentRange(currentRange, 1.35);
      if (!nextRange || !window.Plotly) return;
      Plotly.relayout(chartEl, {{ 'xaxis.range': nextRange }});
    }}

    function resetChartZoom() {{
      if (_chartEngine !== 'plotly' || !window.Plotly) return;
      Plotly.relayout('itemChart', {{ 'xaxis.autorange': true, 'yaxis.autorange': true }});
    }}

    function _pairSignalClass(zScore) {{
      if (!Number.isFinite(zScore)) return 'warn';
      const magnitude = Math.abs(zScore);
      if (magnitude >= 2.0) return 'good';
      if (magnitude >= 1.5) return 'warn';
      return 'bad';
    }}

    function _fmtPairNumber(value, digits = 2) {{
      const num = Number(value);
      if (!Number.isFinite(num)) return '—';
      return num.toFixed(digits);
    }}

    function _fmtPairHours(value) {{
      const num = Number(value);
      if (!Number.isFinite(num) || num <= 0) return '—';
      if (num >= 24) return `${{(num / 24).toFixed(1)}}d`;
      return `${{num.toFixed(1)}}h`;
    }}

    function _pairItemHref(name) {{
      return `/item/${{encodeURIComponent(String(name || ''))}}`;
    }}

    function _updatePairOverlayMeta() {{
      const el = document.getElementById('pairOverlayMeta');
      if (!el) return;
      if (_pairOverlay.enabled && (_pairOverlay.mid || []).length) {{
        const safeName = String(_pairOverlay.itemName || `ID ${{_pairOverlay.itemId || 0}}`);
        el.innerHTML = `Pair Overlay <strong>${{safeName}}</strong>`;
      }} else {{
        el.innerHTML = 'Pair Overlay <strong>Off</strong>';
      }}
    }}

    async function setPairOverlay(itemId, itemName) {{
      const idNum = Number(itemId || 0);
      if (!Number.isFinite(idNum) || idNum <= 0) {{
        showToast('Invalid pair item ID.', 'warn');
        return;
      }}
      try {{
        const ts = _normalizeTs(_currentTs || '1h');
        const pairName = String(itemName || 'Pair Item');
        const query = `focus_item_id=${{encodeURIComponent(String(ITEM_ID))}}&pair_item_id=${{encodeURIComponent(String(idNum))}}&focus_item_name=${{encodeURIComponent(String(ITEM_NAME))}}&pair_item_name=${{encodeURIComponent(pairName)}}&timestep=${{encodeURIComponent(ts)}}`;
        const urls = [`/api/v1/local/chart/pair?${{query}}`];
        if (!String(window.location.origin || '').includes('127.0.0.1:3420')) {{
          urls.push(`http://127.0.0.1:3420/api/v1/local/chart/pair?${{query}}`);
        }}
        let payload = null;
        let lastErr = null;
        for (const url of urls) {{
          try {{
            const res = await fetch(url, {{ cache: 'no-store' }});
            if (!res.ok) throw new Error(`HTTP ${{res.status}}`);
            payload = await res.json();
            break;
          }} catch (err) {{
            lastErr = err;
          }}
        }}
        if (!payload) throw (lastErr || new Error('pair chart fetch failed'));
        const pairSeries = Array.isArray(payload?.pair?.item_series) ? payload.pair.item_series : [];
        const x = [];
        const mid = [];
        pairSeries.forEach((p) => {{
          const tsSec = Number(p.timestamp || 0);
          const low = Number(p.avg_low || 0);
          const high = Number(p.avg_high || 0);
          if (!Number.isFinite(tsSec) || tsSec <= 0) return;
          const v = (low > 0 && high > 0) ? ((low + high) / 2) : (low > 0 ? low : (high > 0 ? high : 0));
          if (!(v > 0)) return;
          x.push(new Date(tsSec * 1000));
          mid.push(v);
        }});
        if (!mid.length) throw new Error('No pair chart points');
        _pairOverlay = {{ enabled: true, itemId: idNum, itemName: String(itemName || payload?.pair?.item_name || `ID ${{idNum}}`), x, mid }};
        _updatePairOverlayMeta();
        const {{ traces, layout }} = _buildCurrentChartPayloadFromCache();
        await _renderChartWithEngine(traces, layout);
        if (_chartEngine === 'plotly') _applyDrawingsToChart();
        showToast('Pair overlay enabled.', 'success');
      }} catch (err) {{
        showToast(`Pair overlay failed: ${{String(err?.message || err)}}`, 'error');
      }}
    }}

    async function setPairOverlayFromPrompt() {{
      const raw = String(window.prompt('Pair item ID to overlay') || '').trim();
      if (!raw) return;
      const idNum = Number(raw);
      if (!Number.isFinite(idNum) || idNum <= 0) {{
        showToast('Invalid pair item ID.', 'warn');
        return;
      }}
      await setPairOverlay(idNum, `ID ${{idNum}}`);
    }}

    async function clearPairOverlay() {{
      _pairOverlay = {{ enabled: false, itemId: 0, itemName: '', x: [], mid: [] }};
      _updatePairOverlayMeta();
      const {{ traces, layout }} = _buildCurrentChartPayloadFromCache();
      await _renderChartWithEngine(traces, layout);
      if (_chartEngine === 'plotly') _applyDrawingsToChart();
    }}

    async function loadPairsView(ts) {{
      const pairsSummary = document.getElementById('pairsSummary');
      const pairsStatus = document.getElementById('pairsStatus');
      const pairsBody = document.getElementById('pairsTableBody');
      if (!pairsSummary || !pairsStatus || !pairsBody) return;

      const normalizedTs = _normalizeTs(ts || _currentTs || '1h');
      pairsSummary.textContent = 'Loading curated pair relationships…';
      pairsStatus.textContent = `Scanning pairs for ${{normalizedTs}}…`;
      pairsBody.innerHTML = '<tr><td colspan="6" class="small">Loading pair analysis…</td></tr>';

      try {{
        const query = `item_id=${{encodeURIComponent(String(ITEM_ID))}}&item_name=${{encodeURIComponent(ITEM_NAME)}}&timestep=${{encodeURIComponent(normalizedTs)}}&max_pairs=4`;
        const urls = [`/api/v1/local/pairs?${{query}}`];
        if (!String(window.location.origin || '').includes('127.0.0.1:3420')) {{
          urls.push(`http://127.0.0.1:3420/api/v1/local/pairs?${{query}}`);
        }}

        let payload = null;
        let lastErr = null;
        for (const url of urls) {{
          try {{
            const res = await fetch(url, {{ cache: 'no-store' }});
            if (!res.ok) throw new Error(`HTTP ${{res.status}}`);
            payload = await res.json();
            break;
          }} catch (err) {{
            lastErr = err;
          }}
        }}
        if (!payload) throw (lastErr || new Error('Pairs endpoint unreachable'));

        const rows = Array.isArray(payload.rows) ? payload.rows : [];
        const summary = payload.summary || {{}};
        const candidateCount = Number(summary.candidate_count || rows.length || 0);
        const actionableCount = Number(summary.tradeable_count || 0);
        const bestSignal = String(summary.best_signal || 'No pair signal available');
        pairsSummary.textContent = `${{candidateCount}} curated pair${{candidateCount === 1 ? '' : 's'}} • ${{actionableCount}} actionable • ${{bestSignal}}`;

        if (!rows.length) {{
          pairsBody.innerHTML = '<tr><td colspan="6" class="small">No curated pair configured for this item yet.</td></tr>';
          pairsStatus.textContent = payload.error ? `Pairs unavailable: ${{payload.error}}` : 'No curated pair configured for this item.';
          return;
        }}

        pairsBody.innerHTML = rows.map((row) => {{
          const pairName = String(row.pair_name || `${{ITEM_NAME}} pair`);
          const otherName = String(row.other_item_name || 'Other leg');
          const zScore = Number(row.z_score);
          const signalClass = _pairSignalClass(zScore);
          const focusAction = String(row.focus_action || 'Watch');
          const rationale = String(row.rationale || '');
          return `
            <tr>
              <td>
                <div><a href="${{_pairItemHref(otherName)}}" style="color:inherit;text-decoration:none;">${{pairName}}</a></div>
                <div class="small">${{otherName}} • ${{rationale}}</div>
              </td>
              <td>
                <span class="signal-badge ${{signalClass}}">${{focusAction}}</span>
                <button type="button" style="margin-left:6px;padding:2px 6px;font-size:.72rem;" onclick="setPairOverlay(${{Number(row.other_item_id || 0)}}, '${{String(otherName).replace(/'/g, "&#39;")}}')">Overlay</button>
              </td>
              <td class="mono">${{_fmtPairNumber(zScore, 2)}}</td>
              <td class="mono">${{_fmtPairNumber(row.beta, 3)}}</td>
              <td class="mono">${{_fmtPairHours(row.half_life_hours)}}</td>
              <td class="mono">${{_fmtPairNumber(row.cointegration_pvalue, 3)}}</td>
            </tr>`;
        }}).join('');
        pairsStatus.textContent = `Pairs ready for ${{normalizedTs}}.`;
      }} catch (err) {{
        pairsSummary.textContent = 'Pairs unavailable';
        pairsStatus.textContent = `Failed to load pairs: ${{err?.message || err}}`;
        pairsBody.innerHTML = '<tr><td colspan="6" class="small">Pair analysis unavailable.</td></tr>';
      }}
    }}

    function refreshPairsView() {{
      loadPairsView(_currentTs || '1h');
    }}

    async function exportChartScreenshot() {{
      const chartEl = document.getElementById('itemChart');
      if (!chartEl) {{
        _setLayoutStateText('Screenshot export failed: chart missing.', true);
        showToast('Screenshot export failed.', 'error');
        return;
      }}

      const safeName = String(ITEM_NAME || 'item')
        .replace(/[^A-Za-z0-9._-]+/g, '-')
        .replace(/^-+|-+$/g, '')
        .slice(0, 80) || 'item';
      const filename = `${{safeName}}-${{_currentTs}}-${{_chartEngine}}.png`;

      try {{
        if (_chartEngine === 'plotly' && window.Plotly && typeof Plotly.downloadImage === 'function' && chartEl.data) {{
          await Plotly.downloadImage(chartEl, {{
            format: 'png',
            filename: filename.replace(/\\.png$/i, ''),
            width: Math.max(1280, Number(chartEl.clientWidth || 1280)),
            height: Math.max(720, Number(chartEl.clientHeight || 720)),
            scale: Math.max(2, Number(window.devicePixelRatio || 1)),
          }});
          _setLayoutStateText('Screenshot exported.', false);
          showToast('Screenshot exported.', 'success');
          return;
        }}

        if (window.html2canvas) {{
          const target = document.querySelector('.chart-outer') || chartEl;
          const canvas = await window.html2canvas(target, {{
            backgroundColor: '#171a21',
            scale: Math.max(2, Number(window.devicePixelRatio || 1)),
            useCORS: true,
            logging: false,
          }});
          const link = document.createElement('a');
          link.href = canvas.toDataURL('image/png');
          link.download = filename;
          document.body.appendChild(link);
          link.click();
          link.remove();
          _setLayoutStateText('Screenshot exported.', false);
          showToast('Screenshot exported.', 'success');
          return;
        }}

        throw new Error('html2canvas unavailable');
      }} catch (err) {{
        _setLayoutStateText('Screenshot export failed: ' + String(err), true);
        showToast('Screenshot export failed.', 'error');
      }}
    }}

    // ── Search autocomplete with icons + presets ──────────────────────────
    let _allItems = null;
    async function _loadItemList() {{
      if (_allItems !== null) return _allItems;
      try {{
        const r = await fetch('/api/v1/local/item-list');
        if (!r.ok) throw new Error('no list');
        const d = await r.json();
        _allItems = Array.isArray(d.items) ? d.items : [];
      }} catch {{ _allItems = []; }}
      return _allItems;
    }}

    function _spriteUrl(itemId) {{
      if (!itemId) return '';
      return '/assets/favicon-96x96.png';
    }}

    function _isFav(name) {{
      return _getFavNames().some(f => f.toLowerCase() === (name || '').toLowerCase());
    }}
    function _updateStarBtn() {{
      const btn = document.getElementById('heroStarBtn');
      if (!btn) return;
      const fav = _isFav(ITEM_NAME);
      btn.textContent = fav ? '⭐' : '☆';
      btn.title = fav ? 'Remove from Favorites' : 'Add to Favorites';
      btn.classList.toggle('starred', fav);
    }}
    async function _syncFavs(updated) {{
      localStorage.setItem('ryurex_lp_favorites', JSON.stringify(updated));
      _updateStarBtn();
      try {{ await fetch('/api/v1/local/favorites', {{ method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify({{favorites:updated}}) }}); }} catch {{}}
    }}
    async function toggleCurrentFav() {{
      const favs = _getFavNames();
      const lower = ITEM_NAME.toLowerCase();
      const updated = favs.some(f => f.toLowerCase() === lower)
        ? favs.filter(f => f.toLowerCase() !== lower)
        : [...favs, ITEM_NAME];
      await _syncFavs(updated);
    }}
    async function toggleSearchFav(ev, name, itemId) {{
      ev.stopPropagation(); ev.preventDefault();
      const favs = _getFavNames();
      const lower = (name || '').toLowerCase();
      const updated = favs.some(f => f.toLowerCase() === lower)
        ? favs.filter(f => f.toLowerCase() !== lower)
        : [...favs, name];
      await _syncFavs(updated);
      const starEl = ev.currentTarget;
      starEl.textContent = updated.some(f => f.toLowerCase() === lower) ? '⭐' : '☆';
      starEl.classList.toggle('starred', updated.some(f => f.toLowerCase() === lower));
    }}

    function _renderDropItems(hits, activePreset) {{
      if (!hits.length) {{ _searchDrop.style.display = 'none'; return; }}
      const favSet = new Set(_getFavNames().map(f => f.toLowerCase()));
      _searchDrop.innerHTML = hits.map(it => {{
        const sprite = _spriteUrl(it.item_id);
        const imgHtml = sprite
          ? `<img class="s-icon" src="${{sprite}}" alt="" onerror="this.style.opacity='0'" />`
          : `<span class="s-icon"></span>`;
        const meta = it.item_id ? `<span class="s-meta">#${{it.item_id}}</span>` : '';
        const isFavRow = favSet.has((it.name || '').toLowerCase());
        const starHtml = `<button class="s-star${{isFavRow ? ' starred' : ''}}" data-name="${{(it.name||'').replace(/"/g,'&quot;')}}" data-id="${{it.item_id||0}}" title="${{isFavRow?'Remove from':'Add to'}} Favorites">${{isFavRow?'⭐':'☆'}}</button>`;
        return `<div class='s-item' data-name="${{(it.name || '').replace(/"/g,'&quot;')}}" data-id="${{it.item_id || 0}}">${{imgHtml}}<span>${{it.name || ('Item ' + it.item_id)}}</span>${{meta}}${{starHtml}}</div>`;
      }}).join('');
      _searchDrop.querySelectorAll('.s-item').forEach(el => {{
        el.addEventListener('mousedown', (ev) => {{
          if (ev.target.classList.contains('s-star')) return;
          ev.preventDefault();
          window.location.href = _itemPageHref(el.dataset.name);
        }});
      }});
      _searchDrop.querySelectorAll('.s-star').forEach(btn => {{
        btn.addEventListener('mousedown', (ev) => toggleSearchFav(ev, btn.dataset.name, Number(btn.dataset.id || 0)));
      }});
      _searchDrop.style.display = 'block';
    }}

    const _searchInput = document.getElementById('itemQuickSearch');
    const _searchDrop = document.getElementById('searchDropdown');

    async function _onSearchInput() {{
      const q = (_searchInput.value || '').trim().toLowerCase();
      document.querySelectorAll('.preset-btn').forEach(b => b.classList.remove('active'));
      if (q.length < 2) {{ _searchDrop.style.display = 'none'; return; }}
      const items = await _loadItemList();
      const hits = items.filter(it => (it.name || '').toLowerCase().includes(q) || String(it.item_id || '').includes(q)).slice(0, 14);
      _renderDropItems(hits, null);
    }}

    // ── Preset logic ───────────────────────────────────────────────────────
    function _getRecent() {{
      try {{ return JSON.parse(localStorage.getItem('ryurex_item_recent') || '[]'); }} catch {{ return []; }}
    }}
    function _addRecent(name, itemId) {{
      if (!name) return;
      let hist = _getRecent().filter(r => r.name !== name);
      hist.unshift({{ name, item_id: itemId || 0 }});
      localStorage.setItem('ryurex_item_recent', JSON.stringify(hist.slice(0, 20)));
    }}
    function _getFavNames() {{
      try {{ return JSON.parse(localStorage.getItem('ryurex_lp_favorites') || '[]'); }} catch {{ return []; }}
    }}

    async function _showPreset(preset) {{
      await _loadItemList();
      document.querySelectorAll('.preset-btn').forEach(b => b.classList.toggle('active', b.dataset.preset === preset));
      _searchInput.value = '';
      if (preset === 'clear') {{
        _searchDrop.innerHTML = '';
        _searchDrop.style.display = 'none';
        document.querySelectorAll('.preset-btn').forEach(b => b.classList.remove('active'));
        _searchInput.blur();
        return;
      }}
      let hits = [];
      if (preset === 'recent') {{
        hits = _getRecent();
      }} else if (preset === 'favorites') {{
        const favNames = _getFavNames();
        if (favNames.length) {{
          const nameSet = new Set(favNames.map(n => n.toLowerCase()));
          hits = (_allItems || []).filter(it => nameSet.has((it.name || '').toLowerCase()));
          // ensure all favs appear even if not in wiki mapping
          const inList = new Set(hits.map(h => h.name.toLowerCase()));
          for (const n of favNames) if (!inList.has(n.toLowerCase())) hits.push({{ name: n, item_id: 0 }});
        }}
        if (!hits.length) {{
          _searchDrop.innerHTML = '<div class="s-item" style="color:var(--muted);">No favorites yet — star items in Live Prices</div>';
          _searchDrop.style.display = 'block'; return;
        }}
      }} else if (preset === 'snapshots') {{
        try {{
          const r = await fetch('/api/v1/local/item-list');
          const d = await r.json();
          // item-list includes snapshot items; filter those that have local data
          hits = (d.items || []).filter(it => it.item_id > 0).slice(0, 25);
        }} catch {{ hits = []; }}
      }}
      _renderDropItems(hits.slice(0, 20), preset);
    }}

    document.querySelectorAll('.preset-btn').forEach(btn => {{
      btn.addEventListener('click', (ev) => {{
        ev.preventDefault();
        ev.stopPropagation();
        _showPreset(btn.dataset.preset);
      }});
    }});

    if (_searchInput) {{
      _searchInput.addEventListener('input', _onSearchInput);
      _searchInput.addEventListener('keydown', (ev) => {{
        if (ev.key === 'Enter') openItemFromSearch();
        if (ev.key === 'Escape') {{ _searchDrop.style.display = 'none'; document.querySelectorAll('.preset-btn').forEach(b=>b.classList.remove('active')); }}
      }});
      _searchInput.addEventListener('focus', async () => {{
        if (!_searchInput.value && _getRecent().length) _showPreset('recent');
      }});
      _searchInput.addEventListener('blur', () => setTimeout(() => {{ _searchDrop.style.display = 'none'; }}, 160));
    }}

    _reflowChartWorkbench();
    _applyChartUiToggles();

    const _smaToggle = document.getElementById('indSMA');
    const _sma2Toggle = document.getElementById('indSMA2');
    const _emaToggle = document.getElementById('indEMA');
    const _bollToggle = document.getElementById('indBOLL');
    const _rsiToggle = document.getElementById('indRSI');
    const _astToggle = document.getElementById('indAST');
    const _ahmaToggle = document.getElementById('indAHMA');
    const _illiqToggle = document.getElementById('indILLIQ');
    const _rollToggle = document.getElementById('indROLL');
    const _cvToggle = document.getElementById('indCV');
    const _layoutList = document.getElementById('layoutList');
    if (_smaToggle) _smaToggle.addEventListener('change', (ev) => _toggleIndicator('SMA', !!ev.target?.checked));
    if (_sma2Toggle) _sma2Toggle.addEventListener('change', (ev) => _toggleIndicator('SMA2', !!ev.target?.checked));
    if (_emaToggle) _emaToggle.addEventListener('change', (ev) => _toggleIndicator('EMA', !!ev.target?.checked));
    if (_bollToggle) _bollToggle.addEventListener('change', (ev) => _toggleIndicator('BOLLINGER', !!ev.target?.checked));
    if (_rsiToggle) _rsiToggle.addEventListener('change', (ev) => _toggleIndicator('RSI', !!ev.target?.checked));
    if (_astToggle) _astToggle.addEventListener('change', (ev) => _toggleIndicator('ADAPTIVE_SUPERTREND', !!ev.target?.checked));
    if (_ahmaToggle) _ahmaToggle.addEventListener('change', (ev) => _toggleIndicator('ADAPTIVE_HMA_72S', !!ev.target?.checked));
    if (_illiqToggle) _illiqToggle.addEventListener('change', (ev) => _toggleIndicator('ILLIQ_168', !!ev.target?.checked));
    if (_rollToggle) _rollToggle.addEventListener('change', (ev) => _toggleIndicator('ROLL_EDGE_72', !!ev.target?.checked));
    if (_cvToggle) _cvToggle.addEventListener('change', (ev) => _toggleIndicator('CV_REGIME_168', !!ev.target?.checked));
    const _vwmaToggle = document.getElementById('indVWMA');
    const _atrToggle = document.getElementById('indATR');
    const _macdToggle = document.getElementById('indMACD');
    const _keltnerToggle = document.getElementById('indKELTNER');
    const _stochRsiToggle = document.getElementById('indSTOCHRSI');
    const _donchianToggle = document.getElementById('indDONCHIAN');
    const _cciToggle = document.getElementById('indCCI');
    const _fourHToggle = document.getElementById('indFOURH');
    if (_vwmaToggle) _vwmaToggle.addEventListener('change', (ev) => _toggleIndicator('VWMA', !!ev.target?.checked));
    if (_atrToggle) _atrToggle.addEventListener('change', (ev) => _toggleIndicator('ATR', !!ev.target?.checked));
    if (_macdToggle) _macdToggle.addEventListener('change', (ev) => _toggleIndicator('MACD', !!ev.target?.checked));
    if (_keltnerToggle) _keltnerToggle.addEventListener('change', (ev) => _toggleIndicator('KELTNER', !!ev.target?.checked));
    if (_stochRsiToggle) _stochRsiToggle.addEventListener('change', (ev) => _toggleIndicator('STOCHRSI', !!ev.target?.checked));
    if (_donchianToggle) _donchianToggle.addEventListener('change', (ev) => _toggleIndicator('DONCHIAN', !!ev.target?.checked));
    if (_cciToggle) _cciToggle.addEventListener('change', (ev) => _toggleIndicator('CCI', !!ev.target?.checked));
    if (_fourHToggle) _fourHToggle.addEventListener('change', (ev) => _toggleIndicator('FOUR_H_CYCLE', !!ev.target?.checked));
    if (_layoutList) _layoutList.addEventListener('change', async (ev) => {{
      const nextName = String(ev.target?.value || 'default').trim() || 'default';
      _layoutState.activeLayoutName = nextName;
      const nameInput = document.getElementById('layoutNameInput');
      if (nameInput) nameInput.value = nextName;
      await loadActiveLayout();
    }});
    const _conflictUseLatestBtn = document.getElementById('conflictUseLatestBtn');
    const _conflictOverwriteBtn = document.getElementById('conflictOverwriteBtn');
    const _conflictReviewBtn = document.getElementById('conflictReviewBtn');
    const _conflictCancelBtn = document.getElementById('conflictCancelBtn');
    const _conflictDialog = document.getElementById('conflictDialog');
    const _layoutDiffDialog = document.getElementById('layoutDiffDialog');
    const _layoutDiffRefreshBtn = document.getElementById('layoutDiffRefreshBtn');
    const _layoutDiffCloseBtn = document.getElementById('layoutDiffCloseBtn');
    const _layoutDiffLeft = document.getElementById('layoutDiffLeft');
    const _layoutDiffRight = document.getElementById('layoutDiffRight');
    const _collaborationDialog = document.getElementById('collaborationDialog');
    const _chartSettingsDialog = document.getElementById('chartSettingsDialog');
    const _taxCalcDialog = document.getElementById('taxCalcDialog');
    const _collabRefreshBtn = document.getElementById('collabRefreshBtn');
    const _collabCopyBtn = document.getElementById('collabCopyBtn');
    const _collabImportBtn = document.getElementById('collabImportBtn');
    const _collabCloseBtn = document.getElementById('collabCloseBtn');
    if (_conflictUseLatestBtn) _conflictUseLatestBtn.addEventListener('click', () => _resolveConflictDialog('server'));
    if (_conflictOverwriteBtn) _conflictOverwriteBtn.addEventListener('click', () => _resolveConflictDialog('overwrite'));
    const _conflictMergeBtn = document.getElementById('conflictMergeBtn');
    if (_conflictMergeBtn) _conflictMergeBtn.addEventListener('click', () => _resolveConflictDialog('merge'));
    if (_conflictReviewBtn) _conflictReviewBtn.addEventListener('click', _toggleConflictReview);
    if (_conflictCancelBtn) _conflictCancelBtn.addEventListener('click', () => _resolveConflictDialog('cancel'));
    if (_conflictDialog) _conflictDialog.addEventListener('click', (ev) => {{ if (ev.target === _conflictDialog) _resolveConflictDialog('cancel'); }});
    if (_layoutDiffRefreshBtn) _layoutDiffRefreshBtn.addEventListener('click', () => renderLayoutDiff().catch(() => {{}}));
    if (_layoutDiffCloseBtn) _layoutDiffCloseBtn.addEventListener('click', closeLayoutDiffDialog);
    if (_layoutDiffDialog) _layoutDiffDialog.addEventListener('click', (ev) => {{ if (ev.target === _layoutDiffDialog) closeLayoutDiffDialog(); }});
    if (_layoutDiffLeft) _layoutDiffLeft.addEventListener('change', () => renderLayoutDiff().catch(() => {{}}));
    if (_layoutDiffRight) _layoutDiffRight.addEventListener('change', () => renderLayoutDiff().catch(() => {{}}));
    if (_collabRefreshBtn) _collabRefreshBtn.addEventListener('click', () => refreshCollaborativeStatus(true).catch(() => {{}}));
    if (_collabCopyBtn) _collabCopyBtn.addEventListener('click', () => copyCollaborativeLayoutPacket().catch(() => {{}}));
    if (_collabImportBtn) _collabImportBtn.addEventListener('click', () => importCollaborativeLayoutPacket().catch(() => {{}}));
    if (_collabCloseBtn) _collabCloseBtn.addEventListener('click', closeCollaborationDialog);
    if (_collaborationDialog) _collaborationDialog.addEventListener('click', (ev) => {{ if (ev.target === _collaborationDialog) closeCollaborationDialog(); }});
    if (_chartSettingsDialog) _chartSettingsDialog.addEventListener('click', (ev) => {{ if (ev.target === _chartSettingsDialog) closeChartSettings(); }});
    if (_taxCalcDialog) _taxCalcDialog.addEventListener('click', (ev) => {{ if (ev.target === _taxCalcDialog) closeTaxCalculator(); }});
    const _taxBuyPrice = document.getElementById('taxBuyPrice');
    const _taxSellPrice = document.getElementById('taxSellPrice');
    const _taxQty = document.getElementById('taxQty');
    if (_taxBuyPrice) _taxBuyPrice.addEventListener('input', recalcTaxCalculator);
    if (_taxSellPrice) _taxSellPrice.addEventListener('input', recalcTaxCalculator);
    if (_taxQty) _taxQty.addEventListener('input', recalcTaxCalculator);
    const _engineModeSelect = document.getElementById('engineModeSelect');
    if (_engineModeSelect) _engineModeSelect.addEventListener('change', (ev) => {{ setChartEngine(ev.target.value).catch(() => {{}}); }});
    document.addEventListener('keydown', _handleDrawingShortcut);

    // Chart right-click context menu
    (function () {{
      const _ctxMenu = document.createElement('div');
      _ctxMenu.id = 'chartContextMenu';
      _ctxMenu.style.cssText = 'position:fixed;z-index:9999;background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:6px 0;min-width:200px;box-shadow:0 4px 24px #00000080;display:none;font-size:.85rem;';
      document.body.appendChild(_ctxMenu);

      function _closeCtxMenu() {{ _ctxMenu.style.display = 'none'; _ctxMenu.innerHTML = ''; }}
      document.addEventListener('click', _closeCtxMenu, {{ passive: true }});
      document.addEventListener('keydown', (ev) => {{ if (ev.key === 'Escape') _closeCtxMenu(); }}, {{ passive: true }});

      function _ctxItem(label, action) {{
        const div = document.createElement('div');
        div.textContent = label;
        div.style.cssText = 'padding:7px 14px;cursor:pointer;color:var(--text);';
        div.addEventListener('mouseenter', () => {{ div.style.background = '#1d2748'; }});
        div.addEventListener('mouseleave', () => {{ div.style.background = ''; }});
        div.addEventListener('click', (ev) => {{ ev.stopPropagation(); _closeCtxMenu(); action(); }});
        return div;
      }}

      function _plotlyYFromClientY(gd, clientY) {{
        try {{
          const rect = gd.getBoundingClientRect();
          const ly = gd._fullLayout;
          if (!ly || !ly.yaxis) return null;
          const plotTop = rect.top + ly.margin.t;
          const plotH = ly.height - ly.margin.t - ly.margin.b;
          const frac = 1 - (clientY - plotTop) / plotH;
          const [rMin, rMax] = [ly.yaxis.range[0], ly.yaxis.range[1]];
          return rMin + frac * (rMax - rMin);
        }} catch {{ return null; }}
      }}

      const chartEl = document.getElementById('itemChart');
      if (chartEl) {{
        chartEl.addEventListener('contextmenu', (ev) => {{
          ev.preventDefault();
          _closeCtxMenu();
          let cursorPrice = null;
          const gd = chartEl;
          if (_chartEngine === 'plotly' && gd._fullLayout) {{
            cursorPrice = _plotlyYFromClientY(gd, ev.clientY);
          }}

          const priceStr = (Number.isFinite(cursorPrice) && cursorPrice > 0)
            ? Math.round(cursorPrice).toLocaleString() + ' gp'
            : null;

          if (priceStr) {{
            _ctxMenu.appendChild(_ctxItem(`Add HLine at ${{priceStr}}`, () => {{
              const t = _lastChartTime();
              _pushDrawing(_newDrawingBase('hline', {{ time: t, price: Math.round(cursorPrice) }}, {{ time: t + 60, price: Math.round(cursorPrice) }}));
            }}));
            _ctxMenu.appendChild(_ctxItem(`Add Price Band at ${{priceStr}} ±3%`, () => {{
              const t = _lastChartTime();
              const t0 = _chartSeriesCache.x?.[0] ? Math.floor(new Date(_chartSeriesCache.x[0]).getTime() / 1000) : (t - 86400);
              _pushDrawing(_newDrawingBase('hband', {{ time: t0, price: Math.round(cursorPrice * 0.97) }}, {{ time: t, price: Math.round(cursorPrice * 1.03) }}));
            }}));
            _ctxMenu.appendChild(_ctxItem(`Create Alert at ${{priceStr}}`, () => {{
              _prefillAlertForTargetPrice(Math.round(cursorPrice), 'Right-click chart');
              openAlertPanel();
            }}));
            const sep = document.createElement('div');
            sep.style.cssText = 'height:1px;background:var(--border);margin:4px 0;';
            _ctxMenu.appendChild(sep);
            _ctxMenu.appendChild(_ctxItem(`Copy price (${{priceStr}}) to clipboard`, () => {{
              navigator.clipboard?.writeText(String(Math.round(cursorPrice))).catch(() => {{}});
            }}));
          }}
          _ctxMenu.appendChild(_ctxItem('Export Chart PNG', exportChartPng));
          _ctxMenu.appendChild(_ctxItem('Export Template', exportFullTemplate));

          _ctxMenu.style.display = 'block';
          const mw = 210;
          const mh = _ctxMenu.offsetHeight || 160;
          _ctxMenu.style.left = (ev.clientX + mw > window.innerWidth ? ev.clientX - mw : ev.clientX) + 'px';
          _ctxMenu.style.top = (ev.clientY + mh > window.innerHeight ? ev.clientY - mh : ev.clientY) + 'px';
        }});
      }}
    }})();
    _ensureDefaultIndicators();
    _updateIndicatorToggleUI();
    _sharedLayoutSeed = _readSharedLayoutFromUrl();
    _setChartState('init');
    _syncEngineUi();
    _syncLayoutAccessUi();
    _setLayoutStateText(`Engine: ${{_chartEngine}}. Checking layout access...`, false);
    _ensureLayoutCapability(false)
      .then(() => refreshLayoutList('default'))
      .catch(() => {{}});

    // Track current item in recent history & update star button
    _addRecent(ITEM_NAME, ITEM_ID);
    _updateStarBtn();

    const initialTs = _normalizeTs(_sharedLayoutSeed?.timeframe || (window.location.hash || '#1h').replace('#', '') || '1h');
    const chartTitleInput = document.getElementById('chartTitleInput');
    if (chartTitleInput && !chartTitleInput.value) chartTitleInput.value = ITEM_NAME;
    loadItemChart(initialTs);
    _startLiveMidPricePolling();
  </script>
</body>
</html>
"""
