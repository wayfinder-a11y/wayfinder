# Stage 1: Build React + TypeScript Wayfinder Studio
FROM node:22-slim AS frontend-build
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci || npm install
COPY frontend/ ./
RUN npm run build

# Stage 2: Python 3.13 + Playwright Chromium + FastAPI runtime
FROM python:3.13-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    CHROMIUM_PATH=/usr/bin/chromium

RUN apt-get update && apt-get install -y --no-install-recommends \
    chromium \
    chromium-sandbox \
    fonts-liberation \
    fonts-noto-color-emoji \
    libnss3 \
    libatk-bridge2.0-0 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libasound2 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend/ ./backend/
COPY extension/ ./extension/
COPY --from=frontend-build /app/backend/static ./backend/static

# Package fresh MV3 Chrome Extension zip served at /downloads/wayfinder-extension.zip
RUN python3 -c "import os, zipfile; os.makedirs('backend/static/downloads', exist_ok=True); z=zipfile.ZipFile('backend/static/downloads/wayfinder-extension.zip','w',zipfile.ZIP_DEFLATED); [z.write(os.path.join(r,f), os.path.relpath(os.path.join(r,f),'extension')) for r,_,fs in os.walk('extension') for f in fs]; z.close()"

# The site opens pages of strangers, so it does not run as root, and it cannot change its own files
RUN useradd --create-home --uid 10001 wayfinder && chmod -R a+rX,go-w /app
USER wayfinder
ENV HOME=/home/wayfinder

EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-8080} --ws-ping-interval 20 --ws-ping-timeout 20 --ws-max-size 1048576"]
