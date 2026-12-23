"""Live downloads: list, remove and replace."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import can_delete, can_request
from app.db.session import get_db
from app.schemas.download import DownloadsOut, RetryResult
from app.services import downloads, stalled
from app.services.download_clients import DownloadClientError

router = APIRouter(prefix="/downloads", tags=["downloads"])


@router.get("", response_model=DownloadsOut)
def list_downloads(db: Session = Depends(get_db)) -> dict:
    return downloads.list_downloads(db)


@router.delete("/{client_id}/{item_id}", status_code=204, dependencies=[can_delete])
def remove_download(
    client_id: int, item_id: str, delete_files: bool = False, db: Session = Depends(get_db)
) -> None:
    try:
        downloads.remove_download(db, client_id, item_id, delete_files)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DownloadClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/{client_id}/{item_id}/retry", response_model=RetryResult, dependencies=[can_request])
def retry_download(client_id: int, item_id: str, db: Session = Depends(get_db)) -> dict:
    """Look for another release and switch to it when there is one."""
    try:
        return stalled.replace_download(db, client_id, item_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DownloadClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
