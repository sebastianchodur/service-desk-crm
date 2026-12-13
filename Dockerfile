# One image: the built web UI served by the FastAPI backend, data in one SQLite file.
FROM node:24-slim AS web
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 TZ=Europe/Bratislava
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --extra ai --no-install-project
COPY backend/ ./
RUN uv sync --locked --no-dev --extra ai
COPY --from=web /app/frontend/dist /app/frontend/dist
RUN useradd --create-home crm && mkdir -p /app/data && chown -R crm /app/data
USER crm
EXPOSE 8020
# The first start seeds the demo data into /app/data/crm.sqlite.
# PORT is set by hosts like Render; behind their HTTPS proxy uvicorn trusts the forwarded headers.
CMD ["sh", "-c", "exec uv run --no-sync uvicorn crm.app:app --host 0.0.0.0 --port ${PORT:-8020} --proxy-headers --forwarded-allow-ips='*'"]
