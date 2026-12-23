"""Download client settings."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.client import (
    DownloadClientCreate,
    DownloadClientOut,
    DownloadClientTestResult,
    DownloadClientUpdate,
)
from app.services import clients as service
from app.services.download_clients import DownloadClientError

router = APIRouter(prefix="/download-clients", tags=["download-clients"])


@router.get("", response_model=list[DownloadClientOut])
def list_clients(db: Session = Depends(get_db)) -> list[DownloadClientOut]:
    return service.list_clients(db)


@router.post("", response_model=DownloadClientOut, status_code=201)
def create_client(
    payload: DownloadClientCreate, db: Session = Depends(get_db)
) -> DownloadClientOut:
    return service.create_client(db, payload.model_dump())


@router.put("/{client_id}", response_model=DownloadClientOut)
def update_client(
    client_id: int, payload: DownloadClientUpdate, db: Session = Depends(get_db)
) -> DownloadClientOut:
    client = service.get_client(db, client_id)
    if client is None:
        raise HTTPException(status_code=404, detail="Download client not found")
    return service.update_client(db, client, payload.model_dump(exclude_unset=True))


@router.delete("/{client_id}", status_code=204)
def delete_client(client_id: int, db: Session = Depends(get_db)) -> None:
    client = service.get_client(db, client_id)
    if client is None:
        raise HTTPException(status_code=404, detail="Download client not found")
    service.delete_client(db, client)


@router.post("/test", response_model=DownloadClientTestResult)
def test_client_config(
    payload: DownloadClientCreate, client_id: int | None = None, db: Session = Depends(get_db)
) -> DownloadClientTestResult:
    """Test a form without saving it. ``client_id`` is the client being edited."""
    saved = service.get_client(db, client_id) if client_id else None
    try:
        return service.test_client_config(payload.model_dump(), saved)
    except DownloadClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/{client_id}/test", response_model=DownloadClientTestResult)
def test_client(client_id: int, db: Session = Depends(get_db)) -> DownloadClientTestResult:
    client = service.get_client(db, client_id)
    if client is None:
        raise HTTPException(status_code=404, detail="Download client not found")
    try:
        return service.test_client(client)
    except DownloadClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
