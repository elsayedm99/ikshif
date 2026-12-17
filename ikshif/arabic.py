"""Arabic text utilities: normalisation, tokenising, light stemming and script checks.

These are deliberately dependency-free so they run on any box, offline.
"""

from __future__ import annotations

import re
import unicodedata

# Harakat (short vowels), shadda, sukun, tanween and the superscript alef.
_DIACRITICS = re.compile(r"[ً-ْٰٖ-ٟ]")
_TATWEEL = "ـ"
_ALEF_VARIANTS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا"})
_LETTER_FOLDS = str.maketrans({"ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي"})
_ARABIC_INDIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

_TOKEN = re.compile(r"[ء-ي٠-٩]+|[A-Za-z]+|\d+(?:\.\d+)?")
_ARABIC_LETTER = re.compile(r"[ء-ي]")
_LATIN_LETTER = re.compile(r"[A-Za-z]")

_PREFIXES = ("وال", "بال", "فال", "كال", "لل", "ال")
_SUFFIXES = ("ات", "ون", "ين", "ان", "ها", "هم", "ية", "يه", "ه", "ي")

STOPWORDS = frozenset(
    {
        # Arabic (normalised forms)
        "في",
        "من",
        "على",
        "الى",
        "عن",
        "مع",
        "هذا",
        "هذه",
        "ذلك",
        "التي",
        "الذي",
        "او",
        "و",
        "ثم",
        "ان",
        "كان",
        "كانت",
        "لا",
        "ما",
        "هل",
        "كيف",
        "ماذا",
        "متى",
        "اين",
        "عند",
        "اذا",
        "كل",
        "بعد",
        "قبل",
        "هو",
        "هي",
        "انا",
        "نحن",
        "لم",
        "لن",
        "قد",
        "به",
        "بها",
        "له",
        "لها",
        "يتم",
        "اي",
        # English
        "the",
        "a",
        "an",
        "and",
        "or",
        "of",
        "to",
        "in",
        "on",
        "for",
        "is",
        "are",
        "what",
        "how",
        "when",
        "do",
        "does",
        "i",
        "we",
        "it",
        "if",
        "with",
        "be",
    }
)


def normalize(text: str) -> str:
    """Fold spelling variants so that matching ignores vowels and common letter variants."""
    text = unicodedata.normalize("NFKC", text)
    text = _DIACRITICS.sub("", text).replace(_TATWEEL, "")
    text = text.translate(_ALEF_VARIANTS).translate(_LETTER_FOLDS)
    text = text.translate(_ARABIC_INDIC_DIGITS)
    return text.lower()


def to_ascii_digits(text: str) -> str:
    return text.translate(_ARABIC_INDIC_DIGITS)


def light_stem(token: str) -> str:
    """Strip one common prefix and one common suffix from longer Arabic words.

    A light stemmer is enough for retrieval over a small playbook and is far
    less error-prone than a full morphological analyser.
    """
    if not _ARABIC_LETTER.match(token):
        return token
    for prefix in _PREFIXES:
        if token.startswith(prefix) and len(token) - len(prefix) >= 3:
            token = token[len(prefix) :]
            break
    for suffix in _SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            token = token[: -len(suffix)]
            break
    return token


def tokenize(text: str, *, stem: bool = True, drop_stopwords: bool = True) -> list[str]:
    tokens = _TOKEN.findall(normalize(text))
    if drop_stopwords:
        tokens = [t for t in tokens if t not in STOPWORDS]
    if stem:
        tokens = [light_stem(t) for t in tokens]
    return [t for t in tokens if t]


def arabic_ratio(text: str) -> float:
    """Share of letters in the text that are Arabic (0.0 to 1.0). Digits and punctuation are ignored."""
    arabic = len(_ARABIC_LETTER.findall(text))
    latin = len(_LATIN_LETTER.findall(text))
    total = arabic + latin
    return arabic / total if total else 0.0


_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def numbers_in(text: str) -> set[str]:
    """All numbers in the text, with Arabic-Indic digits converted and commas read as decimal points."""
    return {n.replace(",", ".") for n in _NUMBER.findall(to_ascii_digits(text))}
