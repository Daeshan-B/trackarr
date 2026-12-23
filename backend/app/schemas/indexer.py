from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, computed_field


class IndexerBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class IndexerOut(IndexerBrief):
    model_config = ConfigDict(from_attributes=True)

    url: str
    enabled: bool
    prowlarr_id: int | None = None
    last_error: str | None = None
    last_checked_at: datetime | None = None
    api_key: str | None = Field(default=None, exclude=True)

    @computed_field
    @property
    def has_api_key(self) -> bool:
        return bool(self.api_key)


class IndexerCreate(BaseModel):
    name: str = Field(min_length=1)
    url: str = Field(min_length=1)
    api_key: str | None = None
    enabled: bool = True


class IndexerUpdate(BaseModel):
    name: str | None = None
    url: str | None = None
    api_key: str | None = None
    enabled: bool | None = None


class IndexerTestResult(BaseModel):
    server: str | None = None
    limits: dict[str, int | None] = {}
    categories: list[dict] = []
    search: dict[str, dict] = {}


class ReleaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    track_id: int
    indexer_id: int | None = None
    title: str
    guid: str | None = None
    info_hash: str | None = None
    size: int | None = None
    seeders: int | None = None
    leechers: int | None = None
    download_url: str | None = None
    quality: str | None = None
    published_at: datetime | None = None
    grabbed: bool = False
    indexer: IndexerBrief | None = None


class TrackSearchResponse(BaseModel):
    releases: list[ReleaseOut]
    errors: list[str] = []


class AutoSearchResult(BaseModel):
    found: int
    grabbed: int
    errors: list[str] = []
    message: str
    release: ReleaseOut | None = None


class GrabRequest(BaseModel):
    release_id: int = Field(gt=0)


class GrabResult(BaseModel):
    message: str
    release: ReleaseOut
