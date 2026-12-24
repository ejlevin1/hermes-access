# The pinned image in which devx (and contributors) lint and test hermes-access. Nothing Python-related is needed on
# the host: the interpreter, uv, the locked dev environment and the public-check tools all live here.
# The base and uv match portal/Dockerfile (Python 3.14, the Python the Hermes gateway runs); bump them together.
# python:3.14-slim
FROM python:3.14-slim@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604 AS suite
# uv 0.13.9
COPY --from=ghcr.io/astral-sh/uv:0.13.9@sha256:d3b601f0c7b118bc1753febf7c41cc80981df678445e0254284eecf84db79a7d /uv /uvx /usr/local/bin/

ARG TARGETARCH
ARG GITLEAKS_VERSION=8.30.1
ARG GH_VERSION=2.108.0

# git for sessions and public-check, curl to fetch the tools below.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl git \
    && rm -rf /var/lib/apt/lists/*

# Prebuilt tools from their GitHub releases, sha256 per architecture (the release asset digests). gitleaks is the
# version CI's public-check installs.
RUN set -eu; \
    case "$TARGETARCH" in \
      amd64) gl=x64; gl_sha=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb; \
             gh_sha=09e70fd99387e52be0194131aafbac111d3404970ccc0a936f77654bba5f691e ;; \
      arm64) gl=arm64; gl_sha=e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080; \
             gh_sha=46bb1b078dc84ce817b6a14dc1eeb3e1d7c7e6c16f61a84b73ed8a2f4466df02 ;; \
      *) echo "unsupported architecture: $TARGETARCH" >&2; exit 1 ;; \
    esac; \
    tmp="$(mktemp -d)"; cd "$tmp"; \
    fetch() { curl -sSfL -o "$1" "$2" && echo "$3  $1" | sha256sum -c -; }; \
    fetch gitleaks.tgz "https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/gitleaks_${GITLEAKS_VERSION}_linux_${gl}.tar.gz" "$gl_sha"; \
    tar -xzf gitleaks.tgz gitleaks && install gitleaks /usr/local/bin/; \
    fetch gh.tgz "https://github.com/cli/cli/releases/download/v${GH_VERSION}/gh_${GH_VERSION}_linux_${TARGETARCH}.tar.gz" "$gh_sha"; \
    tar -xzf gh.tgz --strip-components=2 -C /usr/local/bin "gh_${GH_VERSION}_linux_${TARGETARCH}/bin/gh"; \
    cd /; rm -rf "$tmp"; \
    gitleaks version && gh --version && uv --version

# Tests and public-check use git; the worktree is owned by the host user.
RUN git config --system init.defaultBranch main \
    && git config --system --add safe.directory '*'

# The locked dev environment lives outside the bind-mounted worktree (a host .venv is no use to Linux):
# VIRTUAL_ENV/PATH put it first, so steps call ruff, pytest and the other tools directly. tools/ (./hacdev) gets its
# own venv; a step points UV_PROJECT_ENVIRONMENT at it. The uv cache is baked too, so uv works offline.
ENV UV_PYTHON=/usr/local/bin/python3.14 \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_CACHE_DIR=/opt/hermes-access/uv-cache \
    VIRTUAL_ENV=/opt/hermes-access/venv \
    HAC_TOOLS_VENV=/opt/hermes-access/tools-venv \
    PATH=/opt/hermes-access/venv/bin:$PATH

# Sessions and tests run as a normal user (the harness CLI refuses to skip permission prompts as root).
# devx refuses volume mounts in devcontainer.json: every container keeps its own environment.
RUN useradd --create-home --uid 1000 --shell /bin/bash dev \
    && mkdir -p /opt/hermes-access /workspaces/hermes-access \
    && chown -R dev:dev /opt/hermes-access /workspaces

USER dev

# Bake the locked dependencies: only the manifests and READMEs are copied, with stub packages, so this layer is
# rebuilt only when a manifest or a lock changes. The workspace members install editable at their worktree paths
# (/workspaces/hermes-access/...), where the bind-mounted worktree supplies the real sources at run time. A new
# workspace member needs its own lines here and in Dockerfile.dockerignore. The published 0.1.1 client the compat
# tests install is cached as well. The devcontainer CLI remaps dev's uid to the host user's
# (updateRemoteUserUID), so the baked venvs and cache are made writable by any uid, in the same layer.
WORKDIR /workspaces/hermes-access
COPY --chown=dev:dev pyproject.toml uv.lock ./
COPY --chown=dev:dev packages/hermes-access-client/pyproject.toml packages/hermes-access-client/README.md packages/hermes-access-client/
COPY --chown=dev:dev packages/hermes-access-admin/pyproject.toml packages/hermes-access-admin/README.md packages/hermes-access-admin/
COPY --chown=dev:dev packages/hermes-access-cli/pyproject.toml packages/hermes-access-cli/README.md packages/hermes-access-cli/
COPY --chown=dev:dev plugin/pyproject.toml plugin/
COPY --chown=dev:dev portal/backend/pyproject.toml portal/backend/README.md portal/backend/
COPY --chown=dev:dev tools/pyproject.toml tools/uv.lock tools/
RUN set -eu; \
    for p in client admin cli; do d="packages/hermes-access-$p/src/hermes_access_$p"; mkdir -p "$d"; : > "$d/__init__.py"; done; \
    mkdir -p plugin/hermes_access_plugin portal/backend/src/hermes_access_portal tools/src/hac_tools; \
    : > plugin/hermes_access_plugin/__init__.py; : > portal/backend/src/hermes_access_portal/__init__.py; \
    : > tools/src/hac_tools/__init__.py; \
    UV_PROJECT_ENVIRONMENT="$VIRTUAL_ENV" uv sync --locked --all-packages --compile-bytecode; \
    UV_PROJECT_ENVIRONMENT="$HAC_TOOLS_VENV" uv sync --locked --project tools --compile-bytecode; \
    uv venv -q /tmp/compat && uv pip install -q --python /tmp/compat/bin/python hermes-access-client==0.1.1; \
    rm -rf /tmp/compat /workspaces/hermes-access/* /workspaces/hermes-access/.[!.]*; \
    chmod -R a+rwX /opt/hermes-access

WORKDIR /workspaces
