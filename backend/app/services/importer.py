"""Download import: identify, tag, rename and file tracks into the library."""

import logging
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

import httpx
import mutagen
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.quality import AUDIO_EXTENSIONS
from app.core.text import normalize, sanitize
from app.db.models import History, Release, Track, utcnow
from app.services import downloads, library
from app.services import settings as settings_service
from app.services.download_clients.base import match_track_file

logger = logging.getLogger(__name__)

@dataclass
class AudioInfo:
    title: str | None
    artist: str | None
    album: str | None
    isrc: str | None
    recording_id: str | None
    bitrate: int | None
    artwork: bytes | None


# ---------------------------------------------------------------------------
# Reading files
# ---------------------------------------------------------------------------


def _stringify(value) -> str | None:
    if isinstance(value, list):
        value = value[0] if value else None
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _tag_value(tags, names: list[str]) -> str | None:
    for name in names:
        if name in tags:
            result = _stringify(tags[name])
            if result:
                return result

    def normalize(text: str) -> str:
        return text.upper().replace("_", "").replace(" ", "").replace("-", "")

    wanted = {normalize(name) for name in names}
    for key, value in tags.items():
        key_text = str(key)
        if key_text.upper().startswith("TXXX:"):
            key_text = key_text.split(":", 1)[1]
        if normalize(key_text) in wanted:
            result = _stringify(value)
            if result:
                return result
    return None


def _extract_artwork(audio) -> bytes | None:
    try:
        pictures = getattr(audio, "pictures", None)
        if pictures:
            return pictures[0].data
    except Exception:
        pass

    tags = getattr(audio, "tags", None)
    if tags:
        for key in ("APIC:", "APIC"):
            value = tags.get(key)
            if isinstance(value, list):
                value = value[0] if value else None
            if value is not None and hasattr(value, "data"):
                return value.data
        cover = tags.get("covr")
        if isinstance(cover, list):
            cover = cover[0] if cover else None
        if cover is not None:
            return bytes(cover)
    return None


def read_audio_info(path: Path) -> AudioInfo:
    try:
        audio = mutagen.File(str(path))
    except Exception:
        return AudioInfo(None, None, None, None, None, None, None)
    if audio is None:
        return AudioInfo(None, None, None, None, None, None, None)

    tags = audio.tags or {}
    bitrate = getattr(audio.info, "bitrate", None)
    return AudioInfo(
        title=_tag_value(tags, ["title", "TIT2", "\xa9nam"]),
        artist=_tag_value(tags, ["artist", "TPE1", "\xa9ART"]),
        album=_tag_value(tags, ["album", "TALB", "\xa9alb"]),
        isrc=_tag_value(tags, ["isrc", "TSRC"]),
        recording_id=_tag_value(
            tags, ["musicbrainz_recordingid", "MusicBrainz Recording Id"]
        ),
        bitrate=int(bitrate // 1000) if bitrate else None,
        artwork=_extract_artwork(audio),
    )


def find_audio_files(path: Path) -> list[Path]:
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
# Naming and tagging
# ---------------------------------------------------------------------------


def build_target_path(track: Track, suffix: str, settings=None) -> Path:
    settings = settings or get_settings()
    base_dir = Path(settings.library_dir)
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


def _write_id3(audio, track: Track, artwork: bytes | None) -> None:
    from mutagen.id3 import APIC, TALB, TDRC, TIT2, TPE1, TPE2, TRCK

    if audio.tags is None:
        audio.add_tags()
    tags = audio.tags

    def frame(frame_cls, value):
        if value is None:
            return
        tags.delall(frame_cls.__name__)
        tags.add(frame_cls(encoding=3, text=str(value)))

    frame(TIT2, track.title)
    frame(TPE1, track.artist.name if track.artist else None)
    frame(TALB, track.album.title if track.album else None)
    frame(TPE2, track.artist.name if track.artist and track.album else None)
    frame(TRCK, track.track_number)
    frame(TDRC, track.album.year if track.album else None)

    if artwork:
        tags.delall("APIC")
        tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=artwork))


def _write_vorbis(audio, track: Track, artwork: bytes | None, flac: bool) -> None:
    if audio.tags is None:
        audio.add_tags()
    tags = audio.tags
    tags["TITLE"] = track.title
    if track.artist:
        tags["ARTIST"] = track.artist.name
    if track.album:
        tags["ALBUM"] = track.album.title
        if track.artist:
            tags["ALBUMARTIST"] = track.artist.name
        if track.album.year:
            tags["DATE"] = str(track.album.year)
    if track.track_number:
        tags["TRACKNUMBER"] = str(track.track_number)
    if track.disc_number:
        tags["DISCNUMBER"] = str(track.disc_number)

    if artwork and flac:
        from mutagen.flac import Picture

        picture = Picture()
        picture.data = artwork
        picture.type = 3
        picture.mime = "image/jpeg"
        picture.width = 0
        picture.height = 0
        picture.depth = 0
        audio.clear_pictures()
        audio.add_picture(picture)


def _write_mp4(audio, track: Track, artwork: bytes | None) -> None:
    from mutagen.mp4 import MP4Cover

    if audio.tags is None:
        audio.add_tags()
    tags = audio.tags
    tags["\xa9nam"] = track.title
    if track.artist:
        tags["\xa9ART"] = track.artist.name
    if track.album:
        tags["\xa9alb"] = track.album.title
        if track.artist:
            tags["aART"] = track.artist.name
        if track.album.year:
            tags["\xa9day"] = str(track.album.year)
    if track.track_number:
        tags["trkn"] = [(track.track_number, 0)]
    if artwork:
        tags["covr"] = [MP4Cover(artwork, imageformat=MP4Cover.FORMAT_JPEG)]


def write_tags(path: Path, track: Track, artwork: bytes | None = None) -> None:
    suffix = path.suffix.lower()
    try:
        audio = mutagen.File(str(path))
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not open %s for tagging: %s", path, exc)
        return
    if audio is None:
        return

    try:
        if suffix in (".mp3", ".wav"):
            _write_id3(audio, track, artwork)
        elif suffix == ".flac":
            _write_vorbis(audio, track, artwork, flac=True)
        elif suffix in (".ogg", ".oga", ".opus"):
            _write_vorbis(audio, track, artwork, flac=False)
        elif suffix in (".m4a", ".mp4"):
            _write_mp4(audio, track, artwork)
        audio.save()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not write tags to %s: %s", path, exc)


def fetch_artwork(mbid: str | None) -> bytes | None:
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
    if mode == "move":
        shutil.move(str(source), str(target))
    elif mode == "hardlink":
        try:
            os.link(source, target)
            return
        except OSError:
            pass
        shutil.copy2(str(source), str(target))
    else:
        shutil.copy2(str(source), str(target))


def import_file(
    db: Session, file_path: Path, track: Track, release: Release | None = None
) -> str:
    settings = settings_service.get_effective_settings(db)

    if track.status == "imported" and track.file_path and Path(track.file_path).exists():
        return "skipped"

    if track.album:
        library.complete_album(db, track.album)
    target = build_target_path(track, file_path.suffix.lower(), settings)
    if target.exists() and target.stat().st_size > 0:
        track.status = "imported"
        track.file_path = str(target)
        track.file_format = target.suffix.lstrip(".").upper()
        track.imported_at = track.imported_at or utcnow()
        db.commit()
        return "skipped"

    target.parent.mkdir(parents=True, exist_ok=True)
    _transfer(file_path, target, settings.import_mode)

    artwork = fetch_artwork(_artwork_mbid(track))
    write_tags(target, track, artwork)
    info = read_audio_info(target)

    track.status = "imported"
    track.file_path = str(target)
    track.file_format = target.suffix.lstrip(".").upper()
    track.bitrate = info.bitrate
    track.imported_at = utcnow()
    db.add(History(track_id=track.id, event="import", message=str(target)))
    if release is not None:
        release.download_status = "imported"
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

    file_title = normalize(info.title or file_path.stem)
    file_artist = normalize(info.artist or "")
    best: Track | None = None
    best_score = 0
    for track in candidates:
        title = normalize(track.title)
        artist = normalize(track.artist.name) if track.artist else ""
        score = 0
        if title and title in file_title:
            score += 2
        if artist and artist in file_artist:
            score += 1
        if score > best_score:
            best_score = score
            best = track

    if best_score >= 2:
        return best
    if allow_guess and len(candidates) == 1:
        return candidates[0]
    return None


def scan_imports(db: Session) -> dict:
    """Find completed downloads and import any that match wanted tracks."""
    stats = {
        "items": 0,
        "files": 0,
        "imported": 0,
        "skipped": 0,
        "unmatched": 0,
        "failed": 0,
    }

    try:
        items = downloads.scan_download_clients(db)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Download scan failed: %s", exc)
        return stats

    wanted = (
        db.query(Track).filter(Track.status.in_(["wanted", "monitored"])).all()
    )

    for item in items:
        stats["items"] += 1
        try:
            _import_item(db, item, wanted, stats)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            stats["failed"] += 1
            logger.exception("Import failed for %s: %s", item.name, exc)
            db.add(History(event="import_failed", message=f"{item.name}: {exc}"))
            db.commit()

    return stats


def _import_item(db: Session, item, wanted: list[Track], stats: dict) -> None:
    path = Path(item.file_path) if item.file_path else None
    files = find_audio_files(path) if path else []

    if not files:
        stats["unmatched"] += 1
        db.add(History(event="import_failed", message=f"{item.name}: no audio files found"))
        db.commit()
        return

    # Several songs can be requested from one album torrent.
    releases = (
        db.query(Release).filter(Release.download_id == item.id).order_by(Release.id).all()
    )
    pending = [release for release in releases if release.download_status != "imported"]
    if releases and not pending:
        stats["skipped"] += 1
        return

    # An album torrent was grabbed for specific tracks: import only their files,
    # never every file in the release.
    release = None
    for candidate in pending:
        selection = downloads.track_selection(candidate)
        if selection is None:
            continue
        target = match_track_file([(file, file.as_posix()) for file in files], selection)
        if target is not None:
            stats["files"] += 1
            result = import_file(db, target, candidate.track, candidate)
            stats[result] = stats.get(result, 0) + 1
        elif selection.file_name:
            # The exact file is known but not on disk yet; try again next scan.
            stats["unmatched"] += 1
        else:
            release = candidate
            logger.info(
                "Could not identify %r in %s; matching every file", selection.title, item.name
            )
    if pending and release is None:
        return

    for file in files:
        stats["files"] += 1
        # Downloads of deleted tracks stay in the client; do not guess with those.
        track = match_file_to_track(file, wanted, allow_guess=bool(releases))
        if track is None:
            stats["unmatched"] += 1
            logger.info("Could not match %s to a wanted track", file)
            continue
        result = import_file(db, file, track, release)
        stats[result] = stats.get(result, 0) + 1
