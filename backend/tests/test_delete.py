from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db.models import Album, AlbumTorrent, Artist, Track
from app.db.session import SessionLocal
from app.main import app
from app.services import importer
from app.services import settings as settings_service


@pytest.fixture
def music() -> Path:
    return Path(settings_service.get_effective_settings(SessionLocal()).library_dir)


@pytest.fixture
def ids(music) -> dict[str, int]:
    db = SessionLocal()
    artist = Artist(name="A")
    db.add(artist)
    db.flush()
    album = Album(artist_id=artist.id, title="B")
    db.add(album)
    db.flush()
    db.add(AlbumTorrent(album_id=album.id, info_hash="h", title="t", magnet="m", files=[]))
    folder = music / "A" / "B"
    folder.mkdir(parents=True)
    tracks = []
    for name in ("one", "two"):
        path = folder / f"{name}.mp3"
        path.write_bytes(b"audio")
        tracks.append(
            Track(
                artist_id=artist.id,
                album_id=album.id,
                title=name,
                status="imported",
                file_path=str(path),
            )
        )
    tracks.append(Track(artist_id=artist.id, album_id=album.id, title="three"))
    db.add_all(tracks)
    db.commit()
    return {"album": album.id, **{track.title: track.id for track in tracks}}


def test_delete_track_removes_only_its_file(ids, music) -> None:
    with TestClient(app) as client:
        assert client.delete(f"/api/v1/tracks/{ids['one']}").status_code == 204
        assert client.delete(f"/api/v1/tracks/{ids['three']}").status_code == 204
        assert len(client.get("/api/v1/tracks").json()) == 1
    assert [file.name for file in (music / "A" / "B").iterdir()] == ["two.mp3"]


def test_delete_album_removes_files_and_empty_folders(ids, music) -> None:
    with TestClient(app) as client:
        assert client.delete(f"/api/v1/albums/{ids['album']}").status_code == 204
        assert client.get("/api/v1/albums").json() == []
        assert client.get("/api/v1/tracks").json() == []
        assert client.delete(f"/api/v1/albums/{ids['album']}").status_code == 404
    assert music.exists()
    assert list(music.iterdir()) == []


def test_files_outside_the_music_folder_are_never_deleted(ids, music, tmp_path) -> None:
    outside = tmp_path / "private.mp3"
    outside.write_bytes(b"keep")
    db = SessionLocal()
    db.get(Track, ids["two"]).file_path = str(music / ".." / "private.mp3")
    db.commit()
    with TestClient(app) as client:
        assert client.delete(f"/api/v1/albums/{ids['album']}").status_code == 409
        assert len(client.get("/api/v1/tracks").json()) == 3
    assert outside.exists()
    assert (music / "A/B/one.mp3").exists()


def test_failed_file_delete_keeps_the_track(ids, monkeypatch) -> None:
    def fail(self, missing_ok=False):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "unlink", fail)
    with TestClient(app) as client:
        response = client.delete(f"/api/v1/tracks/{ids['one']}")
        assert response.status_code == 409
        assert "Permission denied" in response.json()["detail"]
        assert len(client.get("/api/v1/tracks").json()) == 3


def test_shared_and_missing_files(ids, music) -> None:
    db = SessionLocal()
    shared = str(music / "A/B/one.mp3")
    db.get(Track, ids["two"]).file_path = shared
    db.commit()
    with TestClient(app) as client:
        assert client.delete(f"/api/v1/tracks/{ids['one']}").status_code == 204
        assert Path(shared).exists()
        Path(shared).unlink()
        assert client.delete(f"/api/v1/tracks/{ids['two']}").status_code == 204


def test_delete_moves_to_recycle_bin(ids, music, tmp_path) -> None:
    recycle = tmp_path / "recycle"
    with TestClient(app) as client:
        client.put("/api/v1/settings", json={"recycle_bin": str(recycle)})
        assert client.delete(f"/api/v1/tracks/{ids['one']}").status_code == 204
    assert not (music / "A/B/one.mp3").exists()
    moved = list(recycle.iterdir())
    assert len(moved) == 1
    assert moved[0].name.endswith("one.mp3")
    assert moved[0].read_bytes() == b"audio"


def test_leftover_download_is_not_guessed(tmp_path) -> None:
    file = tmp_path / "Other Song.mp3"
    file.write_bytes(b"audio")
    track = Track(title="Wanted Song")
    assert importer.match_file_to_track(file, [track]) is track
    assert importer.match_file_to_track(file, [track], allow_guess=False) is None
