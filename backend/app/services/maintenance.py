"""Library clean-up: tidy metadata and remove entries that never downloaded."""

import logging
import shutil
import time
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.db.models import Album, AlbumTorrent, Artist, Track
from app.services import album_torrents, automation, downloads, importer
from app.services import settings as settings_service

logger = logging.getLogger(__name__)


class DeleteError(Exception):
    """Raised when music files cannot be deleted."""


def _delete_files(db: Session, tracks: list[Track]) -> None:
    settings = settings_service.get_effective_settings(db)
    base = Path(settings.library_dir)
    root = base.resolve()
    recycle = Path(settings.recycle_bin) if settings.recycle_bin.strip() else None
    ids = [track.id for track in tracks]
    files: list[Path] = []
    for track in tracks:
        if not track.file_path:
            continue
        path = Path(track.file_path)
        if root not in path.resolve().parents:
            raise DeleteError(f"Nothing was deleted: {path} is outside the music folder.")
        shared = (
            db.query(Track).filter(Track.file_path == track.file_path, Track.id.not_in(ids)).first()
        )
        if shared is None:
            files.append(path)

    for path in files:
        try:
            if recycle is not None:
                # Keep the file, stamped with the time, so it can be recovered.
                recycle.mkdir(parents=True, exist_ok=True)
                target = recycle / f"{datetime.now():%Y%m%d-%H%M%S}-{path.name}"
                shutil.move(str(path), str(target))
            else:
                path.unlink(missing_ok=True)
        except OSError as exc:
            raise DeleteError(f"Could not delete {path}: {exc.strerror or exc}") from exc
        try:
            importer.remove_empty_folders(path, base)
        except OSError as exc:
            logger.warning("Could not remove the empty folder of %s: %s", path, exc)


def delete_track(db: Session, track: Track) -> None:
    """Delete a track and its music file. Downloads in the client are kept."""
    _delete_files(db, [track])
    logger.info("Deleted track %s", track.title)
    db.delete(track)
    db.commit()


def delete_album(db: Session, album: Album) -> None:
    """Delete an album with its tracks and their music files."""
    _delete_files(db, album.tracks)
    logger.info("Deleted album %s", album.title)
    db.delete(album)
    db.commit()


def merge_albums(db: Session) -> dict:
    """Move songs filed under a single into the album they were downloaded from."""
    settings = settings_service.get_effective_settings(db)
    saved_by_hash = {saved.info_hash: saved for saved in db.query(AlbumTorrent).all()}
    merged = 0
    errors: list[str] = []
    for track in db.query(Track).order_by(Track.id).all():
        source = (track.metadata_json or {}).get("torrent_file") or {}
        saved = saved_by_hash.get(source.get("hash"))
        if saved is None:
            continue
        title = track.title
        try:
            if not album_torrents.file_under_album(db, saved, track, source["name"]):
                continue
            if track.file_path:
                importer.relocate_file(track, settings)
            db.commit()
            merged += 1
        except OSError as exc:
            db.rollback()
            errors.append(f"{title}: {exc}")
    return {"merged": merged, "errors": errors}


def purge_recycle_bin(db: Session) -> dict | None:
    """Delete recycle-bin files older than the configured number of days."""
    settings = settings_service.get_effective_settings(db)
    days = settings.recycle_bin_days
    recycle = settings.recycle_bin.strip()
    if days <= 0 or not recycle:
        return None
    folder = Path(recycle)
    if not folder.is_dir():
        return None
    cutoff = time.time() - days * 86400
    purged = 0
    for path in folder.iterdir():
        if path.is_file() and path.stat().st_mtime < cutoff:
            path.unlink(missing_ok=True)
            purged += 1
    return {"purged": purged} if purged else None


def move_files(db: Session) -> dict:
    """Move imported files to where their current root folder says they belong.

    Run this after changing the root folder (or an artist's) so existing songs
    follow. Files already in the right place are left alone.
    """
    settings = settings_service.get_effective_settings(db)
    moved = 0
    errors: list[str] = []
    for track in db.query(Track).filter(Track.file_path.isnot(None)).order_by(Track.id).all():
        before = track.file_path
        try:
            importer.relocate_file(track, settings)
            if track.file_path != before:
                moved += 1
            db.commit()
        except OSError as exc:
            db.rollback()
            errors.append(f"{track.title}: {exc}")
    return {"moved": moved, "errors": errors}


def clean_metadata(db: Session) -> dict:
    """Refresh every album from MusicBrainz, then merge songs into their albums."""
    stats = automation.refresh_metadata(db, limit=None)
    result = merge_albums(db)
    return {
        **stats,
        "merged": result["merged"],
        "errors": [*stats["errors"], *result["errors"]],
    }


def _find_empty(db: Session) -> tuple[list[Track], list[Album], list[Artist], int]:
    is_downloading = downloads.tracks_in_progress(db)

    tracks: list[Track] = []
    kept: list[Track] = []
    downloading = 0
    for track in db.query(Track).order_by(Track.title).all():
        if track.status == "imported" or track.file_path:
            kept.append(track)
        elif is_downloading(track):
            kept.append(track)
            downloading += 1
        else:
            tracks.append(track)

    # A saved torrent is worth keeping once a song from it has been used, even
    # when that song is filed under another album such as its single.
    used_torrents = {
        ((track.metadata_json or {}).get("torrent_file") or {}).get("hash") for track in kept
    }
    kept_albums = {track.album_id for track in kept}
    albums = [
        album
        for album in db.query(Album).order_by(Album.title).all()
        if album.id not in kept_albums
        and not any(torrent.info_hash in used_torrents for torrent in album.torrents)
    ]

    removed_albums = {album.id for album in albums}
    kept_artists = {track.artist_id for track in kept}
    artists = [
        artist
        for artist in db.query(Artist).order_by(Artist.name).all()
        if artist.id not in kept_artists
        and all(album.id in removed_albums for album in artist.albums)
    ]
    return tracks, albums, artists, downloading


def _summary(
    tracks: list[Track], albums: list[Album], artists: list[Artist], downloading: int
) -> dict:
    return {
        "tracks": [
            f"{track.artist.name} – {track.title}" if track.artist else track.title
            for track in tracks
        ],
        "albums": [
            f"{album.artist.name} – {album.title}" if album.artist else album.title
            for album in albums
        ],
        "artists": [artist.name for artist in artists],
        "downloading": downloading,
    }


def preview_empty(db: Session) -> dict:
    """List what ``remove_empty`` would remove, without removing it."""
    return _summary(*_find_empty(db))


def remove_empty(db: Session) -> dict:
    """Remove tracks that never downloaded, then albums and artists left empty.

    Only library entries are removed; files and torrents are not touched.
    """
    tracks, albums, artists, downloading = _find_empty(db)
    summary = _summary(tracks, albums, artists, downloading)
    for group in (tracks, albums, artists):
        for entry in group:
            db.delete(entry)
        db.flush()
        # Drop cached collections so later deletes do not cascade to stale rows.
        db.expire_all()
    db.commit()
    logger.info(
        "Removed %d tracks, %d albums and %d artists that never downloaded",
        len(tracks),
        len(albums),
        len(artists),
    )
    return summary
