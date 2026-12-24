# Account service

A small FastAPI service on port 3069. It keeps sign-ins, favourites, the blocklist, alerts and settings. Prices and scores come from the engine in `gui/app/backend`. How the parts work together: [docs/9-how-it-works.md](../docs/9-how-it-works.md).

| Path | What it is |
|---|---|
| `api/app.py` | The routes |
| `auth/` | Sign-in and sessions |
| `sync/` | Sync state |
| `profile_store.py` | The database with each user's lists and settings |
| `paths.py` | Where data is kept |

## Where it keeps data

With `RYUREX_APP_DATA_ROOT` set, as in Docker and in the desktop editions, everything is in `data/head` below that folder. Without it, the service writes to `auth`, `cache`, `config`, `data`, `logs` and `sync` in this folder. Git ignores those files, because they can hold keys.

## Two kinds of routes

| Routes | Who may use them |
|---|---|
| `/api/v1/auth/*` and `/api/v1/sync/*` | A signed-in user, for that user's own data only |
| `/auth/*`, `/profile/*`, `/sync/*`, `/config/*`, `/status`, `/api/v1/local/*` | Only programs on the same PC. They control this copy of Ryurexflipper |

**If you publish the website, block `/_head/*` and `/api/v1/local/*` in your reverse proxy.** The website passes `/_head/*` on to the second kind of routes. See also [SECURITY.md](../SECURITY.md).

To run it, see [Build from source](../docs/12-build-from-source.md).
