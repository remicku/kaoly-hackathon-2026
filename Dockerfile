# Brévane 2.0: a single container (FastAPI serves the API and the React build). Railway ($PORT) or Hugging Face (7860).

# --- 1. Front : build Vite
FROM node:24-slim AS front
WORKDIR /app/frontend
RUN npm i -g pnpm@12.30.1
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build

# --- 2. API : Python 3.12 + uv
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/ backend/
COPY data/ data/
COPY --from=front /app/frontend/dist frontend/dist
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 7860
# Port: $PORT if the host provides it (Railway), otherwise 7860 (Hugging Face).
CMD ["sh", "-c", "exec uvicorn backend.app:app --host 0.0.0.0 --port ${PORT:-7860}"]
