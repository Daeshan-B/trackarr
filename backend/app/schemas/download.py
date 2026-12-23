from pydantic import BaseModel

from app.schemas.library import TrackOut


class DownloadOut(BaseModel):
    id: str
    name: str
    client: str
    status: str
    progress: float
    size: int
    downloaded: int
    speed: int
    eta: int | None = None
    seeds: int | None = None
    peers: int | None = None
    message: str | None = None
    tracks: list[TrackOut] = []


class DownloadErrorOut(BaseModel):
    client: str
    message: str


class DownloadsOut(BaseModel):
    clients: int
    items: list[DownloadOut]
    errors: list[DownloadErrorOut]
