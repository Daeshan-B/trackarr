"""Import list autoconverter: JSON/CSV -> clean, sorted, canonical rows."""

import csv
import io
import json
import logging
import re
import unicodedata
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.core.text import normalize
from app.db.models import Track
from app.services import library, musicbrainz

logger = logging.getLogger(__name__)

ARTIST_KEYS = ["artist", "artist_name", "artist name", "performer", "author", "band", "writer"]
TITLE_KEYS = [
    "title",
    "track",
    "track_name",
    "track name",
    "song",
    "song_title",
    "song title",
    "name",
    "tracktitle",
]
ALBUM_KEYS = ["album", "album_title", "album name", "release", "collection", "albumtitle"]
YEAR_KEYS = ["year", "release_year", "release year", "date"]
COMBINED_KEYS = ["combined", "text", "line", "track_title", "track title", "free"]

LIST_CONTAINER_KEYS = ["tracks", "items", "songs", "results", "data", "entries", "list", "rows"]


@dataclass
class ImportRow:
    artist: str
    title: str
    album: str | None = None
    year: int | None = None


@dataclass
class ConvertResult:
    rows: list[ImportRow]
    total: int
    invalid: int
    duplicates: int
    errors: list[str] = field(default_factory=list)


def clean_text(value) -> str:
    text = unicodedata.normalize("NFKC", str(value))
    text = text.replace("’", "'").replace("‘", "'")
    text = re.sub(r"\s+", " ", text).strip()
    return text.strip("\"'").strip()


def _lookup(row: dict, keys: list[str]) -> str | None:
    """The first filled-in column among several possible names for it."""
    normalized = {str(key).strip().lower(): value for key, value in row.items()}
    for key in keys:
        value = normalized.get(key)
        if value is None:
            continue
        text = clean_text(value)
        if text:
            return text
    return None


def _split_combined(text: str) -> tuple[str | None, str | None]:
    """Split ``Artist - Title``; without a dash it is all title."""
    parts = re.split(r"\s[-–—]\s", text, maxsplit=1)
    if len(parts) == 2 and parts[0].strip() and parts[1].strip():
        return parts[0].strip(), parts[1].strip()
    return None, text.strip()


def _parse_year(value: str | None) -> int | None:
    if not value:
        return None
    match = re.search(r"(19|20)\d{2}", value)
    return int(match.group(0)) if match else None


def convert(raw_rows: list, sort: bool = True) -> ConvertResult:
    """Normalize, clean, de-duplicate and sort raw rows."""
    rows: list[ImportRow] = []
    errors: list[str] = []
    seen: set[tuple[str, str, str]] = set()
    invalid = 0
    duplicates = 0

    for index, entry in enumerate(raw_rows):
        raw = {"combined": entry} if isinstance(entry, str) else entry
        if not isinstance(raw, dict):
            invalid += 1
            errors.append(f"Row {index + 1}: expected an object, got {type(raw).__name__}")
            continue

        artist = _lookup(raw, ARTIST_KEYS)
        title = _lookup(raw, TITLE_KEYS)
        combined = _lookup(raw, COMBINED_KEYS)

        if (not artist or not title) and combined:
            combined_artist, combined_title = _split_combined(combined)
            artist = artist or combined_artist
            title = title or combined_title

        if not artist or not title:
            invalid += 1
            errors.append(f"Row {index + 1}: missing artist or title")
            continue

        album = _lookup(raw, ALBUM_KEYS)
        year = _parse_year(_lookup(raw, YEAR_KEYS))

        key = (artist.lower(), title.lower(), (album or "").lower())
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        rows.append(ImportRow(artist, title, album, year))

    if sort:
        rows.sort(
            key=lambda row: (
                row.artist.lower(),
                row.title.lower(),
                (row.album or "").lower(),
            )
        )

    return ConvertResult(
        rows=rows,
        total=len(raw_rows),
        invalid=invalid,
        duplicates=duplicates,
        errors=errors,
    )


def _extract_rows(data) -> list:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in LIST_CONTAINER_KEYS:
            value = data.get(key)
            if isinstance(value, list):
                return value
        return [data]
    raise ValueError("Unsupported JSON structure")


def parse_upload(filename: str | None, content: bytes) -> list:
    """Parse an uploaded JSON or CSV file into raw row dictionaries."""
    text = content.decode("utf-8-sig", errors="replace")
    lowered = (filename or "").lower()
    stripped = text.lstrip()

    looks_like_json = stripped.startswith(("[", "{"))
    if lowered.endswith(".json") or (not lowered.endswith(".csv") and looks_like_json):
        try:
            return _extract_rows(json.loads(text))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON: {exc}") from exc

    reader = csv.DictReader(io.StringIO(text))
    return [dict(row) for row in reader]


def pick_best(results: list[dict], row: ImportRow) -> dict:
    """Prefer the recording that is on the album named in the list."""
    if row.album:
        target = normalize(row.album)
        for result in results:
            for release in result.get("releases") or []:
                if release.get("title") and normalize(release["title"]) == target:
                    return result
    return results[0]


def choose_release_mbid(recording: dict, row: ImportRow) -> str | None:
    """The album from the list, otherwise the first official release."""
    options = musicbrainz.release_options(recording)
    if not options:
        return None

    if row.album:
        target = normalize(row.album)
        for option in options:
            if option.get("title") and normalize(option["title"]) == target:
                return option["id"]

    for option in options:
        if option.get("status") == "Official":
            return option["id"]
    return options[0]["id"]


def import_rows(db: Session, rows: list[ImportRow]) -> dict:
    """Resolve converted rows against MusicBrainz and add them as wanted tracks."""
    stats = {"added": 0, "existing": 0, "failed": 0, "errors": []}

    for row in rows:
        try:
            results = library.get_musicbrainz_client().search_recordings(
                row.artist, row.title, limit=5
            )
            if not results:
                stats["failed"] += 1
                stats["errors"].append(f"{row.artist} - {row.title}: not found on MusicBrainz")
                continue

            best = pick_best(results, row)
            recording = library.get_musicbrainz_client().get_recording(best["id"])
            release_mbid = choose_release_mbid(recording, row)
            _, created = library.add_track_from_recording(db, best["id"], release_mbid)
            if created:
                stats["added"] += 1
            else:
                stats["existing"] += 1
        except Exception as exc:
            db.rollback()
            stats["failed"] += 1
            stats["errors"].append(f"{row.artist} - {row.title}: {exc}")

    return stats


def export_tracks(db: Session) -> list[dict]:
    """Return every track as a flat dictionary (used for JSON/CSV export)."""
    tracks = db.query(Track).all()
    return [
        {
            "artist": track.artist.name if track.artist else "",
            "title": track.title,
            "album": track.album.title if track.album else "",
            "year": track.album.year if track.album else "",
            "track_number": track.track_number or "",
            "status": track.status,
            "file_path": track.file_path or "",
            "mbid": track.mbid or "",
        }
        for track in tracks
    ]
