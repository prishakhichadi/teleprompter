"""Silero voice-activity detection, streamed frame by frame.

We reuse the Silero v6 ONNX model that ships inside faster-whisper, so VAD
adds no download and no extra dependency. Unlike faster-whisper's batch
helper, this keeps the recurrent state between frames, which is what makes
per-frame streaming decisions reliable.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

import numpy as np

from throughline.errors import ModelUnavailableError
from throughline.stt.endpointing import FRAME_SAMPLES

if TYPE_CHECKING:
    import numpy.typing as npt

_CONTEXT_SAMPLES = 64
_STATE_SHAPE = (1, 1, 128)
_MODEL_FILE = "silero_vad_v6.onnx"


class VoiceActivityDetector(Protocol):
    def probability(self, frame: npt.NDArray[np.float32]) -> float:
        """Speech probability for one frame of ``FRAME_SAMPLES`` samples at 16 kHz."""
        ...

    def reset(self) -> None:
        """Forget recurrent state, e.g. after a pause in listening."""
        ...


class SileroVad:
    """Stateful Silero VAD. Not thread-safe: owned by the audio worker."""

    def __init__(self) -> None:
        self._session: Any = None
        self._lock = threading.Lock()
        self._h = np.zeros(_STATE_SHAPE, dtype=np.float32)
        self._c = np.zeros(_STATE_SHAPE, dtype=np.float32)
        self._context: npt.NDArray[np.float32] = np.zeros(_CONTEXT_SAMPLES, dtype=np.float32)

    def load(self) -> None:
        with self._lock:
            if self._session is not None:
                return
            try:
                import onnxruntime
                from faster_whisper.utils import get_assets_path

                options = onnxruntime.SessionOptions()
                options.inter_op_num_threads = 1
                options.intra_op_num_threads = 1
                options.log_severity_level = 4
                self._session = onnxruntime.InferenceSession(
                    str(Path(get_assets_path()) / _MODEL_FILE),
                    providers=["CPUExecutionProvider"],
                    sess_options=options,
                )
            except (ImportError, OSError, RuntimeError) as exc:
                raise ModelUnavailableError(
                    "The voice detector couldn't start.",
                    fix="Reinstall Throughline; the voice model ships with the app.",
                ) from exc

    def reset(self) -> None:
        self._h.fill(0.0)
        self._c.fill(0.0)
        self._context.fill(0.0)

    def probability(self, frame: npt.NDArray[np.float32]) -> float:
        if frame.shape != (FRAME_SAMPLES,):
            raise ValueError(f"VAD expects {FRAME_SAMPLES} samples, got {frame.shape}")
        self.load()
        window = np.concatenate([self._context, frame])[np.newaxis, :]
        output, self._h, self._c = self._session.run(
            None, {"input": window, "h": self._h, "c": self._c}
        )
        self._context = frame[-_CONTEXT_SAMPLES:].copy()
        return float(np.asarray(output).reshape(-1)[0])
