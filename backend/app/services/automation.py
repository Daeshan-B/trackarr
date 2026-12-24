"""Background automation: RSS sync, wanted search/auto-grab, metadata refresh."""

import logging
from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.quality import is_better_quality, is_wanted_release, parse_allowed, track_quality
from app.core.release_filters import detect_country, detect_language, detect_release_type
from app.core.text import contains_phrase, normalize
from app.db.models import Album, History, Indexer, Release, Track, utcnow
from app.services import downloads, indexers
from app.services import settings as settings_service
from app.services.musicbrainz import MusicBrainzError, parse_countries
from app.services.torznab import TorznabClient, TorznabError

logger = logging.getLogger(__name__)


def match_release_to_track(title: str, tracks: list[Track]) -> Track | None:
    """Match an indexer release title to a wanted track."""
    if not normalize(title):
        return None
    for track in tracks:
        if not contains_phrase(title, track.title):
            continue
        artist = track.artist.name if track.artist else ""
        if artist and not contains_phrase(title, artist):
            continue
        return track
    return None


def sync_rss(db: Session) -> dict:
    """Check every enabled indexer's feed for releases matching wanted tracks."""
    stats = {"items": 0, "stored": 0, "grabbed": 0, "errors": []}
    indexers_list = db.query(Indexer).filter(Indexer.enabled.is_(True)).order_by(Indexer.name).all()
    settings = settings_service.get_effective_settings(db)
    tracks = db.query(Track).filter(Track.status == "wanted").all()
    if settings.upgrade_quality:
        tracks += db.query(Track).filter(Track.status == "imported").all()
    categories = indexers.parse_categories(settings.categories)
    allowed = parse_allowed(settings.allowed_qualities)
    new_releases: dict[Track, list[Release]] = {}

    for indexer in indexers_list:
        try:
            client = TorznabClient(indexer.url, indexer.api_key)
            try:
                results = client.rss(categories)
            finally:
                client.close()
        except TorznabError as exc:
            stats["errors"].append(f"{indexer.name}: {exc}")
            continue

        for item in results:
            stats["items"] += 1
            if not is_wanted_release(item, allowed):
                continue
            track = match_release_to_track(item.get("title") or "", tracks)
            if track is None:
                continue
            release = indexers.store_release(db, track, indexer, item)
            if release is not None:
                stats["stored"] += 1
                new_releases.setdefault(track, []).append(release)

    db.commit()
    if settings.auto_grab and new_releases:
        in_progress = downloads.tracks_in_progress(db)
        for track, releases in new_releases.items():
            if in_progress(track):
                continue
            candidates = releases
            if track.status == "imported":
                current = track_quality(track.file_format, track.bitrate)
                candidates = [r for r in releases if is_better_quality(r.quality, current)]
            if not candidates:
                continue
            try:
                chosen, _ = grab_best_release(db, track, candidates, settings)
                stats["grabbed"] += chosen is not None and chosen.grabbed
            except Exception as exc:
                db.rollback()
                stats["errors"].append(f"{track.title}: grab failed: {exc}")
    return stats


def choose_release(releases: list[Release], settings) -> Release | None:
    """Pick the best release using every preference we have.

    Order of preference: minimum seeders, preferred language, single releases
    over EPs/albums, preferred format, then most seeders and smallest size.
    A filter is only applied when it leaves at least one candidate, so an
    unusual release can still be grabbed instead of returning nothing.
    """
    candidates = [
        r
        for r in releases
        # Usenet releases have no seeders to count.
        if (r.seeders is None or r.seeders >= settings.min_seeders)
        and r.download_status not in downloads.GIVEN_UP
    ]
    if not candidates:
        return None

    language = (settings.preferred_language or "any").lower()
    if language not in ("", "any"):
        matches = [r for r in candidates if detect_language(r.title or "") == language]
        if matches:
            candidates = matches

    countries = parse_countries(settings.preferred_countries)
    if countries:
        matches = [r for r in candidates if detect_country(r.title or "") in countries]
        if matches:
            candidates = matches

    singles = [r for r in candidates if detect_release_type(r.title or "") not in ("ep", "album")]
    if singles:
        candidates = singles

    preferred = (settings.preferred_format or "any").lower()
    if preferred not in ("", "any"):
        matches = [r for r in candidates if r.quality and preferred in r.quality.lower()]
        if matches:
            candidates = matches

    candidates.sort(key=lambda r: (-(r.seeders or 0), r.size or 0))
    return candidates[0]


def grab_best_release(
    db: Session, track: Track, releases: list[Release], settings, user_id: int | None = None
) -> tuple[Release | None, str]:
    """Choose the best release, grab it and send it to the download client.

    Returns ``(release, message)``. ``release`` is ``None`` when no candidate
    met the preferences.
    """
    chosen = choose_release(releases, settings)
    if chosen is None:
        return None, "No release met the minimum seeders and preferences."

    indexers.grab_release(db, track, chosen.id, user_id)
    message = downloads.describe_send(downloads.send_release(db, chosen, user_id))
    db.add(History(track_id=track.id, event="auto_grab", message=message, user_id=user_id))
    db.commit()
    return chosen, message


def search_and_grab(db: Session, track: Track, user_id: int | None = None) -> dict:
    """Search one track and immediately grab the best release.

    This is the "add and auto-search" path: it does not consult the wanted
    search interval or the global ``auto_grab`` setting, because the user
    explicitly asked for it while adding the track.
    """
    outcome = {"found": 0, "grabbed": 0, "errors": [], "release": None}
    settings = settings_service.get_effective_settings(db)
    try:
        releases, errors = indexers.search_track(db, track)
    except Exception as exc:
        db.rollback()
        logger.exception("Search failed for track %s", track.id)
        return {**outcome, "errors": [str(exc)], "message": f"Search failed: {exc}"}

    outcome.update(found=len(releases), errors=errors)
    if not releases:
        return {**outcome, "message": "No releases found for this track."}

    try:
        chosen, message = grab_best_release(db, track, releases, settings, user_id)
    except Exception as exc:
        db.rollback()
        logger.exception("Auto-grab failed for track %s", track.id)
        return {**outcome, "errors": [*errors, str(exc)], "message": f"Auto-grab failed: {exc}"}
    return {
        **outcome,
        "grabbed": int(chosen is not None and chosen.grabbed),
        "release": chosen,
        "message": message,
    }


def search_wanted(db: Session, force: bool = False) -> dict:
    """Search wanted tracks that are due, optionally auto-grabbing.

    Tracks that are already downloading are left alone.

    ``force`` ignores the wanted-search interval, which is what the manual
    "Search" button should do.
    """
    settings = settings_service.get_effective_settings(db)
    stats = {"searched": 0, "found": 0, "grabbed": 0, "downloading": 0, "errors": []}
    tracks = db.query(Track).filter(Track.status == "wanted").order_by(Track.added_at).all()
    if settings.upgrade_quality:
        tracks += db.query(Track).filter(Track.status == "imported").order_by(Track.added_at).all()
    in_progress = downloads.tracks_in_progress(db)
    now = utcnow()

    for track in tracks:
        if in_progress(track):
            stats["downloading"] += 1
            continue
        if not force and track.last_searched_at:
            age = now - track.last_searched_at
            if age < timedelta(hours=settings.wanted_search_interval_hours):
                continue

        try:
            releases, errors = indexers.search_track(db, track)
        except Exception as exc:
            db.rollback()
            stats["errors"].append(f"{track.title}: {exc}")
            continue

        stats["searched"] += 1
        stats["found"] += len(releases)
        stats["errors"].extend(errors)

        if settings.auto_grab and releases:
            candidates = releases
            if track.status == "imported":
                # Only a genuinely better quality is worth downloading again.
                current = track_quality(track.file_format, track.bitrate)
                candidates = [r for r in releases if is_better_quality(r.quality, current)]
            if candidates:
                try:
                    chosen, _ = grab_best_release(db, track, candidates, settings)
                    stats["grabbed"] += chosen is not None and chosen.grabbed
                except Exception as exc:
                    db.rollback()
                    stats["errors"].append(f"{track.title}: grab failed: {exc}")

    return stats


def refresh_metadata(db: Session, limit: int | None = 20) -> dict:
    """Refresh album metadata (title, type, year) from MusicBrainz.

    The scheduled run takes the ``limit`` albums refreshed longest ago, so every
    album gets its turn; ``None`` refreshes them all.
    """
    stats = {"albums": 0, "not_found": 0, "errors": []}
    albums = db.query(Album).order_by(Album.updated_at, Album.id).limit(limit).all()
    if not albums:
        return stats

    # Reuse the shared client so scheduled refreshes honour the same rate limit
    # as interactive requests.
    from app.services.library import get_musicbrainz_client, update_album

    client = get_musicbrainz_client()
    for album in albums:
        try:
            found = update_album(db, client, album)
        except MusicBrainzError as exc:
            stats["errors"].append(f"{album.title}: {exc}")
            continue
        stats["albums" if found else "not_found"] += 1
        # MusicBrainz is slow; do not hold a write lock between requests.
        db.commit()

    return stats
