#!/bin/sh
# Starts the public demo copy. Stops at the first problem, so a broken version never goes live.
set -e

# The host tells us our own address. Only that address is accepted.
if [ -n "$RENDER_EXTERNAL_HOSTNAME" ]; then
    export ALLOWED_HOSTS="[\"$RENDER_EXTERNAL_HOSTNAME\"]"
    export CORS_ORIGINS="[\"https://$RENDER_EXTERNAL_HOSTNAME\"]"
fi

alembic upgrade head
if [ "$DEMO_MODE" = "true" ]; then
    python -m app.cli seed
fi
# --no-proxy-headers: the visitor's address comes from CLIENT_IP_HEADER only.
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-10000}" --no-proxy-headers --no-server-header
