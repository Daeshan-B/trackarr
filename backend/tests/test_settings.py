import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_get_and_update_settings() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/settings")
        assert response.status_code == 200
        assert response.json()["import_mode"] == "copy"

        updated = client.put("/api/v1/settings", json={"min_seeders": 5, "auto_grab": True})
        assert updated.status_code == 200
        assert updated.json()["min_seeders"] == 5
        assert updated.json()["auto_grab"] is True

        assert client.get("/api/v1/settings").json()["min_seeders"] == 5


def test_dashboard() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/system/dashboard")
        assert response.status_code == 200
        body = response.json()
        assert body["tracks"]["total"] == 0
        assert "indexers" in body
        assert "download_clients" in body


def test_history_empty() -> None:
    with TestClient(app) as client:
        assert client.get("/api/v1/history").json() == []


def test_preferred_countries_setting() -> None:
    with TestClient(app) as client:
        assert client.get("/api/v1/settings").json()["preferred_countries"] == "US,CA"
        updated = client.put("/api/v1/settings", json={"preferred_countries": "GB"})
        assert updated.status_code == 200
        assert updated.json()["preferred_countries"] == "GB"


def test_preferred_language_setting() -> None:
    with TestClient(app) as client:
        assert client.get("/api/v1/settings").json()["preferred_language"] == "en"
        updated = client.put("/api/v1/settings", json={"preferred_language": "ja"})
        assert updated.status_code == 200
        assert updated.json()["preferred_language"] == "ja"


def test_history_with_entries_serializes() -> None:
    """History rows must serialize even though the model uses ``created_at``."""
    from app.db.models import History
    from app.db.session import SessionLocal

    db = SessionLocal()
    db.add(History(event="grab", message="Test release"))
    db.commit()
    db.close()

    with TestClient(app) as client:
        response = client.get("/api/v1/history")
        assert response.status_code == 200
        body = response.json()
        assert len(body) == 1
        assert body[0]["event"] == "grab"
        assert "added_at" in body[0]


@pytest.mark.parametrize(
    "change",
    [
        {"min_seeders": "many"},
        {"min_seeders": None},
        {"min_seeders": -1},
        {"import_mode": "teleport"},
        {"naming_format": "{artist}/{song}{ext}"},
        {"naming_format": "{artist}/{title}"},
        {"naming_format": "../{title}{ext}"},
    ],
)
def test_invalid_settings_are_refused(change) -> None:
    with TestClient(app) as client:
        before = client.get("/api/v1/settings").json()
        # Nothing is saved, not even the valid part.
        response = client.put("/api/v1/settings", json={"auto_grab": True, **change})
        assert response.status_code == 422
        assert client.get("/api/v1/settings").json() == before


def test_root_folder_setting() -> None:
    with TestClient(app) as client:
        body = client.get("/api/v1/settings").json()
        assert isinstance(body["library_dir"], str) and body["library_dir"]
        updated = client.put("/api/v1/settings", json={"library_dir": "/tmp/music"})
        assert updated.status_code == 200
        assert updated.json()["library_dir"] == "/tmp/music"
        assert client.get("/api/v1/settings").json()["library_dir"] == "/tmp/music"


def test_root_folder_endpoint() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/settings/root-folder")
        assert response.status_code == 200
        body = response.json()
        assert "path" in body and "free" in body and "total" in body


@pytest.mark.parametrize("bad", ["", "relative/path"])
def test_invalid_root_folder_is_refused(bad) -> None:
    with TestClient(app) as client:
        before = client.get("/api/v1/settings").json()
        response = client.put("/api/v1/settings", json={"library_dir": bad})
        assert response.status_code == 422
        assert client.get("/api/v1/settings").json() == before


def test_recycle_bin_setting() -> None:
    with TestClient(app) as client:
        assert client.get("/api/v1/settings").json()["recycle_bin"] == ""
        updated = client.put("/api/v1/settings", json={"recycle_bin": "/config/recycle-bin"})
        assert updated.status_code == 200
        assert updated.json()["recycle_bin"] == "/config/recycle-bin"
        assert client.put("/api/v1/settings", json={"recycle_bin": "relative"}).status_code == 422


def test_create_folders_setting() -> None:
    with TestClient(app) as client:
        assert client.get("/api/v1/settings").json()["create_folders"] is True
        updated = client.put("/api/v1/settings", json={"create_folders": False})
        assert updated.status_code == 200
        assert updated.json()["create_folders"] is False


def test_update_artist_root_folder() -> None:
    from app.db.models import Artist
    from app.db.session import SessionLocal

    db = SessionLocal()
    db.add(Artist(name="Radiohead"))
    db.commit()
    artist_id = db.query(Artist).one().id

    with TestClient(app) as client:
        url = f"/api/v1/artists/{artist_id}"
        assert (
            client.put(url, json={"root_folder": "/music/radiohead"}).json()["root_folder"]
            == "/music/radiohead"
        )
        assert client.put(url, json={"root_folder": "relative"}).status_code == 422
        assert client.put(url, json={"root_folder": ""}).json()["root_folder"] is None


def test_booleans_survive_saving() -> None:
    with TestClient(app) as client:
        for value in (True, False):
            client.put("/api/v1/settings", json={"auto_import": value})
            assert client.get("/api/v1/settings").json()["auto_import"] is value


def test_unknown_api_paths_are_not_the_web_page() -> None:
    with TestClient(app) as client:
        assert client.get("/api/v1/nonsense").status_code == 404
        assert client.get("/api/v1/history?limit=-1").status_code == 422
