"""Heuristic importance scoring for script points.

The score decides which skipped points are worth interrupting the presenter
for. Signals, in order of strength:

1. The user marked the point "must say" (always key; handled on ``Point``).
2. The idea also appears on the slide (a bullet or the title echoes it):
   presenters put their key claims on slides.
3. Emphasis cues ("the key point", "remember", "we recommend", an ask).
4. Concrete facts: numbers, percentages, money, units.
5. Phatic phrases (greetings, thanks, "any questions?") are low importance.
6. Section labels ("Integration", "Shadow becomes known through") are low
   importance: they head the points below them, which carry the content. A
   line that heads nested lines in the slide's outline may be a little longer.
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
_LEAD_IN_ENDINGS: Final = frozenset(
    "through of to by with and or for from in on as like include includes including such".split()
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
    label_score: float = 0.25
    label_max_words: int = 2
    heading_max_words: int = 4


DEFAULT_WEIGHTS: Final = ImportanceWeights()


def score_importance(
    text: str,
    *,
    echoed_on_slide: bool,
    title: str = "",
    heads_lines: bool = False,
    weights: ImportanceWeights = DEFAULT_WEIGHTS,
) -> float:
    """Return an importance score in [0, 1] for one point.

    ``heads_lines`` says the point is a slide line with lines nested under it.
    """
    stripped = text.strip()
    if _PHATIC_PATTERNS.match(stripped):
        return weights.phatic_score

    has_fact = bool(_FACT_PATTERN.search(stripped))
    has_emphasis = any(pattern.search(stripped) for pattern in _WORD_BOUNDARY_CUES)
    max_label_words = weights.heading_max_words if heads_lines else weights.label_max_words
    if not (has_fact or has_emphasis) and _is_label(stripped, max_label_words):
        return weights.label_score

    score = weights.base
    if echoed_on_slide:
        score += weights.on_slide
    words = content_words(stripped)
    if title and words & content_words(title):
        score += weights.matches_title
    if has_emphasis:
        score += weights.emphasis
    if has_fact:
        score += weights.fact
    if len(words) <= weights.short_threshold_words:
        score -= weights.short_penalty
    return max(0.0, min(1.0, score))


def _is_label(text: str, max_words: int) -> bool:
    """A heading or lead-in rather than a statement.

    A colon or a dangling "through"/"of"/"such as" introduces what follows; a
    very short line without a full stop names a section. Bullets in lecture
    decks often drop the full stop, so only the shortest lines count.
    """
    if text.endswith(":"):
        return True
    if text.endswith((".", "!", "?", "…")):
        return False
    words = text.split()
    if not words:
        return False
    return words[-1].lower().strip(",;") in _LEAD_IN_ENDINGS or len(words) <= max_words
