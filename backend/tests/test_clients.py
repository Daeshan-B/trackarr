import base64

import pytest
from fastapi.testclient import TestClient

import app.services.downloads as downloads
from app.db.models import DownloadClient
from app.db.session import SessionLocal
from app.main import app
from app.services import clients
from app.services.download_clients.qbittorrent import (
    QbittorrentClient,
    _add_accepted,
    _magnet_hash,
)
from app.services.download_clients.sabnzbd import SabnzbdClient


class FakeResponse:
    def __init__(self, status_code=200, text="", json_data=None, headers=None):
        self.status_code = status_code
        self.text = text
        self._json = json_data
        self.headers = headers or {}

    def json(self):
        return self._json


class FakeQbitHttp:
    def __init__(self):
        self.calls = []
        self.torrents = [
            {
                "hash": "h1",
                "name": "Album",
                "progress": 1.0,
                "save_path": "/downloads",
                "content_path": "/downloads/Album",
                "category": "trackarr",
                "size": 1000,
            }
        ]

    def post(self, path, data=None, **kwargs):
        self.calls.append(("POST", path, data))
        if path.endswith("/auth/login"):
            return FakeResponse(200, "Ok.")
        if path.endswith("/torrents/add"):
            self.torrents.append({**self.torrents[0], "hash": "h2"})
            return FakeResponse(200, "Ok.")
        return FakeResponse(404, "")

    def get(self, path, params=None):
        self.calls.append(("GET", path, params))
        if path.endswith("/app/version"):
            return FakeResponse(200, "v4.6.0", headers={"content-type": "application/json"})
        if path.endswith("/torrents/info"):
            return FakeResponse(200, json_data=self.torrents)
        return FakeResponse(404, "")


class FakeSabHttp:
    def __init__(self):
        self.calls = []

    def get(self, path, params=None):
        self.calls.append(("GET", path, params))
        params = params or {}
        mode = params.get("mode")
        if mode == "version":
            return FakeResponse(200, json_data={"version": "4.1.0"})
        if mode == "addurl":
            return FakeResponse(200, json_data={"nzo_ids": ["SAB1"]})
        if mode == "history":
            return FakeResponse(
                200,
                json_data={
                    "history": {
                        "slots": [
                            {
                                "nzo_id": "SAB1",
                                "name": "Song",
                                "status": "Completed",
                                "category": "trackarr",
                                "size": 2000,
                                "storage": "/downloads/Song",
                            }
                        ]
                    }
                },
            )
        return FakeResponse(200, json_data={})


def _client(**kwargs) -> DownloadClient:
    defaults = {
        "type": "qbittorrent",
        "name": "Qbit",
        "host": "localhost",
        "port": 8080,
        "username": "user",
        "password": "pass",
        "category": "trackarr",
        "enabled": True,
    }
    defaults.update(kwargs)
    return DownloadClient(**defaults)


def test_qbittorrent_test_and_completed_items() -> None:
    impl = QbittorrentClient(_client())
    fake = FakeQbitHttp()
    impl._http = fake

    assert impl.test() == {"version": "4.6.0"}
    items = impl.completed_items(category="trackarr")
    assert len(items) == 1
    assert items[0].id == "h1"
    assert items[0].file_path == "/downloads/Album"


def test_qbittorrent_add_url_returns_new_hash() -> None:
    impl = QbittorrentClient(_client())
    fake = FakeQbitHttp()
    impl._http = fake

    assert impl.add_url("https://example.com/a.torrent", category="trackarr") == "h2"


def test_qbittorrent_login_failure() -> None:
    impl = QbittorrentClient(_client())

    class BadHttp:
        def post(self, path, data=None, **kwargs):
            return FakeResponse(200, "Fails.")

    impl._http = BadHttp()
    from app.services.download_clients.base import DownloadClientError

    with pytest.raises(DownloadClientError):
        impl.test()


def test_qbittorrent_login_accepts_204() -> None:
    """qBittorrent 5.2+ returns 204 No Content on a successful login."""
    impl = QbittorrentClient(_client())

    class V52Http:
        def post(self, path, data=None, **kwargs):
            return FakeResponse(204, "")

        def get(self, path, params=None):
            return FakeResponse(200, "v5.2.3", headers={"content-type": "application/json"})

    impl._http = V52Http()
    assert impl.test() == {"version": "5.2.3"}


def test_qbittorrent_add_receipts() -> None:
    """qBittorrent >= 5.2 returns a JSON receipt instead of 'Ok.'."""
    # 200 with successes is accepted.
    assert _add_accepted(
        FakeResponse(
            200,
            '{"added_torrent_ids":["h2"],"failure_count":0,"pending_count":0,"success_count":1}',
        )
    )[0]
    # 202 with a pending count means accepted but still fetching metadata.
    assert _add_accepted(
        FakeResponse(
            202,
            '{"added_torrent_ids":[],"failure_count":0,"pending_count":1,"success_count":0}',
        )
    )[0]
    # 409 (all failed) and an all-zero receipt are rejections.
    assert not _add_accepted(FakeResponse(409, "Failed to add torrent. Reason: duplicate"))[0]
    assert not _add_accepted(
        FakeResponse(
            200,
            '{"added_torrent_ids":[],"failure_count":3,"pending_count":0,"success_count":0}',
        )
    )[0]
    # Legacy responses still work.
    assert _add_accepted(FakeResponse(200, "Ok."))[0]
    assert not _add_accepted(FakeResponse(200, "Fails."))[0]


def test_qbittorrent_add_pending_returns_magnet_hash() -> None:
    """A 202 pending add is not in torrents/info yet; use the magnet hash."""
    impl = QbittorrentClient(_client())

    class PendingHttp(FakeQbitHttp):
        def post(self, path, data=None, **kwargs):
            if path.endswith("/torrents/add"):
                self.calls.append(("POST", path, data))
                return FakeResponse(
                    202,
                    '{"added_torrent_ids":[],"failure_count":0,'
                    '"pending_count":1,"success_count":0}',
                )
            return super().post(path, data=data, **kwargs)

    impl._http = PendingHttp()
    info_hash = "ABCDEF1234" * 4
    magnet = f"magnet:?xt=urn:btih:{info_hash}&dn=Album"
    assert impl.add_url(magnet, category="trackarr") == info_hash.lower()


def test_magnet_hash_formats() -> None:
    info_hash = "a88fda5954e89178c372716a6a78b8180ed4dad3"
    short = base64.b32encode(bytes.fromhex(info_hash)).decode()
    assert _magnet_hash(f"magnet:?xt=urn:btih:{info_hash.upper()}&dn=x") == info_hash
    assert _magnet_hash(f"magnet:?xt=urn:btih:{short}") == info_hash
    assert _magnet_hash("magnet:?xt=urn:btih:abc123") == ""
    assert _magnet_hash("http://example.com/file.torrent") == ""


def test_expired_session_signs_in_again() -> None:
    impl = QbittorrentClient(_client())
    replies = [FakeResponse(403), FakeResponse(200, "Ok."), FakeResponse(200)]
    paths = []

    class Http:
        def post(self, path, **kwargs):
            paths.append(path)
            return replies.pop(0)

    impl._http = Http()
    impl._authenticated = True
    impl.remove("h1", delete_files=False)
    assert paths == ["/api/v2/torrents/delete", "/api/v2/auth/login", "/api/v2/torrents/delete"]


def test_torrents_being_moved_are_not_complete_yet() -> None:
    impl = QbittorrentClient(_client(api_key="k"))
    impl._http = FakeQbitHttp()
    impl._http.torrents[0]["state"] = "moving"
    assert impl.completed_items() == []


def test_testing_an_edited_client_uses_the_saved_password(monkeypatch) -> None:
    tried = []

    class Impl:
        def __init__(self, client):
            tried.append((client.host, client.password))

        def test(self):
            return {"version": "5"}

    monkeypatch.setattr(clients, "build_client", Impl)
    db = SessionLocal()
    db.add(_client())
    db.commit()
    client_id = db.query(DownloadClient).one().id
    form = {"type": "qbittorrent", "name": "Qbit", "host": "elsewhere"}
    url = "/api/v1/download-clients/test"
    with TestClient(app) as http:
        http.post(url, params={"client_id": client_id}, json=form)
        http.post(url, params={"client_id": client_id}, json={**form, "password": "new"})
        http.post(url, json=form)
    assert tried == [("elsewhere", "pass"), ("elsewhere", "new"), ("elsewhere", None)]


def test_sabnzbd_test_add_and_completed() -> None:
    impl = SabnzbdClient(_client(type="sabnzbd", api_key="secret"))
    fake = FakeSabHttp()
    impl._http = fake

    assert impl.test() == {"version": "4.1.0"}
    assert impl.add_url("https://example.com/a.nzb", category="trackarr") == "SAB1"
    items = impl.completed_items(category="trackarr")
    assert len(items) == 1
    assert items[0].id == "SAB1"
    assert items[0].file_path == "/downloads/Song"


def test_send_release_without_client() -> None:
    db = SessionLocal()
    release = type("Release", (), {"download_url": "https://x", "id": 1, "track_id": None})()
    assert downloads.send_release(db, release) == "no_client"


def test_download_client_crud_and_test_api(monkeypatch: pytest.MonkeyPatch) -> None:
    created = {"version": "4.6.0"}
    fake_impl = type("Impl", (), {"test": lambda self: created})()
    monkeypatch.setattr("app.services.clients.build_client", lambda client: fake_impl)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/download-clients",
            json={"type": "qbittorrent", "name": "Qbit", "host": "localhost", "port": 8080},
        )
        assert response.status_code == 201
        body = response.json()
        assert body["name"] == "Qbit"
        assert "password" not in body
        assert "api_key" not in body

        client_id = body["id"]
        tested = client.post(f"/api/v1/download-clients/{client_id}/test")
        assert tested.status_code == 200
        assert tested.json()["version"] == "4.6.0"

        updated = client.put(
            f"/api/v1/download-clients/{client_id}", json={"name": "Renamed", "enabled": False}
        )
        assert updated.json()["name"] == "Renamed"
        assert updated.json()["enabled"] is False

        deleted = client.delete(f"/api/v1/download-clients/{client_id}")
        assert deleted.status_code == 204


def test_download_client_config_test_does_not_save(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created = {"version": "4.6.0"}
    fake_impl = type("Impl", (), {"test": lambda self: created})()
    monkeypatch.setattr("app.services.clients.build_client", lambda client: fake_impl)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/download-clients/test",
            json={"type": "qbittorrent", "name": "Qbit", "host": "localhost", "port": 8080},
        )
        assert response.status_code == 200
        assert response.json()["version"] == "4.6.0"
        assert client.get("/api/v1/download-clients").json() == []
