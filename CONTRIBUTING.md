# Contributing to Ryurexflipper

Thanks for helping. Small, focused changes that you have tried in the running app are the easiest to accept.

## Before you start

- Search the open issues and pull requests first.
- For a new feature, open an issue before you build it, so we can agree on the direction.
- Keep each pull request to one fix or feature. Leave out unrelated formatting and file moves.
- If you use an AI coding tool, check and test the result yourself. Bulk generated pull requests may be closed.

## Project layout

| Part | Folder | Built with |
|---|---|---|
| Engine: prices, scoring, scans, paper trader | `gui/app/backend` | Python, FastAPI |
| Desktop app | `gui/app/frontend` | Python, Tkinter |
| Account service | `head` | Python, FastAPI |
| Website | `web` | Next.js, TypeScript |
| RuneLite plugin | [separate repository](https://github.com/Ryurexflipper/ryurexflipper-runelite-plugin) | Java |

## Set it up

Follow [Run it yourself](README.md#run-it-yourself). To work on the website with live reload, start the engine and account
service first, then:

```bash
cd web
npm ci
npm run dev
```

## Check your change

```bash
# Python: every file you changed must compile
python -m py_compile path/to/file.py

# Website, inside web/
npx tsc --noEmit
npx eslint path/to/file.tsx

# Docker
docker compose up --build -d
docker compose logs --tail=120
```

The full test suite is not in this repository yet. The maintainer runs it before merging. Say in your pull request what you
tested and what you did not.

## Pull requests

Target the `main` branch and include:

- what was wrong or missing, and what changed
- how you tested it
- screenshots for anything visible
- a linked issue, for example `Fixes #123`

Commit messages follow Conventional Commits, for example `fix(web): show the buy limit on mobile`.

## Trading logic

Changes to scoring, margins, Picks, backtests or the paper trader need extra care:

- Include the Grand Exchange tax and buy limits in every profit figure.
- Do not tune on the same data you report results on.
- State the sample size. Prefer settings that also work when nudged a little over one lucky best result.
- Label simulated results as simulated.

## Style

- Match the existing look. Reuse the theme colours and components that are already there.
- Show gold amounts in full (`1,234,567`). Short forms are only for chart axes.
- Dark mode is the default.
- Do not hardcode addresses, ports or limits that already have a setting.
- Routes that return a user's own data must require that user's key or session.

## Security

Never put keys, tokens, IP addresses or personal data in an issue or pull request. Report vulnerabilities privately, as
described in [SECURITY.md](SECURITY.md).

## License

By contributing, you agree that your work is licensed under [AGPL-3.0-or-later](LICENSE).
