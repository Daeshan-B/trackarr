import logging
from datetime import UTC, datetime

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import get_settings
from app.tasks import jobs

logger = logging.getLogger(__name__)

scheduler = BackgroundScheduler(timezone="UTC")


def start_scheduler() -> None:
    settings = get_settings()
    if scheduler.running:
        return

    scheduler.add_job(
        jobs.sync_rss,
        IntervalTrigger(minutes=settings.rss_sync_interval_minutes),
        id="rss_sync",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        jobs.search_wanted,
        IntervalTrigger(hours=settings.wanted_search_interval_hours),
        id="wanted_search",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        jobs.scan_imports,
        IntervalTrigger(seconds=settings.import_scan_interval_seconds),
        id="import_scan",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        jobs.select_tracks,
        IntervalTrigger(seconds=10),
        id="select_tracks",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        jobs.refresh_metadata,
        IntervalTrigger(hours=24),
        id="refresh_metadata",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        jobs.prowlarr_sync,
        IntervalTrigger(minutes=settings.prowlarr_sync_interval_minutes),
        id="prowlarr_sync",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        # Run once on startup so the mirror is populated without waiting an hour.
        next_run_time=datetime.now(UTC),
    )
    scheduler.start()
    logger.info("Scheduler started")


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")
