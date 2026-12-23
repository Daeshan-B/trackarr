from app.db.models import Artist, Indexer, Release, Track
from app.db.session import SessionLocal
from app.services import prowlarr


def _config(db):
    return prowlarr.get_config(db)


def test_sync_mirrors_enabled_indexers(monkeypatch) -> None:
    db = SessionLocal()
    config = _config(db)
    monkeypatch.setattr(
        prowlarr,
        "fetch_indexers",
        lambda base_url, api_key: [
            {"id": 3, "name": "1337x", "enable": True},
            {"id": 6, "name": "The Pirate Bay", "enable": True},
            {"id": 9, "name": "disabled", "enable": False},
        ],
    )
    config.url = "http://prowlarr.example:9696"
    config.api_key = "secret"

    stats = prowlarr.sync(db, config)

    assert stats["added"] == 2
    managed = db.query(Indexer).filter(Indexer.prowlarr_id.isnot(None)).all()
    assert {indexer.prowlarr_id for indexer in managed} == {3, 6}
    assert all(indexer.url.endswith("/api") for indexer in managed)
    assert all(indexer.api_key == "secret" for indexer in managed)
    assert config.last_indexer_count == 2


def test_sync_removes_stale_indexers(monkeypatch) -> None:
    db = SessionLocal()
    config = _config(db)
    config.url = "http://prowlarr.example:9696"
    config.api_key = "secret"
    db.add(Indexer(name="Gone", url="http://x/1/api", enabled=True, prowlarr_id=1))
    db.commit()

    monkeypatch.setattr(
        prowlarr,
        "fetch_indexers",
        lambda base_url, api_key: [{"id": 2, "name": "Kept", "enable": True}],
    )

    stats = prowlarr.sync(db, config)

    assert stats["removed"] == 1
    assert stats["added"] == 1
    assert {i.prowlarr_id for i in db.query(Indexer).all()} == {2}


def test_sync_leaves_manual_indexers_alone(monkeypatch) -> None:
    db = SessionLocal()
    config = _config(db)
    config.url = "http://prowlarr.example:9696"
    config.api_key = "secret"
    db.add(Indexer(name="Manual", url="http://manual/api", enabled=True))
    db.commit()

    monkeypatch.setattr(prowlarr, "fetch_indexers", lambda base_url, api_key: [])

    prowlarr.sync(db, config)

    assert [indexer.name for indexer in db.query(Indexer).all()] == ["Manual"]


def test_sync_if_enabled_is_noop_when_disabled() -> None:
    db = SessionLocal()
    assert prowlarr.sync_if_enabled(db) is None


def test_test_connection_counts_enabled(monkeypatch) -> None:
    db = SessionLocal()
    config = _config(db)
    config.url = "http://prowlarr.example:9696"
    config.api_key = "secret"
    monkeypatch.setattr(
        prowlarr,
        "fetch_indexers",
        lambda base_url, api_key: [
            {"id": 1, "name": "a", "enable": True},
            {"id": 2, "name": "b", "enable": False},
        ],
    )
    assert prowlarr.test_connection(config) == {"indexers": 2, "enabled": 1}


def test_removed_indexer_keeps_active_downloads(monkeypatch) -> None:
    db = SessionLocal()
    config = _config(db)
    config.url, config.api_key = "http://p", "k"
    artist = Artist(name="A")
    indexer = Indexer(name="Gone", url="http://x/1/api", prowlarr_id=1)
    db.add_all([artist, indexer])
    db.flush()
    track = Track(artist_id=artist.id, title="Song", status="wanted")
    db.add(track)
    db.flush()
    for title, download_id in (("grabbed", "h1"), ("only found", None)):
        db.add(
            Release(track_id=track.id, indexer_id=indexer.id, title=title, download_id=download_id)
        )
    db.commit()
    monkeypatch.setattr(prowlarr, "fetch_indexers", lambda base_url, api_key: [])
    assert prowlarr.sync(db, config)["removed"] == 1
    release = db.query(Release).one()
    assert (release.title, release.indexer_id) == ("grabbed", None)
