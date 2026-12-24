import pytest

from app.services import musicbrainz as mb


def _recording() -> dict:
    return {
        "id": "recording-1",
        "title": "Test Song",
        "artist-credit": [
            {"artist": {"id": "a1", "name": "Artist One", "sort-name": "One, Artist"}},
            {"artist": {"id": "a2", "name": "Artist Two", "sort-name": "Two, Artist"}},
        ],
        "isrcs": ["US1234567890"],
        "length": 123456,
        "score": 92,
        "first-release-date": "2020-05-01",
        "releases": [
            {
                "id": "release-1",
                "title": "Test Album",
                "date": "2020-05-01",
                "country": "US",
                "release-group": {"primary-type": "Album"},
                "track-count": 10,
            }
        ],
    }


def test_parse_countries() -> None:
    assert mb.parse_countries("US,CA") == {"US", "CA"}
    assert mb.parse_countries(" us , ca ") == {"US", "CA"}
    assert mb.parse_countries("all") is None
    assert mb.parse_countries("") is None
    assert mb.parse_countries(None) is None


def test_release_options_filters_by_country() -> None:
    recording = {
        "id": "recording-1",
        "releases": [
            {
                "id": "us",
                "title": "US",
                "date": "1993-01-01",
                "status": "Official",
                "country": "US",
                "release-group": {"primary-type": "Album"},
            },
            {
                "id": "mx",
                "title": "MX",
                "date": "1993-01-01",
                "status": "Official",
                "country": "MX",
                "release-group": {"primary-type": "Album"},
            },
            {
                "id": "digital",
                "title": "Digital",
                "date": "2000-01-01",
                "status": "Official",
                "country": None,
                "release-group": {"primary-type": "Album"},
            },
        ],
    }
    assert [o["id"] for o in mb.release_options(recording, {"US", "CA"})] == ["us", "digital"]
    assert [o["id"] for o in mb.release_options(recording)] == ["us", "mx", "digital"]


def test_artist_credit_joins_all_artists() -> None:
    display, credits = mb.artist_credit(_recording())
    assert display == "Artist One, Artist Two"
    assert [c["mbid"] for c in credits] == ["a1", "a2"]


def test_release_options_are_summarized() -> None:
    options = mb.release_options(_recording())
    assert len(options) == 1
    assert options[0]["id"] == "release-1"
    assert options[0]["album_type"] == "Album"
    assert options[0]["track_count"] == 10


def test_release_options_prefers_official() -> None:
    recording = {
        "releases": [
            {
                "id": "bootleg",
                "title": "Live",
                "date": "2020-01-01",
                "status": "Bootleg",
                "release-group": {"primary-type": "Album"},
            },
            {
                "id": "official",
                "title": "Album",
                "date": "1997-05-01",
                "status": "Official",
                "release-group": {"primary-type": "Album"},
            },
        ]
    }
    options = mb.release_options(recording)
    assert [option["id"] for option in options] == ["official", "bootleg"]


def test_track_position_finds_recording() -> None:
    release = {
        "media": [
            {"position": 1, "tracks": [{"position": 3, "recording": {"id": "recording-1"}}]},
            {"position": 2, "tracks": [{"position": 1, "recording": {"id": "other"}}]},
        ]
    }
    assert mb.track_position(release, "recording-1") == (3, 1)
    assert mb.track_position(release, "missing") == (None, None)


def test_search_result_item_shape() -> None:
    item = mb.search_result_item(_recording())
    assert item["id"] == "recording-1"
    assert item["artist"] == "Artist One, Artist Two"
    assert item["length_ms"] == 123456
    assert item["releases"][0]["title"] == "Test Album"


def test_release_options_include_format_and_position() -> None:
    recording = {
        "id": "recording-1",
        "releases": [
            {
                "id": "release-1",
                "title": "Test Album",
                "date": "2020-05-01",
                "status": "Official",
                "release-group": {"primary-type": "Album"},
                "track-count": 2,
                "media": [
                    {
                        "position": 1,
                        "format": "CD",
                        "tracks": [
                            {"position": 1, "recording": {"id": "other"}},
                            {"position": 2, "recording": {"id": "recording-1"}},
                        ],
                    }
                ],
            }
        ],
    }
    options = mb.release_options(recording)
    assert options[0]["format"] == "CD"
    assert options[0]["track_number"] == 2
    assert options[0]["disc_number"] == 1


def test_release_detail_normalizes_full_release() -> None:
    raw = {
        "id": "release-1",
        "title": "Test Album",
        "date": "2020-05-01",
        "country": "US",
        "status": "Official",
        "barcode": "123",
        "release-group": {"primary-type": "Album"},
        "track-count": 2,
        "label-info": [{"catalog-number": "CAT-1", "label": {"name": "Label"}}],
        "media": [
            {
                "position": 1,
                "format": "CD",
                "track-count": 2,
                "tracks": [
                    {
                        "position": 1,
                        "title": "A",
                        "length": 1000,
                        "recording": {"id": "recording-1"},
                    }
                ],
            }
        ],
        "cover-art-archive": {"artwork": True, "front": True},
    }
    detail = mb.release_detail(raw)
    assert detail["format"] == "CD"
    assert detail["label"] == "Label"
    assert detail["catalog_number"] == "CAT-1"
    assert detail["has_cover_art"] is True
    assert detail["media"][0]["tracks"][0]["recording_id"] == "recording-1"


def test_query_escaping() -> None:
    assert mb._escape_query('a "b" \\ c') == 'a \\"b\\" \\\\ c'


class _FakeResponse:
    def __init__(self, status_code, headers=None, json_data=None):
        self.status_code = status_code
        self.headers = headers or {}
        self._json = json_data or {}

    def json(self):
        return self._json


class _FakeHttp:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def get(self, path, params=None):
        self.calls += 1
        return self.responses.pop(0)


def test_get_retries_rate_limit_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mb.time, "sleep", lambda _: None)
    client = mb.MusicBrainzClient()
    client._client = _FakeHttp(
        [_FakeResponse(503, {"Retry-After": "1"}), _FakeResponse(200, json_data={"ok": True})]
    )
    assert client._get("/recording/") == {"ok": True}


def test_get_rate_limit_exhausts_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mb.time, "sleep", lambda _: None)
    client = mb.MusicBrainzClient()
    http = _FakeHttp([_FakeResponse(503, {"Retry-After": "2"})] * mb.MusicBrainzClient._MAX_RETRIES)
    client._client = http

    with pytest.raises(mb.MusicBrainzError) as exc:
        client._get("/recording/")

    assert http.calls == mb.MusicBrainzClient._MAX_RETRIES
    assert "retry after 2s" in str(exc.value)
