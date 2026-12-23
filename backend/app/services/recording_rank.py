"""Order MusicBrainz search hits so the version people know comes first.

MusicBrainz scores text similarity only: every live take, DJ mix and cover of a
song scores as high as the original. What sets the original apart is that it is
on the artist's own album or single and has been released many times.
"""

import math
import re
from typing import Any

from app.core.text import normalize

ALBUM, SINGLE, COMPILATION, LIVE, MIX, UNOFFICIAL, UNRELEASED = range(7)

_KIND_PENALTY = {
    ALBUM: 0,
    SINGLE: 1,
    COMPILATION: 3,
    LIVE: 4,
    MIX: 4,
    UNOFFICIAL: 5,
    UNRELEASED: 6,
}
_KIND_LABEL = {
    ALBUM: "Album",
    SINGLE: "Single",
    COMPILATION: "Compilation",
    LIVE: "Live",
    MIX: "DJ mix",
    UNOFFICIAL: "Unofficial",
}

# Phrases in a title or note that mark something other than the original.
_VERSIONS = [
    ("dj mix", "DJ mix"),
    ("live", "Live"),
    ("remix", "Remix"),
    ("remixed", "Remix"),
    ("karaoke", "Karaoke"),
    ("instrumental", "Instrumental"),
    ("a cappella", "A cappella"),
    ("acapella", "A cappella"),
    ("acoustic", "Acoustic"),
    ("demo", "Demo"),
    ("rehearsal", "Rehearsal"),
    ("rehearsals", "Rehearsal"),
    ("take", "Alternate take"),
    ("outtake", "Outtake"),
    ("cover", "Cover"),
    ("tribute", "Tribute"),
    ("sped up", "Sped up"),
    ("slowed", "Slowed"),
    ("radio edit", "Radio edit"),
    ("dolby atmos", "Dolby Atmos"),
]


def _key(value: str | None) -> str:
    # Titles in other scripts normalize to nothing; compare those as written.
    return normalize(value or "") or (value or "").casefold().strip()


def _artist_key(value: str | None) -> str:
    return _key(value).removeprefix("the ")


def _names(credit: list[dict[str, Any]] | None) -> set[str]:
    names: set[str] = set()
    for entry in credit or []:
        names.add(_artist_key(entry.get("name")))
        names.add(_artist_key((entry.get("artist") or {}).get("name")))
    return names - {""}


def release_kind(release: dict[str, Any], recording: dict[str, Any]) -> int:
    """Classify a release by how close it is to where the song first came out."""
    group = release.get("release-group") or {}
    secondary = set(group.get("secondary-types") or [])
    if release.get("status") in ("Bootleg", "Pseudo-Release"):
        return UNOFFICIAL
    if secondary & {"DJ-mix", "Mixtape/Street", "Remix"}:
        return MIX
    if "Live" in secondary:
        return LIVE
    # Search hits leave the credit out when it is the same as the recording's.
    credit = _names(release.get("artist-credit"))
    own = not credit or bool(credit & _names(recording.get("artist-credit")))
    if "Compilation" in secondary or not own:
        return COMPILATION
    if group.get("primary-type") in ("Single", "EP"):
        return SINGLE
    return ALBUM


def names_version(text: str) -> bool:
    """Whether a search asks for a particular version, such as a remix."""
    padded = f" {normalize(text)} "
    return any(f" {phrase} " in padded for phrase, _ in _VERSIONS)


def _version(recording: dict[str, Any], query: str = "") -> str | None:
    title = f" {normalize(recording.get('title') or '')} "
    note = f" {normalize(recording.get('disambiguation') or '')} "
    asked = f" {normalize(query)} "
    for phrase, label in _VERSIONS:
        word = f" {phrase} "
        # A word shared by the search and the title is part of the song's name,
        # so a note saying "live" still counts against "Live Forever".
        if (word in title and word not in asked) or (
            word in note and (word not in asked or word in title)
        ):
            return label
    return "Video" if recording.get("video") else None


def _best_kind(recording: dict[str, Any]) -> int:
    kinds = [release_kind(release, recording) for release in recording.get("releases") or []]
    return min(kinds, default=UNRELEASED)


def version_label(recording: dict[str, Any], query: str = "") -> str | None:
    """Short description of which version of the song this is."""
    return _version(recording, query) or _KIND_LABEL.get(_best_kind(recording))


def _penalty(recording: dict[str, Any], artist: str | None, title: str) -> float:
    """How far a recording is from what was asked for; lower is better."""
    penalty = float(_KIND_PENALTY[_best_kind(recording)])
    wanted, found = _key(title), recording.get("title") or ""
    if _key(found) != wanted:
        # "Song (album version)" is closer than "Song and Another Song".
        bare = re.sub(r"[(\[].*?[)\]]", "", found)
        penalty += 3 if _key(bare) == wanted else 6
    if _version(recording, title):
        penalty += 8
    if " clean " in f" {normalize(recording.get('disambiguation') or '')} ":
        penalty += 2
    names = _names(recording.get("artist-credit"))
    if artist and artist.strip() and _artist_key(artist) not in names:
        penalty += 20
    official = sum(
        1 for release in recording.get("releases") or [] if release.get("status") == "Official"
    )
    return penalty - math.log2(1 + official)


def rank_recordings(
    recordings: list[dict[str, Any]], artist: str | None, title: str
) -> list[dict[str, Any]]:
    """Return the recordings with the best known version of the song first."""
    return sorted(
        recordings,
        key=lambda recording: (
            _penalty(recording, artist, title),
            -(recording.get("score") or 0),
            recording.get("first-release-date") or "9999",
        ),
    )
