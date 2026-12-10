"""Live audio feedback: a rolling microphone visualizer and a breathing status dot."""

from __future__ import annotations

import math
import time
from collections import deque
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

from throughline.ui.motion import reduced_motion
from throughline.ui.theme import current, manager
from throughline.ui.tokens import MOTION

if TYPE_CHECKING:
    from collections.abc import Mapping

    from PySide6.QtGui import QPaintEvent

QUIET_LEVEL: Final = 0.15
FRAME_MS: Final = 33


def rms_to_level(rms: float) -> float:
    """Map RMS to a perceptual 0..1 scale (-60 dB .. 0 dB)."""
    decibels = 20 * math.log10(max(rms, 1e-6))
    return min(1.0, max(0.0, (decibels + 60) / 60))


class MicVisualizer(QWidget):
    """Rounded bars that scroll left as you speak, like a calm waveform.

    The newest bar follows the input with a fast attack and slow release; older
    bars fade towards the left edge so the eye lands on "now".
    """

    def __init__(
        self,
        bars: int = 36,
        *,
        height: int = 48,
        color: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._history: deque[float] = deque([0.0] * bars, maxlen=bars)
        self._level = 0.0
        self._display = 0.0
        self._color = color
        self._active = True
        self.setFixedHeight(height)
        self.setMinimumWidth(bars * 5)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName("Microphone level")
        self._timer = QTimer(self)
        self._timer.setInterval(FRAME_MS)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        manager().changed.connect(self.update)

    def set_rms(self, rms: float) -> None:
        self._level = rms_to_level(rms)

    @property
    def level(self) -> float:
        return self._level

    def set_active(self, active: bool) -> None:
        """Inactive (paused) bars are drawn muted, so a paused mic never looks live."""
        self._active = active
        self.update()

    def is_active(self) -> bool:
        return self._active

    @property
    def display_level(self) -> float:
        return self._display

    def is_quiet(self) -> bool:
        return self._display < QUIET_LEVEL

    def history(self) -> list[float]:
        return list(self._history)

    def _tick(self) -> None:
        rate = 0.6 if self._level > self._display else 0.12
        self._display += (self._level - self._display) * rate
        self._history.append(self._display)
        if self.isVisible():
            self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(self._history.maxlen or 36 * 7, self.height())

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        p = current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        count = len(self._history)
        slot = self.width() / count
        bar_w = max(2.0, min(4.0, slot * 0.5))
        mid = self.height() / 2
        accent = QColor(self._color or p.success)  # live sound is mint, like the overlay
        quiet = QColor(p.text)
        for i, value in enumerate(self._history):
            age = i / max(1, count - 1)
            height = max(bar_w, value * (self.height() - 4))
            loud = self._active and value >= QUIET_LEVEL
            color = QColor(accent if loud else quiet)
            color.setAlphaF((0.25 + 0.75 * age) * (1.0 if loud else 0.22))
            painter.setBrush(color)
            x = i * slot + (slot - bar_w) / 2
            painter.drawRoundedRect(
                QRectF(x, mid - height / 2, bar_w, height), bar_w / 2, bar_w / 2
            )


class BreathingDot(QWidget):
    """A small dot with a soft halo that slowly breathes while listening.

    States: ``listening`` (teal, breathing), ``paused`` (muted, still),
    ``attention`` (amber, still) and ``idle`` (muted, still). With reduced
    motion the halo stays at a fixed size. ``tones`` overrides the colour per
    state, for surfaces like the overlay that keep their own palette.
    """

    STATES: Final = ("listening", "paused", "attention", "idle")

    def __init__(
        self,
        state: str = "idle",
        *,
        size: int = 18,
        color: str | None = None,
        tones: Mapping[str, str] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._state = state
        self._color = color
        self._tones = dict(tones or {})
        self._level = 0.0
        self._start = time.monotonic()
        self.setFixedSize(size, size)
        self._timer = QTimer(self)
        self._timer.setInterval(FRAME_MS)
        self._timer.timeout.connect(self.update)
        self._sync_timer()
        manager().changed.connect(self.update)

    def state(self) -> str:
        return self._state

    def set_state(self, state: str) -> None:
        if state not in self.STATES:
            raise ValueError(f"unknown state: {state}")
        self._state = state
        self._sync_timer()
        self.update()

    def set_level(self, level: float) -> None:
        """Let the dot swell a little with the speaker's voice (0..1)."""
        self._level = max(0.0, min(1.0, level))

    def is_animating(self) -> bool:
        return self._timer.isActive()

    def _sync_timer(self) -> None:
        if self._state == "listening" and not reduced_motion():
            self._timer.start()
        else:
            self._timer.stop()

    def phase(self) -> float:
        """0..1..0 over one breath."""
        if not self._timer.isActive():
            return 0.5
        elapsed = (time.monotonic() - self._start) * 1000 % MOTION.breathe
        return 0.5 - 0.5 * math.cos(2 * math.pi * elapsed / MOTION.breathe)

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        p = current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        tone = self._tones.get(self._state) or {
            "listening": self._color or p.success,
            "attention": p.attention,
        }.get(self._state, p.text_muted)
        centre = QRectF(self.rect()).center()
        radius = self.width() / 2
        core = radius * 0.36
        if self._state in {"listening", "attention"}:
            breath = self.phase()
            halo = core + (radius - core) * (0.45 + 0.4 * breath + 0.15 * self._level)
            glow = QColor(tone)
            glow.setAlphaF(0.12 + 0.16 * (1 - breath))
            painter.setBrush(glow)
            painter.drawEllipse(centre, halo, halo)
        painter.setBrush(QColor(tone))
        painter.drawEllipse(centre, core, core)
