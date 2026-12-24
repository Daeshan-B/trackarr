"""Library management: turn MusicBrainz data into artists, albums and tracks."""

import logging
from collections import Counter
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.text import contains_phrase, normalize
from app.db.models import Album, Artist, Track, utcnow
from app.services import settings as settings_service
from app.services.musicbrainz import (
    MusicBrainzClient,
    MusicBrainzError,
    artist_credit,
    track_position,
)

logger = logging.getLogger(__name__)

_mb_client: MusicBrainzClient | None = None


def get_musicbrainz_client() -> MusicBrainzClient:
    """Lazily construct a shared MusicBrainz client (test seam)."""
    global _mb_client
    if _mb_client is None:
        _mb_client = MusicBrainzClient()
    return _mb_client


def list_tracks(
    db: Session, status: str | None = None, artist_id: int | None = None
) -> list[Track]:
    query = db.query(Track).options(joinedload(Track.artist), joinedload(Track.album))
    if status:
        query = query.filter(Track.status == status)
    if artist_id:
        query = query.filter(Track.artist_id == artist_id)
    return query.order_by(Track.added_at.desc()).all()


def get_track(db: Session, track_id: int) -> Track | None:
    return (
        db.query(Track)
        .options(joinedload(Track.artist), joinedload(Track.album))
        .filter(Track.id == track_id)
        .first()
    )


def list_artists(db: Session) -> list[Artist]:
    return db.query(Artist).order_by(Artist.name).all()


def list_albums(db: Session) -> list[Album]:
    """Every album across all artists, newest first."""
    return (
        db.query(Album)
        .options(
            selectinload(Album.artist),
            selectinload(Album.tracks),
            selectinload(Album.torrents),
        )
        .order_by(Album.year.desc(), Album.title)
        .all()
    )


def get_album(db: Session, album_id: int) -> Album | None:
    return (
        db.query(Album)
        .options(selectinload(Album.artist), selectinload(Album.tracks))
        .filter(Album.id == album_id)
        .first()
    )


def get_or_create_artist(
    db: Session, mbid: str | None, name: str, sort_name: str | None = None
) -> Artist:
    name = name or "Unknown Artist"
    if mbid:
        artist = db.query(Artist).filter(Artist.mbid == mbid).first()
        if artist is not None:
            return artist

    artist = db.query(Artist).filter(func.lower(Artist.name) == name.lower()).first()
    if artist is not None:
        if mbid and artist.mbid is None:
            artist.mbid = mbid
        return artist

    artist = Artist(mbid=mbid, name=name, sort_name=sort_name or name)
    db.add(artist)
    db.flush()
    return artist


def get_or_create_album(db: Session, release: dict[str, Any], artist: Artist) -> Album:
    mbid = release.get("id")
    title = release.get("title") or "Unknown Album"

    if mbid:
        album = db.query(Album).filter(Album.mbid == mbid).first()
        if album is not None:
            return album

    album = (
        db.query(Album)
        .filter(Album.artist_id == artist.id, func.lower(Album.title) == title.lower())
        .first()
    )
    if album is not None:
        if mbid and album.mbid is None:
            album.mbid = mbid
        return album

    release_group = release.get("release-group") or {}
    date = release.get("date")
    year = int(date[:4]) if date and len(date) >= 4 and date[:4].isdigit() else None

    album = Album(
        mbid=mbid,
        artist_id=artist.id,
        title=title,
        album_type=release_group.get("primary-type") or "Album",
        year=year,
        metadata_json={
            "country": release.get("country"),
            "barcode": release.get("barcode"),
            "status": release.get("status"),
        },
    )
    db.add(album)
    db.flush()
    return album


def add_track_from_recording(
    db: Session, recording_mbid: str, release_mbid: str | None = None
) -> tuple[Track, bool]:
    """Create (or return) a wanted track from a MusicBrainz recording.

    Returns the track and whether it was newly created.
    """
    existing = db.query(Track).filter(Track.mbid == recording_mbid).first()
    if existing is not None:
        logger.info("Track %s already in library", recording_mbid)
        return existing, False

    client = get_musicbrainz_client()
    recording = client.get_recording(recording_mbid)

    display_artist, credits = artist_credit(recording)
    primary = (
        credits[0]
        if credits
        else {
            "mbid": None,
            "name": display_artist or "Unknown Artist",
            "sort_name": None,
        }
    )
    artist = get_or_create_artist(
        db, primary.get("mbid"), primary.get("name"), primary.get("sort_name")
    )

    album: Album | None = None
    release: dict[str, Any] | None = None
    track_number: int | None = None
    disc_number: int | None = None

    if release_mbid:
        release = client.get_release(release_mbid)
        album = get_or_create_album(db, release, artist)
        track_number, disc_number = track_position(release, recording_mbid)

    isrcs = recording.get("isrcs") or []
    track = Track(
        mbid=recording_mbid,
        artist_id=artist.id,
        album_id=album.id if album else None,
        title=recording.get("title") or "Unknown Title",
        track_number=track_number,
        disc_number=disc_number,
        isrc=isrcs[0] if isrcs else None,
        status="wanted",
        metadata_json={
            "display_artist": display_artist,
            "length_ms": recording.get("length"),
            "release_mbid": release_mbid,
            "release_title": (release or {}).get("title"),
        },
    )
    track.artist = artist
    track.album = album
    db.add(track)
    db.flush()
    settings = settings_service.get_effective_settings(db)
    if settings.create_folders:
        from app.services import importer

        importer.ensure_folders(track, settings)
    db.commit()
    logger.info("Added track %s - %s", display_artist, track.title)
    return track, True


def find_studio_albums(artist: str, title: str, limit: int = 2) -> list[str]:
    """Names of the artist's own studio albums containing a song, best first.

    Live albums, compilations and other artists' releases are ignored. The
    album with the most editions wins, which puts the original ahead of oddities.
    """
    editions: Counter[str] = Counter()
    names: dict[str, str] = {}
    for recording in get_musicbrainz_client().search_album_recordings(artist, title):
        for release in recording.get("releases") or []:
            group = release.get("release-group") or {}
            if (
                release.get("status") != "Official"
                or group.get("primary-type") != "Album"
                or group.get("secondary-types")
            ):
                continue
            credits = [credit.get("name") for credit in release.get("artist-credit") or []]
            if credits and normalize(artist) not in map(normalize, credits):
                continue
            name = release.get("title") or ""
            key = normalize(name)
            if key:
                editions[key] += 1
                names.setdefault(key, name)

    albums: list[str] = []
    for key, _ in editions.most_common():
        # "OK Computer" already finds "OK Computer OKNOTOK 1997 2017".
        if not any(contains_phrase(key, album) for album in albums):
            albums.append(names[key])
    return albums[:limit]


def studio_albums(track: Track) -> list[str]:
    """Studio albums for a track, remembered on the track once found.

    The caller owns the transaction. Nothing found is not remembered: a new
    single's album may simply not be out yet.
    """
    metadata = track.metadata_json or {}
    if metadata.get("studio_albums"):
        return metadata["studio_albums"]
    if not track.artist:
        return []
    try:
        albums = find_studio_albums(track.artist.name, track.title)
    except MusicBrainzError as exc:
        logger.warning("Could not look up the album for %s: %s", track.title, exc)
        return []
    if albums:
        track.metadata_json = {**metadata, "studio_albums": albums}
    return albums


def _find_release(client: MusicBrainzClient, album: Album) -> dict[str, Any] | None:
    """Find the MusicBrainz release of an album that was created from a torrent."""
    if album.artist is None:
        return None
    matches = [
        release
        for release in client.search_releases(album.artist.name, album.title)
        if normalize(release.get("title") or "") == normalize(album.title)
    ]
    # The first edition carries the year people know the album by.
    return min(matches, key=lambda release: release.get("date") or "9999", default=None)


def update_album(db: Session, client: MusicBrainzClient, album: Album) -> bool:
    """Refresh one album from MusicBrainz; ``False`` when it is not there."""
    release = client.get_release(album.mbid) if album.mbid else _find_release(client, album)
    album.updated_at = utcnow()
    if release is None:
        return False

    mbid = release.get("id")
    # The id also provides the cover art. It must stay unique.
    if not album.mbid and mbid and not db.query(Album).filter(Album.mbid == mbid).first():
        album.mbid = mbid
    release_group = release.get("release-group") or {}
    date = release.get("date")
    album.title = release.get("title") or album.title
    album.album_type = release_group.get("primary-type") or album.album_type
    if date and len(date) >= 4 and date[:4].isdigit():
        album.year = int(date[:4])
    return True


def complete_album(db: Session, album: Album) -> None:
    """Fill in an album created from a torrent, which only has a title.

    Done before its first import so the year is part of the folder name from the
    start. Best effort: the scheduled refresh tries again.
    """
    if album.mbid or album.year:
        return
    try:
        update_album(db, get_musicbrainz_client(), album)
    except MusicBrainzError as exc:
        logger.warning("Could not look up %s: %s", album.title, exc)
    db.commit()
