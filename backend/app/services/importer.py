"""Download import: identify, rename, tag and file songs into the library.

``scan_imports`` runs on a schedule. For every finished download it works out
which file belongs to which wanted track, then ``import_file`` puts that file in
the music folder.
"""

import logging
import os
import re
import shutil
import threading
from pathlib import Path

import httpx
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.quality import AUDIO_EXTENSIONS
from app.core.text import contains_phrase, sanitize
from app.db.models import History, Release, Track, utcnow
from app.services import downloads, library
from app.services import settings as settings_service
from app.services.audio_tags import read_audio_info, write_tags
from app.services.download_clients.base import DownloadItem, match_track_file

logger = logging.getLogger(__name__)

# The schedule and the "Scan imports" button must not import the same file twice.
_scan_lock = threading.Lock()


def find_audio_files(path: Path) -> list[Path]:
    """Every audio file in a folder, or the file itself."""
    if not path.exists():
        return []
    if path.is_file():
        return [path] if path.suffix.lower() in AUDIO_EXTENSIONS else []
    files = [
        candidate
        for candidate in path.rglob("*")
        if candidate.is_file() and candidate.suffix.lower() in AUDIO_EXTENSIONS
    ]
    return sorted(files)


# ---------------------------------------------------------------------------
# Naming and cover art
# ---------------------------------------------------------------------------


def build_target_path(track: Track, suffix: str, settings: Settings | None = None) -> Path:
    """Where a song belongs in the library, following the naming format."""
    settings = settings or get_settings()
    base_dir = Path(settings.library_dir)
    if track.artist and track.artist.root_folder:
        base_dir = Path(track.artist.root_folder)
    artist = sanitize(track.artist.name) if track.artist else "Unknown Artist"
    title = sanitize(track.title) or "Unknown Title"
    extension = suffix.lower()

    if track.album:
        album = sanitize(track.album.title) or "Unknown Album"
        relative = settings.naming_format.format(
            artist=artist,
            album=album,
            year=track.album.year or "",
            track=f"{track.track_number:02d}" if track.track_number else "",
            title=title,
            ext=extension,
        )
        # Tidy up placeholders left empty (e.g. no year, no track number).
        relative = re.sub(r"\s*\(\s*\)", "", relative)
        relative = re.sub(r"\s{2,}", " ", relative)
    else:
        relative = f"{artist}/Singles/{title}{extension}"

    return base_dir / relative


def ensure_folders(track: Track, settings: Settings | None = None) -> None:
    """Create the artist/album folders for a song, so the library is tidy before download."""
    try:
        build_target_path(track, ".flac", settings).parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.warning("Could not create folders for %s: %s", track.title, exc)


def fetch_artwork(mbid: str | None) -> bytes | None:
    """Download the front cover for a release or release group id."""
    if not mbid:
        return None
    for url in (
        f"https://coverartarchive.org/release/{mbid}/front",
        f"https://coverartarchive.org/release-group/{mbid}/front",
    ):
        try:
            response = httpx.get(url, timeout=10.0, follow_redirects=True)
            if response.status_code == 200 and response.content:
                return response.content
        except httpx.HTTPError:
            continue
    return None


def _artwork_mbid(track: Track) -> str | None:
    if track.album and track.album.mbid:
        return track.album.mbid
    metadata = track.metadata_json or {}
    return metadata.get("release_mbid")


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------


def _transfer(source: Path, target: Path, mode: str) -> None:
    """Move, hard link or copy a file. Linking falls back to copying."""
    if mode == "move":
        shutil.move(str(source), str(target))
        return
    if mode == "hardlink":
        try:
            os.link(source, target)
            return
        except OSError:
            logger.debug("Could not hard link %s; copying it instead", source)
    shutil.copy2(str(source), str(target))


def _mark_imported(track: Track, path: Path) -> None:
    track.status = "imported"
    track.file_path = str(path)
    track.file_format = path.suffix.lstrip(".").upper()
    track.imported_at = track.imported_at or utcnow()


def import_file(
    db: Session,
    file_path: Path,
    track: Track,
    release: Release | None = None,
    upgrade: bool = False,
) -> str:
    """Put a downloaded file in the library. Returns ``imported`` or ``skipped``.

    ``upgrade`` replaces an already-imported file with a better one.
    """
    settings = settings_service.get_effective_settings(db)
    if release is not None:
        # Saved below, together with the track.
        release.download_status = "imported"

    if (
        not upgrade
        and track.status == "imported"
        and track.file_path
        and Path(track.file_path).exists()
    ):
        db.commit()
        return "skipped"

    if track.album:
        library.complete_album(db, track.album)
    target = build_target_path(track, file_path.suffix.lower(), settings)
    if not upgrade and target.exists() and target.stat().st_size > 0:
        _mark_imported(track, target)
        db.commit()
        return "skipped"

    # Fetched first: it can take a while, and nothing should be half done meanwhile.
    artwork = fetch_artwork(_artwork_mbid(track))
    # Work on a hidden file, so an interrupted copy never looks like a finished song.
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(f".partial-{track.id}{target.suffix}")
    partial.unlink(missing_ok=True)
    _transfer(file_path, partial, settings.import_mode)
    # A hard link shares its contents with the download. Writing tags would change
    # the file being seeded, and other people would receive broken data.
    if partial.stat().st_nlink == 1:
        write_tags(partial, track, artwork)
    partial.replace(target)

    _mark_imported(track, target)
    track.bitrate = read_audio_info(target).bitrate
    db.add(History(track_id=track.id, event="import", message=str(target)))
    db.commit()
    logger.info("Imported %s -> %s", file_path, target)
    return "imported"


def remove_empty_folders(file: Path, base: Path) -> None:
    """Remove the folders a file leaves empty, up to but not including ``base``."""
    for folder in file.parents:
        if folder == base or base not in folder.parents:
            break
        if folder.exists():
            if any(folder.iterdir()):
                break
            folder.rmdir()


def relocate_file(track: Track, settings) -> None:
    """Move an imported file to where the track's current album says it belongs."""
    source = Path(track.file_path)
    target = build_target_path(track, source.suffix, settings)
    if source == target or not source.exists() or target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.stat().st_nlink > 1:
        # Tags are about to change; do not alter a copy that is being seeded.
        shutil.copy2(str(source), str(target))
        source.unlink()
    else:
        shutil.move(str(source), str(target))
    track.file_path = str(target)
    write_tags(target, track, fetch_artwork(_artwork_mbid(track)))

    remove_empty_folders(source, Path(settings.library_dir))


def match_file_to_track(
    file_path: Path, candidates: list[Track], allow_guess: bool = True
) -> Track | None:
    """Find the track a file belongs to.

    Embedded ids are trusted first, then the title (required) and the artist.
    ``allow_guess`` accepts the only candidate even when nothing matches.
    """
    if not candidates:
        return None

    info = read_audio_info(file_path)

    if info.isrc:
        for track in candidates:
            if track.isrc and track.isrc.upper() == info.isrc.upper():
                return track

    if info.recording_id:
        for track in candidates:
            if track.mbid and track.mbid.lower() == info.recording_id.lower():
                return track

    file_title = info.title or file_path.stem
    matches = [track for track in candidates if contains_phrase(file_title, track.title)]
    if matches:
        # Several artists can have a song with this title.
        return max(
            matches,
            key=lambda track: (
                bool(track.artist) and contains_phrase(info.artist or "", track.artist.name)
            ),
        )
    if allow_guess and len(candidates) == 1:
        return candidates[0]
    return None


def scan_imports(db: Session) -> dict:
    """Import every finished download that belongs to a wanted track."""
    with _scan_lock:
        return _scan_imports(db)


def _scan_imports(db: Session) -> dict:
    stats = {"items": 0, "files": 0, "imported": 0, "skipped": 0, "unmatched": 0, "failed": 0}
    items = downloads.scan_download_clients(db)
    wanted = db.query(Track).filter(Track.status == "wanted").all()

    for item in items:
        stats["items"] += 1
        try:
            _import_item(db, item, wanted, stats)
        except Exception as exc:
            db.rollback()
            stats["failed"] += 1
            logger.exception("Import failed for %s", item.name)
            _record_failure(db, f"{item.name}: {exc}")
    return stats


def _record_failure(db: Session, message: str) -> None:
    """Show a problem in Activity once, not again on every scan."""
    known = db.query(History).filter(History.event == "import_failed", History.message == message)
    if known.first() is None:
        db.add(History(event="import_failed", message=message))
        db.commit()


def _import_item(db: Session, item: DownloadItem, wanted: list[Track], stats: dict) -> None:
    """Import the songs that were requested from one finished download."""
    # Several songs can be requested from one album torrent.
    releases = downloads.linked_releases(db, item.id)
    pending = [release for release in releases if release.download_status != "imported"]
    if releases and not pending:
        stats["skipped"] += 1
        return

    files = find_audio_files(Path(item.file_path)) if item.file_path else []
    if not files:
        stats["unmatched"] += 1
        _record_failure(db, f"{item.name}: no audio files found")
        return

    if not releases:
        # Added to the client by hand, or its track was deleted. Only import files
        # that clearly are a wanted song.
        _import_matches(db, files, wanted, stats)
        return

    # Import only the requested songs, never every file in the album.
    unidentified: list[Release] = []
    for release in pending:
        selection = downloads.track_selection(release)
        file = match_track_file([(file, file.as_posix()) for file in files], selection)
        if file is not None:
            stats["files"] += 1
            stats[
                import_file(db, file, release.track, release, release.track.status == "imported")
            ] += 1
        elif selection.file_name:
            # The exact file is known but not on disk yet; try again next scan.
            stats["unmatched"] += 1
        else:
            unidentified.append(release)

    if unidentified:
        # The file names did not tell; the tags inside the files might.
        tracks = [release.track for release in unidentified]
        by_track = {release.track_id: release for release in unidentified}
        _import_matches(db, files, tracks, stats, by_track)


def _import_matches(
    db: Session,
    files: list[Path],
    tracks: list[Track],
    stats: dict,
    releases: dict[int, Release] | None = None,
) -> None:
    """Import the files that match one of ``tracks``, judging by their tags."""
    # A download with one file holds the one song it was grabbed for. With more
    # files a guess would import the wrong song.
    allow_guess = releases is not None and len(files) == 1
    for file in files:
        stats["files"] += 1
        track = match_file_to_track(file, tracks, allow_guess)
        if track is None:
            stats["unmatched"] += 1
            logger.info("Could not match %s to a wanted track", file)
            continue
        stats[import_file(db, file, track, (releases or {}).get(track.id))] += 1
