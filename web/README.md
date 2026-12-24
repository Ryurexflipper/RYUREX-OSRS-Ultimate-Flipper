# Website

The Ryurexflipper website, made with Next.js 16 and TypeScript. How the parts work together: [docs/9-how-it-works.md](../docs/9-how-it-works.md).

Start the engine and the account service first, as described in [Build from source](../docs/12-build-from-source.md). Then, in this folder:

```bash
npm ci               # once: install the packages
npm run dev          # http://127.0.0.1:3670, reloads when you change a file
npm run typecheck
npm run lint
npm run build        # the build that Docker and the editions use
```

The addresses of the engine and the account service are read when the website is built: `NEXT_PUBLIC_API_BASE_URL`, `NEXT_PUBLIC_HEAD_AUTH_BASE_URL`, `ENGINE_INTERNAL_URL` and `HEAD_INTERNAL_URL`. Without them the ports 3420 and 3069 on your own PC are used.

`AGENTS.md` and `CLAUDE.md` hold a note for AI coding tools. `npm run dev` writes it again when it is missing.
