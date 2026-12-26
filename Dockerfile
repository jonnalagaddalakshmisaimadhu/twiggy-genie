FROM node:24-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --ignore-scripts --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN python -m pip install --no-cache-dir --only-binary=:all: -r backend/requirements.txt && python -m pip check
COPY backend/app/ backend/app/
COPY backend/migrations/ backend/migrations/
COPY data/ data/
COPY alembic.ini .
COPY --from=web /web/dist/ frontend/dist/
USER 10001:10001
CMD ["python", "-m", "backend.app.serve"]
