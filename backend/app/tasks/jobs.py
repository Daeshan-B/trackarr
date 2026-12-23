"""Scheduled job entry points (wired to the APScheduler jobs)."""

import logging

logger = logging.getLogger(__name__)


def _run(name: str, func) -> None:
    try:
        from app.db.session import SessionLocal

        db = SessionLocal()
        try:
            stats = func(db)
        finally:
            db.close()
        if stats is not None:
            logger.info("%s: %s", name, stats)
    except Exception:  # noqa: BLE001
        logger.exception("%s failed", name)


def sync_rss() -> None:
    from app.services import automation

    _run("RSS sync", automation.sync_rss)


def search_wanted() -> None:
    from app.services import automation

    _run("Wanted search", automation.search_wanted)


def scan_imports() -> None:
    from app.services import importer

    _run("Import scan", importer.scan_imports)


def select_tracks() -> None:
    from app.services import downloads

    _run("Track selection", downloads.finish_selections)


def refresh_metadata() -> None:
    from app.services import automation

    _run("Metadata refresh", automation.refresh_metadata)


def prowlarr_sync() -> None:
    from app.services import prowlarr

    _run("Prowlarr sync", prowlarr.sync_if_enabled)
