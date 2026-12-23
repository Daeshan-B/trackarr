"""Download client integrations."""

from app.services.download_clients.base import (
    DownloadClientBase,
    DownloadClientError,
    DownloadItem,
    QueueItem,
    TrackSelection,
)
from app.services.download_clients.registry import (
    build_client,
    get_default_client,
    get_enabled_clients,
)

__all__ = [
    "DownloadClientBase",
    "DownloadClientError",
    "DownloadItem",
    "QueueItem",
    "TrackSelection",
    "build_client",
    "get_default_client",
    "get_enabled_clients",
]
