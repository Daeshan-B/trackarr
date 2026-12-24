"""The interface every download client implements, and the data it exchanges.

To support another client, subclass ``DownloadClientBase`` and add it to
``registry.py``.
"""

import unicodedata
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from app.core.track_files import select_track_file
from app.db.models import DownloadClient


class DownloadClientError(Exception):
    """Raised when a download client cannot be reached or rejects a request."""


@dataclass
class DownloadItem:
    """A finished download that may be imported."""

    id: str
    name: str
    file_path: str
    category: str | None
    size: int


@dataclass
class QueueItem:
    """Live progress of one download, normalised across clients."""

    id: str
    name: str
    # downloading | stalled | metadata | queued | paused | checking |
    # completed | error
    status: str
    progress: float = 0.0
    size: int = 0
    downloaded: int = 0
    speed: int = 0
    eta: int | None = None
    seeds: int | None = None
    peers: int | None = None
    message: str | None = None
    # Finished and shared with others, whether or not someone is taking it now.
    seeding: bool = False
    upload_speed: int = 0
    uploaded: int = 0
    ratio: float | None = None
    # Unix time the client received it, when known.
    added_at: int | None = None


@dataclass
class TrackSelection:
    """The one track the user wants from a (possibly multi-track) release."""

    title: str
    track_number: int | None = None
    disc_number: int | None = None
    album: str | None = None
    # Exact path inside the torrent, when it is already known.
    file_name: str | None = None


def match_track_file(items: list[tuple[Any, str]], selection: TrackSelection) -> Any | None:
    """Return the id of the requested track's file among ``(id, path)`` pairs."""
    if not selection.file_name:
        return select_track_file(
            items, selection.title, selection.track_number, selection.disc_number
        )
    # macOS and Linux may spell accented file names differently.
    wanted = unicodedata.normalize("NFC", selection.file_name)
    for item_id, name in items:
        path = unicodedata.normalize("NFC", name)
        if path == wanted or path.endswith(f"/{wanted}"):
            return item_id
    return None


@dataclass
class TorrentDetails:
    """What is needed to add a torrent again and pick other songs from it."""

    name: str
    magnet: str
    files: list[dict]


class DownloadClientBase(ABC):
    """Common behaviour for download client integrations."""

    type = ""

    def __init__(self, client: DownloadClient) -> None:
        if client.base_url:
            self.base_url = client.base_url.rstrip("/")
        elif client.port:
            self.base_url = f"http://{client.host}:{client.port}"
        else:
            self.base_url = f"http://{client.host}"

    @abstractmethod
    def test(self) -> dict:
        """Verify connectivity/credentials and return a short summary."""

    @abstractmethod
    def add_url(
        self,
        url: str,
        category: str | None = None,
        save_path: str | None = None,
        info_hash: str | None = None,
        selection: TrackSelection | None = None,
    ) -> str:
        """Queue a torrent/NZB URL and return the client's item id.

        ``info_hash`` is optional and only used as a fallback when the client
        accepts the add asynchronously and cannot report an id yet.
        ``selection`` asks torrent clients to hold the download until
        ``select_track`` has picked the requested track's file.
        """

    def select_track(self, item_id: str, selection: TrackSelection) -> str | None:
        """Pick the requested track's file and start a held download.

        Returns the client's item id once done, or ``None`` while the file list
        is not available yet. Clients that cannot pick files have nothing to do.
        """
        return item_id

    @abstractmethod
    def remove(self, item_id: str, delete_files: bool) -> None:
        """Remove a download, optionally with the files it saved."""

    def stop(self, item_id: str) -> None:
        """Stop a finished download from seeding. Clients that don't seed do nothing."""
        return None

    def torrent_details(self, item_id: str) -> TorrentDetails | None:
        """Describe a torrent, or ``None`` when the client has no such thing."""
        return None

    @abstractmethod
    def completed_items(self, category: str | None = None) -> list[DownloadItem]:
        """Return finished downloads, optionally filtered by category."""

    @abstractmethod
    def queue_items(self, category: str | None = None) -> list[QueueItem]:
        """Return every download with its progress, finished or not."""
