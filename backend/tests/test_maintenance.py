import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.services.downloads as downloads
import app.services.library as library
from app.db.models import Album, AlbumTorrent, Artist, Indexer, Release, Setting, Track
from app.db.session import SessionLocal
from app.main import app
from app.services import automation, importer, maintenance
from app.services import settings as settings_service
from app.services.musicbrainz import MusicBrainzError

URL = "/api/v1/system/actions/remove-empty"


@pytest.fixture
def client_state(monkeypatch: pytest.MonkeyPatch) -> dict:
    state = {"clients": 1, "items": [], "errors": []}
    monkeypatch.setattr(downloads, "list_downloads", lambda db: state)
    return state


def _library() -> None:
    db = SessionLocal()
    olivia, radiohead = Artist(name="Olivia Dean"), Artist(name="Radiohead")
    indexer = Indexer(name="x", url="http://x")
    db.add_all([olivia, radiohead, indexer])
    db.flush()
    single = Album(artist_id=olivia.id, title="Man I Need")
    loving = Album(artist_id=olivia.id, title="The Art of Loving")
    computer = Album(artist_id=radiohead.id, title="OK Computer")
    db.add_all([single, loving, computer])
    db.flush()
    for album, info_hash in ((loving, "used"), (computer, "unused")):
        db.add(
            AlbumTorrent(album_id=album.id, info_hash=info_hash, title="t", magnet="m", files=[])
        )
    imported = Track(
        artist_id=olivia.id,
        album_id=single.id,
        title="Man I Need",
        status="imported",
        metadata_json={"torrent_file": {"hash": "used", "name": "a.mp3"}},
    )
    wanted = Track(
        artist_id=radiohead.id, album_id=computer.id, title="Karma Police", status="wanted"
    )
    db.add_all([imported, wanted])
    db.flush()
    db.add(
        Release(
            track_id=wanted.id,
            indexer_id=indexer.id,
            title="r",
            download_id="h1",
            download_status="queued",
        )
    )
    db.commit()


def test_preview_then_remove_empty(client_state) -> None:
    _library()
    with TestClient(app) as client:
        expected = {
            "tracks": ["Radiohead – Karma Police"],
            "albums": ["Radiohead – OK Computer"],
            "artists": ["Radiohead"],
            "downloading": 0,
        }
        assert client.get(URL).json() == expected
        assert len(client.get("/api/v1/tracks").json()) == 2

        assert client.post(URL).json() == expected
        assert [track["title"] for track in client.get("/api/v1/tracks").json()] == ["Man I Need"]
        # The album whose torrent supplied a song stays, although it has no tracks.
        assert {album["title"] for album in client.get("/api/v1/albums").json()} == {
            "Man I Need",
            "The Art of Loving",
        }
        assert [artist["name"] for artist in client.get("/api/v1/artists").json()] == [
            "Olivia Dean"
        ]
        assert client.post(URL).json()["tracks"] == []


@pytest.mark.parametrize(
    "state",
    [
        {"items": [{"id": "h1"}]},
        {"errors": [{"client": "q", "message": "down"}]},
    ],
)
def test_active_or_unknown_downloads_are_kept(client_state, state) -> None:
    _library()
    client_state.update(state)
    with TestClient(app) as client:
        body = client.post(URL).json()
        assert (body["tracks"], body["albums"], body["downloading"]) == ([], [], 1)
        assert len(client.get("/api/v1/tracks").json()) == 2


class FakeMusicBrainz:
    def get_release(self, mbid):
        if mbid == "bad":
            raise MusicBrainzError("busy")
        return {
            "id": mbid,
            "title": "Fixed Title",
            "date": "1997-05-21",
            "release-group": {"primary-type": "Album"},
        }

    def search_releases(self, artist, title):
        if title != "The Art of Loving":
            return []
        return [
            {"id": "tribute", "title": "The Art of Loving Tribute", "date": "2020"},
            {"id": "late", "title": "The Art Of Loving", "date": "2026-01-23"},
            {
                "id": "first",
                "title": "The Art of Loving",
                "date": "2025-09-26",
                "release-group": {"primary-type": "Album"},
            },
        ]


def test_refresh_covers_every_album(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(library, "get_musicbrainz_client", FakeMusicBrainz)
    db = SessionLocal()
    artist = Artist(name="A")
    db.add(artist)
    db.flush()
    db.add_all(
        [
            Album(artist_id=artist.id, title="Bad", mbid="bad"),
            Album(artist_id=artist.id, title="Old", mbid="known"),
            Album(artist_id=artist.id, title="The Art of Loving"),
            Album(artist_id=artist.id, title="Nowhere"),
        ]
    )
    db.commit()

    stats = automation.refresh_metadata(db, limit=None)
    assert (stats["albums"], stats["not_found"], len(stats["errors"])) == (2, 1, 1)
    albums = {album.title: album for album in db.query(Album).all()}
    assert albums["Fixed Title"].year == 1997
    assert (albums["The Art of Loving"].mbid, albums["The Art of Loving"].year) == ("first", 2025)


def test_scheduled_refresh_rotates(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(library, "get_musicbrainz_client", FakeMusicBrainz)
    db = SessionLocal()
    artist = Artist(name="A")
    db.add(artist)
    db.flush()
    db.add_all([Album(artist_id=artist.id, title=t, mbid=t) for t in ("one", "two")])
    db.commit()
    automation.refresh_metadata(db, limit=1)
    automation.refresh_metadata(db, limit=1)
    assert {album.title for album in db.query(Album).all()} == {"Fixed Title"}


def _single_with_album_torrent(db, folder: Path | None) -> Track:
    artist = Artist(name="Olivia Dean")
    db.add(artist)
    db.flush()
    single = Album(artist_id=artist.id, title="Man I Need", album_type="Single", year=2025)
    album = Album(artist_id=artist.id, title="The Art of Loving", year=2025)
    db.add_all([single, album])
    db.flush()
    db.add(AlbumTorrent(album_id=album.id, info_hash="h", title="t", magnet="m", files=[]))
    path = None
    if folder:
        path = folder / "Olivia Dean/Man I Need (2025)/01 - Man I Need.mp3"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"audio")
    track = Track(
        artist_id=artist.id,
        album_id=single.id,
        title="Man I Need",
        track_number=1,
        disc_number=1,
        status="imported" if folder else "wanted",
        file_path=str(path) if path else None,
        metadata_json={"torrent_file": {"hash": "h", "name": "x/07 Man I Need.mp3"}},
    )
    db.add(track)
    db.commit()
    return track


@pytest.mark.parametrize("hardlinked", [False, True])
def test_merge_moves_single_into_album(monkeypatch, tmp_path, hardlinked) -> None:
    monkeypatch.setattr(importer, "fetch_artwork", lambda mbid: None)
    monkeypatch.setattr(
        importer, "write_tags", lambda path, track, artwork: path.write_bytes(b"tagged")
    )
    db = SessionLocal()
    music = Path(settings_service.get_effective_settings(db).library_dir)
    track = _single_with_album_torrent(db, music)
    seeding = tmp_path / "seeding.mp3"
    if hardlinked:
        seeding.hardlink_to(track.file_path)

    assert maintenance.merge_albums(db) == {"merged": 1, "errors": []}
    assert [album.title for album in db.query(Album).all()] == ["The Art of Loving"]
    assert (track.album.title, track.track_number) == ("The Art of Loving", 7)
    expected = music / "Olivia Dean/The Art of Loving (2025)/07 - Man I Need.mp3"
    assert track.file_path == str(expected)
    assert expected.read_bytes() == b"tagged"
    assert not (music / "Olivia Dean/Man I Need (2025)").exists()
    if hardlinked:
        assert seeding.read_bytes() == b"audio"
    assert maintenance.merge_albums(db) == {"merged": 0, "errors": []}


def test_purge_recycle_bin_removes_old_files(tmp_path) -> None:
    db = SessionLocal()
    recycle = tmp_path / "recycle"
    recycle.mkdir()
    old = recycle / "old.mp3"
    new = recycle / "new.mp3"
    old.write_bytes(b"old")
    new.write_bytes(b"new")
    old_time = time.time() - 10 * 86400
    os.utime(old, (old_time, old_time))

    db.add(Setting(key="recycle_bin", value=str(recycle)))
    db.add(Setting(key="recycle_bin_days", value="7"))
    db.commit()

    assert maintenance.purge_recycle_bin(db) == {"purged": 1}
    assert not old.exists()
    assert new.exists()

    # Disabled (0 days) leaves everything alone.
    db.query(Setting).filter(Setting.key == "recycle_bin_days").update({"value": "0"})
    db.commit()
    assert maintenance.purge_recycle_bin(db) is None
    assert new.exists()


def test_move_files_follows_the_root_folder(tmp_path) -> None:
    db = SessionLocal()
    music = Path(settings_service.get_effective_settings(db).library_dir)
    artist = Artist(name="A")
    db.add(artist)
    db.flush()
    album = Album(artist_id=artist.id, title="B", year=2020)
    db.add(album)
    db.flush()
    path = music / "A/B (2020)/01 - Song.mp3"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"audio")
    db.add(
        Track(
            artist_id=artist.id,
            album_id=album.id,
            title="Song",
            track_number=1,
            status="imported",
            file_path=str(path),
        )
    )
    db.commit()

    new_root = tmp_path / "new-music"
    db.add(Setting(key="library_dir", value=str(new_root)))
    db.commit()

    assert maintenance.move_files(db) == {"moved": 1, "errors": []}
    assert not path.exists()
    assert (new_root / "A/B (2020)/01 - Song.mp3").read_bytes() == b"audio"


def test_merge_without_a_file() -> None:
    db = SessionLocal()
    _single_with_album_torrent(db, None)
    assert maintenance.merge_albums(db)["merged"] == 1


def test_failed_move_keeps_the_single(monkeypatch) -> None:
    def fail(track, settings):
        raise OSError("disk full")

    monkeypatch.setattr(importer, "relocate_file", fail)
    db = SessionLocal()
    music = Path(settings_service.get_effective_settings(db).library_dir)
    _single_with_album_torrent(db, music)
    assert maintenance.merge_albums(db)["errors"] == ["Man I Need: disk full"]
    assert db.query(Track).one().album.title == "Man I Need"
