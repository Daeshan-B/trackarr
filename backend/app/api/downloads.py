from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.download import DownloadsOut
from app.services import downloads

router = APIRouter(prefix="/downloads", tags=["downloads"])


@router.get("", response_model=DownloadsOut)
def list_downloads(db: Session = Depends(get_db)) -> dict:
    return downloads.list_downloads(db)
