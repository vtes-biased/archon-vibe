# syntax=docker/dockerfile:1

FROM rust:slim AS engine-builder
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY .python-version ./
RUN --mount=type=cache,id=uv-cache,target=/root/.cache/uv \
    uv python install && uv tool install maturin

COPY engine/Cargo.toml engine/pyproject.toml ./engine/
COPY engine/src ./engine/src
RUN --mount=type=cache,id=cargo-registry,target=/usr/local/cargo/registry \
    --mount=type=cache,id=cargo-git,target=/usr/local/cargo/git \
    --mount=type=cache,id=cargo-target-pyo3,target=/app/engine/target \
    PY="$(uv python find)" && cd engine && /root/.local/bin/maturin build \
    --profile release-fast -i "$PY" --out /wheels

FROM python:3.14-slim
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,id=uv-cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

COPY frontend/static/llms.txt frontend/static/robots.txt ./frontend/static/
COPY engine/data/cards.json ./engine/data/cards.json
RUN test -f README.md || echo "# Archon" > README.md
RUN --mount=type=cache,id=uv-cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

# Install after uv sync: archon_engine is not in uv.lock so a later sync removes it.
COPY --from=engine-builder /wheels/*.whl /tmp/wheels/
RUN --mount=type=cache,id=uv-cache,target=/root/.cache/uv \
    uv pip install /tmp/wheels/*.whl && rm -rf /tmp/wheels

COPY backend/ ./backend/

EXPOSE 8000

# --no-sync: runtime sync pulls dev deps over the network and outlasts healthcheck.
CMD ["uv", "run", "--no-sync", "uvicorn", "backend.src.main:app", "--host", "0.0.0.0", "--port", "8000"]
