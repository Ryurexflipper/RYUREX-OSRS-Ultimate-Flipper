"""Content of the GUI's Info window ("i" button): what the screens, colours and status labels mean.

Kept apart from flipper.py so the text can grow without touching the 14k-line GUI file. Plain data: a list of
(section title, [(kind, text), ...]) where kind is "h" (sub heading), "p" (paragraph) or "b" (bullet).
"""
from __future__ import annotations

HELP_SECTIONS = [
    ("Game modes (OSRS / HCW)", [
        ("p", "The OSRS | HCW buttons in the middle of the bottom bar pick which Grand Exchange economy every price tab uses. "
              "The red or grey MODE bar above them always shows the active mode, and the window title gets [HCW] in Hardcore."),
        ("b", "OSRS (blue): the normal game. Prices come from the OSRS Wiki real-time feed."),
        ("b", "HCW (red): Hardcore Worlds. A separate economy with its own prices, so an item can cost 10x more or less "
              "than in the main game (a whip is about 650k in OSRS and about 5.7M in HCW). Prices come from the Wiki's Hardcore feed."),
        ("b", "Flips, profit, win rate and ROI are kept per mode. Hardcore flips are tagged (HCW) and never count in main-game "
              "numbers or on the leaderboard. Switch modes and the Flip Tracker, Stat Engine and RuneLite dashboard reload."),
        ("b", "Hardcore markets are thin: few buyers and sellers, quotes can be hours old. Check the volume and the age before "
              "trusting a margin."),
        ("b", "Settings > General > Hardcore Worlds support switches the whole feature off (buttons hidden, back to OSRS)."),
    ]),
    ("Reading prices and profit", [
        ("b", "Buy = the lowest recent price (what instant sellers accept). Sell = the highest recent price (what instant buyers pay)."),
        ("b", "Profit is shown after the Grand Exchange tax: 2% of the sell price, capped at 5,000,000 gp per item, none under 50 gp. "
              "Some items, such as teleport tablets and lobsters, are tax free. A bond pays a 10% conversion fee instead."),
        ("b", "ROI = profit per item after tax divided by the buy price."),
        ("b", "Buy limit: most items can only be bought in a fixed amount per 4 hours. Potential = margin x buy limit."),
        ("b", "Quality (S, A, B, C, D, with its score out of 100) is the same grade the website and the plugin show: it scores volume, ROI, "
              "profit at the buy limit and how fresh the price is. S is 80+ points, D is under 25."),
        ("b", "Flipping columns: Buy and Sell are the prices to type into the Grand Exchange. Sell after tax is what you receive. "
              "Profit/unit (after tax) = sell - 2% tax - buy. Profit at limit = that times the full buy limit."),
        ("b", "A big margin on a rarely traded item is often a mirage: nobody fills your offer. Prefer volume and fresh prices."),
    ]),
    ("Trend and action guide", [
        ("b", "Green (Bull): buy side, up trend. Stronger entries."),
        ("b", "Red (Bear): sell side or caution, down trend. Faster exits, or avoid entries."),
        ("b", "Yellow (Side): hold, neutral."),
        ("b", "Grey (No Trend): no momentum signal."),
    ]),
    ("Filters and Data Age", [
        ("b", "Data Age is the freshness window: only prices seen within that time (1 minute up to 1 year) count. Short windows "
              "show what trades right now, long windows smooth out noise. It is not a local/live setting."),
        ("b", "Min Profit (After Tax, K) hides flips that earn less than that per item, in thousands of gp."),
        ("b", "Presets store a set of filters. Safe High-Vol keeps liquid items only. Edit Preset Filters changes them."),
        ("b", "Run Flip Finder rescans with the current filters. Auto-refresh repeats it every N seconds."),
    ]),
    ("Bottom status line", [
        ("h", "Remote"),
        ("b", "Connected to VPS (green): ryurexflipper.bond answers and accepts your API key."),
        ("b", "API key rejected (red): the server answers but does not accept your key. Get a new one with !apikey new."),
        ("b", "Local only (no VPS) (blue): the API connection is off; everything runs on this PC."),
        ("b", "OFF (unreachable) (red): the VPS, or the local engine, does not answer."),
        ("h", "Local Web"),
        ("b", "Online: the local website (127.0.0.1:3670) and its dashboard page work. Degraded: the server is up but the "
              "dashboard page fails. Offline: not running."),
        ("h", "Ryurex Plugin"),
        ("b", "Connected: the Ryurex RuneLite plugin called the server in the last couple of minutes. Idle: it did before, not "
              "recently. Not connected: never since the engine started. Key rejected: the API key is wrong."),
    ]),
    ("Buttons", [
        ("b", "ryurexflipper.bond opens the live website. Local Dashboard opens the dashboard served from this PC."),
        ("b", "The arrows button resets the width of the Flipping filter panel."),
        ("b", "Local | VPS chooses the server the app syncs with. Local: everything stays on this PC and no API key is needed. "
              "VPS: your account on ryurexflipper.bond. A custom server is set in Settings."),
        ("b", "Orange VPS button: the app still has to ask which data to keep. Press Sync. You can send your local data, get the "
              "VPS data or combine both. Nothing is sent before you choose. Settings > Undo last sync choice puts both sides back."),
        ("b", "The RuneLite plugin has its own server setting. Set it to the same server in the plugin's settings."),
        ("b", "Flip Tracker lists your flips for the active mode. Sync keeps favorites, blocklist, alerts, presets and filters "
              "the same in the app and on the server. With the VPS it also combines your flips."),
        ("b", "Settings holds themes, the API connection, collectors, the Hardcore Worlds switch and more."),
    ]),
    ("Tabs in short", [
        ("b", "Flipping: filtered flip list. Watchlist and Alerts: price alerts, shared with the RuneLite plugin."),
        ("b", "Analytics: Stat Engine scores for the gold you choose. Dip and Dumps: items that fell below their usual price."),
        ("b", "GE Slot Advisor: what to do with your open Grand Exchange slots (from the plugin). Snipe: cheap, rarely traded items."),
        ("b", "Conversions and Intelligence: recipe and craft profits. Market Intel: fleet-simulated signals and Fleet Simulator & Market Intel results (practice trades, no gold at risk)."),
        ("b", "Tracking Dashboard: your real profit from the RuneLite plugin: per period, flips, items, portfolio, transactions."),
    ]),
    ("Ryurex only shows information", [
        ("p", "Ryurex never plays the game for you and does not automate the Grand Exchange. It reads prices and your own "
              "offers, and you place every offer yourself."),
    ]),
]
