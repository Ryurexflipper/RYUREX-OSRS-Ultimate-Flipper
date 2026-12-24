# Security policy

## Report a vulnerability

**Please do not post security problems in a public issue or on Discord.**

Use [**Report a vulnerability**](../../security/advisories/new) on this repository's Security tab. Only the maintainer can
see the report. If that button is missing, open an issue that says only "I have a security report", without details.

Please include:

- which part is affected: website, engine, account service, desktop app or plugin
- the steps to reproduce it, and what an attacker could do with it
- the version or commit you tested

Leave out real API keys, tokens, IP addresses and other people's data.

This is a one-person project, so there is no guaranteed response time and no paid bounty.

## Supported versions

| Version | Security fixes |
|---|---|
| Latest release and the `main` branch | Yes |
| Older releases | No, please update |

## Testing rules

- Test on your own copy, not on ryurexflipper.bond or on other people's accounts.
- Do not run denial-of-service or automated load tests against the live site.

## If you run your own copy

- **Keep it local by default.** The Docker setup listens only on `127.0.0.1`. The engine and the account service should
  never be reachable from the internet directly.
- **To publish the website,** put it behind a reverse proxy with HTTPS, and expose only the website.
- **Use a long random key.** The container refuses to start with the `change-me` placeholder.
- **Never commit `.env`,** databases, logs or keys.
- **If a key leaks,** replace it straight away. Deleting the commit or message is not enough.

## Your API key

Treat your key like a password. The server stores only a hash of it. If you shared it by accident, run `!apikey new` in the
Discord **#api** channel, and the old key stops working.
