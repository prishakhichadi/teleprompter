"""Microphone capture into fixed-size 16 kHz frames.

The PortAudio callback runs on a real-time thread, so it only copies the
block into a bounded queue; resampling and framing happen on the consumer
thread. If the consumer falls behind, the oldest audio is dropped (and
logged) rather than blocking the audio thread or growing memory.
"""

from __future__ import annotations

import contextlib
import logging
import queue
import threading
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final, Protocol

import numpy as np

from throughline.errors import AudioDeviceError
from throughline.stt.endpointing import FRAME_SAMPLES, SAMPLE_RATE

if TYPE_CHECKING:
    import numpy.typing as npt

logger = logging.getLogger(__name__)

QUEUE_SECONDS: Final = 10.0
BLOCK_SECONDS: Final = 0.032


@dataclass(frozen=True, slots=True)
class InputDevice:
    index: int
    name: str
    default: bool


class AudioSource(Protocol):
    def start(self) -> None: ...

    def stop(self) -> None: ...

    def read_frame(self, timeout: float) -> npt.NDArray[np.float32] | None:
        """Next ``FRAME_SAMPLES`` frame at 16 kHz, or ``None`` on timeout/stop."""
        ...

    @property
    def exhausted(self) -> bool:
        """True when a finite source has no more audio (never for a microphone)."""
        ...


def _sounddevice() -> Any:
    """Import sounddevice, which starts PortAudio on import.

    With no audio server (a headless machine, a broken PulseAudio) that start
    fails with ``PortAudioError`` or ``OSError`` before any of our code runs;
    report it as the usual microphone problem instead of crashing.
    """
    try:
        import sounddevice as sd
    except Exception as exc:
        raise _device_error() from exc
    return sd


def list_input_devices() -> list[InputDevice]:
    sd = _sounddevice()
    try:
        devices = sd.query_devices()
        default_input = sd.default.device[0]
    except sd.PortAudioError as exc:
        raise AudioDeviceError(
            "Couldn't list microphones.", fix="Check that a microphone is connected."
        ) from exc
    return [
        InputDevice(i, str(d["name"]), i == default_input)
        for i, d in enumerate(devices)
        if d["max_input_channels"] > 0
    ]


class Resampler:
    """Streaming linear resampler with a short low-pass, good enough for speech.

    Only used when the device refuses to open at 16 kHz.
    """

    def __init__(self, source_rate: int, target_rate: int = SAMPLE_RATE) -> None:
        self._ratio = source_rate / target_rate
        self._position = 0.0
        self._carry: npt.NDArray[np.float32] = np.zeros(0, dtype=np.float32)
        taps = max(1, round(self._ratio))
        self._kernel = np.ones(taps, dtype=np.float32) / taps

    def process(self, block: npt.NDArray[np.float32]) -> npt.NDArray[np.float32]:
        if self._ratio == 1.0:
            return block
        data = np.concatenate([self._carry, block])
        smoothed = np.convolve(data, self._kernel, mode="same").astype(np.float32)
        positions = np.arange(self._position, len(data) - 1, self._ratio)
        output: npt.NDArray[np.float32] = np.interp(
            positions, np.arange(len(data)), smoothed
        ).astype(np.float32)
        consumed = int(positions[-1]) + 1 if len(positions) else 0
        self._position = (positions[-1] + self._ratio - consumed) if len(positions) else 0.0
        self._carry = np.asarray(data[consumed:], dtype=np.float32)
        return output


class MicrophoneSource:
    """Captures mono audio from an input device as 16 kHz float32 frames."""

    def __init__(self, device: int | None = None) -> None:
        self._device = device
        self._blocks: queue.Queue[npt.NDArray[np.float32]] = queue.Queue(
            maxsize=int(QUEUE_SECONDS / BLOCK_SECONDS)
        )
        self._stream: Any = None
        self._resampler: Resampler | None = None
        self._pending: npt.NDArray[np.float32] = np.zeros(0, dtype=np.float32)
        self._stopped = threading.Event()
        self._dropped_blocks = 0

    def start(self) -> None:
        sd = _sounddevice()
        self._stopped.clear()
        try:
            try:
                self._stream = self._open(sd, SAMPLE_RATE)
                self._resampler = None
            except sd.PortAudioError:
                native = int(sd.query_devices(self._device, "input")["default_samplerate"])
                logger.info("Device refused 16 kHz; capturing at %d Hz and resampling", native)
                self._stream = self._open(sd, native)
                self._resampler = Resampler(native)
            self._stream.start()
        except (sd.PortAudioError, ValueError, OSError, KeyError, TypeError) as exc:
            # A busy device, a revoked permission or an unplugged mic all end
            # up here; the user needs one clear message either way.
            raise _device_error() from exc

    def _open(self, sd: Any, rate: int) -> Any:
        return sd.InputStream(
            samplerate=rate,
            device=self._device,
            channels=1,
            dtype="float32",
            blocksize=int(rate * BLOCK_SECONDS),
            callback=self._on_audio,
        )

    def _on_audio(self, data: Any, _frames: int, _time: Any, status: Any) -> None:
        if status:
            logger.debug("Audio status: %s", status)
        block = np.array(data[:, 0], dtype=np.float32)
        try:
            self._blocks.put_nowait(block)
        except queue.Full:
            # Keep the most recent audio: drop the oldest block.
            with contextlib.suppress(queue.Empty):
                self._blocks.get_nowait()
            self._blocks.put_nowait(block)
            self._dropped_blocks += 1
            if self._dropped_blocks % 50 == 1:
                logger.warning("Audio consumer is behind; dropped %d blocks", self._dropped_blocks)

    @property
    def exhausted(self) -> bool:
        return False

    def stop(self) -> None:
        self._stopped.set()
        stream, self._stream = self._stream, None
        if stream is not None:
            stream.stop()
            stream.close()

    def read_frame(self, timeout: float) -> npt.NDArray[np.float32] | None:
        while len(self._pending) < FRAME_SAMPLES:
            if self._stopped.is_set():
                return None
            try:
                block = self._blocks.get(timeout=timeout)
            except queue.Empty:
                return None
            if self._resampler is not None:
                block = self._resampler.process(block)
            self._pending = np.concatenate([self._pending, block])
        frame, self._pending = self._pending[:FRAME_SAMPLES], self._pending[FRAME_SAMPLES:]
        return frame


def _device_error() -> AudioDeviceError:
    return AudioDeviceError(
        "Throughline can't hear your microphone.",
        fix=(
            "Check that a microphone is connected and that Throughline is allowed to use it "
            "(macOS: System Settings → Privacy & Security → Microphone; "
            "Windows: Settings → Privacy → Microphone)."
        ),
    )


class ArraySource:
    """Plays a pre-recorded 16 kHz array as if it were a microphone.

    Used by the eval harness and integration tests. With ``realtime=True`` it
    paces frames at the true audio rate so latency measurements are honest.
    """

    def __init__(self, audio: npt.NDArray[np.float32], *, realtime: bool = False) -> None:
        self._audio = audio.astype(np.float32, copy=False)
        self._realtime = realtime
        self._cursor = 0
        self._stopped = threading.Event()
        self._clock_start = 0.0

    @property
    def exhausted(self) -> bool:
        return self._cursor >= len(self._audio)

    def start(self) -> None:
        import time

        self._stopped.clear()
        self._clock_start = time.monotonic()

    def stop(self) -> None:
        self._stopped.set()

    def read_frame(self, timeout: float) -> npt.NDArray[np.float32] | None:
        if self._stopped.is_set() or self.exhausted:
            return None
        if self._realtime:
            import time

            due = self._clock_start + (self._cursor + FRAME_SAMPLES) / SAMPLE_RATE
            delay = due - time.monotonic()
            if delay > 0 and self._stopped.wait(min(delay, timeout)):
                return None
        frame = self._audio[self._cursor : self._cursor + FRAME_SAMPLES]
        self._cursor += FRAME_SAMPLES
        if len(frame) < FRAME_SAMPLES:
            frame = np.pad(frame, (0, FRAME_SAMPLES - len(frame)))
        return frame
