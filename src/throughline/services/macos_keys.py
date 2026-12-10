"""Keep pynput's macOS keyboard listener off a main-thread-only system API.

pynput's listener thread reads the keyboard layout through Text Input Sources
(``TSMGetInputSourceProperty``). Recent macOS asserts that this runs on the main
queue and kills the process with SIGTRAP when it doesn't, so any session that
started global hotkeys or followed presentation keys crashed. Reading the layout
here, on the main thread, and handing the listener that result avoids the call.
"""

from __future__ import annotations

import contextlib
import importlib
import logging
import sys
import threading
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterator

logger = logging.getLogger(__name__)


def prepare_keyboard_listeners() -> bool:
    """Call on the main thread right before starting pynput keyboard listeners.

    Returns False when it's unsafe to start one: then the listener would make
    the very call that crashes. Elsewhere than macOS there's nothing to do.
    """
    if sys.platform != "darwin":
        return True
    if threading.current_thread() is not threading.main_thread():
        logger.error("Keyboard listeners must be prepared on the main thread")
        return False
    try:
        util = importlib.import_module("pynput._util.darwin")
        keyboard: Any = importlib.import_module("pynput.keyboard._darwin")
    except Exception:
        logger.warning("Couldn't load pynput's macOS backend", exc_info=True)
        return False
    if not hasattr(keyboard, "keycode_context"):
        # A pynput that no longer looks the layout up this way: trust it.
        return True
    try:
        with util.keycode_context() as context:
            layout: Any = context
    except Exception:
        logger.warning("Couldn't read the keyboard layout", exc_info=True)
        return False

    @contextlib.contextmanager
    def cached_layout() -> Iterator[Any]:
        yield layout

    # Re-read on every call, so a layout switched between sessions is picked up.
    keyboard.keycode_context = cached_layout
    return True
