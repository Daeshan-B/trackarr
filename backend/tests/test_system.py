from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_system_status_ok() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/system/status")

    assert response.status_code == 200
    body = response.json()
    assert body["app"] == "Trackarr"
    assert body["status"] == "ok"
    assert body["database"] == "up"
    assert body["version"]


def test_spa_served_when_built() -> None:
    static_dir = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if not (static_dir / "index.html").is_file():
        pytest.skip("frontend has not been built")

    with TestClient(app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert "Trackarr" in response.text
