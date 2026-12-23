import pytest
from fastapi.testclient import TestClient

import app.services.library as library
from app.main import app
from app.services.musicbrainz import MusicBrainzError


class FakeMusicBrainzClient:
    def get_recording(self, mbid: str) -> dict:
        return {
            "id": mbid,
            "title": "Test Song",
            "artist-credit": [
                {
                    "artist": {
                        "id": "artist-1",
                        "name": "Test Artist",
                        "sort-name": "Artist, Test",
                    }
                }
            ],
            "isrcs": ["US1234567890"],
            "length": 200000,
            "releases": [
                {
                    "id": "release-1",
                    "title": "Test Album",
                    "date": "2020-05-01",
                    "release-group": {"primary-type": "Album"},
                    "track-count": 10,
                }
            ],
        }

    def get_release(self, mbid: str) -> dict:
        return {
            "id": mbid,
            "title": "Test Album",
            "date": "2020-05-01",
            "release-group": {"primary-type": "Album"},
            "media": [
                {
                    "position": 1,
                    "tracks": [
                        {"position": 3, "recording": {"id": "recording-1"}},
                    ],
                }
            ],
        }


@pytest.fixture
def fake_mb(monkeypatch: pytest.MonkeyPatch):
    client = FakeMusicBrainzClient()
    monkeypatch.setattr(library, "get_musicbrainz_client", lambda: client)
    return client


def _add(client: TestClient, recording: str = "recording-1", release: str = "release-1"):
    return client.post(
        "/api/v1/tracks",
        json={"recording_mbid": recording, "release_mbid": release},
    )


def test_add_track(fake_mb: FakeMusicBrainzClient) -> None:
    with TestClient(app) as client:
        response = _add(client)

    assert response.status_code == 200
    body = response.json()
    assert body["created"] is True
    track = body["track"]
    assert track["title"] == "Test Song"
    assert track["status"] == "wanted"
    assert track["isrc"] == "US1234567890"
    assert track["track_number"] == 3
    assert track["disc_number"] == 1
    assert track["artist"]["name"] == "Test Artist"
    assert track["album"]["title"] == "Test Album"
    assert track["album"]["year"] == 2020
    assert track["album"]["album_type"] == "Album"


def test_add_track_without_release(fake_mb: FakeMusicBrainzClient) -> None:
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/tracks",
            json={"recording_mbid": "recording-1", "release_mbid": None},
        )

    assert response.status_code == 200
    track = response.json()["track"]
    assert track["album"] is None
    assert track["track_number"] is None


def test_add_track_is_idempotent(fake_mb: FakeMusicBrainzClient) -> None:
    with TestClient(app) as client:
        first = _add(client)
        second = _add(client)

    assert first.json()["created"] is True
    assert second.json()["created"] is False


def test_list_and_get_and_delete_track(fake_mb: FakeMusicBrainzClient) -> None:
    with TestClient(app) as client:
        track_id = _add(client).json()["track"]["id"]

        listed = client.get("/api/v1/tracks")
        assert listed.status_code == 200
        assert len(listed.json()) == 1

        fetched = client.get(f"/api/v1/tracks/{track_id}")
        assert fetched.status_code == 200
        assert fetched.json()["id"] == track_id

        deleted = client.delete(f"/api/v1/tracks/{track_id}")
        assert deleted.status_code == 204
        assert client.get("/api/v1/tracks").json() == []

        missing = client.get(f"/api/v1/tracks/{track_id}")
        assert missing.status_code == 404


def test_add_track_bad_musicbrainz(monkeypatch: pytest.MonkeyPatch) -> None:
    class Failing:
        def get_recording(self, mbid: str) -> dict:
            raise MusicBrainzError("rate limited")

    monkeypatch.setattr(library, "get_musicbrainz_client", lambda: Failing())

    with TestClient(app) as client:
        response = _add(client)
    assert response.status_code == 502
    assert "rate limited" in response.json()["detail"]


def test_list_artists(fake_mb: FakeMusicBrainzClient) -> None:
    with TestClient(app) as client:
        _add(client)
        response = client.get("/api/v1/artists")

    assert response.status_code == 200
    assert [a["name"] for a in response.json()] == ["Test Artist"]
