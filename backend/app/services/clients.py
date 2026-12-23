"""Download client CRUD and testing."""

import logging

from sqlalchemy.orm import Session

from app.db.models import DownloadClient
from app.services.download_clients import build_client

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
    """Connect to a client; raises ``DownloadClientError`` when that fails."""
    return build_client(client).test()


def test_client_config(data: dict, saved: DownloadClient | None = None) -> dict:
    """Test a form before it is saved.

    When editing, the browser does not know the ``saved`` password and API key,
    so it leaves them empty.
    """
    if saved is not None:
        for secret in ("password", "api_key"):
            data[secret] = data.get(secret) or getattr(saved, secret)
    return test_client(DownloadClient(**data))
