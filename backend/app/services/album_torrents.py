"""Album torrents kept after a grab, so their other songs can be requested."""

import logging

from sqlalchemy.orm import Session

from app.core.text import contains_phrase, normalize
from app.core.track_files import is_audio_file, parse_song
from app.db.models import Album, AlbumTorrent, History, Indexer, Release, Track, utcnow
from app.services import library
from app.services.download_clients import DownloadClientBase, TrackSelection
from app.services.download_clients.base import match_track_file

logger = logging.getLogger(__name__)


class SongRequestError(Exception):
    """Raised when songs cannot be requested from a saved torrent."""


def _album_for(db: Session, release: Release, torrent_name: str) -> Album:
    """Find the album a torrent holds, which may not be the track's own.

    A track saved from its single, for example, usually comes from a torrent of
    the full album.
    """
    track = release.track
    title = f"{release.title} {torrent_name}"
    if track.album is not None and contains_phrase(title, track.album.title):
        return track.album
    for name in library.studio_albums(track):
        if contains_phrase(title, name):
            return library.get_or_create_album(db, {"title": name}, track.artist)
    return track.album or library.get_or_create_album(
        db, {"title": torrent_name or release.title}, track.artist
    )


def file_under_album(db: Session, saved: AlbumTorrent, track: Track, file_name: str) -> bool:
    """File a track under the album its torrent holds instead of, say, its single.

    Otherwise one song shows up as two albums. Returns whether anything changed.
    """
    album = saved.album
    if track.album is album:
        return False
    previous = track.album
    song = parse_song(file_name, album.artist.name, album.title)
    track.album = album
    track.track_number = song["track_number"]
    track.disc_number = song["disc_number"]
    db.flush()
    if previous is not None:
        db.refresh(previous)
        if not previous.tracks and not previous.torrents:
            db.delete(previous)
            db.flush()
    return True


def save(
    db: Session, impl: DownloadClientBase, release: Release, selection: TrackSelection
) -> AlbumTorrent | None:
    """Remember a grabbed torrent. The caller owns the transaction."""
    details = impl.torrent_details(release.download_id or "")
    if details is None or release.track is None:
        return None

    audio = [item for item in details.files if is_audio_file(item["name"])]
    track = release.track
    # Remembering the exact file keeps songs from the same torrent apart.
    file_name = match_track_file([(item["name"], item["name"]) for item in audio], selection)
    if file_name:
        track.metadata_json = {
            **(track.metadata_json or {}),
            "torrent_file": {"hash": release.download_id, "name": file_name},
        }
    if len(audio) < 2:
        return None

    saved = db.query(AlbumTorrent).filter(AlbumTorrent.info_hash == release.download_id).first()
    if saved is None:
        saved = AlbumTorrent(
            info_hash=release.download_id,
            album=_album_for(db, release, details.name),
            title=release.title,
        )
        db.add(saved)
    saved.indexer_id = release.indexer_id
    saved.magnet = details.magnet
    saved.files = audio
    db.flush()
    if file_name:
        file_under_album(db, saved, track, file_name)
    return saved


def _tracks_by_file(db: Session, saved: AlbumTorrent) -> dict[str, Track]:
    """Library tracks that belong to a torrent's files, keyed by file name."""
    linked: dict[str, Track] = {}
    tracks = db.query(Track).filter(Track.artist_id == saved.album.artist_id).all()
    for track in tracks:
        source = (track.metadata_json or {}).get("torrent_file") or {}
        if source.get("hash") == saved.info_hash:
            linked[source["name"]] = track

    taken = {track.id for track in linked.values()}
    by_title = {
        normalize(track.title): track for track in saved.album.tracks if track.id not in taken
    }
    for item in saved.files:
        if item["name"] not in linked:
            song = parse_song(item["name"], saved.album.artist.name, saved.album.title)
            track = by_title.get(normalize(song["title"]))
            if track is not None:
                linked[item["name"]] = track
    return linked


def _is_requested(track: Track | None, saved: AlbumTorrent) -> bool:
    return track is not None and any(
        release.download_id == saved.info_hash for release in track.releases
    )


def describe(db: Session, album: Album) -> list[dict]:
    """List an album's saved torrents with the state of every song."""
    result = []
    for saved in album.torrents:
        tracks = _tracks_by_file(db, saved)
        songs = []
        for item in saved.files:
            track = tracks.get(item["name"])
            if track is not None and track.status == "imported":
                status = "imported"
            elif _is_requested(track, saved):
                status = "requested"
            else:
                status = "available"
            song = parse_song(item["name"], album.artist.name, album.title)
            songs.append(
                {
                    **song,
                    "title": track.title if track else song["title"],
                    "file": item["name"],
                    "size": item["size"],
                    "status": status,
                }
            )
        songs.sort(key=lambda song: (song["disc_number"] or 0, song["track_number"] or 0))
        result.append({"id": saved.id, "title": saved.title, "songs": songs})
    return result


def request_songs(
    db: Session, saved: AlbumTorrent, files: list[str], user_id: int | None = None
) -> dict:
    """Add songs from a saved torrent to the library and start downloading them."""
    from app.services import downloads

    known = {item["name"] for item in saved.files}
    unknown = [name for name in files if name not in known]
    if unknown:
        raise SongRequestError(f"Not in this torrent: {unknown[0]}")

    indexer = db.get(Indexer, saved.indexer_id) if saved.indexer_id else None
    indexer = indexer or db.query(Indexer).order_by(Indexer.id).first()
    if indexer is None:
        raise SongRequestError("Add an indexer before requesting songs.")

    album = saved.album
    tracks = _tracks_by_file(db, saved)
    requested = 0
    for name in files:
        track = tracks.get(name)
        if track is not None and (track.status == "imported" or _is_requested(track, saved)):
            continue
        if track is None:
            song = parse_song(name, album.artist.name, album.title)
            track = Track(artist_id=album.artist_id, album_id=album.id, status="wanted", **song)
            db.add(track)
        track.metadata_json = {
            **(track.metadata_json or {}),
            "torrent_file": {"hash": saved.info_hash, "name": name},
        }
        # It is already on its way, so the scheduled search can leave it alone.
        track.last_searched_at = utcnow()
        release = Release(
            track=track,
            indexer_id=indexer.id,
            title=saved.title,
            info_hash=saved.info_hash,
            download_url=saved.magnet,
            grabbed=True,
        )
        db.add(release)
        db.flush()

        outcome = downloads.send_release(db, release, user_id)
        if outcome == "no_client" or outcome.startswith("error:"):
            db.rollback()
            detail = (
                "No download client is enabled."
                if outcome == "no_client"
                else outcome.removeprefix("error:").strip()
            )
            raise SongRequestError(detail)
        db.add(
            History(
                track_id=track.id,
                event="grab",
                message=f"{track.title} ({saved.title})",
                user_id=user_id,
            )
        )
        db.commit()
        requested += 1

    if requested:
        # If the torrent had to be added again, songs still waiting from before
        # were left out. Selecting them again is harmless when it was not.
        db.query(Release).filter(
            Release.download_id == saved.info_hash, Release.download_status == "queued"
        ).update({"download_status": "selecting"})
        db.commit()
    return {"requested": requested}
