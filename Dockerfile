FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/* && useradd -m -u 10001 sentinel
COPY requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock
COPY pyproject.toml ./
COPY backend ./backend
RUN pip install --no-cache-dir --no-deps .
COPY artifacts/models ./artifacts/models
RUN mkdir -p /app/data && chown -R sentinel:sentinel /app
USER sentinel
EXPOSE 8000
HEALTHCHECK --start-period=10s --interval=15s --timeout=5s CMD python -c "import urllib.request,os; urllib.request.urlopen('http://127.0.0.1:'+os.getenv('PORT','8000')+'/api/health')" || exit 1
CMD ["sh", "-c", "uvicorn netsentinel.api:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]

FROM node:22-alpine AS dashboard
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM base AS runtime

FROM base AS compact
COPY --from=dashboard /ui/dist /app/public
ENV DEMO_MODE=true
