"""Pick the single file that belongs to a requested track inside a torrent.

Album torrents contain every track, so when the user only wants one track we
match the file by track/disc number (``01 - Song.flac``, ``1-01 Song.flac``)
and fall back to the title. Selection is conservative: if the match is
ambiguous we return ``None`` and let the caller keep the full release instead
of risking the wrong file.
"""

import re
from pathlib import Path
from typing import Any

from app.core.quality import AUDIO_EXTENSIONS
from app.core.text import normalize

_LEADING_NUMBERS = re.compile(r"^\s*(?:(\d{1,2})[-_. ])?(\d{1,2})(?:[-_. ]|$)")
_DISC_PREFIX = re.compile(r"(?:disc|cd|disk)[\s_-]?(\d{1,2})\b", re.IGNORECASE)

_NUMBER_PREFIX = re.compile(r"^\s*\d{1,3}(?:-\d{1,3})?[-_. )]+")


def _is_exact_title(stem: str, normalized_title: str) -> bool:
    """Whether ``06. Song`` or ``06 - Artist - Song`` names exactly this title."""
    name = re.split(r"\s+-\s+|_-_", stem)[-1]
    return normalized_title in (normalize(name), normalize(_NUMBER_PREFIX.sub("", name)))


def is_audio_file(name: str) -> bool:
    return Path(name).suffix.lower() in AUDIO_EXTENSIONS


def _leading_numbers(stem: str) -> tuple[int | None, int | None]:
    """Return ``(disc, track)`` from a filename stem like ``1-01 Song``."""
    match = _LEADING_NUMBERS.match(stem)
    if not match:
        return None, None
    if match.group(1):
        return int(match.group(1)), int(match.group(2))
    return None, int(match.group(2))


def select_track_file(
    items: list[tuple[Any, str]],
    title: str,
    track_number: int | None = None,
    disc_number: int | None = None,
) -> Any | None:
    """Return the id of the file that best matches the requested track.

    ``items`` is a list of ``(id, filename)`` pairs. Returns ``None`` when no
    file matches or the match is ambiguous.
    """
    audio = [(item_id, name) for item_id, name in items if is_audio_file(name)]
    if not audio:
        return None
    if len(audio) == 1:
        return audio[0][0]

    normalized_title = normalize(title)
    if normalized_title:
        # Prefer "Song" over "Song (Live)", and a title over a track number.
        exact = [
            item for item in audio if _is_exact_title(Path(item[1]).stem, normalized_title)
        ]
        if len(exact) == 1:
            return exact[0][0]
        audio = exact or audio

    best_id: Any | None = None
    best_score = 0
    ties = 0

    for item_id, name in audio:
        stem = Path(name).stem
        disc, track = _leading_numbers(stem)
        if disc is None:
            prefix = _DISC_PREFIX.search(name)
            if prefix:
                disc = int(prefix.group(1))

        score = 0
        if track_number is not None and track == track_number:
            score += 3
            if disc_number is not None and disc is not None and disc == disc_number:
                score += 1
        if normalized_title and normalized_title in normalize(stem):
            score += 2

        if score > best_score:
            best_id, best_score, ties = item_id, score, 1
        elif score == best_score and score > 0:
            ties += 1

    if best_id is not None and best_score >= 3 and ties == 1:
        return best_id

    # A unique title match is enough when filenames have no track numbers.
    title_matches = [
        item_id
        for item_id, name in audio
        if normalized_title and normalized_title in normalize(Path(name).stem)
    ]
    if len(title_matches) == 1:
        return title_matches[0]
    return None


def parse_song(name: str, artist: str = "", album: str = "") -> dict[str, Any]:
    """Read a song's title, track and disc number from its path in a torrent."""
    stem = Path(name).stem.replace("_", " ").strip()
    disc, track = _leading_numbers(stem)
    if disc is None:
        prefix = _DISC_PREFIX.search(name)
        disc = int(prefix.group(1)) if prefix else None

    title_parts: list[str] = []
    for part in re.split(r"\s+-\s+", _NUMBER_PREFIX.sub("", stem)):
        if part.strip().isdigit() and track is None:
            track = int(part)
        elif normalize(part) and normalize(part) not in (normalize(artist), normalize(album)):
            title_parts.append(part.strip())
    title = " - ".join(title_parts)
    # "Artist - Album - 06 Song"
    title = _NUMBER_PREFIX.sub("", title) if track is None else title
    # A self-titled song repeats the artist or album name.
    return {"title": title or album or stem, "track_number": track, "disc_number": disc}
