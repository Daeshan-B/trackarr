"""Song search on MusicBrainz."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.musicbrainz import (
    RecordingDetail,
    RecordingSearchItem,
    ReleaseDetail,
)
from app.services import musicbrainz as mb
from app.services import settings as settings_service
from app.services.library import get_musicbrainz_client

router = APIRouter(prefix="/musicbrainz", tags=["musicbrainz"])


def _keep_countries(db: Session, countries: str | None) -> set[str] | None:
    """The country filter for a search, from the query or the user's setting."""
    raw = (
        countries
        if countries is not None
        else settings_service.get_effective_settings(db).preferred_countries
    )
    return mb.parse_countries(raw)


@router.get("/recordings", response_model=list[RecordingSearchItem])
def search_recordings(
    title: str = Query(min_length=1, description="Track title to search for"),
    artist: str | None = Query(default=None, description="Artist name filter"),
    limit: int = Query(default=10, ge=1, le=25),
    countries: str | None = Query(default=None, description="Comma-separated codes, or 'all'"),
    db: Session = Depends(get_db),
) -> list[RecordingSearchItem]:
    # Default to the user's preferred countries; "all" (or empty) shows everything.
    keep = _keep_countries(db, countries)
    try:
        raw = get_musicbrainz_client().search_recordings(artist, title, limit)
    except mb.MusicBrainzError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return [RecordingSearchItem(**mb.search_result_item(item, title, keep)) for item in raw]


@router.get("/recordings/{mbid}", response_model=RecordingDetail)
def recording_detail(
    mbid: str,
    countries: str | None = Query(default=None, description="Comma-separated codes, or 'all'"),
    db: Session = Depends(get_db),
) -> RecordingDetail:
    keep = _keep_countries(db, countries)
    try:
        raw = get_musicbrainz_client().get_recording(mbid)
    except mb.MusicBrainzError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    display, _ = mb.artist_credit(raw)
    return RecordingDetail(
        id=raw.get("id"),
        title=raw.get("title"),
        artist=display or None,
        disambiguation=raw.get("disambiguation") or None,
        isrcs=raw.get("isrcs") or [],
        length_ms=raw.get("length"),
        first_release_date=raw.get("first-release-date"),
        releases=mb.release_options(raw, keep),
    )


@router.get("/releases/{mbid}", response_model=ReleaseDetail)
def release_detail(mbid: str) -> ReleaseDetail:
    try:
        raw = get_musicbrainz_client().get_release(mbid)
    except mb.MusicBrainzError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return ReleaseDetail(**mb.release_detail(raw))
