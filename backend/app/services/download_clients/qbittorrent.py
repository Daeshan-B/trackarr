"""qBittorrent, through its Web API (v4 and v5).

A torrent often holds a whole album while one song is wanted. ``add_url`` adds
the torrent held and tagged, ``select_track`` switches the other files off once
the file list is known, and starts it.
"""

import base64
import json
import logging
import re
import uuid

import httpx

from app.core.track_files import is_audio_file
from app.db.models import DownloadClient
from app.services.download_clients.base import (
    DownloadClientBase,
    DownloadClientError,
    DownloadItem,
    QueueItem,
    TorrentDetails,
    TrackSelection,
    match_track_file,
)

logger = logging.getLogger(__name__)

# A torrent hash is 40 hexadecimal or 32 base32 characters.
_MAGNET_HASH = re.compile(r"urn:btih:([0-9a-f]{40}|[a-z2-7]{32})(?![0-9a-z])", re.IGNORECASE)

# Marks torrents that are held until a file has been picked.
_TAG_PREFIX = "trackarr-"

# qBittorrent reports this ETA (100 days) when it cannot estimate one.
_ETA_UNKNOWN = 8_640_000

# "paused*" was renamed to "stopped*" in qBittorrent 5.
_STATES = {
    "downloading": "downloading",
    "forcedDL": "downloading",
    "stalledDL": "stalled",
    "metaDL": "metadata",
    "forcedMetaDL": "metadata",
    "queuedDL": "queued",
    "pausedDL": "paused",
    "stoppedDL": "paused",
    "allocating": "checking",
    "checkingDL": "checking",
    "checkingUP": "checking",
    "checkingResumeData": "checking",
    "moving": "checking",
    "uploading": "completed",
    "forcedUP": "completed",
    "stalledUP": "completed",
    "queuedUP": "completed",
    "pausedUP": "completed",
    "stoppedUP": "completed",
    "error": "error",
    "missingFiles": "error",
}

_SEEDING_STATES = {"uploading", "forcedUP", "stalledUP", "queuedUP"}


def _as_int(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _magnet_hash(url: str) -> str:
    match = _MAGNET_HASH.search(url or "")
    if not match:
        return ""
    value = match.group(1)
    # qBittorrent always reports the hexadecimal form.
    return value.lower() if len(value) == 40 else base64.b32decode(value.upper()).hex()


def _tags(torrent: dict) -> list[str]:
    return [tag.strip() for tag in (torrent.get("tags") or "").split(",") if tag.strip()]


def _add_accepted(response: httpx.Response) -> tuple[bool, str]:
    """Interpret a qBittorrent ``torrents/add`` response.

    qBittorrent <= 5.1 answers ``200 Ok.`` (or ``200 Fails.``). qBittorrent
    >= 5.2 answers a JSON receipt:

    * ``200`` with ``success_count > 0`` — added
    * ``202`` with ``pending_count > 0`` — accepted but still fetching metadata
    * ``409`` — every torrent failed, body lists the reasons

    Anything else (bad JSON, all-zero receipt) is treated as a failure.
    """
    body = response.text.strip()
    if response.status_code == 202:
        return True, body
    if response.status_code in (200, 201, 204) and body in ("", "Ok."):
        return True, body

    if body.startswith("{"):
        try:
            data = json.loads(body)
        except ValueError:
            return False, body
        if isinstance(data, dict):
            success = _as_int(data.get("success_count"))
            pending = _as_int(data.get("pending_count"))
            failure = _as_int(data.get("failure_count"))
            if success or pending:
                return True, body
            if failure:
                return False, body
    return False, body


class QbittorrentClient(DownloadClientBase):
    type = "qbittorrent"

    def __init__(self, client: DownloadClient) -> None:
        super().__init__(client)
        self._username = client.username or ""
        self._password = client.password or ""
        # API keys (qBittorrent 5.2+) authenticate each request, without a login.
        self._uses_api_key = bool(client.api_key)
        self._authenticated = self._uses_api_key
        self._http = httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(30.0, connect=5.0),
            follow_redirects=True,
            # Home servers commonly use self-signed certificates.
            verify=False,
            headers={"Authorization": f"Bearer {client.api_key}"} if client.api_key else {},
        )

    def _login(self) -> None:
        response = self._send(
            "post",
            "/api/v2/auth/login",
            data={"username": self._username, "password": self._password},
        )
        body = response.text.strip()
        # qBittorrent 5.2+ replies 204 No Content on success; older versions
        # reply 200 with the body "Ok.".
        if response.status_code == 204 or (response.status_code == 200 and body == "Ok."):
            self._authenticated = True
            return
        if response.status_code == 403 and "banned" in body.lower():
            raise DownloadClientError(
                "qBittorrent banned this IP after too many failed logins; "
                "wait for the ban to expire or raise the limit in qBittorrent"
            )
        raise DownloadClientError(f"qBittorrent login failed (HTTP {response.status_code})")

    def _send(self, method: str, path: str, **kwargs) -> httpx.Response:
        try:
            return getattr(self._http, method)(path, **kwargs)
        except httpx.HTTPError as exc:
            raise DownloadClientError(f"qBittorrent connection failed: {exc}") from exc

    def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        """Send a request, signing in first when needed or when the session expired."""
        if not self._authenticated:
            self._login()
        response = self._send(method, path, **kwargs)
        if response.status_code == 403 and not self._uses_api_key:
            self._authenticated = False
            self._login()
            response = self._send(method, path, **kwargs)
        return response

    def _get(self, path: str, params: dict | None = None) -> httpx.Response:
        return self._request("get", path, params=params)

    def _post(self, path: str, data: dict) -> httpx.Response:
        return self._request("post", path, data=data)

    def _torrents(self, params: dict | None = None) -> list[dict]:
        response = self._get("/api/v2/torrents/info", params=params)
        if response.status_code != 200:
            raise DownloadClientError(f"qBittorrent returned HTTP {response.status_code}")
        try:
            return response.json()
        except ValueError as exc:
            raise DownloadClientError("qBittorrent returned invalid JSON") from exc

    def _files(self, torrent_hash: str) -> list[dict]:
        """A torrent's files; empty while a magnet link is still being resolved."""
        response = self._get("/api/v2/torrents/files", params={"hash": torrent_hash})
        return response.json() if response.status_code == 200 else []

    def test(self) -> dict:
        response = self._get("/api/v2/app/version")
        if response.status_code != 200:
            raise DownloadClientError(f"qBittorrent returned HTTP {response.status_code}")
        return {"version": response.text.strip().lstrip("v")}

    def add_url(
        self,
        url: str,
        category: str | None = None,
        save_path: str | None = None,
        info_hash: str | None = None,
        selection: TrackSelection | None = None,
    ) -> str:
        before = {item.get("hash") for item in self._torrents()}
        known_hash = (info_hash or "").lower() or _magnet_hash(url)
        if known_hash in before:
            # Another song from this album was grabbed earlier.
            return known_hash

        data: dict[str, str] = {"urls": url}
        if category:
            data["category"] = category
        if save_path:
            data["savepath"] = save_path
        tag = ""
        if selection is not None:
            # Hold the torrent once its file list is known so nothing from the
            # album downloads before the track is picked. The tag finds it again
            # when qBittorrent cannot report a hash yet.
            tag = f"{_TAG_PREFIX}{uuid.uuid4().hex}"
            data["stopCondition"] = "MetadataReceived"
            data["tags"] = tag

        response = self._post("/api/v2/torrents/add", data=data)
        accepted, body = _add_accepted(response)
        if not accepted:
            raise DownloadClientError(f"qBittorrent rejected the torrent: {body}")

        new_hashes = [
            item.get("hash")
            for item in self._torrents()
            if item.get("hash") not in before and (not tag or tag in _tags(item))
        ]
        if new_hashes:
            return new_hashes[0]
        return known_hash or tag

    def select_track(self, item_id: str, selection: TrackSelection) -> str | None:
        if not item_id:
            return None
        key = "tag" if item_id.startswith(_TAG_PREFIX) else "hashes"
        torrents = self._torrents({key: item_id})
        if not torrents:
            return None
        torrent_hash = torrents[0].get("hash") or ""

        files = self._files(torrent_hash)
        if not files:
            return None

        match = match_track_file(
            [(item.get("index"), item.get("name") or "") for item in files], selection
        )
        tags = [tag for tag in _tags(torrents[0]) if tag.startswith(_TAG_PREFIX)]
        # Only a torrent we are still holding gets its other files switched off;
        # on a running one they may be songs requested earlier.
        held = bool(tags)
        if match is None:
            logger.info(
                "Could not identify track %r in %s; keeping the full release",
                selection.title,
                torrent_hash,
            )
            extras = [
                str(item.get("index"))
                for item in files
                if not is_audio_file(item.get("name") or "")
            ]
            if held and extras and len(extras) < len(files):
                self._set_priority(torrent_hash, extras, 0)
        else:
            others = [str(item.get("index")) for item in files if item.get("index") != match]
            if held and others:
                self._set_priority(torrent_hash, others, 0)
            self._set_priority(torrent_hash, [str(match)], 1)
            logger.info(
                "Selected only track %r (file %s) from %s",
                selection.title,
                match,
                torrent_hash,
            )

        self._start(torrent_hash)
        if tags:
            self._post("/api/v2/torrents/deleteTags", data={"tags": ",".join(tags)})
        return torrent_hash

    def torrent_details(self, item_id: str) -> TorrentDetails | None:
        torrents = self._torrents({"hashes": item_id})
        files = self._files(item_id)
        if not torrents or not files:
            return None
        return TorrentDetails(
            name=torrents[0].get("name") or "",
            magnet=torrents[0].get("magnet_uri") or f"magnet:?xt=urn:btih:{item_id}",
            files=[
                {"name": item.get("name") or "", "size": _as_int(item.get("size"))}
                for item in files
            ],
        )

    def _set_priority(self, torrent_hash: str, ids: list[str], priority: int) -> None:
        response = self._post(
            "/api/v2/torrents/filePrio",
            data={"hash": torrent_hash, "id": "|".join(ids), "priority": priority},
        )
        if response.status_code not in (200, 204):
            raise DownloadClientError(
                f"qBittorrent could not select files (HTTP {response.status_code})"
            )

    def _start(self, torrent_hash: str) -> None:
        response = self._post("/api/v2/torrents/start", data={"hashes": torrent_hash})
        if response.status_code == 404:
            # Named "resume" before qBittorrent 5.
            response = self._post("/api/v2/torrents/resume", data={"hashes": torrent_hash})
        if response.status_code not in (200, 204):
            raise DownloadClientError(
                f"qBittorrent could not start the torrent (HTTP {response.status_code})"
            )

    def stop(self, item_id: str) -> None:
        response = self._post("/api/v2/torrents/stop", data={"hashes": item_id})
        if response.status_code == 404:
            # Named "pause" before qBittorrent 5.
            response = self._post("/api/v2/torrents/pause", data={"hashes": item_id})
        if response.status_code not in (200, 204):
            raise DownloadClientError(
                f"qBittorrent could not stop the torrent (HTTP {response.status_code})"
            )

    def remove(self, item_id: str, delete_files: bool) -> None:
        response = self._post(
            "/api/v2/torrents/delete",
            data={"hashes": item_id, "deleteFiles": "true" if delete_files else "false"},
        )
        if response.status_code >= 400:
            raise DownloadClientError(
                f"qBittorrent could not remove the torrent (HTTP {response.status_code})"
            )

    def completed_items(self, category: str | None = None) -> list[DownloadItem]:
        items: list[DownloadItem] = []
        for torrent in self._torrents({"category": category} if category else None):
            # A torrent being checked or moved is not safe to read yet.
            busy = _STATES.get(torrent.get("state") or "") == "checking"
            if busy or float(torrent.get("progress") or 0) < 1:
                continue
            save_path = (torrent.get("save_path") or "").rstrip("/")
            name = torrent.get("name") or ""
            items.append(
                DownloadItem(
                    id=torrent.get("hash") or "",
                    name=name,
                    file_path=torrent.get("content_path") or f"{save_path}/{name}",
                    category=torrent.get("category"),
                    size=_as_int(torrent.get("size")),
                )
            )
        return items

    def queue_items(self, category: str | None = None) -> list[QueueItem]:
        items: list[QueueItem] = []
        for torrent in self._torrents({"category": category} if category else None):
            # ``progress`` and ``size`` only cover the files selected for
            # download, so they describe the requested track, not the album.
            progress = float(torrent.get("progress") or 0)
            state = torrent.get("state") or ""
            status = _STATES.get(state, "completed" if progress >= 1 else "queued")
            eta = _as_int(torrent.get("eta"))
            message = None
            if state == "missingFiles":
                message = "Files are missing from disk"
            elif state == "error":
                message = (
                    f"qBittorrent could not write to {torrent.get('save_path') or 'its folder'}."
                    " Check the download folder in Settings → Download Clients."
                )
            items.append(
                QueueItem(
                    id=torrent.get("hash") or "",
                    name=torrent.get("name") or "",
                    status=status,
                    progress=progress,
                    size=_as_int(torrent.get("size")),
                    downloaded=_as_int(torrent.get("completed")),
                    speed=_as_int(torrent.get("dlspeed")),
                    eta=eta if status == "downloading" and 0 < eta < _ETA_UNKNOWN else None,
                    seeds=_as_int(torrent.get("num_seeds")),
                    peers=_as_int(torrent.get("num_leechs")),
                    message=message,
                    seeding=state in _SEEDING_STATES,
                    upload_speed=_as_int(torrent.get("upspeed")),
                    uploaded=_as_int(torrent.get("uploaded")),
                    ratio=torrent.get("ratio"),
                    added_at=_as_int(torrent.get("added_on")) or None,
                )
            )
        return items
