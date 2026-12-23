from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.services.downloads as downloads
import app.services.importer as importer
import app.services.library as library
from app.core.track_files import parse_song
from app.db.models import AlbumTorrent, Artist, DownloadClient, Indexer, Release, Track
from app.db.session import SessionLocal
from app.main import app
from app.services.download_clients import DownloadItem
from app.services.download_clients.qbittorrent import QbittorrentClient

HASH = "ab" * 20
FILES = [
    "The Art of Loving/01 - The Art of Loving (Intro).mp3",
    "The Art of Loving/02 - Nice to Each Other.mp3",
    "The Art of Loving/07 - Man I Need.mp3",
    "The Art of Loving/cover.jpg",
]


class Response:
    def __init__(self, data=None, status_code=200):
        self.data = data
        self.status_code = status_code
        self.text = "Ok."

    def json(self):
        return self.data


class Qbit:
    """A small qBittorrent that keeps track of which files are switched on."""

    def __init__(self):
        self.torrents: dict[str, dict] = {}
        self.priority: dict[int, int] = {}
        self.added: list[str] = []

    def get(self, path, params=None):
        params = params or {}
        if path.endswith("/files"):
            return Response(
                [
                    {"index": i, "name": name, "size": 100, "priority": self.priority[i]}
                    for i, name in enumerate(FILES)
                ]
                if self.torrents
                else []
            )
        found = list(self.torrents.values())
        if "hashes" in params:
            found = [item for item in found if item["hash"] == params["hashes"]]
        return Response(found)

    def post(self, path, data=None, **kwargs):
        action = path.rsplit("/", 1)[1]
        if action == "add":
            self.added.append(data["urls"])
            self.priority = dict.fromkeys(range(len(FILES)), 1)
            self.torrents[HASH] = {
                "hash": HASH,
                "name": "The Art of Loving",
                "tags": data["tags"],
                "magnet_uri": f"magnet:?xt=urn:btih:{HASH}&tr=x",
            }
        if action == "filePrio":
            for index in data["id"].split("|"):
                self.priority[int(index)] = data["priority"]
        if action == "deleteTags":
            self.torrents[HASH]["tags"] = ""
        return Response()

    def wanted(self):
        return [index for index, priority in self.priority.items() if priority]


@pytest.fixture
def qbit(monkeypatch: pytest.MonkeyPatch):
    http = Qbit()

    def build(client):
        impl = QbittorrentClient(client)
        impl._http = http
        return impl

    monkeypatch.setattr(downloads, "build_client", build)
    monkeypatch.setattr(library, "find_studio_albums", lambda artist, title: ["The Art of Loving"])
    downloads._queue_clients.clear()
    downloads._queue_failures.clear()
    return http


def _grab(db) -> Release:
    """Grab "Man I Need", which was saved without an album."""
    artist = Artist(name="Olivia Dean")
    indexer = Indexer(name="Idx", url="http://x")
    db.add_all(
        [artist, indexer, DownloadClient(type="qbittorrent", name="q", host="h", api_key="k")]
    )
    db.flush()
    track = Track(artist_id=artist.id, title="Man I Need", status="wanted")
    release = Release(
        track=track,
        indexer_id=indexer.id,
        title="Olivia Dean - The Art of Loving (2025) [MP3 320]",
        download_url="http://prowlarr/1",
        grabbed=True,
    )
    db.add(release)
    db.commit()
    assert downloads.send_release(db, release) == "q"
    return release


def _open_album(client: TestClient) -> dict:
    albums = client.get("/api/v1/albums").json()
    assert [(album["title"], album["has_torrent"]) for album in albums] == [
        ("The Art of Loving", True)
    ]
    return client.get(f"/api/v1/albums/{albums[0]['id']}").json()


def test_grab_saves_album_torrent(qbit) -> None:
    db = SessionLocal()
    _grab(db)
    saved = db.query(AlbumTorrent).one()
    assert saved.magnet == f"magnet:?xt=urn:btih:{HASH}&tr=x"
    assert len(saved.files) == 3
    assert qbit.wanted() == [2]

    with TestClient(app) as client:
        songs = _open_album(client)["saved_torrents"][0]["songs"]
    assert [(song["title"], song["status"]) for song in songs] == [
        ("The Art of Loving (Intro)", "available"),
        ("Nice to Each Other", "available"),
        ("Man I Need", "requested"),
    ]


@pytest.mark.parametrize("removed", [False, True])
def test_request_another_song(qbit, removed) -> None:
    db = SessionLocal()
    _grab(db)
    if removed:
        qbit.torrents.clear()

    with TestClient(app) as client:
        torrent = _open_album(client)["saved_torrents"][0]
        url = f"/api/v1/albums/torrents/{torrent['id']}/request"
        assert client.post(url, json={"files": [FILES[1]]}).json() == {"requested": 1}
        # Asking twice changes nothing.
        assert client.post(url, json={"files": [FILES[1]]}).json() == {"requested": 0}
        assert client.post(url, json={"files": ["nope.mp3"]}).status_code == 409

        detail = _open_album(client)
        assert [song["status"] for song in detail["saved_torrents"][0]["songs"]] == [
            "available",
            "requested",
            "requested",
        ]
        assert {track["title"] for track in detail["tracks"]} == {
            "Man I Need",
            "Nice to Each Other",
        }

    if removed:
        assert qbit.added[1].startswith("magnet:")
        assert qbit.wanted() == [1]
        # The unfinished first song is picked up again shortly after.
        downloads.finish_selections(db)
        assert qbit.wanted() == [1, 2]
    else:
        # The first song stays switched on.
        assert len(qbit.added) == 1
        assert qbit.wanted() == [1, 2]


def test_failed_request_leaves_nothing_behind(qbit) -> None:
    db = SessionLocal()
    _grab(db)
    db.query(DownloadClient).update({"enabled": False})
    db.commit()
    with TestClient(app) as client:
        torrent = _open_album(client)["saved_torrents"][0]
        url = f"/api/v1/albums/torrents/{torrent['id']}/request"
        response = client.post(url, json={"files": [FILES[1]]})
        assert response.status_code == 409
        assert len(client.get("/api/v1/tracks").json()) == 1


def test_import_handles_every_requested_song(qbit, tmp_path: Path, monkeypatch) -> None:
    db = SessionLocal()
    _grab(db)
    with TestClient(app) as client:
        torrent = _open_album(client)["saved_torrents"][0]
        client.post(
            f"/api/v1/albums/torrents/{torrent['id']}/request", json={"files": [FILES[1]]}
        )

    imported = []

    def fake_import(db, path, track, release):
        imported.append((path.name, track.title))
        release.download_status = "imported"
        db.commit()
        return "imported"

    monkeypatch.setattr(importer, "import_file", fake_import)
    item = DownloadItem(HASH, "x", str(tmp_path / "The Art of Loving"), "trackarr", 1)
    monkeypatch.setattr(downloads, "scan_download_clients", lambda db: [item])

    # Only the first song has arrived: it must not be taken for the second.
    first = tmp_path / FILES[2]
    first.parent.mkdir()
    first.touch()
    importer.scan_imports(db)
    assert imported == [("07 - Man I Need.mp3", "Man I Need")]

    (tmp_path / FILES[1]).touch()
    importer.scan_imports(db)
    importer.scan_imports(db)
    assert imported[1:] == [("02 - Nice to Each Other.mp3", "Nice to Each Other")]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("A/CD 1/06. Karma Police.flac", ("Karma Police", 6, 1)),
        ("07 Man I Need.mp3", ("Man I Need", 7, None)),
        ("Radiohead - OK Computer - 06 - Karma Police.mp3", ("Karma Police", 6, None)),
        ("06 - Radiohead - Karma Police.mp3", ("Karma Police", 6, None)),
        ("2-01 Lift.flac", ("Lift", 1, 2)),
        ("03 - Song - Live.mp3", ("Song - Live", 3, None)),
        ("01_-_airbag.mp3", ("airbag", 1, None)),
    ],
)
def test_parse_song(name, expected) -> None:
    song = parse_song(name, "Radiohead", "OK Computer")
    assert (song["title"], song["track_number"], song["disc_number"]) == expected
