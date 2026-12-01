"""Tokenization (Snowball stemming) shared by retrieval, the local answer engine and confidence scoring."""

from __future__ import annotations

import re
from functools import lru_cache

import snowballstemmer

_WORD = re.compile(r"[a-z0-9]+")

STOPWORDS = frozenset(
    """
    a about above after again all also am an and any are as at be been being both but by can could
    did do does doing done during each either for from had has have having how i if in into is it
    its itself just may me might more most must my no nor not of off on once only or other our ours
    out over own per please provide same shall should so some such than that the their them then
    there these they this those through to too under until up upon us very was we were what when
    where whether which while who whom why will with within would you your yours describe explain
    list detail details company organization organisation
    """.split()
)

# Interrogative / framing words that appear in questions but rarely in the evidence that answers
# them ("How often...", "How quickly..."). They carry no evidential meaning, so they are ignored.
QUESTION_WORDS = frozenset(
    """
    often frequently frequency quickly long many much soon currently current typically usually
    generally ensure ensures confirm indicate state specify outline approach approaches process
    processes procedure procedures place
    """.split()
)

# Lightweight query expansion for abbreviations that are common in security questionnaires.
SYNONYMS: dict[str, tuple[str, ...]] = {
    "mfa": ("multi", "factor"),
    "2fa": ("multi", "factor"),
    "sso": ("single", "sign"),
    "dr": ("disaster", "recovery"),
    "bcp": ("business", "continuity"),
    "pentest": ("penetration", "test"),
    "rbac": ("role", "based", "access"),
    "pii": ("personal", "data"),
    "edr": ("endpoint", "detection"),
    "siem": ("log", "monitor"),
    "sdlc": ("development", "lifecycle"),
    "nda": ("confidentiality", "agreement"),
    "choose": ("select",),
    "geographic": ("region",),
    "stored": ("hosted",),
    "location": ("region",),
    "byok": ("customer", "managed", "key"),
}


_STEMMER = snowballstemmer.stemmer("english")


@lru_cache(maxsize=65536)
def stem(word: str) -> str:
    return str(_STEMMER.stemWord(word))


def tokenize(text: str, expand: bool = False) -> list[str]:
    tokens: list[str] = []
    for w in _WORD.findall(text.lower()):
        if w in STOPWORDS or w in QUESTION_WORDS or len(w) < 2:
            continue
        tokens.append(stem(w))
        if expand and w in SYNONYMS:
            tokens.extend(stem(s) for s in SYNONYMS[w])
    return tokens


def concept_groups(text: str) -> list[tuple[str, set[str]]]:
    """One set per informative word: its stem plus the stems of its synonyms.

    Used to decide whether a question concept is mentioned anywhere in the documentation
    ("choose" counts as present when the documents say "select").
    """
    groups: list[tuple[str, set[str]]] = []
    for w in _WORD.findall(text.lower()):
        if w in STOPWORDS or w in QUESTION_WORDS or len(w) < 2:
            continue
        groups.append((stem(w), {stem(w), *(stem(s) for s in SYNONYMS.get(w, ()))}))
    return groups
