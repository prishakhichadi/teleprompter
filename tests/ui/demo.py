"""Realistic demo data for UI tests and the design screenshots (scripts/capture_screens.py)."""

from __future__ import annotations

from dataclasses import replace

from throughline.domain.analytics import (
    PacePoint,
    SessionReport,
    SlideCoverage,
    TimelineEntry,
    TimelineKind,
)

DECK_TITLE = "Cooler Cities with Street Trees"
_PACE = (128, 141, 152, 171, 149, 138, 160, 145, 133, 140, 150, 139, 142, 136)


def demo_report(title: str = DECK_TITLE, coverage: float = 14 / 17) -> SessionReport:
    return SessionReport(
        deck_title=title,
        duration_s=412,
        word_count=980,
        average_wpm=143,
        pace=tuple(PacePoint(i * 30.0, float(w)) for i, w in enumerate(_PACE)),
        fillers={"um": 6, "like": 3, "you know": 2, "basically": 1},
        long_pauses=((95.0, 4.2), (260.0, 3.4)),
        slides=(
            SlideCoverage(0, "Cooler Cities with Street Trees", 3, 3, 62, ()),
            SlideCoverage(
                1,
                "The urban heat island",
                2,
                3,
                81,
                ("This matters because heat waves are the deadliest kind of extreme weather.",),
            ),
            SlideCoverage(2, "What trees actually do", 4, 4, 95, ()),
            SlideCoverage(
                3,
                "Costs and benefits",
                2,
                4,
                88,
                ("Maintenance is the hidden cost.", "Every dollar planted comes back twofold."),
            ),
            SlideCoverage(4, "What we're asking for", 3, 3, 86, ()),
        ),
        missed_must_say=("Every dollar planted comes back twofold.",),
        missed_key=(
            "This matters because heat waves are the deadliest kind of extreme weather.",
            "Every dollar planted comes back twofold.",
        ),
        coverage_ratio=coverage,
        timeline=(
            TimelineEntry(0, TimelineKind.SLIDE, "Slide 1: Cooler Cities with Street Trees"),
            TimelineEntry(62, TimelineKind.SLIDE, "Slide 2: The urban heat island"),
            TimelineEntry(120, TimelineKind.MISSED, "Heat waves are the deadliest weather."),
            TimelineEntry(143, TimelineKind.SLIDE, "Slide 3: What trees actually do"),
            TimelineEntry(238, TimelineKind.SLIDE, "Slide 4: Costs and benefits"),
            TimelineEntry(301, TimelineKind.PAUSE, "4 s pause"),
            TimelineEntry(326, TimelineKind.SLIDE, "Slide 5: What we're asking for"),
        ),
        tips=(
            "Ease off on slide 4: you reached 171 words a minute there.",
            "Say “every dollar planted comes back twofold” before you move on. It's a must-say.",
        ),
    )


def demo_history_reports() -> list[tuple[str, str, SessionReport]]:
    """(started, mode, report) for three rehearsals that improve over time."""
    return [
        (
            "2026-12-01 18:02",
            "rehearsal",
            replace(demo_report(), coverage_ratio=0.62, average_wpm=158),
        ),
        (
            "2026-12-04 09:15",
            "rehearsal",
            replace(demo_report(), coverage_ratio=0.76, average_wpm=151),
        ),
        ("2026-12-08 20:40", "rehearsal", demo_report()),
        ("2026-12-06 14:30", "live", demo_report("Quarterly product review", 0.91)),
    ]
