"""Switch to another release when a download goes nowhere."""

import logging

from sqlalchemy.orm import Session

from app.db.models import History
from app.services import automation, downloads, indexers
from app.services import settings as settings_service
from app.services.download_clients import DownloadClientError

logger = logging.getLogger(__name__)

CHECK_MINUTES = 10

# Paused, queued and checking downloads are waiting for a reason.
_CAN_STALL = ("downloading", "stalled", "metadata")


def replace_download(db: Session, client_id: int, item_id: str) -> dict:
    """Grab another release for each unfinished song of a download.

    The old download is only given up once a replacement was sent, because a
    torrent without seeders may still come back to life.
    """
    client, item = downloads.find_download(db, client_id, item_id)
    settings = settings_service.get_effective_settings(db)
    linked = downloads.linked_releases(db, item_id)
    waiting = [
        release
        for release in linked
        if downloads.is_pending(release) and release.track.status != "imported"
    ]
    if not waiting or item.progress >= 1:
        raise LookupError("No song is waiting for this download.")

    replaced = 0
    for release in waiting:
        track = release.track
        found, _ = indexers.search_track(db, track)
        others = [
            other
            for other in found
            if other.id != release.id and (other.info_hash or "").lower() != item_id.lower()
        ]
        chosen, _ = automation.grab_best_release(db, track, others, settings)
        if chosen is None or not chosen.download_id:
            continue
        release.download_status = "failed"
        db.add(
            History(
                track_id=track.id,
                event="replace",
                message=f"{release.title} was replaced by {chosen.title}",
            )
        )
        db.commit()
        replaced += 1

    # Keep it when it still serves another song, finished or not.
    if replaced == len(waiting) == len(linked):
        try:
            downloads.remove_download(db, client.id, item_id, delete_files=True)
        except (DownloadClientError, LookupError) as exc:
            logger.warning("Could not remove %s: %s", item.name, exc)

    if replaced == 0:
        return {
            "replaced": 0,
            "message": "No other release was found, so this one keeps trying.",
        }
    songs = "1 song" if replaced == 1 else f"{replaced} songs"
    return {"replaced": replaced, "message": f"Switched {songs} to another release."}


def check_stalled(db: Session) -> dict | None:
    """Replace downloads that made no progress for the configured time.

    Time is counted in checks rather than by the clock, so hours in which the
    computer slept or the client was off do not count.
    """
    timeout = settings_service.get_effective_settings(db).stalled_timeout_hours * 60
    if timeout <= 0:
        return None

    due: list[tuple[int, str]] = []
    for item in downloads.list_downloads(db)["items"]:
        if item["status"] not in _CAN_STALL:
            continue
        waiting = [r for r in downloads.linked_releases(db, item["id"]) if downloads.is_pending(r)]
        for release in waiting:
            if release.last_downloaded == item["downloaded"]:
                release.stalled_minutes += CHECK_MINUTES
            else:
                release.last_downloaded = item["downloaded"]
                release.stalled_minutes = 0
        if any(release.stalled_minutes >= timeout for release in waiting):
            due.append((item["client_id"], item["id"]))
            # Counted again from zero, so a fruitless search is not repeated soon.
            for release in waiting:
                release.stalled_minutes = 0
    db.commit()

    replaced = 0
    for client_id, item_id in due:
        try:
            replaced += replace_download(db, client_id, item_id)["replaced"]
        except (DownloadClientError, LookupError) as exc:
            logger.warning("Could not replace a stalled download: %s", exc)
    return {"stalled": len(due), "replaced": replaced} if due else None
