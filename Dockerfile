FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web .
RUN npm run build

FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend .
RUN uv sync --frozen --no-dev
COPY --from=web /web/dist /web
RUN useradd --uid 10001 --no-create-home stash
USER stash
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 HOME=/tmp WEB_DIR=/web
CMD ["uvicorn", "stash.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
