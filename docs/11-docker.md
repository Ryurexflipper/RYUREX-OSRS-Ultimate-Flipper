# Docker

Docker is optional. There are two ways to use it, and they are separate from each other.

| | From the desktop app | From the source code |
|---|---|---|
| For | Normal use, with the exe or Python edition | Running or changing the source code |
| Start with | **Local Dashboard**, then **Start with Docker** | `docker compose up --build -d` |
| Settings | The app makes them | You fill in `.env` |
| Your flips and lists | Kept equal with the app | Only in the container |

In both cases one container runs everything. It can only be reached from your own PC:

| Port | Service |
|---|---|
| 3670 | Website: <http://127.0.0.1:3670> |
| 3420 | Engine: prices, scores, picks and scans |
| 3069 | Account service: your flips, favourites and alerts |

## From the desktop app

You need [Docker Desktop](https://docs.docker.com/get-docker/), the internet and about 2 GB of disk space.

1. Press **Local Dashboard** in the app.
2. Choose **Start with Docker**. If Docker Desktop is not running, the app starts it.
3. Wait. The first time takes several minutes, because the container is built on your PC. The button shows the progress.

Did you build the app with [`-NoWebsite`](12-build-from-source.md#build-without-the-website)? Then Docker also builds the website itself, so the first start takes longer.

The website then opens in your browser. When you press **Local Dashboard** again you can open the website, stop the container, or switch to running it without Docker.

**Your data.** The app's own data is the main copy. Flips, favourites, blocklist, alerts and presets are synced with the container when it starts, every three minutes, when you press **Sync** and when you close the app.

**By hand.** After you have started it from the app once, you can also use these commands in the `docker` folder of your edition:

```bash
docker compose up -d --build    # start, and rebuild after an update
docker compose logs -f          # follow the logs, stop with Ctrl+C
docker compose stop             # stop, and keep the data
```

They need the file `config\docker.env`, which the app makes. It holds a key, so do not share it.

## From the source code

You need [Docker](https://docs.docker.com/get-docker/) and [Git](https://git-scm.com/downloads).

```bash
git clone https://github.com/Ryurexflipper/RYUREX-OSRS-Ultimate-Flipper.git
cd RYUREX-OSRS-Ultimate-Flipper
cp .env.example .env
```

Open `.env` and replace both `change-me` keys, `RYUREX_API_KEYS` and `ENGINE_INTERNAL_API_KEY`, with the **same** long random value. This makes one:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Then start it:

```bash
docker compose up --build -d
```

Open <http://127.0.0.1:3670>. Prices fill in while the collector runs.

### Settings in `.env`

| Setting | Default | What it does |
|---|---|---|
| `RYUREX_API_KEYS`, `ENGINE_INTERNAL_API_KEY` | none | The key between the website and the engine. Both must be the same. The container does not start with the example value. |
| `WEB_PORT`, `ENGINE_PORT`, `HEAD_PORT` | 3670, 3420, 3069 | Ports on your PC. Run `docker compose up --build -d` after a change. |
| `RYUREX_PAPER_TRADER` | 0 | 1 also runs the paper trader: simulated trades, never real ones. |
| `RYUREX_FLEET_SERVER_FLEETS` | 8 | Number of simulated traders, up to 16. |
| `RYUREX_FLEET_SERVER_CAPITAL_GP` | 250000000 | Simulated gp for each trader. |
| `RYUREX_FLEET_SERVER_HOLD_FLEETS` | 0 | How many of those traders use the experimental "Hold to target" style. |
| `RYUREX_HCW`, `NEXT_PUBLIC_HCW` | 1 | 0 switches [Hardcore Worlds](14-hardcore-worlds.md) off. |
| `RYUREX_PICK_LOG` | 0 | 1 logs the top Picks every 15 minutes and checks them later against recorded prices. |

### Useful commands

```bash
docker compose ps               # is it running and healthy?
docker compose logs --tail=120  # the last log lines
docker compose stop             # stop, and keep the data
git pull                        # update, then run: docker compose up --build -d
```

## Remove the container

Run this in the folder with the `docker-compose.yml` you used:

```bash
docker compose down
```

This keeps your data. Everything the services save is in one Docker volume, named `data` in `docker-compose.yml`: databases, accounts, sign-ins, settings, cache and logs.

> **Warning:** `docker compose down --volumes` also deletes the data in the container for good. With the source code version that is your only copy.

Something wrong? See [Troubleshooting](13-troubleshooting.md#docker).
