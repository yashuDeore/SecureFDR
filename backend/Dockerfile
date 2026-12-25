FROM python:3.14-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
# Tesseract reads photos and scans.
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY alembic.ini .
COPY migrations migrations
COPY app app
RUN useradd --system --uid 10001 securefdr && mkdir -p /data/storage /outbox && chown securefdr /data/storage /outbox
USER securefdr
EXPOSE 8000
# --no-proxy-headers: otherwise a client could forge X-Forwarded-For to dodge rate limits.
# docker-compose.yml replaces this command, because there the API is behind our own web server.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers", "--no-server-header"]
