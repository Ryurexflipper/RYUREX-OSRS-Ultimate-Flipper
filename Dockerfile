# syntax=docker/dockerfile:1
# Ryurexflipper in one container: engine :3420, head :3069, website :3670, collector, stat cache (and the paper trader
# with RYUREX_PAPER_TRADER=1). The processes are started by scripts/container-start.sh.

FROM node:22-bookworm-slim AS web-deps
WORKDIR /app
COPY web/package.json web/package-lock.json ./
RUN npm ci

FROM node:22-bookworm-slim AS web-build
WORKDIR /app
COPY --from=web-deps /app/node_modules ./node_modules
COPY web/ ./
ARG NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:3420
ARG NEXT_PUBLIC_HEAD_AUTH_BASE_URL=http://127.0.0.1:3069
ARG NEXT_PUBLIC_BASE_PATH=
ARG NEXT_PUBLIC_SITE_URL=http://127.0.0.1:3670
ARG NEXT_PUBLIC_HCW=1
# The website server reaches the engine and account service inside the container, not through the published host
# ports, so the proxy rewrites use these in-container addresses whatever host ports are chosen.
ENV NEXT_PUBLIC_API_BASE_URL=$NEXT_PUBLIC_API_BASE_URL \
    NEXT_PUBLIC_HEAD_AUTH_BASE_URL=$NEXT_PUBLIC_HEAD_AUTH_BASE_URL \
    NEXT_PUBLIC_BASE_PATH=$NEXT_PUBLIC_BASE_PATH \
    NEXT_PUBLIC_SITE_URL=$NEXT_PUBLIC_SITE_URL \
    NEXT_PUBLIC_HCW=$NEXT_PUBLIC_HCW \
    ENGINE_INTERNAL_URL=http://127.0.0.1:3420 \
    HEAD_INTERNAL_URL=http://127.0.0.1:3069
RUN npm run build

FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    DEBIAN_FRONTEND=noninteractive \
    ENGINE_INTERNAL_URL=http://127.0.0.1:3420 \
    HEAD_INTERNAL_URL=http://127.0.0.1:3069

# Build/runtime libs needed by numpy/pandas/pyarrow/pillow.
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libfreetype6-dev \
    libgl1-mesa-dev \
    && rm -rf /var/lib/apt/lists/*

# Node runtime for the website (the standalone server needs only the node binary).
COPY --from=web-build /usr/local/bin/node /usr/local/bin/node

WORKDIR /app
COPY gui/requirements.txt /tmp/gui-requirements.txt
RUN pip install --no-cache-dir -r /tmp/gui-requirements.txt

COPY gui/ /app/gui/
COPY head/ /app/head/
COPY --from=web-build /app/.next/standalone /app/web/
COPY --from=web-build /app/.next/static /app/web/.next/static
COPY --from=web-build /app/public /app/web/public
COPY scripts/container-start.sh /usr/local/bin/container-start.sh

# Everything the services save goes to /data (one volume in docker-compose.yml). The one-minute collector finds its
# database through gui/data. Both the engine and the paper trader use RYUREX_FLEET_DB.
ENV RYUREX_APP_DATA_ROOT=/data \
    RYUREX_LOG_DIR=/data/logs \
    RYUREX_HEAD_DIR=/data/data/head \
    RYUREX_HEAD_PROFILE_DB=/data/data/head/data/ryurex_v3.db \
    RYUREX_USER_ROLES_DB=/data/data/user_roles.db \
    RYUREX_API_KEYS_PATH=/data/data/api_access_keys.json \
    RYUREX_FLEET_DB=/data/data/local_paper_fleet.db \
    ICON_CACHE_DIR=/data/cache/item-icons

# Non-root. A new volume takes over the owner of /data.
RUN chmod +x /usr/local/bin/container-start.sh \
    && mkdir -p /data /app/web/.next/cache \
    && ln -s /data/data /app/gui/data \
    && useradd --create-home --uid 10001 ryurex \
    && chown -R ryurex:ryurex /data /app
USER ryurex

EXPOSE 3420 3069 3670

HEALTHCHECK --interval=30s --timeout=8s --start-period=60s --retries=3 \
    CMD ["python", "-c", "import urllib.request as u; [u.urlopen('http://127.0.0.1:%d/health' % p, timeout=4) for p in (3420, 3069, 3670)]"]

CMD ["/usr/local/bin/container-start.sh"]
