"""Typographic slide thumbnails.

Rendering real PowerPoint slides needs PowerPoint or LibreOffice, which Throughline
doesn't require. Instead each slide is drawn as a small, calm card from its own
title and text, so the rail and the home screen still show the shape of a talk.
"""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QSizePolicy, QWidget

from throughline.ui.assets import display_font, ui_font
from throughline.ui.motion import Tween
from throughline.ui.theme import current, manager
from throughline.ui.tokens import MOTION, RADIUS, ThemeMode, mix

if TYPE_CHECKING:
    from PySide6.QtGui import QKeyEvent, QMouseEvent, QPaintEvent, QResizeEvent

    from throughline.ui.tokens import Palette

ASPECT: Final = 9 / 16
_HUES: Final = ("#B794F4", "#7C9CF6", "#5BE0B9", "#9FB3CF", "#E79BC4", "#E6BE8A")
"""Frost tints (lilac, periwinkle, mint, ice, rose, sand); one per deck, from its title."""


def deck_tint(title: str) -> str:
    digest = hashlib.sha1(title.encode("utf-8"), usedforsecurity=False).digest()
    return _HUES[digest[0] % len(_HUES)]


def paint_slide(
    painter: QPainter,
    rect: QRectF,
    *,
    title: str,
    lines: int = 3,
    tint: str,
    p: Palette,
    dark: bool,
    title_px: float | None = None,
    number: int | None = None,
) -> None:
    """Draw a 16:9 slide card: a soft spotlight, the title, and text bars."""
    radius = max(RADIUS.sm, rect.width() * 0.035)
    base = mix(p.text, p.surface, 0.035) if not dark else mix("#FFFFFF", p.surface, 0.035)
    painter.setPen(QPen(QColor(p.border), 1))
    painter.setBrush(QColor(base))
    painter.drawRoundedRect(rect, radius, radius)
    glow = QRadialGradient(
        QPointF(rect.left() + rect.width() * 0.2, rect.top()), rect.width() * 0.9
    )
    light = QColor(tint)
    light.setAlphaF(0.22 if dark else 0.16)
    clear = QColor(tint)
    clear.setAlphaF(0.0)
    glow.setColorAt(0.0, light)
    glow.setColorAt(1.0, clear)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(glow)
    painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)

    pad = rect.width() * 0.08
    px = title_px or max(7.0, rect.width() * 0.085)
    font = display_font(round(px))
    painter.setFont(font)
    painter.setPen(QColor(p.text))
    title_rect = QRectF(
        rect.left() + pad, rect.top() + pad, rect.width() - 2 * pad, rect.height() * 0.5
    )
    metrics = QFontMetricsF(font)
    text = title or "Untitled"
    bounds = metrics.boundingRect(title_rect, Qt.TextFlag.TextWordWrap, text)
    if bounds.height() > title_rect.height():
        text = metrics.elidedText(text, Qt.TextElideMode.ElideRight, title_rect.width() * 2)
    painter.drawText(title_rect, Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignTop, text)
    used = min(bounds.height(), title_rect.height())

    bar_h = max(2.0, rect.height() * 0.045)
    y = rect.top() + pad + used + bar_h * 2.2
    bar = QColor(p.text)
    bar.setAlphaF(0.12)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(bar)
    for i in range(lines):
        width = (rect.width() - 2 * pad) * (0.86 - 0.17 * (i % 3))
        if y + bar_h > rect.bottom() - pad * 0.8:
            break
        painter.drawRoundedRect(QRectF(rect.left() + pad, y, width, bar_h), bar_h / 2, bar_h / 2)
        y += bar_h * 2.1
    if number is not None:
        painter.setFont(
            ui_font(max(8, round(rect.width() * 0.07)), QFont.Weight.Medium, tabular=True)
        )
        painter.setPen(QColor(p.text_muted))
        painter.drawText(
            rect.adjusted(0, 0, -pad * 0.7, -pad * 0.45),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom,
            str(number),
        )


class SlideThumb(QWidget):
    """A clickable thumbnail for the editor's slide rail."""

    clicked = Signal(int)

    def __init__(
        self, index: int, title: str, lines: int, tint: str, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._index = index
        self._title = title
        self._lines = lines
        self._tint = tint
        self._selected = False
        self._hover = Tween(self, MOTION.fast)
        self._hover.changed.connect(self.update)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(f"Slide {index + 1}: {title or 'Untitled'}")
        manager().changed.connect(self.update)

    @property
    def index(self) -> int:
        return self._index

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        self.update()

    def is_selected(self) -> bool:
        return self._selected

    def hasHeightForWidth(self) -> bool:  # noqa: N802 - Qt override
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802 - Qt override
        return round((width - 26) * ASPECT) + 8

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(176, self.heightForWidth(176))

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt override
        self.setFixedHeight(self.heightForWidth(event.size().width()))

    def enterEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        self._hover.to(1.0)

    def leaveEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        self._hover.to(0.0)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._index)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if event.key() in {Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space}:
            self.clicked.emit(self._index)
            return
        super().keyPressEvent(event)

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        p = current()
        dark = manager().mode is ThemeMode.DARK
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(ui_font(11, QFont.Weight.Medium, tabular=True))
        painter.setPen(QColor(p.accent if self._selected else p.text_muted))
        painter.drawText(QRectF(0, 4, 18, 16), Qt.AlignmentFlag.AlignRight, str(self._index + 1))
        rect = QRectF(24, 4, self.width() - 26, (self.width() - 26) * ASPECT)
        paint_slide(
            painter, rect, title=self._title, lines=self._lines, tint=self._tint, p=p, dark=dark
        )
        if self._selected or self.hasFocus() or self._hover.value > 0:
            ring = QColor(p.accent if (self._selected or self.hasFocus()) else p.border_strong)
            if not (self._selected or self.hasFocus()):
                ring.setAlphaF(self._hover.value)
            painter.setPen(QPen(ring, 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            radius = max(RADIUS.sm, rect.width() * 0.035) + 2
            painter.drawRoundedRect(rect.adjusted(-2, -2, 2, 2), radius, radius)
