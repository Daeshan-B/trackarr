"""Text normalization and filesystem-safe names."""

import re
import unicodedata

_INVALID_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def normalize(value: str) -> str:
    """Lowercase, strip diacritics and punctuation for fuzzy matching."""
    value = (value or "").lower()
    value = unicodedata.normalize("NFKD", value)
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def contains_phrase(haystack: str, needle: str) -> bool:
    """Return True when *needle* appears as whole words inside *haystack*.

    Both values are normalized first, so "Creep" matches "Radiohead - Creep"
    but not "Creepy Nuts" (a plain substring check would wrongly match it).
    """
    haystack_normalized = normalize(haystack)
    needle_normalized = normalize(needle)
    if not haystack_normalized or not needle_normalized:
        return False
    return f" {needle_normalized} " in f" {haystack_normalized} "


def sanitize(value: str) -> str:
    """Make a string safe to use as a single path component."""
    cleaned = _INVALID_CHARS.sub("_", value or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip().rstrip(".")
    return cleaned or "Unknown"
