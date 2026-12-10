"""Small reusable widgets built on the design tokens."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from throughline.ui.assets import display_font, ui_font
from throughline.ui.tokens import RADIUS, SPACE, TRACK, TYPE

if TYPE_CHECKING:
    from collections.abc import Callable


_ROLE_TONES: Final = {"secondary": "secondary", "muted": "muted", "caption": "muted"}


def role_font(role: str) -> QFont:
    """The font for a text role. Fonts live in code, never in the stylesheet."""
    weight = QFont.Weight
    if role == "display":
        font = display_font(TYPE.display)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, TRACK.display)
        return font
    sizes: dict[str, tuple[int, QFont.Weight, float]] = {
        "title": (TYPE.title, weight.DemiBold, TRACK.title),
        "heading": (TYPE.heading, weight.DemiBold, TRACK.heading),
        "subtitle": (TYPE.heading, weight.DemiBold, TRACK.heading),
        "strong": (TYPE.body, weight.DemiBold, 0.0),
        "body": (TYPE.body, weight.Normal, 0.0),
        "small": (TYPE.small, weight.Normal, 0.0),
        "secondary": (TYPE.body, weight.Normal, 0.0),
        "muted": (TYPE.body, weight.Normal, 0.0),
        "caption": (TYPE.caption, weight.Normal, 0.0),
        "micro": (TYPE.micro, weight.DemiBold, TRACK.micro),
    }
    px, w, tracking = sizes.get(role, sizes["body"])
    font = ui_font(px, w)
    if tracking:
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, tracking)
    return font


def apply_role(widget: QWidget, role: str) -> None:
    widget.setFont(role_font(role))
    tone = _ROLE_TONES.get(role)
    if tone:
        widget.setProperty("tone", tone)


def label(text: str = "", role: str | None = None, *, wrap: bool = False) -> QLabel:
    widget = QLabel(text.upper() if role == "micro" else text)
    if role:
        apply_role(widget, role)
    widget.setWordWrap(wrap)
    widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return widget


def button(
    text: str,
    on_click: Callable[[], object] | None = None,
    *,
    variant: str | None = None,
    tooltip: str = "",
) -> QPushButton:
    widget = QPushButton(text)
    if variant:
        widget.setProperty("variant", variant)
    if tooltip:
        widget.setToolTip(tooltip)
        widget.setAccessibleDescription(tooltip)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if on_click is not None:
        widget.clicked.connect(on_click)
    return widget


def badge(text: str, tone: str | None = None) -> QLabel:
    widget = QLabel(text)
    widget.setProperty("role", "badge")
    if tone:
        widget.setProperty("tone", tone)
    return widget


def set_tone(widget: QWidget, tone: str | None) -> None:
    """Change a dynamic style property and make Qt re-apply the stylesheet."""
    widget.setProperty("tone", tone)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class Card(QFrame):
    """A rounded surface with consistent padding."""

    def __init__(self, parent: QWidget | None = None, *, spacing: int = SPACE.md) -> None:
        super().__init__(parent)
        self.setProperty("role", "card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(SPACE.xl, SPACE.lg, SPACE.xl, SPACE.lg)
        self.body.setSpacing(spacing)


def hstack(
    *widgets: QWidget | None, spacing: int = SPACE.sm, stretch_last: bool = False
) -> QWidget:
    container = QWidget()
    container.setObjectName("stack")
    container.setStyleSheet("QWidget#stack { background: transparent; }")
    layout = QHBoxLayout(container)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    for widget in widgets:
        if widget is None:
            layout.addStretch(1)
        else:
            layout.addWidget(widget)
    if stretch_last:
        layout.addStretch(1)
    return container


class LevelMeter(QWidget):
    """Smoothed microphone level bar. Shows when the mic is too quiet or clipping."""

    QUIET_RMS = 0.01
    LOUD_RMS = 0.5

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._level = 0.0
        self._display = 0.0
        self.setMinimumHeight(14)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName("Microphone level")
        self._accent = QColor("#0F766E")
        self._track = QColor("#E3DFD6")
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_colors(self, accent: str, track: str) -> None:
        self._accent, self._track = QColor(accent), QColor(track)
        self.update()

    def set_rms(self, rms: float) -> None:
        # Map RMS to a perceptual 0..1 scale (-60 dB .. 0 dB).
        decibels = 20 * math.log10(max(rms, 1e-6))
        self._level = min(1.0, max(0.0, (decibels + 60) / 60))

    @property
    def level(self) -> float:
        return self._level

    def _tick(self) -> None:
        # Fast attack, slow release, like a VU meter.
        rate = 0.6 if self._level > self._display else 0.12
        self._display += (self._level - self._display) * rate
        self.update()

    def paintEvent(self, _event: object) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._track)
        painter.drawRoundedRect(rect, RADIUS.sm, RADIUS.sm)
        filled = QRectF(rect)
        filled.setWidth(rect.width() * self._display)
        painter.setBrush(self._accent)
        painter.drawRoundedRect(filled, RADIUS.sm, RADIUS.sm)


def vstack(*widgets: QWidget, spacing: int = SPACE.md) -> QWidget:
    container = QWidget()
    container.setObjectName("stack")
    container.setStyleSheet("QWidget#stack { background: transparent; }")
    layout = QVBoxLayout(container)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    for widget in widgets:
        layout.addWidget(widget)
    return container


class FitLabel(QLabel):
    """Word-wrapped label that shrinks its font (within limits) to fit its box.

    Long sentences stay fully readable instead of being clipped; short ones
    get the largest size, which is what you want when glancing from a metre away.
    """

    def __init__(self, max_px: int, min_px: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._max_px = max_px
        self._min_px = min_px
        self.setWordWrap(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(min_px * 2)

    def set_limits(self, max_px: int, min_px: int) -> None:
        self._max_px, self._min_px = max_px, min_px
        self._fit()

    def setText(self, text: str) -> None:  # noqa: N802 - Qt override
        super().setText(text)
        self._fit()

    def resizeEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)  # type: ignore[arg-type]
        self._fit()

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(self._min_px * 4, self._min_px * 2)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(self._max_px * 10, self._max_px * 2)

    def _fit(self) -> None:
        # A little slack, because QLabel lays text out slightly taller than the
        # metrics say and the last line's descenders would otherwise be clipped.
        width, height = max(self.width(), 1), max(self.height() - 6, 1)
        font = self.font()
        size = self._max_px
        while size > self._min_px:
            font.setPixelSize(size)
            bounds = QFontMetrics(font).boundingRect(
                QRect(0, 0, width, 10_000), Qt.TextFlag.TextWordWrap, self.text()
            )
            if bounds.height() <= height:
                break
            size -= 1
        font.setPixelSize(size)
        self.setFont(font)
