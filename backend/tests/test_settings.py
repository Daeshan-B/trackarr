from fastapi.testclient import TestClient

from app.main import app


def test_get_and_update_settings() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/settings")
        assert response.status_code == 200
        assert response.json()["import_mode"] == "copy"

        updated = client.put(
            "/api/v1/settings", json={"min_seeders": 5, "auto_grab": True}
        )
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
