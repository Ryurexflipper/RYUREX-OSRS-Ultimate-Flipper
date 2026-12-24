# Build from source

Build the Windows app here, or run and change the source code. After a build, [install your edition](10-install-and-update.md).

## What is where

| Folder | What is in it | Made with |
|---|---|---|
| `gui/app/backend` | Engine: prices, scores, scans and the paper trader | Python, FastAPI |
| `gui/app/frontend` | Desktop app | Python, Tkinter |
| `head` | Account service | Python, FastAPI |
| `web` | Website | Next.js, TypeScript |
| `scripts` | Start and build scripts | PowerShell, Bash |
| `release` | Checks, templates and Docker files of the two editions | Python |

## Run it without building an edition

- **With Docker:** see [Docker](11-docker.md#from-the-source-code).
- **Without Docker:** you need Python 3.12 and Node.js 22. Copy `.env.example` to `.env` and set the two keys, as described on that page.

| | Linux or macOS | Windows (PowerShell) |
|---|---|---|
| Once | `./scripts/run-loose.sh setup` | `.\scripts\run-loose.ps1 setup` |
| Start everything | `./scripts/run-loose.sh all` | `.\scripts\run-loose.ps1 all` |
| Start one part | `./scripts/run-loose.sh engine` | `.\scripts\run-loose.ps1 engine` |

The parts are `engine`, `head`, `web`, `collector`, `stat-cache` and `paper`. They always use the ports 3420, 3069 and 3670; the port settings in `.env` are for Docker only. The website prints a warning about `next start` and `standalone`; you can ignore it.

To start the desktop app from the source code on Windows, start the services first and then double-click `RyurexFlipperUltimateGUI-Python.bat`.

## Build the two editions

You need 64-bit Windows, [Python 3.12, 64-bit](https://www.python.org/downloads/), [Git](https://git-scm.com/downloads/win) and the internet. Open PowerShell and run the steps in this order. If you want only one edition, skip step 2 or 3.

```powershell
git clone https://github.com/Ryurexflipper/RYUREX-OSRS-Ultimate-Flipper.git C:\build\Ryurexflipper
cd C:\build\Ryurexflipper
Set-ExecutionPolicy -Scope Process Bypass    # allows the scripts in this window only
```

### 1. Build the website

Skip this step if you [build without the website](#build-without-the-website).

```powershell
.\scripts\build-web.ps1 -NodeDir C:\build\node
```

This downloads Node.js 22 from nodejs.org, checks it against the official checksum and builds the website in the `web` folder. The addresses of the engine and the account service are fixed at this moment, so a website that was built for another server cannot be used.

### 2. Build the exe edition

```powershell
.\scripts\build-allinone.ps1 -WebBuild .\web -NodeExe C:\build\node\node.exe -OutDir C:\build\out -VenvDir C:\build\venv
```

The result is `C:\build\out\Ryurexflipper`. The output folder must be empty, so build this edition before the Python edition.

### 3. Build the Python edition

```powershell
.\scripts\build-python-edition.ps1 -WebBuild .\web -NodeExe C:\build\node\node.exe -OutDir C:\build\out -VenvDir C:\build\venv
```

The result is `C:\build\out\Ryurexflipper Python`.

### Build without the website

You do not need `build-web.ps1` or Node.js if you do not want the website on your own PC, or want to run it only in Docker. Skip step 1 and use `-NoWebsite` in step 2 or 3:

```powershell
.\scripts\build-allinone.ps1 -NoWebsite -OutDir C:\build\out -VenvDir C:\build\venv
.\scripts\build-python-edition.ps1 -NoWebsite -OutDir C:\build\out -VenvDir C:\build\venv
```

- **With Docker:** press **Local Dashboard** and choose **Start with Docker**. Docker builds the website from its source the first time.
- **Without Docker:** the desktop app works as usual, but **Local Dashboard** can only open ryurexflipper.bond.
- **RuneLite plugin:** its **Local** server needs the engine that **Local Dashboard** starts. Without Docker, leave **Server** on **VPS (ryurexflipper.bond)** in the plugin.

Do you want the website later? Run step 1 and build again.

### Check the result

Each script looks for missing modules, private files and secrets, and must end with `checks: 0 problems`. If it does not, do not share the folder. A line that starts with `note: random match` is not a problem: it is about unchanged library files.

- **Do not open a build that you want to share.** The app saves your key in its folder when you log in. Test a copy.
- Every build gives an `.exe` with a different checksum. That is normal.
- To build again into the same folder, add `-Force`. This deletes the old build, with any data in it.

Before you send a change, read [CONTRIBUTING.md](../CONTRIBUTING.md).
