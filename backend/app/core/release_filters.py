"""Heuristics for inferring release language and type from a torrent title.

Indexers do not say what language or type a release is, so automatic grabbing
has to read it from the title.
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


# Country names (case-insensitive) and bare codes (uppercase only, so ordinary
# words like "us", "it" and "in" don't count as countries).
_COUNTRY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("US", re.compile(r"\b(?:USA|United States|America(?:n)?)\b", re.I)),
    ("CA", re.compile(r"\b(?:Canada|Canadian)\b", re.I)),
    ("GB", re.compile(r"\b(?:United Kingdom|British|England)\b", re.I)),
    ("JP", re.compile(r"\b(?:Japan(?:ese)?)\b", re.I)),
    ("DE", re.compile(r"\b(?:Germany|German)\b", re.I)),
    ("FR", re.compile(r"\b(?:France|French)\b", re.I)),
    ("ES", re.compile(r"\b(?:Spain|Spanish)\b", re.I)),
    ("IT", re.compile(r"\b(?:Italy|Italian)\b", re.I)),
    ("AU", re.compile(r"\b(?:Australia(?:n)?)\b", re.I)),
    ("NZ", re.compile(r"\b(?:New Zealand)\b", re.I)),
    ("MX", re.compile(r"\b(?:Mexico|Mexican)\b", re.I)),
    ("BR", re.compile(r"\b(?:Brazil(?:ian)?)\b", re.I)),
    ("RU", re.compile(r"\b(?:Russia(?:n)?)\b", re.I)),
    ("KR", re.compile(r"\b(?:Korea(?:n)?)\b", re.I)),
    ("CN", re.compile(r"\b(?:China|Chinese)\b", re.I)),
    ("US", re.compile(r"\bUS\b")),
    ("CA", re.compile(r"\bCA\b")),
    ("GB", re.compile(r"\b(?:UK|GB)\b")),
    ("JP", re.compile(r"\bJP\b")),
    ("DE", re.compile(r"\bDE\b")),
    ("FR", re.compile(r"\bFR\b")),
    ("ES", re.compile(r"\bES\b")),
    ("AU", re.compile(r"\bAU\b")),
    ("NZ", re.compile(r"\bNZ\b")),
    ("MX", re.compile(r"\bMX\b")),
    ("BR", re.compile(r"\bBR\b")),
    ("RU", re.compile(r"\bRU\b")),
    ("KR", re.compile(r"\bKR\b")),
    ("CN", re.compile(r"\bCN\b")),
]


def detect_country(title: str) -> str | None:
    """Best-effort country code from a release title, or ``None``.

    Torrent titles rarely name a country, so this only matches when one is
    spelled out ("US Edition", "UK Import", "Japan Pressing").
    """
    value = title or ""
    for code, pattern in _COUNTRY_PATTERNS:
        if pattern.search(value):
            return code
    return None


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
