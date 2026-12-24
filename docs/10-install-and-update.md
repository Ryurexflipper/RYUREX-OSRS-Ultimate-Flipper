# Install and update the desktop app

You build the app yourself from the source code; there is no ready-made `.exe` to download. There are two editions for 64-bit Windows. Both contain the desktop app and everything needed to run the website on your own PC. Pick one.

| | Exe edition | Python edition |
|---|---|---|
| Best for | Most people | People who want to read or change the code |
| Needs Python to run | No | Yes, [Python 3.12, 64-bit](https://www.python.org/downloads/) |
| Start it with | `RyurexFlipperUltimateGUI.exe` | `Ryurexflipper.bat` |
| First start | Opens directly | Downloads its packages, which takes a few minutes |

You can build both without the website for your own PC, or let Docker build it: see [Build without the website](12-build-from-source.md#build-without-the-website).

You also need a free API key to log in. See [How to get an API key](1-start.md#how-to-get-an-api-key).

## Install the exe edition

1. Build it: follow [Build the two editions](12-build-from-source.md#build-the-two-editions), steps 1 and 2.
2. Copy the whole folder `C:\build\out\Ryurexflipper` to a place you can write to, for example `C:\Ryurexflipper`. Keep all files together: the `.exe` does not work without the folders next to it.
3. Double-click `RyurexFlipperUltimateGUI.exe` and paste your API key.

## Install the Python edition

1. Build it: follow [Build the two editions](12-build-from-source.md#build-the-two-editions), steps 1 and 3.
2. Copy the whole folder `C:\build\out\Ryurexflipper Python` to a short path you can write to, for example `C:\Ryurexflipper`.
3. Double-click `Ryurexflipper.bat`. The first start needs the internet: it installs the packages into a `.venv` folder next to it. Keep the window open until the app appears.
4. Paste your API key.

If you move the folder later, the next start sets up `.venv` again by itself.

## What is in the folder

| Folder | What it holds | Keep it when you update? |
|---|---|---|
| `data` | Your flips, lists and session | Yes |
| `config` | Your settings and API key | Yes |
| `cache` | Prices and pictures that were downloaded | Yes |
| `logs` | Log files, useful when something goes wrong | Yes |
| `services`, `docker`, `_internal` | Program files | No, replace them |
| `.venv` | Python packages (Python edition only) | Not needed, it is made again |

The first four are made when you use the app. **They contain your keys, so never share them.**

## Back up

Close the app, then copy `data`, `config`, `cache` and `logs` to a safe place.

## Update

When the app starts, it asks GitHub if there is a newer release. If there is, a bar at the bottom of the window links to the releases page. The app never downloads or installs anything by itself, and it sends no key or account data; GitHub does see your IP address. To turn the check off, open **Info** and untick **Check for updates when the app starts**.

1. In the repository, run `git pull` and build your edition again. Add `-Force` to the last command: it replaces the old build in `C:\build\out`.
2. Close the app.
3. Make a backup.
4. Replace everything in your app folder with the new build, except `data`, `config`, `cache` and `logs`.
5. Start the app. If you use Docker, choose **Start with Docker** again; the app builds the new version by itself.

## Remove

Close the app. If you used Docker, first follow [Remove the container](11-docker.md#remove-the-container). Then delete the folder.

Next: [run the website on your own PC](8-run-it-locally.md).
