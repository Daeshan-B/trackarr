from pydantic import BaseModel


class ReleaseOption(BaseModel):
    id: str
    title: str | None = None
    date: str | None = None
    country: str | None = None
    status: str | None = None
    album_type: str | None = None
    track_count: int | None = None
    format: str | None = None
    label: str | None = None
    catalog_number: str | None = None
    barcode: str | None = None
    track_number: int | None = None
    disc_number: int | None = None


class RecordingSearchItem(BaseModel):
    id: str
    title: str | None = None
    artist: str | None = None
    disambiguation: str | None = None
    isrcs: list[str] = []
    length_ms: int | None = None
    score: int | None = None
    version: str | None = None
    first_release_date: str | None = None
    releases: list[ReleaseOption] = []


class ReleaseMedium(BaseModel):
    position: int | None = None
    format: str | None = None
    track_count: int | None = None
    tracks: list[dict] = []


class ReleaseDetail(BaseModel):
    id: str
    title: str | None = None
    date: str | None = None
    country: str | None = None
    status: str | None = None
    barcode: str | None = None
    album_type: str | None = None
    disambiguation: str | None = None
    track_count: int | None = None
    format: str | None = None
    label: str | None = None
    catalog_number: str | None = None
    has_cover_art: bool = False
    media: list[ReleaseMedium] = []


class RecordingDetail(BaseModel):
    id: str
    title: str | None = None
    artist: str | None = None
    disambiguation: str | None = None
    isrcs: list[str] = []
    length_ms: int | None = None
    first_release_date: str | None = None
    releases: list[ReleaseOption] = []
