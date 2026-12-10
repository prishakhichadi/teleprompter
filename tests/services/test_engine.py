"""Engine integration tests with deterministic fakes for VAD, STT and audio."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

import numpy as np

from tests.fakes import BagOfWordsEmbedder
from throughline.audio.capture import ArraySource
from throughline.domain.deck_builder import build_deck
from throughline.domain.events import (
    AudioLevel,
    EngineState,
    EngineStateChanged,
    ErrorRaised,
    Event,
    GhostSummary,
    PointMissed,
    PositionChanged,
    SessionEnded,
    SlideChanged,
    SlideChangeSource,
    TranscriptUpdate,
)
from throughline.domain.model import Slide
from throughline.errors import AudioDeviceError
from throughline.matching.matcher import ScriptMatcher
from throughline.services.engine import EngineConfig, SessionEngine
from throughline.services.event_bus import EventBus
from throughline.stt.endpointing import EndpointerConfig
from throughline.stt.recognizer import Transcription

if TYPE_CHECKING:
    import numpy.typing as npt

RATE = 16_000


class EnergyVad:
    def probability(self, frame: npt.NDArray[np.float32]) -> float:
        return 1.0 if float(np.sqrt(np.mean(frame**2))) > 0.05 else 0.0

    def reset(self) -> None:
        pass


class ScriptedRecognizer:
    """Returns the next scripted line for each phrase it is asked to transcribe."""

    def __init__(self, lines: list[str]) -> None:
        self._lines = list(lines)

    def transcribe(self, audio: npt.NDArray[np.float32]) -> Transcription:
        text = self._lines.pop(0) if self._lines else ""
        return Transcription(text, "en", -0.2, 0.0)


def _talk_audio(phrases: int, speech_s: float = 1.0, gap_s: float = 0.8) -> np.ndarray:
    tone = (0.3 * np.sin(2 * np.pi * 220 * np.arange(int(speech_s * RATE)) / RATE)).astype(
        np.float32
    )
    silence = np.zeros(int(gap_s * RATE), dtype=np.float32)
    return np.concatenate([silence] + [np.concatenate([tone, silence]) for _ in range(phrases)])


def _deck():  # type: ignore[no-untyped-def]
    return build_deck(
        [
            Slide(
                0,
                "Heat",
                ("Asphalt stores heat",),
                "Asphalt stores heat all day long. Heat waves kill more people than floods.",
            ),
            Slide(1, "Cost", (), "Each street tree costs three hundred dollars to plant."),
        ]
    )


def _run(
    lines: list[str],
    *,
    config: EngineConfig | None = None,
    commands: list[tuple[int, str]] | None = None,
    until: type[Event] | None = None,
) -> tuple[list[Event], SessionEngine]:
    """Play the talk, then stop. ``until`` waits for that event first, so slow
    machines don't stop the engine before it has processed the last phrase."""
    bus = EventBus()
    events: list[Event] = []
    done = threading.Event()
    bus.subscribe(events.append)
    bus.subscribe(lambda e: done.set() if isinstance(e, SessionEnded) else None)
    deck = _deck()
    source = ArraySource(_talk_audio(len(lines)))
    engine = SessionEngine(
        deck,
        bus=bus,
        source=source,
        vad=EnergyVad(),
        recognizer=ScriptedRecognizer(lines),
        matcher=ScriptMatcher(deck, BagOfWordsEmbedder()),
        config=config
        or EngineConfig(endpointer=EndpointerConfig(partial_every_s=0), transcribe_partials=False),
    )
    engine.start()
    for _, command in commands or []:
        getattr(engine, command)()
    deadline = threading.Event()
    while not source.exhausted and not deadline.wait(0.02):
        pass
    if until is not None:
        _wait_for(events, until)
    engine.stop(timeout=5)
    assert done.wait(5)
    return events, engine


def _wait_for(events: list[Event], kind: type[Event], timeout: float = 5.0) -> None:
    pause = threading.Event()
    for _ in range(int(timeout / 0.02)):
        if any(isinstance(e, kind) for e in events):
            return
        pause.wait(0.02)


def test_session_tracks_speech_and_reports_missed_point() -> None:
    events, engine = _run(
        [
            "asphalt stores heat all day",
            "each street tree costs three hundred dollars",
        ],
        until=PointMissed,
    )
    states = [e.state for e in events if isinstance(e, EngineStateChanged)]
    assert states[0] is EngineState.LOADING
    assert EngineState.LISTENING in states
    assert states[-1] is EngineState.STOPPED
    finals = [e.text for e in events if isinstance(e, TranscriptUpdate) and e.is_final]
    assert len(finals) == 2
    positions = [e for e in events if isinstance(e, PositionChanged) and e.point_id]
    assert positions[-1].point_id == "s1.n0"
    missed = [e.point_id for e in events if isinstance(e, PointMissed)]
    assert missed == ["s0.n1"]
    assert any(isinstance(e, AudioLevel) for e in events)
    assert len(engine.latencies) == 2


def test_log_records_segments_slides_and_coverage() -> None:
    _, engine = _run(["asphalt stores heat all day"])
    log = engine.stop()  # idempotent
    assert [s.text for s in log.segments] == ["asphalt stores heat all day"]
    assert "s0.n0" in log.covered
    assert log.slide_changes[0][1] == 0
    assert log.ended_at > 0


def test_ghost_summary_when_key_section_skipped() -> None:
    config = EngineConfig(
        endpointer=EndpointerConfig(partial_every_s=0),
        transcribe_partials=False,
        ghost_min_key_points=1,
    )
    events, _ = _run(
        ["each street tree costs three hundred dollars"], config=config, until=GhostSummary
    )
    summaries = [e for e in events if isinstance(e, GhostSummary)]
    assert summaries
    assert summaries[0].provider == "Local"
    assert summaries[0].lines


def test_manual_slide_commands_are_processed_in_order() -> None:
    events, _ = _run([], commands=[(0, "next_slide"), (0, "previous_slide")])
    slides = [(e.slide_index, e.source) for e in events if isinstance(e, SlideChanged)]
    assert slides[0] == (0, SlideChangeSource.MANUAL)
    assert (1, SlideChangeSource.MANUAL) in slides
    assert slides[-1][0] == 0


def test_skip_next_point_marks_it_covered() -> None:
    _, engine = _run([], commands=[(0, "skip_next_point")])
    assert "s0.n0" in engine.stop().covered


def test_pause_stops_tracking_and_resume_restarts() -> None:
    bus = EventBus()
    events: list[Event] = []
    bus.subscribe(events.append)
    deck = _deck()
    engine = SessionEngine(
        deck,
        bus=bus,
        source=ArraySource(_talk_audio(1), realtime=True),
        vad=EnergyVad(),
        recognizer=ScriptedRecognizer(["asphalt stores heat"]),
        matcher=ScriptMatcher(deck, BagOfWordsEmbedder()),
    )
    engine.start()
    started = threading.Event()
    bus.subscribe(lambda e: started.set() if isinstance(e, EngineStateChanged) else None)
    while not engine.is_listening:
        started.wait(0.01)
    engine.pause()
    assert not engine.is_listening
    engine.resume()
    assert engine.is_listening
    engine.stop()
    states = [e.state for e in events if isinstance(e, EngineStateChanged)]
    assert EngineState.PAUSED in states


class BrokenMicrophone(ArraySource):
    def start(self) -> None:
        raise AudioDeviceError("Throughline can't hear your microphone.", fix="Plug one in.")


def test_microphone_failure_is_reported_with_fix() -> None:
    bus = EventBus()
    events: list[Event] = []
    bus.subscribe(events.append)
    deck = _deck()
    engine = SessionEngine(
        deck,
        bus=bus,
        source=BrokenMicrophone(np.zeros(10, dtype=np.float32)),
        vad=EnergyVad(),
        recognizer=ScriptedRecognizer([]),
        matcher=ScriptMatcher(deck, BagOfWordsEmbedder()),
    )
    engine.start()
    _wait_for(events, ErrorRaised)
    engine.stop()
    errors = [e for e in events if isinstance(e, ErrorRaised)]
    assert errors
    assert errors[0].fix == "Plug one in."
    assert any(isinstance(e, EngineStateChanged) and e.state is EngineState.ERROR for e in events)


def test_event_bus_isolates_failing_subscribers() -> None:
    bus = EventBus()
    received: list[Event] = []

    def broken(_: Event) -> None:
        raise RuntimeError("boom")

    bus.subscribe(broken)
    unsubscribe = bus.subscribe(received.append)
    event = SessionEnded(0.0, "x")
    bus.publish(event)
    assert received == [event]
    unsubscribe()
    bus.publish(event)
    assert received == [event]


def test_failed_start_still_ends_session_on_stop() -> None:
    bus = EventBus()
    events: list[Event] = []
    bus.subscribe(events.append)
    deck = _deck()
    engine = SessionEngine(
        deck,
        bus=bus,
        source=BrokenMicrophone(np.zeros(10, dtype=np.float32)),
        vad=EnergyVad(),
        recognizer=ScriptedRecognizer([]),
        matcher=ScriptMatcher(deck, BagOfWordsEmbedder()),
    )
    engine.start()
    _wait_for(events, ErrorRaised)
    engine.resume()
    assert not engine.is_listening
    engine.stop(timeout=3)
    assert any(isinstance(e, SessionEnded) for e in events)


def test_stop_finishes_even_if_stop_marker_is_dropped(monkeypatch) -> None:
    from throughline.services import engine as engine_module

    original_put = SessionEngine._put

    def drop_stop(self, item):  # type: ignore[no-untyped-def]
        if type(item).__name__ == "_Stop":
            return
        original_put(self, item)

    monkeypatch.setattr(SessionEngine, "_put", drop_stop)
    monkeypatch.setattr(engine_module, "_STOP_POLL_S", 0.02)
    events, _ = _run(["asphalt stores heat all day"])
    assert isinstance(events[-1], SessionEnded)


def test_unfinished_phrases_are_tracked_as_they_grow() -> None:
    """Long run-on speech used to be tracked only once the speaker paused,
    which in a real rehearsal left the overlay several seconds behind."""
    from throughline.services.engine import _Phrase
    from throughline.stt.endpointing import Segment, SegmentKind

    snapshots = [
        "asphalt stores heat all day long.",
        "asphalt stores heat all day long. heat waves kill more people than floods",
        "asphalt stores heat all day long. heat waves kill more people than floods do.",
    ]
    bus = EventBus()
    events: list[Event] = []
    bus.subscribe(events.append)
    deck = _deck()
    engine = SessionEngine(
        deck,
        bus=bus,
        source=ArraySource(np.zeros(RATE, dtype=np.float32)),
        vad=EnergyVad(),
        recognizer=ScriptedRecognizer(snapshots),
        matcher=ScriptMatcher(deck, BagOfWordsEmbedder()),
    )
    audio = np.zeros(RATE, dtype=np.float32)
    kinds = [SegmentKind.PARTIAL, SegmentKind.PARTIAL, SegmentKind.FINAL]
    shown: list[list[str | None]] = []
    for kind in kinds:
        engine._handle(_Phrase(Segment(kind, audio, start=1.0, end=4.0), closed_at=4.0))
        shown.append([e.point_id for e in events if isinstance(e, PositionChanged)])
        events.clear()

    assert shown[0][-1] == "s0.n0"  # the first sentence shows before the phrase ends
    assert shown[1][-1] == "s0.n1"
    # Each sentence reaches the tracker once: the finished first one isn't replayed.
    assert "s0.n0" not in shown[1] + shown[2]
    assert shown[2][-1] == "s0.n1"


def test_partial_tracking_can_be_turned_off() -> None:
    from throughline.services.engine import _Phrase
    from throughline.stt.endpointing import Segment, SegmentKind

    bus = EventBus()
    events: list[Event] = []
    bus.subscribe(events.append)
    deck = _deck()
    engine = SessionEngine(
        deck,
        bus=bus,
        source=ArraySource(np.zeros(RATE, dtype=np.float32)),
        vad=EnergyVad(),
        recognizer=ScriptedRecognizer(["asphalt stores heat all day long."]),
        matcher=ScriptMatcher(deck, BagOfWordsEmbedder()),
        config=EngineConfig(track_partials=False),
    )
    audio = np.zeros(RATE, dtype=np.float32)
    engine._handle(_Phrase(Segment(SegmentKind.PARTIAL, audio, 1.0, 2.0), closed_at=2.0))
    assert not [e for e in events if isinstance(e, PositionChanged)]
    assert [e.text for e in events if isinstance(e, TranscriptUpdate)] == [
        "asphalt stores heat all day long."
    ]
