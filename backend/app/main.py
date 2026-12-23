"""The web app: starts the scheduler, serves the API and the built frontend."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.router import api_router
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.session import SessionLocal
from app.services import users
from app.tasks.scheduler import start_scheduler, stop_scheduler

settings = get_settings()
setup_logging(settings.log_level)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db = SessionLocal()
    try:
        users.ensure_admin(db)
    finally:
        SessionLocal.remove()
    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
)

# API routes are registered before the SPA catch-all so they always win.
app.include_router(api_router, prefix="/api/v1")


def _resolve_static_dir() -> Path | None:
    """Locate the built frontend.

    Supports both the local checkout (``<repo>/frontend/dist``) and the Docker
    image (``/app/frontend/dist``). Set ``TRACKARR_STATIC_DIR`` to override.
    """
    if settings.static_dir is not None:
        return settings.static_dir if (settings.static_dir / "index.html").is_file() else None

    here = Path(__file__).resolve()
    candidates = (
        here.parents[1] / "frontend" / "dist",  # /app/frontend/dist (Docker)
        here.parents[2] / "frontend" / "dist",  # <repo>/frontend/dist (local)
        Path.cwd() / "frontend" / "dist",
    )
    for candidate in candidates:
        if (candidate / "index.html").is_file():
            return candidate
    return None


def _register_static(app: FastAPI, static_dir: Path | None) -> None:
    if static_dir is None:
        return

    root = static_dir.resolve()
    assets = static_dir / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        if full_path:
            # The path comes from the request, so ".." must not leave the folder.
            candidate = (static_dir / full_path).resolve()
            if candidate.is_relative_to(root) and candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(static_dir / "index.html")


_register_static(app, _resolve_static_dir())
