"""Core value types: decks, slides and the script points we track."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence


class PointSource(Enum):
    """Where a point's text came from."""

    NOTES = "notes"
    """Speaker notes in the deck (usually the real script)."""
    SCRIPT = "script"
    """A script pasted or imported separately from the deck."""
    SLIDE = "slide"
    """Visible slide text, used when no notes cover it."""


class Importance(Enum):
    """Coarse importance tier used to decide what deserves an alert."""

    LOW = "low"
    NORMAL = "normal"
    KEY = "key"


@dataclass(frozen=True, slots=True)
class Slide:
    """One slide as imported: what the audience sees and what the speaker says."""

    index: int
    title: str = ""
    bullets: tuple[str, ...] = ()
    notes: str = ""

    @property
    def number(self) -> int:
        """1-based slide number for display."""
        return self.index + 1


@dataclass(frozen=True, slots=True)
class Point:
    """A unit of content the presenter intends to say.

    ``aliases`` are other phrasings of the same idea (typically the slide bullet
    that summarises a sentence in the notes); a match on any of them counts.
    """

    id: str
    slide_index: int
    order: int
    text: str
    source: PointSource
    importance: float
    must_say: bool = False
    aliases: tuple[str, ...] = ()

    @property
    def tier(self) -> Importance:
        """Importance tier derived from the numeric score and the must-say flag."""
        if self.must_say or self.importance >= KEY_IMPORTANCE:
            return Importance.KEY
        if self.importance < NORMAL_IMPORTANCE:
            return Importance.LOW
        return Importance.NORMAL

    @property
    def is_title(self) -> bool:
        """The slide's title, tracked so reading it anchors the slide's start."""
        return self.id.endswith(".t")

    @property
    def phrasings(self) -> tuple[str, ...]:
        """The text followed by all aliases."""
        return (self.text, *self.aliases)


KEY_IMPORTANCE = 0.7
NORMAL_IMPORTANCE = 0.35


@dataclass(frozen=True, slots=True)
class Deck:
    """An imported presentation: slides plus the ordered points to track.

    ``points`` are in presentation order (by slide, then by ``order``), and a
    point's position in that tuple is its global index used by the tracker.
    """

    title: str
    slides: tuple[Slide, ...]
    points: tuple[Point, ...]
    source_path: str | None = None
    _index_by_id: dict[str, int] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        index_by_id = {point.id: i for i, point in enumerate(self.points)}
        if len(index_by_id) != len(self.points):
            raise ValueError("point ids must be unique")
        object.__setattr__(self, "_index_by_id", index_by_id)

    def __iter__(self) -> Iterator[Point]:
        return iter(self.points)

    def __len__(self) -> int:
        return len(self.points)

    @property
    def is_empty(self) -> bool:
        return not self.points

    def index_of(self, point_id: str) -> int:
        """Global index of a point; raises ``KeyError`` for unknown ids."""
        return self._index_by_id[point_id]

    def point(self, point_id: str) -> Point:
        return self.points[self.index_of(point_id)]

    def points_on(self, slide_index: int) -> tuple[Point, ...]:
        return tuple(p for p in self.points if p.slide_index == slide_index)

    def script_points_on(self, slide_index: int) -> tuple[Point, ...]:
        """The lines to show for a slide: its title anchor only when it has nothing else."""
        points = self.points_on(slide_index)
        lines = tuple(p for p in points if not p.is_title)
        return lines or points

    @property
    def script_points(self) -> tuple[Point, ...]:
        return tuple(p for s in self.slides for p in self.script_points_on(s.index))

    def with_must_say(self, point_ids: Sequence[str], must_say: bool = True) -> Deck:
        """Return a copy with ``must_say`` set on the given points."""
        wanted = set(point_ids)
        unknown = wanted - self._index_by_id.keys()
        if unknown:
            raise KeyError(f"unknown point ids: {sorted(unknown)}")
        points = tuple(replace(p, must_say=must_say) if p.id in wanted else p for p in self.points)
        return Deck(self.title, self.slides, points, self.source_path)
