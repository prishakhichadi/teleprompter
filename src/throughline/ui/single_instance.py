"""One running copy per data folder: a second launch brings the first forward.

A Mac app bundle gets this from the OS, but on Windows and Linux every
double-click on a shortcut starts a new process, and two copies would both
open the microphone and load the models. The first copy listens on a local
socket; a later one connects, asks it to come forward, and exits.
"""

from __future__ import annotations

import hashlib
import logging
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from throughline.branding import APP_ID
from throughline.system import current_platform

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger(__name__)

_ACTIVATE: Final = b"activate\n"
_ACK: Final = b"ok\n"
_WAIT_MS: Final = 500


def instance_key(data_dir: Path) -> str:
    """Socket name for one data folder, so separate profiles can run side by side."""
    digest = hashlib.sha256(str(data_dir.resolve()).encode()).hexdigest()[:12]
    return f"{APP_ID}-{digest}"


class SingleInstance(QObject):
    """Claims the instance key, or hands over to the copy that already holds it."""

    activated = Signal()
    """Another launch asked this copy to come forward."""

    def __init__(self, key: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._key = key
        self._server: QLocalServer | None = None

    def claim(self) -> bool:
        """True if this is the first copy. Otherwise wakes the first one and returns False."""
        if self._signal_running_copy():
            return False
        # A copy that crashed can leave its socket file behind on macOS and Linux.
        QLocalServer.removeServer(self._key)
        server = QLocalServer(self)
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if not server.listen(self._key):
            # Never refuse to start over this: at worst two copies run.
            logger.warning("Could not claim single instance: %s", server.errorString())
            return True
        server.newConnection.connect(self._accept)
        self._server = server
        return True

    def release(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None

    def _signal_running_copy(self) -> bool:
        socket = QLocalSocket()
        socket.connectToServer(self._key)
        if not socket.waitForConnected(_WAIT_MS):
            return False
        _allow_running_copy_to_take_focus()
        socket.write(_ACTIVATE)
        socket.flush()
        socket.waitForBytesWritten(_WAIT_MS)
        # Hang up only once the first copy has read the request: on Windows a
        # named pipe closed straight after writing can lose what it carried.
        socket.waitForReadyRead(2 * _WAIT_MS)
        socket.disconnectFromServer()
        return True

    def _accept(self) -> None:
        server = self._server
        if server is None:
            return
        while (socket := server.nextPendingConnection()) is not None:
            # Left to the server, its parent: deleteLater here crashed on teardown, and
            # there's one small socket per relaunch at most.
            socket.readyRead.connect(lambda s=socket: self._read(s))
            if socket.bytesAvailable():
                self._read(socket)

    def _read(self, socket: QLocalSocket) -> None:
        if bytes(socket.readAll().data()).startswith(_ACTIVATE.strip()):
            socket.write(_ACK)
            socket.flush()
            self.activated.emit()


def _allow_running_copy_to_take_focus() -> None:
    """Windows only lets the app the user just launched take the foreground: pass it on."""
    if current_platform() != "win32":
        return
    try:
        import ctypes

        asfw_any = -1
        ctypes.windll.user32.AllowSetForegroundWindow(asfw_any)  # type: ignore[attr-defined,unused-ignore]
    except (OSError, AttributeError):
        logger.debug("AllowSetForegroundWindow failed", exc_info=True)
