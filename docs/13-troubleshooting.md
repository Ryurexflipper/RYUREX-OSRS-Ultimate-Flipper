# Troubleshooting

## The app does not start

| What you see | What to do |
|---|---|
| Windows shows a warning about an unknown app | The `.exe` you built is not code-signed. Only start one that you built yourself. |
| Nothing happens (exe edition) | Copy the whole folder, not only the `.exe`. The `.exe` does not work without the folders next to it. Then look in `logs`. |
| "Python 3.12 (64-bit) was not found" | Install Python 3.12, 64-bit. Another version, such as 3.13, does not work. |
| "The setup did not finish" | Check your internet connection, close the app and start `Ryurexflipper.bat` again. |
| "Ryurexflipper cannot start from a network path" | Copy the folder to your own PC. |
| The Python edition still does not start | Delete the `.venv` folder. The next start makes it again. |

## API key and login

| What you see | What to do |
|---|---|
| The bot does not send a key | You need the Verified role first, and your private messages must be open for server members. |
| "API key rejected" | Type `!apikey new` in **#api** and paste the new key everywhere you use it. The old key stops working. |
| You lost your key | It is shown only once. Type `!apikey new`. |

## Local Dashboard

| What you see | What to do |
|---|---|
| "Port ... is already in use by another program" | Close the other edition, or a container you started from the source code. They all use ports 3420, 3069 and 3670. |
| "It is not part of this copy of Ryurexflipper" | Another copy already runs a website on your PC. Stop that one first. |
| "This copy was built without the local website" | The app was built with `-NoWebsite`. Install Docker Desktop, or [build it again](12-build-from-source.md#build-the-two-editions) with the website. |
| The website opens but shows no prices | Wait a few minutes after the first start. Prices come from the OSRS Wiki, so you need the internet. |

To see which program uses a port, run this in PowerShell:

```powershell
Get-NetTCPConnection -State Listen -LocalPort 3420,3069,3670 | ForEach-Object { Get-Process -Id $_.OwningProcess }
```

## Docker

| What you see | What to do |
|---|---|
| "Docker did not start in time" | Open Docker Desktop yourself, wait until it is running and try again. |
| "Docker could not build Ryurexflipper" | The first build needs the internet and about 2 GB. The message shows where the log is. |
| "The Ryurexflipper container did not become ready in time" | Look at the log of the container in Docker Desktop. |
| The container stops at once, with a message about `change-me` | You run the source code version and did not set the two keys in `.env`. See [Docker](11-docker.md#from-the-source-code). |
| "config/docker.env is missing the service key" | Start the container from the app once: **Local Dashboard**, then **Start with Docker**. |

## RuneLite plugin

| What you see | What to do |
|---|---|
| No connection | Check **Enable Ryurex sync**, **Server** and **API key** in the plugin config. The **Settings** tab in the panel shows the status. |
| **Server** is **Local** and it does not connect | The engine on your PC must be running: press **Local Dashboard** in the app. Use the local API key, not your `!apikey` key. |
| Tracking stays empty | Turn on **Send my GE offers**. Only offers from then on are sent. For older trades, use **Import GE history**. |

## Lists or flips differ between places

- In the app, look at **Local** and **VPS** in the bottom bar. In Local mode nothing is synced with ryurexflipper.bond.
- If the **VPS** button is orange, press **Sync** and choose which data to keep.
- The plugin has its own **Server** setting. Set it to the same server as the app.

## Ask for help

Ask in the [Discord server](https://discord.gg/kYqgq2uDvB), or [open an issue](https://github.com/Ryurexflipper/RYUREX-OSRS-Ultimate-Flipper/issues/new/choose). Tell us which edition and version of Windows you use, what you did and what the message said.

Log files are in the `logs` folder. **Read them before you post them, and never post anything from `config` or `data`:** those folders hold your keys.
