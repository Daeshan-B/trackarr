"""Background jobs. ``scheduler.py`` decides when they run."""

import logging
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.services import automation, downloads, importer, maintenance, prowlarr, settings, stalled

logger = logging.getLogger(__name__)


def _run(name: str, func: Callable[[Session], dict | None]) -> None:
    """Give a job a database session and log its result.

    Errors are logged, so one bad run does not stop the schedule.
    """
    db = SessionLocal()
    try:
        stats = func(db)
        if stats is not None:
            logger.info("%s: %s", name, stats)
    except Exception:
        logger.exception("%s failed", name)
    finally:
        SessionLocal.remove()


def sync_rss() -> None:
    _run("RSS sync", automation.sync_rss)


def search_wanted() -> None:
    _run("Wanted search", automation.search_wanted)


def scan_imports() -> None:
    def scan(db: Session) -> dict | None:
        if settings.get_effective_settings(db).auto_import:
            return importer.scan_imports(db)
        return None

    _run("Import scan", scan)


def select_tracks() -> None:
    _run("Track selection", downloads.finish_selections)


def check_stalled() -> None:
    _run("Stalled downloads", stalled.check_stalled)


def check_seeding() -> None:
    _run("Seeding check", downloads.stop_seeding)


def purge_recycle_bin() -> None:
    _run("Recycle bin purge", maintenance.purge_recycle_bin)


def refresh_metadata() -> None:
    _run("Metadata refresh", automation.refresh_metadata)


def prowlarr_sync() -> None:
    _run("Prowlarr sync", prowlarr.sync_if_enabled)
