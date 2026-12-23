import json

import pytest
from fastapi.testclient import TestClient

import app.services.library as library
import app.services.lists as lists
from app.db.session import SessionLocal
from app.main import app


def test_convert_normalizes_cleans_and_sorts() -> None:
    raw = [
        {"Artist": "  A  ", "Title": "Song", "Album": "Alb", "Year": "2020"},
        {"artist_name": "A", "track": "Song", "album_title": "Alb"},
        {"combined": "A - Song"},
        {"title": "Missing Artist"},
        {"name": "Just A Name"},
        "B - Other",
    ]
    result = lists.convert(raw)
    assert len(result.rows) == 3
    assert result.duplicates == 1
    assert result.invalid == 2
    assert [row.artist for row in result.rows] == ["A", "A", "B"]
    assert {row.album for row in result.rows} == {"Alb", None}


def test_parse_csv() -> None:
    content = b"artist,title,album,year\nA,Song,Alb,2020\n"
    rows = lists.parse_upload("list.csv", content)
    assert rows == [{"artist": "A", "title": "Song", "album": "Alb", "year": "2020"}]


def test_parse_json_container() -> None:
    data = {"tracks": [{"artist": "A", "title": "Song"}]}
    rows = lists.parse_upload("list.json", json.dumps(data).encode())
    assert rows == [{"artist": "A", "title": "Song"}]


def test_parse_json_list() -> None:
    data = [{"artist": "A", "title": "Song"}]
    rows = lists.parse_upload("list.json", json.dumps(data).encode())
    assert rows == data


def test_convert_preserves_source_order_when_unsorted() -> None:
    result = lists.convert(
        [{"artist": "B", "title": "X"}, {"artist": "A", "title": "Y"}], sort=False
    )
    assert [row.artist for row in result.rows] == ["B", "A"]


class FakeMusicBrainz:
    def search_recordings(self, artist, title, limit=10):
        return [
            {
                "id": "rec-1",
                "title": title,
                "releases": [
                    {
                        "id": "rel-1",
                        "title": "Alb",
                        "date": "2020-01-01",
                        "release-group": {"primary-type": "Album"},
                        "track-count": 5,
                    }
                ],
            }
        ]

    def get_recording(self, mbid):
        return {
            "id": mbid,
            "title": "Song",
            "artist-credit": [
                {"artist": {"id": "a1", "name": "A", "sort-name": "A"}}
            ],
            "isrcs": [],
            "releases": [
                {
                    "id": "rel-1",
                    "title": "Alb",
                    "date": "2020-01-01",
                    "release-group": {"primary-type": "Album"},
                    "track-count": 5,
                }
            ],
        }

    def get_release(self, mbid):
        return {
            "id": mbid,
            "title": "Alb",
            "date": "2020-01-01",
            "release-group": {"primary-type": "Album"},
            "media": [
                {"position": 1, "tracks": [{"position": 1, "recording": {"id": "rec-1"}}]}
            ],
        }


def test_import_rows_adds_tracks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(library, "get_musicbrainz_client", lambda: FakeMusicBrainz())
    db = SessionLocal()
    rows = [lists.ImportRow(artist="A", title="Song", album="Alb", year=2020)]
    stats = lists.import_rows(db, rows)
    assert stats["added"] == 1
    assert stats["failed"] == 0


def test_preview_api() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/import/preview",
            files={"file": ("list.csv", b"artist,title\nA,Song\n", "text/csv")},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] == 1
    assert body["rows"][0]["artist"] == "A"


def test_preview_api_bad_file() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/import/preview",
            files={"file": ("list.json", b"{not json", "application/json")},
        )
    assert response.status_code == 400


def test_export_json() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/export/tracks.json")
    assert response.status_code == 200
    assert response.json() == []
