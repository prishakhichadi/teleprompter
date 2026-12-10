from __future__ import annotations

import numpy as np
import pytest

from throughline.domain.events import (
    PointCovered,
    PointMissed,
    PointRecovered,
    PositionChanged,
    SlideAdvanceSuggested,
    SlideChanged,
    SlideChangeSource,
    TrackingStatus,
)
from throughline.domain.model import Deck, Importance, Point, PointSource, Slide
from throughline.domain.tracker import Tracker, TrackerConfig

MANUAL = SlideChangeSource.MANUAL


def _deck() -> Deck:
    """Two slides with three normal points each, plus one trivial greeting."""
    points = [Point("s0.hi", 0, 0, "Hello", PointSource.NOTES, 0.1)]
    for slide in range(2):
        points += [
            Point(
                f"s{slide}.n{i}", slide, i + 1, f"slide {slide} point {i}", PointSource.NOTES, 0.6
            )
            for i in range(3)
        ]
    return Deck("t", (Slide(0), Slide(1)), tuple(points))


def _scores(deck: Deck, **by_id: float) -> np.ndarray:
    scores = np.full(len(deck), 0.05, dtype=np.float32)
    for point_id, value in by_id.items():
        scores[deck.index_of(point_id.replace("_", "."))] = value
    return scores


def _tracker(**config: object) -> Tracker:
    cfg = TrackerConfig(adaptive=False, **config)  # type: ignore[arg-type]
    return Tracker(_deck(), cfg)


def test_confident_match_moves_position_and_covers() -> None:
    tracker = _tracker()
    events = tracker.update(_scores(tracker.deck, s0_n0=0.8), at=1.0)
    assert tracker.current_point is not None
    assert tracker.current_point.id == "s0.n0"
    assert any(isinstance(e, PointCovered) and e.point_id == "s0.n0" for e in events)
    position = events[-1]
    assert isinstance(position, PositionChanged)
    assert position.status is TrackingStatus.ON_SCRIPT
    assert position.next_point_id == "s0.n1"


def test_low_scores_are_off_script_and_do_not_move() -> None:
    tracker = _tracker()
    tracker.update(_scores(tracker.deck, s0_n0=0.8), at=1.0)
    events = tracker.update(_scores(tracker.deck, s0_n1=0.1), at=2.0)
    assert tracker.status is TrackingStatus.OFF_SCRIPT
    assert tracker.current_point is not None
    assert tracker.current_point.id == "s0.n0"
    assert isinstance(events[-1], PositionChanged)


def test_mid_scores_are_low_confidence() -> None:
    tracker = _tracker()
    tracker.update(_scores(tracker.deck, s0_n1=0.3), at=1.0)
    assert tracker.status is TrackingStatus.LOW_CONFIDENCE
    assert tracker.position is None


def test_skipping_ahead_on_a_slide_reports_missed_after_grace() -> None:
    tracker = _tracker()
    tracker.update(_scores(tracker.deck, s0_n0=0.8), at=1.0)
    events = tracker.update(_scores(tracker.deck, s0_n2=0.8), at=2.0)
    # n1 is only one point behind: still inside the grace window.
    assert not [e for e in events if isinstance(e, PointMissed)]
    events = tracker.update(_scores(tracker.deck, s1_n0=0.8), at=3.0)
    missed = [e.point_id for e in events if isinstance(e, PointMissed)]
    assert missed == ["s0.n1"]


def test_arriving_mid_slide_does_not_report_the_points_above_as_missed() -> None:
    tracker = _tracker()
    tracker.update(_scores(tracker.deck, s0_n0=0.8, s0_n1=0.8, s0_n2=0.8), at=1.0)
    # The first thing matched on slide 1 is its last point: nothing above it
    # has been skipped yet, the presenter may be about to say it.
    events = tracker.update(_scores(tracker.deck, s1_n2=0.9), at=2.0)
    assert not [e for e in events if isinstance(e, PointMissed)]
    tracker.update(_scores(tracker.deck, s1_n0=0.9), at=3.0)
    # Moving on within the slide does settle what was passed over.
    events = tracker.update(_scores(tracker.deck, s1_n2=0.9), at=4.0)
    assert not [e for e in events if isinstance(e, PointMissed)]  # n2 is covered: no jump
    assert tracker.finish(5.0) == [PointMissed(5.0, "s1.n1")]


def test_leaving_a_slide_finalizes_it_but_never_alerts_trivial_points() -> None:
    tracker = _tracker()
    tracker.set_slide(0, 0.0, MANUAL)
    tracker.update(_scores(tracker.deck, s0_n0=0.8), at=1.0)
    events = tracker.set_slide(1, 2.0, MANUAL)
    missed = [e.point_id for e in events if isinstance(e, PointMissed)]
    assert missed == ["s0.n1", "s0.n2"]
    assert any(isinstance(e, SlideChanged) and e.slide_index == 1 for e in events)


def test_going_back_does_not_finalize_and_late_mention_recovers() -> None:
    tracker = _tracker()
    tracker.set_slide(0, 0.0, MANUAL)
    tracker.set_slide(1, 1.0, MANUAL)
    assert "s0.n0" in tracker.missed_ids()
    events = tracker.set_slide(0, 2.0, MANUAL)
    assert not [e for e in events if isinstance(e, PointMissed)]
    events = tracker.update(_scores(tracker.deck, s0_n0=0.9), at=3.0)
    assert any(isinstance(e, PointRecovered) and e.point_id == "s0.n0" for e in events)
    assert "s0.n0" not in tracker.missed_ids()


def test_alerts_are_reported_once() -> None:
    tracker = _tracker()
    tracker.set_slide(1, 1.0, MANUAL)
    tracker.set_slide(0, 2.0, MANUAL)
    events = tracker.set_slide(1, 3.0, MANUAL)
    assert not [e for e in events if isinstance(e, PointMissed)]


def test_live_mode_alerts_only_key_points() -> None:
    tracker = _tracker(alert_min_tier=Importance.KEY)
    events = tracker.finish(at=1.0)
    assert not [e for e in events if isinstance(e, PointMissed)]


def test_distance_penalty_prefers_current_slide() -> None:
    tracker = _tracker()
    tracker.set_slide(0, 0.0, MANUAL)
    tracker.update(_scores(tracker.deck, s0_n1=0.6, s1_n1=0.62), at=1.0)
    assert tracker.current_point is not None
    assert tracker.current_point.id == "s0.n1"


def test_strong_match_can_jump_back_a_slide() -> None:
    tracker = _tracker()
    tracker.set_slide(1, 0.0, MANUAL)
    tracker.update(_scores(tracker.deck, s0_n2=0.9), at=1.0)
    assert tracker.current_point is not None
    assert tracker.current_point.id == "s0.n2"


def test_secondary_points_on_the_same_slide_are_covered() -> None:
    tracker = _tracker()
    tracker.update(_scores(tracker.deck, s0_n0=0.8, s0_n1=0.7, s1_n0=0.7), at=1.0)
    assert tracker.is_covered("s0.n0")
    assert tracker.is_covered("s0.n1")
    assert not tracker.is_covered("s1.n0")


def test_advance_suggested_when_next_slide_content_is_spoken() -> None:
    tracker = _tracker()
    tracker.set_slide(0, 0.0, MANUAL)
    events = tracker.update(_scores(tracker.deck, s1_n0=0.9), at=1.0)
    suggestions = [e for e in events if isinstance(e, SlideAdvanceSuggested)]
    assert suggestions
    assert suggestions[0].slide_index == 1
    assert tracker.slide_index == 0  # the engine decides whether to act on it


def test_without_slide_source_tracker_follows_speech_across_slides() -> None:
    tracker = _tracker()
    events = tracker.update(_scores(tracker.deck, s1_n0=0.9), at=1.0)
    changes = [e for e in events if isinstance(e, SlideChanged)]
    assert changes
    assert changes[0].source is SlideChangeSource.SPEECH
    assert tracker.slide_index == 1
    assert not tracker.slide_known


def test_adaptive_threshold_rises_with_noise_floor() -> None:
    tracker = Tracker(_deck(), TrackerConfig(adaptive=True, min_window_for_noise=2))
    noisy = np.full(len(tracker.deck), 0.4, dtype=np.float32)
    for at in range(4):
        tracker.update(noisy, at=float(at))
    assert tracker.effective_match_threshold() > tracker.config.match_threshold


def test_mark_covered_and_queries() -> None:
    tracker = _tracker()
    tracker.mark_covered("s1.n2", at=1.0)
    assert tracker.is_covered("s1.n2")
    assert tracker.best_score("s1.n2") == 1.0
    assert tracker.covered_ids() == ["s1.n2"]


def test_predict_next_skips_trivial_and_covered_points() -> None:
    tracker = _tracker()
    next_point = tracker.predict_next()
    assert next_point is not None
    assert next_point.id == "s0.n0"
    tracker.set_slide(1, 1.0, MANUAL)
    next_point = tracker.predict_next()
    assert next_point is not None
    assert next_point.id == "s1.n0"


def test_rejects_wrong_score_shape_and_handles_empty_deck() -> None:
    tracker = _tracker()
    with pytest.raises(ValueError, match="expected"):
        tracker.update(np.zeros(2, dtype=np.float32), at=0.0)
    empty = Tracker(Deck("e", (), ()))
    assert empty.update(np.zeros(0, dtype=np.float32), at=0.0) == []
    assert empty.predict_next() is None
    assert empty.set_slide(3, 0.0, MANUAL)


def test_a_title_must_clearly_beat_a_line_to_win() -> None:
    points = (
        Point("s0.t", 0, 0, "Street trees", PointSource.SLIDE, 0.2),
        Point("s0.b0", 0, 1, "Trees cool streets through shade", PointSource.SLIDE, 0.75),
    )
    deck = Deck("t", (Slide(0, "Street trees"),), points)
    tracker = Tracker(deck, TrackerConfig(adaptive=False))
    # A broad title that only edges out the line loses to it...
    tracker.update(np.array([0.7, 0.65], dtype=np.float32), at=1.0)
    assert tracker.current_point is not None
    assert tracker.current_point.id == "s0.b0"
    # ...but reading the title itself still lands on it.
    tracker = Tracker(deck, TrackerConfig(adaptive=False))
    tracker.update(np.array([0.95, 0.5], dtype=np.float32), at=1.0)
    assert tracker.current_point is not None
    assert tracker.current_point.id == "s0.t"


def test_titles_do_not_drag_down_the_noise_floor() -> None:
    titles = [Point(f"s{i}.t", i, 0, f"Title {i}", PointSource.SLIDE, 0.2) for i in range(4)]
    lines = [Point(f"s{i}.b0", i, 1, f"line {i}", PointSource.SLIDE, 0.75) for i in range(4)]
    deck = Deck(
        "t",
        tuple(Slide(i) for i in range(4)),
        tuple(p for pair in zip(titles, lines, strict=True) for p in pair),
    )
    tracker = Tracker(deck, TrackerConfig(min_window_for_noise=1))
    scores = np.array([0.0, 0.3, 0.0, 0.3, 0.0, 0.3, 0.0, 0.9], dtype=np.float32)
    tracker.update(scores, at=1.0)
    assert tracker.effective_match_threshold() == pytest.approx(0.3 + 0.12, abs=0.01)
