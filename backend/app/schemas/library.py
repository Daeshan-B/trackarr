from datetime import datetime

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class ArtistOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mbid: str | None = None
    name: str
    root_folder: str | None = None


class ArtistUpdate(BaseModel):
    root_folder: str | None = None


class AlbumBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mbid: str | None = None
    title: str
    album_type: str = "Album"
    year: int | None = None


class AlbumOut(AlbumBrief):
    artist: ArtistOut | None = None
    track_count: int = 0
    wanted_count: int = 0
    imported_count: int = 0
    has_torrent: bool = False


class TrackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mbid: str | None = None
    title: str
    status: str
    track_number: int | None = None
    disc_number: int | None = None
    isrc: str | None = None
    file_path: str | None = None
    file_format: str | None = None
    bitrate: int | None = None
    added_at: datetime
    artist: ArtistOut | None = None
    album: AlbumBrief | None = None


class TorrentSongOut(BaseModel):
    file: str
    title: str
    track_number: int | None = None
    disc_number: int | None = None
    size: int
    # available | requested | imported
    status: str


class AlbumTorrentOut(BaseModel):
    id: int
    title: str
    songs: list[TorrentSongOut]


class AlbumDetailOut(AlbumOut):
    tracks: list[TrackOut] = []
    # Saved torrents are described by the service, not read from the model.
    saved_torrents: list[AlbumTorrentOut] = []


class SongRequest(BaseModel):
    files: list[str] = Field(min_length=1)


class SongRequestResult(BaseModel):
    requested: int


class TrackCreate(BaseModel):
    recording_mbid: str = Field(min_length=1)
    release_mbid: str | None = None


class TrackAddResult(BaseModel):
    track: TrackOut
    created: bool


class HistoryUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    display_name: str | None = None


class HistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    track_id: int | None = None
    event: str
    message: str | None = None
    user: HistoryUserOut | None = None
    # The model stores this as ``created_at``; the API exposes ``added_at`` for
    # consistency with the rest of the activity feed.
    added_at: datetime = Field(validation_alias=AliasChoices("created_at", "added_at"))
