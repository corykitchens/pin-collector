# Production image: one container serves the built React app and the FastAPI API
# on the same origin. Used by Render (see render.yaml).

# ---------- 1. Build the frontend ----------
FROM node:22-alpine AS frontend
WORKDIR /frontend
COPY frontend/package*.json ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi
COPY frontend/ ./
# Type-checking runs locally (npm run typecheck); the image build only bundles.
RUN npx vite build

# ---------- 2. Python runtime ----------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_ENV=production

WORKDIR /app
COPY backend/requirements.txt .
RUN pip install -r requirements.txt

COPY backend/ .
COPY --from=frontend /frontend/dist ./static

RUN useradd --create-home app && chown -R app /app
USER app

EXPOSE 8000
# Runs migrations, then uvicorn on $PORT (Render sets PORT).
CMD ["sh", "scripts/start.sh"]
