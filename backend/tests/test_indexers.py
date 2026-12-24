import pytest
from fastapi.testclient import TestClient

import app.services.indexers as indexer_service
import app.services.library as library
from app.main import app
from app.services.torznab import TorznabError


class FakeMusicBrainz:
    def get_recording(self, mbid: str) -> dict:
        return {
            "id": mbid,
            "title": "Test Song",
            "artist-credit": [
                {"artist": {"id": "artist-1", "name": "Test Artist", "sort-name": "Artist, Test"}}
            ],
            "isrcs": [],
            "length": 200000,
            "releases": [],
        }

    def get_release(self, mbid: str) -> dict:
        return {
            "id": mbid,
            "title": "Test Album",
            "date": "2020-05-01",
            "release-group": {"primary-type": "Album"},
            "media": [],
        }


def _release(title: str, seeders: int, size: int, info_hash: str) -> dict:
    return {
        "title": title,
        "guid": f"guid-{info_hash}",
        "download_url": f"https://example.com/{info_hash}",
        "info_hash": info_hash,
        "size": size,
        "seeders": seeders,
        "leechers": 1,
        "published_at": None,
        "quality": "FLAC",
    }


class FakeTorznab:
    def __init__(self, base_url: str, api_key: str | None = None, timeout: float = 30.0):
        self.base_url = base_url
        self.api_key = api_key

    def caps(self) -> dict:
        return {
            "server": "FakeIndexer",
            "limits": {"max": 100, "default": 25},
            "categories": [{"id": 3000, "name": "Audio"}],
            "search": {"search": {"available": "yes", "supported_params": ["q", "cat"]}},
        }

    def search(
        self, query: str, categories: list[int] | None = None, limit: int = 100
    ) -> list[dict]:
        return [
            _release("Test Artist - Test Song [FLAC]", 10, 1000, "aaa"),
            _release("Test Artist - Test Song [MP3 320]", 20, 500, "bbb"),
        ]

    def close(self) -> None:
        pass


class FailingTorznab(FakeTorznab):
    def search(self, query, categories=None, limit=100):
        raise TorznabError("boom")


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(library, "get_musicbrainz_client", lambda: FakeMusicBrainz())
    monkeypatch.setattr(indexer_service, "TorznabClient", FakeTorznab)


def _add_track(client: TestClient) -> int:
    response = client.post(
        "/api/v1/tracks",
        json={"recording_mbid": "recording-1", "release_mbid": "release-1"},
    )
    assert response.status_code == 200
    return response.json()["track"]["id"]


def _add_indexer(client: TestClient) -> int:
    response = client.post(
        "/api/v1/indexers",
        json={"name": "Fake", "url": "http://indexer.example/api", "api_key": "secret"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_indexer_crud_and_test(env: None) -> None:
    with TestClient(app) as client:
        indexer_id = _add_indexer(client)

        listed = client.get("/api/v1/indexers")
        assert listed.status_code == 200
        assert listed.json()[0]["name"] == "Fake"
        assert listed.json()[0]["has_api_key"] is True
        assert "api_key" not in listed.json()[0]

        tested = client.post(f"/api/v1/indexers/{indexer_id}/test")
        assert tested.status_code == 200
        assert tested.json()["server"] == "FakeIndexer"

        updated = client.put(
            f"/api/v1/indexers/{indexer_id}", json={"name": "Renamed", "api_key": None}
        )
        assert updated.status_code == 200
        assert updated.json()["name"] == "Renamed"
        assert updated.json()["has_api_key"] is False

        deleted = client.delete(f"/api/v1/indexers/{indexer_id}")
        assert deleted.status_code == 204
        assert client.get("/api/v1/indexers").json() == []


def test_search_track_uses_global_categories(env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[int] | None] = []

    class CapturingTorznab:
        def __init__(self, base_url, api_key=None, timeout=30.0):
            pass

        def search(self, query, categories=None, limit=100):
            calls.append(categories)
            return []

        def close(self):
            pass

    monkeypatch.setattr(indexer_service, "TorznabClient", CapturingTorznab)

    with TestClient(app) as client:
        track_id = _add_track(client)
        _add_indexer(client)
        updated = client.put("/api/v1/settings", json={"categories": "3000,3040"})
        assert updated.status_code == 200

        response = client.post(f"/api/v1/tracks/{track_id}/search")
        assert response.status_code == 200
        # The configured categories are used first; a broad retry may follow.
        assert calls[0] == [3000, 3040]


def test_indexer_config_test_does_not_save(env: None) -> None:
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/indexers/test",
            json={"name": "Fake", "url": "http://indexer.example/api", "api_key": "secret"},
        )
        assert response.status_code == 200
        assert response.json()["server"] == "FakeIndexer"
        assert client.get("/api/v1/indexers").json() == []


def test_search_track_returns_sorted_releases(env: None) -> None:
    with TestClient(app) as client:
        track_id = _add_track(client)
        _add_indexer(client)

        response = client.post(f"/api/v1/tracks/{track_id}/search")
        assert response.status_code == 200
        body = response.json()
        assert body["errors"] == []
        releases = body["releases"]
        assert len(releases) == 2
        # Highest seeders first.
        assert releases[0]["seeders"] == 20
        assert releases[0]["indexer"]["name"] == "Fake"
        assert releases[0]["quality"] == "FLAC"


def test_search_refreshes_existing_releases(env: None) -> None:
    """Re-searching must return the same releases, not an empty list."""
    with TestClient(app) as client:
        track_id = _add_track(client)
        _add_indexer(client)

        first = client.post(f"/api/v1/tracks/{track_id}/search").json()
        second = client.post(f"/api/v1/tracks/{track_id}/search").json()
        assert len(first["releases"]) == 2
        assert len(second["releases"]) == 2
        assert {r["id"] for r in first["releases"]} == {r["id"] for r in second["releases"]}


def test_search_updates_existing_release_stats(env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    class MutableTorznab:
        seeders = 5

        def __init__(self, base_url, api_key=None, timeout=30.0):
            pass

        def search(self, query, categories=None, limit=100):
            return [_release("Test Artist - Test Song [FLAC]", self.seeders, 1000, "aaa")]

        def close(self):
            pass

    monkeypatch.setattr(indexer_service, "TorznabClient", MutableTorznab)

    with TestClient(app) as client:
        track_id = _add_track(client)
        _add_indexer(client)

        first = client.post(f"/api/v1/tracks/{track_id}/search").json()["releases"]
        MutableTorznab.seeders = 42
        second = client.post(f"/api/v1/tracks/{track_id}/search").json()["releases"]

        assert first[0]["id"] == second[0]["id"]
        assert second[0]["seeders"] == 42


def test_search_falls_back_to_title_only(env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []

    class TitleOnlyTorznab:
        def __init__(self, base_url, api_key=None, timeout=30.0):
            pass

        def search(self, query, categories=None, limit=100):
            seen.append(query)
            if query == "Test Song":
                return [_release("Test Artist - Test Song [FLAC]", 10, 1000, "aaa")]
            return []

        def close(self):
            pass

    monkeypatch.setattr(indexer_service, "TorznabClient", TitleOnlyTorznab)

    with TestClient(app) as client:
        track_id = _add_track(client)
        _add_indexer(client)

        releases = client.post(f"/api/v1/tracks/{track_id}/search").json()["releases"]
        assert len(releases) == 1
        # Album attempt first, then artist+title, then the title-only fallback.
        assert "Test Artist Test Album" in seen
        assert "Test Artist Test Song" in seen
        assert "Test Song" in seen


def test_search_falls_back_without_categories(env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[list[int] | None] = []

    class CategorySensitiveTorznab:
        def __init__(self, base_url, api_key=None, timeout=30.0):
            pass

        def search(self, query, categories=None, limit=100):
            seen.append(categories)
            if categories:
                return []
            return [_release("Test Artist - Test Song [FLAC]", 10, 1000, "aaa")]

        def close(self):
            pass

    monkeypatch.setattr(indexer_service, "TorznabClient", CategorySensitiveTorznab)

    with TestClient(app) as client:
        track_id = _add_track(client)
        _add_indexer(client)
        client.put("/api/v1/settings", json={"categories": "3000,3040"})

        releases = client.post(f"/api/v1/tracks/{track_id}/search").json()["releases"]
        assert len(releases) == 1
        assert seen[0] == [3000, 3040]
        assert None in seen


def test_search_reports_indexer_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(library, "get_musicbrainz_client", lambda: FakeMusicBrainz())
    monkeypatch.setattr(indexer_service, "TorznabClient", FailingTorznab)

    with TestClient(app) as client:
        track_id = _add_track(client)
        _add_indexer(client)

        response = client.post(f"/api/v1/tracks/{track_id}/search")
        assert response.status_code == 200
        assert response.json()["releases"] == []
        assert "boom" in response.json()["errors"][0]


def test_search_filters_unrelated_title_matches(env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """A title-only fallback must not return "Test Songify" for "Test Song"."""

    class NoisyTorznab:
        def __init__(self, base_url, api_key=None, timeout=30.0):
            pass

        def search(self, query, categories=None, limit=100):
            return [
                _release("Test Songify - Unrelated [MP3]", 100, 1000, "junk"),
                _release("Test Artist - Test Song [FLAC]", 5, 1000, "good"),
            ]

        def close(self):
            pass

    monkeypatch.setattr(indexer_service, "TorznabClient", NoisyTorznab)

    with TestClient(app) as client:
        track_id = _add_track(client)
        _add_indexer(client)

        releases = client.post(f"/api/v1/tracks/{track_id}/search").json()["releases"]
        assert [release["title"] for release in releases] == ["Test Artist - Test Song [FLAC]"]


def test_search_title_fallback_requires_artist(env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """When falling back to title-only, an unrelated artist is not a match."""

    class OtherArtistTorznab:
        def __init__(self, base_url, api_key=None, timeout=30.0):
            pass

        def search(self, query, categories=None, limit=100):
            if query == "Test Song":
                return [_release("Other Artist - Test Song [FLAC]", 100, 1000, "junk")]
            return []

        def close(self):
            pass

    monkeypatch.setattr(indexer_service, "TorznabClient", OtherArtistTorznab)

    with TestClient(app) as client:
        track_id = _add_track(client)
        _add_indexer(client)

        releases = client.post(f"/api/v1/tracks/{track_id}/search").json()["releases"]
        assert releases == []


def test_auto_search_grabs_best_release(env: None) -> None:
    with TestClient(app) as client:
        track_id = _add_track(client)
        _add_indexer(client)

        response = client.post(f"/api/v1/tracks/{track_id}/auto-search")
        assert response.status_code == 200
        body = response.json()
        assert body["found"] == 2
        assert body["grabbed"] == 1
        assert body["release"] is not None
        assert "Grab" in body["message"]


def test_search_prefers_album_release(env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """An album torrent that doesn't mention the track title still matches."""

    class AlbumTorznab:
        def __init__(self, base_url, api_key=None, timeout=30.0):
            pass

        def search(self, query, categories=None, limit=100):
            if query == "Test Artist Test Album":
                return [_release("Test Artist - Test Album [FLAC]", 10, 1000, "album")]
            return []

        def close(self):
            pass

    monkeypatch.setattr(indexer_service, "TorznabClient", AlbumTorznab)

    with TestClient(app) as client:
        track_id = _add_track(client)
        _add_indexer(client)

        releases = client.post(f"/api/v1/tracks/{track_id}/search").json()["releases"]
        assert [release["title"] for release in releases] == ["Test Artist - Test Album [FLAC]"]


def test_test_all_indexers(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.db.models import Indexer
    from app.db.session import SessionLocal

    class FakeClient:
        def __init__(self, url, api_key=None):
            self.url = url

        def caps(self):
            if "bad" in self.url:
                raise TorznabError("down")
            return {"server": "ok"}

        def close(self):
            pass

    monkeypatch.setattr(indexer_service, "TorznabClient", FakeClient)
    db = SessionLocal()
    db.add_all(
        [
            Indexer(name="Good", url="http://good", enabled=True),
            Indexer(name="Bad", url="http://bad", enabled=True),
            Indexer(name="Off", url="http://off", enabled=False),
        ]
    )
    db.commit()

    result = indexer_service.test_all_indexers(db)
    assert (result["ok"], result["failed"]) == (1, 1)
    assert {r["name"] for r in result["results"]} == {"Good", "Bad"}
    by_name = {r["name"]: r for r in result["results"]}
    assert by_name["Good"]["ok"] and by_name["Good"]["error"] is None
    assert not by_name["Bad"]["ok"] and by_name["Bad"]["error"] == "down"


def test_grab_records_the_user(env: None) -> None:
    with TestClient(app) as client:
        track_id = _add_track(client)
        _add_indexer(client)
        release_id = client.post(f"/api/v1/tracks/{track_id}/search").json()["releases"][0]["id"]
        client.post(f"/api/v1/tracks/{track_id}/grab", json={"release_id": release_id})

        history = client.get("/api/v1/history").json()
        assert history[0]["user"]["username"] == "tester"


def test_grab_release(env: None) -> None:
    with TestClient(app) as client:
        track_id = _add_track(client)
        _add_indexer(client)
        release_id = client.post(f"/api/v1/tracks/{track_id}/search").json()["releases"][0]["id"]

        response = client.post(f"/api/v1/tracks/{track_id}/grab", json={"release_id": release_id})
        assert response.status_code == 200
        assert response.json()["release"]["grabbed"] is True
        assert "download client" in response.json()["message"]


def test_grab_unknown_release(env: None) -> None:
    with TestClient(app) as client:
        track_id = _add_track(client)
        response = client.post(f"/api/v1/tracks/{track_id}/grab", json={"release_id": 9999})
        assert response.status_code == 404
