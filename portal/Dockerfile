# syntax=docker/dockerfile:1
# The hermes-access portal image: React UI + FastAPI BFF. Build context = the repo root:
#   docker build -f portal/Dockerfile -t hermes-access-portal .
# Every base image is pinned by digest (`docker buildx imagetools inspect <ref>`); bump them in a PR.

# --- web: build the UI (needs the JSON schemas that `gen:api` turns into TypeScript types) ---
# node:22-slim (22 LTS)
FROM node:22-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb AS web
WORKDIR /src/portal/web
COPY portal/web/package.json portal/web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY portal/web/ ./
COPY schemas/ /src/schemas/
COPY portal/backend/schema/ /src/portal/backend/schema/
RUN npm run build && npm run gen:api -- --check

# --- deps: the locked runtime dependencies plus the portal itself, in /app/.venv (no dev tools) ---
# python:3.14-slim
FROM python:3.14-slim@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604 AS deps
# uv 0.13.9
COPY --from=ghcr.io/astral-sh/uv:0.13.9@sha256:d3b601f0c7b118bc1753febf7c41cc80981df678445e0254284eecf84db79a7d /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_NO_CACHE=1
WORKDIR /src
COPY pyproject.toml uv.lock ./
COPY packages/ packages/
COPY plugin/ plugin/
COPY portal/backend/ portal/backend/
RUN uv export --frozen --no-dev --package hermes-access-portal --no-emit-workspace --no-emit-project \
        --output-file /tmp/requirements.txt \
    && uv venv --python /usr/local/bin/python /app/.venv \
    && uv pip install --python /app/.venv/bin/python --require-hashes --no-deps -r /tmp/requirements.txt \
    && uv pip install --python /app/.venv/bin/python --no-deps ./packages/hermes-access-client ./portal/backend

# --- runtime: same base digest as deps (the venv's interpreter symlink resolves), no build tools ---
FROM python:3.14-slim@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604 AS runtime
LABEL org.opencontainers.image.title="hermes-access-portal" \
      org.opencontainers.image.description="The hermes-access portal: a FastAPI BFF and React UI in front of the Hermes /access/v1 API." \
      org.opencontainers.image.source="https://github.com/ejlevin1/hermes-access" \
      org.opencontainers.image.licenses="MIT"
ENV PATH=/app/.venv/bin:$PATH \
    PORTAL_STATIC_DIR=/app/static \
    PORTAL_CACHE_DIR=/data \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp
RUN install -d -o 10001 -g 10001 /data
COPY --from=deps /app/.venv /app/.venv
COPY --from=web /src/portal/web/dist /app/static
WORKDIR /app
USER 10001:10001
# Read-only root filesystem: the process writes only /tmp (tmpfs) and /data (the cache volume).
VOLUME /data
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-m", "hermes_access_portal.healthcheck"]
CMD ["python", "-m", "hermes_access_portal"]
