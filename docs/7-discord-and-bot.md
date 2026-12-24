# Discord server and bot

The Ryurexflipper Discord server is where you get your API key and where the Ryurexflipper bot posts market alerts and reports. Alerts are signals, not guarantees, and nothing here is financial advice.

## Joining and getting verified

- Join the server: https://discord.gg/kYqgq2uDvB
- In **#how-to-get-verified** press **Verify Me**. Approval is normally automatic. Your Discord account must be at least 7 days old and you must have been in the server for 5 minutes. Some requests are checked by a person.
- Once verified, you can request your API key (below) and see the alert channels.

## Getting your API key

Type `!apikey` in **#api**. The bot sends the key to you in a private message. Keep it secret and paste it in the website, the app and the plugin (see [Account and sync](6-account-and-sync.md)). Running the command again does not show it in the channel. If your key leaks, ask for a new one; a new key replaces the old one.

## Alerts

The bot posts flip and market alerts for items that pass its quality checks. Each alert is a card with a link to the item on the dashboard and, typically:

- the item name and icon;
- buy price (lowest) and sell price (highest);
- margin and profit after the 2% GE tax, and ROI;
- the buy limit and recent volume, plus a few trend details.

The same item is not posted over and over. Prices can move before you act and offers may not fill, so treat every alert as an idea to check, not a promise.

## Weekly report

Once a week the bot posts a summary of the alerts it posted: how many, per channel, typical margins, and how the prices of alerted items compare now with when they were posted. That comparison is a price check, not realised profit.

## Commands for everyone

| Command | What it does |
|---|---|
| `!apikey` | Sends you your API key (in #api only). |
| `!tax <amount>` | Shows the GE tax and what you receive, for example `!tax 10m`. |
| `!roi <buy> <sell>` | Profit and ROI after tax for one item, for example `!roi 10m 10.5m`. |
| `!status` | Shows whether the Ryurexflipper engine is online. |
| `!guide` | Sends you a getting-started guide by private message. |
| `!donate` | Sends you the link to support the project (https://buymeacoffee.com/ryurex) by private message. |
| `!help` | Sends you the list of commands for everyone by private message. |
| `!ping` | Checks the bot is awake. |
| `!update-role` | Re-reads your Discord roles for your Ryurexflipper account. |
| `!mydata` | Sends you a file with your data. |
| `!deletedata` | Deletes your Ryurexflipper data. |

If your private messages are closed, the bot asks you in the channel to enable them. Other commands are for moderators and are not listed here.
