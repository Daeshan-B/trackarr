from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.api.deps import can_change_settings, can_delete, can_request
from app.core.config import get_settings
from app.db.models import Album, Artist, DownloadClient, Indexer, Track
from app.db.session import get_db

router = APIRouter(tags=["system"])
public_router = APIRouter(tags=["system"])


@public_router.get("/system/status")
def system_status(db: Session = Depends(get_db)) -> dict:
    """Health probe used by Docker and the UI."""
    settings = get_settings()
    try:
        db.execute(text("SELECT 1"))
        database = "up"
    except Exception:  # pragma: no cover - exercised only on DB failure
        database = "down"

    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "status": "ok" if database == "up" else "degraded",
        "database": database,
        "time": datetime.now(UTC).isoformat(),
    }


@router.get("/system/dashboard")
def dashboard(db: Session = Depends(get_db)) -> dict:
    status_counts = dict(
        db.query(Track.status, func.count(Track.id)).group_by(Track.status).all()
    )
    return {
        "tracks": {
            "total": db.query(Track).count(),
            "wanted": status_counts.get("wanted", 0),
            "monitored": status_counts.get("monitored", 0),
            "imported": status_counts.get("imported", 0),
            "skipped": status_counts.get("skipped", 0),
        },
        "artists": db.query(Artist).count(),
        "albums": db.query(Album).count(),
        "indexers": db.query(Indexer).filter(Indexer.enabled.is_(True)).count(),
        "download_clients": db.query(DownloadClient)
        .filter(DownloadClient.enabled.is_(True))
        .count(),
    }


@router.post("/system/actions/scan-imports", dependencies=[can_request])
def action_scan_imports(db: Session = Depends(get_db)) -> dict:
    from app.services import importer

    return importer.scan_imports(db)


@router.post("/system/actions/search-wanted", dependencies=[can_request])
def action_search_wanted(force: bool = False, db: Session = Depends(get_db)) -> dict:
    from app.services import automation

    return automation.search_wanted(db, force=force)


@router.post("/system/actions/search-monitored", dependencies=[can_request])
def action_search_monitored(force: bool = True, db: Session = Depends(get_db)) -> dict:
    from app.services import automation

    return automation.search_wanted(db, force=force, status="monitored")


@router.post("/system/actions/rss-sync", dependencies=[can_request])
def action_rss_sync(db: Session = Depends(get_db)) -> dict:
    from app.services import automation

    return automation.sync_rss(db)


@router.post("/system/actions/refresh-metadata", dependencies=[can_change_settings])
def action_refresh_metadata(db: Session = Depends(get_db)) -> dict:
    from app.services import maintenance

    return maintenance.clean_metadata(db)


@router.get("/system/actions/remove-empty", dependencies=[can_delete])
def preview_remove_empty(db: Session = Depends(get_db)) -> dict:
    """Show what the remove-empty action would remove."""
    from app.services import maintenance

    return maintenance.preview_empty(db)


@router.post("/system/actions/remove-empty", dependencies=[can_delete])
def action_remove_empty(db: Session = Depends(get_db)) -> dict:
    from app.services import maintenance

    return maintenance.remove_empty(db)
