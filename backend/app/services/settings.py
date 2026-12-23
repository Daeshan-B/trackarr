"""Editable settings stored in the database, layered over the env defaults."""

from typing import Any

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.config import get_settings as get_env_settings
from app.db.models import Setting

EDITABLE_KEYS = [
    "import_mode",
    "auto_import",
    "auto_grab",
    "categories",
    "allowed_qualities",
    "min_seeders",
    "stalled_timeout_hours",
    "preferred_format",
    "preferred_language",
    "naming_format",
    "rss_sync_interval_minutes",
    "wanted_search_interval_hours",
    "import_scan_interval_seconds",
]


def _coerce(current: Any, raw: str) -> Any:
    if isinstance(current, bool):
        return raw.lower() in ("1", "true", "yes", "on")
    if isinstance(current, int):
        return int(raw)
    if isinstance(current, float):
        return float(raw)
    return raw


def get_effective_settings(db: Session) -> Settings:
    """Return settings with any database overrides applied."""
    base = get_env_settings()
    data = base.model_dump()
    for row in db.query(Setting).all():
        if row.key in data and row.value is not None:
            data[row.key] = _coerce(data[row.key], row.value)
    return Settings(**data)


def list_settings(db: Session) -> dict:
    settings = get_effective_settings(db)
    return {key: getattr(settings, key) for key in EDITABLE_KEYS}


def update_settings(db: Session, payload: dict) -> dict:
    for key in EDITABLE_KEYS:
        if key not in payload:
            continue
        value = payload[key]
        text = "true" if value is True else "false" if value is False else str(value)
        row = db.query(Setting).filter(Setting.key == key).first()
        if row is None:
            db.add(Setting(key=key, value=text))
        else:
            row.value = text
    db.commit()
    return list_settings(db)
