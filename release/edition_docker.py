"""The docker folder of both editions (exe and Python): everything needed to run the local services in a container.

Used by assemble_allinone.py and assemble_python.py. The app side is gui/app/backend/edition_container.py.
"""
from __future__ import annotations

from pathlib import Path

RELEASE = Path(__file__).resolve().parent
TEMPLATES = RELEASE / "docker-edition"
REQUIREMENTS = RELEASE.parent / "gui" / "requirements.txt"
FILES = ("Dockerfile", "Dockerfile.dockerignore", "docker-compose.yml", "container-start.sh")
NOT_IMPORTED = {"discord.py", "docker", "joblib", "psutil"}  # no service in the container uses these
EXE = "RyurexFlipperUltimateGUI.exe"
# The website stage of an edition that was made without a website build (--no-website): Docker builds it from the source.
WEB_FROM_SOURCE = """\
# This edition was made without a website build, so the website is built here from its source.
FROM node:22-bookworm-slim AS web-build
WORKDIR /src
COPY services/web/package.json services/web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY services/web/ ./
ENV NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:3420 \\
    NEXT_PUBLIC_HEAD_AUTH_BASE_URL=http://127.0.0.1:3069 \\
    NEXT_PUBLIC_SITE_URL=http://127.0.0.1:3670 \\
    NEXT_PUBLIC_BASE_PATH= \\
    NEXT_TELEMETRY_DISABLED=1 \\
    ENGINE_INTERNAL_URL=http://127.0.0.1:3420 \\
    HEAD_INTERNAL_URL=http://127.0.0.1:3069
RUN npm run build

FROM node:22-bookworm-slim AS web
WORKDIR /app/web
COPY --from=web-build /src/.next/standalone/ ./
COPY --from=web-build /src/.next/static/ ./.next/static/
COPY --from=web-build /src/public/ ./public/
RUN mkdir -p .next/cache

"""


def requirements() -> str:
    """The pinned packages of the server images, without the ones this container does not need."""
    lines = [line.strip() for line in REQUIREMENTS.read_text(encoding="utf-8").splitlines()]
    return "\n".join(line for line in lines
                     if line and not line.startswith("#") and line.split("==")[0].lower() not in NOT_IMPORTED) + "\n"


def web_from_source(dockerfile: str) -> str:
    start, end = dockerfile.index("# The website is already built."), dockerfile.index("FROM python:")
    return dockerfile[:start] + WEB_FROM_SOURCE + dockerfile[end:]


def copy_docker(app: Path, web_source: bool = False) -> None:
    """Write <app>/docker. The edition (exe or python) decides the names of the image, container and volume."""
    edition = "exe" if (app / EXE).is_file() else "python"
    target = app / "docker"
    target.mkdir(parents=True, exist_ok=True)
    texts = {name: (TEMPLATES / name).read_text(encoding="utf-8").replace("@EDITION@", edition) for name in FILES}
    texts["requirements.txt"] = requirements()
    if web_source:
        texts["Dockerfile"] = web_from_source(texts["Dockerfile"])
    for name, text in texts.items():
        (target / name).write_text(text, encoding="utf-8", newline="\n")  # Linux reads these files
