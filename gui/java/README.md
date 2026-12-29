# Ryurexflipper for Java

The main desktop app of Ryurexflipper for Windows, written in Java. Version 0.5.9. It is a separate app: it does not need the Python app, the engine or
Docker, and it does not change them. Prices come straight from the public
[OSRS Wiki real-time prices](https://prices.runescape.wiki).

It is newer than the Python app and does not have everything yet. See [what is only in the Python app](#only-in-the-python-app).

<img src="../../docs/images/java-flipping.webp" alt="The Flipping tab: a table of flips, the key numbers of one item and its price chart">

<table>
  <tr>
    <td width="50%"><img src="../../docs/images/java-chart.webp" alt="Large price chart with indicators and volume"></td>
    <td width="50%"><img src="../../docs/images/java-scans.webp" alt="Scans tab with items under their average"></td>
  </tr>
  <tr>
    <td><img src="../../docs/images/java-suggested.webp" alt="Suggested slots for a bank of 50m"></td>
    <td><img src="../../docs/images/java-tracking.webp" alt="Own flip log with made-up sample flips"></td>
  </tr>
</table>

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
- **Charts:** 1 minute up to all saved history, volume on every time, indicators and drawing tools. One odd sale far from
  the rest does not flatten the chart.
- **Chart colours:** the colours you pick follow your account to the website and the other apps, while you are logged in.
- **Watchlist:** favourites with live prices, price alerts and volume alerts.
- **Conversions:** potions, decants, sets, crafting, herbs, saplings and high alchemy.
- **Slot Advisor:** advice for the offers you have in the Grand Exchange now.
- **Suggested slots:** up to 8 items spread over your bank. An item keeps its slot until it no longer fits.
- **Scans:** dips, dumps and hardly traded items, with notices about new dips and dumps if you want them.
- **Tracking:** the flips of your account when you are logged in, or your own log on this PC, where you add, edit and
  import flips. The own log is not sent anywhere.
- **Analytics:** a check of flips on past prices. It is not a promise.
- **Saved prices:** the app keeps its own price history in `data\history.sqlite`.
- **Size:** text and controls grow and shrink with the window, or keep a fixed size (Settings).
- **Also under Settings:** themes, account sync of favourites, blocked items and alerts, and Discord messages. Sync and
  Discord are off until you switch them on.

All profits are after the Grand Exchange tax. Targets and times are estimates. The app never clicks, types or trades.

## Do I need a key?

Not for prices, charts, scans, conversions and alerts. You need a free `!apikey` key for your account: tracking, syncing
lists and working with the RuneLite plugin. The key is stored encrypted for your Windows user.

## Only in the Python app

- Market Intel and its signal alerts.
- The Analytics tab of the Python version.
- The recipes list of the flip log, and sending your own flip log to the server.
- Notices for new snipes (the Java app shows them in Scans, without a notice).
- The paper trader.
- Local Dashboard: running the engine and the website on your own PC.

Item pictures are not part of this source code, so an app you build yourself shows item names without them.

## Your data

Settings are in `config`, saved prices and your own flips in `data` and errors in `logs`, all in this folder. Back up `config` and `data`
before you remove the folder. Do not share `config`: it holds your account.

## License

[AGPL-3.0-or-later](../../LICENSE). FlatLaf, Gson and sqlite-jdbc are Apache-2.0, SLF4J is MIT, JNA is Apache-2.0 or
LGPL-2.1.
