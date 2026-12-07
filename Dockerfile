# Stage 1: Build Next.js static export
FROM node:20-alpine AS frontend-builder
WORKDIR /app/apps/web
COPY apps/web/package*.json ./
RUN npm ci
COPY apps/web/ ./
RUN npm run build

# Stage 2: Python FastAPI serving API + static frontend on single port
FROM python:3.11-slim
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
COPY --from=frontend-builder /app/apps/web/out ./apps/web/out


RUN mkdir -p /app/data/processed

EXPOSE 8000

CMD ["sh", "-c", "python -m pipelines.lightweight_init && exec uvicorn apps.api.main:app --host 0.0.0.0 --port 8000"]
