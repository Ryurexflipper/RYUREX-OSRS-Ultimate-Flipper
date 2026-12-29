<div align="center">

<img src="docs/images/logo.png" alt="Ryurexflipper logo" width="150">

# Ryurexflipper

**Free Grand Exchange flipping tools for Old School RuneScape.**<br>
Live prices, flip suggestions, charts and flip tracking, with every profit shown after tax.

[![License: AGPL-3.0-or-later](https://img.shields.io/badge/license-AGPL--3.0--or--later-4da3ff)](LICENSE)
[![Discord](https://img.shields.io/badge/Discord-join-5865F2?logo=discord&logoColor=white)](https://discord.gg/kYqgq2uDvB)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](#build-the-app)
[![Next.js](https://img.shields.io/badge/website-Next.js-black?logo=nextdotjs)](web)
[![Docker](https://img.shields.io/badge/Docker-one_container-2496ED?logo=docker&logoColor=white)](#start-locally-or-with-docker)

[**Open the website**](https://ryurexflipper.bond) ·
[**Read the docs**](docs/README.md) ·
[Quick start](#quick-start) ·
[Java app](#the-java-app) ·
[Python app](#the-python-app) ·
[Features](#features) ·
[Run it yourself](#run-it-yourself) ·
[How it works](#how-it-works) ·
[FAQ](#faq)

<img src="docs/images/java-flipping.webp" alt="The Java app: a table of flips, the key numbers of one item and its price chart" width="850">

</div>

## Quick start

| I want to... | Do this | Key needed? |
|---|---|---|
| Look at prices and flips | Open [ryurexflipper.bond](https://ryurexflipper.bond) | No |
| Use it inside the game | Install the RuneLite plugin (not on the Plugin Hub yet) | Yes, free |
| Use the desktop app on Windows | [Build the Java app](#the-java-app), the main desktop app | Not for prices |
| Use Market Intel or the paper trader on Windows | [Build the Python app](#build-the-app): the exe edition or the Python edition | Yes, free |
| Have the website on my own PC too | Press **Local Dashboard** in the app: [locally or with Docker](#start-locally-or-with-docker) | Yes, free |
| Run it from the source code | [Start one Docker container](#run-it-yourself) | Your own |

<details>
<summary><b>Get your free API key</b></summary>

<br>

1. Join the [Discord server](https://discord.gg/kYqgq2uDvB) and finish verification. You get the Verified role.
2. In the **#api** channel, type `!apikey`. The bot sends the key in a direct message, so allow messages from server
   members first.
3. Paste the key into the plugin or the desktop app.

The key is shown once and the server keeps only a hash of it. Lost it? `!apikey new` replaces it, and the old key stops
working. Never share your key.

</details>

<details>
<summary><b>Local API key: use the plugin with your own PC</b></summary>

<br>

Only needed if you run Ryurexflipper on your own PC and want the RuneLite plugin to talk to your own engine
instead of ryurexflipper.bond. The desktop app makes this key for you:

1. Open the desktop app and press **Local Dashboard**, or start the engine [from the source code](#run-it-yourself).
2. Go to **Settings** and find **RuneLite plugin - local API key (this PC only)**.
3. Press **Make local API key** and copy the key.
4. In the plugin's settings in RuneLite, set **Server** to **Local** and paste the key into **API key**.

The key only works with the engine on your own PC, not on ryurexflipper.bond. Making a new one replaces the old one. The
desktop app itself still asks for your `!apikey` key when you log in.

More help: [desktop app docs](https://ryurexflipper.bond/docs/gui-tools) and [run it locally](https://ryurexflipper.bond/docs/local-setup).

</details>

## The Java app

The main desktop app for Windows. It is a program of its own: it does not need Python, the engine or Docker, and it shows
prices, charts, scans and conversions without a key. Version 0.5.9.

<table>
  <tr>
    <td width="50%"><img src="docs/images/java-chart.webp" alt="Large price chart with moving average, Bollinger bands, RSI and volume"><br><sub><b>Charts:</b> indicators, drawing tools and volume</sub></td>
    <td width="50%"><img src="docs/images/java-suggested.webp" alt="Eight suggested items spread over a bank of 50m"><br><sub><b>Suggested slots:</b> up to 8 items spread over your bank</sub></td>
  </tr>
  <tr>
    <td><img src="docs/images/java-scans.webp" alt="Scans tab with items under their average of the last hour"><br><sub><b>Scans:</b> dips, dumps and hardly traded items</sub></td>
    <td><img src="docs/images/java-tracking.webp" alt="Own flip log with made-up sample flips, profit over time and best items"><br><sub><b>Tracking:</b> your account or your own log (made-up flips here)</sub></td>
  </tr>
  <tr>
    <td><img src="docs/images/java-conversions.webp" alt="Potion conversions with cost, profit and a chart"><br><sub><b>Conversions:</b> potions, sets, crafting, herbs and high alchemy</sub></td>
    <td><img src="docs/images/java-themes.webp" alt="The same window in the light theme and in the Christmas theme"><br><sub><b>Themes:</b> dark, light and the themes of the website</sub></td>
  </tr>
</table>

The pictures show an app built from this source, which has no item pictures.

### Build the Java app

You need 64-bit Windows, a [JDK](https://jdk.java.net/) version 17 or newer, [Git](https://git-scm.com/downloads/win) and
the internet. There is no ready-made `.exe` to download.

```powershell
git clone https://github.com/Ryurexflipper/RYUREX-OSRS-Ultimate-Flipper.git C:\build\Ryurexflipper
cd C:\build\Ryurexflipper\gui\java
powershell -ExecutionPolicy Bypass -File build.ps1 -Jdk "C:\Program Files\Java\jdk-23"
```

Put the folder of your own JDK after `-Jdk`. Then start `dist\RyurexFlipperJava\RyurexFlipperJava.exe`. More in
[its own readme](gui/java/README.md).

## The Python app

The second desktop app. It stays in this repository and has what the Java app does not have: Market Intel and its signal
alerts, the Analytics tab of the Python version, the recipes list of the flip log, the paper trader, and **Local
Dashboard**, which runs the engine and the website on your own PC.

### Build the app

You build the Windows app yourself from this repository, with the scripts in [`scripts`](scripts). There is no ready-made
`.exe` to download. There are two editions, and they do the same things: the desktop app, plus the engine, the account
service and the website for your own PC. Pick one.

| | Exe edition | Python edition |
|---|---|---|
| **Best for** | Most people | People who want to read or change the code |
| **Start it with** | `RyurexFlipperUltimateGUI.exe` | `Ryurexflipper.bat` |
| **First start** | Opens directly | Downloads its packages, which takes a few minutes |
| **Needs Python to run** | No | Yes, 3.12 |
| **Docker** | Optional | Optional |

You need 64-bit Windows, [Python 3.12, 64-bit](https://www.python.org/downloads/), [Git](https://git-scm.com/downloads/win)
and the internet.

**Do you want the website on your own PC too?** Choose this before you build:

| | How to build | What **Local Dashboard** does |
|---|---|---|
| **Yes, without Docker** | All steps below | Starts the website on Windows itself, or in Docker if you have it |
| **Yes, only with Docker** | Skip `build-web.ps1`, use `-NoWebsite` | Docker builds and runs the website |
| **No** | Skip `build-web.ps1`, use `-NoWebsite` | Offers to open ryurexflipper.bond |

#### 1. Get the code and build the website

Open PowerShell and run these lines. Leave out the last one if you use `-NoWebsite`:

```powershell
git clone https://github.com/Ryurexflipper/RYUREX-OSRS-Ultimate-Flipper.git C:\build\Ryurexflipper
cd C:\build\Ryurexflipper
Set-ExecutionPolicy -Scope Process Bypass    # allows the scripts in this window only
.\scripts\build-web.ps1 -NodeDir C:\build\node
```

`build-web.ps1` downloads Node.js 22 into `C:\build\node`, checks it against the official checksum and builds the website.

#### 2. Build your edition

**Exe edition:**

```powershell
.\scripts\build-allinone.ps1 -WebBuild .\web -NodeExe C:\build\node\node.exe -OutDir C:\build\out -VenvDir C:\build\venv
```

**Python edition:**

```powershell
.\scripts\build-python-edition.ps1 -WebBuild .\web -NodeExe C:\build\node\node.exe -OutDir C:\build\out -VenvDir C:\build\venv
```

**Without `build-web.ps1`:** use one of these instead. You do not need Node.js.

```powershell
.\scripts\build-allinone.ps1 -NoWebsite -OutDir C:\build\out -VenvDir C:\build\venv          # exe edition
.\scripts\build-python-edition.ps1 -NoWebsite -OutDir C:\build\out -VenvDir C:\build\venv    # Python edition
```

The script must end with `checks: 0 problems`. Do you want both? Build the exe edition first, because it needs an empty
output folder.

#### 3. Start it

| | Exe edition | Python edition |
|---|---|---|
| **Copy this folder** | `C:\build\out\Ryurexflipper` | `C:\build\out\Ryurexflipper Python` |
| **To a short path, such as** | `C:\Ryurexflipper` | `C:\Ryurexflipper` |
| **Double-click** | `RyurexFlipperUltimateGUI.exe` | `Ryurexflipper.bat` |

Copy the whole folder and keep all files together. Then log in with your free `!apikey` key. The first start of the Python
edition installs its packages into a `.venv` folder and needs the internet.

More detail: [install and update](docs/10-install-and-update.md) and [build from source](docs/12-build-from-source.md).

### Start locally or with Docker

Press **Local Dashboard** in the app to run the website on your own PC. If
[Docker Desktop](https://docs.docker.com/get-docker/) is installed, the app asks how:

| Choice | What happens |
|---|---|
| **Start locally** | The services run on Windows itself and stop when you close the app. You do not need Docker. Not available if you built with `-NoWebsite`. |
| **Start with Docker** | The app builds and starts one container. The first time takes several minutes and about 2 GB. |

More about both: [run it locally](docs/8-run-it-locally.md), [Docker](docs/11-docker.md) and [troubleshooting](docs/13-troubleshooting.md).

The website opens at <http://127.0.0.1:3670> and can only be reached from your own PC. Use one edition at a time, because
both use the same ports.

<details>
<summary><b>Control the container by hand</b></summary>

<br>

Choose **Start with Docker** in the app once, so that it makes `config\docker.env`. After that you can use these commands
in the `docker` folder of your edition:

```bash
docker compose up -d --build    # start, and rebuild after an update
docker compose logs -f          # follow the logs
docker compose stop             # stop; your data stays in the Docker volume
```

`config\docker.env` holds a key. Do not share it.

</details>

<details>
<summary><b>Your data, backups and updates</b></summary>

<br>

- **Your data** is in the folders `data`, `config`, `cache` and `logs`, next to the program.
- **Back up:** close the app and copy those four folders. They contain your keys, so do not share them.
- **New version?** The app checks GitHub when it starts and shows a bar if there is a newer release. It installs nothing by itself.
- **Update:** run `git pull`, build again with `-Force`, close the app and replace everything except those four folders.
- **Python edition does not start?** Look in `logs`, or delete the `.venv` folder. The next start makes it again.

</details>

### Screenshots of the Python app

<img src="docs/images/app-flipping.webp" alt="Flipping tab with presets, filters and a list of items with buy price, sell price and sell price after tax">
<sub><b>Flipping:</b> presets, filters and prices after tax</sub>

<table>
  <tr>
    <td width="50%"><img src="docs/images/app-tracking.webp" alt="Tracking Dashboard with profit, win rate and flips per item"><br><sub><b>Tracking Dashboard:</b> your own flips and profit</sub></td>
    <td width="50%"><img src="docs/images/app-conversions.webp" alt="Conversions tab with potion profits after tax"><br><sub><b>Conversions:</b> potions, sets, crafting, high alchemy and herbs</sub></td>
  </tr>
</table>

## Features

These are features of the website and the engine. The desktop apps have most of them.

| | |
|---|---|
| **Picks** | Flip suggestions that fit the gold you have, checked against live prices. |
| **Scan** | Finds dumps, dips and underpriced items. |
| **Item pages** | Buy limit, volume, margin after tax, a trade grade and a full chart with candles, indicators and drawing tools. |
| **Intelligence** | Profit on potions, decanting, item sets, crafting, herblore and high alchemy. |
| **Tracking** | Your own flips, with profit after the 2% Grand Exchange tax. |
| **Alerts and favourites** | Follow items and get told when they reach your price. Synced between the website, app and plugin. |
| **Paper trader** | Tests strategies on real prices without real gold. Results are always labelled as simulated. |

### Honest numbers

- **Always after tax.** Margins and profits already have the 2% tax taken off.
- **Exact amounts.** 1,234,567 gp, not 1.23M.
- **Estimates, not promises.** Grades and Picks describe what prices did. They cannot tell you what happens next.
- **Nothing is automated.** Ryurexflipper shows information. It never clicks, types or trades for you.

## Screenshots

### Website

<img src="docs/images/demo.gif" alt="Slideshow of the website: dashboard, item page, price chart, intelligence and market watch" width="850">

<table>
  <tr>
    <td width="50%"><img src="docs/images/dashboard.webp" alt="Dashboard with live prices and filters"><br><sub><b>Dashboard:</b> live prices, filters and presets</sub></td>
    <td width="50%"><img src="docs/images/item.webp" alt="Item page for the abyssal whip"><br><sub><b>Item page:</b> tax, limits, volume and trade grade</sub></td>
  </tr>
  <tr>
    <td><img src="docs/images/chart.webp" alt="Price chart with buy, sell and live lines"><br><sub><b>Chart:</b> buy, sell and live price</sub></td>
    <td><img src="docs/images/intelligence.webp" alt="Potion profits after tax"><br><sub><b>Intelligence:</b> recipe and conversion profits</sub></td>
  </tr>
</table>

### RuneLite plugin

<table>
  <tr>
    <td width="33%" valign="top"><img src="docs/images/plugin-flips.webp" alt="Plugin panel with a list of flips"><br><sub><b>Flips:</b> margins in the side panel</sub></td>
    <td width="33%" valign="top"><img src="docs/images/plugin-item.webp" alt="Plugin item view with a price chart, tax and profit"><br><sub><b>Item:</b> chart, tax and your own history</sub></td>
    <td width="33%" valign="top"><img src="docs/images/plugin-offer.webp" alt="Grand Exchange offer with a price check and chart"><br><sub><b>Offers:</b> see if your price is still competitive</sub></td>
  </tr>
</table>

## Run it yourself

This is for running or changing the source code. For normal use, [build the app](#build-the-app) instead.

You need [Docker](https://docs.docker.com/get-docker/). The website, engine, account service and price collector all run
in one container.

```bash
git clone https://github.com/Ryurexflipper/RYUREX-OSRS-Ultimate-Flipper.git
cd RYUREX-OSRS-Ultimate-Flipper
cp .env.example .env
```

Open `.env` and replace both `change-me` keys with the **same** long random value. Then start it:

```bash
docker compose up --build -d
```

Open <http://127.0.0.1:3670> and use the key from your `.env`. The first start takes a few minutes, and prices fill in as
the collector runs. The container refuses to start while the key is still `change-me`.

<details>
<summary><b>Ports, paper trader and the pick log</b></summary>

<br>

All of these are set in `.env`:

| Setting | What it does |
|---|---|
| `WEB_PORT`, `ENGINE_PORT`, `HEAD_PORT` | Ports on your PC. Rebuild with `docker compose up --build -d` after a change. |
| `RYUREX_PAPER_TRADER=1` | Also runs the paper trader. Results show under Market Intel. The "Hold to target" style is experimental. |
| `RYUREX_PICK_LOG=1` | Logs the top Picks every 15 minutes and later checks them against recorded prices. Each entry is chained to the one before, so later edits would show. |

</details>

<details>
<summary><b>Without Docker</b></summary>

<br>

You need Python 3.12 and Node 22.

```bash
cp .env.example .env            # set the two keys, as above
./scripts/run-loose.sh setup    # installs everything and builds the website
./scripts/run-loose.sh all      # starts every service
```

On Windows, use `.\scripts\run-loose.ps1 setup` and `.\scripts\run-loose.ps1 all`. You can also start one service at a
time: `engine`, `head`, `web`, `collector`, `stat-cache` or `paper`.

</details>

### Python app from source

Start the services first, with Docker or without. Then double-click `RyurexFlipperUltimateGUI-Python.bat` (needs
Python 3.12).

## How it works

```mermaid
flowchart LR
    W[OSRS Wiki<br>prices API] --> C[Collector]
    C --> D[(Price history)]
    D --> E[Engine<br>scores, picks, scans]
    E --> S[Website]
    E --> A[Desktop app]
    E --> P[RuneLite plugin]
    H[Account service<br>flips, favourites, alerts] <--> S
    H <--> A
    H <--> P
```

The engine is statistics, not a language model. For each item it measures how often the spread stays positive after tax,
how the price behaves and how many round trips fit in a day. It then checks each candidate against live prices and your
gold.

| Folder | What is in it |
|---|---|
| [`gui/`](gui) | The engine and the Python desktop app |
| [`gui/java/`](gui/java) | The Java desktop app |
| [`web/`](web) | The website (Next.js) |
| [`head/`](head) | The account service (Python) |
| [`scripts/`](scripts), [`release/`](release) | Start and build scripts, and the Docker files of the editions |
| [`docs/`](docs/README.md) | [All guides](docs/README.md), such as [how the parts work together](docs/9-how-it-works.md) |

The [RuneLite plugin](https://github.com/Ryurexflipper/ryurexflipper-runelite-plugin) has its own repository.

## FAQ

<details>
<summary><b>Is it free?</b></summary>

<br>

Yes, and so is the API key. Everyone gets the same limits.

</details>

<details>
<summary><b>Is it a bot?</b></summary>

<br>

No. It only shows information. You make every offer yourself.

</details>

<details>
<summary><b>What data do you store?</b></summary>

<br>

Mainly your Discord ID, a hash of your API key, and the lists and flips you sync. The plugin sends your Grand Exchange
offers only if you turn that on. See the [privacy page](https://ryurexflipper.bond/docs/privacy).

</details>

<details>
<summary><b>Where do the prices come from?</b></summary>

<br>

From the public [OSRS Wiki real-time prices](https://prices.runescape.wiki).

</details>

## Help and contributing

- **Docs:** [all guides in this repository](docs/README.md), or [on the website](https://ryurexflipper.bond/docs), including the [RuneLite plugin](https://ryurexflipper.bond/docs/plugin).
- **Questions:** ask in the [Discord server](https://discord.gg/kYqgq2uDvB).
- **Bugs and ideas:** [open an issue](../../issues/new/choose).
- **Code:** read [CONTRIBUTING.md](CONTRIBUTING.md) first.
- **Security problems:** report them privately, as described in [SECURITY.md](SECURITY.md).

## License

[AGPL-3.0-or-later](LICENSE). If you run a changed version as a public service, you must offer its source code to its
users. The RuneLite plugin is BSD-2-Clause.

Created using intellectual property belonging to Jagex Limited under the terms of Jagex's Fan Content Policy. This content is not endorsed by or affiliated with Jagex.
Old School RuneScape and Jagex are trademarks of Jagex Ltd. Ryurexflipper is not affiliated with RuneLite.
