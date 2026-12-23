from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import _register_static


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    static = tmp_path / "dist"
    static.mkdir()
    (static / "index.html").write_text("app")
    (static / "logo.png").write_text("logo")
    (tmp_path / "secret.db").write_text("secret")
    app = FastAPI()
    _register_static(app, static)
    return TestClient(app)


def test_serves_files_and_falls_back_to_the_app(client) -> None:
    assert client.get("/logo.png").text == "logo"
    assert client.get("/albums").text == "app"


def test_files_outside_the_web_folder_are_never_served(client, tmp_path) -> None:
    absolute = str(tmp_path / "secret.db").replace("/", "%2f")
    for path in ("/..%2fsecret.db", "/%2e%2e/secret.db", f"/{absolute}"):
        assert client.get(path).text == "app"
