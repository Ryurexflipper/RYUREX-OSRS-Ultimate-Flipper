# User guide: the Ryurex Ultimate Flipper GUI App

The Ryurex Ultimate Flipper GUI App is the full Ryurexflipper toolkit on your own Windows PC. It shows live Grand Exchange margins after tax, conversions, alerts and your own flip history. It only shows information; it never plays the game for you.

See also: [RuneLite plugin](4-user-guide-runelite-plugin.md), [live website](5-user-guide-live-website.md) and [Run it locally](8-run-it-locally.md).

## What it needs

- A 64-bit Windows PC with the Ryurex Ultimate Flipper GUI App. See [Install and update](10-install-and-update.md).
- An API key from the Ryurexflipper Discord (type !apikey). It is required to log in to the Ryurex Ultimate Flipper GUI App. You log in once; the app remembers it, and after that every tool works.
- To use the RuneLite plugin with your own PC, also make a local API key in the app (see [How to make a local API key](#how-to-make-a-local-api-key)).

## How to get an API key

1. Join the Discord: https://discord.gg/kYqgq2uDvB
2. In **#how-to-get-verified** press **Verify Me**.
3. Approval is normally automatic. Your Discord account must be at least 7 days old and you must have been in the server for 5 minutes. Some requests are checked by a person.
4. Once verified, type `!apikey` in **#api**. The bot sends your key in a private message. Keep it secret.
5. Paste the key in the Ryurex Ultimate Flipper GUI App (**Settings**, section **Server and account**) and in the RuneLite plugin config.

## The tools, tab by tab

### Flipping
![Flipping](images/guide/c-001.webp)

The main flip finder. Every row shows the buy and sell price, the sell price after GE tax, profit per item and per full buy limit, ROI, daily buy and sell volume, a quality grade, the expected time to sell and the trend. Pick a preset or your own filters on the left, choose the data window (1 minute to 1 year) and press **Run Flip Finder**. **Block** hides an item from every list.

### Watchlist & Alerts
![Favorites](images/guide/c-002.webp)
![Alerts](images/guide/c-003.webp)

**Favorites** keeps the items you follow with their current margins. **Alerts** warns you when an item reaches the price you set (sound and, if you turn it on, a Discord message).

### Analytics
![Analytics](images/guide/c-004.webp)
![Dip Alert](images/guide/c-005.webp)
![Dumps](images/guide/c-006.webp)
![Snipe Candidates](images/guide/c-007.webp)

- **Analytics**: market-wide numbers per item.
- **Dip Alert**: items trading well below their recent average.
- **Dumps**: items whose price fell sharply in the last hour.
- **Snipe Candidates**: items where a low offer has a fair chance to fill.

### Market Intel and the Fleet Collector
![Market Intel](images/guide/c-008.webp)

Market Intel lists items that did well in the fleet collector. The fleet collector is a set of **simulated** traders (paper trading, never real trades). It runs only when you press **Run Fleet Collector**: you choose the number of fleets (1 to 16) and the capital per fleet, and it runs until you press **Stop Collector**. Each fleet picks a style from the current market:

- **Low volume / high price**: items of 1,000,000 gp or more, at most 5 bought per flip. An item counts only with at least 100,000 gp profit per item after tax.
- **High volume / lower price**: cheaper items, up to the GE buy limit. An item counts only with at least 200,000 gp profit per full buy limit after tax.

All numbers from the collector are simulated results.

Market Intel has two sub-tabs. **Signals** is the list above. **Fleet Simulator & Market Intel** shows the results of your local fleet runs: summary cards (trades, win rate, net profit after tax and more), a trade list you can search, filter by status (open, closed, no fill) and by run, and sort by any column, with predicted and actual profit, tax and exit reason per trade.

### GE Slot Advisor
![GE Slot Advisor](images/guide/c-011.webp)

Suggests what to put in each of your 8 GE slots, based on your capital and what you already hold.

### Conversions
![Potions & Saplings](images/guide/c-012.webp)
![Sets & Godswords](images/guide/c-013.webp)
![Crafting](images/guide/c-014.webp)
![High Alch](images/guide/c-015.webp)
![Herb](images/guide/c-016.webp)

Profit from turning one item into another, after GE tax: Potions & Saplings, Potion Decant, Sets & Godswords, Crafting, High Alch (with nature rune cost) and Herb cleaning and making. Press **Run Conversion Scan** or turn on auto-refresh.

### Tracking Dashboard
![Tracking Dashboard](images/guide/c-017.webp)

Your real flips as sent by the Ryurexflipper RuneLite plugin: total profit, profit today, this week and this month, number of flips, ROI and tax paid. Tabs: Flips, Items, Portfolio, Price graph, Profit and Transactions. In the plugin, turn on **Send my GE offers**.

### Info
![Info](images/guide/c-018.webp)

What the app does, how margins and GE tax are worked out, and the version.

### Flip Tracker
![Flip Tracker](images/guide/c-019.webp)

Every flip and recipe you made, with buy, sell, quantity, profit and ROI. Partial fills of one GE offer are shown together as one trade. You can add trades by hand, sync from the plugin and sync with your account.

### Settings
![Settings 1](images/guide/c-020.webp)
![Settings 2](images/guide/c-021.webp)

Server and account, local API key, blocklist, notification sound, list sync for favorites, blocklist and alerts, Discord notifications, theme colours and historical data collection. **Save Config**, **Export Config** and **Import Config** are at the bottom.

### Local website
The **Local Dashboard** button opens a copy of the website that runs on your own PC. If Docker is installed, the app asks whether to **Start locally** or **Start with Docker**. See [Run it locally](8-run-it-locally.md) and [Docker](11-docker.md).

### Local and VPS
The **Local** and **VPS** buttons in the bottom bar choose the server the app syncs with.

- **Local**: your lists and flips stay on this PC.
- **VPS**: your account on ryurexflipper.bond. When you switch to it, the app asks once which data to keep: send your local data, get the data from the server, or combine both. Nothing is sent before you choose, and flips are always combined. **Undo last sync choice** in Settings puts both sides back.

An orange **VPS** button means that the app still waits for that choice. Press **Sync** to answer.

## How to make a local API key

Use this to let the RuneLite plugin send your offers to your own PC instead of the Ryurexflipper server.

1. Start the Ryurex Ultimate Flipper GUI App and log in with your !apikey key.
2. Open **Settings** and find **RuneLite plugin - local API key (this PC only)**.
3. Press **Make local API key**. The key works only on your own PC; it never reaches the Ryurexflipper server.
4. Press **Copy** next to the key.
5. In RuneLite open the Ryurexflipper plugin config: set **Server** to **Local (127.0.0.1:3420)** and paste the key into **API key**.
6. Press **Local Dashboard** in the Ryurex Ultimate Flipper GUI App, so that the engine runs, and open the local website.

Making a new key replaces the old one; paste the new key into the plugin again. To go back to the live site, set **Server** to **VPS (ryurexflipper.bond)** and use your Discord `!apikey` key.
