import pytest
from fastapi.testclient import TestClient

import app.services.indexers as indexer_service
from app.core.quality import (
    PRESETS,
    QUALITIES,
    is_audio_release,
    is_wanted_release,
    parse_allowed,
    parse_quality,
)
from app.core.track_files import select_track_file
from app.main import app


@pytest.mark.parametrize(
    ("title", "quality"),
    [
        ("Radiohead - OK Computer (1997,2009 Deluxe) [FLAC] 88", "FLAC"),
        ("Radiohead  OK Computer [2017 Remastered 24 48] FLAC 88", "FLAC 24bit"),
        ("Artist - Album [FLAC24]", "FLAC 24bit"),
        ("Artist - Album (24bit-96kHz) ALAC", "ALAC 24bit"),
        ("Radiohead OK Computer OKNOTOK 1997 2017 2CD 320", "MP3-320"),
        ("Radiohead - Karma Police [320 kpbs][SW]", "MP3-320"),
        ("radiohead_-_karma_police.mp3", "MP3"),
        ("Artist - Album MP3320", "MP3-320"),
        ("Artist - Album [MP3 V2]", "MP3-VBR-V2"),
        ("Artist - Album (2020) M4A 256kbps", "AAC-256"),
        ("Artist - Album [OPUS]", "Opus"),
        ("Artist - Magnum Opus", None),
        ("Ape Drums - Song", None),
        ("Wavves - King of the Beach", None),
        ("Radiohead-Karma_Police-CDS-1997-EOS", None),
    ],
)
def test_parse_quality(title: str, quality: str | None) -> None:
    assert parse_quality(title) == quality


@pytest.mark.parametrize(
    ("title", "categories", "expected"),
    [
        ("radiohead - karma police.pdf", [3000], False),
        ("Radiohead - Live 1080p BluRay FLAC", [3000], False),
        ("Radiohead - Karma Police x264", [], False),
        ("Radiohead - Meeting People Is Easy DVDRip", [], False),
        ("Radiohead - OK Computer Songbook", [], False),
        ("Radiohead - OK Computer [FLAC + PDF booklet]", [], True),
        ("Radiohead - OK Computer Blu-ray Audio FLAC", [], True),
        ("Radiohead - OK Computer", [], True),
        ("Radiohead - OK Computer", [3000, 100021], True),
        ("Radiohead - OK Computer", [100021], True),
        ("Radiohead - OK Computer", [8000], True),
        ("Radiohead - OK Computer", [7000, 7020], False),
        ("Diet Recipes By Olivia Deangelo", [7020, 8000], False),
        ("Radiohead  OK Computer (1997)  album art PNG", [8000], False),
        ("Radiohead - OK Computer WEB-DL [24 BIT][96 KHZ]", [3000], True),
        ("Radiohead - Karma Police", [3000, 3020], False),
        # A stated audio format outranks an indexer's odd category.
        ("Radiohead - OK Computer [FLAC]", [2000], True),
    ],
)
def test_is_audio_release(title: str, categories: list[int], expected: bool) -> None:
    assert is_audio_release(title, categories) is expected


def test_profile_limits_qualities() -> None:
    lossless = set(PRESETS["Lossless"])
    assert is_wanted_release({"title": "A - B [FLAC]"}, lossless)
    assert not is_wanted_release({"title": "A - B [MP3 320]"}, lossless)
    assert not is_wanted_release({"title": "A - B"}, lossless)
    assert parse_allowed("any") == set(QUALITIES)
    assert parse_allowed("FLAC, MP3-320, nonsense") == {"FLAC", "MP3-320"}


def test_quality_rank_and_track_quality() -> None:
    from app.core.quality import is_better_quality, quality_rank, track_quality

    assert quality_rank("FLAC") < quality_rank("MP3-320") < quality_rank("MP3-128")
    assert quality_rank(None) > quality_rank("FLAC")
    assert track_quality("FLAC", None) == "FLAC"
    assert track_quality("MP3", 320) == "MP3-320"
    assert track_quality("MP3", 200) == "MP3-192"
    assert track_quality("MP3", None) == "MP3"
    assert track_quality("M4A", None) == "AAC"
    assert is_better_quality("FLAC", "MP3-320")
    assert not is_better_quality("MP3-128", "MP3-320")
    assert not is_better_quality("FLAC", "FLAC")


def test_search_falls_through_when_album_hits_are_excluded() -> None:
    class Client:
        def search(self, query, categories=None):
            if query == "Radiohead OK Computer":
                return [{"title": "Radiohead - OK Computer.pdf"}]
            return [{"title": "Radiohead - Karma Police [FLAC]"}]

    found = indexer_service._search_indexer(
        Client(),
        indexer_service.SearchTerms(
            title="Karma Police",
            artist="Radiohead",
            attempts=[
                ("Radiohead OK Computer", "album", "OK Computer"),
                ("Radiohead Karma Police", "track", ""),
            ],
            categories=[],
            allowed={"FLAC"},
        ),
    )
    assert [item["title"] for item in found] == ["Radiohead - Karma Police [FLAC]"]


def test_qualities_api_and_validation() -> None:
    with TestClient(app) as client:
        body = client.get("/api/v1/settings/qualities").json()
        assert [preset["name"] for preset in body["presets"]] == ["Any", "Lossless", "Standard"]
        assert client.get("/api/v1/settings").json()["allowed_qualities"] == "any"

        for bad in ("", "nonsense"):
            response = client.put("/api/v1/settings", json={"allowed_qualities": bad})
            assert response.status_code == 422
        saved = client.put("/api/v1/settings", json={"allowed_qualities": "FLAC,MP3-320"})
        assert saved.json()["allowed_qualities"] == "FLAC,MP3-320"


def test_video_is_never_picked_as_the_track() -> None:
    files = [(0, "Karma Police.mp4"), (1, "Karma Police.wma")]
    assert select_track_file(files, "Karma Police") == 1
