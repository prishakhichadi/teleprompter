"""Small, dependency-free text utilities shared by the domain layer."""

from __future__ import annotations

import re
from typing import Final

_TOKEN: Final = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")

STOPWORDS: Final = frozenset(
    """
    a about above after again against all am an and any are as at be because been before
    being below between both but by can could did do does doing down during each few for
    from further had has have having he her here hers herself him himself his how i if in
    into is it its itself just let me more most my myself no nor not now of off on once
    only or other our ours ourselves out over own same she should so some such than that
    the their theirs them themselves then there these they this those through to too under
    until up very was we were what when where which while who whom why will with would you
    your yours yourself yourselves also really actually going get got like one ll ve re
    s t d m i'm it's that's we'll we're you're i'll can't don't
    """.split()
)


def tokenize(text: str) -> list[str]:
    """Lowercase word tokens, keeping simple contractions together."""
    return _TOKEN.findall(text.lower().replace("’", "'"))


def stem(word: str) -> str:
    """A deliberately tiny suffix stripper: enough to match 'shaded' with 'shade'."""
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    for suffix in ("ing", "ed", "ly", "s"):
        if suffix == "s" and word.endswith("ss"):
            break
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[: -len(suffix)]
            break
    return word[:-1] if len(word) > 3 and word.endswith("e") else word


def content_words(text: str) -> set[str]:
    """Stemmed, stopword-free vocabulary of a text."""
    return {stem(token) for token in tokenize(text) if token not in STOPWORDS}


def lexical_overlap(a: str, b: str) -> float:
    """Overlap coefficient of content words: |A ∩ B| / min(|A|, |B|)."""
    words_a, words_b = content_words(a), content_words(b)
    if not words_a or not words_b:
        return 0.0
    return len(words_a & words_b) / min(len(words_a), len(words_b))
