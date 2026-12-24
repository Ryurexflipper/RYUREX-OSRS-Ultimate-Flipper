# Account and sync

Your Ryurexflipper API key connects the website, the Ryurex Ultimate Flipper GUI App and the RuneLite plugin to the Ryurexflipper server at ryurexflipper.bond, so they show the same things.

## Your API key

The key is your login. Get it as described in [How to get an API key](1-start.md#how-to-get-an-api-key), keep it private, and paste it in:

- the website, under **Settings** (the saved key is shown masked);
- the Ryurex Ultimate Flipper GUI App, under **Settings**, section **Server and account**;
- the RuneLite plugin config, field **API key**, with **Server** set to **VPS (ryurexflipper.bond)**.

Asking for a new key replaces the old one; paste the new key everywhere you use it.

## What is synced

| What | Where you see it |
|---|---|
| Favourites and blocklist | Website, Ryurex Ultimate Flipper GUI App, plugin (Lists tab) |
| Price alerts | Website, Ryurex Ultimate Flipper GUI App, plugin (Watch tab) |
| Your flips and trade history | Website Tracking page, GUI App Tracking Dashboard and Flip Tracker, plugin Tracking tab |
| Account settings and theme | Website |

Lists and alerts are only ever yours; other users cannot see them.

## Plugin offers and flips

Flip history from the plugin is off until you choose it. Turn on **Send my GE offers** in the plugin config and your Grand Exchange fills (item, quantity, price and time) are sent to your account. From them Ryurexflipper builds your flips, profit, ROI and tax paid. No character name or game login is sent. You can also **Import GE history** or **Add trade by hand** in the plugin Settings tab.

## Your data

In the website **Settings > Account** you can download or delete your data. The members list only shows your name if you switch that on. Details are in the [privacy policy](https://ryurexflipper.bond/docs/privacy).

## Local-only use

Choose **Local** in the bottom bar of the Ryurex Ultimate Flipper GUI App. Your lists and flips then stay on your PC. For the RuneLite plugin, also make a local API key. See [Run it locally](8-run-it-locally.md).

Ryurexflipper shows information and estimates. It is not financial advice, and it does not promise profit.
