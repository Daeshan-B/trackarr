"""Default settings and environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings.

    Values are read from (in order of precedence): constructor kwargs, environment
    variables prefixed with ``TRACKARR_``, a ``.env`` file, then the defaults below.
    """

    model_config = SettingsConfigDict(
        env_prefix="TRACKARR_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Trackarr"
    app_version: str = "1.1.0"
    environment: str = "production"

    host: str = "0.0.0.0"
    port: int = 8686
    log_level: str = "info"

    config_dir: Path = Path("/config")
    download_dir: Path = Path("/downloads")
    library_dir: Path = Path("/music")
    static_dir: Path | None = None

    database_url: str = ""

    # MusicBrainz requires a descriptive User-Agent and rate-limits to ~1 req/s.
    musicbrainz_user_agent: str = "Trackarr/1.1.0 (https://github.com/Daeshan-B/trackarr)"
    musicbrainz_min_interval: float = 1.0
    musicbrainz_timeout: float = 30.0

    # Scheduler cadences.
    rss_sync_interval_minutes: int = 15
    wanted_search_interval_hours: int = 24
    import_scan_interval_seconds: int = 60
    prowlarr_sync_interval_minutes: int = 60

    # Library / import behaviour.
    import_mode: str = "copy"  # copy | move | hardlink
    auto_import: bool = True
    # Create the artist/album folders as soon as a song is added.
    create_folders: bool = True
    # Deleted songs are moved here instead of erased; empty deletes them for good.
    recycle_bin: str = ""
    # Delete recycle-bin files older than this many days; 0 keeps them forever.
    recycle_bin_days: int = 0
    naming_format: str = "{artist}/{album} ({year})/{track} - {title}{ext}"

    # Download profile: what to fetch from indexers.
    categories: str = "3000,3010,3030,3040"  # Torznab audio category IDs
    # Comma-separated names from app.core.quality, or "any" for all of them.
    allowed_qualities: str = "any"

    # Preferred language for release filtering (ISO code, e.g. en, ja, ko).
    preferred_language: str = "en"
    # Comma-separated ISO country codes; releases from other countries are hidden.
    preferred_countries: str = "US,CA"

    # Automatic grabbing.
    auto_grab: bool = False
    # Also grab a better quality for songs already imported.
    upgrade_quality: bool = False
    min_seeders: int = 1
    # Try another release when a download has not moved for this long; 0 never does.
    stalled_timeout_hours: int = 6
    # Stop a finished download from seeding once it has shared this ratio; 0 never does.
    seed_ratio: float = 0
    preferred_format: str = "FLAC"  # FLAC | MP3 | any

    def __init__(self, **data: Any) -> None:
        super().__init__(**data)
        self._ensure_config_dir()
        if not self.database_url:
            self.database_url = f"sqlite:///{self.config_dir / 'trackarr.db'}"

    def _ensure_config_dir(self) -> None:
        try:
            self.config_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            # Not writable (e.g. /config outside Docker). Fall back to a local dir.
            fallback = Path.cwd() / "data"
            fallback.mkdir(parents=True, exist_ok=True)
            self.config_dir = fallback


@lru_cache
def get_settings() -> Settings:
    """Settings without the changes made in the app.

    Most code wants ``services.settings.get_effective_settings`` instead.
    """
    return Settings()
