"""Prowlarr integration: list its indexers and mirror them into Trackarr."""

import logging

import httpx
from sqlalchemy.orm import Session

from app.db.models import Indexer, ProwlarrConfig, utcnow
from app.services.indexers import remove_indexer

logger = logging.getLogger(__name__)


class ProwlarrError(Exception):
    """Raised when Prowlarr cannot be reached or returns bad data."""


def get_config(db: Session) -> ProwlarrConfig:
    """The single settings row, created on first use."""
    config = db.get(ProwlarrConfig, 1)
    if config is None:
        config = ProwlarrConfig(id=1)
        db.add(config)
        db.commit()
        db.refresh(config)
    return config


def update_config(db: Session, data: dict) -> ProwlarrConfig:
    config = get_config(db)
    for key, value in data.items():
        if key == "api_key" and not value:
            # A blank API key keeps the stored one.
            continue
        setattr(config, key, value)
    db.commit()
    db.refresh(config)
    return config


def fetch_indexers(base_url: str, api_key: str | None) -> list[dict]:
    """Ask Prowlarr for its indexers, enabled or not."""
    base = (base_url or "").rstrip("/")
    headers = {"X-Api-Key": api_key} if api_key else {}
    try:
        response = httpx.get(
            f"{base}/api/v1/indexer",
            headers=headers,
            timeout=30.0,
            follow_redirects=True,
        )
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise ProwlarrError(f"Prowlarr request failed: {exc}") from exc
    if response.status_code != 200:
        raise ProwlarrError(f"Prowlarr returned HTTP {response.status_code}")
    try:
        data = response.json()
    except ValueError as exc:
        raise ProwlarrError("Prowlarr returned invalid JSON") from exc
    if not isinstance(data, list):
        raise ProwlarrError("Unexpected Prowlarr response")
    return data


def test_connection(config: ProwlarrConfig) -> dict:
    items = fetch_indexers(config.url, config.api_key)
    return {
        "indexers": len(items),
        "enabled": sum(1 for item in items if item.get("enable")),
    }


def sync(db: Session, config: ProwlarrConfig) -> dict:
    """Mirror every enabled Prowlarr indexer into Trackarr."""
    stats: dict = {"added": 0, "updated": 0, "removed": 0, "errors": []}
    try:
        items = fetch_indexers(config.url, config.api_key)
    except ProwlarrError as exc:
        config.last_error = str(exc)
        db.commit()
        return {**stats, "errors": [str(exc)]}

    enabled = [item for item in items if item.get("enable")]
    seen: set[int] = set()

    for item in enabled:
        pid = item.get("id")
        if not isinstance(pid, int):
            continue
        name = item.get("name") or f"Indexer {pid}"
        url = f"{(config.url or '').rstrip('/')}/{pid}/api"
        indexer = db.query(Indexer).filter(Indexer.prowlarr_id == pid).first()
        if indexer is None:
            db.add(
                Indexer(
                    name=name,
                    url=url,
                    api_key=config.api_key,
                    enabled=True,
                    prowlarr_id=pid,
                )
            )
            stats["added"] += 1
        else:
            changed = (
                indexer.name != name
                or indexer.url != url
                or indexer.api_key != config.api_key
                or indexer.enabled is not True
            )
            indexer.name = name
            indexer.url = url
            indexer.api_key = config.api_key
            indexer.enabled = True
            if changed:
                stats["updated"] += 1
        seen.add(pid)

    for indexer in db.query(Indexer).filter(Indexer.prowlarr_id.isnot(None)).all():
        if indexer.prowlarr_id not in seen:
            remove_indexer(db, indexer)
            stats["removed"] += 1

    config.last_synced_at = utcnow()
    config.last_error = None
    config.last_indexer_count = len(seen)
    db.commit()
    return stats


def sync_if_enabled(db: Session) -> dict | None:
    """Scheduled entry point: sync only when configured and enabled."""
    config = get_config(db)
    if not config.enabled or not config.url or not config.api_key:
        return None
    return sync(db, config)
