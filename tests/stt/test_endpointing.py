from __future__ import annotations

import numpy as np

from throughline.stt.endpointing import (
    FRAME_SAMPLES,
    FRAME_SECONDS,
    Endpointer,
    EndpointerConfig,
    SegmentKind,
)


def _frame(value: float = 0.1) -> np.ndarray:
    return np.full(FRAME_SAMPLES, value, dtype=np.float32)


def _run(endpointer: Endpointer, probabilities: list[float]) -> list:  # type: ignore[type-arg]
    segments = []
    for p in probabilities:
        segments += endpointer.push(_frame(p), p)
    return segments


def _frames(seconds: float) -> int:
    return round(seconds / FRAME_SECONDS)


def test_phrase_closes_after_trailing_silence() -> None:
    config = EndpointerConfig(partial_every_s=0)
    endpointer = Endpointer(config)
    silence = [0.0] * _frames(0.5)
    speech = [0.9] * _frames(1.0)
    segments = _run(endpointer, silence + speech + [0.0] * _frames(config.end_silence_s + 0.1))
    assert len(segments) == 1
    final = segments[0]
    assert final.kind is SegmentKind.FINAL
    # Pre-roll keeps ~0.25 s before onset; most trailing silence is trimmed.
    assert 1.0 <= len(final.audio) / 16000 <= 1.5
    assert final.start < 0.5


def test_brief_noise_is_ignored() -> None:
    endpointer = Endpointer(EndpointerConfig(partial_every_s=0))
    segments = _run(endpointer, [0.9] + [0.0] * 30 + [0.9, 0.9] + [0.0] * 30)
    assert segments == []


def test_long_speech_is_cut_and_partials_emitted() -> None:
    config = EndpointerConfig(max_phrase_s=2.0, partial_every_s=0.5)
    endpointer = Endpointer(config)
    segments = _run(endpointer, [0.9] * _frames(2.5))
    kinds = [s.kind for s in segments]
    assert SegmentKind.PARTIAL in kinds
    assert kinds.count(SegmentKind.FINAL) == 1


def test_flush_closes_open_phrase() -> None:
    endpointer = Endpointer(EndpointerConfig(partial_every_s=0))
    _run(endpointer, [0.9] * _frames(1.0))
    assert endpointer.in_phrase
    flushed = endpointer.flush()
    assert len(flushed) == 1
    assert not endpointer.in_phrase
    assert endpointer.flush() == []


def test_hysteresis_keeps_phrase_open_during_short_dips() -> None:
    endpointer = Endpointer(EndpointerConfig(partial_every_s=0))
    dip = [0.9] * 20 + [0.2] * 5 + [0.9] * 20
    assert _run(endpointer, dip) == []
    assert endpointer.in_phrase
