# ---------- frontend build ----------
FROM --platform=$BUILDPLATFORM node:22-alpine AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---------- runtime ----------
# Alpine keeps the image small and the package count (and CVE count) low.
FROM python:3.12-alpine AS runtime
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TRACKARR_PORT=8686

# su-exec drops privileges for PUID/PGID. Alpine's busybox already provides
# wget (healthcheck) and sh, so this is the only package we add.
RUN apk add --no-cache su-exec

WORKDIR /app

COPY backend/pyproject.toml backend/alembic.ini ./
COPY backend/alembic ./alembic
COPY backend/app ./app
RUN pip install .

COPY --from=frontend /frontend/dist ./frontend/dist
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 8686
VOLUME ["/config", "/downloads", "/music"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD wget -q -O /dev/null "http://localhost:${TRACKARR_PORT}/api/v1/system/status" || exit 1

ENTRYPOINT ["/entrypoint.sh"]
