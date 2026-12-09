from __future__ import annotations

from throughline.domain.analytics import (
    SessionLog,
    SpokenSegment,
    TimelineEntry,
    TimelineKind,
    build_report,
    count_fillers,
    long_pauses,
    pace_series,
)
from throughline.domain.deck_builder import build_deck
from throughline.domain.model import Slide


def test_count_fillers() -> None:
    text = "Um, so, like, we uh tested it. You know, I mean it's basically done. You know what?"
    counts = count_fillers(text)
    assert counts["um"] == 1
    assert counts["uh"] == 1
    assert counts["like"] == 1
    assert counts["you know"] == 1
    assert counts["I mean"] == 1
    assert counts["basically"] == 1


def test_like_as_verb_is_not_a_filler() -> None:
    assert "like" not in count_fillers("I like trees and they like water.")


def test_pace_and_pauses() -> None:
    segments = [SpokenSegment(0, 10, "word " * 25), SpokenSegment(40, 50, "word " * 20)]
    pace = pace_series(segments, 60)
    assert [round(p.wpm) for p in pace] == [50, 40]
    assert long_pauses(segments) == ((10, 30),)
    assert pace_series([], 0) == ()


def _deck():  # type: ignore[no-untyped-def]
    return build_deck(
        [
            Slide(0, "Intro", ("Trees cool cities",), "Trees cool our cities a lot."),
            Slide(1, "Cost", ("Trees cost $300",), "A tree costs 300 dollars."),
        ]
    ).with_must_say(["s1.n0"])


def test_report_coverage_and_must_say() -> None:
    deck = _deck()
    log = SessionLog(
        started_at=0,
        ended_at=60,
        segments=[SpokenSegment(1, 5, "um trees cool our cities " * 4)],
        slide_changes=[(0, 0), (30, 1)],
        covered={"s0.n0"},
        missed={"s1.n0": 50},
        timeline=[TimelineEntry(50, TimelineKind.MISSED, "cost")],
    )
    report = build_report(deck, log)
    assert report.coverage_ratio == 0.5
    assert report.missed_must_say == ("A tree costs 300 dollars.",)
    assert report.slides[0].seconds == 30
    assert report.slides[1].missed_texts == ("A tree costs 300 dollars.",)
    assert report.fillers == {"um": 4}
    assert report.average_wpm == 20 / (4 / 60)
    assert any("must-say" in tip for tip in report.tips)
    assert any("words per minute" in tip for tip in report.tips)
    assert report.fillers_per_minute == 4


def test_empty_session_report() -> None:
    report = build_report(_deck(), SessionLog())
    assert report.duration_s == 0
    assert report.average_wpm == 0
    assert report.fillers_per_minute == 0
