"""Direct access to the database tables for the advanced settings page."""

import json
import logging
import sqlite3
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Integer, String, cast, or_
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import engine
from app.services import settings as settings_service

logger = logging.getLogger(__name__)

# Accounts have their own page, which protects the last admin and passwords.
HIDDEN_TABLES = {"users", "user_sessions"}

MODELS = {
    mapper.class_.__tablename__: mapper.class_
    for mapper in Base.registry.mappers
    if mapper.class_.__tablename__ not in HIDDEN_TABLES
}

# Never sent to the browser and not editable here; they have their own forms.
SECRET_COLUMNS = {"api_key", "password"}

# Free-text columns where any other value would confuse the rest of the app.
CHOICES = {
    ("tracks", "status"): ["wanted", "imported", "skipped"],
    ("download_clients", "type"): ["qbittorrent", "sabnzbd"],
}

BACKUPS_KEPT = 10
AUTO_BACKUP_INTERVAL = timedelta(hours=1)


class DatabaseEditError(Exception):
    """Raised when a change is not valid."""


def _kind(column) -> str:
    # Boolean before Integer and JSON before String: order matters for display.
    for sql_type, kind in (
        (JSON, "json"),
        (Boolean, "boolean"),
        (Integer, "integer"),
        (DateTime, "datetime"),
    ):
        if isinstance(column.type, sql_type):
            return kind
    return "text"


def _columns(model) -> list[dict]:
    return [
        {
            "name": column.name,
            "kind": _kind(column),
            "nullable": bool(column.nullable),
            "editable": not column.primary_key and column.name not in SECRET_COLUMNS,
            "choices": CHOICES.get((model.__tablename__, column.name)),
        }
        for column in model.__table__.columns
    ]


def _row(entry) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for column in entry.__table__.columns:
        value = getattr(entry, column.name)
        if column.name in SECRET_COLUMNS:
            value = "(hidden)" if value else None
        elif isinstance(value, datetime):
            value = value.isoformat(sep=" ")
        values[column.name] = value
    return values


def list_tables(db: Session) -> list[dict]:
    return [{"name": name, "rows": db.query(MODELS[name]).count()} for name in sorted(MODELS)]


def list_rows(db: Session, table: str, search: str = "", offset: int = 0, limit: int = 50) -> dict:
    model = MODELS[table]
    query = db.query(model)
    needle = search.strip()
    if needle:
        escaped = needle.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.filter(
            or_(
                *(
                    cast(column, String).ilike(f"%{escaped}%", escape="\\")
                    for column in model.__table__.columns
                    if column.name not in SECRET_COLUMNS
                )
            )
        )
    return {
        "columns": _columns(model),
        "total": query.count(),
        "rows": [_row(entry) for entry in query.order_by(model.id).offset(offset).limit(limit)],
    }


def get_entry(db: Session, table: str, row_id: int):
    model = MODELS.get(table)
    return db.get(model, row_id) if model else None


def _parse(column: dict, value: Any) -> Any:
    name, kind = column["name"], column["kind"]
    if value is None:
        if not column["nullable"]:
            raise DatabaseEditError(f"{name} cannot be empty.")
        return None
    if column["choices"] and value not in column["choices"]:
        raise DatabaseEditError(f"{name} must be one of: {', '.join(column['choices'])}.")
    try:
        if kind == "boolean":
            if not isinstance(value, bool):
                raise ValueError
            return value
        if kind == "integer":
            if isinstance(value, bool):
                raise ValueError
            return int(value)
        if kind == "datetime":
            parsed = datetime.fromisoformat(str(value))
            return parsed.astimezone(UTC).replace(tzinfo=None) if parsed.tzinfo else parsed
        if kind == "json":
            return json.loads(value) if isinstance(value, str) else value
    except (TypeError, ValueError) as exc:
        raise DatabaseEditError(f"{name} is not a valid {kind} value.") from exc
    return str(value)


def update_row(db: Session, entry, values: dict[str, Any]) -> dict:
    columns = {column["name"]: column for column in _columns(type(entry))}
    parsed: dict[str, Any] = {}
    for name, value in values.items():
        if name not in columns or not columns[name]["editable"]:
            raise DatabaseEditError(f"{name} cannot be changed here.")
        parsed[name] = _parse(columns[name], value)

    auto_backup()
    try:
        for name, value in parsed.items():
            setattr(entry, name, value)
        db.flush()
        if entry.__tablename__ == "settings":
            # A value of the wrong type would break every page that reads settings.
            settings_service.check_settings(settings_service.get_effective_settings(db))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DatabaseEditError(f"The database refused this change: {exc.orig}") from exc
    except ValueError as exc:
        db.rollback()
        raise DatabaseEditError("That is not a valid value for this setting.") from exc
    logger.warning("Database page changed %s %s: %s", entry.__tablename__, entry.id, list(parsed))
    return _row(entry)


def delete_impact(entry) -> dict[str, int]:
    """Count the rows in other tables that are deleted along with this one."""
    state = sa_inspect(entry)
    related = {
        id(item): item.__tablename__
        for item, *_ in state.mapper.cascade_iterator("delete", state)
        if item is not entry
    }
    return dict(sorted(Counter(related.values()).items()))


def delete_row(db: Session, entry) -> None:
    table, row_id = entry.__tablename__, entry.id
    auto_backup()
    try:
        db.delete(entry)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DatabaseEditError(f"The database refused this change: {exc.orig}") from exc
    logger.warning("Database page deleted %s %s", table, row_id)


def _backup_dir() -> Path:
    return Path(get_settings().config_dir) / "backups"


def _backups() -> list[Path]:
    return sorted(_backup_dir().glob("trackarr-*.db"))


def backup() -> str:
    """Copy the database to the config folder and return the file name."""
    if engine.dialect.name != "sqlite":
        raise DatabaseEditError("Backups are only available for SQLite databases.")
    folder = _backup_dir()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"trackarr-{datetime.now(UTC):%Y%m%d-%H%M%S-%f}.db"
    source = engine.raw_connection()
    copy = sqlite3.connect(target)
    try:
        source.driver_connection.backup(copy)
    finally:
        copy.close()
        source.close()
    for old in _backups()[:-BACKUPS_KEPT]:
        old.unlink(missing_ok=True)
    return target.name


def auto_backup() -> None:
    """Back up before a change, but not for every edit in one sitting.

    Otherwise a handful of edits would push out the last good copy.
    """
    if engine.dialect.name != "sqlite":
        return
    existing = _backups()
    if existing:
        age = datetime.now(UTC).timestamp() - existing[-1].stat().st_mtime
        if age < AUTO_BACKUP_INTERVAL.total_seconds():
            return
    try:
        backup()
    except (OSError, sqlite3.Error) as exc:
        raise DatabaseEditError(f"Nothing was changed: the backup failed ({exc}).") from exc
