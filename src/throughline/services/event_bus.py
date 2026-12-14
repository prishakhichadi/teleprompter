"""A tiny thread-safe publish/subscribe hub for engine events."""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

    from throughline.domain.events import Event

logger = logging.getLogger(__name__)


class EventBus:
    """Delivers each event to every subscriber on the publishing thread.

    Subscribers must be quick and must not block; the UI subscribes through a
    bridge that re-posts events onto its own thread. A failing subscriber is
    logged and isolated so it cannot break the engine or other subscribers.
    """

    def __init__(self) -> None:
        self._subscribers: list[Callable[[Event], None]] = []
        self._lock = threading.Lock()

    def subscribe(self, callback: Callable[[Event], None]) -> Callable[[], None]:
        """Register ``callback``; returns a function that unsubscribes it."""
        with self._lock:
            self._subscribers.append(callback)

        def unsubscribe() -> None:
            with self._lock:
                if callback in self._subscribers:
                    self._subscribers.remove(callback)

        return unsubscribe

    def publish(self, event: Event) -> None:
        with self._lock:
            subscribers = tuple(self._subscribers)
        for callback in subscribers:
            try:
                callback(event)
            except Exception:  # isolate faulty subscribers; never crash the engine
                logger.exception("Event subscriber failed on %s", type(event).__name__)
