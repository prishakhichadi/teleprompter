"""Turn a stream of per-frame voice probabilities into phrase boundaries.

Pure logic: frames of audio go in with their voice-activity probability,
finished phrases (and periodic "partial" snapshots of the phrase in
progress) come out. Replaces the prototype's blind 3-second chunks, which
cut words in half and added up to 3 s of latency.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    import numpy.typing as npt

SAMPLE_RATE = 16_000
FRAME_SAMPLES = 512
"""Silero VAD's native frame: 32 ms at 16 kHz."""
FRAME_SECONDS = FRAME_SAMPLES / SAMPLE_RATE


class SegmentKind(Enum):
    PARTIAL = "partial"
    FINAL = "final"


@dataclass(frozen=True, slots=True)
class EndpointerConfig:
    start_threshold: float = 0.5
    end_threshold: float = 0.35
    start_frames: int = 2
    """Consecutive voiced frames needed to open a phrase (debounces clicks)."""
    end_silence_s: float = 0.45
    """Silence that closes a phrase. Dominates end-of-phrase latency."""
    pre_roll_s: float = 0.25
    """Audio kept from before speech onset so the first syllable isn't clipped."""
    max_phrase_s: float = 10.0
    """Long run-on speech is cut so the overlay keeps moving."""
    min_phrase_s: float = 0.35
    partial_every_s: float = 1.5
    """How often to emit a snapshot of an unfinished phrase (0 disables)."""


@dataclass(frozen=True, slots=True)
class Segment:
    kind: SegmentKind
    audio: npt.NDArray[np.float32]
    start: float
    """Seconds since the stream started."""
    end: float


@dataclass(slots=True)
class Endpointer:
    config: EndpointerConfig = field(default_factory=EndpointerConfig)
    _frames_seen: int = 0
    _voiced_run: int = 0
    _silence_run: int = 0
    _in_phrase: bool = False
    _phrase: list[npt.NDArray[np.float32]] = field(default_factory=list)
    _phrase_start_frame: int = 0
    _frames_since_partial: int = 0
    _pre_roll: deque[npt.NDArray[np.float32]] = field(init=False)

    def __post_init__(self) -> None:
        pre_roll_frames = max(1, round(self.config.pre_roll_s / FRAME_SECONDS))
        self._pre_roll = deque(maxlen=pre_roll_frames)

    @property
    def in_phrase(self) -> bool:
        return self._in_phrase

    def push(self, frame: npt.NDArray[np.float32], speech_probability: float) -> list[Segment]:
        """Feed one frame of ``FRAME_SAMPLES`` samples; returns finished segments."""
        self._frames_seen += 1
        if not self._in_phrase:
            return self._push_idle(frame, speech_probability)
        return self._push_in_phrase(frame, speech_probability)

    def flush(self) -> list[Segment]:
        """Close any phrase in progress (e.g. when the user pauses listening)."""
        if not self._in_phrase:
            return []
        return self._close_phrase(trailing_silence_frames=0)

    def _push_idle(self, frame: npt.NDArray[np.float32], probability: float) -> list[Segment]:
        self._pre_roll.append(frame)
        if probability >= self.config.start_threshold:
            self._voiced_run += 1
        else:
            self._voiced_run = 0
        if self._voiced_run >= self.config.start_frames:
            self._in_phrase = True
            self._phrase = list(self._pre_roll)
            self._phrase_start_frame = self._frames_seen - len(self._phrase)
            self._pre_roll.clear()
            self._silence_run = 0
            self._frames_since_partial = 0
            self._voiced_run = 0
        return []

    def _push_in_phrase(self, frame: npt.NDArray[np.float32], probability: float) -> list[Segment]:
        self._phrase.append(frame)
        self._frames_since_partial += 1
        if probability < self.config.end_threshold:
            self._silence_run += 1
        else:
            self._silence_run = 0

        if self._silence_run * FRAME_SECONDS >= self.config.end_silence_s:
            return self._close_phrase(trailing_silence_frames=self._silence_run)
        if len(self._phrase) * FRAME_SECONDS >= self.config.max_phrase_s:
            return self._close_phrase(trailing_silence_frames=0)
        partial_every = self.config.partial_every_s
        if partial_every > 0 and self._frames_since_partial * FRAME_SECONDS >= partial_every:
            self._frames_since_partial = 0
            return [self._segment(SegmentKind.PARTIAL, len(self._phrase))]
        return []

    def _close_phrase(self, trailing_silence_frames: int) -> list[Segment]:
        # Keep a little of the trailing silence; Whisper likes a clean ending.
        keep = len(self._phrase) - max(0, trailing_silence_frames - 3)
        voiced_frames = len(self._phrase) - trailing_silence_frames
        self._in_phrase = False
        self._silence_run = 0
        if voiced_frames * FRAME_SECONDS < self.config.min_phrase_s:
            self._phrase = []
            return []
        segment = self._segment(SegmentKind.FINAL, keep)
        self._phrase = []
        return [segment]

    def _segment(self, kind: SegmentKind, frame_count: int) -> Segment:
        audio = np.concatenate(self._phrase[:frame_count]).astype(np.float32, copy=False)
        start = self._phrase_start_frame * FRAME_SECONDS
        return Segment(kind, audio, start, start + frame_count * FRAME_SECONDS)
