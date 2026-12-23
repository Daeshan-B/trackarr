import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.models import Album, Artist, DownloadClient, Indexer, Release, Setting, Track
from app.db.session import SessionLocal
from app.main import app
from app.services import database

URL = "/api/v1/database"


@pytest.fixture(autouse=True)
def config_dir(tmp_path, monkeypatch) -> Path:
    monkeypatch.setattr(get_settings(), "config_dir", tmp_path)
    return tmp_path


@pytest.fixture
def ids() -> dict[str, int]:
    db = SessionLocal()
    artist = Artist(name="Radiohead")
    indexer = Indexer(name="Idx", url="http://x", api_key="topsecret")
    client = DownloadClient(type="qbittorrent", name="q", host="h", password="topsecret")
    db.add_all([artist, indexer, client, Setting(key="min_seeders", value="3")])
    db.flush()
    album = Album(artist_id=artist.id, title="OK Computer")
    db.add(album)
    db.flush()
    track = Track(artist_id=artist.id, album_id=album.id, title="100% Real", status="wanted")
    db.add(track)
    db.flush()
    db.add(Release(track_id=track.id, indexer_id=indexer.id, title="r"))
    db.commit()
    return {"artist": artist.id, "album": album.id, "track": track.id, "indexer": indexer.id}


def test_browse_and_search(ids) -> None:
    with TestClient(app) as client:
        tables = {table["name"]: table["rows"] for table in client.get(URL).json()}
        assert tables["tracks"] == 1
        assert "alembic_version" not in tables

        body = client.get(f"{URL}/tracks", params={"search": "0% r"}).json()
        assert (body["total"], body["rows"][0]["title"]) == (1, "100% Real")
        # Wildcards in the search are taken literally.
        assert client.get(f"{URL}/tracks", params={"search": "1_0"}).json()["total"] == 0
        assert client.get(f"{URL}/nope").status_code == 404


def test_secrets_are_hidden_and_read_only(ids) -> None:
    with TestClient(app) as client:
        for table in ("indexers", "download_clients"):
            assert "topsecret" not in client.get(f"{URL}/{table}").text
        # Searching must not reveal them either.
        assert client.get(f"{URL}/indexers", params={"search": "topsec"}).json()["total"] == 0
        response = client.put(
            f"{URL}/indexers/{ids['indexer']}", json={"values": {"api_key": "x"}}
        )
        assert response.status_code == 422


def test_update_row(ids) -> None:
    url = f"{URL}/tracks/{ids['track']}"
    with TestClient(app) as client:
        body = client.put(
            url,
            json={
                "values": {
                    "title": "Karma Police",
                    "track_number": "6",
                    "album_id": None,
                    "metadata_json": '{"a": 1}',
                    "added_at": "2026-01-02 03:04:05",
                }
            },
        ).json()
        assert body["title"] == "Karma Police"
        assert (body["track_number"], body["album_id"]) == (6, None)
        assert body["metadata_json"] == {"a": 1}
        assert body["added_at"] == "2026-01-02 03:04:05"


@pytest.mark.parametrize(
    "values",
    [
        {"id": 9},
        {"nope": 1},
        {"title": None},
        {"track_number": "six"},
        {"status": "banana"},
        {"metadata_json": "{broken"},
        {"added_at": "yesterday"},
        {"artist_id": 999},
    ],
)
def test_invalid_updates_change_nothing(ids, values) -> None:
    url = f"{URL}/tracks/{ids['track']}"
    with TestClient(app) as client:
        before = client.get(f"{URL}/tracks").json()
        assert client.put(url, json={"values": values}).status_code == 422
        assert client.get(f"{URL}/tracks").json() == before


def test_broken_setting_is_rejected(ids) -> None:
    with TestClient(app) as client:
        row = client.get(f"{URL}/settings").json()["rows"][0]
        response = client.put(f"{URL}/settings/{row['id']}", json={"values": {"value": "abc"}})
        assert response.status_code == 422
        assert client.get("/api/v1/settings").json()["min_seeders"] == 3


def test_delete_shows_impact_and_cascades(ids, config_dir) -> None:
    url = f"{URL}/albums/{ids['album']}"
    with TestClient(app) as client:
        assert client.get(f"{url}/impact").json() == {"releases": 1, "tracks": 1}
        assert client.delete(url).status_code == 204
        assert client.get(f"{URL}/tracks").json()["total"] == 0
        assert client.get(f"{URL}/artists").json()["total"] == 1
        assert client.delete(url).status_code == 404

    # The copy taken beforehand still has the deleted rows.
    copies = list((config_dir / "backups").glob("*.db"))
    assert len(copies) == 1
    assert sqlite3.connect(copies[0]).execute("select title from albums").fetchall() == [
        ("OK Computer",)
    ]


def test_backups_are_limited(config_dir) -> None:
    with TestClient(app) as client:
        for _ in range(database.BACKUPS_KEPT + 2):
            assert client.post(f"{URL}/backup").status_code == 200
    assert len(list((config_dir / "backups").glob("*.db"))) == database.BACKUPS_KEPT


def test_failed_backup_blocks_changes(ids, config_dir) -> None:
    (config_dir / "backups").write_text("in the way")
    with TestClient(app) as client:
        response = client.delete(f"{URL}/albums/{ids['album']}")
        assert response.status_code == 409
        assert client.get(f"{URL}/albums").json()["total"] == 1
