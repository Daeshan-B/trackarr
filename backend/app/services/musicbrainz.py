"""MusicBrainz Web Service client.

MusicBrainz requires a descriptive User-Agent and rate-limits anonymous traffic
to roughly one request per second, so all requests are serialized through a lock
and spaced by ``musicbrainz_min_interval``.
"""

import logging
import threading
import time
from typing import Any

import httpx

from app.core.config import get_settings
from app.services.recording_rank import (
    names_version,
    rank_recordings,
    release_kind,
    version_label,
)

logger = logging.getLogger(__name__)

MB_BASE_URL = "https://musicbrainz.org/ws/2"
COVER_ART_BASE_URL = "https://coverartarchive.org"

_ORIGINALS_ONLY = (
    " AND status:official AND primarytype:(album OR single OR ep)"
    " NOT comment:(live OR remix OR karaoke OR instrumental) NOT video:true"
)


class MusicBrainzError(Exception):
    """Raised when MusicBrainz cannot satisfy a request."""


def _escape_query(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


class MusicBrainzClient:
    def __init__(self, timeout: float | None = None) -> None:
        settings = get_settings()
        self._client = httpx.Client(
            base_url=MB_BASE_URL,
            timeout=timeout if timeout is not None else settings.musicbrainz_timeout,
            follow_redirects=True,
            headers={
                "User-Agent": settings.musicbrainz_user_agent,
                "Accept": "application/json",
            },
        )
        self._min_interval = settings.musicbrainz_min_interval
        self._lock = threading.Lock()
        self._last_request = 0.0

    _MAX_RETRIES = 5

    @staticmethod
    def _retry_after(response: httpx.Response) -> float | None:
        value = response.headers.get("Retry-After")
        if value is None:
            return None
        try:
            return max(float(value), 0.0)
        except ValueError:
            return None

    def _backoff(self, attempt: int) -> float:
        """Grow the wait between retries so a busy MusicBrainz can recover."""
        return self._min_interval * (attempt + 1)

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        # Serialize requests so the rate limit is respected even with concurrent
        # FastAPI worker threads.
        with self._lock:
            last_error: MusicBrainzError | None = None
            for attempt in range(self._MAX_RETRIES):
                elapsed = time.monotonic() - self._last_request
                if elapsed < self._min_interval:
                    time.sleep(self._min_interval - elapsed)
                self._last_request = time.monotonic()
                try:
                    response = self._client.get(path, params=params)
                except httpx.TransportError as exc:
                    # Timeouts and connection drops are often transient; retry with
                    # the same spacing used for rate limits.
                    last_error = MusicBrainzError(f"MusicBrainz request failed: {exc}")
                    if attempt < self._MAX_RETRIES - 1:
                        delay = self._backoff(attempt)
                        logger.warning(
                            "MusicBrainz transport error, retrying in %.1fs (%s/%s): %s",
                            delay,
                            attempt + 1,
                            self._MAX_RETRIES,
                            exc,
                        )
                        time.sleep(delay)
                        continue
                    raise last_error from exc
                except httpx.HTTPError as exc:
                    raise MusicBrainzError(f"MusicBrainz request failed: {exc}") from exc

                if response.status_code in (429, 500, 502, 503, 504):
                    # Rate limiting, busy servers and gateway timeouts are all
                    # transient; back off and try again.
                    retry_after = self._retry_after(response)
                    suffix = (
                        f" (retry after {retry_after:g}s)" if retry_after is not None else ""
                    )
                    last_error = MusicBrainzError(
                        "MusicBrainz is rate limiting requests; try again shortly" + suffix
                    )
                    if attempt < self._MAX_RETRIES - 1:
                        delay = max(retry_after or 0.0, self._backoff(attempt))
                        logger.warning(
                            "MusicBrainz rate limited, retrying in %.1fs (%s/%s)",
                            delay,
                            attempt + 1,
                            self._MAX_RETRIES,
                        )
                        time.sleep(delay)
                        continue
                    raise last_error

                if response.status_code == 404:
                    raise MusicBrainzError("Recording or release not found on MusicBrainz")
                if response.status_code != 200:
                    raise MusicBrainzError(f"MusicBrainz returned HTTP {response.status_code}")
                try:
                    return response.json()
                except ValueError as exc:
                    raise MusicBrainzError("MusicBrainz returned an invalid response") from exc

        raise last_error if last_error else MusicBrainzError("MusicBrainz request failed")

    def search_recordings(
        self, artist: str | None, title: str, limit: int = 10
    ) -> list[dict[str, Any]]:
        """Find a song, best known version first.

        MusicBrainz returns equally scored hits in no useful order, so many more
        than ``limit`` are fetched and then ranked here.
        """
        query = f'recording:"{_escape_query(title)}"'
        by_artist = bool(artist and artist.strip())
        if by_artist:
            query += f' AND artist:"{_escape_query(artist.strip())}"'

        found: dict[str, dict[str, Any]] = {}
        # Popular songs have hundreds of live recordings that would crowd out
        # the original. Without an artist there are more songs to search.
        self._collect(found, query + _ORIGINALS_ONLY, pages=1 if by_artist else 3)
        if len(found) < limit or names_version(title):
            self._collect(found, query)
        return rank_recordings(list(found.values()), artist, title)[:limit]

    def _collect(self, found: dict[str, dict[str, Any]], query: str, pages: int = 1) -> None:
        for page in range(pages):
            params = {"query": query, "fmt": "json", "limit": 100, "offset": page * 100}
            try:
                data = self._get("/recording/", params=params)
            except MusicBrainzError:
                if not found:
                    raise
                logger.warning("MusicBrainz is busy; ranking the results found so far")
                return
            for recording in data.get("recordings") or []:
                found.setdefault(recording["id"], recording)
            if (page + 1) * 100 >= (data.get("count") or 0):
                return

    def search_album_recordings(self, artist: str, title: str) -> list[dict[str, Any]]:
        """Recordings of a song that appear on official albums."""
        query = (
            f'recording:"{_escape_query(title)}" AND artist:"{_escape_query(artist)}"'
            " AND primarytype:album AND status:official"
        )
        data = self._get("/recording/", params={"query": query, "fmt": "json", "limit": 100})
        return data.get("recordings", [])

    def search_releases(self, artist: str, title: str) -> list[dict[str, Any]]:
        """Official album releases matching an artist and title."""
        query = (
            f'release:"{_escape_query(title)}" AND artist:"{_escape_query(artist)}"'
            " AND primarytype:album AND status:official"
        )
        data = self._get("/release/", params={"query": query, "fmt": "json", "limit": 50})
        return data.get("releases", [])

    def get_recording(self, mbid: str) -> dict[str, Any]:
        return self._get(
            f"/recording/{mbid}",
            params={"fmt": "json", "inc": "releases+release-groups+artist-credits+isrcs"},
        )

    def get_release(self, mbid: str) -> dict[str, Any]:
        return self._get(
            f"/release/{mbid}",
            params={
                "fmt": "json",
                "inc": "media+recordings+labels+release-groups+artist-credits",
            },
        )

    def close(self) -> None:
        self._client.close()


def artist_credit(recording: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """Return a display string and the parsed artist credits for a recording."""
    credits: list[dict[str, Any]] = []
    for credit in recording.get("artist-credit") or []:
        artist = credit.get("artist") or {}
        name = artist.get("name") or credit.get("name") or ""
        if not name:
            continue
        credits.append(
            {
                "mbid": artist.get("id"),
                "name": name,
                "sort_name": artist.get("sort-name"),
            }
        )
    display = ", ".join(credit["name"] for credit in credits)
    return display, credits


_STATUS_RANK = {"Official": 0, "Promotion": 1, "Bootleg": 2, "Pseudo-Release": 3}


def _first_label(release: dict[str, Any]) -> str | None:
    for info in release.get("label-info") or []:
        label = info.get("label")
        if isinstance(label, dict) and label.get("name"):
            return label["name"]
        if info.get("label-name"):
            return info["label-name"]
    return None


def _catalog_number(release: dict[str, Any]) -> str | None:
    for info in release.get("label-info") or []:
        if info.get("catalog-number"):
            return info["catalog-number"]
    return None


def _media_formats(release: dict[str, Any]) -> str | None:
    formats: list[str] = []
    for medium in release.get("media") or []:
        fmt = medium.get("format")
        if fmt and fmt not in formats:
            formats.append(fmt)
    return ", ".join(formats) if formats else None


def release_options(recording: dict[str, Any]) -> list[dict[str, Any]]:
    """Summarize the releases a recording appears on.

    Official releases come first, and the artist's own album or single before
    compilations and mixes, so the default choice is where the song belongs.
    """
    recording_id = recording.get("id")
    options: list[dict[str, Any]] = []
    releases = sorted(
        recording.get("releases") or [],
        key=lambda release: (
            _STATUS_RANK.get(release.get("status") or "", 1),
            release_kind(release, recording),
            release.get("date") or "9999-99-99",
        ),
    )
    for release in releases:
        release_group = release.get("release-group") or {}
        position, disc = track_position(release, recording_id)
        options.append(
            {
                "id": release.get("id"),
                "title": release.get("title"),
                "date": release.get("date"),
                "country": release.get("country"),
                "status": release.get("status"),
                "album_type": release_group.get("primary-type"),
                "track_count": release.get("track-count"),
                "format": _media_formats(release),
                "label": _first_label(release),
                "catalog_number": _catalog_number(release),
                "barcode": release.get("barcode") or None,
                "track_number": position,
                "disc_number": disc,
            }
        )
    return options


def track_position(
    release: dict[str, Any], recording_mbid: str
) -> tuple[int | None, int | None]:
    """Find the track/disc position of a recording within a release."""
    for medium in release.get("media") or []:
        for track in medium.get("tracks") or []:
            if (track.get("recording") or {}).get("id") == recording_mbid:
                return track.get("position"), medium.get("position")
    return None, None


def release_detail(release: dict[str, Any]) -> dict[str, Any]:
    """Normalize a full release lookup for the UI's "more details" view."""
    release_group = release.get("release-group") or {}
    media: list[dict[str, Any]] = []
    for medium in release.get("media") or []:
        media.append(
            {
                "position": medium.get("position"),
                "format": medium.get("format"),
                "track_count": medium.get("track-count"),
                "tracks": [
                    {
                        "position": track.get("position"),
                        "title": track.get("title"),
                        "length_ms": track.get("length"),
                        "recording_id": (track.get("recording") or {}).get("id"),
                    }
                    for track in medium.get("tracks") or []
                ],
            }
        )
    cover = release.get("cover-art-archive") or {}
    return {
        "id": release.get("id"),
        "title": release.get("title"),
        "date": release.get("date"),
        "country": release.get("country"),
        "status": release.get("status"),
        "barcode": release.get("barcode") or None,
        "album_type": release_group.get("primary-type"),
        "disambiguation": release.get("disambiguation") or None,
        "track_count": release.get("track-count"),
        "format": _media_formats(release),
        "label": _first_label(release),
        "catalog_number": _catalog_number(release),
        "has_cover_art": bool(cover.get("artwork")),
        "media": media,
    }


def search_result_item(recording: dict[str, Any], query: str = "") -> dict[str, Any]:
    """Normalize a recording search hit for the API."""
    display, _ = artist_credit(recording)
    return {
        "id": recording.get("id"),
        "title": recording.get("title"),
        "artist": display or None,
        "disambiguation": recording.get("disambiguation") or None,
        "isrcs": recording.get("isrcs") or [],
        "length_ms": recording.get("length"),
        "score": recording.get("score"),
        "version": version_label(recording, query),
        "first_release_date": recording.get("first-release-date"),
        "releases": release_options(recording),
    }
