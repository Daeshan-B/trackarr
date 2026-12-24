import os
import wave
from pathlib import Path

import mutagen
import pytest

import app.services.downloads as downloads
import app.services.importer as importer
from app.core.config import get_settings
from app.db.models import Album, Artist, History, Indexer, Release, Track
from app.db.session import SessionLocal
from app.services import audio_tags


def make_wav(path: Path) -> None:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"\x00\x00" * 800)


def seed_track(db, title: str = "Test Song", album: bool = True) -> Track:
    artist = Artist(mbid=None, name="Test Artist")
    db.add(artist)
    db.flush()
    album_obj = None
    if album:
        album_obj = Album(
            mbid=None, artist_id=artist.id, title="Test Album", album_type="Album", year=2020
        )
        db.add(album_obj)
        db.flush()
    track = Track(
        mbid=None,
        artist_id=artist.id,
        album_id=album_obj.id if album_obj else None,
        title=title,
        track_number=1 if album_obj else None,
        status="wanted",
    )
    db.add(track)
    db.commit()
    return track


class FakeItem:
    def __init__(self, item_id: str, name: str, file_path: str):
        self.id = item_id
        self.name = name
        self.file_path = file_path
        self.category = "trackarr"
        self.size = 0


def test_build_target_path_album_and_single(tmp_path: Path) -> None:
    db = SessionLocal()
    album_track = seed_track(db, album=True)
    single_track = seed_track(db, title="Single Song", album=False)

    album_path = importer.build_target_path(album_track, ".flac")
    assert album_path.name == "01 - Test Song.flac"
    assert "Test Album (2020)" in str(album_path)

    single_path = importer.build_target_path(single_track, ".mp3")
    assert single_path.name == "Single Song.mp3"
    assert "Singles" in str(single_path)


def test_build_target_path_custom_naming(monkeypatch: pytest.MonkeyPatch) -> None:
    db = SessionLocal()
    track = seed_track(db)
    settings = get_settings()
    monkeypatch.setattr(settings, "naming_format", "{artist}/{album}/{track}-{title}{ext}")
    path = importer.build_target_path(track, ".flac", settings)
    assert path.name == "01-Test Song.flac"


def test_build_target_path_uses_artist_root_folder(tmp_path: Path) -> None:
    db = SessionLocal()
    track = seed_track(db)
    artist = track.artist
    artist.root_folder = str(tmp_path / "custom")
    db.commit()
    path = importer.build_target_path(track, ".flac")
    assert str(path).startswith(str(tmp_path / "custom"))


def test_import_file_copies_tags_and_is_idempotent(tmp_path: Path) -> None:
    db = SessionLocal()
    track = seed_track(db)
    source = tmp_path / "download.wav"
    make_wav(source)

    assert importer.import_file(db, source, track) == "imported"
    db.refresh(track)
    assert track.status == "imported"
    assert track.file_format == "WAV"
    assert Path(track.file_path).exists()
    assert "Test Album (2020)" in track.file_path

    audio = mutagen.File(track.file_path)
    assert str(audio.tags.get("TIT2")) == "Test Song"
    assert str(audio.tags.get("TALB")) == "Test Album"
    assert str(audio.tags.get("TPE1")) == "Test Artist"
    assert str(audio.tags.get("TRCK")) == "1"

    # The source is copied, not moved, so it still exists; a second import skips.
    assert source.exists()
    assert importer.import_file(db, source, track) == "skipped"


def test_import_replaces_on_upgrade(tmp_path: Path) -> None:
    db = SessionLocal()
    track = seed_track(db)
    source = tmp_path / "download.wav"
    make_wav(source)
    assert importer.import_file(db, source, track) == "imported"
    original = Path(track.file_path)
    original.write_bytes(b"old")

    # A normal re-import is a no-op; an upgrade replaces the file.
    assert importer.import_file(db, source, track) == "skipped"
    assert original.read_bytes() == b"old"
    assert importer.import_file(db, source, track, upgrade=True) == "imported"
    assert original.read_bytes() != b"old"


def test_import_file_single_has_no_track_number(tmp_path: Path) -> None:
    db = SessionLocal()
    track = seed_track(db, title="Single Song", album=False)
    source = tmp_path / "single.wav"
    make_wav(source)

    importer.import_file(db, source, track)
    db.refresh(track)
    assert Path(track.file_path).name == "Single Song.wav"


def test_scan_imports_links_release_to_track(tmp_path: Path, monkeypatch) -> None:
    db = SessionLocal()
    track = seed_track(db)
    indexer = Indexer(name="Fake", url="http://indexer.example/api")
    db.add(indexer)
    db.commit()
    release = Release(
        track_id=track.id,
        indexer_id=indexer.id,
        title="Test Artist - Test Song [FLAC]",
        download_id="DL1",
        download_status="completed",
    )
    db.add(release)
    db.commit()

    download_dir = tmp_path / "downloads" / "release"
    download_dir.mkdir(parents=True)
    make_wav(download_dir / "01 - Test Song.wav")

    monkeypatch.setattr(
        downloads,
        "scan_download_clients",
        lambda db: [FakeItem("DL1", "release", str(download_dir))],
    )

    stats = importer.scan_imports(db)
    assert stats["imported"] == 1
    db.refresh(track)
    assert track.status == "imported"
    assert Path(track.file_path).exists()


def test_scan_imports_without_audio_is_unmatched(tmp_path: Path, monkeypatch) -> None:
    db = SessionLocal()
    seed_track(db)
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setattr(
        downloads, "scan_download_clients", lambda db: [FakeItem("DL2", "empty", str(empty))]
    )
    stats = importer.scan_imports(db)
    assert stats["unmatched"] == 1


def test_match_file_to_track_single_candidate(tmp_path: Path) -> None:
    db = SessionLocal()
    track = seed_track(db)
    source = tmp_path / "mystery.wav"
    make_wav(source)
    assert importer.match_file_to_track(source, [track]) is track


def test_hard_links_leave_the_seeded_file_alone(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "import_mode", "hardlink")
    db = SessionLocal()
    track = seed_track(db)
    source = tmp_path / "download.wav"
    make_wav(source)
    before = source.read_bytes()
    assert importer.import_file(db, source, track) == "imported"
    assert os.path.samefile(source, track.file_path)
    assert source.read_bytes() == before

    # Across disks linking is not possible; the copy can be tagged safely.
    def no_link(*args):
        raise OSError

    monkeypatch.setattr(importer.os, "link", no_link)
    other = seed_track(db, title="Other")
    assert importer.import_file(db, source, other) == "imported"
    assert source.read_bytes() == before
    assert audio_tags.read_audio_info(Path(other.file_path)).title == "Other"


def test_failed_import_leaves_no_song_behind(tmp_path: Path, monkeypatch) -> None:
    db = SessionLocal()
    track = seed_track(db)
    source = tmp_path / "download.wav"
    make_wav(source)

    def disk_full(source, target, mode):
        target.write_bytes(b"half")
        raise OSError("No space left")

    with monkeypatch.context() as patch:
        patch.setattr(importer, "_transfer", disk_full)
        with pytest.raises(OSError):
            importer.import_file(db, source, track)
    db.rollback()
    assert track.status == "wanted"
    assert importer.import_file(db, source, track) == "imported"
    assert [path.name for path in Path(track.file_path).parent.iterdir()] == ["01 - Test Song.wav"]


def _grab(db, track, item_id="DL") -> None:
    indexer = Indexer(name="Fake", url="http://i")
    db.add(indexer)
    db.flush()
    db.add(
        Release(
            track_id=track.id,
            indexer_id=indexer.id,
            title="r",
            download_id=item_id,
            download_status="queued",
        )
    )
    db.commit()


def _finished(monkeypatch, path: Path) -> None:
    items = [FakeItem("DL", "release", str(path))]
    monkeypatch.setattr(downloads, "scan_download_clients", lambda db: items)


def test_unrecognised_album_does_not_import_a_random_song(tmp_path, monkeypatch) -> None:
    db = SessionLocal()
    track = seed_track(db, title="Wanted Song")
    _grab(db, track)
    make_wav(tmp_path / "aaa.wav")
    make_wav(tmp_path / "bbb.wav")
    _finished(monkeypatch, tmp_path)
    stats = importer.scan_imports(db)
    assert (stats["imported"], stats["unmatched"]) == (0, 2)
    assert track.status == "wanted"


def test_problems_are_recorded_once(tmp_path, monkeypatch) -> None:
    db = SessionLocal()
    _grab(db, seed_track(db))
    _finished(monkeypatch, tmp_path)
    for _ in range(3):
        importer.scan_imports(db)
    assert db.query(History).filter(History.event == "import_failed").count() == 1


def test_moved_download_is_not_reported_as_missing(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "import_mode", "move")
    db = SessionLocal()
    _grab(db, seed_track(db))
    make_wav(tmp_path / "01 - Test Song.wav")
    _finished(monkeypatch, tmp_path)
    assert importer.scan_imports(db)["imported"] == 1
    assert importer.scan_imports(db)["skipped"] == 1
    assert [entry.event for entry in db.query(History)] == ["import"]


def test_cover_type_is_detected() -> None:
    assert audio_tags._image_type(b"\x89PNG\r\n") == "image/png"
    assert audio_tags._image_type(b"\xff\xd8\xff") == "image/jpeg"
