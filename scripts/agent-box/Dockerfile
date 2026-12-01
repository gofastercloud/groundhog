# syntax=docker/dockerfile:1
# Lightweight, hardened offline container image for Groundhog agent-box.
# Built locally via `agent-box --build` (auto-built on first run).

FROM ghcr.io/astral-sh/uv:0.9 AS uv-bin

FROM python:3.13-slim AS tools-bin
ARG TARGETARCH
ARG GITLEAKS_VERSION=8.30.1
ARG NUSHELL_VERSION=0.117.0

# hadolint ignore=DL3008
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates \
      curl \
      tar \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /out \
    && case "${TARGETARCH}" in \
         arm64) GITLEAKS_ARCH="arm64"; NU_ARCH="aarch64-unknown-linux-gnu" ;; \
         amd64) GITLEAKS_ARCH="x64"; NU_ARCH="x86_64-unknown-linux-gnu" ;; \
         *) echo "Unsupported TARGETARCH: ${TARGETARCH}" >&2; exit 1 ;; \
       esac \
    && curl -fsSL "https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/gitleaks_${GITLEAKS_VERSION}_linux_${GITLEAKS_ARCH}.tar.gz" \
       | tar -xz -C /out gitleaks \
    && curl -fsSL "https://github.com/nushell/nushell/releases/download/${NUSHELL_VERSION}/nu-${NUSHELL_VERSION}-${NU_ARCH}.tar.gz" \
       | tar -xz --strip-components=1 -C /out "nu-${NUSHELL_VERSION}-${NU_ARCH}/nu" \
    && chmod 0755 /out/gitleaks /out/nu

FROM python:3.13-slim

ARG RUFF_VERSION=0.17.0
ARG PYTEST_VERSION=9.2.0
ARG TY_VERSION=0.0.109
ARG PRE_COMMIT_VERSION=4.7.0
ARG YAMLLINT_VERSION=1.38.0
ARG ANSIBLE_CORE_VERSION=2.22.0
ARG ANSIBLE_LINT_VERSION=26.11.0
ARG ANSIBLE_COMMUNITY_GENERAL_VERSION=13.2.0

ENV DEBIAN_FRONTEND=noninteractive \
    UV_TOOL_DIR=/opt/uv-tools \
    UV_TOOL_BIN_DIR=/usr/local/bin \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON_PREFERENCE=only-system \
    ANSIBLE_COLLECTIONS_PATH=/usr/share/ansible/collections \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Debian slim repos rotate old point-release deb versions on security updates.
# hadolint ignore=DL3008
RUN apt-get update && apt-get install -y --no-install-recommends \
      bash \
      ca-certificates \
      git \
      jq \
      make \
      openssh-client \
      ripgrep \
      shellcheck \
      stow \
      tmux \
      zsh \
    && rm -rf /var/lib/apt/lists/* \
    && git config --system safe.directory '*'

COPY --from=uv-bin /uv /uvx /usr/local/bin/
COPY --from=tools-bin /out/gitleaks /out/nu /usr/local/bin/

# Bake in Groundhog's 7-day supply-chain cooldown for uv.
RUN mkdir -p /etc/uv && printf 'exclude-newer = "7 days"\n' > /etc/uv/uv.toml

# Pre-install pinned verification/lint/test tools (compatible with 7-day cooldown),
# install community.general for Ansible syntax/lint checks, and seed /opt/uv-cache
# with hash-verified pytest wheels (built at /tmp/uv-cache so internal symlinks
# resolve cleanly when copied into /tmp/uv-cache at container startup).
RUN uv tool install "ruff==${RUFF_VERSION}" \
    && uv tool install "pytest==${PYTEST_VERSION}" \
    && uv tool install "ty==${TY_VERSION}" \
    && uv tool install "pre-commit==${PRE_COMMIT_VERSION}" \
    && uv tool install "yamllint==${YAMLLINT_VERSION}" \
    && uv tool install "ansible-core==${ANSIBLE_CORE_VERSION}" \
    && uv tool install "ansible-lint==${ANSIBLE_LINT_VERSION}" \
    && ansible-galaxy collection install "community.general:${ANSIBLE_COMMUNITY_GENERAL_VERSION}" \
       -p /usr/share/ansible/collections \
    && chmod -R a+rX /usr/share/ansible/collections \
    && UV_CACHE_DIR=/tmp/uv-cache sh -c ' \
         printf "pytest==%s\npackaging==26.3\n" "${PYTEST_VERSION}" \
           | uv pip compile --generate-hashes - -o /tmp/pytest-req.txt \
         && uv venv /tmp/seed-venv \
         && uv pip install --python /tmp/seed-venv/bin/python --require-hashes -r /tmp/pytest-req.txt \
         && rm -rf /tmp/seed-venv /tmp/pytest-req.txt' \
    && mv /tmp/uv-cache /opt/uv-cache \
    && chmod -R a+rX /opt/uv-cache

# Seed writable tmpfs UV_CACHE_DIR from read-only /opt/uv-cache on container start.
RUN printf '%s\n' \
      '#!/bin/sh' \
      'if [ -d /opt/uv-cache ] && [ -n "${UV_CACHE_DIR:-}" ] && [ ! -e "${UV_CACHE_DIR}/CACHEDIR.TAG" ]; then' \
      '  mkdir -p "${UV_CACHE_DIR}" && cp -a /opt/uv-cache/. "${UV_CACHE_DIR}/"' \
      'fi' \
      'exec "$@"' \
      > /usr/local/bin/agent-box-entrypoint \
    && chmod 0755 /usr/local/bin/agent-box-entrypoint

# Non-root user with zero host credentials.
RUN groupadd --gid 1000 agent \
    && useradd --uid 1000 --gid 1000 --create-home --shell /bin/bash agent \
    && mkdir -p /workspace \
    && chown agent:agent /workspace

USER 1000:1000
WORKDIR /workspace
ENTRYPOINT ["/usr/local/bin/agent-box-entrypoint"]
CMD ["/bin/bash"]
