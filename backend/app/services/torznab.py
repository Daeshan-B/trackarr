"""Torznab client and release parsing.

Works with any Torznab/Newznab-compatible endpoint, including Prowlarr and
Jackett. The stored indexer URL is the Torznab results endpoint; the client
appends the standard query parameters.
"""

import logging
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any

import httpx

from app.core.quality import parse_quality

logger = logging.getLogger(__name__)


class TorznabError(Exception):
    """Raised when an indexer cannot be queried or returns bad data."""


def _localname(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(element: ET.Element, name: str) -> str | None:
    for child in element:
        if _localname(child.tag) == name:
            return (child.text or "").strip() or None
    return None


def _to_int(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=None)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%a, %d %b %Y %H:%M:%S %z", "%Y-%m-%d %H:%M:%S"):
        try:
            parsed = datetime.strptime(value, fmt)
            return parsed.replace(tzinfo=None)
        except ValueError:
            continue
    return None


def parse_entry(entry: ET.Element) -> dict[str, Any]:
    """Normalize a Torznab <entry> into a release dictionary."""
    title = _text(entry, "title")
    guid = _text(entry, "guid") or _text(entry, "id")

    link: str | None = None
    enclosure: str | None = None
    enclosure_length: int | None = None
    for child in entry:
        name = _localname(child.tag)
        if name == "link" and link is None:
            link = (child.get("href") or (child.text or "")).strip() or None
        elif name == "enclosure" and enclosure is None:
            enclosure = (child.get("url") or "").strip() or None
            enclosure_length = _to_int(child.get("length"))

    attrs: dict[str, str] = {}
    categories: set[int] = set()
    for element in entry.iter():
        if _localname(element.tag) == "category":
            categories.add(_to_int(element.text) or 0)
        elif _localname(element.tag) == "attr":
            attr_name = element.get("name")
            if attr_name == "category":
                categories.add(_to_int(element.get("value")) or 0)
            elif attr_name:
                attrs[attr_name] = element.get("value")

    seeders = _to_int(attrs.get("seeders"))
    peers = _to_int(attrs.get("peers"))
    leechers = _to_int(attrs.get("leechers"))
    if leechers is None and peers is not None and seeders is not None:
        leechers = max(peers - seeders, 0)

    info_hash = (attrs.get("infohash") or attrs.get("infoHash") or "").strip().lower() or None

    # Torznab emits size either as a newznab attribute or as a <size> element;
    # the enclosure's length is a final fallback.
    size = _to_int(attrs.get("size"))
    if size is None:
        size = _to_int(_text(entry, "size"))
    if size is None:
        size = enclosure_length

    return {
        "title": title,
        "guid": guid,
        "download_url": enclosure or link,
        "info_hash": info_hash,
        "size": size,
        "seeders": seeders,
        "leechers": leechers,
        "published_at": _parse_date(_text(entry, "pubDate") or _text(entry, "published")),
        "quality": parse_quality(title),
        "categories": sorted(categories - {0}),
    }


def _entries(root: ET.Element) -> list[dict[str, Any]]:
    """Extract normalized entries from an RSS or Atom feed."""
    return [
        parse_entry(element)
        for element in root.iter()
        if _localname(element.tag) in ("entry", "item")
    ]


def _error_detail(response: httpx.Response) -> str:
    """Extract a human-readable detail from a non-200 XML error body."""
    try:
        root = ET.fromstring(response.content)
    except ET.ParseError:
        return ""
    if _localname(root.tag) == "error":
        description = root.get("description")
        if description:
            return f" ({description})"
    return ""


class TorznabClient:
    def __init__(self, base_url: str, api_key: str | None = None, timeout: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self._client = httpx.Client(timeout=timeout, follow_redirects=True)

    def close(self) -> None:
        self._client.close()

    def _get_xml(self, params: dict[str, Any]) -> ET.Element:
        query: dict[str, Any] = {key: value for key, value in params.items() if value is not None}
        if self.api_key:
            query.setdefault("apikey", self.api_key)
        try:
            response = self._client.get(self.base_url, params=query)
        except httpx.HTTPError as exc:
            raise TorznabError(f"Indexer request failed: {exc}") from exc
        if response.status_code != 200:
            raise TorznabError(
                f"Indexer returned HTTP {response.status_code}{_error_detail(response)}"
            )
        try:
            root = ET.fromstring(response.content)
        except ET.ParseError as exc:
            snippet = " ".join(response.text.split())[:160]
            raise TorznabError(
                f"Indexer returned invalid XML: {exc}. Body started with: {snippet!r}"
            ) from exc
        if _localname(root.tag) == "error":
            detail = root.get("description") or root.get("code") or "unknown error"
            raise TorznabError(f"Indexer returned an error: {detail}")
        return root

    def caps(self) -> dict[str, Any]:
        root = self._get_xml({"t": "caps"})

        server: str | None = None
        limits: dict[str, int | None] = {"max": None, "default": None}
        categories: list[dict[str, Any]] = []
        search: dict[str, Any] = {}

        for element in root.iter():
            name = _localname(element.tag)
            if name == "server" and server is None:
                server = element.get("title")
            elif name == "limits" and limits["max"] is None:
                limits = {
                    "max": _to_int(element.get("max")),
                    "default": _to_int(element.get("default")),
                }
            elif name == "category":
                categories.append({"id": _to_int(element.get("id")), "name": element.get("name")})
            elif name in ("search", "tv-search", "movie-search", "music-search", "audio-search"):
                search[name] = {
                    "available": element.get("available"),
                    "supported_params": (element.get("supportedParams") or "").split(","),
                }

        return {
            "server": server,
            "limits": limits,
            "categories": categories,
            "search": search,
        }

    def search(
        self,
        query: str,
        categories: list[int] | None = None,
        limit: int = 100,
        *,
        search_type: str = "search",
        extra: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Run a Torznab search.

        ``search_type`` is the ``t`` parameter (``search``, ``tvsearch``,
        ``music-search`` …). Free-text ``q`` is the most widely supported
        search type, so callers fall back to it when a structured search is
        not available. ``extended=1`` is always sent (Sonarr does the same) so
        indexers include their full attribute set.
        """
        params: dict[str, Any] = {
            "t": search_type,
            "q": query,
            "limit": limit,
            "extended": 1,
        }
        if categories:
            params["cat"] = ",".join(str(category) for category in categories)
        if extra:
            params.update(extra)
        root = self._get_xml(params)
        return _entries(root)

    def rss(
        self, categories: list[int] | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        """Fetch the indexer's latest releases (RSS sync)."""
        params: dict[str, Any] = {"t": "search", "limit": limit, "extended": 1}
        if categories:
            params["cat"] = ",".join(str(category) for category in categories)
        root = self._get_xml(params)
        return _entries(root)
