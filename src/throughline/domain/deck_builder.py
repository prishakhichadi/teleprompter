"""Turn imported slides (and an optional separate script) into trackable points."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from itertools import pairwise
from typing import TYPE_CHECKING, Final

from throughline.domain.importance import score_importance
from throughline.domain.model import Deck, Point, PointSource, Slide
from throughline.domain.segmentation import split_blocks, split_sentences, strip_bullet
from throughline.domain.text import lexical_overlap

if TYPE_CHECKING:
    from collections.abc import Sequence

ALIAS_MIN_OVERLAP: Final = 0.3
"""A bullet joins a script sentence when about a third of its content words match."""

UNSPOKEN_BULLET_IMPORTANCE: Final = 0.2
"""Bullets that never appear in the script are often read by the audience, not said."""
TITLE_REPEAT_OVERLAP: Final = 0.8
"""A title this close to the slide's first line is already tracked through it."""

_SLIDE_MARKER: Final = re.compile(
    r"^\s*(?:#+\s*)?(?:\[?\s*slide\s*(\d{1,3})\s*\]?|\[(\d{1,3})\])\s*[:.\-–—]?\s*",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class ScriptAssignment:
    """Script text assigned to each slide index, plus how it was decided."""

    blocks: dict[int, str] = field(default_factory=dict)
    explicit_markers: bool = False


def assign_script_to_slides(script: str, slide_count: int) -> ScriptAssignment:
    """Map a pasted script onto slides.

    Blocks starting with a marker such as ``Slide 3:`` or ``[3]`` go to that
    slide. Otherwise blocks are assigned in order; any extra blocks are
    appended to the last slide so no text is silently dropped.
    """
    blocks = split_blocks(script)
    if not blocks or slide_count <= 0:
        return ScriptAssignment()

    assigned: dict[int, list[str]] = {}
    markers = [_SLIDE_MARKER.match(block) for block in blocks]
    if any(markers):
        current = 0
        for block, marker in zip(blocks, markers, strict=True):
            if marker:
                current = min(int(marker.group(1) or marker.group(2)) - 1, slide_count - 1)
                block = block[marker.end() :]  # noqa: PLW2901 - strip the marker itself
            if block.strip():
                assigned.setdefault(max(current, 0), []).append(block.strip())
        return ScriptAssignment({k: "\n\n".join(v) for k, v in assigned.items()}, True)

    for position, block in enumerate(blocks):
        assigned.setdefault(min(position, slide_count - 1), []).append(block)
    return ScriptAssignment({k: "\n\n".join(v) for k, v in assigned.items()}, False)


def build_deck(
    slides: Sequence[Slide],
    *,
    title: str = "",
    script: str | None = None,
    source_path: str | None = None,
) -> Deck:
    """Build the ordered point list for a deck.

    Each slide's spoken text comes from the separate ``script`` when one is
    assigned to it, otherwise from its speaker notes. Bullets that restate a
    spoken sentence become aliases of that point; the rest become low-importance
    points of their own. A slide with neither notes nor bullets contributes its
    title, so every titled slide can still be located.
    """
    assignment = assign_script_to_slides(script, len(slides)) if script else ScriptAssignment()
    points: list[Point] = []
    for slide in slides:
        spoken_text = assignment.blocks.get(slide.index, slide.notes)
        source = PointSource.SCRIPT if slide.index in assignment.blocks else PointSource.NOTES
        points.extend(_points_for_slide(slide, spoken_text, source))
    deck_title = title or next((s.title for s in slides if s.title), "Untitled presentation")
    return Deck(deck_title, tuple(slides), tuple(points), source_path)


def _outline_headings(raw_bullets: tuple[str, ...]) -> set[str]:
    """Lines that carry a bullet marker while the line after them does not.

    Exported decks lose indentation but keep markers: in a lecture outline the
    marked line heads the unmarked lines nested under it.
    """
    lines = [line for line in raw_bullets if strip_bullet(line)]
    return {
        strip_bullet(line)
        for line, after in pairwise(lines)
        if strip_bullet(line) != line.strip() and strip_bullet(after) == after.strip()
    }


def _points_for_slide(slide: Slide, spoken_text: str, source: PointSource) -> list[Point]:
    sentences = split_sentences(spoken_text)
    bullets = [strip_bullet(b) for b in slide.bullets if strip_bullet(b)]
    headings = _outline_headings(slide.bullets)
    aliases: list[list[str]] = [[] for _ in sentences]
    orphan_bullets: list[str] = []
    for bullet in bullets:
        overlaps = [lexical_overlap(bullet, sentence) for sentence in sentences]
        best = max(range(len(overlaps)), key=overlaps.__getitem__, default=None)
        if best is not None and overlaps[best] >= ALIAS_MIN_OVERLAP:
            aliases[best].append(bullet)
        else:
            orphan_bullets.append(bullet)

    points = [
        Point(
            id=f"s{slide.index}.n{order}",
            slide_index=slide.index,
            order=order,
            text=sentence,
            source=source,
            importance=score_importance(
                sentence, echoed_on_slide=bool(aliases[order]), title=slide.title
            ),
            aliases=tuple(aliases[order]),
        )
        for order, sentence in enumerate(sentences)
    ]
    has_script = bool(sentences)
    for offset, bullet in enumerate(orphan_bullets):
        importance = (
            UNSPOKEN_BULLET_IMPORTANCE
            if has_script
            else score_importance(
                bullet,
                echoed_on_slide=True,
                title=slide.title,
                heads_lines=bullet in headings,
            )
        )
        points.append(
            Point(
                id=f"s{slide.index}.b{offset}",
                slide_index=slide.index,
                order=len(sentences) + offset,
                text=bullet,
                source=PointSource.SLIDE,
                importance=importance,
            )
        )
    return _with_title(slide, points)


def _with_title(slide: Slide, points: list[Point]) -> list[Point]:
    """Put the slide's title first, as a point that anchors the slide's start.

    Presenters often open a slide by reading its title. Without it the title
    matched whatever line elsewhere shared its words, which could pull the
    position to the bottom of the slide (or to another slide). It is low
    importance: never reported missed and not counted in coverage. A title the
    slide opens by saying anyway (its first line repeats it) adds nothing and
    is left out; one echoed further down still anchors the top of the slide.
    """
    title = strip_bullet(slide.title)
    if not title or (points and lexical_overlap(title, points[0].text) >= TITLE_REPEAT_OVERLAP):
        return points
    anchor = Point(
        id=f"s{slide.index}.t",
        slide_index=slide.index,
        order=0,
        text=title,
        source=PointSource.SLIDE,
        importance=UNSPOKEN_BULLET_IMPORTANCE,
    )
    return [anchor, *(replace(p, order=p.order + 1) for p in points)]
