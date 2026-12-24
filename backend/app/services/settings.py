"""Editable settings stored in the database, layered over the env defaults."""

from pathlib import Path
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.config import get_settings as get_env_settings
from app.db.models import Setting

IMPORT_MODES = ("copy", "move", "hardlink")

# Everything else can only be set with environment variables.
EDITABLE_KEYS = [
    "import_mode",
    "auto_import",
    "create_folders",
    "recycle_bin",
    "recycle_bin_days",
    "auto_grab",
    "upgrade_quality",
    "categories",
    "allowed_qualities",
    "min_seeders",
    "stalled_timeout_hours",
    "seed_ratio",
    "preferred_format",
    "preferred_language",
    "preferred_countries",
    "naming_format",
    "library_dir",
    "rss_sync_interval_minutes",
    "wanted_search_interval_hours",
    "import_scan_interval_seconds",
]


def _coerce(current: Any, raw: str) -> Any:
    """Convert stored text to the type of the setting's default."""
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
    result = {}
    for key in EDITABLE_KEYS:
        value = getattr(settings, key)
        result[key] = str(value) if isinstance(value, Path) else value
    return result


def check_settings(settings: Settings) -> None:
    """Raise ``ValueError`` for values that would break searches or imports."""
    if settings.import_mode not in IMPORT_MODES:
        raise ValueError(f"Import mode must be one of: {', '.join(IMPORT_MODES)}.")
    root = settings.library_dir
    if not str(root).strip():
        raise ValueError("Choose a root folder for your music.")
    if not root.is_absolute():
        raise ValueError("The root folder must be an absolute path, like /music.")
    if root == settings.download_dir:
        raise ValueError("The root folder cannot be the same as the download folder.")
    recycle = str(settings.recycle_bin).strip()
    if recycle and not Path(recycle).is_absolute():
        raise ValueError("The recycle bin must be an absolute path.")
    for key in EDITABLE_KEYS:
        value = getattr(settings, key)
        if isinstance(value, int) and value < 0:
            raise ValueError(f"{key.replace('_', ' ').capitalize()} cannot be negative.")
    sample = dict.fromkeys(("artist", "album", "year", "track", "title"), "x")
    try:
        name = settings.naming_format.format(**sample, ext=".flac")
    except (KeyError, IndexError, ValueError, AttributeError) as exc:
        raise ValueError("The naming format has an unknown placeholder.") from exc
    if not name.endswith(".flac") or "{title}" not in settings.naming_format:
        raise ValueError("The naming format needs {title} and must end with {ext}.")
    if name.startswith("/") or ".." in name.split("/"):
        raise ValueError("The naming format must stay inside the music folder.")


def update_settings(db: Session, payload: dict) -> dict:
    """Save changed settings; raises ``ValueError`` when one is not valid."""
    changes = {key: payload[key] for key in EDITABLE_KEYS if key in payload}
    try:
        settings = Settings(**{**get_effective_settings(db).model_dump(), **changes})
    except ValidationError as exc:
        field = str(exc.errors()[0]["loc"][0]).replace("_", " ").capitalize()
        raise ValueError(f"{field} is not a valid value.") from exc
    check_settings(settings)

    for key in changes:
        # Booleans are stored as "True" and "False"; ``_coerce`` ignores case.
        text = str(getattr(settings, key))
        row = db.query(Setting).filter(Setting.key == key).first()
        if row is None:
            db.add(Setting(key=key, value=text))
        else:
            row.value = text
    db.commit()
    return list_settings(db)
