"""Follow the real slideshow: ask PowerPoint/Keynote, or watch navigation keys.

Two strategies, used together:

1. **Presentation app probes** read the slide number straight from the app
   (AppleScript on macOS, COM on Windows). Accurate, no permissions beyond
   macOS "Automation", but only for PowerPoint and Keynote.
2. **Key following** listens for the keys presenters use to advance
   (→ ↓ Space PageDown, clickers send these too) while a presentation app is
   frontmost. Works with any app, needs macOS Accessibility permission.

Probes win when they answer; key following fills the gaps. Both report to a
callback with ``(slide_index, source)``; the engine owns the slide state.
"""

from __future__ import annotations

import logging
import subprocess
import threading
from typing import TYPE_CHECKING, Any, Final, Protocol

from throughline.domain.events import SlideChangeSource
from throughline.system import current_platform

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)

POLL_INTERVAL_S: Final = 0.4
PRESENTATION_APPS: Final = ("keynote", "powerpoint", "powerpnt", "impress", "soffice", "preview")

_MAC_SCRIPTS: Final = {
    "Keynote": (
        'tell application "System Events" to set running to (exists process "Keynote")\n'
        'if running then tell application "Keynote" to if playing then '
        "return slide number of current slide of front document\n"
        'return ""'
    ),
    "PowerPoint": (
        'tell application "System Events" to set running to '
        '(exists process "Microsoft PowerPoint")\n'
        'if running then tell application "Microsoft PowerPoint" to '
        "if (count of slide show windows) > 0 then "
        "return slide index of slide of slide show view of slide show window 1\n"
        'return ""'
    ),
}
_FRONTMOST_SCRIPT: Final = (
    'tell application "System Events" to get name of first application process '
    "whose frontmost is true"
)


class SlidePositionProbe(Protocol):
    def current_slide(self) -> int | None:
        """0-based slide index of a running slideshow, or ``None``."""
        ...


class AppleScriptProbe:
    """Reads Keynote's or PowerPoint's current slide on macOS."""

    def current_slide(self) -> int | None:
        for script in _MAC_SCRIPTS.values():
            number = _osascript(script)
            if number and number.isdigit():
                return int(number) - 1
        return None


class PowerPointComProbe:
    """Reads PowerPoint's slideshow position via COM on Windows.

    Not verified on Windows in this environment; see HANDOFF.md.
    """

    def __init__(self) -> None:
        self._app: Any = None

    def current_slide(self) -> int | None:
        try:
            import comtypes.client

            if self._app is None:
                self._app = comtypes.client.GetActiveObject("PowerPoint.Application")
            windows = self._app.SlideShowWindows
            if windows.Count == 0:
                return None
            return int(windows(1).View.CurrentShowPosition) - 1
        except (ImportError, OSError, AttributeError):
            self._app = None
            return None


def default_probe() -> SlidePositionProbe | None:
    if current_platform() == "darwin":
        return AppleScriptProbe()
    if current_platform() == "win32":
        return PowerPointComProbe()
    return None


def frontmost_app_name() -> str:
    """Lower-cased name of the focused application ('' when unknown)."""
    if current_platform() == "darwin":
        return (_osascript(_FRONTMOST_SCRIPT) or "").lower()
    if current_platform() == "win32":
        return _windows_foreground_process().lower()
    return ""


def _osascript(script: str) -> str | None:
    try:
        result = subprocess.run(
            ["osascript", "-e", script], capture_output=True, text=True, timeout=1.5, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        logger.debug("osascript failed: %s", result.stderr.strip())
        return None
    return result.stdout.strip()


def _windows_foreground_process() -> str:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
    process_query_limited_information = 0x1000
    handle = kernel32.OpenProcess(process_query_limited_information, False, pid.value)
    if not handle:
        return ""
    try:
        buffer = ctypes.create_unicode_buffer(260)
        size = wintypes.DWORD(len(buffer))
        if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return buffer.value.rsplit("\\", 1)[-1]
        return ""
    finally:
        kernel32.CloseHandle(handle)


def is_presentation_app(name: str) -> bool:
    return any(app in name for app in PRESENTATION_APPS)


class SlideSync:
    """Polls a probe and follows navigation keys; reports changes to ``on_slide``."""

    def __init__(
        self,
        on_slide: Callable[[int, SlideChangeSource], None],
        on_step: Callable[[int], None],
        *,
        probe: SlidePositionProbe | None = None,
        follow_keys: bool = True,
        frontmost: Callable[[], str] = frontmost_app_name,
    ) -> None:
        self._on_slide = on_slide
        self._on_step = on_step
        self._probe = probe
        self._follow_keys = follow_keys
        self._frontmost = frontmost
        self._stop = threading.Event()
        self._last: int | None = None
        self._probe_active = False
        self._thread: threading.Thread | None = None
        self._listener: Any = None

    @property
    def probe_active(self) -> bool:
        """True while a presentation app is answering with its slide number."""
        return self._probe_active

    def start(self) -> None:
        if self._probe is not None:
            self._thread = threading.Thread(target=self._poll, name="slide-probe", daemon=True)
            self._thread.start()
        if self._follow_keys:
            self._start_key_listener()

    def stop(self) -> None:
        self._stop.set()
        if self._listener is not None:
            self._listener.stop()
            self._listener = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)

    def poll_once(self) -> None:
        if self._probe is None:
            return
        index = self._probe.current_slide()
        self._probe_active = index is not None
        if index is not None and index != self._last:
            self._last = index
            self._on_slide(index, SlideChangeSource.PRESENTATION_APP)

    def _poll(self) -> None:
        while not self._stop.wait(POLL_INTERVAL_S):
            self.poll_once()

    def handle_key(self, key_name: str) -> None:
        """React to a navigation key pressed in the presentation app."""
        if self._probe_active:
            return  # the app itself will tell us; avoid double-counting
        step = _KEY_STEPS.get(key_name)
        if step is None or not is_presentation_app(self._frontmost()):
            return
        self._on_step(step)

    def _start_key_listener(self) -> None:
        try:
            from pynput import keyboard
        except ImportError:  # pragma: no cover - pynput is a hard dependency
            return

        def on_press(key: Any) -> None:
            name = getattr(key, "name", None) or getattr(key, "char", None) or ""
            self.handle_key(str(name))

        try:
            self._listener = keyboard.Listener(on_press=on_press)
            self._listener.start()
        except Exception:
            logger.warning("Key following unavailable on this system", exc_info=True)
            self._listener = None


_KEY_STEPS: Final = {
    "right": 1,
    "down": 1,
    "page_down": 1,
    "space": 1,
    "enter": 1,
    "n": 1,
    "left": -1,
    "up": -1,
    "page_up": -1,
    "backspace": -1,
    "p": -1,
}
