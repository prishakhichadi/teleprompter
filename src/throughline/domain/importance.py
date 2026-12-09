"""Heuristic importance scoring for script points.

The score decides which skipped points are worth interrupting the presenter
for. Signals, in order of strength:

1. The user marked the point "must say" (always key; handled on ``Point``).
2. The idea also appears on the slide (a bullet or the title echoes it):
   presenters put their key claims on slides.
3. Emphasis cues ("the key point", "remember", "we recommend", an ask).
4. Concrete facts: numbers, percentages, money, units.
5. Phatic phrases (greetings, thanks, "any questions?") are low importance.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

from throughline.domain.text import content_words

_EMPHASIS_CUES: Final = (
    "important", "key", "crucial", "critical", "essential", "remember", "must",
    "main point", "main idea", "bottom line", "in summary", "to summarize", "the point is",
    "we recommend", "i recommend", "i am asking", "i'm asking", "we are asking",
    "we need", "the goal", "our goal", "takeaway", "most",
)  # fmt: skip

_PHATIC_PATTERNS: Final = re.compile(
    r"^(?:good (?:morning|afternoon|evening)|hello|hi|hey|thank(?:s| you)|"
    r"welcome|any questions|questions\??$|that's (?:it|all)|let's (?:begin|start|get started))",
    re.IGNORECASE,
)
_FACT_PATTERN: Final = re.compile(
    r"\d|%|\$|€|£|\b(?:hundred|thousand|million|billion|percent|twice|half|double|"
    r"twofold|threefold|ten|twenty|thirty|fifty)\b",
    re.IGNORECASE,
)
_WORD_BOUNDARY_CUES: Final = tuple(
    re.compile(rf"\b{re.escape(cue)}\b", re.IGNORECASE) for cue in _EMPHASIS_CUES
)


@dataclass(frozen=True, slots=True)
class ImportanceWeights:
    """Tunable contributions; defaults were fitted on the eval fixtures."""

    base: float = 0.5
    on_slide: float = 0.25
    matches_title: float = 0.1
    emphasis: float = 0.15
    fact: float = 0.1
    short_penalty: float = 0.1
    phatic_score: float = 0.1
    short_threshold_words: int = 3


DEFAULT_WEIGHTS: Final = ImportanceWeights()


def score_importance(
    text: str,
    *,
    echoed_on_slide: bool,
    title: str = "",
    weights: ImportanceWeights = DEFAULT_WEIGHTS,
) -> float:
    """Return an importance score in [0, 1] for one point."""
    stripped = text.strip()
    if _PHATIC_PATTERNS.match(stripped):
        return weights.phatic_score

    score = weights.base
    if echoed_on_slide:
        score += weights.on_slide
    words = content_words(stripped)
    if title and words & content_words(title):
        score += weights.matches_title
    if any(pattern.search(stripped) for pattern in _WORD_BOUNDARY_CUES):
        score += weights.emphasis
    if _FACT_PATTERN.search(stripped):
        score += weights.fact
    if len(words) <= weights.short_threshold_words:
        score -= weights.short_penalty
    return max(0.0, min(1.0, score))
