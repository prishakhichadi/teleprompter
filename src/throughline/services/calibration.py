"""Onboarding calibration: read a short passage, tune the match threshold.

People with strong accents, quiet voices or laptop microphones get noisier
transcripts, so their speech scores lower against the script even when they
say exactly the right thing. Reading a known passage for ~20 s measures that
and shifts the match threshold (between -0.15 and +0.08) so tracking feels the same.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import numpy as np

from throughline.domain.deck_builder import build_deck
from throughline.domain.model import Slide

if TYPE_CHECKING:
    from collections.abc import Sequence

    import numpy.typing as npt

    from throughline.domain.model import Deck

CALIBRATION_SECONDS: Final = 20.0
PASSAGE: Final = (
    "Every good talk has a thread that holds it together.",
    "I start with the problem, because people remember problems.",
    "Then I show what we tried, what worked, and what surprised us.",
    "Finally, I ask the audience to do one small thing this week.",
)
TARGET_SIMILARITY: Final = 0.62
"""Typical best-match score for a clean read of the passage with the default model."""
OFFSET_GAIN: Final = 0.6
MIN_OFFSET: Final = -0.15
MAX_OFFSET: Final = 0.08
QUIET_SPEECH_DBFS: Final = -42.0
LOW_SNR_DB: Final = 12.0


@dataclass(frozen=True, slots=True)
class CalibrationResult:
    offset: float
    similarity: float
    speech_dbfs: float
    noise_dbfs: float
    sentences_heard: int

    @property
    def snr_db(self) -> float:
        return self.speech_dbfs - self.noise_dbfs

    def advice(self) -> str:
        if self.sentences_heard == 0:
            return "We didn't catch any speech. Check the microphone and try again."
        if self.speech_dbfs < QUIET_SPEECH_DBFS:
            return "Your voice came through quietly. Move a little closer to the microphone."
        if self.snr_db < LOW_SNR_DB:
            return "There's a lot of background noise. A headset microphone will help."
        return "Sounds great. Throughline is tuned to your voice."


def passage_deck() -> Deck:
    # No slide title: the reader never says one, and it would skew the measurement.
    return build_deck([Slide(0, "", (), " ".join(PASSAGE))], title="Calibration")


def level_dbfs(samples: npt.NDArray[np.float32]) -> float:
    if samples.size == 0:
        return -120.0
    rms = float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))
    return 20 * math.log10(max(rms, 1e-6))


def frame_levels(audio: npt.NDArray[np.float32], frame: int = 1600) -> list[float]:
    """dBFS of consecutive ~100 ms frames."""
    return [level_dbfs(audio[i : i + frame]) for i in range(0, len(audio) - frame + 1, frame)]


def offset_for(similarity: float) -> float:
    """Lower similarity than a clean read → lower (more forgiving) threshold."""
    raw = (similarity - TARGET_SIMILARITY) * OFFSET_GAIN
    return round(min(MAX_OFFSET, max(MIN_OFFSET, raw)), 3)


def calibrate(
    audio: npt.NDArray[np.float32],
    best_scores: Sequence[float],
) -> CalibrationResult:
    """Combine the recording's levels with how well each passage sentence matched.

    ``best_scores`` holds, per passage sentence, the best similarity any
    transcribed phrase reached (0 when it wasn't heard).
    """
    levels = sorted(frame_levels(audio)) or [-120.0]
    noise = levels[len(levels) // 10]
    speech = levels[min(len(levels) - 1, (len(levels) * 9) // 10)]
    heard = [score for score in best_scores if score > 0.3]
    similarity = float(np.mean(heard)) if heard else 0.0
    offset = offset_for(similarity) if heard else 0.0
    return CalibrationResult(offset, similarity, speech, noise, len(heard))
