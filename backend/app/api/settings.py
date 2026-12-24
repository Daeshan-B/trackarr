"""Settings and download profiles."""

import shutil

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.quality import PRESETS, QUALITY_GROUPS, parse_allowed
from app.db.session import get_db
from app.services import settings as service
from app.tasks import scheduler

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("")
def get_settings(db: Session = Depends(get_db)) -> dict:
    return service.list_settings(db)


@router.get("/root-folder")
def root_folder(db: Session = Depends(get_db)) -> dict:
    """The music root folder and how much space it has left."""
    path = service.get_effective_settings(db).library_dir
    try:
        usage = shutil.disk_usage(path)
    except OSError:
        return {"path": str(path), "free": None, "total": None}
    return {"path": str(path), "free": usage.free, "total": usage.total}


@router.get("/qualities")
def list_qualities() -> dict:
    """Audio qualities and preset profiles offered by the Profiles page."""
    return {
        "groups": [{"name": name, "qualities": qualities} for name, qualities in QUALITY_GROUPS],
        "presets": [{"name": name, "qualities": qualities} for name, qualities in PRESETS.items()],
    }


@router.put("")
def update_settings(payload: dict, db: Session = Depends(get_db)) -> dict:
    if "allowed_qualities" in payload:
        # An empty value would otherwise fall back to "any".
        raw = str(payload["allowed_qualities"] or ",")
        if not parse_allowed(raw):
            raise HTTPException(status_code=422, detail="Allow at least one audio quality.")
    try:
        saved = service.update_settings(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    scheduler.apply_intervals(service.get_effective_settings(db))
    return saved
