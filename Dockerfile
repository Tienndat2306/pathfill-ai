# ---- Stage 1: Build React + Vite Frontend ----
FROM node:20-alpine AS frontend-builder

WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# ---- Stage 2: Python Runtime + FastAPI Server ----
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app

COPY pyproject.toml requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
COPY benchmarks/ ./benchmarks/
COPY --from=frontend-builder /app/web/dist ./web/dist

RUN pip install --no-cache-dir -e . --no-deps --no-build-isolation

EXPOSE 8000

CMD ["sh", "-c", "uvicorn pathfill.web.server:app --host 0.0.0.0 --port ${PORT:-8000}"]
