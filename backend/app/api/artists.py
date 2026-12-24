"""Artists in the library."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import can_change_settings
from app.db.models import Artist
from app.db.session import get_db
from app.schemas.library import ArtistOut, ArtistUpdate
from app.services import library

router = APIRouter(prefix="/artists", tags=["artists"])


@router.get("", response_model=list[ArtistOut])
def list_artists(db: Session = Depends(get_db)) -> list[ArtistOut]:
    return library.list_artists(db)


@router.put("/{artist_id}", response_model=ArtistOut, dependencies=[can_change_settings])
def update_artist(
    artist_id: int, payload: ArtistUpdate, db: Session = Depends(get_db)
) -> ArtistOut:
    """Set an artist's own root folder; empty means the default one."""
    artist = db.get(Artist, artist_id)
    if artist is None:
        raise HTTPException(status_code=404, detail="Artist not found")
    root = (payload.root_folder or "").strip() or None
    if root is not None and not Path(root).is_absolute():
        raise HTTPException(status_code=422, detail="The root folder must be an absolute path.")
    artist.root_folder = root
    db.commit()
    return artist
