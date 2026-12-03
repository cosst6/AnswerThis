# ---- 1) build the web page (Next.js -> static files) ----
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- 2) Python API that also serves the page ----
FROM python:3.13-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 STATIC_DIR=/app/static HF_HOME=/app/models FASTEMBED_CACHE_PATH=/app/models
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
# Download both small models during the build, so the server starts fast.
RUN python -c "from app.embed import embed; from app.answer import support_score; embed(['x']); support_score('x', ['x'])"
COPY --from=web /web/out ./static
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
