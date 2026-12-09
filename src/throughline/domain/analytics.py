"""Post-talk analytics: coverage, pace, filler words, pauses and a timeline."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from enum import Enum
from itertools import pairwise
from typing import TYPE_CHECKING, Final

from throughline.domain.model import Importance

if TYPE_CHECKING:
    from throughline.domain.model import Deck

PACE_WINDOW_S: Final = 30.0
LONG_PAUSE_S: Final = 3.0
COMFORTABLE_WPM: Final = (120, 165)
"""Typical comfortable range for presentations; outside it we comment on pace."""

_FILLERS: Final = {
    "um": r"\bu+m+\b|\bu+h*m+\b",
    "uh": r"\bu+h+\b|\be+r+m*\b|\ba+h+\b",
    "like": r"(?:^|,\s*)like(?=\s*,)",
    "you know": r"\byou know\b(?!\s+(?:what|how|why|that|the|a)\b)",
    "I mean": r"\bi mean\b",
    "basically": r"\bbasically\b",
    "actually": r"\bactually\b",
    "literally": r"\bliterally\b",
    "sort of": r"\bsort of\b",
    "kind of": r"\bkind of\b",
}
_FILLER_PATTERNS: Final = {name: re.compile(p, re.IGNORECASE) for name, p in _FILLERS.items()}
_WORD: Final = re.compile(r"[\w']+")


class TimelineKind(Enum):
    SLIDE = "slide"
    MISSED = "missed"
    RECOVERED = "recovered"
    PAUSE = "pause"
    OFF_SCRIPT = "off_script"


@dataclass(frozen=True, slots=True)
class SpokenSegment:
    start: float
    end: float
    text: str


@dataclass(frozen=True, slots=True)
class TimelineEntry:
    at: float
    kind: TimelineKind
    label: str


@dataclass(frozen=True, slots=True)
class SlideCoverage:
    slide_index: int
    title: str
    covered: int
    total: int
    seconds: float
    missed_texts: tuple[str, ...]

    @property
    def ratio(self) -> float:
        return self.covered / self.total if self.total else 1.0


@dataclass(frozen=True, slots=True)
class PacePoint:
    at: float
    wpm: float


@dataclass(frozen=True, slots=True)
class SessionReport:
    deck_title: str
    duration_s: float
    word_count: int
    average_wpm: float
    pace: tuple[PacePoint, ...]
    fillers: dict[str, int]
    long_pauses: tuple[tuple[float, float], ...]
    """(start, length) of each silence longer than ``LONG_PAUSE_S``."""
    slides: tuple[SlideCoverage, ...]
    missed_must_say: tuple[str, ...]
    missed_key: tuple[str, ...]
    coverage_ratio: float
    timeline: tuple[TimelineEntry, ...]
    tips: tuple[str, ...] = field(default=())

    @property
    def filler_total(self) -> int:
        return sum(self.fillers.values())

    @property
    def fillers_per_minute(self) -> float:
        return self.filler_total / (self.duration_s / 60) if self.duration_s > 0 else 0.0


@dataclass(slots=True)
class SessionLog:
    """Everything recorded during a session; turned into a report at the end."""

    started_at: float = 0.0
    ended_at: float = 0.0
    segments: list[SpokenSegment] = field(default_factory=list)
    slide_changes: list[tuple[float, int]] = field(default_factory=list)
    covered: set[str] = field(default_factory=set)
    missed: dict[str, float] = field(default_factory=dict)
    """Point id → time it was reported missed (removed again on recovery)."""
    timeline: list[TimelineEntry] = field(default_factory=list)


def count_fillers(text: str) -> dict[str, int]:
    counts = {name: len(pattern.findall(text)) for name, pattern in _FILLER_PATTERNS.items()}
    return {name: n for name, n in counts.items() if n}


def count_words(text: str) -> int:
    return len(_WORD.findall(text))


def pace_series(segments: list[SpokenSegment], duration: float) -> tuple[PacePoint, ...]:
    """Words per minute in consecutive windows of ``PACE_WINDOW_S`` seconds."""
    if duration <= 0:
        return ()
    points: list[PacePoint] = []
    window_start = 0.0
    while window_start < duration:
        window_end = min(window_start + PACE_WINDOW_S, duration)
        words = sum(count_words(s.text) for s in segments if window_start <= s.start < window_end)
        length_min = (window_end - window_start) / 60
        if length_min > 0:
            points.append(PacePoint(window_start, words / length_min))
        window_start = window_end
    return tuple(points)


def long_pauses(segments: list[SpokenSegment]) -> tuple[tuple[float, float], ...]:
    ordered = sorted(segments, key=lambda s: s.start)
    pauses = []
    for previous, current in pairwise(ordered):
        gap = current.start - previous.end
        if gap >= LONG_PAUSE_S:
            pauses.append((previous.end, gap))
    return tuple(pauses)


def slide_durations(log: SessionLog, slide_count: int) -> list[float]:
    durations = [0.0] * slide_count
    changes = sorted(log.slide_changes) or [(log.started_at, 0)]
    for (at, slide), (next_at, _) in zip(changes, [*changes[1:], (log.ended_at, -1)], strict=True):
        if 0 <= slide < slide_count:
            durations[slide] += max(0.0, next_at - at)
    return durations


def build_report(deck: Deck, log: SessionLog) -> SessionReport:
    duration = max(0.0, log.ended_at - log.started_at)
    full_text = " ".join(s.text for s in log.segments)
    words = count_words(full_text)
    speaking_minutes = sum(s.end - s.start for s in log.segments) / 60
    average_wpm = words / speaking_minutes if speaking_minutes > 0 else 0.0
    durations = slide_durations(log, len(deck.slides))

    slides: list[SlideCoverage] = []
    tracked_total = tracked_covered = 0
    for slide in deck.slides:
        tracked = [p for p in deck.points_on(slide.index) if p.tier is not Importance.LOW]
        covered = [p for p in tracked if p.id in log.covered]
        missed = [p.text for p in tracked if p.id in log.missed and p.id not in log.covered]
        tracked_total += len(tracked)
        tracked_covered += len(covered)
        slides.append(
            SlideCoverage(
                slide.index,
                slide.title or f"Slide {slide.number}",
                len(covered),
                len(tracked),
                durations[slide.index] if slide.index < len(durations) else 0.0,
                tuple(missed),
            )
        )

    uncovered = [p for p in deck.points if p.id not in log.covered]
    report = SessionReport(
        deck_title=deck.title,
        duration_s=duration,
        word_count=words,
        average_wpm=average_wpm,
        pace=pace_series(log.segments, duration),
        fillers=count_fillers(full_text),
        long_pauses=long_pauses(log.segments),
        slides=tuple(slides),
        missed_must_say=tuple(p.text for p in uncovered if p.must_say),
        missed_key=tuple(p.text for p in uncovered if p.tier is Importance.KEY),
        coverage_ratio=tracked_covered / tracked_total if tracked_total else 1.0,
        timeline=tuple(sorted(log.timeline, key=lambda e: e.at)),
    )
    return _with_tips(report)


def _with_tips(report: SessionReport) -> SessionReport:
    tips: list[str] = []
    low, high = COMFORTABLE_WPM
    if report.average_wpm > high:
        tips.append(
            f"You averaged {report.average_wpm:.0f} words per minute. Try slowing to "
            f"{low}–{high}; pausing after key numbers helps them land."
        )
    elif 0 < report.average_wpm < low:
        tips.append(
            f"You averaged {report.average_wpm:.0f} words per minute, a calm pace. "
            "If it felt slow, rehearse the transitions between slides."
        )
    if report.fillers_per_minute >= 4:
        top = max(report.fillers, key=report.fillers.__getitem__)
        tips.append(
            f"About {report.fillers_per_minute:.0f} filler words a minute, mostly “{top}”. "
            "A short silent pause works better than a filler."
        )
    if report.missed_must_say:
        tips.append("You skipped a must-say point. Consider moving it earlier on its slide.")
    weakest = min(report.slides, key=lambda s: s.ratio, default=None)
    if weakest is not None and weakest.total and weakest.ratio < 0.5:
        tips.append(f"“{weakest.title}” had the lowest coverage. Rehearse that slide once more.")
    return replace(report, tips=tuple(tips))
