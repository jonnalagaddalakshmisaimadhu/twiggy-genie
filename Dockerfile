FROM python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN python -m pip install --no-cache-dir --only-binary=:all: -r backend/requirements.txt && python -m pip check
COPY backend/app/ backend/app/
COPY backend/migrations/ backend/migrations/
COPY data/ data/
COPY alembic.ini .
USER 10001:10001
CMD ["python", "-m", "backend.app.serve"]
