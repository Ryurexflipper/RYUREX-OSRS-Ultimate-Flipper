# syntax=docker/dockerfile:1
# One container for the local services of Ryurexflipper: engine :3420, head :3069, website :3670 and the one-minute
# price collector. Built from the program files in this folder's parent; see docker-compose.yml.

# The website is already built. Its image library ships for Windows, so the Linux version of the same release is added.
FROM node:22-bookworm-slim AS web
WORKDIR /app/web
COPY services/web/ ./
RUN set -eu; \
    version="$(node -p "require('./node_modules/sharp/package.json').version")"; \
    npm install --prefix /tmp/sharp --no-save --no-audit --no-fund "sharp@$version"; \
    rm -rf node_modules/@img node_modules/sharp; \
    cp -r /tmp/sharp/node_modules/. node_modules/; \
    node -e "require('sharp')"; \
    mkdir -p .next/cache

FROM python:3.12-slim-bookworm
COPY --from=web /usr/local/bin/node /usr/local/bin/node

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
COPY docker/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt

# Non-root. Everything the services write goes to the /data volume, with the same layout as the app's own folder.
# The collector finds its database through gui/data.
RUN useradd --create-home --uid 10001 ryurex \
    && mkdir -p /app/gui /data \
    && ln -s /data/data /app/gui/data \
    && chown ryurex:ryurex /data

COPY docker/container-start.sh /usr/local/bin/container-start.sh
COPY services/gui/ /app/gui/
COPY services/head/ /app/head/
COPY --from=web /app/web/ /app/web/
RUN chmod +x /usr/local/bin/container-start.sh && chown -R ryurex:ryurex /app/web/.next/cache

ENV RYUREX_APP_DATA_ROOT=/data \
    RYUREX_LOG_DIR=/data/logs \
    RYUREX_HEAD_DIR=/data/data/head \
    RYUREX_HEAD_PROFILE_DB=/data/data/head/data/ryurex_v3.db \
    RYUREX_USER_ROLES_DB=/data/data/user_roles.db \
    RYUREX_API_ACCESS_ENABLED=true \
    ICON_CACHE_DIR=/data/cache/item-icons \
    ENGINE_INTERNAL_URL=http://127.0.0.1:3420 \
    HEAD_INTERNAL_URL=http://127.0.0.1:3069

USER ryurex
VOLUME /data
EXPOSE 3420 3069 3670

HEALTHCHECK --interval=30s --timeout=8s --start-period=90s --start-interval=3s --retries=3 \
    CMD ["python", "-c", "import urllib.request as u; [u.urlopen('http://127.0.0.1:%d/health' % p, timeout=4) for p in (3420, 3069, 3670)]"]

CMD ["/usr/local/bin/container-start.sh"]
