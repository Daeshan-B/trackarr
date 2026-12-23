import logging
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


def start_scheduler() -> None:
    if scheduler.running:
        return
    db = SessionLocal()
    try:
        settings = settings_service.get_effective_settings(db)
    finally:
        SessionLocal.remove()
    triggers = _interval_triggers(settings)

    scheduler.add_job(
        jobs.sync_rss,
        triggers["rss_sync"],
        id="rss_sync",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        jobs.search_wanted,
        # Each run only searches the tracks that are due.
        IntervalTrigger(hours=1),
        id="wanted_search",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        jobs.scan_imports,
        triggers["import_scan"],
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
        jobs.check_stalled,
        IntervalTrigger(minutes=stalled.CHECK_MINUTES),
        id="check_stalled",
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
