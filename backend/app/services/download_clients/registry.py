"""Finds the configured download clients and connects to them."""

from sqlalchemy.orm import Session

from app.db.models import DownloadClient
from app.services.download_clients.base import DownloadClientBase, DownloadClientError
from app.services.download_clients.qbittorrent import QbittorrentClient
from app.services.download_clients.sabnzbd import SabnzbdClient


def get_enabled_clients(db: Session) -> list[DownloadClient]:
    return (
        db.query(DownloadClient)
        .filter(DownloadClient.enabled.is_(True))
        .order_by(DownloadClient.id)
        .all()
    )


def get_default_client(db: Session) -> DownloadClient | None:
    clients = get_enabled_clients(db)
    return clients[0] if clients else None


def build_client(client: DownloadClient) -> DownloadClientBase:
    if client.type == "qbittorrent":
        return QbittorrentClient(client)
    if client.type == "sabnzbd":
        return SabnzbdClient(client)
    raise DownloadClientError(f"Unsupported download client type: {client.type}")
