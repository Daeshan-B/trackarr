"""Artists in the library."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.library import ArtistOut
from app.services import library

router = APIRouter(prefix="/artists", tags=["artists"])


@router.get("", response_model=list[ArtistOut])
def list_artists(db: Session = Depends(get_db)) -> list[ArtistOut]:
    return library.list_artists(db)
