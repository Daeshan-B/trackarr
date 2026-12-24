import pytest
from fastapi.testclient import TestClient

import app.services.automation as automation
import app.services.downloads as downloads
import app.services.indexers as indexers
from app.core.config import get_settings
from app.db.models import Artist, DownloadClient, History, Indexer, Release, Track
from app.db.session import SessionLocal
from app.main import app
from app.services import stalled
from app.services.download_clients import DownloadClientError, QueueItem
from app.tasks import jobs, scheduler


class Client:
    """Download client double that records what it was asked to do."""

    def __init__(self):
        self.items = {}
        self.removed = []
        self.added = []
        self.stopped = []

    def queue_items(self, category=None):
        assert category == "trackarr"
        return list(self.items.values())

    def add_url(self, url, **kwargs):
        self.added.append(url)
        self.items[url] = QueueItem(id=url, name=url, status="downloading")
        return url

    def select_track(self, item_id, selection):
        return item_id

    def torrent_details(self, item_id):
        return None

    def remove(self, item_id, delete_files):
        self.removed.append((item_id, delete_files))
        del self.items[item_id]

    def stop(self, item_id):
        self.stopped.append(item_id)


@pytest.fixture
def client(monkeypatch):
    fake = Client()
    downloads._queue_clients.clear()
    downloads._queue_failures.clear()
    monkeypatch.setattr(downloads, "build_client", lambda row: fake)
    monkeypatch.setattr(get_settings(), "min_seeders", 1)
    monkeypatch.setattr(get_settings(), "auto_grab", True)
    db = SessionLocal()
    db.add(DownloadClient(type="qbittorrent", name="q", host="h", category="trackarr"))
    db.add(Indexer(name="i", url="http://i"))
    db.commit()
    return fake


def _track(title="Song", download_id="old", status="queued") -> Track:
    db = SessionLocal()
    artist = db.query(Artist).first() or Artist(name="A")
    db.add(artist)
    db.flush()
    track = Track(artist_id=artist.id, title=title, status="wanted")
    db.add(track)
    db.flush()
    if download_id:
        _release(track, download_id, download_id=download_id, download_status=status)
    db.commit()
    return track


def _release(track, url, **extra) -> Release:
    db = SessionLocal()
    release = Release(
        track_id=track.id,
        indexer_id=db.query(Indexer).one().id,
        title=f"A - {track.title} {url}",
        download_url=url,
        info_hash=url,
        seeders=5,
        **extra,
    )
    db.add(release)
    db.commit()
    return release


def _dead(client, item_id="old", **extra):
    client.items[item_id] = QueueItem(id=item_id, name=item_id, status="stalled", **extra)


@pytest.fixture
def found(monkeypatch):
    """What a search returns: every release stored for the track."""
    searched = []

    def search(db, track):
        searched.append(track.title)
        return list(track.releases), []

    monkeypatch.setattr(indexers, "search_track", search)
    return searched


def _check(times) -> dict | None:
    result = None
    for _ in range(times):
        result = stalled.check_stalled(SessionLocal()) or result
    return result


SIX_HOURS = 6 * 60 // stalled.CHECK_MINUTES


def test_dead_download_is_replaced(client, found) -> None:
    track = _track()
    _release(track, "new")
    _dead(client)
    # The first check only notes the starting point.
    assert _check(SIX_HOURS) is None
    assert _check(1) == {"stalled": 1, "replaced": 1}
    assert client.added == ["new"]
    assert client.removed == [("old", True)]
    statuses = {r.download_url: r.download_status for r in SessionLocal().query(Release)}
    assert statuses == {"old": "failed", "new": "queued"}

    # The failed one is never picked automatically again.
    db = SessionLocal()
    old = db.query(Release).filter_by(download_url="old").one()
    assert automation.choose_release([old], get_settings()) is None


def test_progress_and_pauses_reset_or_hold_the_clock(client, found) -> None:
    _release(_track(), "new")
    _dead(client)
    _check(SIX_HOURS)
    client.items["old"].downloaded = 10
    assert _check(SIX_HOURS) is None
    client.items["old"].status = "paused"
    assert _check(SIX_HOURS * 2) is None
    assert client.removed == []


def test_nothing_better_keeps_the_download(client, found) -> None:
    _track()
    _dead(client)
    assert _check(SIX_HOURS + 1) == {"stalled": 1, "replaced": 0}
    assert client.removed == []
    # It waits the full time again before the next search.
    assert _check(1) is None
    assert found == ["Song"]


def test_zero_turns_it_off(client, found, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "stalled_timeout_hours", 0)
    _track()
    _dead(client)
    assert _check(SIX_HOURS * 2) is None


def test_torrent_with_a_finished_song_is_kept(client, found) -> None:
    _track("Done", status="imported")
    _release(_track("Waiting"), "new")
    _dead(client)
    with TestClient(app) as http:
        client_id = SessionLocal().query(DownloadClient).one().id
        body = http.post(f"/api/v1/downloads/{client_id}/old/retry").json()
    assert body["replaced"] == 1
    assert client.removed == []


def test_remove_download(client) -> None:
    _track()
    _dead(client)
    client_id = SessionLocal().query(DownloadClient).one().id
    with TestClient(app) as http:
        url = f"/api/v1/downloads/{client_id}"
        assert http.delete(f"{url}/not-ours").status_code == 404
        assert http.delete(f"{url}/old?delete_files=true").status_code == 204
        assert http.delete(f"{url}/old").status_code == 404
        assert http.get("/api/v1/tracks").json()[0]["status"] == "wanted"
    assert client.removed == [("old", True)]
    db = SessionLocal()
    assert db.query(Release).one().download_status == "removed"
    assert db.query(History).one().event == "remove"


def test_wanted_search_skips_songs_already_downloading(client, found) -> None:
    _track("Busy")
    _track("Gone", download_id="vanished")
    _track("New", download_id=None)
    _dead(client)
    stats = automation.search_wanted(SessionLocal(), force=True)
    assert (stats["searched"], stats["downloading"]) == (2, 1)
    assert sorted(found) == ["Gone", "New"]


@pytest.mark.parametrize(("auto_grab", "busy", "grabbed"), [(1, 0, 1), (0, 0, 0), (1, 1, 0)])
def test_rss_grabs_new_releases(client, monkeypatch, auto_grab, busy, grabbed) -> None:
    monkeypatch.setattr(get_settings(), "auto_grab", bool(auto_grab))

    class Feed:
        def __init__(self, *args):
            pass

        def rss(self, categories):
            item = {"title": "A - Song [FLAC]", "download_url": "rss", "seeders": 5}
            return [{**item, "info_hash": "rss", "guid": "g", "quality": "FLAC"}]

        def close(self):
            pass

    monkeypatch.setattr(automation, "TorznabClient", Feed)
    _track(download_id="old" if busy else None)
    if busy:
        _dead(client)
    assert automation.sync_rss(SessionLocal())["grabbed"] == grabbed
    # The same release is not grabbed twice.
    assert automation.sync_rss(SessionLocal())["grabbed"] == 0
    assert client.added == ["rss"] * grabbed


def test_changed_intervals_apply_immediately() -> None:
    def seconds(job_id):
        return scheduler.scheduler.get_job(job_id).trigger.interval.total_seconds()

    with TestClient(app) as http:
        assert seconds("rss_sync") == 15 * 60
        body = {"rss_sync_interval_minutes": 30, "import_scan_interval_seconds": 0}
        assert http.put("/api/v1/settings", json=body).status_code == 200
        assert seconds("rss_sync") == 30 * 60
        assert seconds("import_scan") == 10
    with TestClient(app):
        assert seconds("rss_sync") == 30 * 60


@pytest.mark.parametrize("enabled", [True, False])
def test_auto_import_can_be_turned_off(monkeypatch, enabled) -> None:
    from app.services import importer

    calls = []
    monkeypatch.setattr(importer, "scan_imports", calls.append)
    monkeypatch.setattr(get_settings(), "auto_import", enabled)
    jobs.scan_imports()
    assert len(calls) == enabled


def test_stop_seeding_stops_shared_enough(client, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "seed_ratio", 2.0)
    _track(download_id="old", status="imported")
    client.items["old"] = QueueItem(
        id="old", name="old", status="completed", seeding=True, ratio=3.0
    )
    assert downloads.stop_seeding(SessionLocal()) == {"stopped": 1}
    assert client.stopped == ["old"]

    # Below the ratio, or not seeding, it is left alone.
    client.stopped.clear()
    client.items["old"].ratio = 1.0
    assert downloads.stop_seeding(SessionLocal()) is None
    assert client.stopped == []


def test_failed_send_can_be_grabbed_again(client, found, monkeypatch) -> None:
    def refuse(*args, **kwargs):
        raise DownloadClientError("disk full")

    monkeypatch.setattr(client, "add_url", refuse, raising=False)
    track = _track(download_id=None)
    release = _release(track, "new")
    with TestClient(app) as http:
        url = f"/api/v1/tracks/{track.id}/grab"
        body = http.post(url, json={"release_id": release.id}).json()
    assert body["release"]["grabbed"] is False
    assert "disk full" in body["message"]
    assert automation.search_wanted(SessionLocal(), force=True)["grabbed"] == 0


def test_seeders_can_go_down_and_usenet_has_none() -> None:
    db = SessionLocal()
    db.add(Indexer(name="i", url="http://i"))
    db.commit()
    track, indexer = _track(download_id=None), db.query(Indexer).one()
    item = {"title": "A - Song", "info_hash": "h", "seeders": 50}

    def search(*seeders):
        seen = {}
        for count in seeders:
            indexers.save_search_result(db, track, indexer, {**item, "seeders": count}, seen)
        return next(iter(seen.values()))

    assert search(50).seeders == 50
    assert search(0).seeders == 0
    # Within one search, the indexer that knows most seeders is right.
    assert search(3, 9, 4).seeders == 9

    usenet = Release(title="A - Song", seeders=None)
    assert automation.choose_release([usenet], get_settings()) is usenet
