"""The Prowlarr connection."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.prowlarr import ProwlarrConfigOut, ProwlarrConfigUpdate
from app.services import prowlarr as service

router = APIRouter(prefix="/prowlarr", tags=["prowlarr"])


@router.get("", response_model=ProwlarrConfigOut)
def get_prowlarr(db: Session = Depends(get_db)) -> ProwlarrConfigOut:
    return ProwlarrConfigOut.model_validate(service.get_config(db))


@router.put("", response_model=ProwlarrConfigOut)
def update_prowlarr(
    payload: ProwlarrConfigUpdate, db: Session = Depends(get_db)
) -> ProwlarrConfigOut:
    config = service.update_config(db, payload.model_dump(exclude_unset=True))
    if config.enabled and config.url and config.api_key:
        service.sync(db, config)
    return ProwlarrConfigOut.model_validate(config)


@router.post("/test")
def test_prowlarr(db: Session = Depends(get_db)) -> dict:
    config = service.get_config(db)
    if not config.url:
        raise HTTPException(status_code=400, detail="Prowlarr URL is required")
    try:
        return service.test_connection(config)
    except service.ProwlarrError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/sync")
def sync_prowlarr(db: Session = Depends(get_db)) -> dict:
    config = service.get_config(db)
    if not config.url or not config.api_key:
        raise HTTPException(status_code=400, detail="Prowlarr URL and API key are required")
    return service.sync(db, config)
