from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, computed_field


class ProwlarrConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    url: str
    enabled: bool
    last_synced_at: datetime | None = None
    last_error: str | None = None
    last_indexer_count: int | None = None
    api_key: str | None = Field(default=None, exclude=True)

    @computed_field
    @property
    def has_api_key(self) -> bool:
        return bool(self.api_key)


class ProwlarrConfigUpdate(BaseModel):
    url: str | None = None
    api_key: str | None = None
    enabled: bool | None = None
