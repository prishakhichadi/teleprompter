from __future__ import annotations

import time

import numpy as np

from throughline.audio.capture import ArraySource, Resampler
from throughline.stt.endpointing import FRAME_SAMPLES


def test_array_source_frames_and_pads() -> None:
    source = ArraySource(np.ones(FRAME_SAMPLES + 10, dtype=np.float32))
    source.start()
    first = source.read_frame(0.1)
    second = source.read_frame(0.1)
    assert first is not None
    assert second is not None
    assert second.shape == (FRAME_SAMPLES,)
    assert second[20] == 0.0
    assert source.exhausted
    assert source.read_frame(0.1) is None


def test_array_source_stop() -> None:
    source = ArraySource(np.ones(FRAME_SAMPLES * 4, dtype=np.float32))
    source.start()
    source.stop()
    assert source.read_frame(0.1) is None


def test_realtime_source_paces_frames() -> None:
    source = ArraySource(np.ones(FRAME_SAMPLES * 4, dtype=np.float32), realtime=True)
    source.start()
    started = time.monotonic()
    for _ in range(4):
        assert source.read_frame(1.0) is not None
    assert time.monotonic() - started >= 0.1


def test_resampler_halves_rate_and_preserves_tone() -> None:
    rate = 32_000
    t = np.arange(rate) / rate
    tone = np.sin(2 * np.pi * 440 * t).astype(np.float32)
    resampler = Resampler(rate)
    out = np.concatenate([resampler.process(block) for block in np.array_split(tone, 37)])
    assert abs(len(out) - 16_000) <= 2
    spectrum = np.abs(np.fft.rfft(out[:16_000]))
    assert abs(int(np.argmax(spectrum)) - 440) <= 2


def test_resampler_identity_at_native_rate() -> None:
    block = np.arange(10, dtype=np.float32)
    assert Resampler(16_000).process(block) is block


def test_audio_server_failure_on_import_is_a_device_error(monkeypatch) -> None:
    import builtins

    import pytest

    from throughline.audio.capture import MicrophoneSource, list_input_devices
    from throughline.errors import AudioDeviceError

    real_import = builtins.__import__

    def no_audio_server(name, *args, **kwargs):  # type: ignore[no-untyped-def]
        if name == "sounddevice":
            raise OSError("PulseAudio_Initialize: Can't connect to server")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_audio_server)
    with pytest.raises(AudioDeviceError):
        list_input_devices()
    with pytest.raises(AudioDeviceError):
        MicrophoneSource().start()
