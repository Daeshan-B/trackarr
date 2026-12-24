"""Albums and the songs that can be requested from their torrents."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import can_delete, can_request, current_user
from app.db.models import Album, AlbumTorrent, User
from app.db.session import get_db
from app.schemas.library import (
    AlbumDetailOut,
    AlbumOut,
    AlbumTorrentOut,
    SongRequest,
    SongRequestResult,
)
from app.services import album_torrents, library, maintenance

router = APIRouter(prefix="/albums", tags=["albums"])


@router.get("", response_model=list[AlbumOut])
def list_albums(db: Session = Depends(get_db)) -> list[AlbumOut]:
    return library.list_albums(db)


@router.get("/{album_id}", response_model=AlbumDetailOut)
def get_album(album_id: int, db: Session = Depends(get_db)) -> AlbumDetailOut:
    album = library.get_album(db, album_id)
    if album is None:
        raise HTTPException(status_code=404, detail="Album not found")
    detail = AlbumDetailOut.model_validate(album)
    detail.saved_torrents = [
        AlbumTorrentOut(**torrent) for torrent in album_torrents.describe(db, album)
    ]
    return detail


@router.delete("/{album_id}", status_code=204, dependencies=[can_delete])
def delete_album(album_id: int, db: Session = Depends(get_db)) -> None:
    album = db.get(Album, album_id)
    if album is None:
        raise HTTPException(status_code=404, detail="Album not found")
    try:
        maintenance.delete_album(db, album)
    except maintenance.DeleteError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post(
    "/torrents/{torrent_id}/request",
    response_model=SongRequestResult,
    dependencies=[can_request],
)
def request_songs(
    torrent_id: int,
    payload: SongRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Download more songs from an album torrent that was grabbed before."""
    saved = db.get(AlbumTorrent, torrent_id)
    if saved is None:
        raise HTTPException(status_code=404, detail="Saved torrent not found")
    try:
        return album_torrents.request_songs(db, saved, payload.files, user.id)
    except album_torrents.SongRequestError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
