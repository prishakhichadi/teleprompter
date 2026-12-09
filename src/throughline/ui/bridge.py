"""Deliver engine events to the Qt UI thread."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Qt, Signal

if TYPE_CHECKING:
    from collections.abc import Callable

    from throughline.domain.events import Event
    from throughline.services.event_bus import EventBus


class EventBridge(QObject):
    """Re-emits bus events as a Qt signal.

    The bus calls ``_forward`` on whichever worker thread published the event;
    emitting a signal from there with a queued connection makes Qt run the
    slots on the thread that owns this object (the UI thread). Workers never
    touch widgets and never wait for the UI.
    """

    received = Signal(object)

    def __init__(self, bus: EventBus, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._unsubscribe: Callable[[], None] = bus.subscribe(self._forward)

    def connect_to(self, slot: Callable[[Event], None]) -> None:
        self.received.connect(slot, Qt.ConnectionType.QueuedConnection)

    def _forward(self, event: Event) -> None:
        self.received.emit(event)

    def close(self) -> None:
        self._unsubscribe()
