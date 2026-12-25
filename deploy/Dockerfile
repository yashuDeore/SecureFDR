# One container with the website and the API, for a public demo copy on a small host.
# Build it from the project folder: docker build -f deploy/Dockerfile .
FROM node:24-alpine AS website
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json frontend/.npmrc ./
RUN npm ci
COPY frontend .
# Shows the "demo copy" line at the top of every page.
ENV VITE_DEMO=true
RUN npm run build

FROM python:3.14-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 WEBSITE_DIR=/srv/website
WORKDIR /srv
# Tesseract reads photos and scans.
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/alembic.ini .
COPY backend/migrations migrations
COPY backend/app app
COPY deploy/start.sh .
COPY --from=website /src/dist website
RUN useradd --system --uid 10001 securefdr
USER securefdr
CMD ["sh", "start.sh"]
