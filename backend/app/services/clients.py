"""Download client CRUD and testing."""

import logging

from sqlalchemy.orm import Session

from app.db.models import DownloadClient
from app.services.download_clients import DownloadClientError, build_client

logger = logging.getLogger(__name__)


def list_clients(db: Session) -> list[DownloadClient]:
    return db.query(DownloadClient).order_by(DownloadClient.name).all()


def get_client(db: Session, client_id: int) -> DownloadClient | None:
    return db.get(DownloadClient, client_id)


def create_client(db: Session, data: dict) -> DownloadClient:
    client = DownloadClient(**data)
    db.add(client)
    db.commit()
    db.refresh(client)
    return client


def update_client(db: Session, client: DownloadClient, data: dict) -> DownloadClient:
    for key, value in data.items():
        setattr(client, key, value)
    db.commit()
    db.refresh(client)
    return client


def delete_client(db: Session, client: DownloadClient) -> None:
    db.delete(client)
    db.commit()


def test_client(client: DownloadClient) -> dict:
    try:
        return build_client(client).test()
    except DownloadClientError as exc:
        raise exc


def test_client_config(data: dict) -> dict:
    """Test an unsaved download client configuration supplied by the user."""
    return test_client(DownloadClient(**data))
