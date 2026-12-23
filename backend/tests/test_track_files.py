from app.core.track_files import select_track_file

ALBUM_FILES = [
    (0, "Album/01 - Man I Need.flac"),
    (1, "Album/02 - Somebody Else.flac"),
    (2, "Album/03 - Third Song.flac"),
    (3, "Album/cover.jpg"),
]


def test_select_by_track_number() -> None:
    assert select_track_file(ALBUM_FILES, "Man I Need", track_number=1) == 0
    assert select_track_file(ALBUM_FILES, "Somebody Else", track_number=2) == 1
    assert select_track_file(ALBUM_FILES, "Third Song", track_number=3) == 2


def test_select_by_title_when_no_numbers() -> None:
    files = [(0, "Album/Man I Need.flac"), (1, "Album/Other Song.flac")]
    assert select_track_file(files, "Man I Need") == 0


def test_disc_and_track_numbers() -> None:
    files = [
        (0, "CD1/01 First.flac"),
        (1, "CD1/02 Second.flac"),
        (2, "CD2/01 Third.flac"),
    ]
    assert select_track_file(files, "Third", track_number=1, disc_number=2) == 2
    assert select_track_file(files, "First", track_number=1, disc_number=1) == 0


def test_ambiguous_match_returns_none() -> None:
    files = [(0, "CD1/Song.flac"), (1, "CD2/Song.flac")]
    assert select_track_file(files, "Song") is None


def test_exact_title_beats_other_versions_and_wrong_numbers() -> None:
    files = [
        (0, "Album/01 - Olivia Dean - The Art of Loving (Intro).flac"),
        (1, "Album/04 - Olivia Dean - Man I Need.flac"),
        (2, "Album/14 - Olivia Dean - Man I Need (Live).flac"),
    ]
    assert select_track_file(files, "Man I Need") == 1
    assert select_track_file(files, "Man I Need", track_number=1) == 1
    numbers = [(0, "03. 99 Problems.flac"), (1, "04. Problems.flac")]
    assert select_track_file(numbers, "99 Problems") == 0


def test_single_audio_file() -> None:
    assert select_track_file([(0, "Song.flac"), (1, "cover.jpg")], "Whatever") == 0


def test_no_audio_files() -> None:
    assert select_track_file([(0, "cover.jpg")], "Song") is None
