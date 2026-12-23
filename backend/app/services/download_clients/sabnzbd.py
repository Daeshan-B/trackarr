import httpx

from app.db.models import DownloadClient
from app.services.download_clients.base import (
    DownloadClientBase,
    DownloadClientError,
    DownloadItem,
    QueueItem,
    TrackSelection,
)

_MB = 1024 * 1024

# Anything else in the queue is waiting; anything else in the history is still
# being post-processed.
_QUEUE_STATES = {
    "Downloading": "downloading",
    "Paused": "paused",
    "Checking": "checking",
    "Grabbing": "metadata",
    "Fetching": "metadata",
}
_HISTORY_STATES = {"Completed": "completed", "Failed": "error"}


def _as_float(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _seconds(timeleft: str | None) -> int | None:
    """Convert SABnzbd's ``[days:]hours:minutes:seconds`` to seconds."""
    try:
        parts = [int(part) for part in (timeleft or "").split(":")]
    except ValueError:
        return None
    total = 0
    for part, factor in zip(reversed(parts), (1, 60, 3600, 86400), strict=False):
        total += part * factor
    return total or None


class SabnzbdClient(DownloadClientBase):
    type = "sabnzbd"

    def __init__(self, client: DownloadClient) -> None:
        super().__init__(client)
        self._http = httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(30.0, connect=5.0),
            follow_redirects=True,
        )
        self.api = "/api"
        self.api_key = client.api_key or ""

    def _request(self, mode: str, **params) -> dict:
        query = {"mode": mode, "apikey": self.api_key, "output": "json"}
        query.update(params)
        try:
            response = self._http.get(self.api, params=query)
        except httpx.HTTPError as exc:
            raise DownloadClientError(f"SABnzbd connection failed: {exc}") from exc
        if response.status_code != 200:
            raise DownloadClientError(f"SABnzbd returned HTTP {response.status_code}")
        try:
            data = response.json()
        except ValueError as exc:
            raise DownloadClientError("SABnzbd returned invalid JSON") from exc
        if isinstance(data, dict) and data.get("error"):
            raise DownloadClientError(f"SABnzbd error: {data['error']}")
        return data

    def test(self) -> dict:
        return {"version": self._request("version").get("version")}

    def add_url(
        self,
        url: str,
        category: str | None = None,
        save_path: str | None = None,
        info_hash: str | None = None,
        selection: TrackSelection | None = None,
    ) -> str:
        params = {"name": url}
        if category:
            params["cat"] = category
        if save_path:
            params["dir"] = save_path
        data = self._request("addurl", **params)
        nzo_ids = data.get("nzo_ids") or []
        if not nzo_ids:
            raise DownloadClientError("SABnzbd rejected the NZB")
        return nzo_ids[0]

    def remove(self, item_id: str, delete_files: bool) -> None:
        # A job is in one of the two lists; removing it from the other is a no-op.
        for mode in ("queue", "history"):
            self._request(mode, name="delete", value=item_id, del_files=int(delete_files))

    def completed_items(self, category: str | None = None) -> list[DownloadItem]:
        data = self._request("history", limit=200)
        slots = (data.get("history") or {}).get("slots") or []
        items: list[DownloadItem] = []
        for slot in slots:
            if slot.get("status") != "Completed":
                continue
            if category and slot.get("category") != category:
                continue
            path = (
                slot.get("storage")
                or slot.get("download_path")
                or slot.get("path")
                or ""
            )
            items.append(
                DownloadItem(
                    id=slot.get("nzo_id") or "",
                    name=slot.get("name") or "",
                    file_path=path,
                    category=slot.get("category"),
                    # ``size`` is display text such as "1.2 GB".
                    size=int(_as_float(slot.get("bytes"))),
                )
            )
        return items

    def queue_items(self, category: str | None = None) -> list[QueueItem]:
        queue = self._request("queue").get("queue") or {}
        items: list[QueueItem] = []
        for slot in queue.get("slots") or []:
            if category and slot.get("cat") != category:
                continue
            size = int(_as_float(slot.get("mb")) * _MB)
            left = int(_as_float(slot.get("mbleft")) * _MB)
            status = _QUEUE_STATES.get(slot.get("status") or "", "queued")
            downloading = status == "downloading"
            items.append(
                QueueItem(
                    id=slot.get("nzo_id") or "",
                    name=slot.get("filename") or "",
                    status=status,
                    progress=_as_float(slot.get("percentage")) / 100,
                    size=size,
                    downloaded=max(size - left, 0),
                    # SABnzbd downloads one job at a time and only reports the
                    # overall speed.
                    speed=int(_as_float(queue.get("kbpersec")) * 1024) if downloading else 0,
                    eta=_seconds(slot.get("timeleft")) if downloading else None,
                )
            )

        history = self._request("history", limit=200).get("history") or {}
        for slot in history.get("slots") or []:
            if category and slot.get("category") != category:
                continue
            size = int(_as_float(slot.get("bytes")))
            items.append(
                QueueItem(
                    id=slot.get("nzo_id") or "",
                    name=slot.get("name") or "",
                    status=_HISTORY_STATES.get(slot.get("status") or "", "checking"),
                    progress=1.0,
                    size=size,
                    downloaded=size,
                    message=slot.get("fail_message") or None,
                )
            )
        return items
