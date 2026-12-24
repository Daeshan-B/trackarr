import pytest

import app.services.automation as automation
import app.services.indexers as indexer_service
from app.core.config import get_settings
from app.db.models import Artist, History, Indexer, Track, utcnow
from app.db.session import SessionLocal


def seed_track(db, title="Test Song", artist_name="Test Artist") -> Track:
    artist = Artist(mbid=None, name=artist_name)
    db.add(artist)
    db.flush()
    track = Track(mbid=None, artist_id=artist.id, title=title, status="wanted")
    db.add(track)
    db.commit()
    return track


class FakeTorznab:
    def __init__(self, base_url, api_key=None, timeout=30.0):
        self.base_url = base_url

    def search(self, query, categories=None, limit=100):
        return self.rss(categories, limit)

    def rss(self, categories=None, limit=100):
        return [
            {
                "title": "Test Artist - Test Song [FLAC]",
                "guid": "rss-1",
                "download_url": "https://example.com/1",
                "info_hash": "ffff",
                "size": 1000,
                "seeders": 5,
                "leechers": 1,
                "published_at": None,
                "quality": "FLAC",
            },
            {
                "title": "Someone Else - Unrelated [MP3]",
                "guid": "rss-2",
                "download_url": "https://example.com/2",
                "info_hash": "eeee",
                "size": 2000,
                "seeders": 10,
                "leechers": 2,
                "published_at": None,
                "quality": "MP3",
            },
        ]

    def close(self):
        pass


def _add_indexer(db, name="Fake") -> Indexer:
    indexer = Indexer(name=name, url="http://indexer.example/api")
    db.add(indexer)
    db.commit()
    return indexer


def test_match_release_to_track() -> None:
    db = SessionLocal()
    track = seed_track(db)

    assert automation.match_release_to_track("Test Artist - Test Song [FLAC]", [track]) is track
    assert automation.match_release_to_track("test artist - test song", [track]) is track
    assert automation.match_release_to_track("Test Songify - Test Artist", [track]) is None
    assert automation.match_release_to_track("Other - Test Song", [track]) is None
    assert automation.match_release_to_track("Test Artist - Other Song", [track]) is None


def test_choose_release_prefers_seeders_and_format(monkeypatch: pytest.MonkeyPatch) -> None:
    db = SessionLocal()
    track = seed_track(db)
    indexer = _add_indexer(db)

    def release(seeders, quality, info_hash):
        return indexer_service.store_release(
            db,
            track,
            indexer,
            {
                "title": f"{quality}",
                "guid": info_hash,
                "info_hash": info_hash,
                "size": 100,
                "seeders": seeders,
                "leechers": 0,
                "quality": quality,
            },
        )

    mp3 = release(100, "MP3 320", "a")
    flac = release(5, "FLAC", "b")

    settings = get_settings()
    monkeypatch.setattr(settings, "min_seeders", 1)
    monkeypatch.setattr(settings, "preferred_format", "any")
    best = automation.choose_release([mp3, flac], settings)
    assert best.info_hash == "a"

    monkeypatch.setattr(settings, "preferred_format", "FLAC")
    best = automation.choose_release([mp3, flac], settings)
    assert best.info_hash == "b"

    monkeypatch.setattr(settings, "preferred_format", "any")
    monkeypatch.setattr(settings, "min_seeders", 50)
    assert automation.choose_release([mp3, flac], settings).info_hash == "a"

    monkeypatch.setattr(settings, "min_seeders", 500)
    assert automation.choose_release([mp3, flac], settings) is None


def test_detect_country() -> None:
    from app.core.release_filters import detect_country

    assert detect_country("Radiohead - Creep (US Edition) [FLAC]") == "US"
    assert detect_country("Radiohead - Creep (Japan Pressing) [FLAC]") == "JP"
    assert detect_country("Radiohead - Creep (Canada) [FLAC]") == "CA"
    assert detect_country("Radiohead - Creep [FLAC]") is None
    # Lowercase "us" is the pronoun, not a country.
    assert detect_country("Radiohead - Creep (us) [FLAC]") is None


def test_choose_release_prefers_country(monkeypatch: pytest.MonkeyPatch) -> None:
    db = SessionLocal()
    track = seed_track(db)
    indexer = _add_indexer(db)

    def release(title, info_hash):
        return indexer_service.store_release(
            db,
            track,
            indexer,
            {
                "title": title,
                "guid": info_hash,
                "info_hash": info_hash,
                "size": 100,
                "seeders": 10,
                "leechers": 0,
                "quality": "FLAC",
            },
        )

    us = release("Test Artist - Test Song (US Edition) [FLAC]", "us")
    jp = release("Test Artist - Test Song (Japan Pressing) [FLAC]", "jp")

    settings = get_settings()
    monkeypatch.setattr(settings, "min_seeders", 1)
    monkeypatch.setattr(settings, "preferred_format", "any")
    monkeypatch.setattr(settings, "preferred_countries", "US,CA")

    assert automation.choose_release([us, jp], settings).info_hash == "us"

    # No country matches, so it falls back to the best by seeders.
    monkeypatch.setattr(settings, "preferred_countries", "DE")
    assert automation.choose_release([us, jp], settings).info_hash == "us"


def test_choose_release_prefers_language_and_singles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = SessionLocal()
    track = seed_track(db)
    indexer = _add_indexer(db)

    def release(title, seeders, info_hash):
        return indexer_service.store_release(
            db,
            track,
            indexer,
            {
                "title": title,
                "guid": info_hash,
                "info_hash": info_hash,
                "size": 100,
                "seeders": seeders,
                "leechers": 0,
                "quality": "FLAC",
            },
        )

    japanese = release("Test Artist - Test Song (日本語) [FLAC]", 100, "jp")
    ep = release("Test Artist - Test Song EP [FLAC]", 50, "ep")
    single = release("Test Artist - Test Song [FLAC]", 10, "single")

    settings = get_settings()
    monkeypatch.setattr(settings, "min_seeders", 1)
    monkeypatch.setattr(settings, "preferred_format", "any")
    monkeypatch.setattr(settings, "preferred_language", "en")

    best = automation.choose_release([japanese, ep, single], settings)
    assert best is single
    assert best.info_hash == "single"


def test_search_and_grab_grabs_best_release(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(indexer_service, "TorznabClient", FakeTorznab)
    settings = get_settings()
    # Explicit auto-search should grab even when the global auto-grab is off.
    monkeypatch.setattr(settings, "auto_grab", False)

    db = SessionLocal()
    track = seed_track(db)
    _add_indexer(db)

    outcome = automation.search_and_grab(db, track)
    assert outcome["found"] == 1
    assert outcome["grabbed"] == 1
    assert outcome["release"] is not None
    assert "Grab" in outcome["message"]


def test_search_wanted_force_ignores_interval(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(indexer_service, "TorznabClient", FakeTorznab)
    settings = get_settings()
    monkeypatch.setattr(settings, "auto_grab", False)
    monkeypatch.setattr(settings, "wanted_search_interval_hours", 24)

    db = SessionLocal()
    track = seed_track(db)
    _add_indexer(db)
    track.last_searched_at = utcnow()
    db.commit()

    assert automation.search_wanted(db, force=False)["searched"] == 0
    assert automation.search_wanted(db, force=True)["searched"] == 1


def test_sync_rss_stores_matching_releases(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(automation, "TorznabClient", FakeTorznab)
    db = SessionLocal()
    seed_track(db)
    _add_indexer(db)

    stats = automation.sync_rss(db)
    assert stats["items"] == 2
    assert stats["stored"] == 1

    titles = [release.title for release in db.query(Track).first().releases]
    assert titles == ["Test Artist - Test Song [FLAC]"]


def test_sync_rss_upgrades_imported_tracks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(automation, "TorznabClient", FakeTorznab)
    settings = get_settings()
    monkeypatch.setattr(settings, "auto_grab", True)
    monkeypatch.setattr(settings, "upgrade_quality", True)
    monkeypatch.setattr(settings, "min_seeders", 1)
    monkeypatch.setattr(settings, "preferred_format", "any")

    db = SessionLocal()
    track = seed_track(db)
    track.status = "imported"
    track.file_format = "MP3"
    track.bitrate = 128
    db.commit()
    _add_indexer(db)

    assert automation.sync_rss(db)["grabbed"] == 1


def test_sync_rss_ignores_imported_tracks_without_upgrades(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(automation, "TorznabClient", FakeTorznab)
    settings = get_settings()
    monkeypatch.setattr(settings, "auto_grab", True)
    monkeypatch.setattr(settings, "upgrade_quality", False)
    monkeypatch.setattr(settings, "min_seeders", 1)
    monkeypatch.setattr(settings, "preferred_format", "any")

    db = SessionLocal()
    track = seed_track(db)
    track.status = "imported"
    track.file_format = "MP3"
    track.bitrate = 128
    db.commit()
    _add_indexer(db)

    assert automation.sync_rss(db)["grabbed"] == 0


def test_search_wanted_auto_grabs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(indexer_service, "TorznabClient", FakeTorznab)
    settings = get_settings()
    monkeypatch.setattr(settings, "auto_grab", True)
    monkeypatch.setattr(settings, "min_seeders", 1)
    monkeypatch.setattr(settings, "preferred_format", "any")
    monkeypatch.setattr(settings, "wanted_search_interval_hours", 24)

    db = SessionLocal()
    track = seed_track(db)
    _add_indexer(db)

    stats = automation.search_wanted(db)
    assert stats["searched"] == 1
    # The unrelated release is filtered out by the relevance check.
    assert stats["found"] == 1
    assert stats["grabbed"] == 1

    events = [h.event for h in db.query(History).filter(History.track_id == track.id).all()]
    assert "grab" in events
    assert "auto_grab" in events
