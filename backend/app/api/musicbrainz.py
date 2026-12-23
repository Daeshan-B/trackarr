"""Song search on MusicBrainz."""

from fastapi import APIRouter, HTTPException, Query

from app.schemas.musicbrainz import (
    RecordingDetail,
    RecordingSearchItem,
    ReleaseDetail,
)
from app.services import musicbrainz as mb
from app.services.library import get_musicbrainz_client

router = APIRouter(prefix="/musicbrainz", tags=["musicbrainz"])


@router.get("/recordings", response_model=list[RecordingSearchItem])
def search_recordings(
    title: str = Query(min_length=1, description="Track title to search for"),
    artist: str | None = Query(default=None, description="Artist name filter"),
    limit: int = Query(default=10, ge=1, le=25),
) -> list[RecordingSearchItem]:
    try:
        raw = get_musicbrainz_client().search_recordings(artist, title, limit)
    except mb.MusicBrainzError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return [RecordingSearchItem(**mb.search_result_item(item, title)) for item in raw]


@router.get("/recordings/{mbid}", response_model=RecordingDetail)
def recording_detail(mbid: str) -> RecordingDetail:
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
        releases=mb.release_options(raw),
    )


@router.get("/releases/{mbid}", response_model=ReleaseDetail)
def release_detail(mbid: str) -> ReleaseDetail:
    try:
        raw = get_musicbrainz_client().get_release(mbid)
    except mb.MusicBrainzError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return ReleaseDetail(**mb.release_detail(raw))
