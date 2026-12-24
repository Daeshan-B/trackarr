"""When each background job runs. What they do is in ``jobs.py``."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import Settings
from app.db.session import SessionLocal
from app.services import settings as settings_service
from app.services import stalled
from app.tasks import jobs

logger = logging.getLogger(__name__)

scheduler = BackgroundScheduler(timezone="UTC")


def _interval_triggers(settings: Settings) -> dict[str, IntervalTrigger]:
    """Schedules that can be changed on the Settings page."""
    return {
        "rss_sync": IntervalTrigger(minutes=max(1, settings.rss_sync_interval_minutes)),
        "import_scan": IntervalTrigger(seconds=max(10, settings.import_scan_interval_seconds)),
    }


def apply_intervals(settings: Settings) -> None:
    """Use changed settings right away instead of after a restart."""
    if not scheduler.running:
        return
    for job_id, trigger in _interval_triggers(settings).items():
        job = scheduler.get_job(job_id)
        # Rescheduling restarts the countdown, so leave unchanged jobs alone.
        if job is not None and job.trigger.interval != trigger.interval:
            job.reschedule(trigger)


def _add_job(func: Callable[[], None], job_id: str, trigger: IntervalTrigger, **options) -> None:
    """Schedule a job. A slow run is never joined by a second one."""
    scheduler.add_job(
        func, trigger, id=job_id, replace_existing=True, max_instances=1, coalesce=True, **options
    )


def start_scheduler() -> None:
    if scheduler.running:
        return
    db = SessionLocal()
    try:
        settings = settings_service.get_effective_settings(db)
    finally:
        SessionLocal.remove()
    triggers = _interval_triggers(settings)

    _add_job(jobs.sync_rss, "rss_sync", triggers["rss_sync"])
    # Each run only searches the tracks that are due.
    _add_job(jobs.search_wanted, "wanted_search", IntervalTrigger(hours=1))
    _add_job(jobs.scan_imports, "import_scan", triggers["import_scan"])
    _add_job(jobs.select_tracks, "select_tracks", IntervalTrigger(seconds=10))
    _add_job(jobs.check_stalled, "check_stalled", IntervalTrigger(minutes=stalled.CHECK_MINUTES))
    _add_job(jobs.check_seeding, "check_seeding", IntervalTrigger(minutes=30))
    _add_job(jobs.purge_recycle_bin, "purge_recycle_bin", IntervalTrigger(hours=24))
    _add_job(jobs.refresh_metadata, "refresh_metadata", IntervalTrigger(hours=24))
    _add_job(
        jobs.prowlarr_sync,
        "prowlarr_sync",
        IntervalTrigger(minutes=settings.prowlarr_sync_interval_minutes),
        # Also on startup, so indexers are there without waiting an hour.
        next_run_time=datetime.now(UTC),
    )
    scheduler.start()
    logger.info("Scheduler started")


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")
