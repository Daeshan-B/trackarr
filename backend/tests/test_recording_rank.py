import pytest

from app.services import musicbrainz as mb
from app.services.recording_rank import rank_recordings, version_label


def _release(title, kind="Album", status="Official", secondary=None, artist=None, date=None):
    release = {
        "id": title,
        "title": title,
        "status": status,
        "date": date,
        "release-group": {"primary-type": kind, "secondary-types": secondary or []},
    }
    if artist:
        release["artist-credit"] = [{"name": artist}]
    return release


def _recording(id, releases, title="Smack That", artist="Akon", note=None, **extra):
    return {
        "id": id,
        "title": title,
        "artist-credit": [{"name": artist, "artist": {"name": artist}}],
        "disambiguation": note,
        "releases": releases,
        "score": 100,
        **extra,
    }


ORIGINAL = _recording(
    "original",
    [
        _release("Hitzone 40", secondary=["Compilation"], artist="Various Artists", date="2006"),
        *[_release("Konvicted", artist="Akon", date="2006-11")] * 5,
    ],
    score=88,
)
CASINO = _recording(
    "casino",
    [_release("Casino Royale", secondary=["DJ-mix"], artist="DJ Rectangle")],
    note="part of “Casino Royale” DJ‐mix",
)
VIDEO = _recording("video", [_release("Konvicted", artist="Akon")], video=True)
SINGLE = _recording("single", [_release("Smack That", kind="Single")])
LIVE = _recording("live", [_release("Konvicted", artist="Akon")], note="live, 2007: Paris")
REMIX = _recording("remix", [_release("The Re-Up")] * 3, title="Smack That (remix)")
COVER = _recording("cover", [_release("Covers")] * 9, artist="8-Bit Arcade")


def _ids(artist, title, recordings):
    return [item["id"] for item in rank_recordings(recordings, artist, title)]


def test_original_beats_mixes_videos_and_covers() -> None:
    ids = _ids("akon", "smack that", [COVER, CASINO, VIDEO, LIVE, REMIX, SINGLE, ORIGINAL])
    assert ids[:2] == ["original", "single"]
    assert ids[-1] == "cover"


def test_most_released_wins_without_an_artist() -> None:
    obscure = _recording("obscure", [_release("My Album")], artist="Nobody")
    assert _ids(None, "Smack That", [obscure, CASINO, ORIGINAL])[0] == "original"


def test_asking_for_a_remix_finds_it() -> None:
    assert _ids("Akon", "Smack That remix", [ORIGINAL, REMIX])[0] == "remix"
    assert version_label(REMIX, "smack that remix") == "Album"


def test_version_words_in_the_song_name_are_not_held_against_it() -> None:
    song = _recording("song", [_release("Definitely Maybe")], title="Live Forever")
    assert version_label(song, "Live Forever") == "Album"
    concert = {**song, "id": "concert", "disambiguation": "live, 1994: Chicago"}
    assert version_label(concert, "Live Forever") == "Live"
    assert _ids(None, "Live Forever", [concert, song]) == ["song", "concert"]
    assert version_label(LIVE, "Smack That live") == "Album"


def test_other_scripts_are_compared() -> None:
    right = _recording("right", [_release("A")], title="夜に駆ける", artist="YOASOBI")
    wrong = _recording("wrong", [_release("A")] * 3, title="群青", artist="YOASOBI")
    assert _ids("YOASOBI", "夜に駆ける", [wrong, right])[0] == "right"


@pytest.mark.parametrize(
    ("recording", "label"),
    [
        (ORIGINAL, "Album"),
        (SINGLE, "Single"),
        (CASINO, "DJ mix"),
        (LIVE, "Live"),
        (VIDEO, "Video"),
        (_recording("none", []), None),
    ],
)
def test_version_label(recording, label) -> None:
    assert version_label(recording, "Smack That") == label


def test_own_album_is_the_default_release() -> None:
    assert mb.release_options(ORIGINAL)[0]["title"] == "Konvicted"


def _client(monkeypatch, responses):
    client = mb.MusicBrainzClient()
    calls = []

    def get(path, params=None):
        calls.append(params)
        response = responses[len(calls) - 1]
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(client, "_get", get)
    return client, calls


def test_search_tops_up_from_the_unfiltered_query(monkeypatch) -> None:
    client, calls = _client(
        monkeypatch,
        [
            {"count": 1, "recordings": [ORIGINAL]},
            {"count": 2, "recordings": [CASINO, ORIGINAL]},
        ],
    )
    results = client.search_recordings("Akon", "Smack That", limit=5)
    assert [item["id"] for item in results] == ["original", "casino"]
    assert "NOT comment" in calls[0]["query"]
    assert "NOT comment" not in calls[1]["query"]


def test_search_keeps_what_it_has_when_busy(monkeypatch) -> None:
    client, calls = _client(
        monkeypatch, [{"count": 500, "recordings": [ORIGINAL]}, mb.MusicBrainzError("busy")]
    )
    assert len(client.search_recordings(None, "Smack That", limit=1)) == 1
    assert [call["offset"] for call in calls] == [0, 100]


def test_search_for_a_version_also_looks_unfiltered(monkeypatch) -> None:
    client, calls = _client(
        monkeypatch,
        [{"count": 1, "recordings": [ORIGINAL]}, {"count": 1, "recordings": [REMIX]}],
    )
    results = client.search_recordings("Akon", "Smack That remix", limit=1)
    assert [item["id"] for item in results] == ["remix"]
    assert "NOT comment" not in calls[1]["query"]
