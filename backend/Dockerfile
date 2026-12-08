FROM python:3.13-slim AS build
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends build-essential && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev

FROM python:3.13-slim
WORKDIR /app
COPY --from=build /app/.venv ./.venv
COPY backend/app ./app
COPY backend/resource ./resource
COPY seed_shop.py ./
ENV PATH="/app/.venv/bin:$PATH" PYTHONUTF8=1
# cwd must be /app: the SQLite path is relative (resource/database.db). The shopdata volume persists /app/resource.
EXPOSE 8010
CMD ["uvicorn", "main:app", "--app-dir", "app", "--host", "0.0.0.0", "--port", "8010", "--proxy-headers", "--forwarded-allow-ips", "*"]
