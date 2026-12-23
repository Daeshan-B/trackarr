"""Reading and writing the tags inside audio files."""

import logging
from dataclasses import dataclass
from pathlib import Path

import mutagen

from app.db.models import Track

logger = logging.getLogger(__name__)


@dataclass
class AudioInfo:
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    isrc: str | None = None
    recording_id: str | None = None
    bitrate: int | None = None


def _stringify(value) -> str | None:
    if isinstance(value, list):
        value = value[0] if value else None
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _tag_value(tags, names: list[str]) -> str | None:
    """Look a tag up by any of its names.

    Every format names tags differently, and some taggers vary the spelling, so
    names are compared exactly first and loosely after that.
    """
    for name in names:
        if name in tags:
            result = _stringify(tags[name])
            if result:
                return result

    def simplify(text: str) -> str:
        return text.upper().replace("_", "").replace(" ", "").replace("-", "")

    wanted = {simplify(name) for name in names}
    for key, value in tags.items():
        key_text = str(key)
        if key_text.upper().startswith("TXXX:"):
            key_text = key_text.split(":", 1)[1]
        if simplify(key_text) in wanted:
            result = _stringify(value)
            if result:
                return result
    return None


def read_audio_info(path: Path) -> AudioInfo:
    """Read a file's tags; an unreadable file gives an empty result."""
    try:
        audio = mutagen.File(str(path))
    except Exception as exc:
        logger.warning("Could not read the tags of %s: %s", path, exc)
        return AudioInfo()
    if audio is None:
        return AudioInfo()

    tags = audio.tags or {}
    bitrate = getattr(audio.info, "bitrate", None)
    return AudioInfo(
        title=_tag_value(tags, ["title", "TIT2", "\xa9nam"]),
        artist=_tag_value(tags, ["artist", "TPE1", "\xa9ART"]),
        album=_tag_value(tags, ["album", "TALB", "\xa9alb"]),
        isrc=_tag_value(tags, ["isrc", "TSRC"]),
        recording_id=_tag_value(tags, ["musicbrainz_recordingid", "MusicBrainz Recording Id"]),
        bitrate=int(bitrate // 1000) if bitrate else None,
    )


def _image_type(image: bytes) -> str:
    return "image/png" if image.startswith(b"\x89PNG") else "image/jpeg"


def _write_id3(audio, track: Track, artwork: bytes | None) -> None:
    from mutagen.id3 import APIC, TALB, TDRC, TIT2, TPE1, TPE2, TRCK

    if audio.tags is None:
        audio.add_tags()
    tags = audio.tags

    def frame(frame_cls, value):
        if value is None:
            return
        tags.delall(frame_cls.__name__)
        tags.add(frame_cls(encoding=3, text=str(value)))

    frame(TIT2, track.title)
    frame(TPE1, track.artist.name if track.artist else None)
    frame(TALB, track.album.title if track.album else None)
    frame(TPE2, track.artist.name if track.artist and track.album else None)
    frame(TRCK, track.track_number)
    frame(TDRC, track.album.year if track.album else None)

    if artwork:
        tags.delall("APIC")
        tags.add(APIC(encoding=3, mime=_image_type(artwork), type=3, desc="Cover", data=artwork))


def _write_vorbis(audio, track: Track, artwork: bytes | None, flac: bool) -> None:
    if audio.tags is None:
        audio.add_tags()
    tags = audio.tags
    tags["TITLE"] = track.title
    if track.artist:
        tags["ARTIST"] = track.artist.name
    if track.album:
        tags["ALBUM"] = track.album.title
        if track.artist:
            tags["ALBUMARTIST"] = track.artist.name
        if track.album.year:
            tags["DATE"] = str(track.album.year)
    if track.track_number:
        tags["TRACKNUMBER"] = str(track.track_number)
    if track.disc_number:
        tags["DISCNUMBER"] = str(track.disc_number)

    if artwork and flac:
        from mutagen.flac import Picture

        picture = Picture()
        picture.data = artwork
        picture.type = 3
        picture.mime = _image_type(artwork)
        audio.clear_pictures()
        audio.add_picture(picture)


def _write_mp4(audio, track: Track, artwork: bytes | None) -> None:
    from mutagen.mp4 import MP4Cover

    if audio.tags is None:
        audio.add_tags()
    tags = audio.tags
    tags["\xa9nam"] = track.title
    if track.artist:
        tags["\xa9ART"] = track.artist.name
    if track.album:
        tags["\xa9alb"] = track.album.title
        if track.artist:
            tags["aART"] = track.artist.name
        if track.album.year:
            tags["\xa9day"] = str(track.album.year)
    if track.track_number:
        tags["trkn"] = [(track.track_number, 0)]
    if artwork:
        png = _image_type(artwork) == "image/png"
        image_format = MP4Cover.FORMAT_PNG if png else MP4Cover.FORMAT_JPEG
        tags["covr"] = [MP4Cover(artwork, imageformat=image_format)]


def write_tags(path: Path, track: Track, artwork: bytes | None = None) -> None:
    """Tag a file with what Trackarr knows about the song.

    A song without tags still plays, so problems are logged and not raised.
    """
    suffix = path.suffix.lower()
    try:
        audio = mutagen.File(str(path))
    except Exception as exc:
        logger.warning("Could not open %s for tagging: %s", path, exc)
        return
    if audio is None:
        return

    try:
        if suffix in (".mp3", ".wav"):
            _write_id3(audio, track, artwork)
        elif suffix == ".flac":
            _write_vorbis(audio, track, artwork, flac=True)
        elif suffix in (".ogg", ".oga", ".opus"):
            _write_vorbis(audio, track, artwork, flac=False)
        elif suffix in (".m4a", ".mp4"):
            _write_mp4(audio, track, artwork)
        audio.save()
    except Exception as exc:
        logger.warning("Could not write tags to %s: %s", path, exc)
