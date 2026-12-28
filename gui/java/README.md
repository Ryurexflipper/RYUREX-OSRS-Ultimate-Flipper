# Ryurexflipper for Java

A desktop flipper for Windows, written in Java. It is a separate app: it does not need the Python app, the engine or
Docker, and it does not change them. Prices come straight from the public
[OSRS Wiki real-time prices](https://prices.runescape.wiki).

It is newer than the Python app and does not have everything yet. See [what is only in the Python app](#only-in-the-python-app).

## Build and start

You need 64-bit Windows, a [JDK](https://jdk.java.net/) version 17 or newer, and the internet. There is no ready-made
`.exe` to download.

```powershell
git clone https://github.com/Ryurexflipper/RYUREX-OSRS-Ultimate-Flipper.git C:\build\Ryurexflipper
cd C:\build\Ryurexflipper\gui\java
powershell -ExecutionPolicy Bypass -File build.ps1 -Jdk "C:\Program Files\Java\jdk-23"
```

Put the folder of your own JDK after `-Jdk`. The script downloads its libraries, checks them against their SHA-256,
runs the tests and makes the program. Then start `dist\RyurexFlipperJava\RyurexFlipperJava.exe`. It brings its own Java,
so only the build needs the JDK.

The program keeps its settings and saved prices in this folder, so build again after moving the folder.

`build.ps1 -Quick` compiles and tests without making the program.

## What is in it

- **Flipping:** search, presets, limits on bank, profit, ROI and age, main game or Hardcore, CSV export, blocked items.
- **Charts:** 1 minute up to all saved history, with indicators and drawing tools.
- **Watchlist:** favourites with live prices, price alerts and volume alerts.
- **Conversions:** potions, sets, crafting, herbs, saplings and high alchemy.
- **Slot Advisor:** advice for the offers you have in the Grand Exchange now.
- **Suggested slots:** up to 8 items spread over your bank.
- **Scans:** dips, dumps and hardly traded items, with notices about new dips and dumps if you want them.
- **Analytics and Tracking:** your own flips, when you are logged in.
- **Saved prices:** the app keeps its own price history in `data\history.sqlite`.
- **Themes, Discord messages** and more under Settings.

All profits are after the Grand Exchange tax. Targets and times are estimates. The app never clicks, types or trades.

## Do I need a key?

Not for prices, charts, scans, conversions and alerts. You need a free `!apikey` key for your account: tracking, syncing
lists and working with the RuneLite plugin. The key is stored encrypted for your Windows user.

## Only in the Python app

Market Intel and its signals, the flip log where you add and edit flips by hand, and the paper trader. Item pictures are
not part of this source code, so an app you build yourself shows item names without them.

## Your data

Settings are in `config`, saved prices in `data` and errors in `logs`, all in this folder. Back up `config` and `data`
before you remove the folder. Do not share `config`: it holds your account.

## License

[AGPL-3.0-or-later](../../LICENSE). FlatLaf, Gson and sqlite-jdbc are Apache-2.0, SLF4J is MIT, JNA is Apache-2.0 or
LGPL-2.1.
