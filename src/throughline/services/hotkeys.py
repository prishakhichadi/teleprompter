"""Configurable global hotkeys (work while the slideshow has focus)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from throughline.services.macos_keys import (
    ACCESS_NEEDED,
    keyboard_access_allowed,
    prepare_keyboard_listeners,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from throughline.settings.model import HotkeySettings

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class HotkeyActions:
    toggle_overlay: Callable[[], None]
    next_slide: Callable[[], None]
    previous_slide: Callable[[], None]
    pause_listening: Callable[[], None]
    skip_point: Callable[[], None]


def bindings(settings: HotkeySettings, actions: HotkeyActions) -> dict[str, Callable[[], None]]:
    """Map pynput combo strings to actions, ignoring blank or duplicate combos."""
    pairs = [
        (settings.toggle_overlay, actions.toggle_overlay),
        (settings.next_slide, actions.next_slide),
        (settings.previous_slide, actions.previous_slide),
        (settings.pause_listening, actions.pause_listening),
        (settings.skip_point, actions.skip_point),
    ]
    result: dict[str, Callable[[], None]] = {}
    for combo, action in pairs:
        combo = combo.strip().lower()  # noqa: PLW2901 - normalise in place
        if combo and combo not in result:
            result[combo] = action
    return result


class GlobalHotkeys:
    """Wraps ``pynput.keyboard.GlobalHotKeys``. Callbacks run on pynput's thread,
    so actions must only enqueue work (the engine and Qt bridge do)."""

    def __init__(self, settings: HotkeySettings, actions: HotkeyActions) -> None:
        self._bindings = bindings(settings, actions)
        self._listener: Any = None
        self.error: str = ""

    def start(self) -> bool:
        try:
            from pynput import keyboard
        except ImportError:
            # pynput loads its backend on import: no X server (headless Linux, some
            # Wayland sessions) fails here, which says nothing about the hotkeys.
            self.error = "Global hotkeys aren't available on this system."
            logger.warning(self.error, exc_info=True)
            return False
        if not keyboard_access_allowed():
            self.error = ACCESS_NEEDED
            logger.warning("Global hotkeys off: no keyboard access")
            return False
        if not prepare_keyboard_listeners():
            self.error = "Global hotkeys aren't available on this system."
            logger.warning(self.error)
            return False
        try:
            self._listener = keyboard.GlobalHotKeys(self._bindings)
            self._listener.start()
        except ValueError as exc:
            self.error = f"A hotkey in Settings isn't valid: {exc}"
            logger.warning(self.error)
            return False
        except Exception:
            self.error = "Global hotkeys aren't available on this system."
            logger.warning(self.error, exc_info=True)
            return False
        return True

    def stop(self) -> None:
        if self._listener is not None:
            self._listener.stop()
            self._listener = None
