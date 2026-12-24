# User guide: the RuneLite plugin

The Ryurexflipper plugin brings margins, picks and your own flip history into the RuneLite side panel and onto the Grand Exchange screens. It only shows information; it never clicks or types for you.

See also: [Ryurex Ultimate Flipper GUI App](3-user-guide-desktop-app.md), [live website](5-user-guide-live-website.md) and [Account and sync](6-account-and-sync.md).

## Install and connect

- Install from the RuneLite Plugin Hub (search Ryurexflipper) once it is listed. It is not listed there yet.
- Open the plugin config and leave **Server** on **VPS (ryurexflipper.bond)**.
- Turn on **Enable Ryurex sync**.
- Paste your API key. The **Settings** tab in the panel shows the connection status.
- Optional: turn on **Send my GE offers** to see your own flips in Tracking (see [Account and sync](6-account-and-sync.md)).

## What it needs

- RuneLite with the Ryurexflipper plugin.
- An API key: your Discord `!apikey` key for the live site (see [How to get an API key](1-start.md#how-to-get-an-api-key)), or a local key from the Ryurex Ultimate Flipper GUI App (see [How to make a local API key](3-user-guide-desktop-app.md#how-to-make-a-local-api-key)).
- In the plugin config: **Server** (**VPS**, **Local** for your own PC, or **Custom URL**) and **API key**.

## Panel tabs

The panel has a game picker at the top (OSRS main game) and these tabs: Flips, Picks, Proven, Intel, Scan, Item, Tracking, Watch, Lists and Settings.

### Flips
![Flips](images/guide/c-022.webp)

Live margins: buy and sell price, GE tax, profit per item and ROI, with a quality grade. Filter by list (for example your favourites) and sort by margin.

### Picks
![Picks](images/guide/c-023.webp)

Plugin only. **Find picks** suggests items for your capital, with the expected profit per day, quantity and profit each.

### Proven
![Proven](images/guide/c-024.webp)

Plugin only. Items that made money in practice. Two kinds that are never mixed:

- **Real**: verified flips by Ryurexflipper users, anonymous, at least 100,000 gp profit per flip after tax.
- **Simulated**: paper-trading estimates, not real trades.

Switch between Real, Simulated and Both.

### Intel
![Intel](images/guide/c-025.webp)

Conversion profits (for example seed to sapling) with buy and sell price, ROI and the level needed.

### Scan
![Scan](images/guide/c-026.webp)
![Scan: dips](images/guide/c-027.webp)

Scans the market for dumps (sold off in the last hour) and dips (under the 24 hour average) and lists snipe candidates (wide gap), with filters for volume, buy price, margin and profit.

### Tracking
![Tracking](images/guide/c-028.webp)
![Tracking today](images/guide/c-029.webp)

Your own flips: total profit for the period, ROI, number of flips and tax paid, with tabs for Items, Recipes and Trades. **Open dashboard** opens the large Tracking window.

### Watch
![Watch](images/guide/c-030.webp)

Items you watch, with their price and the change since you saved them. Right-click an item and choose **Set alert** to get a RuneLite notification when the buy price falls to, the sell price rises to, or the margin reaches your amount.

### Lists
![Favourites](images/guide/c-031.webp)
![Blocklist](images/guide/c-032.webp)
![Blocklist 2](images/guide/c-033.webp)

Favourites and blocklist, with import, export and sync with your account.

### Settings
![Settings](images/guide/c-034.webp)

Connection status, game mode, **Import GE history**, **Add trade by hand** and account options (open site, recheck, disconnect).

### Plugin config (RuneLite settings)
![RuneLite plugin config](images/guide/c-035.webp)

Server, API key, **Send my GE offers**, game mode, panel options (rows per page, refresh, capital), Grand Exchange options and sync speed.

## Item view and big chart
![Item view](images/guide/c-036.webp)
![Big chart](images/guide/c-037.webp)

The Item tab shows one item: price chart (1 hour to 30 days), buy and sell, tax, profit, averages, traded volume and your own history with that item. **Open big chart** opens a large window with buy (low) and sell (high) lines, volume bars, an estimate band from recent prices (a summary, not a promise), a suggested buy price and side stats: daily volume, last buy and sell with their time, and the 24 hour and week change.

## On the Grand Exchange
![GE slot offer 1](images/guide/c-038.webp)
![GE slot offer 2](images/guide/c-039.webp)
![Offer chart](images/guide/c-040.webp)

Prices on your GE slots, a detail card when you hover a slot, and a price chart under the offer window with the latest instant buy and sell prices. Each can be turned off in the plugin config.
