"""Indexer management, Torznab search orchestration and grabbing."""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

from sqlalchemy.orm import Session

from app.core.quality import is_wanted_release, parse_allowed
from app.core.text import contains_phrase
from app.db.models import History, Indexer, Release, Track, utcnow
from app.services import library
from app.services import settings as settings_service
from app.services.torznab import TorznabClient, TorznabError

logger = logging.getLogger(__name__)


def parse_categories(raw: str | None) -> list[int]:
    """Parse a comma-separated category string into ints."""
    if not raw:
        return []
    categories: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            categories.append(int(part))
    return categories


def test_indexer(indexer: Indexer) -> dict:
    client = TorznabClient(indexer.url, indexer.api_key)
    try:
        return client.caps()
    finally:
        client.close()


def test_indexer_config(data: dict) -> dict:
    """Test an unsaved indexer configuration supplied by the user."""
    return test_indexer(Indexer(**data))


def record_indexer_result(indexer: Indexer, error: str | None) -> None:
    """Record an indexer's last reachability result.

    ``error`` is ``None`` on success, which clears any previous failure. The
    caller owns the transaction so a search can persist health alongside its
    releases in one commit.
    """
    indexer.last_error = error
    indexer.last_checked_at = utcnow()


def _query_attempts(
    track: Track, studio_albums: list[str] | None = None
) -> list[tuple[str, str, str]]:
    """Build the text queries to try, most specific first.

    Album releases are preferred because a torrent for the album contains the
    requested track; individual track uploads and title-only matches are the
    fallbacks. A track saved from its single, a live recording or without an
    album would never find those torrents, so its studio albums are tried too.
    Each attempt is ``(query, kind, album)`` where kind is ``album``, ``track``
    or ``title``.
    """
    artist = track.artist.name.strip() if track.artist and track.artist.name else ""
    title = track.title.strip()
    album = track.album.title.strip() if track.album and track.album.title else ""
    attempts: list[tuple[str, str, str]] = []
    seen: set[str] = set()

    def add(query: str, kind: str, album: str = "") -> None:
        key = query.lower()
        if query and key not in seen:
            seen.add(key)
            attempts.append((query, kind, album))

    if artist and album and album.lower() != title.lower():
        add(f"{artist} {album}", "album", album)
    if artist:
        for name in studio_albums or []:
            add(f"{artist} {name}", "album", name)
    if artist and title:
        add(f"{artist} {title}", "track")
    if title:
        add(title, "title")
    return attempts


def _search_with_category_fallback(
    client: TorznabClient,
    query: str,
    categories: list[int],
) -> list[dict]:
    """Search one query, broadening to all categories when the filter is empty.

    Some indexers do not honour the audio category IDs (or use a different
    mapping), so a category-filtered search can return nothing even though the
    torrent exists. Retrying without ``cat`` mirrors Sonarr's tiered search
    fallbacks.
    """
    try:
        results = client.search(query, categories)
    except TorznabError as exc:
        # A disabled/rate-limited indexer will reject the broad retry too, so
        # don't hammer it. Only a category-specific rejection is worth retrying.
        if not categories or "429" in str(exc):
            raise
        # The category filter itself may be rejected; try the broad search.
        return client.search(query)
    if results:
        return results
    if categories:
        return client.search(query)
    return []


def _matches_track(
    title: str | None,
    track_title: str,
    artist: str,
    album: str,
    kind: str,
    require_artist: bool,
) -> bool:
    """Reject indexer noise such as "Creepy Nuts" for the track "Creep".

    Album attempts match on the album name (and require the artist, since album
    names are often generic). Track/title attempts match on the track title;
    the title-only fallback also requires the artist.
    """
    if not title:
        return False
    if kind == "album" and album:
        if not contains_phrase(title, album):
            return False
        if artist and not contains_phrase(title, artist):
            return False
        return True
    if not contains_phrase(title, track_title):
        return False
    if require_artist and artist and not contains_phrase(title, artist):
        return False
    return True


def _search_indexer(
    client: TorznabClient,
    attempts: list[tuple[str, str, str]],
    categories: list[int],
    track_title: str,
    artist: str,
    allowed: set[str],
) -> list[dict]:
    found: list[dict] = []
    for query, kind, album in attempts:
        require_artist = kind == "title"
        results = _search_with_category_fallback(client, query, categories)
        matched = [
            item
            for item in results
            if is_wanted_release(item, allowed)
            and _matches_track(
                item.get("title"),
                track_title,
                artist,
                album,
                kind,
                require_artist,
            )
        ]
        found.extend(matched)
        # Dead torrents are not worth stopping for; keep trying other queries.
        if any(item.get("seeders") is None or item["seeders"] > 0 for item in matched):
            break
    return found


def _query_indexer(
    url: str,
    api_key: str | None,
    attempts: list[tuple[str, str, str]],
    categories: list[int],
    track_title: str,
    artist: str,
    allowed: set[str],
) -> tuple[list[dict], str | None]:
    """Query one indexer off the request thread.

    Each worker owns its own Torznab client and does no database work, so the
    slow network calls run concurrently without touching the shared session.
    """
    try:
        client = TorznabClient(url, api_key)
        try:
            return (
                _search_indexer(
                    client, attempts, categories, track_title, artist, allowed
                ),
                None,
            )
        finally:
            client.close()
    except TorznabError as exc:
        logger.warning("Indexer search failed for %s: %s", attempts, exc)
        return [], str(exc)


def search_track(db: Session, track: Track) -> tuple[list[Release], list[str]]:
    """Search every enabled indexer for a track and store the results.

    Returns the stored releases (best first) and a list of per-indexer errors.
    Existing releases are refreshed rather than skipped, so re-running a search
    always returns the current results instead of an empty list. Indexers are
    queried concurrently (as Sonarr does) so a slow feed does not serialise the
    whole search.
    """
    attempts = _query_attempts(track, library.studio_albums(track))
    track_title = track.title
    artist = track.artist.name if track.artist else ""
    indexers = db.query(Indexer).filter(Indexer.enabled.is_(True)).order_by(Indexer.name).all()
    settings = settings_service.get_effective_settings(db)
    categories = parse_categories(settings.categories)
    allowed = parse_allowed(settings.allowed_qualities)

    outcomes: list[tuple[Indexer, list[dict], str | None]] = []
    if indexers:
        with ThreadPoolExecutor(max_workers=min(8, len(indexers))) as pool:
            futures = {
                pool.submit(
                    _query_indexer,
                    indexer.url,
                    indexer.api_key,
                    attempts,
                    categories,
                    track_title,
                    artist,
                    allowed,
                ): indexer
                for indexer in indexers
            }
            for future in as_completed(futures):
                indexer = futures[future]
                results, error = future.result()
                outcomes.append((indexer, results, error))

    errors: list[str] = []
    by_id: dict[int, Release] = {}
    for indexer, results, error in outcomes:
        record_indexer_result(indexer, error)
        if error:
            errors.append(f"{indexer.name}: {error}")
            continue
        for item in results:
            release = save_search_result(db, track, indexer, item)
            if release.id is not None:
                # The same torrent can come back from several indexers; return
                # each stored release once.
                by_id[release.id] = release

    track.last_searched_at = utcnow()
    db.commit()

    releases = sorted(
        by_id.values(),
        key=lambda release: (-(release.seeders or 0), release.size or 0),
    )
    return releases, errors


def _find_release(
    db: Session, track: Track, indexer: Indexer, item: dict
) -> Release | None:
    query = db.query(Release).filter(Release.track_id == track.id)
    info_hash = item.get("info_hash")
    guid = item.get("guid")
    if info_hash:
        query = query.filter(Release.info_hash == info_hash)
    elif guid:
        query = query.filter(Release.guid == guid)
    else:
        query = query.filter(
            Release.title == item.get("title"), Release.indexer_id == indexer.id
        )
    return query.first()


def _apply_item(release: Release, item: dict) -> None:
    """Copy fresh Torznab fields onto a release, keeping previous values.

    The same torrent can be reported by several indexers with different stats.
    Keep the first title/download link (they describe the same torrent) and the
    highest seeder/leecher counts, so a later indexer with worse stats cannot
    downgrade a result.
    """
    release.title = release.title or item.get("title") or "Unknown"
    release.guid = release.guid or item.get("guid")
    release.info_hash = release.info_hash or item.get("info_hash")
    release.download_url = release.download_url or item.get("download_url")
    release.quality = item.get("quality") or release.quality
    release.published_at = release.published_at or item.get("published_at")
    if release.size is None and item.get("size") is not None:
        release.size = item["size"]
    if item.get("seeders") is not None:
        release.seeders = max(release.seeders or 0, item["seeders"])
    if item.get("leechers") is not None:
        release.leechers = max(release.leechers or 0, item["leechers"])


def save_search_result(
    db: Session, track: Track, indexer: Indexer, item: dict
) -> Release:
    """Store a search hit, or refresh it when it already exists.

    Search results must always be returned to the caller — unlike RSS sync, a
    duplicate is not a reason to hide the release from the user.
    """
    release = _find_release(db, track, indexer, item)
    if release is None:
        release = Release(track_id=track.id, indexer_id=indexer.id)
        db.add(release)
    _apply_item(release, item)
    db.flush()
    return release


def store_release(
    db: Session, track: Track, indexer: Indexer, item: dict
) -> Release | None:
    """Store a release seen during RSS sync; ``None`` when already known."""
    if _find_release(db, track, indexer, item) is not None:
        return None

    release = Release(
        track_id=track.id,
        indexer_id=indexer.id,
        title=item.get("title") or "Unknown",
        guid=item.get("guid"),
        info_hash=item.get("info_hash"),
        size=item.get("size"),
        seeders=item.get("seeders"),
        leechers=item.get("leechers"),
        download_url=item.get("download_url"),
        quality=item.get("quality"),
        published_at=item.get("published_at"),
    )
    db.add(release)
    db.flush()
    return release


def grab_release(db: Session, track: Track, release_id: int) -> Release:
    """Mark a release as grabbed and record it in history."""
    release = (
        db.query(Release)
        .filter(Release.id == release_id, Release.track_id == track.id)
        .first()
    )
    if release is None:
        raise LookupError("Release not found for this track")

    release.grabbed = True
    db.add(History(track_id=track.id, event="grab", message=release.title))
    db.commit()
    db.refresh(release)
    return release


def list_indexers(db: Session) -> list[Indexer]:
    return db.query(Indexer).order_by(Indexer.name).all()


def get_indexer(db: Session, indexer_id: int) -> Indexer | None:
    return db.get(Indexer, indexer_id)


def create_indexer(db: Session, data: dict) -> Indexer:
    indexer = Indexer(**data)
    db.add(indexer)
    db.commit()
    db.refresh(indexer)
    return indexer


def update_indexer(db: Session, indexer: Indexer, data: dict) -> Indexer:
    # ``data`` only contains fields the caller actually sent, so None clears a
    # field (e.g. api_key) rather than being ignored.
    for key, value in data.items():
        setattr(indexer, key, value)
    db.commit()
    db.refresh(indexer)
    return indexer


def delete_indexer(db: Session, indexer: Indexer) -> None:
    db.delete(indexer)
    db.commit()
