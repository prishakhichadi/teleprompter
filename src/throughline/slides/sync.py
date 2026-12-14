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
from typing import TYPE_CHECKING, Any, Final, NamedTuple, Protocol

from throughline.domain.events import SlideChangeSource
from throughline.services.macos_keys import prepare_keyboard_listeners
from throughline.system import current_platform

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)

POLL_INTERVAL_S: Final = 0.4
PRESENTATION_APPS: Final = ("keynote", "powerpoint", "powerpnt", "impress", "soffice", "preview")

# Each script asks only an app that is already running (``is running`` sends no
# Apple Event, so it needs no permission and never launches the app), and only
# about a slideshow that is playing.
_MAC_APPS: Final = {
    "Keynote": (
        "com.apple.iWork.Keynote",
        "if playing then return slide number of current slide of front document",
    ),
    "PowerPoint": (
        "com.microsoft.Powerpoint",
        "if (count of slide show windows) > 0 then "
        "return slide index of slide of slide show view of slide show window 1",
    ),
}
_NOT_AUTHORIZED: Final = "(-1743)"
"""osascript's error when the user turned down Automation access to the app."""


def _slide_script(bundle_id: str, query: str) -> str:
    return (
        f'if application id "{bundle_id}" is running then\n'
        f'tell application id "{bundle_id}"\n{query}\nend tell\n'
        "end if\n"
        'return ""'
    )


_FRONTMOST_SCRIPT: Final = (
    'tell application "System Events" to get name of first application process '
    "whose frontmost is true"
)


class SlidePositionProbe(Protocol):
    def current_slide(self) -> int | None:
        """0-based slide index of a running slideshow, or ``None``."""
        ...


class AppleScriptProbe:
    """Reads Keynote's or PowerPoint's current slide on macOS.

    An app that isn't installed makes its script fail to compile, so it is
    dropped after the first try rather than retried every poll. An app the user
    won't let Throughline control is dropped too and listed in ``denied``.
    """

    def __init__(self, run: Callable[[str], ScriptResult] | None = None) -> None:
        self._run = run or _run_osascript
        self._scripts = {app: _slide_script(*spec) for app, spec in _MAC_APPS.items()}
        self.denied: list[str] = []

    def current_slide(self) -> int | None:
        for app, script in list(self._scripts.items()):
            result = self._run(script)
            if result.ok:
                if result.output.isdigit():
                    return int(result.output) - 1
                continue
            if _NOT_AUTHORIZED in result.error:
                logger.warning("Not allowed to read the slide number from %s", app)
                self.denied.append(app)
                del self._scripts[app]
            elif "syntax error" in result.error:
                logger.info("%s isn't installed; not syncing with it", app)
                del self._scripts[app]
        return None


class PowerPointComProbe:
    """Reads PowerPoint's slideshow position via COM on Windows.

    Runs on the slide-sync polling thread, so it sets up COM there itself:
    that thread didn't import comtypes and isn't initialised otherwise. It uses
    late-bound (dynamic) dispatch because a frozen app can't write the wrapper
    modules comtypes would otherwise generate, and drops its connection on any
    COM error so a PowerPoint that quit and restarted is found again.
    """

    def __init__(self) -> None:
        self._app: Any = None
        self._com_ready = False

    def current_slide(self) -> int | None:
        try:
            import comtypes
            import comtypes.client
        except ImportError:
            return None
        if not self._com_ready:
            self._com_ready = True
            try:
                comtypes.CoInitialize()  # type: ignore[no-untyped-call,unused-ignore]
            except OSError:  # already set up differently on this thread: usable as is
                logger.debug("COM was already initialised on this thread", exc_info=True)
        try:
            if self._app is None:
                self._app = comtypes.client.GetActiveObject("PowerPoint.Application", dynamic=True)
            windows = self._app.SlideShowWindows
            if windows.Count == 0:
                return None
            return int(windows.Item(1).View.CurrentShowPosition) - 1
        # COMError lives in _ctypes on Windows; comtypes re-exports it without declaring it.
        except (OSError, AttributeError, comtypes.COMError):  # type: ignore[attr-defined,unused-ignore]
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


class ScriptResult(NamedTuple):
    ok: bool
    output: str = ""
    error: str = ""


def _run_osascript(script: str) -> ScriptResult:
    try:
        result = subprocess.run(
            ["osascript", "-e", script], capture_output=True, text=True, timeout=1.5, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return ScriptResult(ok=False, error=str(exc))
    if result.returncode != 0:
        logger.debug("osascript failed: %s", result.stderr.strip())
        return ScriptResult(ok=False, error=result.stderr.strip())
    return ScriptResult(ok=True, output=result.stdout.strip())


def _osascript(script: str) -> str | None:
    result = _run_osascript(script)
    return result.output if result.ok else None


def _windows_foreground_process() -> str:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32  # type: ignore[attr-defined,unused-ignore]
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined,unused-ignore]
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


def automation_denied_text(app: str) -> str:
    """What to tell someone who turned down letting Throughline read ``app``."""
    return (
        f"Throughline can't follow your {app} slideshow: it isn't allowed to. In System "
        "Settings, open Privacy & Security, then Automation, and under Throughline turn on "
        f"{app}. Until then, change slides here or with the hotkeys."
    )


def is_presentation_app(name: str) -> bool:
    return any(app in name for app in PRESENTATION_APPS)


class SlideSync:
    """Polls a probe and follows navigation keys; reports changes to ``on_slide``.

    Key following is deliberately conservative: only arrow and page keys
    (what clickers send), never while a modifier is held (so our own
    ``ctrl+alt+→`` hotkey isn't counted twice), and only while a presentation
    app is frontmost. The frontmost app is looked up on the polling thread,
    because keyboard callbacks must return quickly or macOS disables them.
    """

    def __init__(
        self,
        on_slide: Callable[[int, SlideChangeSource], None],
        on_step: Callable[[int], None],
        *,
        probe: SlidePositionProbe | None = None,
        follow_keys: bool = True,
        frontmost: Callable[[], str] = frontmost_app_name,
        on_denied: Callable[[str], None] | None = None,
    ) -> None:
        self._on_slide = on_slide
        self._on_step = on_step
        self._probe = probe
        self._follow_keys = follow_keys
        self._frontmost = frontmost
        self._on_denied = on_denied
        self._reported_denied = 0
        self._front_app = ""
        self._stop = threading.Event()
        self._last: int | None = None
        self._probe_active = False
        self._modifiers: set[str] = set()
        self._thread: threading.Thread | None = None
        self._listener: Any = None
        self._poll_failed = False

    @property
    def probe_active(self) -> bool:
        """True while a presentation app is answering with its slide number."""
        return self._probe_active

    def start(self) -> None:
        if self._probe is not None or self._follow_keys:
            self._thread = threading.Thread(target=self._poll, name="slide-probe", daemon=True)
            self._thread.start()
        if self._follow_keys:
            self._start_key_listener()

    def stop(self) -> None:
        """Signal the threads to end; never blocks the caller (the UI thread)."""
        self._stop.set()
        if self._listener is not None:
            self._listener.stop()
            self._listener = None

    def poll_once(self) -> None:
        if self._follow_keys:
            self._front_app = self._frontmost()
        if self._probe is None:
            return
        index = self._probe.current_slide()
        denied: list[str] = getattr(self._probe, "denied", [])
        for app in denied[self._reported_denied :]:
            if self._on_denied is not None:
                self._on_denied(app)
        self._reported_denied = len(denied)
        self._probe_active = index is not None
        if index is not None and index != self._last:
            self._last = index
            self._on_slide(index, SlideChangeSource.PRESENTATION_APP)

    def _poll(self) -> None:
        self._poll_safely()
        while not self._stop.wait(POLL_INTERVAL_S):
            self._poll_safely()

    def _poll_safely(self) -> None:
        # One bad answer from an app must not end slide sync for the whole talk.
        try:
            self.poll_once()
        except Exception:
            if self._poll_failed:  # every 0.4 s: log the first in full, not all of them
                logger.debug("Slide sync poll failed again", exc_info=True)
            else:
                logger.exception("Slide sync poll failed; trying again")
            self._poll_failed = True

    def handle_key(self, key_name: str) -> None:
        """React to a navigation key pressed in the presentation app."""
        if key_name in _MODIFIERS:
            self._modifiers.add(key_name)
            return
        if self._probe_active or self._modifiers:
            return  # the app reports itself, or this is a shortcut, not navigation
        step = _KEY_STEPS.get(key_name)
        if step is None or not is_presentation_app(self._front_app):
            return
        self._on_step(step)

    def handle_release(self, key_name: str) -> None:
        self._modifiers.discard(key_name)

    def _start_key_listener(self) -> None:
        try:
            from pynput import keyboard
        except ImportError:  # pragma: no cover - pynput is a hard dependency
            return
        if not prepare_keyboard_listeners():
            logger.warning("Key following unavailable on this system")
            return

        def name_of(key: Any) -> str:
            return str(getattr(key, "name", None) or getattr(key, "char", None) or "")

        try:
            self._listener = keyboard.Listener(
                on_press=lambda key: self.handle_key(name_of(key)),
                on_release=lambda key: self.handle_release(name_of(key)),
            )
            self._listener.start()
        except Exception:
            logger.warning("Key following unavailable on this system", exc_info=True)
            self._listener = None


_KEY_STEPS: Final = {
    "right": 1,
    "down": 1,
    "page_down": 1,
    "left": -1,
    "up": -1,
    "page_up": -1,
}
"""Arrow and page keys only: space, enter and letters are also typing keys."""
_MODIFIERS: Final = frozenset(
    {
        "ctrl",
        "ctrl_l",
        "ctrl_r",
        "alt",
        "alt_l",
        "alt_r",
        "alt_gr",
        "cmd",
        "cmd_l",
        "cmd_r",
        "shift",
        "shift_l",
        "shift_r",
    }
)
