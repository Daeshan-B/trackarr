from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import can_delete, can_request
from app.db.models import Track
from app.db.session import get_db
from app.schemas.indexer import (
    AutoSearchResult,
    GrabRequest,
    GrabResult,
    ReleaseOut,
    TrackSearchResponse,
)
from app.schemas.library import TrackAddResult, TrackCreate, TrackOut
from app.services import automation, library, maintenance
from app.services import downloads as download_service
from app.services import indexers as indexer_service
from app.services.musicbrainz import MusicBrainzError

router = APIRouter(prefix="/tracks", tags=["tracks"])


@router.get("", response_model=list[TrackOut])
def list_tracks(
    status: str | None = None,
    artist_id: int | None = None,
    db: Session = Depends(get_db),
) -> list[Track]:
    return library.list_tracks(db, status=status, artist_id=artist_id)


@router.get("/{track_id}", response_model=TrackOut)
def get_track(track_id: int, db: Session = Depends(get_db)) -> Track:
    track = library.get_track(db, track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="Track not found")
    return track


@router.post("", response_model=TrackAddResult, dependencies=[can_request])
def add_track(payload: TrackCreate, db: Session = Depends(get_db)) -> TrackAddResult:
    try:
        track, created = library.add_track_from_recording(
            db, payload.recording_mbid, payload.release_mbid
        )
    except MusicBrainzError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    fresh = library.get_track(db, track.id)
    assert fresh is not None  # noqa: S101 - we just created/loaded it
    return TrackAddResult(track=TrackOut.model_validate(fresh), created=created)


@router.delete("/{track_id}", status_code=204, dependencies=[can_delete])
def delete_track(track_id: int, db: Session = Depends(get_db)) -> None:
    track = db.get(Track, track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="Track not found")
    try:
        maintenance.delete_track(db, track)
    except maintenance.DeleteError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{track_id}/search", response_model=TrackSearchResponse, dependencies=[can_request])
def search_track(track_id: int, db: Session = Depends(get_db)) -> TrackSearchResponse:
    track = library.get_track(db, track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="Track not found")

    releases, errors = indexer_service.search_track(db, track)
    return TrackSearchResponse(
        releases=[ReleaseOut.model_validate(release) for release in releases],
        errors=errors,
    )


@router.post("/{track_id}/auto-search", response_model=AutoSearchResult, dependencies=[can_request])
def auto_search_track(track_id: int, db: Session = Depends(get_db)) -> AutoSearchResult:
    """Search a track and grab the best release without further input."""
    track = library.get_track(db, track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="Track not found")

    outcome = automation.search_and_grab(db, track)
    release = outcome["release"]
    return AutoSearchResult(
        found=outcome["found"],
        grabbed=outcome["grabbed"],
        errors=outcome["errors"],
        message=outcome["message"],
        release=ReleaseOut.model_validate(release) if release is not None else None,
    )


@router.post("/{track_id}/grab", response_model=GrabResult, dependencies=[can_request])
def grab_track(
    track_id: int, payload: GrabRequest, db: Session = Depends(get_db)
) -> GrabResult:
    track = library.get_track(db, track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="Track not found")

    try:
        release = indexer_service.grab_release(db, track, payload.release_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    status = download_service.send_release(db, release)
    if status == "no_client":
        message = "Grab recorded. No download client is configured, so nothing was sent."
    elif status.startswith("error:"):
        detail = status[len("error:"):].strip()
        message = f"Grab recorded, but sending failed: {detail}"
    else:
        message = f"Grabbed and sent to {status}."

    return GrabResult(message=message, release=ReleaseOut.model_validate(release))
