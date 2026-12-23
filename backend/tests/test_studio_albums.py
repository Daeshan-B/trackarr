import pytest

import app.services.indexers as indexer_service
import app.services.library as library
from app.db.models import Album, Artist, Indexer, Release, Track
from app.db.session import SessionLocal
from app.services.downloads import track_selection
from app.services.musicbrainz import MusicBrainzError

# conftest replaces the attribute for every test; keep the real one.
find_studio_albums = library.find_studio_albums


def _mb_release(title, artist="Radiohead", status="Official", kind="Album", secondary=None):
    return {
        "title": title,
        "status": status,
        "artist-credit": [{"name": artist}],
        "release-group": {"primary-type": kind, "secondary-types": secondary},
    }


def _track(db, album: str | None = None, number: int | None = None) -> Track:
    artist = Artist(name="Olivia Dean")
    db.add(artist)
    db.flush()
    row = Album(artist_id=artist.id, title=album, album_type="Single") if album else None
    if row:
        db.add(row)
        db.flush()
    track = Track(
        artist_id=artist.id,
        album_id=row.id if row else None,
        title="Man I Need",
        track_number=number,
        status="wanted",
    )
    db.add(track)
    db.add(Indexer(name="Idx", url="http://x", enabled=True))
    db.commit()
    return track


def test_find_studio_albums(monkeypatch: pytest.MonkeyPatch) -> None:
    recordings = [
        {
            "releases": [
                _mb_release("Human Rights Concerts", artist="Various Artists"),
                _mb_release("OK Computer OKNOTOK 1997 2017"),
                _mb_release("OK Computer"),
                _mb_release("OK Computer"),
                _mb_release("Bootleg", status="Bootleg"),
                _mb_release("Karma Police", kind="Single"),
                _mb_release("I Might Be Wrong", secondary=["Live"]),
                _mb_release("The Best Of", secondary=["Compilation"]),
            ]
        }
    ]
    client = type(
        "Client", (), {"search_album_recordings": lambda self, artist, title: recordings}
    )()
    monkeypatch.setattr(library, "get_musicbrainz_client", lambda: client)
    assert find_studio_albums("Radiohead", "Karma Police") == ["OK Computer"]


class FakeTorznab:
    results: dict[str, list[dict]] = {}
    queries: list[str] = []

    def __init__(self, url, api_key=None):
        pass

    def search(self, query, categories=None):
        self.queries.append(query)
        return self.results.get(query, [])

    def close(self):
        pass


@pytest.fixture
def torznab(monkeypatch: pytest.MonkeyPatch):
    fake = type("Fake", (FakeTorznab,), {"queries": [], "results": {}})
    monkeypatch.setattr(indexer_service, "TorznabClient", fake)
    return fake


@pytest.mark.parametrize("album", [None, "Man I Need"])
def test_search_uses_studio_album(torznab, monkeypatch, album) -> None:
    lookups = []

    def lookup(artist, title):
        lookups.append(title)
        return ["The Art of Loving"]

    monkeypatch.setattr(library, "find_studio_albums", lookup)
    torznab.results = {
        "Olivia Dean The Art of Loving": [
            {"title": "Olivia Dean - The Art Of Loving [FLAC]", "guid": "1", "seeders": 111}
        ]
    }
    db = SessionLocal()
    track = _track(db, album)
    releases, _ = indexer_service.search_track(db, track)
    indexer_service.search_track(db, track)

    assert [release.seeders for release in releases] == [111]
    assert lookups == ["Man I Need"]


def test_search_continues_past_dead_torrents(torznab, monkeypatch) -> None:
    torznab.results = {
        "Olivia Dean Man I Need": [
            {"title": "Olivia Dean - Man I Need", "guid": "1", "seeders": 0}
        ],
        "Man I Need": [{"title": "Man I Need - Olivia Dean", "guid": "2", "seeders": 7}],
    }
    db = SessionLocal()
    releases, _ = indexer_service.search_track(db, _track(db))
    assert [release.seeders for release in releases] == [7, 0]


def test_search_survives_musicbrainz_failure(torznab, monkeypatch) -> None:
    def fail(artist, title):
        raise MusicBrainzError("busy")

    monkeypatch.setattr(library, "find_studio_albums", fail)
    torznab.results = {
        "Olivia Dean Man I Need": [{"title": "Olivia Dean - Man I Need", "guid": "1", "seeders": 3}]
    }
    db = SessionLocal()
    releases, errors = indexer_service.search_track(db, _track(db))
    assert (len(releases), errors) == (1, [])


def test_track_number_only_applies_to_its_own_album() -> None:
    db = SessionLocal()
    track = _track(db, "Man I Need", number=1)
    album = Release(track=track, title="Olivia Dean - The Art of Loving [FLAC]")
    single = Release(track=track, title="Olivia Dean - Man I Need [FLAC]")
    assert track_selection(album).track_number is None
    assert track_selection(single).track_number == 1
    db.rollback()
