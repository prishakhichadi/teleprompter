"""Stand-in for PyAV in the packaged app.

faster-whisper imports PyAV at load time but only uses it to decode audio files.
Throughline hands it raw microphone samples, so the real PyAV (and the ~47 MB of
FFmpeg video codecs it ships) is left out of the build and this module takes its
place. Anything that does reach for it gets a clear error instead of a crash.

The error is an AttributeError, as for any missing attribute: tools that inspect
modules (PySide does, on import) probe names like ``__wrapped__`` and expect it.
"""

from __future__ import annotations


def __getattr__(name: str) -> object:
    raise AttributeError(
        f"av.{name} isn't available: this build of Throughline only transcribes "
        "raw microphone audio, not audio files."
    )
