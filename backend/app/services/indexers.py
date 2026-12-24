"""Indexer management, Torznab search orchestration and grabbing."""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.quality import is_wanted_release, parse_allowed
from app.core.text import contains_phrase
from app.db.models import History, Indexer, Release, Track, utcnow
from app.services import library
from app.services import settings as settings_service
from app.services.torznab import TorznabClient, TorznabError

logger = logging.getLogger(__name__)

# Fields a release copies from an indexer's answer, next to its title.
_ITEM_FIELDS = (
    "guid",
    "info_hash",
    "size",
    "seeders",
    "leechers",
    "download_url",
    "quality",
    "published_at",
)


@dataclass(frozen=True)
class SearchTerms:
    """Everything a worker thread needs to search one indexer for a track."""

    title: str
    artist: str
    attempts: list[tuple[str, str, str]]
    categories: list[int]
    allowed: set[str]


def parse_categories(raw: str | None) -> list[int]:
    """Parse a comma-separated category string into ints."""
    if not raw:
        return []
    return [int(part) for part in raw.split(",") if part.strip().isdigit()]


def test_indexer(indexer: Indexer) -> dict:
    client = TorznabClient(indexer.url, indexer.api_key)
    try:
        return client.caps()
    finally:
        client.close()


def test_indexer_config(data: dict) -> dict:
    """Test an unsaved indexer configuration supplied by the user."""
    return test_indexer(Indexer(**data))


def _test_one(url: str, api_key: str | None) -> str | None:
    """Test one indexer off the request thread; returns an error or ``None``."""
    client = TorznabClient(url, api_key)
    try:
        client.caps()
        return None
    except TorznabError as exc:
        return str(exc)
    finally:
        client.close()


def test_all_indexers(db: Session) -> dict:
    """Test every enabled indexer concurrently and record the results."""
    indexers = db.query(Indexer).filter(Indexer.enabled.is_(True)).order_by(Indexer.name).all()
    results: list[dict] = []
    if indexers:
        with ThreadPoolExecutor(max_workers=min(8, len(indexers))) as pool:
            futures = {
                pool.submit(_test_one, indexer.url, indexer.api_key): indexer
                for indexer in indexers
            }
            for future in as_completed(futures):
                indexer = futures[future]
                error = future.result()
                record_indexer_result(indexer, error)
                results.append(
                    {"id": indexer.id, "name": indexer.name, "ok": error is None, "error": error}
                )
    db.commit()
    ok = sum(1 for result in results if result["ok"])
    return {"results": results, "ok": ok, "failed": len(results) - ok}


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


def _matches_track(title: str | None, wanted: SearchTerms, kind: str, album: str) -> bool:
    """Reject indexer noise such as "Creepy Nuts" for the track "Creep".

    Album names and bare titles are often generic, so those attempts also need
    the artist in the release title.
    """
    if not title:
        return False
    phrase = album if kind == "album" else wanted.title
    if not contains_phrase(title, phrase):
        return False
    return kind == "track" or not wanted.artist or contains_phrase(title, wanted.artist)


def _search_indexer(client: TorznabClient, wanted: SearchTerms) -> list[dict]:
    """Try each query until one finds a release that can be downloaded."""
    found: list[dict] = []
    for query, kind, album in wanted.attempts:
        matched = [
            item
            for item in _search_with_category_fallback(client, query, wanted.categories)
            if is_wanted_release(item, wanted.allowed)
            and _matches_track(item.get("title"), wanted, kind, album)
        ]
        found.extend(matched)
        # Dead torrents are not worth stopping for; keep trying other queries.
        if any(item.get("seeders") is None or item["seeders"] > 0 for item in matched):
            break
    return found


def _query_indexer(
    url: str, api_key: str | None, wanted: SearchTerms
) -> tuple[list[dict], str | None]:
    """Query one indexer; returns its results and an error, if any.

    Runs on a worker thread, so it must not touch the database session.
    """
    client = TorznabClient(url, api_key)
    try:
        return _search_indexer(client, wanted), None
    except TorznabError as exc:
        logger.warning("Indexer search failed for %s: %s", wanted.title, exc)
        return [], str(exc)
    finally:
        client.close()


def search_track(db: Session, track: Track) -> tuple[list[Release], list[str]]:
    """Search every enabled indexer for a track and store the results.

    Returns the stored releases (best first) and a list of per-indexer errors.
    Existing releases are refreshed rather than skipped, so re-running a search
    always returns the current results instead of an empty list. Indexers are
    queried concurrently (as Sonarr does) so a slow feed does not serialise the
    whole search.
    """
    settings = settings_service.get_effective_settings(db)
    wanted = SearchTerms(
        title=track.title,
        artist=track.artist.name if track.artist else "",
        attempts=_query_attempts(track, library.studio_albums(track)),
        categories=parse_categories(settings.categories),
        allowed=parse_allowed(settings.allowed_qualities),
    )
    indexers = db.query(Indexer).filter(Indexer.enabled.is_(True)).order_by(Indexer.name).all()

    outcomes: list[tuple[Indexer, list[dict], str | None]] = []
    if indexers:
        with ThreadPoolExecutor(max_workers=min(8, len(indexers))) as pool:
            futures = {
                pool.submit(_query_indexer, indexer.url, indexer.api_key, wanted): indexer
                for indexer in indexers
            }
            for future in as_completed(futures):
                indexer = futures[future]
                results, error = future.result()
                outcomes.append((indexer, results, error))

    errors: list[str] = []
    # The same torrent can come back from several indexers; keep it once.
    seen: dict[int, Release] = {}
    for indexer, results, error in outcomes:
        record_indexer_result(indexer, error)
        if error:
            errors.append(f"{indexer.name}: {error}")
            continue
        for item in results:
            save_search_result(db, track, indexer, item, seen)

    track.last_searched_at = utcnow()
    db.commit()

    releases = sorted(
        seen.values(),
        key=lambda release: (-(release.seeders or 0), release.size or 0),
    )
    return releases, errors


def _find_release(db: Session, track: Track, indexer: Indexer, item: dict) -> Release | None:
    query = db.query(Release).filter(Release.track_id == track.id)
    info_hash = item.get("info_hash")
    guid = item.get("guid")
    if info_hash:
        query = query.filter(Release.info_hash == info_hash)
    elif guid:
        query = query.filter(Release.guid == guid)
    else:
        query = query.filter(Release.title == item.get("title"), Release.indexer_id == indexer.id)
    return query.first()


def _apply_item(release: Release, item: dict) -> None:
    """Copy what the indexer says now, keeping older values it leaves out.

    Seeders especially must be able to go down, or a dead torrent keeps looking
    alive.
    """
    release.title = item.get("title") or release.title or "Unknown"
    for field in _ITEM_FIELDS:
        value = item.get(field)
        if value is not None:
            setattr(release, field, value)


def _merge_item(release: Release, item: dict) -> None:
    """Add what another indexer reports about the same torrent in one search.

    Counts differ per indexer because each asks its own tracker, so the highest
    is closest to the truth.
    """
    for field in _ITEM_FIELDS:
        if getattr(release, field) is None:
            setattr(release, field, item.get(field))
    release.seeders = max(release.seeders or 0, item.get("seeders") or 0)
    release.leechers = max(release.leechers or 0, item.get("leechers") or 0)


def save_search_result(
    db: Session, track: Track, indexer: Indexer, item: dict, seen: dict[int, Release]
) -> None:
    """Store a search hit in the database and in ``seen``, the results so far.

    Unlike RSS sync, a known release is refreshed and returned again.
    """
    release = _find_release(db, track, indexer, item)
    if release is not None and release.id in seen:
        _merge_item(release, item)
        return
    if release is None:
        release = Release(track_id=track.id)
        db.add(release)
    # The download link belongs to the indexer that reported it.
    release.indexer_id = indexer.id
    _apply_item(release, item)
    db.flush()
    seen[release.id] = release


def store_release(db: Session, track: Track, indexer: Indexer, item: dict) -> Release | None:
    """Store a release seen during RSS sync; ``None`` when already known."""
    if _find_release(db, track, indexer, item) is not None:
        return None

    release = Release(track_id=track.id, indexer_id=indexer.id)
    _apply_item(release, item)
    db.add(release)
    db.flush()
    return release


def grab_release(db: Session, track: Track, release_id: int, user_id: int | None = None) -> Release:
    """Mark a release as grabbed and record it in history."""
    release = (
        db.query(Release).filter(Release.id == release_id, Release.track_id == track.id).first()
    )
    if release is None:
        raise LookupError("Release not found for this track")

    release.grabbed = True
    db.add(History(track_id=track.id, event="grab", message=release.title, user_id=user_id))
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


def remove_indexer(db: Session, indexer: Indexer) -> None:
    """Remove an indexer with its search results. The caller owns the transaction.

    Releases that were downloaded stay, because imports, the Downloads page and
    duplicate checks still need them.
    """
    db.query(Release).filter(
        Release.indexer_id == indexer.id, Release.download_id.is_(None)
    ).delete()
    db.delete(indexer)


def delete_indexer(db: Session, indexer: Indexer) -> None:
    remove_indexer(db, indexer)
    db.commit()
