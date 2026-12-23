from pydantic import BaseModel, ConfigDict, Field, computed_field


class DownloadClientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    name: str
    host: str
    port: int | None = None
    base_url: str | None = None
    username: str | None = None
    category: str
    remote_path: str | None = None
    enabled: bool
    password: str | None = Field(default=None, exclude=True)
    api_key: str | None = Field(default=None, exclude=True)

    @computed_field
    @property
    def has_password(self) -> bool:
        return bool(self.password)

    @computed_field
    @property
    def has_api_key(self) -> bool:
        return bool(self.api_key)


class DownloadClientCreate(BaseModel):
    type: str = Field(pattern="^(qbittorrent|sabnzbd)$")
    name: str = Field(min_length=1)
    host: str = Field(min_length=1)
    port: int | None = None
    base_url: str | None = None
    username: str | None = None
    password: str | None = None
    api_key: str | None = None
    category: str = "trackarr"
    remote_path: str | None = None
    enabled: bool = True


class DownloadClientUpdate(BaseModel):
    type: str | None = Field(default=None, pattern="^(qbittorrent|sabnzbd)$")
    name: str | None = None
    host: str | None = None
    port: int | None = None
    base_url: str | None = None
    username: str | None = None
    password: str | None = None
    api_key: str | None = None
    category: str | None = None
    remote_path: str | None = None
    enabled: bool | None = None


class DownloadClientTestResult(BaseModel):
    version: str | None = None
