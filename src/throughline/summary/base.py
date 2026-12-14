"""Ghost presenter recovery summaries: interface and the local default."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol

if TYPE_CHECKING:
    from collections.abc import Sequence

    from throughline.domain.model import Point

MAX_LINES: Final = 3
MAX_WORDS_PER_LINE: Final = 14

_DISCOURSE_PREFIX: Final = re.compile(
    r"^(?:first(?:ly)?|second(?:ly)?|third(?:ly)?|finally|lastly|also|and|but|so|then|next|"
    r"the catch is|this matters because|importantly|in fact|of course|basically)\b[,:]?\s*",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class RecoveryRequest:
    slide_title: str
    missed: tuple[Point, ...]
    """Missed points, most important first."""
    language: str = "en"


class Summarizer(Protocol):
    @property
    def name(self) -> str:
        """Shown next to the summary, e.g. "Local" or "OpenAI (cloud)"."""
        ...

    @property
    def sends_data_off_device(self) -> bool: ...

    def summarize(self, request: RecoveryRequest) -> list[str]:
        """Two or three short lines the presenter can say to recover."""
        ...


class ExtractiveSummarizer:
    """Instant, offline summary built from the missed points themselves.

    Prefers a point's slide bullet when it is shorter (bullets are already
    compressed by the author), strips discourse markers and trims to a
    glanceable length.
    """

    name = "Local"
    sends_data_off_device = False

    def summarize(self, request: RecoveryRequest) -> list[str]:
        return [compress(point_line(p)) for p in request.missed[:MAX_LINES]]


def point_line(point: Point) -> str:
    candidates = [point.text, *point.aliases]
    return min(candidates, key=lambda text: len(text.split()))


def compress(text: str, max_words: int = MAX_WORDS_PER_LINE) -> str:
    """Strip discourse markers, capitalise, and cut to ``max_words`` words."""
    stripped = text.strip()
    while True:
        shorter = _DISCOURSE_PREFIX.sub("", stripped, count=1)
        if shorter == stripped:
            break
        stripped = shorter
    words = stripped.split()
    if len(words) > max_words:
        stripped = " ".join(words[:max_words]).rstrip(",;:") + "…"
    stripped = stripped.rstrip(".")
    return stripped[:1].upper() + stripped[1:] if stripped else stripped


def rank_missed(points: Sequence[Point]) -> tuple[Point, ...]:
    """Most important first; must-say before everything else; stable by order."""
    return tuple(sorted(points, key=lambda p: (not p.must_say, -p.importance, p.order)))
