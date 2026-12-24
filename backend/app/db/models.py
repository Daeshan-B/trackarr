"""Database tables.

Changing a table also needs a migration in ``backend/alembic/versions``.
"""

from datetime import UTC, datetime
from typing import Optional

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    """Naive UTC timestamp (SQLite-friendly)."""
    return datetime.now(UTC).replace(tzinfo=None)


class Artist(Base):
    __tablename__ = "artists"

    id: Mapped[int] = mapped_column(primary_key=True)
    mbid: Mapped[str | None] = mapped_column(String(36), unique=True, nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(512), index=True)
    sort_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # Where this artist's music lives; empty means the default root folder.
    root_folder: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    albums: Mapped[list["Album"]] = relationship(
        back_populates="artist", cascade="all, delete-orphan"
    )
    tracks: Mapped[list["Track"]] = relationship(
        back_populates="artist", cascade="all, delete-orphan"
    )


class Album(Base):
    __tablename__ = "albums"

    id: Mapped[int] = mapped_column(primary_key=True)
    mbid: Mapped[str | None] = mapped_column(String(36), unique=True, nullable=True, index=True)
    artist_id: Mapped[int] = mapped_column(ForeignKey("artists.id"), index=True)
    title: Mapped[str] = mapped_column(String(512))
    album_type: Mapped[str] = mapped_column(String(32), default="Album")
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    artist: Mapped["Artist"] = relationship(back_populates="albums")
    tracks: Mapped[list["Track"]] = relationship(
        back_populates="album", cascade="all, delete-orphan"
    )
    torrents: Mapped[list["AlbumTorrent"]] = relationship(
        back_populates="album", cascade="all, delete-orphan"
    )

    @property
    def track_count(self) -> int:
        return len(self.tracks)

    @property
    def wanted_count(self) -> int:
        return sum(1 for track in self.tracks if track.status == "wanted")

    @property
    def imported_count(self) -> int:
        return sum(1 for track in self.tracks if track.status == "imported")

    @property
    def has_torrent(self) -> bool:
        return bool(self.torrents)


class AlbumTorrent(Base):
    """An album torrent kept so its other songs can be requested later."""

    __tablename__ = "album_torrents"

    id: Mapped[int] = mapped_column(primary_key=True)
    album_id: Mapped[int] = mapped_column(ForeignKey("albums.id"), index=True)
    indexer_id: Mapped[int | None] = mapped_column(
        ForeignKey("indexers.id", ondelete="SET NULL"), nullable=True
    )
    info_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    title: Mapped[str] = mapped_column(Text)
    magnet: Mapped[str] = mapped_column(Text)
    # Audio files only: [{"name": path inside the torrent, "size": bytes}]
    files: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    album: Mapped["Album"] = relationship(back_populates="torrents")


class Track(Base):
    """A song in the library, whether or not it has been downloaded."""

    __tablename__ = "tracks"

    id: Mapped[int] = mapped_column(primary_key=True)
    # MusicBrainz recording ID.
    mbid: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    artist_id: Mapped[int] = mapped_column(ForeignKey("artists.id"), index=True)
    album_id: Mapped[int | None] = mapped_column(ForeignKey("albums.id"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(512))
    track_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    disc_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    isrc: Mapped[str | None] = mapped_column(String(12), nullable=True, index=True)
    # wanted | imported | skipped
    status: Mapped[str] = mapped_column(String(16), default="wanted", index=True)
    file_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_format: Mapped[str | None] = mapped_column(String(16), nullable=True)
    bitrate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Extra facts: "length_ms", "release_mbid", "studio_albums" (names to search
    # for) and "torrent_file" ({"hash", "name"} of the song's file in a torrent).
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    added_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_searched_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    imported_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    artist: Mapped["Artist"] = relationship(back_populates="tracks")
    album: Mapped[Optional["Album"]] = relationship(back_populates="tracks")
    releases: Mapped[list["Release"]] = relationship(
        back_populates="track", cascade="all, delete-orphan"
    )
    history: Mapped[list["History"]] = relationship(
        back_populates="track", cascade="all, delete-orphan"
    )


class Indexer(Base):
    __tablename__ = "indexers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    url: Mapped[str] = mapped_column(Text)
    api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    # Set when this indexer is mirrored from Prowlarr.
    prowlarr_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    # Last reachability result. ``last_error`` is cleared on a successful
    # search or test so the Indexers page can show a live status.
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    # No cascade: a download keeps its record when its indexer is removed.
    releases: Mapped[list["Release"]] = relationship(back_populates="indexer")


class DownloadClient(Base):
    __tablename__ = "download_clients"

    id: Mapped[int] = mapped_column(primary_key=True)
    # qbittorrent | sabnzbd
    type: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(255))
    host: Mapped[str] = mapped_column(String(255))
    port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    base_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    password: Mapped[str | None] = mapped_column(String(255), nullable=True)
    api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(64), default="trackarr")
    # The download folder as the client sees it, when that differs from ours
    # (e.g. Trackarr in Docker and the client running natively).
    remote_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Release(Base):
    """A torrent or NZB found for a track, and its download once grabbed."""

    __tablename__ = "releases"

    id: Mapped[int] = mapped_column(primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id"), index=True)
    indexer_id: Mapped[int | None] = mapped_column(
        ForeignKey("indexers.id"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(Text)
    guid: Mapped[str | None] = mapped_column(Text, nullable=True)
    info_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    seeders: Mapped[int | None] = mapped_column(Integer, nullable=True)
    leechers: Mapped[int | None] = mapped_column(Integer, nullable=True)
    download_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    quality: Mapped[str | None] = mapped_column(String(64), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    grabbed: Mapped[bool] = mapped_column(Boolean, default=False)
    download_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # queued | selecting | imported | failed (gave up) | removed (by a user)
    download_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # Progress at the last check, and how long it has not moved since.
    last_downloaded: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    stalled_minutes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    track: Mapped["Track"] = relationship(back_populates="releases")
    indexer: Mapped[Optional["Indexer"]] = relationship(back_populates="releases")


class Setting(Base):
    """A setting changed in the app; overrides the default in ``core/config.py``."""

    __tablename__ = "settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    value: Mapped[str | None] = mapped_column(Text, nullable=True)


class History(Base):
    """What Trackarr did, shown on the Activity page."""

    __tablename__ = "history"

    id: Mapped[int] = mapped_column(primary_key=True)
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id"), nullable=True, index=True)
    # Who did it; empty for the scheduler and other automatic work.
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    event: Mapped[str] = mapped_column(String(32))
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    track: Mapped[Optional["Track"]] = relationship(back_populates="history")
    user: Mapped[Optional["User"]] = relationship()


class ProwlarrConfig(Base):
    """Single-row Prowlarr integration used to mirror its indexers."""

    __tablename__ = "prowlarr_config"

    id: Mapped[int] = mapped_column(primary_key=True)
    url: Mapped[str] = mapped_column(Text, default="")
    api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_indexer_count: Mapped[int | None] = mapped_column(Integer, nullable=True)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    # For signing in. ``display_name`` is what the app calls the person.
    username: Mapped[str] = mapped_column(String(64), unique=True)
    display_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    password_hash: Mapped[str] = mapped_column(Text)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    # Names from app.services.users.PERMISSIONS; admins can do everything.
    permissions: Mapped[list] = mapped_column(JSON, default=list)
    # Set for new accounts until they choose their own name and password.
    must_change: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    sessions: Mapped[list["UserSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class UserSession(Base):
    """A signed-in browser. Only a hash of its token is stored."""

    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)

    user: Mapped["User"] = relationship(back_populates="sessions")
