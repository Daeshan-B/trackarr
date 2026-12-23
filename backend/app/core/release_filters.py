"""Heuristics for inferring release language and type from a torrent title.

Indexer results don't carry language or release-type metadata, so these mirror
the frontend filters (``frontend/src/filters.ts``) for automatic grabbing.
"""

import re
import unicodedata

_EP_PATTERN = re.compile(r"\b(eps?|mini[\s-]?album|extended play)\b", re.IGNORECASE)
_ALBUM_PATTERN = re.compile(
    r"\b(albums?|lps?|mixtapes?|compilations?|ost|soundtracks?|box ?set)\b",
    re.IGNORECASE,
)
_SINGLE_PATTERN = re.compile(r"\b(singles?|single track)\b", re.IGNORECASE)

_LANGUAGE_KEYWORDS: list[tuple[str, re.Pattern[str]]] = [
    ("ja", re.compile(r"\b(japanese|j[\s-]?pop|j[\s-]?rock|anime|visual kei)\b", re.I)),
    ("ko", re.compile(r"\b(korean|k[\s-]?pop|k[\s-]?rock|k[\s-]?hip[\s-]?hop)\b", re.I)),
    ("zh", re.compile(r"\b(chinese|mandopop|c[\s-]?pop|cantopop|mandarin|cantonese)\b", re.I)),
    ("es", re.compile(r"\b(spanish|espanol|español|latin|latino)\b", re.I)),
    ("fr", re.compile(r"\b(french|francais|français)\b", re.I)),
    ("de", re.compile(r"\b(german|deutsch)\b", re.I)),
    ("pt", re.compile(r"\b(portuguese|portugues|português)\b", re.I)),
    ("it", re.compile(r"\b(italian|italiano)\b", re.I)),
    ("ru", re.compile(r"\b(russian)\b", re.I)),
    ("en", re.compile(r"\b(english|eng)\b", re.I)),
]

_LANGUAGE_SCRIPTS: list[tuple[str, re.Pattern[str]]] = [
    ("ja", re.compile(r"[\u3040-\u30ff\u31f0-\u31ff]")),  # hiragana / katakana
    ("ko", re.compile(r"[\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]")),  # hangul
    ("ru", re.compile(r"[\u0400-\u04ff]")),  # cyrillic
    ("zh", re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")),  # CJK ideographs
]


def _strip_diacritics(value: str) -> str:
    value = unicodedata.normalize("NFKD", value or "")
    return "".join(char for char in value if not unicodedata.combining(char))


def detect_release_type(title: str) -> str:
    """Return ``single``, ``ep``, ``album`` or ``unknown``."""
    value = title or ""
    if _EP_PATTERN.search(value):
        return "ep"
    if _ALBUM_PATTERN.search(value):
        return "album"
    if _SINGLE_PATTERN.search(value):
        return "single"
    return "unknown"


def detect_language(title: str) -> str:
    """Best-effort ISO-ish language code for a release title.

    Latin-script releases without an explicit marker are treated as English so
    the default English preference doesn't exclude ordinary releases.
    """
    value = _strip_diacritics(title or "")
    for code, pattern in _LANGUAGE_KEYWORDS:
        if pattern.search(value):
            return code
    for code, pattern in _LANGUAGE_SCRIPTS:
        if pattern.search(value):
            return code
    return "en"