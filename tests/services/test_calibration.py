import numpy as np
import pytest

from throughline.services.calibration import (
    MAX_OFFSET,
    MIN_OFFSET,
    PASSAGE,
    TARGET_SIMILARITY,
    calibrate,
    level_dbfs,
    offset_for,
    passage_deck,
)


def test_passage_deck_has_one_point_per_sentence() -> None:
    assert len(passage_deck().points) == len(PASSAGE)


def test_offset_is_zero_at_target_and_clamped() -> None:
    assert offset_for(TARGET_SIMILARITY) == 0.0
    assert offset_for(0.0) == MIN_OFFSET
    assert offset_for(1.0) == MAX_OFFSET
    assert offset_for(0.5) < 0


def test_level_dbfs_of_full_scale_sine_is_about_minus_three() -> None:
    t = np.arange(16000, dtype=np.float32) / 16000
    assert level_dbfs(np.sin(2 * np.pi * 440 * t).astype(np.float32)) == pytest.approx(-3, abs=0.1)
    assert level_dbfs(np.zeros(0, dtype=np.float32)) == -120.0


def _recording(speech_amplitude: float, noise_amplitude: float) -> np.ndarray:
    rng = np.random.default_rng(0)
    noise = rng.normal(0, noise_amplitude, 16000 * 20).astype(np.float32)
    noise[16000 * 2 : 16000 * 18] += rng.normal(0, speech_amplitude, 16000 * 16).astype(np.float32)
    return noise


def test_clean_read_gets_positive_advice() -> None:
    result = calibrate(_recording(0.1, 0.001), [0.7, 0.6, 0.65, 0.55])
    assert result.sentences_heard == 4
    assert result.snr_db > 30
    assert "tuned" in result.advice()


def test_noisy_and_quiet_recordings_get_specific_advice() -> None:
    assert "noise" in calibrate(_recording(0.05, 0.03), [0.6]).advice()
    assert "closer" in calibrate(_recording(0.003, 0.0001), [0.6]).advice()


def test_nothing_heard_keeps_threshold() -> None:
    result = calibrate(_recording(0.1, 0.001), [0.0, 0.1])
    assert result.offset == 0.0
    assert "didn't catch" in result.advice()
