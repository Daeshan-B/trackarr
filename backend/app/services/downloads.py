"""Downloads: sending releases to a client, following them and removing them.

A grabbed release remembers its download in ``download_id`` and moves through
these states (``download_status``):

    selecting -> queued -> imported
                        -> failed   (replaced because it got stuck)
                        -> removed  (by a user)

"selecting" means a torrent is held until its file list is known, so only the
requested song is downloaded and not the whole album.
"""

import logging
import time
from collections.abc import Callable
from dataclasses import asdict

import httpx
from sqlalchemy.orm import Session

from app.core.text import contains_phrase
from app.db.models import DownloadClient, History, Release, Track
from app.services import album_torrents
from app.services import settings as settings_service
from app.services.download_clients import (
    DownloadClientBase,
    DownloadClientError,
    DownloadItem,
    QueueItem,
    TrackSelection,
    build_client,
    get_default_client,
    get_enabled_clients,
)

logger = logging.getLogger(__name__)

# The Downloads page and import scan ask often. Connections are reused so they
# do not log in again, and a failing client is left alone for a while
# because qBittorrent bans an IP after repeated failed logins.
QUEUE_RETRY_SECONDS = 30
_queue_clients: dict[tuple, DownloadClientBase] = {}
_queue_failures: dict[tuple, tuple[float, str]] = {}

# Releases that did not work out are not picked automatically again.
GIVEN_UP = ("failed", "removed")


def track_selection(release: Release) -> TrackSelection | None:
    """Describe the wanted track within a release.

    Track numbers only apply to the album they came from: track 1 of a single
    is usually a different song on the full album.
    """
    track = release.track
    if track is None:
        return None
    same_album = track.album is not None and contains_phrase(release.title or "", track.album.title)
    source = (track.metadata_json or {}).get("torrent_file") or {}
    known_file = source.get("hash") and source["hash"] in (
        release.download_id,
        release.info_hash,
    )
    return TrackSelection(
        title=track.title,
        file_name=source["name"] if known_file else None,
        track_number=track.track_number if same_album else None,
        disc_number=track.disc_number if same_album else None,
        album=track.album.title if track.album else None,
    )


def _save_album_torrent(
    db: Session, impl: DownloadClientBase, release: Release, selection: TrackSelection
) -> None:
    """Keep the torrent for later requests; never let that fail the download."""
    try:
        with db.begin_nested():
            album_torrents.save(db, impl, release, selection)
    except Exception:
        logger.exception("Could not save the album torrent for %s", release.title)


def to_local_path(path: str, remote_path: str | None, download_dir: str) -> str:
    """Translate a path reported by a client into the one Trackarr can open."""
    remote = (remote_path or "").strip().replace("\\", "/").rstrip("/")
    if not remote or not path:
        return path
    unified = path.replace("\\", "/")
    if unified == remote or unified.startswith(f"{remote}/"):
        return download_dir.rstrip("/") + unified[len(remote) :]
    return path


def send_release(db: Session, release: Release, user_id: int | None = None) -> str:
    """Queue a grabbed release on the default download client.

    Returns the client's name, "no_client", or "error: " with the reason. After
    an error the caller decides whether to commit or roll back.
    """
    client = get_default_client(db)
    if client is None:
        return "no_client"

    try:
        impl = build_client(client)
        selection = track_selection(release)
        item_id = impl.add_url(
            release.download_url or "",
            category=client.category,
            save_path=client.remote_path
            or str(settings_service.get_effective_settings(db).download_dir),
            info_hash=release.info_hash,
            selection=selection,
        )
    except DownloadClientError as exc:
        logger.warning("Could not send release %s: %s", release.id, exc)
        # Not grabbed after all, so it can be tried again.
        release.grabbed = False
        return f"error: {exc}"

    selected_id: str | None = item_id
    if selection is not None:
        try:
            selected_id = impl.select_track(item_id, selection)
        except DownloadClientError as exc:
            logger.warning("Will retry picking the track for %s: %s", release.id, exc)
            selected_id = None

    release.download_id = selected_id or item_id
    # "selecting" releases are held until ``finish_selections`` picks the track.
    release.download_status = "queued" if selected_id else "selecting"
    if selected_id and selection is not None:
        _save_album_torrent(db, impl, release, selection)
    db.add(
        History(
            track_id=release.track_id,
            event="send",
            message=f"{release.title} -> {client.name}",
            user_id=user_id,
        )
    )
    db.commit()
    return client.name


def describe_send(status: str) -> str:
    """Turn the result of ``send_release`` into a message for the user."""
    if status == "no_client":
        return "Grab recorded. No download client is configured, so nothing was sent."
    if status.startswith("error:"):
        return f"Grabbing failed: {status.removeprefix('error:').strip()}"
    return f"Grabbed and sent to {status}."


def scan_download_clients(db: Session) -> list[DownloadItem]:
    """Return completed items from every enabled download client."""
    items: list[DownloadItem] = []
    download_dir = str(settings_service.get_effective_settings(db).download_dir)
    for client in get_enabled_clients(db):
        try:
            completed = _with_client(
                client, lambda impl, c=client: impl.completed_items(category=c.category or None)
            )
        except DownloadClientError as exc:
            logger.warning("Download client %s failed: %s", client.name, exc)
            continue
        for item in completed:
            item.file_path = to_local_path(item.file_path, client.remote_path, download_dir)
            items.append(item)
    return items


def _client_key(client: DownloadClient) -> tuple:
    """Identify a connection; editing the client's settings starts a new one."""
    return (
        client.id,
        client.type,
        client.host,
        client.port,
        client.base_url,
        client.username,
        client.password,
        client.api_key,
    )


def _with_client[T](client: DownloadClient, action: Callable[[DownloadClientBase], T]) -> T:
    """Run ``action`` on a reused connection; see ``QUEUE_RETRY_SECONDS``."""
    key = _client_key(client)
    failure = _queue_failures.get(key)
    if failure and time.monotonic() - failure[0] < QUEUE_RETRY_SECONDS:
        raise DownloadClientError(failure[1])

    try:
        impl = _queue_clients.get(key) or build_client(client)
        result = action(impl)
    except (DownloadClientError, httpx.InvalidURL) as exc:
        _queue_clients.pop(key, None)
        _queue_failures[key] = (time.monotonic(), str(exc))
        raise DownloadClientError(str(exc)) from exc

    _queue_clients[key] = impl
    _queue_failures.pop(key, None)
    return result


def finish_selections(db: Session) -> dict | None:
    """Pick the track for held downloads whose file list has now arrived."""
    pending = db.query(Release).filter(Release.download_status == "selecting").all()
    if not pending:
        return None

    selected = 0
    for release in pending:
        selection = track_selection(release)
        item_id = release.download_id
        if selection is None or not item_id:
            continue
        for client in get_enabled_clients(db):
            # Only torrent clients hold downloads.
            if client.type != "qbittorrent":
                continue
            try:
                selected_id, impl = _with_client(
                    client,
                    lambda impl, i=item_id, s=selection: (impl.select_track(i, s), impl),
                )
            except DownloadClientError as exc:
                logger.warning("Could not pick the track for %s: %s", release.title, exc)
                continue
            if selected_id:
                release.download_id = selected_id
                release.download_status = "queued"
                _save_album_torrent(db, impl, release, selection)
                db.commit()
                selected += 1
                break
    # Stay quiet while nothing changes; this runs every few seconds.
    return {"selected": selected, "waiting": len(pending) - selected} if selected else None


def tracks_in_progress(db: Session) -> Callable[[Track], bool]:
    """Return a check for whether a track is already being downloaded."""
    live = list_downloads(db)
    in_client = {item["id"] for item in live["items"]}
    # When a client cannot be asked, assume its downloads are still running.
    unsure = bool(live["errors"])

    def check(track: Track) -> bool:
        return any(
            release.download_id
            and release.download_status not in GIVEN_UP
            and (release.download_id in in_client or (unsure and is_pending(release)))
            for release in track.releases
        )

    return check


def is_pending(release: Release) -> bool:
    return release.download_status in ("queued", "selecting")


def linked_releases(db: Session, item_id: str) -> list[Release]:
    return db.query(Release).filter(Release.download_id == item_id).order_by(Release.id).all()


def find_download(db: Session, client_id: int, item_id: str) -> tuple[DownloadClient, QueueItem]:
    """Look up a download Trackarr manages; other torrents are off limits."""
    client = next((c for c in get_enabled_clients(db) if c.id == client_id), None)
    if client is not None:
        items = _with_client(client, lambda impl: impl.queue_items(client.category or None))
        for item in items:
            if item.id == item_id:
                return client, item
    raise LookupError("This download is no longer in the client.")


def remove_download(
    db: Session, client_id: int, item_id: str, delete_files: bool, user_id: int | None = None
) -> None:
    """Remove a download from its client. The music library is not touched."""
    client, item = find_download(db, client_id, item_id)
    _with_client(client, lambda impl: impl.remove(item_id, delete_files))
    for release in linked_releases(db, item_id):
        if is_pending(release):
            release.download_status = "removed"
    db.add(
        History(event="remove", message=f"{item.name} removed from {client.name}", user_id=user_id)
    )
    db.commit()


def stop_seeding(db: Session) -> dict | None:
    """Stop finished downloads that have shared enough, per the seed ratio."""
    ratio = settings_service.get_effective_settings(db).seed_ratio
    if ratio <= 0:
        return None
    stopped = 0
    for item in list_downloads(db)["items"]:
        if not item["seeding"] or (item["ratio"] or 0) < ratio:
            continue
        client = next((c for c in get_enabled_clients(db) if c.id == item["client_id"]), None)
        if client is None:
            continue
        try:
            _with_client(client, lambda impl, i=item["id"]: impl.stop(i))
            stopped += 1
        except DownloadClientError as exc:
            logger.warning("Could not stop %s: %s", item["name"], exc)
    return {"stopped": stopped} if stopped else None


def list_downloads(db: Session) -> dict:
    """Return live progress for every client, linked to the tracks grabbed."""
    clients = get_enabled_clients(db)
    downloads: list[dict] = []
    errors: list[dict] = []
    for client in clients:
        try:
            items = _with_client(
                client, lambda impl, c=client: impl.queue_items(category=c.category or None)
            )
        except DownloadClientError as exc:
            errors.append({"client": client.name, "message": str(exc)})
            continue
        downloads.extend(
            {**asdict(item), "client": client.name, "client_id": client.id} for item in items
        )

    ids = [item["id"] for item in downloads if item["id"]]
    releases = (
        db.query(Release).filter(Release.download_id.in_(ids)).order_by(Release.id).all()
        if ids
        else []
    )
    by_download: dict[str, list[Release]] = {}
    for release in releases:
        by_download.setdefault(release.download_id, []).append(release)
    for item in downloads:
        linked = by_download.get(item["id"], [])
        # A song that was grabbed twice is still one song.
        item["tracks"] = list({release.track_id: release.track for release in linked}.values())
        if item["status"] == "paused" and any(
            release.download_status == "selecting" for release in linked
        ):
            item["status"] = "metadata"
        if (
            item["status"] == "completed"
            and linked
            and all(
                release.download_status == "imported" or release.track.status == "imported"
                for release in linked
            )
        ):
            item["status"] = "imported"

    return {"clients": len(clients), "items": downloads, "errors": errors}
