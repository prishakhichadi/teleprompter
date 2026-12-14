"""Split scripts and slide text into sentence-sized points.

A rule-based splitter is deliberate: it is deterministic, instant, has no
model download, and handles the cases that matter for spoken scripts
(abbreviations, decimals, initials, bullets and line breaks).
"""

from __future__ import annotations

import re
from typing import Final

_ABBREVIATIONS: Final = frozenset(
    {
        "mr", "mrs", "ms", "dr", "prof", "sr", "jr", "st", "vs", "etc", "e.g", "i.e",
        "fig", "no", "approx", "inc", "ltd", "co", "corp", "dept", "est", "jan", "feb",
        "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec", "u.s",
        "u.k", "a.m", "p.m", "ph.d", "cf", "al",
    }
)  # fmt: skip

# Dashes and dots, plus the arrows, checks and boxes that PDF exports keep as text.
_BULLET_MARKS: Final = "-*•‣◦▪●–—➢➣➤►▸▶▹▷→➔➜➞⇒✓✔❖◆◇■□○◉★⁃∙·"
_BULLET_PREFIX: Final = re.compile(
    rf"^\s*(?:[{re.escape(_BULLET_MARKS)}]|\d{{1,2}}[.)]|[a-zA-Z][.)])\s+"
)
_SENTENCE_END: Final = re.compile(r"([.!?…]+[\"'”’)\]]*)(\s+)")
_WHITESPACE: Final = re.compile(r"\s+")
_MIN_POINT_CHARS: Final = 2


def normalize_whitespace(text: str) -> str:
    return _WHITESPACE.sub(" ", text).strip()


def strip_bullet(line: str) -> str:
    """Remove a leading bullet marker or list number from a line."""
    return _BULLET_PREFIX.sub("", line, count=1).strip()


def _ends_with_abbreviation(fragment: str) -> bool:
    words = fragment.rstrip(".").rsplit(maxsplit=1)
    if not words:
        return False
    word = words[-1].lstrip("(\"'“‘")
    if word.lower() in _ABBREVIATIONS:
        return True
    # A lone capital initial such as "J." in "J. Smith". This misreads a
    # sentence ending in "Plan B." only when the next word is capitalised too,
    # which is rare in scripts and harmless (two points merge into one).
    return len(word) == 1 and word.isupper() and len(words) > 1


def split_sentences(text: str) -> list[str]:
    """Split prose into sentences.

    Line breaks that look like list items or headings also end a sentence, so
    bullet lists pasted as a script become one point per bullet.
    """
    sentences: list[str] = []
    for line in _logical_lines(text):
        sentences.extend(_split_line(line))
    return [s for s in sentences if len(s) >= _MIN_POINT_CHARS]


def _logical_lines(text: str) -> list[str]:
    """Join soft-wrapped lines, but keep bullets and blank-line breaks separate."""
    lines: list[str] = []
    buffer: list[str] = []
    for raw in text.splitlines():
        stripped = raw.strip()
        if not stripped:
            if buffer:
                lines.append(" ".join(buffer))
                buffer = []
            continue
        is_bullet = bool(_BULLET_PREFIX.match(raw))
        previous_closed = bool(buffer) and buffer[-1][-1] in ".!?…:;"
        # An unpunctuated short line is a heading only if the next line starts a
        # new sentence; a lowercase continuation means the line was soft-wrapped.
        after_heading = (
            bool(buffer)
            and not previous_closed
            and _looks_like_heading(buffer[-1])
            and stripped[0].isupper()
        )
        if is_bullet or after_heading:
            if buffer:
                lines.append(" ".join(buffer))
            buffer = [strip_bullet(raw)]
        else:
            buffer.append(stripped)
    if buffer:
        lines.append(" ".join(buffer))
    return [normalize_whitespace(line) for line in lines]


def _looks_like_heading(line: str) -> bool:
    return len(line.split()) <= 6 and line[-1] not in ".!?…,"


def _split_line(line: str) -> list[str]:
    parts: list[str] = []
    start = 0
    for match in _SENTENCE_END.finditer(line):
        end = match.end(1)
        fragment = line[start:end]
        if _is_false_boundary(fragment, line, match.end()):
            continue
        parts.append(fragment.strip())
        start = match.end()
    tail = line[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def _is_false_boundary(fragment: str, line: str, next_index: int) -> bool:
    if fragment.endswith(".") and _ends_with_abbreviation(fragment):
        return True
    # A following lowercase word means the period did not end the sentence.
    following = line[next_index : next_index + 1]
    return bool(following) and following.islower()


def split_blocks(text: str) -> list[str]:
    """Split a pasted script into blocks separated by one or more blank lines."""
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    return [block.strip() for block in blocks if block.strip()]
