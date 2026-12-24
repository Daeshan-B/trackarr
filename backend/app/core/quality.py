"""Audio qualities, download profiles and the non-audio exclusions.

Quality names, groups and preset profiles follow Lidarr. One deliberate
difference: Lidarr calls an MP3 without a stated bitrate "Unknown"; here it
keeps its format, so "Unknown" only means the title names no format at all.
"""

import re

AUDIO_EXTENSIONS = {
    ".aac",
    ".aif",
    ".aifc",
    ".aiff",
    ".alac",
    ".ape",
    ".flac",
    ".m4a",
    ".m4b",
    ".m4p",
    ".mp2",
    ".mp3",
    ".oga",
    ".ogg",
    ".opus",
    ".wav",
    ".wma",
    ".wv",
}

UNKNOWN = "Unknown"
ANY = "any"

QUALITY_GROUPS: list[tuple[str, list[str]]] = [
    (
        "Lossless",
        ["FLAC 24bit", "FLAC", "ALAC 24bit", "ALAC", "WAV", "APE", "WavPack"],
    ),
    ("High quality lossy", ["MP3-320", "MP3-VBR-V0", "AAC-320"]),
    ("Mid quality lossy", ["MP3-256", "MP3-VBR-V2", "AAC-256"]),
    ("Low quality lossy", ["MP3-192", "AAC-192", "WMA"]),
    ("Poor quality lossy", ["MP3-160", "MP3-128", "MP3-96"]),
    ("Bitrate not stated", ["MP3", "AAC", "OGG Vorbis", "Opus"]),
    ("Format not stated", [UNKNOWN]),
]
QUALITIES = [quality for _, names in QUALITY_GROUPS for quality in names]

_PRESET_GROUPS = {
    "Any": [name for name, _ in QUALITY_GROUPS],
    "Lossless": ["Lossless"],
    "Standard": [
        "High quality lossy",
        "Mid quality lossy",
        "Low quality lossy",
        "Bitrate not stated",
    ],
}
PRESETS = {
    preset: [quality for name, names in QUALITY_GROUPS if name in groups for quality in names]
    for preset, groups in _PRESET_GROUPS.items()
}


def quality_rank(quality: str | None) -> int:
    """Lower is better; unknown qualities rank last."""
    for index, (_, names) in enumerate(QUALITY_GROUPS):
        if quality in names:
            return index
    return len(QUALITY_GROUPS)


def track_quality(file_format: str | None, bitrate: int | None) -> str | None:
    """The quality name of an imported file, from its format and bitrate."""
    fmt = (file_format or "").upper()
    if fmt in ("FLAC", "ALAC", "WAV", "APE"):
        return fmt
    if fmt == "WV":
        return "WavPack"
    if fmt == "MP3":
        for threshold, name in (
            (320, "MP3-320"),
            (256, "MP3-256"),
            (192, "MP3-192"),
            (160, "MP3-160"),
            (128, "MP3-128"),
        ):
            if (bitrate or 0) >= threshold:
                return name
        return "MP3"
    if fmt in ("M4A", "AAC"):
        return "AAC"
    if fmt in ("OGG", "OGA", "OPUS"):
        return "OGG Vorbis"
    return None


def is_better_quality(release_quality: str | None, current_quality: str | None) -> bool:
    """Whether a release is a higher quality than what a track already has."""
    return quality_rank(release_quality) < quality_rank(current_quality)


def parse_allowed(raw: str | None) -> set[str]:
    """Return the allowed qualities from the comma-separated setting."""
    names = {part.strip() for part in (raw or ANY).split(",")}
    if ANY in names:
        return set(QUALITIES)
    return names & set(QUALITIES)


# "Ape" and "Opus" are ordinary words, so they only count in brackets or as a
# file extension.
_CODECS = [
    (re.compile(pattern, re.IGNORECASE), codec)
    for pattern, codec in (
        (r"\b(?:web)?flac(?:[ ]?24(?:[-. ]?bit)?)?\b|\btr24\b", "FLAC"),
        (r"\balac\b", "ALAC"),
        (r"\bwma\d?\b", "WMA"),
        (r"\b(?:wavpack|wv)\b", "WavPack"),
        (r"\b(?:wav|pcm)\b", "WAV"),
        (r"\bmp3(?=\b|\d)", "MP3"),
        (r"\b(?:aac|m4a|m4b|m4p)\b", "AAC"),
        (r"\b(?:ogg|oga|vorbis)\b", "OGG Vorbis"),
        (r"[\[(][^\])]*\bopus\b[^\])]*[\])]|\.opus$", "Opus"),
        (r"[\[(][^\])]*\bape\b[^\])]*[\])]|\.ape$|monkey's audio", "APE"),
    )
]
_24_BIT = re.compile(
    r"24[-. ]?bit|\b(?:flac[ ]?|tr)24\b|\b24[-./ ](?:44|48|88|96|176|192)",
    re.IGNORECASE,
)
_BITRATE = re.compile(r"(?<!\d)(320|256|192|160|128|96)(?!\d)(?![ ]?khz)", re.IGNORECASE)
_VBR = re.compile(r"\bV([02])\b", re.IGNORECASE)


def parse_quality(title: str | None) -> str | None:
    """Best-effort quality from a release title; ``None`` when none is named."""
    name = (title or "").replace("_", " ").strip()
    codec = next((codec for pattern, codec in _CODECS if pattern.search(name)), None)

    if codec in ("FLAC", "ALAC"):
        return f"{codec} 24bit" if _24_BIT.search(name) else codec

    bitrate = _BITRATE.search(name.replace("MP3", "MP3 "))
    if codec in ("MP3", "AAC"):
        vbr = _VBR.search(name)
        if codec == "MP3" and vbr:
            return f"MP3-VBR-V{vbr.group(1)}"
        quality = f"{codec}-{bitrate.group(1)}" if bitrate else codec
        return quality if quality in QUALITIES else codec
    if codec is not None:
        return codec

    # Like Lidarr, treat a bare bitrate as MP3.
    if re.search(r"\bV0\b", name):
        return "MP3-VBR-V0"
    if bitrate and bitrate.group(1) in ("320", "256", "192") and not _24_BIT.search(name):
        return f"MP3-{bitrate.group(1)}"
    return None


# These settle it on their own, even next to an audio format: a 1080p concert
# with FLAC sound is still a video.
_NOT_AUDIO = re.compile(
    r"\.(?:mkv|avi|mp4|m4v|mov|wmv|mpe?g|webm|vob|flv"
    r"|pdf|epub|mobi|azw3?|djvu|cb[rz]|docx?|txt|rtf"
    r"|jpe?g|png|gif|exe|msi|apk|dmg|midi?|gp[345x])(?=$|[\s\])])"
    r"|\b(?:480|576|720|1080|2160)[pi]\b"
    r"|\b(?:[xh][. ]?26[45]|hevc|xvid|divx|mkv)\b",
    re.IGNORECASE,
)
# These also appear on real music ("FLAC + PDF booklet", "Blu-ray Audio FLAC"),
# so they only count when no audio format is named.
_PROBABLY_NOT_AUDIO = re.compile(
    r"\b(?:pdf|epub|mobi|azw3|e-?book|songbook|sheet music|guitar tabs?"
    r"|png|jpe?g|album art|screensaver"
    r"|blu-?ray|b[dr]rip|dvd(?:rip|r|5|9)?|web-?dl|hdtv|mp4)\b",
    re.IGNORECASE,
)


def is_audio_release(title: str | None, categories: list[int] | None = None) -> bool:
    """Reject videos, books, software and other releases that are not music."""
    name = (title or "").replace("_", " ").strip()
    if _NOT_AUDIO.search(name):
        return False
    if parse_quality(name) is not None or _24_BIT.search(name):
        return True
    if _PROBABLY_NOT_AUDIO.search(name):
        return False

    # 3xxx is audio (3020 is music video). 8xxx is "other" and ids from 100000
    # are private to each indexer, so neither says what the release is.
    standard = [category for category in categories or [] if 1000 <= category < 8000]
    if 3020 in standard:
        # The parent 3000 usually comes along, so look for another audio kind.
        return any(3000 < category < 4000 and category != 3020 for category in standard)
    return not standard or any(category // 1000 == 3 for category in standard)


def is_wanted_release(item: dict, allowed: set[str]) -> bool:
    """Whether a search hit is music in a quality the profile allows."""
    title = item.get("title")
    if not is_audio_release(title, item.get("categories")):
        return False
    return (parse_quality(title) or UNKNOWN) in allowed
