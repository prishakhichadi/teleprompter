"""The live session engine: audio in, typed events out.

Thread ownership (nothing here ever runs on the UI thread):

* **audio thread** - owns the audio source, VAD and endpointer. Reads 32 ms
  frames, publishes throttled ``AudioLevel`` events and queues finished
  phrases (and partial snapshots) for processing.
* **processing thread** - owns the recognizer, matcher, tracker and session
  log. Handles phrases and user commands from one queue, in order, so the
  tracker never needs a lock.
* **summary thread** (pool of one) - optional cloud/Ollama summaries, so a
  slow network never delays tracking. Local summaries run inline.

``stop()`` drains both threads and returns the session log.
"""

from __future__ import annotations

import logging
import math
import queue
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

import numpy as np

from throughline.domain.analytics import SessionLog, SpokenSegment, TimelineEntry, TimelineKind
from throughline.domain.events import (
    AudioLevel,
    EngineState,
    EngineStateChanged,
    ErrorRaised,
    Event,
    GhostSummary,
    PointCovered,
    PointMissed,
    PointRecovered,
    PositionChanged,
    SessionEnded,
    SlideAdvanceSuggested,
    SlideChanged,
    SlideChangeSource,
    TrackingStatus,
    TranscriptUpdate,
)
from throughline.domain.model import Importance
from throughline.domain.tracker import Tracker, TrackerConfig
from throughline.errors import ThroughlineError
from throughline.stt.endpointing import Endpointer, EndpointerConfig, Segment, SegmentKind
from throughline.summary.base import ExtractiveSummarizer, RecoveryRequest, rank_missed

if TYPE_CHECKING:
    from collections.abc import Callable

    from throughline.audio.capture import AudioSource
    from throughline.audio.vad import VoiceActivityDetector
    from throughline.domain.model import Deck, Point
    from throughline.matching.matcher import ScriptMatcher
    from throughline.services.event_bus import EventBus
    from throughline.stt.recognizer import SpeechRecognizer
    from throughline.summary.base import Summarizer

logger = logging.getLogger(__name__)

_FRAME_TIMEOUT_S: Final = 0.2
_QUEUE_LIMIT: Final = 64
_STOP_POLL_S: Final = 0.2


@dataclass(frozen=True, slots=True)
class EngineConfig:
    tracker: TrackerConfig = field(default_factory=TrackerConfig)
    endpointer: EndpointerConfig = field(default_factory=EndpointerConfig)
    auto_advance: bool = False
    """Move to the next slide when its content is spoken (off by default)."""
    ghost_enabled: bool = True
    ghost_min_key_points: int = 2
    """Key points missed together that count as a skipped section."""
    level_interval_s: float = 0.08
    transcribe_partials: bool = True
    track_partials: bool = True
    """Follow unfinished phrases too, so long run-on speech isn't tracked late."""


@dataclass(frozen=True, slots=True)
class _Phrase:
    segment: Segment
    closed_at: float
    """Session-clock time the endpointer closed the phrase."""


@dataclass(frozen=True, slots=True)
class _SetSlide:
    index: int
    source: SlideChangeSource


@dataclass(frozen=True, slots=True)
class _StepSlide:
    delta: int


@dataclass(frozen=True, slots=True)
class _SkipNextPoint:
    pass


@dataclass(frozen=True, slots=True)
class _Stop:
    pass


_WorkItem = _Phrase | _SetSlide | _StepSlide | _SkipNextPoint | _Stop


class SessionEngine:
    """Runs one listening session over a prepared deck."""

    def __init__(
        self,
        deck: Deck,
        *,
        bus: EventBus,
        source: AudioSource,
        vad: VoiceActivityDetector,
        recognizer: SpeechRecognizer,
        matcher: ScriptMatcher,
        summarizer: Summarizer | None = None,
        config: EngineConfig | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._deck = deck
        self._bus = bus
        self._source = source
        self._vad = vad
        self._recognizer = recognizer
        self._matcher = matcher
        self._summarizer = summarizer or ExtractiveSummarizer()
        self._fallback_summarizer = ExtractiveSummarizer()
        self._config = config or EngineConfig()
        self._clock = clock
        self._tracker = Tracker(deck, self._config.tracker)
        self._work: queue.Queue[_WorkItem] = queue.Queue(maxsize=_QUEUE_LIMIT)
        self._listening = threading.Event()
        self._stopping = threading.Event()
        self._source_started = False
        self._started_at = 0.0
        self._audio_thread: threading.Thread | None = None
        self._processing_thread: threading.Thread | None = None
        self._summary_pool: ThreadPoolExecutor | None = None
        self._lifecycle = threading.Lock()
        self._log = SessionLog()
        self._latencies: list[float] = []
        self._phrase_start: float | None = None
        self._phrase_done = 0
        """Fragments of the open phrase already given to the tracker."""
        self._session_id = time.strftime("%Y%m%d-%H%M%S")

    # ---------------------------------------------------------------- lifecycle

    @property
    def session_id(self) -> str:
        return self._session_id

    @property
    def latencies(self) -> list[float]:
        """Seconds from end of each phrase to its position update (for diagnostics)."""
        return list(self._latencies)

    def now(self) -> float:
        return self._clock() - self._started_at

    def start(self) -> None:
        """Start capturing and tracking. Returns immediately."""
        if self._processing_thread is not None:
            raise RuntimeError("engine already started")
        self._started_at = self._clock()
        self._log.started_at = 0.0
        self._publish(EngineStateChanged(0.0, EngineState.LOADING, "Preparing your script"))
        self._summary_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="summary")
        self._processing_thread = threading.Thread(
            target=self._run_processing, name="engine-processing", daemon=True
        )
        self._processing_thread.start()

    def stop(self, timeout: float = 10.0) -> SessionLog:
        """Stop listening, finish the session and return its log. Idempotent."""
        if self._stopping.is_set():
            return self._log
        with self._lifecycle:
            self._stopping.set()
            self._listening.clear()
            self._source.stop()
        if self._audio_thread is not None:
            self._audio_thread.join(timeout)
        self._put(_Stop())
        if self._processing_thread is not None:
            self._processing_thread.join(timeout)
            if self._processing_thread.is_alive():
                logger.error("Processing thread did not stop within %.1fs", timeout)
        if self._summary_pool is not None:
            self._summary_pool.shutdown(wait=False, cancel_futures=True)
        return self._log

    def pause(self) -> None:
        if self._listening.is_set():
            self._listening.clear()
            self._publish(EngineStateChanged(self.now(), EngineState.PAUSED))

    def resume(self) -> None:
        if not self._source_started or self._stopping.is_set():
            return  # nothing to resume: the microphone never started or is stopping
        if not self._listening.is_set():
            self._listening.set()
            self._publish(EngineStateChanged(self.now(), EngineState.LISTENING))

    @property
    def is_listening(self) -> bool:
        return self._listening.is_set()

    # ---------------------------------------------------------------- commands

    def set_slide(self, index: int, source: SlideChangeSource) -> None:
        self._put(_SetSlide(index, source))

    def next_slide(self) -> None:
        self._put(_StepSlide(+1))

    def previous_slide(self) -> None:
        self._put(_StepSlide(-1))

    def skip_next_point(self) -> None:
        """The presenter is skipping the upcoming point on purpose."""
        self._put(_SkipNextPoint())

    def _put(self, item: _WorkItem) -> None:
        try:
            self._work.put(item, timeout=1.0)
        except queue.Full:
            logger.warning("Engine queue full; dropped %s", type(item).__name__)

    # ---------------------------------------------------------------- audio thread

    def _run_audio(self) -> None:
        endpointer = Endpointer(self._config.endpointer)
        last_level = -math.inf
        was_listening = False
        while not self._stopping.is_set():
            frame = self._source.read_frame(_FRAME_TIMEOUT_S)
            if frame is None:
                if self._source.exhausted:
                    break
                continue
            listening = self._listening.is_set()
            if was_listening and not listening:
                self._queue_segments(endpointer.flush())
                self._vad.reset()
            was_listening = listening
            if not listening:
                continue
            probability = self._vad.probability(frame)
            now = self.now()
            if now - last_level >= self._config.level_interval_s:
                last_level = now
                rms = float(np.sqrt(np.mean(np.square(frame))))
                self._publish(AudioLevel(now, rms, endpointer.in_phrase))
            self._queue_segments(endpointer.push(frame, probability))
        self._queue_segments(endpointer.flush())

    def _queue_segments(self, segments: list[Segment]) -> None:
        for segment in segments:
            stale = not self._config.transcribe_partials or not self._work.empty()
            if segment.kind is SegmentKind.PARTIAL and stale:
                continue  # a stale partial is worthless; never let it delay finals
            self._put(_Phrase(segment, self.now()))

    # ---------------------------------------------------------------- processing thread

    def _run_processing(self) -> None:
        # Whatever happens, a stopped engine always ends the session, so the UI
        # never waits forever for ``SessionEnded``.
        try:
            if self._start_listening():
                self._process_until_stopped()
            else:
                self._stopping.wait()
        except Exception:
            logger.exception("Engine processing stopped unexpectedly")
            self._publish(
                ErrorRaised(
                    self.now(),
                    "Throughline stopped following your talk.",
                    "Finish the session to see your report, then start a new one.",
                )
            )
            self._stopping.wait()
        finally:
            self._finish()

    def _start_listening(self) -> bool:
        """Embed the deck and open the microphone. False (after reporting) on failure."""
        try:
            self._matcher.prepare()
        except ThroughlineError as exc:
            self._fail(exc)
            return False
        # Announce the opening slide without claiming a slide source is connected:
        # until one reports, the tracker follows the speech across slides.
        self._emit(
            [SlideChanged(self.now(), 0, SlideChangeSource.MANUAL), self._position_snapshot()]
        )
        with self._lifecycle:
            if self._stopping.is_set():
                return True
            try:
                self._source.start()
            except ThroughlineError as exc:
                self._fail(exc)
                return False
            self._source_started = True
            self._listening.set()
            self._audio_thread = threading.Thread(
                target=self._run_audio, name="engine-audio", daemon=True
            )
            self._audio_thread.start()
            self._publish(EngineStateChanged(self.now(), EngineState.LISTENING))
        return True

    def _process_until_stopped(self) -> None:
        while True:
            try:
                item = self._work.get(timeout=_STOP_POLL_S)
            except queue.Empty:
                # The _Stop marker can be dropped when the queue is full; once
                # stopping is set and the backlog is drained, finish anyway.
                if self._stopping.is_set() and self._audio_done():
                    return
                continue
            if isinstance(item, _Stop):
                return
            try:
                self._handle(item)
            except ThroughlineError as exc:
                logger.warning("Recoverable engine error: %s", exc.message)
                self._publish(ErrorRaised(self.now(), exc.message, exc.fix))
            except Exception:
                logger.exception("Unexpected error while processing %s", type(item).__name__)
                self._publish(
                    ErrorRaised(
                        self.now(),
                        "Something went wrong while following your talk.",
                        "Tracking continues; if it keeps happening, restart the session.",
                    )
                )

    def _audio_done(self) -> bool:
        return self._audio_thread is None or not self._audio_thread.is_alive()

    def _handle(self, item: _WorkItem) -> None:
        if isinstance(item, _Phrase):
            self._handle_phrase(item)
        elif isinstance(item, _SetSlide):
            self._emit(self._tracker.set_slide(item.index, self.now(), item.source))
        elif isinstance(item, _StepSlide):
            target = self._tracker.slide_index + item.delta
            self._emit(self._tracker.set_slide(target, self.now(), SlideChangeSource.MANUAL))
        elif isinstance(item, _SkipNextPoint):
            upcoming = self._tracker.predict_next()
            if upcoming is not None:
                self._emit(self._tracker.mark_covered(upcoming.id, self.now()))
                self._emit([self._position_snapshot()])

    def _handle_phrase(self, phrase: _Phrase) -> None:
        segment = phrase.segment
        transcription = self._recognizer.transcribe(segment.audio)
        if transcription.is_empty:
            return
        is_final = segment.kind is SegmentKind.FINAL
        self._publish(
            TranscriptUpdate(self.now(), transcription.text, is_final, segment.start, segment.end)
        )
        if not is_final and not self._config.track_partials:
            return
        self._track(segment.start, transcription.text, is_final)
        if not is_final:
            return
        self._log.segments.append(SpokenSegment(segment.start, segment.end, transcription.text))
        trailing = self._config.endpointer.end_silence_s
        self._latencies.append(self.now() - phrase.closed_at + trailing)

    def _track(self, phrase_start: float, text: str, is_final: bool) -> None:
        """Give the tracker each fragment of a phrase once, as soon as it's heard.

        Snapshots of an unfinished phrase repeat everything said so far. Finished
        sentences are tracked once; the last one may still be growing, so it is
        tracked again on the next snapshot (moving on within the same point is
        harmless) and finally with the finished phrase.
        """
        if phrase_start != self._phrase_start:
            self._phrase_start, self._phrase_done = phrase_start, 0
        fragments = self._matcher.score_transcript(text)
        for fragment in fragments[self._phrase_done :]:
            self._emit(self._tracker.update(fragment.scores, self.now()))
        if is_final:
            self._phrase_start, self._phrase_done = None, 0
        else:
            self._phrase_done = max(self._phrase_done, len(fragments) - 1)

    def _position_snapshot(self) -> PositionChanged:
        current = self._tracker.current_point
        upcoming = self._tracker.predict_next()
        return PositionChanged(
            self.now(),
            current.id if current else None,
            self._tracker.slide_index,
            self._tracker.status,
            self._tracker.best_score(current.id) if current else 0.0,
            upcoming.id if upcoming else None,
        )

    # ---------------------------------------------------------------- events

    def _emit(self, events: list[Event]) -> None:
        missed_now: list[Point] = []
        for event in events:
            self._record(event)
            if isinstance(event, PointMissed):
                missed_now.append(self._deck.point(event.point_id))
            if isinstance(event, SlideAdvanceSuggested) and self._config.auto_advance:
                self._publish(event)
                self._emit(
                    self._tracker.set_slide(event.slide_index, event.at, SlideChangeSource.SPEECH)
                )
                continue
            self._publish(event)
        if missed_now and self._config.ghost_enabled and not self._stopping.is_set():
            self._maybe_ghost_summary(missed_now)

    def _record(self, event: Event) -> None:
        log = self._log
        if isinstance(event, SlideChanged):
            log.slide_changes.append((event.at, event.slide_index))
            label = self._deck.slides[event.slide_index].title if self._deck.slides else ""
            log.timeline.append(
                TimelineEntry(
                    event.at, TimelineKind.SLIDE, f"Slide {event.slide_index + 1}: {label}"
                )
            )
        elif isinstance(event, PointCovered):
            log.covered.add(event.point_id)
        elif isinstance(event, PointMissed):
            log.missed[event.point_id] = event.at
            text = self._deck.point(event.point_id).text
            log.timeline.append(TimelineEntry(event.at, TimelineKind.MISSED, text))
        elif isinstance(event, PointRecovered):
            log.missed.pop(event.point_id, None)
            text = self._deck.point(event.point_id).text
            log.timeline.append(TimelineEntry(event.at, TimelineKind.RECOVERED, text))
        elif isinstance(event, PositionChanged) and event.status is TrackingStatus.OFF_SCRIPT:
            last = log.timeline[-1] if log.timeline else None
            if last is None or last.kind is not TimelineKind.OFF_SCRIPT:
                log.timeline.append(TimelineEntry(event.at, TimelineKind.OFF_SCRIPT, "Off script"))

    def _maybe_ghost_summary(self, missed: list[Point]) -> None:
        by_slide: dict[int, list[Point]] = {}
        for point in missed:
            by_slide.setdefault(point.slide_index, []).append(point)
        for slide_index, points in by_slide.items():
            key_points = [p for p in points if p.tier is Importance.KEY]
            if len(key_points) < self._config.ghost_min_key_points and not any(
                p.must_say for p in points
            ):
                continue
            slide = self._deck.slides[slide_index] if self._deck.slides else None
            request = RecoveryRequest(
                slide.title if slide else "", rank_missed(key_points or points)
            )
            self._summarize(slide_index, request)

    def _summarize(self, slide_index: int, request: RecoveryRequest) -> None:
        point_ids = tuple(p.id for p in request.missed)
        summarizer = self._summarizer
        if isinstance(summarizer, ExtractiveSummarizer):
            lines = summarizer.summarize(request)
            self._publish(
                GhostSummary(self.now(), slide_index, point_ids, tuple(lines), summarizer.name)
            )
            return
        pool = self._summary_pool
        if pool is None:
            return
        future = pool.submit(summarizer.summarize, request)
        future.add_done_callback(
            lambda done: self._publish_remote_summary(done, slide_index, point_ids, request)
        )

    def _publish_remote_summary(
        self,
        done: Future[list[str]],
        slide_index: int,
        point_ids: tuple[str, ...],
        request: RecoveryRequest,
    ) -> None:
        if done.cancelled():
            return
        error = done.exception()
        if error is None:
            lines, provider = done.result(), self._summarizer.name
        else:
            logger.warning("Summary provider failed, using local summary: %s", error)
            lines, provider = self._fallback_summarizer.summarize(request), "Local"
        self._publish(GhostSummary(self.now(), slide_index, point_ids, tuple(lines), provider))

    def _publish(self, event: Event) -> None:
        self._bus.publish(event)

    def _fail(self, error: ThroughlineError) -> None:
        logger.error("Engine failed to start: %s", error.message, exc_info=error)
        self._publish(ErrorRaised(self.now(), error.message, error.fix))
        self._publish(EngineStateChanged(self.now(), EngineState.ERROR, error.message))

    def _finish(self) -> None:
        now = self.now()
        self._emit(self._tracker.finish(now))
        self._log.ended_at = now
        self._publish(EngineStateChanged(now, EngineState.STOPPED))
        self._publish(SessionEnded(now, self._session_id))
