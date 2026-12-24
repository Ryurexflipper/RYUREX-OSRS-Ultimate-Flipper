# How it works

This page explains what the parts of Ryurexflipper are and how information moves between them. It is an overview for users; it does not cover setup details.

## The parts

| Part | What it is |
|---|---|
| Ryurex Ultimate Flipper GUI App | The desktop program for Windows. It shows margins, conversions, alerts, analytics and your flip history. See the [desktop app guide](3-user-guide-desktop-app.md). |
| Engine | The part that does the work behind the scenes: it collects Grand Exchange prices, works out margins after tax, scores items and keeps your lists and flips. The app, the website and the plugin all ask it for their data. It runs on the Ryurexflipper server for the live site, or on your own PC for local use. |
| Website | ryurexflipper.bond, or a local copy of it. It shows the same market data in your browser. See the [live website guide](5-user-guide-live-website.md). |
| RuneLite plugin | A side panel and Grand Exchange overlays inside RuneLite. It also captures your offers if you choose to send them. See the [plugin guide](4-user-guide-runelite-plugin.md). |
| Discord bot | Hands out API keys, posts market alerts and a weekly report, and answers a few helper commands. See [Discord and bot](7-discord-and-bot.md). |

## Where the data comes from

Prices come from the public OSRS Wiki real-time prices service. The engine fetches the latest prices regularly, keeps a short history so it can draw charts and spot dips and dumps, and applies the 2% Grand Exchange tax (at most 5,000,000 gp per item, and none on items under 50 gp) so every margin you see is already after tax. Everything shown is information and estimates; nothing here plays the game for you.

## How the parts talk to each other

1. The engine reads market prices and prepares the numbers.
2. The app, the website and the plugin each ask the engine for what they show. They identify themselves with your API key, which you get through the Discord bot.
3. If you turn on **Send my GE offers** in the plugin, your Grand Exchange fills (item, quantity, price and time) go to the engine, which pairs buys with sells into flips. Those flips then appear on the Tracking pages of the app, the plugin and the website.
4. Favourites, blocklist and alerts you save in one place are stored with your account, so the other places show them too. See [Account and sync](6-account-and-sync.md).
5. The Discord bot reads the same market data to post its alerts and weekly report.

## Live or local

- **Live:** the app and plugin connect to ryurexflipper.bond with your `!apikey` key, and everything stays in sync.
- **Local:** you run the engine and a copy of the website on your own PC and use a local API key. Your lists and flips stay on your PC. See [Run it locally](8-run-it-locally.md).
- **Both:** a local setup can also be connected to the server for sync.

## Simulated results

The fleet collector and Market Intel use paper trading: simulated traders that follow market prices without making any real trade. Their results are estimates and are always labelled Simulated, never mixed with real flips from Ryurexflipper users.

For how personal data is handled, see the [privacy policy](https://ryurexflipper.bond/docs/privacy). Ryurexflipper shows information and estimates. It is not financial advice.
