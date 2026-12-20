# DPR Studio: one image for both the web API and the agent worker.
# Stage 1 builds the React front end; stage 2 is the Python app that serves it.

FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci --no-audit --no-fund || npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ=Asia/Kolkata
RUN apt-get update && apt-get install -y --no-install-recommends tzdata curl && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/ backend/
COPY --from=web /web/dist frontend/dist
# private_assets and storage are mounted as volumes (never baked into the image)
RUN useradd -u 10001 -m dpr && mkdir -p /app/storage /app/backend/private_assets && chown -R dpr /app
USER dpr
WORKDIR /app/backend
ENV STORAGE_DIR=/app/storage PRIVATE_DIR=/app/backend/private_assets FRONTEND_DIST=/app/frontend/dist
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
