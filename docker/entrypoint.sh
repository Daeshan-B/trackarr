#!/bin/sh
set -e

mkdir -p /config /downloads /music

# Drop to the requested user/group when running as root.
if [ -n "$PUID" ] && [ -n "$PGID" ] && [ "$(id -u)" = "0" ]; then
    chown -R "$PUID:$PGID" /config /downloads /music 2>/dev/null || true
    exec su-exec "$PUID:$PGID" "$0" "$@"
fi

cd /app
alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port "${TRACKARR_PORT:-8686}"
