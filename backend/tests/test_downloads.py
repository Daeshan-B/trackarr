import httpx
import pytest
from fastapi.testclient import TestClient

import app.services.downloads as downloads
from app.db.models import Artist, DownloadClient, Indexer, Release, Track
from app.db.session import SessionLocal
from app.main import app
from app.services.download_clients import (
    DownloadClientError,
    DownloadItem,
    QueueItem,
    TrackSelection,
)
from app.services.download_clients.qbittorrent import QbittorrentClient
from app.services.download_clients.sabnzbd import SabnzbdClient


@pytest.fixture(autouse=True)
def _clear_queue_cache():
    downloads._queue_clients.clear()
    downloads._queue_failures.clear()


class FakeResponse:
    def __init__(self, json_data):
        self.status_code = 200
        self.text = ""
        self._json = json_data

    def json(self):
        return self._json


def _client(**kwargs) -> DownloadClient:
    defaults = {"type": "qbittorrent", "name": "Qbit", "host": "localhost", "api_key": "k"}
    return DownloadClient(**{**defaults, "category": "trackarr", "enabled": True, **kwargs})


def _add_client(**kwargs) -> None:
    db = SessionLocal()
    db.add(_client(**kwargs))
    db.commit()


def _add_release(download_id: str, download_status: str = "queued") -> None:
    db = SessionLocal()
    artist = Artist(name="Radiohead")
    indexer = Indexer(name="Idx", url="http://x")
    db.add_all([artist, indexer])
    db.flush()
    track = Track(artist_id=artist.id, title="Karma Police", status="wanted")
    db.add(track)
    db.flush()
    db.add(
        Release(
            track_id=track.id,
            indexer_id=indexer.id,
            title="OK Computer",
            download_id=download_id,
            download_status=download_status,
        )
    )
    db.commit()


class FakeImpl:
    built = 0
    calls = 0
    result: list | Exception = []

    def __init__(self, client):
        type(self).built += 1
        self.client = client

    def queue_items(self, category=None):
        type(self).calls += 1
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.fixture
def fake_impl(monkeypatch: pytest.MonkeyPatch):
    impl = type("Impl", (FakeImpl,), {})
    monkeypatch.setattr(downloads, "build_client", impl)
    return impl


def test_qbittorrent_queue_items() -> None:
    torrents = [
        {
            "hash": "h1",
            "name": "Album",
            "state": "downloading",
            "progress": 0.25,
            "size": 1000,
            "completed": 250,
            "dlspeed": 50,
            "eta": 15,
            "num_seeds": 4,
            "num_leechs": 2,
        },
        {"hash": "h2", "state": "stalledDL", "progress": 0.1, "eta": 8640000},
        {"hash": "h3", "state": "stoppedUP", "progress": 1},
        {"hash": "h4", "state": "missingFiles", "progress": 0},
        {"hash": "h5", "state": "somethingNew", "progress": 1},
    ]
    impl = QbittorrentClient(_client())

    class Http:
        def get(self, path, params=None):
            assert params == {"category": "trackarr"}
            return FakeResponse(torrents)

    impl._http = Http()
    items = impl.queue_items("trackarr")

    assert items[0] == QueueItem(
        id="h1",
        name="Album",
        status="downloading",
        progress=0.25,
        size=1000,
        downloaded=250,
        speed=50,
        eta=15,
        seeds=4,
        peers=2,
    )
    assert [item.status for item in items[1:]] == ["stalled", "completed", "error", "completed"]
    assert items[1].eta is None
    assert items[3].message


def test_qbittorrent_reports_seeding() -> None:
    impl = QbittorrentClient(_client())
    torrents = [
        {
            "hash": "a",
            "state": "uploading",
            "progress": 1,
            "upspeed": 10,
            "uploaded": 500,
            "ratio": 0.5,
        },
        {"hash": "b", "state": "stalledUP", "progress": 1},
        {"hash": "c", "state": "stoppedUP", "progress": 1},
        {"hash": "d", "state": "downloading", "progress": 0.5, "upspeed": 10},
    ]

    class Http:
        def get(self, path, params=None):
            return FakeResponse(torrents)

    impl._http = Http()
    items = impl.queue_items()
    assert [item.seeding for item in items] == [True, True, False, False]
    assert (items[0].upload_speed, items[0].uploaded, items[0].ratio) == (10, 500, 0.5)


def test_qbittorrent_connection_failure_is_a_client_error() -> None:
    impl = QbittorrentClient(_client())

    class Http:
        def get(self, path, params=None):
            raise httpx.ConnectError("refused")

    impl._http = Http()
    with pytest.raises(DownloadClientError, match="connection failed"):
        impl.queue_items()


def test_sabnzbd_queue_and_history() -> None:
    impl = SabnzbdClient(_client(type="sabnzbd"))
    responses = {
        "queue": {
            "queue": {
                "kbpersec": "100.0",
                "slots": [
                    {
                        "nzo_id": "S1",
                        "filename": "Song",
                        "status": "Downloading",
                        "cat": "trackarr",
                        "percentage": "50",
                        "mb": "10.0",
                        "mbleft": "5.0",
                        "timeleft": "0:01:05",
                    },
                    {"nzo_id": "S2", "status": "Downloading", "cat": "tv"},
                ],
            }
        },
        "history": {
            "history": {
                "slots": [
                    {
                        "nzo_id": "S3",
                        "name": "Bad",
                        "status": "Failed",
                        "category": "trackarr",
                        "size": "1.2 GB",
                        "bytes": 1200,
                        "fail_message": "Out of retention",
                    },
                    {
                        "nzo_id": "S4",
                        "name": "Done",
                        "status": "Completed",
                        "category": "trackarr",
                        "size": "1.2 GB",
                        "bytes": 1200,
                    },
                    {"nzo_id": "S5", "status": "Extracting", "category": "trackarr"},
                ]
            }
        },
    }

    class Http:
        def get(self, path, params=None):
            return FakeResponse(responses[params["mode"]])

    impl._http = Http()
    items = impl.queue_items("trackarr")

    assert [(item.id, item.status) for item in items] == [
        ("S1", "downloading"),
        ("S3", "error"),
        ("S4", "completed"),
        ("S5", "checking"),
    ]
    assert items[0].progress == 0.5
    assert items[0].downloaded == 5 * 1024 * 1024
    assert items[0].speed == 102400
    assert items[0].eta == 65
    assert items[1].message == "Out of retention"
    assert impl.completed_items("trackarr")[0].size == 1200


def test_downloads_api_links_tracks_and_reuses_connection(fake_impl) -> None:
    _add_client()
    _add_release("h1")
    fake_impl.result = [
        QueueItem(id="h1", name="OK Computer", status="downloading", progress=0.5),
        QueueItem(id="h2", name="Unknown", status="completed", progress=1),
    ]

    with TestClient(app) as client:
        body = client.get("/api/v1/downloads").json()
        client.get("/api/v1/downloads")

    assert body["clients"] == 1
    assert body["errors"] == []
    assert body["items"][0]["tracks"][0]["title"] == "Karma Police"
    assert body["items"][0]["tracks"][0]["artist"]["name"] == "Radiohead"
    assert body["items"][0]["client"] == "Qbit"
    assert body["items"][1]["tracks"] == []
    assert body["items"][1]["status"] == "completed"
    assert (fake_impl.built, fake_impl.calls) == (1, 2)


def test_downloads_api_marks_imported(fake_impl) -> None:
    _add_client()
    _add_release("h1", download_status="imported")
    fake_impl.result = [QueueItem(id="h1", name="OK Computer", status="completed", progress=1)]

    with TestClient(app) as client:
        assert client.get("/api/v1/downloads").json()["items"][0]["status"] == "imported"


def test_downloads_api_reports_and_backs_off_failing_client(fake_impl) -> None:
    _add_client()
    fake_impl.result = DownloadClientError("login failed")

    with TestClient(app) as client:
        for _ in range(3):
            response = client.get("/api/v1/downloads")
            assert response.status_code == 200
            assert response.json()["errors"] == [{"client": "Qbit", "message": "login failed"}]
    assert fake_impl.calls == 1


def test_downloads_api_without_clients() -> None:
    with TestClient(app) as client:
        assert client.get("/api/v1/downloads").json() == {"clients": 0, "items": [], "errors": []}


class HeldQbit:
    """qBittorrent holding one album whose file list arrives late."""

    def __init__(self, start_status=200):
        self.torrents: list[dict] = []
        self.files: list[dict] = []
        self.visible = True
        self.start_status = start_status
        self.posts: list[tuple[str, dict]] = []

    def get(self, path, params=None):
        params = params or {}
        if path.endswith("/files"):
            return FakeResponse(self.files)
        found = self.torrents if self.visible else []
        if "hashes" in params:
            found = [item for item in found if item["hash"] == params["hashes"]]
        if "tag" in params:
            found = [item for item in found if params["tag"] in item["tags"]]
        return FakeResponse(found)

    def post(self, path, data=None, **kwargs):
        action = path.rsplit("/", 1)[1]
        self.posts.append((action, data))
        response = FakeResponse({})
        if action == "add":
            self.torrents.append({"hash": "h1", "tags": data.get("tags", "")})
        if action == "start":
            response.status_code = self.start_status
        return response

    def actions(self):
        return [action for action, _ in self.posts]


ALBUM_FILES = [
    {"index": 0, "name": "Album/05. Let Down.flac"},
    {"index": 1, "name": "Album/06. Karma Police.flac"},
    {"index": 2, "name": "Album/07. Fitter Happier.flac"},
]


@pytest.fixture
def held(monkeypatch: pytest.MonkeyPatch):
    http = HeldQbit()

    def build(client):
        impl = QbittorrentClient(client)
        impl._http = http
        return impl

    monkeypatch.setattr(downloads, "build_client", build)
    return http


def _send(db) -> Release:
    release = db.query(Release).one()
    release.download_url = "http://prowlarr/download"
    db.commit()
    assert downloads.send_release(db, release) == "Qbit"
    return release


@pytest.mark.parametrize("visible", [True, False])
def test_track_is_picked_once_file_list_arrives(held, visible) -> None:
    _add_client()
    _add_release("")
    held.visible = visible
    db = SessionLocal()
    release = _send(db)

    assert release.download_status == "selecting"
    assert held.posts[0][1]["stopCondition"] == "MetadataReceived"
    assert downloads.finish_selections(db) is None
    assert held.actions() == ["add"]

    held.visible = True
    held.files = ALBUM_FILES
    assert downloads.finish_selections(db) == {"selected": 1, "waiting": 0}
    assert (release.download_id, release.download_status) == ("h1", "queued")
    assert held.actions() == ["add", "filePrio", "filePrio", "start", "deleteTags"]
    assert held.posts[1][1] == {"hash": "h1", "id": "0|2", "priority": 0}
    assert held.posts[2][1] == {"hash": "h1", "id": "1", "priority": 1}
    assert downloads.finish_selections(db) is None


def test_track_is_picked_immediately_when_files_are_known(held) -> None:
    _add_client()
    _add_release("")
    held.files = ALBUM_FILES
    assert _send(SessionLocal()).download_status == "queued"
    assert "start" in held.actions()


def test_failed_start_is_retried(held) -> None:
    _add_client()
    _add_release("")
    held.files = ALBUM_FILES
    held.start_status = 500
    db = SessionLocal()
    release = _send(db)
    assert release.download_status == "selecting"

    held.start_status = 200
    downloads.finish_selections(db)
    assert release.download_status == "queued"


def test_unidentified_track_starts_full_release() -> None:
    http = HeldQbit(start_status=404)
    http.torrents = [{"hash": "h1", "tags": ""}]
    http.files = ALBUM_FILES
    impl = QbittorrentClient(_client())
    impl._http = http
    assert impl.select_track("h1", TrackSelection(title="Something Else")) == "h1"
    assert http.actions() == ["start", "resume"]


def test_held_download_is_not_shown_as_paused(fake_impl) -> None:
    _add_client()
    _add_release("h1", download_status="selecting")
    fake_impl.result = [QueueItem(id="h1", name="Album", status="paused")]
    with TestClient(app) as client:
        assert client.get("/api/v1/downloads").json()["items"][0]["status"] == "metadata"


def test_unidentified_track_skips_non_audio_files() -> None:
    http = HeldQbit()
    http.torrents = [{"hash": "h1", "tags": "trackarr-x"}]
    http.files = [*ALBUM_FILES, {"index": 3, "name": "Album/booklet.pdf"}]
    impl = QbittorrentClient(_client())
    impl._http = http
    impl.select_track("h1", TrackSelection(title="Something Else"))
    assert http.posts[0] == ("filePrio", {"hash": "h1", "id": "3", "priority": 0})


@pytest.mark.parametrize(
    ("path", "remote", "expected"),
    [
        ("/Users/me/dl/Album/1.mp3", "/Users/me/dl", "/downloads/Album/1.mp3"),
        ("/Users/me/dl/Album", "/Users/me/dl/", "/downloads/Album"),
        ("/Users/me/dl-old/Album", "/Users/me/dl", "/Users/me/dl-old/Album"),
        ("D:\\\\Music\\\\Album", "D:\\\\Music", "/downloads/Album"),
        ("/downloads/Album", None, "/downloads/Album"),
    ],
)
def test_to_local_path(path, remote, expected) -> None:
    path = path.replace("\\\\", "\\")
    remote = remote and remote.replace("\\\\", "\\")
    assert downloads.to_local_path(path, remote, "/downloads") == expected


def test_remote_path_is_sent_and_translated_back(held, fake_impl, monkeypatch) -> None:
    _add_client(remote_path="/Users/me/dl")
    _add_release("")

    def build(client):
        impl = QbittorrentClient(client)
        impl._http = held
        return impl

    monkeypatch.setattr(downloads, "build_client", build)
    db = SessionLocal()
    _send(db)
    assert held.posts[0][1]["savepath"] == "/Users/me/dl"

    fake_impl.completed_items = lambda self, category=None: [
        DownloadItem("h1", "Album", "/Users/me/dl/Album", "trackarr", 1)
    ]
    monkeypatch.setattr(downloads, "build_client", fake_impl)
    local = str(downloads.settings_service.get_effective_settings(db).download_dir)
    assert downloads.scan_download_clients(db)[0].file_path == f"{local}/Album"
