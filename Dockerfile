# The website and the API as one service. See "Publish" in README.md.
FROM node:24-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
# Public settings of the website, which Render passes from the service's environment.
ARG VITE_SITE_URL=
ARG VITE_CONTACT_EMAIL=
RUN npm run build

FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /usr/local/bin/uv
WORKDIR /app
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    MALLOC_ARENA_MAX=2 \
    WEB_DIR=/app/web
COPY api/pyproject.toml api/uv.lock ./
RUN uv sync --locked --no-dev --no-cache
COPY api/alembic.ini ./
COPY api/app app/
COPY api/engine engine/
COPY api/migrations migrations/
COPY --from=web /web/dist web/
COPY scripts/start.sh scripts/release.sh ./
RUN python -m compileall -q app engine migrations \
    && useradd --system --no-create-home app
USER app
EXPOSE 8000
CMD ["/app/start.sh"]
