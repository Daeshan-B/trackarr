from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import can_request
from app.db.models import Artist
from app.db.session import get_db
from app.schemas.library import ArtistOut, ArtistUpdate
from app.services import library

router = APIRouter(prefix="/artists", tags=["artists"])


@router.get("", response_model=list[ArtistOut])
def list_artists(db: Session = Depends(get_db)) -> list[ArtistOut]:
    return library.list_artists(db)


@router.put("/{artist_id}", response_model=ArtistOut, dependencies=[can_request])
def update_artist(
    artist_id: int, payload: ArtistUpdate, db: Session = Depends(get_db)
) -> ArtistOut:
    artist = db.get(Artist, artist_id)
    if artist is None:
        raise HTTPException(status_code=404, detail="Artist not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(artist, key, value)
    db.commit()
    db.refresh(artist)
    return artist
